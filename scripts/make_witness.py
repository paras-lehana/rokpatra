"""List every order that plain code read from the text inside a PDF, so that Patram can read the PICTURE of the same pages.

Patram is then a second witness of another kind: it never sees the PDF's text. The pictures are drawn on Kaggle from the PDFs
(kaggle/run_patram.py, job "witness"), because the PDFs are far smaller than the pictures. These are not test documents: nothing
here is scored. Orders of data/docset.json stay out, they are read as development or test pages.
own_hindi_number says whether the order's own Hindi number is on its pages. The Hindi half comes first, so it often stands one page
earlier, and the only Hindi number to be seen is then the next order's. scripts/compare_witness.py needs to know.
A run may end early, so the order of the list matters: single files first, then one order from every batch gazette in turn.
Usage: python scripts/make_witness.py            writes data/witness_docs.json from registry/events.jsonl
"""
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.drugs import clean  # noqa: E402
from rokpatra.rules import HINDI_NO, split_orders, strip_running_heads  # noqa: E402

OUT = ROOT / "data/witness_docs.json"
SEED, BATCH, MOST_PAGES = 20261228, 10, 3          # a PDF with ten orders or more is a batch gazette
START = r"New Delhi\W{0,3}the .{5,30}?\d{4}\W{0,3}(?:S\.O\. \d+ )?"
END = re.compile(r"\[\s*F\s*\.?\s*N")               # "[F. No. ...]", the line after the operative part
OTHER_TAIL = "the first page begins with the end of another order"


@lru_cache(None)
def gazette(rel):
    """(sha256, page texts, orders) of one PDF."""
    texts = [p.get_textpage().get_text_range() for p in pdfium.PdfDocument(str(ROOT / rel))]
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), texts, split_orders(texts)


def number_pattern(no):
    """'S.O. 4379(E)' as a pattern that does not mind spaces."""
    series, n = re.match(r"([A-Z.]+)\s*(\d+)", no).groups()
    return r"\W{0,3}".join(re.sub(r"\W", "", series)) + rf"\W{{0,3}}{n}\s*\(\s*E\s*\)"


def page_range(texts, first, printed_no):
    """([pages], faults): from the page with date line and number to the page on which the operative part ends. split_orders is not asked."""
    start, body = re.compile(START + number_pattern(printed_no), re.I), ""
    for p in range(first, min(first + MOST_PAGES, len(texts) + 1)):
        page = clean(strip_running_heads(texts[p - 1]))
        if p == first:
            hit = start.search(page)
            if not hit:
                return [first], ["date line and number are not on the first page"]
            page = page[hit.end():]
        end = END.search(page)
        body += " " + (page[:end.start()] if end else page)
        if end:
            break
    out = [] if end else ["the operative part does not end within three pages"]
    out += [] if re.search(r"\bhereby\b", body, re.I) else ["nothing is 'hereby' ordered on these pages"]
    out += ["another order starts before this one ends"] if re.search(START + r"[GS]\W{0,3}[SO]\W", body, re.I) else []
    return list(range(first, p + 1)), out


def docset_orders():
    """{(number, date): doc_id} of the test and development documents that have a text layer. No label is opened for this."""
    out = {}
    for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8")):
        texts = gazette(d["src"])[1]
        found = split_orders([texts[p - 1] for p in d["pages"]])
        if found:                                   # the document is the order whose English text starts first
            out[found[0]["no"], found[0]["date"]] = d["doc_id"]
    return out


def find_order(orders, no, day, page):
    """The order on the registry's page: by its English number, else by its Hindi number (one order misprints the English one)."""
    here = [o for o in orders if page in o["pages"]]
    return next((o for o in here if (o["no"], o["date"]) == (no, day)), None) \
        or next((o for o in here if o["date"] == day and f"S.O. {o['hindi_no']}(E)" == no), None)


def reading_order(docs, seed=SEED):
    """Single files first, then the batch gazettes in turn. Each turn is shuffled, so that two cards both get orders of every PDF."""
    rng, by = random.Random(seed), defaultdict(list)
    for d in docs:
        by[d["src"]].append(d)
    out = [d for ds in by.values() if len(ds) < BATCH for d in ds]
    batches = [rng.sample(ds, len(ds)) for ds in by.values() if len(ds) >= BATCH]
    for n in range(max(map(len, batches), default=0)):
        turn = [ds[n] for ds in batches if n < len(ds)]
        out += rng.sample(turn, len(turn))
    return out


