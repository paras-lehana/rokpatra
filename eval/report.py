"""Tables (markdown) and the risk and coverage chart (SVG). Every number comes from the rows made in eval/score.py."""
import html
import math

from eval import stats
from eval.score import SYSTEM_NAMES, SYSTEMS, is_silent, parsed
from rokpatra.normalise import CRITICAL, FIELDS, equal, ingredient_counts, norm

SET_NAMES = {"dev": "Development documents (used to build and tune, not a result)", "test_scan": "Test set 1: real scans",
             "test_digital": "Test set 2: orders with a text layer, read as images", "stress": "Stress set: damaged pages",
             "public": "Public benchmark: RealDoc-Bench questions"}
SET_ORDER = ("test_scan", "test_digital", "stress", "dev")
FIXTURE_BANNER = ("> **FIXTURE. These are made-up numbers from made-up answers. They test the program and say nothing about Patram "
                  "or about our system.**")


def pct(x, digits=1):
    return "n/a" if x is None else f"{100 * x:.{digits}f}"


def span(ci, digits=1):
    return "n/a" if ci is None else f"{100 * ci[0]:.{digits}f} to {100 * ci[1]:.{digits}f}"


def table(head, rows):
    esc = lambda c: str(c).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(esc, r)) + " |" for r in rows])


def group(rows, key):
    out = {}
    for r in rows:
        out.setdefault(key(r), []).append(r)
    return out


def summary(rows):
    """All the numbers of one system on one set."""
    n, accepted = len(rows), [r for r in rows if r["status"] == "accept"]
    silent = [r for r in rows if is_silent(r)]
    docs, pdfs = group(rows, lambda r: (r["doc_id"], r["variant"])), group(rows, lambda r: r["pdf"])
    right = len(accepted) - len(silent)
    with_silent = sum(any(is_silent(r) for r in d) for d in docs.values())
    stated, unstated = [r for r in rows if r["stated"]], [r for r in rows if not r["stated"]]
    return {
        "fields": n, "docs": len(docs), "pdfs": len(pdfs), "accepted": len(accepted), "silent": len(silent), "coverage": len(accepted) / n,
        "accuracy": right / len(accepted) if accepted else None,
        "accuracy_wilson": stats.wilson(right, len(accepted)) if accepted else None,
        # with no error at all every resample is perfect, so the exact limit is shown instead of an empty interval
        "accuracy_pdf": stats.bootstrap_ratio([(sum(r["status"] == "accept" and r["right"] for r in p), sum(r["status"] == "accept" for r in p))
                                               for p in pdfs.values()]) if silent and accepted else None,
        "per100": 100 * len(silent) / n,
        "per100_pdf": stats.bootstrap_ratio([(sum(map(is_silent, p)), len(p)) for p in pdfs.values()]) if silent else None,
        "critical": sum(r["critical"] for r in silent), "review": sum(r["status"] == "review" for r in rows),
        "abstain": sum(r["status"] == "abstain" for r in rows), "docs_silent": with_silent,
        "docs_right": sum(all(r["status"] == "accept" and r["right"] for r in d) for d in docs.values()),
        "docs_bound": stats.upper_bound(with_silent, len(docs)),
        "needless": sum(r["status"] == "abstain" for r in stated) / len(stated) if stated else None,
        # fields that the page does not state: a value was made up and accepted, or a person looks at it. The rest was rightly given as "not stated".
        "unstated": len(unstated), "unstated_wrong": sum(map(is_silent, unstated)), "unstated_to_person": sum(r["status"] != "accept" for r in unstated),
    }


def partial_mark(gaps, sets=()):
    """What a table title says when readings are missing. gaps comes from score.gaps(); sets are the sets the table shows."""
    if not gaps:
        return ""
    return " (PARTIAL RUN: readings of this set are missing)" if not sets or any(s in gaps for s in sets) else " (partial run, but this set is complete)"


def tidy(x):
    """1.0 -> 1, 1.25 -> 1.2: a count that may be an average over ties."""
    return int(x) if x == int(x) else round(x, 1)


