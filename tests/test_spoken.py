"""python tests/test_spoken.py prints the results for the tuning set and the held-out set."""
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.drugs import canonical, load_aliases  # noqa: E402
from rokpatra.spoken import NOT_LISTED, find_names, sound_form  # noqa: E402

ALIASES = load_aliases()
CASES = json.loads((ROOT / "data/spoken_cases.json").read_text(encoding="utf-8"))["cases"]
QUESTIONS = [(f"{lang}: {text}", text, names) for lang, rows in json.loads((ROOT / "data/voice_questions.json").read_text(encoding="utf-8")).items()
             if lang != "_about" for text, names in rows]
BATCHES = {"tuning": [c for c in CASES if not c["held_out"]],
           "held out": [c for c in CASES if c["held_out"] and not c["id"].startswith(("second", "blind"))],
           "held out, second batch": [c for c in CASES if c["id"].startswith("second")],
           "held out, blind batch": [c for c in CASES if c["id"].startswith("blind")]}


def name_list():
    """Every ingredient name in the alias table, the answer key and the registry."""
    names = set(ALIASES.values())
    for line in (ROOT / "data/gold.jsonl").read_text(encoding="utf-8").splitlines():
        names |= {i["name"] for d in json.loads(line)["fields"]["drugs"] for i in d["ingredients"]}
    registry = ROOT / "registry/registry.json"
    if registry.exists():
        names |= {i["name"] for e in json.loads(registry.read_text(encoding="utf-8"))["entries"] for i in e["ingredients"]}
    return sorted(names)


NAMES = name_list()


@lru_cache(maxsize=None)
def hits(text):
    return find_names(text, NAMES, ALIASES)


def heard(text):
    """[[name, name], [name]]: one list for each part of the sentence that was heard as a medicine, best name first."""
    return [[hit["name"] for hit in group] for _, group in groupby(hits(text), key=lambda hit: hit["heard"])]


def verdict(case):
    """"right", "missed" (a name or a partner was not offered) or "wrong" (a medicine nobody said, or the wrong one first)."""
    got, want = heard(case["text"]), case["names"]
    if any(g[0] not in {w[0] for w in want} for g in got):
        return "wrong"
    return "right" if [g[0] for g in got] == [w[0] for w in want] and all(set(w) <= set(g) for g, w in zip(got, want)) else "missed"


@pytest.mark.parametrize("case", BATCHES["tuning"], ids=lambda c: c["id"])
def test_tuning_cases(case):
    assert verdict(case) == "right", heard(case["text"])


def test_nothing_wrong_in_the_held_out_cases():
    """Misses are counted in the report below. A medicine that nobody said is a failure."""
    assert [c["id"] for c in CASES if c["held_out"] and verdict(c) == "wrong"] == []


@pytest.mark.parametrize("text, names", [q[1:] for q in QUESTIONS], ids=[q[0] for q in QUESTIONS])
def test_voice_questions(text, names):
    assert [g[0] for g in heard(text)] == names


@pytest.mark.parametrize("one, others", [
    ("diclofenac", {"aceclofenac"}), ("aceclofenac", {"diclofenac"}), ("ketoprofen", {"ibuprofen", "dexketoprofen"}), ("ibuprofen", {"ketoprofen"}),
    ("pioglitazone", {"rosiglitazone"}), ("rosiglitazone", {"pioglitazone"}), ("glimepiride", {"glipizide", "gliclazide"}),
    ("glipizide", {"glimepiride", "gliclazide"}), ("gliclazide", {"glimepiride", "glipizide"}), ("prednisolone", {"prednisone"}), ("prednisone", {"prednisolone"})])
def test_close_pairs_come_back_together(one, others):
    [group] = heard(one)
    assert group[0] == one and others <= set(group)


@pytest.mark.parametrize("text", ["my routine check", "मेरी रूटीन जाँच", "mental health", "28 dec", "coding class", "a coffin", "कफन", "लंदन", "lactose", "for material use",
                                  "vitamin tablets", "vitamins for my son", "sodium", "", "...", "5 mg", "\u200d", "ः"])
def test_everyday_words_are_not_medicines(text):
    assert heard(text) == []


def test_a_name_with_one_letter_must_be_written_exactly():
    assert heard("vitamin c tablet") == [["vitamin c"]]
    assert heard("विटामिन के बारे में") == []


def test_a_name_that_is_not_on_the_list_gives_nothing():
    """The server passes only the names in the registry, and the alias table knows more: citalopram must not come back as escitalopram."""
    left_out = {"nimesulide", "citalopram", "penicillin v"}
    names = [n for n in NAMES if canonical(n, ALIASES) not in left_out]
    assert [hit for said in (*left_out, *NOT_LISTED) for hit in find_names(said, names, ALIASES)] == []


def test_a_name_said_twice_comes_back_once():
    assert [hit["name"] for hit in hits("Nimesulide, is nimesulide banned")] == ["nimesulide"]


@pytest.mark.parametrize("words", ["nimesulide निमेसुलाइड নিমেসুলাইড નિમેસુલાઇડ ਨਿਮੇਸੁਲਾਈਡ ନିମେସୁଲାଇଡ", "caffeine কাফিন காஃபின் കാഫിൻ"])
def test_scripts_share_one_sound_form(words):
    assert len({re.sub("a?i", "i", sound_form(w)).lower() for w in words.split()}) == 1


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_javascript_gives_identical_answers():
    texts = [c["text"] for c in CASES] + [q[1] for q in QUESTIONS] + NAMES[::10] + ["met\ufeffformin", "met\x85formin", "met\xa0formin"]
    code = ("import { readFileSync } from 'node:fs'; const { findNames } = await import(process.argv[1]); const q = JSON.parse(readFileSync(0, 'utf8'));"
            "process.stdout.write(JSON.stringify(q.texts.map(t => findNames(t, q.names, q.aliases))));")
    run = subprocess.run(["node", "--input-type=module", "-e", code, (ROOT / "app/spoken.js").as_uri()], capture_output=True, encoding="utf-8",
                         input=json.dumps({"texts": texts, "names": NAMES, "aliases": ALIASES}), check=True)
    for text, answer in zip(texts, json.loads(run.stdout), strict=True):
        assert answer == hits(text), text


def report():
    for title, rows in BATCHES.items():
        said, silent = Counter(verdict(c) for c in rows if c["names"]), Counter(verdict(c) for c in rows if not c["names"])
        print(f"{title}: with a medicine {said['right']} right, {said['missed']} missed, {said['wrong']} wrong of {said.total()}; "
              f"with none {silent['right']} quiet, {silent['wrong']} wrong of {silent.total()}")
        for c in rows:
            if verdict(c) != "right":
                print("  ", verdict(c), c["id"], c["text"], "expected", c["names"], "got", heard(c["text"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    report()
