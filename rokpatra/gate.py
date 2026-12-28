"""Accept, review or abstain, field by field.

accept   both readings agree, the form is right, and no other check objects. Shown with its page, no person needed.
review   a value exists but a check objects. A person decides.
abstain  not on the page, unreadable, or not a gazette order. No value is given.

Every reason is a string "code: plain sentence". Checks that could not run are recorded too, never skipped silently.

Two steps: decide() looks at one field, then the rules of HOLDS look at the document as a whole, because people hand in anything:
other orders, letters, invoices, photos. A rule can only take an answer back, never give one. evaluate.py, the server, the review
desk and read_page.py all come through decide_document(), so a page gets the same answer at every door.
"""
import math
import re
from difflib import SequenceMatcher

from rokpatra import copied
from rokpatra.normalise import FIELDS, LIST_FIELDS, check_format, is_empty, norm, norm_date, norm_no
from rokpatra.parse import damaged, field_logprobs, fill_series

ACCEPT, REVIEW, ABSTAIN = "accept", "review", "abstain"
DEFAULT_THRESHOLDS = {"min_token_prob": 0.99}
DRUG_FIELDS = ("action", "drugs", "scope", "acts_on")
OPERATIVE_FIELDS = ("legal_section",) + DRUG_FIELDS         # all printed in the operative part of an order
BANS = copied.BANS
# Names of the checks that can be switched off one at a time for the ablation table.
CHECKS = ("damage", "second_reading", "format", "hand_off", "hindi", "ocr", "copied", "probability", "document")

REASONS = {
    "damaged": "the page or a reading is marked as unreadable here",
    "not_an_order": "no S.O. or G.S.R. number was read, so this may not be a gazette order",
    "page_not_readable": "both readings are empty and nothing shows that the page could be read",
    "no_operative_text": "the operative part of the order is not on these pages, so nothing can be said about this",
    "ban_without_drug": "the order stops or limits a drug, but no drug could be read",
    "no_reading": "one of the two readings is missing",
    "cut_off": "an answer was cut off before or inside this field",
    "not_answered": "reading A left this field out",
    "bad_form": "the value does not have the right form",
    "dates_out_of_order": "the dates are in an impossible order",
    "readings_differ": "reading A and reading B do not give the same value",
    "earlier_order_left_out": "reading B shows an earlier order that reading A left out",
    "hindi_differs": "the Hindi half of the page gives another value",
    "ocr_lacks_number": "a page without the heading of the gazette can show the next order's number too, and ordinary OCR does not confirm this one",
    "low_probability": "the model was less sure than the threshold",
    **copied.REASONS,
    # recorded, but not objections
    "not_stated": "both readings say that the page does not give this",
    "readings_agree": "both readings give the same value",
    "hindi_agrees": "the Hindi half of the page gives the same value",
    "no_second_witness": "no Hindi number or date to compare with",
    "hindi_is_next": "the Hindi on these pages belongs to the next order, so it says nothing about this one",
    "no_token_probability": "token probabilities are not available, so that check was skipped",
    "series_filled": "the missing series was filled in from another reading",
}
# The rules for the whole document, the most serious first: what each one says, and the least strict status it leaves to a field.
HOLDS = {
    "blank_page": "the page looks empty or too faint to read",          # found by readers.judge: the gate itself never sees a picture
    "not_an_order": REASONS["not_an_order"],
    "other_law": "the text names another law and not the Drugs and Cosmetics Act",
    "law_not_named": "the text that was copied does not name the law, so nothing shows that this is about a drug",
    "only_reported": "neither the heading of the gazette nor the words of an order were copied, so this may be a letter or a press note about an order",
    "more_orders": "these pages carry more than one order, and only the first one was read",
    "no_heading": "neither the date line of the gazette nor its Hindi half was read, so nothing shows that this is the gazette itself",      # recorded, no objection
}
_all = dict.fromkeys
_LEAVES = {"blank_page": _all(FIELDS, ABSTAIN), "not_an_order": {**_all(FIELDS, REVIEW), **_all(DRUG_FIELDS, ABSTAIN)},
           "other_law": {"legal_section": REVIEW, **_all(DRUG_FIELDS, ABSTAIN)},           # number and dates of an order under another law stand as they are
           "law_not_named": _all(OPERATIVE_FIELDS, REVIEW), "only_reported": _all(FIELDS, REVIEW),
           "more_orders": {"notification_no": REVIEW}, "no_heading": {"notification_no": ACCEPT}}

