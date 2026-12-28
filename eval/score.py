"""Load gold and cached model output, run the five systems on them, and mark every field right or wrong.

Nothing here calls a model. A row is one field of one document under one system:
{system, set, variant, doc_id, pdf, field, critical, status, value, gold, right, strict, prob, reasons, a, b}
"""
import csv
import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from rokpatra import gate
from rokpatra.normalise import CRITICAL, FIELDS, equal, is_empty, strip_marks
from rokpatra.parse import DAMAGE, damaged, field_logprobs, load_json, parse_a, parse_b

SYSTEMS = ("B0", "B1", "B2", "B3", "OURS")
SYSTEM_NAMES = {"B0": "B0 PDF text layer + rules", "B1": "B1 Tesseract + rules", "B2": "B2 Patram, accept all",
                "B3": "B3 Patram, own abstention", "OURS": "Ours: two readings + checks"}
READINGS = {"a": "A", "b": "B", "t": "TEXT", "text": "TEXT", "text-layer": "TEXT", "text_layer": "TEXT",
            "o": "OCR", "ocr": "OCR", "tesseract": "OCR"}
FIXTURE_SOURCE = "fixture"
# The Kaggle scripts write one file per set (patram_dev_fp16, patram_test_scan_fp16, ...). Without the set they are one run.
_SET_IN_NAME = re.compile(r"(?:^|_)(?:dev|test_scan|test_digital|stress_dev|stress|public)(?=_|$)")


@dataclass
class Paths:
    """Where one evaluation reads and writes. The fixture has its own tree, so its numbers cannot mix with real ones."""
    root: Path
    base: Path
    out: Path
    fixture: bool = False

    @classmethod
    def real(cls, root):
        return cls(root, root, root / "results")

    @classmethod
    def for_fixture(cls, root):
        return cls(root, root / "tests" / "fixtures" / "eval", root / "results" / "fixture", True)

    docset = property(lambda self: self.base / "data" / "docset.json")
    gold = property(lambda self: self.base / "data" / "gold.jsonl")
    stress = property(lambda self: self.base / "data" / "stress_manifest.json")
    public = property(lambda self: self.base / "data" / "public_items.jsonl")
    hashes = property(lambda self: self.base / "data" / "hashes.json")
    cache = property(lambda self: self.base / "cache")
    thresholds = property(lambda self: self.base / "configs" / "thresholds.json")


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError as e:
                    raise SystemExit(f"{path} line {n} is not valid JSON: {e}")


def load_docs(paths):
    docs = {d["doc_id"]: d for d in json.loads(paths.docset.read_text(encoding="utf-8"))}
    gold = {g["doc_id"]: g for g in read_jsonl(paths.gold)}
    for d, g in gold.items():
        lacking = [f for f in FIELDS if f not in g["fields"]]
        if d not in docs or lacking:
            raise SystemExit(f"gold for {d}: " + ("not in the docset" if d not in docs else f"fields missing: {lacking}"))
    return docs, gold


def load_stress(paths):
    if not paths.stress.exists():
        return {}
    return {(c["doc_id"], c["variant"]): c for c in json.loads(paths.stress.read_text(encoding="utf-8"))}


def run_name(name):
    """'patram_test_scan_fp16' -> 'patram_fp16'"""
    return _SET_IN_NAME.sub("", name).strip("_") or name


def load_cache(paths, docs):
    """{run: {(doc_id, variant): {reading: line}}}, plus the lines for documents outside the docset and a list of remarks."""
    runs, other, remarks, made_by = {}, [], [], {}
    for path in sorted(paths.cache.glob("*.jsonl")):
        for line in read_jsonl(path):
            if "raw_text" not in line or "reading" not in line:
                remarks.append(f"cache/{path.name} holds no model answers and is skipped")
                break
            if (line.get("source") == FIXTURE_SOURCE) != paths.fixture:
                raise SystemExit(f"{path.name}: fixture lines and real lines must never be mixed. Nothing was scored.")
            if line["doc_id"] not in docs:
                other.append({**line, "file": path.name})
                continue
            reading = READINGS.get(str(line["reading"]).lower())
            if reading is None:
                raise SystemExit(f"{path.name}: unknown reading {line['reading']!r}")
            run = run_name(line["run"])
            slot = runs.setdefault(run, {}).setdefault((line["doc_id"], line.get("variant") or "clean"), {})
            if reading in slot and slot[reading].get("raw_text") != line.get("raw_text"):
                remarks.append(f"{run}: {line['doc_id']} reading {reading} is cached twice with different text; the later one is used")
            slot[reading] = {**line, "file": path.name}
            made_by.setdefault(run, set()).add((line.get("model"), line.get("revision"), line.get("precision")))
    remarks += [f"{run} mixes answers of different models, revisions or precisions: {sorted(map(str, kinds))}" for run, kinds in made_by.items() if len(kinds) > 1]
    return runs, other, remarks


