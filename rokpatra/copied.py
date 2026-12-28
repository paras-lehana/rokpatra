"""Hold one answer against the words that reading B copied from the page.

Two readings by the same model can share a mistake, and then they agree. The copied words are something else to look at: an order that
says "except" while both readings give no scope, a list whose numbers jump from 3 to 5, a weekday that does not fit the date. Each
rule returns the detail to show, or None. A rule can only send an answer to a person. It never gives or changes one.
"""
import re
from datetime import date

from rokpatra.normalise import find_refs, is_empty, norm, norm_date, norm_no
from rokpatra.rules import _drug, _listed

BANS = ("prohibit", "suspend", "restrict")
RULES = []                                      # [(code, fields, function(field, value of A, value of B, seen)), ...]
REASONS = {
    "limit_words": "the copied order has words that limit it, and the scope does not show them",
    "only_one_act": "the copied order stops only some of making, selling and sending out, and the scope does not say so",
    "strength_not_placed": "a strength is printed that was not given to an ingredient",
    "list_has_a_gap": "an entry of the copied list seems to be missing",
    "not_copied": "reading A gives words that reading B did not copy",
    "other_words": "the copied order also has words that speak of something else",
    "should_be_there": "an order of this kind has this, and none was read",
    "start_not_copied": "the words that open the order were not copied, so an earlier order may be missing",
    "own_number_given": "where an earlier order belongs, reading A gave the number of this order or of the next one",
    "not_in_the_order": "an earlier order is named on the page, but not in the words that give the order",
    "words_left": "the copied order has words that neither the drugs nor the scope show",
    "scope_of_some": "the limit was printed with some entries of the list only",
    "one_or_two": "the order speaks of drugs and one combination was read, so these may be separate drugs",
    "order_not_seen": "the copied words hold no order, so it may stand on another page",
    "line_left_out": "a line of the copied order is partly in Hindi and was not used",
    "number_left_out": "the copied words name another order that was not given",
    "ocr_shows_more": "ordinary OCR of the same pages shows something that was not read",
    "weekday_differs": "the weekday printed on the page does not fit the date",
    "days_apart": "the order and its publication are more than 60 days apart",
}


class Seen:
    """What the two readings of one document show: .order is the operative part as copied, .orders is that part after "hereby". .page is
    the text of ordinary OCR on the same pages, where there is one."""

    def __init__(self, a, b, order, page=None):
        self.a, self.b, self.order, self.page = a or {}, b or {}, order, page or ""
        self.enacts = bool(_HEREBY.search(order))
        self.text = (self.b.get("_meta") or {}).get("text", "")
        start = re.search(r"\bhereby\b", order, re.I) or re.search(r"\bCentral\s+Government\b", order)
        self.orders = order[start.end():] if start else order
        self.actions = {norm("action", x.get("action")) for x in (self.a, self.b)}
        self.weekday = re.search(r"\b(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)DAY\b", self.text[:300], re.I)


_HEREBY = re.compile(r"\bhere-?\s?by\b", re.I)
_IN_FORCE = re.compile(r"(?:\d[.)]\s+)?\bThis\s+(?:notification|order)\s+shall\s+come\b", re.I)       # the closing sentence of nearly every order


def rule(code, *fields):
    return lambda fn: RULES.append((code, fields, fn)) or fn


def objections(field, a, b, seen):
    """[(code, detail), ...] for one field. Without copied words there is nothing to hold it against, and other checks say so."""
    if not seen.text:
        return []
    found = [(code, fn(field, a, b, seen)) for code, fields, fn in RULES if field in fields]
    return [(code, detail) for code, detail in found if detail]


def _nothing(field, a, b):
    return is_empty(field, a) and is_empty(field, b)


def _day(value):
    d = norm_date(value)
    return date.fromisoformat(d) if d and not d.startswith("invalid") else None


