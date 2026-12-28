"""read_page.py and the judge's notebook, with a stand-in for the model. Every model answer here is made up. No model, no network."""
import base64
import hashlib
import io
import json
import re
import sys
import types
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import make_judge_notebook  # noqa: E402
import read_page  # noqa: E402
from eval import score  # noqa: E402
from rokpatra import gate, onepage, reviews  # noqa: E402
from rokpatra.normalise import FIELDS  # noqa: E402
from rokpatra.parse import parse_a, parse_b  # noqa: E402
from rokpatra.readers import CacheReader, SavedAnswers, is_blank, judge  # noqa: E402
from rokpatra.rules import extract_fields  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "eval"
RANK = {"accept": 0, "review": 1, "abstain": 2}
NOTHING = "1. NOT ON PAGE\n2. NOT ON PAGE\n3. NOT ON PAGE\n4. NOT ON PAGE\n5. NOT ON PAGE"


def drug(name, strength=None):
    return [{"text": name, "ingredients": [{"name": name, "strength": strength}]}]


def a_says(**fields):
    return json.dumps({**dict.fromkeys(FIELDS), "action": "none", "drugs": [], "acts_on": [], **fields}, ensure_ascii=False)


def b_says(number="NOT ON PAGE", text="NOT ON PAGE", masthead="NOT ON PAGE", earlier="NOT ON PAGE", hindi="NOT ON PAGE"):
    return f"1. {masthead}\n2. {number}\n3. {text}\n4. {earlier}\n5. {hindi}"


ORDER = (a_says(notification_no="G.S.R. 9001(E)", order_date="2011-02-10", publication_date="2011-02-10", legal_section="26A", action="prohibit", drugs=drug("Testamol")),
         b_says("New Delhi, the 10th February, 2011\nG.S.R. 9001(E)", "Now, therefore, in exercise of the powers conferred by section 26A of the Drugs and Cosmetics Act, 1940 "
                "(23 of 1940), the Central Government hereby prohibits the manufacture for sale, sale and distribution of the drug Testamol with immediate effect.",
                "NEW DELHI, THURSDAY, FEBRUARY 10, 2011/MAGHA 21, 1932", hindi="नई दिल्ली, 10 फरवरी, 2011\nसा.का.नि. 9001(अ)"))
# name: (reading A, reading B, why the document is held back)
OTHER = {
    "blank page": (a_says(), NOTHING, "not_an_order"),
    "blank page, reading B silent": (a_says(), "", "not_an_order"),
    "cat": (a_says(), "The image shows a cat sitting on a sofa. There is no text to copy.", "not_an_order"),
    "cat, no JSON": ("This picture shows a cat. I cannot find a gazette.", "The image shows a cat sitting on a sofa.", "not_an_order"),
    "cat, our own placeholder echoed": (a_says(notification_no="S.O. 000(E)", action="prohibit"), NOTHING, "not_an_order"),
    "invoice": (a_says(notification_no="82", order_date="2011-02-10", drugs=drug("Paracetamol 500 mg", "500 mg")),
                b_says("Invoice No. 82 dated 10.02.2011", "Paracetamol 500 mg tablets 10 strips Rs 120"), "not_an_order"),
    "bank circular": (a_says(notification_no="RBI/2023-24/53", order_date="2023-08-18", legal_section="35A", scope="for all Commercial Banks"),
                      b_says("RBI/2023-24/53 August 18, 2023", "In exercise of the powers conferred by Section 35A of the Banking Regulation Act, 1949, the Reserve Bank hereby "
                             "issues these instructions."), "not_an_order"),
    "bank circular that prohibits": (a_says(notification_no="RBI/2017-18/154", order_date="2018-04-06", legal_section="35A,36", action="prohibit", drugs=drug("Virtual Currencies")),
                                     b_says("RBI/2017-18/154 April 6, 2018", "In exercise of the powers conferred by section 35A of the Banking Regulation Act, 1949, the Reserve "
                                            "Bank hereby prohibits dealing in the use of Virtual Currencies with immediate effect."), "not_an_order"),
    "gazette order on plastic": (a_says(notification_no="G.S.R. 571(E)", order_date="2021-08-12", publication_date="2021-08-12", legal_section="6,8,25", action="prohibit",
                                        drugs=drug("single use plastic")),
                                 b_says("New Delhi, the 12th August, 2021\nG.S.R. 571(E)", "In exercise of the powers conferred by sections 6, 8 and 25 of the Environment (Protection) "
                                        "Act, 1986 (29 of 1986), the Central Government hereby prohibits the manufacture, sale and use of single use plastic with effect from the 1st July, 2022.",
                                        "NEW DELHI, THURSDAY, AUGUST 12, 2021/SRAVANA 21, 1943"), "other_law"),
    "gazette order on wheat": (a_says(notification_no="S.O. 2229(E)", order_date="2022-05-13", legal_section="3", action="prohibit", drugs=drug("wheat")),
                               b_says("New Delhi, the 13th May, 2022\nS.O. 2229(E)", "In exercise of the powers conferred by section 3 of the Foreign Trade (Development and Regulation) "
                                      "Act, 1992 (22 of 1992), the Central Government hereby prohibits the export of wheat with immediate effect."), "other_law"),
    "gazette order on food that mentions the drugs law": (
        a_says(notification_no="S.O. 900(E)", order_date="2020-01-10", legal_section="16", action="prohibit", drugs=drug("gutkha")),
        b_says("New Delhi, the 10th January, 2020\nS.O. 900(E)", "In exercise of the powers conferred by section 16 of the Food Safety and Standards Act, 2006, the Central Government "
               "hereby prohibits the sale of gutkha. Nothing here applies to a drug as defined in the Drugs and Cosmetics Act, 1940."), "other_law"),
    "gazette order on a price": (a_says(notification_no="S.O. 1577(E)", order_date="2023-03-31", drugs=drug("Paracetamol Tablet 500mg")),
                                 b_says("New Delhi, the 31st March, 2023\nS.O. 1577(E)", "In exercise of the powers conferred by paragraphs 4, 6 and 10 of the Drugs (Prices Control) "
                                        "Order, 2013, the National Pharmaceutical Pricing Authority hereby fixes the ceiling price of Paracetamol Tablet 500mg.",
                                        "NEW DELHI, FRIDAY, MARCH 31, 2023/CHAITRA 10, 1945"), "other_law"),
}
# Papers that do carry the number of an order. Their values wait for a person.
WAITS = {
    "press note": (a_says(notification_no="S.O. 3285(E)", order_date="2024-08-12", legal_section="26A", action="prohibit", drugs=drug("156 fixed dose combinations")),
                   b_says("New Delhi, the 12th August, 2024 S.O. 3285(E)", "The Central Government hereby prohibits the sale of 156 fixed dose combinations under section 26A of the "
                          "Drugs and Cosmetics Act, 1940."), "only_reported"),
    "letter to the states": (a_says(notification_no="G.S.R. 82(E)", order_date="2011-02-10", legal_section="33P", drugs=drug("Nimesulide")),
                             b_says("New Delhi, dated 14.02.2011", "In exercise of the powers conferred by section 33P of the Drugs and Cosmetics Act, 1940 you are hereby directed to act on "
                                    "G.S.R. 82(E) dated 10.02.2011 without delay."), "only_reported"),
    "invoice numbered like an order": (a_says(notification_no="82(E)", order_date="2011-02-10"), b_says("No. 82(E)", "Goods once sold are not taken back."), "only_reported"),
    "section 35A of an act without a name": (
        a_says(notification_no="S.O. 12(E)", order_date="2023-03-31", legal_section="35A", action="prohibit", drugs=drug("wheat flour")),
        b_says("New Delhi, the 31st March, 2023\nS.O. 12(E)", "In exercise of the powers conferred by section 35A of the Act, the Central Government hereby prohibits the sale of drug "
               "wheat flour with immediate effect."), "law_not_named"),
}


