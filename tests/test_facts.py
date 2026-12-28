"""The facts file and the registry room: scripts/build_facts.py, ui/facts.json and work/registry/."""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_facts", ROOT / "scripts/build_facts.py")
bf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bf)
ROOM = ROOT / "work/registry"
KEYS = ["built_on", "covers_until", "entries", "sources", "by_status", "by_species", "by_year", "lines_by_reader", "waiting", "differences", "watch", "evaluation"]


def read(path, lines=False):
    data = bf.load(ROOT / path, lines)
    if data is None:
        pytest.skip(f"{path} is not here")
    return data


# ---------------------------------------------------------------- small made-up data
def event(no, day, action, *keys, status="accepted", by="text-layer", acts_on=(), effective=None, question=None):
    return {"event_id": f"{no}|{day}", "notification_no": no, "date": day, "effective": effective or day, "action": action, "status": status, "read_by": by,
            "subjects": [{"key": k} for k in keys], "acts_on": [{"notification_no": n, "date": d} for n, d in acts_on], "open_question": question,
            "source": {"file": "x.pdf", "title": f"file of {no}", "url": "https://example.org/x.pdf", "page": 1}}


def entry(no, day, text, status, *names, since=None):
    return {"id": f"{no}|{day}", "no": no, "date": day, "text": text, "status": status, "status_since": since or day, "species": "human", "match": "exact",
            "ingredients": [{"name": n, "strength": None} for n in names], "open_questions": [], "chain": [{"date": day, "no": no, "what": "Prohibited", "status": "accepted"}]}


def listed(row, text, no, day, note=None):
    return {"row": row, "page": 1, "note": note, "text": text, "ref": no, "orders": [[no, day]]}


NOTES = {"5": {"page": 33, "text": ["The Notification of S.O. No. 1 (E) was quashed by the High Court."]}, "3": {"page": 33, "text": ["The matter is still under examination."]}}


def made(events, entries, rows):
    return bf.compare({"status_on": "2021-11-22", "notes": NOTES, "rows": rows}, events, {e["id"]: e for e in entries})


OLD = ("S.O. 1(E)", "2018-09-07")


def test_a_court_decision_after_the_list_is_a_difference():
    events = [event(*OLD, "prohibit", "S.O. 1(E)|2018-09-07"), event("LPA 9/2019", "2026-01-09", "restore", "S.O. 1(E)|2018-09-07", by="court-record")]
    got, unexplained, missing = made(events, [entry(*OLD, "A + B", "prohibited", "a", "b", since="2026-01-09")], [listed(1, "A + B", *OLD, note="5")])
    assert [(d["official"], d["event"]["date"]) for d in got] == [("quashed", "2026-01-09")] and not unexplained and not missing


def test_a_watch_row_without_a_date_in_its_title_counts_by_the_day_cdsco_lists_it():
    held = [{"notification_no": "G.S.R. 9(E)", "date": "2018-10-30", "read_by": "text-layer", "status": "accepted", "source": {"file": "x.pdf"}}]
    row = {"title": "October GSR 9E", "url": "https://x", "orders": "G.S.R. 9(E)", "draft": False}
    found = lambda day: [w["orders"] for w in bf.waiting_list(held, {}, [], None, {"not_in_our_data": [row | {"listed_on": day}]})]        # noqa: E731
    assert found("2018-10-30") == [] and found("2019-10-30") == ["G.S.R. 9(E)"]


def test_a_line_that_still_waits_proves_nothing():
    events = [event(*OLD, "prohibit", "S.O. 1(E)|2018-09-07"), event("LPA 9/2019", "2026-01-09", "restore", "S.O. 1(E)|2018-09-07", by="court-record", status="review")]
    got, unexplained, _ = made(events, [entry(*OLD, "A + B", "prohibited", "a", "b")], [listed(1, "A + B", *OLD, note="5")])
    assert not got and [u["row"] for u in unexplained] == [1]


def test_without_a_later_order_the_row_only_waits():
    got, unexplained, _ = made([event(*OLD, "prohibit", "S.O. 1(E)|2018-09-07")], [entry(*OLD, "A + B", "prohibited", "a", "b")], [listed(1, "A + B", *OLD, note="3")])
    assert not got and [u["official"] for u in unexplained] == ["under examination"]


