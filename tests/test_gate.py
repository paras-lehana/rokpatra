import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rokpatra import gate  # noqa: E402
from rokpatra.gate import codes, decide, decide_document  # noqa: E402
from rokpatra.normalise import FIELDS  # noqa: E402
from rokpatra.parse import parse_a, parse_b  # noqa: E402

T = {"min_token_prob": 0.9}
ORDER = {"notification_no": "G.S.R. 885(E)", "order_date": "2009-12-11", "publication_date": "2009-12-11", "legal_section": "26A", "action": "prohibit",
         "drugs": [{"text": "Rimonabant", "ingredients": [{"name": "Rimonabant", "strength": None}]}], "scope": None,
         "acts_on": [{"notification_no": "G.S.R. 578(E)", "date": "1983-07-23"}]}
B = """1. NEW DELHI, FRIDAY, DECEMBER 11, 2009/AGRAHAYANA 20, 1931
2. New Delhi, the 11th December, 2009
G.S.R. 885(E)
3. Now, therefore, in exercise of the powers conferred by Section 26A of the Drugs and Cosmetic Act, 1940 (23 of 1940), the Central Government hereby makes the following further amendment in the notification of the Government of India in the Ministry of Health and Family Welfare number G.S.R. 578(E), dated the 23rd July, 1983, namely :-
In the Table appended to the said notification, Sl. Number 59 and entries relating thereto, the following serial number and entry shall be inserted, namely :-
"60. Rimonabant."
4. G.S.R. 578(E), dated the 23rd July, 1983
5. नई दिल्ली, 11 दिसम्बर, 2009
सा.का.नि. 885(अ)"""


def run(b=B, tokens=None, off=(), thresholds=T, page_text=None, **change):
    raw = json.dumps({**ORDER, **change}, ensure_ascii=False)
    return decide_document(parse_a(raw), parse_b(b) if b is not None else None, thresholds, raw, tokens, off, page_text)


def test_two_agreeing_readings_are_accepted():
    d = run()
    assert {f: d[f]["status"] for f in FIELDS} == dict.fromkeys(FIELDS, "accept")
    assert d["scope"]["value"] is None and "not_stated" in codes(d["scope"]) and "hindi_agrees" in codes(d["notification_no"])
    assert all("no_token_probability" in codes(d[f]) for f in FIELDS)                   # skipped, and said so


def test_an_order_left_out_by_reading_a_goes_to_review():
    d = run(acts_on=[])["acts_on"]                                                      # seen with the real G.S.R. 885(E)
    assert d["status"] == "review" and "earlier_order_left_out" in codes(d) and "G.S.R. 578(E)" in " ".join(d["reasons"])


def test_the_left_out_order_is_caught_even_when_the_operative_text_hides_it():
    b = B.replace("number G.S.R. 578(E), dated the 23rd July, 1983, namely", "of 1983, namely")
    d = run(b, acts_on=[{"notification_no": "G.S.R. 49(E)", "date": "1984-01-31"}])["acts_on"]
    assert d["status"] == "review" and "earlier_order_left_out" in codes(d)


def test_hindi_is_a_second_witness():
    d = run(B.replace("885(अ)", "886(अ)"))
    assert d["notification_no"]["status"] == "review" and "hindi_differs" in codes(d["notification_no"]) and d["order_date"]["status"] == "accept"
    d = run(B.replace("11 दिसम्बर", "17 दिसम्बर"))
    assert d["order_date"]["status"] == "review" and d["notification_no"]["status"] == "accept"
    d = run(B.split("5. नई")[0] + "5. NOT ON PAGE")
    assert d["notification_no"]["status"] == d["order_date"]["status"] == "accept" and "no_second_witness" in codes(d["order_date"])


def test_missing_series_is_filled_from_b_and_recorded():
    d = run(notification_no="885(E)")["notification_no"]
    assert d == {**d, "status": "accept", "value": "G.S.R. 885(E)"} and "series_filled" in codes(d)
    d = run(B.replace("G.S.R. 885(E)", "885(E)").replace("सा.का.नि. ", ""), notification_no="885(E)")["notification_no"]
    assert d["status"] == "review"                                                      # nobody shows the series


def test_differences_and_bad_forms_go_to_review():
    d = run(legal_section="26B", order_date="2009-12-17", notification_no="703")
    assert [d[f]["status"] for f in ("legal_section", "order_date", "notification_no")] == ["review"] * 3
    assert "readings_differ" in codes(d["legal_section"]) and "dates_out_of_order" in codes(d["order_date"]) and "bad_form" in codes(d["notification_no"])
    d = run(drugs=[{"text": "Rimonabant", "ingredients": [{"name": "Rirnonabant", "strength": None}]}])["drugs"]
    assert d["status"] == "review" and d["value"][0]["ingredients"][0]["name"] == "Rirnonabant"