class StandIn:
    """Answers like run_patram.Patram.ask, from made-up text."""
    def __init__(self, a, b, small_memory=0, sure=-0.0001):
        self.says, self.fails, self.sure, self.asked, self.freed = {"A": a, "B": b}, small_memory, sure, [], 0

    def ask(self, files, prompt, max_crops=None):
        assert all(Image.open(f).size for f in files)
        self.asked.append((prompt.reading, len(files), max_crops))
        if self.fails:
            self.fails -= 1
            raise RuntimeError("CUDA out of memory")
        text = self.says[prompt.reading]
        return {"raw_text": text, "tokens": [[text, self.sure]] if text else None, "truncated": False, "seconds": 1.5}

    def is_out_of_memory(self, why):
        return "out of memory" in str(why)

    def free(self):
        self.freed += 1


def reader(a, b, **options):
    return onepage.PageReader(StandIn(a, b, **options), "stand-in", FIXTURE)


def line(text):
    return {"raw_text": text, "tokens": [[text, -0.0001]] if text else None, "truncated": False}


@pytest.fixture
def page(tmp_path):
    """A picture with some print on it."""
    im = Image.new("L", (620, 877), 255)
    ImageDraw.Draw(im).rectangle((60, 60, 500, 300), fill=30)
    im.save(tmp_path / "page.png")
    return tmp_path / "page.png"


def read(path, a, b, **options):
    return onepage.read(onepage.open_pages([path]), reader(a, b, **options))


# ---------------------------------------------------------------- the same answers as evaluate.py
def test_every_page_of_the_evaluation_gets_exactly_the_answer_that_is_scored():
    paths = score.Paths(ROOT, FIXTURE, FIXTURE, True)
    docs, gold = score.load_docs(paths)
    runs, _, _ = score.load_cache(paths, docs)
    thresholds, mine, server = json.loads(paths.thresholds.read_text()), onepage.SavedReader(FIXTURE, made_up=True), CacheReader(SavedAnswers(FIXTURE, made_up=True))
    n = 0
    for (doc_id, variant), slot in runs["fixture_main"].items():
        pages = [ROOT / im["path"] for im in slot["A"]["images"]]
        got, scored = onepage.read(onepage.open_pages(pages), mine), score.ours(slot, thresholds)
        assert {f: (d["status"], d["value"], d["reasons"]) for f, d in got["fields"].items()} == {f: (d["status"], d["value"], d["reasons"]) for f, d in scored.items()}, doc_id
        assert got["fields"] == server.read([p.read_bytes() for p in pages])["fields"] and got["document"]["held"] == {}
        n += 1
    assert n >= len(gold)


def test_the_json_has_the_shape_of_the_servers_answer(page):
    got = read(page, *ORDER)
    served = CacheReader(SavedAnswers(FIXTURE, made_up=True)).read([(FIXTURE / "data/pages/FAKE-SCAN-2_p1.png").read_bytes()])
    assert set(got) - {"state", "document", "readings"} == set(served) and got["state"] == "done"
    assert all(set(got["fields"][f]) == set(served["fields"][f]) for f in FIELDS)


def test_our_own_documents_are_never_taken_for_something_else():
    """What is printed on our pages (text layer or OCR) names the drug law, or no law at all. It never names only another one."""
    for file in ("text_layer", "ocr_dev", "ocr_test_scan", "ocr_test_digital"):
        path = ROOT / "cache" / f"{file}.jsonl"
        if not path.exists():
            pytest.skip("cache/ is not here")
        for line in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            assert gate.other_law(line["raw_text"]) == "" and "law_not_named" not in holds_on(line["raw_text"]), (file, line["doc_id"])