def check_cache(runs, hashes):
    """Compare each cached call with the frozen images and prompts. Returns (errors, remarks); lines with an old prompt are dropped."""
    errors, dropped = [], {}
    images, prompts = hashes.get("images", {}), hashes.get("prompts", {})
    for run, cases in runs.items():
        for (doc, variant), slot in cases.items():
            for reading in list(slot):
                line = slot[reading]
                for im in line.get("images") or []:
                    path = str(im["path"]).replace("\\", "/")
                    want = images.get(path)
                    if want != im["sha256"]:
                        errors.append(f"{run}: {doc} {variant} {reading} was read from {path}, which is "
                                      + ("not among the frozen images" if path not in images else "not here, so it cannot be compared" if want is None
                                         else "another version of the frozen image"))
                if reading in ("A", "B") and line.get("prompt_sha256") != prompts.get(reading):
                    dropped.setdefault((run, reading), []).append(doc)
                    del slot[reading]
    return errors, [f"{run}: {len(d)} answers of reading {r} were made with another prompt and are left out"
                    for (run, r), d in sorted(dropped.items())]


# ---------------------------------------------------------------- what has not been read
def asked(docs, gold, stress):
    """{set: [(doc_id, variant), ...]}: every document and every damaged page that a complete run has read twice."""
    out = {}
    for d in gold:
        out.setdefault(docs[d]["set"], []).append((d, "clean"))
    for (d, v), case in stress.items():
        if d in gold:
            out.setdefault(set_of(docs[d], case), []).append((d, v))
    return out


def gaps(wanted, runs, run):
    """{set: {"documents", "incomplete", "missing", "elsewhere"}} for each set that this run has begun and not finished, and for each
    set it has not begun although another Patram run has. A set that no Patram run has touched is simply not run yet."""
    out, read = {}, lambda r, case: [k for k in "AB" if k in (runs.get(r) or {}).get(case, {})]
    for set_, cases in wanted.items():
        missing = [(case, k) for case in cases for k in "AB" if k not in read(run, case)]
        others = [] if len(missing) < 2 * len(cases) else sorted(r for r in runs if r != run and any(read(r, c) for c in cases))
        if missing and (len(missing) < 2 * len(cases) or others):
            out[set_] = {"documents": len(cases), "incomplete": len({case for case, _ in missing}), "elsewhere": others,
                         "missing": [" ".join([d] + ([] if v == "clean" else [v]) + [k]) for (d, v), k in missing]}
    return out


def say_gap(set_, gap, run):
    if gap["elsewhere"]:
        return f"{set_}: run {run} has read none of it, but {', '.join(gap['elsewhere'])} has. Name the right run in configs/thresholds.json or with --run"
    more = len(gap["missing"]) - 8
    return (f"{set_}: {gap['incomplete']} of {gap['documents']} {'questions' if set_ == 'public' else 'documents or pages'} lack a reading in run {run}: "
            + ", ".join(gap["missing"][:8]) + (f" and {more} more" if more > 0 else ""))


def main_run(runs, wanted=None):
    """The run used for B2, B3 and OURS: the one named, else the one that covers most documents. Never picked by its score."""
    with_a = {r: sum(1 for (d, v), s in cases.items() if v == "clean" and "A" in s) for r, cases in runs.items()}
    with_a = {r: n for r, n in with_a.items() if n}
    if wanted:
        if wanted not in with_a:
            raise SystemExit(f"run {wanted!r} has no reading A in the cache. Runs found: {sorted(with_a) or 'none'}")
        return wanted, "named in the settings"
    if not with_a:
        return None, "no Patram output in the cache"
    return max(sorted(with_a), key=with_a.get), "covers the most documents"