def same_share(ours, b2):
    """Silent errors of accept-all when it may accept only as many fields as ours: the most probable ones, and a random pick (expected value).
    Among fields of equal probability the choice is averaged, so the order of the documents plays no part."""
    size, wrong = sum(r["status"] == "accept" for r in ours), sum(map(is_silent, b2))
    if not size or not b2:
        return None
    top = tidy(stats.surest([(r["prob"], is_silent(r)) for r in b2], size)) if all(r["prob"] is not None for r in b2) else None
    return {"accepted": size, "ours": sum(map(is_silent, ours)), "most_probable": top,
            "random": round(size * wrong / len(b2), 1)}


def numbers(rows, gaps=()):
    """The same numbers as in the tables, for programs: the website, the slides and the write-up read them, nobody copies them by hand.
    "both_tests" is there only when our system and accept-all have read both test sets, and nothing in them is missing (gaps)."""
    sets = {k: {s: summary(x) for s, x in group(v, lambda r: r["system"]).items()} for k, v in group(rows, lambda r: r["set"]).items()}
    both = ("test_scan", "test_digital")
    tests = [r for r in rows if r["set"] in both] if not any(s in gaps for s in both) and all("OURS" in sets.get(s, {}) and "B2" in sets[s] for s in both) else []
    tests = [r for r in tests if all(r["system"] in sets[s] for s in both)]                  # a baseline that ran on one set only is left out
    if tests:
        sets["both_tests"] = {s: summary(x) for s, x in group(tests, lambda r: r["system"]).items()}
    of = lambda rs, s: [r for r in rs if r["system"] == s]
    damage = group([r for r in rows if r["set"] == "stress"], lambda r: r["variant"])
    return {"sets": sets, "damage": {v: {s: summary(x) for s, x in group(rs, lambda r: r["system"]).items()} for v, rs in sorted(damage.items())},
            "same_share": {k: same_share(of(rs, "OURS"), of(rs, "B2")) for k, rs in [*([("both_tests", tests)] if tests else []), *((k, [r for r in rows if r["set"] == k]) for k in sets if k != "both_tests")]}}


def table_main(rows, set_):
    out, notes = [], []
    for s in SYSTEMS:
        mine = [r for r in rows if r["system"] == s and r["set"] == set_]
        if not mine:
            out.append([SYSTEM_NAMES[s]] + ["not run"] + [""] * 7)
            continue
        m = summary(mine)
        lo_hi = stats.wilson(m["docs_right"], m["docs"])
        out.append([f"**{SYSTEM_NAMES[s]}**" if s == "OURS" else SYSTEM_NAMES[s], f"{pct(m['coverage'])} ({m['accepted']}/{m['fields']})",
                    pct(m["accuracy"]), f"{span(m['accuracy_wilson'])}; {span(m['accuracy_pdf'])}" if m["accuracy"] is not None else "n/a",
                    f"**{m['per100']:.1f}** ({m['silent']})", span(m["per100_pdf"]) if m["silent"] else "none seen, see note",
                    m["critical"], pct((m["review"] + m["abstain"]) / m["fields"]) + f" ({m['review']} review, {m['abstain']} abstain)",
                    f"{m['docs_right']}/{m['docs']} ({span(lo_hi, 0)})"])
        if not m["silent"] and m["accepted"]:
            notes.append(f"{SYSTEM_NAMES[s]}: 0 wrong among {m['accepted']} accepted fields from {m['docs']} documents ({m['pdfs']} PDF files). "
                         f"That is consistent with up to {pct(m['docs_bound'])}% of such documents holding a silent error (exact, one-sided 95%), if documents were "
                         "independent." + (" Some come from the same PDF file, so read this limit as a minimum." if m["pdfs"] < m["docs"] else ""))
    text = table(["System", "Accepted %", "Accuracy among accepted %", "95% interval: Wilson on fields; resampled by PDF", "Silent errors per 100 fields",
                  "95% interval, resampled by PDF", "Critical silent errors", "To a person %", "Documents fully right (Wilson 95%)"], out)
    return text + "".join(f"\n\n{n}" for n in notes)


