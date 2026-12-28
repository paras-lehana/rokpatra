"""Build registry/events.jsonl and registry/registry.json from the gazette files, the CDSCO lists, the scans and data/court_events.json.

    python scripts/build_registry.py            build and print the counts and every gap
    python scripts/build_registry.py --check    the same, and write nothing
    python scripts/build_registry.py --proof    also cut the proof images into app/proof/
Nothing is written while one of its own checks fails. Both files are then replaced together.

Reading rules: `text-layer` is code reading the PDF's own text; `cdsco-list` is a row of a CDSCO list; `ai-reader` is an order of 1983 to 2008
whose page picture an AI reader read and compared with its row of CDSCO's list (no person, and not Patram); `patram-pending` was read once
by eye from a scan and waits for the model's reading, so it stays in status "review"; `court-record` comes from data/court_events.json.
The date of an order is the day printed on the order. The gazette issue that carries it can be some days younger.
The extraction rules in rokpatra/ are frozen. Where they misread a page, the correction is written down here, never in the rules.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.drugs import canonical, clean, key, load_aliases, parse_combo, parse_strength  # noqa: E402
from rokpatra.events import EFFECT, held_back, make_key, status_on  # noqa: E402
from rokpatra.rules import extract_fields, split_orders  # noqa: E402

GAZ, SCANS, PROOF = ROOT / "data/gazettes", ROOT / "data/gazettes_scans", ROOT / "app/proof"
COVERS_UNTIL = "2026-12-04"         # newest row on CDSCO's gazette page when it was checked on 28 December 2026
ALIASES = load_aliases()
problems, report = [], []


# ---- files ------------------------------------------------------------------------------------------------------------------
def manifests():
    """manifest_new.csv: orders that scripts/watch_gazette.py found and that are in the registry now. A name that is in two folders is taken from the first."""
    out = {}
    for name, folder in (("manifest.csv", GAZ), ("manifest_scans.csv", SCANS), ("manifest_new.csv", GAZ / "new"), ("manifest_text_copies.csv", ROOT / "data/gazettes_text_copies")):
        for r in csv.DictReader((ROOT / "data" / name).open(encoding="utf-8")):
            if r.get("file") and r["file"] not in out:
                out[r["file"]] = {"url": r["url"], "sha256": r["sha256"], "title": r.get("title") or r.get("id"), "path": folder / r["file"]}
    return out


FILES = manifests()
_docs = {}


def find(part):
    hits = [f for f in FILES if part in f and FILES[f]["path"].exists()]
    if not hits:
        raise SystemExit(f"no local file for {part!r}")
    return hits[0]


def pages_of(file):
    if file not in _docs:
        d = pdfium.PdfDocument(FILES[file]["path"])
        _docs[file] = [d[i].get_textpage().get_text_range() for i in range(len(d))]
    return _docs[file]


def source(file, page, title=None):
    f = FILES[file]
    return {"title": title or clean(f["title"]).replace("__", " ").replace("_", " "), "url": f["url"], "file": str(f["path"].relative_to(ROOT)).replace("\\", "/"),
            "page": page, "sha256": f["sha256"]}


# ---- one subject of an order ----------------------------------------------------------------------------------------------------
def ingredients(text):
    return [{"name": canonical(i["name"], ALIASES), "strength": parse_strength(i["strength"])} for i in parse_combo(text)]


def subject(k, text, ings=None, match="exact", form=None, species="human", age=None, cond=None, scope=None, ours=False):
    ings = ingredients(text) if ings is None else [i if isinstance(i, dict) else {"name": canonical(i, ALIASES), "strength": None} for i in ings]
    return {"key": k, "text": text, "ingredients": ings, "form": form, "scope": scope, "species": species, "match": match, "age_below": age,
            "condition_text": cond, "names_added": ours}


events = []


def add(action, no, day, subjects, src, read_by, status="accepted", acts_on=None, effective=None, what=None, note=None, question=None, eid=None, listed_as=None):
    """listed_as: [number, date] under which CDSCO's list has this order, when that is not what the order itself prints."""
    if (no, day) in ISSUED and src["title"] and "issue of" not in src["title"]:
        src = src | {"title": f"{src['title'].rstrip('. ')}, in the gazette issue of {ISSUED[no, day]}"}
    events.append({"event_id": eid or make_key(no, day), "date": day, "effective": effective or day, "notification_no": no, "action": action,
                   "subjects": subjects, "acts_on": acts_on or [], "source": src, "read_by": read_by, "status": status, "note": note,
                   "what": what, "open_question": question, **({"listed_as": listed_as} if listed_as else {})})


# ---- 1. batch gazettes, read by the frozen rules ---------------------------------------------------------------------------------
BATCHES = {                                   # printed number range, title for the phone
    "2018": ("2018-Sep-07_", 4379, 4712, "Gazette of India of 8 September 2018, S.O. 4379(E) to 4712(E), orders dated 7 September 2018"),
    "2019": ("2019-Jan-11_", 180, 259, "Gazette of India, S.O. 180(E) to 259(E), 11 January 2019"),
    "2024": ("2024-Aug-12_2024_08_12_DR_S_O_3285", 3285, 3440, "Gazette of India of 12 August 2024, S.O. 3285(E) to 3440(E), orders dated 2 August 2024"),
    "2026": ("2026-Jun-11_", 3068, 3083, "Gazette of India of 15 June 2026, S.O. 3068(E) to 3083(E), orders dated 11 June 2026"),
}
# These orders stop a product "with immediate effect" and are printed in an issue some days younger. (order, issue, online): the first page prints the day of the issue and a
# number that carries the day it went online, CG-DL-E-21082024-256531 and CG-DL-E-19062026-273649. Which day counts in law is not ours to say, so no first day is moved.
ISSUES = {"2024": ("2 August 2024", "12 August 2024", "21 August 2024"), "2026": ("11 June 2026", "15 June 2026", "19 June 2026")}
# Single orders printed in a younger issue. The day of the order counts here as everywhere; the title of the source names the day of the issue (first page of each file, seen by eye).
ISSUED = {("G.S.R. 69(E)", "1991-02-11"): "13 February 1991", ("G.S.R. 395(E)", "1999-05-19"): "27 May 1999", ("G.S.R. 810(E)", "2004-12-13"): "15 December 2004",
          ("G.S.R. 499(E)", "2008-07-04"): "5 July 2008", ("G.S.R. 255(E)", "2021-04-07"): "9 April 2021", ("S.O. 3448(E)", "2023-07-31"): "1 August 2023",
          ("S.O. 6091(E)", "2025-12-29"): "30 December 2025"}
# Pages checked by eye. Bold text is stored twice in some files, so the text layer repeats words that the page prints once.
TEXT_FIX = {
    ("S.O. 4490(E)", "2018-09-07"): "Chloramphennicol + Lignocaine + Betamethasone + Clotrimazole + Ofloxacin + Antipyrine",
    ("S.O. 4494(E)", "2018-09-07"): "Beclomethasone + Clotrimazole + Chloramphenicol + Gentamycin + Lignocaine ear drop",
    ("S.O. 3429(E)", "2024-08-02"): "Glucosamine Sulphate + Vitamin E acetate + Calcium Pantothenate + Vitamin D3",      # a stray plus sign on page 147
    ("S.O. 3294(E)", "2024-08-02"): "Omeprazole Magnesium + Dicyclomine HCl",
}
# Orders whose opening words name other drugs than their English operative sentence. Both are entered, so neither product is missed.
# Compared by code for all four batch gazettes (see `opening`), then read on the page.
ALSO_PRINTED = {
    ("S.O. 4543(E)", "2018-09-07"): ("Chlorpheniramine + Codeine + Sodium citrate + Menthol syrup", "The English operative sentence of S.O. 4543(E) prints another combination, dextromethorphan + "
                                     "phenylephrine + zinc gluconate + menthol. The opening of the order, its Hindi half and CDSCO's list print this one."),
    ("S.O. 4663(E)", "2018-09-07"): ("Ciprofloxacin + Fluocinolone + Clotrimazole + Neomycin + Chlorocresol", "The English operative sentence of S.O. 4663(E) leaves out chlorocresol. "
                                     "The opening of the order and CDSCO's list print it."),
    ("S.O. 3426(E)", "2024-08-02"): ("Glucosamine Sulphate + Sodium chloride + Manganese + Boron + Zinc + Copper", "The operative sentence of S.O. 3426(E) prints no plus sign between "
                                     "glucosamine sulphate and sodium chloride. The opening of the order does."),
}
# Orders of 7 September 2018 whose drug name was corrected on 25 September 2018 (see `corrections`).
RESPELLED = {("S.O. 4667(E)", "2018-09-07"): ("Dimethieone", "Dimethicone")}        # one drug, misspelled: the entry carries the corrected word
SWAPPED = {("S.O. 4489(E)", "2018-09-07"): ("Chloramphenicol", "Clotrimazole")}     # two different drugs: two entries, see `swapped`
SR, KIT = "sustained release", "kit"
SHAPE = {                                     # what the drug names alone do not say
    "S.O. 4412(E)": dict(form=KIT, ings=["serratiopeptidase", "diclofenac", "doxycycline"]),
    "S.O. 4420(E)": dict(form=SR), "S.O. 4429(E)": dict(form=KIT), "S.O. 4438(E)": dict(form=KIT, ings=["fluconazole", "azithromycin", "ornidazole"]),
    "S.O. 4475(E)": dict(form=SR), "S.O. 4482(E)": dict(form=SR), "S.O. 4486(E)": dict(form=SR), "S.O. 4487(E)": dict(form=SR),
    "S.O. 4494(E)": dict(form="ear drops"), "S.O. 3339(E)": dict(form=KIT),
}


def conditions(text):
    """The printed conditions of a restricted order, from 'subject to' to the file number."""
    t = clean(re.sub(r"[^\n]*Hkkjr dk jkti=k[^\n]*|\[\s*भाग II[^\n]*|\d*\s*THE GAZETTE OF INDIA[^\n]*", " ", text))
    t = t[t.lower().rfind("hereby"):]
    m = re.search(r"subject to the (?:following )?conditions?\s*(?:that)?[\s,:-]*(.+?)(?:\s*\d?\.?\s*This notification shall|\s*\[F)", t, re.I) \
        or re.search(r"shall be\s+subject to the following conditions, namely\W*(.+?)(?:\s*\d?\.?\s*This notification shall|\s*\[F)", t, re.I)
    return re.sub(r"^namely\W+(?=\()", "", m[1].strip(" ,-:")) if m else None


def opening(text):
    """The drugs named in the opening words of an order. They should be the drugs of its operative sentence."""
    t = clean(re.sub(r"[^\n]*(?:Hkkjr dk jkti=k|THE GAZETTE OF INDIA|भारत का)[^\n]*", " ", text))
    m = re.search(r"(?:combinations?(?:\s*\([^)]*\))?\s+(?:of|with)|of drug|FDCs?\)? of)\s+(.{4,420}?)\s*(?:\bvide\b|\bis likely|\bis not rational|\bis absurd|\band accordingly|\bconsidered)",
                  t[:t.lower().rfind("hereby")], re.I)
    return m and re.sub(r"\s+(?:is|are)$", "", m[1])


def operative_page(file, order):
    """The page on which the Central Government 'hereby' does something."""
    pg = pages_of(file)
    return next((n for n in reversed(order["pages"]) if re.search(r"hereby", pg[n - 1], re.I)), order["pages"][-1])