def ocr_run(runs, docs, gold):
    """The OCR setting (image size) that gets most fields right on the DEVELOPMENT documents. The test sets play no part."""
    right = {}
    for run in sorted(runs):
        lines = {d: s["OCR"] for (d, v), s in runs[run].items() if "OCR" in s and v == "clean"}
        if lines:
            right[run] = sum(r["right"] for d, ln in lines.items() if docs[d]["set"] == "dev" and d in gold
                             for r in score("B1", rules_system(ln), docs[d], gold[d]) if r["status"] == "accept")
    return (max(right, key=right.get), right) if right else (None, {})


# ---------------------------------------------------------------- the five systems
def _accept(value):
    return {"status": "accept", "value": value, "reasons": []}


def _abstain(why):
    return {"status": "abstain", "value": None, "reasons": [why]}


def rules_system(line):
    """B0 and B1: the same rules on plain text. With no text there is nothing to accept."""
    from rokpatra.rules import extract_fields
    text = (line or {}).get("raw_text") or ""
    if not text.strip():
        return {f: _abstain("no_text: there is no text to read") for f in FIELDS}
    got = extract_fields(text)
    return {f: _accept(got.get(f)) for f in FIELDS}


def accept_all(a):
    """B2: what the schema prompt returned, taken as it is. Only an answer without any JSON is refused."""
    if a is None or not a["_meta"]["json"]:
        return {f: _abstain("no_output: no usable answer") for f in FIELDS}
    return {f: _accept(strip_marks(a[f])) for f in FIELDS}


def own_abstention(a):
    """B3: the same answer, but null, [] and the marks for unreadable text count as Patram declining to answer."""
    out = accept_all(a)
    if a is not None and a["_meta"]["json"]:
        for f in FIELDS:
            if is_empty(f, a[f]) or damaged(a[f]) or f in a["_meta"]["damage"]:
                out[f] = _abstain("model_declined: Patram gave no value")
    return out


def parsed(slot):
    """(reading A, reading B) parsed, each None when it is not in the cache."""
    a, b = slot.get("A"), slot.get("B")
    return (parse_a(a["raw_text"], a.get("truncated")) if a else None,
            parse_b(b["raw_text"], b.get("truncated")) if b else None)


def ours(slot, thresholds, off=(), pair=None, page_text=None):
    """page_text is what ordinary OCR read on the same pages, a third look that can hold an answer back and never gives one. None when it did not run."""
    a, b = pair or parsed(slot)
    if "second_reading" in off:
        b, off = None, tuple(off) + ("hand_off", "hindi")
    line = slot.get("A") or {}
    return gate.decide_document(a, b, thresholds, line.get("raw_text"), line.get("tokens"), off, None if "ocr" in off else page_text)


def ocr_text(runs, ocr, doc_id, variant="clean"):
    """What the OCR run of baseline B1 read on these pages, or None. Our system uses it to hold answers back, never to give one."""
    return ((runs.get(ocr) or {}).get((doc_id, variant), {}).get("OCR") or {}).get("raw_text") or None


def field_probs(slot, a):
    line = slot.get("A") or {}
    if a is None or not line.get("tokens"):
        return {}
    found = field_logprobs(line["raw_text"], line["tokens"], a["_meta"]["spans"])
    whole = min(lp for _, lp in line["tokens"])
    return {f: math.exp(found.get(f, whole)) for f in FIELDS}


def score(system, decisions, doc, gold, case=None, probs=None, pair=(None, None)):
    """Mark the 8 fields of one document. For a damaged page, a field whose printed source is gone counts as not stated."""
    rows, gone = [], set((case or {}).get("not_visible", ()))
    a, b = pair
    for f in FIELDS:
        d, g = decisions[f], gold["fields"][f]
        right = equal(f, g, d["value"]) or (f in gone and is_empty(f, d["value"]))
        rows.append({"system": system, "set": set_of(doc, case), "variant": case["variant"] if case else "clean",
                     "doc_id": doc["doc_id"], "pdf": doc["src"], "field": f, "critical": f in CRITICAL, "status": d["status"],
                     "value": d["value"], "gold": g, "stated": not is_empty(f, g) and f not in gone, "gone": f in gone,
                     "right": right, "strict": equal(f, g, d["value"], strict=True), "prob": (probs or {}).get(f),
                     "reasons": d["reasons"], "a": (a or {}).get(f), "b": (b or {}).get(f)})
    return rows


