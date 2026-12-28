"""CDSCO publishes some old orders twice: a scan on the gazette page and a readable copy on the Drugs Rules page.
This fetches the ban orders listed there. Two uses: the plain-text baseline gets the readable copy of an order when one exists,
and the registry gets older orders that the gazette page does not list.

Usage: python scripts/fetch_text_copies.py [--list]
"""
import concurrent.futures as cf
import csv, re, sys

import pypdfium2 as pdfium

import fetch_gazettes as cdsco

PAGE = "/opencms/opencms/en/Acts-and-rules/Drugs-Rules/"
OUT = cdsco.ROOT / "data" / "gazettes_text_copies"
WANT = re.compile(r"26 ?A|10 ?A|578 ?\(E\)|suspen|revoke|prohibit|\bban(?:ned|ning)?\b", re.I)
SKIP = re.compile(r"cosmetic|ayur|bank|294 FDCs|S\.O\.4712|14 FDCs", re.I)  # other subjects, and large files already fetched


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    items = list(cdsco.rows("drugs_rules", PAGE))
    if "--list" in sys.argv:
        for i, it in enumerate(items, 1):
            print(i, it["listed_on"], it["title"][:170])
        return
    OUT.mkdir(parents=True, exist_ok=True)
    cdsco.OUT = OUT
    found = []
    picked = [x for x in items if WANT.search(x["title"]) and not SKIP.search(x["title"])]
    with cf.ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(cdsco.fetch, picked))
    for row in rows:
        if row["file"]:
            pdf = pdfium.PdfDocument(str(OUT / row["file"]))
            text = "".join(p.get_textpage().get_text_range() for p in pdf)
            row.update(pages=len(pdf), english_words=len(re.findall(r"\b[A-Za-z]{4,}\b", text)))
        found.append(row)
        print(row.get("english_words", "-"), row["listed_on"], row["title"][:110], row["error"])
    keys = ["source", "title", "listed_on", "url", "file", "bytes", "sha256", "pages", "english_words", "error"]
    with open(cdsco.ROOT / "data" / "manifest_text_copies.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, restval="")
        w.writeheader()
        w.writerows(found)


if __name__ == "__main__":
    main()