def table_abstention(rows, set_):
    out = []
    for s in SYSTEMS:
        mine = [r for r in rows if r["system"] == s and r["set"] == set_]
        if mine:
            m = summary(mine)
            of_unstated = lambda k: f"{m[k]} of {m['unstated']}" if m["unstated"] else "n/a"
            out.append([SYSTEM_NAMES[s], pct(m["needless"]), of_unstated("unstated_wrong"), of_unstated("unstated_to_person")])
    return table(["System", "Needless abstention % (of fields the page states)", "Page does not state it: wrong value accepted", "Page does not state it: sent to a person"], out)


def table_fields(rows, set_):
    out = []
    for f in FIELDS:
        raw = [r for r in rows if r["system"] == "B2" and r["set"] == set_ and r["field"] == f]
        own = [r for r in rows if r["system"] == "OURS" and r["set"] == set_ and r["field"] == f]
        if not raw or not own:
            continue
        strict, normal = sum(r["strict"] for r in raw), sum(r["right"] for r in raw)
        out.append([f + (" (critical)" if f in CRITICAL else ""), f"{strict}/{len(raw)}", f"{normal}/{len(raw)}", sum(r["right"] and not r["strict"] for r in raw),
                    f"{sum(r['status'] == 'accept' for r in own)}/{len(own)}", sum(map(is_silent, own)),
                    f"{sum(r['status'] == 'review' for r in own)} / {sum(r['status'] == 'abstain' for r in own)}"])
    if not out:
        return "Not run."
    lines = ["The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.",
             table(["Field", "First reading right, exact", "First reading right, normalised", "Rescued by normalisation", "Ours accepted", "Ours silent errors", "Ours review / abstain"], out)]
    for s in SYSTEMS:
        hit = gold = got = 0
        for r in rows:
            if r["system"] == s and r["set"] == set_ and r["field"] == "drugs" and r["status"] == "accept":
                a, b, c = ingredient_counts(r["gold"], r["value"])
                hit, gold, got = hit + a, gold + b, got + c
        if gold and got:
            lines.append(f"Ingredients, {SYSTEM_NAMES[s]}: {hit} of {gold} printed ingredients found, {hit} of {got} given ones right (accepted drug lists only).")
    return "\n\n".join(lines)


def table_stress(rows, set_="stress"):
    out = []
    ours = [r for r in rows if r["system"] == "OURS"]
    clean = {(r["doc_id"], r["field"]): r for r in ours if r["variant"] == "clean"}
    raw_clean = {(r["doc_id"], r["field"]): r for r in rows if r["system"] == "B2" and r["variant"] == "clean"}
    raw = {(r["doc_id"], r["variant"], r["field"]): r for r in rows if r["system"] == "B2" and r["set"] == set_}
    for v, mine in sorted(group([r for r in ours if r["set"] == set_], lambda r: r["variant"]).items()):
        keys = [(r["doc_id"], r["field"]) for r in mine if (r["doc_id"], r["field"]) in clean]
        gone = [r for r in mine if r["gone"]]
        share = lambda xs: f"{sum(xs)}/{len(xs)}" if xs else "n/a"
        out.append([v, len({r["doc_id"] for r in mine}), share([raw_clean[k]["right"] for k in keys if k in raw_clean]),
                    share([raw[(r["doc_id"], v, r["field"])]["right"] for r in mine if (r["doc_id"], v, r["field"]) in raw]),
                    share([clean[k]["status"] == "accept" for k in keys]), share([r["status"] == "accept" for r in mine]),
                    sum(is_silent(raw[(r["doc_id"], v, r["field"])]) for r in mine if (r["doc_id"], v, r["field"]) in raw),
                    sum(map(is_silent, mine)), share([r["status"] == "abstain" for r in gone])])
    if not out:
        return "Not run: the cache holds no reading of a damaged page."
    return table(["Damage", "Documents", "Patram A right, clean", "Patram A right, damaged", "Ours accepted, clean", "Ours accepted, damaged",
                  "Silent errors, accept all", "Silent errors, ours", "Abstained where the text is gone"], out)


