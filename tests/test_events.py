"""pytest tests/test_events.py     status on a day: invented histories, then the real ones in registry/."""
import json
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.events import EFFECT, WHAT, make_key, status_on  # noqa: E402
from rokpatra.lookup import entry_status  # noqa: E402

EVENTS = [json.loads(x) for x in (ROOT / "registry/events.jsonl").read_text(encoding="utf-8").splitlines()]
REG = json.loads((ROOT / "registry/registry.json").read_text(encoding="utf-8"))
ENTRY = {e["id"]: e for e in REG["entries"]}
K = "S.O. 10(E)|2018-01-01"


def ev(action, date, key=K, **x):
    return {"event_id": f"{action} {date}", "date": date, "notification_no": "S.O. 10(E)", "action": action, "subjects": [{"key": key}], "status": "accepted"} | x


# ---- invented histories
def test_before_the_order_there_is_no_status():
    r = status_on(K, "2017-12-31", [ev("prohibit", "2018-01-01")])
    assert (r["status"], r["since"], r["chain"]) == (None, None, [])


def test_the_order_counts_from_its_own_day():
    assert status_on(K, "2018-01-01", [ev("prohibit", "2018-01-01")])["status"] == "prohibited"


def test_effective_day_wins_over_the_printed_day():
    e = [ev("restrict", "2018-04-27", effective="2018-07-01")]
    assert status_on(K, "2018-06-30", e)["status"] is None
    assert status_on(K, "2018-07-01", e) | {"chain": 0} == {"status": "restricted", "since": "2018-07-01", "chain": 0, "open_questions": []}


def test_ban_withdrawn_restored_in_any_input_order():
    e = [ev("restore", "2026-01-09"), ev("prohibit", "2018-01-01"), ev("quash", "2019-04-12")]
    assert [status_on(K, d, e)["status"] for d in ("2018-06-01", "2020-01-01", "2026-01-09")] == ["prohibited", "allowed_again", "prohibited"]
    assert status_on(K, "2026-12-01", e)["since"] == "2026-01-09"


def test_a_change_of_wording_keeps_status_and_since():
    r = status_on(K, "2020-01-01", [ev("prohibit", "2018-01-01"), ev("amend", "2019-01-01"), ev("notice", "2019-06-01")])
    assert (r["status"], r["since"], len(r["chain"])) == ("prohibited", "2018-01-01", 3)


def test_an_event_on_the_whole_order_reaches_each_item_but_not_other_items():
    e = [ev("prohibit", "2018-01-01", K + "#1"), ev("prohibit", "2018-01-01", K + "#2"), ev("revoke", "2019-01-01", K + "#2")]
    assert status_on(K + "#1", "2020-01-01", e)["status"] == "prohibited"
    assert status_on(K + "#2", "2020-01-01", e)["status"] == "allowed_again"
    assert status_on(K + "#1", "2020-01-01", e + [ev("stay", "2019-06-01")])["status"] == "stayed"
    assert status_on(K + "#12", "2020-01-01", e)["status"] is None


def test_same_number_in_another_year_is_another_order():
    assert make_key("S.O. 4595(E)", "2018-09-07") != make_key("S.O. 4595(E)", "2026-08-18")
    assert status_on("S.O. 10(E)|2026-01-01", "2026-12-01", [ev("prohibit", "2018-01-01")])["status"] is None


def test_unclear_gives_unknown_with_its_question_and_a_review_says_so():
    r = status_on(K, "2024-01-01", [ev("prohibit", "2018-01-01", status="review"), ev("unclear", "2020-01-01", open_question="What did the court decide?")])
    assert r["status"] == "unknown" and "What did the court decide?" in r["open_questions"]
    assert any("waits for a second reading" in q for q in r["open_questions"])


def test_a_later_clear_order_answers_an_old_question():
    e = [ev("prohibit", "2018-01-01"), ev("unclear", "2019-01-01", open_question="Pending?"), ev("restore", "2020-01-01")]
    assert status_on(K, "2019-06-01", e)["open_questions"] == ["Pending?"]
    assert status_on(K, "2021-01-01", e) | {"chain": 0} == {"status": "prohibited", "since": "2020-01-01", "chain": 0, "open_questions": []}


