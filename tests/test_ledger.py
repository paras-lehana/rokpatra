"""The chain of releases, always in a temporary folder. The real registry/releases.jsonl is never opened."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra import ledger  # noqa: E402

ENTRY = {"id": "S.O. 1(E)|2020-01-02", "status": "prohibited"}


def write(base, entries=1, events=2):
    (base / "registry" / "registry.json").write_text(json.dumps({"built_on": "2020-02-01", "covers_until": "2020-01-31", "sources_count": 1, "entries": [ENTRY] * entries}), encoding="utf-8")
    (base / "registry" / "events.jsonl").write_text('{"event_id": "x"}\n' * events, encoding="utf-8")


@pytest.fixture
def base(tmp_path):
    (tmp_path / "registry").mkdir()
    write(tmp_path)
    return tmp_path


@pytest.fixture
def three(base):
    """Three releases."""
    for n in (1, 2, 3):
        write(base, n)
        ledger.add(base, f"2020-02-0{n}")
    return base


def lines(base, new=None):
    path = base / ledger.RELEASES
    if new is not None:
        path.write_bytes(b"\n".join(new) + b"\n")
    return path.read_bytes().splitlines()


def test_nothing_is_claimed_before_the_first_release(base):
    got = ledger.verify(base)
    assert got["ok"] is got["chain_unbroken"] is got["files_match"] is None and "No release has been made yet" in got["says"][0] and ledger.releases(base) == []


def test_a_release_holds_the_counts_and_the_fingerprints(base):
    line = ledger.add(base, "2020-02-01")
    assert (line["entries"], line["events"], line["sources"], line["by_status"], line["previous"]) == (1, 2, 1, {"prohibited": 1}, None)
    assert line["registry_sha256"] == ledger.sha256((base / "registry" / "registry.json").read_bytes())
    got = ledger.verify(base)
    assert got["ok"] is True and got["last"]["date"] == "2020-02-01" and "exactly those of the release of 2020-02-01" in got["says"][1]


def test_each_release_names_the_one_before_it(three):
    got = ledger.releases(three)
    assert [r["previous"] for r in got] == [None, got[0]["sha256"], got[1]["sha256"]] and [r["entries"] for r in got] == [1, 2, 3] and ledger.verify(three)["ok"]


def test_a_changed_file_is_noticed_down_to_one_letter(three):
    path = three / "registry" / "events.jsonl"
    path.write_bytes(path.read_bytes().replace(b"x", b"y", 1))
    got = ledger.verify(three)
    assert got["ok"] is False and got["chain_unbroken"] and not got["files_match"] and got["says"][1] == "registry/events.jsonl does not match the release of 2020-02-03."
    (three / "registry" / "registry.json").unlink()
    assert "do not match" in ledger.verify(three)["says"][1]


@pytest.mark.parametrize("harm, where", [
    (lambda x: [x[0].replace(b'"entries": 1', b'"entries": 9'), x[1], x[2]], "line 2"),      # an old line was changed
    (lambda x: [x[0], x[2]], "line 2"),                                                    # one was taken out
    (lambda x: [x[1], x[2]], "line 1"),                                                    # the first was taken out
    (lambda x: [x[0], x[0], x[1], x[2]], "line 2"),                                        # one was added
    (lambda x: [x[1], x[0], x[2]], "line 1, 2, 3"),
    (lambda x: [x[0], b"{", x[2]], "line 2, 3"),
    (lambda x: [x[0], x[1], b'{"previous": null}'], "line 3"),
    (lambda x: [x[0], x[1], b"[1]"], "line 3"),
    (lambda x: [x[0], x[1], x[2].replace(b'"entries": 3', b'"entries": "3"')], "line 3"),
])
def test_a_changed_chain_is_noticed(three, harm, where):
    lines(three, harm(lines(three)))
    got = ledger.verify(three)
    assert got["ok"] is False and got["chain_unbroken"] is False and f"broken at {where} of" in got["says"][0]
    with pytest.raises(ledger.NoRelease, match="chain is broken"):
        ledger.next_line(three, "2020-03-01")


def test_a_release_is_only_added_never_repeated(three):
    before = (three / ledger.RELEASES).read_bytes()
    with pytest.raises(ledger.NoRelease, match="Nothing has changed"):
        ledger.add(three, "2020-03-01")
    (three / ledger.RELEASES).write_bytes(before.rstrip(b"\n"))                               # an editor took the last line end away
    write(three, 4)
    ledger.add(three, "2020-03-01")
    assert (three / ledger.RELEASES).read_bytes().startswith(before) and ledger.verify(three)["ok"] and len(lines(three)) == 4


def test_without_a_registry_there_is_no_release(base):
    (base / "registry" / "events.jsonl").unlink()
    with pytest.raises(ledger.NoRelease, match="not built yet"):
        ledger.add(base, "2020-02-01")
    assert not (base / ledger.RELEASES).exists()


def test_the_command(base):
    def run(*words):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "release.py"), *words, "--base", str(base)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        return done.returncode, done.stdout

    code, said = run("show", "--date", "2020-02-01")
    assert code == 0 and '"entries": 1' in said and not (base / ledger.RELEASES).exists()
    assert run("verify")[0] == 0 and run("add", "--date", "2020-02-01")[0] == 0 and run("verify")[0] == 0
    assert run("add")[0] == 1
    write(base, 5)
    code, said = run("verify")
    assert code == 1 and "do not match" in said or "does not match" in said
