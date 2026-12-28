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


def test_event_lines_follow_the_contract():
    ids = Counter(e["event_id"] for e in EVENTS)
    assert [i for i, n in ids.items() if n > 1] == []
    for e in EVENTS:
        assert {"event_id", "date", "effective", "notification_no", "action", "subjects", "acts_on", "source", "read_by", "status", "note"} <= set(e)
        assert e["action"] in EFFECT and set(WHAT) == set(EFFECT) and e["status"] in ("accepted", "review")
        assert re.fullmatch(r"\d{4}-\d\d-\d\d", e["date"]) and {"title", "url", "file", "page", "sha256"} <= set(e["source"])
        assert e["read_by"] in ("text-layer", "patram", "patram-pending", "cdsco-list", "court-record")
        assert e["source"]["url"].startswith("http"), e["event_id"]
        assert not (e["read_by"] == "patram-pending" and e["status"] == "accepted"), e["event_id"]


def test_registry_shape():
    assert set(REG) == {"built_on", "covers_until", "sources_count", "entries", "aliases"}
    fields = {"id", "no", "date", "action", "text", "ingredients", "match", "form", "species", "age_below", "condition_text", "status", "status_since", "chain",
              "open_questions", "proof"}
    for e in REG["entries"]:
        assert set(e) == fields, e["id"]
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