def test_a_correction_can_end_one_wording_and_start_another():
    """S.O. 4973(E): for chloramphenicol read clotrimazole. One event, and each item has its own effect."""
    e = [ev("prohibit", "2018-09-07", K + "#1") | {"subjects": [{"key": K + "#1", "effect": "unknown"}, {"key": K + "#2"}]},
         ev("correct", "2018-09-25") | {"subjects": [{"key": K + "#1", "effect": "prohibited"}, {"key": K + "#2", "effect": "unknown"}]}]
    assert [status_on(K + "#1", d, e)["status"] for d in ("2018-09-06", "2018-09-07", "2018-09-24", "2018-09-25")] == [None, "unknown", "unknown", "prohibited"]
    assert [status_on(K + "#2", d, e)["status"] for d in ("2018-09-06", "2018-09-07", "2018-09-24", "2018-09-25")] == [None, "prohibited", "prohibited", "unknown"]
    assert status_on(K + "#1", "2020-01-01", e)["since"] == "2018-09-25"
    assert status_on(K, "2020-01-01", [ev("prohibit", "2018-01-01"), ev("correct", "2018-02-01")])["status"] == "prohibited"      # without its own effect a correction changes nothing


def test_the_first_day_of_an_order_does_not_end_a_stay_that_came_before_it():
    e = [ev("restrict", "2018-04-27", effective="2018-09-01"), ev("amend", "2018-06-29"), ev("stay", "2018-08-31"), ev("quash", "2018-12-14")]
    assert [status_on(K, d, e)["status"] for d in ("2018-07-15", "2018-08-30", "2018-08-31", "2018-09-01", "2018-12-13", "2018-12-14")] == [None, None, "stayed", "stayed", "stayed", "allowed_again"]
    assert status_on(K, "2018-10-01", e)["since"] == "2018-08-31"
    fresh = [ev("prohibit", "2018-01-01"), ev("stay", "2018-02-01"), ev("prohibit", "2018-03-01", event_id="new order")]                       # an order printed after the stay counts
    assert status_on(K, "2018-03-01", fresh)["status"] == "prohibited"


