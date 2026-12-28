"""Who reads a page: the saved Patram answers in cache/, or Patram itself on this computer's graphics card.

Both readers return {source, run, seconds, fields}. The fields come from the same calls that evaluate.py scores, so what
the server shows is the system that was measured. A page nobody has read raises UnknownPage; nothing is guessed.

judge() adds the one check that needs the picture itself: an empty page gives no answer, whatever the model says. The rules
about the words, for papers that are no drug orders, are in gate.py.
"""
import hashlib
import importlib.util
import io
import json
import queue
import secrets
import os
import shutil
import subprocess
import tempfile
import threading
import traceback
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageChops, ImageFilter, ImageOps

from eval.score import FIXTURE_SOURCE, main_run, ours, parsed, run_name
from rokpatra.gate import hold_back
from rokpatra.normalise import FIELDS
from rokpatra.parse import field_logprobs
from rokpatra.prompts import PROMPTS

ROOT = Path(__file__).resolve().parents[1]
REAL_SOURCES = ("kaggle", "playground")
NEEDED = {"run", "doc_id", "images", "raw_text"}
PACK_PHOTO = "This version reads gazette pages, not packs. Type the names printed on the pack."
NEW_PAGE = ("We have no saved reading of exactly this page, so we say nothing about it. "
            "A new page needs the Patram reader on a graphics card.")
LONGEST_SIDE = 2600                 # pixels; run_patram.py makes larger pictures smaller in the same way
EMPTY_PAGE = 0.001                  # share of dots that stand out from the paper around them. The emptiest of our 350 pictures has 0.020


class UnknownPage(Exception):
    """Nobody has read this page. The message says what would be needed."""


