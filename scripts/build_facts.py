"""Count what the registry holds, for the site and for the registry room.

  python scripts/build_facts.py            writes ui/facts.json and work/registry/room.json
  python scripts/build_facts.py --list     also reads CDSCO's consolidated list again from its PDF into work/registry/cdsco_list_2021.json

What a number means:
  entries, by_status, by_species   entries of registry/registry.json, one per medicine or combination an order names
  sources                          orders read in the gazette itself
  by_year                          orders by their own date, each number and date counted once; court = court decisions
  lines_by_reader, waiting         lines of registry/events.jsonl; waiting = lines read once that wait for a second reading
  differences                      rows of CDSCO's list that say something else than the present status, because of an order or a court
                                   decision later than the order the row names
A number nobody has measured is null, never 0.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.stats import wilson  # noqa: E402
from rokpatra.events import EFFECT  # noqa: E402

LIST = ROOT / "work/registry/cdsco_list_2021.json"
LIST_URL = "https://cdsco.gov.in/opencms/opencms/system/modules/CDSCO.WEB/elements/download_file_division.jsp?num_id=MTEwMjQ="
READER = {"text-layer": "text-layer", "cdsco-list": "list", "court-record": "court", "patram": "patram", "patram-pending": "patram-pending", "ai-reader": "ai-reader"}
BANS = ("prohibit", "suspend", "restrict")
# What a footnote of the list says, and which of our statuses say the same thing.
OFFICIAL = {"prohibited": {"prohibited"}, "stayed": {"stayed"}, "withdrawn": {"allowed_again", "restricted"},
            "quashed": {"allowed_again", "unknown", "stayed"}, "under examination": {"unknown", "allowed_again", "stayed"}}
NOTE_WORDS = (("stayed", "stayed"), ("revoked", "withdrawn"), ("quashed", "quashed"), ("under examination", "under examination"))


def load(path, lines=False):
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines() if x.strip()] if lines else json.loads(text)


def in_words(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {'January February March April May June July August September October November December'.split()[int(m) - 1]} {y}"


# ---- CDSCO's consolidated list --------------------------------------------------------------------------------------------------
def orders_in(text):
    """[(number, date)] of the last column. Numbers and dates are broken over lines, so the spaces go first."""
    t, series, nos = re.sub(r"\s+", "", text), None, []
    for m in re.finditer(r"(?:(S\.?O|G\.?S\.?R)\.?(?:No)?\.?|and)(\d+)\(E", t, re.I):
        series = {"S": "S.O.", "G": "G.S.R."}[m[1][0].upper()] if m[1] else series
        nos.append(f"{series} {m[2]}(E)")
    days = [f"{y}-{int(m):02d}-{int(d):02d}" for d, m, y in re.findall(r"(\d{1,2})[.-](\d{1,2})[.-]((?:19|20)\d\d)", t)]
    return [list(p) for p in zip(nos, days)]


def rows_of(pages):
    """The numbered rows of the list. Each number must follow the one before, so a figure inside a row is not taken for a row."""
    rows, n = [], 1
    for page, text in enumerate(pages, 1):
        text = text.replace("\r", "")
        marks = []
        at = 0
        while m := re.compile(rf"^\s*{n}\.(?=\s|$)", re.M).search(text, at):
            marks.append((n, m.start(), m.end()))
            at, n = m.end(), n + 1
        for i, (row, _, start) in enumerate(marks):
            raw = text[start:marks[i + 1][1] if i + 1 < len(marks) else len(text)]
            note = re.search(r"(?<!\S)(\d)#", raw)
            body = raw[:note.start()] + raw[note.end():] if note else raw
            cut = re.search(r"\b(?:S\.\s?O\b|G\.?\s?S\.?\s?R(?=[\s.]|NO)|Initial\s|Substituted\s)", body)
            one_line = lambda t: re.sub(r"\s+", " ", t.replace("\ufffe", "-")).strip()  # noqa: E731
            name, ref = (one_line(body[:cut.start()]), one_line(body[cut.start():])) if cut else (one_line(body), "")
            ref = re.sub(r"(\.20\d?) (\d{1,2})$", r"\1\2", ref)      # the year is broken over two lines of a narrow cell
            name = re.sub(r"^\d (?=[A-Z])", "", name)               # row 118: the last figure of the row number has slipped into the next cell
            rows.append({"row": row, "page": page, "note": note[1] if note else None, "text": name, "ref": ref, "orders": orders_in(ref)})
    return rows


def notes_of(pages):
    """{mark: {page, text}} from the footnotes behind the last row."""
    out = {}
    for page, text in enumerate(pages, 1):
        parts = re.split(r"^\s*(\d)#", text.replace("\r", ""), flags=re.M)
        if "Hon" not in text and "revoked vide" not in text:
            continue
        for mark, body in zip(parts[1::2], parts[2::2]):
            out[mark] = {"page": page, "text": [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n(?=The Notification of)", body) if p.strip()]}
    return out


def read_list(pdf):
    import pypdfium2
    doc = pypdfium2.PdfDocument(pdf)
    pages = [doc[i].get_textpage().get_text_range() for i in range(len(doc))]
    head = re.sub(r"\s+", " ", pages[0][:400])
    d, m, y = re.search(r"STATUS AS ON (\d\d)\.(\d\d)\.(\d{4})", head).groups()
    return {"title": f"CDSCO, list of prohibited drugs with their status on {in_words(f'{y}-{m}-{d}')}", "status_on": f"{y}-{m}-{d}", "url": LIST_URL,
            "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "notes": notes_of(pages), "rows": rows_of(pages)}


# ---- the list next to our chain ---------------------------------------------------------------------------------------------------
def says(row, notes):
    text = (" ".join(notes[row["note"]]["text"]) if row["note"] else row["ref"]).lower()
    return next((state for word, state in NOTE_WORDS if word in text), "prohibited")


def other_medicine(a, b):
    """True when one text names a medicine that has no counterpart in the other. Spelling and word breaks do not count."""
    parts = lambda t: [x for x in (re.sub(r"[^a-z]+", "", p) for p in re.split(r"\+|,|&|\band\b", t.lower().replace("fixed dose combinations of", ""))) if x]  # noqa: E731
    near = lambda x, ys: any(x in y or y in x or SequenceMatcher(None, x, y).ratio() > .7 for y in ys)  # noqa: E731
    a, b = parts(a), parts(b)
    return not (all(near(x, b) for x in a) and all(near(x, a) for x in b))


def compare(official, events, entries):
    """-> (differences, unexplained, missing). A difference needs an accepted event, later than the order the list cites, that proves it.
    Without one the row only waits for a look."""
    touching, by_order, by_names = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in events:
        for s in e["subjects"]:
            touching[s["key"]].append(e)
            if e["read_by"] != "court-record":
                for o in {(e["notification_no"], e["date"]), tuple(e.get("listed_as") or ()) or (e["notification_no"], e["date"])}:   # the list has some orders under another number or day
                    by_order[o].append(s["key"])
    names = lambda x: tuple(sorted(i["name"] for i in x["ingredients"]))  # noqa: E731
    for x in entries.values():
        if x["match"] == "exact" and x["date"] > official["status_on"]:
            by_names[(x["species"], names(x))].append(x["id"])
    letters = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())  # noqa: E731
    decides = lambda k: max((e for e in touching[k] if EFFECT[e["action"]]), key=lambda e: (e["effective"], e["date"]))  # noqa: E731
    differences, unexplained, missing = [], [], []
    for row in official["rows"]:
        orders = [tuple(o) for o in row["orders"]]
        keys = [k for o in orders for k in by_order.get(o, []) if k in entries]
        if not keys:
            missing.append(row)
            continue
        own = max(dict.fromkeys(keys), key=lambda k: SequenceMatcher(None, letters(row["text"]), letters(entries[k]["text"])).ratio())
        state = says(row, official["notes"])
        # the entry itself, a later order that names this one, or a later order on the same set of medicines
        named = [s["key"] for e in events if e["effective"] > official["status_on"] and e["action"] in BANS
                 and any((a["notification_no"], a["date"]) in orders for a in e["acts_on"]) for s in e["subjects"]]
        same = by_names.get((entries[own]["species"], names(entries[own])), []) if entries[own]["match"] == "exact" else []
        proof = ((k, decides(k)) for k in dict.fromkeys((own, *named, *same)) if k in entries and entries[k]["status"] not in OFFICIAL[state])
        found = next(((k, e) for k, e in proof if e["effective"] > max(day for _, day in orders) and e["status"] == "accepted"), None)
        base = {"row": row["row"], "page": row["page"], "note": row["note"], "listed": orders[0], "listed_text": row["text"], "listed_ref": row["ref"], "official": state}
        if found:
            differences.append({**base, "entry": found[0], "event": found[1]})
        elif entries[own]["status"] not in OFFICIAL[state]:
            unexplained.append({**base, "entry": own})
        elif entries[own]["match"] == "exact" and entries[own]["no"] == orders[0][0] and other_medicine(row["text"], entries[own]["text"]):
            unexplained.append({**base, "entry": own, "names": True})
    return differences, unexplained, missing


def why(d, entry):
    e, (no, day) = d["event"], d["listed"]
    if e["read_by"] == "court-record":
        what = e.get("what") or next(c["what"] for c in entry["chain"] if c["date"] == e["effective"] and c["no"] == e["notification_no"])
        open_ = [q["open_question"] for q in d["pending"]]
        return " ".join([f"{what} ({in_words(e['effective'])}).", *open_])
    order, does = f"{no} of {in_words(day)}", {"prohibit": "prohibits", "restrict": "restricts", "suspend": "suspends"}.get(e["action"], "changes")
    if d["official"] == "prohibited":
        return f"{e['notification_no']} of {in_words(e['date'])} {does} this combination. The list shows the order it replaced, {order}."
    if d["official"] == "quashed":
        return f"{e['notification_no']} of {in_words(e['date'])} {does} this combination. The list shows the earlier order, {order}, as quashed for it."
    return f"{e['notification_no']} of {in_words(e['date'])} {does} this combination. The list shows the earlier order, {order}, as {d['official']}."


# ---- what waits -------------------------------------------------------------------------------------------------------------------------
def mentioned(text):
    """Every (number, date) in words such as 'S.O. 4973(E) of 2018-09-25' or 'S.O. 4972 to 4974 of 2018-09-25'."""
    out = set()
    for series, a, b, day in re.findall(r"(S\.O\.|G\.S\.R\.) (\d+)(?:\(E\))?(?: to (\d+)(?:\(E\))?)?(?: of (\d{4}-\d\d-\d\d))?", text or ""):
        out |= {(f"{series} {n}(E)", day) for n in range(int(a), int(b or a) + 1)}
    return out


def already(correction, entry):
    """True when our entry carries the corrected word or number: 'for the figures ‘4607’ read ‘4707’'."""
    m, ours = re.search(r"for the (?:words?|figures) \W(.+?)\W read \W(.+?)\W*$", correction), f"{entry['no']} {entry['text']}".lower()
    return bool(m) and m[2].lower() in ours and m[1].lower() not in ours


def waiting_list(events, entries, unexplained, official, watch):
    out, held = [], {(e["notification_no"], e["date"]) for e in events}
    read = {(e["notification_no"], e["date"]) for e in events if e["read_by"] in ("text-layer", "patram", "ai-reader") and e["source"]["file"]}
    for x in entries.values():
        if x["status"] in ("unknown", "stayed"):
            out.append({"kind": "unsettled", "id": x["id"], "no": x["no"], "date": x["date"], "text": x["text"], "status": x["status"],
                        "why": next((q for q in x["open_questions"] if "second reading" not in q and "copy on a law firm" not in q), None)})
    settled = {o["id"] for o in out}
    for g in (watch or {}).get("our_orders_to_check_again", []):
        ids = [k for no, day in sorted(mentioned(g["orders"])) for k in entries if k.split("#")[0] == f"{no}|{day}"]
        x = ids and entries[ids[0]]
        because = [b for b in g["because"] if ids and not (mentioned(b.split(":")[0]) or {None}) <= held and not already(b, x)]
        if because:
            out.append({"kind": "correction", "id": ids[0], "no": x["no"], "date": x["date"], "text": x["text"], "why": because[0]})
    for u in unexplained:
        x = entries[u["entry"]]
        if x["id"] not in settled:
            out.append({"kind": "names" if u.get("names") else "list", "id": x["id"], "no": x["no"], "date": x["date"], "text": x["text"], "status": x["status"],
                        "official": u["official"], "listed_text": u["listed_text"], "row": u["row"], "page": u["page"], "note": u["note"]})
    for e in events:
        if e["status"] == "review":
            ids = [s["key"] for s in e["subjects"] if s["key"] in entries]
            how = "scan" if e["read_by"] == "patram-pending" else "court" if e["read_by"] == "court-record" else "nofile"
            out.append({"kind": "second", "id": ids[0] if ids else None, "event": e["event_id"], "how": how, "no": e["notification_no"], "date": e["date"],
                        "text": entries[ids[0]]["text"] if ids else None, "more": max(0, len(ids) - 1), "why": e["open_question"], "url": e["source"]["url"]})
    w, corrected = watch or {}, {m for g in (watch or {}).get("our_orders_to_check_again", []) for b in g["because"] for m in mentioned(b.split(":")[0])}
    for kind, rows in (("new", w.get("new", [])), ("replaced", w.get("replaced", [])), ("missing", [r for r in w.get("not_in_our_data", []) if r["orders"]]),
                       ("gazette", w.get("gazette_not_read_by_us", []))):
        for r in rows:
            orders = r.get("missing_orders") or r.get("orders")
            m = {(no, day or r.get("listed_on")) for no, day in mentioned(orders)}         # a title without a date: the day CDSCO lists it under
            if kind != "replaced" and m and m <= (read if kind == "gazette" else held | corrected) or kind == "missing" and r in w.get("new", []):
                continue
            out.append({"kind": kind, "id": None, "orders": orders, "title": r["title"].strip(), "url": r["url"], "draft": bool(r.get("draft"))})
    return out


# ---- checks on Patram's reading --------------------------------------------------------------------------------------------------------------
def evaluation(summary):
    """Counts and intervals from results/summary.json, for our own system on the test sets. Never from made-up data."""
    if not summary or summary.get("fixture") or not summary.get("sets"):
        return None
    sets = []
    for name, systems in summary["sets"].items():
        m = systems.get("OURS") if name.startswith("test") else None
        if m and all(isinstance(m.get(k), int) for k in ("fields", "docs", "accepted", "review", "abstain", "silent")):
            sets.append({"set": name, **{k: m[k] for k in ("docs", "fields", "accepted", "review", "abstain", "silent")}, "critical": m.get("critical"),
                         "intervals": {k: wilson(m[k], m["fields"]) for k in ("accepted", "review", "abstain")} | {"silent": m.get("per100_pdf")},
                         "documents_limit": m.get("docs_bound")})
    return {"run": summary.get("run"), "frozen_at": summary.get("frozen_at"), "sets": sets} if sets else None


# ---- both files ----------------------------------------------------------------------------------------------------------------------------------
def build(registry, events, watch, summary, official, look=None):
    entries = {x["id"]: x for x in registry["entries"]} if registry else {}
    count = lambda key: dict(Counter(x[key] for x in entries.values()).most_common()) if registry else None  # noqa: E731
    years, decades, differences, unexplained, missing = defaultdict(lambda: defaultdict(set)), defaultdict(Counter), [], [], []
    for e in events or []:
        court = e["read_by"] == "court-record"
        if court or e["action"] in (*BANS, "revoke"):
            years[int(e["date"][:4])]["court" if court else e["action"]].add(e["event_id"] if court else e["notification_no"])
        decades[int(e["date"][:3] + "0")][READER[e["read_by"]]] += 1
    lines = Counter(READER[e["read_by"]] for e in events or [])
    if official and events and registry:
        differences, unexplained, missing = compare(official, events, entries)
        for d in differences:                       # a petition in the Supreme Court, which the room says is waiting
            d["pending"] = [e for e in events if e["action"] == "notice" and e["open_question"] and e["date"] > d["event"]["date"]
                            and (e["notification_no"] or "").startswith("SLP") and any(s["key"] == d["entry"] for s in e["subjects"])]
    rows = []
    for d in differences:
        x, e = entries[d["entry"]], d["event"]
        rows.append({"id": x["id"], "no": x["no"], "date": x["date"], "text": x["text"], "official": d["official"], "ours": x["status"], "since": x["status_since"],
                     "why": why(d, x), "source_title": e["source"]["title"], "source_url": e["source"]["url"],
                     "room": {"row": d["row"], "page": d["page"], "note": d["note"], "listed_no": d["listed"][0], "listed_date": d["listed"][1], "listed_text": d["listed_text"], "listed_ref": d["listed_ref"],
                              "by": e["event_id"] if e["read_by"] == "court-record" else None, "action": e["action"], "by_no": e["notification_no"], "by_page": e["source"]["page"],
                              "pending": [{"date": p["date"], "no": p["notification_no"], "url": p["source"]["url"], "title": p["source"]["title"]} for p in d["pending"]]}})
    facts = {
        "built_on": registry and registry["built_on"], "covers_until": registry and registry["covers_until"],
        "entries": len(entries) if registry else None, "sources": registry and registry["sources_count"], "by_status": count("status"), "by_species": count("species"),
        "by_year": [{"year": y, **{k: len(years[y][k]) for k in (*BANS, "revoke", "court")}} for y in sorted(years)] if events else None,
        "lines_by_reader": {k: lines[k] for k in READER.values()} if events else None,
        "waiting": sum(e["status"] == "review" for e in events) if events else None,
        "differences": [{k: v for k, v in r.items() if k != "room"} for r in rows] if official and events and registry else None,
        "watch": watch and {"checked_on": watch["looked_at"][:10], "new": len(watch["new"]), "replaced": len(watch["replaced"])},
        "evaluation": evaluation(summary)}
    first = min((e["date"] for e in events or [] if e["read_by"] in ("text-layer", "patram") and e["status"] == "accepted"), default=None)
    before = Counter(READER[e["read_by"]] for e in events or [] if first and e["date"] < first and e["read_by"] != "court-record")
    room = {
        "waiting": waiting_list(events or [], entries, unexplained, official, watch),
        "differences": [{"id": r["id"], "no": r["no"], "text": r["text"], "official": r["official"], "ours": r["ours"], "since": r["since"], "source_title": r["source_title"],
                         "source_url": r["source_url"], **r["room"]} for r in rows],
        "list": official and {k: official[k] for k in ("title", "url", "status_on", "notes")} | {
            "rows": len(official["rows"]), "found": len(official["rows"]) - len(missing), "missing": [{k: m[k] for k in ("row", "page", "text", "orders")} for m in missing]},
        "decades": [{"decade": d, **{k: decades[d][k] for k in READER.values()}} for d in sorted(decades)],
        "first_page_read": first and {"date": first, "before": {k: before[k] for k in READER.values()}},
        "patram_look": look and {"orders": look["read"], **{k: look["answers"]["all"][k] for k in ("compared", "accepted", "accepted_other")}},
        "watch": watch and {"looked_at": watch["looked_at"], "rows": sum(p["rows"] for p in watch["pages"]), "pages": [{k: p[k] for k in ("page", "url", "rows", "error")} for p in watch["pages"]],
                            "asked": watch["files_we_hold"]["asked"], "unchanged": watch["files_we_hold"]["unchanged"], "could_not_check": watch["could_not_check"],
                            "relevant": watch["coverage"]["likely_relevant"], "relevant_held": watch["coverage"]["likely_relevant_in_our_data"],
                            "cannot_tell": watch["coverage"]["cannot_tell_and_not_in_our_data"]}}
    return facts, room


def write(path, data):
    """One record per line: small enough for a phone, and a change shows up in a diff."""
    flat = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    body = ",\n".join(f' "{k}":' + ("[\n  " + ",\n  ".join(map(flat, v)) + "\n ]" if isinstance(v, list) and v else flat(v)) for k, v in data.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{\n" + body + "\n}\n", encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="read CDSCO's list again from its PDF")
    if ap.parse_args().list:
        pdf = next((ROOT / "data/gazettes").rglob("*LIST_OF_DRUGS_PROHIBITED*.pdf"), None)
        if not pdf:
            sys.exit("CDSCO's list is not on this computer. Run scripts/watch_gazette.py --fetch first.")
        write(LIST, read_list(pdf))
    facts, room = build(load(ROOT / "registry/registry.json"), load(ROOT / "registry/events.jsonl", lines=True), load(ROOT / "results/watch.json"),
                        load(ROOT / "results/summary.json"), load(LIST), load(ROOT / "results/witness.json"))
    write(ROOT / "ui/facts.json", facts)
    write(ROOT / "work/registry/room.json", room)
    show = lambda v: len(v) if isinstance(v, list) else v  # noqa: E731
    print("ui/facts.json", {k: show(v) for k, v in facts.items()})
    print("work/registry/room.json", dict(Counter(w["kind"] for w in room["waiting"])), "list rows found:", room["list"] and f"{room['list']['found']} of {room['list']['rows']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