def swapped(k, text, old, new):
    """S.O. 4489(E) was printed with chloramphenicol. S.O. 4973(E) of 25 September 2018 says: in line 5 of the English version read clotrimazole.

    What a card says for each day, decided on 28 December 2026 after reading both gazettes and the order of 2016 (S.O. 826(E), clotrimazole):
      7 to 24 September 2018   clotrimazole: not settled. The new order replaces S.O. 826(E), but the drug it prints is another one.
                               chloramphenicol: prohibited, because that is what the order said, in English and in Hindi, on those days.
      from 25 September 2018   clotrimazole: prohibited by S.O. 4489(E) as corrected.
                               chloramphenicol: not settled, never a ban in force. The correction names line 5 of the English text, which is the opening.
                               The sentence that makes the order, the Hindi text and CDSCO's list of 22 November 2021 were not corrected.
    The correction is not carried back to 7 September: the registry answers for a day with what was printed by that day."""
    first = subject(k + "#1", text.replace(old, new), scope="for human use") | {
        "effect": "unknown", "what": f"Not settled: S.O. 4489(E) replaces S.O. 826(E), but prints {old.lower()} where S.O. 826(E) has {new.lower()}",
        "question": f"S.O. 4489(E) was printed with {old.lower()}. S.O. 4973(E) of 25 September 2018 corrects it to {new.lower()}, the drug in the order of 2016 that it replaces. "
                    "For 7 to 24 September 2018 we show this combination as not settled. "
                    f"The correction names the opening line only. The sentence that makes the order and the Hindi text still print {old.lower()}."}
    second = subject(k + "#2", text, scope="for human use") | {
        "what": "Prohibited by S.O. 4489(E), as first printed",
        "question": f"S.O. 4973(E) corrects line 5 of the English text only. The sentence that makes the order, the Hindi text and CDSCO's list of 22 November 2021 still print {old.lower()}. "
                    f"So we cannot say whether the order covers {old.lower()} today."}
    return [first, second]


def batch(year):
    part, first, last, title = BATCHES[year]
    file = find(part)
    seen = Counter()
    for o in split_orders(pages_of(file)):
        if o["no"] == "S.O. 4607(E)" and o["pages"][0] >= 528:
            report.append("S.O. 4707(E): the English half of the gazette misprints it as S.O. 4607(E) (page 528, seen by eye); the Hindi half says 4707, and S.O. 4972(E) corrects it.")
            o["no"] = "S.O. 4707(E)"
        r = extract_fields(o["text"])
        seen[int(re.search(r"\d+", o["no"])[0])] += 1
        text = TEXT_FIX.get((o["no"], o["date"]), r["drugs"][0]["text"])
        text = re.sub(r"\s*\+\s*", " + ", text)
        old, new = RESPELLED.get((o["no"], o["date"])) or SWAPPED.get((o["no"], o["date"])) or ("", "")
        if old not in text:
            problems.append(f"{o['no']} of {o['date']}: {old!r}, which was corrected later, is not in {text!r}")
        text = text.replace(old, new) if (o["no"], o["date"]) in RESPELLED else text
        shape = SHAPE.get(o["no"], {}) if year in ("2018", "2024") and (year == "2018") == (o["no"] != "S.O. 3339(E)") else {}
        form = shape.get("form") or (re.sub(r"for human use;?\s*", "", r["scope"] or "") if r["action"] == "prohibit" else "") or None
        k = make_key(o["no"], o["date"])
        add(r["action"], o["no"], o["date"],
            [subject(k, text, shape.get("ings"), form=form, scope="for human use", cond=conditions(o["text"]) if r["action"] == "restrict" else None)],
            source(file, operative_page(file, o), title), "text-layer", acts_on=[a for a in r["acts_on"]])
        if (o["no"], o["date"]) in SWAPPED:
            events[-1]["subjects"] = swapped(k, text, old, new)
        said = opening(o["text"])
        more = ALSO_PRINTED.get((o["no"], o["date"]))
        if more:
            s = subject(k + "#2", more[0], form="syrup" if more[0].endswith("syrup") else None, scope="for human use")
            events[-1]["subjects"].append(s | {"question": more[1]})
        if not said or names(said) != names(more[0] if more else text):
            problems.append(f"{o['no']} of {o['date']}: the opening words name {said!r}, the entry has {text!r}")
        if len(r["drugs"]) != 1:
            problems.append(f"{o['no']} of {o['date']}: {len(r['drugs'])} drugs read, one expected")
        if year in ISSUES:
            signed, issue, online = ISSUES[year]
            events[-1]["open_question"] = (f"The order is dated {signed}. It is printed in the gazette issue of {issue}, which went online on {online}. "
                                           "For a sale between those days a lawyer has to say which day counts.")
    missing = [n for n in range(first, last + 1) if n not in seen]
    twice = [n for n, c in seen.items() if c > 1]
    outside = [n for n in seen if not first <= n <= last]
    report.append(f"{year}: printed range S.O. {first} to {last} = {last - first + 1} orders, extracted {sum(seen.values())}, missing {missing or 'none'}, "
                  f"twice {twice or 'none'}, outside the range {outside or 'none'}")


# ---- 2. CDSCO list PDFs ----------------------------------------------------------------------------------------------------------------
def list_2018():
    """444 rows: number | drug | notification. Read by the position of each word, because the table cells break lines apart."""
    file, rows = find("2018-Jan-01_"), []
    with pdfplumber.open(FILES[file]["path"]) as d:
        for n, page in enumerate(d.pages, 1):
            words = sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"]))
            starts = [w for w in words if w["x0"] < 110 and re.fullmatch(r"\d{1,3}\.", w["text"])]
            stop = next((w["top"] for w in words if w["text"] == "Presently" and w["x0"] < 110), 10_000 if n < 28 else 0)     # footnotes
            lines = sorted(e["top"] for e in page.edges if e["orientation"] == "h" and 116 <= e["x0"] <= 119)
            before = rows[-1] if rows else None                 # a row can run on over the page break
            top_of = lambda y: max([t for t in lines if t <= y + 3], default=y)        # noqa: E731   the number can stand in the middle of its row
            here = [{"sr": int(s["text"][:-1]), "page": n, "top": min(top_of(s["top"]), s["top"]), "drug": [], "ref": []} for s in starts]
            rows.extend(here)
            for w in words:
                if w["x0"] < 110 or w["top"] >= stop - 2:
                    continue
                owner = next((r for r in reversed(here) if r["top"] <= w["top"] + 4), before)
                if owner:
                    owner["drug" if w["x0"] < 495 else "ref"].append(w["text"])
    for r in rows:
        r["text"] = re.sub(r"\s*\+\s*", " + ", clean(" ".join(r["drug"]))).strip(" *")
        r["ref"] = clean(" ".join(r["ref"]))
    return file, rows


