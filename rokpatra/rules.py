"""Read the 8 fields out of the English text of one order with plain rules.

Used for Patram reading B, for baseline B0 (PDF text layer) and for baseline B1 (OCR text). One implementation for all three.
Written and tuned only on the dev documents of data/docset.json and on batch orders that are not in the docset.
"""
import re

from .drugs import clean, parse_combo, split_form, strip_lead

FIELDS = ("notification_no", "order_date", "publication_date", "legal_section", "action", "drugs", "scope", "acts_on")
MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
_MON = r"(?:jan(?:uary)?|feb(?:r?uary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_P = r"[.,\"'’\s]{0,3}"                       # a full stop as printed, or what OCR makes of it
NO_RE = re.compile(rf"\b(?P<s>G{_P}S{_P}R|S{_P}R{_P}O|S{_P}[O0]){_P}(?:number|No\.?)?\s*(?P<n>\d{{1,5}})\s*(?P<e>\(\s*E\s*\))?", re.I)
_DAY = r"(?P<d>[\dIliO]\s?[\dIliO]?)\s*(?:st|nd|rd|th)?\s*,?\s*(?:day\s+of\s+|of\s+|the\s+)?"
DATE_RE = re.compile(rf"{_DAY}(?P<m>{_MON})\b\s*,?\.?\s*(?P<y>\d{{4}})", re.I)
DATE_NUM = re.compile(r"\b(?P<d>\d{1,2})[./-](?P<m>\d{1,2})[./-](?P<y>\d{4})\b")
HEAD_RE = re.compile(rf"\bN[eo]\w{{1,2}}\s+Delhi\W{{0,3}}(?:the\s+)?(?:dated?\s+(?:the\s+)?)?(?=(?i:{_DAY}{_MON}))")
MAST_RE = re.compile(rf"NEW\s+DELHI\s*[,.]?\s*[A-Z]{{3,7}}DAY\s*[,.]?\s*(?P<m>{_MON})\s*(?P<d>[\dIliO]{{1,2}})\s*[,.]?\s*(?P<y>[\dO]{{4}})", re.I)
HINDI_NO = re.compile(r"(?:का\s*\.?\s*आ|का\s*\.?\s*(?:नि|िन))\s*\.?\s*(?:सं\.?\s*)?(\d{1,5})\s*\(\s*अ\s*\)\s*\.?\s*[—–-]")
END_RE = re.compile(r"\[\s*F\s*\.?\s*N[o0]|\bFoot\s*-?\s*note\s*:|\bNote\s*[:.]", re.I)
_RUNHEAD = re.compile(r"(?:\d{1,4}\s+)?THE\s+GAZETTE\s+OF\s+INDIA\s*:\s*EXTRAORDINARY\s*\[?\s*P[Aa][Rr][Tt]\s+II[^\]\n]{0,25}\]?|"
                      r"[^\n]*jkti=k[^\n]*|\[[^\]\n]{0,30}3\s*\(i{1,2}\)\s*\][^\n]*(?:असाधारण|अस)[^\n]*")


# ---- small readers ------------------------------------------------------------------------------------------------

def iso(m):
    mon = m["m"].lower()
    month = int(mon) if mon.isdigit() else next(i for k, i in MONTHS.items() if k.startswith(mon[:3]))
    day = int(re.sub(r"\s", "", re.sub(r"[IilLıİ]", "1", m["d"].replace("O", "0").replace("o", "0"))))
    return f"{int(m['y'].replace('O', '0').replace('o', '0')):04d}-{month:02d}-{day:02d}" if 1 <= month <= 12 and 1 <= day <= 31 else None


def find_date(text, pos=0, end=None):
    end = len(text) if end is None else end
    hits = [m for m in (DATE_RE.search(text, pos, end), DATE_NUM.search(text, pos, end)) if m]
    return iso(min(hits, key=lambda m: m.start())) if hits else None


def fmt_no(m):
    series = re.sub(r"[^A-Z]", "", m["s"].upper().replace("0", "O"))
    return f"{'.'.join(series)}. {int(m['n'])}{'(E)' if m['e'] else ''}"


def strip_running_heads(text):
    return _RUNHEAD.sub(" ", text)


# ---- splitting a gazette into its orders ---------------------------------------------------------------------------

def _header(text, pos=0):
    """The next 'New Delhi, the <date>' line that is followed closely by a notification number."""
    for h in HEAD_RE.finditer(text, pos):
        d = DATE_RE.match(text, h.end())
        if not d:
            continue
        n = next((x for x in NO_RE.finditer(text, d.end(), min(len(text), d.end() + 90)) if x["e"]), None)
        if n:
            return h.start(), d, n
    return None


def split_orders(pages, first_page=1):
    """pages: list of page texts. Returns the English half of each order with its number, date, page numbers and Hindi number."""
    text, starts = "", []
    for p in pages:
        starts.append(len(text))
        text += p.replace("\r", "") + "\n"
    heads, pos = [], 0
    while (h := _header(text, pos)):
        heads.append(h)
        pos = h[2].end()
    page_of = lambda i: first_page + sum(1 for s in starts if s <= i) - 1
    orders, prev_end = [], 0
    for k, (start, d, n) in enumerate(heads):
        limit = heads[k + 1][0] if k + 1 < len(heads) else len(text)
        e = END_RE.search(text, n.end(), limit)
        end = limit
        if e:                                   # keep the file number, the signature line and a footnote if there is one
            nl = text.find("\n", text.find("\n", e.end()) + 1)
            end = min(limit, nl if nl > 0 else limit)
            note = re.compile(r"(?:Foot\s*-?\s*)?Note\s*:?", re.I).match(text[end:limit].lstrip())
            if note:
                end = limit
        hindi = HINDI_NO.findall(text, prev_end, start)
        orders.append({"no": fmt_no(n), "date": iso(d), "text": text[start:end], "pages": list(range(page_of(start), page_of(end - 1) + 1)),
                       "hindi_no": int(hindi[0]) if hindi else None})
        prev_end = end
    return orders


# ---- fields ----------------------------------------------------------------------------------------------------------

def _operative(text):
    """From 'Now, therefore' (or the sentence with 'hereby') to the file number."""
    k = re.search(r"\bNow\s*,?\s*there\s*fore\b", text, re.I)
    start = k.start() if k else 0
    e = END_RE.search(text, start + 1)
    return text[start:e.start() if e else len(text)], bool(k)


def _section(text):
    for m in re.finditer(r"(?:powers?\s+conf\W?erred\s+(?:by|under)|in\s+pursuance\s+of|under\s+the\s+provisions\s+of)\s+(.{3,220}?)\s+of\s+the\s+(?:said\s+)?(?:Drugs|Act)", text, re.I):
        if re.search(r"section", m[1], re.I):
            span = re.sub(r"sub\s*-?\s*sections?\s*\(?\s*\w+\s*\)?|clauses?\s*\(\w+\)|\(\s*\w{1,4}\s*\)", " ", m[1], flags=re.I)
            found = {a + (b or "") for a, b in re.findall(r"\b(\d{1,2})\s?-?\s?([A-Z]{1,2})?\b", span)}
            if found:
                return found
    return set()


def _sections(op, text):
    found = _section(op) or _section(text)
    if not found:
        found = {re.sub(r"\s", "", x) for x in re.findall(r"\bunder\s+section\s+(10\s?A|26\s?A|26\s?B)\b", text, re.I)}
    return ",".join(sorted(found, key=lambda s: (int(re.match(r"\d+", s)[0]), s))) or None


_VERBS = [("suspend", "suspends?"), ("revoke", "(?:rescind|revoke|withdraw|cancel|lift)s?"), ("prohibit", "prohibits?"), ("restrict", "restricts?"),
          ("make", "makes?"), ("direct", "directs?|regulates?"),
          ("other", r"(?:re)?constitutes?|appoints?|authori[sz]es?|specif(?:y|ies)|notif(?:y|ies)|nominates?|declares?|establish(?:es)?|fix(?:es)?")]


def _action(op, has_now, text):
    """Returns (action, position in op just after the operative verb)."""
    head = text[:400]
    if re.search(r"\bCORRIGEND(?:UM|A)\b", head) or (not re.search(r"hereby", text, re.I) and re.search(r"\bfor\b.{1,200}\bread\b", op, re.I)):
        return "correct", 0
    if not has_now and re.search(r"draft\s+(?:of\s+(?:certain\s+|the\s+)?)?(?:rules?|notification)", text, re.I) and re.search(
            r"hereby\s+published|proposes?\s+to|objections?\s+(?:and|or)\s+suggestions?", text, re.I):
        return "draft", 0
    for h in re.finditer(r"\bhereby\b", op, re.I):
        win = op[h.end():h.end() + 260]
        hits = [(m.start(), m.end(), a) for a, p in _VERBS for m in [re.search(rf"\b(?:{p})\b", win, re.I)] if m]
        if re.match(r"\s*published", win, re.I) and re.search(r"draft", text, re.I):
            return "draft", h.end()
        if not hits:
            continue
        _, end, verb = min(hits)
        pos, rest = h.end() + end, win[end:]
        if verb == "other":
            return "none", pos
        if verb == "direct":
            verb = "prohibit" if re.search(r"shall\s+not\s+be\s+(?:manufactured|imported|sold)", rest, re.I) else "restrict"
        if verb == "make":
            tail = op[h.end():]
            if re.search(r"following\s+(?:further\s+)?(?:rules|amendments?)\s+(?:further\s+)?(?:to\s+amend|in|to)\s+the\s+Drugs", tail[:200], re.I):
                return "none", pos
            base = NO_RE.search(tail)
            ins = re.search(r"shall\s+be\s+(inserted|added|substituted|omitted|deleted)", tail, re.I)
            main_list = bool(base and base["n"] in ("577", "578"))
            verb = "prohibit" if main_list and ins and ins[1].lower() in ("inserted", "added") else "amend"
        return verb, pos
    if not re.search(r"\bhereby\b", op, re.I):         # a copied reading sometimes loses "the Central Government hereby"
        for m in _POWERS_THEN_VERB.finditer(op):
            order = re.split(r"\bvide\b", op[m.end():], flags=re.I)[0]      # "prohibits ... vide S.O. ..." tells of an earlier order
            if has_now or re.search(r"\bwith\s+immediate\s+effect\b", order, re.I):
                return next(a for a, p in _VERBS if re.fullmatch(p, m[1], re.I)), m.end()
    return "none", 0


# The verb must follow the powers at once: "in exercise of the powers ... of the Act, no order that prohibits ..." is not an order.
_POWERS_THEN_VERB = re.compile(r"\bin\s+exercise\s+of\b(?:(?!\bin\s+exercise\s+of\b).){10,250}?(?:Government|\(\s*23\s+of\s+1940\s*\)|\bAct(?:\s*,?\s*1940)?)\s*,?\s*"
                               r"\b(suspends?|rescinds?|revokes?|prohibits?|restricts?)\b", re.I)
_STOP = re.compile(r"\s*,?\s*(?:\b(?:with|having)\s+immediate\s+effect|\bsubject\s+to\b|\bvide\b|\bin\s+the\s+country\b|\b(?:is|are|was|were|has|have|had|may|should|which)\b|"
                   r"\bshall\b|\bpublished\b|\bwith\s+effect\s+from\b|\bin\s+the\s+public\s+interest\b|\bThis\s+notification\b|;|:\s*-|:—|\.\s*$|\.\s+(?-i:[A-Z][a-z]+\s+[a-z]))", re.I)
_USE = re.compile(r"\s*,?\s*\b(?:for|in)\s+(?:(?:human|animal|veterinary|internal|external|topical|systemic|any|all|use|food|the\s+treatment|treatment|children|"
                  r"women|infants?|manufactur|import|export|a(?:ny)?\s+food)\b).*$", re.I)
_QUOTED = re.compile(r'"\s*(?:\(?\d{1,3}[\s.)]+)?(.{3,400}?)\s*(?:"|$)')
_ITEM = re.compile(r"(?:(?<=\s)|^)\(?(?:\d{1,2}|[ivx]{1,5}|[a-h])\s?[.)]\s+(?=[A-Za-z(])")
_FORMULATION = re.compile(r"\s*(?:,|\band)?\s*(?:all\s+|any\s+)?(?:its|their|of\s+its|the)?\s*(?:all\s+)?(?:drug\s+)?formulations?\b.*$", re.I)


def _drug(raw):
    """One printed item -> ({text, ingredients}, use phrase)"""
    raw = clean(raw).strip(" .,;:-\"'")
    raw = re.sub(r"\s*(?:,|;)?\s*\band$", "", raw).strip(" .,;:-\"'")
    stop = _STOP.search(raw)
    raw = raw[:stop.start()] if stop else raw
    use, exc, dose = _USE.search(raw), re.search(r"\s*,?\s*\bexcept(?:ing)?\b.*$", raw, re.I), re.search(r"\s*,?\s*\bin\s+(?:the\s+)?(?:[\w-]+\s+){1,4}forms?\b.*$", raw, re.I)
    cut = min([m.start() for m in (use, exc, dose) if m], default=len(raw))
    scope = raw[cut:].strip(" ,.;\"")
    text = strip_lead(raw[:cut].strip(" .,;:\"'"))
    inner = re.match(r"(?:(?:all|any|the)\s+)?(?P<form>(?:(?!and\s)(?-i:[a-z-]+)\s+){0,3}?)formulations?\s+(?:containing|of|with)\s+(?P<x>.+)", text, re.I)
    names = _FORMULATION.sub("", inner["x"] if inner else text).strip(" ,.") or text
    form = inner["form"].strip() + " formulations" if inner and inner["form"].strip() else split_form(text)[1]
    scope = "; ".join(x for x in (scope, form) if x) or None    # "Ofloxacin + Ornidazole injection": the form limits the order
    return ({"text": text, "ingredients": parse_combo(names)} if text else None), scope


def read_item(text):
    """One printed item, "Cisapride and its formulations for human use" -> {text, ingredients}, or None when it names nothing."""
    return _drug(text)[0]


def _listed(tail):
    """Items after 'following drug(s) ... namely:-', either quoted, numbered or on their own."""
    m = re.search(r"namely\s*[,:;.\-–—]*|:\s*[-–—]+|:\s", tail)
    body = (tail[m.end():] if m else tail).strip()
    quoted = [q.strip() for q in _QUOTED.findall(body)] if '"' in body else []
    if quoted:
        return quoted
    marks = list(_ITEM.finditer(body))
    if marks:
        return [body[a.end():(marks[i + 1].start() if i + 1 < len(marks) else len(body))] for i, a in enumerate(marks)]
    return [body] if body else []


_INLINE = [r"\b(?P<x>(?:fix(?:ed|es)?[\s-]+dose\s+(?:of\s+)?combinations?|FDCs?|combi\s*kit)\b.{3,900})",
           r"\bof\s+(?:the\s+)?drugs?\s+(?!(?:and\s+Cosmetic|Rules|Technical|Controller))(?P<x>[A-Z(].{2,900})", r"\bthat\s+the\s+drugs?\s+(?P<x>[A-Z].{2,300})",
           r"\b(?:sale|distribution|use|import)\s+of\s+(?:all\s+)?(?P<x>(?!the\s+(?:said|following|drug))[A-Za-z(].{2,900})"]


def _drugs(op, pos, action, text):
    tail = op[pos:]
    items = []
    if action in ("none", "draft", "amend") or re.search(r"shall\s+be\s+(?:inserted|added|substituted)", tail, re.I):
        spot = re.search(r"shall\s+be\s+(?:inserted|added|substituted)", op if pos else text, re.I)
        src = op if pos else text
        items = _listed(src[spot.end():]) if spot else []
        items = [i for i in items if not re.match(r"\s*(?:These|They|In\s+the|The\s+principal)", i)]
    if not items and action != "none" and re.search(r"following\s+(?:\w+\s+){0,3}(?:drugs?|items?|formulations?|combinations?)\b", tail, re.I):
        items = _listed(tail)
    if not items and action not in ("none", "draft") or (action == "draft" and not items and re.search(r"prohibit|restrict|suspend", text, re.I)):
        for where in (tail, text):
            hit = next((m for p in _INLINE for m in [re.search(p, where)] if m), None) or next(
                (m for p in _INLINE[:1] for m in [re.search(p, where, re.I)] if m), None)
            if hit:
                items = [hit["x"]]
                break
    items = [x for i in items for x in re.split(r"(?<=formulations)\s*(?:,\s*and|,|and)\s+(?=[A-Z])", i)]
    drugs, scopes = [], []
    for i in items:
        if not re.search(r"[A-Za-z]{3}", i) or re.match(r"\W*(?:none|nil|n/?a|not\s+(?:given|stated))\b", i, re.I) or NO_RE.match(clean(i)):
            continue                            # numbering of a copied reading, not a drug
        d, s = _drug(i)
        if d and re.fullmatch(r"(?:(?:the|said|following|above)\s+)*drugs?", d["text"], re.I):
            continue                            # the word "drug" where the name was not copied
        if d and d["ingredients"]:
            drugs.append(d)
        if s and s not in scopes:
            scopes.append(s)
    return drugs, scopes


def _scope(op, pos, action, scopes):
    if action == "restrict":
        c = re.search(r"(?:subject\s+to\s+the\s+(?:following\s+)?conditions?\s*(?:that)?|in\s+the\s+manner\s+specified\s+below)[\s,:;–—-]*(?:namely)?[\s,:;–—-]*(.+)", op[pos:], re.I)
        if c:
            cond = re.split(r"(?:\d\.\s+)?This\s+notification\s+shall\s+come", c[1], flags=re.I)[0]
            if len(cond) > 250:                 # a long list of conditions: keep the first one, the scope is a short string
                cond = re.split(r"[;.]\s+(?:and\s+)?\(?[ivx\d]{1,4}\)", re.sub(r"^\s*\(?[ivx\d]{1,4}\)\s*", "", cond))[0]
            return cond.strip(" .;,-") or None
    if any(re.search(r"\b(?:for|in)\b", s) for s in scopes):
        return "; ".join(scopes)
    m = re.search(r"\bfor\s+(?:human|animal|veterinary)\s+use\b(?:\s+in\s+[^,.;:]{3,80}?(?=\s+(?:of|with)\b|[,.;:]))?", op[pos:], re.I)
    return "; ".join(([m[0]] if m and action != "none" else []) + scopes) or None


def _acts_on(op, own, own_date):
    """The orders that this one names, without itself. Numbers start again every year, so the date counts as well."""
    out = []
    for m in NO_RE.finditer(op):
        if not m["e"]:
            continue
        ref = {"notification_no": fmt_no(m), "date": find_date(op, m.end(), min(len(op), m.end() + 60))}
        same = [o for o in out if o["notification_no"] == ref["notification_no"] and ref["date"] in (None, o["date"])]
        if same or ref["notification_no"] == own and ref["date"] in (None, own_date):
            continue
        out.append(ref)
    return out


def extract_fields(english_text):
    """English text of one order (or of its pages; then the first English order is read) -> the 8 fields of docs/plan.md section 3."""
    raw = strip_running_heads(english_text or "")
    mast = MAST_RE.search(clean(raw))
    out = dict.fromkeys(FIELDS)
    out["publication_date"] = iso(mast) if mast else None
    orders = split_orders([raw])
    text = clean(orders[0]["text"] if orders else raw)
    if orders:
        out["notification_no"], out["order_date"] = orders[0]["no"], orders[0]["date"]
        pre = clean(raw[:raw.find(orders[0]["text"][:40])])[-160:]
        text = (pre + " " if re.search(r"CORRIGEND", pre) else "") + text
    else:                                       # number and date on other lines, as in a copied reading
        n = next((m for m in NO_RE.finditer(text) if m["e"]), None)
        h = HEAD_RE.search(text)
        out["notification_no"] = fmt_no(n) if n else None
        out["order_date"] = find_date(text, h.end(), h.end() + 40) if h else None
    op, has_now = _operative(text)
    action, pos = _action(op, has_now, text)
    out["action"] = action
    out["legal_section"] = _sections(op, text)
    out["drugs"], scopes = _drugs(op, pos, action, text)
    out["scope"] = _scope(op, pos, action, scopes)
    out["acts_on"] = [] if action == "draft" else _acts_on(op if has_now else op[:1500], out["notification_no"], out["order_date"])
    if action == "revoke" and not out["acts_on"]:
        out["acts_on"] = _acts_on(text, out["notification_no"], out["order_date"])[:1]
    return out