# ---- the real registry
@pytest.mark.parametrize("key, day, status", [
    ("S.O. 4616(E)|2018-09-07", "2018-10-01", "prohibited"), ("S.O. 4616(E)|2018-09-07", "2019-02-05", "allowed_again"),
    ("S.O. 4471(E)|2018-09-07", "2020-06-01", "allowed_again"), ("S.O. 4471(E)|2018-09-07", "2026-01-09", "prohibited"),
    ("S.O. 4472(E)|2018-09-07", "2026-01-08", "allowed_again"), ("S.O. 4472(E)|2018-09-07", "2026-12-04", "prohibited"),
    ("S.O. 4711(E)|2018-09-07", "2026-12-04", "restricted"),
    ("G.S.R. 379(E)|2013-06-18", "2013-07-01", "suspended"), ("G.S.R. 379(E)|2013-06-18", "2013-07-31", "allowed_again"),
    ("G.S.R. 378(E)|2013-06-18", "2013-12-31", "suspended"), ("G.S.R. 378(E)|2013-06-18", "2014-02-13", "allowed_again"),
    ("G.S.R. 82(E)|2011-02-10#1", "2026-12-04", "prohibited"), ("G.S.R. 82(E)|2011-02-10#3", "2026-12-04", "stayed"),
    ("S.O. 6091(E)|2025-12-29", "2025-12-28", None), ("S.O. 6091(E)|2025-12-29", "2025-12-29", "prohibited"),
    ("S.O. 3284(E)|2024-08-12", "2026-12-04", "prohibited"),
    ("G.S.R. 411(E)|2018-04-27", "2018-07-01", None), ("G.S.R. 411(E)|2018-04-27", "2018-08-30", None), ("G.S.R. 411(E)|2018-04-27", "2018-08-31", "stayed"),
    ("G.S.R. 411(E)|2018-04-27", "2018-09-01", "stayed"), ("G.S.R. 411(E)|2018-04-27", "2018-12-13", "stayed"), ("G.S.R. 411(E)|2018-04-27", "2018-12-14", "allowed_again"),
    ("S.O. 4489(E)|2018-09-07#1", "2016-03-10", "prohibited"), ("S.O. 4489(E)|2018-09-07#1", "2018-09-06", "allowed_again"), ("S.O. 4489(E)|2018-09-07#1", "2018-09-24", "unknown"),
    ("S.O. 4489(E)|2018-09-07#1", "2018-09-25", "prohibited"), ("S.O. 4489(E)|2018-09-07#2", "2018-09-06", None), ("S.O. 4489(E)|2018-09-07#2", "2018-09-24", "prohibited"),
    ("S.O. 4489(E)|2018-09-07#2", "2018-09-25", "unknown"), ("S.O. 4667(E)|2018-09-07", "2026-12-04", "prohibited"), ("S.O. 4707(E)|2018-09-07", "2026-12-04", "restricted"),
    ("G.S.R. 432(E)|2012-06-07#91", "2012-06-07", "prohibited"), ("G.S.R. 433(E)|2012-06-07", "2012-06-07", "prohibited"), ("G.S.R. 884(E)|2009-12-11", "2009-12-10", None),
    ("S.O. 1352(E)|2018-03-23", "2018-03-23", "prohibited"), ("G.S.R. 1074(E)|2018-10-30", "2018-10-29", None), ("G.S.R. 558(E)|2015-07-17", "2026-12-04", "restricted"),
    ("G.S.R. 411(E)|2018-04-27", "2026-12-04", "unknown"), ("G.S.R. 498(E)|2014-07-11", "2026-12-04", "unknown"),
    ("S.O. 4379(E)|2018-09-07", "2026-12-04", "unknown"), ("S.O. 4429(E)|2018-09-07", "2026-12-04", "unknown"), ("S.O. 4479(E)|2018-09-07", "2026-12-04", "unknown"),
])
def test_known_histories(key, day, status):
    assert status_on(key, day, EVENTS)["status"] == status


def test_registry_is_what_the_events_say():
    for key, e in ENTRY.items():
        r = status_on(key, REG["covers_until"], EVENTS)
        assert (r["status"], r["since"]) == (e["status"], e["status_since"]), key


def test_lookup_reads_the_same_status_on_every_day_something_changed():
    """lookup.py and app/engine.js have no events, only the printed chain. Both ways must agree on each day and on the day before."""
    for key, e in ENTRY.items():
        mine = [x for x in EVENTS if any(s["key"] in (key, key.split("#")[0]) for s in x["subjects"])]
        for day in {x["date"] for x in mine} | {x["effective"] for x in mine}:
            for d in (day, str(date.fromisoformat(day) - timedelta(days=1))):
                r = status_on(key, d, mine)
                assert entry_status(e, d) == (r["status"], r["since"]), (key, d)


def test_the_corrections_of_25_september_2018():
    """S.O. 4972(E), 4973(E) and 4974(E): each stands in the chain of the order it corrects, and the corrected words are the ones we search."""
    words = {k: [s["what"] for s in ENTRY[k]["chain"] if s["date"] == "2018-09-25"] for k in ("S.O. 4707(E)|2018-09-07", "S.O. 4667(E)|2018-09-07", "S.O. 4489(E)|2018-09-07#1", "S.O. 4489(E)|2018-09-07#2")}
    assert [len(v) for v in words.values()] == [1, 1, 1, 1] and all(n in v[0] for n, v in zip(("4972", "4974", "4973", "4973"), words.values()))
    assert "dimethicone" in [i["name"] for i in ENTRY["S.O. 4667(E)|2018-09-07"]["ingredients"]] and "Dimethicone" in ENTRY["S.O. 4667(E)|2018-09-07"]["text"]
    one, two = ENTRY["S.O. 4489(E)|2018-09-07#1"], ENTRY["S.O. 4489(E)|2018-09-07#2"]
    assert [i["name"] for i in one["ingredients"]][0] == "clotrimazole" and [i["name"] for i in two["ingredients"]][0] == "chloramphenicol"
    assert one["chain"][0]["no"] == "S.O. 826(E)" and all(s["no"] != "S.O. 826(E)" for s in two["chain"])


