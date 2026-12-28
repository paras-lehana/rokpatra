"""The server and the review queue, on the made-up answers of tests/fixtures/eval. No model, no network, nothing real is written."""
import base64
import http.client
import io
import json
import shutil
import sys
import threading
import time
import wave
from pathlib import Path
from urllib.parse import quote

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import serve  # noqa: E402
from eval import score  # noqa: E402
from rokpatra import reviews  # noqa: E402

ME = {"reviewer": "T. Ester", "role": "Project team"}
ORDER = {"id": "S.O. 1(E)|2020-01-02#1", "no": "S.O. 1(E)", "date": "2020-01-02", "action": "prohibit", "text": "Testamol",
         "ingredients": [{"name": "testamol", "strength": None}], "match": "contains", "form": None, "species": "human", "age_below": None,
         "condition_text": None, "status": "prohibited", "status_since": "2020-01-02", "open_questions": [],
         "chain": [{"date": "2020-01-02", "what": "Prohibited by S.O. 1(E)", "no": "S.O. 1(E)"}]}


def make_base(folder):
    shutil.copytree(ROOT / "tests" / "fixtures" / "eval", folder)
    (folder / "registry").mkdir()
    (folder / "registry" / "registry.json").write_text(json.dumps(
        {"built_on": "2020-02-01", "covers_until": "2020-01-31", "sources_count": 1, "aliases": {}, "entries": [ORDER]}), encoding="utf-8")
    return folder