def list_ref(ref):
    """[(number, date)] printed in the last column; digits are often split over lines."""
    t = re.sub(r"\s+", "", ref)
    nos = [f"{'S.O.' if m[1].upper().startswith('S.O') else 'G.S.R.'} {m[2]}(E)" for m in re.finditer(r"(S\.O\.?|G\.?S\.?R\.?)(?:No\.?)?(\d+)\(E\)", t, re.I)]
    days = [f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" for m in re.finditer(r"(\d{1,2})[.-](\d{1,2})[.-]((?:19|20)\d\d)", t)]
    return nos, days


STEROIDS = ["dexamethasone", "betamethasone", "prednisolone", "prednisone", "methylprednisolone", "deflazacort"]
ANABOLIC = ["nandrolone", "stanozolol", "oxymetholone", "methandienone"]
QUINOLINES = ["clioquinol", "diiodohydroxyquinoline"]
LIQUID = "syrup, suspension, oral liquid"
NAMES = "The order names only the group. The drug names used to find it were added by us."
NO_NAME = NAMES         # the names are in GROUPS, rokpatra/lookup.py


def c(*ings, **kw):
    return dict(ings=list(ings), match=kw.pop("match", "contains"), **kw)


def group(*ings, **kw):
    return c(*ings, match="class", **kw)


# Rows 1 to 95 of the 2018 list, by row number. Row 96 onwards are the orders of 2016 and 2017, which go into the chains of the later orders.
# `contains` is used only where the row names one drug, or a fixed set of drugs, without an exception that a pack does not show.
ROWS = {
    1: c("amidopyrine"), 2: group(), 3: group("atropine"), 4: c("strychnine", "caffeine"), 5: group("yohimbine", "strychnine"), 6: group("strychnine", "arsenic", "yohimbine"),
    7: [c("sodium bromide", match="contains_with_other"), c("chloral hydrate", match="contains_with_other")], 8: c("phenacetin"), 9: group(), 10: group("penicillin"), 11: group(),
    12: group("tetracycline"), 13: group(*QUINOLINES, ours=True), 14: group(*STEROIDS, ours=True), 15: c("chloramphenicol", match="contains_with_other", form="oral, injection"),
    16: group("ergot"), 17: group(), 18: c("penicillin", form="ointment, eye ointment"), 19: c("tetracycline", form=LIQUID), 20: c("nialamide"), 21: c("practolol"), 22: c("methapyrilene"),
    23: c("methaqualone"), 24: c("oxytetracycline", form=LIQUID), 25: c("demeclocycline", form=LIQUID), 26: group(*ANABOLIC, ours=True), 27: group("ethinylestradiol", "norethisterone"),
    28: group(), 29: group("pyrazinamide"), 30: group(), 31: group(), 32: c({"name": "chloroform", "strength": {"op": ">", "value": 0.5, "unit": "%"}}), 33: group("ethambutol"),
    34: group(), 35: group(), 36: group("salbutamol"), 37: group(), 38: group("metoclopramide"), 39: group(), 40: group(), 41: group(), 42: group("pectin", "kaolin"), 43: c("chloral hydrate"),
    44: c("dovers powder"), 45: c("dovers powder", form="tablet"), 46: group("kaolin", "pectin", "attapulgite", "activated charcoal"),
    47: group("phthalylsulfathiazole", "sulfaguanidine", "succinylsulfathiazole"), 48: group("neomycin", "streptomycin", "dihydrostreptomycin"),
    49: group("diphenoxylate", "loperamide", "atropine", "belladonna", "hyoscyamine"), 50: group(*QUINOLINES, ours=True), 51: group(), 52: group("oral rehydration salts"),
    53: [c("oxyphenbutazone", match="contains_with_other"), c("phenylbutazone", match="contains_with_other")], 54: c("analgin", match="contains_with_other"), 55: group("dextropropoxyphene"),
    56: group(), 57: group("mepacrine"), 58: c("fenfluramine"), 59: c("dexfenfluramine"), 60: c("diazepam", "diphenhydramine", match="exact"), 61: group("tobacco"),
    62: c("streptomycin", "penicillin", match="exact", form="injection"), 63: c("thiamine", "pyridoxine", "cyanocobalamin", match="exact", species="human"), 64: c("haemoglobin", match="contains_with_other"),
    65: group("pancreatin", "pancrelipase"), 66: c("nitrofurantoin", "trimethoprim", match="exact"), 67: group("phenobarbitone"),
    68: [c("phenobarbitone", "hyoscine"), c("phenobarbitone", "hyoscyamine")], 69: [c("phenobarbitone", "ergotamine"), c("phenobarbitone", "belladonna")], 70: group("haloperidol"),
    71: group("nalidixic acid"), 72: c("loperamide", "furazolidone", match="exact"), 73: [c("cyproheptadine", "lysine"), c("cyproheptadine", "peptone")], 74: c("astemizole"), 75: c("terfenadine"),
    76: c("phenformin"), 77: c("rofecoxib"), 78: c("valdecoxib"),
}
# These rows are entered from the gazette page itself (scans, below), or need a chain of their own.
OWN = {79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95}
PRINTED = {"F ixed": "Fixed", "Parenteal": "Parenteal", "1000mg": " 1000 mg", "andProgesterone": "and Progesterone", "EthinylEstradiol": "Ethinyl Estradiol",
           "Vitamin B1Vitamin B6": "Vitamin B1 Vitamin B6", "DiphenoxylateLorloperamide": "Diphenoxylate Lorloperamide", "metabolitesHyoscyamine": "metabolites Hyoscyamine"}


# Rows 1 to 78 again, from the orders themselves. CDSCO's list names the wrong order for four of them, prints a wrong day for two and never says when a ban starts.
# An AI reader looked at every one of these page pictures on 28 December 2026 and compared the row with it: number, day, first day, words, strengths, people or animals.
# (number, day printed on the order): (part of the file name, {page: rows}). `carries` below compares our words with the machine text under the picture, where there is one.
PAGES = {
    ("G.S.R. 578(E)", "1983-07-23"): ("G_S_R_578_E", {2: [*range(1, 13), 14, *range(17, 23)]}), ("G.S.R. 49(E)", "1984-01-31"): ("G_S_R_49_E", {2: [23]}),
    ("G.S.R. 322(E)", "1984-05-03"): ("G_S_R_322_E", {2: [24, 25]}), ("G.S.R. 1057(E)", "1988-11-03"): ("G_S_R_1057_E", {3: [15]}),
    ("G.S.R. 743(E)", "1989-08-10"): ("G_S_R_743_E", {3: [27]}), ("G.S.R. 999(E)", "1990-12-26"): ("G_S_R_999_E", {2: [28, 30, 31, 32]}),
    ("G.S.R. 69(E)", "1991-02-11"): ("G_S_R_69_E", {2: [33, 34, 35, 37, 39, 40, 41, 42]}), ("G.S.R. 304(E)", "1991-06-07"): ("G_S_R_304_E", {3: [16, 43]}),
    ("G.S.R. 731(E)", "1994-09-30"): ("G_S_R_731_E", {3: [46, 47, 48, 49], 4: [50, 51]}), ("G.S.R. 57(E)", "1995-02-07"): ("G_S_R_57_E", {3: [52]}),
    ("G.S.R. 633(E)", "1995-09-13"): ("G_S_R_633_E", {2: [53, 55, 56]}), ("G.S.R. 793(E)", "1995-12-13"): ("G_S_R_793_E", {2: [13]}),
    ("G.S.R. 93(E)", "1997-02-25"): ("G_S_R_93_E", {2: [62]}), ("G.S.R. 499(E)", "1998-08-14"): ("G_S_R_499_E_dt_14_08_1998", {2: [57, 58, 59]}),
    ("G.S.R. 395(E)", "1999-05-19"): ("G_S_R_395_E", {2: []}), ("G.S.R. 702(E)", "1999-10-14"): ("G_S_R_702_E", {2: [63]}),
    ("G.S.R. 814(E)", "1999-12-16"): ("G_S_R_814_E", {1: [64, 65]}), ("G.S.R. 169(E)", "2001-03-12"): ("G_S_R_169_E", {2: [60]}),
    ("G.S.R. 170(E)", "2001-03-12"): ("G_S_R_170_E", {2: [*range(66, 74)]}), ("G.S.R. 603(E)", "2001-08-24"): ("G_S_R_603_E", {2: [38]}),
    ("G.S.R. 100(E)", "2003-02-11"): ("G_S_R_100_E", {2: [29]}), ("G.S.R. 191(E)", "2003-03-05"): ("G_S_R_191_E", {2: [74, 75]}),
    ("G.S.R. 780(E)", "2003-10-01"): ("G_S_R_780_E", {1: [76]}), ("G.S.R. 810(E)", "2004-12-13"): ("G_S_R_810_E", {1: [77]}),
    ("G.S.R. 510(E)", "2005-07-25"): ("G_S_R_510_E", {1: [78]}), ("G.S.R. 290(E)", "2008-04-16"): ("G_S_R_290_E", {2: [36]}),
    ("G.S.R. 738(E)", "2009-10-09"): ("G_S_R_738_E", {2: []}),
}
OWN_PAGE = {row: (*order, page) for order, (_, pages) in PAGES.items() for page, rows in pages.items() for row in rows}
NO_PAGE = {26, 44, 45, 54, 61}          # the orders of these five rows are not in our folders, so the list is all we have
# First days printed on the orders themselves. CDSCO's list gives only the day of the order. G.S.R. 603(E) rewrites an entry that was in force since 1991.
STARTS = {"G.S.R. 93(E)": "1998-01-01", "G.S.R. 702(E)": "2001-01-01", "G.S.R. 814(E)": "2000-09-01", "G.S.R. 170(E)": "2002-01-01", "G.S.R. 603(E)": "2002-09-01"}
FOR_PEOPLE = set(range(63, 79))         # their pages say "for human use"
LIST_SLIP = {54: ("G.S.R. 405(E)", "1999-06-03")}       # the list prints 3 June 1996; the notes under G.S.R. 290(E) of 2008 and G.S.R. 738(E) of 2009 print 3 June 1999
# The words of the page, where CDSCO's list prints others. A plain slip of the press inside a word (Phenecatin, cathetric) is written the usual way and named in `SLIPS`.
WORDS = {
    12: "Fixed dose combinations of Tetracycline with Vitamin C.",
    14: "Fixed Dose Combination of corticosteroid with any other drug [excluding Fixed Dose Combination of Tamsulosin HCI 0.4 mg (as film coated modified release tablet) + "
        "Deflazacort 30mg in hard gelatin capsule] for internal use except for preparations meant for meter dose inhalers and dry powder inhalers.",
    27: "Fixed dose combination of Oestrogen and Progestin (other than oral contraceptive) containing per tablet estrogen content of more than 50 mcg (equivalent to Ethinyl Estradiol) and of "
        "progestin content of more than 3 mg. (equivalent to Norethisterone Acetate) and all fixed dose combination injectable preparations containing synthetic oestrogen and progesterone.",
    29: "Fixed dose combination of Rifampicin, Isoniazid and Pyrazinamide, except those which provide daily adult dose given below: Drugs Minimum Maximum Rifampicin 450 mg. 600 mg. "
        "Isoniazid 300 mg. 400 mg. Pyrazinamide 1000 mg. 1500 mg.",
    33: "Fixed dose combination of Ethambutol with INH other than the following: INH 200 mg. with Ethambutol 600 mg.; INH 300 mg. with Ethambutol 800 mg.",
    35: "Fixed dose combination of anthelmintic with cathartic/purgative except for piperazine.",
    36: "Fixed dose combination of Salbutamol or any other drug having primarily bronchodilatory activity with centrally acting anti-tussive and/or antihistamine.",
    38: "Fixed dose combination of Metoclopramide with other drugs except combination of Metoclopramide with Aspirin/Paracetamol.",
    41: "Liquid oral tonic preparations containing glycerophosphates and/or other phosphates and/or central nervous system stimulant and such preparations containing alcohol more than 20° proof.",
    47: "Antidiarrhoeal formulations containing Phthalyl Sulphathiazole or Sulphaguanidine or Succinyl Sulphathiazole.",
    49: "Liquid Oral antidiarrhoeals or any other dosage form for paediatric use containing Diphenoxylate or Loperamide or Atropine or Belladonna including their salts or esters or metabolites "
        "Hyoscyamine or their extracts or their alkaloids.",
    52: "Patent and Proprietary Oral Rehydration Salts other than those conforming to the following parameters: (a) Patent and Proprietary Oral Rehydration Salts on reconstitution to one litre shall "
        "contain: Sodium 50 to 90 millimoles; Total osmolarity 240 to 290 milli osmoles; Dextrose : Sodium molar ratio not less than 1 : 1 and not more than 3 : 1. (b) Patent and Proprietary cereal "
        "based Oral Rehydration Salts on reconstitution to one litre shall contain: Sodium 50 to 90 millimoles; Total osmolarity not more than 290 milli osmoles; Precooked rice equivalent to not less "
        "than 50 gms and not more than 80 gms as total replacement of Dextrose. (c) Patent and Proprietary Oral Rehydration Salts (ORS) may contain amino-acids in addition to Oral Rehydration Salt "
        "conforming to the parameters specified above and labelled with the indication for \"Adult Choleratic Diarrhoea only\". (d) Patent and Proprietary Oral Rehydration Salts shall not contain mono or "
        "Polysaccharides or saccharin sweetening agent.",
    55: "Fixed dose combination of dextropropoxyphene with any other drug other than anti-spasmodics and/or non-steroidal anti-inflammatory drugs (NSAIDS).",
    62: "Parenteral preparations containing fixed dose combination of streptomycin with penicillins", 63: "Fixed dose combination of Vitamin B1, Vitamin B6 and Vitamin B12 for human use",
    76: "Phenformin for human use", 77: "Rofecoxib and its formulations for human use", 78: "Valdecoxib and its formulations for human use",
}
OTHER_WORDS = {12, 27, 35, 36, 38, 41, 49, 52}          # rows where the list says something else than the page. Rows 64 to 78 of the list also leave out "for human use" (FOR_PEOPLE). In the others of WORDS only spelling, spacing or layout differs.
SLIPS = {2: "cobinations, anti-inflamatory", 6: "Arsanic", 8: "Phenecatin", 27: "Ethinyle Estradiol", 35: "cathetric", 57: "Hydrocholride", 53: "Phynylbutazone", 67: "anti-asthamatic", 68: "Hyoscin", 69: "Belladona",
         70: "Propentheline"}
NUMBERS = {58: "The order prints both drugs as one entry, number 58.", 59: "The order prints both drugs as one entry, number 58.", 60: "The order gives it number 59."}
# What the entry said before the present words, from the pages of the older orders: (number, day, action, words). Two of them left out a combination that the present
# words cover, and a pack of that kind must not be called prohibited for those years. So these years are "not settled", with the reason in the line.
BEFORE = {
    13: [("G.S.R. 578(E)", "1983-07-23", "prohibit", "Fixed dose combinations of Hydroxyquinoline group of Drugs except preparations which are used for the treatment of diarrhoea and dysentry and for external use only")],
    15: [("G.S.R. 578(E)", "1983-07-23", "unclear", "Fixed dose combinations of Chloramphenicol for internal use except combination of Chloramphanicol and Streptomycin")],
    16: [("G.S.R. 578(E)", "1983-07-23", "prohibit", "Fixed dose combinations of Ergot")],
    29: [("G.S.R. 999(E)", "1990-12-26", "prohibit", "Fixed dose combination of Pyrazinamide with other anti tuberculer drugs except combination of Pyrazinamide with Rifampicin and INH as per recommended daily dose given below")],
    36: [("G.S.R. 69(E)", "1991-02-11", "prohibit", "Fixed dose combination of Salbutamol or any other bronchodilator with centrally acting anti-tussive and/or a antihistamine")],
    38: [("G.S.R. 69(E)", "1991-02-11", "prohibit", "Fixed dose combination of Metoclopramide with other drugs except for preparations containing metoclopramide and aspirin/paracetamol"),
         ("G.S.R. 395(E)", "1999-05-19", "prohibit", "Fixed dose combination of Metoclopramide with systemically absorbed drugs except fixed dose combination of Metoclopramide with Aspirin/Paracetamol")],
    54: [("G.S.R. 633(E)", "1995-09-13", "unclear", "Fixed dose combination of Analgin with any other drug other than anti-spasmodics")],
}
LEFT_OUT = {15: "Not settled: G.S.R. 578(E) prohibits chloramphenicol with other drugs for internal use, but leaves out chloramphenicol with streptomycin",
            54: "Not settled: G.S.R. 633(E) prohibits analgin with other drugs, but leaves out analgin with antispasmodics"}
FIRST_14 = "Fixed dose combinations of Steroids for internal use except combination of Steroids with other drugs for the treatment of Asthma"            # the page prints Staroids once
AFTER_14 = [("G.S.R. 1057(E)", "1988-11-03", 3, "Fixed dose combination of corticosteroids with any other drug for internal use"),
            ("G.S.R. 738(E)", "2009-10-09", 2, "Fixed dose combination of corticosteroid with any other drug for internal use except for preparations meant for meter dose inhalers and dry powder inhalers")]
MOVED = ("CDSCO's list prints G.S.R. 395(E) of 19 May 1999 for this entry. The page of that order prints entry 38 only. This entry is printed on page 2 of G.S.R. 69(E) of 11 February 1991.")
CORRIGENDUM = ("Later gazettes list G.S.R. 612(E) as a corrigendum, right after G.S.R. 111(E) of 22 February 1994. We have read neither, so this ban may be older than the date shown.")
TWO_DAYS = ("This order stopped manufacture on 5 March 2003, and sale and distribution only on 1 April 2003. It changes G.S.R. 732(E) of 29 October 2002, which we have not read and which had set 1 August 2003 "
            "for all of them.")
ABOUT = {27: "This order rewrote entry 27. We have not read the order that first made it, so the ban may be older than the date shown.", **{n: MOVED for n in (39, 40, 41, 42)},
         14: "The words shown are those of G.S.R. 255(E) of 7 April 2021. The history below gives the words of the earlier orders.",
         44: CORRIGENDUM, 45: CORRIGENDUM, 74: TWO_DAYS, 75: TWO_DAYS,
         54: "CDSCO's list prints 3 June 1996 for G.S.R. 405(E). Two later gazettes, of 2008 and 2009, print 3 June 1999, and we use that day. We have not read G.S.R. 405(E) itself.",
         61: "We have not read G.S.R. 444(E) itself. We have read G.S.R. 443(E) of the same day: it stops tooth pastes and tooth powders with tobacco that are made under an Ayurvedic licence.",
         78: "The order is dated 25 July 2005. CDSCO's list prints 28 July 2005, the day of the gazette issue."}


def carries(words, file, page):
    """How like these words the machine text under the picture is, at the place where it fits best, 0 to 1. None for a page without text. That text is full of mistakes, so it can only support a reading."""
    flat = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())       # noqa: E731
    printed, want = flat(pages_of(file)[page - 1]), flat(words)
    if len(printed) < 300:
        return None
    starts = {max(0, m.start() - i) for i in range(0, len(want) - 3, 4) for m in re.finditer(want[i:i + 4], printed)}
    return max((SequenceMatcher(None, printed[at:at + len(want)], want, autojunk=False).ratio() for at in starts), default=0)


