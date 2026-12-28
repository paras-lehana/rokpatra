"""Look up one product in the registry. Exact comparison by code; a name is never guessed.

check(query, registry, on_date) -> {result, status, message, ask, matches, similar, ...}

result
  MATCH        an order applies to what was entered (read `status`: the order may since have been withdrawn)
  CONDITIONAL  an order exists for this drug, but it depends on strength, form, age or species: see `ask` and each match's `applies`
  SIMILAR      no order for these ingredients, but one for a product that differs by exactly one ingredient
  NOT_FOUND    "No ban found in the N orders we have read, up to DATE". This is not a clearance.
  NEED_MORE    a name we do not know, an order number that was used twice, or a class of drugs that needs a person

query: a string, or {text | ingredients:[{name, strength}], strength, form, release, age, species}.
app/engine.js mirrors this file. Both must pass data/lookup_cases.json.
"""
import re

from .drugs import canonical, clean, key, parse_combo, parse_strength

ACTIVE = ("prohibited", "suspended", "restricted")
ASK_ORDER = ("name", "date", "strength", "form", "age", "species")

# ---- words in a typed or spoken question ------------------------------------------------------------------------------
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_B, _E = r"(?<![\w\u0900-\u097F])", r"(?![\w\u0900-\u097F])"            # word edges that also hold for Hindi


def _w(words):
    return re.compile(_B + "(?:" + words + ")" + _E, re.I)


_UNITS = [(_w(r"मि\.?\s?ग्रा\.?|मिग्रा|मिलीग्राम|एमजी"), "mg"), (re.compile(r"(?<=\d)\s*(?:मि\.?\s?ग्रा\.?|मिग्रा|मिलीग्राम|एमजी)"), " mg"),
          (_w(r"milligrams?|mgs|m\.g\."), "mg"), (_w(r"micrograms?|ug"), "mcg"), (_w(r"grams?|gms?"), "g")]
_AND = _w(r"और|व|एवं|तथा|प्लस|plus|aur")
_AGE = re.compile(r"(\d{1,3})\s*-?\s*(years?|yrs?|months?|साल|वर्ष|महीने|माह)" + _E + r"(?:\s*-?\s*(?:old|of\s+age))?", re.I)
_FOR = r"(?:(?:for|in|to|given\s+to)\s+)?(?:(?:a|an|the|my|small|young|elderly)\s+)*"
_CHILD_N = re.compile(_B + _FOR + r"(?:child|kid|boy|girl|baby|son|daughter)\s+(?:of|aged?)\s+(\d{1,2})" + _E, re.I)
_CHILD = _w(_FOR + r"(?:child(?:ren)?|kids?|boy|girl|baby|babies|infants?|toddlers?|paediatric|pediatric|बच्चा|बच्चे|बच्ची|बच्चों|शिशु)(?:\s+(?:of|aged?))?")
_ADULT = _w(_FOR + r"(?:adults?|grown[\s-]?up|man|woman|वयस्क|बड़ों|बड़े)")
_HUMAN = _w(_FOR + r"(?:human(?:s|\s+beings?|\s+use)?|person|people|patient|son|daughter|mother|father|wife|husband|बेटा|बेटे|बेटी|माँ|पिता|इंसान|मनुष्य|मानव)(?:\s+use)?")
_ANIMAL = _w(_FOR + r"(?:animals?|veterinary|vet|cattle|cows?|calf|calves|bull|buffalo(?:es)?|goats?|sheep|pigs?|poultry|chickens?|hens?|fish|dogs?|cats?|horses?|"
             r"livestock|गाय|भैंस|पशु|पशुओं|जानवर|बकरी|मुर्गी|कुत्ता|कुत्ते|बछड़ा)(?:\s+use)?")