def test_only_real_sections_of_the_drugs_act_are_believed():
    """Letters stand on some of its sections only. The text of the Act is not in this project, so the list is written by hand in gate.py."""
    both = lambda section: run(B.replace("Section 26A", f"section {section}"), legal_section=section)["legal_section"]
    for section in ("26A", "26B", "10A", "12", "18", "33", "33P"):
        assert both(section)["status"] == "accept", section
    for section in ("35A", "11B", "26C", "45"):
        d = both(section)
        assert d["status"] == "review" and "bad_form" in codes(d) and section in d["value"], section
    real = "3A 5 7A 10A 12 17B 18 22 26A 26B 27A 28A 28B 32B 33 33EEB 33EEC 33EED 33KA 33N 33P 34AA 36AB 36AE 38"
    assert not gate._no_such_section("legal_section", real.replace(" ", ",")) and not gate._no_such_section("legal_section", "Sections 12 and 33(1)")
    assert not gate._no_such_section("legal_section", None) and "35A, 39A" in gate._no_such_section("legal_section", "12, 35A, 39A")[0]


def test_one_empty_reading_is_a_difference_and_keeps_the_value_for_the_person():
    d = run(order_date=None)["order_date"]
    assert d["status"] == "review" and d["value"] == "2009-12-11"


def test_damage_marks_mean_abstain():
    assert run(scope="<IDK>")["scope"]["status"] == "abstain"
    d = run(drugs=[{"text": "<partial_blur>Rimonabant</partial_blur>", "ingredients": []}])["drugs"]
    assert d["status"] == "abstain" and d["value"] is None and "damaged" in codes(d)
    assert run(B.replace("4. G.S.R. 578(E), dated the 23rd July, 1983", "4. <IDK>"))["acts_on"]["status"] == "abstain"
    assert {x["status"] for x in run("<IDK>").values()} == {"abstain"}


def test_empty_is_only_accepted_on_a_readable_page():
    assert decide("scope", None, None, None, T)["status"] == "abstain"                  # nothing shows that the page was readable
    assert run(b="")["scope"]["status"] == "abstain"
    assert run()["scope"]["status"] == "accept"


def test_a_page_cut_above_the_drug_gives_no_answer_about_drugs():
    b = "1. NEW DELHI, FRIDAY, DECEMBER 11, 2009\n2. New Delhi, the 11th December, 2009 G.S.R. 885(E)\n3. NOT ON PAGE\n4. NOT ON PAGE\n5. NOT ON PAGE"
    d = run(b, action=None, drugs=[], acts_on=[], legal_section=None)
    assert {f: d[f]["status"] for f in ("legal_section", "action", "drugs", "scope", "acts_on")} == dict.fromkeys(("legal_section", "action", "drugs", "scope", "acts_on"), "abstain")
    assert d["notification_no"]["status"] == d["order_date"]["status"] == "accept"
    d = run(B.replace('"60. Rimonabant."', ""), drugs=[])["drugs"]
    assert d["status"] == "abstain" and "ban_without_drug" in codes(d)


def test_a_page_that_is_not_a_gazette_order():
    d = decide_document(parse_a('{"notification_no": null, "action": "none", "drugs": [], "scope": null, "acts_on": []}'),
                        parse_b("1. NOT ON PAGE\n2. NOT ON PAGE\n3. Take one tablet daily after food as directed.\n4. NOT ON PAGE\n5. NOT ON PAGE"), T)
    assert {d[f]["status"] for f in ("action", "drugs", "scope", "acts_on")} == {"abstain"}


def test_the_rules_for_the_whole_document_can_be_switched_off():
    b = B.replace("Drugs and Cosmetic Act", "Environment (Protection) Act")
    assert run(b)["drugs"]["status"] == "abstain" and "other_law" in codes(run(b)["drugs"]) and "(Environment (Protection) Act)" in run(b)["drugs"]["reasons"][0]
    assert run(b)["notification_no"]["status"] == "accept" and run(b, off=("document",))["drugs"]["status"] == "accept"
    alone = decide_document(parse_a(json.dumps(ORDER)), None, T, off=("second_reading", "hand_off", "hindi"))
    assert {x["status"] for x in alone.values()} == {"accept"}                          # these rules need the copied words, so without them they do not speak


def test_cut_off_answers_go_to_review():
    raw = json.dumps(ORDER)
    raw = raw[:raw.index('"acts_on"')]
    d = decide_document(parse_a(raw), parse_b(B), T, raw)
    assert d["acts_on"]["status"] == "review" and "cut_off" in codes(d["acts_on"]) and d["drugs"]["status"] == "accept"


