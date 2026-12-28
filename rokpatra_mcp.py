"""RokPatra for AI assistants: a Model Context Protocol server over stdio. Python standard library only, no network, nothing is written.

  python rokpatra_mcp.py [--registry registry/registry.json]

In the settings of an assistant:  {"mcpServers": {"rokpatra": {"command": "python", "args": ["<this folder>/rokpatra_mcp.py"]}}}

It speaks the present protocol (2026-07-28: every request names its version, there is no handshake) and the ones before it that start
with `initialize`. See modelcontextprotocol.io/specification/2026-07-28/basic/versioning. One JSON message on each line.
"""
import argparse
import json
import sys
import traceback
from pathlib import Path

from rokpatra.bulk import MAX_TEXT, day_problem, find_orders, is_day, limits_of, source_of
from rokpatra.feeds import changes, named
from rokpatra.lookup import _FORMS, check, entry_status

VERSION = "1.0.0"
NOW, BEFORE = "2026-07-28", ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META = "io.modelcontextprotocol/"
MAX_LINE = 1_000_000
ROWS = 20
ABOUT = ("RokPatra holds the drug bans, restrictions, suspensions and reversals of India, each with its order, date and page. Answer only with what the tools return, and always give the order number, "
         "the date, the page and the link. Pass on questions the tool asks, such as strength, form or age. Do not tell anybody to stop or change a medicine; send them to a doctor or pharmacist.")
NOT_CLEARED = "Not found does not clear a medicine. It means only that the orders we have read do not name it."
STATUS = {"prohibited": "prohibited", "suspended": "suspended", "restricted": "restricted", "allowed_again": "order lifted", "stayed": "order on hold by a court", "unknown": "not settled"}


class Wrong(Exception):
    """The tool was called with something it cannot use. The assistant sees the message and can try again."""


class Fault(Exception):
    """The message does not follow the protocol."""

    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.error = {"code": code, "message": message, **({"data": data} if data else {})}


# ---------------------------------------------------------------- the registry
class Registry:
    def __init__(self, path):
        self.path, self.stamp, self.data = Path(path), None, None

    def load(self):
        try:
            stamp = self.path.stat().st_mtime_ns
            if stamp != self.stamp:
                self.data, self.stamp = json.loads(self.path.read_text(encoding="utf-8")), stamp
        except (OSError, ValueError):
            if not self.data:
                raise Wrong("The list of orders is not built yet, so nothing can be looked up.") from None
        return self.data


def end(registry):
    return f"Data up to {registry['covers_until']}, {registry['sources_count']} orders read. A newer order may exist. {NOT_CLEARED}"


def cite(entry, on=None):
    """An order in the words an assistant can quote: status, number, date, page, link."""
    status, since = entry_status(entry, on)
    s = source_of(entry, on)
    if not s:
        return f"- {named({'text': entry['text'], 'limits': limits_of(entry)})}\n  {entry['no']} of {entry['date']} had not been made yet on {on}. Id: {entry['id']}"
    page = f"page {s['page']}" if s["page"] else "no page number"
    return (f"- {named({'text': entry['text'], 'limits': limits_of(entry)})}\n  Status{f' on {on}' if on else ''}: {STATUS[status]}, since {since}. {s['what']}, {s['date']}, {page}.\n"
            f"  Source: {s['title']}, {s['url']}\n  Order {entry['no']} of {entry['date']}. Id: {entry['id']}" + ("\n  This line was read once and waits for a check." if s["waiting"] else ""))


# ---------------------------------------------------------------- the tools
def check_medicine(registry, text, on=None, **more):
    a = check({"text": text, **more}, registry, on)
    entries = {e["id"]: e for e in registry["entries"]}
    fits = [m for m in a["matches"] if m["applies"] != "no"] or a["matches"]
    out = [f"Result: {a['result']}. {a['message']}"]
    if a["questions"]:
        out.append("Ask the person: " + " ".join(a["questions"]))
    for title, rows in (("Orders", fits), ("Orders for an almost identical product, not this one", a["similar"])):
        if rows:
            out.append(f"{title}:\n" + "\n".join(cite(entries[m["id"]], on) for m in rows[:5]) + (f"\nand {len(rows) - 5} more" if len(rows) > 5 else ""))
    open_ = dict.fromkeys(q for m in fits[:5] for q in m["open_questions"])
    return "\n\n".join([*out, *(["Not settled: " + " ".join(open_)] if open_ else []), end(registry)])


