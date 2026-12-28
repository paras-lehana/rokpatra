"""The words that reading B copied are held against an answer on which both readings agree (rokpatra/copied.py)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rokpatra.copied import REASONS, RULES  # noqa: E402
from rokpatra.gate import codes, decide_document  # noqa: E402
from rokpatra.normalise import norm  # noqa: E402
from rokpatra.parse import parse_a, parse_b  # noqa: E402

BAN = "Now, therefore, in exercise of the powers conferred by section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940), the Central Government hereby "
ALL = "prohibits the manufacture for sale, sale and distribution of "


def read(order=ALL + "the drug Paracetamol with immediate effect.", head=BAN, day="TUESDAY, MARCH 5, 2024", off=(), **change):
    """Both readings say the same: reading A is made from what the rules read in reading B, then changed."""
    b = parse_b(f"1. NEW DELHI, {day}\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {head}{order}\n4. NOT ON PAGE\n5. नई दिल्ली, 5 मार्च, 2024 का.आ. 1101(अ)")
    a = {k: v for k, v in b.items() if k != "_meta"} | change
    b.update(change)
    raw = json.dumps(a, ensure_ascii=False)
    return decide_document(parse_a(raw), b, {"min_token_prob": 0.5}, raw, off=off)


def drug(text, *ingredients):
    return [{"text": text, "ingredients": [{"name": n, "strength": s} for n, s in ingredients]}]


def test_a_plain_ban_passes_every_rule():
    assert {f: d["status"] for f, d in read().items()} == dict.fromkeys(read(), "accept")


@pytest.mark.parametrize("field, code, given", [
    ("scope", "limit_words", dict(order=ALL + "the drug Paracetamol except for export.", scope=None)),
    ("scope", "limit_words", dict(order=ALL + "the drug Paracetamol for use in children below 12 years.", scope=None)),
    ("scope", "limit_words", dict(order="prohibits the import of the drug Paracetamol.", scope=None)),
    ("scope", "only_one_act", dict(order="prohibits the sale of the drug Paracetamol.", scope=None)),
    ("scope", "only_one_act", dict(order="prohibits the manufacture for sale of the drug Paracetamol.", scope=None)),
    ("scope", "should_be_there", dict(order="restricts the manufacture and sale of the drug Paracetamol.", action="restrict", scope=None)),
    ("scope", "should_be_there", dict(order=ALL + "the following drug, namely:-", scope=None, drugs=drug("Paracetamol", ("Paracetamol", None)))),
    ("drugs", "strength_not_placed", dict(drugs=drug("Paracetamol 650 mg", ("Paracetamol", None)))),
    ("drugs", "strength_not_placed", dict(drugs=drug("Paracetamol not more than 325 mg", ("Paracetamol", "325 mg")))),
    ("drugs", "not_copied", dict(drugs=drug("Paracetamol gel", ("Paracetamol", None)))),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the following drugs, namely:- 1. Paracetamol 2. Cisapride 4. Rofecoxib")),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the following drugs, namely:- 1. Paracetamol 2. drug 3. Rofecoxib")),
    ("action", "other_words", dict(order=ALL + "the drug Paracetamol, which order was stayed.")),
    ("action", "other_words", dict(order="amends the list, and serial number 5 shall be omitted.", action="amend")),
    ("acts_on", "should_be_there", dict(order="amends the notification.", action="amend", acts_on=[])),
    ("acts_on", "should_be_there", dict(order="in supersession of the notification " + ALL + "the drug Paracetamol.", acts_on=[])),
    ("acts_on", "start_not_copied", dict(head="the Central Government hereby ", acts_on=[])),
    ("acts_on", "start_not_copied", dict(head="Now, therefore, in exercise of the powers conferred by section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940) prohibited ", acts_on=[])),
    ("drugs", "list_has_a_gap", dict(order="makes the following rules: in Schedule H1 the following serial number and entry shall be inserted, namely:- “48. टैपेटाडॉल”.", drugs=[])),
    ("acts_on", "not_in_the_order", dict(order="makes the following rules further to amend the Drugs Rules, 1945.", action="none", acts_on=[{"notification_no": "G.S.R. 656(E)", "date": "2020-10-20"}])),
    ("publication_date", "weekday_differs", dict(day="MONDAY, MARCH 5, 2024")),
    ("order_date", "weekday_differs", dict(day="MONDAY, MARCH 5, 2024")),
    ("order_date", "days_apart", dict(day="WEDNESDAY, JUNE 5, 2024")),
])
def test_agreement_is_not_enough(field, code, given):
    d = read(**given)[field]
    assert d["status"] != "accept" and code in codes(d)
    assert code not in codes(read(off=("copied",), **given)[field])


def test_words_that_do_not_limit_are_no_objection():
    for order in ("prohibits the import, manufacture for sale, sale and distribution of the drug Paracetamol.", ALL + "the drug Paracetamol for human use."):
        d = read(order)
        assert d["scope"]["status"] == "accept", d["scope"]


def test_a_strength_that_is_placed_is_no_objection():
    d = read(ALL + "the drug Nimesulide 100 mg.", drugs=drug("Nimesulide 100 mg", ("Nimesulide", "100mg")))
    assert d["drugs"]["status"] == "accept"


def test_every_rule_has_a_sentence():
    assert {code for code, _, _ in RULES} == set(REASONS)


def test_an_exception_stays_with_its_own_drug():
    one, other = "for human use except injection; for animal use", "for human use; for animal use except injection"
    assert norm("scope", one) != norm("scope", other) and norm("scope", one) == norm("scope", "for animal use; for human use except injection")


def test_no_earlier_order_is_not_agreed_when_reading_a_gave_a_wrong_one():
    """Reading A gave the number of the next order. Taking that out leaves "none", but that is our word and not what it read."""
    given = json.loads(json.dumps({"acts_on": [{"notification_no": "S.O. 1102(E)", "date": "2024-03-05"}]}))
    b = parse_b(f"1. NOT ON PAGE\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {BAN}{ALL}the drug Paracetamol.\n4. NOT ON PAGE\n5. NOT ON PAGE")
    raw = json.dumps({**{k: v for k, v in b.items() if k != "_meta"}, **given})
    d = decide_document(parse_a(raw), b, {"min_token_prob": 0.5}, raw)["acts_on"]
    assert d["value"] == [] and d["status"] == "review" and "own_number_given" in codes(d)
