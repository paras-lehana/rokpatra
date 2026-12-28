"""readers.py with stand-ins for the two models: pictures, memory, cards and the sound file. No model, no network."""
import importlib.util
import io
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from rokpatra import readers  # noqa: E402
from test_read_page import ORDER, StandIn, printed, reader  # noqa: E402

GB = 2**30


def packed(im, **how):
    out = io.BytesIO()
    im.save(out, **how)
    return out.getvalue()


def finished(reader, *pages):
    """The job of the server for these pages."""
    jobs = readers.ReadJobs(reader)
    job = jobs.add(pages, "notice")
    for _ in range(500):
        if jobs.get(job)["state"] not in ("queued", "running"):
            return jobs.get(job)
        time.sleep(0.01)
    raise AssertionError("not finished")


# ---------------------------------------------------------------- pictures
def photo(kind):
    page = printed()
    if kind == "a phone photo with a preview inside":
        return packed(page, format="MPO", save_all=True, append_images=[printed(size=(620, 877))])
    if kind == "16 bits a dot":
        return packed(page.convert("I").point(lambda v: v * 257).convert("I;16"), format="PNG")
    if kind == "black print on a clear ground":
        im = Image.new("RGBA", page.size, (0, 0, 0, 0))
        im.paste((0, 0, 0, 255), mask=page.point(lambda v: 255 - v))
        return packed(im, format="PNG")
    exif = Image.Exif()
    exif[0x0112] = 6
    return packed(page.transpose(Image.Transpose.ROTATE_90), format="JPEG", exif=exif)


@pytest.mark.parametrize("kind", ["a phone photo with a preview inside", "16 bits a dot", "black print on a clear ground", "a photo lying on its side"])
def test_an_uploaded_picture_reaches_the_model_as_a_person_sees_it(kind):
    given, model = [], StandIn(*ORDER)
    ask = model.ask
    model.ask = lambda files, *more: (given.extend(f.getvalue() for f in files), ask(files, *more))[1]
    mine = reader(*ORDER)
    mine.model = model
    got = finished(mine, photo(kind))
    assert got["state"] == "done" and got["fields"]["drugs"]["status"] == "accept" and "message" not in got
    for data in given:
        with Image.open(io.BytesIO(data)) as im:
            low, high = im.convert("RGB").convert("L").getextrema()                 # as run_patram.py opens it
            assert im.size == (1240, 1754) and getattr(im, "n_frames", 1) == 1 and low < 40 and high > 245 and not readers.is_blank(data)
    assert len(given) == 2


def test_an_ordinary_picture_stays_as_it_is():
    for how in ({"format": "PNG"}, {"format": "JPEG"}):
        data = packed(printed(), **how)
        assert readers.for_the_model(data) is data
    with Image.open(io.BytesIO(readers.for_the_model(packed(printed(size=(5200, 3000)), format="PNG")))) as im:
        assert im.size == (2600, 1500)


def test_an_empty_page_is_not_believed_by_the_server():
    got = finished(reader(*ORDER), packed(Image.new("L", (1240, 1754), 250), format="PNG"))
    assert {d["status"] for d in got["fields"].values()} == {"abstain"} and all(d["reasons"][0].startswith("blank_page: ") for d in got["fields"].values())


# ---------------------------------------------------------------- ordinary OCR beside the model
def test_ordinary_ocr_looks_at_the_same_pages_and_can_hold_an_answer_back(monkeypatch):
    page = packed(printed(), format="PNG")
    plain = finished(reader(*ORDER), page)
    monkeypatch.setattr(readers, "ordinary_ocr", lambda pages: {"raw_text": "The following draft of a notification is published. Objections and suggestions may be sent."})
    held = finished(reader(*ORDER), page)
    assert plain["fields"]["action"]["status"] == "accept" and held["fields"]["action"]["status"] == "review"
    assert held["fields"]["action"]["reasons"][0].startswith("ocr_shows_more: ")