def get_order(registry, order, on=None):
    whole = {e["id"]: e for e in registry["entries"]}
    rows = [] if order in whole or not any(c.isdigit() for c in order) else find_orders(registry, q=order)
    found = [whole[order]] if order in whole else [whole[r["id"]] for r in rows]
    if not found:
        return f"{order} is not among the orders we have read.\n\n{end(registry)}"
    out = []
    if len({(r["via"] or r)["date"] for r in rows}) > 1:
        out.append(f"{order} fits orders of different days. Numbers repeat, so name the date too.")
    elif rows and rows[0]["via"]:
        via = rows[0]["via"]
        out.append(f"{via['no']} of {via['date']} is a step in what happened to the order{'s' * (len(rows) > 1)} below: {via['what']}.")
    for e in found[:ROWS]:
        steps = [f"  {s['date']}  {s['what']}" + (f", page {s['page']}" if s["page"] else "") + f". {s['source_title']}, {s['source_url']}" + (" Waits for a check." if s["status"] == "review" else "") for s in e["chain"]]
        out.append("\n".join([cite(e, on), "  What happened:", *steps, *(["  Condition: " + e["condition_text"]] if e["condition_text"] else []), *(["  Not settled: " + " ".join(e["open_questions"])] if e["open_questions"] else [])]))
    return "\n\n".join([*out, *([f"and {len(found) - ROWS} more entries under this number"] if len(found) > ROWS else []), end(registry)])


def orders_changed_since(registry, since):
    rows = changes(registry, since)
    out = [f"{len(rows)} change{'s' * (len(rows) != 1)} since {since}, newest first." if rows else f"No change since {since} in the orders we have read."]
    for c in rows[:ROWS]:
        orders, page = c["orders"], f"page {c['source']['page']}" if c["source"]["page"] else "no page number"
        out.append(f"- {c['date']}  {c['what']}: " + "; ".join(named(o) for o in orders[:3]) + (f" and {len(orders) - 3} more" if len(orders) > 3 else "")
                   + f"\n  {page}. {c['source']['title']}, {c['source']['url']}\n  First id: {orders[0]['id']}" + ("\n  Read once, waits for a check." if c["waiting"] else ""))
    return "\n".join([*out, *([f"and {len(rows) - ROWS} more. Ask with a later day to see fewer."] if len(rows) > ROWS else []), "", end(registry)])


def search_orders(registry, on=None, **filters):
    if not filters:
        raise Wrong("Give at least one of: q, year, action, status, species.")
    rows, entries = find_orders(registry, on=on, **filters), {e["id"]: e for e in registry["entries"]}
    out = [f"Entries that fit: {len(rows)}." if rows else "No order we have read fits this."] + [cite(entries[r["id"]], on) for r in rows[:ROWS]]
    return "\n".join([*out, *([f"and {len(rows) - ROWS} more. Narrow the search to see them."] if len(rows) > ROWS else []), "", end(registry)])


def words(about, longest=200):
    return {"type": "string", "minLength": 1, "maxLength": longest, "description": about}


def one_of(about, *names):
    return {"type": "string", "enum": list(names), "description": about}