def set_of(doc, case):
    """Damaged copies of development pages are for trying things out; they never enter the stress results."""
    return doc["set"] if case is None else "stress_dev" if case.get("base_set", doc["set"]) == "dev" else "stress"


def is_silent(row):
    return row["status"] == "accept" and not row["right"]


def run_all(docs, gold, stress, runs, run, thresholds, off=(), systems=SYSTEMS, sets=None):
    """Rows for every system that has any output. A document the system has no output for counts as not accepted."""
    rows = []
    texts = {"B0": next((r for r in sorted(runs) if any("TEXT" in slot for slot in runs[r].values())), None), "B1": ocr_run(runs, docs, gold)[0]}
    cases = [(d, "clean", None) for d in gold] + [(d, v, c) for (d, v), c in stress.items() if d in gold]
    where = lambda d, v: set_of(docs[d], stress.get((d, v), {"base_set": docs[d]["set"]}) if v != "clean" else None)
    present = {(s, where(d, v)) for s, r in texts.items() if r for (d, v), slot in runs[r].items() if ("TEXT" if s == "B0" else "OCR") in slot}
    if run:
        present |= {(s, where(d, v)) for s in ("B2", "B3", "OURS") for (d, v), slot in runs[run].items() if "A" in slot or "B" in slot}
    for d, v, case in cases:
        doc, set_ = docs[d], set_of(docs[d], case)
        if sets and set_ not in sets:
            continue
        if v != "clean" and not (run and runs[run].get((d, v))):
            continue                                            # a damaged page nobody has read yet
        slot = runs[run].get((d, v), {}) if run else {}
        pair = parsed(slot)
        probs = field_probs(slot, pair[0])
        for s in systems:
            if (s, set_) not in present:
                continue
            if s in texts:
                line = runs[texts[s]].get((d, v), {}).get("TEXT" if s == "B0" else "OCR")
                if v != "clean" and line is None:
                    continue
                rows += score(s, rules_system(line), doc, gold[d], case)
            else:
                got = accept_all(pair[0]) if s == "B2" else own_abstention(pair[0]) if s == "B3" else ours(
                    slot, thresholds, off, pair, ocr_text(runs, texts["B1"], d, v))
                rows += score(s, got, doc, gold[d], case, probs, pair)
    return rows


# ---------------------------------------------------------------- public benchmark
_GROUPS = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?![\d,])")        # 1,250,000 and 12,50,000
_WRITTEN = str.maketrans({**dict.fromkeys("‘’‚′", "'"), **dict.fromkeys("“”„″", '"'), **dict.fromkeys("‐‑‒–—―−", "-")})
_KEY = re.compile(r"(?:^|;)\s*([^=;<>]+?)\s*=\s*<([^<>]*)>")
NUMBERS = {"number", "digits", "integer"}


def plain(v, number=False):
    """A benchmark answer as comparable data. Case, runs of spaces, quotes around it, a full stop at the end and thousands commas do not
    count. Digits and words always do. number=True, for a key that asks for a number: 1250.50 is 1250.5, and a currency or percent sign
    around it does not count either."""
    if v is None or isinstance(v, bool):
        return None if v is None else str(v).lower()
    if isinstance(v, dict):
        return {str(k).casefold().strip(): plain(x, number) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x, number) for x in v]
    s = " ".join(str(v).translate(_WRITTEN).split())
    while len(s) > 1 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    s = _GROUPS.sub(lambda m: m[0].replace(",", ""), s.casefold().removesuffix(".").strip())
    if number:
        m = re.fullmatch(r"(-?)\s*[$₹€£]?\s*(-?)(\d+(?:\.\d+)?|\.\d+)\s*%?", s)
        if m:
            n = Decimal(m[3]).normalize()
            return ("-" if n and (m[1] or m[2]) else "") + f"{n:f}"
        return None if s in ("", "null", "none", "n/a") else s
    return None if s in ("", "null") else s


