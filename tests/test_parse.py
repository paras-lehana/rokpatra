import json
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rokpatra import parse as P  # noqa: E402
from rokpatra.normalise import FIELDS, equal, norm_acts_on  # noqa: E402
from rokpatra.rules import extract_fields  # noqa: E402

GOOD = {"notification_no": "G.S.R. 82(E)", "order_date": "2011-02-10", "publication_date": "2011-02-10", "legal_section": "26A", "action": "prohibit",
        "drugs": [{"text": "Cisapride and its formulations", "ingredients": [{"name": "Cisapride", "strength": None}]}], "scope": "for human use", "acts_on": []}
B = """1. NEW DELHI, THURSDAY, FEBRUARY 10, 2011/MAGHA 21, 1932
2. New Delhi, the 10th February, 2011
G.S.R. 82(E).—
3. Now, therefore, in exercise of the powers conferred by Section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940), the Central Government hereby prohibits the manufacture, sale and distribution of the following drugs with immediate effect, namely :—
1. Nimesulide formulations for human use in children below 12 years of age.
2. Cisapride and its formulations for human use.
3. Phenylpropanolamine and its formulations for human use,
4. Human Placental Extract and its formulations for human use,
5. Sibutramine and its formulations for human use, and
6. R-Sibutramine and its formulations for human use.
4. NOT ON PAGE
5. नई दिल्ली, 10 फरवरी, 2011
सा.का.नि. 82(अ).—"""


def same(a, b=GOOD):
    return all(a[f] == b[f] for f in FIELDS)


def test_valid_json_is_read_unchanged():
    a = P.parse_a(json.dumps(GOOD))
    assert same(a) and a["_meta"]["valid_json"] and not a["_meta"]["repairs"] and not a["_meta"]["truncated"] and not a["_meta"]["missing"]


@pytest.mark.parametrize("raw, note", [
    ("```json\n%s\n```", None), ("Here is the JSON:\n%s", None), ("%s<|im_end|>", None), ("[%s, {\"notification_no\": \"x\"}]", "2 objects given, the first one used"),
    ('{"notification": %s}', "outer wrapper removed"), ("%s\nNote: done", "text after the JSON was left out")])
def test_wrapping(raw, note):
    a = P.parse_a(raw % json.dumps(GOOD, indent=1))
    assert same(a) and (note is None or note in a["_meta"]["repairs"]) and not a["_meta"]["truncated"]


def test_common_damage_is_repaired_and_recorded():
    t = json.dumps(GOOD)
    a = P.parse_a(t.replace("}]}]", "},]},]").replace("[]}", "[],}"))
    assert same(a) and a["_meta"]["repairs"] == ["trailing comma"] and not a["_meta"]["valid_json"]
    a = P.parse_a('{"notification_no": "S.O. 1(E)", "drugs": [{"text": ""60. Rimonabant."", "ingredients": [{"name": "Rimonabant", "strength": null}]}], action: prohibit}')
    assert a["drugs"][0]["text"] == '"60. Rimonabant."' and a["action"] == "prohibit" and "quote inside a value" in a["_meta"]["repairs"]
    a = P.parse_a('{"legal_section": "26A" "action": "revoke"}'.replace('" "', '"\n"'))
    assert a["legal_section"] == "26A" and a["action"] == "revoke"


@pytest.mark.parametrize("stop", ['"26A"', '"Cisap', '"scope": "for hu', '"act', '"drugs": [', '"order_date": "2011-02-1'])
def test_cut_off_output(stop):
    t = json.dumps(GOOD)
    a = P.parse_a(t[:t.index(stop) + len(stop)])
    m = a["_meta"]
    assert m["truncated"] and "the answer was cut off" in m["repairs"] and a["notification_no"] == "G.S.R. 82(E)"
    whole = [f for f in FIELDS if f not in m["cut"]]
    assert all(a[f] == GOOD[f] for f in whole) and "acts_on" in m["cut"]


def test_every_cut_point_is_survived_and_marks_what_is_incomplete():
    t = json.dumps(GOOD)
    for n in range(len(t)):
        a = P.parse_a(t[:n])
        for f in FIELDS:
            assert a[f] == GOOD[f] or f in a["_meta"]["cut"] or f in a["_meta"]["missing"], (n, f)


