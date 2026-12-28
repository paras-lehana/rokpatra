"""The gazette watch. No network: the lists are short copies of CDSCO's page of 28 December 2026, and the site is a stand-in."""
import hashlib
import json
import os
import sys
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import watch_gazette as site  # noqa: E402
from rokpatra.watch import CANNOT_TELL, NOT_RELEVANT, RELEVANT, OurData, assess, build_report, read_list, read_pages, read_title  # noqa: E402

HEAD = "<table><thead><tr ><th>S.no</th><th>Title</th><th>Release Date</th><th>Download Pdf</th><th>Pdf Size</th></tr></thead><tbody>"
LINK = "/opencms/opencms/system/modules/CDSCO.WEB/elements/download_file_division.jsp?num_id="


def tr(num_id, title, day):
    return (f"<tr>\n\n<td>1</td>\n<td>{title}</td>\n<td>{day}</td>\n"
            f"<td><a href='{LINK}{num_id}'><i class=\"fa fa-file-pdf-o\"></i></a></td>\n<td>594 KB</td>\n</tr>")


ANALYSTS = tr("MTQ5MDU=", "2026.11.20 S.O.6381(E)_Notification of 43 Government Analysts for the whole of India", "2026-Nov-20")
BAN = tr("MTUwOTk=", "2026.12.20 S.O. 7000(E)_Prohibition of Nimesulide &amp; its formulations", "2026-Dec-20")
UNCLEAR = tr("MTUwOTg=", "December 21 2026 GSR 1100(E)", "2026-Dec-21")
LATE = tr("MTUxMDA=", "2018.09.25_S.O. 4972,4973 4974_Corrigendums to S.O. dated 07.09.2018", "2018-Sep-25")


def event(no, day, action="prohibit", names=("nimesulide",), read_by="text-layer", file="data/gazettes/a.pdf"):
    return {"notification_no": no, "date": day, "action": action, "read_by": read_by, "source": {"url": None, "file": file},
            "subjects": [{"ingredients": [{"name": n} for n in names]}]}


OURS = OurData([event("S.O. 4489(E)", "2018-09-07"), event("S.O. 4490(E)", "2018-09-07"), event("S.O. 4595(E)", "2018-09-07"),
                event("S.O. 4595(E)", "2026-08-18", "restrict"), event("G.S.R. 411(E)", "2018-04-27", "restrict", ["oxytocin"]),
                event("S.O. 2394(E)", "2023-06-02", read_by="cdsco-list"), event("G.S.R. 499(E)", "2008-07-04"),
                event("S.O. 3285(E)", "2024-08-02")],
               [{"src": "data/gazettes_scans/b.pdf", "fields": {"notification_no": "S.O. 722(E)", "order_date": "2011-04-08", "action": "none"}}])

CORRIGENDUM = """CORRIGENDUM
New Delhi, the 25th September, 2018
S.O. 4973(E).—In the notification of the Government of India, in the Ministry of Health and Family Welfare (Department of
Health and Family Welfare) published in the Gazette of India, Extraordinary, Part II, Section 3, Sub-section (ii), vide number
S.O. 4489(E) dated the 7th September, 2018 (English version), in line number 5 for the word ‘Chloramphenicol’ read ‘Clotrimazole’.–
[F.No. X.11035/53/2014- DFQC(PT. II)]
SUDHIR KUMAR. Jt. Secy.
"""


def row(title, day="2026-12-20"):
    return {"id": title, "source": "gazette", "title": title, "listed_on": day, "url": "u:" + title}


def page(*rows, **change):
    return {"page": "gazette", "url": "list", "rows": list(rows), "unread": 0, "error": "", **change}


def report(pages, previous=None, **more):
    return build_report("2026-12-28T02:00:00+05:30", pages, previous, "2026-12-04", OURS, **more)


# ---- the list ------------------------------------------------------------------------------------------------------------


def test_reads_the_rows_and_counts_what_it_could_not_read():
    broken = "<tr><td>3</td><td>A row without a link</td><td>2026-Dec-01</td><td></td><td></td></tr>"
    rows, unread = read_list(HEAD + ANALYSTS + BAN + broken + "</table>")
    assert [r["listed_on"] for r in rows] == ["2026-11-20", "2026-12-20"] and unread == 1
    assert rows[1] == {"title": "2026.12.20 S.O. 7000(E)_Prohibition of Nimesulide & its formulations", "listed_on": "2026-12-20", "path": LINK + "MTUwOTk="}


