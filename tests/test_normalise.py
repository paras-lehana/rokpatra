import random
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rokpatra import normalise as N  # noqa: E402
from rokpatra.normalise import equal, is_empty, is_invalid, norm_acts_on, norm_date, norm_no, norm_scope, norm_section  # noqa: E402


def combo(*items):
    return [{"text": "x", "ingredients": [{"name": n, "strength": s} for n, s in items]}]


def names(*ns):
    return combo(*((n, None) for n in ns))


@pytest.mark.parametrize("a, b", [
    ("S.O. 722(E)", "का.आ. 722(ए)"),     ("G.S.R. 82(E)", "GSR 82 (E)"), ("S.O. 697(E)", "SO 697(E)"), ("S.O. 697(E)", "s.o.\n697 (e).—"), ("G.S.R. 82(E)", "सा.का.नि. 82(अ)"),
    ("S.O. 697(E)", "का.आ. ६९७(अ)"), ("S.O. 756 (E)", "S.O. number 756 (E)"), ("S.O. 697(E)", "Notification No. S.O. 697(E)")])
def test_numbers_that_are_the_same(a, b):
    assert equal("notification_no", a, b)


@pytest.mark.parametrize("a, b", [
    ("G.S.R. 82(E)", "82(E)"), ("G.S.R. 82(E)", "S.O. 82(E)"), ("G.S.R. 82(E)", "G.S.R. 82"), ("G.S.R. 82(E)", "G.S.R. 28(E)"), ("G.S.R. 82(E)", None)])
def test_numbers_that_are_not_the_same(a, b):
    assert not equal("notification_no", a, b)


def test_the_placeholder_from_our_prompt_is_never_a_number():
    assert is_invalid(norm_no("S.O. 000(E)")) and N.check_format("notification_no", "G.S.R. 000(E)")


@pytest.mark.parametrize("text, iso", [
    ("2011-02-10", "2011-02-10"), ("the 10th February, 2011", "2011-02-10"), ("New Delhi, the 7th September,2018", "2018-09-07"),
    ("NEW DELHI, TUESDAY, FEBRUARY 5, 2019/MAGHA 16, 1940", "2019-02-05"), ("10.02.2011", "2011-02-10"), ("नई दिल्ली, 10 फरवरी, 2011", "2011-02-10"),
    ("नई दिल्ली, १० फ़रवरी, २०११", "2011-02-10"), ("12 सितम्बर, 2019", "2019-09-12"), ("12 सितंबर 2019", "2019-09-12"), ("22nd Febuary, 1994", "1994-02-22"),
    ("नई दिल्ली, बृहस्पतिवार, फरवरी 10, 2011/माघ 21, 1932", "2011-02-10"), ("21st the December, 1945", "1945-12-21")])
def test_dates(text, iso):
    assert norm_date(text) == iso


@pytest.mark.parametrize("text", ["February, 2011", "31st February, 2011", "10th February, 2011 and 11th February, 2011", "soon", "2011"])
def test_dates_that_cannot_be_read_are_not_empty(text):
    assert is_invalid(norm_date(text)) and not equal("order_date", text, None)


def test_sections():
    assert norm_section("Section 26-A") == norm_section("26 A") == norm_section("section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940)") == "26A"
    assert norm_section("sub-section (1) of section 33 and sub-section (1) of section 12") == norm_section("12, 33") == norm_section(["33", "12"]) == "12,33"
    assert norm_section("5(2)(ix)") == "5"
    assert not equal("legal_section", "26A", "26B") and not equal("legal_section", "26A", "26")


def test_action_words_map_but_a_ban_is_not_a_suspension():
    assert equal("action", "prohibit", "Prohibited") and equal("action", "revoke", "rescinded") and equal("action", "correct", "corrigendum")
    assert not equal("action", "suspend", "ban") and not equal("action", "none", None) and is_invalid(N.norm_action("prohibits sale"))


def test_drug_order_case_and_separators_do_not_matter():
    assert equal("drugs", names("Cefixime", "Linezolid"), names("LINEZOLID", "cefixime"))
    assert equal("drugs", names("Cefixime", "Linezolid"), names("Cefixime + Linezolid")) and equal("drugs", names("A1x", "B2x"), names("A1x with B2x"))
    assert equal("drugs", names("Choline Theophyllinate"), names("Choline\n Theophyllinate"))
    assert equal("drugs", names("Phenylpropanolamine"), names("Phenylpropa-\nnolamine"))
    assert equal("drugs", names("A1x") + names("B2x"), names("B2x") + names("A1x"))


