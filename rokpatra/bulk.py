"""Questions about many medicines or many orders at once. Every status comes from lookup.py; nothing here decides one.

Lookup(registry).check(query, on)   the answer of lookup.check, quick enough for a list of 5,000 lines
check_lines(lines, lookup, on)      one short row for each line, and the counts. Close names are looked up for the first MAX_SPELLED unknown names of a list only
find_orders(registry, ...)          the orders that fit some filters, newest first
limits_of(entry)                    who or what form the order is about, when its drug name does not say so
source_of(entry, on)                the file and page behind the status of an order on a day
registry_csv(registry)              the registry as a table
"""
import csv
import io
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

from .drugs import canonical, key, unit_name
from .events import EFFECT, WHAT
from .lookup import GROUP_NAMES, TEST_KINDS, _known, check, entry_status, limits_of, numbered_in, parse_query, read_names

MAX_LINES, MAX_TEXT = 5000, 500
MAX_SPELLED = 2000              # different unknown names of one list that get close names. A shop's list has a few; a file of 5,000 lines of nonsense has 200,000
SETS_STATUS = tuple(WHAT[action] for action, status in EFFECT.items() if status)


def is_day(text):
    """A real day written like 2026-01-31, and nothing else that Python would also take for a date."""
    try:
        return bool(re.fullmatch(r"\d{4}-\d\d-\d\d", text, re.ASCII) and date.fromisoformat(text))
    except ValueError:
        return False


def day_problem(text):
    """Why a status cannot be given for this day, or None. The one day more is for people whose clock is ahead of ours."""
    if not is_day(text):
        return "This date cannot be read. Write it like 2026-01-31."
    return "This day has not come yet." if text > (date.today() + timedelta(1)).isoformat() else None


class Lookup:
    """lookup.check looks at every order and every known name for each question. This gives it only those that can matter:
    orders that share a name or a number with the question, orders about whole classes, and names close to an unknown one.
    tests/test_server.py compares the answers of both, word by word."""

    def __init__(self, registry):
        from rapidfuzz import process
        from rapidfuzz.distance import Levenshtein
        self._extract, self._distance = process.extract, Levenshtein.distance
        self.registry, self.known = registry, _known(registry)
        self.offered = {n: n for n in self.known if n not in GROUP_NAMES} | registry["aliases"]
        self.by_name, self.by_number, self.classes = defaultdict(set), defaultdict(set), set()
        self.by_id = {e["id"]: e for e in registry["entries"]}
        for n, e in enumerate(registry["entries"]):
            for no in (e["no"], *(step["no"] or "" for step in e["chain"])):       # an order that was replaced or withdrawn lives on in the chain
                number = re.search(r"\d+", no)
                if number:
                    self.by_number[int(number[0])].add(n)
            if e["match"] == "class":
                self.classes.add(n)
            for i in e["ingredients"]:
                self.by_name[i["name"]].add(n)

    def _names(self, ingredients):
        """The part of the alias table that lookup.check reads for these ingredients."""
        table, out = self.registry["aliases"], {}
        for i in ingredients:
            k = key(i["typed"])
            while k in table and k not in out:
                out[k] = table[k]
                k = table[k]
            if i["name"] in self.known:
                out.setdefault(i["name"], i["name"])
        return out

    def suggest(self, name):
        """The same close names as _suggest() in lookup.py, from the whole registry, and much quicker."""
        if len(name) < 4:
            return []
        bare = re.sub(r"(?:\s+\d+)+$", "", name)              # "nimesulide 200"
        if bare != name and bare in self.offered:
            return [canonical(bare, self.registry["aliases"])]
        near = self._extract(name, self.offered.keys(), scorer=self._distance, score_cutoff=1 if len(name) < 6 else 2, limit=None)
        return list(dict.fromkeys(to for _, to in sorted((int(far), self.offered[n]) for n, far, _ in near)))[:3]

    def check(self, query, on=None, suggest=None):
        q = read_names(query, self.registry, self.known)
        names = {i["name"] for i in q["ingredients"]}
        if q["number"]:
            rows = self.by_number.get(q["number"][1], ())
        elif names <= self.known:
            rows = self.classes.union(*(self.by_name.get(n, ()) for n in names | {TEST_KINDS.get(n) for n in names}))
        else:                                                       # one name we do not know ends the question before any order is read
            rows = ()
        part = {**self.registry, "entries": [self.registry["entries"][n] for n in sorted(rows)], "aliases": self._names(q["ingredients"])}
        return check(query, part, on, suggest or self.suggest)


class Speller:
    """Close names for one list: each unknown name is looked up once, and only so many names are looked up at all."""

    def __init__(self, lookup, most=None):
        self.lookup, self.most, self.found, self.cut = lookup, MAX_SPELLED if most is None else most, {}, False

    def __call__(self, name):
        if name not in self.found:
            if len(self.found) >= self.most:
                self.cut = True                     # for the line that asked; check_lines() puts it back
                return []
            self.found[name] = self.lookup.suggest(name)
        return self.found[name]


def answer_key(a):
    """One word for an answer. The same rule and the same words as answerKey() in ui/status.js."""
    if a["result"] == "MATCH":
        return a["status"] or "unknown"
    if a["result"] == "NEED_MORE":
        return "person" if any(m["applies"] == "class" for m in a["matches"]) else "unread"
    return {"CONDITIONAL": "depends", "SIMILAR": "similar"}.get(a["result"], "not_found")