@pytest.mark.parametrize("html, ids, unread", [
    (ANALYSTS.replace("</tr>", "") + BAN, ["MTQ5MDU=", "MTUwOTk="], 0),       # a row left open does not swallow the next one
    (ANALYSTS + BAN[:60], ["MTQ5MDU="], 1),                                   # the page was cut in the middle of a row
    (BAN.replace(LINK, ".example.org/download_file.jsp?num_id="), [], 1),     # an address that leaves CDSCO's site
])
def test_a_broken_page_loses_no_row_without_saying_so(html, ids, unread):
    rows, not_read = read_list(HEAD + html)
    assert ([r["path"].split("num_id=")[1] for r in rows], not_read) == (ids, unread)


def test_a_hindi_title_is_kept_and_listed():
    rows, unread = read_list(HEAD + tr("MTI=", "निमेसुलाइड पर प्रतिबंध", "2026-Dec-20"))
    assert (rows[0]["title"], unread) == ("निमेसुलाइड पर प्रतिबंध", 0)
    assert assess(row(rows[0]["title"]), OURS)["verdict"] == CANNOT_TELL


@pytest.mark.parametrize("title, orders, day, cites", [
    ("2024.08.12__DR_S.O. 3285(E) to 3287(E)_ Prohibition of FDCs", ["S.O. 3285(E)", "S.O. 3286(E)", "S.O. 3287(E)"], "2024-08-12", []),
    ("2018.09.25_S.O. 4972,4973 4974_Corrigendums to S.O. dated 07.09.2018", ["S.O. 4972", "S.O. 4973", "S.O. 4974"], "2018-09-25",
     [{"no": None, "date": "2018-09-07"}]),
    ("2018.06.29_GSR 602(E)_Extention of implementation date for GSR 411(E) dated 27.04.2018", ["G.S.R. 602(E)"], "2018-06-29",
     [{"no": "G.S.R. 411(E)", "date": "2018-04-27"}]),
    ("S.O.2617(E)_2014.10.13 Notification of Drugs Inspector", ["S.O. 2617(E)"], "2014-10-13", []),
    ("Drugs Prohibited vide Gazette notification, Feb 10, 2011 (G.S.R.82(E))", [], "2011-02-10", [{"no": "G.S.R. 82(E)", "date": None}]),
    ("GSR 227 Exemption of 2019 rules", ["G.S.R. 227"], "2020-01-01", []),
    ("2027.01.05 Stay on S.O. 4595(E) dated 07.09.2018", [], "2027-01-05", [{"no": "S.O. 4595(E)", "date": "2018-09-07"}]),
])
def test_number_and_date_from_real_titles(title, orders, day, cites):
    got = read_title(title, "2020-01-01")
    assert (got["orders"], got["date"], got["cites"]) == (orders, day, cites)


@pytest.mark.parametrize("title, verdict", [
    ("2025.03.12_S.O. 1158(E)_Banning of Chloramphenicol in food rearing animal systems", RELEVANT),
    ("2024.08.12_S.O. 9284(E)_Notification reg Prohibiton of Etodolac", RELEVANT),
    ("2024.02.05 S.O. 476(E) Revoke of notification GSR 144(E) dated 17.02.2017", RELEVANT),
    ("2019.01.29 GSR 602(E)_Extention of implementation date for GSR 411(E) dated 27.04.2018", RELEVANT),
    ("2026.11.20 S.O.6381(E)_Notification of 43 Government Analysts for the whole of India", NOT_RELEVANT),
    ("Animal Testing Ban-GSR 346(E)", NOT_RELEVANT),
    ("April 8, 2011 (S.O 722 (E)", NOT_RELEVANT),
    ("2025.12.29_ S.O. 9091(E)_Notification regarding Nimesulide above 100 mg in immediate release dosage form", CANNOT_TELL),
    ("2022.05.18_Final GSR 357(E)_Inclusion of Acitretin in Sch H of Drugs Rules 1945", CANNOT_TELL),
    ("April 3rd 2017 GSR 328(E)", CANNOT_TELL),
    ("2026.12.20 S.O. 7000(E)_Cancellation of licences of 35 FDCs", RELEVANT),
])
def test_sorts_by_title(title, verdict):
    assert assess(row(title), OURS)["verdict"] == verdict