def test_a_new_order_on_the_same_set_counts_and_on_another_set_does_not():
    events = [event(*OLD, "prohibit", "S.O. 1(E)|2018-09-07"), event("S.O. 2(E)", "2023-06-02", "prohibit", "S.O. 2(E)|2023-06-02"), event("S.O. 3(E)", "2023-06-02", "prohibit", "S.O. 3(E)|2023-06-02")]
    mine = entry(*OLD, "A + B", "unknown", "a", "b")
    rows = [listed(1, "A + B", *OLD, note="3")]
    got, *_ = made(events, [mine, entry("S.O. 3(E)", "2023-06-02", "A + C", "prohibited", "a", "c")], rows)
    assert not got
    got, *_ = made(events, [mine, entry("S.O. 2(E)", "2023-06-02", "B + A", "prohibited", "b", "a")], rows)
    assert [d["entry"] for d in got] == ["S.O. 2(E)|2023-06-02"]


def test_same_status_is_no_difference_and_an_unknown_order_is_missing():
    rows = [listed(1, "A + B", *OLD), listed(2, "C", "S.O. 8(E)", "2018-09-07")]
    got, unexplained, missing = made([event(*OLD, "prohibit", "S.O. 1(E)|2018-09-07")], [entry(*OLD, "A + B", "prohibited", "a", "b")], rows)
    assert not got and not unexplained and [m["row"] for m in missing] == [2]


def test_nothing_known_is_null_and_never_zero():
    facts, room = bf.build(None, None, None, None, None)
    assert list(facts) == KEYS and set(map(repr, facts.values())) == {"None"}
    assert room["list"] is None and room["watch"] is None


def test_evaluation_takes_only_measured_numbers():
    ours = {"fields": 100, "docs": 9, "accepted": 80, "review": 15, "abstain": 5, "silent": 0, "critical": 0, "per100_pdf": [0, 0], "docs_bound": .28}
    summary = {"run": "r1", "frozen_at": "2026-12-28", "sets": {"dev": {"OURS": ours}, "test_scan": {"OURS": ours, "B0": ours}}}
    got = bf.evaluation(summary)
    assert [s["set"] for s in got["sets"]] == ["test_scan"]
    s = got["sets"][0]
    assert (s["accepted"], s["review"], s["abstain"], s["silent"], s["documents_limit"]) == (80, 15, 5, 0, .28)
    assert s["intervals"]["accepted"][0] < .8 < s["intervals"]["accepted"][1]
    assert bf.evaluation({**summary, "fixture": True}) is None and bf.evaluation(None) is None and bf.evaluation({"sets": {"test_scan": {}}}) is None


def test_evaluation_reads_what_the_evaluation_writes():
    from eval.report import summary
    row = lambda i, status, right=True: {"system": "OURS", "set": "test_scan", "doc_id": f"d{i // 4}", "variant": "", "pdf": f"p{i // 4}", "field": "x", "status": status,  # noqa: E731
                                         "right": right, "stated": True, "critical": True}
    rows = [row(i, "accept", i != 5) for i in range(12)] + [row(i, "review") for i in range(12, 15)] + [row(15, "abstain")]
    s = bf.evaluation({"run": "r", "sets": {"test_scan": {"OURS": summary(rows)}}})["sets"][0]
    assert (s["fields"], s["accepted"], s["review"], s["abstain"], s["silent"], s["critical"]) == (16, 12, 3, 1, 1, 1)
    assert all(0 <= low <= high <= 1 for low, high in s["intervals"].values())


def test_reading_the_list():
    text = "STATUS\r\n1.\r\nAlpha + Beta 5 mg\r\nS.O. 12 (E) Dated\r\n07.09.201 8\r\n2.\r\n Gamma 3#\r\nGSR NO. 9(E)\r\nDated 1.2.2010\r\n"
    a, b = bf.rows_of([text])
    assert (a["text"], a["ref"], a["orders"], a["note"]) == ("Alpha + Beta 5 mg", "S.O. 12 (E) Dated 07.09.2018", [["S.O. 12(E)", "2018-09-07"]], None)
    assert (b["note"], b["orders"]) == ("3", [["G.S.R. 9(E)", "2010-02-01"]])
    assert bf.orders_in("S.O. 4706 (E) Dated 07.09.2018 and 12(E) dated 1-1-2019") == [["S.O. 4706(E)", "2018-09-07"], ["S.O. 12(E)", "2019-01-01"]]


def test_a_row_is_found_under_the_number_the_list_prints():
    """The list gives entries 39 to 42 to another order than the gazette does. Our entry has the true number and keeps the printed one beside it."""
    e = event("G.S.R. 69(E)", "1991-02-11", "prohibit", "G.S.R. 69(E)|1991-02-11#39") | {"listed_as": ["G.S.R. 395(E)", "1999-05-19"]}
    x = entry("G.S.R. 69(E)", "1991-02-11", "A + B", "prohibited", "a", "b") | {"id": "G.S.R. 69(E)|1991-02-11#39"}
    assert made([e], [x], [listed(39, "A + B", "G.S.R. 395(E)", "1999-05-19")]) == ([], [], [])
    assert not made([e], [x], [listed(39, "A + B", "G.S.R. 69(E)", "1991-02-11")])[2]


