"""The test of Shrutam-2 on spoken medicine names: its list, the Kaggle job without the models, and the counting on made-up transcripts."""
import io
import json
import re
import shutil
import sys
import wave
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "kaggle"), str(ROOT / "scripts")]
import run_voice_names as job  # noqa: E402
import score_voice_names as score  # noqa: E402
from rokpatra.readers import ShrutamListener  # noqa: E402
from serve import check_sound  # noqa: E402

LIST = json.loads((ROOT / "data/voice_names.json").read_text(encoding="utf-8"))["sentences"]
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")


# ---------------------------------------------------------------- the list
def test_the_list_is_the_one_that_the_docstring_describes():
    names = [n for s in LIST for n in s["names"]]
    without = [s for s in LIST if not s["names"]]
    assert (len(LIST), len({s["lang"] for s in LIST}), len(LIST) - len(without), len(names), len(set(names)), len(without)) == (72, 10, 66, 106, 51, 6)
    assert "72 sentences in 10 languages, 66 with medicines (106 names, 51 different ones, all in the registry) and 6 with none" in score.__doc__
    assert f"{len(LIST) * 4} files, {len(names) * 4} names said" in score.__doc__
    assert len({s["id"] for s in LIST}) == len({(s["lang"], s["text"]) for s in LIST}) == len(LIST)
    assert all((s["kind"] == "none") == (not s["names"]) for s in LIST) and {s["kind"] for s in LIST} == {"question", "names", "none"}


def test_names_of_one_sentence_stand_together_in_one_order():
    orders = [{i["name"] for i in e["ingredients"]} for e in json.loads((ROOT / "registry/registry.json").read_text(encoding="utf-8"))["entries"]]
    assert [s["id"] for s in LIST if s["names"] and not any(set(s["names"]) <= o for o in orders)] == []


def test_the_older_questions_are_all_in_it():
    older = json.loads((ROOT / "data/voice_questions.json").read_text(encoding="utf-8"))
    mine = {(s["lang"], s["text"]): s["names"] for s in LIST}
    assert all(mine[lang, text] == names for lang, rows in older.items() if lang != "_about" for text, names in rows)


def test_the_job_uses_the_model_as_the_server_does():
    assert job.MODELS["writes"] == f"{ShrutamListener.MODEL}@{ShrutamListener.REVISION}"
    assert job.LANGUAGES.items() <= ShrutamListener.LANGUAGES.items() and {s["lang"] for s in LIST} == set(job.LANGUAGES)
    assert 'f"Transcribe speech to {LANGUAGES[lang]} text."' in (ROOT / "kaggle/run_voice_names.py").read_text(encoding="utf-8")
    assert 'f"Transcribe speech to {self.LANGUAGES[lang]} text."' in (ROOT / "rokpatra/readers.py").read_text(encoding="utf-8")


def test_the_kernel_is_private_and_holds_no_token():
    meta = json.loads((ROOT / "kaggle/kernel-metadata.voice_names.json").read_text(encoding="utf-8"))
    assert meta["is_private"] is True and meta["title"].replace(" ", "-") == meta["id"].split("/")[1] and meta["code_file"] == "run_voice_names.py"
    assert not re.search(r"hf_[A-Za-z0-9]{8}|KAGGLE_KEY", (ROOT / "kaggle/run_voice_names.py").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the sound
def tone(seconds=1.0):
    return 0.1 * np.sin(2 * np.pi * 200 * np.arange(int(job.RATE * seconds)) / job.RATE)


def test_both_copies_carry_the_same_voice_and_the_noise_has_the_strength_that_is_stated():
    copies = job.both_copies(tone(), 7)
    edge = int(job.CONFIG["edge_seconds"] * job.RATE)
    assert len(copies["quiet"]) == len(copies["noisy"]) == job.RATE + 2 * edge
    db = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()))  # noqa: E731
    voice = db(copies["quiet"][edge:-edge])
    assert voice == pytest.approx(job.CONFIG["voice_dbfs"], abs=0.1)
    extra = copies["noisy"] - copies["quiet"]                        # the noise at 15 dB less the noise at 50 dB
    assert voice - db(extra) == pytest.approx(15, abs=0.3) and np.abs(copies["noisy"]).max() < 1
    assert np.array_equal(copies["noisy"], job.both_copies(tone(), 7)["noisy"]) and not np.array_equal(copies["noisy"], job.both_copies(tone(), 8)["noisy"])