def test_the_same_number_in_another_year_is_another_order():
    assert not assess(row("2024.03.01 S.O. 4595(E)_Prohibition of a drug"), OURS)["in_our_data"]
    assert assess(row("2026.08.18 S.O. 4595(E)_Prohibition of a drug"), OURS)["in_our_data"]


def test_a_publication_date_still_finds_the_order():
    assert assess(row("2024.08.12_DR_S.O. 3285(E)_ Prohibition of an FDC"), OURS)["in_our_data"]


def test_an_order_signed_in_december_is_found_by_its_january_date():
    ours = OurData([event("S.O. 6091(E)", "2025-12-29")], [])
    assert assess(row("2026.01.02_S.O. 6091(E)_Nimesulide", "2026-01-02"), ours)["in_our_data"]
    assert not assess(row("2026.03.02_S.O. 6091(E)_Nimesulide", "2026-03-02"), ours)["in_our_data"]


@pytest.mark.parametrize("title", ["Withdrawal of notification S.O. 4595(E) dated 07.09.2018", "S.O. 4595(E) dated 07.09.2018 quashed by the High Court"])
def test_a_late_notice_on_our_order_is_a_warning_and_not_the_order(title):
    got = assess(row(title, "2027-01-05"), OURS)
    assert got["verdict"] == RELEVANT and [(o["notification_no"], o["date"]) for o in got["may_change"]] == [("S.O. 4595(E)", "2018-09-07")]


def test_an_issue_number_gives_a_lead_and_no_claim():
    got = assess(row("July 5,2008 (G.S.R 364)", "2008-07-05"), OURS)
    assert not got["in_our_data"] and "G.S.R. 499(E) of 2008-07-04" in got["perhaps"]


# ---- the text of a file ----------------------------------------------------------------------------------------------------


def text_of(*pages):
    return {**read_pages(list(pages)), "file": "x.pdf", "same_as": []}


def test_the_text_names_the_one_order_that_a_corrigendum_changes():
    title = "2018.09.25_S.O. 4973_Corrigendum to S.O. dated 07.09.2018"
    assert len(assess(row(title), OURS)["may_change"]) == 3                       # the title alone: every order of that day
    got = assess(row(title), OURS, text_of(CORRIGENDUM))["may_change"]
    assert [(o["notification_no"], o["date"]) for o in got] == [("S.O. 4489(E)", "2018-09-07")]
    assert got[0]["because"].endswith("for the word ‘Chloramphenicol’ read ‘Clotrimazole’")


def test_the_text_can_raise_a_verdict_and_shows_a_wrong_number():
    got = assess(row("September 25 2018 GSR 3797(E)"), OURS, text_of(CORRIGENDUM))
    assert got["verdict"] == RELEVANT and "S.O. 4973(E)" in got["number_differs"]


def test_picture_pages_are_said_to_be_unread():
    got = assess(row("2018.09.25_S.O. 4973_Corrigendum to S.O. dated 07.09.2018"), OURS, text_of("", ""))
    assert "pictures" in got["text"] and len(got["may_change"]) == 3


def test_an_order_we_have_already_gives_no_second_warning():
    names_ours = CORRIGENDUM.replace("4973", "4490").replace("25th September", "7th September")
    assert "may_change" not in assess(row("2018.09.07_S.O. 4490(E) and 4999(E)"), OURS, text_of(names_ours))


def test_a_page_without_text_is_counted():
    assert assess(row("2018.09.25_S.O. 4973_Corrigendum"), OURS, text_of(CORRIGENDUM, ""))["pages_not_read"] == 1


def test_a_list_is_searched_for_orders_that_we_miss():
    listed = ("79. Rimonabant and its formulations for human use, prohibited for manufacture, sale and distribution. GSR NO.884 (E) Dated 11.12.2009 " * 6
              + "78. Diclofenac GSR NO. 499(E)Dated 04.07.2008")
    got = assess(row("List of drugs prohibited"), OURS, text_of(listed))
    assert got["names_orders_not_in_our_data"] == "G.S.R. 884(E) of 2009-12-11"