def order_page(no, day, page):
    """The source of a line that rests on the order's own old page."""
    return source(find(PAGES[no, day][0]), page, f"Gazette of India, {no}, {int(day[8:])} {date.fromisoformat(day):%B %Y}")


def old_rows(file, rows):
    """Rows 1 to 78. The item number inside the order is not in the list, so the list's own row number is the item."""
    no_text, moved = [], []

    def check(row, words, src):
        part = carries(words, Path(src["file"]).name, src["page"])
        if part is None:
            no_text.append(row)
        elif part < .7:
            problems.append(f"row {row}: these words are only {part:.2f} like the text of page {src['page']} of {src['file']}: {words}")
    for r in rows[:95]:
        sr = r["sr"]
        if sr in OWN:
            continue
        nos, days = list_ref(r["ref"])
        if not nos or not days:
            problems.append(f"2018 list row {sr}: no number or date read from {r['ref']!r}")
            continue
        listed = re.sub(r"(?<=[a-z])- (?=[a-z])", "-", r["text"])
        for a, b in PRINTED.items():
            listed = listed.replace(a, b)
        no, day, page = OWN_PAGE.get(sr) or (*LIST_SLIP.get(sr, (nos[0], days[0])), None)
        if (sr in NO_PAGE) == bool(page):
            problems.append(f"2018 list row {sr}: our tables do not say whether we hold the page of {no}")
        text, src, by = WORDS.get(sr, listed), order_page(no, day, page) if page else source(file, r["page"], LIST_TITLE), "ai-reader" if page else "cdsco-list"
        slip = [no, day] != [nos[0], days[0]] and [nos[0], days[0]]
        if slip and sr != 14:
            moved.append(f"{sr} ({nos[0]} of {days[0]} is {no} of {day})")
        note = " ".join(filter(None, [f"Row {sr} of CDSCO's list of 2018.", f"The list prints: {listed}" if sr in WORDS else "",
                                      f"The page prints {SLIPS[sr]}." if sr in SLIPS else "", NUMBERS.get(sr, ""), f"The list prints {nos[0]} of {days[0]}." if slip and sr != 14 else ""]))
        how = ROWS[sr]
        how = how if isinstance(how, list) else [how]
        what = f"Prohibited by {no}, in these words: “{FIRST_14}”" if sr == 14 else f"Prohibited by {no}, which rewrote the entry" if sr in BEFORE or sr == 27 else None
        if page:
            check(sr, FIRST_14 if sr == 14 else text, src)
        for n, h in enumerate(how):
            k = make_key(no, day, f"{sr}{'ab'[n] if len(how) > 1 else ''}")
            s = subject(k, text, h["ings"], h["match"], h.get("form"), "human" if sr in FOR_PEOPLE else "both", ours=h.get("ours", False))
            if h.get("ours") or h["match"] == "class" and not h["ings"]:
                s["question"] = NAMES
            for old, made, action, words in BEFORE.get(sr, []):
                before = order_page(old, made, 2)
                check(sr, words, before)
                add(action, old, made, [{"key": k}], before, "ai-reader", what=LEFT_OUT.get(sr) or f"Prohibited by {old}, in these words: “{words}”", note=f"Entry {sr} of the table, as printed: {words}.",
                    eid=make_key(old, made, sr))
            add("prohibit", no, day, [s], src, by, what=what, effective=STARTS.get(no), question=ABOUT.get(sr), eid=k, note=note, listed_as=slip if slip and sr != 14 else None)
        if sr == 14:                # G.S.R. 255(E) of 2021 tells the whole story of this entry, so it stands under the first order, with the words of the last one
            for new, made, at, words in AFTER_14:
                src = order_page(new, made, at)
                check(sr, words, src)
                add("amend", new, made, [{"key": k}], src, "ai-reader", what=f"Changed by {new}, in these words: “{words}”")
            s["shown_from"] = source(find("GSR_255"), 3)
            check(sr, text, s["shown_from"])
            add("amend", "G.S.R. 255(E)", "2021-04-07", [{"key": k}], s["shown_from"], "text-layer", what="Changed by G.S.R. 255(E): one combination, tamsulosin 0.4 mg + deflazacort 30 mg, is taken out",
                acts_on=[{"notification_no": "G.S.R. 578(E)", "date": "1983-07-23"}])
    done = [sr for sr in range(1, 79) if sr in OWN_PAGE]
    report.append(f"2018 list, rows 1 to 78: {len(done)} compared with the order's own page, {len(NO_PAGE)} known only from the list ({', '.join(map(str, sorted(NO_PAGE)))}); "
                  f"the list has other words than the page in rows {', '.join(map(str, sorted(OTHER_WORDS)))}; another order or another day in rows {', '.join(moved)}")
    report.append(f"    read on the picture alone, because the page has no text under it: rows {', '.join(map(str, dict.fromkeys(no_text)))}")


LIST_TITLE = "CDSCO, List of Banned Drugs, 1 January 2018"


def names(text):
    return tuple(sorted(i["name"] for i in ingredients(text)))


# These two orders of 2016 name other drugs than the English operative sentence of the order of 2018 that replaces them. The opening words of the order of 2018 name the right ones, so the
# order of 2016 belongs to that entry (see ALSO_PRINTED). A third, S.O. 826(E), was a misprint in S.O. 4489(E), which S.O. 4973(E) corrects (see `swapped`).
SECOND = {"S.O. 881(E)", "S.O. 1009(E)"}
NO_PLUS = {"S.O. 1043(E)": "Levothyroxine + pyridoxine + nicotinamide"}        # row 434 of the list leaves out the first plus sign
GAZETTE_2016 = "Gazette of India, S.O. 705(E) to 1048(E), 10 March 2016"


def gazette_2016():
    """{number: (page, words)} of the 344 orders of 10 March 2016, read by the frozen rules from the text of their own gazette."""
    file, out = find("2016-Mar-10_2016_03_10_S_O_705"), {}
    for o in split_orders(pages_of(file)):
        r = extract_fields(o["text"])
        no, page = o["no"], operative_page(file, o)
        if no == "S.O. 827(E)" and "927(अ)" in pages_of(file)[o["pages"][0] - 1]:
            no = "S.O. 927(E)"
            report.append(f"S.O. 927(E) of 2016: the English half of page {page} misprints it as S.O. 827(E); the Hindi half and CDSCO's list say 927.")
        if no in out or o["date"] != "2016-03-10" or r["action"] != "prohibit" or len(r["drugs"]) != 1:
            problems.append(f"{no} of {o['date']}: not one prohibition of 10 March 2016, or there twice")
        # three slips of the text layer: a word of the sentence before the first drug, and one letter too many
        text = re.sub(r"^(?:ixed dose combination of|fixed dose) ", "", r["drugs"][0]["text"]).replace("Furazolidonee", "Furazolidone")
        out[no] = (page, re.sub(r"\s*\+\s*", " + ", text))
    if (missing := set(range(705, 1049)) - {int(re.search(r"\d+", n)[0]) for n in out}) or len(out) != 344:
        problems.append(f"gazette of 10 March 2016: {len(out)} orders read, missing {sorted(missing)}")
    return file, out


def alike(a, b):
    """Do two texts name the same drugs? Spelling, spacing and capital I read as small l do not count."""
    flat = lambda t: [re.sub(r"[^a-z]", "", x.lower()).replace("lodo", "iodo") for x in re.split(r"\+|&|,|\band\b", re.sub(r"^(?:Combikit|Fixed Dose Combinations) Of ", "", t, flags=re.I))]      # noqa: E731
    near = lambda x, ys: any(x in y or y in x or SequenceMatcher(None, x, y).ratio() > .75 for y in ys)      # noqa: E731
    a, b = [x for x in flat(a) if x], [x for x in flat(b) if x]
    return len(a) == len(b) and all(near(x, b) for x in a) and all(near(x, a) for x in b)


def link_2016(file, rows, list_2023):
    """The 344 orders of 2016 and the five of 2017 each belong to the chain of the order that replaced them. The orders of 2016 are read from their own gazette and compared with the list."""
    later = {a["notification_no"]: e["subjects"] for e in events if e["date"] == "2018-09-07" for a in e["acts_on"]}
    by_names = {names(t): k for k, t in list_2023}
    held, gazette = gazette_2016()
    left, differ, fifteen, spelled, got = [], [], [], 0, set()
    for r in rows[95:]:
        (no, *_), (day, *_) = list_ref(r["ref"])
        got.add(int(re.search(r"\d+", no)[0]))
        page, text = gazette.get(no, (None, r["text"]))
        if page and day != "2016-03-10":
            problems.append(f"{no}: the list prints {day}, the gazette 10 March 2016")
        if not alike(text, NO_PLUS.get(no, r["text"])):
            problems.append(f"{no}: the list names {r['text']!r}, the order names {text!r}")
        spelled += names(text) != names(r["text"])
        into = later.get(no, [])
        k = into[no in SECOND]["key"] if into else None
        if into and not alike(text, into[no in SECOND]["text"]):
            differ.append((no, text, k.split("|")[0], into[no in SECOND]["text"]))
        if not k:
            fifteen.append(no)
            k = by_names.get(names(r["text"])) or MORE_2023.get(no)
        if not k:
            left.append((no, text))
            k = make_key(no, day)
        s = {"key": k} if k != make_key(no, day) else subject(k, text, scope="for human use")
        note = f"Row {r['sr']} of CDSCO's list of 2018: {r['text']}"
        if page:
            add("prohibit", no, day, [s], source(held, page, GAZETTE_2016), "text-layer", note=note)
        else:
            add("prohibit", no, day, [s], source(file, r["page"], LIST_TITLE), "cdsco-list", note=note)
        if no in SECOND:
            into[0]["question"] = f"{no} of 2016, the order this one replaces, names another combination: {text}."
    want = set(range(705, 1049)) | set(range(1851, 1856))
    report.append(f"2018 list, rows 96 to 444: S.O. 705 to 1048 and 1851 to 1855 = {len(want)} orders, read {len(got)}, missing {sorted(want - got) or 'none'}")
    report.append(f"    {len(gazette)} of them compared with their own gazette of 10 March 2016: number and date the same in all, the same drugs in all, {spelled} spelled differently; "
                  f"known only from the list: {len(got) - len(gazette)}")
    report.append(f"orders of 2016 that no order of 2018 cites: {len(fifteen)} ({', '.join(re.search(r'[0-9]+', n)[0] for n in fifteen)}); back in 2023: {len(fifteen) - len(left)}; "
                  f"left: {', '.join(n + ' ' + t for n, t in left) or 'none'}")
    report.append(f"another combination in the order of 2016 than in the order of 2018 that cites it: {len(differ)}")
    report.extend(f"    {no}: \"{old}\"; {new_no}: \"{new}\"" for no, old, new_no, new in differ)
    return fifteen, differ


# Spelled differently in the two lists, compared by eye.
MORE_2023 = {n: f"{k}|2023-06-02" for n, k in (("S.O. 712(E)", "S.O. 2394(E)"), ("S.O. 869(E)", "S.O. 2397(E)"), ("S.O. 922(E)", "S.O. 2399(E)"), ("S.O. 930(E)", "S.O. 2401(E)"), ("S.O. 978(E)", "S.O. 2403(E)"))}


