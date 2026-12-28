"""Recompute every table from saved model output. No graphics card, no network.

  python evaluate.py                      all tables: results/tables.md, summary.json, errors.csv and risk_coverage.svg
  python evaluate.py --partial            the same when readings are still missing; every table and summary.json then say so
  python evaluate.py --doc file.pdf       the accept / review / abstain answer for one gazette, when a saved reading exists
  python evaluate.py --choose-threshold   pick the token-probability threshold on the dev documents and their damaged copies (before the test run)
  python evaluate.py --text-layer         save the PDF text layer as cache/text_layer.jsonl for baseline B0 (needs the PDFs)
  python evaluate.py --fixture            the same program on made-up data, written to results/fixture/ only

It refuses to run when the images, gold answers, benchmark questions, prompts, thresholds or the code that decides differ from data/hashes.json
(scripts/freeze.py), and when the scored run has not read everything in a set it has begun.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from eval import report, score, stats  # noqa: E402
from rokpatra import gate  # noqa: E402
from rokpatra.normalise import FIELDS  # noqa: E402
from scripts import freeze  # noqa: E402

GRID = (0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.99)
TARGET, CONFIDENCE = 0.05, 0.95


def stop(lines, code=2):
    print("Stopped. Nothing was scored.\n  " + "\n  ".join(lines[:15]) + (f"\n  and {len(lines) - 15} more" if len(lines) > 15 else ""), file=sys.stderr)
    sys.exit(code)


def load(paths, hashes, run=None):
    docs, gold = score.load_docs(paths)
    thresholds = json.loads(paths.thresholds.read_text(encoding="utf-8"))
    runs, other, remarks = score.load_cache(paths, docs)
    errors, dropped = score.check_cache(runs, hashes)
    if errors:
        stop(errors)
    name, why = score.main_run(runs, run or thresholds.get("main_run"))
    return docs, gold, thresholds, runs, other, remarks + dropped, name, why


def evaluate(paths, run=None, partial=False):
    found = freeze.problems(paths)
    if found:
        stop(found)
    hashes = json.loads(paths.hashes.read_text(encoding="utf-8"))
    docs, gold, thresholds, runs, other, remarks, name, why = load(paths, hashes, run)
    pictures = freeze.missing_pictures(hashes, freeze.current(paths))
    if pictures:
        remarks.append(freeze.about_missing(pictures))
    stress = score.load_stress(paths)
    items, asked_public = score.public_slots(paths, other)
    errors, dropped = score.check_public(items, asked_public, paths.fixture)
    if errors:
        stop(errors)
    remarks += dropped
    gaps = {**score.gaps(score.asked(docs, gold, stress), runs, name), **score.gaps({"public": [(d, "clean") for d in items]}, asked_public, name)} if name else {}
    if gaps and not partial:
        stop([score.say_gap(s, g, name) for s, g in gaps.items()] + remarks + ["With --partial the tables are made all the same, and each one says that it is partial."])
    files = {x["file"] for x in other if x["doc_id"] in items} | {x["file"] for cases in runs.values() for slot in cases.values() for x in slot.values()}
    args = (docs, gold, stress, runs, name, thresholds)
    rows = score.run_all(*args)
    sweep = score.run_all(*args, off=("probability",), systems=("OURS",), sets=("test_scan", "test_digital")) if name else []
    of = lambda rs, s, set_: [r for r in rs if r["system"] == s and r["set"] == set_]
    here = [s for s in report.SET_ORDER if any(r["set"] == s for r in rows)]
    public = score.public_rows(items, asked_public.get(name, {}), thresholds)
    answered = len({r["doc_id"] for r in public})
    ocr, ocr_right = score.ocr_run(runs, docs, gold)
    if len(ocr_right) > 1:
        remarks.append("baseline B1 uses " + ocr + ", the setting with most fields right on the development documents ("
                       + ", ".join(f"{k}: {v}" for k, v in ocr_right.items()) + ")")
    for set_ in here if ocr else ():
        cases = {(r["doc_id"], r["variant"]) for r in of(rows, "OURS", set_)}
        without = [c for c in cases if score.ocr_text(runs, ocr, *c) is None]
        if without:
            remarks.append(f"ordinary OCR, the third look at the page, has no text for {len(without)} of {len(cases)} documents or pages of {set_}, so its checks did not run there")
    orphans = {k for cases in runs.values() for k in cases if k[1] != "clean"} - set(stress)
    if orphans:
        remarks.append(f"{len(orphans)} damaged pages were read but are not in data/stress_manifest.json, so they are not scored")

    md = [f"# {'FIXTURE ' if paths.fixture else ''}Results", ""]
    if paths.fixture:
        md += [report.FIXTURE_BANNER, ""]
    if gaps:
        md += ["> **PARTIAL RUN. Not every page has been read, so these are not final numbers.** A document without a reading counts as not accepted, and that "
               "makes the silent errors per 100 fields too low. " + ". ".join(score.say_gap(s, g, name) for s, g in gaps.items()) + ".", ""]
    title = lambda text, *sets: f"**{text}{report.partial_mark(gaps, sets)}**"
    status = thresholds.get("status", "")
    md += [f"Made by `python evaluate.py{' --fixture' if paths.fixture else ''}` from saved model output. Data frozen {hashes['frozen_at']}"
           + (f", frozen again {len(hashes['history'])} time(s), see data/hashes.json" if hashes.get("history") else "") + ".",
           "", f"- Patram run: {f'`{name}` ({why})' if name else 'none, ' + why}. Token-probability threshold: {thresholds['min_token_prob']:g} ({status}).",
           "- A field is accepted, sent to review, or abstained. A **silent error** is a wrong value that was accepted. The headline is silent errors per 100 fields asked.",
           "- Fields on one page are not independent, so the interval that resamples whole PDF files is the one to trust. It is still a little too narrow for so few files.",
           "- B0, B1 and B2 accept everything, so a blank counts as the answer \"not stated\". B3 counts every null or empty answer as Patram declining to answer. B0 cannot read pages without a text layer and abstains there. Two scanned orders exist elsewhere as a readable copy, and B0 gets that copy.",
           "- B2 is Patram's first reading accepted in full, after the same tidying our system uses.",
           f"- Ours also uses the text of ordinary OCR (`{ocr}`, the run of B1) as a third look at the page. It can hold an answer back: a number it does not show, an earlier order, a draft or a date line it does. It never gives an answer." if ocr else
           "- Ordinary OCR has not run, so it could not serve as a third look at the page.",
           "- Gold answers: " + "; ".join(f"{n} documents by {who}" for who, n in Counter(g.get("labelled_by") or "unknown" for g in gold.values()).items()) + ".",
           "- Critical fields: " + ", ".join(f for f in FIELDS if f in score.CRITICAL) + "."]
    md += [f"- Remark: {r}." for r in remarks]
    outside = sum(x["doc_id"] not in items for x in other)
    if outside:
        md.append(f"- {outside} saved answers belong to documents outside data/docset.json and data/public_items.jsonl and are not scored.")
    md.append("")
    for set_ in [s for s in here if not s.startswith("stress")]:
        n = report.summary([r for r in rows if r["set"] == set_ and r["system"] == next(r["system"] for r in rows if r["set"] == set_)])
        md += [f"## {report.SET_NAMES[set_]}", "", f"{n['docs']} documents from {n['pdfs']} PDF files, {n['fields']} fields.", "",
               title("Table 1. Main result", set_), "", report.table_main(rows, set_), "",
               title("Table 1b. What the page states, and what it does not", set_), "", report.table_abstention(rows, set_), ""]
        if set_ != "dev":
            md += [title("Comparison named in advance: ours against accepting everything", set_), "", report.comparison(rows, set_), ""]
        md += [title("Table 2. By field", set_), "", report.table_fields(rows, set_), ""]
        if name and of(rows, "OURS", set_):
            variants = {k: score.run_all(*args, off=(k,), systems=("OURS",), sets=(set_,)) for k, _ in report.ablations(gate.CHECKS)}
            md += [title("Table 4. What each check adds", set_), "", report.table_ablation(of(rows, "OURS", set_), variants, of(rows, "B2", set_)), ""]
    for set_ in ("test_scan", "test_digital"):
        if set_ not in here:
            md += [f"## {report.SET_NAMES[set_]}", "", "Not run: the cache holds no output for this set.", ""]
    md += [f"## {report.SET_NAMES['public']}", ""]
    md += ["One question per document, read by the same run and judged with the same threshold. The comparison is our own, so this is not a leaderboard score: the values "
           "are compared key by key, and case, spaces, quotes and thousands commas do not count, but every digit and every word does. An answer that does not have the form "
           "the benchmark asks for is not accepted by any system.", "",
           title(f"{answered} of {len(items)} answered", "public") + ("" if answered == len(items) else ". Questions without both readings are not counted."), "", report.table_public(public), ""] if public else ["Not run.", ""]
    md += ["## Table 3. Damaged pages", "", title("Damaged copies of test pages", "stress"), "", report.table_stress(rows), ""]
    if any(r["set"] == "stress_dev" for r in rows):
        md += [title("Damaged copies of development pages (used to set the threshold, not a result)", "stress_dev"), "", report.table_stress(rows, "stress_dev"), ""]
    md += ["## Table 5. Speed and memory", "", *([title("Saved calls so far"), ""] if gaps else []), report.table_speed(runs), ""]
    changed = report.table_runs(runs, name, gold)
    if changed:
        md += [changed, ""]
    md += ["## Table 6. Every silent error of our system on the test sets", "", *([title("Errors found so far", "test_scan", "test_digital", "stress"), ""] if gaps else []), report.list_silent(rows), ""]
    if thresholds.get("table"):
        md += ["## Table 7. How the threshold was set", "", thresholds["note"], "", report.table_threshold(thresholds), ""]

    tag = "FIXTURE_" if paths.fixture else ""
    svg = f"{tag}risk_coverage.svg"
    numbers = []
    for set_ in ("test_scan", "test_digital"):
        pair = report.area_numbers(of(rows, "B2", set_))
        if pair:
            numbers.append(f"{set_}: AURC {pair[0]:.3f}, AUGRC {pair[1]:.3f}")
    md += ["## Figure 1. Silent errors against accepted share", "", f"![Silent errors per 100 fields against the share of fields accepted]({svg})", "",
           "Token probability of reading A as the only signal, over all thresholds (lower is better): " + ("; ".join(numbers) or "not run, no token probabilities") + ".", ""]

    paths.out.mkdir(parents=True, exist_ok=True)
    text = "\n".join(md)
    (paths.out / f"{tag}tables.md").write_text(text, encoding="utf-8", newline="\n")
    (paths.out / svg).write_text(report.chart(rows, sweep, thresholds["min_token_prob"], paths.fixture, bool(gaps)), encoding="utf-8", newline="\n")
    (paths.out / f"{tag}summary.json").write_text(json.dumps({"made_by": "evaluate.py", "fixture": paths.fixture, "run": name, "frozen_at": hashes["frozen_at"],
        "min_token_prob": thresholds["min_token_prob"], "partial": bool(gaps), "missing_readings": gaps, "public_answered": {"answered": answered, "of": len(items)},
        "cache_files": {f: freeze.sha_text(paths.cache / f) for f in sorted(files)},          # sha256 with Unix line ends
        **report.numbers(rows + public, gaps)}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    images = lambda r: [] if r["set"] == "public" else stress[(r["doc_id"], r["variant"])]["images"] if r["variant"] != "clean" else docs[r["doc_id"]]["images"]
    n = score.write_errors(rows + public, paths.out / f"{tag}errors.csv", images, name)
    print(text)
    if items:
        print(f"Public benchmark: {answered} of {len(items)} answered")
    if gaps:
        print("PARTIAL RUN: " + "; ".join(score.say_gap(s, g, name) for s, g in gaps.items()))
    print(f"Written to {paths.out.as_posix()}/: {tag}tables.md, {tag}summary.json, {svg}, {tag}errors.csv ({n} silent errors over all systems)")


def choose_threshold(paths, run=None):
    """The development documents and their damaged copies only. Writes configs/thresholds.json; freeze afterwards."""
    docs, gold, thresholds, runs, _, remarks, name, why = load(paths, freeze.known(paths), run)
    if not name:
        stop(["No Patram output for the dev documents is in the cache."])
    dev = {d: g for d, g in gold.items() if docs[d]["set"] == "dev"}
    stress = {k: c for k, c in score.load_stress(paths).items() if k[0] in dev}
    if not stress:
        stop(["data/stress_manifest.json holds no damaged copies of development pages, and the rule needs them: python scripts/make_stress.py"])
    gaps = []
    for set_, cases in score.asked(docs, dev, stress).items():
        lacking = [(d, v, k) for d, v in cases for k in "AB" if k not in runs[name].get((d, v), {})]
        if lacking:
            what = {"dev": "development documents", "stress_dev": "damaged copies of development pages"}[set_]
            gaps.append(f"{len({x[:2] for x in lacking})} of {len(cases)} {what} lack a reading in run {name}: reading A of {sum(k == 'A' for *_, k in lacking)}, "
                        f"reading B of {sum(k == 'B' for *_, k in lacking)}, for example {' '.join(lacking[0])}")
    if gaps:
        stop(gaps + remarks + ["The threshold is chosen when all of them have been read with the current prompts. configs/thresholds.json was not changed."])
    rows = score.run_all(docs, dev, stress, runs, name, thresholds, off=("probability",), systems=("OURS",), sets=("dev", "stress_dev"))
    best, table, note = score.choose_threshold(rows, GRID, TARGET, CONFIDENCE)
    seen = sorted({score.set_of(docs[d], None) if v == "clean" else "stress" for cases in runs.values() for (d, v), slot in cases.items()
                   if docs[d]["set"] != "dev" and ("A" in slot or "B" in slot)})
    count = lambda set_: {"documents": len({r["doc_id"] for r in rows if r["set"] == set_}), "pages": len({(r["doc_id"], r["variant"]) for r in rows if r["set"] == set_}),
                          "pdf_files": len({r["pdf"] for r in rows if r["set"] == set_}), "fields": sum(r["set"] == set_ for r in rows)}
    new = {"min_token_prob": best, "status": "chosen on the development pages, clean and damaged" if table else "strict default, nothing to choose from", "main_run": name, "note": note,
           "rule": score.threshold_rule(GRID, TARGET, CONFIDENCE), "target_silent_error_rate": TARGET, "confidence": CONFIDENCE, "grid": list(GRID), "lowest_allowed": score.FLOOR,
           "clean": count("dev"), "damaged": count("stress_dev"), "table": table, "test_output_already_present": seen}
    paths.thresholds.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8", newline="\n")
    for r in remarks:
        print("Remark:", r)
    print(f"Run {name} ({why}): {new['clean']['documents']} clean documents and {new['damaged']['pages']} damaged copies, {len(rows)} fields\n{note}")
    for t in table:
        print(f"  {t['threshold']:.2f}: {t['accepted']} accepted, {t['silent_errors']} wrong ({t['clean']['silent_errors']} of {t['clean']['accepted']} on clean pages, "
              f"{t['damaged']['silent_errors']} of {t['damaged']['accepted']} on damaged ones), upper limit {t['upper_limit']:.3f}, {'within' if t['meets_target'] else 'above'} the limit")
    print(f"With no error, {stats.fields_needed(TARGET, 0, 1 - (1 - CONFIDENCE) / len(GRID))} accepted fields are needed to meet the limit.")
    print(f"min_token_prob = {best}. Now freeze: python scripts/freeze.py" + (" --fixture" if paths.fixture else ""))
    if seen:
        print(f"Warning: output for {', '.join(seen)} is already in the cache. This is recorded in thresholds.json.")


def show_document(paths, file):
    """What the system says about one PDF or page image, from a saved reading."""
    file = Path(file)
    if not file.is_file():
        stop([f"{file} does not exist."])
    sha = hashlib.sha256(file.read_bytes()).hexdigest()
    docs = {d["doc_id"]: d for d in json.loads(paths.docset.read_text(encoding="utf-8"))}
    now = freeze.known(paths)
    runs, _, _ = score.load_cache(paths, docs)
    errors, _ = score.check_cache(runs, now)
    if errors:
        stop(errors)
    thresholds = json.loads(paths.thresholds.read_text(encoding="utf-8"))
    name, _ = score.main_run(runs, thresholds.get("main_run"))
    hits = [d for d in docs.values() if d.get("pdf_sha256") == sha or any(now["images"].get(p) == sha for p in d["images"])]
    ready = [d for d in hits if name and runs[name].get((d["doc_id"], "clean"))]
    ocr = score.ocr_run(runs, *score.load_docs(paths))[0] if ready else None                    # the same three witnesses as in the tables
    if not ready:
        print(("This file is in our document set, but no reading of it is saved here yet." if hits else "No saved reading exists for this file.")
              + "\nReading a new document needs Patram 1.5 and a graphics card, or the Playground: see the README for both."
              + "\nNo answer is given, because an unread page must not look like a checked one.")
        sys.exit(3)
    if paths.fixture:
        print("FIXTURE: made-up answers, not a real reading.")
    for d in ready:
        print(f"\n{d['doc_id']}  ({d['src']}, pages {', '.join(map(str, d['pages']))}; run {name})")
        for f, r in score.ours(runs[name][(d["doc_id"], "clean")], thresholds, page_text=score.ocr_text(runs, ocr, d["doc_id"])).items():
            value = r["value"] if isinstance(r["value"], str) else "not stated" if not r["value"] else "; ".join(
                f"{x['notification_no']} of {x['date'] or 'no date'}" if "notification_no" in x else str(x.get("text")) for x in r["value"])
            print(f"  {r['status'].upper():8}{f:18}{'' if r['status'] == 'abstain' else value}")
            print("".join(f"{'':28}- {why.split(': ', 1)[-1]}\n" for why in r["reasons"]), end="")
    print("\nProof pages: " + ", ".join(p for d in ready for p in d["images"]))


def save_text_layer(paths, sets):
    """Baseline B0 reads the text inside the PDF. Saved once, because the PDFs themselves are not in the repository."""
    import pypdfium2 as pdfium
    docs, target = json.loads(paths.docset.read_text(encoding="utf-8")), paths.cache / "text_layer.jsonl"
    lines = []
    for d in docs:
        if sets and d["set"] not in sets:
            continue
        # Two scanned orders also exist on the regulator's site as a readable copy. Plain code gets that copy, or the comparison would be unfair.
        pdf = pdfium.PdfDocument(str(paths.root / (d.get("text_copy") or d["src"])))
        pages = range(1, len(pdf) + 1) if d.get("text_copy") else d["pages"]
        text = "\n".join(pdf[p - 1].get_textpage().get_text_range() for p in pages) if d["text_layer"] or d.get("text_copy") else ""
        lines.append({"run": "text_layer", "doc_id": d["doc_id"], "reading": "TEXT", "variant": "clean",
                      "images": [], "prompt_id": None, "prompt_sha256": None, "raw_text": text, "tokens": None, "truncated": False, "seconds": None,
                      "peak_mem_gb": None, "model": "pypdfium2 " + str(pdfium.PYPDFIUM_INFO), "revision": None, "precision": None, "device": "cpu", "source": "text-layer"})
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8", newline="\n")
    print(f"{len(lines)} documents, {sum(not x['raw_text'] for x in lines)} without a text layer -> {target.as_posix()}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--doc", metavar="FILE", help="one PDF or page image")
    ap.add_argument("--choose-threshold", action="store_true")
    ap.add_argument("--text-layer", action="store_true")
    ap.add_argument("--set", action="append", help="with --text-layer: only this set (repeatable)")
    ap.add_argument("--run", help="name of the Patram run to score, instead of the one in configs/thresholds.json")
    ap.add_argument("--partial", action="store_true", help="make the tables although readings are missing; they say so")
    ap.add_argument("--fixture", action="store_true", help="made-up data, results/fixture/ only")
    a = ap.parse_args(argv)
    paths = score.Paths.for_fixture(ROOT) if a.fixture else score.Paths.real(ROOT)
    if a.text_layer:
        save_text_layer(paths, a.set)
    elif a.choose_threshold:
        choose_threshold(paths, a.run)
    elif a.doc:
        show_document(paths, a.doc)
    else:
        evaluate(paths, a.run, a.partial)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
