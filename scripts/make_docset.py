"""Fix the dev and test documents and render their pages. Run once, before any model output is scored.

The two pages used for a first look at the model (G.S.R. 82(E) and 885(E)) are in dev for that reason.
Batch gazettes print hundreds of near-identical orders, so only a few are drawn from each, with a fixed seed.
"""
import glob, json, random, re, sys
from pathlib import Path
import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[1]
G, S, OUT = ROOT / "data/gazettes", ROOT / "data/gazettes_scans", ROOT / "data/pages"
START = re.compile(r"New Delhi, the .{5,30}?20\d\d\s*S\.?\s?O\.?\s?(\d{3,4})\s?\(E\)")

def one(folder, pattern):
    hits = sorted(glob.glob(str(folder / pattern)))
    if not hits:
        raise SystemExit(f"missing {pattern}")
    return Path(hits[0])

def text(pdf, i):
    return re.sub(r"\s+", " ", pdf[i].get_textpage().get_text_range())

docs = []
def add(doc_id, set_, path, pages=None, note=""):
    pdf = pdfium.PdfDocument(str(path))
    pages = pages or list(range(1, len(pdf) + 1))
    has_text = sum(len(text(pdf, p - 1)) for p in pages) > 100
    images = []
    for n, p in enumerate(pages, 1):
        f = OUT / f"{doc_id}_p{n}.png"
        pdf[p - 1].render(scale=150 / 72, grayscale=True).to_pil().save(f, optimize=True)
        images.append(f.relative_to(ROOT).as_posix())
    docs.append(dict(doc_id=doc_id, set=set_, src=path.relative_to(ROOT).as_posix(), pages=pages,
                     text_layer=has_text, images=images, note=note))

def batch(prefix, pattern, set_, n, rng, avoid=()):
    path = one(G, pattern)
    pdf = pdfium.PdfDocument(str(path))
    starts = {}
    for i in range(len(pdf)):
        for m in START.finditer(text(pdf, i)):
            starts.setdefault(int(m.group(1)), i + 1)
    pool = [k for k in sorted(starts) if k not in avoid]
    for k in sorted(rng.sample(pool, n)):
        p = starts[k]
        pages = [p] if p == len(pdf) else [p, p + 1]
        add(f"{prefix}-{k}", set_, path, pages, "drawn from a batch gazette; masthead page not included")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261228)
    for i in ["GSR-82E-2011", "GSR-885E-2009", "SO-722E"]:
        add(i, "dev", S / f"{i}.pdf", note="seen during the first look" if i != "SO-722E" else "")
    add("GSR-411E-2018", "dev", one(G, "2018-Apr-27_GSR_411*"))
    add("GSR-745E-2026-draft", "dev", one(G, "2026-Aug-19*"))
    add("GSR-258E-2021", "dev", one(G, "*GSR_258_E*"))
    batch("SO-2018", "2018-Sep-07*", "dev", 6, rng, avoid={4616, 4471, 4472, 4595, 4706})
    batch("SO-2019", "2019-Jan-11*", "dev", 6, rng)
    for i in ["GSR-218E-2011", "GSR-377E-2013", "GSR-378E-2013", "GSR-379E-2013", "GSR-418E-2011", "GSR-499E-2008",
              "GSR-520E-2013", "GSR-752E-2011", "GSR-910E-2010", "GSR-733E", "GSR-45E-2011", "GSR-425E",
              "GSR-423E-2009", "GSR-600E-601E-2002"]:
        add(i, "test_scan", S / f"{i}.pdf")
    add("GSR-498E-2014", "test_digital", S / "GSR-498E-2014.pdf")
    for i, pat in [("SO-4595E-2026", "2026-Aug-18*"), ("SO-1717E-2025", "2025-Apr-15*"), ("SO-3266E-2024", "2024-Aug-12*3266*"),
                   ("SO-3284E-2024", "2024-Aug-12*3284*"), ("SO-697E-2019", "2019-Feb-05*"), ("SO-476E-2024", "2024-Feb-05*S_O_476*"),
                   ("SO-2298E-2025", "2025-May-22*"), ("SO-4338E-2025", "2025-Sep-23*"), ("SO-5633E-2024", "2024-Dec-30*"),
                   ("SO-3448E-2023", "2023-Jul-31*"), ("GSR-180E-2020", "2020-Mar-16*"), ("SO-6091E-2025", "2025-Dec-30*"),
                   ("SO-6161E-2018", "2018-Dec-13*"), ("SO-2607E-2019", "2019-Jul-19*"), ("GSR-255E-2021", "2021-Apr-07*255*"),
                   ("GSR-390E-2018", "2018-Apr-24*"), ("SO-4996E-2026-draft", "2026-Sep-03*"), ("GSR-95E-2024", "2024-Feb-05*G_S_R_95*"),
                   ("GSR-607E-2026", "2026-Jul-08*")]:
        add(i, "test_digital", one(G, pat))
    batch("SO-2024", "2024-Aug-12*3285*", "test_digital", 3, rng)
    batch("SO-2026", "2026-Jul-21_2026*", "test_digital", 3, rng)
    copies = ROOT / "data" / "gazettes_text_copies"  # from scripts/fetch_text_copies.py; read by the plain-text baseline only
    for i, pat in [("GSR-377E-2013", "2013-Jun-18_DR_G_S_R_377*"), ("GSR-379E-2013", "2013-Jun-18_DR_G_S_R_379*")]:
        next(d for d in docs if d["doc_id"] == i)["text_copy"] = one(copies, pat).relative_to(ROOT).as_posix()
    (ROOT / "data/docset.json").write_text(json.dumps(docs, indent=1), encoding="utf-8")
    from collections import Counter
    print(Counter(d["set"] for d in docs), "pages", sum(len(d["pages"]) for d in docs), "max", max(len(d["pages"]) for d in docs))
    for d in docs:
        print(d["set"], d["doc_id"], len(d["pages"]), "text" if d["text_layer"] else "SCAN")
