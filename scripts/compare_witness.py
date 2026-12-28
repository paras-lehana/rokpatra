"""Does Patram, looking at the picture of a page, read the same order that plain code read from the text inside the PDF?

Takes the saved readings of data/witness_docs.json (cache/patram_witness_*.jsonl) and of the old scanned orders in
data/registry_docs.json (cache/patram_registry_*.jsonl). The project's own gate compares reading A with reading B. Then number, date,
action and drugs are compared with the registry's lines of that order. Every order ends in one of four groups:

  both_agree  the gate accepts all of them and they are the registry's values: a second witness of another kind
  differ      a reading of Patram gives another value than the registry
  not_sure    no value speaks against the registry, but the gate does not accept one, or something is missing
  not_read    no answer yet, or an answer that holds none of the values

"answers" counts the single answers behind that: how many of Patram's own (reading A) are another value than the registry's, and how many
of the accepted ones are. It is an extra check, not a test. The registry is no hand-checked key: for these orders it holds what plain code
read from the PDF's text, and the same code also sorts the words of reading B. "answers" has the Hindi check always on, as for anybody
who has only the picture. The groups above leave it out where the only Hindi number on the page is known to be the next order's.

A person decides about "differ" and "not_sure". Code settles nothing here and does not touch the registry.
Usage: python scripts/compare_witness.py [--cache FOLDER] [--out results/witness.json]
"""
import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.score import read_jsonl  # noqa: E402
from rokpatra.drugs import canonical, load_aliases, parse_combo, parse_strength  # noqa: E402
from rokpatra.gate import codes  # noqa: E402
from rokpatra.normalise import is_empty, norm, norm_drugs  # noqa: E402
from rokpatra.parse import damaged  # noqa: E402
from rokpatra.prompts import PROMPTS  # noqa: E402
from rokpatra.readers import REAL_SOURCES, judge  # noqa: E402

FIELDS = ("notification_no", "order_date", "action", "drugs")
GROUPS = ("both_agree", "differ", "not_sure", "not_read")
ALIASES = load_aliases()
NOT_OBJECTIONS = {"not_stated", "readings_agree", "hindi_agrees", "no_second_witness", "no_token_probability", "series_filled", "no_heading"}
NO_LINE = "no_registry_line: the registry has no line of this order, only its number and date could be compared"


# ---- one form for the drugs of both sides -------------------------------------------------------------------------------------------
def strength(v):
    """'500 mg', '> 100 mg' or '250 mg / 500 mg', from the registry's form or from printed words. Words nobody understands stay as they are."""
    if not v:
        return ""
    if isinstance(v, str):
        v = parse_strength(v) or f"?{v}"
    if isinstance(v, str):
        return v
    return " / ".join(f"{'' if x['op'] == '=' else x['op'] + ' '}{x['value']} {x['unit']}" for x in (v if isinstance(v, list) else [v]))


def medicine(ingredients):
    """('paracetamol 325 mg', 'tramadol 37.5 mg'): sorted, with the registry's one name for every spelling and salt."""
    out = []
    for i in ingredients:
        for part in [i] if i.get("strength") else parse_combo(str(i.get("name") or "")) or [i]:
            out.append(f"{canonical(str(part.get('name') or '?'), ALIASES)} {strength(part.get('strength'))}".strip())
    return tuple(sorted(out))


def medicines(drugs):
    return frozenset(medicine(d.get("ingredients") or parse_combo(str(d.get("text") or ""))) for d in drugs)


def registry_values(events, listed):
    """What the registry says about one order. None: it gives nothing to compare with, for example an order that only changes another one."""
    actions = {{"notice": "none"}.get(e["action"], e["action"]) for e in events}
    subjects = [s for e in events for s in e["subjects"] if s.get("text")]
    # Where the names were added by us, or stand for a whole group, only the printed words can be compared.
    drugs = medicines([{"text": s["text"]} if s.get("names_added") or s.get("match") == "class" else s for s in subjects])
    return {"notification_no": norm("notification_no", listed["notification_no"]), "order_date": listed["date"],
            "action": actions.pop() if len(actions) == 1 else None, "drugs": drugs or None}


def patram_value(field, v):
    if is_empty(field, v) or damaged(v):
        return None
    return medicines(v) if field == "drugs" else norm(field, v)


# ---- one order ------------------------------------------------------------------------------------------------------------------------
def shown(v):
    return sorted(" + ".join(m) for m in v) if isinstance(v, frozenset) else v