# ---- the report --------------------------------------------------------------------------------------------------------------
EARLIER = {"looked_at": "yesterday", "seen": {"gazette": {"known": "known"}}}


def test_new_means_not_on_the_earlier_list_even_with_an_old_date():
    known, late = row("known"), row("2018.09.25_S.O. 4973_Corrigendum", "2018-09-25")
    assert [r["title"] for r in report([page(known, late)], EARLIER)["new"]] == [late["title"]]


def test_a_known_file_with_another_title_is_new():
    got = report([page({**row("known"), "title": "known, now withdrawn"})], EARLIER)
    assert [(r["title"], r["earlier_title"]) for r in got["new"]] == [("known, now withdrawn", "known")]


def test_a_list_that_became_shorter_is_never_called_nothing_new():
    got = report([page()], EARLIER)
    assert got["pages"][0]["gone"] == ["known"] and "1 file(s)" in got["could_not_check"][0]["what"]
    assert "No new files on the lists." not in got["in_plain_words"]


def test_a_warning_stays_until_our_data_covers_that_day():
    notice = page(row("Notice on the stay of S.O. 4489(E) dated 07.09.2018"))
    first = report([notice], EARLIER)
    second = report([notice], first)
    assert first["new"] and not second["new"] and second["our_orders_to_check_again"][0]["orders"] == "S.O. 4489(E) of 2018-09-07"


def test_an_order_named_in_cdscos_own_list_is_relevant_even_when_its_title_says_nothing():
    listed, bare = row("List of drugs prohibited"), row("GSR 433 (E) dated 7.June 2012", "2012-06-07")
    texts = {listed["url"]: text_of("92. Test kits for tuberculosis. GSR 433(E) Dated 07.06.2012")}
    assert report([page(bare)])["not_in_our_data"] == []
    assert bare["title"] in [r["title"] for r in report([page(listed, bare)], texts=texts)["not_in_our_data"]]


def test_the_first_look_counts_from_the_day_our_registry_covers():
    assert [r["title"] for r in report([page(row("old", "2026-12-04"), row("fresh", "2026-12-05"))])["new"]] == ["fresh"]


def test_a_failed_list_is_never_called_nothing_new():
    failed = report([page(rows=None, error="the site answered with error 503")], EARLIER)
    words = "\n".join(failed["in_plain_words"])
    assert "COULD NOT CHECK the gazette list" in words and "not known" in words and "No new files on the lists" not in words
    after = report([page(row("known"), row("missed"))], failed)               # the earlier list survived the failure
    assert [r["title"] for r in after["new"]] == ["missed"]


def test_unread_rows_are_never_called_nothing_new():
    assert not any("No new files on the lists" in x for x in report([page(unread=2)])["in_plain_words"])


def test_a_replaced_file_points_to_our_orders():
    k = {"title": "A", "url": "a", "file": "data/gazettes/a.pdf", "replaced": True, "error": ""}
    got = report([page()], known=[k])
    assert got["replaced"] and any("S.O. 4489(E)" in g["orders"] for g in got["our_orders_to_check_again"])
    assert report([page()], got)["replaced"] == [k]                           # a look at the lists only does not forget it
    assert report([page()], got, known=[{**k, "replaced": False}])["replaced"] == []


def test_orders_known_from_a_list_only_are_counted_apart():
    got = report([page(row("2023.06.02_DR_S.O. 2394(E)_Banning of an FDC"), row("Notice on the FDC banned vide S.O. 2394(E) dated 02.06.2023"))])
    assert (got["coverage"]["likely_relevant_in_our_data"], got["coverage"]["of_these_gazette_not_read_by_us"]) == (2, 1)


# ---- asking the site -----------------------------------------------------------------------------------------------------------