_PER_5_ML = re.compile(r"(?:/|\bper)\s*5\s*ml\b", re.I)                  # one spoon: the way the orders print liquid strengths
_PER_ML = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:/|per)\s*(?:\d+(?:\.\d+)?\s*)?ml\b", re.I)   # cannot be compared, so the strength stays open
_FILL = _w(r"can\s+(?:i|we|you)\s+(?:give|take|use|sell|buy|have)|kya|hai|ke\s+liye|के\s+लिए|के|की|का|को|में|है|क्या|उम्र|बंद|प्रतिबंधित|is|are|banned|ban|prohibited|allowed|safe|सुरक्षित|in\s+india|given\s+to|aged?|of\s+age|years?\s+old")
_MODIFIED = _w(r"(?:sustained|extended|modified|controlled|prolonged)(?:[\s-]*release)?|sr|er|xr|cr|pr")
_IMMEDIATE = _w(r"(?:immediate|normal|plain)[\s-]*release|ir")
_FORMS = [("eye ointment", r"eye\s+ointment"), ("drops", r"(?:eye|ear|nasal)\s+drops?|drops"), ("oral liquid", r"oral\s+(?:liquid|solution)"),
          ("tablet", r"(?:(?:dispersible|chewable|uncoated|(?:film|enteric)[\s-]+coated)\s+)?tablets?|tabs?|गोली|गोलियां|टैबलेट"), ("capsule", r"capsules?|caps?|कैप्सूल"), ("syrup", r"syrups?|सिरप"),
          ("suspension", r"suspensions?|सस्पेंशन"), ("injection", r"injections?|inj|injectable|vial|ampoule|इंजेक्शन|सुई"),
          ("ointment", r"ointment"), ("cream", r"cream"), ("lotion", r"lotion"), ("spray", r"(?:topical\s+)?spray"), ("kit", r"(?:combi\s?)?kit"),
          ("inhaler", r"inhalers?|rotacaps?"), ("gel", r"gel(?=\s*$)"), ("soap", r"soap(?=\s*$)"), ("oral", r"oral|by\s+mouth")]
_FORMS = [(n, _w(p)) for n, p in _FORMS]
_NUMBER = re.compile(_B + r"(?P<s>g\.?\s?s\.?\s?r|s\.?\s?o)\.?\s*(?:no\.?|number)?\s*(?P<n>\d{1,5})\s*(?:\(\s*e\s*\))?(?=[\s,.;)]|$)", re.I)
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")
_LABEL = re.compile(r"\b(?:(?:each\s+(?:\d+\s*(?:ml|gm?)\s+)?(?:of\s+)?)?contains?|composition)\b\s*:?|\bexcipients?\b(?:\s*q\.?\s*s\b\.?)?", re.I)   # pack words
ORAL = ("tablet", "capsule", "syrup", "suspension", "oral liquid", "oral")
LIQUID = ("syrup", "suspension", "oral liquid")


def parse_query(query, aliases):
    """Pull form, release, age and species out of the words, and read what is left as ingredients with strengths."""
    q = dict(query) if isinstance(query, dict) else {"text": query}
    text = clean(q.get("text") or "").translate(_DIGITS)
    out = {"number": None, "year": None, "form": q.get("form") or None, "release": q.get("release") or None, "age": q.get("age"),
           "species": q.get("species") or None, "child": False, "ingredients": []}
    m = _NUMBER.search(text)
    if m:
        y = _YEAR.search(text, m.end())
        out["number"] = (re.sub(r"[^A-Z]", "", m["s"].upper()), int(m["n"]))
        out["year"] = y[1] if y else None
        return out

    def take(rx):
        nonlocal text
        hit = rx.search(text)
        if hit:
            text = text[:hit.start()] + " " + text[hit.end():]
        return hit

    for rx, unit in _UNITS:
        text = rx.sub(unit, text)
    text = _PER_ML.sub(" ", _PER_5_ML.sub(" ", text))
    text = _AND.sub(" + ", text)
    text = re.sub(r"(?<=[A-Za-z]{4})\s*/\s*(?=[A-Za-z]{4})", " + ", text)
    age = take(_AGE)
    if age:
        months = age[2].lower().startswith("month") or age[2] in ("महीने", "माह")
        out["age"] = int(age[1]) / 12 if months else int(age[1])
    else:
        c = take(_CHILD_N)
        if c:
            out["age"] = int(c[1])
    # "for adults & children", "human / cattle", "SR and IR", "drops, tablets": two answers to one question leave the question open.
    child, adult, human, animal = [bool(take(rx)) for rx in (_CHILD, _ADULT, _HUMAN, _ANIMAL)]
    out["child"], human = child, human or child or adult
    if adult and not child and out["age"] is None:
        out["age"] = 18
    if not out["species"] and human != animal:
        out["species"] = "animal" if animal else "human"
    modified, immediate = bool(take(_MODIFIED)), bool(take(_IMMEDIATE))
    if not out["release"] and modified != immediate:
        out["release"] = "modified" if modified else "immediate"
    for name, rx in _FORMS:
        if take(rx):
            other = any(n not in (name, "oral", "kit") and r.search(text) for n, r in _FORMS)
            out["form"] = out["form"] or (None if other else name)
            break
    text = re.sub(r"[?!।]", " ", _FILL.sub(" ", _LABEL.sub(" ", text)))
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"(?:^|\s)(?:for|in|to)\s*$", " ", text)
    parts = q.get("ingredients") or parse_combo(text)
    if q.get("strength") and len(parts) == 1:
        parts = [{"name": parts[0]["name"], "strength": q["strength"]}]
    for p in parts:
        s = p.get("strength")
        out["ingredients"].append({"name": canonical(p["name"], aliases), "typed": p["name"], "strength": parse_strength(s) if isinstance(s, str) else s})
    if out["age"] is not None and out["species"] is None and not animal:
        out["species"] = "human"
    return out