def start(base, **options):
    site = serve.Site(port=0, base=base, **options)
    threading.Thread(target=site.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return site


@pytest.fixture
def site(tmp_path):
    site = start(make_base(tmp_path / "base"), made_up=True)
    yield site
    site.shutdown()
    site.server_close()


def ask(site, path, body=None, headers=None, method=None):
    """(status, answer). A dict is sent as JSON, bytes as they are."""
    con = http.client.HTTPConnection("127.0.0.1", site.server_port, timeout=10)
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    con.request(method or ("POST" if data is not None else "GET"), path, data, {"Content-Type": "application/json", **(headers or {})})
    res = con.getresponse()
    raw = res.read()
    con.close()
    return res.status, json.loads(raw) if "json" in res.headers["Content-Type"] else raw


def page(site, name):
    return (site.base / "data" / "pages" / name).read_bytes()


def read(site, *pages, kind="notice"):
    status, got = ask(site, "/api/read", {"pages": [base64.b64encode(p).decode() for p in pages], "kind": kind})
    if status != 202:
        return status, got
    for _ in range(200):
        status, state = ask(site, "/api/read/" + got["job"])
        if state["state"] not in ("queued", "running"):
            return status, state
        time.sleep(0.02)
    raise AssertionError("the job never ended")


def item(site, doc_id, field):
    return next(i for i in ask(site, "/api/queue")[1]["items"] if (i["doc_id"], i["field"]) == (doc_id, field))


# ---------------------------------------------------------------- the queue
def test_the_queue_is_what_the_evaluation_sends_to_a_person(site):
    paths = score.Paths(ROOT, site.base, site.base, True)
    docs, gold = score.load_docs(paths)
    runs, _, _ = score.load_cache(paths, docs)
    rows = score.run_all(docs, gold, {}, runs, "fixture_main", json.loads(paths.thresholds.read_text()), systems=("OURS",))
    queue = ask(site, "/api/queue")[1]
    assert {(i["doc_id"], i["field"]) for i in queue["items"]} == {(r["doc_id"], r["field"]) for r in rows if r["status"] == "review"}
    assert queue["made_up"] and queue["counts"] == {"documents": len(gold), "accepted": sum(r["status"] == "accept" for r in rows),
                                                    "review": len(queue["items"]), "unanswered": sum(r["status"] == "abstain" for r in rows)}


def test_the_queue_shows_both_readings_and_never_our_own_pick(site):
    got = item(site, "FAKE-SCAN-2", "acts_on")
    assert got["a"] == [] and got["b"][0]["notification_no"] == "G.S.R. 8000(E)" and got["pages"] == ["FAKE-SCAN-2_p1.png"]
    assert any(r.startswith("earlier_order_left_out") for r in got["reasons"])
    assert not {"value", "status"} & set(got)
    assert ask(site, "/pages/" + got["pages"][0]) == (200, page(site, got["pages"][0]))


def test_a_missing_second_reading_cannot_be_chosen(site):
    file = site.base / "cache" / "FIXTURE_main.jsonl"
    lines = [x for x in file.read_text(encoding="utf-8").splitlines(True) if not ('"FAKE-SCAN-2"' in x and '"reading": "B"' in x)]
    file.write_text("".join(lines), encoding="utf-8")
    assert item(site, "FAKE-SCAN-2", "action")["readings"] == ["a"]
    status, got = ask(site, "/api/queue/FAKE-SCAN-2/action", {"choice": "b", **ME})
    assert status == 400 and got["error"] == "There is no reading B of this page."


def test_a_changed_page_picture_takes_the_document_out_and_says_so(site):
    (site.base / "data" / "pages" / "FAKE-SCAN-2_p1.png").write_bytes(page(site, "FAKE-SCAN-1_p1.png"))
    queue = ask(site, "/api/queue")[1]
    assert all(i["doc_id"] != "FAKE-SCAN-2" for i in queue["items"]) and "FAKE-SCAN-2 is left out" in " ".join(queue["remarks"])


def test_made_up_answers_never_reach_the_real_desk(tmp_path):
    base = make_base(tmp_path / "base")
    target = tmp_path / "queue.json"
    serve.write_queue(base, target)
    queue = json.loads(target.read_text(encoding="utf-8"))
    assert queue["items"] == [] and queue["run"] is None and queue["made_up"] is False


def test_a_broken_cache_line_is_reported(site):
    with open(site.base / "cache" / "FIXTURE_main.jsonl", "a", encoding="utf-8") as f:
        f.write('{"run": "half a li')
    assert "is broken" in " ".join(ask(site, "/api/queue")[1]["remarks"])


@pytest.mark.parametrize("line", ["null", "[1]", '{"reading": ["A"], "source": "fixture"}', '{"reading": "A", "source": "fixture", "run": "fixture_main"}'])
def test_an_odd_cache_line_is_left_out_and_the_rest_still_works(site, line):
    before = ask(site, "/api/queue")[1]
    with open(site.base / "cache" / "FIXTURE_main.jsonl", "a", encoding="utf-8") as f:
        f.write("\n" + line + "\n")
    after = ask(site, "/api/queue")[1]
    assert after["items"] == before["items"] and len(after["remarks"]) == len(before["remarks"]) + 1


def test_a_longer_run_of_other_pages_does_not_hide_the_queue(site):
    lines = [json.loads(x) for x in (site.base / "cache" / "FIXTURE_main.jsonl").read_text(encoding="utf-8").splitlines()]
    others = [{**x, "run": "registry", "doc_id": f"OTHER-{x['doc_id']}-{n}"} for x in lines for n in range(3)]
    (site.base / "cache" / "FIXTURE_registry.jsonl").write_text("".join(json.dumps(x) + "\n" for x in others), encoding="utf-8")
    queue = ask(site, "/api/queue")[1]
    assert queue["run"] == "fixture_main" and queue["items"]


def test_a_named_run_without_reading_a_is_reported(site):
    file = site.base / "configs" / "thresholds.json"
    file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "main_run": "no_such_run"}), encoding="utf-8")
    queue = ask(site, "/api/queue")[1]
    assert queue["run"] == "fixture_main" and "no_such_run" in " ".join(queue["remarks"])