DAY = {"type": "string", "format": "date", "description": "A day such as 2020-01-31. The answer is as of that day. Leave it out for today."}
WHO = one_of("Who takes it.", "human", "animal")
TOOLS = {
    "check_medicine": (check_medicine, "Check a medicine against India's drug orders", "Is there an order in India that prohibits, suspends or restricts this medicine? Give every ingredient with its strength as printed on the pack, not the brand name.", {
        "text": words("Ingredients with strengths, joined with +, for example: glimepiride 2 mg + metformin 850 mg.", MAX_TEXT), "strength": words("Strength, when the text has one ingredient and does not give it.", 60),
        "form": one_of("Form of the medicine.", *(n for n, _ in _FORMS)), "release": one_of("modified for SR, ER, XR or CR tablets.", "immediate", "modified"),
        "coat": one_of("Does the pack say that a part of the product is enteric coated?", "enteric", "none"),
        "age": {"type": "number", "minimum": 0, "maximum": 130, "description": "Age of the patient in years."}, "species": WHO,
        "animal": one_of("For an animal: food for one that gives food, such as milk, eggs or meat (cattle, goats, poultry, fish), other for one that does not (a dog, a cat).", "food", "other"), "on": DAY}, ["text"]),
    "get_order": (get_order, "Read one order and what happened to it", "One gazette order with its whole chain: later orders, court decisions, pages and links.", {
        "order": words("Number and date, such as S.O. 4595(E)|2026-08-18, or a number alone."), "on": DAY}, ["order"]),
    "orders_changed_since": (orders_changed_since, "What changed since a day", "Orders and court decisions of a day or later, newest first.", {
        "since": {**DAY, "description": "The first day to look at, such as 2026-06-01."}}, ["since"]),
    "search_orders": (search_orders, "Search the orders", "Find orders by words, number, year, action or status.", {
        "q": words("Words, ingredients or an order number."), "year": {"type": "integer", "minimum": 1900, "maximum": 2100, "description": "Year of the order."},
        "action": one_of("What the order did.", "prohibit", "suspend", "restrict"), "status": one_of("Status today, or on the day given with on. allowed_again means the order was lifted.", *STATUS),
        "species": one_of("Orders about people or about animals.", "human", "animal"), "on": DAY}, []),
}


def tool_list():
    return [{"name": name, "title": title, "description": f"{about} {NOT_CLEARED}", "inputSchema": {"type": "object", "properties": fields, "required": needed, "additionalProperties": False},
             "annotations": {"readOnlyHint": True, "openWorldHint": False}} for name, (_, title, about, fields, needed) in TOOLS.items()]


def usable(fields, needed, given):
    """The arguments, checked against the schema above. JSON's true is not a number here, although Python thinks so."""
    for name in needed:
        if name not in given:
            raise Wrong(f"{name} is missing.")
    for name, value in given.items():
        rule = fields.get(name)
        if not rule:
            raise Wrong(f"{name} is not known here. Use: {', '.join(fields)}.")
        kind = {"string": str, "integer": int, "number": (int, float)}[rule["type"]]
        if isinstance(value, bool) or not isinstance(value, kind):
            raise Wrong(f"{name} has to be of type {rule['type']}.")
        if isinstance(value, str) and not rule.get("minLength", 0) <= len(value.strip()) <= len(value) <= rule.get("maxLength", 200):
            raise Wrong(f"{name} is empty or too long.")
        if "enum" in rule and value not in rule["enum"]:
            raise Wrong(f"{name} has to be one of: {', '.join(rule['enum'])}.")
        if rule.get("format") == "date" and not is_day(value):
            raise Wrong(f"{name} has to be a real day such as 2026-01-31.")
        if name == "on" and day_problem(value):
            raise Wrong("on has to be a day that has come. Leave it out for today.")
        if "minimum" in rule and not rule["minimum"] <= value <= rule["maximum"]:
            raise Wrong(f"{name} has to be between {rule['minimum']} and {rule['maximum']}.")
    return given


