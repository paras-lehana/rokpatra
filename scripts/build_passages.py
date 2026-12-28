"""Cut the English text of the gazette orders into short passages for the Ask room: work/ask/passages.json.

    python scripts/build_passages.py            build and print what went in and what was left out

Only text a person can see on the page counts. Old scans carry hidden machine text behind the picture; it is full of misreadings, so a
page is used only when its text is drawn visibly (PDF text render mode 3 means hidden) and the page is not one big picture. The Hindi half is set in old fonts that do not
come out as Hindi, and is dropped.

passages.json
  orders    [[number, date, file index, 1 when it is only a draft], ...], newest first
  files     [{title, url, sha256}, ...]
  passages  [{t: text, k: "why" | "order" | "more", at: [[order index, page, "words that differ"...], ...]}, ...]
  left_out  [[number, year or null, "scan" | "hidden"], ...]: orders we hold only as a picture, or as a picture with hidden machine text
Text that is the same in many orders is kept once. Where only numbers and dates differ, `t` has "{}" in their place and each order in `at`
brings its own, so `passage_text` in rokpatra/search.py gives back the exact words of that order.
"""
import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.rules import split_orders  # noqa: E402

FOLDERS = (("manifest.csv", "gazettes"), ("manifest_new.csv", "gazettes/new"), ("manifest_scans.csv", "gazettes_scans"), ("manifest_text_copies.csv", "gazettes_text_copies"))
OUT = ROOT / "work/ask/passages.json"
HIDDEN = 3
LONG = 750                                  # a passage stops growing here; a single longer sentence is kept whole

RUNNING_HEAD = re.compile(r"THE GAZETTE OF INDIA|jkti=k|असाधारण|राजपत्र|रािपत्र|राजपर")
CLOSING = re.compile(r"^\s*(?:\[\s*F\s*\.?\s*N|(?:Foot\s*-?\s*)?Note\s*[:.]|Uploaded by|Printed by|Published by)", re.I)
OPENS = re.compile(r"^\s*(?:(?:And|AND)\s*,?\s*(?:w|W)(?:hereas|HEREAS)|(?:Now|NOW)\s*,?\s*(?:t|T)herefore)\b")      # starts a sentence wherever it stands
MAY_OPEN = re.compile(r"^\s*(?:(?:and\s*,?\s*)?whereas|now\s*,?\s*therefore|provided|objections and suggestions|following anti|in the said|\d+\.\s+\S)", re.I)
LIST_ITEM = re.compile(r"^\s*(?:\(?[ivx]{1,5}[.)]|\(?[a-h]\)|\(\d+\)|\d+\.\s|[“\"])\s*\S", re.I)
OWN_NUMBER = re.compile(r"^(?:\W*(?:G\.?\s?S\.?\s?R|S\.?\s?O)\.?\s*\d+\s*(?:\(\s*E\s*\))?)+[\s.—–―-]*", re.I)
ISSUED = re.compile(r"^\W*New\s+Delhi\b.{0,40}\d{4}\W*$", re.I)
DRAFT = re.compile(r"\bdraft\b[^.;]{0,90}\bhereby\s+published|\bfollowing\s+draft\b", re.I)
NUMBER = re.compile(r"(?<![A-Za-z])(G\W?S\W?R|S\W?O)\W{0,3}(\d{1,4})(?!\d)E?(?:-(\d+)E)?")
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DIFFERS = re.compile(rf"\d+(?:\s?(?:st|nd|rd|th)\b)?(?:\s+{MONTH}\s*,?\s*\d{{4}})?")


# ---- reading ---------------------------------------------------------------------------------------------------------------
def is_scan(page):
    """One picture covers the page, so any text in it was read by a machine, even when it is drawn (the gazette of 7 June 2012)."""
    width, height = page.get_size()
    boxes = (o.get_bounds() for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]))
    return any((right - left) * (top - bottom) > .95 * width * height for left, bottom, right, top in boxes)


def visible_pages(path):
    """(text of every page, or "" when its text is hidden or absent; is there hidden text?)"""
    texts, hidden = [], False
    for page in pdfium.PdfDocument(path):
        scan = is_scan(page)
        modes = Counter(scan or raw.FPDFTextObj_GetTextRenderMode(o.raw) == HIDDEN for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT]))
        text = page.get_textpage().get_text_range() if modes[False] > modes[True] else ""
        hidden |= modes[True] > modes[False]
        texts.append(text.replace("\r", ""))
    return texts, hidden


def lines_of(order, texts, start):
    """The printed lines of one order with their page numbers, without running heads and without what follows the file number."""
    whole = "".join(t + "\n" for t in texts)
    at = whole.index(order["text"], start)
    ends, total = [], 0
    for t in texts:
        total += len(t) + 1
        ends.append(total)
    out, pos = [], at
    for line in order["text"].split("\n"):
        page = next(i for i, e in enumerate(ends, 1) if pos < e)
        pos += len(line) + 1
        if CLOSING.match(line):
            break
        if re.search(r"\w", line) and not RUNNING_HEAD.search(line) and not ISSUED.match(line):
            out.append((line, page))
    return out, at


