"""The door for assistants, spoken to the way an assistant does it: a real process, one JSON message on each line."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rokpatra_mcp as mcp  # noqa: E402
from rokpatra import lookup  # noqa: E402

HELLO = {"method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}
READY = {"method": "notifications/initialized"}
META = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}, "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"}}}
ORDER = "S.O. 4595(E)|2026-08-18"


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    path = tmp_path_factory.mktemp("mcp") / "registry.json"                                # a copy, so that a rebuild cannot disturb the tests
    path.write_bytes((ROOT / "registry" / "registry.json").read_bytes())
    return path


def talk(registry, *lines):
    """Send all lines, close, and return what came back. A line is a message without its number, or raw bytes."""
    sent, n = b"", 0
    for line in lines:
        if isinstance(line, dict):
            n += not line["method"].startswith("notifications/")
            line = json.dumps({"jsonrpc": "2.0", **({} if line["method"].startswith("notifications/") else {"id": n}), **line}, ensure_ascii=False).encode()
        sent += line + b"\n"
    done = subprocess.run([sys.executable, str(ROOT / "rokpatra_mcp.py"), "--registry", str(registry)], input=sent, capture_output=True, timeout=60)
    assert done.returncode == 0 and done.stderr == b"" and b"\r" not in done.stdout
    return [json.loads(line) for line in done.stdout.decode("utf-8").splitlines()]


def tool(name, **arguments):
    return {"method": "tools/call", "params": {"name": name, "arguments": arguments}}


def call(registry, name, **arguments):
    """(is it an error, the words) of one tool, asked in this process."""
    got = mcp.Server(mcp.Registry(registry)).call({"name": name, "arguments": arguments})
    return got["isError"], got["content"][0]["text"]


def test_a_whole_conversation_with_a_handshake(registry):
    hello, tools, nimesulide, bad, unknown, method, ping = talk(
        registry, HELLO, READY, {"method": "tools/list"}, tool("check_medicine", text="nimesulide", strength="200 mg", form="tablet", age=40), tool("check_medicine", text=""),
        tool("delete_order", id="x"), {"method": "resources/list"}, {"method": "ping"})
    assert [a["id"] for a in (hello, tools, nimesulide, bad, unknown, method, ping)] == [1, 2, 3, 4, 5, 6, 7]
    assert hello["result"]["protocolVersion"] == "2025-11-25" and hello["result"]["capabilities"] == {"tools": {}} and hello["result"]["serverInfo"]["name"] == "rokpatra"
    assert [t["name"] for t in tools["result"]["tools"]] == ["check_medicine", "get_order", "orders_changed_since", "search_orders"]
    text = nimesulide["result"]["content"][0]["text"]
    assert nimesulide["result"]["isError"] is False and "Result: MATCH" in text and "S.O. 6091(E)" in text and "2025-12-29" in text and "page " in text and "https://" in text
    assert bad["result"]["isError"] is True and "text is empty" in bad["result"]["content"][0]["text"]
    assert unknown["error"]["code"] == -32602 and "Unknown tool: delete_order" == unknown["error"]["message"] and method["error"]["code"] == -32601 and ping["result"] == {}


def test_a_conversation_without_a_handshake(registry):
    found, tools, order, old, bare = talk(
        registry, {"method": "server/discover", "params": META}, {"method": "tools/list", "params": META}, {"method": "tools/call", "params": {**META, "name": "get_order", "arguments": {"order": ORDER}}},
        {"method": "tools/list", "params": {"_meta": {**META["_meta"], "io.modelcontextprotocol/protocolVersion": "2031-01-01"}}}, {"method": "tools/list"})
    assert found["result"]["supportedVersions"][0] == "2026-07-28" and found["result"]["capabilities"] == {"tools": {}} and found["result"]["instructions"]
    assert all(a["result"]["resultType"] == "complete" and a["result"]["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "rokpatra" for a in (found, tools, order))
    assert tools["result"]["ttlMs"] > 0 and tools["result"]["cacheScope"] == "public" and "ttlMs" not in order["result"]
    assert "S.O. 4595(E)" in order["result"]["content"][0]["text"] and "What happened:" in order["result"]["content"][0]["text"]
    assert old["error"]["code"] == -32022 and old["error"]["data"] == {"supported": [mcp.NOW, *mcp.BEFORE], "requested": "2031-01-01"}
    assert bare["error"]["code"] == -32602 and "initialize" in bare["error"]["message"]


def test_bad_lines_do_not_stop_the_conversation(registry):
    got = talk(registry, b"hello", b"", b"[]", b"5", b"\xff\xfe", b'{"jsonrpc": "2.0", "id": null, "method": "ping"}', b'{"id": 1, "method": "ping"}', b"[" * 200_000, b'{"x": "' + b"y" * 1_100_000 + b'"}',
               b'{"jsonrpc": "2.0", "method": "nobody/asked"}', {**HELLO, "params": []}, {**HELLO, "params": {"protocolVersion": "1999-01-01"}}, tool("check_medicine", text="निमेसुलाइड 200 mg"))
    assert [a.get("error", {}).get("code") for a in got] == [-32700, -32600, -32600, -32700, -32600, -32600, -32700, -32600, -32602, None, None]
    assert got[-2]["result"]["protocolVersion"] == "2025-11-25" and "nimesulide" in got[-1]["result"]["content"][0]["text"].lower()


def test_every_answer_says_how_far_the_data_goes_and_that_not_found_clears_nothing(registry):
    until = json.loads(registry.read_text(encoding="utf-8"))["covers_until"]
    for name, arguments in (("check_medicine", {"text": "paracetamol 500 mg"}), ("check_medicine", {"text": "nosuchmedicine"}), ("get_order", {"order": ORDER}), ("get_order", {"order": "S.O. 99999(E)"}),
                            ("orders_changed_since", {"since": "2026-01-01"}), ("orders_changed_since", {"since": "2199-01-01"}), ("search_orders", {"q": "nimesulide"}), ("search_orders", {"q": "nosuchmedicine"})):
        wrong, text = call(registry, name, **arguments)
        assert not wrong and f"Data up to {until}" in text and mcp.NOT_CLEARED in text, (name, arguments)
    assert "Result: NOT_FOUND" in call(registry, "check_medicine", text="paracetamol 500 mg")[1]


def test_every_order_is_named_with_number_date_page_and_link(registry):
    for name, arguments in (("check_medicine", {"text": "nimesulide 200 mg tablet"}), ("orders_changed_since", {"since": "2025-01-01"}), ("search_orders", {"year": 2018, "action": "prohibit"}), ("get_order", {"order": "S.O. 4595(E)"})):
        text = call(registry, name, **arguments)[1]
        orders = [part for part in re.split(r"\n(?=- )", text)[1:] or [text]]
        assert orders and all(re.search(r"\d{4}-\d\d-\d\d", o) and re.search(r"page \d|no page number", o) and re.search(r"https?://", o) and re.search(r"\|\d{4}-", o) for o in orders), name


def test_each_entry_of_the_registry_can_be_told(registry):
    whole = json.loads(registry.read_text(encoding="utf-8"))
    for e in whole["entries"]:
        assert e["id"] in mcp.get_order(whole, e["id"]) and mcp.cite(e, "1990-01-01")


def test_a_number_that_was_used_twice_is_not_one_order(registry):
    text = call(registry, "get_order", order="S.O. 4595(E)")[1]
    assert "different days" in text and "2018-09-07" in text and "2026-08-18" in text
    assert "2018-09-07" not in call(registry, "get_order", order=ORDER)[1].split("Data up to")[0]
    assert "is not among the orders" in call(registry, "get_order", order="nimesulide")[1]


def test_a_number_that_lives_on_in_a_later_order(registry):
    text = call(registry, "get_order", order="S.O. 815(E)")[1]
    assert "S.O. 4711(E)" in text and "2016-12-01" in text and "Quashed by the Delhi High Court" in text
    plain = call(registry, "check_medicine", text="nimesulide 100 mg + paracetamol 325 mg", form="plain tablet", age=40)[1]
    assert "names it only as dispersible tablet" in plain and "not a statement about your product" in plain
    assert "prohibited" in call(registry, "check_medicine", text="chloramphenicol", species="animal", animal="food")[1]


def test_a_past_day_and_open_questions(registry):
    three = "glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg"
    then, now = (call(registry, "check_medicine", text=three, **more)[1] for more in ({"on": "2018-12-31"}, {}))
    assert "Status on 2018-12-31: prohibited" in then and "2026-01-09" not in then.split("Data up to")[0] and "2026" in now
    asked = lookup.check("nimesulide", json.loads(registry.read_text(encoding="utf-8")))["questions"]
    assert asked and all(q in call(registry, "check_medicine", text="nimesulide")[1] for q in asked)
    assert "had not been made yet" in call(registry, "get_order", order=ORDER, on="2020-01-01")[1]


@pytest.mark.parametrize("name, arguments, words", [
    ("check_medicine", {}, "text is missing"), ("check_medicine", {"text": 5}, "has to be of type string"), ("check_medicine", {"text": "x" * 501}, "too long"), ("check_medicine", {"text": "x", "age": True}, "has to be of type number"),
    ("check_medicine", {"text": "x", "age": -1}, "between 0 and 130"), ("check_medicine", {"text": "x", "age": float("nan")}, "between 0 and 130"), ("check_medicine", {"text": "x", "form": "tablets"}, "has to be one of: "),
    ("check_medicine", {"text": "x", "strenght": "5"}, "strenght is not known here"), ("check_medicine", {"text": "x", "on": "2026-02-30"}, "real day"), ("orders_changed_since", {"since": "yesterday"}, "real day"), ("check_medicine", {"text": "x", "on": "2999-01-01"}, "a day that has come"),
    ("search_orders", {}, "at least one of"), ("search_orders", {"on": "2020-01-01"}, "at least one of"), ("search_orders", {"year": 2018.5}, "has to be of type integer"), ("get_order", {"order": "   "}, "is empty")])
def test_arguments_it_cannot_use_are_answered_in_words(registry, name, arguments, words):
    wrong, text = call(registry, name, **arguments)
    assert wrong and words in text and text.endswith(".")


def test_a_registry_that_is_missing_and_one_that_changes(tmp_path):
    path = tmp_path / "registry.json"
    server = mcp.Server(mcp.Registry(path))
    ask = lambda: server.call({"name": "search_orders", "arguments": {"q": "nimesulide"}})      # noqa: E731
    assert ask()["isError"] and "not built yet" in ask()["content"][0]["text"]
    path.write_text('{"covers_until": "2020-01-31", "sources_count": 0, "aliases": {}, "entries": []}', encoding="utf-8")
    assert "Data up to 2020-01-31" in ask()["content"][0]["text"]
    path.write_text("{", encoding="utf-8")                                                      # half written: the last good copy stays
    assert "Data up to 2020-01-31" in ask()["content"][0]["text"]


def test_it_needs_nothing_but_python(registry):
    """-S leaves out every installed package."""
    done = subprocess.run([sys.executable, "-S", str(ROOT / "rokpatra_mcp.py"), "--registry", str(registry)], capture_output=True, timeout=60, input=b"".join(
        json.dumps({"jsonrpc": "2.0", "id": 1, **m}).encode() + b"\n" for m in (HELLO, tool("check_medicine", text="nimesulide 200 mg tablet"))))
    assert done.returncode == 0 and "S.O. 6091(E)" in done.stdout.decode("utf-8"), done.stderr
