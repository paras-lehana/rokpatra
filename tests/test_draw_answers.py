"""The picture with one mark for every answer shows what the tables say."""
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from scripts import draw_answers as d

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def marks():
    return d.answers()


def test_the_marks_and_the_tables_agree(marks):
    assert d.problems(marks, SUMMARY) == []
    moved = {**marks, "ours": [marks["ours"][0].replace(".", "x", 1), *marks["ours"][1:]]}
    assert len(d.problems(moved, SUMMARY)) == 1


def test_the_saved_picture_is_up_to_date(marks):
    assert json.loads((ROOT / "results/answers.json").read_text(encoding="utf-8")) == marks
    assert (ROOT / "results/answers.svg").read_text(encoding="utf-8") == d.svg(marks)


def test_one_mark_for_every_answer(marks):
    tree = ElementTree.fromstring(d.svg(marks))
    ns = "{http://www.w3.org/2000/svg}"
    n = {name: d.count(marks[name]) for name in ("alone", "ours")}
    assert len(tree.findall(f"{ns}circle")) == sum(x["accepted"] - x["silent"] for x in n.values())
    assert sum(p.get("stroke") == d.RED for p in tree.findall(f"{ns}path")) == sum(x["silent"] for x in n.values())
    assert sum(p.get("fill") == d.AMBER for p in tree.findall(f"{ns}path")) == sum(x["person"] for x in n.values())