def test_a_reading_that_repeats_itself_does_not_hold_up_the_queue():
    long = "Nimesulide 100 mg + Paracetamol 325 mg\n" * 100
    start_at = time.perf_counter()
    a, b = reviews.mark(long, long.replace("mide", "mlde").replace("mg", "mq"))
    assert time.perf_counter() - start_at < 2 and "".join(p for p, _ in a) == long and any(differs for _, differs in b)
    assert reviews.mark(long, long.upper()) == ([[long, False]], [[long.upper(), False]])


@pytest.mark.parametrize("a, b, want_a, want_b", [
    ("G.S.R. 82(E)", "G.S.R. 87(E)", [["G.S.R. ", False], ["8", False], ["2", True], ["(E)", False]], [["G.S.R. ", False], ["8", False], ["7", True], ["(E)", False]]),
    ("Aspirin + Caffeine", "Aspirin", [["Aspirin", False], [" + Caffeine", True]], [["Aspirin", False], ["", True]]),
    ("Rimonabant", "Rirnonabant", [["Ri", False], ["m", True], ["onabant", False]], [["Ri", False], ["rn", True], ["onabant", False]]),
    ("NIMESULIDE", "Nimesulide", [["NIMESULIDE", False]], [["Nimesulide", False]]),
])
def test_differences_are_marked_letter_by_letter(a, b, want_a, want_b):
    assert reviews.mark(a, b) == (want_a, want_b)


# ---------------------------------------------------------------- answers of people
def test_answers_are_added_and_never_overwritten(site):
    where, file = "/api/queue/FAKE-SCAN-2/acts_on", site.base / "data" / "reviews.jsonl"
    assert ask(site, where, {"choice": "a", **ME})[0] == 200
    first = file.read_text(encoding="utf-8")
    status, got = ask(site, where, {"choice": "b", "value": "something the sender made up", **ME})
    assert status == 200 and got["history"][-1]["value"] == [{"notification_no": "G.S.R. 8000(E)", "date": "1983-07-23"}]
    assert ask(site, where, {"choice": "undo", **ME})[0] == 200
    lines = file.read_text(encoding="utf-8")
    assert lines.startswith(first) and [json.loads(x)["choice"] for x in lines.splitlines()] == ["a", "b", "undo"]
    history = item(site, "FAKE-SCAN-2", "acts_on")["history"]
    assert len(history) == 3 and not reviews.is_answered({"history": history})


@pytest.mark.parametrize("typed, value", [("S.O. 4616 (E) dated the 7th September, 2018", [{"notification_no": "S.O. 4616(E)", "date": "2018-09-07"}]), (None, [])])
def test_a_typed_answer_gets_the_shape_of_the_field(site, typed, value):
    got = ask(site, "/api/queue/FAKE-SCAN-2/acts_on", {"choice": "other", "value": typed, **ME})[1]
    assert got["history"][-1]["value"] == value


@pytest.mark.parametrize("body, status", [
    ({"choice": "other", "value": "no number here", **ME}, 400), ({"choice": "other", "value": "  ", **ME}, 400), ({"choice": "maybe", **ME}, 400),
    ({"choice": "other", "value": "S.O. 5(E), 7 September 2018\n578(E) of 1983", **ME}, 400), ({"choice": "undo", **ME}, 400),
    ({"choice": "other", "value": "S.O. 5(E), 31 February 2018", **ME}, 400),
    ({"choice": "a", "reviewer": "", "role": "Doctor"}, 400), ({"choice": "a", "reviewer": "x" * 61, "role": "Doctor"}, 400)])
def test_an_answer_we_cannot_use_is_refused_and_not_written(site, body, status):
    got = ask(site, "/api/queue/FAKE-SCAN-2/acts_on", body)
    assert got[0] == status and got[1]["error"] and not (site.base / "data" / "reviews.jsonl").exists()


