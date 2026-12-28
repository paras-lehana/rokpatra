"""registry/releases.jsonl: one line for each published registry, so that anybody can see whether the files were changed later.

A line holds the day, the counts, the sha256 of the two registry files and the sha256 of the line before it. Changing an old line
breaks the link of the next one. The chain cannot show that the newest lines were cut off, so keep the last fingerprint somewhere else too.
"""
import hashlib
import json
from collections import Counter

FILES = {"events_sha256": "registry/events.jsonl", "registry_sha256": "registry/registry.json"}
RELEASES = "registry/releases.jsonl"
KEYS = {"date": str, "built_on": str, "covers_until": str, "entries": int, "events": int, "sources": int, "by_status": dict, **dict.fromkeys(FILES, str), "previous": (str, type(None))}


class NoRelease(Exception):
    """A release cannot be made. The message says why."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _lines(base):
    """The bytes of every line, without the line end."""
    path = base / RELEASES
    return [line for line in path.read_bytes().split(b"\n") if line.strip()] if path.exists() else []


def _read(raw):
    """One release with its own fingerprint, or None when the line is not a whole release."""
    try:
        line = json.loads(raw)
        whole = all(isinstance(line[k], kind) for k, kind in KEYS.items()) and all(isinstance(n, int) for n in line["by_status"].values())
    except (ValueError, TypeError, KeyError, RecursionError):
        return None
    return {**{k: line[k] for k in KEYS}, "sha256": sha256(raw)} if whole else None


def releases(base):
    """Every release that can be read, oldest first."""
    return [line for line in map(_read, _lines(base)) if line]


def fingerprints(base):
    """{name: sha256, or None when the file is missing}"""
    return {name: sha256((base / file).read_bytes()) if (base / file).exists() else None for name, file in FILES.items()}


def _breaks(raw_lines):
    """The numbers of the lines that cannot be read or do not follow the line before them."""
    wrong, before = [], None
    for n, raw in enumerate(raw_lines, 1):
        line = _read(raw)
        if not line or line["previous"] != before:
            wrong.append(n)
        before = sha256(raw)
    return wrong


def verify(base):
    """{ok, releases, last, chain_unbroken, files_match, says: [plain sentences]}. ok is None when there is no release to compare with."""
    raw = _lines(base)
    if not raw:
        return {"ok": None, "releases": 0, "last": None, "chain_unbroken": None, "files_match": None,
                "says": ["No release has been made yet, so there is nothing to compare the files with."]}
    wrong, last, says = _breaks(raw), _read(raw[-1]), []
    now = fingerprints(base)
    changed = [FILES[name] for name in FILES if not last or last[name] != now[name]]
    says.append(f"The chain of {len(raw)} release{'s' if len(raw) > 1 else ''} is unbroken." if not wrong else
                f"The chain is broken at line {', '.join(map(str, wrong))} of {RELEASES}. A release was changed, added or taken out after it was made.")
    if not last:
        says.append("The last release cannot be read, so the files cannot be compared with it.")
    elif changed:
        says.append(f"{' and '.join(changed)} {'do' if len(changed) > 1 else 'does'} not match the release of {last['date']}.")
    else:
        says.append(f"The registry files are exactly those of the release of {last['date']}.")
    return {"ok": not wrong and not changed, "releases": len(raw), "last": last, "chain_unbroken": not wrong, "files_match": not changed, "says": says}


def next_line(base, day):
    """The line for the files as they are now."""
    raw = _lines(base)
    if wrong := _breaks(raw):
        raise NoRelease(f"The chain is broken at line {wrong[0]} of {RELEASES}. Mend that first.")
    now = fingerprints(base)
    if None in now.values():
        raise NoRelease("The registry is not built yet.")
    if raw and all(_read(raw[-1])[name] == now[name] for name in FILES):
        raise NoRelease("Nothing has changed since the last release.")
    registry = json.loads((base / FILES["registry_sha256"]).read_text(encoding="utf-8"))
    events = [line for line in (base / FILES["events_sha256"]).read_bytes().split(b"\n") if line.strip()]
    return {"date": day, "built_on": registry["built_on"], "covers_until": registry["covers_until"], "entries": len(registry["entries"]), "events": len(events),
            "sources": registry["sources_count"], "by_status": dict(sorted(Counter(e["status"] for e in registry["entries"]).items())), **now,
            "previous": sha256(raw[-1]) if raw else None}


def add(base, day):
    """Append one release and return it. Earlier lines are never touched."""
    line, path = next_line(base, day), base / RELEASES
    broken_end = path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n")
    with open(path, "ab") as f:
        f.write(b"\n" * bool(broken_end) + json.dumps(line, ensure_ascii=False).encode("utf-8") + b"\n")
    return line