def test_every_sentence_comes_once_before_any_comes_in_its_second_voice():
    work = job.plan(LIST, 1)
    first, second = work[:len(LIST)], work[len(LIST):]
    assert len({r["id"] for r, _ in first}) == len(LIST) and [v for _, v in first].count("a") == len(LIST) / 2
    assert {(r["id"], v) for r, v in work} == {(s["id"], v) for s in LIST for v in job.VOICES} and len(second) == len(LIST)
    assert job.plan(LIST, 1) == work != job.plan(LIST, 2)


# ---------------------------------------------------------------- the job without the models
def read(folder):
    return [json.loads(x) for x in (folder / "transcripts.jsonl").read_text(encoding="utf-8").splitlines()], json.loads((folder / "run.json").read_text(encoding="utf-8"))


@needs_node
def test_dry_run_from_the_embedded_list_to_the_counts(tmp_path, monkeypatch, capsys):
    source = (ROOT / "kaggle/run_voice_names.py").read_text(encoding="utf-8")
    assert source.count("__LIST__") == 1                             # the push script replaces it, and Kaggle gets one file
    monkeypatch.setattr(job, "LIST", json.dumps({"sentences": LIST}))
    job.main(["--dry", str(tmp_path), "-f", "something Kaggle adds"])
    lines, run = read(tmp_path)
    assert len(lines) == run["planned"] == run["written"] == 288 and run["complete"] and run["failed"] == 0 and "no person" in run["speech"]
    for r in lines[:20]:
        sound = (tmp_path / r["clip"]).read_bytes()
        check_sound(sound)                                           # what the server demands of a phone
        with wave.open(io.BytesIO(sound)) as w:
            assert w.getnframes() / job.RATE == pytest.approx(r["seconds"], abs=0.01)
    score.main([str(tmp_path), "--json", str(tmp_path / "score.json")])
    result = json.loads((tmp_path / "score.json").read_text(encoding="utf-8"))
    # Every name as it is written in the list comes first, so what is lost later is lost by the speech models and not by the matcher.
    assert result["as_written"] == {"first": 106, "listed": 0, "other": 0, "nothing": 0, "names": 106, "extra": 0, "files": 66}
    assert result["all"]["noisy"]["first"] == 212 and result["mistakes"] == [] and result["missing"] == 0
    assert capsys.readouterr().out.count("DRY RUN") == 1


class Fake:
    """Stands for any part of torch and the two model packages. Notes how it is called."""
    def __init__(self, **parts):
        self.__dict__.update(parts)

    def to(self, card):
        self.card = card
        return self

    def eval(self):
        return self