def holds_on(text):
    """The rules for the whole document, on a printed text that is taken as a perfect copy."""
    raw = json.dumps(extract_fields(text), ensure_ascii=False)
    return [hold for hold, _ in gate.about_document(parse_a(raw), parse_b(text), raw)]


# ---------------------------------------------------------------- documents that are not drug orders
@pytest.mark.parametrize("name", OTHER)
def test_other_documents_end_without_an_answer_about_drugs(page, name):
    a, b, why = OTHER[name]
    got = read(page, a, b)
    fields, doc = got["fields"], got["document"]
    assert (doc["result"], doc["why"]) == ("no answer", why) and read_page.exit_code(got) == read_page.PERSON
    assert all(fields[f]["status"] == "abstain" and fields[f]["value"] is None for f in gate.DRUG_FIELDS)
    assert fields["legal_section"]["status"] != "accept"
    if why == "not_an_order":
        assert all(d["status"] != "accept" for d in fields.values())
    for lang in (read_page.EN, read_page.HI):
        assert read_page.say("nothing", lang) in read_page.headline(got, lang)[1] and read_page.say("nothing", lang) in read_page.table(got, lang)


@pytest.mark.parametrize("name", WAITS)
def test_papers_that_only_carry_the_number_of_an_order_wait_for_a_person(page, name):
    a, b, why = WAITS[name]
    got = read(page, a, b)
    assert (got["document"]["result"], got["document"]["why"]) == ("ask a person", why) and read_page.exit_code(got) == read_page.PERSON
    assert all(got["fields"][f]["status"] != "accept" for f in ("legal_section", *gate.DRUG_FIELDS))
    assert why == "law_not_named" or all(d["status"] != "accept" for d in got["fields"].values())


@pytest.mark.parametrize("name", [*OTHER, *WAITS, "an order"])
def test_every_door_gives_the_same_answer(tmp_path, page, name):
    """evaluate.py, the server that reads, the server that replays, the review desk and read_page.py."""
    a, b, _ = {**OTHER, **WAITS, "an order": (*ORDER, None)}[name]
    slot, thresholds = {"A": line(a), "B": line(b)}, json.loads((FIXTURE / "configs" / "thresholds.json").read_text(encoding="utf-8"))
    said = lambda fields: {f: (fields[f]["status"], fields[f]["value"], fields[f]["reasons"]) for f in FIELDS}
    scored, data = said(score.ours(slot, thresholds)), page.read_bytes()
    assert scored == said(judge(slot, thresholds)) == said(reader(a, b).read([data])["fields"]) == said(read(page, a, b)["fields"])

    for folder in ("cache", "configs", "data/pages"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "configs" / "thresholds.json").write_text(json.dumps({"min_token_prob": thresholds["min_token_prob"]}))
    (tmp_path / "data" / "docset.json").write_text(json.dumps([{"doc_id": "X", "set": "dev"}]))
    (tmp_path / "data" / "pages" / "page.png").write_bytes(data)
    cached = [{**x, "run": "r", "doc_id": "X", "reading": r, "source": "fixture", "images": [{"path": "data/pages/page.png", "sha256": hashlib.sha256(data).hexdigest()}]} for r, x in slot.items()]
    (tmp_path / "cache" / "r.jsonl").write_text("".join(json.dumps(x) + "\n" for x in cached), encoding="utf-8")
    saved = SavedAnswers(tmp_path, made_up=True)
    assert said(CacheReader(saved).read([data])["fields"]) == scored
    queue = reviews.build_queue(tmp_path, saved.load(), made_up=True)
    assert {i["field"]: i["reasons"] for i in queue["items"]} == {f: why for f, (status, _, why) in scored.items() if status == "review"}
    assert queue["counts"]["accepted"] == sum(status == "accept" for status, _, _ in scored.values())


@pytest.mark.parametrize("name", [*OTHER, *WAITS])
def test_the_rules_for_the_whole_document_only_ever_make_an_answer_stricter(page, name):
    a, b, _ = {**OTHER, **WAITS}[name]
    slot, thresholds = {"A": line(a), "B": line(b)}, {"min_token_prob": 0.99}
    before = judge(slot, thresholds, off=("document",))
    for after in (judge(slot, thresholds), *(gate.hold_back(before, hold) for hold in gate.HOLDS)):
        assert all(RANK[after[f]["status"]] >= RANK[before[f]["status"]] and after[f]["value"] in (None, before[f]["value"]) for f in FIELDS)
        assert all(after[f]["value"] is None for f in FIELDS if after[f]["status"] == "abstain")
    got = read(page, a, b)
    assert got["document"]["held"] == {f: before[f]["status"] for f in FIELDS if got["fields"][f]["status"] != before[f]["status"]} != {}


def test_an_invented_order_on_an_empty_page_is_not_believed(tmp_path):
    speckled = Image.new("L", (1240, 1754), 250)
    for n in range(40):
        speckled.putpixel((n * 31 % 1240, n * 97 % 1754), 0)
    speckled.save(tmp_path / "empty.png")
    got = read(tmp_path / "empty.png", *ORDER)
    assert got["document"]["why"] == "blank_page" and {d["status"] for d in got["fields"].values()} == {"abstain"}
    assert set(got["document"]["held"].values()) == {"accept"}