def collect(events):
    """(documents, orders left out with the reason, faults) for the registry lines that code read from a text layer."""
    known, docs, left, wrong = docset_orders(), [], {"in_docset": [], "correction_without_an_order": [], "own_page_not_in_our_files": []}, []
    lines = {(e["notification_no"], e["date"]): e["source"] for e in events if e["read_by"] == "text-layer"}
    corrects = {(e["notification_no"], e["date"]) for e in events if e["action"] == "correct"}       # "read X for Y": it orders nothing by itself
    for (no, day), src in sorted(lines.items(), key=lambda x: (x[0][1], int(re.search(r"\d+", x[0][0])[0]))):
        doc_id = f"{no.split(' ')[0].replace('.', '')}-{re.search(r'[0-9]+', no)[0]}E-{day[:4]}"
        if (no, day) in known:
            left["in_docset"].append(known[no, day])
            continue
        if (no, day) in corrects:
            left["correction_without_an_order"].append(doc_id)
            continue
        sha, texts, orders = gazette(src["file"]) if src["file"] else ("", [], [])
        o = find_order(orders, no, day, src["page"])
        if not o:
            left["own_page_not_in_our_files"].append(doc_id)
            continue
        if sha != src["sha256"]:
            wrong.append(f"{doc_id}: {src['file']} is not the file the registry was read from")
        pages, found = page_range(texts, o["pages"][0], o["no"])
        if pages != o["pages"][:len(pages)]:                    # split_orders may go one page further, for a footnote
            found.append(f"pages {pages} here, {o['pages']} by split_orders")
        if src["page"] not in pages:
            found.append(f"the registry shows page {src['page']}, not one of {pages}")
        wrong += [f"{doc_id}: {w}" for w in found]
        top = clean(strip_running_heads(texts[o["pages"][0] - 1].replace("\r", "").split(o["text"][:30])[0]))
        notes = [f"the English half prints {o['no']}, the Hindi half {no}"] if o["no"] != no else []
        notes += [OTHER_TAIL] if re.search(r"\b(?:hereby|therefore|whereas)\b", top, re.I) else []
        hindi = {int(n) for p in pages for n in HINDI_NO.findall(texts[p - 1])}
        docs.append(dict(doc_id=doc_id, set="witness", src=src["file"], pages=pages, text_layer=True,
                         listed_as={"notification_no": no, "date": day}, own_hindi_number=int(re.search(r"\d+", no)[0]) in hindi, note="; ".join(notes)))
    if len({d["doc_id"] for d in docs}) != len(docs):
        wrong.append("two orders have the same doc_id")
    return reading_order(docs), left, wrong


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    lines = (ROOT / "registry/events.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(ln) for ln in lines]
    docs, left, wrong = collect(events)
    if wrong:
        raise SystemExit("Nothing was written:\n  " + "\n  ".join(wrong))
    n_lines = sum(e["read_by"] == "text-layer" for e in events)
    n_orders = len(docs) + sum(map(len, left.values()))
    head = {"made_by": "scripts/make_witness.py", "seed": SEED, "registry_lines": n_lines, "orders": n_orders, "to_read": len(docs), "left_out": left}
    body = ",\n".join("  " + json.dumps(d, ensure_ascii=False) for d in docs)
    OUT.write_text(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "docs": [\n' + body + "\n ]\n}\n", encoding="utf-8", newline="\n")
    print(f"{n_lines} registry lines from text layers = {n_orders} orders; left out: "
          + ", ".join(f"{len(v)} {k}" for k, v in left.items()) + f"; to read: {len(docs)}")
    for src, n in Counter(d["src"] for d in docs).most_common():
        print(f"{n:5}  {Path(src).name[:90]}")
    print("pages in one order:", dict(sorted(Counter(len(d["pages"]) for d in docs).items())), "pages in all:", sum(len(d["pages"]) for d in docs),
          "| first page begins with the end of another order:", sum(OTHER_TAIL in d["note"] for d in docs),
          "| own Hindi number on the pages:", sum(d["own_hindi_number"] for d in docs))


if __name__ == "__main__":
    main()