def test_tesseract_is_asked_as_in_the_test_and_is_not_needed(monkeypatch):
    page, asked = packed(printed(), format="PNG"), []

    def run(command, input, **more):
        asked.append((command, Image.open(io.BytesIO(input)).size))
        return types.SimpleNamespace(returncode=0, stdout=b"S.O. 1101(E)")
    monkeypatch.setattr(readers.shutil, "which", lambda name: None)
    assert readers.ordinary_ocr([page]) is None
    monkeypatch.setattr(readers.shutil, "which", lambda name: name)
    monkeypatch.setattr(readers.subprocess, "run", run)
    assert readers.ordinary_ocr([page, page]) == {"raw_text": "S.O. 1101(E)\fS.O. 1101(E)"}
    spec = importlib.util.spec_from_file_location("run_baselines", ROOT / "kaggle" / "run_baselines.py"); baselines = importlib.util.module_from_spec(spec); spec.loader.exec_module(baselines)
    size = Image.open(io.BytesIO(page)).size
    assert asked == [(baselines.command(2), (size[0] * 2, size[1] * 2))] * 2


# ---------------------------------------------------------------- memory and cards
def test_a_card_with_little_memory_tries_smaller_pictures_and_says_so():
    page = packed(printed(), format="PNG")
    mine = reader(*ORDER, small_memory=2)
    got = finished(mine, page)
    assert [parts for _, _, parts in mine.model.asked] == [None, 16, 12, None] and mine.model.freed == 4
    assert got["state"] == "done" and "smaller pictures" in got["message"] and got["fields"]["drugs"]["status"] == "accept"
    assert finished(reader(*ORDER, small_memory=3), page) == {"state": "error", "message": "The graphics card has too little memory for these pages. Read fewer pages at once."}


@pytest.mark.parametrize("cards, four_bit, mode", [((15, 15), False, "fp16-2gpu"), ((24,), False, "fp16-2gpu"), ((15,), False, "nf4-1gpu"), ((24,), True, "nf4-1gpu"), ((), False, "nf4-1gpu")])
def test_one_large_card_reads_in_16_bits(monkeypatch, cards, four_bit, mode):
    assert readers.mode_for([gb * GB for gb in cards], four_bit) == mode
    if four_bit:
        return
    cuda = types.SimpleNamespace(device_count=lambda: len(cards), get_device_properties=lambda i: types.SimpleNamespace(total_memory=cards[i] * GB))
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(cuda=cuda))
    runner = types.SimpleNamespace(Patram=lambda mode: ("the model", mode))
    monkeypatch.setattr(readers.importlib.util, "spec_from_file_location", lambda *_: types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=lambda _: None)))
    monkeypatch.setattr(readers.importlib.util, "module_from_spec", lambda _: runner)
    made = readers.PatramReader(ROOT)
    assert (made.mode, made.model) == (mode, ("the model", mode))


# ---------------------------------------------------------------- sound
SOUND = b"RIFF the voice of a person"


@pytest.fixture
def listener(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    made = object.__new__(readers.ShrutamListener)                                  # without its model
    made.tokenizer, made._lock = None, threading.Lock()
    return made


def left(folder):
    return [p for p in folder.rglob("*") if p.is_file() and p.read_bytes()]


def test_the_sound_is_gone_after_listening(listener, tmp_path):
    seen = []

    def transcribe(path, **_):
        seen.append(Path(path).read_bytes())
        return [" nimesulide "]
    listener.model = types.SimpleNamespace(transcribe=transcribe)
    assert listener.hear(SOUND, "hi") == "nimesulide" and seen == [SOUND] and list(tmp_path.iterdir()) == []


def test_the_sound_is_gone_when_the_model_fails_or_keeps_the_file_open(listener, tmp_path):
    listener.model = types.SimpleNamespace(transcribe=lambda path, **_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        listener.hear(SOUND, "hi")
    assert list(tmp_path.iterdir()) == []
    held = []

    def transcribe(path, **_):
        held.append(open(path, "rb"))
        return "nimesulide"
    listener.model = types.SimpleNamespace(transcribe=transcribe)
    assert listener.hear(SOUND, "hi") == "nimesulide" and left(tmp_path) == []       # Windows keeps an empty file until it is closed
    held[0].close()
    listener.clear()
    assert list(tmp_path.iterdir()) == []


def test_a_server_that_was_stopped_leaves_no_sound_for_the_next_one(listener, tmp_path):
    (tmp_path / "rokpatra-sound-old").mkdir()
    (tmp_path / "rokpatra-sound-old" / "question.wav").write_bytes(SOUND)
    (tmp_path / "another-program").mkdir()
    listener.clear()
    assert [p.name for p in tmp_path.iterdir()] == ["another-program"]
