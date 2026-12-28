"""Download the older CDSCO gazettes used as the "real scan" test set.

These are image-only (or badly OCRed) notices that a title filter misses, because
CDSCO's index often gives the gazette *issue* number instead of the notification number.
Each row: id, what the order does (from the research notes, re-checked during labelling), file name on CDSCO.
"""
import csv, hashlib, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "gazettes_scans"
BASE = "https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadGazette_NotificationsFiles/"
FILES = [
    ("GSR-82E-2011", "GSR_82_E.pdf"), ("GSR-218E-2011", "GSR_218.pdf"),
    ("GSR-377E-2013", "Gazette_Notification_26_June_2013.pdf"), ("GSR-378E-2013", "GSR_378E.pdf"),
    ("GSR-379E-2013", "GSR_379E.pdf"), ("GSR-418E-2011", "GSR_418.pdf"),
    ("GSR-499E-2008", "Diclofenac.pdf"), ("GSR-520E-2013", "GRIjuly13.pdf"),
    ("GSR-752E-2011", "Letrozole.pdf"), ("GSR-885E-2009", "GSR_703.pdf"),
    ("GSR-910E-2010", "GSR_910E.pdf"), ("GSR-498E-2014", "GSR_498_dtd%2011_7_14.pdf"),
    ("GSR-733E", "GSR_733E.pdf"), ("GSR-45E-2011", "gazette_Recombinant_dna_r_dna_24_1_11.pdf"),
    ("GSR-425E", "GSR_425E.pdf"), ("GSR-423E-2009", "Notification_No_355.pdf"),
    ("SO-722E", "GSR_722_E.pdf"), ("GSR-600E-601E-2002", "GSR_601_E_27-08-2002.pdf"),
]

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def fetch(item):
    ident, name = item
    url = BASE + name
    try:
        body = get(url)
        if not body.startswith(b"%PDF"):
            m = re.search(rb'<iframe[^>]+src=["\']([^"\']+)', body)
            if not m:
                raise ValueError("not a PDF")
            url = urllib.parse.urljoin(url, m.group(1).decode())
            body = get(url)
        if not body.startswith(b"%PDF"):
            raise ValueError("not a PDF")
        path = OUT / f"{ident}.pdf"
        path.write_bytes(body)
        return dict(id=ident, url=url, file=path.name, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), error="")
    except Exception as e:
        return dict(id=ident, url=url, file="", bytes=0, sha256="", error=str(e))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(5) as ex:
        rows = list(ex.map(fetch, FILES))
    with open(ROOT / "data" / "manifest_scans.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r["id"], r["bytes"], r["error"])
