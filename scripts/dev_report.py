"""Errors on the development documents, field by field, for tuning. Test documents are never touched here.

Usage: python scripts/dev_report.py [run name] [--stress]
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json

from eval import score

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    paths = score.Paths.real(ROOT)
    docs, gold = score.load_docs(paths)
    dev = {d: g for d, g in gold.items() if docs[d]["set"] == "dev"}
    runs, _ = score.load_cache(paths, docs)[:2]
    run = names[0] if names else None
    thresholds = json.loads((ROOT / "configs/thresholds.json").read_text(encoding="utf-8"))
    rows = score.run_all(docs, dev, score.load_stress(paths) if "--stress" in sys.argv else {}, runs, run, thresholds)
    print("runs:", ", ".join(sorted(runs)))
    for s in score.SYSTEMS:
        mine = [r for r in rows if r["system"] == s]
        if not mine:
            continue
        took = [r for r in mine if r["status"] == "accept"]
        print(f"\n{s}: {len(took)}/{len(mine)} accepted, {sum(r['right'] for r in took)} right, {sum(map(score.is_silent, mine))} silent errors",
              dict(Counter(r["field"] for r in mine if score.is_silent(r))), "handed over:", dict(Counter(r["field"] for r in mine if r["status"] != "accept")))
        for r in mine:
            if score.is_silent(r):
                print(f"   {r['doc_id']:22}{r['variant']:12}{r['field']:17} gold={json.dumps(r['gold'], ensure_ascii=False)[:150]}\n{'':54}got ={json.dumps(r['value'], ensure_ascii=False)[:150]}")


if __name__ == "__main__":
    main()