@pytest.mark.parametrize("field, typed", [("notification_no", "82"), ("notification_no", "82(E)"), ("order_date", "3011-01-01"), ("order_date", "2011-02-31"), ("drugs", "+")])
def test_a_typing_slip_is_refused(field, typed):
    with pytest.raises(reviews.BadAnswer, match="We cannot use this"):
        reviews.answer_line({"doc_id": "X", "field": field, "readings": ["a", "b"], "history": []}, {"choice": "other", "value": typed, **ME}, "run")


def test_lines_added_by_hand_do_not_run_into_ours(site):
    where, file = "/api/queue/FAKE-SCAN-2/acts_on", site.base / "data" / "reviews.jsonl"
    ask(site, where, {"choice": "a", **ME})
    file.write_text("\n" + file.read_text(encoding="utf-8").strip(), encoding="utf-8")       # an empty line, and no line break at the end
    assert ask(site, where, {"choice": "b", **ME})[0] == 200
    assert [x["choice"] for x in item(site, "FAKE-SCAN-2", "acts_on")["history"]] == ["a", "b"]


def test_a_field_that_does_not_wait_cannot_be_answered(site):
    assert ask(site, "/api/queue/FAKE-SCAN-2/order_date", {"choice": "a", **ME})[0] == 404


def test_a_broken_line_of_a_person_stops_the_queue_with_a_plain_message(site):
    for line in ('{"doc_id": "FAKE', "{}", "[]"):
        (site.base / "data" / "reviews.jsonl").write_text(line, encoding="utf-8")
        status, got = ask(site, "/api/queue")
        assert status == 500 and "Line 1 of data/reviews.jsonl is broken" in got["error"]


# ---------------------------------------------------------------- reading pages
def test_a_known_page_gives_the_saved_answer(site):
    status, got = read(site, page(site, "FAKE-SCAN-3_p1.png"))
    assert status == 200 and got["state"] == "done" and got["source"] == "fixture" and got["seconds"] == 5.0
    drugs = got["fields"]["drugs"]
    assert set(drugs) == {"status", "value", "a", "b", "reasons", "min_logprob"} and drugs["status"] == "review" and drugs["min_logprob"] < -0.4


def test_pages_may_come_in_any_order_but_must_be_complete(site):
    one, two = (page(site, f"GSR-885E-2009_p{n}.png") for n in (1, 2))
    assert read(site, two, one)[1]["state"] == "done"
    assert read(site, one)[1]["state"] == "unknown_page"


def test_a_page_that_looks_the_same_but_is_not_is_unknown(site):
    picture, out = Image.open(io.BytesIO(page(site, "FAKE-SCAN-3_p1.png"))), io.BytesIO()
    picture.putpixel((0, 0), (picture.getpixel((0, 0)) + 1) % 256)
    picture.save(out, "PNG")
    got = read(site, out.getvalue())[1]
    assert got["state"] == "unknown_page" and "graphics card" in got["message"] and "fields" not in got


def test_a_pack_photo_is_not_read_as_a_gazette_page(site):
    assert read(site, page(site, "FAKE-SCAN-3_p1.png"), kind="pack")[1]["state"] == "unknown_page"


def test_bad_uploads_are_refused(site):
    good = base64.b64encode(page(site, "FAKE-SCAN-3_p1.png")).decode()
    send = lambda *pages, kind="notice": ask(site, "/api/read", {"pages": list(pages), "kind": kind})[0]
    big, wide = base64.b64encode(b"x" * 6_500_000).decode(), io.BytesIO()
    Image.new("1", (9000, 9000)).save(wide, "PNG")
    webp = io.BytesIO()
    Image.new("L", (4, 4)).save(webp, "WEBP")
    assert send() == send(*[good] * 7) == send(good, kind="other") == send("not base64!") == send(7) == 400
    assert send(big, big) == 413 and send(base64.b64encode(wide.getvalue()).decode()) == 413
    assert send(good[:80]) == send(base64.b64encode(b"<html>").decode()) == send(base64.b64encode(webp.getvalue()).decode()) == 415
    assert ask(site, "/api/read", b"x" * (serve.MAX_READ_BODY + 1)) == (413, {"error": "This is too large."})
    assert ask(site, "/api/read", b"[1, 2]")[0] == ask(site, "/api/read", b"{")[0] == 400


