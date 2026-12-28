"""Make a registry release, or check the files against the last one.

  python scripts/release.py verify          do the files match the last release, and is the chain unbroken? Exit code 1 when not
  python scripts/release.py show            the line that a release made now would add; writes nothing
  python scripts/release.py add             add that line to registry/releases.jsonl
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra import ledger  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=("verify", "show", "add"))
    ap.add_argument("--base", type=Path, default=ROOT, help="folder that holds registry/")
    ap.add_argument("--date", type=date.fromisoformat, default=date.today(), help="day of the release, today if not given")
    a = ap.parse_args(argv)
    if a.do == "verify":
        got = ledger.verify(a.base)
        print("\n".join(got["says"]))
        return 1 if got["ok"] is False else 0
    try:
        line = ledger.add(a.base, a.date.isoformat()) if a.do == "add" else ledger.next_line(a.base, a.date.isoformat())
    except ledger.NoRelease as why:
        print(why)
        return 1
    print(json.dumps(line, ensure_ascii=False, indent=1))
    if a.do == "add":
        print(f"Added to {ledger.RELEASES}.")
    phone, registry = a.base / "app" / "registry.json", a.base / "registry" / "registry.json"
    if phone.exists() and json.loads(phone.read_bytes()) != json.loads(registry.read_bytes()):
        print("The phone app carries another registry. Run: node app/build.mjs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