ABLATIONS = (("second_reading", "without the second reading"), ("format", "without the format checks"), ("hand_off", "without the left-out-order check"),
             ("hindi", "without the Hindi number and date"), ("ocr", "without ordinary OCR as a third look at the page"),
             ("copied", "without holding answers against the copied words"), ("damage", "without the damage marks"),
             ("probability", "without token probability"), ("document", "without the rules for the whole document"))


def ablations(checks):
    """ABLATIONS as far as the gate knows them, "ocr" always, and any check of the gate that has no words here yet."""
    named = dict(ABLATIONS)
    return [(k, v) for k, v in ABLATIONS if k in checks or k == "ocr"] + [(k, f"without the check \"{k}\"") for k in checks if k not in named]


def table_ablation(full, variants, b2):
    """full and variants[name]: OURS rows of one set. b2: accept-all rows of the same set."""
    row = lambda name, k, bad, crit, n: [name, pct(k / n), f"{100 * bad / n:.1f}", crit, pct(1 - bad / k) if k else "n/a"]
    line = lambda name, rs: row(name, sum(r["status"] == "accept" for r in rs), sum(map(is_silent, rs)), sum(is_silent(r) and r["critical"] for r in rs), len(rs))
    out = [line("**Ours, all checks**", full)] + [line(label, variants[k]) for k, label in ablations(variants) if k in variants]
    size = sum(r["status"] == "accept" for r in full)
    n, wrong = len(b2), sum(is_silent(r) for r in b2)
    if n and size:
        if all(r["prob"] is not None for r in b2):
            pick = lambda bad: tidy(stats.surest([(r["prob"], bad(r)) for r in b2], size))
            out.append(row("token probability alone, same accepted share", size, pick(is_silent), pick(lambda r: is_silent(r) and r["critical"]), n))
        else:
            out.append(["token probability alone, same accepted share", "not run: no token probabilities", "", "", ""])
        share = size / n
        out.append(["random pick, same accepted share (expected value)", pct(share), f"{100 * share * wrong / n:.1f}",
                    f"{share * sum(is_silent(r) and r['critical'] for r in b2):.1f}", pct(1 - wrong / n)])
    return table(["System", "Accepted %", "Silent errors per 100 fields", "Critical silent errors", "Accuracy among accepted %"], out)


def table_public(rows):
    out = []
    for half in sorted({r["field"] for r in rows}) + [None]:
        for s in ("B2", "B3", "OURS"):
            mine = [r for r in rows if r["system"] == s and half in (None, r["field"])]
            m = summary(mine)
            right = m["accepted"] - m["silent"]
            out.append([half or "all", SYSTEM_NAMES[s], m["fields"], pct(m["coverage"]), f"{pct(m['accuracy'])} ({span(m['accuracy_wilson'])})" if m["accepted"] else "n/a",
                        f"{m['per100']:.1f} ({m['silent']})", pct((m["review"] + m["abstain"]) / m["fields"]), f"{right}/{m['fields']}"])
    return table(["Questions", "System", "Count", "Accepted %", "Accuracy among accepted % (Wilson 95%)", "Silent errors per 100 questions", "To a person %", "Accepted and right"], out)


def table_threshold(thresholds):
    """The table that --choose-threshold wrote into configs/thresholds.json."""
    wrong = lambda t: f"{t['silent_errors']} of {t['accepted']}"
    return table(["Threshold", "Wrong among accepted fields", "on clean pages", "on damaged copies", "Upper limit %", "Within the limit", "Documents with a wrong accepted field", "Upper limit by document %"],
                 [[f"**{t['threshold']:g}**" if t["threshold"] == thresholds["min_token_prob"] else f"{t['threshold']:g}", wrong(t), wrong(t["clean"]), wrong(t["damaged"]),
                   pct(t["upper_limit"]), "yes" if t["meets_target"] else "no", f"{t['documents_with_error']} of {t['documents']}", pct(t["documents_upper_limit"])] for t in thresholds["table"]])


