"""One document from a file to checked fields: open the pages, read them twice, compare, decide. Used by read_page.py.

The fields come from readers.judge, as in the server and the review desk, and judge comes through the gate that evaluate.py
scores. What the gate's rules for the whole document took back is written in the answer under document.held. Things that the
gate cannot know or does not object to (pages or orders that were not read, no gazette heading) change no field. They are in
document.remarks and send the document to a person.
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from rokpatra.gate import ABSTAIN, ACCEPT, HOLDS, codes
from rokpatra.readers import (LONGEST_SIDE, NEW_PAGE, CannotRead, PatramReader, SavedAnswers, UnknownPage, as_seen, is_plain, is_turned, judge,
                              mode_for, png, sha256)
from rokpatra.rules import split_orders

ROOT = Path(__file__).resolve().parents[1]
FIRST_PAGES, MOST_PAGES = 4, 6      # read when no pages are named (the longest document we test has 4) / the most in one go, as in serve.py
MAX_PIXELS = 100_000_000
KINDS = (".pdf", ".png", ".jpg", ".jpeg", ".jfif", ".tif", ".tiff", ".webp", ".bmp")
NOTEBOOK = "kaggle/read_your_own_page.ipynb"
ON_KAGGLE = os.path.isdir("/kaggle/input")

REMARKS = {"pages_left_out": "{name} has {count} pages. Only pages 1 to {read} were read. Choose others with --pages, for example --pages 5-6.",
           "turned": "The photo was turned upright, as its camera noted.",
           "smaller": "The card ran out of memory, so reading {reading} saw the pages smaller ({crops} parts at most).",
           "more_orders": "These pages carry {count} orders: {numbers}. Only the first one was read. Read the others page by page.",
           "no_heading": "Neither the date line of the gazette nor a Hindi number was read. A letter or a press note that quotes an order looks like this, "
                         "so a person must see that this is the gazette itself."}
FOR_A_PERSON = ("pages_left_out", "more_orders", "no_heading")       # with one of these the document is not done, even when every value is accepted


def remark(code, **parts):
    return {"code": code, **parts, "text": REMARKS[code].format(**parts)}


# ---------------------------------------------------------------- pages
def page_numbers(text):
    """'2', '1-3' or '1,3-4' -> [1, 3, 4]"""
    out = []
    for part in text.replace(" ", "").split(","):
        m = re.fullmatch(r"(\d{1,5})(?:-(\d{1,5}))?", part)
        if not m or not 1 <= int(m[1]) <= int(m[2] or m[1]):
            raise CannotRead(f"“{text}” is not a list of pages. Write it like 2 or 1-3 or 1,3.")
        if int(m[2] or m[1]) - int(m[1]) >= 1000:
            raise CannotRead(f"At most {MOST_PAGES} pages can be read at once.")
        out += range(int(m[1]), int(m[2] or m[1]) + 1)
    return list(dict.fromkeys(out))


def _choose(asked, count, name):
    """(1-based pages to read, a list with a remark when pages were left out)"""
    if asked:
        if beyond := [p for p in asked if p > count]:
            raise CannotRead(f"{name} has {count} page{'s' * (count > 1)}, so there is no page {beyond[0]}.")
        if len(asked) > MOST_PAGES:
            raise CannotRead(f"At most {MOST_PAGES} pages can be read at once. Choose the pages of one order.")
        return asked, []
    if count > FIRST_PAGES:
        return list(range(1, FIRST_PAGES + 1)), [remark("pages_left_out", name=name, count=count, read=FIRST_PAGES)]
    return list(range(1, count + 1)), []


def _from_pdf(path, asked):
    import pypdfium2 as pdfium
    try:
        pdf = pdfium.PdfDocument(str(path))
        count = len(pdf)
    except pdfium.PdfiumError as why:
        locked = "assword" in str(why)
        raise CannotRead(f"{path.name} is locked with a password." if locked else f"{path.name} cannot be opened as a PDF. It may be damaged.") from None
    if not count:
        raise CannotRead(f"{path.name} has no pages.")
    chosen, remarks = _choose(asked, count, path.name)
    if len(orders := _orders_on(pdf, chosen)) > 1:
        remarks.append(remark("more_orders", count=len(orders), numbers=", ".join(orders)))
    pages = []
    for p in chosen:
        page = pdf[p - 1]
        scale = min(150 / 72, LONGEST_SIDE / max(page.get_size()))
        # 150 dpi and grey, exactly as scripts/make_docset.py renders the pages that were measured
        pages.append((p, png(page.render(scale=scale, grayscale=True).to_pil())))
    return pages, count, remarks


def _orders_on(pdf, chosen):
    """Numbers of the orders in the PDF's own text. A scan has no text, so [] does not mean that there is only one."""
    try:
        return list(dict.fromkeys(x["no"] for x in split_orders([pdf[p - 1].get_textpage().get_text_range() for p in chosen])))
    except Exception:                                                       # a broken text layer: the page picture is what gets read
        return []


