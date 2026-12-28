"""Turn a printed value into a form that can be compared, without changing what it means.

The same functions are used for scoring every system and for comparing reading A with reading B.

Allowed: order of drugs and ingredients, letter case, "+" / "and" / "with", spaces and line breaks, line-end
hyphens, date format, "SO" for "S.O.", the Hindi form of a number or month, and "2.0%" for "2%".
Never: a near match on a drug name, or dropping an ingredient, a salt, "R-", a unit or a series.

Every norm_* function returns None for an empty value ("not stated") and a string starting with "invalid:" for a
value that is present but cannot be understood. An unreadable value therefore never equals an empty one.
"""
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

FIELDS = ("notification_no", "order_date", "publication_date", "legal_section",
          "action", "drugs", "scope", "acts_on")
LIST_FIELDS = ("drugs", "acts_on")
# A silent error here can change what a chemist does. Dates and the section are minor.
CRITICAL = ("notification_no", "action", "drugs", "scope", "acts_on")
ACTIONS = ("prohibit", "suspend", "restrict", "revoke", "amend", "correct", "draft", "none")
INVALID = "invalid:"

_EMPTY = {"", "null", "none", "nil", "n/a", "na", "-", "--", "not stated", "not given", "not available",
          "not mentioned", "not specified", "not applicable", "not on page", "not on the page"}
_MARK = re.compile(r"</?\s*(?:partial_blur|heavy_blur|blur|IDK)\s*/?>", re.I)
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_DEVA_DIGITS = {0x0966 + i: str(i) for i in range(10)}


def _text(v):
    """One line of plain text: unified characters, dashes, digits and spaces."""
    s = unicodedata.normalize("NFKC", str(v)).translate(_DASHES).translate(_DEVA_DIGITS)
    return re.sub(r"\s+", " ", s.replace("\u200b", "").replace("\u200c", "").replace("\u200d", "")).strip()


def strip_marks(v):
    """Remove Patram's own blur and <IDK> tags but keep what is written between them."""
    if isinstance(v, str):
        return _MARK.sub("", v).strip()
    if isinstance(v, list):
        return [strip_marks(x) for x in v]
    if isinstance(v, dict):
        return {k: strip_marks(x) for k, x in v.items()}
    return v


def is_empty(field, v):
    """True when the value says "not stated". The action "none" is an answer, not an empty value."""
    if v is None or v == [] or v == {}:
        return True
    if isinstance(v, str):
        s = _text(v).casefold().strip(" .")
        return s in _EMPTY and not (field == "action" and s == "none")
    if field in LIST_FIELDS and isinstance(v, list):
        return all(is_empty(field, x) for x in v)
    if field == "drugs" and isinstance(v, dict):
        return is_empty("", v.get("text")) and not v.get("ingredients")
    if field == "acts_on" and isinstance(v, dict):
        return is_empty("", v.get("notification_no")) and is_empty("", v.get("date"))
    return False


def _invalid(s):
    return INVALID + re.sub(r"\s+", "", s).casefold()


def is_invalid(n):
    """True when a normalised value (or any part of it) could not be understood."""
    if isinstance(n, str):
        return n.startswith(INVALID)
    return isinstance(n, (tuple, frozenset)) and any(is_invalid(x) for x in n)


# ---------------------------------------------------------------- notification number
_NO = re.compile(
    r"^(?:(?:notification|gazette|number|nos?|vide)\b\W*)*"
    r"(?P<series>G\W{0,3}S\W{0,3}R|S\W{0,3}R\W{0,3}O|S\W{0,3}O)?(?![A-Z])[\s.:]*(?:(?:number|no)\b\W*)?"
    r"(?P<num>\d{1,5})\s*(?P<e>[(\[]\s*E\s*[)\]])?[\s.,;:\-]*$", re.I)


def hindi_to_english_no(s):
    s = re.sub(r"सा\s*\.?\s*का\s*\.?\s*(?:नि|िन)\s*\.?\s*(?:सं\s*\.?)?", "G.S.R. ", s)
    s = re.sub(r"का\s*\.?\s*आ\s*\.?\s*(?:सं\s*\.?)?", "S.O. ", s)
    return re.sub(r"\(\s*[अए]\s*\)", "(E)", s)              # Patram sometimes copies (अ) as (ए), the sound of the English letter


