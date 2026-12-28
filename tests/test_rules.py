"""rules.py and drugs.py. Real text comes from dev documents and batch orders outside the docset only; the other orders are invented."""
import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.drugs import parse_combo, parse_strength  # noqa: E402
from rokpatra.rules import FIELDS, extract_fields, find_date, split_orders  # noqa: E402

ACT = "of the Drugs and Cosmetics Act, 1940 (23 of 1940), the Central Government hereby "
G82 = """No. 71] NEW DELHI, THURSDAY, FEBRUARY 10, 2011/MAGHA 21, 1932
NOTIFICATION
New Delhi, the 10th February, 2011
G.S.R. 82(E).—Whereas the Central Government is satisfied that use of the following drugs is likely to involve certain risks to human
beings and whereas safar alternatives to the said drugs are available ;
Now, therefore, in exercise of the powers conferred by Section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940), the Central
Government hereby prohibits the manufacture, sale and distribution of the following drugs with immediate effect, namely :—
1. Nimesulide formulations for human use in children below 12 years of age.
2. Cisapride and its formulations for human use.
3. Phenylpropanolamine and its formulations for human use,
4. Human Placental Extract and its formulations for human use,
5. Sibutramine and its formulations for human use, and
6. R-Sibutramine and its formulations for human use.
[F. No. X. 11014/1/2011-DFQC]
DR. ARUN KUMAR PANDA, Jt. Secy."""
G885 = """New Delhi, the 11th December, 2009
G.S.R. 885(E).—Whereas the Central Government is satisfied that use of the drug Rimonabant is likely to involve certain risk;
Now, therefore, in exercise of the powers conferred by Section 26A of the Drugs and Cosmetic Act, 1940 (23 of 1940), the Central
Government hereby makes the following further amendment in the notification of the Government of India in the Ministry of Health and
Family Welfare number G.S.R. 578(E), dated the 23rd July, 1983, namely :—
In the Table appended to the said notification, Sl. Number 59 and entries relating thereto, the following serial number and entry
shall be inserted, namely :—
“60. Rimonabant.”
[F. No. X-11014/3/2009-DFQC]
VINEET CHAWDHRY, Jt. Secy.
Foot Note : The principal notification was published vide No. G.S.R. 578(E), dated the 23rd July, 1983 and subsequently amended vide :—
1. G.S.R. 49(E), dated the 31st January, 1984"""
S722 = """New Delhi, the 8th April, 2011
S.O. 722(E).—In pursuance of sub-section (1) and (2) of Section 5 of the Drugs and Cosmetics Act, 1940 (23 of 1940) and in supersession
of the notification of the Government of India in the Ministry of Health and Family Welfare, No. S.O. 105(E), dated the 2nd February,
2007, the Central Government hereby reconstitutes the Drugs Technical Advisory Board (DTAB) consisting of the following members, namely :—
1. Director General, Directorate General Health Services, New Delhi
[F. No. X. 19012/2/2009-DFQC]"""


def order(no, body):
    return f"New Delhi, the 3rd March, 2015\n{no}.— {body} [F. No. X/1]\nA B, Jt. Secy."


def names(fields):
    return [[i["name"] for i in d["ingredients"]] for d in fields["drugs"]]


def test_list_order_with_age_and_r_prefix():
    f = extract_fields(G82)
    assert tuple(f) == FIELDS
    assert (f["notification_no"], f["order_date"], f["publication_date"]) == ("G.S.R. 82(E)", "2011-02-10", "2011-02-10")
    assert (f["legal_section"], f["action"], f["acts_on"]) == ("26A", "prohibit", [])
    assert names(f) == [["Nimesulide"], ["Cisapride"], ["Phenylpropanolamine"], ["Human Placental Extract"], ["Sibutramine"], ["R-Sibutramine"]]
    assert "children below 12 years of age" in f["scope"]


def test_insertion_in_the_1983_list_is_a_ban_and_the_footnote_is_ignored():
    f = extract_fields(G885)
    assert (f["notification_no"], f["action"], names(f)) == ("G.S.R. 885(E)", "prohibit", [["Rimonabant"]])
    assert f["acts_on"] == [{"notification_no": "G.S.R. 578(E)", "date": "1983-07-23"}]


def test_board_order_is_not_a_drug_order():
    f = extract_fields(S722)
    assert (f["action"], f["drugs"], f["legal_section"]) == ("none", [], "5")
    assert f["acts_on"] == [{"notification_no": "S.O. 105(E)", "date": "2007-02-02"}]


def test_empty_and_unrelated_text():
    assert extract_fields("")["notification_no"] is None
    assert extract_fields("a page about fees")["action"] == "none"