class CannotRead(Exception):
    """Something is missing or broken. The message is a plain sentence for the person at the screen."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- pictures
def is_blank(picture):
    """True when almost no dot stands out from the paper around it. Looks at the picture only, so a model cannot talk it round.
    Compared with the paper nearby, not with one fixed shade: a dim photo and a faint print are not empty."""
    with Image.open(io.BytesIO(picture)) as im:
        im = _eight_bits(im) if im.mode[0] in "IF" else im.convert("L")
        im.thumbnail((1000, 1000))
    apart = ImageChops.difference(im, im.filter(ImageFilter.BoxBlur(12))).histogram()
    return sum(apart[31:]) / sum(apart) < EMPTY_PAGE


def _eight_bits(im):
    """A scan with 16 bits a dot, brought to 8. Pillow alone cuts everything above 255 off, and the page turns white."""
    im = im.convert("I") if im.mode.startswith("I;16") else im
    top = im.getextrema()[1]
    return im.point(lambda v: v * (255 / top if top > 255 else 1)).convert("L")


def is_turned(im):
    """True when the camera noted that the photo must be turned to stand upright."""
    return im.getexif().get(0x0112, 1) not in (0, 1)


def is_plain(im):
    """True for an ordinary PNG or JPEG. A phone photo with a small preview inside is an MPO, and that is not ordinary."""
    return im.format in ("PNG", "JPEG") and im.mode in ("1", "L", "P", "RGB") and "transparency" not in im.info \
        and not is_turned(im) and max(im.size) <= LONGEST_SIDE


def png(im):
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def as_seen(im):
    """The picture that im shows now, as a person sees it: upright, on white paper, 8 bits a dot, not too large. As PNG bytes."""
    page = ImageOps.exif_transpose(im)
    if page.mode in ("RGBA", "LA", "PA") or "transparency" in page.info:
        page = page.convert("RGBA")
        page = Image.alpha_composite(Image.new("RGBA", page.size, "white"), page)
    page = _eight_bits(page) if page.mode[0] in "IF" else page.convert("L" if page.mode in ("1", "L") else "RGB")
    page.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    return png(page)


def for_the_model(data):
    """The bytes the model gets for one uploaded picture. An ordinary picture stays as it is, to the byte."""
    with Image.open(io.BytesIO(data)) as im:
        return data if is_plain(im) else as_seen(im)


# ---------------------------------------------------------------- saved answers
OCR_RUN = "ocr_x2"      # the size that evaluate.py finds best on the development pages, and the one ordinary_ocr() uses


class Saved(NamedTuple):
    runs: dict          # {run: {(doc_id, variant): {"A": line, "B": line, "OCR": line of ordinary OCR on the same pages, where there is one}}}
    main: str | None    # the run that evaluate.py scores
    thresholds: dict
    remarks: list       # what was left out, in plain words


def _usable(line, made_up):
    """Only an answer to one of our two present prompts counts, and made-up test answers never mix with real ones."""
    prompt = PROMPTS.get(line.get("reading"))
    if made_up:
        return bool(prompt) and line.get("source") == FIXTURE_SOURCE
    return bool(prompt) and line.get("source") in REAL_SOURCES and line.get("prompt_sha256") == prompt.sha256


def load_saved(base, made_up=False):
    runs, remarks, seen = {}, [], {}
    for path in sorted((base / "cache").glob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            for n, text in enumerate(f, 1):
                if not text.strip():
                    continue
                try:
                    line = json.loads(text)
                    if str(line.get("reading")).lower() == "ocr" and (line.get("source") == FIXTURE_SOURCE if made_up else line["run"].startswith(OCR_RUN)):
                        seen[line["doc_id"], line.get("variant") or "clean"] = line
                    if _usable(line, made_up):
                        if lacking := NEEDED - line.keys():
                            raise KeyError(*lacking)
                        case = (line["doc_id"], line.get("variant") or "clean")
                        runs.setdefault(run_name(line["run"]), {}).setdefault(case, {})[line["reading"]] = line
                except (ValueError, TypeError, AttributeError, KeyError):
                    remarks.append(f"Line {n} of cache/{path.name} is broken and was left out.")
    for case, line in seen.items():                                             # the same third look as in the test
        for cases in runs.values():
            if case in cases:
                cases[case]["OCR"] = line
    # As in evaluate.py, only documents of the docset count. Otherwise a long run of other pages would hide the real queue.
    docs = {d["doc_id"] for d in json.loads((base / "data" / "docset.json").read_text(encoding="utf-8"))}
    scored = {run: {case: slot for case, slot in cases.items() if case[0] in docs} for run, cases in runs.items()}
    thresholds = json.loads((base / "configs" / "thresholds.json").read_text(encoding="utf-8"))
    wanted = thresholds.get("main_run")
    if wanted and not any("A" in slot for (_, variant), slot in scored.get(wanted, {}).items() if variant == "clean"):
        remarks.append(f"The run {wanted}, named in configs/thresholds.json, has no reading A in cache/.")
        wanted = None
    return Saved(runs, main_run(scored, wanted)[0], thresholds, remarks)


class SavedAnswers:
    """The cache folder, read again only when one of its files has changed."""

    def __init__(self, base, made_up=False):
        self.base, self.made_up = base, made_up
        self._lock, self._stamp, self._saved = threading.Lock(), None, None

    def load(self):
        files = [*sorted((self.base / "cache").glob("*.jsonl")), self.base / "configs" / "thresholds.json"]
        stamp = [(p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in files]
        with self._lock:
            if stamp != self._stamp:
                self._saved, self._stamp = load_saved(self.base, self.made_up), stamp
            return self._saved


def ordinary_ocr(pages):
    """What Tesseract reads on the same pages, set as in the test (kaggle/run_baselines.py). None where it is not installed: then its
    checks are left out. It never gives an answer, it can only hold one back."""
    if not shutil.which("tesseract"):
        return None
    command = ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "3", "--dpi", "300"]
    texts = []
    for data in pages:
        with Image.open(io.BytesIO(data)) as im:
            twice = im.convert("L").resize((im.width * 2, im.height * 2), Image.Resampling.LANCZOS)
            done = subprocess.run(command, input=png(twice), capture_output=True, timeout=120, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        if done.returncode:
            return None
        texts.append(done.stdout.decode("utf-8", "replace"))
    return {"raw_text": "\f".join(texts)}


def judge(slot, thresholds, pictures=(), off=()):
    """{field: {status, value, a, b, reasons, min_logprob}} for one document. slot = {"A": cache line, "B": cache line}, and "OCR" with
    the text of ordinary OCR where there is one.

    pictures are the bytes of its pages. The review desk leaves them out: it shows the pages of the docset only, and a test
    sees to it that none of those is empty. off switches checks off, as in the ablation of evaluate.py."""
    a, b = parsed(slot)
    line = slot.get("A") or {}
    tokens = line.get("tokens")
    lowest = field_logprobs(line["raw_text"], tokens, a["_meta"]["spans"]) if tokens else {}
    whole = min(lp for _, lp in tokens) if tokens else None
    decided = ours(slot, thresholds, off, pair=(a, b), page_text=(slot.get("OCR") or {}).get("raw_text"))
    if pictures and "document" not in off and all(map(is_blank, pictures)):
        decided = hold_back(decided, "blank_page")
    return {f: {**decided[f], "a": a and a[f], "b": b and b[f], "min_logprob": lowest.get(f, whole)} for f in FIELDS}


def _result(slot, thresholds, source, run, pictures):
    return {"source": source, "run": run, "seconds": round(sum(slot[r].get("seconds") or 0 for r in PROMPTS if r in slot), 2),
            "fields": judge(slot, thresholds, pictures)}


class CacheReader:
    """Replays saved answers. A page is known by the hash of its bytes, so a similar page is never mistaken for it."""
    name = "cache"

    def __init__(self, saved_answers):
        self.saved_answers = saved_answers

    def read(self, pages):
        saved = self.saved_answers.load()
        asked = sorted(map(sha256, pages))
        for run in sorted(saved.runs, key=lambda r: r != saved.main):           # the scored run first
            for slot in saved.runs[run].values():
                line = slot.get("A") or slot["B"]
                if sorted(im["sha256"] for im in line["images"]) == asked:
                    return _result(slot, saved.thresholds, line["source"], run, pages)
        raise UnknownPage(NEW_PAGE)


def mode_for(cards, four_bit=False):
    """16 bits where run_patram.py has room for it: two cards, or one with more than 20 GB. cards = the bytes of memory of each one."""
    return "nf4-1gpu" if four_bit or not (len(cards) > 1 or cards and cards[0] > 20 * 2**30) else "fp16-2gpu"


class PatramReader:
    """Reads new pages with the model class of the Kaggle run. torch is imported here and in onepage.load_model, nowhere else."""
    name = "patram"

    def __init__(self, base):
        try:
            import torch
        except ImportError:
            raise SystemExit("The Patram reader needs torch, transformers and a graphics card. Without them use --reader cache.") from None
        spec = importlib.util.spec_from_file_location("run_patram", ROOT / "kaggle" / "run_patram.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        self.thresholds_file = base / "configs" / "thresholds.json"
        self.mode = mode_for([torch.cuda.get_device_properties(i).total_memory for i in range(torch.cuda.device_count())])
        self.model = runner.Patram(self.mode)

    def ask_twice(self, pages):
        """(both answers, thresholds, {reading: parts} for a reading that saw the pages smaller because the memory ran out)"""
        slot, smaller = {}, {}
        for reading, prompt in PROMPTS.items():
            slot[reading], parts = self._ask(pages, prompt)
            if parts:
                smaller[reading] = parts
        if seen := ordinary_ocr(pages):
            slot["OCR"] = seen
        return slot, json.loads(self.thresholds_file.read_text(encoding="utf-8")), smaller

    def _ask(self, pages, prompt):
        for parts in (None, 16, 12):                                        # the same steps as run_patram.run_calls
            try:
                return self.model.ask([io.BytesIO(p) for p in pages], prompt, parts), parts
            except Exception as why:
                if not self.model.is_out_of_memory(why):
                    raise
            finally:
                self.model.free()
        raise CannotRead("The graphics card has too little memory for these pages. Read fewer pages at once.")

    def read(self, pages):
        pages = [for_the_model(p) for p in pages]
        slot, thresholds, smaller = self.ask_twice(pages)
        got = _result(slot, thresholds, "patram", self.mode, pages)
        if smaller:
            got["message"] = "The card ran out of memory, so these pages were read from smaller pictures."
        return got


# ---------------------------------------------------------------- one job at a time
class Busy(Exception):
    """The short queue is full."""


class ReadJobs:
    """One page set is read at a time and a few may wait. Finished jobs are kept for a while so that they can be fetched."""

    def __init__(self, reader, room=4, keep=50):
        self.reader, self.keep = reader, keep
        self.waiting, self.jobs, self._lock = queue.Queue(room), {}, threading.Lock()
        threading.Thread(target=self._work, daemon=True).start()

    def add(self, pages, kind):
        job = secrets.token_urlsafe(9)
        with self._lock:
            try:
                self.waiting.put_nowait((job, pages, kind))
            except queue.Full:
                raise Busy from None
            self.jobs[job] = {"state": "queued"}
            while len(self.jobs) > self.keep:
                del self.jobs[next(iter(self.jobs))]
        return job

    def get(self, job):
        with self._lock:
            return self.jobs.get(job)

    def _set(self, job, **state):
        with self._lock:
            self.jobs[job] = state

    def _work(self):
        while True:
            job, pages, kind = self.waiting.get()
            self._set(job, state="running")
            try:
                if kind == "pack":
                    raise UnknownPage(PACK_PHOTO)
                self._set(job, state="done", **self.reader.read(pages))
            except UnknownPage as why:
                self._set(job, state="unknown_page", message=str(why))
            except CannotRead as why:
                self._set(job, state="error", message=str(why))
            except (Exception, SystemExit):                                     # the model runner stops with SystemExit
                traceback.print_exc()
                self._set(job, state="error", message="The page could not be read. Nothing is said about it.")


# ---------------------------------------------------------------- speech
class ShrutamListener:
    """Speech to text with BharatGen's Shrutam-2, called as its model card shows. Its code is pinned to one revision."""
    MODEL, REVISION = "bharatgenai/Shrutam-2", "a540ff0337501b86fd9becae5c087d906ec22dff"
    FOLDER = "rokpatra-sound-"
    LANGUAGES = {"hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam", "kn": "Kannada", "or": "Odia",
                 "bn": "Bengali", "ur": "Urdu", "as": "Assamese", "gu": "Gujarati", "pa": "Punjabi"}

    def __init__(self):
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError:
            raise SystemExit("Speech needs torch and transformers. Without them use --asr none.") from None
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.tokenizer = AutoTokenizer.from_pretrained(self.MODEL, revision=self.REVISION, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(self.MODEL, revision=self.REVISION, trust_remote_code=True).to(device).eval()
        self._lock = threading.Lock()
        self.clear()

    def clear(self):
        """Removes what a server left behind that was stopped in the middle of a call."""
        for old in Path(tempfile.gettempdir()).glob(self.FOLDER + "*"):
            shutil.rmtree(old, ignore_errors=True)

    def hear(self, wav, lang):
        """The model wants a file, so the sound is on disk for the length of the call and no longer: site/privacy.html promises that.

        It is emptied before it is deleted, because Windows does not delete a file that the model still holds open."""
        with self._lock, tempfile.TemporaryDirectory(prefix=self.FOLDER, ignore_cleanup_errors=True) as folder:
            path = Path(folder) / "question.wav"
            try:
                path.write_bytes(wav)
                said = self.model.transcribe(str(path), prompts=f"Transcribe speech to {self.LANGUAGES[lang]} text.", tokenizer=self.tokenizer)
            finally:
                path.write_bytes(b"")
        return str(said[0] if isinstance(said, (list, tuple)) else said).strip()