def test_import_orders_say_import():
    """Section 10A stops import only. The word has to be in the line and in the condition, and the order of section 26A stands apart."""
    for k in ("G.S.R. 48(E)|1984-01-31", "G.S.R. 303(E)|1991-06-07", "G.S.R. 498(E)|1998-08-14#8", "G.S.R. 498(E)|1998-08-14#9", "G.S.R. 390(E)|2018-04-24", "G.S.R. 433(E)|2012-06-07",
              "G.S.R. 884(E)|2009-12-11", "G.S.R. 1074(E)|2018-10-30"):
        assert ENTRY[k]["chain"][0]["what"].endswith(": import only") and ENTRY[k]["condition_text"] == "Import only, under section 10A." and ENTRY[k]["match"] == "class", k
    for k in ("G.S.R. 432(E)|2012-06-07#91", "G.S.R. 885(E)|2009-12-11", "S.O. 1352(E)|2018-03-23"):
        assert "import only" not in ENTRY[k]["chain"][0]["what"] and ENTRY[k]["match"] == "contains", k


def test_import_orders_read_once_say_so():
    """The older additions to the import table were read by one AI reader from the page. The entry has to say that a second reading is open."""
    for k in ("G.S.R. 48(E)|1984-01-31", "G.S.R. 303(E)|1991-06-07", "G.S.R. 498(E)|1998-08-14#8", "G.S.R. 498(E)|1998-08-14#9"):
        assert ENTRY[k]["chain"][0]["status"] == "review" and any("read once and waits for a second reading" in q for q in ENTRY[k]["open_questions"]), k


def test_the_notes_on_page_33_of_the_2021_list():
    """CDSCO, list with the status of 22 November 2021: note 4 names four orders, note 5 gives the day of each judgment. Every event from that page has its address, page and file."""
    of = {e["event_id"]: e for e in EVENTS}
    four = {k for i in ("sc-2019-02-14", "sc-2019-02-14-two") for k in (s["key"] for s in of[i]["subjects"])}
    assert four == {f"S.O. {n}(E)|2018-09-07" for n in (4411, 4532, 4687, 4689)} and all(ENTRY[k]["status_since"] == "2019-02-14" for k in four)
    days = {"S.O. 4379(E)": "2019-03-13", "S.O. 4429(E)": "2019-02-18", "S.O. 4471(E)": "2019-02-13", "S.O. 4472(E)": "2019-02-13", "S.O. 4479(E)": "2019-02-22"}
    for no, day in days.items():
        assert [s["date"] for s in ENTRY[f"{no}|2018-09-07"]["chain"] if s["what"] == "Quashed by the Delhi High Court"] == [day], no
    from_list = [e for e in EVENTS if "status as on 22 November 2021" in e["source"]["title"]]
    assert len(from_list) == 7 and all(e["source"]["page"] == 33 and e["source"]["file"] and e["source"]["sha256"] for e in from_list)


# ---- the old orders, each compared with its own gazette page -----------------------------------------------------------------
OLD = {int(re.match(r"\d+", k.split("#")[1])[0]): e for k, e in ENTRY.items() if e["date"] < "2009" and "#" in k and "G.S.R. 498(E)" not in k and "G.S.R. 48(E)" not in k and "G.S.R. 303(E)" not in k}


