"""The OCR baseline on Kaggle (CPU, internet on): Tesseract English on the same page images Patram reads.

One line per document and size in cache/ocr_<set>.jsonl and cache/ocr_x2_<set>.jsonl, same fields as the Patram cache,
reading "ocr". The pages of a document are joined with a form feed. `x2` doubles the image first, because Tesseract is
made for about 300 dpi and our pages are 150; both are saved, and the better one ON THE DEVELOPMENT SET is the baseline.
It also fetches the pages of the public benchmark questions and compares them with the packed list, so a page that looks different on
Kaggle shows here, not in paid-for GPU time.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import glob
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONFIG = json.loads(r'''{}''')  # filled by scripts/pack_kaggle.py
SETS = ["dev", "test_scan", "test_digital", "stress", "stress_dev"]
PSM, SCALES = 3, (1, 2)
INPUT = "/kaggle/input"
OUT = Path("/kaggle/working") if os.path.isdir(INPUT) else Path("kaggle_out")


def runner(input_root: str):
    """run_patram.py from the bundle: it finds and checks the files and draws the benchmark."""
    hits = [p for p in glob.glob(f"{input_root}/**/run_patram.py", recursive=True)]
    if not hits:
        raise SystemExit(f"run_patram.py not found under {input_root}: attach the dataset made by scripts/pack_kaggle.py")
    spec = importlib.util.spec_from_file_location("run_patram", hits[0])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_patram"] = mod
    spec.loader.exec_module(mod)
    return mod


def documents(name: str, bundle) -> list[tuple[str, str, list[str]]]:
    if name.startswith("stress"):
        base = "dev" if name == "stress_dev" else "test_digital"
        if not bundle.has("data/stress_manifest.json"):
            return []
        return [(c["doc_id"], c["variant"], c["images"]) for c in bundle.json("data/stress_manifest.json") if c["base_set"] == base]
    return [(d["doc_id"], "clean", d["images"]) for d in bundle.json("data/docset.json") if d["set"] == name]


def command(scale: int) -> list[str]:
    return ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", str(PSM), "--dpi", str(150 * scale)]


def tesseract(png: str, scale: int) -> str:
    import io
    from PIL import Image
    im = Image.open(png).convert("L")
    if scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    r = subprocess.run(command(scale), input=buf.getvalue(), capture_output=True, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[:300])
    return r.stdout.decode("utf-8", "replace")


def ocr_line(bundle, run: str, doc, scale: int, version: str, read=tesseract) -> dict:
    doc_id, variant, images = doc
    start = time.perf_counter()
    text = "\f".join(read(bundle.path(p), scale).rstrip("\f") for p in images)
    spec = " ".join(command(scale)) + f" ; image x{scale}"
    return dict(run=run, doc_id=doc_id, reading="ocr", variant=variant,
                images=[{"path": p, "sha256": bundle.files[p]["sha256"]} for p in images],
                prompt_id=f"tesseract-eng-psm{PSM}-x{scale}", prompt_sha256=hashlib.sha256(spec.encode()).hexdigest(),
                raw_text=text, tokens=None, truncated=False, seconds=round(time.perf_counter() - start, 2), peak_mem_gb=None,
                model="tesseract-eng", revision=version, precision="cpu", device="cpu", source="kaggle")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", default=",".join(CONFIG.get("sets", SETS)))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--input", default=INPUT)
    a, _ = ap.parse_known_args(argv)
    out = Path(a.out)
    (out / "cache").mkdir(parents=True, exist_ok=True)
    if os.path.isdir("/kaggle"):
        subprocess.run("apt-get update -qq && apt-get install -y -qq tesseract-ocr tesseract-ocr-eng", shell=True, check=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow==13.0.0", "pypdfium2==5.16.1", "huggingface_hub"], check=True)
    version = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    rp = runner(a.input)
    bundle = rp.Bundle(a.input)
    summary = dict(tesseract=version, runs={})
    for name in [s for s in a.sets.split(",") if s]:
        docs = documents(name, bundle)
        for scale in SCALES:
            run = f"ocr_{name}" if scale == 1 else f"ocr_x{scale}_{name}"
            with ThreadPoolExecutor(max(1, os.cpu_count() or 1)) as pool:
                rows = list(pool.map(lambda d: ocr_line(bundle, run, d, scale, version), docs))
            if rows:
                (out / "cache" / f"{run}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            empty = [r["doc_id"] for r in rows if len(r["raw_text"].strip()) < 50]
            summary["runs"][run] = dict(documents=len(rows), nearly_empty=empty, mean_seconds=round(sum(r["seconds"] for r in rows) / len(rows), 2) if rows else None)
            print(run, summary["runs"][run], flush=True)
    if CONFIG.get("draw_benchmark", True):
        try:
            rows = rp.public_items(rp.TEMP, out, bundle=bundle)
            summary["benchmark"] = dict(questions=len(rows), from_the_list=bundle.has(rp.BENCH_LIST),
                                        passed_over=len(json.loads((out / "public_passed_over.json").read_text(encoding="utf-8"))))
        except Exception as e:  # reported, so the GPU run can be given the right names first
            summary["benchmark"] = dict(error=f"{type(e).__name__}: {e}")
        print("benchmark questions:", summary["benchmark"], flush=True)
    (out / "baseline_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    if not any(r["documents"] for r in summary["runs"].values()):
        raise SystemExit("no document was read")


if __name__ == "__main__":
    main()
