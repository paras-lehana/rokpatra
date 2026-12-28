"""Writes work/orders/sources.json: the fingerprint of each source file, and the section of the Act each order names.

  python work/orders/make_sources.py        (run again after the registry is rebuilt)

The section comes from the order's own sentence ("powers conferred by section 26A"), from the heading of CDSCO's list for orders
known only from that list, and from data/gold.jsonl for orders that are pictures. An order whose section we have not read is left out.
"""
import csv
import json
import re
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = (("manifest.csv", "gazettes"), ("manifest_new.csv", "gazettes/new"), ("manifest_scans.csv", "gazettes_scans"), ("manifest_text_copies.csv", "gazettes_text_copies"))
HEADING = re.compile(r"(S\.\s?O\.?|G\.\s?S\.\s?R\.?)\s*(\d{1,5})\s*\(\s*E\s*\)\s*\.?\s*[—–\u2015-]")
POWERS = re.compile(r"powers?\s+conferred\s+(?:by|under)(.{0,120}?)\bAct\b", re.S | re.I)
SECTION = re.compile(r"\b(\d{1,2})\s?([A-Z]?)\b")
KNOWN = {"10A", "26A", "26B"}
SEEN = {"G.S.R. 884(E)|2009-12-11": "10A", "G.S.R. 432(E)|2012-06-07": "26A", "G.S.R. 433(E)|2012-06-07": "10A",      # pictures, read by eye on the page
        "G.S.R. 303(E)|1991-06-07": "10A",         # page 2; the text under that picture garbles the number of the order
        "S.O. 4707(E)|2018-09-07": "26A"}      # page 529; the text of that gazette heads the order S.O. 4607(E), a misprint that S.O. 4972(E) corrects
SEEN |= {o: "26A" for o in (                # old scans: the clause was read by an AI reader on the page picture, the text under it is missing or garbled
    "G.S.R. 578(E)|1983-07-23", "G.S.R. 1057(E)|1988-11-03", "G.S.R. 743(E)|1989-08-10", "G.S.R. 999(E)|1990-12-26", "G.S.R. 69(E)|1991-02-11",
    "G.S.R. 304(E)|1991-06-07", "G.S.R. 57(E)|1995-02-07", "G.S.R. 633(E)|1995-09-13", "G.S.R. 793(E)|1995-12-13", "G.S.R. 814(E)|1999-12-16",
    "G.S.R. 170(E)|2001-03-12", "G.S.R. 100(E)|2003-02-11", "G.S.R. 191(E)|2003-03-05", "G.S.R. 780(E)|2003-10-01", "G.S.R. 810(E)|2004-12-13",
    "G.S.R. 510(E)|2005-07-25", "G.S.R. 290(E)|2008-04-16")}


def files():
    out = {}
    for name, folder in MANIFESTS:
        for r in csv.DictReader((ROOT / "data" / name).open(encoding="utf-8")):
            if r.get("file"):
                out.setdefault(r["url"], {"path": ROOT / "data" / folder / r["file"], "sha256": r["sha256"]})
    return out


def text_of(path):
    pdf = pdfium.PdfDocument(path)
    return "\n".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf)))


def sections_in(text):
    """{"S.O. 4471(E)": "26A"} for every order whose own text names its power. The last clause of an order is the operative one."""
    heads, out = list(HEADING.finditer(text)), {}
    for h, after in zip(heads, [*heads[1:], None]):
        clauses = POWERS.findall(text[h.end():after.start() if after else len(text)])
        found = sorted({n + s for n, s in SECTION.findall(clauses[-1])} & KNOWN) if clauses else []
        if found:
            out[f"{'G.S.R.' if 'G' in h[1] else 'S.O.'} {h[2]}(E)"] = "+".join(found)
    return out


def main():
    registry = json.loads((ROOT / "app" / "registry.json").read_text(encoding="utf-8"))
    pictures = {}
    for line in (ROOT / "data" / "gold.jsonl").read_text(encoding="utf-8").splitlines():
        f = json.loads(line)["fields"]
        pictures[(re.sub(r"\s", "", f["notification_no"] or ""), f["order_date"])] = f["legal_section"]
    held, texts, fingerprints, sections = files(), {}, {}, {}
    for e in registry["entries"]:
        for step in e["chain"]:
            if step["source_url"] in held:
                fingerprints[step["source_url"]] = held[step["source_url"]]["sha256"]
        own = next((s for s in e["chain"] if e["no"] in s["what"]), None)
        f = own and held.get(own["source_url"])
        if not f:
            continue
        url = own["source_url"]
        if url not in texts:
            text = text_of(f["path"])
            texts[url] = "26A" if own["read_by"] == "cdsco-list" and re.search(r"NOTIFICATIONS\s+UNDER\s+SECTION\s+26A", text[:400]) else sections_in(text)
        found = texts[url] if isinstance(texts[url], str) else texts[url].get(e["no"])
        if not found and own["read_by"] in ("patram", "patram-pending", "ai-reader"):
            found = (pictures.get((re.sub(r"\s", "", e["no"]), e["date"])) or "").replace(",", "+")
        found = found or SEEN.get(f"{e['no']}|{e['date']}")
        if found and set(found.split("+")) <= KNOWN:
            sections[f"{e['no']}|{e['date']}"] = found
    out = {"built_on": registry["built_on"], "files": dict(sorted(fingerprints.items())), "sections": dict(sorted(sections.items()))}
    (Path(__file__).parent / "sources.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    orders = {(e["no"], e["date"]) for e in registry["entries"]}
    missing = sorted(o for o in orders if "|".join(o) not in sections)
    print(f"{len(fingerprints)} files, a section for {len(sections)} of {len(orders)} orders; none for: {', '.join(' of '.join(m) for m in missing)}")


if __name__ == "__main__":
    main()