def test_rows_1_to_78_rest_on_their_own_page():
    """73 of the 78 rows were read on the page of the order itself, by an AI reader from the page picture. For five we hold no page, and the entry says "list"."""
    assert set(range(1, 79)) == set(OLD)
    own = {n: next(c for c in reversed(e["chain"]) if c["no"] == e["no"]) for n, e in OLD.items()}
    assert {n for n, c in own.items() if c["read_by"] == "cdsco-list"} == {26, 44, 45, 54, 61}
    assert all(c["read_by"] == "ai-reader" and "LIST_OF_DRUGS" not in c["source_url"] and c["page"] for n, c in own.items() if n not in (26, 44, 45, 54, 61))
    files = {e["notification_no"]: e["source"] for e in EVENTS if e["read_by"] == "ai-reader"}
    assert len(files) >= 25 and all(s["file"] and s["sha256"] and s["url"].startswith("https://cdsco.gov.in/") for s in files.values())


def test_a_list_only_entry_has_no_page_of_its_own_in_our_folder():
    """An entry may rest on CDSCO's list only as long as the gazette page of that order is not one of ours."""
    listed = {(e["no"], e["date"]) for e in REG["entries"] if all(c["read_by"] in ("cdsco-list", "court-record") for c in e["chain"] if c["no"] == e["no"])}
    assert {no for no, day in listed if day < "2010"} == {"G.S.R. 863(E)", "G.S.R. 612(E)", "G.S.R. 405(E)", "G.S.R. 444(E)"}
    assert {no for no, day in listed if day > "2010"} == {f"S.O. {n}(E)" for n in range(2394, 2408)}
    docs = json.loads((ROOT / "data/registry_docs.json").read_text(encoding="utf-8"))
    titles = " ".join(p.read_text(encoding="utf-8") for p in (ROOT / "data").glob("manifest*.csv"))
    assert not {no for no, _ in listed} & {d["listed_as"]["notification_no"] for d in docs} and not any(no in titles for no, _ in listed)


def test_entries_39_to_42_are_of_1991():
    """CDSCO's list cites G.S.R. 395(E) of 1999 for them. That order prints entry 38 only; the four stand on page 2 of G.S.R. 69(E)."""
    assert [k for k in ENTRY if k.startswith("G.S.R. 395(E)|")] == []
    for n in (39, 40, 41, 42):
        e = ENTRY[f"G.S.R. 69(E)|1991-02-11#{n}"]
        assert e["status_since"] == "1991-02-11" and e["chain"][0]["page"] == 2 and any("prints G.S.R. 395(E) of 19 May 1999 for this entry" in q for q in e["open_questions"]), n
    assert {tuple(e["listed_as"]) for e in EVENTS if e.get("listed_as") and e["notification_no"] == "G.S.R. 69(E)"} == {("G.S.R. 395(E)", "1999-05-19")}


def test_entry_38_has_its_three_wordings():
    chain = OLD[38]["chain"]
    assert [(c["date"], c["no"]) for c in chain] == [("1991-02-11", "G.S.R. 69(E)"), ("1999-05-19", "G.S.R. 395(E)"), ("2002-09-01", "G.S.R. 603(E)")]
    assert "except for preparations containing metoclopramide and aspirin/paracetamol" in chain[0]["what"] and chain[2]["what"].endswith("printed on 2001-08-24")


def test_an_order_that_starts_later_says_so():
    """The list gives the day of the order. The orders themselves name the day from which the ban holds."""
    start = {62: "1998-01-01", 63: "2001-01-01", 64: "2000-09-01", 65: "2000-09-01", **{n: "2002-01-01" for n in range(66, 74)}}
    for n, day in start.items():
        e = OLD[n]
        assert (e["status_since"], e["chain"][0]["date"]) == (day, day) and e["chain"][0]["what"].endswith(f"printed on {e['date']}"), n
        assert status_on(e["id"], str(date.fromisoformat(day) - timedelta(days=1)), EVENTS)["status"] is None, n
    for n in (74, 75):
        assert OLD[n]["status_since"] == "2003-03-05" and any("sale and distribution only on 1 April 2003" in q for q in OLD[n]["open_questions"])


