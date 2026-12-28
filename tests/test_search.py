"""pytest tests/test_search.py     data/ask_cases.json, and the promise that an answer holds only registry facts and exact quotes."""
import csv
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra import search  # noqa: E402
from rokpatra.lookup import entry_status  # noqa: E402
from rokpatra.messages import reply  # noqa: E402
from rokpatra.search import CONDITION_HI, LIMIT, LONGEST, ask, language, passage_text, written_days  # noqa: E402

SHARED = json.loads((ROOT / "data/ask_cases.json").read_text(encoding="utf-8"))
CASES, HINDI = SHARED["cases"], SHARED["everyday_hindi"]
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


def started_later(registry):
    """The registry with one order of 2001 that takes force on 1 January 2002, as G.S.R. 170(E) of 12 March 2001 says itself."""
    out = json.loads(json.dumps(registry))
    for e in out["entries"]:
        if (e["no"], e["date"]) == ("G.S.R. 170(E)", "2001-03-12"):
            e["status_since"] = e["chain"][0]["date"] = "2002-01-01"
            e["chain"][0]["what"] = "Prohibited by G.S.R. 170(E), printed on 2001-03-12"
    return out


def test_the_first_day_of_an_order_is_never_given_as_its_date():
    reg, drug = started_later(REAL), "nitrofurantoin + trimethoprim tablet"
    say = lambda q, lang="en", on=None: ask(q, reg, PAGES, on, lang)["text"]
    assert "An order that started later may cover it: G.S.R. 170(E) of 12 Mar 2001, in force from 1 Jan 2002." in say(drug + " on 1 June 2001")
    assert "वह 1 जनवरी 2002 से लागू हुआ: 12 मार्च 2001 का G.S.R. 170(E)" in say(drug + " on 1 June 2001", "hi")
    assert say(drug + " on 1 January 2002").endswith("matches G.S.R. 170(E) of 12 Mar 2001: prohibited.")
    assert say("G.S.R. 170(E)", on="2001-06-01") == "G.S.R. 170(E) of 12 Mar 2001 had not started on that day."
    assert say("G.S.R. 170(E)", on="2001-01-01") == "G.S.R. 170(E) of 12 Mar 2001 had not been made on that day."


@pytest.mark.parametrize("text,said,odd", [
    ("on 15/06/2024", "2024-06-15", None), ("15.6.2024", "2024-06-15", None), ("dated 1/6/24", "2024-06-01", None), ("2024/6/5", "2024-06-05", None), ("15062024", "2024-06-15", None),
    ("15th June, 2024", "2024-06-15", None), ("June 5th, 2019", "2019-06-05", None), ("15 जून 2020 को", "2020-06-15", None), ("Jan '20", "january 2020", None), ("05/2019", "may 2019", None),
    ("on 31.6.2024", "", "31.6.2024"), ("29/02/2023", "", "29/02/2023"), ("on 31 February 2020", "", "31 February 2020"), ("2024-13-01", "", "2024-13-01"), ("on 15 June", "", "15 June"), ("on 15/6", "", "on 15/6"),
    ("exp 04/2028", "", None), ("Mfg. 12.05.2025", "", None), ("valid till 31/12/2028", "", None), ("glimepiride 2/15/850 mg", "2/15/850 mg", None), ("vitamins 40/5/12", "40/5/12", None), ("100 mg may cause", "may cause", None),
    ("bill 20/5/14", "2014-05-20", None), ("sold 20-5-14", "2014-05-20", None), ("invoice 20.5.14", "2014-05-20", None), ("बिल दिनांक 1/5/14", "2014-05-01", None), ("20251201", "2025-12-01", None), ("w.e.f. 1.5.2014", "2014-05-01", None),
    ("01 05 2016", "2016-05-01", None), ("2016 may 1", "2016-05-01", None), ("on first december 2025", "2025-12-01", None), ("पहली मई 2014 को", "2014-05-01", None), ("in may 14", "may 2014", None), ("early 2016", "", "early 2016"),
    ("metformin 7.5/1000 mg", "7.5/1000 mg", None), ("1/7.5/1000 mg tablet", "1/7.5/1000 mg", None), ("EXP DEC/26", "", None), ("exp 12/DEC/26", "", None), ("batch AB12 05/2026", "", None), ("expired may 2026", "", None),
    ("date of manufacture 05/2025", "", None), ("made in may 2025", "", None), ("packing date 05/2025", "", None)])
def test_days_as_people_write_them(text, said, odd):
    line, wrong = written_days(text)
    assert wrong == odd and said in line and (odd is None or odd not in line)


def test_everyday_hindi_names_the_ban():
    assert len(HINDI["sentences"]) >= 100
    lost = [q for q in HINDI["sentences"] if (ask(q, REAL, PAGES)["rows"] or [{}])[0].get("status") != "prohibited" or HINDI["order"] not in ask(q, REAL, PAGES)["text"] + reply(q, REAL)["text"] or HINDI["order"] not in reply(q, REAL)["text"]]
    assert lost == []


def test_a_list_for_a_day_we_have_not_read_yet():
    """On the last day we have read, the day after and today, the list is the one of the last day, and it says so. It is never "nothing"."""
    last = REAL["covers_until"]
    next_day = (date.fromisoformat(last) + timedelta(1)).isoformat()
    today = ask("which medicines are banned today", REAL, PAGES)["total"]
    for day in {last, next_day, REAL["built_on"]}:
        for q in ("which medicines are banned on " + day, day + " को कौन सी दवाएँ बंद हैं"):
            a = ask(q, REAL, PAGES)
            assert (a["kind"], a["total"], a["on"]) == ("list", today, None) and str(int(last[:4])) in a["text"], a["text"]


def test_no_word_of_the_lists_stops_the_answer():
    """Any word of ours beside a medicine and a form: "nimesulide gel/tablet" once gave no answer at all."""
    words = {w for name in ("SALTS", "PRINTED", "OTHER_UNITS", "CLASSES", "SLOW", "EATEN", "JOINS", "MARKS", "PIECES", "COUNTED") for w in getattr(search, name)}
    for w in sorted(words) + "gel soap kit dry bacha shrimp child excipient syrup drops cream injection".split():
        a, m = ask(f"nimesulide {w}/tablet", REAL, PAGES), reply(f"nimesulide {w}, 3 tablets", REAL)
        assert a["text"] and m["text"], w
    for w in search.ORDINARY | search.STOP:
        search.strange(search.read(f"nimesulide {w}/tablet", REAL))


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