# ---------------------------------------------------------------- scope
_LIMIT = re.compile(r"\bexcept|\bother than\b|\bexport|\bimport|\bretail|\bsubject to\b|\bprovided\b|\bunless\b|\bonly\b|\bnothing (?:in|contained)|"
                    r"\bshall not apply\b|\bcondition|\bwarning|\bchildren\b|\bpregnan|\bbelow\b|\babove\b|\bexceed|\bmore than\b|\bless than\b|\bpaediatric|"
                    r"\banimals?\b|\bhuman\b|\bveterinary\b|\btill\b|\buntil\b|\bperiod of\b", re.I)


@rule("limit_words", "scope")
def _limit_words(field, a, b, seen):
    if seen.actions <= {"draft", "none"}:                       # nothing is stopped yet, so there is nothing to limit
        return None
    if "restrict" in seen.actions and not is_empty(field, a) and _SECOND.search(re.split(r"\bconditions?\b", seen.orders, maxsplit=1, flags=re.I)[-1]) and not _SECOND.search(str(a)):
        return "a second condition"
    order = re.sub(r"\(\d+ of \d{4}\)|\bexpiry of (?:a|the) period of [\w ()]{1,30}?days\b|\b(?:specified|mentioned) (?:above|below)\b", " ", seen.orders)
    strengths = [i.get("strength") for x in (seen.a, seen.b) for d in x.get("drugs") or [] for i in d["ingredients"]]
    have = " ".join(str(v) for v in (a, b, *strengths) if v).lower()
    words = dict.fromkeys(w.lower() for w in _LIMIT.findall(order))
    if re.search(r"\bmanufactur", order, re.I):                 # "import, manufacture and sale" stops everything, so it limits nothing
        words.pop("import", None)
    if "restrict" in seen.actions and not is_empty(field, a):    # "subject to the condition that ...": the scope is what follows
        words.pop("subject to", None), words.pop("condition", None)
    return ", ".join(w for w in words if w not in have)


_SECOND = re.compile(r"(?<!\w)\(?(?:ii|2|b)[.)]\s*\w")
_EVERY_BAN_SAYS = set("""the and for with from its their this that these those shall under all any said following above drug drugs immediate effect public interest import manufacture
manufactured manufacturing sale sell sold distribution distribute distributed fix fixed fixes dose dosage combination combinations fdc fdcs combikit combi kit formulation formulations
namely country hereby central government prohibit prohibits prohibited suspend suspends restrict restricts direct directs make makes further amendment amendments
notification india ministry health family welfare department number numbers dated table appended after serial entry entries relating thereto inserted added substituted
published gazette extraordinary part section sub vide order into force date come official per nos human use subject conditions condition
january february march april june july august september october november december""".split())
_A_PART = re.compile(r"\bso\s+far\s+as\b|\bto\s+the\s+extent\b|\brelates?\s+to\b|\bserial\s+(?:number|no)\b|\bentry\b|\bentries\b|\bin\s+respect\s+of\b", re.I)
_other_words_in = lambda text: [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _EVERY_BAN_SAYS]
_named = lambda drugs: " ".join(f"{i.get('name')} {i.get('strength') or ''}" for d in drugs or [] for i in d["ingredients"])


@rule("words_left", "scope", "drugs")
def _words_left(field, a, b, seen):
    """A ban says what it stops in a few fixed words. Every other word belongs to a drug or limits the order, so the answer has to hold it."""
    if not seen.enacts or not seen.actions & {*BANS, "revoke"}:
        return None
    order, drugs = _IN_FORCE.split(seen.orders)[0].replace("NOT ON PAGE", " "), seen.a.get("drugs") or []
    if "revoke" in seen.actions:                                # which part of the earlier order is lifted
        found = _A_PART.search(order)
        return found and field == "scope" and _nothing(field, a, b) and found[0]
    if field == "scope" and re.search(r"\beffect\s+from\s+(?!the\s+date)", order, re.I):
        return "it does not start at once"
    if field == "drugs":                                        # only the words beside a plus sign: a drug printed twice, once otherwise
        order = " ".join(re.findall(r"[^\W\d_]{4,}(?=\s*\+)|(?<=\+ )[^\W\d_]{4,}|(?<=\+)[^\W\d_]{4,}", order))
    have = set(_other_words_in(f"{seen.a.get('scope') or ''} {seen.b.get('scope') or ''} {_named(drugs)} {' '.join(str(d.get('text') or '') for d in drugs)}"))
    return ", ".join(dict.fromkeys(w for w in _other_words_in(order) if w not in have))