def wanted_keys(response_format):
    """{'page_number': True, 'name': False} from "Return exactly: page_number=<number>; name=<text>". True when a number is asked for.
    {} when the benchmark wants a bare list. The keys come from what the model was told, never from the gold answer."""
    body = re.sub(r"^\s*Return[^:;=<>]*:\s*", "", response_format or "")
    return {k.strip(): bool(o := {x.strip().casefold() for x in kind.split("|")} - {"null"}) and o <= NUMBERS for k, kind in _KEY.findall(body)}


def _data(s):
    """(value, True) when the answer is JSON. Numbers stay as they were written, and a key given twice is no usable answer."""
    def once(pairs):
        if len({k for k, _ in pairs}) < len(pairs):
            raise KeyError
        return dict(pairs)
    if s[:1] not in "{[":
        return None, False
    try:
        return json.loads(s, parse_float=str, parse_int=str, object_pairs_hook=once), True
    except KeyError:
        return None, True
    except ValueError:
        got, reader = load_json(s) if "{" in s else (None, None)
        return got, reader is not None and got is not None


def answer_parts(text, keys):
    """{key: value} from "key=value; key=value" or from JSON, or None when the answer does not have the form that was asked for.
    A question with one key may be answered by the value alone. keys comes from wanted_keys(); without keys the answer is one list."""
    s = re.sub(r"^```\w*|```$", "", (text or "").strip()).strip()
    s = re.sub(r"^(?:return exactly|answer)\s*:\s*", "", s, flags=re.I)
    if not s:
        return None
    got, is_json = _data(s)
    if not keys:
        if isinstance(got, dict) and len(got) == 1:
            got = next(iter(got.values()))
        if is_json and not isinstance(got, list):
            return None if got is not None else {"answer": None}
        items = [plain(x) for x in (got if is_json else s.split(";")) if x != ""]
        return {"answer": None if items == [None] else items}
    same = lambda k: " ".join(re.split(r"[\s_]+", str(k).casefold().strip()))
    if is_json:
        got = got[0] if isinstance(got, list) and len(got) == 1 else got
        named = {same(k): v for k, v in got.items()} if isinstance(got, dict) else {}
        if not all(same(k) in named for k in keys):
            return None
        found = {k: named[same(k)] for k in keys}
    else:
        at = []
        for k in keys:
            words = r"[\s_]+".join(map(re.escape, re.split(r"[\s_]+", k)))
            hits = list(re.finditer(rf"(?:^|[;\n|])\s*(?:[-*•]\s+)?[\"'`*]*{words}[\"'`*]*\s*[=:]\s*", s, re.I))
            if len(hits) == 1:
                at.append((hits[0].start(), hits[0].end(), k))
        if len(at) == len(keys):
            at.sort()
            found = {k: s[end:at[i + 1][0] if i + 1 < len(at) else len(s)].strip(" ;|\n\t") for i, (_, end, k) in enumerate(at)}
        elif len(keys) == 1 and not at and "\n" not in s and "=" not in s:
            found = {next(iter(keys)): s}
        else:
            return None
    if any(isinstance(v, str) and re.fullmatch(r"<[^<>]*>", v) for v in found.values()):
        return None                                             # the placeholder of the wanted format, copied back
    return {k: plain(v, keys[k]) for k, v in found.items()}


def public_slots(paths, other):
    """(benchmark items, {run: {doc_id: {reading: line}}})"""
    items = {i["doc_id"]: i for i in read_jsonl(paths.public)} if paths.public.exists() else {}
    runs = {}
    for line in other:
        if line["doc_id"] in items:
            runs.setdefault(run_name(line["run"]), {}).setdefault((line["doc_id"], "clean"), {})[READINGS.get(str(line["reading"]).lower())] = line
    return items, runs


