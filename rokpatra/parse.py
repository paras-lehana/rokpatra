"""Turn Patram's raw answers into the 8 fields.

parse_a reads the JSON of reading A, even when it has code fences, trailing commas or was cut off.
parse_b reads the five copied parts of reading B and pulls the fields out with rules.extract_fields.

Both return a plain dict with the 8 fields plus "_meta", which says what was repaired, cut off, missing or marked
unreadable. Nothing is repaired silently, and a value that was not printed is never made up.
"""
import copy
import json
import re

from rokpatra.normalise import (FIELDS, LIST_FIELDS, find_dates, find_refs, hindi_to_english_no, is_empty, norm_date, norm_no,
                                parse_combo)

DAMAGE = re.compile(r"<\s*/?\s*(?:IDK|partial_blur|heavy_blur|blur)\b[^>]*>|\bUNREADABLE\b|\bIDK\b|\[\s*(?:unclear|blank|\?+)\s*\]|SOURCE_UNREADABLE|\billegible\b|\ufffd", re.I)
DEVA = re.compile(r"[\u0900-\u097F]")
_SPECIAL = re.compile(r"<\|[^|>]*\|>")
_KEY_ALIAS = {"notification_number": "notification_no", "number": "notification_no", "date_of_order": "order_date",
              "date_of_publication": "publication_date", "section": "legal_section", "drug": "drugs", "refers_to": "acts_on"}
_REF_ALIAS = {"notification_number": "notification_no", "number": "notification_no", "no": "notification_no",
              "order_date": "date", "dated": "date", "notification_date": "date"}