@rule("scope_of_some", "scope")
def _scope_of_some(field, a, b, seen):
    """The scope is one field for the whole order. A limit printed with some entries only is wrong for the others."""
    limits = [] if _nothing(field, a, b) else [bool(_drug(i)[1]) for i in _listed(seen.orders) if re.search(r"[A-Za-z]{3}", i)]
    return f"{sum(limits)} of {len(limits)} entries" if any(limits) and not all(limits) else None


@rule("only_one_act", "scope")
def _only_one_act(field, a, b, seen):
    order = re.sub(r"\bmanufacture\s+for\s+sale\b", "manufacture", seen.orders, flags=re.I)
    made, sold = re.search(r"\bmanufactur\w*", order, re.I), re.search(r"\bsale\b|\bsold\b|\bdistribut\w*", order, re.I)
    if _nothing(field, a, b) and seen.actions & set(BANS) and bool(made) != bool(sold):
        return (made or sold)[0].lower()


# ---------------------------------------------------------------- drugs
_AMOUNT = re.compile(r"\d[\d.,]*\s*(?:%|mg|mcg|µg|μg|gm|g|ml|i\.?u\.?|units?)(?![a-z])|\d+\s*:\s*\d+", re.I)
_RANGE = re.compile(r"\b(?:not (?:more|less) than|between)\b|\d\s*\w* to \d", re.I)
_NO_NAME = re.compile(r"(?:^|\s)\d{1,2}[.)]\s+(?:(?:the|said|following|above)\s+)*drugs?\s*(?:[,.;]|\d|$)", re.I)
_ANNOUNCED = re.compile(r"\bfollowing\b[^.;]{0,80}?\b(?:drugs?|entry|entries|items?|formulations?|combinations?)\b.{0,250}?\bnamely\b", re.I)
_A_DRUG = re.compile(r"\b(?:the|said)\s+drug\b(?!s?\s+(?:and|rules|technical))", re.I)
_words = lambda text: re.findall(r"[a-z]{3,}|\d+", text.lower())
_tight = lambda text: re.sub(r"[\s,]", "", text).lower()


@rule("strength_not_placed", "drugs")
def _strength_not_placed(field, a, b, seen):
    for drug in [*(a or []), *(b or [])]:
        text, placed = str(drug.get("text") or ""), _tight(" ".join(str(i.get("strength") or "") for i in drug["ingredients"]))
        for amount in _AMOUNT.findall(text):
            if _tight(amount) not in placed:
                return amount
        if found := _RANGE.search(text):
            return found[0]


_FORMS = {"containing", "preparation", "preparations", "tablet", "tablets", "capsule", "capsules"}
_NOT_A_NAME = re.compile(r"^\d+\s+\w+\s+of\b|\b(?:or|for|in|as|when|which|whichever|licensed|claiming|under|manufactured|specified)\b", re.I)


@rule("words_left", "drugs", "scope")
def _printed_words_left(field, a, b, seen):
    """When reading A leaves the ingredients out, the same code splits the printed name for both readings, and then a wrong split agrees."""
    scope = f"{seen.a.get('scope') or ''} {seen.b.get('scope') or ''}"
    for d in [*(seen.a.get("drugs") or []), *(seen.b.get("drugs") or [])]:
        have = _FORMS | set(_other_words_in(f"{scope} {_named([d])}"))
        if left := [w for w in _other_words_in(str(d.get("text") or "")) if w not in have]:
            return ", ".join(dict.fromkeys(left))
    for i in [i for d in seen.a.get("drugs") or [] for i in d["ingredients"]]:
        if found := _NOT_A_NAME.search(re.sub(r"\([^)]*\)", " ", str(i.get("name")))):
            return found[0]