def list_14():
    file, out = find("14_FDCs"), []
    with pdfplumber.open(FILES[file]["path"]) as d:
        rows = [r for p in d.pages for t in p.extract_tables() for r in t if re.match(r"\d+\.", r[0] or "")]
    for sr, text, ref in rows:
        no, day = (x[0] for x in list_ref(ref))
        text = re.sub(r"\s*\+\s*", " + ", clean(text))
        k = make_key(no, day)
        kw = {}
        if no == "S.O. 2406(E)":        # four strengths, each printed as a whole set
            sets = [[100, 40, 2.5, 0.9], [125, 55, 4, 1], [110, 46, 3, 0.9], [130, 55, 3, 0.5]]
            kw = dict(form="syrup", ings=[{"name": n, "strength": [{"op": "=", "value": s[i], "unit": "mg"} for s in sets]}
                                          for i, n in enumerate(("ammonium chloride", "sodium citrate", "chlorpheniramine", "menthol"))])
        elif re.search(r"syrup$", text, re.I):
            kw = dict(form="syrup")
        elif "dispersible" in text:
            kw = dict(form="tablet", ings=["nimesulide", "paracetamol"])
        s = subject(k, text, scope="for human use", **kw)
        if "dispersible" in text:
            s["question"] = "The list names dispersible tablets only. We show this order for every tablet of nimesulide with paracetamol, so check the pack: it may not cover a tablet that is not dispersible."
        add("prohibit", no, day, [s], source(file, 1, "CDSCO, list of 14 combinations prohibited on 2 June 2023"), "cdsco-list")
        out.append((k, re.sub(r"\s*\(100mg.*$", "", text)))
    got = {int(re.search(r"\d+", k)[0]) for k, _ in out}
    report.append(f"2023 list: S.O. 2394 to 2407 = 14 orders, read {len(got)}, missing {sorted(set(range(2394, 2408)) - got) or 'none'}")
    return out


# ---- 3. orders that stand alone ----------------------------------------------------------------------------------------------------------
def one(part, action, no, day, items, page, acts_on=None, quote=None, **kw):
    """An order with a text layer. Every quoted text must be printed on the page, letter for letter. `quote`: the words that change another order."""
    file = find(part)
    letters = lambda t: re.sub(r"[\W_]+", "", t).lower()        # noqa: E731
    printed = letters(" ".join(pages_of(file)))
    if quote and letters(quote) not in letters(pages_of(file)[page - 1]):
        problems.append(f"{no}: the words {quote!r} are not printed like this on page {page} of {file}")
    subs = []
    for n, it in enumerate(items, 1):
        it = dict(it)
        item = it.pop("item", n if len(items) > 1 else None)
        if "text" not in it:
            subs.append(it)
            continue
        if letters(it["text"]) not in printed:
            problems.append(f"{no}: the text {it['text']!r} is not printed like this in {file}")
        question = it.pop("question", None)
        subs.append(subject(make_key(no, day, item), **it) | ({"question": question} if question else {}))
    add(action, no, day, subs, source(file, page), kw.pop("read_by", "text-layer"), acts_on=[{"notification_no": a, "date": b} for a, b in acts_on or []], **kw)
    return subs


UNDER_4 = "The manufacturer must print the warning \"fixed dose combination shall not be used in children below four years of age\" on the label and package insert or the promotional literature."
FOOD_ANIMALS = "For food producing animals, poultry, aqua farming and animal feed supplements."
ANIMAL_GROUPS = [                       # S.O. 4338(E), part 1: the group as printed and the drugs we know in it
    ("i", "Ureidopenicillins", ["piperacillin"]), ("iv", "Siderophore cephalosporins", ["cefiderocol"]), ("v", "Carbapenems", ["meropenem", "imipenem", "ertapenem", "doripenem"]),
    ("vi", "Penems", ["faropenem"]), ("vii", "Monobactams", ["aztreonam"]), ("viii", "Glycopeptides", ["vancomycin", "teicoplanin"]), ("ix", "Lipopeptides", ["daptomycin"]),
    ("x", "Oxazolidinones", ["linezolid", "tedizolid"]), ("xiii", "Glycylcyclines", ["tigecycline"])]
ANIMAL_DRUGS = {"1": [("ii", "Ceftobiprole"), ("iii", "Ceftaroline"), ("xi", "Fidaxomicin"), ("xii", "Plazomicin"), ("xiv", "Eravacycline"), ("xv", "Omadacycline")],
                "2": list(zip("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii".split(),
                              ["Amantadine", "Baloxavir marboxil", "Celgosivir", "Favipiravir", "Galidesivir", "Lactimidomycin", "Laninamivir", "Methisazone/ Metisazone", "Molnupiravir", "Nitazoxanide",
                               "Oseltamivir", "Peramivir", "Ribavirin", "Rimantadine", "Tizoxanide", "Triazavirin", "Umifenovir", "Zanamivir"]))}


TB_KIT, MALARIA_KIT = "serodiagnostic test for tuberculosis", "malaria antibody rapid test"        # our short names, see data/aliases.json


def corrections():
    """Three corrections in one gazette of 25 September 2018, in English only. Each names a line of the English version of an order of 7 September 2018."""
    def fix(n, target, page, old, new, subjects, word="word"):
        quote = f"vide number {target} dated the 7th September, 2018 (English version), in line number {n} for the {word} ‘{old}’ read ‘{new}’"
        return dict(items=subjects, page=page, acts_on=[(target, "2018-09-07")], quote=quote)
    day, file = "2018-09-25", "S_O_4972"
    one(file, "correct", "S.O. 4972(E)", day, **fix(3, "S.O. 4707(E)", 1, "4607", "4707", [{"key": "S.O. 4707(E)|2018-09-07"}], "figures"),
        what="Corrected by S.O. 4972(E): the English half printed the number 4607, read 4707")
    k = "S.O. 4489(E)|2018-09-07"
    one(file, "correct", "S.O. 4973(E)", day, **fix(5, "S.O. 4489(E)", 1, "Chloramphenicol", "Clotrimazole", [
        {"key": k + "#1", "effect": "prohibited", "what": "Prohibited by S.O. 4489(E) as corrected by S.O. 4973(E): for chloramphenicol read clotrimazole"},
        {"key": k + "#2", "effect": "unknown", "what": "Not settled: S.O. 4973(E) says that S.O. 4489(E) should read clotrimazole, not chloramphenicol"}]),
        note="Line 5 is the opening of the order. The sentence that makes the order (page 180 of that gazette) and the Hindi text print chloramphenicol too and are not named in the correction.")
    one(file, "correct", "S.O. 4974(E)", day, **fix(6, "S.O. 4667(E)", 2, "Dimethieone", "Dimethicone", [{"key": "S.O. 4667(E)|2018-09-07"}]),
        what="Corrected by S.O. 4974(E): for dimethieone read dimethicone", note="Line 6 is the opening of the order. The sentence that makes it has the same misprint. Dimethieone is not the name of another drug.")