def test_random_json_matches_the_standard_reader():
    rng = random.Random(1)
    pieces = ["a", "\"", "\\", "\n", "é", "अ", " ", ",", "}", "]", ":", "+", "\u2028", "😀"]

    def make(depth):
        k = rng.randrange(6 if depth else 4)
        if k == 4:
            return [make(depth - 1) for _ in range(rng.randrange(4))]
        if k == 5:
            return {"".join(rng.choices(pieces, k=3)) + str(i): make(depth - 1) for i in range(rng.randrange(4))}
        return [None, rng.randrange(-9, 999), True, "".join(rng.choices(pieces, k=rng.randrange(8)))][k]
    for _ in range(3000):
        v = {"x": make(3)}
        for text in (json.dumps(v), json.dumps(v, ensure_ascii=False, indent=2)):
            got, r = P.load_json(text)
            assert got == v and not r.cut and not r.repairs, text


def test_no_json_and_declined_answers():
    a = P.parse_a("<IDK> The page is too blurred to read.")
    assert not a["_meta"]["json"] and a["_meta"]["damage"] == list(FIELDS) and all(not a[f] for f in FIELDS)
    a = P.parse_a(json.dumps({**GOOD, "scope": "<IDK>", "action": "<partial_blur>prohibit</partial_blur>"}))
    assert set(a["_meta"]["damage"]) == {"scope", "action"}


def test_loose_shapes_are_brought_into_the_contract_form():
    a = P.parse_a(json.dumps({"notification_number": "S.O. 5(E)", "drugs": ["Cefixime + Linezolid"], "acts_on": ["S.O. 756 (E) dated the 10th March, 2016"],
                              "legal_section": ["12", "33"], "scope": "null"}))
    assert a["notification_no"] == "S.O. 5(E)" and [i["name"] for i in a["drugs"][0]["ingredients"]] == ["Cefixime", "Linezolid"]
    assert norm_acts_on(a["acts_on"]) == (("SO 756(E)", "2016-03-10"),) and a["scope"] is None and equal("legal_section", a["legal_section"], "12,33")
    assert "order_date" in a["_meta"]["missing"]


def test_two_values_for_one_key_are_a_conflict():
    a = P.parse_a('{"notification_no": "S.O. 5(E)", "notification_no": "S.O. 6(E)"}')
    assert a["notification_no"] == "S.O. 5(E)" and a["_meta"]["conflicts"] == ["notification_no"]


# ---- reading B

def test_reading_b_with_a_numbered_drug_list():
    b = P.parse_b(B)
    m = b["_meta"]
    assert m["parts"] == {1: "text", 2: "text", 3: "text", 4: "not on page", 5: "text"} and m["readable"]
    assert b["notification_no"] == "G.S.R. 82(E)" and b["order_date"] == b["publication_date"] == "2011-02-10" and b["action"] == "prohibit"
    assert [d["ingredients"][0]["name"] for d in b["drugs"]] == ["Nimesulide", "Cisapride", "Phenylpropanolamine", "Human Placental Extract", "Sibutramine", "R-Sibutramine"]
    assert m["hindi"]["notification_no"].startswith("G.S.R. 82(E)") and m["hindi"]["date"] == "2011-02-10" and m["shown_orders"] == []


def test_reading_b_cut_inside_the_drug_list_does_not_take_items_for_parts():
    b = P.parse_b(B[:B.index("6. R-Sib")], truncated=True)
    m = b["_meta"]
    assert m["parts"][4] == m["parts"][5] == "missing" and "Sibutramine" in str(b["drugs"]) and "acts_on" in m["missing"]
    assert {"drugs", "acts_on"} <= set(m["cut"]) and "notification_no" not in m["cut"]


def test_reading_b_shows_earlier_orders():
    t = B.replace("4. NOT ON PAGE", "4. G.S.R. 578(E), dated the 23rd July, 1983")
    b = P.parse_b(t)
    assert norm_acts_on(b["_meta"]["shown_orders"]) == norm_acts_on(b["acts_on"]) == (("GSR 578(E)", "1983-07-23"),)