def test_the_orders_for_human_use_say_so():
    """Rows 63 to 78 are printed "for human use". CDSCO's list leaves the words out for most of them."""
    assert {n for n, e in OLD.items() if e["species"] == "human"} == set(range(63, 79)) and {e["species"] for n, e in OLD.items() if n < 63} == {"both"}


def test_two_days_that_the_list_prints_wrong():
    assert OLD[78]["id"] == "G.S.R. 510(E)|2005-07-25#78" and OLD[54]["id"] == "G.S.R. 405(E)|1999-06-03#54"
    assert any("CDSCO's list prints 28 July 2005" in q for q in OLD[78]["open_questions"]) and any("CDSCO's list prints 3 June 1996" in q for q in OLD[54]["open_questions"])


def test_a_rewritten_entry_keeps_its_older_orders():
    """The list names only the last order of an entry. Its ban is as old as the order that first made it, unless that order left this very thing out."""
    first = {13: "1983-07-23", 14: "1983-07-23", 15: "1988-11-03", 16: "1983-07-23", 29: "1990-12-26", 36: "1991-02-11", 38: "1991-02-11", 54: "1999-06-03"}
    for n, day in first.items():
        assert OLD[n]["status_since"] == day and len(OLD[n]["chain"]) > 1, n
    assert status_on(OLD[15]["id"], "1985-01-01", EVENTS)["status"] == "unknown" and status_on(OLD[54]["id"], "1997-01-01", EVENTS)["status"] == "unknown"
    assert [c["no"] for c in OLD[14]["chain"]] == ["G.S.R. 578(E)", "G.S.R. 1057(E)", "G.S.R. 738(E)", "G.S.R. 255(E)"]


def test_the_orders_of_2016_come_from_their_own_gazette():
    """344 orders of 10 March 2016 were known only from a list of 2018. Now each line has the page of the gazette that prints the order."""
    of = [e for e in EVENTS if e["date"] == "2016-03-10" and (e["notification_no"] or "").startswith("S.O.") and 705 <= int(e["notification_no"][5:-3]) <= 1048]
    assert len({e["notification_no"] for e in of}) == 344 and {e["read_by"] for e in of} == {"text-layer"} and all(e["source"]["page"] for e in of)
    for no, second in (("S.O. 881(E)", "S.O. 4543(E)|2018-09-07"), ("S.O. 1009(E)", "S.O. 4663(E)|2018-09-07")):
        assert any(q.startswith(f"{no} of 2016, the order this one replaces, names another combination") for q in ENTRY[second]["open_questions"]), no
        assert ENTRY[second + "#2"]["chain"][0]["no"] == no and all(c["no"] != no for c in ENTRY[second]["chain"])


def test_the_day_on_the_order_and_the_day_of_the_issue():
    """156 orders of 2024 and 16 of 2026 were printed days after their date. The first day stays the date of the order; the title and a line on the entry name the issue."""
    for a, b, day, issue, online in ((3285, 3440, "2024-08-02", "12 August 2024", "21 August 2024"), (3068, 3083, "2026-06-11", "15 June 2026", "19 June 2026")):
        batch = [e for e in REG["entries"] if e["date"] == day and a <= int(e["no"][5:-3]) <= b]
        assert len({e["no"] for e in batch}) == b - a + 1
        for e in batch:
            own = next(c for c in e["chain"] if c["no"] == e["no"])
            assert own["date"] == day and issue in own["source_title"], e["id"]
            assert any(f"gazette issue of {issue}, which went online on {online}" in q for q in e["open_questions"]), e["id"]