class SlowReader:
    name, most, now = "patram", 0, 0

    def __init__(self):
        self.go = threading.Event()

    def read(self, pages):
        self.now += 1
        self.most = max(self.most, self.now)
        self.go.wait(5)
        self.now -= 1
        raise RuntimeError("secret detail C:/somewhere")


def test_one_job_at_a_time_a_short_queue_and_no_inside_details(site, capsys):
    site.jobs.reader = slow = SlowReader()
    body = {"pages": [base64.b64encode(page(site, "FAKE-SCAN-3_p1.png")).decode()], "kind": "notice"}
    answers = [ask(site, "/api/read", body) for _ in range(8)]
    assert {s for s, _ in answers} == {202, 429} and 4 <= sum(s == 202 for s, _ in answers) <= 5
    slow.go.set()
    jobs = [a["job"] for s, a in answers if s == 202]
    while any(ask(site, "/api/read/" + j)[1]["state"] in ("queued", "running") for j in jobs):
        time.sleep(0.02)
    ends = [ask(site, "/api/read/" + j)[1] for j in jobs]
    assert slow.most == 1 and {e["state"] for e in ends} == {"error"} and "secret" not in json.dumps(ends)
    assert "secret detail" in capsys.readouterr().err                      # but whoever runs the server can see it
    assert ask(site, "/api/read/nothing")[0] == 404


# ---------------------------------------------------------------- who may ask, and for what
@pytest.mark.parametrize("path", ["/../serve.py", "/desk/../serve.py", "/%2e%2e/serve.py", "/desk/%2e%2e%2fserve.py", "/desk/..%5c..%5cserve.py", "/pages/../gold.jsonl",
                                  "/pages/", "/data/gold.jsonl", "/serve.py", "/build.mjs", "//C:/Windows/win.ini", "/C:/Windows/win.ini", "/desk//C:/Windows/win.ini",
                                  "/index.html%00.js", "/desk/index.html::$DATA", "/.gitignore", "/pages", "/api/nothing"])
def test_nothing_else_can_be_read(site, path):
    status, got = ask(site, path)
    assert status == 404 and set(got) == {"error"}


@pytest.mark.parametrize("path, start_of", [("/app/", b"<!doctype html>"), ("/desk/", b"<!doctype html>"), ("/desk/desk.js", b"// The review desk")])
def test_the_app_and_the_desk_are_served(site, path, start_of):
    assert ask(site, path)[1].startswith(start_of)


@pytest.mark.parametrize("path, leads_to", [("/", "/app/"), ("/app", "/app/"), ("/desk", "/desk/")])
def test_short_addresses_lead_to_the_page(site, path, leads_to):
    con = http.client.HTTPConnection("127.0.0.1", site.server_port)
    con.request("GET", path)
    res = con.getresponse()
    assert (res.status, res.headers["Location"]) == (302, leads_to)
    con.close()


def test_the_app_can_ask_with_an_address_of_its_own(site):
    assert ask(site, "/app/api/health") == ask(site, "/api/health")


STRANGE_HOSTS = ("evil.example@127.0.0.1", "evil.example@localhost", "evil.example:80@127.0.0.1:8765", "@127.0.0.1", "127.0.0.1/evil.example", "127.0.0.1#evil.example", "127.0.0.1?x",
                 "local\thost", "localhost ", " localhost", "local%68ost", "localhost,evil.example", "localhost:", "localhost:80:80", "localhost:x", "[::1", "::1]", "[::1]x", "लोकल", "")