# ---------------------------------------------------------------- the protocol
class Server:
    def __init__(self, registry):
        self.registry, self.greeted = registry, False

    def handle(self, message):
        """One message in, one answer out, or None when none is due."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "error": {"code": -32600, "message": "Send one JSON-RPC 2.0 request on each line."}}
        if "id" not in message:
            return None                                             # a notification, such as notifications/initialized
        number = message["id"]
        if isinstance(number, bool) or not isinstance(number, (str, int)):
            return {"jsonrpc": "2.0", "error": {"code": -32600, "message": "The id has to be a string or a whole number."}}
        try:
            return {"jsonrpc": "2.0", "id": number, "result": self.answer(message["method"], message.get("params", {}))}
        except Fault as why:
            return {"jsonrpc": "2.0", "id": number, "error": why.error}
        except Exception:
            traceback.print_exc()                                   # goes to stderr; stdout is for messages only
            return {"jsonrpc": "2.0", "id": number, "error": {"code": -32603, "message": "Something went wrong here. The details are in the server's error output."}}

    def answer(self, method, params):
        if not isinstance(params, dict):
            raise Fault(-32602, "params has to be an object.")
        me, can = {"name": "rokpatra", "title": "RokPatra", "version": VERSION}, {"tools": {}}
        if method == "initialize":
            self.greeted, asked = True, params.get("protocolVersion")
            return {"protocolVersion": asked if asked in BEFORE else BEFORE[0], "capabilities": can, "serverInfo": me, "instructions": ABOUT}
        meta = params.get("_meta")
        present = isinstance(meta, dict) and META + "protocolVersion" in meta
        if present:
            if meta[META + "protocolVersion"] != NOW:
                raise Fault(-32022, "Unsupported protocol version", {"supported": [NOW, *BEFORE], "requested": meta[META + "protocolVersion"]})
            if not isinstance(meta.get(META + "clientCapabilities"), dict):
                raise Fault(-32602, f"_meta needs {META}clientCapabilities.")
        elif not self.greeted:
            raise Fault(-32602, f"Name the protocol version in _meta ({META}protocolVersion: {NOW}), or start with initialize.")
        kept = {}                                                   # the list of tools and what this server is do not change while it runs
        if method == "server/discover" and present:
            result, kept = {"supportedVersions": [NOW, *BEFORE], "capabilities": can, "instructions": ABOUT}, {"ttlMs": 3_600_000, "cacheScope": "public"}
        elif method == "tools/list":
            result, kept = {"tools": tool_list()}, {"ttlMs": 3_600_000, "cacheScope": "public"}
        elif method == "tools/call":
            result = self.call(params)
        elif method == "ping" and not present:
            result = {}
        else:
            raise Fault(-32601, f"Unknown method: {method[:80]}")
        return {"resultType": "complete", **result, **kept, "_meta": {META + "serverInfo": me}} if present else result

    def call(self, params):
        name, given = params.get("name"), params.get("arguments", {})
        if not isinstance(name, str) or name not in TOOLS:
            raise Fault(-32602, f"Unknown tool: {str(name)[:80]}")
        if not isinstance(given, dict):
            raise Fault(-32602, "arguments has to be an object.")
        run, _, _, fields, needed = TOOLS[name]
        try:
            text, wrong = run(self.registry.load(), **usable(fields, needed, given)), False
        except Wrong as why:
            text, wrong = str(why), True
        return {"content": [{"type": "text", "text": text}], "isError": wrong}


def serve(registry, source, target):
    """Read until the other side closes. Bytes, because Windows would otherwise pick its own letters and line ends."""
    server = Server(registry)
    while line := source.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE:
            while line and not line.endswith(b"\n"):
                line = source.readline(MAX_LINE)
            reply = {"jsonrpc": "2.0", "error": {"code": -32600, "message": "This message is too long."}}
        elif not line.strip():
            continue
        else:
            try:
                reply = server.handle(json.loads(line))
            except (ValueError, RecursionError):
                reply = {"jsonrpc": "2.0", "error": {"code": -32700, "message": "This line is not JSON."}}
        if reply:
            target.write(json.dumps(reply, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
            target.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", type=Path, default=Path(__file__).resolve().parent / "registry" / "registry.json")
    try:
        serve(Registry(ap.parse_args(argv).registry), sys.stdin.buffer, sys.stdout.buffer)
    except (BrokenPipeError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