def test_token_probability():
    raw = json.dumps(ORDER, ensure_ascii=False)
    at = raw.index("Rimonabant")
    tokens = [[raw[i:i + 5], math.log(0.55 if i < at + 10 and i + 5 > at else 0.999)] for i in range(0, len(raw), 5)]
    d = run(tokens=tokens)
    assert d["drugs"]["status"] == "review" and "low_probability" in codes(d["drugs"]) and d["action"]["status"] == "accept"
    assert run(tokens=tokens, thresholds={"min_token_prob": 0.5})["drugs"]["status"] == "accept"
    assert run(tokens=tokens, off=("probability",))["drugs"]["status"] == "accept"
    assert decide("action", "prohibit", "prohibit", math.log(0.5), T)["status"] == "review"


def test_no_second_reading_never_accepts():
    assert {x["status"] for x in run(b=None).values()} <= {"review", "abstain"}
    assert run(b=None, off=("second_reading", "hand_off", "hindi"))["action"]["status"] == "accept"      # only for the ablation table


def test_every_reason_has_a_sentence_and_every_status_is_known():
    for d in (run(), run(acts_on=[]), run("<IDK>"), run(b=None), run(scope="<IDK>")):
        for x in d.values():
            assert x["status"] in ("accept", "review", "abstain") and x["reasons"] and all(c in gate.REASONS | gate.HOLDS for c in codes(x))
            assert x["status"] != "abstain" or x["value"] is None


@pytest.mark.parametrize("check", gate.CHECKS)
def test_switching_a_check_off_never_makes_the_gate_stricter(check):
    rank = {"accept": 0, "review": 1, "abstain": 2}
    for change in ({}, {"acts_on": []}, {"legal_section": "26B"}, {"legal_section": "35A"}, {"notification_no": "885"}, {"notification_no": "S.O. 000(E)"}, {"scope": "<IDK>"}):
        off = (check, "hand_off", "hindi") if check == "second_reading" else (check,)
        with_, without = run(**change), run(off=off, **change)
        assert all(rank[without[f]["status"]] <= rank[with_[f]["status"]] for f in FIELDS)


def in_the_middle(own, hindi, page_text=None):
    """An order inside a gazette with many: no heading of the gazette on its pages, and the Hindi below it is of the next order."""
    b = B.replace("1. NEW DELHI, FRIDAY, DECEMBER 11, 2009/AGRAHAYANA 20, 1931", "1. NOT ON PAGE").replace("885(E)", own).replace("885(अ)", hindi)
    return run(b, page_text=page_text, notification_no=f"G.S.R. {own}", publication_date=None)["notification_no"]


def test_the_hindi_of_the_next_order_is_no_objection():
    d = in_the_middle("885(E)", "886(अ)", "New Delhi, the 11th December, 2009 G.S.R. 885(E). In exercise of")
    assert d["status"] == "accept" and "hindi_is_next" in codes(d)


@pytest.mark.parametrize("page_text", [None, "", "G.S.R. 886(E).", "page 885 of 900", "1885(E)"])
def test_the_hindi_of_the_next_order_needs_ordinary_ocr_to_agree(page_text):
    """When both readings misread 886 as 885 it looks just the same."""
    d = in_the_middle("885(E)", "886(अ)", page_text)
    assert d["status"] == "review" and "hindi_differs" in codes(d)


@pytest.mark.parametrize("own, hindi", [("885(E)", "884(अ)"), ("885(E)", "887(अ)"), ("885(E)", "835(अ)")])
def test_any_other_hindi_number_still_goes_to_review(own, hindi):
    assert "hindi_differs" in codes(in_the_middle(own, hindi))


OCR = "New Delhi, the 11th December, 2009\n\n{} In exercise of the powers\n\nNew Delhi, the 11th December, 2009\n\nG.S.R. 886(E). In exercise"


@pytest.mark.parametrize("first, accepted", [("G.S.R. 886(E).", True), ("8.0. 886(E).", True), ("G.S.R. 885(E).", False), ("G.S.R. 8B5(E).", False), ("", False)])
def test_inside_a_gazette_the_number_must_be_the_first_one_that_ordinary_ocr_read(first, accepted):
    """Seen with a tilted page of S.O. 4703(E): both readings took 4704 from the Hindi heading of the next order, and so agreed."""
    d = in_the_middle("886(E)", "886(अ)", OCR.format(first))
    assert (d["status"] == "accept") == accepted and ("ocr_lacks_number" in codes(d)) != accepted


def test_on_the_first_page_of_a_gazette_the_next_number_in_hindi_is_a_difference():
    assert "hindi_differs" in codes(run(B.replace("885(अ)", "886(अ)"))["notification_no"])