def test_the_steps_on_kaggle_with_stand_ins_for_the_models(tmp_path, monkeypatch):
    """Runs load_models() as Kaggle would, so that a wrong name in it is not found after an hour in the queue."""
    given, calls = tmp_path / "given", []
    for folder in ("sooktam/src/f5_tts", "shrutam"):
        (given / folder).mkdir(parents=True)
    monkeypatch.setattr(job.glob, "glob", lambda pattern, recursive: [str(given / "voice_lines.json")] if pattern.endswith("voice_lines.json") else [])
    monkeypatch.setattr(job.os.path, "isdir", lambda path: path != "/kaggle/temp")
    copied = []
    monkeypatch.setattr(job.shutil, "copytree", lambda a, b, dirs_exist_ok: copied.append((Path(a).name, b)))
    monkeypatch.setattr(job, "bring", lambda file, folder: "here")
    monkeypatch.setattr("builtins.open", lambda path, *how, real=open, **more: io.StringIO() if str(path).startswith("/tmp/") else real(path, *how, **more))
    listener = Fake(transcribe=lambda path, prompts, tokenizer: calls.append(("hear", path, prompts, tokenizer)) or [" निमेसुलाइड \n"])

    def infer(ref_file, ref_text, gen_text, show_info, speed, seed, tokenizer, cls_language):       # names as in f5_tts/api.py of Sooktam 2
        calls.append(("speak", ref_file, gen_text, speed, tokenizer, cls_language))
        print("the sample's text")
        return tone(1.5), 24000, None
    cuda = Fake(is_available=lambda: True, device_count=lambda: 2, get_device_name=lambda i: "Tesla T4")
    sound = lambda x: Fake(numpy=lambda: x)  # noqa: E731
    modules = dict(soundfile=Fake(), torch=Fake(cuda=cuda, float32="float32", __version__="2", from_numpy=lambda x: x),
                   torchaudio=Fake(functional=Fake(resample=lambda x, old, new: sound(x[:len(x) * new // old]))),
                   f5_tts=Fake(), transformers=Fake(AutoModel=Fake(from_pretrained=lambda path, trust_remote_code, torch_dtype: listener), AutoTokenizer=Fake(from_pretrained=lambda path: "tokens")))
    modules["f5_tts.api"] = Fake(F5TTS=lambda model, ckpt_file, vocab_file, device: Fake(infer=infer))
    for name, fake in modules.items():
        monkeypatch.setitem(sys.modules, name, fake)
    monkeypatch.setattr(sys, "path", list(sys.path))
    speak, hear, facts = job.load_models()
    run = job.run(tmp_path, small(), speak, hear, clock=lambda: 0, more=facts)
    assert copied == [("sooktam", "/tmp/sooktam"), ("shrutam", "/tmp/shrutam")] and listener.card == "cuda:1"
    assert run["complete"] and run["written"] == 16 and run["sample"]["heard"] == "निमेसुलाइड" and run["cards"] == ["Tesla T4"] * 2
    assert calls[0] == ("hear", "/tmp/shrutam/844424930324966-261-f.wav", "Transcribe speech to Hindi text.", "tokens")
    assert {c[1] for c in calls if c[0] == "speak"} == {"/tmp/sooktam/ref.wav", "/tmp/shrutam/844424930324966-261-f.wav"}
    assert {c[3:] for c in calls if c[0] == "speak"} == {(0.95, "cls", "hindi")}


def small(n=4):
    return LIST[:n]


def test_out_of_time_keeps_what_is_there(tmp_path):
    ticks = iter(range(0, 10_000, 20))
    speak, hear, _ = job.pretend(small())
    run = job.run(tmp_path, small(), speak, hear, dict(job.CONFIG, budget_min=3), clock=lambda: next(ticks))
    lines, saved = read(tmp_path)
    assert 0 < len(lines) == run["written"] < run["planned"] and run["stopped"] == "out of time" and saved == run and not run["complete"]


def test_a_failure_is_written_down_and_the_next_sentence_follows(tmp_path):
    speak, hear, _ = job.pretend(small())

    def one_fails(text, *more):
        return np.zeros(100) if text == LIST[1]["text"] else speak(text, *more)
    run = job.run(tmp_path, small(), one_fails, hear, clock=lambda: 0)
    lines, _ = read(tmp_path)
    assert (run["written"], run["failed"], run["stopped"]) == (12, 4, None) and not run["complete"]
    assert {r["failed"] for r in lines if "failed" in r} == {"speaking: ValueError: Sooktam 2 gave no sound"}


def test_five_failures_in_a_row_end_the_run(tmp_path):
    speak, _, _ = job.pretend(LIST)
    run = job.run(tmp_path, LIST, speak, lambda *_: 1 / 0, clock=lambda: 0)
    assert run["stopped"].endswith("failures in a row") and run["failed"] < 8 and run["written"] == 0
    with pytest.raises(SystemExit, match="no transcript"):
        score.score(tmp_path, LIST, match=lambda texts: [[] for _ in texts])


# ---------------------------------------------------------------- the counting
A, B, C = "aceclofenac", "diclofenac", "metformin"


@pytest.mark.parametrize("said, offered, boxes, extra", [
    ([A], [[A, B]], ["first"], 0),
    ([A], [[B, A]], ["listed"], 0),
    ([A], [[C]], ["other"], 0),
    ([A], [], ["nothing"], 0),
    ([], [[C]], [], 1),
    ([A], [["1", "2", "3", "4", "5", A]], ["other"], 0),             # the sixth name opens with a tap: the person does not see it
    ([A, B], [[B, A]], ["nothing", "first"], 0),                     # one list, one tap: it cannot give both names
    ([A, B], [[B, A], [A, B]], ["first", "first"], 0),
    ([A, C], [[B, A], [C]], ["listed", "first"], 0),
    ([A, C], [["x"], ["y"], ["z"]], ["other", "other"], 1),
    ([A], [[A], [C]], ["first"], 1)])
def test_boxes(said, offered, boxes, extra):
    got, left = score.judge(said, [{"names": names} for names in offered])
    assert got == boxes and len(left) == extra


def made_up(folder, heard, rows, **more):
    """What Kaggle would give for these transcripts: {(id, voice, noise): text}"""
    said = {r["id"]: r for r in rows}
    lines = [{**said[i], "voice": v, "noise": n, **({"heard": text} if text is not None else {"failed": "listening: RuntimeError: x"})} for (i, v, n), text in heard.items()]
    (folder / "transcripts.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
    (folder / "run.json").write_text(json.dumps(dict(speech="made by a computer", models=job.MODELS, list_sha256=job.fingerprint(rows), stopped=None, **more)), encoding="utf-8")


@needs_node
def test_made_up_transcripts_through_the_matcher_of_the_phone(tmp_path):
    rows = [r for r in LIST if r["id"] in ("hi-01", "hi-30", "hi-37")]
    assert [r["names"] for r in rows] == [["nimesulide"], ["gliclazide", "metformin"], []]
    made_up(tmp_path, {
        ("hi-01", "a", "quiet"): "क्या निमिसुलाइड की गोली पर रोक है?",         # what Shrutam-2 really wrote in the first small trial
        ("hi-01", "b", "quiet"): "क्या मेटफॉर्मिन की गोली पर रोक है?",
        ("hi-01", "a", "noisy"): "क्या नमी की गोली पर रोक है?",
        ("hi-01", "b", "noisy"): None,
        ("hi-30", "a", "quiet"): "ग्लिपिज़ाइड और मेट फॉर्मिन",
        ("hi-30", "b", "quiet"): "",
        ("hi-37", "a", "quiet"): "बच्चे को दिन में दो बार दवा देनी है",
        ("hi-37", "a", "noisy"): "बच्चे को कैफीन दो बार देनी है"}, rows)
    result = score.score(tmp_path, rows)
    assert result["all"]["quiet"] == {"first": 2, "listed": 1, "other": 1, "nothing": 2, "names": 6, "extra": 0, "files": 4}
    assert result["all"]["noisy"] == {"first": 0, "listed": 0, "other": 0, "nothing": 1, "names": 1, "extra": 0, "files": 1}
    assert [result["without_a_medicine"][n]["extra"] for n in job.NOISES] == [0, 1]
    assert (result["planned"], result["heard"], result["missing"]) == (12, 7, 5) and len(result["mistakes"]) == 5
    text = score.report(result)
    assert "NOT COMPLETE: 5 are missing" in text and "ग्लिपिज़ाइड -> glipizide" in text and "said nimesulide [other]" in text


def test_the_public_words_say_that_no_person_spoke_and_claim_nothing(tmp_path):
    box = dict(first=150, listed=20, other=12, nothing=30, names=212, extra=0, files=132)
    result = dict(languages=10, planned=288, missing=0, all=dict(quiet=box, noisy=dict(box, first=140)))
    en, hi = score.public_words(result)
    assert "computer voice" in en and "No person spoke" in en and "कंप्यूटर की आवाज़" in hi and "किसी इंसान की आवाज़ नहीं थी" in hi
    for words in (en, hi):
        assert all(n in words for n in ("170", "212", "150", "160", "140", "12")) and "—" not in words
        assert not re.search(r"\b(safe|allowed|approved|accurate|first|best)\b|सुरक्षित", words, re.I)
    en, hi = score.public_words(dict(result, missing=9))
    assert "9 of 288 recordings are missing" in en and "288 में से 9 रिकॉर्डिंग" in hi


def test_nothing_is_counted_for_another_list(tmp_path):
    made_up(tmp_path, {("hi-01", "a", "quiet"): "निमेसुलाइड"}, LIST[:3])
    with pytest.raises(SystemExit, match="another list"):
        score.score(tmp_path, LIST)


def test_the_list_is_as_long_as_the_screen_shows():
    assert score.SHOWN == int(re.search(r"const FEW = (\d+);", (ROOT / "app/voicebox.js").read_text(encoding="utf-8"))[1])
    app = (ROOT / "app/app.js").read_text(encoding="utf-8")
    assert "ui.names = [...idx.known].filter(n => !GROUP_NAMES.has(n)).sort()" in app and "[...buildIndex(registry).known].filter(n => !GROUP_NAMES.has(n)).sort()" in score.PHONE
