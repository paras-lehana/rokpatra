"""Has CDSCO listed or quietly replaced a gazette since we last looked? Writes results/watch.json and says it in plain words.

  python scripts/watch_gazette.py                    read the lists, ask again about every file we hold (about 3 minutes)
  python scripts/watch_gazette.py --lists-only       read the lists only (a few seconds)
  python scripts/watch_gazette.py --fetch            also save new files, at most 10 in one run, with page images for Patram
  python scripts/watch_gazette.py --since 2026-06-01 call everything listed since that day new

Exit code 2 when something could not be checked. Nothing goes into the registry from here: a new order has to be read and checked first.
One request at a time with a pause between them, public pages only.
"""
import argparse
import csv
import hashlib
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pypdfium2 as pdfium

from fetch_gazettes import BASE, OUT, PAGES, ROOT, UA
from fetch_scans import OUT as SCANS

sys.path.insert(0, str(ROOT))
from rokpatra.watch import NOT_RELEVANT, OurData, build_report, read_list, read_pages  # noqa: E402

NEW = OUT / "new"                       # not yet checked, so kept apart from the files the registry was built from
PAUSE, TIMEOUT = 1.2, 60
MAX_FILES, MAX_PAGE_IMAGES = 10, 6
FAILED = (OSError, http.client.HTTPException, ValueError)


# ---- the site ----------------------------------------------------------------------------------------------------------


def request(url, first_byte_only=False):
    """One polite request, tried twice when the site does not answer. -> (body, headers)"""
    headers = {**UA, "Range": "bytes=0-0"} if first_byte_only else UA
    for last_try in (False, True):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
                return r.read(), r.headers
        except urllib.error.HTTPError as e:
            if last_try or e.code < 500:
                raise
        except (OSError, http.client.HTTPException):
            if last_try:
                raise