# Every section of the Drugs and Cosmetics Act, 1940, with the letters that amendments up to 2008 added. Other laws have a 35A, this one does not.
SECTIONS = {*map(str, range(1, 39)), *"""3A 7A 9A 9B 9C 9D 10A 17A 17B 17C 17D 17E 18A 18B 26A 26B 27A 28A 28B 31A 32A 32B 33A 33B 33C 33D 33E 33EE 33EEA
            33EEB 33EEC 33EED 33F 33G 33H 33I 33J 33K 33KA 33KB 33L 33M 33N 33O 33P 34A 34AA 36A 36AB 36AC 36AD 36AE""".split()}


def reason(code, detail=""):
    return f"{code}: {REASONS.get(code) or HOLDS[code]}" + (f" ({detail})" if detail else "")


def codes(decision):
    """The short codes of a decision's reasons."""
    return [r.split(":", 1)[0] for r in decision["reasons"]]


def _meta(fields):
    return (fields or {}).get("_meta") or {}


def _other(fields, name):
    return (fields or {}).get(name)


def decide(field, a, b, min_logprob, thresholds, ctx=None, off=()):
    """One field. a and b are the values of reading A and reading B, min_logprob is A's lowest token log-probability here.

    ctx = {"a": parse_a(...), "b": parse_b(...)} gives the checks that look beyond the two values: whether the page could
    be read, what was cut off, the earlier orders reading B shows, and the Hindi number and date. Without ctx an empty
    value cannot be accepted, because nothing shows that the page was readable."""
    ctx = ctx or {}
    fa, fb = ctx.get("a"), ctx.get("b")
    ma, mb = _meta(fa), _meta(fb)
    empty_a, empty_b = is_empty(field, a), is_empty(field, b)
    stop, objections, notes = [], [], []
    on = lambda check: check not in off

    if on("damage") and (damaged(a) or damaged(b) or field in ma.get("damage", ()) or field in mb.get("damage", ())):
        stop.append(reason("damaged"))
    if ctx and (fa is None or (fb is None and on("second_reading"))):
        objections.append(reason("no_reading", "reading " + ("A" if fa is None else "B")))
    if field in ma.get("cut", ()) or field in mb.get("cut", ()):
        objections.append(reason("cut_off"))
    if field in ma.get("conflicts", ()):
        objections.append(reason("bad_form", "reading A gives two values"))

    if empty_a and empty_b:
        if on("second_reading") and not (mb.get("readable") and field not in mb.get("missing", ())):
            stop.append(reason("page_not_readable"))
        elif on("second_reading") and field in OPERATIVE_FIELDS and mb.get("parts") and mb["parts"].get(3) != "text":
            stop.append(reason("no_operative_text"))
        if field == "drugs" and any(norm("action", _other(f, "action")) in BANS for f in (fa, fb)):
            stop.append(reason("ban_without_drug"))
        if field in ma.get("missing", ()) and field not in ma.get("cut", ()):
            objections.append(reason("not_answered"))
        notes.append(reason("not_stated"))
    elif on("second_reading"):
        if norm(field, a) != norm(field, b):
            objections.append(reason("readings_differ"))
        else:
            notes.append(reason("readings_agree"))

    if on("format"):
        for why in check_format(field, a) or _no_such_section(field, a):
            objections.append(reason("bad_form", why))
        if not empty_a and fa and _dates_wrong(field, fa):
            objections.append(reason("dates_out_of_order"))

    if field == "acts_on" and on("hand_off"):
        mine = {no for no, _ in norm("acts_on", a) or ()}
        left_out = [r["notification_no"] for r in mb.get("shown_orders", ()) if norm_no(r["notification_no"]) not in mine]
        if left_out:
            objections.append(reason("earlier_order_left_out", ", ".join(left_out)))

    if field in ("notification_no", "order_date") and on("hindi") and fb is not None:
        hindi = (mb.get("hindi") or {}).get("notification_no" if field == "notification_no" else "date")
        if is_empty(field, hindi):
            notes.append(reason("no_second_witness"))
        elif norm(field, hindi) == norm(field, a):
            notes.append(reason("hindi_agrees"))
        elif field == "notification_no" and _is_next(a, b, hindi, fb) and _printed(a, ctx.get("page_text")):
            notes.append(reason("hindi_is_next", str(hindi)))
        else:
            objections.append(reason("hindi_differs", str(hindi)))

    if field == "notification_no" and on("hindi") and ctx.get("page_text") and not empty_a and not _printed(a, ctx["page_text"]) and all(
            is_empty("publication_date", _other(f, "publication_date")) for f in (fa, fb)):
        objections.append(reason("ocr_lacks_number"))

    if on("copied") and fb is not None:
        order = (mb.get("order") if mb.get("parts") else mb.get("text")) or ""
        objections += [reason(*found) for found in copied.objections(field, a, b, copied.Seen(fa, fb, order, ctx.get("page_text")))]

    if field in ma.get("filled", {}):
        notes += [reason("series_filled", f'{x["from"]} -> {x["to"]}, shown by {x["shown_by"]}') for x in ma["filled"][field]]

    if on("probability"):
        if min_logprob is None:
            notes.append(reason("no_token_probability"))
        elif not math.exp(min_logprob) >= thresholds["min_token_prob"]:             # so that a broken value (NaN) is held too
            objections.append(reason("low_probability", f"{math.exp(min_logprob):.3f} < {thresholds['min_token_prob']}"))

    if stop:
        return {"status": ABSTAIN, "value": None, "reasons": stop + objections + notes}
    value = b if empty_a and not empty_b else a
    if field in LIST_FIELDS and is_empty(field, value):
        value = []
    elif is_empty(field, value):
        value = None
    return {"status": REVIEW if objections else ACCEPT, "value": value, "reasons": objections + notes}


