"""Download the public CDSCO notifications used by this project and write data/manifest.csv.

Usage: python scripts/fetch_gazettes.py [--list-only]
Every file comes from cdsco.gov.in. Nothing here needs a login.
"""
import concurrent.futures as cf
import csv, hashlib, html, pathlib, re, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "gazettes"
BASE = "https://cdsco.gov.in"
PAGES = {
    "gazette": "/opencms/opencms/en/Notifications/Gazette-Notifications/",
    "banned_list": "/opencms/opencms/en/consumer/List-Of-Banned-Drugs/",
    "fdc": "/opencms/opencms/en/Drugs/FDC/",
}
WANT = re.compile(r"prohib|\bbann|restrict|revok|withdraw|section ?(10A|26A|26B)|schedule h|\bH1\b|H2|oxytocin|nimesulide|"
                  r"GSR 255|578\(E\)|suspend|list of (16|02|14)|present status", re.I)
SKIP = re.compile(r"43A|airport|animal testing|fee revision|bank|cosmetic|licen[cs]e|registration|DTAB|Kokate|procedure|meeting|directions|expert committees", re.I)
UA = {"User-Agent": "Mozilla/5.0 (research; public documents)"}


def get(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def rows(source, path):
    page = get(BASE + path).decode("utf-8", "replace")
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S):
        link = re.search(r"href='([^']*download_file[^']*)'", row)
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
        if link and len(cells) >= 3:
            yield {"source": source, "title": cells[1], "listed_on": cells[2], "url": BASE + link.group(1)}


def fetch(item):
    slug = re.sub(r"[^A-Za-z0-9]+", "_", item["title"].encode("ascii", "ignore").decode())[:70].strip("_")
    dest = OUT / f"{item['listed_on']}_{slug}.pdf"
    try:
        blob = dest.read_bytes() if dest.exists() else get(item["url"], 90)
        frame = re.search(rb"<iframe[^>]*src=['\"]([^'\"]+)", blob[:4000]) if blob[:4] != b"%PDF" else None
        if frame:  # CDSCO wraps each PDF in a one-line page
            blob = get(BASE + urllib.parse.quote(html.unescape(frame.group(1).decode("utf-8")), safe="/%?=&"), 90)
        if blob[:4] != b"%PDF":
            raise ValueError(f"not a PDF: {blob[:20]!r}")
        dest.write_bytes(blob)
        return {**item, "file": dest.name, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "error": ""}
    except Exception as exc:
        return {**item, "file": "", "bytes": 0, "sha256": "", "error": f"{type(exc).__name__}: {exc}"[:160]}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    items, seen = [], set()
    for source, path in PAGES.items():
        for item in rows(source, path):
            keep = source == "banned_list" or (WANT.search(item["title"]) and not SKIP.search(item["title"]))
            if keep and item["url"] not in seen:
                seen.add(item["url"])
                items.append(item)
    print(len(items), "documents selected")
    if "--list-only" in sys.argv:
        for i in items:
            print(i["source"], i["listed_on"], i["title"][:140])
        return
    with cf.ThreadPoolExecutor(5) as pool:
        done = list(pool.map(fetch, items))
    with open(ROOT / "data" / "manifest.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(done[0]))
        writer.writeheader()
        writer.writerows(done)
    for d in done:
        if d["error"]:
            print("FAILED", d["title"][:90], d["error"])
    print(sum(1 for d in done if d["file"]), "saved,", round(sum(d["bytes"] for d in done) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