def _from_picture(path, asked):
    data = path.read_bytes()
    try:
        with Image.open(io.BytesIO(data)) as im:
            count = getattr(im, "n_frames", 1) if im.format == "TIFF" else 1    # a phone's JPEG may carry a small preview as a second picture
            chosen, remarks = _choose(asked, count, path.name)
            if im.width * im.height > MAX_PIXELS:
                raise CannotRead(f"{path.name} has more than {MAX_PIXELS // 1_000_000} million dots. Save it smaller.")
            if is_plain(im):
                im.load()
                return [(1, data)], 1, []                                   # the bytes as they are, so that a page we have read is recognised
            if is_turned(im):
                remarks.append(remark("turned"))
            pages = []
            for p in chosen:
                im.seek(p - 1)
                pages.append((p, as_seen(im)))
            return pages, count, remarks
    except (UnidentifiedImageError, Image.DecompressionBombError):
        raise CannotRead(f"{path.name} is not a PDF or a picture that can be opened here (PNG, JPEG, TIFF, WebP, BMP). "
                         "Save a phone photo in HEIC form as JPEG first.") from None
    except (OSError, SyntaxError, ValueError):
        raise CannotRead(f"{path.name} is damaged and cannot be opened.") from None


def open_pages(paths, asked=None):
    """{name, pages: [(number, picture bytes)], count, remarks}. Several files are the pages of one document, in the order given."""
    paths = [Path(p) for p in paths]
    for p in paths:
        if p.is_dir():
            raise CannotRead(f"{p} is a folder. Name the file in it.")
        if not p.is_file():
            raise CannotRead(f"There is no file {p}.")
    if len(paths) > 1:
        if asked:
            raise CannotRead("Name pages only when there is one file.")
        if len(paths) > MOST_PAGES:
            raise CannotRead(f"At most {MOST_PAGES} pages can be read at once. Give the pages of one order.")
        got = [open_pages([p]) for p in paths]
        if any(len(g["pages"]) > 1 for g in got):
            raise CannotRead("Several files are taken as the pages of one document, so each must hold one page.")
        return {"name": " + ".join(p.name for p in paths), "pages": [(n, g["pages"][0][1]) for n, g in enumerate(got, 1)],
                "count": len(got), "remarks": [r for g in got for r in g["remarks"]]}
    path = paths[0]
    with open(path, "rb") as f:
        is_pdf = b"%PDF-" in f.read(1024)
    pages, count, remarks = (_from_pdf if is_pdf else _from_picture)(path, asked)
    return {"name": path.name, "pages": pages, "count": count, "remarks": remarks}


# ---------------------------------------------------------------- the two readers
class SavedReader:
    """Answers that Patram gave earlier, kept in cache/. A page is known by the hash of its bytes, as in readers.CacheReader."""

    def __init__(self, base=ROOT, made_up=False):
        self.saved = SavedAnswers(base, made_up)

    def answers(self, pages):
        """(both cache lines, thresholds, source, run, remarks)"""
        saved, asked = self.saved.load(), sorted(map(sha256, pages))
        for run in sorted(saved.runs, key=lambda r: r != saved.main):
            for slot in saved.runs[run].values():
                line = slot.get("A") or slot["B"]
                if sorted(im["sha256"] for im in line["images"]) == asked:
                    return slot, saved.thresholds, line["source"], run, []
        raise UnknownPage(NEW_PAGE)