def source_of(entry, on=None):
    """The last step of the chain, up to that day, that set the status. None when the order did not exist yet."""
    steps = [s for s in entry["chain"] if s["what"].startswith(SETS_STATUS) and (not on or s["date"] <= on)]
    if not steps:
        return None
    s = steps[-1]
    return {"what": s["what"], "date": s["date"], "title": s["source_title"], "url": s["source_url"], "page": s["page"],
            "waiting": s["status"] == "review"}


def check_lines(lines, lookup, on=None):
    """lines: [{text, on, strength, form, ...}]. -> (rows, counts). A line with a date we cannot read gets no answer, and says so.
    A line whose unknown names came after the limit on close names says that too, with `not_spelled`: no suggestion there does not mean that none is close."""
    rows, counts, seen, speller = [], Counter(), {}, Speller(lookup)
    for n, line in enumerate(lines, 1):
        day = line.get("on") or on
        query = {k: v for k, v in line.items() if k != "on" and v is not None}
        row = {"line": n, "text": line["text"], "on": day}
        if day and (problem := day_problem(day)):
            row |= {"answer": "bad_date", "message": f"{problem} The line was not checked."}
        else:
            asked = (day, *sorted(query.items()))
            if asked not in seen:
                speller.cut = False
                a = lookup.check(query, day, speller)
                first = next(iter(a["matches"] or a["similar"]), None)
                late = f" This list has more than {speller.most:,} names we do not know, so we did not look for close spellings here." if speller.cut else ""
                seen[asked] = {"answer": answer_key(a), "message": a["message"] + late, "not_spelled": speller.cut, "since": a["since"], "ask": a["ask"], "order": first and {
                    "id": first["id"], "text": first["text"], "limits": limits_of(lookup.by_id[first["id"]]), "status": first["status"], "source": source_of(lookup.by_id[first["id"]], day)}}
            row |= seen[asked]
        counts[row["answer"]] += 1
        rows.append(row)
    return rows, dict(counts)


def find_orders(registry, q=None, year=None, action=None, status=None, species=None, on=None):
    """Orders that fit every filter given, newest first. `on` shows the status of that day and leaves out orders made later.
    `via` is the step of the chain that carries the number asked for, when it is not the order's own: "S.O. 815(E)" finds S.O. 4711(E), which replaced it."""
    ask = parse_query(q, registry["aliases"]) if q else None
    words = re.findall(r"[^\s+,;/]+", q.lower()) if q else []
    names = {i["name"] for i in ask["ingredients"]} if ask else set()
    out = []
    for e in registry["entries"]:
        now, since, via = *entry_status(e, on), None
        if now is None or (year and not e["date"].startswith(str(year))) or (action and e["action"] != action) or (status and now != status):
            continue
        if species and e["species"] not in (species, "both"):
            continue
        if ask and ask["number"]:
            step = numbered_in(e, ask["number"], ask["year"])
            if step is None or step and on and step["date"] > on:
                continue
            via = step and {k: step[k] for k in ("no", "date", "what")}
        elif q:
            have = {i["name"] for i in e["ingredients"]}
            text = " ".join((e["no"], e["text"], *have)).lower()
            if not (all(w in text for w in words) or (names and names <= have)):
                continue
        out.append({**{k: e[k] for k in ("id", "no", "date", "action", "text", "form", "species", "age_below")}, "limits": limits_of(e), "status": now, "since": since, "via": via or None})
    return sorted(sorted(out, key=lambda r: r["id"]), key=lambda r: r["date"], reverse=True)


# ---- a table for spreadsheets ------------------------------------------------------------------------------------------------
def safe_cell(value):
    """A spreadsheet runs a cell that starts with one of these as a formula. An apostrophe makes it plain text."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _strength(s):
    if not s:
        return ""
    return " / ".join(map(_strength, s)) if isinstance(s, list) else f"{ {'>': 'above ', '<': 'below '}.get(s['op'], '')}{s['value']} {unit_name(s['unit'])}"


COLUMNS = ("id", "number", "date", "action", "drug_as_printed", "ingredients", "match", "form", "species", "age_below", "condition", "status", "status_since",
           "last_step", "last_step_date", "source_title", "source_url", "source_page", "read_by", "waits_for_a_check", "not_settled")


def registry_csv(registry):
    """One row for each order and product. Starts with a byte order mark, because Excel needs it to read the signs correctly."""
    out = io.StringIO()
    sheet = csv.writer(out, lineterminator="\r\n")
    sheet.writerow(COLUMNS)
    for e in registry["entries"]:
        step = e["chain"][-1]
        parts = "; ".join(" ".join(filter(None, (i["name"], _strength(i["strength"])))) for i in e["ingredients"])
        sheet.writerow(map(safe_cell, (
            e["id"], e["no"], e["date"], e["action"], e["text"], parts, e["match"], e["form"], e["species"], e["age_below"], e["condition_text"], e["status"],
            e["status_since"], step["what"], step["date"], step["source_title"], step["source_url"], step["page"], step["read_by"],
            "yes" if any(s["status"] == "review" for s in e["chain"]) else "no", " ".join(e["open_questions"]))))
    return ("\ufeff" + out.getvalue()).encode("utf-8")
