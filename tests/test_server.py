"""The web server, asked over a real connection. Pages come from the real folders, readings from tests/fixtures/eval; nothing real is written."""
import base64
import csv
import gzip
import http.client
import io
import json
import random
import re
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode
from xml.etree import ElementTree as ET

import pytest
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import serve  # noqa: E402
from rokpatra import bulk, feeds, lookup, reviews  # noqa: E402
from server import app as web, door, shapes  # noqa: E402
from server.state import State  # noqa: E402
from scripts import build_web  # noqa: E402
from test_serve import ME, FakeListener, SlowReader, sound  # noqa: E402
import test_serve  # noqa: E402

WAITS = "/api/v1/queue/FAKE-SCAN-2/acts_on"
THREE = "glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg"


def make_base(folder):
    """The made-up base of the first server, its one order written out in full."""
    base = test_serve.make_base(folder)
    file = base / "registry" / "registry.json"
    registry = json.loads(file.read_text(encoding="utf-8"))
    for step in registry["entries"][0]["chain"]:
        step.update(source_title="Made-up gazette", source_url="https://example.org/1.pdf", page=1, read_by="text-layer", status="accepted")
    file.write_text(json.dumps(registry), encoding="utf-8")
    return base


class Site:
    def __init__(self, state, **options):
        self.state = state
        self.server = uvicorn.Server(uvicorn.Config(web.create_app(state, **options), port=0, ws="none", log_level="error", access_log=False, server_header=False))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.01)
        self.port = self.server.servers[0].sockets[0].getsockname()[1]

    def stop(self):
        self.server.should_exit = True
        self.thread.join(10)

    def raw(self, path, body=None, headers=None, method=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        con.request(method or ("POST" if data is not None else "GET"), path, data, {**({"Content-Type": "application/json"} if data is not None else {}), **(headers or {})})
        res = con.getresponse()
        got = res.read()
        con.close()
        return res.status, res.headers, got

    def ask(self, path, body=None, headers=None, method=None):
        status, head, got = self.raw(path, body, headers, method)
        return status, json.loads(got) if "json" in head["Content-Type"] else got


@pytest.fixture
def site(tmp_path):
    site = Site(State(make_base(tmp_path / "base"), made_up=True))
    yield site
    site.stop()


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    """The real registry, copied once so that a rebuild during the tests cannot disturb them, next to made-up readings."""
    base = make_base(tmp_path_factory.mktemp("real") / "base")
    for name in ("registry.json", "events.jsonl"):
        (base / "registry" / name).write_bytes((ROOT / "registry" / name).read_bytes())
    site = Site(State(base, made_up=True), per_minute=10_000, heavy_per_minute=1000)
    yield site
    site.stop()


@pytest.fixture(scope="module")
def registry(real):
    return json.loads((real.state.base / "registry" / "registry.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def events(real):
    return [json.loads(line) for line in (real.state.base / "registry" / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def cases():
    return [(c["query"], c.get("on_date")) for c in json.loads((ROOT / "data" / "lookup_cases.json").read_text(encoding="utf-8"))["cases"]]


def node(code):
    return subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True).stdout.strip()


def picture(site, name):
    return (site.state.base / "data" / "pages" / name).read_bytes()


def read(site, *pages, kind="notice", address="/api/v1/read"):
    status, got = site.ask(address, {"pages": [base64.b64encode(p).decode() for p in pages], "kind": kind})
    if status != 202:
        return status, got
    for _ in range(300):
        status, state = site.ask(f"{address}/{got['job']}")
        if state["state"] not in ("queued", "running"):
            return status, state
        time.sleep(0.02)
    raise AssertionError("the job never ended")


# ---------------------------------------------------------------- the same answers as the lookup
def test_check_is_the_lookup_with_a_source(real, registry):
    query = {"text": "nimesulide", "strength": "200 mg", "form": "tablet", "age": 40}
    want = lookup.check(query, registry)
    for status, got in (real.ask("/api/v1/check?" + urlencode(query)), real.ask("/api/v1/check", query)):
        sources = [m.pop("source") for m in got["matches"]]
        assert status == 200 and got == want and sources[0]["url"].startswith("https://") and sources[0]["page"]
    assert want["result"] == "MATCH" and want["status"] == "prohibited"


@pytest.mark.parametrize("on, status", [("2018-12-31", "prohibited"), ("2019-06-01", "allowed_again"), ("2026-06-01", "prohibited")])
def test_a_day_in_the_past(real, on, status):
    """Prohibited in 2018, quashed in February 2019, restored in January 2026."""
    got = real.ask("/api/v1/check?" + urlencode({"text": THREE, "on": on}))[1]
    order = next(m for m in got["matches"] if m["id"] == "S.O. 4472(E)|2018-09-07")
    assert got["result"] == "MATCH" and order["status"] == status and all(m["source"]["date"] <= on for m in got["matches"])


def test_an_order_of_2016_tells_what_became_of_it(real):
    """S.O. 815(E) of 10 March 2016 was set aside; the product stands under S.O. 4711(E) since 2018."""
    got = real.ask("/api/v1/check?" + urlencode({"text": "S.O. 815(E)"}))[1]
    [match] = got["matches"]
    assert match["id"] == "S.O. 4711(E)|2018-09-07" and match["via"]["no"] == "S.O. 815(E)" and match["via"]["date"] == "2016-03-10"
    assert [step["date"] for step in match["later"]][:2] == ["2016-12-01", "2017-12-15"] and "Quashed by the Delhi High Court" in got["message"]
    found = real.ask("/api/v1/orders?" + urlencode({"q": "S.O. 815(E)"}))[1]["orders"]
    assert [o["id"] for o in found] == [match["id"]] and found[0]["via"]["no"] == "S.O. 815(E)"


@pytest.mark.parametrize("more, result", [({}, "CONDITIONAL"), ({"animal": "food"}, "MATCH"), ({"animal": "other"}, "CONDITIONAL")])
def test_an_order_for_animals_that_give_food(real, more, result):
    got = real.ask("/api/v1/check?" + urlencode({"text": "chloramphenicol", "species": "animal", **more}))[1]
    assert got["result"] == result and got["matches"][0]["animals"] == "food" and (got["ask"] == ["species"]) == (not more)


def test_a_tablet_is_not_yet_a_dispersible_tablet(real):
    ask = lambda form: real.ask("/api/v1/check?" + urlencode({"text": "nimesulide 100 mg + paracetamol 325 mg", "form": form, "age": 40}))[1]          # noqa: E731
    assert ask("dispersible tablet")["status"] == "prohibited" and ask("tablet")["ask"] == ["form"] and "dispersible tablet" in ask("tablet")["questions"][0]
    plain = ask("plain tablet")
    assert plain["result"] == "CONDITIONAL" and not plain["ask"] and "S.O. 2394(E) names it only as dispersible tablet" in plain["message"]


def test_no_field_of_an_answer_is_lost_or_wrong(real, registry):
    """Every shape must accept what the registry really holds, and must not drop a key."""
    for e in registry["entries"]:
        order = real.state.order(e["id"])
        shapes.Order.model_validate(order)
        assert set(order) == set(shapes.Order.model_fields)
        assert all(set(step) - {"status"} == set(shapes.ChainStep.model_fields) for step in order["chain"])
    for query, on in cases():
        answer = real.state.check(query, on)
        shapes.CheckAnswer.model_validate(answer)
        assert set(answer) == set(shapes.CheckAnswer.model_fields)
        assert all(set(m) == set(shapes.Match.model_fields) for m in answer["matches"]) and all(set(m) == set(shapes.Similar.model_fields) for m in answer["similar"])


def test_the_quick_lookup_gives_the_same_answers(registry):
    quick = bulk.Lookup(registry)
    names, asked = sorted(registry["aliases"]), cases()
    for n, e in enumerate(registry["entries"][::9]):
        first = (e["ingredients"] or [{"name": "aspirin"}])[0]["name"]
        asked += [(e["text"], None), (e["no"], "2018-12-31"), (f"{first} + {names[n * 7 % len(names)]}", "2020-01-01"), (first[:-1] + "x 10 mg tablet", None)]
    for query, on in asked:
        assert quick.check(query, on) == lookup.check(query, registry, on), query


def test_quick_close_names_are_the_same_close_names(registry):
    quick, known, rng = bulk.Lookup(registry), lookup._known(registry), random.Random(5)
    pool = sorted(quick.offered)
    for _ in range(400):
        name = rng.choice(pool)
        for _ in range(rng.randint(0, 3)):                  # up to three slips of the finger
            at = rng.randrange(len(name) + 1)
            name = name[:at] + rng.choice(("", rng.choice("aeiou nm5"))) + name[at + rng.randint(0, 1):]
        assert quick.suggest(name) == lookup._suggest(name, registry, known), name


# ---------------------------------------------------------------- lists
def test_a_long_list_of_unknown_names_stops_looking_for_close_ones_and_says_so(registry, monkeypatch):
    quick, asked = bulk.Lookup(registry), []
    monkeypatch.setattr(bulk, "MAX_SPELLED", 3)
    monkeypatch.setattr(quick, "suggest", lambda name, real=quick.suggest: asked.append(name) or real(name))
    lines = [{"text": t} for t in ("Zzzzol", "Qqqqam", "nimesulidd", "Wwwwin + aspirin", "Zzzzol", "paracetamol", "Zzzzol + Kkkkol")]
    rows, counts = bulk.check_lines(lines, quick)
    assert asked == ["zzzzol", "qqqqam", "nimesulidd"], "each name once, and no more than the limit"
    assert [r["not_spelled"] for r in rows] == [False, False, False, True, False, False, True]
    assert "did you mean nimesulide" in rows[2]["message"]
    for r in rows:
        assert ("more than 3 names we do not know, so we did not look for close spellings here" in r["message"]) == r["not_spelled"], r
    assert [r["answer"] for r in rows] == ["unread"] * 5 + ["not_found", "unread"], "the answer itself does not change"


def test_a_list_of_nonsense_takes_seconds(registry):
    """300 lines of 40 unknown names each took 50 seconds when every name was compared with every name we know."""
    rng = random.Random(3)
    lines = [{"text": " + ".join("".join(rng.choice("abcdefghiklmnoprstuvz") for _ in range(9)) for _ in range(40))} for _ in range(300)]
    start = time.perf_counter()
    rows, _ = bulk.check_lines(lines, bulk.Lookup(registry))
    assert time.perf_counter() - start < 15 and rows[-1]["not_spelled"] and not rows[0]["not_spelled"]


def test_a_list_has_one_answer_for_each_line_and_each_has_its_day(real, registry):
    then = bulk.answer_key(lookup.check({"text": THREE}, registry, "2019-06-01"))
    status, got = real.ask("/api/v1/bulk", {"on": "2019-06-01", "lines": [
        THREE, {"text": THREE, "on": "2018-12-31"}, {"text": THREE, "on": "31.12.2018"}, "paracetamol", {"text": "paracetamol", "strength": "500 mg", "form": "Tablet"}, "Zzzzol forte"]})
    assert status == 200 and [r["answer"] for r in got["lines"]] == [then, "prohibited", "bad_date", "not_found", "not_found", "unread"]
    assert then != "prohibited" and [r["line"] for r in got["lines"]] == [1, 2, 3, 4, 5, 6] and sum(got["counts"].values()) == 6 and got["counts"]["not_found"] == 2
    assert got["lines"][1]["order"]["source"]["page"] and "was not checked" in got["lines"][2]["message"] and got["lines"][2]["order"] is None


def test_five_thousand_lines_and_not_one_more(real):
    line = {"text": "nimesulide 200 mg tablet"}
    status, got = real.ask("/api/v1/bulk", {"lines": [line] * 5000})
    assert status == 200 and got["counts"] == {"prohibited": 5000}
    status, got = real.ask("/api/v1/bulk", {"lines": [line] * 5001})
    assert status == 400 and "5000" in got["error"]
    for bad in ({"lines": []}, {"lines": [{"text": ""}]}, {"lines": ["x" * 501]}, {"lines": [{"text": "a", "strenght": "5 mg"}]}, {}, {"lines": 5}):
        assert real.ask("/api/v1/bulk", bad)[0] == 400


@pytest.mark.parametrize("query", ["nimesulide 200 mg tablet", "nimesulide", "S.O. 4595(E) 2026", "S.O. 4595(E)", "paracetamol", "nosuchname", "vitamin c + paracetamol",
                                   "glimepiride 2 mg + pioglitazone 15 mg + metformin 500 mg", "S.O. 99999(E)"])
def test_the_word_for_an_answer_is_the_same_as_on_the_screens(registry, query):
    answer = lookup.check(query, registry)
    assert node(f"import {{answerKey}} from {json.dumps((ROOT / 'ui' / 'status.js').as_uri())}; console.log(answerKey({json.dumps(answer)}))") == bulk.answer_key(answer)


# ---------------------------------------------------------------- orders and changes
def test_find_orders(real, registry):
    find = lambda **q: real.ask("/api/v1/orders?" + urlencode(q))[1]                    # noqa: E731
    everything = find(per_page=500)
    assert everything["total"] == len(registry["entries"]) and [o["date"] for o in everything["orders"]] == sorted((o["date"] for o in everything["orders"]), reverse=True)
    assert {o["date"] for o in find(q="S.O. 4595(E)")["orders"]} == {"2018-09-07", "2026-08-18"}
    assert find(q="so 4595 2026")["total"] == 1 and find(q="nimesulide", year=2025, action="prohibit")["orders"][0]["id"] == "S.O. 6091(E)|2025-12-29"
    ids = lambda name: {o["id"] for o in find(q=name, per_page=500)["orders"]}         # noqa: E731
    assert {e["id"] for e in registry["entries"] if any(i["name"] == "paracetamol" for i in e["ingredients"])} <= ids("acetaminophen") <= ids("paracetamol")
    assert {o["species"] for o in find(species="animal", per_page=500)["orders"]} == {"animal", "both"}
    before = find(on="2018-12-31", per_page=500)["orders"]
    assert before and all(o["since"] <= "2018-12-31" for o in before) and "S.O. 6091(E)|2025-12-29" not in {o["id"] for o in before}
    pages = [find(page=n, per_page=300)["orders"] for n in range(1, 5)]
    assert len({o["id"] for p in pages for o in p}) == len(registry["entries"]) and pages[3] == []


def test_one_order_shows_its_chain_files_and_fingerprints(real, events):
    status, got = real.ask("/api/v1/orders/" + quote("G.S.R. 82(E)|2011-02-10#1", safe=""))
    assert status == 200 and got["age_below"] == 12 and got["chain"][0]["how_read"].endswith(".")
    here = "/api/v1/orders/" + quote("S.O. 6091(E)|2025-12-29", safe="")
    got, event = real.ask(here)[1], next(e for e in events if e["event_id"] == "S.O. 6091(E)|2025-12-29")
    step = got["chain"][-1]
    assert step["sha256"] == event["source"]["sha256"] and "/" not in step["file"] and step["page"] == event["source"]["page"]
    assert real.ask(got["page_image"])[0] == 200
    assert real.ask(here + "?on=2020-01-01")[1]["status"] is None and real.ask("/api/v1/orders/S.O.%206091(E)")[0] == 404


def test_every_step_that_has_a_file_shows_its_fingerprint(real, registry, events):
    known = {(s["key"], e["effective"], e["source"]["url"]): e["source"]["sha256"] for e in events for s in e["subjects"]}
    steps = [(e["id"], s) for e in registry["entries"] for s in real.state.order(e["id"])["chain"]]
    for order, step in steps:
        assert step["sha256"] == (known.get((order, step["date"], step["source_url"])) or known.get((order.split("#")[0], step["date"], step["source_url"]))), order
    assert sum(bool(s["sha256"]) for _, s in steps) > len(steps) / 2


def test_changes(real, registry):
    got = real.ask("/api/v1/changes?since=2026-01-01&per_page=500")[1]
    assert got["total"] == len(got["changes"]) > 0 and all(c["date"] >= "2026-01-01" for c in got["changes"])
    assert sum(len(c["orders"]) for c in feeds.changes(registry)) == sum(len(e["chain"]) for e in registry["entries"])
    assert real.ask("/api/v1/changes?since=2199-01-01")[1]["changes"] == []


# ---------------------------------------------------------------- open data
def test_the_registry_is_given_byte_for_byte(real):
    files = real.state.base / "registry"
    assert real.raw("/api/v1/registry.json")[2] == (files / "registry.json").read_bytes() and real.raw("/api/v1/events.jsonl")[2] == (files / "events.jsonl").read_bytes()
    _, head, got = real.raw("/api/v1/registry.json", headers={"Accept-Encoding": "gzip"})
    assert head["Content-Encoding"] == "gzip" and len(got) < 200_000 and gzip.decompress(got) == (files / "registry.json").read_bytes()


def test_the_table_holds_every_entry_and_no_formula(real, registry):
    status, head, got = real.raw("/api/v1/registry.csv")
    table = lambda data: list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))            # noqa: E731
    assert status == 200 and [r["id"] for r in table(got)] == [e["id"] for e in registry["entries"]] and "attachment" in head["Content-Disposition"]
    evil = registry["entries"][0] | {"text": "=HYPERLINK(1)", "form": "@x", "condition_text": "\tx", "species": "-1", "no": "+1"}
    row = table(bulk.registry_csv({"entries": [evil]}))[0]
    assert (row["drug_as_printed"], row["form"], row["condition"], row["species"], row["number"]) == ("'=HYPERLINK(1)", "'@x", "'\tx", "'-1", "'+1")


def test_feeds(real, registry):
    status, head, got = real.raw("/feeds/orders.xml")
    ns, feed = {"a": feeds.ATOM}, ET.fromstring(got)
    entries = feed.findall("a:entry", ns)
    ids = [e.find("a:id", ns).text for e in entries]
    assert status == 200 and head["Content-Type"] == "application/atom+xml" and len(entries) == feeds.IN_FEED and len(set(ids)) == len(ids)
    assert all(feed.find(path, ns).text for path in ("a:id", "a:title", "a:updated", "a:author/a:name"))
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT00:00:00\+05:30", e.find("a:updated", ns).text) for e in entries)
    assert feed.find("a:link[@rel='self']", ns).get("href") == f"http://127.0.0.1:{real.port}/feeds/orders.xml"
    got = real.ask("/feeds/orders.json")[1]
    assert got["version"] == "https://jsonfeed.org/version/1.1" and [i["id"] for i in got["items"]] == ids and all(i["content_text"] and i["url"] for i in got["items"])
    for change, item in zip(feeds.changes(registry), got["items"]):                      # an order for animals or children only never looks like an order for all
        if len(change["orders"]) == 1 and change["orders"][0]["limits"]:
            assert change["orders"][0]["limits"] in item["title"]


def test_a_feed_survives_letters_that_xml_cannot_hold(registry):
    entry = registry["entries"][0] | {"text": "bad \x00\x0b <b>&amp; ]]> \ufffe"}
    assert "<b>&amp; ]]>" in "".join(ET.fromstring(feeds.atom({**registry, "entries": [entry]})).itertext())
    assert "url" not in json.loads(feeds.json_feed(registry))["items"][0]                 # a file on a plain host does not know its address


# ---------------------------------------------------------------- the description
def test_the_description_is_complete_and_its_examples_are_answers_of_today(real):
    spec = real.ask("/api/v1/openapi.json")[1]
    assert spec["openapi"].startswith("3.1") and "HTTPValidationError" not in json.dumps(spec)
    for path, works in spec["paths"].items():
        for work in works.values():
            assert work["summary"] and work["tags"] and "422" not in work["responses"], path
            assert all(p.get("description") for p in work.get("parameters", [])), path
            answer = work["responses"].get("200", {}).get("content", {}).get("application/json")
            assert not answer or path.endswith("registry.json") or answer["schema"], path
    check = spec["paths"]["/api/v1/check"]["get"]
    asked = {p["name"]: p["example"] for p in check["parameters"] if "example" in p}
    example = check["responses"]["200"]["content"]["application/json"]["example"]
    today = real.ask("/api/v1/check?" + urlencode(asked))[1]
    assert example["message"] == today["message"] and example["matches"][0] == today["matches"][0]
    for path in ("/api/v1/bulk", "/api/v1/check"):
        assert real.ask(path, spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]["example"])[0] == 200


def test_every_word_of_the_description_has_hindi(real):
    known = set(json.loads(node(f"import {{hindi}} from {json.dumps((ROOT / 'server' / 'docs' / 'words.js').as_uri())}; console.log(JSON.stringify(Object.keys(hindi)))")))
    said = set()

    def collect(x):
        for k, v in x.items() if isinstance(x, dict) else enumerate(x):
            if k in ("description", "summary") and isinstance(v, str):
                said.add(v)
            elif isinstance(v, (dict, list)) and k not in ("example", "examples"):
                collect(v)

    collect(real.ask("/api/v1/openapi.json")[1])
    said -= {"Successful Response"}
    assert not said - known, sorted(said - known)
    assert not known - said, sorted(known - said)                                         # and no line is left over


def test_the_words_we_do_not_use():
    files = [f for f in (ROOT / "server").rglob("*") if f.suffix in (".py", ".js", ".html")] + [ROOT / "rokpatra_mcp.py", *(ROOT / "rokpatra" / f for f in ("bulk.py", "feeds.py", "ledger.py"))]
    for file in files:
        text = re.sub(r"safe=|safe-area|allowed_again", "", file.read_text(encoding="utf-8"))
        assert not re.search(r"\b(safe|allowed|approved|seamless|AI-powered)\b", text, re.I), file.name


# ---------------------------------------------------------------- files
TRICKS = ["/../serve.py", "/desk/../serve.py", "/%2e%2e/serve.py", "/desk/%2e%2e%2fserve.py", "/desk/%2e%2e%2f%2e%2e%2fserve.py", "/desk/..%5c..%5cserve.py", "/desk/%252e%252e/serve.py", "/pages/../gold.jsonl",
          "/pages/", "/data/gold.jsonl", "/serve.py", "/build.mjs", "/app/build.mjs", "/app/README.md", "//C:/Windows/win.ini", "/C:/Windows/win.ini", "/desk//C:/Windows/win.ini", "/index.html%00.js",
          "/desk/index.html%00", "/desk/index.html::$DATA", "/desk/index.html.", "/desk/index.html%20", "/desk/INDEX.HTML", "/DESK/index.html", "/App/app.js", "/desk/NUL", "/desk/nul.js", "/desk/con.html",
          "/desk/COM1.js", "/desk/INDEX~1.HTM", "/.gitignore", "/server/app.py", "/registry/events.jsonl", "/cache/text_layer.jsonl", "/.env", "/api/nothing", "/api/docs/../../app.py", "/%c0%ae%c0%ae/serve.py",
          "/desk/%ff.js", "/" + "a/" * 2000, "/desk/" + "x" * 5000]


@pytest.mark.parametrize("path", TRICKS, ids=lambda p: p[:40])
def test_nothing_else_can_be_read(real, path):
    status, got = real.ask(path)
    assert status == 404 and set(got) == {"error"}


@pytest.mark.parametrize("path, start_of", [("/app/", b"<!doctype html>"), ("/app/index.html", b"<!doctype html>"), ("/desk/", b"<!doctype html>"), ("/desk/desk.js", b"// The review desk"),
                                            ("/ui/kit.css", b"/* The shared kit"), ("/api/docs/", b"<!doctype html>"), ("/pages/FAKE-SCAN-2_p1.png", b"\x89PNG")])
def test_pages_are_served_and_kept_by_the_browser(real, path, start_of):
    status, head, got = real.raw(path)
    assert status == 200 and got.startswith(start_of) and head["ETag"] and head["Cache-Control"] == "no-cache"
    again, head2, nothing = real.raw(path, headers={"If-None-Match": f'"old", {head["ETag"]}'})
    assert (again, nothing, head2["ETag"]) == (304, b"", head["ETag"]) and real.raw(path, headers={"If-None-Match": '"old"'})[0] == 200
    assert real.raw(path, method="HEAD")[::2] == (200, b"") and real.raw(path, headers={"Range": "bytes=0-3"})[::2] == (206, start_of[:4])


def test_a_folder_leads_to_its_page_and_never_to_another_site(real):
    status, head, _ = real.raw("/app")
    assert (status, head["Location"]) == (307, "/app/")
    assert [real.raw(path)[0] for path in ("//evil.example/app", "//app", "/\\evil.example")] == [404] * 3


def test_a_new_file_is_found_and_a_removed_one_is_gone(real):
    page = real.state.base / "data" / "pages" / "new.png"
    assert real.ask("/pages/new.png")[0] == 404
    page.write_bytes(b"\x89PNG")
    time.sleep(1.1)
    assert real.ask("/pages/new.png")[0] == 200
    for _ in range(50):
        try:                                                                              # Windows keeps a file until the server has let go of it
            page.unlink()
            break
        except PermissionError:
            time.sleep(0.02)
    assert real.ask("/pages/new.png")[0] == 404


def test_registry_answers_are_kept_until_the_registry_changes(site):
    path = "/api/v1/check?text=testamol"
    tag = site.raw(path)[1]["ETag"]
    assert site.raw(path, headers={"If-None-Match": tag})[0] == 304
    file = site.state.base / "registry" / "registry.json"
    good = file.read_text(encoding="utf-8")
    file.write_text(good[:200], encoding="utf-8")                                          # somebody is writing it: the last good copy stays
    assert site.ask(path)[1]["status"] == "prohibited"
    file.write_text(good.replace('"covers_until": "2020-01-31"', '"covers_until": "2021-01-31"'), encoding="utf-8")
    status, head, got = site.raw(path, headers={"If-None-Match": tag})
    assert status == 200 and head["ETag"] != tag and json.loads(got)["covers_until"] == "2021-01-31"


def test_headers_on_every_answer(real):
    for path in ("/app/", "/app/app.js", "/api/v1/health", "/nothing", "/api/v1/check", "/feeds/orders.xml", "/app", "/api/v1/queue"):
        head = real.raw(path)[1]
        assert head["X-Content-Type-Options"] == "nosniff" and head["Referrer-Policy"] == "no-referrer" and "frame-ancestors 'none'" in head["Content-Security-Policy"]
        assert "microphone=(self)" in head["Permissions-Policy"] and head["Cache-Control"] and not head["Server"]
    assert real.raw("/app/app.js")[1]["Content-Type"].startswith("text/javascript")
    assert real.raw("/api/v1/check?text=x")[1]["Access-Control-Allow-Origin"] == "*" and not real.raw("/api/v1/queue")[1]["Access-Control-Allow-Origin"]
    assert re.search(r'Content-Security-Policy" content="([^"]+)"', (ROOT / "app" / "index.html").read_text(encoding="utf-8"))[1] == door.PAGE_POLICY


# ---------------------------------------------------------------- who may ask, how much, how often
def test_requests_from_another_site_are_refused(site):
    body, own = {"choice": "a", **ME}, f"127.0.0.1:{site.port}"
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"}, {"Host": "evil.example"}, {"Host": "evil.example", "Origin": "http://evil.example"},
                    {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
        for path, sent in ((WAITS, body), ("/api/v1/read", {"pages": ["eA=="], "kind": "notice"})):
            assert site.ask(path, sent, headers)[0] == 403
        assert site.ask("/api/v1/listen?lang=hi", sound(), {"Content-Type": "audio/wav", **headers})[0] == 403
    for path in ("/api/v1/queue", "/app/", "/api/v1/check?text=x"):
        assert site.ask(path, headers={"Host": "evil.example"})[0] == 403
    for host in ("evil.example@127.0.0.1", "127.0.0.1/evil.example", "local%68ost"):          # own_host() in serve.py, the same for both servers
        assert site.ask("/api/v1/queue", headers={"Host": host})[0] == 403, host
    assert site.ask(WAITS, body, {"Content-Type": "text/plain"})[0] == 415
    assert not (site.state.base / "data" / "reviews.jsonl").exists()
    assert site.ask(WAITS, body, {"Origin": "http://" + own, "Sec-Fetch-Site": "same-origin"})[0] == 200


def test_a_public_name_has_to_be_given(tmp_path):
    site = Site(State(make_base(tmp_path / "base"), made_up=True), names=["0.0.0.0", "patra.example"])
    try:
        assert [site.ask("/api/v1/health", headers={"Host": h})[0] for h in ("patra.example", "patra.example.evil", "localhost")] == [200, 403, 200]
    finally:
        site.stop()


def test_a_server_for_strangers_takes_no_answers_and_shows_no_names(site):
    assert site.ask(WAITS, {"choice": "a", **ME})[0] == 200
    site.state.take_answers = False
    before = (site.state.base / "data" / "reviews.jsonl").read_bytes()
    status, got = site.ask(WAITS, {"choice": "b", **ME})
    assert status == 403 and "does not take answers" in got["error"] and ME["reviewer"] not in json.dumps(site.ask("/api/v1/queue")[1])
    assert (site.state.base / "data" / "reviews.jsonl").read_bytes() == before


def test_too_many_requests(tmp_path):
    site = Site(State(make_base(tmp_path / "base"), made_up=True), per_minute=8, heavy_per_minute=2)
    try:
        heavy = [site.raw("/api/v1/bulk", {"lines": ["testamol"]})[0] for _ in range(3)]
        light = [site.raw("/api/v1/health") for _ in range(7)]
        assert heavy == [200, 200, 429] and [s for s, *_ in light] == [200] * 5 + [429] * 2
        assert 1 <= int(light[-1][1]["Retry-After"]) <= 61 and "Try again in" in json.loads(light[-1][2])["error"]
        assert site.raw("/app/")[0] == 200                                                 # the pages themselves are not counted
    finally:
        site.stop()


def test_one_ipv6_user_is_one_address():
    rate = door.Rate(1)
    assert [bool(rate.take(a)) for a in ("2001:db8::1", "2001:db8::2", "2001:db8:0:1::1", "10.0.0.1", "10.0.0.2")] == [False, True, False, False, False]


def test_size_is_counted_not_believed(site):
    assert site.ask("/api/v1/message", b"x" * 40_000)[0] == 413 and site.ask("/api/v1/read", b"x" * (serve.MAX_READ_BODY + 1)) == (413, {"error": "This is too large."})
    con = http.client.HTTPConnection("127.0.0.1", site.port, timeout=20)
    con.request("POST", "/api/v1/check", (b"x" * 1000 for _ in range(60)), {"Content-Type": "application/json", "Transfer-Encoding": "chunked"}, encode_chunked=True)
    assert con.getresponse().status == 413
    con.close()
    for body in (b"", b"[1, 2]", b"{", b"[" * 20_000, b'{"text": "\xff"}', b"null"):
        assert site.ask("/api/v1/check", body)[0] == 400, body[:20]


def test_a_slow_sender_does_not_wait_for_ever(tmp_path):
    site = Site(State(make_base(tmp_path / "base"), made_up=True), patience=0.3)
    try:
        con = http.client.HTTPConnection("127.0.0.1", site.port, timeout=10)
        con.putrequest("POST", "/api/v1/check")
        con.putheader("Content-Type", "application/json")
        con.putheader("Content-Length", "100")
        con.endheaders(b'{"te')
        assert con.getresponse().status == 408
        con.close()
    finally:
        site.stop()


@pytest.mark.parametrize("query", ["", "text=", "text=x&age=old", "text=x&age=nan", "text=x&age=-1", "text=x&on=today", "text=x&on=2026-02-30", "text=x&on=20260101", "text=x&form=tablets", "text=x&strenght=5",
                                   "text=" + "x" * 501, "text=x&species=cow", "text=x&on=2999-01-01", "text=x&text=y"], ids=lambda q: q[:24])
def test_a_question_we_cannot_use_is_refused_in_words(real, query):
    status, got = real.ask("/api/v1/check?" + query)
    assert status == 400 and set(got) == {"error"} and got["error"].endswith(".") and len(got["error"]) < 300


def test_an_error_inside_shows_nothing_of_the_inside(site, monkeypatch):
    monkeypatch.setattr(site.state, "check", lambda *_: 1 / 0)
    status, got = site.ask("/api/v1/check?text=x")
    assert status == 500 and "division" not in got["error"]


# ---------------------------------------------------------------- reading, speech and the desk, at the new and the old addresses
@pytest.mark.parametrize("address", ["/api/v1/read", "/api/read", "/app/api/read"])
def test_a_known_page_gives_the_saved_answer_and_a_new_page_none(site, address):
    status, got = read(site, picture(site, "FAKE-SCAN-3_p1.png"), address=address)
    assert status == 200 and got["state"] == "done" and got["source"] == "fixture" and got["fields"]["drugs"]["status"] == "review"
    assert set(got["fields"]["drugs"]) == {"status", "value", "a", "b", "reasons", "min_logprob"}
    got = read(site, picture(site, "FAKE-SCAN-3_p1.png"), kind="pack", address=address)[1]
    assert got["state"] == "unknown_page" and "fields" not in got


def test_bad_pictures_are_refused(site):
    good = base64.b64encode(picture(site, "FAKE-SCAN-3_p1.png")).decode()
    send = lambda *pages, kind="notice": site.ask("/api/v1/read", {"pages": list(pages), "kind": kind})[0]     # noqa: E731
    assert send() == send(*[good] * 7) == send(good, kind="other") == send("not base64!") == send(7) == 400
    assert send(good[:80]) == send(base64.b64encode(b"<html>").decode()) == 415 and send(*[base64.b64encode(b"x" * 6_500_000).decode()] * 2) == 413


def test_one_page_at_a_time_and_a_short_queue(site):
    site.state.jobs.reader = slow = SlowReader()
    body = {"pages": [base64.b64encode(picture(site, "FAKE-SCAN-3_p1.png")).decode()], "kind": "notice"}
    answers = [site.ask("/api/v1/read", body) for _ in range(8)]
    assert {s for s, _ in answers} == {202, 429}
    slow.go.set()
    jobs = [a["job"] for s, a in answers if s == 202]
    while any(site.ask("/api/v1/read/" + j)[1]["state"] in ("queued", "running") for j in jobs):
        time.sleep(0.02)
    assert slow.most == 1 and "secret" not in json.dumps([site.ask("/api/v1/read/" + j)[1] for j in jobs]) and site.ask("/api/v1/read/nothing")[0] == 404


def test_speech(site):
    wav = {"Content-Type": "audio/wav"}
    assert site.ask("/api/v1/listen?lang=hi", sound(), wav)[0] == 503
    site.state.listener = FakeListener()
    assert [site.ask("/api/v1/listen?lang=hi", bad, wav)[0] for bad in (sound(rate=8000), b"RIFF nothing", sound(seconds=60))] == [415, 415, 413]
    assert site.ask("/api/v1/listen?lang=xx", sound(), wav)[0] == 400
    for address in ("/api/v1/listen", "/api/listen"):
        status, got = site.ask(address + "?lang=hi", sound(), wav)
        assert status == 200 and got["text"] == "testamol" and [n["name"] for n in got["names"]] == ["testamol"]


@pytest.mark.parametrize("old, new", [("/api/queue", "/api/v1/queue"), ("/api/health", "/api/v1/health"), ("/app/api/check?text=testamol", "/api/v1/check?text=testamol")])
def test_the_old_addresses_answer_the_same(site, old, new):
    status, got = site.ask(old)
    assert status == 200 and got == site.ask(new)[1]


def test_the_queue_is_the_one_of_the_first_server_and_answers_are_only_added(site):
    first = serve.Site(port=0, base=site.state.base, made_up=True)
    try:
        assert site.ask("/api/queue")[1] == json.loads(json.dumps(first.queue()))
    finally:
        first.server_close()
    file = site.state.base / "data" / "reviews.jsonl"
    assert site.ask(WAITS, {"choice": "a", **ME})[0] == 200
    line = file.read_bytes()
    status, got = site.ask(WAITS.replace("/v1", ""), {"choice": "b", "value": "made up by the sender", **ME})
    assert status == 200 and got["history"][-1]["value"] == [{"notification_no": "G.S.R. 8000(E)", "date": "1983-07-23"}]
    assert file.read_bytes().startswith(line) and len(file.read_bytes().splitlines()) == 2
    item = next(i for i in site.ask("/api/v1/queue")[1]["items"] if (i["doc_id"], i["field"]) == ("FAKE-SCAN-2", "acts_on"))
    assert len(item["history"]) == 2 and reviews.is_answered(item)
    for bad in ({"choice": "maybe", **ME}, {"choice": "a", "reviewer": "", "role": "Doctor"}, {"choice": "a"}, {"choice": "other", "value": " ", **ME}):
        assert site.ask(WAITS, bad)[0] == 400
    assert site.ask("/api/v1/queue/FAKE-SCAN-2/order_date", {"choice": "a", **ME})[0] == 404 and len(file.read_bytes().splitlines()) == 2


def test_a_broken_line_of_a_person_is_named(site):
    (site.state.base / "data" / "reviews.jsonl").write_text('{"doc_id": "FAKE', encoding="utf-8")
    status, got = site.ask("/api/v1/queue")
    assert status == 500 and "Line 1 of data/reviews.jsonl is broken" in got["error"]


def test_without_a_registry_the_server_says_so(site):
    (site.state.base / "registry" / "registry.json").unlink()
    assert site.ask("/api/v1/check?text=testamol")[0] == 503 and site.ask("/api/v1/health")[1]["covers_until"] is None
    assert site.ask("/api/v1/registry.json")[0] == 404 and site.ask("/api/v1/openapi.json")[0] == 200


# ---------------------------------------------------------------- questions in words
def test_a_question_in_words_is_answered_with_orders_and_their_pages(site):
    assert site.ask("/api/v1/ask?q=testamol")[0] == 503                                    # this made-up base holds no passages
    status, got = site.ask("/api/v1/message", {"text": "testamol 5 mg tablet"})
    assert status == 200 and "S.O. 1(E)" in got["text"] and got["parts"] in (1, 2) and (got["result"], got["lang"]) == ("MATCH", "en")
    assert site.ask("/api/v1/message", {"text": "help", "lang": "hi"})[1]["result"] == "HELP" and site.ask("/api/v1/message", {"text": "x" * 1001})[0] == 400
    site.state.base = ROOT
    status, got = site.ask("/api/v1/ask?" + urlencode({"q": "what changed in 2026"}))
    assert status == 200 and got["kind"] == "changes" and got["total"] >= len(got["rows"]) > 5
    assert all(row["when"] >= "2026-01-01" and row["source"]["url"] and row["status"] for row in got["rows"])
    assert site.ask("/api/v1/ask?" + urlencode({"q": "what is the capital of France"}))[1]["kind"] == "none"
    assert site.ask("/api/v1/ask?" + urlencode({"q": "nimesulide", "lang": "hi"}))[1]["text"] != site.ask("/api/v1/ask?q=nimesulide")[1]["text"]


# ---------------------------------------------------------------- the releases, and a copy without a server
def test_a_damaged_release_file_is_shown_not_a_crash(site):
    path = site.state.base / "registry" / "releases.jsonl"
    (site.state.base / "registry" / "events.jsonl").write_text("{}\n", encoding="utf-8")
    path.write_text('{"date": 5}\n[1]\n{', encoding="utf-8")
    status, got = site.ask("/api/v1/verify")
    assert status == 200 and got["ok"] is False and got["last"] is None and site.ask("/api/v1/releases")[1] == {"releases": []}
    path.unlink()
    build_web.ledger.add(site.state.base, "2020-02-01")
    assert site.ask("/api/v1/verify")[1]["ok"] is True and site.ask("/api/v1/releases")[1]["releases"][0]["entries"] == 1


def test_true_is_not_an_age_and_a_day_to_come_has_no_status(real):
    assert real.ask("/api/v1/check", {"text": "nimesulide 200 mg", "age": True}) == (400, {"error": "age: this has to be a number."})
    status, got = real.ask("/api/v1/bulk", {"lines": [{"text": "nimesulide 200 mg", "on": "2999-01-01"}, "nimesulide 200 mg"]})
    assert status == 200 and [x["answer"] for x in got["lines"]] == ["bad_date", "depends"] and "not come yet" in got["lines"][0]["message"]


def test_a_bill_from_before_the_present_order_is_told_the_order_of_that_day(site):
    """Until 2018 these three stood under S.O. 807(E) of 2016. The words and the row name that order, not the later one."""
    site.state.base = ROOT                                                                  # the made-up base holds no passages
    got = site.ask("/api/v1/ask?on=2016-05-01&q=" + quote(THREE))[1]
    assert "S.O. 807(E) of 10 Mar 2016" in got["text"] and "2018" not in got["text"]
    assert (got["rows"][0]["no"], got["rows"][0]["date"], got["rows"][0]["source"]["what"]) == ("S.O. 807(E)", "2016-03-10", "Prohibited by S.O. 807(E)")


@pytest.mark.parametrize("path", ["/api/v1/health", "/api/v1/registry.json", "/api/v1/check?text=nimesulide", "/feeds/orders.xml"])
def test_head_gives_the_headers_of_get(real, path):
    status, head, body = real.raw(path, method="HEAD")
    assert (status, body) == (200, b"") and head["Content-Type"] == real.raw(path)[1]["Content-Type"]


@pytest.fixture(scope="module")
def copy(tmp_path_factory):
    folder = tmp_path_factory.mktemp("web") / "copy"
    return folder, build_web.build(ROOT, folder, "https://example.org/x/")


def test_the_copy_holds_the_same_files_at_the_same_addresses(copy, real):
    folder, listed = copy
    names = {f["path"] for f in listed}
    assert {"index.html", "app/index.html", "desk/index.html", "ui/kit.css", "api/docs/index.html", "api/v1/registry.json", "api/v1/registry.csv", "api/v1/events.jsonl", "feeds/orders.xml", "feeds/orders.json"} <= names
    assert not [n for n in names if n.endswith((".py", ".md", ".mjs")) or "gold" in n or ".env" in n]
    for name in ("app/index.html", "ui/kit.css", "api/docs/docs.js"):
        assert real.raw("/" + name)[2] == (folder / name).read_bytes()
    assert json.loads((folder / "api/v1/openapi.json").read_text(encoding="utf-8"))["x-no-server"] and "x-no-server" not in real.ask("/api/v1/openapi.json")[1]
    text = lambda name: (folder / name).read_text(encoding="utf-8")                                  # noqa: E731
    assert "https://example.org/x/feeds/orders.xml" in text("feeds/orders.xml")
    assert not [n for n in names if n.endswith((".html", ".txt", ".xml")) and build_web.PLACE in text(n)] and "https://example.org/x/work/ask/" in text("sitemap.xml")
    assert set(re.findall(r'(?:href|src)="(/[^"]*)"', text("404.html"))) >= {"/x/", "/x/site.css", "/x/app/"} and '="/app' not in text("404.html")


def test_the_copy_says_itself_that_no_server_is_there(copy, real):
    """The app and the desk ask these two addresses. A missing file gave the right answer and a red line in the console of every visitor."""
    folder, _ = copy
    health, live = json.loads((folder / "api/v1/health").read_text(encoding="utf-8")), real.ask("/api/v1/health")[1]
    assert health["server"] is False and "ok" not in health and (health["reader"], health["asr"]) == ("none", "none")      # app/server.js takes only ok: true for a server
    assert (health["entries"], health["covers_until"]) == (live["entries"], live["covers_until"])
    assert json.loads((folder / "api/queue").read_text(encoding="utf-8")) == health


def test_the_copy_replaces_only_a_copy(copy, tmp_path):
    folder, listed = copy
    (tmp_path / "mine.txt").write_text("keep", encoding="utf-8")
    for target in (tmp_path, ROOT / "out", ROOT):
        with pytest.raises(SystemExit):
            build_web.build(ROOT, target)
    assert (tmp_path / "mine.txt").exists() and not (ROOT / "out").exists()
    (folder / "note.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit, match="note.txt"):
        build_web.build(ROOT, folder)
    (folder / "note.txt").unlink()
    assert (folder / "index.html").exists() and [f["path"] for f in build_web.build(ROOT, folder)] == [f["path"] for f in listed]


def test_the_exact_versions_are_those_we_test_with():
    from importlib.metadata import version
    for line in (ROOT / "requirements-server.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, _, wanted = line.split(";")[0].strip().partition("==")
            assert version(name) == wanted, name


def test_is_day():
    assert bulk.is_day(date.today().isoformat()) and not any(map(bulk.is_day, ("2026-1-1", "20260101", "2026-W01-1", "2026-02-30", "", "२०२६-०१-०१", "2026-01-01\n")))