class PageReader(PatramReader):
    """Patram on this computer's graphics card, through the model class of kaggle/run_patram.py."""

    def __init__(self, model, mode, base=ROOT):
        self.model, self.mode, self.thresholds_file = model, mode, base / "configs" / "thresholds.json"

    def answers(self, pages):
        slot, thresholds, smaller = self.ask_twice(pages)
        return slot, thresholds, "patram", self.mode, [remark("smaller", reading=r, crops=n) for r, n in smaller.items()]


# ---------------------------------------------------------------- all of it
def read(document, reader):
    """The answer in the shape of the server's GET /api/read/<job>, with two keys more: document and readings."""
    pictures = [data for _, data in document["pages"]]
    slot, thresholds, source, run, remarks = reader.answers(pictures)
    fields, before = judge(slot, thresholds, pictures), judge(slot, thresholds, off=("document",))
    held = {f: before[f]["status"] for f in fields if fields[f]["status"] != before[f]["status"]}
    said = {code: r for d in fields.values() for code, r in zip(codes(d), d["reasons"])}
    hold = next((h for h in HOLDS if h in said and h != "no_heading"), None)
    detail = m[1] if hold and (m := re.search(r" \((.*)\)$", said[hold], re.S)) else ""
    remarks = document["remarks"] + remarks
    states = {d["status"] for d in fields.values()}
    if hold in ("blank_page", "not_an_order", "other_law") or states == {ABSTAIN}:
        whole = "no answer"
    else:
        if "no_heading" in said:
            remarks.append(remark("no_heading"))
        whole = "accepted" if states == {ACCEPT} and not any(r["code"] in FOR_A_PERSON for r in remarks) else "ask a person"
    return {"state": "done", "source": source, "run": run, "seconds": round(sum(slot[r].get("seconds") or 0 for r in "AB" if r in slot), 2), "fields": fields,
            "document": {"file": document["name"], "pages": [n for n, _ in document["pages"]], "pages_in_file": document["count"],
                         "result": whole, "why": hold, "detail": detail, "held": held, "remarks": remarks, "ocr": "OCR" in slot},
            "readings": {r: {"raw_text": slot[r]["raw_text"], "truncated": bool(slot[r].get("truncated")), "seconds": slot[r].get("seconds")} for r in "AB" if r in slot}}


# ---------------------------------------------------------------- loading the model
def load_runner():
    spec = importlib.util.spec_from_file_location("run_patram", ROOT / "kaggle" / "run_patram.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner


def _lacking(names):
    return [n for n in names if importlib.util.find_spec(n) is None]


def install_packages():
    """For the notebook: the exact packages of run_patram.py. Call it before anything imports transformers."""
    done = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *load_runner().REQUIREMENTS])
    if done.returncode:
        raise CannotRead("The Python packages could not be installed. Is the internet switched on for this session?")
    if ON_KAGGLE and not shutil.which("tesseract"):             # ordinary OCR, for one more look at the page; without it that look is left out
        subprocess.run("apt-get update -qq && apt-get install -y -qq tesseract-ocr", shell=True, capture_output=True)


def to_local_disk(folder, target, say=print):
    """Copy mounted model files. Loading reads them in small pieces, and that is slow from a mounted folder."""
    files = [p for p in Path(folder).iterdir() if p.is_file()]
    size, target = sum(p.stat().st_size for p in files), Path(target)
    target.mkdir(parents=True, exist_ok=True)
    todo = [p for p in files if not (target / p.name).is_file() or (target / p.name).stat().st_size != p.stat().st_size]
    if sum(p.stat().st_size for p in todo) > shutil.disk_usage(target).free:
        say("The local disk is too full for a copy of the model files, so they are read from where they are. This is slower.")
        return folder
    say(f"Copying the model files to the local disk ({size / 1e9:.1f} GB).")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda p: shutil.copyfile(p, target / p.name), todo))
    return target