# ---- status on a day ----------------------------------------------------------------------------------------------------
_WHAT = (("Prohibited", "prohibited"), ("Ban restored", "prohibited"), ("Suspended", "suspended"), ("Restricted", "restricted"),
         ("Withdrawn", "allowed_again"), ("Quashed", "allowed_again"), ("Stayed", "stayed"), ("Not settled", "unknown"))


def entry_status(entry, on_date=None):
    """(status, since) of an entry. Before `status_since` the chain is read line by line. (None, None): the order did not exist yet."""
    if not on_date or on_date >= entry["status_since"]:
        return entry["status"], entry["status_since"]
    status = since = None
    for step in entry["chain"]:
        if step["date"] > on_date:
            break
        new = next((s for w, s in _WHAT if step["what"].startswith(w)), None)
        if new:
            since = step["date"] if new != status else since
            status = new
    return status, since


# ---- does one entry apply? "yes", "no" or "depends" -------------------------------------------------------------------------
_TO_MG = {"g": 1000.0, "gm": 1000.0, "mg": 1.0, "mcg": 0.001, "µg": 0.001}


def _same_strength(rule, have):
    """True / False, or None when the units cannot be compared."""
    a, b = rule["unit"].lower(), have["unit"].lower()
    if a in _TO_MG and b in _TO_MG:
        x, y = rule["value"] * _TO_MG[a], have["value"] * _TO_MG[b]
    elif a.rstrip("s") == b.rstrip("s"):
        x, y = rule["value"], have["value"]
    else:
        return None
    return y > x + 1e-9 if rule["op"] == ">" else y < x - 1e-9 if rule["op"] == "<" else abs(x - y) < 1e-6


def _pairs(entry, ings):
    """Pair each ingredient of the order with one of the product (same canonical name, each used once)."""
    left, out = list(ings), []
    for e in entry["ingredients"]:
        hit = next((i for i in left if i["name"] == e["name"]), None)
        if hit is None:
            return None
        left.remove(hit)
        out.append((e, hit))
    return out, left


def _strength(pairs):
    """Orders print several strengths as columns: 'Glimepiride 1mg/2mg + Metformin 850mg/850mg' means 1+850 and 2+850."""
    need = [(e["strength"], i["strength"]) for e, i in pairs if e["strength"]]
    if not need:
        return "yes"
    lens = {len(s) for s, _ in need if isinstance(s, list)}
    n = max(lens, default=1)
    together = len(lens) <= 1
    seen = set()
    for col in range(n):
        verdict = "yes"
        for rule, have in need:
            rules = rule if isinstance(rule, list) else [rule]
            rules = [rules[col]] if together and len(rules) > 1 else rules
            if have is None or isinstance(have, list):
                verdict = "depends" if verdict != "no" else "no"
                continue
            same = [_same_strength(r, have) for r in rules]
            if True not in same:
                verdict = "no" if None not in same else ("depends" if verdict != "no" else "no")
        seen.add(verdict)
    return "yes" if "yes" in seen else "depends" if "depends" in seen else "no"