@pytest.mark.parametrize("gold, other", [
    (["Dimethicone"], ["Simethicone"]), (["Rimonabant"], ["Rirnonabant"]), (["Acelofenac"], ["Aceclofenac"]), (["R-Sibutramine"], ["Sibutramine"]),
    (["Diclofenac sodium"], ["Diclofenac"]), (["Cefixime", "Linezolid"], ["Cefixime"]), (["Cefixime"], ["Cefixime", "Linezolid"]),
    (["Nimesulide", "Nimesulide", "Paracetamol"], ["Nimesulide", "Paracetamol"]), (["Paracetamol HCl"], ["Paracetamol hydrochloride"]),
    (["Cisapride"], ["Cisapride injection"]), (["Glucose anhydrous"], ["Glucose"])])
def test_drug_changes_that_matter_are_never_hidden(gold, other):
    assert not equal("drugs", names(*gold), names(*other))


def test_a_short_prefix_keeps_its_hyphen_at_a_line_end():
    assert equal("drugs", names("R-Sibutramine"), names("R-\nSibutramine")) and not equal("drugs", names("Sibutramine"), names("R-\nSibutramine"))


def test_strength():
    assert equal("drugs", combo(("Ibuprofen", "2.0%")), combo(("ibuprofen", "2 %"))) and equal("drugs", combo(("Paracetamol", "325 mg")), names("Paracetamol 325mg"))
    assert equal("drugs", combo(("X1y", "1,000 mg")), combo(("X1y", "1000mg")))
    for other in ("500 mcg", "50 mg", "500 g", None):
        assert not equal("drugs", combo(("X1y", "500 mg")), combo(("X1y", other)))
    assert not equal("drugs", combo(("A1x", "5 mg"), ("B1x", "10 mg")), combo(("A1x", "10 mg"), ("B1x", "5 mg")))


def test_scope():
    assert equal("scope", "for human use in children below 12 years of age", "Children under twelve years, for human use")
    assert equal("scope", "for animal use", "for use in animals") and equal("scope", "for human use", "human use.")
    for other in ("for human use", "children below 2 years", "for human use in children above 12 years of age", None):
        assert not equal("scope", "for human use in children below 12 years of age", other)
    assert not equal("scope", "for human use", "for animal use") and not equal("scope", "for human use except topical", "for human use topical")
    assert not equal("scope", "topical except injection", "injection except topical")


def test_earlier_orders():
    one = [{"notification_no": "G.S.R. 578(E)", "date": "1983-07-23"}]
    assert equal("acts_on", one, ["GSR 578 (E), dated the 23rd July, 1983"]) and equal("acts_on", one * 2, one)
    assert not equal("acts_on", one, [{"notification_no": "G.S.R. 578(E)", "date": None}]) and not equal("acts_on", one, [])
    assert not equal("acts_on", one, [{"notification_no": "578(E)", "date": "1983-07-23"}])
    found = N.find_refs("in supersession of vide number S.O. 756 (E) dated the 10th March, 2016; and also 5 others, G.S.R. 29(E) dated 17th January, 2014")
    assert norm_acts_on(found) == (("GSR 29(E)", "2014-01-17"), ("SO 756(E)", "2016-03-10"))


def test_empty_and_unreadable_values():
    assert all(is_empty("scope", v) for v in (None, "", "null", "Not stated.", "N/A", [])) and not is_empty("action", "none")
    assert is_empty("drugs", [{"text": None, "ingredients": []}]) and equal("drugs", [], None) and equal("acts_on", None, [])
    assert not equal("notification_no", "blurred", None) and N.strip_marks("<partial_blur>G.S.R. 82(E)</partial_blur>") == "G.S.R. 82(E)"


def test_strict_scoring_and_rescue():
    assert equal("notification_no", "S.O. 697(E)", "S.O. 697(E)", strict=True) and not equal("notification_no", "S.O. 697(E)", "SO 697(E)", strict=True)
    a, b = names("Cefixime", "Linezolid"), names("Linezolid", "Cefixime")
    assert equal("drugs", a, a, strict=True) and not equal("drugs", a, b, strict=True) and equal("drugs", a, b)
    assert equal("scope", None, "", strict=True)


