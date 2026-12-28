"""Hold one answer against the words that reading B copied from the page.

Two readings by the same model can share a mistake, and then they agree. The copied words are something else to look at: an order that
says "except" while both readings give no scope, a list whose numbers jump from 3 to 5, a weekday that does not fit the date. Each
rule returns the detail to show, or None. A rule can only send an answer to a person. It never gives or changes one.
"""
import re
from datetime import date

from rokpatra.normalise import find_refs, is_empty, norm, norm_date, norm_no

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
    "weekday_differs": "the weekday printed on the page does not fit the date",
    "days_apart": "the order and its publication are more than 60 days apart",
}


class Seen:
    """What the two readings of one document show: .order is the operative part as copied, .orders is that part after "hereby"."""

    def __init__(self, a, b, order):
        self.a, self.b, self.order = a or {}, b or {}, order
        self.text = (self.b.get("_meta") or {}).get("text", "")
        start = re.search(r"\bhereby\b", order, re.I) or re.search(r"\bCentral\s+Government\b", order)
        self.orders = order[start.end():] if start else order
        self.actions = {norm("action", x.get("action")) for x in (self.a, self.b)}
        self.weekday = re.search(r"\b(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)DAY\b", self.text[:300], re.I)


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
    order = re.sub(r"\(\d+ of \d{4}\)", " ", seen.orders)
    strengths = [i.get("strength") for x in (seen.a, seen.b) for d in x.get("drugs") or [] for i in d["ingredients"]]
    have = " ".join(str(v) for v in (a, b, *strengths) if v).lower()
    words = dict.fromkeys(w.lower() for w in _LIMIT.findall(order))
    if re.search(r"\bmanufactur", order, re.I):                 # "import, manufacture and sale" stops everything, so it limits nothing
        words.pop("import", None)
    if "restrict" in seen.actions and not is_empty(field, a):    # "subject to the condition that ...": the scope is what follows
        words.pop("subject to", None), words.pop("condition", None)
    return ", ".join(w for w in words if w not in have)


@rule("only_one_act", "scope")
def _only_one_act(field, a, b, seen):
    order = re.sub(r"\bmanufacture\s+for\s+sale\b", "manufacture", seen.orders, flags=re.I)
    made, sold = re.search(r"\bmanufactur\w*", order, re.I), re.search(r"\bsale\b|\bsold\b|\bdistribut\w*", order, re.I)
    if _nothing(field, a, b) and seen.actions & set(BANS) and bool(made) != bool(sold):
        return (made or sold)[0].lower()


# ---------------------------------------------------------------- drugs
_AMOUNT = re.compile(r"\d[\d.,]*\s*(?:%|mg|mcg|µg|μg|gm|g|ml|iu|units?)(?![a-z])", re.I)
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


@rule("own_number_given", "acts_on")
def _own_number_given(field, a, b, seen):
    return "it was taken out" if _nothing(field, a, b) and (seen.a.get("_meta") or {}).get("emptied") else None


@rule("not_in_the_order", "acts_on")
def _not_in_the_order(field, a, b, seen):
    """Rules that name their own draft do not act on it. Orders do act on what they name in the opening words, also when those were not copied."""
    if seen.actions & {"none", "draft"} and not is_empty(field, a) and seen.order:
        copied = {norm_no(r["notification_no"]) for r in find_refs(seen.order)}
        return ", ".join(str(r.get("notification_no")) for r in a if norm_no(r.get("notification_no")) not in copied)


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