class Site:
    """Answers like CDSCO: a one-line page that holds the address, then the file."""

    def __init__(self, files=None, lists=HEAD + ANALYSTS, modified="Thu, 11 Jul 2024 07:13:35 GMT"):
        self.files, self.lists, self.modified, self.downloads = files or {}, lists, modified, 0

    def __call__(self, url, first_byte_only=False):
        headers = Message()
        if "num_id=" in url:
            return f"<iframe src='/files/{url.split('=', 1)[1]}.pdf' width='100%'></iframe>".encode(), headers
        if "/files/" not in url:
            if isinstance(self.lists, Exception):
                raise self.lists
            return self.lists.encode(), headers
        body = self.files.get(url.split("/files/")[1].removesuffix(".pdf"))
        if body is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", headers, None)
        headers["Content-Range"], headers["Last-Modified"] = f"bytes 0-0/{len(body)}", self.modified
        self.downloads += not first_byte_only
        return (body[:1] if first_byte_only else body), headers


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "ROOT", tmp_path)
    path = tmp_path / "a.pdf"
    path.write_bytes(b"%PDF old")
    os.utime(path, (1.75e9, 1.75e9))                                          # copied in June 2025
    return {"title": "A", "url": site.BASE + LINK + "A", "path": path, "bytes": 8, "sha256": hashlib.sha256(b"%PDF old").hexdigest()}


@pytest.mark.parametrize("body, modified, replaced, downloads", [
    (b"%PDF old", "Thu, 11 Jul 2024 07:13:35 GMT", False, 0),                 # same size, older than our copy: nothing to download
    (b"%PDF new", "Thu, 11 Dec 2025 07:13:35 GMT", True, 1),                  # same size, other content
    (b"%PDF longer", "Thu, 11 Jul 2024 07:13:35 GMT", True, 1),
    (b"%PDF old", "Thu, 11 Dec 2025 07:13:35 GMT", False, 1),                 # saved again with the same content
])
def test_finds_a_quietly_replaced_file(held, monkeypatch, body, modified, replaced, downloads):
    cdsco = Site({"A": body}, modified=modified)
    monkeypatch.setattr(site, "request", cdsco)
    got = site.ask_again(held, None)
    assert (got["replaced"], got["error"], cdsco.downloads) == (replaced, "", downloads)


def test_a_file_that_is_gone_could_not_be_checked(held, monkeypatch):
    monkeypatch.setattr(site, "request", Site())
    got = site.ask_again(held, None)
    assert got["error"] == "the site answered with error 404" and not got["replaced"]


def test_a_damaged_new_file_is_reported_and_not_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(site, "NEW", tmp_path / "new")
    code, got = run(monkeypatch, tmp_path, Site({"MTUwOTk=": b"%PDF cut off"}, lists=HEAD + BAN), "--lists-only", "--fetch")
    assert code == 2 and "Nimesulide" in got["could_not_check"][0]["what"] and got["saved"] == {} and not (tmp_path / "new").exists()


def run(monkeypatch, tmp_path, cdsco, *args):
    monkeypatch.setattr(site, "request", cdsco)
    monkeypatch.setattr(site, "our_data", lambda: OURS)
    monkeypatch.setattr(site, "PAGES", {"gazette": "/list/"})
    monkeypatch.setattr(sys, "argv", ["watch_gazette.py", "--out", str(tmp_path / "watch.json"), *args])
    code = site.main()
    return code, json.loads((tmp_path / "watch.json").read_text(encoding="utf-8"))


def test_two_looks_in_a_row(monkeypatch, tmp_path, capsys):
    code, first = run(monkeypatch, tmp_path, Site(), "--lists-only")
    assert code == 0 and first["new"] == [] and "No new files on the lists." in capsys.readouterr().out
    code, second = run(monkeypatch, tmp_path, Site(lists=HEAD + UNCLEAR + BAN + ANALYSTS + LATE), "--lists-only")
    assert code == 0 and {r["id"]: r["verdict"] for r in second["new"]} == {"MTUwOTg=": CANNOT_TELL, "MTUwOTk=": RELEVANT, "MTUxMDA=": RELEVANT}


@pytest.mark.parametrize("answer", [TimeoutError("timed out"), "<html><body>Site under maintenance</body></html>"])
def test_no_answer_or_an_empty_page_is_a_failure(monkeypatch, tmp_path, capsys, answer):
    code, got = run(monkeypatch, tmp_path, Site(lists=answer), "--lists-only")
    assert code == 2 and got["could_not_check"] and "No new files on the lists" not in capsys.readouterr().out
