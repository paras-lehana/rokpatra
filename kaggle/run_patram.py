"""Read gazette pages with Patram 1.5 on Kaggle (GPU T4 x2, internet on) and save every raw answer.

One call = one document and one reading. Each call becomes one line of cache/<run>.jsonl, written at once, so a run
that stops can be continued. Work order: dev, test_scan, test_digital, stress, public, then dev again in 4 bits.
Each precision starts with a one-page smoke test; if that fails the whole run stops with an error.
A job with "_4bit" behind its name is read in 4 bits. The model then fits on one card, so every card gets its own process and
its own share of the documents (see one_per_card). Their files lie in card0/, card1/ until the end and are joined then.

Files in the output: cache/<run>.jsonl (the answers), calls.jsonl (tokens and memory per card for every call),
smoke_<mode>.json, failures.jsonl, run_summary.json. The benchmark questions come from the list in the bundle. Only without that list
are they drawn here, and then public_items.jsonl (question, wanted format, gold and tags) is written too.

This file is the kernel. scripts/pack_kaggle.py writes the push folder and fills CONFIG. Heavy imports sit inside the
functions, so the tests and run_baselines.py can import it without a graphics card.
"""
from __future__ import annotations

import argparse
import gc
import glob
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONFIG = json.loads(r'''{}''')  # filled by scripts/pack_kaggle.py
CONFIG.update(json.loads(os.environ.get("RUN_PATRAM_CONFIG", "{}")))  # the first process hands it to its helpers

MODEL = "bharatgenai/Patram1.5-7B"
REVISION = "02bef1fe7f87ee19288aacca852a7314567e3d96"
# pypdfium2 and pillow are pinned because they draw the pages, and a page must give the same picture as when it was listed
REQUIREMENTS = ["transformers==4.57.6", "accelerate", "einops", "pillow==13.0.0", "pypdfium2==5.16.1", "bitsandbytes==0.51.0"]
MODES = {"fp16-2gpu": "fp16", "nf4-1gpu": "nf4"}
NEVER_QUANTISE = ["vision_tower", "adapter", "lm_head"]
JOBS = ["dev", "test_scan", "test_digital", "stress", "public", "dev_4bit"]  # in this order; the others only when asked for
SETS = ["dev", "test_scan", "test_digital", "stress", "public", "stress_dev",
        "registry",  # old orders that exist only as pictures, for the app's data, never scored
        "witness"]   # orders that plain code read from the PDF's text; Patram reads the picture. Never scored either
KNOWN_JOBS = SETS + [s + "_4bit" for s in SETS]
BUDGET_MIN = 500          # Kaggle ends a GPU session at 12 hours at most; stop well before and save everything
SMOKE_DOC, SMOKE_MUST_READ = "GSR-82E-2011", [r"82\s*\(\s*E", r"2011", r"[Nn]imesulide"]  # a development page

BENCH, BENCH_COMMIT = "Extend-AI/RealDoc-Bench", "08dde9d20d844943fc328b161f9d332c7e8bdee4"
BENCH_LIST = "data/public_questions.jsonl"  # in the bundle: data/public_items.jsonl without the gold answers
BENCH_SEED, BENCH_PER_HALF, BENCH_MAX_PAGES = 20261228, 75, 4
SCANNED_TAG = "scanned_form"

ON_KAGGLE = os.path.isdir("/kaggle/input")
OUT = Path("/kaggle/working") if ON_KAGGLE else Path("kaggle_out")
TEMP = Path("/kaggle/temp") if ON_KAGGLE else OUT / "temp"  # not part of the saved output
INPUT = "/kaggle/input"
CARD = os.environ.get("RUN_PATRAM_CARD", "")  # "card 0: " in front of the messages when two processes write at once


class Stop(SystemExit):
    """Ends the run with a visible error. Kaggle then shows the kernel as failed."""

    def __init__(self, why: str):
        print("\n" + "!" * 78 + f"\nRUN STOPPED: {why}\n" + "!" * 78, flush=True)
        super().__init__(2)


def say(*a):
    print(time.strftime("%H:%M:%S ") + CARD + " ".join(map(str, a)), flush=True)


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_jsonl(path) -> list[dict]:
    """Good lines of a JSONL file. A half-written last line (a killed run) is left out."""
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows


def write_lines(path: Path, rows: list[dict]) -> None:
    """The whole file at once: a killed run leaves the old file or the new one, never half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    os.replace(tmp, path)


def append(path, row: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


# ---------------------------------------------------------------- the private input folder

class Bundle:
    """The packed project files. Kaggle may nest or unzip them, so files are found by name and checked by hash."""

    def __init__(self, root: str):
        marks = glob.glob(f"{root}/**/bundle_manifest.json", recursive=True)
        if not marks:
            raise Stop(f"no bundle_manifest.json under {root}: attach the dataset made by scripts/pack_kaggle.py")
        if len(marks) > 1:
            raise Stop(f"more than one bundle attached: {marks}")
        self.root = Path(marks[0]).parent
        self.files = json.loads(Path(marks[0]).read_text(encoding="utf-8"))["files"]
        self.by_name: dict[str, list[str]] = {}
        for p in glob.glob(f"{self.root}/**/*", recursive=True):
            if os.path.isfile(p):
                self.by_name.setdefault(os.path.basename(p), []).append(p)
        self._ok: dict[str, str] = {}

    def path(self, rel: str) -> str:
        if rel in self._ok:
            return self._ok[rel]
        if rel not in self.files:
            raise Stop(f"{rel} is not in the bundle")
        direct = self.root / rel
        options = ([str(direct)] if direct.is_file() else []) + self.by_name.get(os.path.basename(rel), [])
        for p in options:
            if sha256_file(p) == self.files[rel]["sha256"]:
                self._ok[rel] = p
                return p
        raise Stop(f"{rel}: missing in the bundle or its bytes changed")

    def json(self, rel: str):
        return json.loads(Path(self.path(rel)).read_text(encoding="utf-8"))

    def has(self, rel: str) -> bool:
        return rel in self.files


def load_module(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- what to read

def draw_pages(doc: dict, bundle: Bundle, folder: Path) -> list[dict]:
    """Pictures of the pages of a PDF, drawn exactly as scripts/make_docset.py draws them (150 dpi, grey)."""
    import pypdfium2 as pdfium
    folder.mkdir(parents=True, exist_ok=True)
    pdf, images = pdfium.PdfDocument(bundle.path(doc["src"])), []
    for p in doc["pages"]:
        f = folder / f"{doc['doc_id']}_p{p}.png"
        pdf[p - 1].render(scale=150 / 72, grayscale=True).to_pil().save(f, optimize=True)
        images.append(dict(path=f"witness/{f.name}", sha256=sha256_file(f), file=str(f)))
    pdf.close()
    return images


def make_calls(job: str, bundle: Bundle, prompts, temp: Path = TEMP, out: Path = OUT, share: tuple[int, int] = (0, 1)) -> list[dict]:
    """The calls of one job: run, doc_id, reading, variant, images [{path, sha256, file}], prompt.

    share (k, n) is every n-th document from the k-th on, with both its readings: two cards never read the same page."""
    kind, (k, n) = job.removesuffix("_4bit"), share
    run = f"patram_{kind}_{'nf4' if job.endswith('_4bit') else 'fp16'}"
    calls = []

    def add(doc_id, variant, images, reading, prompt):
        calls.append(dict(run=run, doc_id=doc_id, reading=reading, variant=variant, images=images, prompt=prompt))

    if kind == "public":
        items = public_items(temp, out, bundle=bundle)[k::n]
        for reading in "AB":  # all first readings before any second one, so a short session still covers every item
            for it in items:
                add(it["doc_id"], "clean", it["images"], reading, prompts.public_prompt(reading, it["question"], it["response_format"]))
        return calls

    if kind == "witness":
        docs = bundle.json("data/witness_docs.json")["docs"][k::n]
        drawn = {d["doc_id"]: draw_pages(d, bundle, temp / "witness") for d in docs}
        for reading in "AB":  # as above; the list itself is mixed, so a short session still sees every PDF
            for d in docs:
                add(d["doc_id"], "clean", drawn[d["doc_id"]], reading, prompts.PROMPTS[reading])
        return calls

    if kind.startswith("stress"):
        base = "dev" if kind == "stress_dev" else "test_digital"
        cases = [c for c in bundle.json("data/stress_manifest.json") if c["base_set"] == base] if bundle.has("data/stress_manifest.json") else []
        rows = [(c["doc_id"], c["variant"], c["images"]) for c in cases]
        for c in cases:
            for p, want in zip(c["images"], c["image_sha256"]):
                if bundle.files.get(p, {}).get("sha256") != want:
                    raise Stop(f"{p}: hash in the stress manifest and in the bundle differ")
    else:
        source = "data/registry_docs.json" if kind == "registry" else "data/docset.json"
        rows = [(d["doc_id"], "clean", d["images"]) for d in bundle.json(source) if d["set"] == kind]
    for doc_id, variant, images in rows[k::n]:
        ims = [dict(path=p, sha256=bundle.files[p]["sha256"], file=bundle.path(p)) for p in images]
        for reading in "AB":
            add(doc_id, variant, ims, reading, prompts.PROMPTS[reading])
    return calls


# ---------------------------------------------------------------- the public benchmark (fetched on Kaggle only)

ROLES = {
    "id": ["id", "qid", "question_id", "qa_id", "item_id", "uid", "key"],
    "question": ["question", "prompt", "query", "question_text", "instruction"],
    "format": ["response_format", "answer_format", "output_format"],
    "gold": ["answer", "gold", "gold_answer", "expected", "expected_answer", "ground_truth", "expected_output", "answers", "target"],
    "doc": ["document", "doc", "file", "filename", "file_name", "document_path", "doc_path", "file_path", "path", "pdf",
            "document_id", "doc_id", "document_name", "source_file", "source", "image"],
    "tags": ["tags", "tag", "categories", "category", "capabilities", "labels", "skills"],
    "page": ["page", "pages", "page_number", "page_numbers", "page_no", "page_idx"],
}


class BenchError(Exception):
    pass


def flatten(row: dict) -> dict:
    out = dict(row)
    for k, v in row.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                out.setdefault(k2, v2)
                out[f"{k}.{k2}"] = v2
    return out


def bank_rows(obj) -> list[dict]:
    """The question rows, whether the file is a list, a dict of lists, or documents that hold their questions."""
    if isinstance(obj, dict):
        lists = [v for v in obj.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if lists:
            obj = max(lists, key=len)
        elif obj and all(isinstance(v, dict) for v in obj.values()):
            obj = [{"id": k, **v} for k, v in obj.items()]
    if not isinstance(obj, list) or not obj or not isinstance(obj[0], dict):
        raise BenchError(f"the question bank is not a list of objects: {type(obj).__name__}")
    rows = []
    for parent in obj:
        inner = next((v for v in parent.values() if isinstance(v, list) and v and isinstance(v[0], dict)
                      and any(k in v[0] for k in ROLES["question"])), None)
        if inner is None:
            rows.append(flatten(parent))
        else:
            top = {k: v for k, v in parent.items() if v is not inner}
            rows += [flatten({**top, **q}) for q in inner]
    return rows


def read_bank(obj, names: dict | None = None) -> list[dict]:
    """[{id, question, gold, doc, tags, page}] from the bank, or BenchError that says what the rows look like."""
    rows = bank_rows(obj)
    names = names or {}
    found = {}
    for role, options in ROLES.items():
        options = [names[role]] if role in names else options
        share = {k: sum(k in r for r in rows) / len(rows) for k in options}
        good = [k for k in options if share[k] >= (0.95 if role in ("question", "format", "gold", "doc") else 0.3)]
        if good:
            found[role] = good[0]
    lacking = {"question", "format", "gold", "doc", "tags"} - set(found)  # without the format no reader can give the answer that is wanted
    if lacking:
        example = {k: type(v).__name__ for k, v in rows[0].items()}
        raise BenchError(f"cannot find {sorted(lacking)} in the question bank. First row: {example}. "
                         f"Name them with CONFIG['bench_names'], for example {{\"doc\": \"...\"}}")
    out = []
    for n, r in enumerate(rows):
        tags = r.get(found["tags"])
        tags = ([k for k, v in tags.items() if v] if isinstance(tags, dict) else re.split(r"\s*,\s*", tags) if isinstance(tags, str) else tags or [])
        gold = r[found["gold"]]
        out.append(dict(id=str(r.get(found.get("id", ""), n)), question=str(r[found["question"]]), response_format=str(r[found["format"]]), gold=gold,
                        gold_dict=r["gold_dict"] if isinstance(r.get("gold_dict"), dict) else gold if isinstance(gold, dict) else {"answer": gold},
                        doc=str(r[found["doc"]]), tags=[str(t) for t in tags], page=r.get(found.get("page", ""))))
    return out


def pick_items(items: list[dict], ok, per_half: int = BENCH_PER_HALF, seed: int = BENCH_SEED) -> tuple[list[dict], list[dict]]:
    """One question per document: 75 tagged scanned_form, then 75 without the tag. `ok(item)` gives '' or why not."""
    items = sorted(items, key=lambda i: (i["id"], i["doc"], i["question"]))
    random.Random(seed).shuffle(items)
    used, chosen, passed_over = set(), [], []
    for half in ("scanned_form", "other"):
        n = 0
        for it in items:
            if n == per_half:
                break
            if it["doc"] in used or (SCANNED_TAG in it["tags"]) != (half == "scanned_form"):
                continue
            used.add(it["doc"])
            why = ok(it)
            if why:
                passed_over.append(dict(id=it["id"], doc=it["doc"], why=why))
                continue
            chosen.append({**it, "half": half})
            n += 1
    return chosen, passed_over


def find_file(doc: str, files: list[str]) -> str | None:
    base = os.path.basename(doc.replace("\\", "/"))
    kinds = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
    docs = [f for f in files if f.lower().endswith(kinds)]
    for same in (lambda f: f == doc, lambda f: os.path.basename(f) == base,
                 lambda f: os.path.splitext(os.path.basename(f))[0] in (base, os.path.splitext(base)[0])):
        hits = [f for f in docs if same(f)]
        if len(hits) == 1:
            return hits[0]
    return None


def page_list(value, count: int) -> list[int] | None:
    """1-based pages named by the item, or None when it names none that exist."""
    if value is None or value == "":
        return None
    nums = value if isinstance(value, list) else re.findall(r"\d+", str(value))
    pages = [int(n) for n in nums if str(n).strip().isdigit()]
    return pages if pages and all(1 <= p <= count for p in pages) else None


def render(path: str, folder: Path, stem: str, page, max_pages: int) -> tuple[list[str], str]:
    """PNG files of the pages to show, or a reason why this document is passed over."""
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    if path.lower().endswith(".pdf"):
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(path)
        pages = page_list(page, len(pdf)) or list(range(1, len(pdf) + 1))
        if len(pages) > max_pages:
            return [], f"{len(pages)} pages, more than {max_pages}"
        ims = [pdf[p - 1].render(scale=150 / 72).to_pil().convert("RGB") for p in pages]
    else:
        ims, pages = [Image.open(path).convert("RGB")], [1]
        if max(ims[0].size) > 2600:
            ims[0].thumbnail((2600, 2600))
    out = []
    for p, im in zip(pages, ims):
        f = folder / f"{stem}_p{p}.png"
        im.save(f)
        out.append(str(f))
    return out, ""


def bench_row(it: dict, shown: dict, commit: str, bank_sha256: str) -> dict:
    """One line of data/public_items.jsonl."""
    return dict(doc_id=f"realdoc-{it['id']}", item_id=it["id"], half=it["half"], tags=it["tags"], question=it["question"],
                response_format=it["response_format"], gold=it["gold"], gold_dict=it["gold_dict"], **shown,
                dataset=BENCH, dataset_commit=commit, bank_sha256=bank_sha256, seed=BENCH_SEED)


def stem_of(file: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.splitext(os.path.basename(file))[0])[:80]


def pictures(pngs: list[str]) -> list[dict]:
    return [dict(path=f"realdoc/{os.path.basename(p)}", sha256=sha256_file(p), file=p) for p in pngs]


def listed_items(rows: list[dict], temp: Path, out: Path) -> list[dict]:
    """The questions of the packed list, with their pages fetched from the same commit and drawn again. Only what is exactly as listed is
    read: another file or another picture would make the answer useless for the evaluation. The rest is named in public_passed_over.json."""
    from huggingface_hub import hf_hub_download
    shown, passed_over = [], []
    for it in rows:
        why = ""
        for attempt in range(3):
            try:
                local = hf_hub_download(BENCH, it["source"], repo_type="dataset", revision=it["dataset_commit"], cache_dir=str(temp / "hf_bench"))
                pngs, why = render(local, temp / "bench_pages", stem_of(it["source"]), it["pages"], len(it["pages"]))
                break
            except Exception as e:
                why = f"could not be opened: {type(e).__name__}"
                time.sleep(2 * attempt)
        if not why and sha256_file(local) != it["source_sha256"]:
            why = "the document is not the listed one"
        ims = [] if why else pictures(pngs)
        if not why and [i["sha256"] for i in ims] != [i["sha256"] for i in it["images"]]:
            why = "its pages look different when they are drawn here"
        if why:
            passed_over.append(dict(id=it["item_id"], doc=it["source"], why=why))
        else:
            shown.append({**it, "images": ims})
    (Path(out) / "public_passed_over.json").write_text(json.dumps(passed_over, indent=1), encoding="utf-8")
    say(f"benchmark: {len(shown)} of {len(rows)} listed questions ready" + (f"; left out, for example {passed_over[0]}" if passed_over else ""))
    if not shown:
        raise BenchError(f"none of the {len(rows)} listed questions could be shown as listed; first reasons: {passed_over[:5]}")
    return shown


def public_items(temp: Path = TEMP, out: Path = OUT, per_half: int | None = None, bundle: Bundle | None = None) -> list[dict]:
    """The 150 benchmark questions: the packed list when there is one, otherwise a new draw, saved with its gold answers."""
    if bundle and bundle.has(BENCH_LIST):
        return listed_items(read_jsonl(bundle.path(BENCH_LIST)), temp, out)
    from huggingface_hub import HfApi, hf_hub_download
    info = HfApi().dataset_info(BENCH, revision=BENCH_COMMIT)
    files = [s.rfilename for s in info.siblings]
    bank_name = CONFIG.get("bench_file") or next((f for f in files if os.path.basename(f) == "qa_bank.json"), None)
    if not bank_name:
        raise BenchError(f"no qa_bank.json in {BENCH}; it holds {files[:20]}")
    get = lambda f: hf_hub_download(BENCH, f, repo_type="dataset", revision=info.sha, cache_dir=str(temp / "hf_bench"))
    bank_path = get(bank_name)
    items = read_bank(json.loads(Path(bank_path).read_text(encoding="utf-8")), CONFIG.get("bench_names"))
    say(f"benchmark: {len(items)} questions on {len({i['doc'] for i in items})} documents, dataset commit {info.sha}")
    shown = {}

    def ok(it):
        f = find_file(it["doc"], files)
        if not f:
            return "its file was not found in the dataset"
        try:
            local = get(f)
            pngs, why = render(local, temp / "bench_pages", stem_of(f), it["page"], CONFIG.get("bench_max_pages", BENCH_MAX_PAGES))
        except Exception as e:  # a broken document must not end the draw
            return f"could not be opened: {type(e).__name__}"
        if not why:
            shown[it["id"]] = dict(source=f, source_sha256=sha256_file(local), pages=[int(re.search(r"_p(\d+)\.png$", p)[1]) for p in pngs], images=pictures(pngs))
        return why

    chosen, passed_over = pick_items(items, ok, per_half or CONFIG.get("bench_per_half", BENCH_PER_HALF))
    if not chosen:
        raise BenchError(f"nothing could be drawn; first reasons: {passed_over[:5]}")
    rows = [bench_row(it, shown[it["id"]], info.sha, sha256_file(bank_path)) for it in chosen]
    path = Path(out) / "public_items.jsonl"
    path.unlink(missing_ok=True)
    for r in rows:
        append(path, {**r, "images": [{k: i[k] for k in ("path", "sha256")} for i in r["images"]]})
    halves = {h: sum(r["half"] == h for r in rows) for h in ("scanned_form", "other")}
    say(f"benchmark draw: {halves}, {len(passed_over)} documents passed over")
    (Path(out) / "public_passed_over.json").write_text(json.dumps(passed_over, indent=1), encoding="utf-8")
    return rows


# ---------------------------------------------------------------- the model

def text_pieces(ids: list[int], decode) -> list[str]:
    """The text each token adds. Joined, the pieces are exactly decode(ids). A token that only starts a letter adds ''."""
    out, done = [], ""
    for i in range(len(ids)):
        text = decode(ids[:i + 1])
        if (text.endswith("\ufffd") and i + 1 < len(ids)) or not text.startswith(done):
            out.append("")
            continue
        out.append(text[len(done):])
        done = text
    if "".join(out) != decode(ids):  # never expected; the reader of the cache then uses the lowest value of the answer
        return [decode([i]) for i in ids]
    return out


class Patram:
    """The model in one precision. ask() returns the text, one log-probability per token, seconds and peak memory."""

    def __init__(self, mode: str):
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
        self.torch, self.mode = torch, mode
        cards = [torch.cuda.get_device_properties(i) for i in range(torch.cuda.device_count())]
        say("cards:", [(c.name, round(c.total_memory / 2**30, 1)) for c in cards])
        folder = on_this_disk(local_weights()) or snapshot_download(MODEL, revision=REVISION, ignore_patterns=["examples/*", "vllm_patch/*"])
        os.environ.pop("HF_TOKEN", None)  # the model's own code runs next and has no need of it
        kw = dict(trust_remote_code=True, torch_dtype=torch.float16, low_cpu_mem_usage=True)
        if mode == "fp16-2gpu":
            if len(cards) >= 2:
                kw.update(device_map="auto", max_memory={0: "8GiB", 1: "14GiB"})
            elif cards and cards[0].total_memory > 20 * 2**30:
                kw.update(device_map={"": 0})
            else:
                raise Stop("16-bit reading needs two T4 cards (accelerator: GPU T4 x2)")
        elif mode == "nf4-1gpu":
            if not cards:
                raise Stop("no graphics card")
            kw.update(device_map={"": 0}, quantization_config=BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=torch.float16, llm_int8_skip_modules=NEVER_QUANTISE))
        else:
            raise Stop(f"unknown mode {mode}")
        t = time.time()
        self.processor = AutoProcessor.from_pretrained(folder, trust_remote_code=True)
        self.model = AutoModelForImageTextToText.from_pretrained(folder, **kw).eval()
        self.load_seconds = round(time.time() - t, 1)
        self.check_layers()
        names = sorted({c.name for c in (cards[:1] if mode == "nf4-1gpu" else cards)})
        self.device = " + ".join(names) + (f" x{len(cards)}" if mode != "nf4-1gpu" and len(cards) > 1 else "")
        eos = self.model.generation_config.eos_token_id
        self.eos = set(eos if isinstance(eos, list) else [eos]) | {self.processor.tokenizer.eos_token_id}
        self.max_crops = getattr(self.processor.image_processor, "max_crops", None)
        say(f"loaded in {self.load_seconds} s, {mode}, max_crops {self.max_crops}, device map {self.placement()}")

    def placement(self):
        m = getattr(self.model, "hf_device_map", {}) or {}
        return {str(d): sum(str(v) == str(d) for v in m.values()) for d in sorted({str(v) for v in m.values()})}

    def check_layers(self):
        """In 4 bits the picture side and the output head must still be ordinary float layers."""
        small = [n for n, m in self.model.named_modules() if type(m).__name__ == "Linear4bit"]
        wrong = [n for n in small if any(part in n.split(".") for part in NEVER_QUANTISE)]
        eyes = [p for n, p in self.model.named_parameters() if "patch_embedding" in n]
        if not eyes or not all(p.is_floating_point() for p in eyes):
            raise Stop("the picture input layer is missing or quantised")
        if wrong:
            raise Stop(f"these layers must not be quantised: {wrong[:5]}")
        if (self.mode == "nf4-1gpu") != bool(small):
            raise Stop(f"{len(small)} layers are in 4 bits in mode {self.mode}")
        if "cpu" in self.placement() or "disk" in self.placement():
            raise Stop(f"part of the model is not on a graphics card: {self.placement()}")

    def ask(self, files: list[str], prompt, max_crops: int | None = None) -> dict:
        from PIL import Image
        from transformers import LogitsProcessor, LogitsProcessorList
        torch, tok = self.torch, self.processor.tokenizer
        seen = []

        class Keep(LogitsProcessor):  # greedy takes the best token, so its log-probability is all we need to keep
            def __call__(self, input_ids, scores):
                best = torch.log_softmax(scores[0].float(), dim=-1).max(dim=-1)
                seen.append(torch.stack([best.indices.double(), best.values.double()]))
                return scores

        if self.max_crops:
            self.processor.image_processor.max_crops = max_crops or self.max_crops
        for i in range(torch.cuda.device_count()):
            torch.cuda.reset_peak_memory_stats(i)
        start = time.perf_counter()
        images = [Image.open(f).convert("RGB") for f in files]
        turn = [{"role": "user", "content": [{"type": "image"}] * len(images) + [{"type": "text", "text": prompt.text}]}]
        text = tok.apply_chat_template(turn, tokenize=False, add_generation_prompt=True)
        x = self.processor(text=text, images=images, return_tensors="pt").to("cuda:0")
        n = x["input_ids"].shape[1]
        with torch.inference_mode():
            y = self.model.generate(**x, max_new_tokens=prompt.max_new_tokens, do_sample=False, num_beams=1, temperature=None,
                                    top_p=None, top_k=None, repetition_penalty=1.0, use_cache=True,
                                    pad_token_id=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id,
                                    logits_processor=LogitsProcessorList([Keep()]))
        ids = y[0, n:].tolist()
        kept = torch.stack([s.cpu() for s in seen]).tolist() if seen else []
        seconds = time.perf_counter() - start
        peaks = [torch.cuda.max_memory_allocated(i) / 1e9 for i in range(torch.cuda.device_count())]
        logprobs = [lp for _, lp in kept]
        same = [int(i) for i, _ in kept] == ids
        ended = bool(ids) and ids[-1] in self.eos
        while ids and ids[-1] in self.eos:
            ids.pop()
        decode = lambda part: tok.decode(part, skip_special_tokens=True, clean_up_tokenization_spaces=False)
        good = same and all(math.isfinite(v) for v in logprobs)
        return dict(raw_text=decode(ids), tokens=[[p, round(v, 5)] for p, v in zip(text_pieces(ids, decode), logprobs)] if good else None,
                    truncated=not ended, seconds=round(seconds, 2), peak_mem_gb=round(sum(peaks), 2),
                    prompt_tokens=n, new_tokens=y.shape[1] - n, peak_per_card=[round(p, 2) for p in peaks],
                    max_crops=max_crops or self.max_crops)

    def is_out_of_memory(self, e: Exception) -> bool:
        return isinstance(e, self.torch.cuda.OutOfMemoryError) or "out of memory" in str(e).lower()

    def free(self):
        gc.collect()
        self.torch.cuda.empty_cache()


# ---------------------------------------------------------------- running calls

class Clock:
    """Stops before the session does. The next call is assumed to take as long as the slowest recent one."""

    def __init__(self, minutes: float, reserve_s: float = 240, now=time.time):
        self.now, self.end = now, now() + minutes * 60 - reserve_s
        self.recent: dict[str, list[float]] = {}

    def done(self, reading: str, seconds: float):
        self.recent.setdefault(reading, []).append(seconds)
        self.recent[reading] = self.recent[reading][-30:]

    def room_for(self, reading: str) -> bool:
        return self.now() + 1.2 * max(self.recent.get(reading, [120.0])) < self.end


def key_of(row: dict) -> tuple:
    return (row["doc_id"], row["reading"], row["variant"], row["prompt_sha256"], tuple(i["sha256"] for i in row["images"]),
            row["revision"], row["precision"])


def cache_line(call: dict, ans: dict, precision: str, device: str) -> dict:
    """One line exactly as the build contract, section 5, writes it."""
    p = call["prompt"]
    return dict(run=call["run"], doc_id=call["doc_id"], reading=call["reading"], variant=call["variant"],
                images=[{"path": i["path"], "sha256": i["sha256"]} for i in call["images"]],
                prompt_id=p.prompt_id, prompt_sha256=p.sha256, raw_text=ans["raw_text"], tokens=ans["tokens"],
                truncated=ans["truncated"], seconds=ans["seconds"], peak_mem_gb=ans["peak_mem_gb"],
                model=MODEL, revision=REVISION, precision=precision, device=device, source="kaggle")


def earlier_lines(run: str, out: Path, extra: list[str]) -> list[dict]:
    """Answers from this folder and from attached earlier outputs, without repeats."""
    rows, seen = [], set()
    for path in [out / "cache" / f"{run}.jsonl"] + [Path(p) for p in extra if os.path.basename(p) == f"{run}.jsonl"]:
        for r in read_jsonl(path):
            if r.get("source") == "kaggle" and key_of(r) not in seen:
                seen.add(key_of(r))
                rows.append(r)
    return rows


def run_calls(reader, calls: list[dict], precision: str, clock: Clock, out: Path, extra: list[str] = ()) -> dict:
    """Ask every call that has no answer yet. Returns counts; answers go to disk as they come."""
    report = dict(total=len(calls), already=0, done=0, failed=0, left=0, stopped_for_time=False)
    if not calls:
        return report
    run = calls[0]["run"]
    path = out / "cache" / f"{run}.jsonl"
    old = earlier_lines(run, out, list(extra))
    write_lines(path, old)
    have, in_a_row = {key_of(r) for r in old}, 0
    for n, call in enumerate(calls):
        k = (call["doc_id"], call["reading"], call["variant"], call["prompt"].sha256, tuple(i["sha256"] for i in call["images"]),
             REVISION, precision)
        if k in have:
            report["already"] += 1
            continue
        if not clock.room_for(call["reading"]):
            report.update(left=len(calls) - n, stopped_for_time=True)
            say(f"{run}: time is up, {report['left']} calls not reached")
            break
        ans, error = None, None
        for crops in (None, 16, 12):  # after a memory error, show the pages a little smaller and write that down
            try:
                ans = reader.ask([i["file"] for i in call["images"]], call["prompt"], crops)
                break
            except Exception as e:
                error = f"{type(e).__name__}: {str(e)[:300]}"
                oom = reader.is_out_of_memory(e)
                if not oom:
                    traceback.print_exc()
                del e
                reader.free()
                if not oom:
                    break
        if ans is None:
            report["failed"] += 1
            in_a_row += 1
            append(out / "failures.jsonl", dict(run=run, doc_id=call["doc_id"], reading=call["reading"], variant=call["variant"], error=error))
            say(f"{run} {call['doc_id']} {call['reading']}: FAILED {error}")
            if in_a_row >= 5:
                raise Stop(f"five calls in a row failed; the last error was {error}")
            continue
        in_a_row = 0
        append(path, cache_line(call, ans, precision, reader.device))
        append(out / "calls.jsonl", dict(run=run, doc_id=call["doc_id"], reading=call["reading"], variant=call["variant"],
                                         **{f: ans[f] for f in ("prompt_tokens", "new_tokens", "seconds", "peak_per_card", "max_crops", "truncated")}))
        clock.done(call["reading"], ans["seconds"])
        report["done"] += 1
        low = min((v for _, v in ans["tokens"]), default=0) if ans["tokens"] else None
        say(f"{run} {n + 1}/{len(calls)} {call['doc_id']} {call['variant']} {call['reading']}: {ans['new_tokens']} tokens, "
            f"{ans['seconds']} s, {ans['peak_mem_gb']} GB, lowest log-prob {low}{', CUT OFF' if ans['truncated'] else ''}")
    return report


def smoke_test(reader, mode: str, bundle: Bundle, prompts, out: Path) -> dict:
    """One known page. Checks that the picture is really read and that every token has a usable probability."""
    doc = next(d for d in bundle.json("data/docset.json") if d["doc_id"] == SMOKE_DOC)
    if doc["set"] != "dev":
        raise Stop("the smoke test page must be a development page")
    ans = reader.ask([bundle.path(doc["images"][0])], prompts.PROMPTS["A"])
    (out / f"smoke_{mode}.json").write_text(json.dumps(ans, ensure_ascii=False, indent=1), encoding="utf-8")
    say("smoke test answer:\n" + ans["raw_text"][:1500])
    problems = [f"did not find {p!r} in the answer" for p in SMOKE_MUST_READ if not re.search(p, ans["raw_text"])]
    if not ans["tokens"]:
        problems.append("no usable token probabilities")
    else:
        if "".join(t for t, _ in ans["tokens"]) != ans["raw_text"]:
            problems.append("the tokens do not spell the answer")
        if max(v for _, v in ans["tokens"]) > 1e-3:
            problems.append("a log-probability above zero")
    if ans["truncated"]:
        problems.append("the answer was cut off")
    if ans["seconds"] > 300:
        problems.append(f"one page took {ans['seconds']} s")
    if problems:
        raise Stop(f"smoke test failed in {mode}: " + "; ".join(problems))
    say(f"smoke test passed in {mode}: {ans['seconds']} s, {ans['peak_mem_gb']} GB")
    return dict(seconds=ans["seconds"], peak_mem_gb=ans["peak_mem_gb"], prompt_tokens=ans["prompt_tokens"], new_tokens=ans["new_tokens"])


def worker(mode: str, jobs: list[str], minutes: float, out: Path, input_root: str, share: tuple[int, int] = (0, 1)) -> None:
    """One precision in its own process, so the memory is fully given back afterwards. With a share, out is the card's own folder."""
    clock = Clock(minutes)
    bundle = Bundle(input_root)
    prompts = load_module(bundle.path("rokpatra/prompts.py"), "rokpatra_prompts")
    extra = glob.glob(f"{input_root}/**/patram_*.jsonl", recursive=True)
    temp = TEMP
    if share[1] > 1:
        extra += glob.glob(f"{out.parent}/cache/patram_*.jsonl")  # what an earlier start in this folder has already read
        temp = TEMP / out.name
    report = {"mode": mode, "jobs": {}}
    path = out / f"report_{mode}.json"
    save = lambda: path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    reader = Patram(mode)
    (out / "loaded").touch()  # one_per_card waits for this
    report.update(device=reader.device, load_seconds=reader.load_seconds, smoke=smoke_test(reader, mode, bundle, prompts, out))
    save()
    for job in jobs:
        try:
            calls = make_calls(job, bundle, prompts, temp, out, share)
        except BenchError as e:  # the benchmark is extra; our own documents must not suffer from it
            report["jobs"][job] = dict(error=str(e))
            say(f"{job}: SKIPPED, {e}")
            save()
            continue
        if not calls:
            report["jobs"][job] = dict(error="nothing to read: no such documents in the bundle")
            say(f"{job}: nothing to read")
        else:
            say(f"{job}: {len(calls)} calls")
            report["jobs"][job] = run_calls(reader, calls, MODES[mode], clock, out, extra)
            if job.startswith("public") and bundle.has(BENCH_LIST):
                report["jobs"][job]["left_out"] = len(json.loads((out / "public_passed_over.json").read_text(encoding="utf-8")))
        save()