def test_our_pages_are_not_empty():
    """All of them: evaluate.py and the review desk never look at the picture, so there an empty page would give another answer than elsewhere."""
    pages = sorted((ROOT / "data" / "pages").glob("*.png")) + sorted((ROOT / "data" / "stress").rglob("*.png"))
    with ThreadPoolExecutor(8) as pool:
        assert pages and not [p.name for p, blank in zip(pages, pool.map(lambda p: is_blank(p.read_bytes()), pages)) if blank]


def test_a_ban_without_the_name_of_its_law_waits_for_a_person_and_a_corrigendum_does_not(page):
    a, b = ORDER
    b = b.replace("of the Drugs and Cosmetics Act, 1940 (23 of 1940)", "of the said Act")
    got = read(page, a, b)
    assert got["document"]["why"] == "law_not_named" and got["fields"]["drugs"]["status"] == "review" and got["fields"]["drugs"]["value"][0]["text"] == "Testamol"
    assert got["fields"]["notification_no"]["status"] == "accept" and got["document"]["result"] == "ask a person"
    a = a.replace('"prohibit"', '"correct"')
    b = b_says("New Delhi, the 10th February, 2011\nG.S.R. 9001(E)", "CORRIGENDUM In the notification number G.S.R. 8000(E), for Testamol read Testamole.",
               "NEW DELHI, THURSDAY, FEBRUARY 10, 2011/MAGHA 21, 1932")
    assert read(page, a, b)["document"]["why"] is None


def test_a_letter_of_the_law_read_wrongly_does_not_make_it_another_law(page):
    a, b = ORDER
    assert read(page, a, b.replace("Cosmetics Act", "Cosmelics Act"))["fields"] == read(page, a, b)["fields"]
    for name in ("Drugs and Magic Remedies Act", "Narcotic Drugs and Psychotropic Substances Act", "Drugs (Control) Act"):
        assert read(page, a, b.replace("Drugs and Cosmetics Act", name))["document"]["why"] == "other_law"


def test_a_paper_that_only_quotes_an_order_goes_to_a_person(page):
    a = ORDER[0].replace('"publication_date": "2011-02-10"', '"publication_date": null')
    b = b_says("New Delhi, the 10th February, 2011\nG.S.R. 9001(E)", ORDER[1].split("3. ")[1].split("\n")[0])
    got = read(page, a, b)
    assert {d["status"] for d in got["fields"].values()} == {"accept"} and got["document"]["held"] == {}                  # the order in its own words: the values are right
    assert "no_heading" in gate.codes(got["fields"]["notification_no"])                                                    # recorded at every door
    assert got["document"]["result"] == "ask a person" and [r["code"] for r in got["document"]["remarks"]] == ["no_heading"]
    assert "press note" in read_page.table(got) and "प्रेस नोट" in read_page.report(got, [(1, page.read_bytes())], read_page.HI)
    with_hindi = b.replace("5. NOT ON PAGE", "5. नई दिल्ली, 10 फरवरी, 2011\nसा.का.नि. 9001(अ)")                               # a later page of the gazette has no date line
    assert read(page, a, with_hindi)["document"]["result"] == "accepted"


def test_pages_with_more_than_one_order_say_so(page):
    a, b = ORDER
    second = b.replace("4. NOT ON PAGE", "New Delhi, the 10th February, 2011\nG.S.R. 9002(E) Whereas the drug Madeupine is of no use.\n4. NOT ON PAGE")
    two = json.dumps([json.loads(a), {**json.loads(a), "notification_no": "G.S.R. 9002(E)"}])
    for x, y in ((a, second), (two, b), ('{"orders": %s}' % two, b)):
        got = read(page, x, y)
        assert (got["document"]["result"], got["document"]["why"]) == ("ask a person", "more_orders") and got["document"]["held"] == {"notification_no": "accept"}
        assert "G.S.R. 9001(E), G.S.R. 9002(E)" in read_page.table(got) and "G.S.R. 9002(E)" in read_page.table(got, read_page.HI)
    assert read(page, json.dumps([json.loads(a)] * 2), b)["document"]["result"] == "accepted"                               # the same order twice


def test_the_names_of_laws():
    text = 'under sections 6 and 8 of the Environment (Protection) Act, 1986, the said Act, that Act, Act, 1940; "Prevention of Food Adulteration Act"'
    assert gate.laws_named(text) == ["Environment (Protection) Act", "Prevention of Food Adulteration Act"]
    assert gate.laws_named("powers conferred by section 26A of the Act and section 10A of the said Act") == []
    assert gate.DRUG_LAW.search("the Drugs and Cosmetic Act") and gate.DRUG_LAW.search("Dru9s and Cosmetics Act") and not gate.DRUG_LAW.search('{"drugs": ["Cosmetics"]}')
    assert gate.other_law("powers conferred by paragraph 4 of the Drugs (Prices Control) Order, 2013") == "Drugs (Prices Control) Order"
    gate.laws_named("GAZETTE OF INDIA EXTRAORDINARY Act " * 3000)                      # an answer that repeats itself takes no time


# ---------------------------------------------------------------- opening files
def test_a_pdf_page_becomes_the_same_bytes_as_the_page_that_was_measured():
    docs = [d for d in json.loads((ROOT / "data" / "docset.json").read_text(encoding="utf-8")) if d["set"] == "dev" and (ROOT / d["src"]).exists()][:4]
    if not docs:
        pytest.skip("the gazette PDFs are not in the public copy")
    for d in docs:
        got = onepage.open_pages([ROOT / d["src"]], d["pages"])
        assert [data for _, data in got["pages"]] == [(ROOT / p).read_bytes() for p in d["images"]], d["doc_id"]


