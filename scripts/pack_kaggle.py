"""Build the private Kaggle dataset folder and the two push folders. Uploads nothing.

  python scripts/pack_kaggle.py                          # everything, into D:/pharmai-work/kaggle_ds and kaggle_push
  python scripts/pack_kaggle.py --jobs dev               # the Patram kernel reads only the development documents
  python scripts/pack_kaggle.py --jobs witness_4bit      # Patram as second reader of the registry; only then the gazette PDFs go along
  python scripts/pack_kaggle.py --sets stress            # the OCR kernel reads only the damaged test pages
  python scripts/pack_kaggle.py --resume                 # also pack cache/patram_*.jsonl, so finished calls are skipped

Packed: docset, page images, stress images and manifest, the rokpatra package, both kernel scripts, and the public benchmark questions
of data/public_items.jsonl without their answers (as data/public_questions.jsonl).
Never packed: gold answers, labels, notes, .env files, and PDFs unless the witness job is asked for (public gazettes, drawn on Kaggle).
The folder is refused if anything in it looks like a key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET = re.compile(rb"hf_[A-Za-z0-9]{20,}|KGAT_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")
FORBIDDEN = ("gold", "labels", ".env", "hf_token")
KERNELS = {"patram": "run_patram.py", "baselines": "run_baselines.py"}
QUESTION_FIELDS = ("doc_id", "item_id", "half", "tags", "question", "response_format", "source", "source_sha256", "pages", "images",
                   "dataset", "dataset_commit", "seed")  # what the reader needs. The benchmark's own answers stay here


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(root: Path, resume: bool, jobs=()) -> dict[str, Path]:
    """Bundle path -> file on this PC. Fails when a listed image is missing or a stress image has changed."""
    rels = ["data/docset.json"]
    for d in json.loads((root / "data/docset.json").read_text(encoding="utf-8")):
        rels += d["images"]
    registry = root / "data/registry_docs.json"
    if registry.exists():
        rels.append("data/registry_docs.json")
        for d in json.loads(registry.read_text(encoding="utf-8")):
            rels += d["images"]
    stress = root / "data/stress_manifest.json"
    if stress.exists():
        rels.append("data/stress_manifest.json")
        for c in json.loads(stress.read_text(encoding="utf-8")):
            for p, want in zip(c["images"], c["image_sha256"]):
                if sha(root / p) != want:
                    raise SystemExit(f"{p} differs from the stress manifest: run scripts/make_stress.py again")
                rels.append(p)
    if {"witness", "witness_4bit"} & set(jobs):
        rels.append("data/witness_docs.json")
        rels += [d["src"] for d in json.loads((root / "data/witness_docs.json").read_text(encoding="utf-8"))["docs"]]
    rels += [f"rokpatra/{p.name}" for p in sorted((root / "rokpatra").glob("*.py"))]
    rels += [f"kaggle/{f}" for f in KERNELS.values()]
    files = {r: root / r for r in dict.fromkeys(rels)}
    if resume:
        files.update({f"cache_in/{p.name}": p for p in sorted((root / "cache").glob("patram_*.jsonl"))})
    missing = [r for r, p in files.items() if not p.is_file()]
    if missing:
        raise SystemExit(f"missing files: {missing[:10]}")
    return files


def questions(root: Path) -> str:
    """The benchmark items as they may leave this PC: a fixed list of fields, so that no answer can slip along."""
    path = root / "data/public_items.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    if any(not r.get("response_format") for r in rows):
        raise SystemExit("data/public_items.jsonl has questions without their answer format")
    return "".join(json.dumps({k: r[k] for k in QUESTION_FIELDS}, ensure_ascii=False) + "\n" for r in rows)


def refuse_secrets(files: dict[str, Path]) -> None:
    for rel, p in files.items():
        if any(part in rel.lower() for part in FORBIDDEN):
            raise SystemExit(f"{rel} must not be packed")
        if p.suffix != ".png" and SECRET.search(p.read_bytes()):
            raise SystemExit(f"{rel} holds something that looks like a key")


def fresh(folder: Path, marker: str) -> None:
    """Empty a folder this script made before. Anything else in the way is left alone."""
    if folder.exists() and any(folder.iterdir()):
        if not (folder / marker).exists():
            raise SystemExit(f"{folder} is not empty and was not made by this script")
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)


def with_config(source: str, config: dict) -> str:
    line = "CONFIG = json.loads(r'''{}''')"
    if source.count(line) != 1:
        raise SystemExit("the CONFIG line of the kernel script was changed")
    return source.replace(line, f"CONFIG = json.loads(r'''{json.dumps(config)}''')")


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="D:/pharmai-work/kaggle_ds")
    ap.add_argument("--push", default="D:/pharmai-work/kaggle_push")
    ap.add_argument("--jobs", default="", help="comma list for the Patram kernel; empty = all, in the fixed order")
    ap.add_argument("--budget-min", type=float, default=0)
    ap.add_argument("--sets", default="", help="comma list for the OCR kernel")
    ap.add_argument("--share", default="", help="0/2 or 1/2: this kernel reads every second document in 16 bits, a second kernel reads the others")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args(argv)

    files = collect(ROOT, a.resume, a.jobs.split(","))
    refuse_secrets(files)
    out = Path(a.out)
    fresh(out, "bundle_manifest.json")
    for rel, p in files.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, out / rel)
    if text := questions(ROOT):
        made = {"data/public_questions.jsonl": out / "data/public_questions.jsonl"}
        made["data/public_questions.jsonl"].write_text(text, encoding="utf-8", newline="\n")
        refuse_secrets(made)
        files |= made
    listing = {rel: dict(sha256=sha(out / rel), bytes=(out / rel).stat().st_size) for rel in files}
    (out / "bundle_manifest.json").write_text(json.dumps({"files": listing}, indent=1), encoding="utf-8")
    metas = {k: json.loads((ROOT / f"kaggle/kernel-metadata.{k}.json").read_text(encoding="utf-8")) for k in KERNELS}
    ds = metas["patram"]["dataset_sources"][0]
    (out / "dataset-metadata.json").write_text(json.dumps(
        {"title": ds.split("/")[1], "id": ds, "licenses": [{"name": "other"}]}, indent=1), encoding="utf-8")

    configs = {"patram": {}, "baselines": {}}
    if a.jobs:
        configs["patram"]["jobs"] = a.jobs.split(",")
    if a.share:
        configs["patram"]["share"] = a.share
    if a.budget_min:
        configs["patram"]["budget_min"] = a.budget_min
    if a.sets:
        configs["baselines"]["sets"] = a.sets.split(",")
    for k, script in KERNELS.items():
        meta = metas[k]
        slug = re.sub(r"[^a-z0-9]+", "-", meta["title"].lower()).strip("-")
        if meta["id"].split("/")[1] != slug:
            raise SystemExit(f"kernel title and id do not match: {meta['title']!r} gives {slug}")
        if not meta["is_private"] or ds not in meta["dataset_sources"]:
            raise SystemExit(f"kernel-metadata.{k}.json must be private and use {ds}")
        folder = Path(a.push) / k
        fresh(folder, "kernel-metadata.json")
        (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        (folder / script).write_text(with_config((ROOT / "kaggle" / script).read_text(encoding="utf-8"), configs[k]), encoding="utf-8", newline="\n")
    size = sum(v["bytes"] for v in listing.values())
    print(f"dataset folder {out}: {len(listing)} files, {size / 1e6:.1f} MB (nothing was uploaded)")
    print(f"push folders in {a.push}: {', '.join(KERNELS)}; config {configs}")
    return out


if __name__ == "__main__":
    main()
