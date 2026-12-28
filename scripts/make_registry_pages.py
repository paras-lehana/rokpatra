"""Render the old ban orders that exist only as page pictures, so Patram can read them into the registry.

These are not test documents: nobody has labelled them and they are never scored. `listed_as` is the number and date in CDSCO's
own title. A reading whose number or date differs from it goes to a person.
Usage: python scripts/make_registry_pages.py     (after scripts/fetch_text_copies.py)
"""
import csv, json, re, sys
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "data" / "gazettes_text_copies", ROOT / "data" / "pages_registry"
LISTED = re.compile(r"(G\.S\.R|S\.O)\.?\s*(\d+)\s*\(E\).*?dt[_ ](\d\d)\.(\d\d)\.(\d{4})")


def is_picture(page):
    """True when one image fills most of the page; any text on it is then a machine's guess, not the printed text."""
    w, h = page.get_size()
    for o in page.get_objects(max_depth=3):
        if o.type == raw.FPDF_PAGEOBJ_IMAGE:
            left, bottom, right, top = o.get_bounds()
            if (right - left) * (top - bottom) > 0.6 * w * h:
                return True
    return False


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    known = {d["doc_id"] for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8"))}
    docs = []
    for r in csv.DictReader((ROOT / "data/manifest_text_copies.csv").open(encoding="utf-8")):
        m = LISTED.search(r["title"])
        if not r["file"] or not m:
            continue
        doc_id = f"{m[1].replace('.', '')}-{m[2]}E-{m[5]}"
        pdf = pdfium.PdfDocument(str(SRC / r["file"]))
        if doc_id in known or not is_picture(pdf[0]):
            continue
        hidden = [p.get_textpage().get_text_range() for p in pdf]
        images = []
        for n, page in enumerate(pdf, 1):
            f = OUT / f"{doc_id}_p{n}.png"
            page.render(scale=150 / 72, grayscale=True).to_pil().save(f, optimize=True)
            images.append(f.relative_to(ROOT).as_posix())
        docs.append(dict(doc_id=doc_id, set="registry", src=f"data/gazettes_text_copies/{r['file']}", pages=list(range(1, len(pdf) + 1)),
                         text_layer=len("".join(hidden)) > 100, images=images, note="picture page" + (" with hidden machine text" if len("".join(hidden)) > 100 else ""),
                         listed_as={"notification_no": f"{m[1]}. {m[2]}(E)", "date": f"{m[5]}-{m[4]}-{m[3]}"}, url=r["url"]))
    (ROOT / "data/registry_docs.json").write_text(json.dumps(docs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for d in docs:
        print(d["doc_id"], len(d["pages"]), d["note"])
    print(len(docs), "orders,", sum(len(d["pages"]) for d in docs), "pages,", round(sum((ROOT / i).stat().st_size for d in docs for i in d["images"]) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