def pdf(path, count):
    pages = [Image.new("L", (300, 400), 255 - n) for n in range(count)]
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def test_a_long_pdf_says_which_pages_were_not_read(tmp_path, capsys):
    path = pdf(tmp_path / "long.pdf", 9)
    got = onepage.open_pages([path])
    assert [n for n, _ in got["pages"]] == [1, 2, 3, 4] and got["count"] == 9 and "Only pages 1 to 4 were read" in got["remarks"][0]["text"]
    got = onepage.open_pages([path], [5, 6])
    assert [n for n, _ in got["pages"]] == [5, 6] and got["remarks"] == []
    im = Image.new("L", (300, 400), 255)
    ImageDraw.Draw(im).rectangle((20, 20, 200, 200), fill=0)
    im.save(path, save_all=True, append_images=[im] * 8)
    assert read_page.main([str(path)], reader(*ORDER)) == read_page.PERSON                # every field accepted, and still five pages unread
    assert read_page.main([str(path), "--pages", "1-2"], reader(*ORDER)) == read_page.OK


def test_a_second_order_on_the_pages_is_not_left_out_without_a_word():
    path = next((ROOT / "data" / "gazettes").glob("2024-Aug-12*3266*"), None)
    if not path:
        pytest.skip("the gazette PDFs are not in the public copy")
    got = onepage.read(onepage.open_pages([path]), reader(*ORDER))
    assert got["document"]["result"] == "ask a person" and "S.O. 3266(E), S.O. 3267(E)" in got["document"]["remarks"][0]["text"]
    assert "All 8 values are accepted, but" in read_page.table(got) and "S.O. 3267(E)" in read_page.table(got, read_page.HI)
    assert onepage.open_pages([path], [2, 3])["remarks"] == []
    assert read_page.say("first", read_page.EN) in " ".join(read_page.table(got).split())                                  # and always, because a scan has no text of its own


@pytest.mark.parametrize("text, pages", [("2", [2]), ("1-3", [1, 2, 3]), ("1, 3-4", [1, 3, 4])])
def test_page_lists(text, pages):
    assert onepage.page_numbers(text) == pages


@pytest.mark.parametrize("text", ["", "0", "3-1", "one", "1-", "1-99999", "-2"])
def test_a_page_list_we_do_not_understand_is_refused(text):
    with pytest.raises(onepage.CannotRead):
        onepage.page_numbers(text)


def test_files_that_cannot_be_opened_get_a_plain_sentence(tmp_path, page):
    (tmp_path / "notes.txt").write_text("hello")
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.7 nothing more")
    (tmp_path / "half.png").write_bytes(page.read_bytes()[:400])
    for name, asked, words in [("notes.txt", None, "not a PDF or a picture"), ("broken.pdf", None, "cannot be opened"), ("half.png", None, "damaged"),
                               ("missing.pdf", None, "no file"), ("page.png", [2], "no page 2")]:
        with pytest.raises(onepage.CannotRead, match=words):
            onepage.open_pages([tmp_path / name], asked)


def test_a_photo_is_turned_upright_and_made_smaller_and_an_ordinary_picture_stays_as_it_is(tmp_path, page):
    im, exif = Image.new("RGB", (4000, 3000), "white"), Image.Exif()
    exif[0x0112] = 6
    im.save(tmp_path / "photo.jpg", exif=exif)
    got = onepage.open_pages([tmp_path / "photo.jpg"])
    assert Image.open(io.BytesIO(got["pages"][0][1])).size == (1950, 2600) and got["remarks"][0]["code"] == "turned"
    assert onepage.open_pages([page])["pages"] == [(1, page.read_bytes())]
    clear = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    clear.save(tmp_path / "clear.webp")
    assert Image.open(io.BytesIO(onepage.open_pages([tmp_path / "clear.webp"])["pages"][0][1])).getpixel((5, 5)) == (255, 255, 255)


def printed(ink=20, paper=255, size=(1240, 1754)):
    im = Image.new("L", size, paper)
    draw = ImageDraw.Draw(im)
    for y in range(140, 900, 44):
        draw.text((130, y), "The Central Government hereby prohibits the manufacture of", fill=ink, font_size=26)
    return im


def test_the_second_picture_inside_a_phone_photo_is_not_a_page(tmp_path):
    printed().save(tmp_path / "phone.jpg", format="MPO", save_all=True, append_images=[printed(size=(620, 877))])
    got = onepage.open_pages([tmp_path / "phone.jpg"])
    assert len(got["pages"]) == got["count"] == 1 and Image.open(io.BytesIO(got["pages"][0][1])).size == (1240, 1754)


@pytest.mark.parametrize("name", ["deep.png", "deep.tif", "clear.png"])
def test_the_model_sees_what_a_person_sees(tmp_path, name):
    """Scans with 16 bits a dot turn white and black print on a clear ground turns black when they are opened carelessly."""
    if name == "clear.png":
        im = Image.new("RGBA", (1240, 1754), (0, 0, 0, 0))
        im.paste((0, 0, 0, 255), mask=printed().point(lambda v: 255 - v))
    else:
        im = printed().convert("I").point(lambda v: v * 257).convert("I;16")
    im.save(tmp_path / name)
    data = onepage.open_pages([tmp_path / name])["pages"][0][1]
    low, high = Image.open(io.BytesIO(data)).convert("RGB").convert("L").getextrema()                                       # as run_patram.py opens it
    assert low < 40 and high == 255 and not is_blank(data)


@pytest.mark.parametrize("ink, paper", [(85, 135), (150, 205), (20, 255), (235, 30)])
def test_a_dim_or_faint_page_is_not_called_empty(ink, paper):
    out = io.BytesIO()
    printed(ink, paper).save(out, "JPEG", quality=80)
    assert not is_blank(out.getvalue())


