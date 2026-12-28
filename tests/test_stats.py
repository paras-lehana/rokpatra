"""Statistics, scoring and the whole program on the made-up data in tests/fixtures/eval."""
import csv
import itertools
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import evaluate  # noqa: E402
from eval import report, score, stats  # noqa: E402
from scripts import freeze  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "eval"


# ---- numbers with known answers (docs/research_notes/.../evaluation_design.md, and by hand)

def test_wilson():
    pc = lambda k, n: tuple(round(100 * x, 1) for x in stats.wilson(k, n))
    assert pc(38, 40) == (83.5, 98.6) and pc(40, 40) == (91.2, 100.0) and pc(17, 17) == (81.6, 100.0) and pc(0, 0) == (0.0, 100.0)


def test_exact_upper_bound():
    assert [round(100 * stats.upper_bound(0, n), 1) for n in (20, 30, 40, 60, 100, 300)] == [13.9, 9.5, 7.2, 4.9, 3.0, 1.0]
    assert [round(100 * stats.upper_bound(k, n), 1) for k, n in ((1, 100), (2, 200), (3, 300))] == [4.7, 3.1, 2.6]
    assert stats.upper_bound(0, 0) == stats.upper_bound(5, 5) == 1.0
    assert [stats.fields_needed(t) for t in (0.05, 0.02, 0.01)] == [59, 149, 299] and [stats.fields_needed(0.05, e, 0.99) for e in (0, 1)] == [90, 130]


def test_mcnemar():
    got = [stats.mcnemar(a, b) for a, b in ((6, 0), (8, 1), (5, 0), (9, 2), (0, 0), (3, 3))]
    assert got == pytest.approx([0.03125, 0.0390625, 0.0625, 0.0654297, 1.0, 1.0])


def test_bootstrap_resamples_whole_files():
    spread, single = [(4, 8)] * 10, [(8, 8)] * 5 + [(0, 8)] * 5
    assert stats.bootstrap_ratio(spread) == (0.5, 0.5)
    lo, hi = stats.bootstrap_ratio(single)
    assert lo < 0.3 and hi > 0.7 and stats.bootstrap_ratio(single) == (lo, hi) and stats.bootstrap_ratio([(1, 2)]) is None
    assert stats.bootstrap([[1, 1], [0, 0], [1, 0]], lambda r: sum(r) / len(r)) is not None


def test_aurc_by_hand():
    risk, general = stats.aurc([(0.9, False), (0.8, True), (0.7, False), (0.6, True)])
    assert risk == pytest.approx((0 + 1 / 2 + 1 / 3 + 2 / 4) / 4) and general == pytest.approx((0 + 1 + 1 + 2) / 16)
    assert stats.aurc([(0.5, True), (0.5, False)]) == pytest.approx((0.5, 0.375)) and stats.aurc([]) is None        # wrong first: .5 and .5, right first: .5 and .25


def test_ties_are_the_average_over_every_order():
    points = [(0.9, True), (0.7, True), (0.7, False), (0.7, False), (0.7, True), (0.2, False)]
    orders = [[points[0], *middle, points[5]] for middle in itertools.permutations(points[1:5])]
    at_once = lambda order: stats.aurc([(1 - i / 10, w) for i, (_, w) in enumerate(order)])
    mean = [sum(x) / len(orders) for x in zip(*map(at_once, orders))]
    assert stats.aurc(points) == pytest.approx(mean)
    assert stats.surest(points, 3) == pytest.approx(sum(sum(w for _, w in o[:3]) for o in orders) / len(orders)) == 2.0
    assert [stats.surest(points, n) for n in (0, 1, 5, 6)] == [0, 1, 3, 3]


def test_the_same_share_does_not_depend_on_the_order_of_documents():
    row = lambda system, i, status, right, prob: dict(system=system, set="test_scan", variant="clean", doc_id=f"d{i}", pdf=f"d{i}", field="drugs", critical=True,
                                                      status=status, right=right, stated=True, gone=False, prob=prob)
    ours = [row("OURS", i, "accept" if i < 5 else "review", True, .5) for i in range(10)]
    b2 = [row("B2", i, "accept", i % 3 > 0, .5) for i in range(10)]
    seen, lines = set(), set()
    for seed in range(5):
        random.Random(seed).shuffle(b2)
        seen.add(report.same_share(ours, b2)["most_probable"])
        lines.add(next(x for x in report.table_ablation(ours, {}, b2).splitlines() if "probability alone" in x))
    assert seen == {2} and len(lines) == 1                      # 4 of 10 wrong, 5 of them may be accepted


# ---- choosing the threshold

def row(prob, right=True, set_="dev", status="accept", doc="d0"):
    return {"set": set_, "status": status, "prob": prob, "right": right, "doc_id": doc, "pdf": doc}