def _form(want, q):
    if not want:
        return "yes"
    want, verdicts = want.lower(), []
    if "immediate release" in want:             # a pack that is not of the plain kind has to say so, hence no question here
        verdicts.append("no" if q["release"] == "modified" else "yes")
    if "sustained release" in want:
        verdicts.append("yes" if q["release"] == "modified" else "no" if q["release"] == "immediate" else "depends")
    if "kit" in want:
        verdicts.append("yes" if q["form"] == "kit" else "depends")
    names = [n for n, _ in _FORMS if re.search(rf"\b{n}\b", want)]
    if names:
        if q["form"] is None:
            verdicts.append("depends")
        elif q["form"] in names or ("oral" in names and q["form"] in ORAL):
            verdicts.append("yes")
        elif (q["form"] in LIQUID and set(names) & set(LIQUID)) or (q["form"] == "oral" and set(names) & set(ORAL)):
            verdicts.append("depends")
        else:
            verdicts.append("no")
    return "no" if "no" in verdicts else "depends" if "depends" in verdicts else "yes"


def _applies(entry, pairs, q):
    """-> (applies, [questions still open])"""
    verdict = {}
    if entry["species"] == "animal":
        verdict["species"] = "yes" if q["species"] == "animal" else "no" if q["species"] == "human" else "depends"
    elif entry["species"] == "human" and q["species"] == "animal":
        verdict["species"] = "no"
    if entry["age_below"] is not None and q["species"] != "animal":
        verdict["age"] = "depends" if q["age"] is None else "yes" if q["age"] < entry["age_below"] else "no"
    verdict["strength"] = _strength(pairs)
    verdict["form"] = _form(entry["form"], q)
    if "no" in verdict.values():
        return "no", []
    ask = [k for k in ASK_ORDER if verdict.get(k) == "depends"]
    return ("depends" if ask else "yes"), ask