def test_only_a_petition_in_the_supreme_court_is_called_waiting():
    """The room says "issued notice on a petition". A news report about interim orders for a whole year of orders is not that."""
    for d in read("work/registry/room.json")["differences"]:
        assert all(p["no"].startswith("SLP") for p in d["pending"]), d["id"]


def test_every_row_of_the_list_has_its_entry():
    room = read("work/registry/room.json")
    assert room["list"]["found"] == room["list"]["rows"] == 518 and room["list"]["missing"] == []


def test_small_readers_of_the_watch_file():
    assert bf.mentioned("S.O. 4972 to 4974 of 2018-09-25") == {(f"S.O. {n}(E)", "2018-09-25") for n in (4972, 4973, 4974)}
    assert bf.mentioned(None) == set()
    assert bf.already("for the figures ‘4607’ read ‘4707’", {"no": "S.O. 4707(E)", "text": "x"})
    assert not bf.already("for the word ‘Chloramphenicol’ read ‘Clotrimazole’", {"no": "S.O. 4489(E)", "text": "Chloramphenicol + Ofloxacin"})
    assert bf.other_medicine("A cid + Betamine", "Acid + Gammanol") and not bf.other_medicine("Parace tamol + Caffeine", "Paracetamol and Caffeine")


# ---------------------------------------------------------------- the real files
def test_the_facts_file_is_fresh():
    facts, room = bf.build(read("registry/registry.json"), read("registry/events.jsonl", True), bf.load(ROOT / "results/watch.json"), bf.load(ROOT / "results/summary.json"), bf.load(bf.LIST), bf.load(ROOT / "results/witness.json"))
    again = "Out of date. Run: python scripts/build_facts.py"
    assert json.loads(json.dumps(facts)) == read("ui/facts.json"), again
    assert json.loads(json.dumps(room)) == read("work/registry/room.json"), again


def test_the_facts_add_up():
    f, reg, events = read("ui/facts.json"), read("registry/registry.json"), read("registry/events.jsonl", True)
    assert list(f) == KEYS
    assert f["entries"] == len(reg["entries"]) == sum(f["by_status"].values()) == sum(f["by_species"].values())
    assert sum(f["lines_by_reader"].values()) == len(events) and set(f["lines_by_reader"]) == {"text-layer", "list", "court", "patram", "patram-pending", "ai-reader"}
    assert all(list(y) == ["year", "prohibit", "suspend", "restrict", "revoke", "court"] for y in f["by_year"])
    room = read("work/registry/room.json")
    assert sum(sum(v for k, v in d.items() if k != "decade") for d in room["decades"]) == len(events)
    assert f["waiting"] == sum(w["kind"] == "second" for w in room["waiting"])


def test_differences_name_their_later_source():
    f, reg = read("ui/facts.json"), {e["id"]: e for e in read("registry/registry.json")["entries"]}
    rows = {r["id"]: r for r in read("work/registry/room.json")["differences"]}
    assert f["differences"]
    for d in f["differences"]:
        assert list(d) == ["id", "no", "date", "text", "official", "ours", "since", "why", "source_title", "source_url"]
        assert d["ours"] == reg[d["id"]]["status"] and d["since"] > rows[d["id"]]["listed_date"] and d["source_url"].startswith("https://"), d["id"]
        assert any(c["source_url"] == d["source_url"] and c["status"] == "accepted" for c in reg[d["id"]]["chain"]), d["id"]


def test_the_cases_compared_with_their_sources():
    """List pages 8, 9, 14 and 33, the notice of 14 combinations of 2 June 2023, S.O. 3284(E) and S.O. 4711(E).
    The judgment of 9 January 2026 is not on disk; that case rests on data/court_events.json."""
    f = {d["no"]: d for d in read("ui/facts.json")["differences"]}
    for no in ("S.O. 4471(E)", "S.O. 4472(E)"):
        assert (f[no]["official"], f[no]["ours"], f[no]["since"]) == ("quashed", "prohibited", "2026-01-09")
        assert "Delhi High Court" in f[no]["source_title"] and "petition is pending in the Supreme Court" in f[no]["why"]
    assert (f["S.O. 3284(E)"]["official"], f["S.O. 3284(E)"]["since"]) == ("quashed", "2024-08-12") and "S.O. 4706(E)" in f["S.O. 3284(E)"]["why"]
    assert (f["S.O. 4711(E)"]["official"], f["S.O. 4711(E)"]["ours"]) == ("prohibited", "restricted") and "S.O. 815(E)" in f["S.O. 4711(E)"]["why"]
    earlier = {2394: 712, 2395: 777, 2396: 789, 2397: 869, 2398: 909, 2399: 922, 2400: 926, 2401: 930, 2402: 977, 2403: 978, 2404: 983, 2405: 1028, 2406: 4411, 2407: 4687}
    for new, old in earlier.items():
        d = f[f"S.O. {new}(E)"]
        assert (d["official"], d["ours"], d["since"]) == ("under examination", "prohibited", "2023-06-02") and f"S.O. {old}(E)" in d["why"]