def check_public(items, runs, fixture=False):
    """The same checks as check_cache() for the benchmark: the pages as listed in public_items.jsonl, and the prompt with the wanted format in it."""
    from rokpatra.prompts import public_prompt
    errors, dropped = [], {}
    for run, cases in runs.items():
        for (doc, _), slot in cases.items():
            item = items[doc]
            for reading in list(slot):
                line = slot[reading]
                if [i["sha256"] for i in line.get("images") or []] != [i["sha256"] for i in item.get("images") or []]:
                    errors.append(f"{run}: {doc} {reading} was read from other pictures than the ones in data/public_items.jsonl")
                want = f"fixture-prompt-{reading.lower()}" if fixture else public_prompt(reading, item["question"], item.get("response_format")).sha256
                if line.get("prompt_sha256") != want:
                    dropped.setdefault((run, reading), []).append(doc)
                    del slot[reading]
    return errors, [f"{run}: {len(d)} benchmark answers of reading {r} were made with another prompt and are left out" for (run, r), d in sorted(dropped.items())]


def public_rows(items, cases, thresholds):
    """One row for each benchmark question that has both readings, under B2, B3 and OURS. The comparison is our own, not the benchmark's.

    Values are compared key by key. An answer in which code cannot find the wanted keys is not accepted by any system."""
    rows = []
    for doc_id, item in items.items():
        slot = cases.get((doc_id, "clean"), {})
        if not ("A" in slot and "B" in slot):
            continue
        keys = wanted_keys(item.get("response_format"))
        a, b = slot["A"].get("raw_text") or "", slot["B"].get("raw_text") or ""
        b = b.rsplit("ANSWER:", 1)[1].strip() if "ANSWER:" in b else None
        toks = slot["A"].get("tokens")
        prob = math.exp(min(lp for _, lp in toks)) if toks else None
        says_no = lambda t: bool(t) and bool(DAMAGE.search(t))
        gold = {k: plain(v, keys.get(k, False)) for k, v in item["gold_dict"].items()}
        va, vb = answer_parts(strip_marks(a), keys), answer_parts(strip_marks(b or ""), keys)
        differ = [k for k in va if va[k] != vb[k]] if va and vb else []
        if says_no(a) or says_no(b):
            own = ("abstain", ["damaged: Patram could not read or find the answer"])
        elif not a or b is None or slot["A"].get("truncated") or slot["B"].get("truncated"):
            own = ("review", ["cut_off: an answer is missing or was cut off"])
        elif va is None or vb is None:
            own = ("review", ["bad_form: an answer does not have the form that was asked for"])
        elif differ:
            own = ("review", [f"readings_differ: the two readings do not give the same value ({', '.join(differ)})"])
        elif prob is not None and prob < thresholds["min_token_prob"]:
            own = ("review", ["low_probability: the model was less sure than the threshold"])
        else:
            own = ("accept", ["readings_agree: both readings give the same value for every key"])
        b2 = ("abstain", ["no_output: no answer in the form that was asked for"]) if va is None else ("accept", [])
        b3 = ("abstain", ["model_declined: Patram gave no value"]) if va is None or says_no(a) or not any(v is not None for v in va.values()) else ("accept", [])
        for system, (status, why) in (("B2", b2), ("B3", b3), ("OURS", own)):
            rows.append({"system": system, "set": "public", "variant": "clean", "doc_id": doc_id, "pdf": doc_id, "field": item.get("half", "answer"),
                         "critical": False, "status": status, "value": None if status == "abstain" else a, "gold": item["gold"],
                         "stated": any(v is not None for v in gold.values()), "gone": False, "right": status != "abstain" and va == gold,
                         "strict": a == item["gold"], "prob": prob, "reasons": why, "a": a, "b": b})
    return rows


# ---------------------------------------------------------------- choosing the one tuned number
FLOOR = 0.7


def threshold_rule(grid, target=0.05, conf=0.95):
    return (f"The rule, fixed on 28 December 2026 before Patram's answers on damaged pages were scored: take the clean development documents together with their damaged "
            f"copies. A value of the grid meets the limit when at most {target:.0%} of the accepted fields can be wrong (exact one-sided {conf:.0%} upper limit, corrected for "
            f"{len(grid)} tries). Take the lowest such value that is at least {FLOOR:g}. If there is none, take the strictest, {max(grid):g}. "
            f"The {FLOOR:g} is a margin set by hand: when both readings share a mistake, this check may be the only one that objects.")