def test_threshold_is_the_lowest_from_the_margin_up_that_meets_the_limit():
    rows = [row(0.65, False)] * 2 + [row(0.75, False, "stress_dev", doc="d1")] * 3 + [row(0.93, set_="stress_dev", doc="d2")] * 60 + [row(0.999)] * 60
    best, table, note = score.choose_threshold(rows, evaluate.GRID)
    assert best == 0.8 and [t["silent_errors"] for t in table] == [5, 5, 3, 0, 0, 0, 0] and not table[2]["meets_target"] and not table[-1]["meets_target"]
    assert [t["clean"]["silent_errors"] for t in table] == [2, 2, 0, 0, 0, 0, 0] and [t["damaged"]["silent_errors"] for t in table] == [3, 3, 3, 0, 0, 0, 0]
    assert (table[0]["documents"], table[0]["documents_with_error"], table[3]["documents"]) == (3, 2, 2) and "from 2 documents in 2 PDF files" in note
    assert "margin set by hand" in note and "cannot choose" not in note


def test_pages_without_an_error_cannot_choose_and_the_note_says_so():
    best, table, note = score.choose_threshold([row(0.999)] * 200, evaluate.GRID)
    assert all(t["meets_target"] for t in table) and best == 0.7 == score.FLOOR         # never below the margin, although 0.5 meets the limit too
    assert "the development pages cannot choose" in note and "not a finding" in note
    note = score.choose_threshold([row(0.999)] * 200 + [row(0.6, False, "stress_dev")] * 4, evaluate.GRID)[2]
    assert "the clean pages alone could not choose" in note and "pages cannot choose" not in note


def test_threshold_falls_back_to_the_strictest_and_says_so():
    best, _, note = score.choose_threshold([row(0.999)] * 40, evaluate.GRID)
    assert best == 0.99 and "No value meets the limit, so the strictest is used" in note
    best, _, note = score.choose_threshold([row(0.55)] * 60 + [row(0.999)] * 60, evaluate.GRID)
    assert best == 0.99 and "No value of at least 0.7 meets the limit" in note           # only 0.5 meets it, and that is below the margin
    best, table, note = score.choose_threshold([row(None)] * 200, evaluate.GRID)
    assert best == 0.99 and table == [] and "no token probabilities" in note
    best, table, note = score.choose_threshold([row(0.9, status="review")] * 200, evaluate.GRID)
    assert best == 0.99 and table == [] and "No field of the development documents was accepted" in note


def test_threshold_refuses_test_documents():
    for set_ in ("test_scan", "stress"):
        with pytest.raises(ValueError):
            score.choose_threshold([row(0.9), row(0.9, set_=set_)], evaluate.GRID)


# ---- the whole program

@pytest.fixture(scope="module")
def everything():
    paths = score.Paths.for_fixture(ROOT)
    docs, gold = score.load_docs(paths)
    runs, _, _ = score.load_cache(paths, docs)
    return paths, docs, gold, score.load_stress(paths), runs


def pick(rows, system, doc, field, variant="clean"):
    return next(r for r in rows if (r["system"], r["doc_id"], r["field"], r["variant"]) == (system, doc, field, variant))


def test_planted_mistakes_end_where_they_should(everything):
    _, docs, gold, stress, runs = everything
    rows = score.run_all(docs, gold, stress, runs, "fixture_main", {"min_token_prob": 0.95})
    ours = lambda d, f, v="clean": pick(rows, "OURS", d, f, v)
    b2 = lambda d, f: pick(rows, "B2", d, f)
    assert not b2("FAKE-SCAN-1", "notification_no")["right"] and ours("FAKE-SCAN-1", "notification_no")["right"]          # no series
    assert score.is_silent(b2("FAKE-SCAN-2", "acts_on")) and ours("FAKE-SCAN-2", "acts_on")["status"] == "review"         # order left out
    assert score.is_silent(b2("FAKE-SCAN-3", "drugs")) and ours("FAKE-SCAN-3", "drugs")["status"] == "review"             # low probability
    assert score.is_silent(ours("FAKE-SCAN-4", "drugs"))                                                                  # sure and wrong twice
    assert ours("FAKE-SCAN-5", "action")["right"] and ours("FAKE-SCAN-6", "order_date")["status"] == "review"             # fences; Hindi
    assert ours("FAKE-DIGITAL-2", "scope")["status"] == "abstain" and pick(rows, "B3", "FAKE-DIGITAL-2", "scope")["status"] == "abstain"
    r = b2("FAKE-DIGITAL-3", "notification_no")
    assert r["right"] and not r["strict"]
    assert ours("FAKE-DIGITAL-4", "drugs")["status"] == ours("FAKE-DIGITAL-5", "drugs")["status"] == ours("FAKE-DIGITAL-8", "scope")["status"] == "review"
    assert ours("FAKE-DIGITAL-2", "drugs", "crop")["status"] == "abstain"
    assert all(r["status"] == "abstain" for r in rows if r["system"] == "B0" and r["doc_id"].startswith("FAKE-SCAN"))


def test_files_of_one_run_are_joined():
    names = ["patram_dev_fp16", "patram_test_scan_fp16", "patram_test_digital_fp16", "patram_stress_fp16", "patram_stress_dev_fp16", "patram_public_fp16"]
    assert {score.run_name(n) for n in names} == {"patram_fp16"} and score.run_name("patram_dev_nf4") == "patram_nf4"
    assert [score.run_name(n) for n in ("ocr_dev", "ocr_x2_test_scan", "text_layer", "fixture_main", "dev", "playground")] == ["ocr", "ocr_x2", "text_layer", "fixture_main", "dev", "playground"]