# ---------------------------------------------------------------- one process per card

def cards() -> list[str]:
    """The graphics cards we may use, by the names CUDA_VISIBLE_DEVICES knows. Asked in a helper, so this process stays off the cards."""
    if os.environ.get("CUDA_VISIBLE_DEVICES"):
        return os.environ["CUDA_VISIBLE_DEVICES"].split(",")
    r = subprocess.run([sys.executable, "-c", "import torch; print(torch.cuda.device_count())"], capture_output=True, text=True)
    return [str(i) for i in range(int(r.stdout))] if r.returncode == 0 and r.stdout.strip().isdigit() else ["0"]


def one_per_card(cmd: list[str], env: dict, out: Path, ids: list[str], end: float) -> dict[str, int]:
    """A 4-bit model needs one card, so each card gets a process that reads its own share into its own folder, card0, card1.
    The computer's memory holds one model on its way to a card, not two: the next process starts when the one before has
    loaded, or has ended. If one breaks, the other goes on. Returns {name: exit code}."""
    running = {}
    for k, card in enumerate(ids):
        home = out / f"card{k}"
        home.mkdir(parents=True, exist_ok=True)
        (home / "loaded").unlink(missing_ok=True)
        p = running[home.name] = subprocess.Popen(
            [*cmd, "--share", f"{k}/{len(ids)}", "--out", str(home), "--budget-min", f"{(end - time.time()) / 60:.1f}"],
            env=dict(env, CUDA_VISIBLE_DEVICES=card, RUN_PATRAM_CARD=f"card {k}: "))
        while p.poll() is None and not (home / "loaded").exists():
            time.sleep(0.2)
    return {name: p.wait() for name, p in running.items()}