def load_model(four_bit=False, model_files=None, say=print):
    """A PageReader, or CannotRead with one plain sentence about what is missing."""
    elsewhere = ("In Kaggle, open Session options on the right, set the accelerator to GPU T4 x2, then run all cells again." if ON_KAGGLE else
                 f"You can use the free notebook {NOTEBOOK} instead: it reads your pages on Kaggle's graphics cards.")
    if lacking := _lacking(["torch", "torchvision", "transformers", "accelerate", "einops"]):
        raise CannotRead(f"To read a new page, Patram 1.5 needs a graphics card and some Python packages. Missing here: {', '.join(lacking)}. {elsewhere}")
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")      # as run_patram.py starts its reader
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    import torch
    if not torch.cuda.is_available():
        raise CannotRead(f"Patram 1.5 needs an NVIDIA graphics card, and none was found here. {elsewhere}")
    runner = load_runner()
    cards = [torch.cuda.get_device_properties(i).total_memory for i in range(torch.cuda.device_count())]
    mode = mode_for(cards, four_bit)
    if mode == "nf4-1gpu":
        if _lacking(["bitsandbytes"]):
            raise CannotRead(f"Reading in 4 bits needs the Python package bitsandbytes. {elsewhere}")
        if not four_bit:
            say(f"One card with {cards[0] / 2**30:.0f} GB is too small for 16 bits, so Patram reads in 4 bits.")
    if model_files:
        folder = runner.local_weights(str(model_files))
        if not folder:
            raise CannotRead(f"{model_files} does not hold the complete Patram 1.5 files (config.json and three model-*.safetensors).")
    else:
        folder = runner.local_weights()
        folder = folder and to_local_disk(folder, runner.TEMP / "patram15", say)
    if folder:
        runner.local_weights = lambda *_: str(folder)
    try:
        return PageReader(runner.Patram(mode), mode)
    except SystemExit:                                                       # run_patram.Stop has printed why
        raise CannotRead("Patram was not loaded. The reason is printed above.") from None
    except Exception as why:
        if type(why).__name__ in ("GatedRepoError", "RepositoryNotFoundError", "LocalTokenNotFoundError") or "401" in str(why) or "403" in str(why):
            raise CannotRead(f"Hugging Face did not hand out the model files. Open https://huggingface.co/{runner.MODEL}, accept the terms with your "
                             "account, and give that account's token as HF_TOKEN.") from None
        if runner_out_of_memory(why):
            raise CannotRead("The graphics card has too little free memory for Patram. Close other programs that use it, or add --4bit.") from None
        raise CannotRead(f"Patram could not be loaded ({type(why).__name__}: {str(why).splitlines()[0][:200] if str(why) else 'no message'}).") from None


def runner_out_of_memory(why):
    return "OutOfMemory" in type(why).__name__ or "out of memory" in str(why).lower()


def token_from_kaggle():
    """Puts the person's own Hugging Face token from Kaggle Secrets into this session. The token is never shown."""
    try:
        from kaggle_secrets import UserSecretsClient
        token = (UserSecretsClient().get_secret("HF_TOKEN") or "").strip()
    except Exception:
        token = ""
    if token:
        os.environ["HF_TOKEN"] = token
        return True
    return False


def files_in(folder, most=20, say=print):
    """Every PDF and picture under a folder, without folders that hold model files or this program. A file that is left out is named."""
    root = Path(folder)
    skip = {p.parent for name in ("model.safetensors.index.json", "read_page.py") for p in root.rglob(name)}
    files = sorted(p for p in root.rglob("*") if p.is_file() and not skip & set(p.parents))
    found, other = ([p for p in files if (p.suffix.lower() in KINDS) == wanted] for wanted in (True, False))
    if other:
        names = ", ".join(p.name for p in other[:5]) + (f" and {len(other) - 5} more" if len(other) > 5 else "")
        say(f"Not read, because the name does not end like a PDF or a picture we can open: {names}. Save such a file as PDF or JPEG.")
    if len(found) > most:
        say(f"There are {len(found)} files. The first {most} are read. The others are not read: raise the number in this cell to read them.")
    return found[:most]