def test_ocr_setting_is_chosen_on_dev_only(everything):
    _, docs, gold, _, runs = everything
    d, t = "SO-2018-4425", "FAKE-DIGITAL-1"
    text = lambda k: {"OCR": runs["fixture_text"][(k, "clean")]["TEXT"]}
    none = {"OCR": {"raw_text": ""}}
    made = {"ocr": {(d, "clean"): none, (t, "clean"): text(t)}, "ocr_x2": {(d, "clean"): text(d), (t, "clean"): none}}
    best, right = score.ocr_run(made, docs, gold)
    assert best == "ocr_x2" and right["ocr"] == 0 and right["ocr_x2"] > 0


def test_damaged_development_pages_stay_out_of_the_stress_results(everything):
    _, docs, gold, _, runs = everything
    case = {"variant": "blur", "base_set": "dev", "not_visible": []}
    made = {"r": {("SO-2018-4425", "blur"): runs["fixture_main"][("SO-2018-4425", "clean")]}}
    rows = score.run_all(docs, gold, {("SO-2018-4425", "blur"): case}, made, "r", {"min_token_prob": 0.5})
    assert {r["set"] for r in rows if r["variant"] == "blur"} == {"stress_dev"} and report.table_stress(rows).startswith("Not run")


# ---- the public benchmark

def test_benchmark_values_are_equal_only_with_the_same_digits_and_words():
    same = [("Blue.", "blue"), ("X  y", "x y"), ("null", None), ("", None), ("“N/A”", "n/a"), ("1,250 units", "1250 units"), ("12,34,567", "1234567"), ("true", True), ("O’Neil", "O'Neil")]
    other = [("Blue", "Green"), ("0", None), ("12 mg", "12"), ("N/A", None), ("none", None), ("0012", "12"), ("12.10", "12.1"), ("1,25", "125"), ("1, 250", "1250"),
             ("123456789012345", "123456789012344"), ("yes", True), ("1 2", "12")]
    assert all(score.plain(a) == score.plain(b) for a, b in same) and not any(score.plain(a) == score.plain(b) for a, b in other)
    number = lambda x: score.plain(x, number=True)
    assert all(number(a) == number(b) for a, b in [("1,250.50", 1250.5), ("$1,250.00", 1250), ("52%", 52), ("-3.0", -3), ("0012", 12), ("none", None), ("100", 100.0)])
    assert not any(number(a) == number(b) for a, b in [("1250", 1250.5), ("1.250", 1250), ("1,25", 125), ("12 pages", 12), ("0", None), ("12345678901234", 12345678901235), ("3", -3)])


def test_the_keys_come_from_the_wanted_format():
    keys = score.wanted_keys("Return exactly: Date Signed (Borrower)=<date|null>; total=<number|null>; box=<Yes|No, not now|null>; n.1=<digits>. Use null for empty fields.")
    assert keys == {"Date Signed (Borrower)": False, "total": True, "box": False, "n.1": True}
    assert score.wanted_keys("Return row numbers only, separated by semicolon-space, or null.") == {} == score.wanted_keys(None)


def test_an_answer_is_read_as_pairs_or_as_json():
    keys = {"page_number": True, "name": False}
    want = {"page_number": "10", "name": "doe, john; jr"}
    for text in ("page_number=10; name=DOE, John; Jr", "Return exactly: page_number = 10\nname: Doe, John; Jr.", '{"page_number": 10, "name": "Doe, John; Jr"}',
                 '```json\n[{"Page Number": "10", "NAME": "Doe,  John; Jr"}]\n```', '"page_number"="10"; name="Doe, John; Jr"'):
        assert score.answer_parts(text, keys) == want, text
    # no usable answer: a key is missing, stands there twice, or the placeholder was copied back
    for text in ("", "10", "page_number=10", '{"page_number": 10}', "page_number=10; page_number=11; name=x", '{"page_number": 10, "page_number": 11, "name": "x"}',
                 "page_number=<number>; name=<text>"):
        assert score.answer_parts(text, keys) is None, text
    assert score.answer_parts("10", {"n": True}) == {"n": "10"} and score.answer_parts("ten\npages", {"n": True}) is None          # one key: the value alone will do
    assert score.answer_parts("19; 20", {}) == score.answer_parts('["19", 20]', {}) == score.answer_parts('{"rows": [19, 20]}', {}) == {"answer": ["19", "20"]}
    assert score.answer_parts("null", {}) == {"answer": None} and score.answer_parts("20; 19", {}) != score.answer_parts("19; 20", {})


def public_case(a, b, gold={"total": 1250.5, "name": "Blue"}, wanted="Return exactly: total=<number>; name=<text>", prob=1.0, **more):
    import math
    slot = {"A": {"raw_text": a, "tokens": [[a, math.log(prob)]]}, "B": {"raw_text": b}}
    slot["A"].update(more)
    item = {"doc_id": "x", "half": "other", "response_format": wanted, "gold": "text", "gold_dict": gold}
    return {r["system"]: r for r in score.public_rows({"x": item}, {("x", "clean"): slot}, {"min_token_prob": 0.7})}