def join_cards(out: Path) -> None:
    """Puts the files of the cards together: no line lost, none twice. Also run at the start, for the folders of a killed run."""
    homes = sorted(p for p in out.glob("card[0-9]*") if p.is_dir())
    for name in sorted({p.stem for h in homes for p in h.glob("cache/patram_*.jsonl")}):
        write_lines(out / "cache" / f"{name}.jsonl", earlier_lines(name, out, [str(h / "cache" / f"{name}.jsonl") for h in homes]))
    for h in homes:
        for name in ("calls.jsonl", "failures.jsonl"):
            for row in read_jsonl(h / name):
                append(out / name, {**row, "card": h.name})
        for p in h.glob("public_*.json*"):  # the same draw on every card
            shutil.copyfile(p, out / p.name)
        for p in [*h.glob("smoke_*.json"), *h.glob("report_*.json")]:
            shutil.copyfile(p, out / f"{p.stem}_{h.name}.json")
        shutil.rmtree(h)  # its lines are in the joined files now


# ---------------------------------------------------------------- the kernel

def hf_token() -> str | None:
    """From the environment, a Kaggle secret, or a one-line file in a private dataset. The value is never printed."""
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    try:
        from kaggle_secrets import UserSecretsClient
        value = UserSecretsClient().get_secret("HF_TOKEN")
        if value:
            return value.strip()
    except Exception as e:
        say(f"no Kaggle secret HF_TOKEN ({type(e).__name__}); looking for a private file")
    for p in glob.glob(f"{INPUT}/**/hf_token.txt", recursive=True):
        return Path(p).read_text(encoding="utf-8").strip() or None
    return None