def comparison(rows, set_):
    """The one comparison named in advance: ours against accepting everything, on silent errors."""
    ours = {(r["doc_id"], r["field"]): r for r in rows if r["system"] == "OURS" and r["set"] == set_}
    b2 = {(r["doc_id"], r["field"]): r for r in rows if r["system"] == "B2" and r["set"] == set_}
    if not ours or ours.keys() != b2.keys():
        return "Not run."
    pdfs = {}
    for k, r in ours.items():
        p = pdfs.setdefault(r["pdf"], [0, 0])
        p[0] += is_silent(b2[k]) - is_silent(r)
        p[1] += 1
    diff = 100 * sum(p[0] for p in pdfs.values()) / len(ours)
    ci = stats.bootstrap_ratio(list(pdfs.values())) if any(p[0] for p in pdfs.values()) else None
    docs = {d for d, _ in ours}
    bad = lambda rs, d: any(is_silent(rs[(d, f)]) for f in FIELDS)
    fewer, more = sum(bad(b2, d) and not bad(ours, d) for d in docs), sum(bad(ours, d) and not bad(b2, d) for d in docs)
    return (f"Ours has {diff:.1f} fewer silent errors per 100 fields than accepting everything (95% interval {span(ci)}, resampled by PDF). "
            f"Documents with a silent error only under accept-all: {fewer}; only under ours: {more}; exact McNemar p = {stats.mcnemar(fewer, more):.3f}. "
            "Accepting everything answers every field, so part of this gain is bought with fields sent to a person: see the same-share rows in table 4.")


def table_speed(runs):
    out = []
    for run, cases in sorted(runs.items()):
        lines = [ln for slot in cases.values() for k, ln in slot.items() if k in ("A", "B")]
        timed = [ln for ln in lines if ln.get("seconds")]
        if not lines:
            continue
        first = lines[0]
        secs, pages = sum(ln["seconds"] for ln in timed), sum(len(ln.get("images") or [1]) for ln in timed if ln["reading"] == "A")
        mem = [ln["peak_mem_gb"] for ln in lines if ln.get("peak_mem_gb")]
        out.append([run, first.get("source"), f"{first.get('model')} @ {str(first.get('revision') or 'unknown')[:8]}", first.get("precision") or "unknown",
                    first.get("device") or "unknown", len(lines), f"{secs / len(timed):.1f}" if timed else "n/a",
                    f"{secs / pages:.1f}" if pages else "n/a", f"{60 * pages / secs:.1f}" if pages else "n/a",
                    f"{1000 * secs / pages / 3600:.1f}" if pages else "n/a", f"{max(mem):.1f}" if mem else "n/a",
                    "yes" if any(ln.get("tokens") for ln in lines) else "no", sum(bool(ln.get("truncated")) for ln in lines)])
    return table(["Run", "Source", "Model", "Precision", "Device", "Calls", "Seconds a call", "Seconds a page, both readings", "Pages a minute",
                  "Device hours for 1,000 pages", "Peak memory GB", "Token probabilities", "Cut off"], out) if out else "Not run."


def table_runs(runs, main, gold):
    """What changes when the same pages are read in another run, for example with 4-bit weights."""
    out = []
    for run, cases in sorted(runs.items()):
        same = [k for k in cases if run != main and "A" in cases[k] and "A" in runs.get(main, {}).get(k, {})]
        if not same:
            continue
        changed = better = worse = 0
        for k in same:
            x, y = parsed({"A": runs[main][k]["A"]})[0], parsed({"A": cases[k]["A"]})[0]
            for f in FIELDS:
                if norm(f, x[f]) != norm(f, y[f]):
                    changed += 1
                    was, now = (equal(f, gold[k[0]]["fields"][f], v[f]) if k[0] in gold else False for v in (x, y))
                    better, worse = better + (now and not was), worse + (was and not now)
        out.append([run, len(same), f"{changed}/{len(same) * len(FIELDS)}", better, worse])
    return table([f"Run, against {main}", "Same documents", "Fields of reading A that changed", "Wrong became right", "Right became wrong"], out) if out else ""