def single_orders():
    X = "contains"
    oxy = one("GSR_411", "restrict", "G.S.R. 411(E)", "2018-04-27", [dict(
        text="The manufacture of Oxytocin formulations for domestic use shall be by public sector undertakings or companies only", ings=["oxytocin"], match=X, species="both",
        cond="The order says that only public sector companies may make it for sale in India, and that the label must carry a barcode. Import is prohibited separately by G.S.R. 390(E).")], 2,
        effective="2018-09-01", acts_on=[("G.S.R. 29(E)", "2014-01-17")], note="Printed with 1 July 2018 as its first day. G.S.R. 602(E) of 29 June 2018 made that 1 September 2018. "
        "The Delhi High Court stayed it on 31 August 2018, so that day changed nothing. The clause against sale by retail chemists was taken out by G.S.R. 794(E) before it took force.")
    # The words of this line must not name G.S.R. 411(E): the orders room takes the first line that names an order for that order's own.
    one("GSR_602", "amend", "G.S.R. 602(E)", "2018-06-29", [{"key": oxy[0]["key"]}], 2, [("G.S.R. 411(E)", "2018-04-27")], what="Changed by G.S.R. 602(E): the order starts on 1 September 2018, not on 1 July 2018",
        quote="for the words and figures “the first day of July, 2018” the following words and figures “the first day of September, 2018” shall be substituted")
    one("2018-Aug-21_", "amend", "G.S.R. 794(E)", "2018-08-21", [{"key": oxy[0]["key"]}], 2, [("G.S.R. 411(E)", "2018-04-27")],
        what="Changed by G.S.R. 794(E): the clauses on whom the makers may supply and on retail chemists are replaced")
    one("2018-Aug-21_", "notice", "G.S.R. 795(E)", "2018-08-21", [{"key": oxy[0]["key"]}], 3, what="Noted: G.S.R. 795(E) moves oxytocin from Schedule H to Schedule H1 from 1 September 2018",
        quote="In Schedule H the entry at serial number 382 relating to Oxytocin shall be omitted", effective="2018-09-01")
    imp = "Import only, under section 10A."
    ox_imp = one("GSR_390", "prohibit", "G.S.R. 390(E)", "2018-04-24", [dict(text="Oxytocin and its formulation in any name or manner", ings=["oxytocin"], match="class", species="both", cond=imp)], 2,
                 [("G.S.R. 577(E)", "1983-07-23")], what="Prohibited by G.S.R. 390(E): import only")
    one("G_S_R_52_E", "amend", "G.S.R. 52(E)", "2020-01-27", [{"key": ox_imp[0]["key"]}], 2, [("G.S.R. 577(E)", "1983-07-23")], what="Changed by G.S.R. 52(E): reference standards for testing may be imported")
    one("GSR_762", "amend", "G.S.R. 762(E)", "2021-10-27", [{"key": ox_imp[0]["key"]}], 2, [("G.S.R. 577(E)", "1983-07-23")], what="Changed by G.S.R. 762(E): the raw drug may be imported to make goods for export only")
    one("GSR_180", "prohibit", "G.S.R. 180(E)", "2020-03-16", [
        dict(text="Chenodeoxycholic acid extracted and prepared from porcine sources", ings=["chenodeoxycholic acid"], match="class", species="both", cond=imp, item=14),
        dict(text="Ursodeoxycholic acid extracted and prepared from porcine sources", ings=["ursodeoxycholic acid"], match="class", species="both", cond=imp, item=15)], 2,
        [("G.S.R. 577(E)", "1983-07-23")], what="Prohibited by G.S.R. 180(E): import only")
    # The gazette of 7 June 2012 is a scan with machine text under the picture ("Section lOA"), so both orders were read by eye and wait for a second reading.
    # The same tests can be named in two orders: section 26A stops making and selling them in India, section 10A stops import.
    # The second also comes up for a test that is typed without its kind, because a pack or a person may not say "antibody". It never gives a verdict.
    eye = dict(read_by="patram-pending", status="review")
    one("GSR_433", "prohibit", "G.S.R. 432(E)", "2012-06-07", [dict(text="Serodiagnostic test kits for diagnosis of tuberculosis", ings=[TB_KIT], match=X, species="both", item=91,
        cond="The order names serodiagnostic kits only. Import is prohibited separately by G.S.R. 433(E).")], 1, eid=make_key("G.S.R. 432(E)", "2012-06-07", 91),
        note="Row 91 of CDSCO's list of 2018 is this order and gives the item number. Read on the page in English and in Hindi: making for sale, distribution and use are prohibited.", **eye)
    one("GSR_433", "prohibit", "G.S.R. 433(E)", "2012-06-07", [dict(text="Serodiagnostic test kits for diagnosis of tuberculosis", ings=[TB_KIT, "tuberculosis test"], match="class", species="both", cond=imp)
        | {"question": "This entry also comes up when only a test for tuberculosis is typed. The order names serodiagnostic kits only. Making and selling those is prohibited by G.S.R. 432(E)."}], 2, [("G.S.R. 577(E)", "1983-07-23")],
        what="Prohibited by G.S.R. 433(E): import only", note="Adds number 11 to the table of G.S.R. 577(E) of 23 July 1983. The footnote, in English and in Hindi, gives G.S.R. 884(E) of 11 December 2009 as the "
        "principal notification. That is a slip in the gazette: G.S.R. 884(E) is itself a change to G.S.R. 577(E).", **eye)
    # Three older additions to the same table. Numbers 1 to 5 stand in G.S.R. 577(E) itself, which is not in our folder.
    table = [("G.S.R. 577(E)", "1983-07-23")]
    one("G_S_R_48_E", "prohibit", "G.S.R. 48(E)", "1984-01-31", [dict(text="Methaqualone", ings=["methaqualone"], match="class", species="both", cond=imp)], 2, table,
        what="Prohibited by G.S.R. 48(E): import only", note="Adds number 6 to the table of G.S.R. 577(E) of 23 July 1983. Read in English and in Hindi. Making and selling are prohibited by G.S.R. 49(E) of the same day.", **eye)
    one("G_S_R_303_E", "prohibit", "G.S.R. 303(E)", "1991-06-07", [dict(text="Chloral Hydrate as a drug", ings=["chloral hydrate"], match="class", species="both", cond=imp)], 3, table,
        what="Prohibited by G.S.R. 303(E): import only", note="Adds number 7 to the table of G.S.R. 577(E) of 23 July 1983. The order runs over pages 2 and 3. Read in English and in Hindi. Making and selling are prohibited by G.S.R. 304(E) of the same day.", **eye)
    one("G_S_R_498_E_dt_14_08_1998", "prohibit", "G.S.R. 498(E)", "1998-08-14", [
        dict(text="Mepacrine Hydrocholride (Quinacrine and its salts) in any dosage form for use for female sterilization or contraception", ings=["mepacrine"], match="class", species="both", cond=imp, item=8),
        dict(text="Fenfluramine and Dexfenfluramine", ings=["fenfluramine", "dexfenfluramine"], match="class", species="both", cond=imp, item=9)], 2, table,
        what="Prohibited by G.S.R. 498(E): import only", note="Adds numbers 8 and 9 to the table of G.S.R. 577(E) of 23 July 1983. The page is in English only and prints hydrocholride. Making and selling are prohibited by G.S.R. 499(E) of the same day.", **eye)
    one("G_S_R_1074", "prohibit", "S.O. 1352(E)", "2018-03-23", [dict(text="Antibody Detecting Rapid Diagnostic Tests for routine diagnosis of malaria", ings=[MALARIA_KIT], match=X, species="both",
        cond="The order names tests that look for antibodies. Tests that look for antigens are another kind and are not named. Import is prohibited separately by G.S.R. 1074(E).")], 2)
    one("G_S_R_1074", "prohibit", "G.S.R. 1074(E)", "2018-10-30", [dict(text="Antibody Detecting Rapid Diagnostic Tests for routine diagnosis of Malaria", ings=[MALARIA_KIT, "malaria test"], match="class",
        species="both", cond=imp) | {"question": "This entry also comes up when only a test for malaria is typed. The order does not name tests that look for antigens. It names tests that look for "
        "antibodies, and making and selling those is prohibited by S.O. 1352(E)."}], 5,
        [("G.S.R. 577(E)", "1983-07-23")], what="Prohibited by G.S.R. 1074(E): import only", note="Adds number 13 to the table of G.S.R. 577(E) of 23 July 1983.")
    one("GSR_219", "restrict", "G.S.R. 219(E)", "2020-03-26", [dict(
        text="any preparation containing the drug Hydroxychloroquine", ings=["hydroxychloroquine"], match=X, species="both",
        cond="Retail sale only on the conditions for Schedule H1 drugs: a prescription, and a record kept by the shop.")], 2)
    one("S_O_6161", "restrict", "S.O. 6161(E)", "2018-12-13", [dict(text="Buclizine and its formulations", ings=["buclizine"], match=X, cond="The label must say \"Not to be used as appetite stimulant\".")], 2)
    one("S_O_697", "revoke", "S.O. 697(E)", "2019-02-05", [{"key": "S.O. 4616(E)|2018-09-07"}], 2, [("S.O. 4616(E)", "2018-09-07")])
    one("S_O_2607", "prohibit", "S.O. 2607(E)", "2019-07-19", [dict(text="Colistin and its formulations", ings=["colistin"], match=X, species="animal", cond=FOOD_ANIMALS)], 2)
    one("S_O_3448", "prohibit", "S.O. 3448(E)", "2023-07-31", [dict(text="Ketoprofen and its formulations for animal use", ings=["ketoprofen"], match=X, species="animal"),
                                                               dict(text="Aceclofenac and its formulations for animal use", ings=["aceclofenac"], match=X, species="animal")], 2)
    one("S_O_476", "revoke", "S.O. 476(E)", "2024-02-05", [{"key": f"G.S.R. 144(E)|2017-02-17#{n}"} for n in (1, 2)], 2, [("G.S.R. 144(E)", "2017-02-17")])
    f = find("S_O_476")
    add("restrict", "G.S.R. 144(E)", "2017-02-17", [subject(make_key("G.S.R. 144(E)", "2017-02-17", n), t, match=X, species="both") for n, t in ((1, "Oseltamivir"), (2, "Zanamivir"))],
        source(f, 2), "text-layer", "review", note="Only known from S.O. 476(E), which withdraws it, and from the title CDSCO gives that order.",
        question="G.S.R. 144(E) itself was not read. We know it from the order that withdrew it.")
    one("G_S_R_95", "notice", "G.S.R. 95(E)", "2024-02-05", [{"key": f"G.S.R. 144(E)|2017-02-17#{n}"} for n in (1, 2)], 2, what="Noted: G.S.R. 95(E) puts the drug in Schedule H1, so a prescription is needed")
    for n, combo, cond in ((3266, "Naproxen IP 375mg + Esomeprazole Magnesium Trihydrate IP 20mg Capsule or Tablet", None), (3267, "Naproxen IP 250/500mg + Pantoprazole IP 20mg hard gelatin Capsules or Tablets", None)):
        file = find("S_O_3266")
        o = next(o for o in split_orders(pages_of(file)) if o["no"] == f"S.O. {n}(E)")
        body = re.sub(r"\s+(?:hard gelatin\s+)?Capsules?\s+or\s+Tablets?$", "", combo)
        one("S_O_3266", "restrict", f"S.O. {n}(E)", "2024-08-12", [dict(text=combo, ings=ingredients(body), form="capsule, tablet", scope="for human use", cond=conditions(o["text"]))], operative_page(file, o))
    one("S_O_3284", "prohibit", "S.O. 3284(E)", "2024-08-12", [dict(text="S(+) Etodolac + Paracetamol", ings=["s-etodolac", "paracetamol"], scope="for human use")], 3, [("S.O. 4706(E)", "2018-09-07")])
    one("S_O_5633", "prohibit", "S.O. 5633(E)", "2024-12-30", [dict(text="Nimesulide and its formulation for animal use", ings=["nimesulide"], match=X, species="animal")], 2)
    one("S_O_1717", "restrict", "S.O. 1717(E)", "2025-04-15", [dict(text="Chlorpheniramine Maleate + Phenylephrine Hydrochloride", scope="for human use", age=4, cond=UNDER_4)], 2)
    one("S_O_6091", "prohibit", "S.O. 6091(E)", "2025-12-29", [dict(
        text="All oral formulations containing Nimesulide above 100 mg in immediate release dosage form", ings=[{"name": "nimesulide", "strength": {"op": ">", "value": 100, "unit": "mg"}}],
        match=X, form="oral, immediate release", scope="for human use")], 2)
    one("S_O_4595", "restrict", "S.O. 4595(E)", "2026-08-18", [dict(
        text="all formulations of fixed dose combinations containing Chlorpheniramine Maleate and Phenylephrine Hydrochloride", ings=["chlorpheniramine", "phenylephrine"], match=X,
        scope="for human use", age=4, cond=UNDER_4)], 3, [("S.O. 1717(E)", "2025-04-15")],
        question="This order starts on the day it was published. The gazette issue is dated 19 August 2026 and went online on 21 August 2026. The Delhi High Court counts from 18 August 2026, the date on the order, and so do we.")
    animals = [dict(text=t, ings=[t.split("/")[0]], match=X, species="animal", item=f"{p}.{r}") for p, L in ANIMAL_DRUGS.items() for r, t in L]
    animals += [dict(text=t, ings=[d], match=X, species="animal", item=f"1.{r}-{d}", ours=True) for r, t, L in ANIMAL_GROUPS for d in L]
    subs = []
    for part, page in (("1", 3), ("2", 4)):         # antibiotics are printed on page 3, antivirals on page 4
        subs += one("S_O_4338", "prohibit", "S.O. 4338(E)", "2025-09-23", [a for a in animals if a["item"].startswith(part + ".")], page, [("S.O. 2298(E)", "2025-05-22")],
                    eid=make_key("S.O. 4338(E)", "2025-09-23", part))
    one("S_O_2298", "draft", "S.O. 2298(E)", "2025-05-22", [{"key": s["key"]} for s in subs], 4, what="Draft: S.O. 2298(E) asks for objections")
    one("S_O_4996", "draft", "S.O. 4996(E)", "2026-09-03", [dict(text="Carboxypenicillins", ings=[], match="class", species="animal"), dict(text="Phosphonic acid derivatives", ings=[], match="class", species="animal")], 2)
    rearing = dict(match=X, species="animal", cond="For use in any food producing animal rearing system. The order stops import, making, sale and distribution.")
    one("S_O_1158", "prohibit", "S.O. 1158(E)", "2025-03-12", [dict(text="Chloramphenicol and its formulations", ings=["chloramphenicol"], item=1, **rearing)]
        + [dict(text="Nitrofurans and its formulations", ings=[d], item=f"2-{d}", ours=d != "nitrofuran", **rearing) for d in ("nitrofuran", "furazolidone", "nitrofurantoin", "nitrofurazone", "furaltadone")], 2,
        note="Read on the page in Hindi (page 1) and English (page 2). The Hindi half prints section 26 where the English half prints section 26A.")