def local_weights(input_root: str = INPUT) -> str | None:
    """A folder with the model files, mounted from the private kernel rokpatra-weights. Then no token is needed."""
    for p in sorted(glob.glob(f"{input_root}/**/model.safetensors.index.json", recursive=True)):
        folder = Path(p).parent
        if (folder / "config.json").exists() and len(list(folder.glob("model-*.safetensors"))) == 3:
            return str(folder)
    return None


def on_this_disk(folder: str | None, temp: Path = TEMP) -> str | None:
    """Copies the mounted model files to the session's own disk, once. Loading maps the files into memory and jumps around in
    them; straight from /kaggle/input that took over half an hour, a copy takes about a minute and then loads in seconds."""
    if not folder or not ON_KAGGLE:
        return folder
    files, to, start = [f for f in Path(folder).iterdir() if f.is_file()], temp / "patram15", time.time()
    todo = [f for f in files if not (to / f.name).exists() or (to / f.name).stat().st_size != f.stat().st_size]
    if todo:
        if shutil.disk_usage(temp.parent).free < sum(f.stat().st_size for f in todo) + 2e9:
            say("not enough room for a copy of the model files; reading them where they are, which is slow")
            return folder
        to.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda f: shutil.copyfile(f, to / f.name), todo))
        say(f"model files copied to this disk in {time.time() - start:.0f} s")
    return str(to)