def list_silent(rows, limit=40):
    bad = [r for r in rows if r["system"] == "OURS" and is_silent(r) and r["set"] not in ("dev", "stress_dev", "public")]
    show = lambda v: "not stated" if v in (None, []) else v if isinstance(v, str) else "; ".join(
        x.get("text") or x.get("notification_no") or "?" for x in v)
    if not any(r["system"] == "OURS" and r["set"] not in ("dev", "stress_dev") for r in rows):
        return "Not run."
    if not bad:
        return "None in this run. That is a count, not a promise: see the upper limits under table 1."
    text = table(["Set", "Damage", "Document", "Field", "Critical", "Printed", "We accepted"],
                 [[r["set"], r["variant"], r["doc_id"], r["field"], "yes" if r["critical"] else "no", show(r["gold"]), show(r["value"])] for r in bad[:limit]])
    return text + (f"\n\n{len(bad) - limit} more in errors.csv." if len(bad) > limit else "")


# ---------------------------------------------------------------- chart
def curve(rows, accepted_only):
    """[(accepted share, silent errors per 100)] while the token-probability threshold falls from 1 to 0, or [] without probabilities."""
    pool = [r for r in rows if r["status"] == "accept"] if accepted_only else rows
    if not pool or any(r["prob"] is None for r in pool):
        return []
    n, k, bad, out = len(rows), 0, 0, [(0.0, 0.0)]
    for _, tied in sorted(group(pool, lambda r: r["prob"]).items(), reverse=True):
        k, bad = k + len(tied), bad + sum(not r["right"] for r in tied)
        out.append((100 * k / n, 100 * bad / n))
    return out


def area_numbers(rows):
    """(AURC, AUGRC) of accept-all ordered by token probability."""
    return stats.aurc([(r["prob"], not r["right"]) for r in rows]) if rows and all(r["prob"] is not None for r in rows) else None


BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"            # ours, Patram alone, plain text reading
INK, SOFT, GRID = "#191919", "#666666", "#e4e4e4"
FAMILY = {"OURS": BLUE, "B2": ORANGE, "B3": ORANGE, "B0": AQUA, "B1": AQUA}
SHORT = {"OURS": "Ours", "B2": "B2 accept all", "B3": "B3 own abstention", "B0": "B0 text layer", "B1": "B1 Tesseract"}