def damaged(value):
    """True when a value carries one of Patram's "could not read" marks anywhere inside it."""
    if isinstance(value, dict):
        return any(damaged(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(damaged(v) for v in value)
    return isinstance(value, str) and bool(DAMAGE.search(value))


# ---------------------------------------------------------------- a JSON reader that forgives and takes notes
class _Json:
    """Reads one JSON value. Records each repair, where every object value sits in the text, and where the text ran out."""

    def __init__(self, text, pos=0):
        self.s, self.i, self.repairs, self.cut = text, pos, [], False
        self.spans, self.cut_keys, self.conflicts = {}, {}, {}

    def note(self, what):
        if what not in self.repairs:
            self.repairs.append(what)

    def skip(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1
        if self.i >= len(self.s):
            return ""
        return self.s[self.i]

    def value(self):
        c = self.skip()
        if not c:
            self.cut = True
            return None
        if c == "{":
            return self.object()
        if c == "[":
            return self.array()
        if c in "\"“'":
            return self.string()
        return self.literal()

    def literal(self):
        m = re.compile(r"[^,\]}\n]*").match(self.s, self.i)
        self.i = m.end()
        if self.i >= len(self.s):
            self.cut = True
        t = m[0].strip()
        if t in ("null", "true", "false"):
            return {"null": None, "true": True, "false": False}[t]
        try:
            return json.loads(t)
        except ValueError:
            self.note("value without quotes")
            return None if t in ("None", "") else t

    def string(self):
        opener = self.s[self.i]
        closer = "”" if opener == "“" else opener
        if opener != '"':
            self.note("other quotes used as JSON quotes")
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == "\\":
                e = self.s[self.i:self.i + 1]
                if not e:
                    break
                self.i += 1
                if e == "u":
                    h = re.compile(r"[0-9a-fA-F]{4}").match(self.s, self.i)
                    if h:
                        out.append(chr(int(h[0], 16)))
                        self.i = h.end()
                    else:
                        self.note("bad escape")
                elif e in 'bfnrt"\\/':
                    out.append({"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}.get(e, e))
                else:
                    self.note("bad escape")
                    out.append(e)
            elif c == closer:
                rest = re.compile(r"\s*").match(self.s, self.i)
                nxt = self.s[rest.end():rest.end() + 1]
                if nxt in ("", ",", "}", "]", ":") or ("\n" in rest[0] and nxt == '"'):
                    return "".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "replace")
                self.note("quote inside a value")          # e.g. "text": ""60. Rimonabant.""
                out.append(c)
            else:
                out.append(c)
        self.cut = True
        return "".join(out)

    def array(self):
        self.i += 1
        out, after_comma = [], False
        while True:
            c = self.skip()
            if not c:
                self.cut = True
                return out
            if c in "]}":
                if after_comma:
                    self.note("trailing comma")
                if c == "]":
                    self.i += 1
                else:
                    self.note("missing ]")
                return out
            if c == ",":
                self.i, after_comma = self.i + 1, True
                continue
            before = self.i
            v = self.value()
            if self.i == before:
                self.note("character skipped")
                self.i += 1
                continue
            out.append(v)
            after_comma = False

    def object(self):
        self.i += 1
        out, spans, after_comma = {}, {}, False
        me = id(out)
        self.spans[me], self.conflicts[me] = spans, []
        self._keep = getattr(self, "_keep", []) + [out]     # keep a reference so that id() stays unique
        while True:
            c = self.skip()
            if not c:
                self.cut = True
                return out
            if c in "]}":
                if after_comma:
                    self.note("trailing comma")
                if c == "}":
                    self.i += 1
                else:
                    self.note("missing }")
                return out
            if c == ",":
                self.i, after_comma = self.i + 1, True
                continue
            before = self.i
            if c in "\"“'":
                key = self.string()
            else:
                m = re.compile(r"[A-Za-z_][\w ]*").match(self.s, self.i)
                key, self.i = (m[0].strip(), m.end()) if m else (None, self.i)
                if m:
                    self.note("key without quotes")
            if self.i == before:
                self.note("character skipped")
                self.i += 1
                continue
            if self.cut:
                return out
            if self.skip() == ":":
                self.i += 1
            elif self.i >= len(self.s):
                self.cut = True
                self.cut_keys.setdefault(me, key)
                return out
            else:
                self.note("missing :")
            self.skip()
            start, was_cut = self.i, self.cut
            v = self.value()
            if self.cut and not was_cut:
                self.cut_keys[me] = key
            if key in out:
                self.note("same key twice")
                if out[key] != v:
                    self.conflicts[me].append(key)
            else:
                out[key], spans[key] = v, (start, self.i)
            after_comma = False


def load_json(text):
    """(value, reader). value is None when the text holds no JSON object."""
    m = re.search(r"\[\s*\{|\{", text)
    if not m:
        return None, None
    r = _Json(text, m.start())
    try:
        return r.value(), r
    except RecursionError:                                      # hundreds of brackets in a row: the model got stuck, there is nothing to read
        return None, None


# ---------------------------------------------------------------- reading A
def _slug(k):
    return re.sub(r"[^a-z0-9]+", "_", str(k).casefold()).strip("_")


def _scalar(v):
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v if x is not None) or None
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return v if v is None else str(v)


def _shape_drugs(v, notes):
    out = []
    for d in v if isinstance(v, list) else [v]:
        if is_empty("drugs", d):
            continue
        if not isinstance(d, dict):
            d = {"text": str(d)}
        ings = d.get("ingredients")
        if isinstance(ings, str):
            ings = parse_combo(ings)
        if isinstance(ings, dict):
            ings = [ings]
        shaped = []
        for g in ings if isinstance(ings, list) else []:
            if isinstance(g, dict):
                name, strength = _scalar(g.get("name")), _scalar(g.get("strength"))
                shaped.append({"name": name, "strength": None if is_empty("strength", strength) else strength})
            elif g is not None:
                shaped.append({"name": str(g), "strength": None})
        text = _scalar(d.get("text") or d.get("name"))
        if text and all(is_empty("strength", g["name"]) for g in shaped):       # nothing listed, or only {"name": null}
            strengths = [g["strength"] for g in shaped if g["strength"]]
            shaped = names_in(text)
            printed = re.sub(r"\s", "", str(shaped)).lower()
            shaped += [{"name": None, "strength": s} for s in strengths if re.sub(r"\s", "", s).lower() not in printed]      # a limit without a name is still a limit
            notes.append("ingredients taken from the printed text")
        out.append({"text": text, "ingredients": shaped})
    return out


def names_in(text):
    """The ingredients that one printed item names: "Cisapride and its formulations for human use" -> Cisapride."""
    from rokpatra.rules import read_item
    item = read_item(text)
    return item["ingredients"] if item else parse_combo(text)


def _shape_refs(v, notes):
    out = []
    for d in v if isinstance(v, list) else [v]:
        if is_empty("acts_on", d):
            continue
        if isinstance(d, dict):
            d = {_REF_ALIAS.get(_slug(k), _slug(k)): x for k, x in d.items()}
            date = _scalar(d.get("date"))
            out.append({"notification_no": _scalar(d.get("notification_no")), "date": None if is_empty("order_date", date) else date})
        else:
            refs = find_refs(d)
            notes.append("earlier order split into number and date")
            out += refs or [{"notification_no": str(d), "date": None}]
    return out


def _later(ref, own, day):
    """True for the order printed next in the same gazette: same series, same day, one number higher. No order can act on that one."""
    x, y = (re.fullmatch(r"([A-Z]+) (\d+)(\(E\))?", n or "") for n in (own, norm_no(ref["notification_no"])))
    return bool(x and y) and x[1] == y[1] and int(y[2]) == int(x[2]) + 1 and norm_date(ref["date"]) == norm_date(day) is not None


def _is_own(ref, own, day):
    """True when an order names itself. Numbers start again every year, so the same number with another date is another order."""
    return norm_no(ref["notification_no"]) == own is not None and norm_date(ref["date"]) in (None, norm_date(day))


_LIMITS_NOTHING = re.compile(r"\b(?:in\s+(?:the\s+)?public\s+interest|with\s+immediate\s+effect|(?:the\s+)?manufacture(?:\s+for\s+sale)?|sale|distribution|"
                             r"(?:of\s+)?(?:the\s+)?(?:following|said)\s+drugs?|and|or|the|of)\b|[\W_]", re.I)


def limits(scope):
    """False for words that stand in every order and limit nothing, like "in the public interest"."""
    return bool(_LIMITS_NOTHING.sub("", scope))


def _orders(numbers):
    """The numbers of the orders that a reading shows, each one once, as printed."""
    seen = {}
    for no in numbers:
        if norm_no(no):
            seen.setdefault(norm_no(no), str(no))
    return list(seen.values())


def _blank():
    return {f: ([] if f in LIST_FIELDS else None) for f in FIELDS}


def parse_a(raw, truncated=False):
    """Raw text of reading A -> the 8 fields and "_meta"."""
    raw = raw or ""
    fields = _blank()
    meta = {"reading": "A", "json": False, "valid_json": False, "repairs": [], "truncated": bool(truncated), "cut": [],
            "missing": list(FIELDS), "damage": [], "conflicts": [], "spans": {}, "filled": {}, "orders": []}
    fields["_meta"] = meta
    value, r = load_json(raw)
    if r is None:
        if DAMAGE.search(raw):
            meta["damage"] = list(FIELDS)
        return fields
    meta["json"] = True
    notes = list(r.repairs)
    try:
        json.loads(re.sub(r"^\s*```\w*|```\s*$", "", raw.strip()))
        meta["valid_json"] = True
    except ValueError:
        pass
    if re.search(r"\S", _SPECIAL.sub("", raw[r.i:]).replace("```", "")):
        notes.append("text after the JSON was left out")

    def first(dicts):
        """Several objects mean several orders on the pages. Their numbers are kept, so that nobody takes the first for all."""
        if len(dicts) > 1:
            notes.append(f"{len(dicts)} objects given, the first one used")
            meta["orders"] = _orders(x for d in dicts for k, x in d.items() if "notification_no" in (_slug(k), _KEY_ALIAS.get(_slug(k))))
        return dicts[0] if dicts else {}
    if isinstance(value, list):
        value = first([x for x in value if isinstance(x, dict)])
    known = set(FIELDS) | set(_KEY_ALIAS)
    while isinstance(value, dict) and not known & {_slug(k) for k in value}:
        inner = [x for x in value.values() if isinstance(x, dict)] or \
                [y for x in value.values() if isinstance(x, list) for y in x if isinstance(y, dict)]
        if not inner:
            break
        notes.append("outer wrapper removed")
        value = first(inner)
    named, me = {}, id(value)
    for k in value if isinstance(value, dict) else ():
        f = _slug(k)
        f = f if f in FIELDS else _KEY_ALIAS.get(f)
        if f and f not in named:
            named[f] = k
    for f, k in named.items():
        v = value[k]
        meta["spans"][f] = r.spans[me].get(k)
        if f == "drugs":
            fields[f] = [] if is_empty(f, v) else _shape_drugs(v, notes)
        elif f == "acts_on":
            fields[f] = [] if is_empty(f, v) else _shape_refs(v, notes)
        else:
            v = _scalar(v)
            fields[f] = None if is_empty(f, v) else v
            if f == "scope" and fields[f] and not limits(fields[f]):
                fields[f] = None
                notes.append("words that limit nothing left out of the scope")
        if damaged(v):
            meta["damage"].append(f)
        if k == r.cut_keys.get(me):
            meta["cut"].append(f)
        if k in r.conflicts[me]:
            meta["conflicts"].append(f)
    own, listed = norm_no(fields["notification_no"]), fields["acts_on"]
    fields["acts_on"] = [r for r in listed if not _is_own(r, own, fields["order_date"])]
    if len(fields["acts_on"]) < len(listed):
        notes.append("the order's own number left out of the earlier orders")
    earlier = [r for r in fields["acts_on"] if not _later(r, own, fields["order_date"])]
    if len(earlier) < len(fields["acts_on"]):
        fields["acts_on"] = earlier
        notes.append("the next order of the same gazette left out of the earlier orders")
    meta["emptied"] = bool(listed) and not fields["acts_on"]                 # then "no earlier order" is our word and not that of reading A
    meta["missing"] = [f for f in FIELDS if f not in named]
    meta["truncated"] = bool(truncated) or r.cut
    if meta["truncated"]:
        notes.append("the answer was cut off")
        meta["cut"] += [f for f in meta["missing"] if f not in meta["cut"]]
    meta["repairs"] = list(dict.fromkeys(notes))
    return fields


# ---------------------------------------------------------------- reading B
PART_FIELDS = {1: ("publication_date",), 2: ("notification_no", "order_date"),
               3: ("legal_section", "action", "drugs", "scope"), 4: ("acts_on",), 5: ()}
_PART = re.compile(r"^[ \t]*(?:#+[ \t]*)?(?:part[ \t]*)?\(?([1-5])[ \t]*[.):]", re.I | re.M)
_NOT_ON_PAGE = re.compile(r"^\W*(?:not\s+on\s+(?:the\s+|these\s+|this\s+)?pages?|none|nil|null|n/?a)\W*$", re.I)


def split_parts(text):
    """{1: text, ...} for the numbered parts of reading B, or {} when it was not numbered.

    The order itself also carries numbered items, so part 5 must look like Hindi (or an empty answer), and part 4 must
    look like a list of earlier orders (or an empty answer). The last marker that fits is taken."""
    marks = [(int(m[1]), m.start(), m.end()) for m in _PART.finditer(text)]
    body = lambda k, end: text[marks[k][2]:end].strip()
    blank = lambda t: bool(_NOT_ON_PAGE.match(t) or DAMAGE.search(t))
    chosen, pos = {}, 0
    for n in (1, 2, 3):
        k = next((k for k in range(pos, len(marks)) if marks[k][0] == n), None)
        if k is not None:
            chosen[n], pos = k, k + 1
    if not chosen or re.search(r"delhi|now,?\s+therefore", text[:marks[min(chosen.values())][1]], re.I):
        return {}                                           # copied text before the first marker: those are drug items, not parts
    end = len(text)
    k5 = next((k for k in range(len(marks) - 1, pos - 1, -1) if marks[k][0] == 5
               and (DEVA.search(body(k, end)) or blank(body(k, end)))), None)
    if k5 is not None:
        chosen[5], end = k5, marks[k5][1]
    k4 = next((k for k in range((k5 if k5 is not None else len(marks)) - 1, pos - 1, -1) if marks[k][0] == 4
               and (find_refs(body(k, end)) or blank(body(k, end)) or re.match(r"\W*F\W{0,3}No\b", body(k, end)))), None)    # "F. No. ...": no earlier order was found
    if k4 is not None:
        chosen[4] = k4
    order = sorted(chosen.items(), key=lambda kv: marks[kv[1]][1])
    out = {}
    for j, (n, k) in enumerate(order):
        stop = marks[order[j + 1][1]][1] if j + 1 < len(order) else len(text)
        out[n] = text[marks[k][2]:stop].strip()
    return out


def hindi_witness(text):
    """Number and date of the Hindi notification, or None for each one that is not there."""
    lines = [ln for ln in (text or "").splitlines() if DEVA.search(ln)]
    nos = [r["notification_no"] for ln in lines for r in find_refs(hindi_to_english_no(ln))]
    own = [d for ln in lines for m in [re.search(r"दिल्ली\W{0,4}(?:दिनांक\s*|तारीख\s*)?(?=\d).{4,30}", ln)] if m for d in find_dates(m[0])]
    days = own or list(dict.fromkeys(d for ln in lines for d in find_dates(ln)))
    return {"notification_no": nos[0] if nos else None, "date": days[0] if own or len(days) == 1 else None,
            "raw": "\n".join(lines) or None}


def _english(text):
    """The text without its Hindi lines. A long English line with a word of Hindi in it stays, and only that word goes."""
    kept = [ln for ln in text.splitlines() if len(re.findall(r"[A-Za-z]", ln)) >= 5 * len(DEVA.findall(ln))]
    return "\n".join(re.sub(rf"{DEVA.pattern}+", " ", ln) for ln in kept).strip()


def parse_b(raw, truncated=False, extract=None):
    """Raw text of reading B -> the 8 fields and "_meta" (parts answered, earlier orders shown, Hindi number and date).

    "text" is what was copied, for the rules that look at the whole document (gate.about_document)."""
    from rokpatra.rules import extract_fields, split_orders
    extract = extract or extract_fields
    raw = _SPECIAL.sub("", raw or "").replace("**", "").replace("```", "").strip()
    fields = _blank()
    meta = {"reading": "B", "parts": {}, "repairs": [], "truncated": bool(truncated), "cut": [], "missing": [], "damage": [],
            "shown_orders": [], "hindi": hindi_witness(""), "readable": False, "filled": {}, "text": raw, "order": "", "orders": []}
    fields["_meta"] = meta
    if not raw or re.fullmatch(r"\W*<\s*IDK\s*>.{0,300}", raw, re.S | re.I):
        meta["missing"], meta["damage"] = list(FIELDS), list(FIELDS) if raw else []
        return fields
    parts = split_parts(raw)
    state = lambda t: "not on page" if _NOT_ON_PAGE.match(t) else "unreadable" if not DAMAGE.sub("", t).strip(" .\n") else "text"
    if parts:
        meta["parts"] = {n: state(parts[n]) if n in parts else "missing" for n in PART_FIELDS}
        text = {n: _english(t) if n != 5 else t for n, t in parts.items() if meta["parts"][n] == "text"}
        meta["parts"].update({n: "unreadable" for n, t in text.items() if not t})      # Hindi in place of the English that was asked for
        source = "\n".join(text[n] for n in (1, 2, 3) if n in text)
        meta["order"], meta["part4"] = text.get(3, ""), text.get(4, "")
        meta["hindi_lines"] = [ln.strip() for ln in parts.get(3, "").splitlines() if re.search(r"[A-Za-z]{3}", ln) and not _english(ln)]
        meta["hindi"] = hindi_witness(text.get(5, ""))
        shown = find_refs(text.get(4, ""))
    else:
        meta["repairs"].append("the answer was not in numbered parts")
        source, shown = _english(raw), []
        meta["hindi"] = hindi_witness(raw)
    got = extract(source) if source.strip() else {}
    meta["orders"] = _orders(x["no"] for x in split_orders([source]))
    for f in FIELDS:
        if not is_empty(f, got.get(f)):
            fields[f] = got[f]
    for n, st in meta["parts"].items():
        for f in PART_FIELDS[n]:
            if st == "missing":
                meta["missing"].append(f)
            if n in parts and DAMAGE.search(parts[n]):
                meta["damage"].append(f)
            if st != "text" and n != 4:                    # the rules say action "none" when they see no order at all
                fields[f] = [] if f in LIST_FIELDS else None
    if not parts and DAMAGE.search(raw):
        meta["damage"] = list(FIELDS)
    own = norm_no(fields["notification_no"])
    shown = [r for r in shown if not _is_own(r, own, fields["order_date"])]
    if shown and not fields["acts_on"]:
        fields["acts_on"] = shown
        meta["repairs"].append("earlier orders taken from part 4")
    seen = {}
    for r in list(fields["acts_on"]) + shown:
        seen.setdefault((norm_no(r["notification_no"]), norm_date(r["date"])), r)
    meta["shown_orders"] = list(seen.values())
    if truncated:
        last = max(parts) if parts else None
        meta["cut"] = [f for n in PART_FIELDS for f in PART_FIELDS[n] if last is None or n >= last]
    meta["readable"] = bool(re.search(r"[A-Za-z]{4}.*[A-Za-z]{4}", source, re.S)) and (not parts or any(
        meta["parts"][n] == "text" for n in (2, 3)))
    return fields


# ---------------------------------------------------------------- filling a missing series
def fill_series(a, b=None, page_text=None):
    """'82(E)' becomes 'G.S.R. 82(E)' only when reading B prints that number with one series, or, for the order's own number, the page text.

    Returns a new dict. What was filled, and from where, is kept in _meta["filled"]. Scoring of the plain model output
    never uses this function: there a missing series is an error."""
    a = copy.deepcopy(a)
    filled = a.setdefault("_meta", {}).setdefault("filled", {})
    sources = []
    if b:
        bm = b.get("_meta", {})
        sources.append(("reading B", [b.get("notification_no"), (bm.get("hindi") or {}).get("notification_no")]
                        + [r["notification_no"] for r in (b.get("acts_on") or []) + bm.get("shown_orders", [])]))
    if page_text:
        sources.append(("page text", [r["notification_no"] for r in find_refs(page_text)]))

    def full(value, sources=sources):
        bare = norm_no(value)
        if not bare or not re.fullmatch(r"\d+(\(E\))?", bare):
            return None
        for name, numbers in sources:
            hits = {n for n in map(norm_no, numbers) if n and re.fullmatch(r"[A-Z]+ " + re.escape(bare), n)}
            if len(hits) == 1:
                series, number = hits.pop().split(" ")
                return ".".join(series) + ". " + number, name
        return None

    hit = full(a.get("notification_no"))
    if hit:
        filled["notification_no"] = [{"from": a["notification_no"], "to": hit[0], "shown_by": hit[1]}]
        a["notification_no"] = hit[0]
    for ref in a.get("acts_on") or []:
        hit = full(ref.get("notification_no"), sources[:1] if b else []) if isinstance(ref, dict) else None
        if hit:
            filled.setdefault("acts_on", []).append({"from": ref["notification_no"], "to": hit[0], "shown_by": hit[1]})
            ref["notification_no"] = hit[0]
    return a


# ---------------------------------------------------------------- token probabilities
def _token_offsets(raw, tokens):
    """(start, end) of each token in raw, or None when the tokens do not spell the text."""
    out, i = [], 0
    for tok, _ in tokens:
        t = str(tok)
        if _SPECIAL.fullmatch(t) or t in ("</s>", "<s>"):
            out.append((i, i))
            continue
        for form in (t, t.replace("Ġ", " ").replace("▁", " ").replace("Ċ", "\n")):
            if raw.startswith(form, i):
                break
        else:
            return None
        out.append((i, i + len(form)))
        i += len(form)
    return out if not raw[i:].strip() else None


_STRINGS = re.compile(r'"(?:\\.|[^"\\])*"(?:\s*(:))?|\bnull\b')
_NOT_PLAIN = re.compile(r"[:\[,]\s*(?:['“\d]|\"\")")               # a list that is not made of plain JSON strings


def _content(raw, start, end):
    """The parts of a value that say something, as (start, end): every string with its quotes, where the model chose to stop or to go on,
    and the sign that opens the value, where it chose between a value and nothing. The keys and brackets of a list are JSON, and how
    sure the model was of those says nothing about the page. A list that is not plain JSON counts as a whole."""
    text = raw[start:end]
    if text.lstrip()[:1] not in ("[", "{"):
        return [(start, end)]
    opened = start + len(text) - len(text.lstrip())
    strings = [m for m in _STRINGS.finditer(text) if not m[1]]
    if _NOT_PLAIN.search(text) or not strings:
        return [(start, end)]
    return [(opened, opened + 1)] + [(start + m.start(), start + m.end()) for m in strings]


def field_logprobs(raw, tokens, spans):
    """Lowest token log-probability inside each field's value, as {field: number}.

    Returns {} when there are no probabilities. When the tokens cannot be lined up with the text, every field gets the
    lowest value of the whole answer, which can only make the check stricter."""
    if not tokens:
        return {}
    where = _token_offsets(raw, tokens)
    if where is None:
        worst = min(lp for _, lp in tokens)
        return {f: worst for f in spans}
    out = {}
    for f, span in spans.items():
        parts = _content(raw, *span) if span else []
        inside = [lp for (s, e), (_, lp) in zip(where, tokens) if any(s < y and e > x for x, y in parts)]
        if inside:
            out[f] = min(inside)
    return out