def test_canonical_form():
    assert N.canonical("notification_no", "GSR 82 (E)") == "G.S.R. 82(E)" and N.canonical("order_date", "10th February, 2011") == "2011-02-10"
    assert N.canonical("legal_section", "Sections 33 and 12") == "12,33" and N.canonical("drugs", None) == [] and N.canonical("scope", "") is None
    assert N.canonical("acts_on", ["SO 756(E) dated 10.03.2016"]) == [{"notification_no": "S.O. 756(E)", "date": "2016-03-10"}]


def test_format_checks():
    ok = {"notification_no": "S.O. 697(E)", "order_date": "2019-02-05", "legal_section": "26A", "action": "revoke", "drugs": [], "scope": None,
          "acts_on": [{"notification_no": "S.O. 4616 (E)", "date": "2018-09-07"}]}
    assert not any(N.check_format(f, v) for f, v in ok.items())
    bad = {"notification_no": "82(E)", "order_date": "2091-02-05", "legal_section": "126", "action": "maybe", "drugs": [{"text": "", "ingredients": []}, "x"],
           "acts_on": [{"notification_no": "578(E)", "date": None}]}
    for f in ("notification_no", "order_date", "legal_section", "action", "acts_on"):
        assert N.check_format(f, bad[f]), f


def test_ingredient_counts():
    assert N.ingredient_counts(names("A1x", "B1x", "C1x"), names("A1x", "B1x")) == (2, 3, 2)


# ---- find_dates: quick on any text, and the same answers as the slow way ----------------------------------------------------------
_W = r"[A-Za-z]+|[\u0900-\u097F]+"
_SLOW = (("dMy", re.compile(rf"(?<!\d)(\d{{1,2}})\s*(?:st|nd|rd|th)?\W*(?:(?:the|of|day of)\W+)?({_W})\W*(\d{{4}})(?!\d)", re.I)),
         ("Mdy", re.compile(rf"({_W})\W*(\d{{1,2}})\s*(?:st|nd|rd|th)?\W+(\d{{4}})(?!\d)", re.I)))
_PIECES = ["1", "2", "19", "05", "2019", "2020", " ", " ", " ", "-", "/", ".", ",", "_", "jan", "MAY", "sept", "x", "st", "th", "of", "the", "day of", "\u0130", "\u0131",
           "जनवरी", "फ़रवरी", "ज", "ा", "ं", "\u093c", "।", "५", "२०१९", "১", "\u200b", "दिनांक"]


def test_find_dates_reads_the_same_days_as_the_plain_patterns(monkeypatch):
    """The plain patterns try every piece of a word. The quick ones must give the same days in the same order on any text."""
    rng, texts = random.Random(28), []
    for n in range(12000):
        pieces = _PIECES if n % 2 else ["5", "2019", " ", "ा", "\u093c", "जनवरी", "st", "of", "jan", "-"]
        texts.append("".join(rng.choice(pieces) for _ in range(rng.randint(2, 12))))
    quick = [N.find_dates(t) for t in texts]
    monkeypatch.setattr(N, "_DATE_FORMS", N._DATE_FORMS[:2] + _SLOW)
    assert [(t, q) for t, q in zip(texts, quick) if q != N.find_dates(t)] == []
    assert sum(map(bool, quick)) > 200                                  # the texts do hold days


@pytest.mark.parametrize("text", ["a" * 60000, "जन" * 30000, "5" + "ा" * 60000, "5" + " ा" * 30000, "\u093c" * 60000, "\u093c " * 30000, "a" * 30000 + "-" * 30000, "5 " + "of " * 20000, "5" * 60000],
                         ids=["one word", "one Hindi word", "vowel signs", "vowel signs apart", "nuktas", "nuktas apart", "word and signs", "of of of", "digits"])
def test_find_dates_takes_time_in_step_with_the_length(text):
    """One word of 6,000 letters once took 26 seconds. This is ten times as long."""
    start = time.perf_counter()
    assert N.find_dates(text) == []
    assert time.perf_counter() - start < 3