def compare_field(field, d, want):
    """None when the gate accepts the registry's value, else {field, registry, patram_a, patram_b, gate, group, why}."""
    a = patram_value(field, d["a"] if is_empty(field, d["a"]) or d["value"] is None else d["value"])      # the gate may have filled in the series
    b = patram_value(field, d["b"])
    other = [r for r, v in (("A", a), ("B", b)) if v not in (None, want)]
    if not other and d["status"] == "accept" and a is not None:
        return None
    if other:
        why = f"reading {' and reading '.join(other)}: another value than the registry"
        if field == "drugs":
            got = frozenset().union(*(v for v in (a, b) if v))
            why += "".join(f"; only {side}: {', '.join(shown(only))}" for side, only in (("in the registry", want - got), ("read by Patram", got - want)) if only)
    else:
        why = "; ".join(r for r in d["reasons"] if r.split(":", 1)[0] not in NOT_OBJECTIONS) or "no_value: Patram gives no value"
    return dict(field=field, registry=shown(want), patram_a=shown(a), patram_b=shown(b), gate=d["status"], group="differ" if other else "not_sure", why=why)


def judge_order(doc, slot, events, thresholds):
    """{group, fields, ...} of one order. slot = {"A": cache line, "B": cache line}, either may be missing."""
    want = registry_values(events, doc["listed_as"])
    # When the only Hindi number on these pages is the next order's, it says nothing about this one.
    off = () if doc.get("own_hindi_number", True) else ("hindi",)
    got = judge(slot, thresholds, off=off) if slot else {}
    picture_only = judge(slot, thresholds) if slot and off else got
    if not any(patram_value(f, got[f][r]) is not None for f in FIELDS if got for r in "ab"):
        return dict(group="not_read", answered=bool(slot), fields=[])
    fields = [x for f in FIELDS if want[f] is not None for x in [compare_field(f, got[f], want[f])] if x]
    answers = {f: dict(accepted=x["status"] == "accept", first_same=patram_value(f, x["a"]) == want[f], same=patram_value(f, x["value"]) == want[f])
               for f, x in picture_only.items() if f in FIELDS and want[f] is not None}
    if not events:
        fields.append(dict(field="registry", registry=None, patram_a=shown(patram_value("drugs", got["drugs"]["a"])), patram_b=shown(patram_value("drugs", got["drugs"]["b"])),
                           gate=got["drugs"]["status"], group="not_sure", why=NO_LINE))
    group = "differ" if any(x["group"] == "differ" for x in fields) else "not_sure" if fields else "both_agree"
    printed = [{"text": s["text"]} for e in events for s in e["subjects"] if s.get("text")]
    same_words = want["drugs"] is None or norm_drugs(printed) == norm_drugs(got["drugs"]["value"])
    return dict(group=group, answered=True, fields=fields, answers=answers, other_words=None if same_words or group != "both_agree" else
                dict(registry=[p["text"] for p in printed], patram=[d.get("text") for d in got["drugs"]["value"]]))


# ---- all orders -----------------------------------------------------------------------------------------------------------------------
def pages_of(doc):
    return doc.get("images") or [f"witness/{doc['doc_id']}_p{p}.png" for p in doc["pages"]]


def load_answers(cache, docs, sources=REAL_SOURCES):
    """({doc_id: (run, {"A": line, "B": line})}, remarks). An order is taken from one run only, the one that has most of it."""
    found, left = defaultdict(lambda: defaultdict(dict)), Counter()
    for path in sorted(p for kind in ("witness", "registry") for p in cache.glob(f"patram_{kind}_*.jsonl")):
        for line in read_jsonl(path):
            doc = docs.get(line["doc_id"])
            why = "of an order that is not on our lists" if not doc else "of another source" if line["source"] not in sources else \
                "made with another prompt" if line["prompt_sha256"] != PROMPTS[line["reading"]].sha256 else \
                "read from other pages than the list names now" if [i["path"] for i in line["images"]] != pages_of(doc) else ""
            if why:
                left[f"{path.name}: answers {why}, left out"] += 1
            else:
                found[line["doc_id"]][line["run"]][line["reading"]] = line
    return {d: max(sorted(runs.items()), key=lambda x: len(x[1])) for d, runs in found.items()}, dict(left)


def lines_of(listed, by_order):
    """(the registry's lines of an order, listed_as). CDSCO files some old orders under another day than the one printed on them;
    then the registry's day counts, as long as it has only one day in that year for that number."""
    key = listed["notification_no"], listed["date"]
    days = {d for no, d in by_order if no == key[0] and d[:4] == key[1][:4]}
    if key not in by_order and len(days) == 1:
        listed = dict(listed, date=days.pop(), filed_under=key[1])
    return by_order.get((key[0], listed["date"]), []), listed


def count_answers(rows):
    """Per field and in all: compared, patram_other (reading A gives another value than the registry), accepted, accepted_other,
    held (for a person, or left empty) and held_same (reading A was the registry's value all the same: what the caution costs)."""
    names = "compared", "patram_other", "accepted", "accepted_other", "held", "held_same"
    n = {f: dict.fromkeys(names, 0) for f in (*FIELDS, "all")}
    for f, x in ((f, x) for row in rows for f, x in row.items()):
        for c in n[f], n["all"]:
            for name, yes in zip(names, (True, not x["first_same"], x["accepted"], x["accepted"] and not x["same"], not x["accepted"], not x["accepted"] and x["first_same"])):
                c[name] += yes
    return n