def test_only_a_plain_host_name_or_address_is_ours():
    """urlsplit() finds "127.0.0.1" behind an @ and drops tabs, so the header is checked as a whole first."""
    ours = ("localhost", "LOCALHOST", "localhost:8765", "127.0.0.1", "127.0.0.1:8765", "192.168.1.5:8765", "[::1]", "[::1]:8765", "shop-pc", "shop-pc:80")
    assert [h for h in ours if not serve.own_host(h, "shop-pc")] == []
    assert [h for h in STRANGE_HOSTS if serve.own_host(h, "shop-pc")] == []


def test_a_strange_host_header_is_refused(site):
    for host in ("evil.example@127.0.0.1", "127.0.0.1/evil.example", "local%68ost"):
        assert ask(site, "/api/queue", headers={"Host": host})[0] == 403, host


def test_requests_from_another_site_are_refused(site):
    where, body, own = "/api/queue/FAKE-SCAN-2/acts_on", {"choice": "a", **ME}, f"127.0.0.1:{site.server_port}"
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"}, {"Host": "evil.example"},
                    {"Host": "evil.example", "Origin": "http://evil.example"}):
        assert ask(site, where, body, headers)[0] == 403
    assert ask(site, "/api/queue", headers={"Host": "evil.example"})[0] == 403
    assert ask(site, where, body, {"Content-Type": "text/plain"})[0] == 415      # what a plain form on another site could send
    assert not (site.base / "data" / "reviews.jsonl").exists()
    assert ask(site, where, body, {"Origin": "http://" + own})[0] == 200


def test_the_server_listens_on_this_computer_only_by_default(site):
    assert site.server_address[0] == "127.0.0.1"


# ---------------------------------------------------------------- small answers
def test_health_and_check(site):
    assert ask(site, "/api/health")[1] == {"ok": True, "version": serve.VERSION, "reader": "cache", "asr": "none", "covers_until": "2020-01-31"}
    got = ask(site, "/api/check?text=testamol+500+mg&form=tablet&age=30")[1]
    assert got["result"] == "MATCH" and got["status"] == "prohibited"
    assert ask(site, "/api/check")[0] == ask(site, "/api/check?text=x&age=old")[0] == ask(site, "/api/check?text=x&on=today")[0] == 400
    (site.base / "registry" / "registry.json").unlink()
    assert ask(site, "/api/check?text=testamol")[0] == 503 and ask(site, "/api/health")[1]["covers_until"] is None


@pytest.mark.parametrize("more", ["form=tablets", "species=cow", "release=sr", "age=nan", "age=-5", "age=200", "on=2026-02-30", "on=20260131", "on=२०२६-०१-३१", "text=paracetamol", "dose=5"])
def test_a_question_we_would_answer_wrongly_is_refused(site, more):
    status, got = ask(site, "/api/check?text=testamol&" + quote(more, safe="=&"))
    assert status == 400 and got["error"]


def sound(seconds=1.0, rate=16_000, channels=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"\0\0" * channels * int(seconds * rate))
    return out.getvalue()


class FakeListener:
    LANGUAGES, MODEL = {"hi": "Hindi"}, "fake"

    def hear(self, wav, lang):
        return "testamol"


def test_speech(site):
    wav = {"Content-Type": "audio/wav"}
    status, got = ask(site, "/api/listen?lang=hi", sound(), wav)
    assert status == 503 and "Type the names" in got["error"]
    site.listener = FakeListener()
    for bad in (sound(rate=8000), sound(channels=2), sound(seconds=20.1), b"RIFF nothing"):
        assert ask(site, "/api/listen?lang=hi", bad, wav)[0] == 415
    assert ask(site, "/api/listen?lang=xx", sound(), wav)[0] == 400
    assert ask(site, "/api/listen?lang=hi", sound(seconds=60), wav)[0] == 413
    pytest.importorskip("rokpatra.spoken")
    status, got = ask(site, "/api/listen?lang=hi", sound(), wav)
    assert status == 200 and got["text"] == "testamol" and [n["name"] for n in got["names"]] == ["testamol"]
