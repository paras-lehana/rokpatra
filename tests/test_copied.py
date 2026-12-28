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


def read(order=ALL + "the drug Paracetamol with immediate effect.", head=BAN, day="TUESDAY, MARCH 5, 2024", off=(), page=None, **change):
    """Both readings say the same: reading A is made from what the rules read in reading B, then changed."""
    b = parse_b(f"1. NEW DELHI, {day}\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {head}{order}\n4. NOT ON PAGE\n5. नई दिल्ली, 5 मार्च, 2024 का.आ. 1101(अ)")
    a = {k: v for k, v in b.items() if k != "_meta"} | change
    b.update(change)
    raw = json.dumps(a, ensure_ascii=False)
    return decide_document(parse_a(raw), b, {"min_token_prob": 0.5}, raw, off=off, page_text=page)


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
    ("scope", "limit_words", dict(order="restricts the sale of the drug Paracetamol subject to the following conditions (i) only in strength of 500 mg; and (ii) for adults only.",
                                  action="restrict", scope="only in strength of 500 mg")),
    ("scope", "words_left", dict(order=ALL + "all parenteral preparations containing the drug Paracetamol.", scope=None, drugs=drug("Paracetamol", ("Paracetamol", None)))),
    ("scope", "words_left", dict(order="rescinds the notification S.O. 756(E), dated the 10th March, 2016 in so far as it relates to the drug Paracetamol.", action="revoke", scope=None)),
    ("scope", "words_left", dict(order=ALL + "the drug Paracetamol with effect from the 1st January, 2025.", scope=None)),
    ("drugs", "words_left", dict(order=ALL + "the drug Cefixime + Azithromycin:-\nCefixime + Linezolid", drugs=drug("Cefixime + Azithromycin", ("Cefixime", None), ("Azithromycin", None)))),
    ("drugs", "words_left", dict(order=ALL + "Ophthalmic formulations of Chloramphenicol.", drugs=drug("Ophthalmic formulations of Chloramphenicol", ("Ophthalmic", None)))),
    ("drugs", "words_left", dict(order=ALL + "combination of Atropine with Paracetamol or Analgin.", drugs=drug("combination of Atropine with Paracetamol or Analgin", ("Atropine", None), ("Paracetamol or Analgin", None)))),
    ("scope", "scope_of_some", dict(order=ALL + "the following drugs, namely:- 1. Nimesulide for use in children below 12 years of age. 2. Cisapride.", scope="for use in children below 12 years of age")),
    ("drugs", "one_or_two", dict(order=ALL + "the drugs Astemizole and Terfenadine.", drugs=drug("Astemizole and Terfenadine", ("Astemizole", None), ("Terfenadine", None)))),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the following drugs, namely:- 2. Cisapride 3. Rofecoxib")),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the following drugs, namely:- (a) Cisapride (c) Rofecoxib")),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the following ten drugs, namely:- 1. Cisapride 2. Rofecoxib")),
    ("drugs", "list_has_a_gap", dict(order=ALL + "the drug Cisapride and")),
    ("action", "other_words", dict(order="exempts the drug Paracetamol from the notification which prohibits its sale.", action="prohibit")),
    ("action", "other_words", dict(order="makes this amendment: after the words “test”, the words “and export” shall be inserted.", action="prohibit")),
    ("action", "other_words", dict(order="rescinds the notification S.O. 756(E) and prohibits the sale of the drug Paracetamol.", action="revoke")),
    ("action", "line_left_out", dict(order=ALL + "the following drugs, namely:- 1. Cisapride\n2. निमेसुलाइड और उसके सभी फ़ार्मूलेशन and its")),
    ("acts_on", "number_left_out", dict(order="rescinds the notifications S.O. 756(E), 757(E) and 758(E), dated the 10th March, 2016.", action="revoke", acts_on=[{"notification_no": "S.O. 756(E)", "date": "2016-03-10"}])),
    ("acts_on", "ocr_shows_more", dict(page="S.O. 1101(E).- In supersession of the notification S.O. 756(E), the Central Government hereby prohibits", acts_on=[])),
    ("acts_on", "ocr_shows_more", dict(order="rescinds the notification S.O. 290(E), dated the 10th March, 2016.", action="revoke", acts_on=[{"notification_no": "S.O. 290(E)", "date": "2016-03-10"}], page="hereby rescinds S.O. 29cE)")),
    ("action", "ocr_shows_more", dict(page="The following draft of a notification is hereby published. Objections and suggestions may be sent")),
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


REASONS_ONLY = "Whereas the Central Government is satisfied that the drug Paracetamol is likely to involve risk; And whereas the Board has examined the matter;"


def test_the_reasons_for_an_order_are_not_the_order():
    """Page 1 of 2: "nothing is stopped" would be the wrong answer to a ban that stands on the next page."""
    d = read(order=REASONS_ONLY, head="", action="none", drugs=[], scope=None, legal_section=None)
    assert all(d[f]["status"] != "accept" and "order_not_seen" in codes(d[f]) for f in ("action", "drugs", "scope", "legal_section"))


@pytest.mark.parametrize("shown, accepted", [("S.O. 1101(E)", True), ("8.0. 1101(E)", True), ("S.O. 1107(E)", False), ("a page without any number", True)])
def test_without_a_hindi_number_ordinary_ocr_must_show_the_same_number(shown, accepted):
    raw = f"1. NEW DELHI, TUESDAY, MARCH 5, 2024\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {BAN}{ALL}the drug Paracetamol.\n4. NOT ON PAGE\n5. NOT ON PAGE"
    b = parse_b(raw); a = json.dumps({k: v for k, v in b.items() if k != "_meta"})
    d = decide_document(parse_a(a), b, {"min_token_prob": 0.5}, a, page_text=f"New Delhi, the 5th March, 2024 {shown} hereby prohibits")["notification_no"]
    assert (d["status"] == "accept") == accepted and ("ocr_shows_more" in codes(d)) != accepted


def test_ordinary_ocr_can_show_that_there_is_no_earlier_order():
    """Reading A gave the order's own number as an earlier order. When OCR saw the order and no word about another one, "none" stands."""
    b = parse_b(f"1. NOT ON PAGE\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {BAN}{ALL}the drug Paracetamol.\n4. NOT ON PAGE\n5. NOT ON PAGE")
    a = json.dumps({**{k: v for k, v in b.items() if k != "_meta"}, "acts_on": [{"notification_no": "S.O. 1101(E)", "date": "2024-03-05"}]})
    page = "New Delhi, the 5th March, 2024 S.O. 1101(E).- {} the Central Government hereby prohibits"
    said = lambda text: codes(decide_document(parse_a(a), b, {"min_token_prob": 0.5}, a, page_text=page.format(text))["acts_on"])
    assert "own_number_given" not in said("Whereas") and "own_number_given" in said("In supersession of the notification")


@pytest.mark.parametrize("raw", ['{"drugs": [{"text": "Paracetamol", "ingredients": 7}]}', '{"drugs": ' + "[" * 3000])
def test_a_broken_answer_is_read_without_a_crash(raw):
    assert set(parse_a(raw)) >= {"drugs", "_meta"}