def passages_of(lines):
    """[(text, page)]: one sentence of the order each; the items of a list stay with the sentence they belong to while there is room."""
    parts = []                                          # [text, page, is a list item]
    for text, page in lines:
        text = re.sub(r"[ \t\u00a0]+", " ", text).strip()
        ended = not parts or re.search(r"(?:[;:—–]\s*-?|\.”?)$", parts[-1][0])
        item = bool(LIST_ITEM.match(text))
        if not parts or OPENS.match(text) or (item and parts[-1][2]) or (ended and (item or MAY_OPEN.match(text))):
            parts.append([text, page, item])
        else:
            glue = "" if parts[-1][0].endswith(("\ufffe", "-")) and not parts[-1][0].endswith(" -") else " "
            parts[-1][0] += glue + text
    if parts:
        parts[0][0] = OWN_NUMBER.sub("", parts[0][0])
    out = []
    for text, page, item in parts:
        text = re.sub(r"\s*[\ue000-\uf8ff]\s*", " ", text.replace("\ufffe", "-"))          # signs that exist only in the font of the PDF
        if item and out and out[-1][1] == page and len(out[-1][0]) + len(text) < LONG:
            out[-1][0] += " " + text
        else:
            out.append([text, page])
    return [(t, p) for t, p in out if len(re.findall(r"[A-Za-z]{3,}", t)) >= 3]


def kind(text):
    if re.search(r"\bhereby\b", text, re.I) and not re.match(r"\W*(?:and\W+)?whereas", text, re.I):
        return "order"
    return "why" if re.match(r"\W*(?:and\W+)?whereas", text, re.I) else "more"


def listed_as(row):
    """{(number, year)} of the orders a file is listed under. A file of a list or without a number gives nothing."""
    title = row.get("title") or row["id"]
    m, year = NUMBER.search(title), re.search(r"\d\d[.]\d\d[.]((?:19|20)\d\d)|-((?:19|20)\d\d)$", title)
    if not m or title.startswith("List"):
        return set()
    series = "G.S.R." if m[1][0] == "G" else "S.O."
    return {(f"{series} {n}(E)", (year[1] or year[2]) if year else None) for n in (m[2], m[3]) if n}


# ---- putting the same words together ------------------------------------------------------------------------------------------
def fold(rows):
    """rows: [(order index, page, text)] -> passages. Texts that differ only by numbers and dates share one entry."""
    groups = defaultdict(list)
    for order, page, text in rows:
        groups[DIFFERS.sub("{}", text)].append((order, page, DIFFERS.findall(text)))
    out = []
    for shape, found in groups.items():
        same = [len(set(column)) == 1 for column in zip(*(f[2] for f in found))]
        fixed = iter(zip(same, found[0][2]))
        text = re.sub(r"\{\}", lambda _: (lambda s, v: v if s else "{}")(*next(fixed)), shape)
        out.append({"t": text, "k": kind(text), "at": [[o, p, *(v for v, s in zip(values, same) if not s)] for o, p, values in found]})
    return sorted(out, key=lambda x: (x["at"][0][0], x["at"][0][1]))


def build():
    best, unread = {}, {}
    for manifest, folder in FOLDERS:
        for row in csv.DictReader((ROOT / "data" / manifest).open(encoding="utf-8")):
            path = ROOT / "data" / folder / (row.get("file") or "-")
            if not path.is_file():
                continue
            texts, hidden = visible_pages(path)
            found, start = split_orders(texts), 0
            for o in found:
                lines, start = lines_of(o, texts, start)
                key, size = (o["no"], o["date"]), sum(len(t) for t, _ in lines)
                if key not in best or size > best[key][0]:              # one PDF of an order can be cut off at the margin, another is whole
                    best[key] = (size, lines, row, bool(DRAFT.search(o["text"])))
            if not found:
                for key in listed_as(row):
                    unread[key] = "hidden" if hidden or unread.get(key) == "hidden" else "scan"
    orders, files, rows = [], {}, []
    for (no, day), (_, lines, row, draft) in sorted(best.items(), key=lambda b: (b[0][1], int(re.search(r"\d+", b[0][0])[0])), reverse=True):
        title = re.sub(r"^[\d.]+[\s_]+|^DR[\s_]+", "", (row.get("title") or row["id"]).replace("_", " ")).strip()
        file = files.setdefault(row["sha256"], (len(files), {"title": title, "url": row["url"], "sha256": row["sha256"]}))
        rows += [(len(orders), page, text) for text, page in passages_of(lines)]
        orders.append([no, day, file[0], int(draft)])
    read = {(no, day[:4]) for no, day, *_ in orders}
    numbers = {no for no, _ in read}
    dated = {no for no, year in unread if year}
    left = sorted([no, year, why] for (no, year), why in unread.items() if ((no, year) not in read if year else no not in numbers | dated))
    return {"orders": orders, "files": [f for _, f in files.values()], "passages": fold(rows), "left_out": left}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    data = build()
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(body)
    placed = sum(len(p["at"]) for p in data["passages"])
    print(f"{len(data['orders'])} orders, {placed} passages kept as {len(data['passages'])}, {len(body) / 1024:.0f} KB, {len(gzip.compress(body, 9)) / 1024:.0f} KB compressed")
    print(f"left out: {len(data['left_out'])} orders held only as scans,", dict(Counter(why for *_, why in data["left_out"])))


if __name__ == "__main__":
    main()