def test_an_accepted_benchmark_answer_needs_both_readings_key_by_key():
    ok = public_case("total=1,250.50; name=blue", 'proof\nANSWER: {"name": "Blue", "total": 1250.5}')
    assert all(r["status"] == "accept" and r["right"] for r in ok.values())
    r = public_case("total=1250.5; name=blue", "ANSWER: total=1250.6; name=blue")
    assert r["OURS"]["status"] == "review" and "(total)" in r["OURS"]["reasons"][0] and r["B2"]["right"]
    r = public_case("total=1251.5; name=blue", "ANSWER: total=1251.5; name=blue")
    assert all(score.is_silent(x) for x in r.values())                                              # both wrong in the same digit: a silent error, and it is counted
    assert public_case("total=1250.5; name=blue", "total=1250.5; name=blue")["OURS"]["status"] == "review"          # no marker, no second answer
    assert public_case("total=1250.5; name=blue", "ANSWER: total=1250.5; name=blue", prob=0.6)["OURS"]["status"] == "review"
    assert public_case("total=1250.5; name=blue", "ANSWER: total=1250.5; name=blue", truncated=True)["OURS"]["status"] == "review"
    r = public_case("It is 1250.5 and blue", "ANSWER: total=1250.5; name=blue")                        # not in the wanted form: nobody accepts it
    assert (r["B2"]["status"], r["B3"]["status"], r["OURS"]["status"]) == ("abstain", "abstain", "review")
    r = public_case("total=1250.5; name=<IDK>", "ANSWER: <IDK>")
    assert (r["B2"]["status"], r["B3"]["status"], r["OURS"]["status"]) == ("accept", "abstain", "abstain")
    empty = public_case("total=null; name=null", "ANSWER: total=null; name=null")
    assert score.is_silent(empty["OURS"]) and empty["B3"]["status"] == "abstain"


def test_a_question_without_both_readings_is_not_counted():
    item = {"doc_id": "x", "half": "other", "response_format": "Return exactly: n=<number>", "gold": "n=1", "gold_dict": {"n": 1}}
    assert score.public_rows({"x": item}, {("x", "clean"): {"A": {"raw_text": "n=1"}}}, {"min_token_prob": 0.7}) == []


def test_the_listed_benchmark_questions():
    """Only the form is checked, with the gold answers as made-up answers of a perfect reader. No answer of a model is involved."""
    items = list(score.read_jsonl(ROOT / "data" / "public_items.jsonl"))
    assert len(items) == 150 == len({i["source"] for i in items}) and sum(i["half"] == "scanned_form" for i in items) == 75
    assert {(i["seed"], i["dataset_commit"][:8]) for i in items} == {(20261228, "08dde9d2")}
    assert all(i["question"] and i["response_format"].startswith("Return") and i["pages"] and len(i["pages"]) == len(i["images"]) for i in items)
    digit = re.compile(r"[0-9]")
    counts = {"json": 0, "text": 0, "digit": 0, "digits": 0}
    for i in items:
        keys = score.wanted_keys(i["response_format"])
        assert not keys or set(keys) == set(i["gold_dict"])
        gold = {k: score.plain(v, keys.get(k, False)) for k, v in i["gold_dict"].items()}
        counts["json"] += score.answer_parts(json.dumps(i["gold_dict"]), keys) == gold
        counts["text"] += score.answer_parts(i["gold"], keys) == gold
        k = next((k for k, v in i["gold_dict"].items() if digit.search(str(v))), None)
        if k:
            wrong = {**i["gold_dict"], k: digit.sub(lambda m: str((int(m[0]) + 1) % 10), str(i["gold_dict"][k]), count=1)}
            counts["digits"] += 1
            counts["digit"] += score.answer_parts(json.dumps(wrong), keys) == gold
    assert counts["json"] == counts["text"] == 150 and counts["digits"] > 80 and counts["digit"] == 0


def test_real_and_fixture_lines_never_mix(everything, tmp_path):
    _, docs, *_ = everything
    shutil.copytree(FIX, tmp_path / "t")
    with pytest.raises(SystemExit, match="never be mixed"):
        score.load_cache(score.Paths(ROOT, tmp_path / "t", tmp_path / "out", fixture=False), docs)


def test_numbers_in_the_summary(everything):
    base = {"system": "OURS", "set": "test_scan", "variant": "clean", "critical": True, "stated": True, "gone": False, "strict": True, "prob": None}
    rows = [{**base, "doc_id": f"d{i // 4}", "pdf": f"p{i // 8}", "field": str(i % 4), "status": s, "right": r}
            for i, (s, r) in enumerate([("accept", True)] * 10 + [("accept", False)] * 2 + [("review", False)] * 3 + [("abstain", False)])]
    m = report.summary(rows)
    assert (m["coverage"], m["accuracy"], m["per100"], m["critical"], m["review"], m["abstain"]) == (0.75, 10 / 12, 12.5, 2, 3, 1)
    assert m["docs"] == 4 and m["docs_right"] == 2 and m["docs_silent"] == 1 and m["needless"] == 1 / 16 and m["pdfs"] == 2