def _is_next(a, b, hindi, fb):
    """Inside a gazette with many orders each one stands in Hindi first and in English after it. On the page of the English half the
    Hindi is then that of the next order, whose number is one higher. True only when that is what we see: both readings give the
    same number, the Hindi number is the one after it, and these pages have no heading of the gazette, so they are not its first.
    It would also look like this when both readings misread the last digit, so a third look at the page has to agree: _printed()."""
    own, other, next_one = norm_no(a), norm_no(b), norm_no(hindi)
    if own is None or own != other or next_one is None or not is_empty("publication_date", (fb or {}).get("publication_date")):
        return False
    x, y = (re.fullmatch(r"([A-Z]+) (\d+)(\(E\))?", n) for n in (own, next_one))
    return bool(x and y) and x[1] == y[1] and int(y[2]) == int(x[2]) + 1


_DATE_LINE = re.compile(r"\bDelhi\W{0,4}the\b(.{0,100})", re.S | re.I)
_OCR_NUMBER = re.compile(r"[S8$5G]\W{0,3}[O0S]\W{0,3}(?:R\W{0,3})?(\w{1,6})\s*[(\[]\s*E", re.I)      # OCR often takes S for 8 and O for 0


def _printed(number, page_text):
    """True when this is the number of the first order in the text that ordinary OCR read on the same pages. A later number does not
    count: it belongs to the next order. When OCR misread a digit, as in "4T03(E)", it vouches for nothing."""
    line, digits = _DATE_LINE.search(page_text or ""), re.search(r"\d+", str(number))
    first = line and _OCR_NUMBER.search(re.split(r"\bDelhi\b", line[1])[0])
    return bool(first and digits) and first[1] == digits[0]


def _no_such_section(field, a):
    wrong = [s for s in (norm(field, a) or "").split(",") if s and s not in SECTIONS] if field == "legal_section" else ()
    return [f"the Drugs and Cosmetics Act has no section {', '.join(wrong)}"] if wrong else []


def _dates_wrong(field, fa):
    order, published = norm_date(fa.get("order_date")), norm_date(fa.get("publication_date"))
    good = lambda d: d and not d.startswith("invalid:")
    if field in ("order_date", "publication_date"):
        return good(order) and good(published) and order > published
    if field == "acts_on" and good(order):
        return any(good(day) and day > order for _, day in norm("acts_on", fa.get("acts_on")) or ())
    return False


def decide_document(a, b, thresholds=None, raw_a=None, tokens=None, off=(), page_text=None):
    """All 8 fields of one document. a = parse_a(...), b = parse_b(...) or None when there is no second reading. page_text is what
    ordinary OCR read on the same pages, if it ran. It is used for the number of the order only."""
    thresholds = thresholds or DEFAULT_THRESHOLDS
    page_text = None if "ocr" in off else page_text
    if a is not None:
        a = fill_series(a, b, page_text)
    lps = field_logprobs(raw_a or "", tokens, _meta(a).get("spans", {})) if tokens else {}
    whole = min((lp for _, lp in tokens), default=None) if tokens else None
    ctx = {"a": a, "b": b, "page_text": page_text}
    fields = {f: decide(f, (a or {}).get(f), (b or {}).get(f), lps.get(f, whole), thresholds, ctx, off) for f in FIELDS}
    for hold, detail in about_document(a, b, raw_a, page_text) if "document" not in off else ():
        fields = hold_back(fields, hold, detail)
    return fields