@pytest.mark.parametrize("body, action, section, drugs, scope", [
    ("Whereas the drug fixed dose combination of Alphadrol + Betadrol was prohibited; Now, therefore, in exercise of the powers conferred by section 26A "
     + ACT + "rescinds the notification number S.O. 100(E), dated the 1st January, 2015.", "revoke", "26A", [["Alphadrol", "Betadrol"]], None),
    ("Now, therefore, in exercise of the powers conferred by section 26A " + ACT + "suspends the manufacture for sale, sale and distribution of "
     "Alphadrol and all formulations containing Alphadrol for human use with immediate effect.", "suspend", "26A", [["Alphadrol"]], "for human use"),
    ("Now, therefore, in exercise of the powers conferred by section 10A and section 26A " + ACT + "prohibits the import, manufacture, sale and "
     "distribution of the drug Alphadrol and its formulations for animal use with immediate effect.", "prohibit", "10A,26A", [["Alphadrol"]], "for animal use"),
    ("Now, therefore, in exercise of the powers conferred by section 26A " + ACT + "restricts the manufacture, sale or distribution of the drug Fixed "
     "Dose Combination of Alphadrol 250 mg + Betadrol subject to the condition that the said drug shall be for suspension only.",
     "restrict", "26A", [["Alphadrol", "Betadrol"]], "the said drug shall be for suspension only"),
    ("Now, therefore, in exercise of the powers conferred by sections 12 and 33 " + ACT + "makes the following rules further to amend the Drugs Rules, "
     "1945, namely:- 1. In rule 5, for the words “fifty rupees” the words “sixty rupees” shall be substituted.", "none", "12,33", [], None),
])
def test_action_types(body, action, section, drugs, scope):
    f = extract_fields(order("S.O. 900(E)", body))
    assert (f["action"], f["legal_section"], names(f), f["scope"]) == (action, section, drugs, scope)


def test_draft_is_never_a_ban():
    f = extract_fields(order("S.O. 13(E)", "The following draft notification, which the Central Government proposes to issue in exercise of the powers "
                             "conferred by section 26A of the Drugs and Cosmetics Act, 1940 is hereby published for information of all persons likely to be "
                             "affected. The Central Government hereby prohibits the manufacture of the following drugs for animal use, namely:- (i) Alphadrol; (ii) Betadrol."))
    assert f["action"] == "draft" and names(f) == [["Alphadrol"], ["Betadrol"]]


def test_parse_combo_keeps_every_ingredient_and_strength():
    got = parse_combo("Glimepiride 1mg/ 2mg + Pioglitazone 15mg/ 15mg + Metformin 850mg/ 850mg")
    assert [(g["name"], g["strength"]) for g in got] == [("Glimepiride", "1mg/ 2mg"), ("Pioglitazone", "15mg/ 15mg"), ("Metformin", "850mg/ 850mg")]
    assert [g["name"] for g in parse_combo("fixed dose combination of Vitamin D3 + Omega 3 Fatty Acid 250mg + Vitamin B 12")] == ["Vitamin D3", "Omega 3 Fatty Acid", "Vitamin B 12"]
    assert [g["name"] for g in parse_combo("Combikit of Azithromycin dihydrate, Secnidazole and Fluconazole")] == ["Azithromycin dihydrate", "Secnidazole", "Fluconazole"]


def test_parse_strength():
    assert parse_strength("above 100 mg") == {"op": ">", "value": 100, "unit": "mg"}
    assert [v["value"] for v in parse_strength("1000/ 1000/ 500/ 500 mg")] == [1000, 1000, 500, 500]
    assert parse_strength(None) is None


BATCH = {"2018": ("2018-Sep-07*", 4379, 4712), "2019": ("2019-Jan-11*", 180, 259), "2024": ("2024-Aug-12*3285*", 3285, 3440), "2026": ("2026-Jul-21_2026*", 3068, 3083)}


@pytest.mark.parametrize("year", BATCH)
def test_batch_gazettes_give_every_order(year):
    pdfium = pytest.importorskip("pypdfium2")
    pat, lo, hi = BATCH[year]
    hits = glob.glob(str(ROOT / "data/gazettes" / pat))
    if not hits:
        pytest.skip("gazette PDFs are not in this copy")
    pdf = pdfium.PdfDocument(hits[0])
    orders = split_orders([pdf[i].get_textpage().get_text_range() for i in range(len(pdf))])
    nos = [int(re.search(r"\d+", o["no"])[0]) for o in orders]
    assert len(orders) == hi - lo + 1
    if year == "2018":      # the English half of S.O. 4707(E) is printed as 4607(E); the Hindi half has the right number
        assert orders[-6]["hindi_no"] == 4707 and nos[-6] == 4607
        nos[-6] = 4707
    assert nos == list(range(lo, hi + 1))
    held_out = {d["doc_id"] for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8")) if d["set"] != "dev"}
    fields = [extract_fields(o["text"]) for o, n in zip(orders, nos) if f"SO-{year}-{n}" not in held_out]
    assert Counter(f["action"] for f in fields) == ({"prohibit": 328, "restrict": 6} if year == "2018" else {"prohibit": len(fields)})
    assert all(f["legal_section"] == "26A" and len(f["drugs"]) == 1 and len(f["drugs"][0]["ingredients"]) >= 2 for f in fields)


def test_a_copy_that_lost_hereby_is_still_read():
    body = "Now, therefore, in exercise of the powers conferred by Section 26A of the Drugs and Cosmetics Act, 1940 (23 of 1940), prohibits the manufacture, sale and distribution of the drug Rimonabant with immediate effect."
    f = extract_fields("G.S.R. 1(E).—" + body)
    assert f["action"] == "prohibit"
    told = "G.S.R. 2(E).—Whereas the Central Government in exercise of the powers conferred by Section 26A of the said Act prohibits the drug vide G.S.R. 1(E) with immediate effect;"
    assert extract_fields(told)["action"] != "prohibit"


@pytest.mark.parametrize("text, day", [("the L0th March, 2020", "2020-03-10"), ("the 2lst March, 2020", "2020-03-21"), ("the I2th March, 2020", "2020-03-12")])
def test_a_day_that_ocr_wrote_with_a_letter_is_a_day_and_not_a_crash(text, day):
    assert find_date(text) == day
