"""The words that every order prints, typed as they stand into the check and the question page. A person who copies them from the Gazette must be led to that order.
The twin is tests/app/printed.test.mjs, with the same numbers."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.bulk import Lookup  # noqa: E402
from rokpatra.lookup import check  # noqa: E402
from rokpatra.search import ask  # noqa: E402

REAL = json.loads((ROOT / "app/registry.json").read_text(encoding="utf-8"))
PAGES = json.loads((ROOT / "work/ask/passages.json").read_text(encoding="utf-8"))
# How many entries of the other kinds name themselves. They print groups, exceptions and uses, which a person has to judge. These numbers may only go up.
FLOOR = {"contains": {"check": 74, "ask": 81}, "class": {"check": 14, "ask": 21}, "contains_with_other": {"check": 0, "ask": 7}}
DOORS = {"check": lambda text: [m["id"] for m in check(text, REAL)["matches"]], "ask": lambda text: [r["id"] for r in ask(text, REAL, PAGES)["rows"]]}


@pytest.mark.parametrize("door", DOORS)
def test_the_printed_words_of_an_order_name_that_order(door):
    lost = {}
    for e in REAL["entries"]:
        if e["id"] not in DOORS[door](e["text"]):
            lost.setdefault(e["match"], []).append(e["id"])
    assert lost.pop("exact", []) == []
    for kind, floor in FLOOR.items():
        named = sum(e["match"] == kind for e in REAL["entries"]) - len(lost.get(kind, []))
        assert named >= floor[door], f"{kind}: {named} name their order, not among them: {lost[kind]}"


def test_a_stock_list_reads_the_printed_words_like_the_check():
    stock = Lookup(REAL)
    for e in REAL["entries"]:
        if e["match"] == "exact":
            assert stock.check(e["text"]) == check(e["text"], REAL), e["id"]


def test_a_stock_list_reads_the_words_around_the_drugs_like_the_check():
    stock = Lookup(REAL)
    lines = [c["query"] for c in json.loads((ROOT / "data/lookup_cases.json").read_text(encoding="utf-8"))["cases"] if c["id"].startswith("order-words-")]
    assert len(lines) > 80
    for text in lines:
        assert stock.check(text) == check(text, REAL), text
