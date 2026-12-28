"""pytest tests/test_search.py     data/ask_cases.json, and the promise that an answer holds only registry facts and exact quotes."""
import csv
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.lookup import entry_status  # noqa: E402
from rokpatra.search import CONDITION_HI, LIMIT, LONGEST, ask, language, passage_text  # noqa: E402

CASES = json.loads((ROOT / "data/ask_cases.json").read_text(encoding="utf-8"))["cases"]
REAL = json.loads((ROOT / "app/registry.json").read_text(encoding="utf-8"))
PAGES = json.loads((ROOT / "work/ask/passages.json").read_text(encoding="utf-8"))
ENTRIES = {e["id"]: e for e in REAL["entries"]}
NEVER = re.compile(r"\bsafe\b|\ballowed\b|\bapproved\b|!|सुरक्षित|अनुमति|मंज़ूर", re.I)


def typed(text, letters=None):
    return (text * (letters // len(text) + 1))[:letters] if letters else text


def answered(case):
    return ask(typed(case["question"], case.get("chars")), REAL, PAGES, case.get("on"), case.get("lang"))


def wrong(case):
    """What differs from the expected answer, as a list of lines."""
    want, a, out = case["expect"], answered(case), []
    row, quote = (a["rows"] or [{}])[0], (a["quotes"] or [{}])[0]
    got = {"kind": a["kind"], "key": a["key"], "first": row.get("no"), "status": row.get("status"), "rows": len(a["rows"]), "quotes": len(a["quotes"]), "quote": quote.get("no"),
           "page": quote.get("page"), "lang_is": case.get("lang") or language(case["question"])}
    out += [f"{k}: {got[k]!r}, expected {want[k]!r}" for k in got if k in want and got[k] != want[k]]
    out += [f"not in the text: {w!r}" for w in want.get("text_has", []) if w not in a["text"]]
    if want.get("quote_has", "") not in quote.get("text", ""):
        out.append(f"quote: {quote.get('text')!r}")
    first, last = want.get("years", ["0000", "9999"])
    out += [f"outside {first} to {last}: {r['id']}" for r in a["rows"] if not first <= r.get("when", r["date"])[:4] <= last]
    out += [f"does not hold {want['names']}: {r['id']}" for r in a["rows"] if "names" in want and all(i["name"] != want["names"] for i in ENTRIES[r["id"]]["ingredients"])]
    out += [f"what: {r['what']}" for r in a["rows"] if want.get("what", "") not in r.get("what", "")]
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    assert wrong(case) == []


def test_enough_cases_with_unique_ids():
    assert len(CASES) >= 60 and len({c["id"] for c in CASES}) == len(CASES)
    assert sum(c["expect"]["kind"] == "none" for c in CASES) >= 15


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_an_answer_holds_only_registry_facts_and_exact_quotes(case):
    a, on = answered(case), case.get("on")
    assert set(a) >= {"kind", "text", "rows", "quotes", "covers_until"} and a["covers_until"] == REAL["covers_until"] and len(a["rows"]) <= LIMIT
    assert a["text"] and not NEVER.search(a["text"]), a["text"]
    for r in a["rows"]:
        e = ENTRIES[r["id"]]
        assert r["text"] == e["text"] and (r["status"], r["since"]) == entry_status(e, a["on"] or on)     # the day named in the question, else the day that was set
        assert "what" not in r or any((r["when"], r["what"]) == (s["date"], s["what"]) for s in e["chain"])
    for q in a["quotes"]:
        at = [n for n, o in enumerate(PAGES["orders"]) if o[:2] == [q["no"], q["date"]]]
        assert any(place[0] in at and place[1] == q["page"] and passage_text(p, place) == q["text"] for p in PAGES["passages"] for place in p["at"])


def test_conditions_have_the_same_hindi_as_the_app():
    """Every condition of an order that restricts is in Hindi, or is a legal text that a Hindi answer marks as printed."""
    app = (ROOT / "app/strings.js").read_text(encoding="utf-8")
    assert all(f"'{english}': '{hindi}'," in app for english, hindi in CONDITION_HI.items())
    for text in {e["condition_text"] for e in REAL["entries"] if e["status"] == "restricted" and e["condition_text"]}:
        assert text in CONDITION_HI or text.startswith(("(i)", "namely")), text


def test_a_status_on_an_earlier_day():
    a = ask("S.O. 6091(E)", REAL, PAGES, "2025-12-28")
    assert "prohibited" not in a["text"] and all(r["status"] is None for r in a["rows"])


def test_hostile_and_long_questions_get_an_answer():
    for q in (None, 12, "\x00\x01", "a" * (LONGEST + 1), "nimesulide " * 27, "((((((((((" * 20, "\\d+[", "क" * 299, "🙂" * 50, "S.O. " * 60, "%s {no} {0}", "\u202enimesulide", "=1+1", "++++", "1 2 3 4 5 6 7 8 9"):
        a = ask(q, REAL, PAGES)
        assert a["kind"] in ("check", "list", "changes", "quote", "none") and a["text"] and "{" not in a["text"], q
    assert ask("a" * (LONGEST + 1), REAL, PAGES)["key"] == "long"


def test_it_answers_without_the_pages():
    assert ask("why was nimesulide above 100 mg banned", REAL, None)["kind"] == "check"
    assert ask("which vaccines", REAL, None)["kind"] == "none"


def test_quotes_are_on_the_page_they_name():
    """Ten passages from ten files, looked up again on the page of the PDF itself."""
    pdfium = pytest.importorskip("pypdfium2")
    files = {}
    for manifest, folder in (("manifest.csv", "gazettes"), ("manifest_scans.csv", "gazettes_scans"), ("manifest_text_copies.csv", "gazettes_text_copies")):
        for row in csv.DictReader((ROOT / "data" / manifest).open(encoding="utf-8")):
            files[row.get("sha256")] = ROOT / "data" / folder / (row.get("file") or "-")

    def bare(s):
        return "".join(re.findall(r"[A-Za-z0-9]", s))
    seen, step = set(), len(PAGES["passages"]) // 10
    for p in PAGES["passages"][5::step]:
        order, page = p["at"][-1][:2]
        file = files.get(PAGES["files"][PAGES["orders"][order][2]]["sha256"])
        if not file or not file.is_file():
            continue
        doc = pdfium.PdfDocument(file)
        words = "".join(bare(doc[n].get_textpage().get_text_range()) for n in range(page - 1, min(page + 1, len(doc))))      # a sentence may run on to the next page
        assert bare(passage_text(p, p["at"][-1]))[:120] in words, (PAGES["orders"][order], page)
        seen.add(file)
    if not seen:
        pytest.skip("the PDFs are not here")


def test_the_page_file_is_small_enough_for_a_phone():
    import gzip
    assert len(gzip.compress((ROOT / "work/ask/passages.json").read_bytes())) < 600_000