@rule("one_or_two", "drugs")
def _one_or_two(field, a, b, seen):
    for d in a or []:
        text = str(d.get("text") or "")
        if len(d["ingredients"]) > 1 and not re.search(r"\+|&|\bwith\b", text, re.I) and not re.search(r"combi|\bFDC|\bfix|\bkit\b", f"{text} {seen.orders}", re.I):
            return text


_COUNT = "one two three four five six seven eight nine ten eleven twelve".split()
_MARKS = ((r"(?:^|[\s\"“(])(\d{1,3})[.)]\s+[\"“]?[A-Z]", None), (r"(?:^|\s)\(?([a-h])\)\s+[A-Z]", "a b c d e f g h".split()),
          (r"(?:^|\s)\(?([ivx]{1,5})\)\s+[A-Z]", "i ii iii iv v vi vii viii ix x xi xii".split()))


@rule("list_has_a_gap", "drugs")
def _list_not_whole(field, a, b, seen):
    if not seen.actions & set(BANS):
        return None
    order = _IN_FORCE.split(seen.orders)[0].rstrip()
    if re.search(r"(?:,|;|\band|\bor|\+|\bwith)$", order) or re.search(r"\.{3}|…|_{2,}", order):
        return "it ends in the middle"
    listed = re.split(r"\bnamely\b", order, flags=re.I)[-1]
    for pattern, names in _MARKS:
        marks = re.findall(pattern, listed)
        if names and len(marks) > 1 and marks != names[:len(marks)] or not names and marks and [int(m) for m in marks] != list(range(int(marks[0]), int(marks[0]) + len(marks))):
            return "numbers " + ", ".join(marks)
        if marks and not names:
            after = re.search(r"\bafter\s+(?:serial\s+(?:numbers?|no\.?)|s\W{0,2}l?\W{0,2}\s?no\.?)\s*(\d+)", order, re.I)
            if after and int(marks[0]) != int(after[1]) + 1 or int(marks[0]) != 1 and not re.search(r"insert|added|substitut", order, re.I):
                return f"it starts at {marks[0]}"
    many = re.search(rf"\bfollowing\s+({'|'.join(_COUNT[1:])})\s+(?:drugs|items|combinations|fixed)", order, re.I)
    return many and len(a or []) != _COUNT.index(many[1].lower()) + 1 and many[0]


@rule("line_left_out", "scope", "drugs", "action", "acts_on")
def _line_left_out(field, a, b, seen):
    cut = (seen.b.get("_meta") or {}).get("hindi_lines")
    return cut and cut[0][:60]


@rule("list_has_a_gap", "drugs")
def _list_has_a_gap(field, a, b, seen):
    if _NO_NAME.search(seen.order):
        return "an entry without a name"
    if _nothing(field, a, b) and (_A_DRUG.search(seen.orders) or _ANNOUNCED.search(seen.orders)):
        return "it speaks of an entry, and none was read"
    listed = re.split(r"\bnamely\b", seen.orders, flags=re.I)[-1]
    numbers = [int(n) for n in re.findall(r"(?:^|[\s\"“])(\d{1,3})[.)]\s+[A-Z]", listed)]
    if len(numbers) > 1 and numbers != list(range(numbers[0], numbers[0] + len(numbers))):
        return "numbers " + ", ".join(map(str, numbers))


@rule("not_copied", "drugs")
def _not_copied(field, a, b, seen):
    copied = set(_words(seen.text))
    return ", ".join(dict.fromkeys(w for d in a or [] for w in _words(str(d.get("text") or "")) if w not in copied))


