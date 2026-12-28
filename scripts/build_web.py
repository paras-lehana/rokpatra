"""Make a copy of RokPatra for any plain web host: the site at the top, the app, the rooms, the desk, the feeds and the open data.

  python scripts/build_web.py --out <folder> [--address https://example.org/]

The copy holds the same files at the same addresses as `python -m server`, and it also works in a sub-folder of a host. It needs no
server, except for reading new pictures, listening, taking answers at the desk, and asking the API with other questions than its examples.
--address is where the copy will live; the feeds, the site map and the preview of a shared link name it. files.json lists every file with its size and sha256.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra import feeds, ledger  # noqa: E402
from server.app import description  # noqa: E402
from server.files import Files  # noqa: E402
from server.state import State  # noqa: E402

LIST = "files.json"
PLACE = "https://rokpatra.example/"                               # stands in site/ for the address nobody knows before the site has one


def contents(base, address):
    """{path in the copy: file to copy, or bytes to write}"""
    state = State(base)
    out = Files({"": base / "site", **{name: base / name for name in ("app", "ui", "work", "desk")}, "api/docs": base / "server" / "docs"}).all()
    queue = base / "desk" / "queue.json"
    if queue.exists():                                              # the desk shows these pages beside each reading
        for name in {Path(p).name for item in json.loads(queue.read_text(encoding="utf-8"))["items"] for p in item["pages"]}:
            out[f"data/pages/{name}"] = base / "data" / "pages" / name
    for name in ("registry.json", "events.jsonl", "releases.jsonl"):
        if (base / "registry" / name).exists():
            out[f"api/v1/{name}"] = base / "registry" / name
    out["api/v1/registry.csv"] = state.csv()
    # The pages ask here whether a server is behind them. Without these two files the answer was right and each visit left a red 404 line in the console.
    no = json.dumps({"server": False, **{k: v for k, v in state.health().items() if k != "ok"}, "reader": "none", "asr": "none"}).encode("utf-8")
    out["api/v1/health"] = out["api/queue"] = no
    out["api/v1/openapi.json"] = json.dumps(description(state), ensure_ascii=False).encode("utf-8")
    out["feeds/orders.xml"], out["feeds/orders.json"] = feeds.atom(state.registry(), address), feeds.json_feed(state.registry(), address)
    if address:
        for name in ("index.html", "privacy.html", "robots.txt", "sitemap.xml"):
            out[name] = out[name].read_text(encoding="utf-8").replace(PLACE, address)
        # A wrong address can have any depth, so this page starts its links at the root of the host. In a sub-folder they start there.
        out["404.html"] = re.sub(r'(?<=(?:ref|src)=")/', urlsplit(address).path, out["404.html"].read_text(encoding="utf-8"))
    return {name: what.encode("utf-8") if isinstance(what, str) else what for name, what in out.items()}


def clear(folder):
    """Take an earlier copy away, and only that: the files its own list names. Anything else in the folder stops us."""
    if not folder.exists() or not any(folder.iterdir()):
        return
    if not (folder / LIST).exists():
        raise SystemExit(f"{folder} is not empty and does not hold an earlier copy. Choose another folder.")
    mine = {folder / f["path"] for f in json.loads((folder / LIST).read_text(encoding="utf-8"))["files"]} | {folder / LIST}
    if strange := [p for p in folder.rglob("*") if p.is_file() and p not in mine]:
        raise SystemExit(f"{strange[0]} was not made by this script. Move it away first.")
    for path in mine:
        path.unlink(missing_ok=True)
    for path in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
        path.rmdir()


def build(base, folder, address=None):
    """Write the copy and return its list of files."""
    if folder == base or base in folder.parents:
        raise SystemExit("Choose a folder outside the project.")
    files, listed = contents(base, address), []
    clear(folder)
    for name, what in sorted(files.items()):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(what, bytes):
            path.write_bytes(what)
        else:
            shutil.copyfile(what, path)
        data = path.read_bytes()
        listed.append({"path": name, "bytes": len(data), "sha256": ledger.sha256(data)})
    (folder / LIST).write_text(json.dumps({"files": listed}, indent=1), encoding="utf-8")
    return listed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="a new folder, or one that holds an earlier copy")
    ap.add_argument("--address", help="address of the copy, for example https://example.org/rokpatra/")
    a = ap.parse_args(argv)
    if a.address and not a.address.startswith(("https://", "http://")):
        ap.error("--address starts with https://")
    listed = build(ROOT, a.out.resolve(), a.address and a.address.rstrip("/") + "/")
    parts = {}
    for f in listed:
        part = f["path"].split("/")[0] if "/" in f["path"] else "front page"
        parts[part] = parts.get(part, 0) + f["bytes"]
    print("\n".join(f"{size / 1e6:8.2f} MB  {part}" for part, size in sorted(parts.items(), key=lambda x: -x[1])))
    print(f"{sum(parts.values()) / 1e6:8.2f} MB  in {len(listed)} files, in {a.out}")
    if not a.address:
        print(f"No --address was given, so the site map and link previews still name {PLACE}")
    if json.loads((ROOT / "app" / "registry.json").read_bytes()) != json.loads((ROOT / "registry" / "registry.json").read_bytes()):
        print("The app in this copy carries another registry than the open data. Run node app/build.mjs, then this again.")


if __name__ == "__main__":
    main()
