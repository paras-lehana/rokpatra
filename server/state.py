"""What the requests share: the registry, the reader with its one job at a time, and the answers of people."""
import json
import threading
import time
from pathlib import Path
from urllib.parse import quote

from rokpatra import ledger, reviews
from rokpatra.bulk import Lookup, check_lines, find_orders, limits_of, registry_csv, source_of
from rokpatra.feeds import changes
from rokpatra.lookup import check, entry_status
from rokpatra.readers import CacheReader, ReadJobs, SavedAnswers
from serve import Refused

from . import VERSION

ROOT = Path(__file__).resolve().parents[1]
HOW_READ = {"text-layer": "Read by code from the text inside the PDF.", "cdsco-list": "Taken from the regulator's own list.", "court-record": "What a court did, as the source named reports it.",
            "patram": "Read from the page image by Patram 1.5.", "ai-reader": "Read from the page picture by an AI reader.", "patram-pending": "Read once from the scan. Patram 1.5 has not read it yet."}
STARTED = f"{VERSION}-{time.time_ns():x}"                           # a new start may answer differently, so it makes every ETag new


def page_of(rows, ask):
    first = (ask.page - 1) * ask.per_page
    return {"total": len(rows), "page": ask.page, "per_page": ask.per_page}, rows[first:first + ask.per_page]