def norm_no(v):
    """'G.S.R. 82 (E)', 'GSR 82(E)' and 'सा.का.नि. 82(अ)' -> 'GSR 82(E)'. '82(E)' stays '82(E)': no series, no match."""
    if is_empty("notification_no", v):
        return None
    s = hindi_to_english_no(_text(v))
    m = _NO.match(s)
    if not m or not int(m["num"]):                    # 000 is the placeholder in our own prompt, not a number
        return _invalid(s)
    series = re.sub(r"[^A-Z]", "", (m["series"] or "").upper())
    return f"{series} {int(m['num'])}{'(E)' if m['e'] else ''}".strip()


# ---------------------------------------------------------------- dates
_MONTHS_EN = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTHS_HI = {"जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8,
              "सितंबर": 9, "अक्तूबर": 10, "अक्टूबर": 10, "नवंबर": 11, "दिसंबर": 12}
_WORD = r"[A-Za-z]+|[\u0900-\u097F]+"
# In the two forms with a month in words, a word is always a whole run of letters, and a run of signs is always taken whole. A shorter
# piece can never lead to a date that the whole one misses, and trying each piece took 26 seconds on one word of 6,000 letters.
# Hindi vowel signs count as letters of a word and also as signs (\W), so a word has to begin with a letter; a stray nukta may stand before it.
_WHOLE = r"[A-Za-z]+(?![A-Za-z])|[\u0900-\u097F]+(?![\u0900-\u097F])"
_SIGNS = r"\W*(?!\W)"
_DATE_FORMS = (
    ("ymd", re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")),
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")),          # India writes the day first
    ("dMy", re.compile(rf"(?<!\d)(\d{{1,2}})\s*(?:st|nd|rd|th)?{_SIGNS}(?:(?:the|of|day of)\W{_SIGNS})?({_WHOLE})\W*(\d{{4}})(?!\d)", re.I)),
    ("Mdy", re.compile(rf"((?<![A-Za-z])[A-Za-z]+(?![A-Za-z])|(?<![\u0900-\u097F])(?=\u093c*\w)[\u0900-\u097F]+(?![\u0900-\u097F]))\W*(\d{{1,2}})\s*(?:st|nd|rd|th)?\W+(\d{{4}})(?!\d)", re.I)),
)


def _month(word):
    w = word.casefold()
    if w[:3] in _MONTHS_EN and w.isascii():
        return _MONTHS_EN.index(w[:3]) + 1
    w = unicodedata.normalize("NFD", word).replace("\u093c", "")
    w = unicodedata.normalize("NFC", w).replace("म्ब", "ंब")
    return _MONTHS_HI.get(w)


def _drop_saka(s):
    # "FEBRUARY 5, 2019/MAGHA 16, 1940": what follows the slash is the Saka calendar.
    return re.sub(rf"((?:19|20)\d\d)\s*/\s*(?:{_WORD})(?:\W*\d{{1,2}}\W+\d{{4}})?", r"\1 ", s)


def find_dates(v):
    """All calendar days written in a piece of text, as ISO strings, in reading order."""
    s, found = _drop_saka(_text(v)), []
    for kind, rx in _DATE_FORMS:
        for m in rx.finditer(s):
            a, b, c = m.groups()
            try:
                y, mo, d = {"ymd": lambda: (int(a), int(b), int(c)), "dmy": lambda: (int(c), int(b), int(a)),
                            "dMy": lambda: (int(c), _month(b), int(a)), "Mdy": lambda: (int(c), _month(a), int(b))}[kind]()
                found.append((m.start(), date(y, mo, d).isoformat()))
            except (TypeError, ValueError):
                pass                                    # not a month name, or not a real day
    return list(dict.fromkeys(iso for _, iso in sorted(found)))


def norm_date(v):
    if is_empty("order_date", v):
        return None
    days = find_dates(v)
    return days[0] if len(days) == 1 else _invalid(_text(v))


# ---------------------------------------------------------------- legal section
def norm_section(v):
    """'Section 26-A' -> '26A'; 'sections 33 and 12' -> '12,33'. Sub-sections are dropped, letters never."""
    if is_empty("legal_section", v):
        return None
    if isinstance(v, (list, tuple)):
        v = ", ".join(map(str, v))
    s = _text(v)
    s = re.sub(r"\(\s*\d+\s+of\s+\d{4}\s*\)|\b\d{4}\b", " ", s)
    s = re.sub(r"sub\W{0,2}sections?\s*(?:\(\s*\w+\s*\)\W*(?:and|or|,)?\s*)+", " ", s, flags=re.I)
    s = re.sub(r"\brules?\s+\d+\s*[A-Z]*", " ", s, flags=re.I)
    s = re.sub(r"(?<=[\dA-Z])(?:\s*\(\s*\w{1,5}\s*\))+", " ", s)
    found = re.findall(r"(?<![\w.])(\d{1,3})(?:-?([A-Za-z]{1,3})|\s*-?\s*([A-Z]))?(?!\w)", s)
    parts = {(int(n), (x or y).upper()) for n, x, y in found}
    return ",".join(f"{n}{x}" for n, x in sorted(parts)) if parts else _invalid(s)


# ---------------------------------------------------------------- action
_ACTION_WORDS = {
    "prohibit": "prohibit prohibits prohibited prohibition ban banned bans", "suspend": "suspend suspends suspended suspension",
    "restrict": "restrict restricts restricted restriction", "revoke": "revoke revokes revoked revocation rescind rescinds rescinded",
    "amend": "amend amends amended amendment", "correct": "correct corrects corrected correction corrigendum",
    "draft": "draft", "none": "none other"}
_ACTION = {w: k for k, ws in _ACTION_WORDS.items() for w in ws.split()}


def norm_action(v):
    if is_empty("action", v):
        return None
    s = _text(v).casefold().strip(" .")
    return _ACTION.get(s) or _invalid(s)


# ---------------------------------------------------------------- drugs
_UNIT = r"(?:mg|mcg|μg|g|gm|kg|ml|iu|i\.u\.|units?|mmol|meq|%)"
_STRENGTH_TAIL = re.compile(
    rf"\s*\(?\s*(\d[\d.,]*\s*{_UNIT}(?:\s*(?:w/w|w/v|v/v))?(?:\s*/\s*\d*[\d.]*\s*(?:ml|mg|g|gm|{_UNIT}))?)\s*\)?\s*$", re.I)


def _join_hyphen(s):
    """'manufac-\\nture' -> 'manufacture', but 'R-\\nSibutramine' keeps its hyphen: a short prefix is part of the name."""
    return re.sub(r"(\w+)[-\u2010]\s*\n\s*(\w)",
                  lambda m: m[1] + ("-" if len(m[1]) <= 2 or m[1].isdigit() else "") + m[2], s)


def _name(s):
    s = _text(_join_hyphen(str(s))).casefold()
    return re.sub(r"\s+", "", s).strip("\"'“”‘’.,;:")


def norm_strength(v):
    if is_empty("strength", v):
        return ""
    s = re.sub(r"\s+", "", _text(v).casefold()).strip(".,;()")
    s = re.sub(r"(?<=\d),(?=\d{2,3}(?!\d))", "", s)

    def number(m):
        try:
            return format(Decimal(m[0]).normalize(), "f")
        except InvalidOperation:
            return m[0]
    return re.sub(r"\d+(?:\.\d+)?", number, s)


def parse_combo(text):
    """drugs.parse_combo when it is there; otherwise split on '+' only."""
    try:
        from rokpatra.drugs import parse_combo as split
    except ImportError:
        return [{"name": p.strip(), "strength": None} for p in str(text).split("+") if p.strip()]
    return split(text)


def norm_ingredients(items):
    """Sorted tuple of (name, strength). Sorted, not a set: 'Nimesulide + Nimesulide + Paracetamol' has three parts."""
    out = []
    for it in items:
        it = it if isinstance(it, dict) else {"name": it}
        name, strength = str(it.get("name") or ""), norm_strength(it.get("strength"))
        if not strength:
            parts = [p for p in re.split(r"\s*(?:\+|&|\band\b|\bwith\b)\s*", _text(_join_hyphen(name)), flags=re.I) if p]
            for p in parts:
                m = _STRENGTH_TAIL.search(p)              # "Paracetamol 325 mg" is a name and a strength
                out.append((_name(p[:m.start()]), norm_strength(m[1])) if m and m.start() else (_name(p), ""))
        else:
            out.append((_name(name), strength))
    return tuple(sorted(out))


def norm_drugs(v):
    if is_empty("drugs", v):
        return None
    out = []
    for d in v if isinstance(v, (list, tuple)) else [v]:
        if is_empty("drugs", d):
            continue
        d = d if isinstance(d, dict) else {"text": d}
        ings = norm_ingredients(d.get("ingredients") or parse_combo(str(d.get("text") or "")))
        out.append(ings if ings and all(n for n, _ in ings) else (_invalid(str(d.get("text") or "?")),))
    return tuple(sorted(out, key=repr))


# ---------------------------------------------------------------- scope
# The published list of wordings that mean the same thing. Anything not listed must match word for word.
_NUM_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen".split())}
_CHILD = r"(?:children|child|infants?|persons?|patients?|paediatric patients)"
_SCOPE_SAME = (
    (rf"\b(?:{_CHILD} )?(?:below|under|less than) (?:the )?(?:age of )?(\d+) (year|month)s?(?: of age| old)?\b", r"<\1\2>"),
    (rf"\b(?:{_CHILD} )?(?:above|over|more than) (?:the )?(?:age of )?(\d+) (year|month)s?(?: of age| old)?\b", r"<over\1\2>"),
    (r"\bfood producing animals?\b", "<foodanimal>"),
    (r"\b(?:human (?:use|beings?|consumption)|humans)\b", "<human>"),
    (r"\b(?:animal use|veterinary use|use in animals?|animals)\b", "<animal>"),
    (r"\bexcept(?:ing)?\b|\bother than\b|\bexcluding\b", "except"),
)
_SCOPE_FILLER = {"a", "an", "the", "for", "in", "of", "its", "and", "use", "formulation", "formulations"}


def norm_scope(v):
    """'for human use in children below 12 years of age' and 'children under twelve years, human use' agree."""
    if is_empty("scope", v):
        return None
    parts = [p for p in str(v).split(";") if p.strip()]
    if len(parts) > 1:                                      # the scope of each drug, so an exception stays with its own drug
        return tuple(sorted({norm_scope(p) for p in parts} - {None}, key=repr))
    s = re.sub(r"[^\w%<>]+", " ", _text(_join_hyphen(str(v))).casefold()).strip()
    s = " ".join(_NUM_WORDS.get(w, w) for w in s.split())
    for pat, tag in _SCOPE_SAME:
        s = re.sub(pat, tag, s)
    head, sep, tail = s.partition("except")                # an exception must stay on its own side
    def side(t):
        words = [w for w in t.split() if w not in _SCOPE_FILLER]
        tags = sorted({w for w in words if w.startswith("<")})
        return tuple(tags + [w for w in words if not w.startswith("<")])
    out = side(head) + (("except",) + side(tail) if sep else ())
    return out or (_invalid(s),)


# ---------------------------------------------------------------- earlier orders
_REF_NO = r"(?<![A-Za-z])(?:G\W{0,3}S\W{0,3}R|S\W{0,3}R\W{0,3}O|S\W{0,3}O)\W*(?:(?:number|no)\W*)?\d{1,5}\s*(?:[(\[]\s*E\s*[)\]])?"


def find_refs(text):
    """Every 'S.O. 756 (E) ... dated the 10th March, 2016' in a text, as {notification_no, date}."""
    s = _text(hindi_to_english_no(str(text)))
    hits, out = list(re.finditer(_REF_NO, s, re.I)), []
    for i, m in enumerate(hits):
        tail = s[m.end(): hits[i + 1].start() if i + 1 < len(hits) else len(s)][:260]
        days = find_dates(tail)
        out.append({"notification_no": m[0].strip(" ,.;"), "date": days[0] if days else None})
    return out


def _ref(x):
    if isinstance(x, dict):
        return norm_no(x.get("notification_no")), norm_date(x.get("date"))
    found = find_refs(x)
    if len(found) == 1:
        return norm_no(found[0]["notification_no"]), norm_date(found[0]["date"])
    return _invalid(_text(x)), None


def norm_acts_on(v):
    if is_empty("acts_on", v):
        return None
    refs = {_ref(x) for x in (v if isinstance(v, (list, tuple)) else [v]) if not is_empty("acts_on", x)}
    return tuple(sorted(refs, key=repr))


# ---------------------------------------------------------------- comparison
NORM = {"notification_no": norm_no, "order_date": norm_date, "publication_date": norm_date, "legal_section": norm_section,
        "action": norm_action, "drugs": norm_drugs, "scope": norm_scope, "acts_on": norm_acts_on}


def norm(field, v):
    return NORM[field](v)


def _as_written(field, v):
    if is_empty(field, v):
        return None
    if field == "drugs" and isinstance(v, list):
        return [(d.get("text"), [(i.get("name"), i.get("strength") or None) if isinstance(i, dict) else i
                                 for i in d.get("ingredients") or []]) if isinstance(d, dict) else d for d in v]
    if field == "acts_on" and isinstance(v, list):
        return [(d.get("notification_no"), d.get("date") or None) if isinstance(d, dict) else d for d in v]
    return v


def equal(field, a, b, strict=False):
    """Same value after normalisation. strict=True asks for the same characters in the same order."""
    if strict:
        return _as_written(field, a) == _as_written(field, b)
    return norm(field, a) == norm(field, b)


def canonical(field, v):
    """The value in the form the contract asks for: ISO dates, '12,33', lower-case action. Printed text is kept as it is."""
    if is_empty(field, v):
        return [] if field in LIST_FIELDS else None
    n = norm(field, v)
    if is_invalid(n):
        return v
    if field in ("order_date", "publication_date", "legal_section", "action"):
        return n
    if field == "notification_no":
        return re.sub(r"^[A-Z]+", lambda m: ".".join(m[0]) + ".", n)
    if field == "acts_on":
        return [{"notification_no": canonical("notification_no", no), "date": day} for no, day in n]
    return v


def ingredient_counts(gold, pred):
    """(shared, in gold, in pred) counts of (name, strength) pairs over the whole drug list, for precision and recall."""
    from collections import Counter
    g, p = (Counter(i for d in (norm_drugs(v) or ()) for i in d) for v in (gold, pred))
    return sum((g & p).values()), sum(g.values()), sum(p.values())


def check_format(field, v):
    """Reasons why a value cannot be right by its form alone. An empty list means the form is fine."""
    if is_empty(field, v):
        return []
    n = norm(field, v)
    if is_invalid(n):
        return [f"{field} is not in a form we can read"]
    if field == "notification_no":
        return ([] if re.match(r"(GSR|SO|SRO) \d+", n) else ["the series (G.S.R. or S.O.) is missing"]) + \
               ([] if n.endswith("(E)") else ['"(E)" is missing'])
    if field in ("order_date", "publication_date"):
        return [] if 1940 <= int(n[:4]) <= 2030 else ["the year is outside 1940 to 2030"]
    if field == "legal_section":
        return [] if all(1 <= int(re.match(r"\d+", p)[0]) <= 38 for p in n.split(",")) else \
            ["no such section in the Drugs and Cosmetics Act"]
    if field == "acts_on":
        out = []
        for no, day in n:
            if no is None or not re.match(r"(GSR|SO|SRO) \d+", no):
                out.append("an earlier order has no full number")
            if day is None or is_invalid(day):
                out.append("an earlier order has no date")
        return list(dict.fromkeys(out))
    return []