def test_the_interim_orders_of_the_delhi_high_court():
    """News reports say that stock already in the trade may still be sold. The entry has to tell, and has to say that it is a news report."""
    for no, day, court in (("S.O. 2394(E)", "2023-06-02", "2023-06-28"), ("S.O. 3285(E)", "2024-08-02", "2024-08-29")):
        e = ENTRY[f"{no}|{day}"]
        step = next(c for c in e["chain"] if c["date"] == court)
        assert "as news reports say" in step["what"] and step["source_title"].startswith("News report") and step["status"] == "review" and e["status"] == "prohibited"
        assert len([q for q in e["open_questions"] if "28 June 2023 and 29 August 2024" in q]) == 1
    for key, court in (("S.O. 1717(E)|2025-04-15", "2025-04-24"), ("S.O. 4595(E)|2026-08-18", "2026-09-18")):
        step = next(c for c in ENTRY[key]["chain"] if c["date"] == court)
        assert "protects Glenmark's stock" in step["what"] and "delhihighcourt.nic.in" in step["source_url"] and step["status"] == "accepted" and ENTRY[key]["status_since"] == key.split("|")[1]


def test_a_field_added_by_hand_is_on_the_record():
    """data/field_fixes.json adds words that the code could not read. The line of the order says which, and who read them."""
    fixes = json.loads((ROOT / "data/field_fixes.json").read_text(encoding="utf-8"))
    noted = [e for e in EVENTS if "data/field_fixes.json" in (e["note"] or "")]
    assert fixes and noted and all("by an AI reader" in e["note"] for e in noted)


def test_no_line_leans_on_our_notes():
    """A reader cannot open our research notes, so no source title, note or open question may point to them."""
    for e in EVENTS:
        assert "research notes" not in " ".join(filter(None, (e["source"]["title"], e["note"], e["open_question"]))), e["event_id"]


def test_event_lines_follow_the_contract():
    ids = Counter(e["event_id"] for e in EVENTS)
    assert [i for i, n in ids.items() if n > 1] == []
    for e in EVENTS:
        assert {"event_id", "date", "effective", "notification_no", "action", "subjects", "acts_on", "source", "read_by", "status", "note"} <= set(e)
        assert e["action"] in EFFECT and set(WHAT) == set(EFFECT) and e["status"] in ("accepted", "review")
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", e["date"]) and {"title", "url", "file", "page", "sha256"} <= set(e["source"])
        assert e["read_by"] in ("text-layer", "patram", "patram-pending", "cdsco-list", "court-record", "ai-reader")
        assert e["source"]["url"].startswith("http"), e["event_id"]
        assert not (e["read_by"] == "patram-pending" and e["status"] == "accepted"), e["event_id"]


def test_registry_shape():
    assert set(REG) == {"built_on", "covers_until", "sources_count", "entries", "aliases"}
    fields = {"id", "no", "date", "action", "text", "ingredients", "match", "form", "species", "age_below", "condition_text", "status", "status_since", "chain",
              "open_questions", "proof"}
    for e in REG["entries"]:
        assert fields <= set(e) <= fields | {"animals", "condition_fields", "by_use"}, e["id"]
        assert e["id"].split("#")[0] == f"{e['no']}|{e['date']}"
        assert e["action"] in ("prohibit", "suspend", "restrict") and e["match"] in ("exact", "contains", "contains_with_other", "class")
        assert e["status"] in ("prohibited", "suspended", "restricted", "allowed_again", "stayed", "unknown") and e["species"] in ("human", "animal", "both")
        assert e["chain"] and all(set(c) == {"date", "what", "no", "source_title", "source_url", "page", "read_by", "status"} for c in e["chain"])
        assert e["ingredients"] or e["match"] == "class", e["id"]
        assert e["status"] != "unknown" or e["open_questions"], e["id"]


def test_batch_gazettes_have_no_gap():
    have = {(e["no"], e["date"]) for e in REG["entries"]}
    for a, b, day in ((4379, 4712, "2018-09-07"), (180, 259, "2019-01-11"), (3285, 3440, "2024-08-02"), (3068, 3083, "2026-06-11"), (2394, 2407, "2023-06-02")):
        assert [n for n in range(a, b + 1) if (f"S.O. {n}(E)", day) not in have] == []


def test_proof_images_exist_and_are_small():
    imgs = {e["proof"]["img"] for e in REG["entries"]} - {None}
    assert len(imgs) >= 25
    for i in imgs:
        assert (ROOT / "app" / i).stat().st_size < 60_000, i