# ---------------------------------------------------------------- action and earlier orders
_AFTERWARDS = re.compile(r"\b(?:stayed|quashed|set aside|abeyance|rescinded|withdrawn|proposes?|proposed|objections?|press (?:release|note)|no order in force)\b|"
                         r"\bread\s+[\"“]", re.I)
_CHANGES_A_LIST = re.compile(r"\b(?:omit(?:s|ted)?|delete[sd]?|insert(?:s|ed)|add(?:s|ed))\b", re.I)
_REPLACES = re.compile(r"\bin\s+(?:partial\s+)?(?:supersession|modification)\s+of\b", re.I)


@rule("other_words", "action")
def _other_words(field, a, b, seen):
    action = norm(field, a)                                     # adding a drug to a list of bans is a ban, taking one out lifts it
    found = _AFTERWARDS.search(seen.orders) if action in BANS else _CHANGES_A_LIST.search(seen.orders) if action == "amend" else None
    return found and found[0]


_VERBS_OF = {"prohibit": r"prohibit|direct|make|ban", "suspend": r"suspend|direct", "restrict": r"restrict|direct|regulat|make", "revoke": r"rescind|revok|withdraw|cancel|lift|make",
             "amend": r"make|amend"}


@rule("other_words", "action")
def _other_verb(field, a, b, seen):
    """The word after "hereby" says what the order does."""
    action, first = norm(field, a), re.search(_HEREBY.pattern + r"[\s,]*(?:(?:further|also|in\s+the\s+public\s+interest)[\s,]+)*(\w+)", seen.order, re.I)
    if action in _VERBS_OF and first and not re.match(_VERBS_OF[action], first[1], re.I):
        return f"hereby {first[1]}"
    found = re.search(r"\b(?:after|for)\s+the\s+(?:words?|figures?|letters?)\b|\bdraft\b", seen.order, re.I) if action in BANS else \
        re.search(r"\b(?:and|but)\s+(?:hereby\s+)?(?:prohibits?|suspends?|restricts?)\b", seen.orders, re.I) if action == "revoke" else None
    return found and found[0]


@rule("order_not_seen", "action", "legal_section", "drugs", "scope")
def _order_not_seen(field, a, b, seen):
    """"Nothing is stopped" and "no scope" are answers only when the order itself was seen, and not when a page ends in its reasons."""
    nothing = norm(field, a) == "none" if field == "action" else _nothing(field, a, b)
    return "no “hereby”" if nothing and not seen.enacts and not (field == "legal_section" and "correct" in seen.actions) else None


@rule("should_be_there", "scope", "drugs", "acts_on")
def _should_be_there(field, a, b, seen):
    if not _nothing(field, a, b):
        return None
    if field == "scope" and "restrict" in seen.actions:
        return "a restriction has conditions"
    if field == "acts_on" and seen.actions & {"revoke", "amend", "correct"}:
        return "it changes an earlier order"
    if field == "acts_on" and _REPLACES.search(seen.order):
        return "it takes the place of an earlier order"
    if field != "acts_on" and seen.actions & set(BANS) and re.search(r"[:：]\s*[-–—]*\s*$", seen.order):
        return "the copy stops before the list"


@rule("start_not_copied", "acts_on")
def _start_not_copied(field, a, b, seen):
    if _nothing(field, a, b) and seen.order and seen.actions != {"draft"}:
        return next((f"no “{word}”" for word in ("therefore", "hereby") if word not in re.sub(r"\s", "", seen.order).lower()), None)


_NAMES_AN_ORDER = re.compile(r"su\w{0,3}ersession|supersed|modification\s+of|partial|amend|rescind|corrigendum", re.I)


