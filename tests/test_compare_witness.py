"""Patram's second look at the registry's orders: the saved numbers come out of the saved answers again, and the counting is right."""
import json
from pathlib import Path

import pytest

from rokpatra.normalise import norm
from scripts import compare_witness as cw

ROOT = Path(__file__).resolve().parents[1]
SAVED = json.loads((ROOT / "results/witness.json").read_text(encoding="utf-8"))


def test_the_saved_file_comes_out_of_the_saved_answers_again():
    assert json.loads(json.dumps(cw.compare(), ensure_ascii=False)) == SAVED


def test_no_order_of_the_test_is_among_these():
    gold = [json.loads(line)["fields"] for line in (ROOT / "data/gold.jsonl").read_text(encoding="utf-8").splitlines()]
    kept_apart = {(norm("notification_no", g["notification_no"]), g["order_date"]) for g in gold}
    here = {(norm("notification_no", d["listed_as"]["notification_no"]), d["listed_as"]["date"])
            for d in json.loads((ROOT / "data/witness_docs.json").read_text(encoding="utf-8"))["docs"]}
    assert len(kept_apart) > 50 and len(here) == SAVED["asked"] and not kept_apart & here


@pytest.mark.parametrize("part", [SAVED, SAVED["old_orders"]], ids=["text", "old"])
def test_the_counts_add_up(part):
    n = part["answers"]
    for name in n["all"]:
        assert n["all"][name] == sum(n[f][name] for f in cw.FIELDS)
    a = n["all"]
    assert a["accepted"] + a["held"] == a["compared"] and a["accepted_other"] <= a["accepted"] and a["held_same"] <= a["held"]
    assert part["asked"] == part["read"] + part["not_read"] == sum(part[g] for g in cw.GROUPS)


def test_what_counts_as_accepted_another_value_and_caution():
    row = lambda accepted, first_same, same: dict(accepted=accepted, first_same=first_same, same=same)
    n = cw.count_answers([{"action": row(True, True, True), "drugs": row(True, False, False)},
                          {"action": row(False, True, True), "drugs": row(False, False, False)}, {}])
    assert n["all"] == dict(compared=4, patram_other=2, accepted=2, accepted_other=1, held=2, held_same=1)
    assert n["drugs"] == dict(compared=2, patram_other=2, accepted=1, accepted_other=1, held=1, held_same=0)
    assert n["order_date"]["compared"] == 0


def test_an_order_filed_under_a_wrong_day_is_found_by_its_number():
    by_order = {("G.S.R. 578(E)", "1983-07-23"): ["line"], ("S.O. 1(E)", "2018-01-02"): ["a"], ("S.O. 1(E)", "2018-03-04"): ["b"]}
    assert cw.lines_of({"notification_no": "G.S.R. 578(E)", "date": "1983-09-23"}, by_order) == \
        (["line"], {"notification_no": "G.S.R. 578(E)", "date": "1983-07-23", "filed_under": "1983-09-23"})
    for listed in ({"notification_no": "S.O. 1(E)", "date": "2018-05-05"}, {"notification_no": "G.S.R. 578(E)", "date": "1984-07-23"}):      # two days, or another year: no guess
        assert cw.lines_of(listed, by_order) == ([], listed)


def test_the_readme_gives_the_counted_numbers():
    text = (ROOT / "README.md").read_text(encoding="utf-8").split("<!-- witness:start -->")[1].split("<!-- witness:end -->")[0]
    a, drugs, old = SAVED["answers"]["all"], SAVED["answers"]["drugs"], SAVED["old_orders"]
    n = lambda v: f"{v:,}"
    for words in (f"{SAVED['read']} more orders", f"Of {n(a['compared'])} answers the checks accepted {n(a['accepted'])}, and none of them differs",
                  f"held back {n(a['held'])}: {a['held'] - a['held_same']} did differ, {a['held_same']} were the same",
                  f"{drugs['accepted']} of {drugs['compared']} were accepted",
                  f"On {old['read']} old orders that exist only as pictures, {old['answers']['all']['accepted_other']} of {old['answers']['all']['accepted']} accepted"):
        assert words in text, words
    assert a["accepted_other"] == 0 and a["patram_other"] == a["held"] - a["held_same"]
    assert {f for f in cw.FIELDS if old["answers"][f]["accepted_other"]} == {"action"}