class State:
    def __init__(self, base=ROOT, made_up=False, take_answers=True):
        """base holds registry/, cache/, data/ and configs/. The tests give their own, with made_up readings.
        take_answers=False is for a server that strangers can reach: the review desk is then only for reading, without names."""
        self.base, self.made_up, self.take_answers = Path(base).resolve(), made_up, take_answers
        self.saved = SavedAnswers(self.base, made_up)
        self.jobs, self.listener = ReadJobs(CacheReader(self.saved)), None
        self.reviews = reviews.Reviews(self.base / "data" / "reviews.jsonl")
        self.pictures, self.lists = threading.Lock(), threading.Lock()   # one set of pictures is opened, and one long list checked, at a time
        self._lock, self._made = threading.Lock(), {}

    def _from(self, file, make):
        """make(file), made again only after the file has changed. While somebody writes the file, the last good copy stays."""
        path = self.base / file
        with self._lock:
            old = self._made.get((file, make))
            try:
                stamp = path.stat().st_mtime_ns
                if not old or old[0] != stamp:
                    old = self._made[file, make] = (stamp, make(path))
            except (OSError, ValueError, KeyError):
                if not old:
                    raise Refused(503, "The list of orders is not built yet.") from None
            return old[1]

    def tag(self):
        """Changes whenever an answer about the registry can change."""
        files = [self.base / "registry" / name for name in ("registry.json", "events.jsonl", "releases.jsonl")]
        return f'W/"{STARTED}-' + "-".join(f"{f.stat().st_mtime_ns:x}" if f.exists() else "0" for f in files) + '"'

    # ------------------------------------------------------------ the registry
    def lookup(self):
        return self._from("registry/registry.json", _lookup)

    def registry(self):
        return self.lookup().registry

    def files_read(self):
        """{(order or whole order, day, address): (file name, sha256)} from registry/events.jsonl"""
        try:
            return self._from("registry/events.jsonl", _files_read)
        except Refused:
            return {}

    def health(self):
        try:
            r = self.registry()
        except Refused:
            r = {}
        return {"ok": True, "version": VERSION, "reader": self.jobs.reader.name, "asr": "shrutam" if self.listener else "none", "covers_until": r.get("covers_until"),
                "built_on": r.get("built_on"), "entries": len(r["entries"]) if r else None, "orders_read": r.get("sources_count")}

    def check(self, query, on=None):
        """The answer of lookup.check, with the step behind the status of every order in it."""
        lookup = self.lookup()
        a = check(query, lookup.registry, on)
        for m in (*a["matches"], *a["similar"]):
            m["source"] = source_of(lookup.by_id[m["id"]], on)
        return a

    def bulk(self, lines, on=None, wait=False):
        if not self.lists.acquire(blocking=wait):
            raise Refused(429, "Another list is being checked. Try again in a few seconds.")
        try:
            lookup = self.lookup()
            rows, counts = check_lines(lines, lookup, on)
        finally:
            self.lists.release()
        return {"covers_until": lookup.registry["covers_until"], "orders_read": lookup.registry["sources_count"], "counts": counts, "lines": rows}

    def orders(self, ask):
        registry = self.registry()
        head, rows = page_of(find_orders(registry, ask.q, ask.year, ask.action, ask.status, ask.species, ask.on), ask)
        return {**head, "on": ask.on, "covers_until": registry["covers_until"], "orders": rows}

    def order(self, order_id, on=None):
        lookup = self.lookup()
        e = lookup.by_id.get(order_id)
        if not e:
            raise Refused(404, "There is no such order in our registry. Write the number and the date, for example S.O. 4595(E)|2026-08-18.")
        status, since = entry_status(e, on)
        read = self.files_read()
        chain = []
        for s in e["chain"]:
            file, sha256 = next((read[k] for k in ((key, s["date"], s["source_url"]) for key in (order_id, order_id.split("#")[0])) if k in read), (None, None))
            chain.append({**s, "waiting": s["status"] == "review", "how_read": HOW_READ.get(s["read_by"], s["read_by"]), "file": file, "sha256": sha256})
        picture = (e.get("proof") or {}).get("img")
        return {**{k: e[k] for k in ("id", "no", "date", "action", "text", "ingredients", "match", "form", "species", "age_below", "condition_text", "open_questions")},
                "limits": limits_of(e), "on": on, "status": status, "since": since, "chain": chain, "page_image": f"/app/{picture}" if picture else None,
                "page_in_app": f"/app/#/order/{quote(order_id, safe='')}", "covers_until": lookup.registry["covers_until"]}

    def changes(self, ask):
        registry = self.registry()
        head, rows = page_of(changes(registry, ask.since), ask)
        return {**head, "since": ask.since, "covers_until": registry["covers_until"], "changes": rows}

    def csv(self):
        return self._from("registry/registry.json", _csv)

    def releases(self):
        return {"releases": ledger.releases(self.base)}

    def verify(self):
        return ledger.verify(self.base)

    # ------------------------------------------------------------ questions in words
    def ask(self, question, on=None, lang=None):
        try:
            from rokpatra.search import ask
            passages = self._from("work/ask/passages.json", _json)
        except (ImportError, Refused):
            raise Refused(503, "Questions in plain words are not switched on here yet. Use /api/v1/check or /api/v1/orders.") from None
        lookup = self.lookup()
        answer = ask(question, lookup.registry, passages, on, lang)
        return {**answer, "rows": [{**row, "source": source_of(lookup.by_id[row["id"]], on)} for row in answer["rows"]]}

    def message(self, text, lang=None):
        try:
            from rokpatra.messages import reply
        except ImportError:
            raise Refused(503, "Text messages are not switched on here yet. Use /api/v1/check.") from None
        return reply(text, self.registry(), lang)

    # ------------------------------------------------------------ the review desk
    def queue(self):
        saved = self.saved.load()
        if self._made.get("queue", (None,))[0] is not saved:
            self._made["queue"] = (saved, reviews.build_queue(self.base, saved, self.made_up))
        queue = reviews.with_history(self._made["queue"][1], self.reviews.history())
        if not self.take_answers:
            queue["items"] = [{**i, "history": []} for i in queue["items"] if not reviews.is_answered(i)]
        return queue

    def review(self, doc_id, field, body):
        if not self.take_answers:
            raise Refused(403, "This server does not take answers. Run it on your own computer to use the review desk.")
        queue = self.queue()
        item = next((i for i in queue["items"] if (i["doc_id"], i["field"]) == (doc_id, field)), None)
        if not item:
            raise Refused(404, "This field does not wait for a person.")
        line = reviews.answer_line(item, body, queue["run"])
        self.reviews.add(line)
        return {"history": [*item["history"], line]}


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _lookup(path):
    return Lookup(_json(path))


def _csv(path):
    return registry_csv(_json(path))


def _files_read(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for e in map(json.loads, f):
            source = e["source"]
            for s in e["subjects"]:
                out[s["key"], e["effective"], source["url"]] = (Path(source["file"]).name if source.get("file") else None, source.get("sha256"))
    return out