def test_several_pictures_are_one_document(page):
    got = onepage.open_pages([page, page])
    stand_in = StandIn(*ORDER)
    onepage.read(got, onepage.PageReader(stand_in, "stand-in", FIXTURE))
    assert [n for n, _ in got["pages"]] == [1, 2] and stand_in.asked == [("A", 2, None), ("B", 2, None)]


# ---------------------------------------------------------------- the command line
def test_exit_codes_and_files(tmp_path, page, capsys):
    out = {k: str(tmp_path / f"out.{k}") for k in ("json", "html")}
    assert read_page.main([str(page), "--json", out["json"], "--html", out["html"]], reader(*ORDER)) == 0
    said = capsys.readouterr().out
    assert "ACCEPTED: Both readings agree" in said and "10 February 2011" in said and "Prohibits" in said
    assert json.loads(Path(out["json"]).read_text(encoding="utf-8"))["fields"]["drugs"]["status"] == "accept"
    assert read_page.main([str(page)], reader(ORDER[0].replace("2011-02-10", "2011-02-16"), ORDER[1])) == 3
    said = capsys.readouterr().out
    assert "ASK A PERSON" in said and re.search(r"A\s+has “16\s+February\s+2011”", re.sub(r"\n\s+", " ", said))
    assert read_page.main([str(page), "--pages", "x"]) == 2 and "not a list of pages" in capsys.readouterr().err


def test_an_answer_is_not_lost_when_a_file_cannot_be_written(tmp_path, page, capsys):
    (tmp_path / "file").write_text("x")
    for option in ("--json", "--html"):
        assert read_page.main([str(page), option, str(tmp_path / "file" / "out")], reader(*ORDER)) == 2
        said = capsys.readouterr()
        assert "ACCEPTED: Both readings agree" in said.out and "could not be written" in said.err


def test_an_old_report_does_not_stay_in_place_of_a_failed_reading(tmp_path, page, capsys):
    out = tmp_path / "report.html"
    assert read_page.main([str(page), "--html", str(out)], reader(*ORDER)) == 0 and "Testamol" in out.read_text(encoding="utf-8")
    assert read_page.main([str(tmp_path / "missing.png"), "--html", str(out)], reader(*ORDER)) == 2
    said = out.read_text(encoding="utf-8")
    assert "Testamol" not in said and "NO ANSWER" in said and "There is no file" in said
    assert "पढ़ा नहीं गया" in read_page.no_report("x", "y", read_page.HI)


def test_a_page_is_never_written_over(page, capsys):
    before = page.read_bytes()
    for out in (str(page), str(page.with_suffix(".pdf"))):
        with pytest.raises(SystemExit) as stopped:
            read_page.main([str(page), "--html", out], reader(*ORDER))
        assert stopped.value.code == 2
    assert page.read_bytes() == before


def test_a_difference_at_the_end_of_a_long_value_is_shown(page):
    long = "for use in combination with other medicines when given to patients with a history of liver disease and aged under %s years"
    a, b = ORDER[0].replace('"scope": null', f'"scope": "{long % 12}"'), ORDER[1]
    got = read(page, a, b)
    got["fields"]["scope"]["b"] = long % 18
    said = " ".join(read_page.reasons("scope", {**got["fields"]["scope"], "reasons": ["readings_differ: x"]}))
    assert "12 years" in said and "18 years" in said


def test_an_unsure_model_is_shown_as_unsure(page):
    got = read(page, *ORDER, sure=-0.5)
    assert {d["status"] for d in got["fields"].values()} == {"review"}
    assert "The model was unsure: 60% sure, and we ask for 95%." in read_page.reasons("drugs", got["fields"]["drugs"])


def test_a_page_nobody_has_read_gives_no_guess(tmp_path, page, capsys):
    out = tmp_path / "out.json"
    assert read_page.main([str(page), "--reader", "cache", "--json", str(out)]) == 2
    assert json.loads(out.read_text(encoding="utf-8")) == {"state": "unknown_page", "message": onepage.NEW_PAGE} and onepage.NEW_PAGE in capsys.readouterr().err


def test_a_broken_model_is_an_error_and_not_an_answer(tmp_path, page, capsys):
    broken = reader(*ORDER)
    broken.model.ask = lambda *_: 1 / 0
    assert read_page.main([str(page), "--json", str(tmp_path / "x.json")], broken) == 2
    assert "Nothing is said about this page" in capsys.readouterr().err and json.loads((tmp_path / "x.json").read_text())["state"] == "error"


def test_a_card_with_little_memory_sees_the_pages_smaller_and_that_is_said(page):
    got = read(page, *ORDER, small_memory=2)
    assert [r["code"] for r in got["document"]["remarks"]] == ["smaller"] and "12 parts" in read_page.table(got) and "12" in read_page.table(got, read_page.HI)
    with pytest.raises(onepage.CannotRead, match="too little memory"):
        read(page, *ORDER, small_memory=3)


# ---------------------------------------------------------------- what is missing on this computer
def test_without_torch_the_message_names_the_notebook(page, capsys, monkeypatch):
    monkeypatch.setattr(onepage, "_lacking", lambda names: ["torch"] if "torch" in names else [])
    assert read_page.main([str(page)]) == 2
    said = capsys.readouterr().err
    assert "Missing here: torch" in said and "kaggle/read_your_own_page.ipynb" in said and "Traceback" not in said
    assert (ROOT / onepage.NOTEBOOK).is_file()