def in_words(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"the site answered with error {exc.code}"
    return str(exc) if isinstance(exc, ValueError) else f"no answer from the site ({type(exc).__name__}: {exc})"[:200]


def real_address(url):
    """CDSCO's list links to a one-line page that holds the address of the PDF."""
    if "download_file" not in url:
        return url
    body, _ = request(url)
    frame = re.search(rb"<iframe[^>]*src=['\"](/[^'\"]+)", body)
    if not frame:
        raise ValueError("the link no longer leads to a file")
    return BASE + urllib.parse.quote(html.unescape(frame[1].decode("utf-8")), safe="/%?=&")


def read_lists():
    pages = []
    for name, path in PAGES.items():
        page = {"page": name, "url": BASE + path, "rows": None, "unread": 0, "error": ""}
        try:
            rows, page["unread"] = read_list(request(BASE + path)[0].decode("utf-8", "replace"))
            page["rows"] = [{"id": r["path"].split("num_id=")[-1], "source": name, "title": r["title"], "listed_on": r["listed_on"], "url": BASE + r["path"]} for r in rows]
            if not rows:                # an empty or changed page is a failure, not a quiet day
                page["error"] = "the page opened, but it holds no list that we can read"
        except FAILED as exc:
            page["error"] = in_words(exc)
        pages.append(page)
    return pages


# ---- files we hold -------------------------------------------------------------------------------------------------------


def files_we_hold(saved):
    held = []
    for name, folder in (("manifest.csv", OUT), ("manifest_scans.csv", SCANS), ("manifest_new.csv", OUT / "new")):
        with open(ROOT / "data" / name, encoding="utf-8") as fh:
            held += [{"title": r.get("title") or r["id"], "url": r["url"], "path": folder / r["file"], "bytes": int(r["bytes"]), "sha256": r["sha256"]}
                     for r in csv.DictReader(fh) if r["file"]]
    held += [{"title": s["title"], "url": url, "path": ROOT / s["file"], "bytes": s["bytes"], "sha256": s["sha256"]} for url, s in saved.items()
             if url not in {h["url"] for h in held}]
    return held


def texts_of(report, held):
    """What the files say behind rows that are not in our data, for the files that are on this computer."""
    wanted = {r["url"] for part in ("new", "not_in_our_data", "cannot_tell") for r in report[part]}
    texts = {}
    for h in held:
        if h["url"] in wanted and h["path"].exists():
            pages = [p.get_textpage().get_text_range() for p in pdfium.PdfDocument(h["path"])]
            same = [o["path"].name for o in held if o["sha256"] == h["sha256"] and o["url"] != h["url"]]
            texts[h["url"]] = {**read_pages(pages), "file": h["path"].relative_to(ROOT).as_posix(), "same_as": same}
    return texts


def ask_again(held, seen_before):
    """Is the file at a known address still the one we read? Size and date first; the whole file only when one of them has changed."""
    out = {"title": held["title"], "url": held["url"], "file": held["path"].relative_to(ROOT).as_posix(), "replaced": False, "error": "", "modified": None}
    try:
        address = real_address(held["url"])
        _, headers = request(address, first_byte_only=True)
        if not headers["Content-Range"] or not headers["Last-Modified"]:
            raise ValueError("the site did not give the size and date of the file")
        size = int(headers["Content-Range"].split("/")[-1])
        out["modified"] = parsedate_to_datetime(headers["Last-Modified"]).isoformat()
        copied = datetime.fromtimestamp(held["path"].stat().st_mtime, timezone.utc).isoformat() if held["path"].exists() else ""
        if size == held["bytes"] and (out["modified"] == seen_before or out["modified"] <= copied):
            return out
        body, _ = request(address)
        now = hashlib.sha256(body).hexdigest()
        if now != held["sha256"]:
            out.update(replaced=True, our_bytes=held["bytes"], bytes_now=len(body), our_sha256=held["sha256"], sha256_now=now)
    except FAILED as exc:
        out["error"] = in_words(exc)
    return out


# ---- new files -------------------------------------------------------------------------------------------------------------


def pick(report, held):
    """What --fetch saves: new files first, then relevant ones that our data does not have, newest first."""
    wanted = [r for r in report["new"] if r["verdict"] != NOT_RELEVANT] + sorted(report["not_in_our_data"], key=lambda r: r["listed_on"], reverse=True)
    have = {h["url"] for h in held}
    return list({r["url"]: r for r in wanted if r["url"] not in have}.values())


def save(row):
    slug = re.sub(r"[^A-Za-z0-9]+", "_", row["title"])[:60].strip("_")
    path = NEW / f"{row['listed_on']}_{slug}_{re.sub(r'[^A-Za-z0-9]', '', row['id'])}.pdf"
    body = path.read_bytes() if path.exists() else request(real_address(row["url"]))[0]
    if not body.startswith(b"%PDF"):
        raise ValueError("the file is not a PDF")
    pdf = pdfium.PdfDocument(body)                      # a damaged file stops here and is not kept
    NEW.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    images = []
    for n in range(min(len(pdf), MAX_PAGE_IMAGES)):     # same size and shade as data/pages, see make_docset.py
        images.append(path.with_name(f"{path.stem}_p{n + 1}.png"))
        pdf[n].render(scale=150 / 72, grayscale=True).to_pil().save(images[-1], optimize=True)
    return {"title": row["title"], "file": path.relative_to(ROOT).as_posix(), "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
            "pages": len(pdf), "images": [i.relative_to(ROOT).as_posix() for i in images]}


# ---- all together --------------------------------------------------------------------------------------------------------------


def our_data():
    lines = lambda path: [json.loads(x) for x in (ROOT / path).read_text(encoding="utf-8").splitlines() if x.strip()]
    source = {d["doc_id"]: d["src"] for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8"))}
    labelled = [{**g, "src": source[g["doc_id"]]} for g in lines("data/gold.jsonl") if g["doc_id"] in source]
    return OurData(lines("registry/events.jsonl"), labelled)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fetch", action="store_true", help=f"save new files, at most {MAX_FILES} in one run")
    ap.add_argument("--lists-only", action="store_true", help="do not ask again about the files we hold")
    ap.add_argument("--since", type=lambda s: datetime.strptime(s, "%Y-%m-%d").date().isoformat(), help="call files listed since this day new, YYYY-MM-DD")
    ap.add_argument("--out", type=Path, default=ROOT / "results/watch.json", help="also read as the earlier look")
    args = ap.parse_args()

    previous = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else None
    saved, modified = (previous["saved"], previous["modified"]) if previous else ({}, {})
    covers_until = json.loads((ROOT / "registry/registry.json").read_text(encoding="utf-8"))["covers_until"]
    looked_at = datetime.now().astimezone().isoformat(timespec="seconds")
    ours, held = our_data(), files_we_hold(saved)

    pages = read_lists()
    known = []
    for n, h in enumerate([] if args.lists_only else held, 1):
        print(f"\rasking about the files we hold: {n} of {len(held)}", end="", flush=True, file=sys.stderr)
        known.append(ask_again(h, modified.get(h["url"])))
    # A replaced file gets no date here, so it is reported again until our data has the new one.
    modified.update({k["url"]: k["modified"] for k in known if k["modified"] and not k["replaced"] and not k["error"]})

    not_saved = []

    def report(texts=None):
        return build_report(looked_at, pages, previous, covers_until, ours, texts, known, not_saved, args.since)
    result = report()
    result = report(texts_of(result, held))
    if args.fetch:
        wanted = pick(result, held)
        if len(wanted) > MAX_FILES:
            print(f"{len(wanted)} files to save, {MAX_FILES} in this run. Not saved yet: " + "; ".join(r["title"] for r in wanted[MAX_FILES:]))
        for row in wanted[:MAX_FILES]:
            print("saving", row["title"][:100], file=sys.stderr)
            try:
                saved[row["url"]] = save(row)
            except (*FAILED, pdfium.PdfiumError) as exc:
                not_saved.append({"title": row["title"], "url": row["url"], "error": in_words(exc)})
        result = report(texts_of(result, files_we_hold(saved)))
    result.update(saved=saved, modified=modified)
    args.out.parent.mkdir(exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("\n".join(result["in_plain_words"]))
    return 2 if result["could_not_check"] else 0


if __name__ == "__main__":
    sys.exit(main())