def choose_threshold(rows, grid, target=0.05, conf=0.95):
    """The threshold by the rule above. rows: OURS on the clean development documents and their damaged copies, with the probability check
    switched off. Returns (threshold, table, note)."""
    from eval.stats import upper_bound
    if any(r["set"] not in ("dev", "stress_dev") for r in rows):
        raise ValueError("the threshold may only be chosen on development documents")
    accepted, top, rule = [r for r in rows if r["status"] == "accept"], max(grid), threshold_rule(grid, target, conf)
    usable = [r for r in accepted if r["prob"] is not None]
    if not usable:
        why = ("The answers on the development documents have no token probabilities" if accepted else
               "No field of the development documents was accepted, even with this check switched off")
        return top, [], f"{why}, so nothing could be chosen. {top} is the strict default. {rule}"
    level = 1 - (1 - conf) / len(grid)
    count = lambda rs: {"accepted": len(rs), "silent_errors": sum(not r["right"] for r in rs)}
    table = []
    for t in sorted(grid):
        kept = [r for r in usable if r["prob"] >= t]
        n, docs, bad_docs = count(kept), {r["doc_id"] for r in kept}, {r["doc_id"] for r in kept if not r["right"]}
        bound = upper_bound(n["silent_errors"], n["accepted"], level)
        table.append({"threshold": t, **n, "upper_limit": round(bound, 4), "meets_target": bound <= target,
                      "clean": count([r for r in kept if r["set"] == "dev"]), "damaged": count([r for r in kept if r["set"] == "stress_dev"]),
                      "documents": len(docs), "documents_with_error": len(bad_docs), "documents_upper_limit": round(upper_bound(len(bad_docs), len(docs), conf), 4)})
    meets = [t["threshold"] for t in table if t["meets_target"]]
    best = next((t for t in meets if t >= FLOOR), top)
    said = (f"{len(meets)} of {len(grid)} values meet the limit; {best:g} is the lowest of them that is at least {FLOOR:g}." if best in meets else
            f"No value of at least {FLOOR:g} meets the limit, so the strictest is used." if meets else "No value meets the limit, so the strictest is used.")
    clean_wrong, wrong = max(t["clean"]["silent_errors"] for t in table), max(t["silent_errors"] for t in table)
    if not wrong:
        said += " No accepted value was wrong at any grid value, on clean or on damaged pages, so the development pages cannot choose. The value comes from the rule alone and is not a finding."
    elif not clean_wrong:
        said += " On the clean pages no accepted value was wrong at any grid value, so the clean pages alone could not choose. The damaged copies decide."
    at = next(t for t in table if t["threshold"] == best)
    pdfs = len({r["pdf"] for r in usable if r["prob"] >= best})
    said += (f" At {best:g}: {at['accepted']} accepted fields, {at['silent_errors']} wrong, from {at['documents']} documents in {pdfs} PDF files; "
             f"{at['documents_with_error']} of these documents have a wrong accepted field, on the clean page or on a damaged copy. If documents were independent, up to "
             f"{at['documents_upper_limit']:.0%} of such documents could have one (95% limit). The {target:.0%} limit counts fields as if they were independent, and the reading "
             "rules were written on the same documents, so it is a guide and not a promise.")
    return best, table, f"{said} {rule}"


def write_errors(rows, path, image_of, run):
    """Every silent error of every system, for reading by hand. 'cause' is left empty on purpose."""
    show = lambda v: v if isinstance(v, str) else "" if v is None else json.dumps(v, ensure_ascii=False)
    bad = [r for r in rows if is_silent(r)]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["set", "variant", "system", "run", "doc_id", "field", "critical", "printed_value_gold", "accepted_value",
                    "reading_a", "reading_b", "reasons", "page_images", "cause"])
        for r in sorted(bad, key=lambda r: (r["system"] != "OURS", r["set"], r["system"], r["doc_id"], FIELDS.index(r["field"]) if r["field"] in FIELDS else 0)):
            w.writerow([r["set"], r["variant"], r["system"], run if r["system"] not in ("B0", "B1") else "", r["doc_id"], r["field"],
                        "yes" if r["critical"] else "no", show(r["gold"]), show(r["value"]), show(r["a"]), show(r["b"]),
                        " | ".join(r["reasons"]), " ".join(image_of(r)), ""])
    return len(bad)