def pretend_cards(monkeypatch, *gigabytes, mounted=None, fail=None):
    cuda = types.SimpleNamespace(is_available=lambda: bool(gigabytes), device_count=lambda: len(gigabytes),
                                 get_device_properties=lambda i: types.SimpleNamespace(total_memory=gigabytes[i] * 2**30))
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(cuda=cuda))
    monkeypatch.setattr(onepage, "_lacking", lambda names: [])
    runner = types.SimpleNamespace(MODEL="a/model", TEMP=Path("unused"), local_weights=lambda *_: mounted)

    def load(mode):
        if fail:
            raise fail
        return types.SimpleNamespace(folder=runner.local_weights())
    runner.Patram = load
    monkeypatch.setattr(onepage, "load_runner", lambda: runner)
    return runner


@pytest.mark.parametrize("cards, four_bit, mode", [((15, 15), False, "fp16-2gpu"), ((24,), False, "fp16-2gpu"), ((15,), False, "nf4-1gpu"), ((15, 15), True, "nf4-1gpu"), ((24,), True, "nf4-1gpu")])
def test_the_cards_decide_how_the_model_is_loaded(monkeypatch, cards, four_bit, mode):
    said = []
    pretend_cards(monkeypatch, *cards)
    assert onepage.load_model(four_bit, say=said.append).mode == mode
    assert bool(said) == (cards == (15,))                                                 # 4 bits without being asked for is said


def test_no_card_and_no_permission_are_said_plainly(monkeypatch):
    pretend_cards(monkeypatch)
    with pytest.raises(onepage.CannotRead, match="NVIDIA graphics card.*free notebook"):
        onepage.load_model()
    monkeypatch.setattr(onepage, "ON_KAGGLE", True)
    with pytest.raises(onepage.CannotRead, match="set the accelerator to GPU T4 x2"):
        onepage.load_model()
    pretend_cards(monkeypatch, 24, fail=OSError("401 Client Error"))
    with pytest.raises(onepage.CannotRead, match="accept the terms"):
        onepage.load_model()
    pretend_cards(monkeypatch, 24, fail=RuntimeError("CUDA out of memory"))
    with pytest.raises(onepage.CannotRead, match="too little free memory"):
        onepage.load_model()


def test_mounted_model_files_are_copied_to_the_local_disk_first(tmp_path, monkeypatch):
    mounted = tmp_path / "input"
    mounted.mkdir()
    (mounted / "config.json").write_text("{}")
    (mounted / "model-00001-of-00003.safetensors").write_bytes(b"x" * 1000)
    pretend_cards(monkeypatch, 15, 15, mounted=str(mounted)).TEMP = tmp_path / "local"
    model = onepage.load_model(say=lambda *_: None).model
    assert Path(model.folder) == tmp_path / "local" / "patram15" and sorted(p.name for p in Path(model.folder).iterdir()) == sorted(p.name for p in mounted.iterdir())


# ---------------------------------------------------------------- words and the report
def test_every_reason_has_words_in_both_languages():
    assert set(gate.REASONS) | set(gate.HOLDS) <= set(read_page.WHY)
    for table in (read_page.WHY, read_page.SAY, read_page.FIELD, read_page.STATUS):
        for pair in table.values():
            if pair:
                en, hi = pair
                assert en and hi and (re.search(r"[\u0900-\u097F]", hi) or en == hi) and re.findall(r"{(\w)}", en) >= re.findall(r"{(\w)}", hi)
    assert set(read_page.REMARK_HI) == set(onepage.REMARKS)


def test_a_start_day_is_said_in_plain_words():
    d = {"status": gate.REVIEW, "a": "for human use", "b": "for human use",
         "reasons": ["words_left: the copied order has words that neither the drugs nor the scope show (it does not start at once)", "readings_agree: both readings give the same value"]}
    assert read_page.reasons("scope", d) == ["Both readings say the same.", "The order names the day from which it counts, and the limit does not show it."]
    assert "लागू" in read_page.reasons("scope", d, read_page.HI)[1]


def test_words_we_do_not_use(page):
    made = [read_page.table(read(page, a, b), lang) for a, b in [ORDER, *(x[:2] for x in [*OTHER.values(), *WAITS.values()])] for lang in (0, 1)]
    text = " ".join([*made, (ROOT / "read_page.py").read_text(encoding="utf-8"), (ROOT / "scripts" / "make_judge_notebook.py").read_text(encoding="utf-8")])
    assert not re.search(r"\b(?:safe|approved|legal to sell|allowed to)\b|सुरक्षित|स्वीकृत", text, re.I)


@pytest.mark.parametrize("lang", [read_page.EN, read_page.HI])
def test_the_report_is_one_file_that_loads_nothing(page, lang):
    a, b = ORDER
    b = b.replace("Testamol", 'Testarnol <script>alert(1)</script><img src="https://example.org/x.png">')
    document = onepage.open_pages([page])
    document["name"] = '"><script>alert(2)</script>.png'
    got = onepage.read(document, reader(a, b))
    text = read_page.report(got, document["pages"], lang)
    assert "<script" not in text.lower() and not re.search(r"""(?:src|href)=["'](?!data:|#)|url\((?!data:)|@import""", text)
    style = re.search(r"<style>(.*?)</style>", text, re.S)[1]
    assert "'sha256-" + base64.b64encode(hashlib.sha256(style.encode()).digest()).decode() + "'" in text and "default-src 'none'" in text and " style=" not in text
    assert base64.b64encode(page.read_bytes()).decode() in text and "<mark>" in text and ("eczar" in text.lower())
    assert "green" not in style.replace("No green on purpose", "").lower()


