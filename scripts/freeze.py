"""Freeze what the evaluation depends on: page images, docset, gold answers, benchmark questions, prompts, thresholds and the code that decides.

  python scripts/freeze.py                    write data/hashes.json (once, before the test run)
  python scripts/freeze.py --check            say what has changed since then; exit code 1 when something has
  python scripts/freeze.py --again "reason"   freeze again after a change; the reason and what changed stay in the file

evaluate.py refuses to run when anything differs from data/hashes.json. One exception: a page picture that is not here at all, as in a
copy without the pictures, is only mentioned. Every saved answer carries the hash of the picture it was read from, and that is compared
with the frozen one. The answers themselves come after the freeze: results/summary.json holds the hash of every cache file that was used.
"""
import argparse
import ast
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.score import Paths, load_stress  # noqa: E402

# The code that decides what is accepted and what is right. Project files that these import are added by code_files().
CODE = [f"rokpatra/{m}.py" for m in ("prompts", "parse", "rules", "drugs", "normalise", "gate")] + [f"eval/{m}.py" for m in ("score", "stats", "report")] + ["evaluate.py"]


def sha_bytes(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha_text(path):
    """Text files are hashed with Unix line ends, so a Windows checkout gives the same value."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest() if Path(path).exists() else None


def code_files(root):
    """CODE and every file of rokpatra/, eval/ and scripts/ that it imports, so that a check moved to a new file cannot slip out of the freeze."""
    todo, seen = list(CODE), set()
    while todo:
        rel = todo.pop()
        if rel in seen or not (root / rel).is_file():
            continue
        seen.add(rel)
        for node in ast.walk(ast.parse((root / rel).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                start = ".".join(x for x in (rel.split("/")[0] if node.level else "", node.module or "") if x)
                names = [start, *(f"{start}.{a.name}" for a in node.names)]
            else:
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            todo += [n.replace(".", "/") + ".py" for n in names if n.split(".")[0] in ("rokpatra", "eval", "scripts")]
    return sorted(seen | set(CODE))


def current(paths):
    """The state of the files now."""
    docs = json.loads(paths.docset.read_text(encoding="utf-8"))
    images = {p for d in docs for p in d["images"]} | {p for c in load_stress(paths).values() for p in c["images"]}
    if paths.fixture:
        prompts = {"A": "fixture-prompt-a", "B": "fixture-prompt-b"}
    else:
        from rokpatra.prompts import PROMPTS
        prompts = {k: v.sha256 for k, v in PROMPTS.items()}
    return {"images": {p: sha_bytes(paths.root / p) if (paths.root / p).exists() else None for p in sorted(images)},
            "docset": sha_text(paths.docset), "gold": sha_text(paths.gold), "stress_manifest": sha_text(paths.stress),
            "public_items": sha_text(paths.public),
            "thresholds": sha_text(paths.thresholds), "prompts": prompts,
            # the made-up data test the program while it changes, so there the code is not frozen
            "code": {} if paths.fixture else {p: sha_text(paths.root / p) for p in code_files(paths.root)}}


def known(paths):
    """current(), and for a picture that is not here the hash it was frozen with, if there is one."""
    now = current(paths)
    was = json.loads(paths.hashes.read_text(encoding="utf-8"))["images"] if paths.hashes.exists() else {}
    return {**now, "images": {p: h or was.get(p) for p, h in now["images"].items()}}


def missing_pictures(frozen, now):
    """Pictures that were frozen and are not here now. That is no reason to stop: nothing can have been changed in them."""
    return [p for p, h in now["images"].items() if h is None and frozen.get("images", {}).get(p)]


def about_missing(pictures):
    return f"{len(pictures)} page pictures are not here, for example {pictures[0]}. They could not be compared, but every saved answer names the hash of the picture it was read from" if pictures else ""


def differences(frozen, now):
    """One sentence for everything that is not as it was frozen. Pictures that are only missing are left to missing_pictures()."""
    out = [f"{k} has changed" if now[k] else f"{k} is missing" for k in ("docset", "gold", "stress_manifest", "public_items", "thresholds") if frozen.get(k) != now[k]]
    out += [f"prompt {k} has changed" for k in now["prompts"] if frozen.get("prompts", {}).get(k) != now["prompts"][k]]
    code, code_now = frozen.get("code") or {}, now["code"]
    if code_now and not code:
        out.append("the code was not part of this freeze")
    else:
        out += [f"code {p} " + ("is new" if p not in code else "is missing" if not code_now.get(p) else "has changed")
                for p in sorted(set(code) | set(code_now)) if code.get(p) != code_now.get(p)]
    was, missing = frozen.get("images", {}), set(missing_pictures(frozen, now))
    for p in sorted(set(was) | set(now["images"])):
        if was.get(p) != now["images"].get(p) and p not in missing:
            out.append(f"image {p} " + ("is new" if p not in was else "is no longer in the docset or the stress manifest" if p not in now["images"] else "has changed"))
    return out


def problems(paths):
    """Why evaluate.py must not run, or [] when everything is as frozen."""
    if not paths.hashes.exists():
        return [f"data/{paths.hashes.name} does not exist. Freeze first: python scripts/freeze.py"]
    return differences(json.loads(paths.hashes.read_text(encoding="utf-8")), current(paths))


def write(paths, again=None):
    now, history = current(paths), []
    lacking = [k for k in ("docset", "gold", "public_items", "thresholds") if not now[k]] + [p for d in ("images", "code") for p, h in now[d].items() if not h]
    if lacking:
        raise SystemExit(f"Cannot freeze, missing: {', '.join(lacking[:8])}" + (". The benchmark questions go in place before the freeze: see kaggle/README.md" if "public_items" in lacking else ""))
    if paths.hashes.exists():
        old = json.loads(paths.hashes.read_text(encoding="utf-8"))
        changed = differences(old, now)
        if not changed:
            return "Nothing has changed since the last freeze."
        if not again:
            raise SystemExit("Already frozen, and this has changed since:\n  " + "\n  ".join(changed[:20])
                             + '\nPut it back, or freeze again with a reason: --again "why"')
        history = old.get("history", []) + [{"frozen_at": old["frozen_at"], "replaced_because": again, "changed": changed}]
    now = {"frozen_at": datetime.now().astimezone().isoformat(timespec="seconds"), **now, "history": history}
    paths.hashes.parent.mkdir(parents=True, exist_ok=True)
    paths.hashes.write_text(json.dumps(now, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return f"Frozen {len(now['images'])} images, {len(now['code'])} code files, the docset, gold, benchmark questions, prompts and thresholds in data/{paths.hashes.name}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only compare")
    ap.add_argument("--again", metavar="REASON", help="freeze again after a change")
    ap.add_argument("--fixture", action="store_true", help="work on the made-up test data instead")
    a = ap.parse_args(argv)
    paths = Paths.for_fixture(ROOT) if a.fixture else Paths.real(ROOT)
    if a.check:
        found = problems(paths)
        missing = missing_pictures(json.loads(paths.hashes.read_text(encoding="utf-8")), current(paths)) if paths.hashes.exists() else []
        print("\n".join(found) or "Everything is as it was frozen." + (f"\nRemark: {about_missing(missing)}." if missing else ""))
        return int(bool(found))
    print(write(paths, a.again))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