def test_fixture_run_writes_only_marked_files_in_its_own_folder():
    before = {p: p.stat().st_mtime_ns for p in (ROOT / "results").glob("*") if p.is_file()}
    r = subprocess.run([sys.executable, "evaluate.py", "--fixture"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = ROOT / "results" / "fixture"
    assert all(p.name.startswith("FIXTURE_") for p in out.iterdir())
    assert "made-up numbers" in (out / "FIXTURE_tables.md").read_text(encoding="utf-8") and "FIXTURE, NOT A RESULT" in (out / "FIXTURE_risk_coverage.svg").read_text(encoding="utf-8")
    assert {p: p.stat().st_mtime_ns for p in (ROOT / "results").glob("*") if p.is_file()} == before
    rows = list(csv.DictReader((out / "FIXTURE_errors.csv").open(encoding="utf-8-sig")))
    assert {"OURS", "B1", "B2", "B3"} <= {x["system"] for x in rows} and all((x["page_images"] or x["set"] == "public") and x["cause"] == "" for x in rows)


@pytest.fixture
def copy(tmp_path):
    """A copy of the fixture tree that a test may damage. Image paths stay relative to the project."""
    shutil.copytree(FIX, tmp_path / "eval")
    p = score.Paths(ROOT, tmp_path / "eval", tmp_path / "out", fixture=True)
    return p


@pytest.mark.parametrize("name, what", [("data/gold.jsonl", "gold has changed"), ("configs/thresholds.json", "thresholds has changed"),
                                        ("data/docset.json", "docset has changed")])
def test_refuses_to_run_when_a_frozen_file_changed(copy, capsys, name, what):
    f = copy.base / name
    f.write_text(f.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    with pytest.raises(SystemExit) as e:
        evaluate.evaluate(copy)
    assert e.value.code == 2 and what in capsys.readouterr().err and not copy.out.exists()


def test_refuses_changed_images_prompts_and_a_missing_freeze(copy, capsys):
    h = json.loads(copy.hashes.read_text(encoding="utf-8"))
    path = next(iter(h["images"]))
    h["images"][path], h["prompts"]["A"] = "0" * 64, "other"
    copy.hashes.write_text(json.dumps(h), encoding="utf-8")
    found = freeze.problems(copy)
    assert f"image {path} has changed" in found and "prompt A has changed" in found
    copy.hashes.unlink()
    with pytest.raises(SystemExit):
        evaluate.evaluate(copy)
    assert "does not exist" in capsys.readouterr().err


def test_a_missing_picture_is_mentioned_and_a_changed_one_stops(tmp_path, capsys):
    """Image paths of the fixture start at the project, so this copy has the same folders."""
    shutil.copytree(FIX, tmp_path / "tests/fixtures/eval")
    p = score.Paths.for_fixture(tmp_path)
    f = p.base / "data/pages/FAKE-DIGITAL-1__blur_p1.png"
    kept = f.read_bytes()
    f.unlink()
    assert freeze.problems(p) == []
    evaluate.evaluate(p)
    text = (p.out / "FIXTURE_tables.md").read_text(encoding="utf-8")
    assert text.count("page pictures are not here") == 1 and "FAKE-DIGITAL-1__blur_p1.png" in text
    with pytest.raises(SystemExit, match="Cannot freeze, missing"):
        freeze.write(p, again="x")
    f.write_bytes(kept + b"x")
    capsys.readouterr()
    with pytest.raises(SystemExit) as e:
        evaluate.evaluate(p)
    assert e.value.code == 2 and "__blur_p1.png has changed" in capsys.readouterr().err


def test_the_code_that_decides_is_part_of_the_freeze(tmp_path):
    files = freeze.code_files(ROOT)
    assert {*(f"rokpatra/{m}.py" for m in ("prompts", "parse", "rules", "drugs", "normalise", "gate")), "eval/score.py", "eval/stats.py", "eval/report.py", "evaluate.py"} <= set(files)
    for f in files:
        (tmp_path / f).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / f, tmp_path / f)
    now = {f: freeze.sha_text(ROOT / f) for f in files}
    state = lambda code: {"images": {}, "docset": "d", "gold": "g", "stress_manifest": None, "public_items": "p", "thresholds": "t", "prompts": {}, "code": code}
    gate = tmp_path / "rokpatra/gate.py"
    gate.write_bytes(gate.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert freeze.differences(state(now), state({f: freeze.sha_text(tmp_path / f) for f in files})) == []                  # line ends do not count
    (tmp_path / "rokpatra/helper.py").write_text("LIMIT = 0\n", encoding="utf-8")
    gate.write_text("from rokpatra.helper import LIMIT\n" + gate.read_text(encoding="utf-8"), encoding="utf-8")
    after = {f: freeze.sha_text(tmp_path / f) for f in freeze.code_files(tmp_path)}
    assert freeze.differences(state(now), state(after)) == ["code rokpatra/gate.py has changed", "code rokpatra/helper.py is new"]
    assert freeze.differences(state({}), state(now)) == ["the code was not part of this freeze"]


def test_the_benchmark_questions_must_be_in_place_before_the_freeze(copy):
    copy.public.unlink()
    copy.hashes.unlink()
    with pytest.raises(SystemExit, match="public_items.*before the freeze"):
        freeze.write(copy)


# ---- readings that are missing

def edit_cache(paths, keep, change=lambda x: x, name="FIXTURE_main.jsonl"):
    f = paths.cache / name
    lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    f.write_text("".join(json.dumps(change(x), ensure_ascii=False) + "\n" for x in lines if keep(x)), encoding="utf-8")


def results(paths):
    return (paths.out / "FIXTURE_tables.md").read_text(encoding="utf-8"), json.loads((paths.out / "FIXTURE_summary.json").read_text(encoding="utf-8"))


def stopped(call, capsys):
    with pytest.raises(SystemExit) as e:
        call()
    assert e.value.code == 2
    return capsys.readouterr().err


def test_a_complete_run_says_nothing_about_missing_readings(copy):
    evaluate.evaluate(copy)
    text, s = results(copy)
    assert "PARTIAL" not in text and s["partial"] is False and "both_tests" in s["sets"] and s["public_answered"] == {"answered": 5, "of": 5}
    assert s["cache_files"] == {f.name: freeze.sha_text(f) for f in copy.cache.glob("*.jsonl")} and "**5 of 5 answered**" in text


def test_a_missing_reading_stops_the_evaluation(copy, capsys):
    edit_cache(copy, lambda x: not (x["doc_id"] == "FAKE-SCAN-2" and x["reading"] == "B" or x["doc_id"] == "FAKE-DIGITAL-2" and x["variant"] == "crop"))
    err = stopped(lambda: evaluate.evaluate(copy), capsys)
    assert "test_scan: 1 of 6 documents or pages lack a reading in run fixture_main: FAKE-SCAN-2 B" in err and "FAKE-DIGITAL-2 crop A" in err and not copy.out.exists()
    evaluate.evaluate(copy, partial=True)
    text, s = results(copy)
    titles = [x for x in text.splitlines() if x.startswith("**") and x.endswith("**")]
    assert "> **PARTIAL RUN" in text and len(titles) > 15 and all("partial run" in x.lower() for x in titles)
    assert "**Table 1. Main result (PARTIAL RUN: readings of this set are missing)**" in text and "**Table 1. Main result (partial run, but this set is complete)**" in text
    assert s["partial"] is True and set(s["missing_readings"]) == {"test_scan", "stress"} and "both_tests" not in s["sets"] and "both_tests" not in s["same_share"]
    assert "PARTIAL RUN" in (copy.out / "FIXTURE_risk_coverage.svg").read_text(encoding="utf-8")


def test_a_test_set_that_only_another_run_has_read_stops(copy, capsys):
    edit_cache(copy, lambda x: not x["doc_id"].startswith("FAKE-DIGITAL"))
    assert "test_digital: run fixture_main has read none of it, but fixture_4bit has" in stopped(lambda: evaluate.evaluate(copy), capsys)
    edit_cache(copy, lambda x: not x["doc_id"].startswith("FAKE-DIGITAL"), name="FIXTURE_4bit.jsonl")
    evaluate.evaluate(copy)                                                                    # nobody has read it yet: not run, and no number for both sets
    text, s = results(copy)
    assert "both_tests" not in s["sets"] and "test_scan" in s["sets"] and set(s["sets"]["test_digital"]) == {"B0", "B1"} and s["partial"] is False


def test_answers_with_an_old_prompt_are_named_as_the_reason(copy, capsys):
    edit_cache(copy, lambda x: True, lambda x: {**x, "prompt_sha256": "old"} if x["reading"] == "B" and x["doc_id"].startswith("FAKE-SCAN") else x)
    err = stopped(lambda: evaluate.evaluate(copy), capsys)
    assert "test_scan: 6 of 6" in err and "6 answers of reading B were made with another prompt" in err


def test_benchmark_lines_are_checked_like_all_others(copy, capsys):
    public = lambda x: x["doc_id"] == "FAKE-PUBLIC-1"
    edit_cache(copy, lambda x: not public(x))
    assert "public: 1 of 5 questions lack a reading in run fixture_main: FAKE-PUBLIC-1 A, FAKE-PUBLIC-1 B" in stopped(lambda: evaluate.evaluate(copy), capsys)
    evaluate.evaluate(copy, partial=True)
    text, s = results(copy)
    assert "**4 of 5 answered (PARTIAL RUN" in text and s["public_answered"] == {"answered": 4, "of": 5} and s["sets"]["public"]["OURS"]["fields"] == 4
    assert "both_tests" in s["sets"]                                                            # the benchmark is another set; the two test sets are complete
    assert "4 of 5 answered" in capsys.readouterr().out


@pytest.mark.parametrize("field, value, said", [("prompt_sha256", "old", "benchmark answers of reading A were made with another prompt"),
                                                ("images", [{"path": "realdoc/x.png", "sha256": "1" * 64}], "read from other pictures than the ones in data/public_items.jsonl")])
def test_benchmark_answers_with_another_prompt_or_picture(copy, capsys, field, value, said):
    edit_cache(copy, lambda x: True, lambda x: {**x, field: value} if x["doc_id"] == "FAKE-PUBLIC-1" and x["reading"] == "A" else x)
    assert said in stopped(lambda: evaluate.evaluate(copy), capsys)


def test_the_real_benchmark_prompt_carries_the_wanted_format():
    from rokpatra.prompts import public_prompt
    item = {"doc_id": "q", "question": "When?", "response_format": "Return exactly: d=<date>", "images": []}
    line = lambda r, p: {"prompt_sha256": p.sha256, "images": []}
    good = {"r": {("q", "clean"): {r: line(r, public_prompt(r, "When?", "Return exactly: d=<date>")) for r in "AB"}}}
    old = {"r": {("q", "clean"): {r: line(r, public_prompt(r, "When?")) for r in "AB"}}}
    assert score.check_public({"q": item}, good) == ([], []) and len(score.check_public({"q": item}, old)[1]) == 2 and old["r"][("q", "clean")] == {}


# ---- the third witness

def test_our_system_gets_the_text_of_the_ocr_run_on_the_same_pages(everything, monkeypatch):
    _, docs, gold, stress, runs = everything
    got = {}
    real = score.gate.decide_document
    monkeypatch.setattr(score.gate, "decide_document", lambda a, b, t, raw, tok, off, page_text: got.setdefault(raw, page_text) and None or real(a, b, t, raw, tok, off, page_text))
    made = {**runs, "ocr_more": {("FAKE-DIGITAL-1", "blur"): {"OCR": {"raw_text": "text of the blurred page"}}, **{k: v for k, v in runs["fixture_text"].items() if "OCR" in v}}}
    best = score.ocr_run(made, docs, gold)[0]
    made = {k: v for k, v in made.items() if k != "fixture_text"} if best != "ocr_more" else made
    args = (docs, gold, stress, made, "fixture_main", {"min_token_prob": 0.95})
    raw = lambda d, v="clean": runs["fixture_main"][(d, v)]["A"]["raw_text"]
    score.run_all(*args, systems=("OURS",), sets=("test_digital", "test_scan"))
    assert got[raw("FAKE-DIGITAL-3")] == runs["fixture_text"][("FAKE-DIGITAL-3", "clean")]["OCR"]["raw_text"]
    got.clear()
    score.run_all(*args, systems=("OURS",), sets=("stress",))
    assert got[raw("FAKE-DIGITAL-1", "blur")] == "text of the blurred page" and got[raw("FAKE-DIGITAL-7", "injection")] is None         # no OCR of that page
    got.clear()
    score.run_all(*args, off=("ocr",), systems=("OURS",), sets=("test_digital",))
    assert set(got.values()) == {None}


def test_the_ablation_table_has_a_line_for_every_check_of_the_gate():
    from rokpatra import gate
    names = [k for k, _ in report.ablations(gate.CHECKS)]
    assert "ocr" in names and set(gate.CHECKS) <= set(names) and "ocr" in [k for k, _ in report.ablations(("damage",))]
    assert report.ablations(("damage", "smell"))[-1] == ("smell", 'without the check "smell"')


def test_refuses_answers_read_from_another_image(copy, capsys):
    f = copy.cache / "FIXTURE_main.jsonl"
    lines = f.read_text(encoding="utf-8").splitlines()
    x = json.loads(lines[0])
    x["images"][0]["sha256"] = "1" * 64
    f.write_text("\n".join([json.dumps(x)] + lines[1:]), encoding="utf-8")
    with pytest.raises(SystemExit):
        evaluate.evaluate(copy)
    assert "another version of the frozen image" in capsys.readouterr().err


def test_line_ends_do_not_count_as_a_change(copy):
    f = copy.gold
    f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    assert freeze.problems(copy) == []


def test_freezing_again_needs_a_reason_and_keeps_it(copy):
    copy.thresholds.write_text('{"min_token_prob": 0.5}', encoding="utf-8")
    with pytest.raises(SystemExit, match="Already frozen"):
        freeze.write(copy)
    freeze.write(copy, again="label corrected")
    h = json.loads(copy.hashes.read_text(encoding="utf-8"))
    assert h["history"][0]["replaced_because"] == "label corrected" and h["history"][0]["changed"] == ["thresholds has changed"] and freeze.problems(copy) == []


def test_choosing_a_threshold_reads_clean_and_damaged_development_pages_only(copy, capsys):
    evaluate.choose_threshold(copy, "fixture_main")
    t = json.loads(copy.thresholds.read_text(encoding="utf-8"))
    # planted: one wrong drug on a clean page at 0.72, one on a damaged page at 0.75
    assert [x["clean"]["silent_errors"] for x in t["table"]] == [1, 1, 1, 0, 0, 0, 0] == [x["damaged"]["silent_errors"] for x in t["table"]]
    assert t["min_token_prob"] == 0.8 and t["grid"] == [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99] and t["lowest_allowed"] == 0.7
    assert t["clean"] == {"documents": 18, "pages": 18, "pdf_files": 8, "fields": 144} and t["damaged"]["pages"] == 3 and t["damaged"]["fields"] == 24
    assert t["test_output_already_present"] == ["stress", "test_digital", "test_scan"] and "margin set by hand" in t["note"] and t["rule"] in t["note"]
    out = capsys.readouterr().out
    assert "is already in the cache" in out and all(re.search(rf"  {t}: \d+ accepted, {n} wrong \({c} of \d+ on clean pages, {d} of \d+ on damaged ones\)", out)
                                                    for t, n, c, d in (("0.70", 2, 1, 1), ("0.80", 0, 0, 0)))
    # the rule and the table go into tables.md
    freeze.write(copy, again="threshold chosen")
    evaluate.evaluate(copy)
    text, _ = results(copy)
    assert "How the threshold was set" in text and t["note"] in text and "| **0.8** |" in text


@pytest.mark.parametrize("keep, said", [
    (lambda x: x["variant"] == "clean", "3 of 3 damaged copies of development pages lack a reading in run fixture_main: reading A of 3, reading B of 3"),
    (lambda x: not (x["doc_id"] == "SO-722E" and x["reading"] == "B"), "1 of 18 development documents lack a reading in run fixture_main: reading A of 0, reading B of 1, for example SO-722E clean B")])
def test_choosing_a_threshold_stops_when_readings_are_missing(copy, capsys, keep, said):
    before = copy.thresholds.read_bytes()
    edit_cache(copy, keep)
    err = stopped(lambda: evaluate.choose_threshold(copy, "fixture_main"), capsys)
    assert said in err and "token probabilities" not in err and copy.thresholds.read_bytes() == before


def test_a_pdf_is_known_by_its_hash(copy, capsys, tmp_path):
    pdf = tmp_path / "from_the_gazette_site.pdf"
    pdf.write_bytes(b"%PDF made up")
    docs = json.loads(copy.docset.read_text(encoding="utf-8"))
    next(d for d in docs if d["doc_id"] == "FAKE-SCAN-2")["pdf_sha256"] = freeze.sha_bytes(pdf)
    copy.docset.write_text(json.dumps(docs), encoding="utf-8")
    evaluate.show_document(copy, pdf)
    assert "FAKE-SCAN-2" in capsys.readouterr().out


def test_every_document_carries_the_hash_of_its_pdf():
    docs = json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8"))
    assert len(docs) == 58 and all(len(d["pdf_sha256"]) == 64 for d in docs)
    here = [d for d in docs if (ROOT / d["src"]).is_file()]
    assert all(freeze.sha_bytes(ROOT / d["src"]) == d["pdf_sha256"] for d in here)


def test_one_document(capsys):
    paths = score.Paths.for_fixture(ROOT)
    evaluate.show_document(paths, FIX / "data/pages/FAKE-SCAN-2_p1.png")
    out = capsys.readouterr().out
    assert "FIXTURE" in out and "REVIEW" in out and "reading B shows an earlier order" in out and "G.S.R. 9002(E)" in out
    with pytest.raises(SystemExit) as e:
        evaluate.show_document(paths, FIX / "data/gold.jsonl")
    assert e.value.code == 3 and "needs Patram" in capsys.readouterr().out


def test_the_numbers_for_programs_are_the_numbers_of_the_tables():
    from eval import report
    row = lambda system, set_, doc, status, right, prob=None, variant="clean": dict(system=system, set=set_, variant=variant, doc_id=doc, pdf=doc, field="drugs",
                                                                                   critical=True, status=status, right=right, stated=True, prob=prob)
    rows = [row("OURS", "test_scan", "a", "accept", True), row("OURS", "test_digital", "b", "review", False), row("OURS", "test_digital", "c", "accept", True),
            row("B2", "test_scan", "a", "accept", True, -0.1), row("B2", "test_digital", "b", "accept", False, -0.2), row("B2", "test_digital", "c", "accept", True, -0.3),
            row("OURS", "stress", "c", "accept", False, variant="blur")]
    n = report.numbers(rows)
    assert (n["sets"]["both_tests"]["OURS"]["accepted"], n["sets"]["both_tests"]["OURS"]["silent"], n["sets"]["both_tests"]["B2"]["silent"]) == (2, 0, 1)
    assert n["same_share"]["both_tests"] == {"accepted": 2, "ours": 0, "most_probable": 1, "random": 0.7}
    assert n["damage"]["blur"]["OURS"]["silent"] == 1 and n["sets"]["test_digital"]["OURS"]["review"] == 1
    assert "both_tests" not in report.numbers(rows, {"test_digital": {}})["sets"] and "both_tests" not in report.numbers([r for r in rows if r["set"] != "test_digital"])["sets"]
    one_set_only = report.numbers(rows + [row("B1", "test_scan", "a", "accept", True)])
    assert set(one_set_only["sets"]["both_tests"]) == {"OURS", "B2"} and "B1" in one_set_only["sets"]["test_scan"]


def test_fields_the_page_does_not_state_have_two_columns():
    row = lambda i, status, right, stated=False: dict(system="OURS", set="test_scan", variant="clean", doc_id=f"d{i}", pdf="p", field="scope", critical=True, status=status, right=right,
                                                      stated=stated, prob=None)
    rows = [row(0, "accept", True), row(1, "accept", False), row(2, "review", False), row(3, "abstain", False), row(4, "abstain", False, True), row(5, "accept", True, True)]
    m = report.summary(rows)
    assert (m["unstated"], m["unstated_wrong"], m["unstated_to_person"], m["needless"]) == (4, 1, 2, 0.5) and "caught" not in m
    text = report.table_abstention(rows, "test_scan")
    assert "wrong value accepted" in text and "sent to a person" in text and "| 50.0 | 1 of 4 | 2 of 4 |" in text


def test_the_limit_note_names_its_assumption_and_the_readme_names_the_comparison():
    base = dict(system="OURS", set="test_scan", variant="clean", field="drugs", critical=True, stated=True, status="accept", right=True, prob=None, reasons=[])
    assert "if documents were independent" in report.table_main([{**base, "doc_id": "a", "pdf": "p"}, {**base, "doc_id": "b", "pdf": "p"}], "test_scan")
    assert "ours against accepting everything" in (ROOT / "README.md").read_text(encoding="utf-8")