# ---------------------------------------------------------------- the notebook
def check_nbformat(nb):
    """The rules of the nbformat 4.5 schema that apply to the cells we use. nbformat itself is not installed here."""
    assert set(nb) == {"cells", "metadata", "nbformat", "nbformat_minor"} and (nb["nbformat"], nb["nbformat_minor"]) == (4, 5)
    assert {"name", "display_name"} <= set(nb["metadata"]["kernelspec"]) and "name" in nb["metadata"]["language_info"]
    ids = [c["id"] for c in nb["cells"]]
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", i) for i in ids)
    for c in nb["cells"]:
        assert set(c) == {"cell_type", "id", "metadata", "source"} | ({"execution_count", "outputs"} if c["cell_type"] == "code" else set())
        assert c["cell_type"] in ("code", "markdown") and isinstance(c["metadata"], dict) and all(isinstance(s, str) for s in c["source"])
        assert c["cell_type"] != "code" or (c["execution_count"] is None and c["outputs"] == [])


def test_the_saved_notebook_is_valid_and_up_to_date():
    saved = (ROOT / onepage.NOTEBOOK).read_text(encoding="utf-8")
    assert saved == make_judge_notebook.text(), "run python scripts/make_judge_notebook.py"
    nb = json.loads(saved)
    check_nbformat(nb)
    kinds = [c["cell_type"] for c in nb["cells"]]
    assert all(kinds[n - 1] == "markdown" for n, k in enumerate(kinds) if k == "code")        # a sentence before each cell
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            compile("".join(c["source"]), c["id"], "exec")
    assert not re.search(r"hf_[A-Za-z0-9]{8,}", saved)


@pytest.mark.parametrize("secret", ["hf_made_up_token_for_this_test", None])
def test_the_notebook_runs_top_to_bottom_with_a_stand_in(tmp_path, page, monkeypatch, capsys, secret):
    shown = []
    ipython = types.ModuleType("IPython.display")
    ipython.HTML, ipython.display = lambda text: text, shown.append
    monkeypatch.setitem(sys.modules, "IPython", types.ModuleType("IPython"))
    monkeypatch.setitem(sys.modules, "IPython.display", ipython)

    class Secrets:
        def get_secret(self, name):
            if not secret:
                raise RuntimeError("No user secrets exist for kernel id")
            return secret
    monkeypatch.setitem(sys.modules, "kaggle_secrets", types.SimpleNamespace(UserSecretsClient=Secrets))
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setattr(read_page, "load_model", lambda: reader(*ORDER))
    mine = tmp_path / "input" / "my-pages"
    mine.mkdir(parents=True)
    (mine / "one.png").write_bytes(page.read_bytes())
    (mine / "two.pdf").write_bytes(b"%PDF-1.7 broken")
    (mine / "readme.txt").write_text("not a page")
    (tmp_path / "input" / "model").mkdir()
    (tmp_path / "input" / "model" / "model.safetensors.index.json").write_text("{}")
    (tmp_path / "input" / "model" / "logo.png").write_bytes(page.read_bytes())
    space = {"read_page": read_page, "CODE": str(ROOT)}
    for c in json.loads((ROOT / onepage.NOTEBOOK).read_text(encoding="utf-8"))["cells"]:
        if c["cell_type"] == "code" and not c["id"].startswith("kaggle-"):
            exec("".join(c["source"]).replace("/kaggle/input", (tmp_path / "input").as_posix()).replace("/kaggle/working", (tmp_path / "out").as_posix()), space)
    said = capsys.readouterr().out
    assert ("The token is there." in said) == bool(secret) and (secret or "hf_") not in said + "".join(shown)
    assert [Path(f).name for f in space["files"]] == ["one.png", "two.pdf"] and "two.pdf cannot be opened" in said and said.count("ACCEPTED: Both readings agree") == 2
    assert len(shown) == 2 and all(x.startswith("<iframe srcdoc=") and "<!doctype html>" in unescape(x) for x in shown)
    assert all('href="#' not in unescape(x) for x in shown)                               # it would load the notebook into the frame
    assert "Not read" in said and "readme.txt" in said and "logo.png" not in said
    assert sorted(p.stem for p in (tmp_path / "out" / "answers").glob("*.html")) == ["GSR-82E-2011_p1.png", "one.png", "two.pdf"]
    assert json.loads((tmp_path / "out" / "answers" / "two.pdf.json").read_text(encoding="utf-8"))["state"] == "error"


def test_two_files_of_one_name_keep_a_report_each(tmp_path, page, monkeypatch, capsys):
    ipython = types.ModuleType("IPython.display")
    ipython.HTML, ipython.display = lambda text: text, lambda *_: None
    monkeypatch.setitem(sys.modules, "IPython", types.ModuleType("IPython"))
    monkeypatch.setitem(sys.modules, "IPython.display", ipython)
    for folder in "ab":
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "page.png").write_bytes(page.read_bytes())
    for folder in "aba":                                                                  # a file read again takes its own place
        read_page.show(tmp_path / folder / "page.png", reader(*ORDER), tmp_path / "out")
    assert sorted(p.name for p in (tmp_path / "out").glob("*.html")) == ["page.png-2.html", "page.png.html"]


def test_the_code_cell_fetches_the_project_from_its_address(tmp_path, monkeypatch):
    cells = {c[1]: c[2] for c in make_judge_notebook.CELLS if c[0] == "code"}
    names, asked = {}, []
    exec(cells["settings"], names)
    assert names["REPO"] == "https://github.com/paras-lehana/rokpatra"
    monkeypatch.setattr("subprocess.run", lambda command, **_: asked.append(command))
    monkeypatch.setattr(read_page, "install_packages", lambda: None)
    exec(cells["kaggle-code"].replace("/kaggle/", tmp_path.as_posix() + "/"), names)
    assert asked == [["git", "clone", "--quiet", "--depth", "1", names["REPO"], tmp_path.as_posix() + "/working/rokpatra"]]