def test_reading_b_without_the_operative_part_gives_no_action():
    b = P.parse_b("1. NOT ON PAGE\n2. New Delhi, the 10th February, 2011 G.S.R. 82(E)\n3. NOT ON PAGE\n4. NOT ON PAGE\n5. NOT ON PAGE")
    assert b["action"] is None and b["drugs"] == [] and b["notification_no"] == "G.S.R. 82(E)" and b["_meta"]["hindi"]["notification_no"] is None


def test_reading_b_marks_and_silence():
    b = P.parse_b(B.replace("4. NOT ON PAGE", "4. <IDK>").replace("Cisapride", "<partial_blur>Cisapride</partial_blur>"))
    assert {"acts_on", "drugs"} <= set(b["_meta"]["damage"]) and "order_date" not in b["_meta"]["damage"]
    assert P.parse_b("<IDK>")["_meta"]["damage"] == list(FIELDS) and P.parse_b("")["_meta"]["missing"] == list(FIELDS)


def test_reading_b_without_numbers_still_works():
    t = "\n".join(line[3:] if line[:2] in ("1.", "2.", "3.") and i < 4 else line for i, line in enumerate(B.split("4. NOT")[0].splitlines()))
    b = P.parse_b(t.replace("1. Nim", "Nim"))
    assert b["notification_no"] == "G.S.R. 82(E)" and b["action"] == "prohibit" and b["_meta"]["repairs"]


def test_hindi_date_ignores_the_masthead():
    w = P.hindi_witness("नई दिल्ली, सोमवार, अप्रैल 12, 2021/चैत्र 22, 1943\nनई दिल्ली, 7 अप्रैल, 2021\nसा.का.नि. 258(अ)")
    assert w["date"] == "2021-04-07" and equal("notification_no", w["notification_no"], "G.S.R. 258(E)")


# ---- series and token probabilities

def test_series_is_filled_only_from_a_second_source_and_recorded():
    a = P.parse_a(json.dumps({**GOOD, "notification_no": "82(E)", "acts_on": [{"notification_no": "578(E)", "date": "1983-07-23"}]}))
    b = P.parse_b(B.replace("4. NOT ON PAGE", "4. G.S.R. 578(E), dated the 23rd July, 1983"))
    f = P.fill_series(a, b)
    assert f["notification_no"] == "G.S.R. 82(E)" and f["acts_on"][0]["notification_no"] == "G.S.R. 578(E)" and a["notification_no"] == "82(E)"
    assert f["_meta"]["filled"]["notification_no"] == [{"from": "82(E)", "to": "G.S.R. 82(E)", "shown_by": "reading B"}] and "acts_on" in f["_meta"]["filled"]
    assert P.fill_series(a)["notification_no"] == "82(E)" and P.fill_series(a, P.parse_b(B.replace("82", "83")))["notification_no"] == "82(E)"
    assert P.fill_series(a, None, "vide S.O. 82(E) dated")["notification_no"] == "S.O. 82(E)"
    assert P.fill_series(a, None, "S.O. 82(E) and G.S.R. 82(E)")["notification_no"] == "82(E)"          # two series: do not choose
    assert not P.fill_series(P.parse_a(json.dumps(GOOD)), b)["_meta"]["filled"]


def test_token_probabilities_belong_to_their_field():
    raw = json.dumps(GOOD)
    at = raw.index("Cisapride")
    toks = [[raw[i:i + 3], math.log(0.4 if i < at + 9 and i + 3 > at else 0.999)] for i in range(0, len(raw), 3)]
    a = P.parse_a(raw)
    got = {f: math.exp(v) for f, v in P.field_logprobs(raw, toks, a["_meta"]["spans"]).items()}
    assert got["drugs"] == pytest.approx(0.4) and got["action"] == pytest.approx(0.999) and set(got) == set(FIELDS)
    marked = [["<|im_start|>", -9.0]] + [[t.replace(" ", "Ġ"), p] for t, p in toks] + [["<|im_end|>", 0.0]]
    assert P.field_logprobs(raw, marked, a["_meta"]["spans"])["action"] == pytest.approx(math.log(0.999))
    assert P.field_logprobs(raw, [["zzz", -2.0], ["y", -0.1]], a["_meta"]["spans"])["action"] == -2.0   # cannot line up: be strict
    assert P.field_logprobs(raw, None, a["_meta"]["spans"]) == {}


