"""pytest tests/test_messages.py     data/message_cases.json, and the size of every reply."""
import json
import random
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.messages import LONGEST, measure, reply  # noqa: E402

CASES = json.loads((ROOT / "data/message_cases.json").read_text(encoding="utf-8"))["cases"]
REAL = json.loads((ROOT / "app/registry.json").read_text(encoding="utf-8"))
NEVER = re.compile(r"\bsafe\b|\ballowed\b|\bapproved\b|!|सुरक्षित|[<>{}]", re.I)


def typed(case):
    text = case["text"]
    return (text * (case["chars"] // len(text) + 1))[:case["chars"]] if "chars" in case else text


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    want, r = case["expect"], reply(typed(case), REAL, case.get("lang"))
    assert r["result"] == want["result"], r["text"]
    assert r["parts"] <= want.get("parts", 2) and r["parts"] == measure(r["text"])[1]
    assert r["lang"] == want.get("lang_is", r["lang"]) and r["text"].startswith(want.get("starts", ""))
    assert not [w for w in want.get("has", []) if w not in r["text"]], r["text"]
    assert not [w for w in want.get("lacks", []) if w in r["text"]], r["text"]
    assert not NEVER.search(r["text"]), r["text"]


def test_enough_cases_with_unique_ids():
    assert len(CASES) >= 40 and len({c["id"] for c in CASES}) == len(CASES)


def test_letters_and_parts():
    assert measure("a" * 160) == (160, 1) and measure("a" * 161) == (161, 2) and measure("a" * 306) == (306, 2) and measure("a" * 307)[1] == 3
    assert measure("क" * 70) == (70, 1) and measure("क" * 71) == (71, 2) and measure("क" * 134) == (134, 2) and measure("क" * 135)[1] == 3
    assert measure("[") == (2, 1)


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_every_order_fits_two_parts(lang):
    """The ingredients and the number of every entry, sent as they are printed. A reply about a stopped medicine always names an order, its year and whom to show it to."""
    for e in REAL["entries"]:
        names = " + ".join(i["name"] for i in e["ingredients"])
        for text in (names, names.upper() + " TABLET", f"{e['no']} {e['date'][:4]}"):
            r = reply(text, REAL, lang)
            assert r["parts"] <= 2, r["text"]
            if r["result"] == "MATCH":
                assert re.search(r"(G\.S\.R\.|S\.O\.) \d+\(E\)", r["text"]) and re.search(r"(19|20)\d\d", r["text"]), r["text"]
                assert ("doctor or pharmacist" if lang == "en" else "डॉक्टर") in r["text"], r["text"]


def test_a_past_day_names_the_order_of_that_day():
    three = "glimepiride 2 pioglitazone 15 metformin 850"
    assert "S.O. 807(E) of 10 Mar 2016" in reply(three, REAL, on="2016-05-01")["text"] and "S.O. 4472(E) of 7 Sep 2018" in reply(three, REAL)["text"]
    assert "S.O. 807(E) of 10 Mar 2016" in reply(three + " on 1 May 2016", REAL, on="2020-01-31")["text"]     # the day in the words counts


@pytest.mark.parametrize("day,said", [("1 May 2016", ("On 1 May 2016, ", "1.5.2016 को ")), ("31 January 2020", ("On 31 Jan 2020, ", "31.1.2020 को "))])
def test_a_day_in_the_message_is_said_and_fits_two_parts(day, said):
    for e in REAL["entries"]:
        text = " + ".join(i["name"] for i in e["ingredients"]) + " tablet for adult " + day
        for lang, lead in zip(("en", "hi"), said):
            r = reply(text, REAL, lang)
            assert r["parts"] <= 2, r["text"]
            assert r["result"] in ("NEED_MORE", "TOO_LONG", "HELP") or r["text"].startswith(lead), r["text"]


def test_hostile_text():
    rnd, alphabet = random.Random(7), "nimesulide 200mg+,;:<>&\"'=-@\t\n\\{}[]()%$#0१निमेसुलाइड\u200d\u202e🙂"
    for _ in range(300):
        r = reply("".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 200))), REAL)
        assert r["parts"] <= 2 and r["text"][0] not in "=+-@\t" and not NEVER.search(r["text"]), r["text"]
    assert reply("x" * (LONGEST + 1), REAL)["result"] == "TOO_LONG" and reply(None, REAL)["result"] == "HELP"


def test_the_first_day_of_an_order_is_never_given_as_its_date():
    reg = json.loads(json.dumps(REAL))                                          # one order of 2001 that takes force in 2002, as it says itself
    for e in reg["entries"]:
        if (e["no"], e["date"]) == ("G.S.R. 170(E)", "2001-03-12"):
            e["status_since"] = e["chain"][0]["date"] = "2002-01-01"
            e["chain"][0]["what"] = "Prohibited by G.S.R. 170(E), printed on 2001-03-12"
    text = "nitrofurantoin + trimethoprim on 1 June 2001"
    assert "G.S.R. 170(E) of 12 Mar 2001 may cover it, but only from 1 Jan 2002." in reply(text, reg)["text"]
    assert "G.S.R. 170(E), 12.3.2001, पर 1.1.2002 से लागू।" in reply(text, reg, "hi")["text"]
    assert reply("G.S.R. 170(E)", reg, on="2001-06-01")["text"].startswith("G.S.R. 170(E) of 12 Mar 2001 had not started on that day.")


def test_two_amounts_and_an_open_form_are_asked_for_in_two_parts():
    r = reply("nimesulide 100/200 mg + paracetamol 325 mg", REAL)               # the amounts are a list here
    assert r["parts"] <= 2 and r["result"] in ("CONDITIONAL", "SIMILAR", "MATCH")