def _panel(x0, y0, w, h, title, top, points, lines, empty):
    X, Y = lambda v: x0 + w * v / 100, lambda v: y0 + h - h * v / top
    out = [f'<text x="{x0}" y="{y0 - 14}" class="t">{html.escape(title)}</text>']
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50) if top / s <= 5)
    for i in range(int(top // step) + 1):
        v = i * step
        out.append(f'<line x1="{x0}" x2="{x0 + w}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID if v else SOFT}"/>'
                   f'<text x="{x0 - 8}" y="{Y(v) + 4:.1f}" class="a" text-anchor="end">{v}</text>')
    for v in (0, 25, 50, 75, 100):
        out.append(f'<text x="{X(v):.1f}" y="{y0 + h + 18}" class="a" text-anchor="middle">{v}</text>')
    if empty:
        out.append(f'<text x="{x0 + w / 2}" y="{y0 + h / 2}" class="a" text-anchor="middle">not run</text>')
    for name, colour, pts in lines:
        d = "".join(f"{'M' if i == 0 else 'L'}{X(a):.1f},{Y(b):.1f}" for i, (a, b) in enumerate(pts))
        out.append(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"><title>{html.escape(name)}</title></path>')
    # Names stand in the right margin, lowest first and at least 16 px apart; a thin leader ties each to its mark.
    labels, dots, last = [], [], y0 + h + 24
    for name, colour, (a, b), tip in sorted(points, key=lambda p: p[2][1]):
        near = a < 40                                        # a point far from the margin is named beside its mark
        lx, ly = (X(a) + 11, Y(b) - 9) if near else (x0 + w + 20, min(Y(b) + 4, last - 16))
        if not near:
            last = ly
            labels.append(f'<line x1="{X(a):.1f}" y1="{Y(b):.1f}" x2="{lx - 4:.1f}" y2="{ly - 4:.1f}" stroke="{SOFT}" stroke-width="0.8"/>')
        labels.append(f'<text x="{lx:.1f}" y="{ly:.1f}" class="l">{html.escape(name)}</text>')
        dots.append(f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="5.5" fill="{colour}" stroke="#fff" stroke-width="2"><title>{html.escape(tip)}</title></circle>')
    out += labels + dots
    return out


def chart(rows, sweep, threshold, fixture, partial=False):
    """Silent errors against accepted share. sweep: OURS rows with the probability check off, used to draw our line."""
    sets, w, h = ("test_scan", "test_digital"), 330, 300
    panels, top = [], 4.0
    for set_ in sets:
        points, lines = [], []
        for s in SYSTEMS:
            mine = [r for r in rows if r["system"] == s and r["set"] == set_]
            if mine:
                m = summary(mine)
                at = (100 * m["coverage"], m["per100"])
                name = SHORT[s] + (f" at {threshold:g}" if s == "OURS" and any(r["prob"] is not None for r in mine) else "")
                points.append((name, FAMILY[s], at, f"{SYSTEM_NAMES[s]}: {at[0]:.1f}% accepted, {at[1]:.1f} silent errors per 100 fields"))
        for name, colour, rs, only in (("Patram A alone, ordered by token probability", ORANGE, [r for r in rows if r["system"] == "B2" and r["set"] == set_], False),
                                       ("Ours, threshold from 1 down to 0", BLUE, [r for r in sweep if r["set"] == set_], True)):
            pts = curve(rs, only)
            if pts:
                lines.append((name, colour, pts))
        top = max([top] + [p[2][1] for p in points] + [b for ln in lines for _, b in ln[2]])
        panels.append((set_, points, lines))
    top = math.ceil(top * 1.15)
    W, H = 1050, 470
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="system-ui, Segoe UI, Arial, sans-serif" '
           'role="img" aria-label="Silent errors per 100 fields against the share of fields accepted. The same numbers are in table 1.">',
           f"<style>.t{{font-size:15px;font-weight:600;fill:{INK}}}.a{{font-size:12px;fill:{SOFT}}}.l{{font-size:12.5px;fill:{INK};paint-order:stroke;stroke:#fff;stroke-width:3px}}</style>",
           f'<rect width="{W}" height="{H}" fill="#fff"/>',
           f'<text x="60" y="28" font-size="17" font-weight="600" fill="{INK}">Silent errors per 100 fields, against the share of fields accepted</text>']
    legend = [("Ours", BLUE), ("Patram alone", ORANGE), ("Plain text reading", AQUA)]
    x = 60
    for name, colour in legend:
        out.append(f'<circle cx="{x + 5}" cy="48" r="5" fill="{colour}"/><text x="{x + 16}" y="52" class="a">{name}</text>')
        x += 40 + 7 * len(name)
    if any(p[2] for p in panels):
        out.append(f'<text x="{x + 6}" y="52" class="a">Lines: the token-probability threshold falls from left to right</text>')
    elif any(p[1] for p in panels):
        out.append(f'<text x="{x + 6}" y="52" class="a">No token probabilities in this run, so there are points and no lines</text>')
    for i, (set_, points, lines) in enumerate(panels):
        out += _panel(60 + i * (w + 180), 100, w, h, SET_NAMES[set_], top, points, lines, not points)
        out.append(f'<text x="{60 + i * (w + 180) + w / 2}" y="{100 + h + 40}" class="a" text-anchor="middle">Fields accepted without a person, %</text>')
    if partial:
        out.append(f'<text x="{W - 20}" y="28" class="t" text-anchor="end">PARTIAL RUN, readings are missing</text>')
    if fixture:
        out.append(f'<text x="{W / 2}" y="{H / 2 + 30}" text-anchor="middle" font-size="64" font-weight="700" fill="#c00" opacity="0.28" '
                   f'transform="rotate(-18 {W / 2} {H / 2})">FIXTURE, NOT A RESULT</text>')
    return "\n".join(out + ["</svg>\n"])