# ---------------------------------------------------------------- the document as a whole
DRUG_LAW = re.compile(r"\bdrugs?\s+(?:and|&)\s+cosmetics?\b|\bcosmetics?\s+act\b|\bdrugs\s+rules\b|\bnew\s+drugs\s+and\s+clinical\s+trials\b", re.I)
_LAW = re.compile(r"\b(?:Act|Ordinance|Order(?=,?\s+(?:19|20)\d\d\b))")                       # "Drugs (Prices Control) Order, 2013"
_POWERS = re.compile(rf"\bpowers?\s+conferred\b.{{0,400}}?{_LAW.pattern}", re.S)              # the words that say which law an order uses
_LAW_NAME = re.compile(r"(?<!\w)(?:(?:[A-Z][\w'’.-]*|\([^()]{3,60}\)|and|of|for|the|in|to|&)\s+)+$")
_ORDER_NO = re.compile(r"(?:GSR|SO|SRO) \d+|\d+\(E\)$")
_ENACTS = re.compile(r"\bpowers?\s+conf\W?erred\b.*\bhereby\b", re.S | re.I)
_ECHO = re.compile(r"\D*0+\D*")                                       # "S.O. 000(E)" stands in our own prompt, not on a page


def laws_named(text):
    """['Environment (Protection) Act', ...]: every law that the text calls by its name. "The said Act" is not a name."""
    out = []
    for m in _LAW.finditer(text):
        before = _LAW_NAME.search(text[max(0, m.start() - 120):m.start()])
        name = " ".join(before[0].split()).split(" the ")[-1] if before else ""
        name = re.sub(r"^(?:(?:the|said|of|and|in|to|for|&)\s+)+", "", name + " ", flags=re.I).strip()
        if name and f"{name} {m[0]}" not in out:
            out.append(f"{name} {m[0]}")
    return out


def _drug_law(name):
    """Also when letters of the name were misread: "Drugs and Cosmelics Act" is not another law. The nearest other law,
    the Drugs and Magic Remedies Act, is 0.71 alike."""
    return bool(DRUG_LAW.search(name)) or SequenceMatcher(None, name.lower(), "drugs and cosmetics act").ratio() > 0.8


def names_drug_law(text):
    return bool(DRUG_LAW.search(text)) or any(map(_drug_law, laws_named(text)))


def other_law(text):
    """The name of the law this order goes by when that is not the drugs law, else ''. The law whose powers it uses decides:
    an order under another law may mention the drugs law in passing."""
    powers = [named[0] for m in _POWERS.finditer(text) if (named := laws_named(m[0]))]
    if any(map(_drug_law, powers)) or not powers and names_drug_law(text):
        return ""
    return (powers or laws_named(text) or [""])[0]


def about_document(a, b, raw_a=None, page_text=None):
    """[(key of HOLDS, detail), ...]. [] means that nothing speaks against one order about drugs, printed in the gazette."""
    if not any(_ORDER_NO.match(norm_no(_other(f, "notification_no")) or "") for f in (a, b)):
        return [("not_an_order", "")]
    out, meta = [], _meta(b)
    copied = meta["text"] if meta.get("readable") else ""               # when nothing readable was copied, no field is accepted anyway
    text = f"{raw_a or ''}\n{copied}"
    if law := other_law(text):
        out.append(("other_law", law))
    elif copied and not names_drug_law(text) and not (page_text and names_drug_law(page_text) and not other_law(page_text)) and any(norm("action", _other(f, "action")) in BANS for f in (a, b)):
        out.append(("law_not_named", ""))                              # an order that lifts or corrects often leaves its law out
    if copied and is_empty("publication_date", b["publication_date"]) and not any((meta.get("hindi") or {}).get(k) for k in ("notification_no", "date")):
        # A later page of the gazette has no date line either. There the order stands in its own words, under its own date and number.
        out.append(("no_heading" if meta.get("orders") and _ENACTS.search(copied) else "only_reported", ""))
    for orders in (_meta(a).get("orders", ()), meta.get("orders", ())):
        if len(orders) > 1:
            return [*out, ("more_orders", ", ".join(orders))]
    return out


def hold_back(fields, hold, detail=""):
    """The fields after one rule of HOLDS. A status only ever gets stricter, and every field that the rule is about says why."""
    out = dict(fields)
    for f, least in _LEAVES[hold].items():
        d = fields[f]
        if hold == "not_an_order" and (is_empty(f, d["value"]) or f == "notification_no" and _ECHO.fullmatch(str(d["value"]))):
            least = ABSTAIN                                             # there is nothing here that a person could look at
        status = max(least, d["status"], key=(ACCEPT, REVIEW, ABSTAIN).index)
        said = [reason(hold, detail)]
        out[f] = {**d, "status": status, "value": None if status == ABSTAIN else d["value"],
                  "reasons": d["reasons"] + said if least == ACCEPT else said + d["reasons"]}
    return out
