"""One mark for every answer on the test documents: Patram alone above, RokPatra below, one column for one order.

Reads the saved model answers through the scoring code of evaluate.py and stops when its counts differ from results/summary.json.
Usage: python scripts/draw_answers.py     writes results/answers.svg and results/answers.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval import score  # noqa: E402
from rokpatra.normalise import FIELDS  # noqa: E402

NAMES = {"notification_no": "Number", "order_date": "Order date", "publication_date": "Print date", "legal_section": "Section of the law",
         "action": "What it does", "drugs": "Medicines", "scope": "Limits", "acts_on": "Earlier order"}
SETS = ("test_scan", "test_digital")
PX, PY, LEFT, INK, GREY, RED, AMBER = 20, 22, 150, "#141b38", "#46506b", "#a90f1d", "#f4b63f"


def answers(root=ROOT):
    """{docs, scans, rows, alone, ours}: '.' accepted and right, 'x' accepted and wrong, 'p' for a person. One string for each field, one letter for each order."""
    paths = score.Paths.real(root)
    docs, gold = score.load_docs(paths)
    thresholds = json.loads(paths.thresholds.read_text(encoding="utf-8"))
    runs = score.load_cache(paths, docs)[0]
    run = score.main_run(runs, thresholds.get("main_run"))[0]
    rows = [r for r in score.run_all(docs, gold, {}, runs, run, thresholds, systems=("B2", "OURS"), sets=SETS)]
    order = sorted({r["doc_id"] for r in rows}, key=lambda d: (SETS.index(docs[d]["set"]), list(docs).index(d)))
    mark = {(r["system"], r["doc_id"], r["field"]): "x" if score.is_silent(r) else "." if r["status"] == "accept" else "p" for r in rows}
    grid = lambda s: ["".join(mark[s, d, f] for d in order) for f in FIELDS]
    return {"docs": order, "scans": sum(docs[d]["set"] == SETS[0] for d in order), "rows": [NAMES[f] for f in FIELDS], "alone": grid("B2"), "ours": grid("OURS")}


def count(grid):
    text = "".join(grid)
    return {"fields": len(text), "accepted": len(text) - text.count("p"), "silent": text.count("x"), "person": text.count("p")}


def problems(a, summary):
    out, both = [], summary["sets"]["both_tests"]
    for name, system in (("alone", "B2"), ("ours", "OURS")):
        mine, s = count(a[name]), both[system]
        theirs = {"fields": s["fields"], "accepted": s["accepted"], "silent": s["silent"], "person": s["review"] + s["abstain"]}
        if mine != theirs:
            out.append(f"{system}: the marks give {mine}, results/summary.json says {theirs}")
    return out


def _panel(a, name, y, head):
    out = [f'<text x="16" y="{y}" font-size="17" font-weight="700" fill="{INK}">{head}</text>']
    for k, (label, row) in enumerate(zip(a["rows"], a[name])):
        cy = y + 28 + k * PY
        out.append(f'<text x="16" y="{cy + 4}" font-size="13" fill="{GREY}">{label}</text>')
        for c, m in enumerate(row):
            cx = LEFT + 10 + c * PX
            out.append(f'<circle cx="{cx}" cy="{cy}" r="3" fill="#aeb8cf"/>' if m == "." else
                       f'<path d="M{cx} {cy - 6}l6 6l-6 6l-6-6z" fill="{AMBER}" stroke="#8a5a00" stroke-width=".7"/>' if m == "p" else
                       f'<path d="M{cx - 5} {cy - 5}l10 10m0-10l-10 10" stroke="{RED}" stroke-width="3" fill="none"/>')
    x = LEFT + a["scans"] * PX
    out.append(f'<path d="M{x} {y + 16}v{len(a["rows"]) * PY}" stroke="{GREY}" stroke-dasharray="4 3"/>')
    return out


def svg(a):
    n, o, w = count(a["alone"]), count(a["ours"]), LEFT + len(a["docs"]) * PX + 20
    step = 28 + len(a["rows"]) * PY + 20
    alt = f"{n['fields']} answers. Patram alone: {n['silent']} wrong. RokPatra: {o['accepted']} accepted, {o['silent']} of them wrong, {o['person']} to a person or left empty."
    body = _panel(a, "alone", 30, f"One reading of Patram, everything accepted: {n['silent']} of {n['fields']} wrong")
    body += _panel(a, "ours", 30 + step, f"RokPatra: {o['accepted']} accepted, {o['silent']} of them wrong, {o['person']} to a person or left empty")
    y = 30 + 2 * step
    body.append(f'<text x="16" y="{y}" font-size="13" fill="{GREY}">One column is one order; left of the dashed line {a["scans"]} real scans. '
                "Dot: accepted. Red cross: accepted and wrong. Amber: a person looks at it, or it is left empty.</text>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {y + 16}" font-family="Segoe UI, Arial, sans-serif" role="img" aria-label="{alt}"><title>{alt}</title>'
            f'<rect width="{w}" height="{y + 16}" fill="#fff"/>' + "".join(body) + "</svg>\n")


def main():
    a = answers()
    wrong = problems(a, json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8")))
    if wrong:
        sys.exit("Nothing was drawn. " + "; ".join(wrong))
    (ROOT / "results/answers.json").write_text(json.dumps(a, indent=1) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "results/answers.svg").write_text(svg(a), encoding="utf-8", newline="\n")
    print(count(a["alone"]), count(a["ours"]))


if __name__ == "__main__":
    main()