def test_a_single_drug_without_a_name_is_read_from_its_printed_text():
    a = P.parse_a(json.dumps({**GOOD, "drugs": [{"text": "Cisapride and its formulations for human use", "ingredients": [{"name": None, "strength": None}]}]}))
    assert [i["name"].lower() for i in a["drugs"][0]["ingredients"]] == ["cisapride"] and "ingredients taken from the printed text" in a["_meta"]["repairs"]
    b = P.parse_a(json.dumps({**GOOD, "drugs": [{"text": "Cisapride", "ingredients": [{"name": "Rimonabant", "strength": None}]}]}))
    assert b["drugs"][0]["ingredients"][0]["name"] == "Rimonabant"                       # a name that was given is never replaced


@pytest.mark.parametrize("said, kept", [("in the public interest", None), ("with immediate effect", None), ("manufacture for sale, sale and distribution of the said drug", None),
                                        ("for human use", "for human use"), ("in children below 12 years of age, with immediate effect", "in children below 12 years of age, with immediate effect"),
                                        ("above 100 mg", "above 100 mg")])
def test_only_words_that_limit_something_stay_in_the_scope(said, kept):
    a = P.parse_a(json.dumps({**GOOD, "scope": said}))
    assert a["scope"] == kept and ("words that limit nothing left out of the scope" in a["_meta"]["repairs"]) == (kept is None)


def test_an_order_does_not_act_on_itself():
    refs = [{"notification_no": "G.S.R. 82 (E)", "date": "2011-02-10"}, {"notification_no": "G.S.R. 578(E)", "date": "1983-07-23"}]
    a = P.parse_a(json.dumps({**GOOD, "acts_on": refs}))
    assert [r["notification_no"] for r in a["acts_on"]] == ["G.S.R. 578(E)"] and "the order's own number left out of the earlier orders" in a["_meta"]["repairs"]
    assert len(P.parse_a(json.dumps({**GOOD, "notification_no": None, "acts_on": refs}))["acts_on"]) == 2


def test_tokens_of_strings_count_and_tokens_of_keys_and_brackets_do_not():
    raw = '{"drugs": [{"text": "Cisapride", "ingredients": [{"name": "Cisapride", "strength": null}]}], "acts_on": []}'
    parts = ['{"', "drugs", '":', " [", '{"', "text", '":', ' "', "Cis", "apride", '",', ' "', "ingredients", '":', " [{", '"', "name", '":', ' "', "Cisapride", '",', ' "', "strength", '":',
             " null", "}]", "}],", ' "', "acts_on", '":', " []", "}"]
    assert "".join(parts) == raw
    spans = P.parse_a(raw)["_meta"]["spans"]

    def lowest(field, **low):
        return P.field_logprobs(raw, [(t, low.get(f"t{i}", -0.001)) for i, t in enumerate(parts)], spans)[field]
    assert lowest("drugs", t25=-3.0, t16=-3.0) == -0.001                                  # brackets that close and the names of keys
    assert lowest("drugs", t10=-3.0) == -3.0                                              # the quote where the model chose to stop, "Oral" or "Oral drops"
    assert lowest("drugs", t8=-3.0) == -3.0 and lowest("drugs", t24=-2.0) == -2.0         # a word of the drug, and the choice "no strength"
    assert lowest("drugs", t3=-1.5) == -1.5 and lowest("acts_on", t30=-1.2) == -1.2       # the sign where the model chose a list or an empty list


