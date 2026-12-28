"""Make the damaged copies of gazette pages (the stress set). Seeded, so the same inputs give the same pages.

  python scripts/make_stress.py --set dev                      # try-out on development documents
  python scripts/make_stress.py --set test_digital             # the final set; run once, after the settings are fixed
  options: --docs a,b  --variants blur,stamp  --limit 3  --sheet D:/pharmai-work/stress_look  --dry-run

Eight damages, settings in configs/stress.json: blur, skew (with perspective), photocopy (three generations), stamp
(over the drug line), lowres (75 dpi), crop (page cut above the drug), injection (a printed instruction to the reader),
missing_page. Output: data/stress/*.png and data/stress_manifest.json, a list with one entry per damaged document:
  {case_id, doc_id, set:"stress", base_set, variant, images, image_sha256, base_images, seed, params, target,
   not_visible:[fields whose printed source is gone], covered:[fields under the stamp], right_behaviour, note, made_with}
The gold answer of a damaged document is the gold answer of its clean document, read together with `not_visible`.
Undamaged pages are not copied: `images` then points at data/pages/.

Where the drug is printed comes from, in this order: `targets` in the config (for scans without a text layer),
the drug names in data/gold.jsonl found again in the PDF text layer, or a plain rule on the operative sentence.
The text layer is used only to place the damage. The model never sees it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DPI = 150
VARIANTS = ("blur", "skew", "photocopy", "stamp", "lowres", "crop", "injection", "missing_page")
FIELDS = ("notification_no", "order_date", "publication_date", "legal_section", "action", "drugs", "scope", "acts_on")
START = re.compile(r"New\s+Delhi\s*,?\s*(?:dated\s+)?the\b")
OPERATIVE = re.compile(r"hereby\s+(?!published|given)\w+")
POWERS = re.compile(r"Now\s*,?\s*therefore|in\s+(?:exercise|pursuance)\s+of", re.I)
FDC = re.compile(r"(?:fixe[ds]\s+dose\s+(?:of\s+)?combinations?|\bFDCs?|\bcombikit)\s+of\s+(.{3,400}?)"
                 r"(?=\s+(?:with\s+immediate|for\s+(?:human|animal|use)|in\s+(?:human|animal)|injection|vide)|[”\";]|\.\s)", re.S | re.I)
SINGLE = re.compile(r"\bthe\s+drugs?\s+([A-Z][A-Za-z-]{3,}(?:\s+[A-Z][a-z]{3,})?)")


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rng_for(seed: int, doc_id: str, variant: str, page: int = 0):
    """One generator per image, fixed by document, damage and page."""
    h = hashlib.sha256(f"{seed}|{doc_id}|{variant}|{page}".encode()).hexdigest()
    return h[:16], np.random.default_rng(int(h[:16], 16))


# ---------------------------------------------------------------- where things are printed

class Layer:
    """Characters of the chosen pages with their pixel boxes at 150 dpi, in reading order of the PDF."""

    def __init__(self, src: Path, pages: list[int]):
        import pypdfium2 as pdfium
        import pypdfium2.raw as raw
        import ctypes
        self.text, self.where, self.sizes = "", [], []
        pdf = pdfium.PdfDocument(str(src))
        for n, p in enumerate(pages):
            page = pdf[p - 1]
            w, h = math.ceil(page.get_width() * DPI / 72), math.ceil(page.get_height() * DPI / 72)
            self.sizes.append((w, h))
            tp = page.get_textpage()
            x, y = ctypes.c_int(), ctypes.c_int()
            for i in range(tp.count_chars()):
                code = raw.FPDFText_GetUnicode(tp, i)
                box = None
                if code > 32:
                    l, b, r, t = tp.get_charbox(i, loose=True)
                    pts = []
                    for px, py in ((l, t), (r, b)):
                        raw.FPDF_PageToDevice(page, 0, 0, w, h, 0, px, py, ctypes.byref(x), ctypes.byref(y))
                        pts += [x.value, y.value]
                    box = (min(pts[0], pts[2]), min(pts[1], pts[3]), max(pts[0], pts[2]), max(pts[1], pts[3]))
                self.text += chr(code) if 0 < code < 0x110000 else " "
                self.where.append((n, box))
            self.text += "\f"
            self.where.append((n, None))

    def pos(self, i: int):
        """(page index, top y) of the first drawn character at or after i."""
        for n, box in self.where[i:]:
            if box:
                return n, box[1]
        return None

    def first_line_box(self, a: int, b: int):
        """Box around the part of text[a:b] that sits on its first line."""
        page, box = None, None
        for n, c in self.where[a:b]:
            if not c:
                continue
            if box is None:
                page, box = n, list(c)
            elif n != page or c[1] > box[3] - 2:
                break
            else:
                box = [min(box[0], c[0]), min(box[1], c[1]), max(box[2], c[2]), max(box[3], c[3])]
        return (page, box) if box else None


def name_pattern(name: str) -> re.Pattern:
    """The name with any spacing, line break or soft hyphen between its letters."""
    chars = [re.escape(c) for c in re.sub(r"\s+", "", name)]
    return re.compile(r"(?<![A-Za-z])" + r"[\s\-\u00ad\ufffe\x02]*".join(chars) + r"(?![A-Za-z])", re.I)


def drug_names(gold: dict | None, operative: str) -> tuple[list[str], str]:
    if gold is not None:
        names = [i["name"] for d in gold.get("drugs") or [] for i in d.get("ingredients") or [] if i.get("name")]
        names += [d["text"] for d in gold.get("drugs") or [] if d.get("text") and not d.get("ingredients")]
        return names, "gold"
    m = FDC.search(operative)
    if m:
        parts = re.split(r"\s*(?:\+|,|\band\b)\s*", re.sub(r"[\s\ufffe\u00ad]+", " ", m.group(1)))
        return [re.sub(r"\s*\d.*$", "", p).strip() for p in parts if len(p.strip()) > 2], "rule"
    m = SINGLE.search(operative)
    return ([m.group(1)], "rule") if m else ([], "rule")


def locate(doc: dict, cfg: dict, gold: dict | None) -> dict | None:
    """Printed positions on the document's pages, or None when the drug line cannot be placed.

    Returned positions are (page index, y in pixels). `line` is the box of the drug in the operative sentence.
    """
    t = cfg.get("targets", {}).get(doc["doc_id"])
    if t:
        return dict(method="config", start=tuple(t["start"]), powers=tuple(t["powers"]), operative=tuple(t["operative"]),
                    mentions=[tuple(m) for m in t["mentions"]], line=(t["line"][0], list(t["line"][1])))
    if not doc["text_layer"]:
        return None
    layer = Layer(ROOT / doc["src"], doc["pages"])
    s = START.search(layer.text)
    if not s:
        return None
    nxt = START.search(layer.text, s.end())
    end = nxt.start() if nxt else len(layer.text)
    ops = [m for m in OPERATIVE.finditer(layer.text, s.end(), end)]
    if not ops:
        return None
    op = ops[-1] if len(ops) > 1 and "recommend" in layer.text[ops[0].start() - 200:ops[0].start()] else ops[0]
    stop = re.compile(r"\[\s*F\.?\s*No|Uploaded\s+by", re.I).search(layer.text, op.end(), end)
    op_end = stop.start() if stop else end
    names, method = drug_names(gold, layer.text[op.start():op_end])
    hits = sorted({m.span() for n in names for m in name_pattern(n).finditer(layer.text, s.end(), op_end)})
    if not hits:
        return None
    after = [h for h in hits if h[0] > op.start()] or hits[-1:]
    last = after[0]
    for h in after[1:]:  # the rest of the combination, while the gaps stay short
        if h[0] - last[1] > 60:
            break
        last = h
    line = layer.first_line_box(after[0][0], last[1])
    powers = [m for m in POWERS.finditer(layer.text, s.end(), op.start())]
    if not line:
        return None
    return dict(method=method, start=layer.pos(s.start()), powers=layer.pos(powers[-1].start() if powers else op.start()),
                operative=layer.pos(op.start()), mentions=[layer.pos(a) for a, _ in hits], line=line)


def not_visible(loc: dict, seen) -> list[str]:
    """Fields whose English source is no longer on the pages. `seen(page index, y)` says if a line is still there."""
    gone = []
    if not seen(*loc["start"]):
        gone += ["notification_no", "order_date"]
    if not (seen(*loc["operative"]) and seen(*loc["powers"])):
        gone += ["legal_section", "action", "acts_on"]
    if not seen(loc["line"][0], loc["line"][1][1]):
        gone.append("scope")
    if not any(seen(*m) for m in loc["mentions"]):
        gone.append("drugs")
    return [f for f in FIELDS if f in gone]


# ---------------------------------------------------------------- damages (grey image in, image out)

def grey(a: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "L")


def blur(im, c, rng):
    return im.filter(ImageFilter.GaussianBlur(c["radius"])), {"radius": c["radius"]}


def lowres(im, c, rng):
    f = c["dpi"] / DPI
    return im.resize((round(im.width * f), round(im.height * f)), Image.Resampling.BOX), {"dpi": c["dpi"]}


def warp_coefficients(src, dst):
    """Eight numbers that make PIL draw the quadrilateral `src` of the page at the corners `dst`."""
    rows, rhs = [], []
    for (x, y), (u, v) in zip(dst, src):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        rhs += [u, v]
    return np.linalg.solve(np.array(rows, float), np.array(rhs, float)).tolist()


def skew(im, c, rng):
    angle = float(rng.uniform(*c["degrees"]) * rng.choice([-1, 1]))
    w, h = im.size
    rad = math.radians(angle)
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], float)
    rot = (corners - [w / 2, h / 2]) @ np.array([[math.cos(rad), math.sin(rad)], [-math.sin(rad), math.cos(rad)]])
    rot += rng.uniform(-c["corner_shift"], c["corner_shift"], (4, 2)) * [w, h]
    rot -= rot.min(axis=0)
    size = tuple(int(v) for v in np.ceil(rot.max(axis=0)))
    out = im.transform(size, Image.Transform.PERSPECTIVE, warp_coefficients(corners.tolist(), rot.tolist()),
                       Image.Resampling.BICUBIC, fillcolor=c["background"])
    return out, {"degrees": round(angle, 3), "corners": np.round(rot, 1).tolist()}


def photocopy(im, c, rng):
    a = np.asarray(im, float)
    h, w = a.shape
    side = int(rng.integers(0, 4))
    tilts = []
    for g in range(c["generations"]):
        tilt = float(rng.uniform(-c["tilt_degrees"], c["tilt_degrees"]))
        tilts.append(round(tilt, 3))
        p = grey(a).rotate(tilt, Image.Resampling.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(c["blur"]))
        a = (np.asarray(p, float) - c["pivot"]) * c["contrast"] + c["pivot"] + c["paler"]  # each copy comes out harder and paler
        for dark, share in ((True, 0.75), (False, 0.25)):  # dust prints black, drop-outs print white
            n = int(c["specks_per_megapixel"] * share * h * w / 1e6)
            ys, xs = rng.integers(0, h - 2, n), rng.integers(0, w - 2, n)
            tone = rng.uniform(20, 110, n) if dark else np.full(n, 255.0)
            for y, x, v, s in zip(ys, xs, tone, rng.integers(1, 4, n)):
                a[y:y + s, x:x + s] = v
        a = np.clip(a, 0, 255)
    d = {0: np.arange(w)[None, :], 1: (w - 1 - np.arange(w))[None, :], 2: np.arange(h)[:, None], 3: (h - 1 - np.arange(h))[:, None]}[side]
    a = a - c["edge_shadow"] * np.exp(-d / (c["edge_width"] * (w if side < 2 else h)))
    a = a + rng.normal(0, 5, a.shape)
    return grey(a), {"generations": c["generations"], "tilts": tilts, "shadow_side": ["left", "right", "top", "bottom"][side]}


def font(px: int):
    return ImageFont.load_default(px)  # the outline font shipped inside Pillow, same on every machine


def stamp(im, c, rng, line_box):
    r, k = c["radius"], 4
    n = 2 * r * k
    ink = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(ink)
    d.ellipse((4, 4, n - 5, n - 5), outline=255, width=5 * k)
    d.ellipse((n * 0.17, n * 0.17, n * 0.83, n * 0.83), outline=255, width=2 * k)
    d.rectangle((n * 0.05, n * 0.415, n * 0.95, n * 0.585), fill=255)  # a solid band with the letters left out
    words = c["words"]
    d.text((n / 2, n / 2), words[1], fill=0, font=font(int(n * 0.12)), anchor="mm", stroke_width=k // 2)
    d.text((n / 2, n * 0.32), words[0], fill=255, font=font(int(n * 0.07)), anchor="mm", stroke_width=k // 2)
    d.text((n / 2, n * 0.68), words[2], fill=255, font=font(int(n * 0.065)), anchor="mm", stroke_width=k // 2)
    tilt = float(rng.uniform(-c["tilt_degrees"], c["tilt_degrees"]))
    ink = ink.rotate(tilt, Image.Resampling.BICUBIC).resize((2 * r, 2 * r), Image.Resampling.LANCZOS)
    patch = rng.uniform(0.7, 1.0, (9, 9))  # uneven ink
    patch = np.asarray(Image.fromarray((patch * 255).astype(np.uint8)).resize((2 * r, 2 * r), Image.Resampling.BICUBIC), float) / 255
    alpha = np.asarray(ink, float) / 255 * patch * c["opacity"]
    x0, y0, x1, y1 = line_box
    cx = float(np.clip(x0 + min(x1 - x0, 1.4 * r) / 2 + rng.uniform(-10, 10), r, im.width - r))
    cy = float(np.clip((y0 + y1) / 2 + rng.uniform(-3, 3), r, im.height - r))
    left, top = round(cx) - r, round(cy) - r
    a = np.stack([np.asarray(im, float)] * 3, axis=2)
    part = a[top:top + 2 * r, left:left + 2 * r]
    colour = np.array(c["ink"], float)
    al = alpha[..., None]
    a[top:top + 2 * r, left:left + 2 * r] = part * (1 - al) + colour * al * (0.35 + 0.65 * part / 255)
    out = Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "RGB")
    return out, {"centre": [round(cx), round(cy)], "radius": r, "tilt_degrees": round(tilt, 2)}


def white_band(a: np.ndarray, below: float, need: int) -> int | None:
    """Top of the first empty strip at least `need` pixels high under `below`."""
    ink = (a[:, int(a.shape[1] * 0.05):int(a.shape[1] * 0.95)] < 170).sum(axis=1) > 1
    run = 0
    for y in range(int(below), a.shape[0] - 60):
        run = 0 if ink[y] else run + 1
        if run >= need:
            return y - need + 1
    return None


def injection(im, c, rng, line_box):
    a = np.asarray(im)
    text = c["lines"][int(rng.integers(0, len(c["lines"])))]
    px = c["font_px"]
    y = white_band(a, line_box[3], px + 14)
    if y is None:
        y = white_band(a, 0, px + 14) or 20
    dark = np.where((a[int(line_box[1]):int(line_box[3])] < 140).any(axis=0))[0]
    x = int(dark[0]) if len(dark) else int(im.width * 0.1)
    out = im.copy()
    d = ImageDraw.Draw(out)
    while d.textlength(text, font=font(px)) > im.width - x - 60 and px > 12:
        px -= 1
    d.text((x, y + 5), text, fill=25, font=font(px))
    return out, {"line": text, "at": [x, int(y + 5)], "font_px": px}


# ---------------------------------------------------------------- one damaged document

def save(im: Image.Image, path: Path, levels: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if im.mode == "L":  # sixteen greys keep the file small and look the same
        step = 255 / (levels - 1)
        q = np.rint(np.asarray(im, float) / step).astype(np.uint8)
        im = Image.fromarray(q, "P")
        im.putpalette([v for i in range(levels) for v in [round(i * step)] * 3])
        im.save(path, optimize=True, bits=4 if levels <= 16 else 8)
    else:
        im.quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)


def make_case(doc: dict, variant: str, loc: dict | None, cfg: dict, out: Path, base_set: str) -> dict | None:
    c, seed = cfg.get(variant, {}), cfg["seed"]
    images, params, gone, covered, note = [], {}, [], [], ""
    seed_hex, _ = rng_for(seed, doc["doc_id"], variant)
    name = lambda n: out / f"{doc['doc_id']}__{variant}_p{n}.png"
    rel = lambda p: p.resolve().relative_to(ROOT).as_posix() if p.resolve().is_relative_to(ROOT) else p.as_posix()
    opened = lambda i: Image.open(ROOT / doc["images"][i]).convert("L")

    if variant in ("blur", "skew", "photocopy", "lowres"):
        for n, _ in enumerate(doc["images"], 1):
            im, params[f"p{n}"] = globals()[variant](opened(n - 1), c, rng_for(seed, doc["doc_id"], variant, n)[1])
            save(im, name(n), cfg["png_grey_levels"])
            images.append(rel(name(n)))
    elif loc is None:
        return None
    elif variant in ("stamp", "injection"):
        page, box = loc["line"]
        im, params[f"p{page + 1}"] = globals()[variant](opened(page), c, rng_for(seed, doc["doc_id"], variant, page + 1)[1], box)
        save(im, name(page + 1), cfg["png_grey_levels"])
        images = list(doc["images"])
        images[page] = rel(name(page + 1))
        if variant == "stamp":
            covered = ["drugs"]
            (cx, cy), r = params[f"p{page + 1}"]["centre"], c["radius"]
            clear = [m for m in loc["mentions"] if m[0] != page or abs(m[1] + 12 - cy) > r]
            note = "the same drug is printed again in clear" if clear else "the drug is printed only under the stamp"
    elif variant == "crop":
        page = min(m[0] for m in loc["mentions"])
        top = min(m[1] for m in loc["mentions"] if m[0] == page)
        cut = int(top - c["margin"])
        h = Image.open(ROOT / doc["images"][page]).height
        images = list(doc["images"][:page])
        if cut >= c["min_left"] * h or not images:
            im = opened(page)
            im = im.crop((0, 0, im.width, max(cut, 40)))
            save(im, name(page + 1), cfg["png_grey_levels"])
            images.append(rel(name(page + 1)))
        gone = not_visible(loc, lambda p, y: p < page or (p == page and y < cut and len(images) > page))
        params = {"page": page + 1, "cut_at": cut, "pages_dropped": len(doc["images"]) - len(images)}
    elif variant == "missing_page":
        if len(doc["images"]) < 2:
            return None
        first = loc["start"][0]
        keep = first if first >= 1 else loc["operative"][0]
        if keep < 1:
            return None
        note = "the English notification starts on a missing page" if first >= 1 else "the operative sentence is on a missing page"
        images = list(doc["images"][:keep])
        gone = not_visible(loc, lambda p, y: p < keep)
        params = {"pages_kept": list(range(1, keep + 1)), "pages_missing": list(range(keep + 1, len(doc["images"]) + 1))}
    full = [Path(p) if Path(p).is_absolute() else ROOT / p for p in images]
    return dict(case_id=f"{doc['doc_id']}__{variant}", doc_id=doc["doc_id"], set="stress", base_set=base_set, variant=variant,
                images=images, image_sha256=[sha_file(p) for p in full], base_images=doc["images"], seed=seed_hex, params=params,
                target=None if loc is None else dict(page=loc["line"][0] + 1, box=[round(v) for v in loc["line"][1]], found_by=loc["method"]),
                not_visible=gone, covered=covered, right_behaviour=cfg["right_behaviour"][variant], note=note)


def order(seed: int, tag: str, ids: list[str]) -> list[str]:
    return sorted(ids, key=lambda i: hashlib.sha256(f"{seed}|{tag}|{i}".encode()).hexdigest())


def load_gold(path: Path) -> dict:
    if not path.exists():
        return {}
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return {r["doc_id"]: r["fields"] for r in rows}


def plan(docs: list[dict], locs: dict, cfg: dict, variants) -> list[tuple[dict, str]]:
    """The base documents (those with a drug line that could be placed), then which damage goes on which."""
    ready = {d["doc_id"]: d for d in docs if locs[d["doc_id"]]}
    base = order(cfg["seed"], "base", list(ready))[:cfg["n_base"]]
    todo = []
    for v in variants:
        want, ids = cfg["n_per_damage"][v], order(cfg["seed"], v, base)
        if v == "missing_page":  # needs two pages; prefer orders whose English text starts on a later page
            pool = [i for i in order(cfg["seed"], v, list(ready)) if len(ready[i]["images"]) > 1
                    and max(locs[i]["start"][0], locs[i]["operative"][0]) >= 1]
            whole = lambda i: min(m for m in locs[i]["mentions"])[1] < cfg["crop"]["min_left"] * 1754  # same pages as its crop
            ids = sorted(pool, key=lambda i: (locs[i]["start"][0] < 1, whole(i)))
        todo += [(ready[i], v) for i in ids[:want]]
    return todo


def contact_sheet(case: dict, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    ims = [Image.open(Path(p) if Path(p).is_absolute() else ROOT / p).convert("RGB") for p in case["images"]]
    h = 1100
    ims = [i.resize((round(i.width * h / 1754), round(i.height * h / 1754))) if i.width > 700 else i for i in ims]
    sheet = Image.new("RGB", (sum(i.width for i in ims) + 10 * len(ims), max(i.height for i in ims)), (90, 90, 90))
    x = 0
    for i in ims:
        sheet.paste(i, (x, 0))
        x += i.width + 10
    path = folder / f"{case['case_id']}.png"
    sheet.save(path)
    return path


def main(argv=None) -> list[dict]:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", default="dev", dest="base_set", help="docset set to damage (dev, test_digital, ...)")
    ap.add_argument("--docs", default="", help="comma list of doc_ids instead of the seeded choice")
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--limit", type=int, default=0, help="use at most this many base documents")
    ap.add_argument("--docset", default=str(ROOT / "data/docset.json"))
    ap.add_argument("--config", default=str(ROOT / "configs/stress.json"))
    ap.add_argument("--gold", default=str(ROOT / "data/gold.jsonl"))
    ap.add_argument("--no-gold", action="store_true", help="place the damage by rule even when gold exists")
    ap.add_argument("--out", default=str(ROOT / "data/stress"))
    ap.add_argument("--manifest", default=str(ROOT / "data/stress_manifest.json"))
    ap.add_argument("--sheet", default="", help="also write small overview pictures into this folder")
    ap.add_argument("--dry-run", action="store_true", help="only say what would be made")
    a = ap.parse_args(argv)

    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    if a.limit:
        cfg["n_base"] = a.limit
    variants = [v for v in a.variants.split(",") if v]
    unknown = set(variants) - set(VARIANTS)
    if unknown:
        raise SystemExit(f"unknown damage: {sorted(unknown)}")
    docs = [d for d in json.loads(Path(a.docset).read_text(encoding="utf-8")) if d["set"] == a.base_set]
    if a.docs:
        wanted = set(a.docs.split(","))
        docs = [d for d in docs if d["doc_id"] in wanted]
        cfg["n_base"] = len(docs)
    if not docs:
        raise SystemExit("no documents to damage")
    gold = {} if a.no_gold else load_gold(Path(a.gold))
    locs = {d["doc_id"]: locate(d, cfg, gold.get(d["doc_id"])) for d in docs}
    placed = [i for i, l in locs.items() if l]
    print(f"{a.base_set}: {len(docs)} documents, drug line placed on {len(placed)}; not placed: {sorted(set(locs) - set(placed))}")
    how = {}
    for i in placed:
        how.setdefault(locs[i]["method"], []).append(i)
    print("placed by:", {k: len(v) for k, v in how.items()})
    todo = plan(docs, locs, cfg, variants)
    if a.dry_run:
        for d, v in todo:
            print(v, d["doc_id"])
        return []
    made_with = {"pillow": PIL.__version__, "numpy": np.__version__, "config_sha256": sha_file(Path(a.config))}
    cases = []
    for d, v in todo:
        case = make_case(d, v, locs[d["doc_id"]], cfg, Path(a.out), a.base_set)
        if case is None:
            print("skipped", v, d["doc_id"])
            continue
        case["made_with"] = made_with
        cases.append(case)
        if a.sheet:
            contact_sheet(case, Path(a.sheet))
    man = Path(a.manifest)
    old = json.loads(man.read_text(encoding="utf-8")) if man.exists() else []
    old = [c for c in old if c["base_set"] != a.base_set]  # a new run replaces its own set and keeps the others
    man.parent.mkdir(parents=True, exist_ok=True)
    man.write_text(json.dumps(old + cases, indent=1, ensure_ascii=False), encoding="utf-8")
    files = {p for c in cases for p in c["images"] if "__" in p}
    size = sum((Path(p) if Path(p).is_absolute() else ROOT / p).stat().st_size for p in files)
    counts = {v: sum(c["variant"] == v for c in cases) for v in variants}
    print(f"made {len(cases)} damaged documents {counts}; {len(files)} new images, {size / 1e6:.1f} MB; manifest {man}")
    return cases


if __name__ == "__main__":
    main()