def report(docs, answers, by_order, thresholds):
    """The numbers and lists for one set of orders."""
    single = []
    out = dict(asked=len(docs), read=0, **dict.fromkeys(GROUPS, 0), not_sure_because=Counter(), by_pdf={}, differences=[], unsure=[],
               empty_answers=[], agreed=[], agreed_in_other_words=[])
    for d in docs:
        events, listed = lines_of(d["listed_as"], by_order)
        d = dict(d, listed_as=listed)
        run, slot = answers.get(d["doc_id"], (None, {}))
        r = judge_order(d, slot, events, thresholds)
        single.append(r.get("answers", {}))
        out[r["group"]] += 1
        out["read"] += r["group"] != "not_read"
        pdf = out["by_pdf"].setdefault(Path(d["src"]).name, dict(asked=0, **dict.fromkeys(GROUPS, 0)))
        pdf["asked"] += 1
        pdf[r["group"]] += 1
        if r["group"] == "both_agree":
            out["agreed"] += [e["event_id"] for e in events]
            if r["other_words"]:
                out["agreed_in_other_words"].append(dict(doc_id=d["doc_id"], **r["other_words"]))
        elif r["group"] == "not_read":
            out["empty_answers"] += [d["doc_id"]] if r["answered"] else []
        else:
            notes = [d.get("note")] + [s.get("question") for e in events for s in e["subjects"]] + [e.get("open_question") for e in events]
            row = dict(doc_id=d["doc_id"], **d["listed_as"], pdf=d["src"], page=events[0]["source"]["page"] if "witness" == d["set"] and events else d["pages"][0],
                       pages=d["pages"], run=run, readings="".join(sorted(slot)), fields=r["fields"], known_before=" ".join(n for n in dict.fromkeys(notes) if n))
            out["differences" if r["group"] == "differ" else "unsure"].append(row)
            if r["group"] == "not_sure":
                out["not_sure_because"].update({c for x in r["fields"] for c in codes({"reasons": x["why"].split("; ")})})
    out["not_sure_because"] = dict(sorted(out["not_sure_because"].items(), key=lambda x: (-x[1], x[0])))
    return dict(answers=count_answers(single), **out)


def compare(base=ROOT, cache=None, sources=REAL_SOURCES):
    load = lambda rel: json.loads((base / rel).read_text(encoding="utf-8"))
    witness, old = load("data/witness_docs.json")["docs"], load("data/registry_docs.json")
    answers, left = load_answers(cache or base / "cache", {d["doc_id"]: d for d in witness + old}, sources)
    by_order, thresholds, registry = defaultdict(list), load("configs/thresholds.json"), base / "registry/events.jsonl"
    for e in read_jsonl(registry):
        by_order[e["notification_no"], e["date"]].append(e)
    return dict(made_by="scripts/compare_witness.py", registry_sha256=hashlib.sha256(registry.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                min_token_prob=thresholds["min_token_prob"], runs=dict(Counter(run for run, _ in answers.values())), left_out=left,
                **report(witness, answers, by_order, thresholds), old_orders=report(old, answers, by_order, thresholds))


def table(res):
    row = lambda name, n: f"{name[:44]:46}" + "".join(f"{n[g]:>12}" for g in ("asked", *GROUPS))
    out = [f"{'':46}" + "".join(f"{g.replace('_', ' '):>12}" for g in ("asked", *GROUPS))]
    single = Counter()
    for pdf, n in sorted(res["by_pdf"].items()):
        if n["asked"] > 1:
            out.append(row(pdf, n))
        else:
            single.update(n)
    out += [row("single files", single)] if single else []
    out += [row("all orders that code read from text", res), row("old scanned orders", res["old_orders"])]
    for name, r in (("text", res), ("old", res["old_orders"])):
        n = r["answers"]["all"]
        out.append(f"answers ({name}): {n['compared']} compared, {n['patram_other']} of Patram's own are another value; "
                   f"{n['accepted']} accepted, {n['accepted_other']} of them another value; {n['held']} held back, {n['held_same']} of them were the same")
        if r["not_sure_because"]:
            out.append(f"not sure ({name}), orders by reason: " + ", ".join(f"{k} {n}" for k, n in r["not_sure_because"].items()))
    return "\n".join(out + [f"{why}: {n}" for why, n in res["left_out"].items()])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, help="another folder with patram_witness_*.jsonl")
    ap.add_argument("--out", type=Path, default=ROOT / "results/witness.json")
    a = ap.parse_args(argv)
    res = compare(cache=a.cache)
    print(table(res))
    if not res["runs"]:
        raise SystemExit("No reading by Patram is saved yet, so nothing was written.")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Written: {a.out.as_posix()}. A person decides about the {res['differ'] + res['not_sure']} orders under 'differ' and 'not sure'.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