def test_the_next_order_of_the_same_gazette_is_no_earlier_order():
    refs = lambda *r: P.parse_a(json.dumps({**GOOD, "acts_on": [dict(zip(("notification_no", "date"), x)) for x in r]}))
    a = refs(("G.S.R. 83(E)", "2011-02-10"), ("G.S.R. 578(E)", "1983-07-23"))            # a higher number of an older year is an earlier order
    assert [r["notification_no"] for r in a["acts_on"]] == ["G.S.R. 578(E)"] and any("next order" in r for r in a["_meta"]["repairs"])
    assert len(refs(("G.S.R. 81(E)", "2011-02-10"))["acts_on"]) == 1 and len(refs(("S.O. 83(E)", "2011-02-10"))["acts_on"]) == 1 and len(refs(("G.S.R. 83(E)", None))["acts_on"]) == 1


def test_only_the_very_next_number_is_the_next_order_of_the_gazette():
    refs = lambda no, day: P.parse_a(json.dumps({**GOOD, "acts_on": [{"notification_no": no, "date": day}]}))["acts_on"]
    assert not refs("G.S.R. 83(E)", "2011-02-10") and len(refs("G.S.R. 84(E)", "2011-02-10")) == 1


def test_the_same_number_of_another_year_is_an_earlier_order():
    own = lambda day: P.parse_a(json.dumps({**GOOD, "acts_on": [{"notification_no": "G.S.R. 82(E)", "date": day}]}))["acts_on"]
    assert not own(None) and not own("2011-02-10") and len(own("2009-02-10")) == 1
    text = "New Delhi, the 11th January, 2019 S.O. 188(E). Now, therefore, the Central Government hereby rescinds S.O. 188(E), dated the 20th January, 2015."
    assert [r["date"] for r in extract_fields(text)["acts_on"]] == ["2015-01-20"]


def test_a_strength_without_a_name_is_kept():
    one = lambda text, *ings: P.parse_a(json.dumps({**GOOD, "drugs": [{"text": text, "ingredients": [{"name": n, "strength": s} for n, s in ings]}]}))["drugs"][0]["ingredients"]
    assert one("Nimesulide", (None, "above 100 mg")) == [{"name": "Nimesulide", "strength": None}, {"name": None, "strength": "above 100 mg"}]
    assert [g["name"] for g in one("Nimesulide 100 mg", (None, "100mg"))] == ["Nimesulide"]


@pytest.mark.parametrize("drugs", ["[{'text': 'Cisapride'}]", '[Cisapride]', '["Cisapride" 100 mg]'])
def test_a_list_that_is_not_plain_json_counts_as_a_whole(drugs):
    raw = f'{{"notification_no": null, "drugs": {drugs}}}'
    start = raw.index(drugs)
    tokens = [(c, -4.0 if i == start + len(drugs) // 2 else -0.001) for i, c in enumerate(raw)]
    assert P.field_logprobs(raw, tokens, {"drugs": (start, start + len(drugs))})["drugs"] == -4.0


def test_reading_b_that_stopped_before_the_drug_names_no_drug():
    b = P.parse_b("""1. NOT ON PAGE
2. New Delhi, the 11th January, 2019 S.O. 256(E).
3. Now, therefore, in exercise of the powers conferred by section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940), the Central Government hereby prohibits in the public interest the manufacture for sale, sale and distribution of following drug with immediate effect:-
4. F. No. 4-146/2007-DC dated 28th November, 2007
5. NOT ON PAGE""")
    assert b["drugs"] == [] and b["action"] == "prohibit" and b["acts_on"] == []


def test_a_hindi_word_in_the_copied_order_does_not_take_the_order_away():
    order = "In exercise of the powers conferred by section 26A of the Drugs and Cosmetics Act, 1940, the Central Government hereby prohibits the sale of the drug {}."
    copy = "1. NOT ON PAGE\n2. New Delhi, the 5th March, 2024 S.O. 1101(E)\n3. {}\n4. NOT ON PAGE\n5. NOT ON PAGE"
    mixed = P.parse_b(copy.format(order.format("Tapentadol (टैपेटाडॉल)")))
    assert mixed["action"] == "prohibit" and mixed["legal_section"] == "26A"
    hindi = P.parse_b(copy.format("केंद्रीय सरकार इस औषधि की बिक्री पर रोक लगाती है।"))
    assert hindi["_meta"]["parts"][3] == "unreadable" and hindi["action"] is None