def own_path(input_root: str) -> str:
    """This script on disk. Kaggle may run it without a file name; the bundle holds the same script."""
    here = globals().get("__file__")
    if here and os.path.isfile(here):
        return here
    return Bundle(input_root).path("kaggle/run_patram.py")


def compare_precisions(out: Path) -> dict | None:
    a = {(r["doc_id"], r["reading"]): r for r in read_jsonl(out / "cache/patram_dev_fp16.jsonl")}
    b = {(r["doc_id"], r["reading"]): r for r in read_jsonl(out / "cache/patram_dev_nf4.jsonl")}
    both = sorted(set(a) & set(b))
    if not both:
        return None
    mean = lambda rows, f: round(sum(rows[k][f] for k in both) / len(both), 2)
    return dict(calls=len(both), same_text=sum(a[k]["raw_text"] == b[k]["raw_text"] for k in both),
                seconds_fp16=mean(a, "seconds"), seconds_nf4=mean(b, "seconds"),
                peak_gb_fp16=max(a[k]["peak_mem_gb"] for k in both), peak_gb_nf4=max(b[k]["peak_mem_gb"] for k in both))


def versions() -> dict:
    from importlib.metadata import PackageNotFoundError, version
    out = {"python": sys.version.split()[0]}
    for p in ("torch", "torchvision", "transformers", "accelerate", "bitsandbytes", "huggingface_hub", "tokenizers", "pillow", "numpy", "pypdfium2"):
        try:
            out[p] = version(p)
        except PackageNotFoundError:
            out[p] = None
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", default="", choices=["", *MODES])
    ap.add_argument("--share", default=CONFIG.get("share", "0/1"), help="k/n: with --worker, every n-th document from the k-th on")
    ap.add_argument("--jobs", default=",".join(CONFIG.get("jobs", JOBS)))
    ap.add_argument("--budget-min", type=float, default=CONFIG.get("budget_min", BUDGET_MIN))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--input", default=INPUT)
    a, _ = ap.parse_known_args(argv)  # Kaggle may add arguments of its own
    out, jobs = Path(a.out), [j for j in a.jobs.split(",") if j]
    out.mkdir(parents=True, exist_ok=True)
    if set(jobs) - set(KNOWN_JOBS):
        raise Stop(f"unknown jobs: {sorted(set(jobs) - set(KNOWN_JOBS))}")
    if a.worker:
        return worker(a.worker, jobs, a.budget_min, out, a.input, tuple(map(int, a.share.split("/"))))

    started = time.time()
    if ON_KAGGLE:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *REQUIREMENTS])
        if r.returncode:
            raise Stop("the Python packages could not be installed (is the internet switched on?)")
    bundle = Bundle(a.input)
    for rel in bundle.files:  # every page is checked before any reading time is spent
        bundle.path(rel)
    say(f"bundle ok: {len(bundle.files)} files")
    env = dict(os.environ, RUN_PATRAM_CONFIG=json.dumps(CONFIG), TOKENIZERS_PARALLELISM="false", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
    weights = local_weights(a.input)
    if weights:
        say(f"model files mounted at {weights}, no token needed")
    else:
        token = hf_token()
        if not token:
            raise Stop("no mounted model files and no Hugging Face token: see kaggle/README.md")
        env["HF_TOKEN"] = token
        say("Hugging Face token found")
    join_cards(out)
    stages = [(mode, [j for j in jobs if j.endswith("_4bit") == (mode == "nf4-1gpu")]) for mode in MODES]
    codes = {}
    for mode, its_jobs in stages:
        left = a.budget_min - (time.time() - started) / 60
        if not its_jobs:
            continue
        if left < 15:
            say(f"{mode}: not started, {left:.0f} minutes left")
            codes[mode] = "no time"
            continue
        cmd = [sys.executable, own_path(a.input), "--worker", mode, "--jobs", ",".join(its_jobs), "--input", a.input]
        ids = cards() if mode == "nf4-1gpu" else []
        if len(ids) > 1:
            codes.update({f"{mode}_{name}": c for name, c in one_per_card(cmd, env, out, ids, time.time() + left * 60).items()})
            join_cards(out)
        else:
            codes[mode] = subprocess.run([*cmd, "--share", a.share, "--budget-min", f"{left:.1f}", "--out", str(out)], env=env).returncode
        say(f"{mode}: finished with codes {codes}")
        if any(codes.values()):
            break  # a failed smoke test or five failures in a row: do not spend more of the session
    reports = {p.stem.removeprefix("report_"): json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob("report_*.json"))}
    summary = dict(model=MODEL, revision=REVISION, jobs=jobs, minutes=round((time.time() - started) / 60, 1), exit_codes=codes,
                   reports=reports, dev_fp16_against_nf4=compare_precisions(out), versions=versions(),
                   bundle_manifest_sha256=sha256_file(bundle.root / "bundle_manifest.json"))
    summary["complete"] = all(c == 0 for c in codes.values()) and all(
        not any(r.get(k) for k in ("error", "left", "failed", "left_out")) for rep in reports.values() for r in rep["jobs"].values())
    (out / "run_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    say("summary:\n" + json.dumps(summary, indent=1))
    if any(c not in (0, "no time") for c in codes.values()):
        raise Stop(f"a stage failed: {codes}")


if __name__ == "__main__":
    main()