# ---- names that are close ---------------------------------------------------------------------------------------------------
def distance(a, b, limit=2):
    """Edit distance, stopped early above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def _known(registry):
    names = {i["name"] for e in registry["entries"] for i in e["ingredients"]}
    return names | set(registry["aliases"].values())


def _suggest(name, registry, known):
    limit = 1 if len(name) < 6 else 2
    if len(name) < 4:
        return []
    pool = {n: n for n in known} | registry["aliases"]
    bare = re.sub(r"(?:\s+\d+)+$", "", name)         # "nimesulide 200": the unit is missing, so the number is not read as a strength
    if bare != name and bare in pool:
        return [canonical(bare, registry["aliases"])]
    near = sorted((distance(name, k), canon) for k, canon in pool.items() if distance(name, k) <= limit)
    return list(dict.fromkeys(c for _, c in near))[:3]


def _similar(ings, entries, on_date):
    """Orders in force for a product that differs by exactly one ingredient: one more, one fewer, or one swapped."""
    mine, out = sorted(i["name"] for i in ings), []
    for e in entries:
        status, since = entry_status(e, on_date)
        if e["match"] != "exact" or status not in ACTIVE or len(mine) < 2:
            continue
        theirs = [i["name"] for i in e["ingredients"]]
        extra, short = list(mine), []
        for n in theirs:
            if n in extra:
                extra.remove(n)
            else:
                short.append(n)
        shared = len(mine) - len(extra)
        alike = len(extra) == len(short) == 1 and distance(extra[0], short[0]) <= 2
        if not (extra or short) or len(extra) > 1 or len(short) > 1 or not (shared >= 2 or (shared == 1 and alike)):
            continue
        kind = "swapped" if extra and short else "added" if extra else "missing"
        out.append((0 if alike else 1 if kind == "swapped" else 2, e["id"], {
            "id": e["id"], "text": e["text"], "status": status, "since": since,
            "difference": {"kind": kind, "yours": extra[0] if extra else None, "order": short[0] if short else None}}))
    return [x for _, _, x in sorted(out, key=lambda t: t[:2])][:5]


# ---- orders that name only groups of drugs ("vitamins with analgesics") -------------------------------------------------------
# Members are ours, not the order's, so a hit is never a verdict: the answer is always that a pharmacist has to decide.
GROUPS = {
    "vitamin": "vitamin a|thiamine|riboflavin|nicotinamide|calcium pantothenate|pyridoxine|biotin|folic acid|methylfolate|cyanocobalamin|mecobalamin|vitamin c|vitamin d3|calcitriol|vitamin e|vitamin k1",
    "analgesic": "paracetamol|aspirin|ibuprofen|diclofenac|aceclofenac|nimesulide|naproxen|ketoprofen|dexketoprofen|ketorolac|mefenamic acid|meloxicam|piroxicam|lornoxicam|tenoxicam|indomethacin|"
                 "etoricoxib|celecoxib|etodolac|s-etodolac|analgin|propyphenazone|antipyrine|tramadol|tapentadol|pentazocine|codeine|morphine|tolfenamic acid|oxyphenbutazone|sodium salicylate|flupirtine",
    "sedative": "diazepam|chlordiazepoxide|lorazepam|clonazepam|alprazolam|nitrazepam|etizolam|phenobarbitone|zolpidem|buspirone|chlormezanone|chlorpromazine|trifluoperazine|haloperidol",
    "antihistamine": "chlorpheniramine|cetirizine|levocetirizine|fexofenadine|bilastine|ebastine|rupatadine|diphenhydramine|promethazine|pheniramine|cyproheptadine|hydroxyzine|triprolidine|buclizine|"
                     "meclizine|doxylamine|methdilazine|terfenadine|ketotifen|loratadine|desloratadine|azelastine|acrivastine",
    "cough suppressant": "codeine|dextromethorphan|pholcodine|noscapine",
    "antidiarrhoeal": "loperamide|diphenoxylate|racecadotril|kaolin|pectin|attapulgite|activated charcoal",
    "electrolyte": "oral rehydration salts|sodium chloride|potassium chloride",
    "h2 blocker": "ranitidine|famotidine|cimetidine|nizatidine|roxatidine|lafutidine",
    "antacid": "aluminium hydroxide|magnesium hydroxide|magnesium trisilicate|magnesium carbonate|calcium carbonate|magaldrate|sodium bicarbonate",
    "tb drug": "isoniazid|rifampicin|pyrazinamide|ethambutol|ethionamide",
    "worm medicine": "albendazole|mebendazole|levamisole|pyrantel|praziquantel|diethylcarbamazine|ivermectin",
    "laxative": "bisacodyl|lactulose|isabgol|docusate|sodium picosulfate|senna|liquid paraffin",
    "antispasmodic": "dicyclomine|hyoscine|drotaverine|mebeverine|camylofin|propantheline|pitofenone|fenpiverinium|clidinium",
    "enzyme": "pancreatin|pancrelipase|lipase|amylase|protease|papain|fungal diastase|pepsin|lactase",
}
GROUPS = {k: set(v.split("|")) for k, v in GROUPS.items()}
GROUP_ORDERS = {                                # order -> pairs of groups it joins
    "G.S.R. 578(E)|1983-07-23#2": [("vitamin", "analgesic"), ("vitamin", "sedative")],
    "G.S.R. 578(E)|1983-07-23#9": [("antihistamine", "antidiarrhoeal")],
    "G.S.R. 578(E)|1983-07-23#11": [("vitamin", "analgesic")],
    "G.S.R. 578(E)|1983-07-23#17": [("vitamin", "tb drug")],
    "G.S.R. 999(E)|1990-12-26#28": [("sedative", "analgesic")],
    "G.S.R. 999(E)|1990-12-26#30": [("h2 blocker", "antacid")],
    "G.S.R. 69(E)|1991-02-11#34": [("antihistamine", "antihistamine")],
    "G.S.R. 69(E)|1991-02-11#35": [("worm medicine", "laxative")],
    "G.S.R. 69(E)|1991-02-11#37": [("laxative", "enzyme"), ("antispasmodic", "enzyme")],
    "G.S.R. 731(E)|1994-09-30#51": [("antidiarrhoeal", "electrolyte")],
    "G.S.R. 395(E)|1999-05-19#39": [("cough suppressant", "antihistamine")],
}


def _in_class(entry, names):
    """Could a product with these ingredient names (a set) fall under this class order?"""
    pairs = GROUP_ORDERS.get(entry["id"])
    if pairs:
        if entry["id"].endswith("#17") and names == {"isoniazid", "pyridoxine"}:
            return False                        # the order itself leaves this pair out
        return any(x != y for a, b in pairs for x in names & GROUPS[a] for y in names & GROUPS[b])
    # an order about combinations says nothing about a product with one ingredient
    return bool(names & {i["name"] for i in entry["ingredients"]}) and (len(names) > 1 or "combination" not in entry["text"].lower())


# ---- the answer -----------------------------------------------------------------------------------------------------------------
_SAYS = {"prohibited": "is prohibited", "suspended": "is suspended", "restricted": "is restricted: it may be sold only on the conditions in the order",
         "allowed_again": "was stopped earlier; that order was later withdrawn or set aside", "stayed": "was stopped, and a court has put that order on hold",
         "unknown": "was stopped, and its position today is not settled"}
_QUESTION = {"strength": "What strength is printed on the pack?", "form": "Which form is it: tablet, SR tablet, syrup, injection?",
             "age": "How old is the patient?", "species": "Is it for a person or for an animal?",
             "date": "Which year is the order from?", "name": "Please check the spelling, or type the ingredients printed on the pack (not the brand name)."}
_NOT_CLEARANCE = "This does not mean the product is cleared for use."


def _answer(result, message, registry, q, **more):
    base = {"result": result, "status": None, "since": None, "message": message, "ask": [], "questions": [], "matches": [], "similar": [],
            "unknown_names": [], "suggestions": {}, "ingredients": [{"name": i["name"], "strength": i["strength"]} for i in q["ingredients"]],
            "mentions": 0, "covers_until": registry["covers_until"], "orders_read": registry["sources_count"]}
    base.update(more)
    base["questions"] = [_QUESTION[a] for a in base["ask"]]
    return base


def _match(entry, applies, ask, on_date):
    """The conditions printed on a phone are those of the present order, so a past day with another status shows none."""
    status, since = entry_status(entry, on_date)
    return {"id": entry["id"], "text": entry["text"], "action": entry["action"], "applies": applies, "ask": ask, "status": status, "since": since,
            "strengths": [i["strength"] for i in entry["ingredients"]], "form": entry["form"], "age_below": entry["age_below"],
            "species": entry["species"], "condition_text": entry["condition_text"] if status == entry["status"] else None, "open_questions": entry["open_questions"]}


def _tier(m):
    """Which order is named first. An outright stop, even one that still needs an answer, comes before a restriction.
    An order about animals waits behind the others until we know that the patient is an animal."""
    if m["applies"] == "class":
        return 5
    if m["applies"] == "no":
        return 9
    asks = m["applies"] == "depends"
    if asks and "species" in m["ask"]:
        return 6
    if m["status"] in ACTIVE:
        return (2 if m["status"] == "restricted" else 0) + asks
    return 4 + 2 * asks if m["status"] in ("unknown", "stayed") else 7 + asks


def _by_number(q, registry, on_date):
    series, n = q["number"]
    hits = [e for e in registry["entries"] if re.sub(r"[^A-Z]", "", e["no"].split("(")[0]) == series and int(re.search(r"\d+", e["no"])[0]) == n]
    if q["year"]:
        hits = [e for e in hits if e["date"].startswith(q["year"])]
    matches = [_match(e, "yes", [], on_date) for e in hits]
    days = sorted({e["date"] for e in hits})
    printed = f"{'.'.join(series)}. {n}(E)"
    if not hits:
        return _answer("NOT_FOUND", f"{printed} is not among the {registry['sources_count']} orders we have read, up to {registry['covers_until']}.", registry, q)
    if len(days) > 1:
        return _answer("NEED_MORE", f"{printed} was used {len(days)} times, on {' and '.join(days)}. They are different orders.", registry, q, ask=["date"], matches=matches)
    if len(hits) > 1:
        states = {m["status"] for m in matches}
        return _answer("MATCH", f"{hits[0]['no']} of {hits[0]['date']} covers {len(hits)} entries. Read the one for your product.", registry, q,
                       matches=matches, status=matches[0]["status"] if len(states) == 1 else None)
    e, m = hits[0], matches[0]
    return _answer("MATCH", f"{e['no']} of {e['date']}: {e['text']} {_SAYS.get(m['status'], 'had not been acted on yet')}.", registry, q,
                   matches=matches, status=m["status"], since=m["since"])


def check(query, registry, on_date=None):
    q = parse_query(query, registry["aliases"])
    entries = registry["entries"]
    if q["number"]:
        return _by_number(q, registry, on_date)
    ings = q["ingredients"]
    known = _known(registry)
    unknown = [i for i in ings if i["name"] not in known]
    if not ings or unknown:
        names = [i["typed"] for i in unknown]
        near = {i["typed"]: _suggest(i["name"], registry, known) for i in unknown}
        text = "We do not know the name " + ", ".join(f"'{n}'" for n in names) + "." if names else "Type the ingredients printed on the pack."
        hint = "; ".join(f"'{n}': did you mean {' or '.join(s)}?" for n, s in near.items() if s)
        return _answer("NEED_MORE", " ".join(x for x in (text, hint) if x), registry, q, ask=["name"], unknown_names=names, suggestions=near)

    matches, classes = [], []
    for e in entries:
        if entry_status(e, on_date)[0] is None:
            continue
        if e["match"] == "class":
            if _in_class(e, {i["name"] for i in ings}):
                classes.append(_match(e, "class", [], on_date))
            continue
        paired = _pairs(e, ings)
        if paired is None:
            continue
        pairs, rest = paired
        if (e["match"] == "exact" and rest) or (e["match"] == "contains_with_other" and not rest):
            continue
        applies, ask = _applies(e, pairs, q)
        matches.append(_match(e, applies, ask, on_date))

    classes = [c for c in classes if not (c["species"] == "animal" and q["species"] == "human") and not (c["species"] == "human" and q["species"] == "animal")]
    allm = sorted(matches + classes, key=lambda m: (_tier(m), [-int(x) for x in m["since"].split("-")], m["id"]))
    near = _similar(ings, entries, on_date)
    # A close product that is stopped is always shown next to a weaker hit. It is the answer when the only orders found are about
    # part of the product and do not fit (say, an animal order for one ingredient).
    whole = any(len(m["strengths"]) == len(ings) for m in allm)
    if allm and (allm[0]["applies"] != "no" or whole or not near):
        top = allm[0]
        first = f"{top['text']} ({top['id'].split('|')[0]}, {top['id'].split('|')[1].split('#')[0]})"
        more = dict(matches=allm, status=top["status"], since=top["since"], similar=near)
        if top["applies"] == "yes":
            tail = f" {top['condition_text']}" if top["condition_text"] else ""
            tail += f" {_NOT_CLEARANCE}" if top["status"] not in ("prohibited", "suspended") else ""
            return _answer("MATCH", f"{first} {_SAYS[top['status']]}, since {top['since']}.{tail}", registry, q, **more)
        if top["applies"] == "class":
            return _answer("NEED_MORE", f"An order covers a whole class of drugs: {first}. A pharmacist has to decide whether this product belongs to it.",
                           registry, q, **more)
        if top["applies"] == "depends":
            ask = [a for a in ASK_ORDER if any(a in m["ask"] for m in allm if m["applies"] == "depends")]
            return _answer("CONDITIONAL", f"An order exists, and whether it applies depends on what is on the pack or who takes it: {first} {_SAYS[top['status']]}.",
                           registry, q, ask=ask, **more)
        return _answer("CONDITIONAL", "Orders exist for this drug, but their conditions do not fit what you entered. " + _NOT_CLEARANCE, registry, q, **more)

    none = f"No ban found in the {registry['sources_count']} orders we have read, up to {registry['covers_until']}."
    if near:
        d = near[0]["difference"]
        how = {"swapped": f"yours has {d['yours']} where the order has {d['order']}", "added": f"yours also has {d['yours']}",
               "missing": f"the order also has {d['order']}"}[d["kind"]]
        return _answer("SIMILAR", f"{none} But a very close product is stopped: {near[0]['text']} ({how}). Ask a pharmacist.", registry, q, similar=near, matches=allm)
    seen = sum(1 for e in entries if e["match"] == "exact" and entry_status(e, on_date)[0] in ACTIVE and {i["name"] for i in ings} <= {i["name"] for i in e["ingredients"]})
    extra = f" The same name is part of {seen} stopped combinations, so enter every ingredient on the pack." if seen else ""
    return _answer("NOT_FOUND", f"{none}{extra} {_NOT_CLEARANCE}", registry, q, mentions=seen)
