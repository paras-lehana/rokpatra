"""Split a printed drug phrase into ingredients and strengths.

`parse_combo` keeps the printed spelling and is used for reading and for scoring.
`load_aliases` / `canonical` map spellings, salts and Hindi names to one name. They are for LOOKUP ONLY, never for scoring.
"""
import json
import re
from pathlib import Path

_UNIT = r"(?:%\s*[wv]\s*/\s*[wv]|%|mg|mcg|µg|μg|gm|g|ml|i\.?u\.?|miu|sp\s+units?|units?|crores?|million\s+spores|billion|meq|mmol)"
_NUM = r"\d[\d,]*(?:\.\d+)?"
_ONE = rf"{_NUM}\s*(?:{_UNIT}\b|%\s*(?:[wv]\s*/\s*[wv])?)?"
_STRENGTH = re.compile(
    rf"(?P<op>\b(?:above|exceeding|more\s+than|greater\s+than|over|below|less\s+than|up\s*to)\s+)?"
    rf"(?P<val>\(?\s*{_NUM}\s*(?:{_UNIT}(?![a-z]))?(?:\s*/\s*{_NUM}\s*(?:{_UNIT}(?![a-z]))?)*\s*\)?)", re.I)
_HAS_UNIT = re.compile(rf"\d\s*{_UNIT}(?![a-z])", re.I)
_FORMS = (r"injections?|syrups?|suspensions?|tablets?|capsules?|oral\s+liquids?|eye\s+ointment|ointment|cream|lotion|"
          r"topical\s+spray|(?:(?:ear|eye|nasal)\s+)?drops?|soap(?=\s*$)")
_FORM_TAIL = re.compile(rf"\s+(?P<form>{_FORMS})\s*$", re.I)
_LEAD = re.compile(
    r"^\s*(?:(?:the|all|any|said|following|drugs?|products?)\s+)*"
    r"(?:(?:combi\s*kit|fix(?:ed|es)?[\s-]+dose(?:\s+of)?\s+combinations?|fdcs?|combinations?)"
    r"(?:\s*\((?:fdcs?|hereinafter[^)]*)\))?\s*(?:drugs?\s+)?(?:of|containing)?\s+(?:the\s+)?(?:drugs?\s+)?)*", re.I)


def unit_name(unit):
    """A unit as people write it. The registry keeps units in one word."""
    return {"spunits": "SP units", "millionspores": "million spores"}.get(unit, unit)


def clean(text):
    """One line, plain quotes and hyphens. U+FFFE is how pypdfium2 returns a hyphen at a line end."""
    text = (text or "").replace("￾", "-").replace("\xad", "").replace("\xa0", " ").replace("​", "")
    text = re.sub(r"[“”„]", '"', text).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip()


def strip_lead(text):
    """Remove 'the drug fixed dose combination of' and the like from the front."""
    return clean(text)[_LEAD.match(clean(text)).end():].strip(" \"'.,;:")


def split_form(text):
    """('X + Y injection') -> ('X + Y', 'injection')"""
    m = _FORM_TAIL.search(text)
    return (text[:m.start()].strip(), re.sub(r"\s+", " ", m["form"].lower())) if m else (text.strip(), None)


def _split(text):
    plus = "+" in text
    text = re.sub(r"\s+(?:&|and)\s+", " + ", text, flags=re.I)
    text = re.sub(r"(?<!flavored)(?<!flavoured)\s+with\s+(?!beta)", " + ", text, flags=re.I)
    parts = re.split(r"\+" if plus else r"\+|,(?!\d)|;", text)
    return [p.strip(" ,;.") for p in parts if re.search(r"\w", p)]


def parse_combo(text):
    """'Glimepiride 1mg/ 2mg + Metformin 850 mg' -> [{'name','strength'}, ...] with printed spelling kept."""
    body, _ = split_form(strip_lead(text))
    out = []
    for part in _split(body):
        strength = None
        for m in _STRENGTH.finditer(part):
            if _HAS_UNIT.search(m["val"]):
                strength = re.sub(r"\s+", " ", ((m["op"] or "") + m["val"])).strip()
                if strength.startswith("(") != strength.endswith(")"):
                    strength = strength.strip("() ")
                if strength.startswith("("):
                    strength = strength[1:-1].strip()
                part = (part[:m.start()] + " " + part[m.end():])
                break
        name = re.sub(r"\s+", " ", part).strip(" -,;.")
        if name.count("(") != name.count(")"):
            name = re.sub(r"[()]", " ", name)
        name = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", name)).strip(" -,;.")
        if name:
            out.append({"name": name, "strength": strength})
    return out


def parse_strength(text):
    """'above 100 mg' -> {'op': '>', 'value': 100, 'unit': 'mg'}; '1mg/ 2mg' -> list, in printed order; else None."""
    if not text:
        return None
    t = clean(text).lower()
    op = ">" if re.match(r"(above|exceeding|more than|greater than|over)\b", t) else "<" if re.match(r"(below|less than)\b", t) else "="
    found = re.findall(rf"({_NUM})\s*({_UNIT}(?![a-z]))?", t, flags=re.I)
    last = next((u for _, u in reversed(found) if u), None)
    if not last:
        return None
    vals = []
    for n, u in found:
        v = float(n.replace(",", ""))
        vals.append({"op": op, "value": int(v) if v == int(v) else v, "unit": re.sub(r"\s+", "", u or last).replace("μ", "µ")})
    return vals[0] if len(vals) == 1 else vals


# ---- lookup only -------------------------------------------------------------------------------------------------

def load_aliases(path=None):
    path = Path(path) if path else Path(__file__).resolve().parents[1] / "data" / "aliases.json"
    return json.loads(path.read_text(encoding="utf-8"))


def key(name):
    """The form in which names are compared in the alias table: lower case, no brackets, no "IP" or "BP" after the name, single spaces."""
    name = re.sub(r"\([^)]*\)", " ", clean(name).lower())
    name = re.sub(r"\s+", " ", re.sub(r"[^\w\s%\u0900-\u097F-]", " ", name)).strip(" -")
    return re.sub(r"(?:\s(?:i\s?p|b\s?p|u\s?s\s?p))+$", "", name)


def canonical(name, aliases):
    k = key(name)
    seen = set()
    while k in aliases and k not in seen:
        seen.add(k)
        k = aliases[k]
    return k