# ---- 4. scans, read once by eye ---------------------------------------------------------------------------------------------------------
def scans():
    pend = dict(read_by="patram-pending", status="review")
    X = "contains"

    def scan(name, action, no, day, items, page, **kw):
        subs = [subject(make_key(no, day, n if len(items) > 1 else None), **it) if "text" in it else it for n, it in enumerate(items, 1)]
        add(action, no, day, subs, source(name + ".pdf", page, f"Gazette of India, {no}, {int(day[8:])} {date.fromisoformat(day):%B %Y}"), **pend, **kw)

    def h(text, *ings, **kw):
        return dict(text=text, ings=list(ings), match=kw.pop("match", X), **kw)

    scan("GSR-499E-2008", "prohibit", "G.S.R. 499(E)", "2008-07-04", [h("Diclofenac and its formulations for animal use", "diclofenac", species="animal")], 1)
    scan("GSR-885E-2009", "prohibit", "G.S.R. 885(E)", "2009-12-11", [h("Rimonabant and its formulations for human use", "rimonabant")], 2, note="CDSCO's list of 2018 prints this order as G.S.R. 884(E).")
    # The link on CDSCO's gazette page for G.S.R. 884(E) opens G.S.R. 702(E) of 24 October 2013. The copy on its Drugs Rules page is the right gazette: a picture, read in both languages.
    f = find("G_S_R_884")
    rimonabant = subject(make_key("G.S.R. 884(E)", "2009-12-11"), "Rimonabant", ["rimonabant"], "class", species="both", cond="Import only, under section 10A.") | {
        "question": "The English half of G.S.R. 884(E) gives its purpose as stopping import. The Hindi half says making, sale and distribution there. Both halves act under section 10A and add the drug to the import list. "
                    "Making and selling are prohibited by G.S.R. 885(E) of the same day."}
    add("prohibit", "G.S.R. 884(E)", "2009-12-11", [rimonabant],
        source(f, 1, "Gazette of India, G.S.R. 884(E), 11 December 2009"), **pend, acts_on=[{"notification_no": "G.S.R. 577(E)", "date": "1983-07-23"}], what="Prohibited by G.S.R. 884(E): import only",
        note="Adds number 10 to the table of G.S.R. 577(E) of 23 July 1983. The ban on making and selling is G.S.R. 885(E) of the same day.")
    scan("GSR-910E-2010", "prohibit", "G.S.R. 910(E)", "2010-11-12", [h("Rosiglitazone and its formulations for human use", "rosiglitazone")], 1)
    scan("GSR-82E-2011", "prohibit", "G.S.R. 82(E)", "2011-02-10", [
        h("Nimesulide formulations for human use in children below 12 years of age", "nimesulide", age=12), h("Cisapride and its formulations for human use", "cisapride"),
        h("Phenylpropanolamine and its formulations for human use", "phenylpropanolamine"),
        h("Human Placental Extract and its formulations for human use", "human placental extract",
          cond="Except topical application for wound healing and injection for pelvic inflammatory disease (G.S.R. 418(E) of 30 May 2011)."),
        h("Sibutramine and its formulations for human use", "sibutramine"), h("R-Sibutramine and its formulations for human use", "r-sibutramine")], 1)
    scan("GSR-218E-2011", "prohibit", "G.S.R. 218(E)", "2011-03-16", [
        h("Gatifloxacin formulation for systemic use in human by any route including oral and injectable", "gatifloxacin", form="oral, injection"),
        h("Tegaserod and its formulations for human use", "tegaserod")], 1)
    scan("GSR-418E-2011", "amend", "G.S.R. 418(E)", "2011-05-30", [{"key": "G.S.R. 82(E)|2011-02-10#4"}], 2, acts_on=[{"notification_no": "G.S.R. 82(E)", "date": "2011-02-10"}],
         what="Changed by G.S.R. 418(E): two uses are taken out of the ban, wound healing on the skin and injection for pelvic inflammatory disease")
    scan("GSR-752E-2011", "suspend", "G.S.R. 752(E)", "2011-10-12", [h("Letrozole for induction of ovulation in anovulatory infertility", "letrozole", cond="The 2011 order was about one use only: induction of ovulation in anovulatory infertility.")], 1)
    piog = "The pack insert must say that the drug is not the first line of therapy for diabetes, and carry the box warning on bladder cancer and heart failure."
    scan("GSR-379E-2013", "suspend", "G.S.R. 379(E)", "2013-06-18", [h("Pioglitazone and all formulations containing Pioglitazone for human use", "pioglitazone", cond=piog)], 1)
    scan("GSR-520E-2013", "revoke", "G.S.R. 520(E)", "2013-07-31", [{"key": "G.S.R. 379(E)|2013-06-18"}], 3, acts_on=[{"notification_no": "G.S.R. 379(E)", "date": "2013-06-18"}],
         what="Withdrawn by G.S.R. 520(E), with conditions for the pack insert")
    scan("GSR-378E-2013", "suspend", "G.S.R. 378(E)", "2013-06-18", [h("Analgin and all formulations containing Analgin for human use", "analgin", cond="Only with the conditions in G.S.R. 86(E) of 13 February 2014.")], 2)
    scan("GSR-377E-2013", "suspend", "G.S.R. 377(E)", "2013-06-18", [{"key": "G.S.R. 498(E)|2014-07-11"}], 2)
    f = find("GSR_558")          # a picture. Rule 105 of the Drugs and Cosmetics Rules, so sections 12 and 33, not 26A
    one_dose = subject(make_key("G.S.R. 558(E)", "2015-07-17"), "Diclofenac injection for human use shall be in single unit dose pack only", ["diclofenac"], form="injection", cond="An injection for people may be sold only in packs that hold a single dose. For animals the drug is prohibited by G.S.R. 499(E).")
    add("restrict", "G.S.R. 558(E)", "2015-07-17", [one_dose | {"question": "This order changes rule 105 of the Drugs and Cosmetics Rules. We read the order, not the text of the rule as it stands today."}],
        source(f, 2, "Gazette of India, G.S.R. 558(E), 17 July 2015"), **pend, note="A new proviso to rule 105, sub-rule (2), in force from the day it was printed. Read in English and in Hindi.")
    f = "GSR-498E-2014.pdf"
    add("prohibit", "G.S.R. 498(E)", "2014-07-11", [subject(make_key("G.S.R. 498(E)", "2014-07-11"), "Fixed dose combination of Flupenthixol and Melitracen for human use", ["flupenthixol", "melitracen"])],
        source(f, 2, "Gazette of India, G.S.R. 498(E), 11 July 2014"), "text-layer", acts_on=[{"notification_no": "G.S.R. 377(E)", "date": "2013-06-18"}])
    add("revoke", "G.S.R. 86(E)", "2014-02-13", [{"key": "G.S.R. 378(E)|2013-06-18"}], source(find("G_S_R_86_E"), 2, "Gazette of India, G.S.R. 86(E), 13 February 2014"), "text-layer",
        acts_on=[{"notification_no": "G.S.R. 378(E)", "date": "2013-06-18"}], what="Withdrawn by G.S.R. 86(E), with conditions",
        note="The makers have to print in the pack insert and in their literature that the drug is for severe pain or pain due to tumour, and for bringing down the temperature when other antipyretics fail.")
    add("suspend", "G.S.R. 332(E)", "2013-05-23", [subject("G.S.R. 332(E)|2013-05-23", "Dextropropoxyphene and formulations containing Dextropropoxyphene for human use", ["dextropropoxyphene"], X,
                                                           cond="For cancer pain only, not more than 300 mg a day (G.S.R. 367(E) of 13 April 2017).")],
        source(find("G_S_R_332_E"), 1, "Gazette of India, G.S.R. 332(E), 23 May 2013"), "text-layer", note="The page prints the first word as Dextyropropoxyphene.")
    add("revoke", "G.S.R. 367(E)", "2017-04-13", [{"key": "G.S.R. 332(E)|2013-05-23"}], source(find("G_S_R_367_E"), 2, "Gazette of India, G.S.R. 367(E), 13 April 2017"), "text-layer",
        acts_on=[{"notification_no": "G.S.R. 332(E)", "date": "2013-05-23"}], what="Withdrawn by G.S.R. 367(E), for cancer pain only and not more than 300 mg a day", note="The conditions are on page 3.")
    add("revoke", "G.S.R. 145(E)", "2017-02-17", [{"key": "G.S.R. 752(E)|2011-10-12"}], source(find("G_S_R_145_E"), 2, "Gazette of India, G.S.R. 145(E), 17 February 2017"), "text-layer",
        acts_on=[{"notification_no": "G.S.R. 752(E)", "date": "2011-10-12"}], note="Read on the page in Hindi (pages 1 and 2) and English (page 2): the notification of 2011 is rescinded with immediate effect. "
        "CDSCO's list with the status of 22 November 2021 still prints the order of 2011 in row 89 (page 7) and does not name this one.")


# ---- 5. courts ------------------------------------------------------------------------------------------------------------------------------
def courts(fifteen):
    lst = FILES[find("2018-Jan-01_")]["url"]
    keys = lambda f: sorted({s["key"] for e in events if f(e) for s in e["subjects"]})      # noqa: E731
    group_of = {
        "S.O. 705(E) to S.O. 1048(E) of 2016-03-10": keys(lambda e: e["date"] == "2016-03-10"),
        "S.O. 1851(E) to S.O. 1855(E) of 2017-06-08": keys(lambda e: e["date"] == "2017-06-08"),
        "the 15 orders of 2016 for drugs said to be made before 21 September 1988": keys(lambda e: e["notification_no"] in fifteen and e["date"] == "2016-03-10"),
        "S.O. 2394(E) to S.O. 2407(E) of 2023-06-02": keys(lambda e: e["date"] == "2023-06-02"),
        "S.O. 3285(E) to S.O. 3440(E) of 2024-08-02": keys(lambda e: e["date"] == "2024-08-02"),
        "S.O. 2394(E) to S.O. 2407(E) of 2023-06-02 and S.O. 3285(E) to S.O. 3440(E) of 2024-08-02": keys(lambda e: e["date"] in ("2023-06-02", "2024-08-02")),
    }
    own = {e["date"] for e in events}
    for x in json.loads((ROOT / "data/court_events.json").read_text(encoding="utf-8")):
        target = group_of[x["acts_on"]] if isinstance(x["acts_on"], str) else x["acts_on"]
        if x["event_id"] == "sc-2017-12-15":        # the other fifteen have their own line for the same day
            target = [k for k in target if k not in group_of["the 15 orders of 2016 for drugs said to be made before 21 September 1988"]]
        url = lst if x["source_url"] == "list-2018" else FILES[find(x["source_url"][8:])]["url"] if x["source_url"].startswith("gazette:") else x["source_url"]
        held = next((f for f in FILES.values() if f["url"] == url), None)           # the page that speaks of the court case, when its file is in our folder
        from_page = {"title": x["source_title"], "url": url, "file": held["path"].relative_to(ROOT).as_posix() if held else None, "page": x["page"], "sha256": held["sha256"] if held else None}
        add(x["action"], x["case_no"], x["date"], [{"key": k} for k in target], from_page, "court-record",
            "accepted" if x["source_kind"] == "primary" else "review", what=x["what"], note=x["seen"], question=x.get("open_question"), eid=x["event_id"])
    return own


# ---- 6. entries for the phone -----------------------------------------------------------------------------------------------------------------
SAY = {"prohibit": "Prohibited by", "suspend": "Suspended by", "restrict": "Restricted by", "revoke": "Withdrawn by", "amend": "Changed by"}


# ---- fields that a second reading of the pages added --------------------------------------------------------------------------------------
def field_fixes():
    """data/field_fixes.json: a form, strength, age, animal or use that is printed in an order and that the readers above did not carry.

    Each row names the entry, the field, the value found so far, the right value, and the words on the page. A row that no longer fits stops the build."""
    letters = lambda t: re.sub(r"[\W_]+", "", t).lower()        # noqa: E731
    subjects, order = {}, {}
    for e in events:
        for s in e["subjects"]:
            if "text" in s:
                subjects[s["key"]], order[s["key"]] = s, e
    added = defaultdict(list)
    rows = json.loads((ROOT / "data/field_fixes.json").read_text(encoding="utf-8"))["rows"]
    for r in rows:
        s, (field, _, drug) = subjects.get(r["key"]), r["field"].partition(":")
        if not s:
            problems.append(f"field_fixes.json: no entry {r['key']}")
            continue
        part = next((i for i in s["ingredients"] if i["name"] == drug), {}) if drug else s
        if part.get(field) != r["was"]:
            problems.append(f"field_fixes.json: {r['key']} {r['field']} is {part.get(field)!r}, the table expects {r['was']!r}")
        if not any(letters(r["printed"]) in letters(t) for t in (s["text"], s["condition_text"] or "", pages_of(find(r["file"]))[r["page"] - 1] if r["file"] else r["printed"])):
            problems.append(f"field_fixes.json: {r['key']}: the words {r['printed']!r} are not on page {r['page']}")
        part[field] = r["now"]
        added[id(order[r["key"]])].append(f"{r['field']} ({r['key']})")
    for e in events:                    # the line itself says which fields its reader had missed
        if id(e) in added:
            e["note"] = " ".join(filter(None, [e["note"], f"Added from the page picture by an AI reader, see data/field_fixes.json: {', '.join(added[id(e)])}."]))
    report.append(f"fields added from the page by data/field_fixes.json: {len(rows)}, in {len({r['key'] for r in rows})} entries")