# ---------------------------------------------------------------- the room
def node(code):
    if not shutil.which("node"):
        pytest.skip("node is not here")
    got = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert not got.returncode, got.stderr
    return got.stdout


def test_words_are_complete_in_both_languages():
    s = json.loads(node("import { S } from './work/registry/strings.js'; console.log(JSON.stringify(S))"))
    assert set(s["en"]) == set(s["hi"])
    holes = lambda t: sorted(re.findall(r"\{\w+\}", t))  # noqa: E731
    assert not [k for k in s["en"] if holes(s["en"][k]) != holes(s["hi"][k])]
    page, code = (ROOM / "index.html").read_text(encoding="utf-8"), (ROOM / "registry.js").read_text(encoding="utf-8")
    used = set(re.findall(r'data-t(?:-label)?="(\w+)"', page)) | set(re.findall(r"'([\w -]+)'", code))
    assert not set(re.findall(r'data-t(?:-label)?="(\w+)"', page)) - set(s["en"])
    assert not [k for k in s["en"] if k not in used and not k.startswith(("o_", "r_", "hc-", "test_"))]
    text = " ".join(s["en"].values()) + page
    assert not re.search(r"\b(safe|allowed|approved|seamless|AI-powered)\b|!(?!doctype)", text, re.I)
    assert "docs/" not in (page + code).replace("api/docs/", "")


def test_the_page_keeps_the_same_rules_as_the_app():
    csp = lambda p: re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', p.read_text(encoding="utf-8"))[1]  # noqa: E731
    page = (ROOM / "index.html").read_text(encoding="utf-8")
    assert csp(ROOM / "index.html") == csp(ROOT / "app/index.html")
    assert "style=" not in page and not re.search(r"<script(?![^>]*src=)", page) and not re.search(r'(?:src|href)="(?:https?:)?//', page)


def test_csv_is_the_table_the_server_sends():
    from rokpatra.bulk import registry_csv
    ours = node("import { readFileSync } from 'node:fs'; import { toCsv } from './work/registry/export.js';"
                "process.stdout.write(JSON.stringify(toCsv(JSON.parse(readFileSync('app/registry.json', 'utf8')))))")
    assert json.loads(ours) == registry_csv(read("app/registry.json")).decode("utf-8")


def test_a_cell_cannot_run_as_a_formula():
    got = json.loads(node("""import { cell } from './work/registry/export.js';
        console.log(JSON.stringify(['=1+1', '+1', '-1', '@x', '\\tx', 'a,b', 'a"b', 'x\\ny', null, 0, 'S.O. 1(E)'].map(cell)))"""))
    assert got == ["'=1+1", "'+1", "'-1", "'@x", "'\tx", '"a,b"', '"a""b"', '"x\ny"', "", "0", "S.O. 1(E)"]


def test_an_order_is_found_in_any_spelling():
    got = json.loads(node("""import { findOrders } from './work/registry/export.js';
        const E = ['S.O. 44(E)|1', 'S.O. 44(E)|1#2', 'G.S.R. 44(E)|1', 'S.O. 4471(E)|2'].map(id => ({ id, no: id.split('|')[0] }));
        console.log(JSON.stringify(['so 44', 'S.O.44 (E)', 'gsr 44e', '44', 'S.O. 44(E)|1#2', '447', '', null, '<b>', '44(E)|1', 'x'.repeat(9999)].map(t => findOrders(E, t).length)))"""))
    assert got == [2, 2, 1, 3, 1, 0, 0, 0, 0, 0, 0]
    chain = json.loads(node("""import { readFileSync } from 'node:fs'; import { findOrders } from './work/registry/export.js';
        const E = JSON.parse(readFileSync('app/registry.json', 'utf8')).entries;
        console.log(JSON.stringify(['S.O. 815(E)', 'S.O. 4711(E)', '10098'].map(t => findOrders(E, t).map(e => e.no))))"""))
    assert chain == [["S.O. 4711(E)"], ["S.O. 4711(E)"], []], "a number of 2016 finds the order that took its place, a court case number does not"