@rule("own_number_given", "acts_on")
def _own_number_given(field, a, b, seen):
    if _HEREBY.search(seen.page) and not _NAMES_AN_ORDER.search(seen.page):      # ordinary OCR saw the order, and it speaks of no other one
        return None
    return "it was taken out" if _nothing(field, a, b) and (seen.a.get("_meta") or {}).get("emptied") else None


@rule("not_in_the_order", "acts_on")
def _not_in_the_order(field, a, b, seen):
    """Rules that name their own draft do not act on it. Orders do act on what they name in the opening words, also when those were not copied."""
    if seen.actions & {"none", "draft"} and not is_empty(field, a) and seen.order:
        copied = {norm_no(r["notification_no"]) for r in find_refs(seen.order)}
        return ", ".join(str(r.get("notification_no")) for r in a if norm_no(r.get("notification_no")) not in copied)


@rule("number_left_out", "acts_on")
def _number_left_out(field, a, b, seen):
    """In "S.O. 756(E), 757(E) and 758(E)" only the first number has its series, and both readings may keep just that one."""
    number = lambda v: (re.search(r"\d+", str(v)) or [""])[0]
    given, words = {number(seen.a.get("notification_no")), *(number(r.get("notification_no")) for r in a or [])}, f"{seen.order} {(seen.b.get('_meta') or {}).get('part4') or ''}"
    left = [n for n in re.findall(r"(\d{1,5})\s*\(\s*E\s*\)", words) if n not in given]
    if not left and re.search(r"\(\s*E\s*\)\s*(?:to|[-–—])\s*(?:G\W{0,3}S\W{0,3}R|S\W{0,3}O|\d)", words):
        return "a range of numbers"
    return ", ".join(dict.fromkeys(left))


# ---------------------------------------------------------------- ordinary OCR of the same pages
@rule("ocr_shows_more", "acts_on", "action", "publication_date", "notification_no")
def _ocr_shows_more(field, a, b, seen):
    """OCR may misread a letter, but it does not skip a sentence. It gives no answers, and what it shows can only hold one back."""
    if not seen.page:
        return None
    if field == "notification_no":
        shown, own = re.findall(r"(\d{1,5})\s*[(\[]\s*E", seen.page), re.search(r"\d+", str(a))
        hindi = ((seen.b.get("_meta") or {}).get("hindi") or {}).get("notification_no")
        return ", ".join(dict.fromkeys(shown)) if shown and own and own[0] not in shown and is_empty(field, hindi) else None
    if field == "acts_on" and not _nothing(field, a, b):        # one digit more or less makes it another order
        printed, given = set(re.findall(r"\d+", seen.page)), re.findall(r"\d+(?=\s*\()", " ".join(str(r.get("notification_no")) for r in a))
        return ", ".join(f"not {n}" for n in given if n not in printed)
    found = _REPLACES.search(seen.page) if field == "acts_on" and _nothing(field, a, b) and seen.actions != {"none"} else \
        re.search(r"\bdraft\s+(?:of|notification|order|rules)\b|\bobjections?\s+(?:and|or)\s+suggestions?\b", seen.page, re.I) if field == "action" and norm(field, a) in BANS else \
        re.search(r"\bNEW\s+DELHI\W{0,3}(?:MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)DAY\b", seen.page) if field == "publication_date" and _nothing(field, a, b) else None
    return found and found[0]


# ---------------------------------------------------------------- dates
@rule("weekday_differs", "publication_date", "order_date")
def _weekday_differs(field, a, b, seen):
    day = _day(seen.a.get("publication_date"))
    if day and seen.weekday and not is_empty(field, a) and day.strftime("%A").upper() != seen.weekday[0].upper():
        return f"{day} was no {seen.weekday[0].capitalize()}"


@rule("days_apart", "order_date", "publication_date")
def _days_apart(field, a, b, seen):
    ordered, published = _day(seen.a.get("order_date")), _day(seen.a.get("publication_date"))
    return f"{(published - ordered).days} days" if ordered and published and (published - ordered).days > 60 else None