def entries(today):
    out = []
    head = {}
    for e in events:
        for s in e["subjects"]:
            if "text" in s:
                if s["key"] in head:
                    problems.append(f"two orders describe {s['key']}")
                head[s["key"]] = (s, e)
    for e in events:
        for s in e["subjects"]:
            if s["key"] not in head and not any(k.startswith(s["key"] + "#") for k in head):
                problems.append(f"{e['event_id']} points to {s['key']}, which no order describes")
    for k, (s, e) in head.items():
        now = status_on(k, today, events)
        if now["status"] is None:
            continue
        # a line carries the day it took force, which is what the phone compares with
        late = lambda x: f", printed on {x['date']}" if x["effective"] != x["date"] else ""
        what = lambda x: (f"Noted: {x['notification_no']} was to start on this day, but the court has stayed it" if held_back(x, now["chain"])      # noqa: E731
                          else (next((s["what"] for s in x["subjects"] if s["key"] == k and s.get("what")), None) or x["what"] or f"{SAY[x['action']]} {x['notification_no']}") + late(x))      # noqa: B023
        chain = [{"date": x["effective"], "what": what(x), "no": x["notification_no"], "source_title": x["source"]["title"], "source_url": x["source"]["url"],
                  "page": x["source"]["page"], "read_by": x["read_by"], "status": x["status"]} for x in now["chain"]]
        extra = ["The order names only the group. That this drug belongs to it is our reading."] if s["names_added"] and s["match"] != "class" else []
        extra += [s["question"]] if s.get("question") else []
        no, rest = k.split("|")
        shown = s.get("shown_from") or e["source"]          # the page that prints the words of the entry
        out.append({"id": k, "no": no, "date": rest.split("#")[0], "action": e["action"], "text": s["text"], "ingredients": s["ingredients"], "match": s["match"], "form": s["form"], "species": s["species"],
                    "age_below": s["age_below"], "condition_text": s["condition_text"], "status": now["status"], "status_since": now["since"], "chain": chain,
                    "open_questions": now["open_questions"] + extra, "proof": {"img": None, "url": shown["url"], "page": shown["page"]}}
                   | {f: s[f] for f in ("animals", "condition_fields", "by_use") if s.get(f)})
    num = lambda x: (x["date"], int(re.search(r"\d+", x["no"])[0]), x["id"])        # noqa: E731
    return sorted(out, key=num, reverse=True)


ALONE = {"G.S.R. 558(E)|2015-07-17"}          # an order about a drug by itself, not about combinations with it


def check_entries(ents):
    ids = Counter(e["id"] for e in ents)
    problems.extend(f"id used twice: {i}" for i, n in ids.items() if n > 1)
    for e in ents:
        for i in e["ingredients"]:
            if canonical(i["name"], ALIASES) != i["name"]:
                problems.append(f"{e['id']}: {i['name']!r} is not in its final form")
        if not e["ingredients"] and e["match"] != "class":
            problems.append(f"{e['id']}: no ingredients")
        if e["match"] == "exact" and len(e["ingredients"]) < 2 and e["id"] not in ALONE:
            problems.append(f"{e['id']}: a combination with one ingredient: {e['text']}")
        for st in e["chain"]:
            if not st["source_url"]:
                problems.append(f"{e['id']}: a chain line without a source")
        if EFFECT.get(e["action"]) is None:
            problems.append(f"{e['id']}: first action {e['action']}")
    for k, v in ALIASES.items():
        if key(k) != k:
            problems.append(f"alias {k!r} can never be found, its key is {key(k)!r}")
        if ALIASES.get(v, v) != v:
            problems.append(f"alias {k!r} points to {v!r}, which points on to {ALIASES[v]!r}")


# ---- 7. proof images ------------------------------------------------------------------------------------------------------------------------------
# Orders worth showing on the phone: the ones people ask about, the ones that changed, and one of each kind.
WANTED = """G.S.R. 499(E)|2008-07-04 G.S.R. 885(E)|2009-12-11 G.S.R. 910(E)|2010-11-12 G.S.R. 82(E)|2011-02-10 G.S.R. 218(E)|2011-03-16 G.S.R. 752(E)|2011-10-12 G.S.R. 378(E)|2013-06-18
G.S.R. 379(E)|2013-06-18 G.S.R. 498(E)|2014-07-11 G.S.R. 390(E)|2018-04-24 G.S.R. 411(E)|2018-04-27 S.O. 4379(E)|2018-09-07 S.O. 4420(E)|2018-09-07 S.O. 4429(E)|2018-09-07 S.O. 4467(E)|2018-09-07
S.O. 4471(E)|2018-09-07 S.O. 4472(E)|2018-09-07 S.O. 4479(E)|2018-09-07 S.O. 4504(E)|2018-09-07 S.O. 4595(E)|2018-09-07 S.O. 4616(E)|2018-09-07 S.O. 4706(E)|2018-09-07 S.O. 4707(E)|2018-09-07
S.O. 4708(E)|2018-09-07 S.O. 4709(E)|2018-09-07 S.O. 4710(E)|2018-09-07 S.O. 4711(E)|2018-09-07 S.O. 4712(E)|2018-09-07 S.O. 6161(E)|2018-12-13 S.O. 180(E)|2019-01-11 S.O. 2607(E)|2019-07-19
G.S.R. 219(E)|2020-03-26 S.O. 2394(E)|2023-06-02 S.O. 3448(E)|2023-07-31 S.O. 3285(E)|2024-08-02 S.O. 3266(E)|2024-08-12 S.O. 3267(E)|2024-08-12 S.O. 3284(E)|2024-08-12 S.O. 5633(E)|2024-12-30
S.O. 1717(E)|2025-04-15 S.O. 4338(E)|2025-09-23 S.O. 6091(E)|2025-12-29 S.O. 3068(E)|2026-06-11 S.O. 3077(E)|2026-06-11 S.O. 4595(E)|2026-08-18"""
WANTED = re.findall(r"[GS]\.[SO]\.(?:R\.)? \d+\(E\)\|[\d-]{10}", WANTED)
SCAN_BOX = {                # left, top, right, bottom of the English text, as parts of the page
    "GSR-499E-2008": (.13, .655, 1, .895), "GSR-910E-2010": (.55, .465, .985, .80), "GSR-82E-2011": (.49, .39, .92, .885), "GSR-218E-2011": (.49, .405, .92, .85),
    "GSR-752E-2011": (.48, .447, .93, .785), "GSR-378E-2013": (.15, .13, .92, .497), "GSR-379E-2013": (.49, .425, .83, .755), "GSR-885E-2009": (.08, .215, .49, .745)}


def proof_name(no, day):
    return re.sub(r"[^A-Za-z0-9]+", "-", f"{no.replace('.', '').replace(' ', '-').replace('(', '').replace(')', '')}-{day}") + ".webp"


def crop_text(doc, n, no):
    """The parts of the page that carry the order: from its number, or from 'hereby', to the file number, on the next page if it runs over."""
    def tops(page, word):
        tp, H, out = page.get_textpage(), page.get_height(), []
        s = tp.search(word)
        while (hit := s.get_next()) is not None:
            box = tp.get_charbox(hit[0])
            out.append((H - box[3], H - box[1]))
        return out

    def end(page, after=0):
        return next((b + 26 for _, b in tops(page, "[F") if b > after), None)
    page = doc[n - 1]
    W, H = page.get_size()
    here = [t for t, _ in tops(page, "hereby")]
    act = here[-1] if here else H * .3
    number = [t for t, _ in tops(page, re.search(r"\d+", no)[0]) if t <= act and act - t < 330]
    top, bottom = (number[0] if number else act - 30) - 3, end(page, act)
    out = [(page, (W * .06, max(0, top), W * .95, min(H, bottom or H * .95)))]
    if not bottom and n < len(doc) and (rest := end(doc[n])):
        out.append((doc[n], (W * .06, H * .045, W * .95, min(H, rest))))
    return out


def render(page, box, width, snap):
    scale = width / (box[2] - box[0])
    im = page.render(scale=scale).to_pil().convert("L")
    x0, y0, x1, y1 = [int(v * scale) for v in box]
    if snap:                                  # start on a blank line, never through a line of print
        y0 = next((y for y in range(y0, max(0, y0 - 40), -1) if im.crop((x0, y, x1, y + 1)).getextrema()[0] > 200), y0)
    return im.crop((x0, y0, x1, min(y1, im.height)))


def cut_proofs():
    """Small grey WebP crops, each under 60 KB, straight from the official files."""
    PROOF.mkdir(parents=True, exist_ok=True)
    first = {}
    for e in events:
        if e["action"] in ("prohibit", "suspend", "restrict") and e["source"]["file"]:
            first.setdefault((e["notification_no"], e["date"]), e)
    for w in WANTED:
        no, day = w.split("|")
        e = first[(no, day)]
        f, n = ROOT / e["source"]["file"], e["source"]["page"]
        doc = pdfium.PdfDocument(f)
        W, H = doc[n - 1].get_size()
        if scan := SCAN_BOX.get(f.stem):
            parts = [(doc[n - 1], (W * scan[0], H * scan[1], W * scan[2], H * scan[3]))]
        elif e["read_by"] == "cdsco-list":
            parts = [(doc[n - 1], (0, H * .04, W, H * .62))]
        else:
            parts = crop_text(doc, n, no)
        for width, q in ((860, 62), (860, 45), (860, 30), (700, 45), (700, 30), (600, 30), (600, 20)):
            ims = [render(pg, box, width, not scan) for pg, box in parts]
            im = Image.new("L", (width, sum(i.height for i in ims)), 255)
            y = 0
            for i in ims:
                im.paste(i, (0, y))
                y += i.height
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=q, method=6)
            if buf.tell() < 58_000:
                break
        else:
            problems.append(f"proof image of {no} is {buf.tell()} bytes")
        (PROOF / proof_name(no, day)).write_bytes(buf.getvalue())


def orders_read():
    """Orders whose own gazette page we read. Orders known only from a CDSCO list or a court paper are not counted."""
    return {(e["notification_no"], e["date"]) for e in events if e["read_by"] in ("text-layer", "ai-reader", "patram-pending", "patram") and e["source"]["file"]
            and not (e["notification_no"] == "G.S.R. 144(E)")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proof", action="store_true", help="also cut the proof images into app/proof/")
    ap.add_argument("--check", action="store_true", help="build and check only, write nothing")
    ap.add_argument("--out", type=Path, default=ROOT / "registry", help="write the two files into another folder")
    args = ap.parse_args()
    for y in BATCHES:
        batch(y)
    lst, rows = list_2018()
    report.append(f"2018 list: rows 1 to 444, read {len(rows)}, missing {sorted(set(range(1, 445)) - {r['sr'] for r in rows}) or 'none'}")
    fourteen = list_14()
    old_rows(lst, rows)
    corrections()
    single_orders()
    scans()
    fifteen, differ = link_2016(lst, rows, fourteen)
    courts(fifteen)
    field_fixes()
    for f in {e["source"]["file"] for e in events if e["source"]["file"]}:
        got = hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
        if got != FILES[Path(f).name]["sha256"]:
            problems.append(f"{f}: the file does not match the manifest")
    today = date.today().isoformat()
    events.sort(key=lambda e: (e["date"], e["event_id"]))
    ents = entries(today)
    check_entries(ents)
    if args.proof:
        cut_proofs()
    for e in ents:
        img = PROOF / proof_name(e["no"], e["date"]) if e["date"] != "2023-06-02" else PROOF / proof_name("S.O. 2394(E)", "2023-06-02")
        if img.exists():
            e["proof"]["img"] = f"proof/{img.name}"
    reg = {"built_on": today, "covers_until": COVERS_UNTIL, "sources_count": len(orders_read()), "entries": ents, "aliases": ALIASES}
    keep = ("event_id", "date", "effective", "notification_no", "action", "subjects", "acts_on", "source", "read_by", "status", "note", "open_question")
    keep += ("listed_as",)
    if not problems and not args.check:
        args.out.mkdir(parents=True, exist_ok=True)
        made = {"events.jsonl": "".join(json.dumps({k: e[k] for k in keep if k in e}, ensure_ascii=False) + "\n" for e in events), "registry.json": json.dumps(reg, ensure_ascii=False, separators=(",", ":"))}
        for name, text in made.items():
            (args.out / (name + ".tmp")).write_text(text, encoding="utf-8", newline="\n")
        for name in made:                       # both are complete before either is replaced
            os.replace(args.out / (name + ".tmp"), args.out / name)
    print("\n".join(report))
    print(f"events {len(events)} {dict(Counter(e['read_by'] for e in events))}; review {sum(e['status'] == 'review' for e in events)}")
    print(f"entries {len(ents)} {dict(Counter(e['status'] for e in ents))} {dict(Counter(e['match'] for e in ents))}; proof images {sum(bool(e['proof']['img']) for e in ents)}")
    print(f"orders read in the gazette itself: {len(orders_read())}; more orders known only from CDSCO lists: "
          f"{len({(e['notification_no'], e['date']) for e in events if e['read_by'] == 'cdsco-list'} - orders_read())}")
    print("PROBLEMS" if problems else "no problems")
    print("\n".join("- " + p for p in problems))
    print("nothing written" if problems or args.check else f"written to {args.out}")
    if problems:
        raise SystemExit(1)
    return differ


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    DIFFER = main()
