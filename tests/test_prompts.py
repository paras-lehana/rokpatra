"""Prompts, and the model runner around them. No graphics card, no network: the model is played by a stand-in."""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load(rel, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


prompts = load("rokpatra/prompts.py", "prompts_under_test")
rp = load("kaggle/run_patram.py", "run_patram")
rb = load("kaggle/run_baselines.py", "run_baselines")
pk = load("scripts/pack_kaggle.py", "pack_kaggle")

LINE_FIELDS = ["run", "doc_id", "reading", "variant", "images", "prompt_id", "prompt_sha256", "raw_text", "tokens", "truncated",
               "seconds", "peak_mem_gb", "model", "revision", "precision", "device", "source"]


# ---------------------------------------------------------------- prompts

def test_prompt_a_asks_for_every_field_and_action():
    a = prompts.PROMPT_A
    assert a.startswith("Extract the details of this page as JSON that follows exactly this schema. "
                        "Use null for anything the page does not give.")
    for f in prompts.FIELDS:
        assert f'"{f}":' in a
    for act in prompts.ACTIONS:
        assert f'"{act}"' in a and f"{act} =" in a


def test_prompt_b_has_five_parts_in_order():
    numbers = re.findall(r"^(\d)\. ", prompts.PROMPT_B, re.M)
    assert numbers == ["1", "2", "3", "4", "5"] and len(prompts.PROMPT_B_PARTS) == 5
    assert prompts.IDK in prompts.PROMPT_B and prompts.NOT_ON_PAGE in prompts.PROMPT_B


def test_prompts_carry_no_real_number_or_date_that_could_be_echoed():
    for text in (prompts.PROMPT_A, prompts.PROMPT_B):
        numbers = re.findall(r"(?:S\.O\.|G\.S\.R\.)\s*(\d+)", text)
        assert all(int(n) == 0 for n in numbers)
        assert not re.search(r"\b(19|20)\d\d\b", text) and "26A" not in text


def test_hash_is_of_the_exact_text():
    import hashlib
    for r, p in prompts.PROMPTS.items():
        assert p.reading == r and p.sha256 == hashlib.sha256(p.text.encode()).hexdigest()
    q = prompts.public_prompt("B", "Total {amount}?  ")
    assert q.text.endswith("Question: Total {amount}?") and q.sha256 != prompts.public_prompt("B", "Other?").sha256
    assert prompts.public_prompt("A", " What is the date? ").text == "What is the date?"


def test_both_benchmark_readings_carry_the_wanted_format():
    wanted = "Return exactly: page_number=<number>; name=<text>"
    a, b = (prompts.public_prompt(r, "Which page?", wanted) for r in "AB")
    assert a.text == f"Which page?\n\n{wanted}" and b.text.endswith(wanted) and "ANSWER:" in b.text and "Question: Which page?" in b.text
    assert a.sha256 != prompts.public_prompt("A", "Which page?").sha256 and b.sha256 != prompts.public_prompt("B", "Which page?").sha256
    assert (prompts.PROMPT_A_ID, prompts.PROMPT_B_ID) == ("rokpatra-A-v2", "rokpatra-B-v3")                     # the gazette prompts are not touched by this


def test_one_user_turn_images_first():
    turn = prompts.user_turn("read", 2)
    assert [m["role"] for m in turn] == ["user"]
    assert [c["type"] for c in turn[0]["content"]] == ["image", "image", "text"]
    with pytest.raises(ValueError):
        prompts.user_turn("read", 0)


# ---------------------------------------------------------------- tokens

def test_text_pieces_join_to_the_text_even_when_letters_are_split():
    data = "S.O. 1 का.आ. 2".encode()
    ids = list(data)  # one token per byte: Hindi letters arrive in three parts
    decode = lambda part: bytes(part).decode("utf-8", "replace")
    pieces = rp.text_pieces(ids, decode)
    assert len(pieces) == len(ids) and "".join(pieces) == data.decode()
    assert "\ufffd" not in "".join(pieces) and "" in pieces
    assert rp.text_pieces([], decode) == []


# ---------------------------------------------------------------- the runner with a stand-in model

GOOD = '{"notification_no": "G.S.R. 82(E)", "order_date": "2011-02-10", "drugs": [{"text": "Nimesulide"}]}'


class FakeReader:
    device, load_seconds, answer = "fake", 0.0, GOOD

    def __init__(self, mode="fp16-2gpu"):
        self.calls, self.fail_on, self.oom_until = 0, set(), None

    def ask(self, files, prompt, max_crops=None):
        self.calls += 1
        assert all(Path(f).is_file() for f in files)
        if self.calls in self.fail_on:
            raise ValueError("broken")
        if self.oom_until and (max_crops or 24) > self.oom_until:
            raise RuntimeError("CUDA out of memory")
        return dict(raw_text=self.answer, tokens=[[c, -0.01] for c in self.answer], truncated=False, seconds=1.0, peak_mem_gb=1.0,
                    prompt_tokens=10, new_tokens=len(self.answer), peak_per_card=[1.0], max_crops=max_crops or 24)

    def is_out_of_memory(self, e):
        return "out of memory" in str(e)

    def free(self):
        pass


@pytest.fixture()
def bundle_dir(tmp_path):
    """A tiny packed folder, unpacked the way Kaggle might do it (one level deeper than packed)."""
    from PIL import Image
    root = tmp_path / "input" / "rokpatra-work" / "nested"
    docs = [dict(doc_id="GSR-82E-2011", set="dev", images=["data/pages/a_p1.png"]),
            dict(doc_id="D2", set="dev", images=["data/pages/b_p1.png", "data/pages/b_p2.png"]),
            dict(doc_id="T1", set="test_scan", images=["data/pages/c_p1.png"]),
            dict(doc_id="T2", set="test_digital", images=["data/pages/d_p1.png"])]
    files = {}
    for n, rel in enumerate(p for d in docs for p in d["images"]):
        (root / "data/pages").mkdir(parents=True, exist_ok=True)
        Image.new("L", (30, 40), 40 * n).save(root / rel)
        files[rel] = root / rel
    stress = [dict(case_id="T2__blur", doc_id="T2", variant="blur", base_set="test_digital", images=["data/pages/d_p1.png"],
                   image_sha256=[rp.sha256_file(root / "data/pages/d_p1.png")])]
    for rel, obj in (("data/docset.json", docs), ("data/stress_manifest.json", stress)):
        (root / rel).write_text(json.dumps(obj), encoding="utf-8")
        files[rel] = root / rel
    (root / "rokpatra").mkdir()
    (root / "rokpatra/prompts.py").write_bytes((ROOT / "rokpatra/prompts.py").read_bytes())
    files["rokpatra/prompts.py"] = root / "rokpatra/prompts.py"
    listing = {r: dict(sha256=rp.sha256_file(p), bytes=p.stat().st_size) for r, p in files.items()}
    (root / "bundle_manifest.json").write_text(json.dumps({"files": listing}))
    return tmp_path / "input"


def lines(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]


def test_worker_writes_contract_lines_and_resumes(bundle_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "Patram", FakeReader)
    out = tmp_path / "out"
    out.mkdir()
    rp.worker("fp16-2gpu", ["dev", "test_scan", "test_digital", "stress"], 60, out, str(bundle_dir))
    dev = lines(out / "cache/patram_dev_fp16.jsonl")
    assert [(r["doc_id"], r["reading"]) for r in dev] == [("GSR-82E-2011", "A"), ("GSR-82E-2011", "B"), ("D2", "A"), ("D2", "B")]
    assert list(dev[0]) == LINE_FIELDS
    assert dev[2]["images"][1]["path"] == "data/pages/b_p2.png" and set(dev[2]["images"][1]) == {"path", "sha256"}
    assert "".join(t for t, _ in dev[0]["tokens"]) == dev[0]["raw_text"]
    assert lines(out / "cache/patram_stress_fp16.jsonl")[0]["variant"] == "blur"
    report = json.loads((out / "report_fp16-2gpu.json").read_text())
    assert report["jobs"]["dev"]["done"] == 4 and report["smoke"]["seconds"] == 1.0
    # a killed run leaves half a line; the next one drops it and asks only what is missing
    p = out / "cache/patram_dev_fp16.jsonl"
    keep = p.read_text(encoding="utf-8").splitlines()[:3]
    p.write_text("\n".join(keep) + '\n{"run": "patram_dev', encoding="utf-8")
    rp.worker("fp16-2gpu", ["dev"], 60, out, str(bundle_dir))
    assert json.loads((out / "report_fp16-2gpu.json").read_text())["jobs"]["dev"] == dict(
        total=4, already=3, done=1, failed=0, left=0, stopped_for_time=False)
    assert len(lines(p)) == 4


def test_answers_of_an_attached_earlier_run_are_reused(bundle_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "Patram", FakeReader)
    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir(), second.mkdir()
    rp.worker("fp16-2gpu", ["dev"], 60, first, str(bundle_dir))
    (bundle_dir / "earlier").mkdir()
    (bundle_dir / "earlier/patram_dev_fp16.jsonl").write_bytes((first / "cache/patram_dev_fp16.jsonl").read_bytes())
    rp.worker("fp16-2gpu", ["dev"], 60, second, str(bundle_dir))
    assert json.loads((second / "report_fp16-2gpu.json").read_text())["jobs"]["dev"]["already"] == 4


def test_smoke_test_stops_loudly(bundle_dir, tmp_path, monkeypatch, capsys):
    class Blind(FakeReader):
        answer = '{"notification_no": null}'
    monkeypatch.setattr(rp, "Patram", Blind)
    with pytest.raises(SystemExit) as e:
        rp.worker("fp16-2gpu", ["dev"], 60, tmp_path, str(bundle_dir))
    assert e.value.code == 2 and "RUN STOPPED: smoke test failed" in capsys.readouterr().out
    assert not (tmp_path / "cache").exists()


def dev_calls(bundle_dir, tmp_path):
    return rp.make_calls("dev", rp.Bundle(str(bundle_dir)), prompts, tmp_path, tmp_path)


def test_time_budget_stops_cleanly(bundle_dir, tmp_path):
    now = [0.0]
    clock = rp.Clock(minutes=10, reserve_s=0, now=lambda: now[0])
    reader = FakeReader()
    real = reader.ask
    reader.ask = lambda *a: now.__setitem__(0, now[0] + 200) or {**real(*a), "seconds": 200.0}
    r = rp.run_calls(reader, dev_calls(bundle_dir, tmp_path), "fp16", clock, tmp_path)
    assert r["stopped_for_time"] and r["done"] == 2 and r["left"] == 2
    assert len(lines(tmp_path / "cache/patram_dev_fp16.jsonl")) == 2 and now[0] <= 600


def test_memory_error_retries_smaller_and_is_written_down(bundle_dir, tmp_path):
    reader = FakeReader()
    reader.oom_until = 16
    r = rp.run_calls(reader, dev_calls(bundle_dir, tmp_path)[:1], "fp16", rp.Clock(60), tmp_path)
    assert r["done"] == 1 and lines(tmp_path / "calls.jsonl")[0]["max_crops"] == 16


def test_one_failure_goes_on_and_five_in_a_row_stop(bundle_dir, tmp_path):
    reader = FakeReader()
    reader.fail_on = {1}
    calls = dev_calls(bundle_dir, tmp_path)
    r = rp.run_calls(reader, calls, "fp16", rp.Clock(60), tmp_path)
    assert (r["done"], r["failed"]) == (3, 1) and lines(tmp_path / "failures.jsonl")[0]["error"].startswith("ValueError")
    reader.fail_on = set(range(1, 99))
    many = [dict(c, variant=f"v{n}") for n in range(3) for c in calls]
    with pytest.raises(SystemExit):
        rp.run_calls(reader, many, "fp16", rp.Clock(60), tmp_path)


def test_changed_image_is_refused(bundle_dir):
    b = rp.Bundle(str(bundle_dir))
    (b.root / "data/pages/a_p1.png").write_bytes(b"other")
    with pytest.raises(SystemExit):
        b.path("data/pages/a_p1.png")


def test_job_order_and_modes():
    assert rp.JOBS == ["dev", "test_scan", "test_digital", "stress", "public", "dev_4bit"]
    assert rp.REVISION == "02bef1fe7f87ee19288aacca852a7314567e3d96" and rp.NEVER_QUANTISE == ["vision_tower", "adapter", "lm_head"]
    src = (ROOT / "kaggle/run_patram.py").read_text(encoding="utf-8")
    assert "do_sample=False" in src and '"role": "system"' not in src


# ---------------------------------------------------------------- the public benchmark, on made-up banks

def bank(n=400):
    return [dict(question_id=f"q{i}", question=f"What is value {i}?", response_format="Return exactly: v=<text>", answer={"v": str(i)}, document=f"docs/d{i // 2}.pdf",
                 tags=["scanned_form"] if i % 3 == 0 else ["small_text"]) for i in range(n)]


@pytest.mark.parametrize("shape", ["list", "wrapped", "by_id", "by_document", "nested_tags"])
def test_bank_is_read_in_several_shapes(shape):
    rows = bank(12)
    obj = {"list": rows, "wrapped": {"version": 1, "questions": rows},
           "by_id": {r["question_id"]: {k: v for k, v in r.items() if k != "question_id"} for r in rows},
           "by_document": [{"filename": r["document"], "questions": [{k: v for k, v in r.items() if k != "document"}]} for r in rows],
           "nested_tags": [{**{k: v for k, v in r.items() if k != "tags"}, "metadata": {"tags": r["tags"]}} for r in rows]}[shape]
    items = rp.read_bank(obj)
    assert len(items) == 12
    assert {"id": "q3", "question": "What is value 3?", "response_format": "Return exactly: v=<text>", "gold": {"v": "3"}, "gold_dict": {"v": "3"}, "doc": "docs/d1.pdf", "tags": ["scanned_form"], "page": None} in items


def test_unknown_bank_says_what_it_saw():
    with pytest.raises(rp.BenchError, match="cannot find.*doc.*First row"):
        rp.read_bank([{"question": "x", "response_format": "f", "answer": "y", "tags": []}])
    with pytest.raises(rp.BenchError, match="cannot find.*format"):                        # without it no reader can give the wanted answer
        rp.read_bank([{"question": "x", "answer": "y", "tags": [], "document": "a.pdf"}])
    row = rp.read_bank([{"question": "x", "response_format": "f", "answer": "k=y", "gold_dict": {"k": "y"}, "tags": [], "blob": "a.pdf"}], {"doc": "blob"})[0]
    assert (row["doc"], row["gold"], row["gold_dict"]) == ("a.pdf", "k=y", {"k": "y"})


def test_draw_is_seeded_one_question_per_document():
    items = rp.read_bank(bank())
    a, skipped = rp.pick_items(items, lambda i: "too long" if i["doc"].endswith("7.pdf") else "")
    b, _ = rp.pick_items(list(reversed(items)), lambda i: "too long" if i["doc"].endswith("7.pdf") else "")
    assert a == b and len(a) == 150 and len({i["doc"] for i in a}) == 150
    assert sum("scanned_form" in i["tags"] for i in a) == 75 and skipped and not any(i["doc"].endswith("7.pdf") for i in a)


def test_document_file_and_page_lookup():
    files = ["qa_bank.json", "docs/a.pdf", "docs/b.png", "x/c.pdf", "y/c.pdf"]
    assert rp.find_file("docs/a.pdf", files) == "docs/a.pdf" and rp.find_file("b", files) == "docs/b.png"
    assert rp.find_file("c.pdf", files) is None and rp.find_file("x/c.pdf", files) == "x/c.pdf"
    assert rp.page_list("2", 3) == [2] and rp.page_list([1, 3], 3) == [1, 3] and rp.page_list(9, 3) is None and rp.page_list(None, 3) is None


class FakeHub:
    """Stands in for huggingface_hub: the files lie in a folder. Remembers which commit was asked for."""

    def __init__(self, folder):
        self.folder, self.asked, self.broken = folder, [], set()

    def HfApi(self):
        return self

    def dataset_info(self, name, revision=None):
        self.asked.append(revision)
        files = [p.relative_to(self.folder).as_posix() for p in self.folder.rglob("*") if p.is_file()]
        return type("Info", (), {"sha": revision, "siblings": [type("S", (), {"rfilename": f}) for f in files]})

    def hf_hub_download(self, name, file, repo_type, revision, cache_dir):
        self.asked.append(revision)
        if file in self.broken:
            raise OSError("no network")
        return str(self.folder / file)


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    from PIL import Image
    folder = tmp_path / "hub"
    (folder / "docs").mkdir(parents=True)
    rows = []
    for i in range(4):
        Image.new("RGB", (40, 30), (i * 20, 0, 0)).save(folder / f"docs/d{i}.png")
        rows.append(dict(question_id=f"q{i}", question=f"Value {i}?", response_format="Return exactly: v=<number>", gold_answer=f"v={i}", gold_dict={"v": i},
                         source_file=f"docs/d{i}.png", capabilities=["scanned_form"] if i % 2 else ["small_text"]))
    (folder / "qa_bank.json").write_text(json.dumps({"items": rows}), encoding="utf-8")
    fake = FakeHub(folder)
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake)
    monkeypatch.setattr(rp.time, "sleep", lambda s: None)
    return fake


def add_list(bundle_dir, items):
    """Puts the questions into the tiny bundle the way the pack script does: without the answers."""
    root = next(bundle_dir.rglob("bundle_manifest.json")).parent
    text = "".join(json.dumps({k: i[k] for k in pk.QUESTION_FIELDS}) + "\n" for i in items)
    (root / rp.BENCH_LIST).write_text(text, encoding="utf-8", newline="\n")
    listing = json.loads((root / "bundle_manifest.json").read_text())
    listing["files"][rp.BENCH_LIST] = dict(sha256=rp.sha256_file(root / rp.BENCH_LIST), bytes=1)
    (root / "bundle_manifest.json").write_text(json.dumps(listing))
    return rp.Bundle(str(bundle_dir))


def test_a_draw_saves_format_answers_and_pages_from_the_pinned_commit(hub, tmp_path):
    out = tmp_path / "draw"
    out.mkdir()
    rp.public_items(tmp_path / "t", out, per_half=2)
    items = lines(out / "public_items.jsonl")
    assert len(items) == 4 and set(hub.asked) == {rp.BENCH_COMMIT} and {i["dataset_commit"] for i in items} == {rp.BENCH_COMMIT}
    one = next(i for i in items if i["item_id"] == "q2")
    assert (one["response_format"], one["gold"], one["gold_dict"], one["pages"], one["half"]) == ("Return exactly: v=<number>", "v=2", {"v": 2}, [1], "other")
    assert list(one["images"][0]) == ["path", "sha256"] and list(one) == list(lines(ROOT / "data/public_items.jsonl")[0])


def test_the_packed_list_is_read_instead_of_a_new_draw(hub, bundle_dir, tmp_path, monkeypatch):
    out = tmp_path / "draw"
    out.mkdir()
    rp.public_items(tmp_path / "t", out, per_half=2)
    b = add_list(bundle_dir, lines(out / "public_items.jsonl")[:3])
    (hub.folder / "qa_bank.json").unlink()                                              # the bank is not needed any more
    calls = rp.make_calls("public", b, prompts, tmp_path / "t2", tmp_path)
    assert [c["reading"] for c in calls] == list("AAABBB") and len({c["doc_id"] for c in calls}) == 3
    assert all("Return exactly: v=<number>" in c["prompt"].text for c in calls)
    assert not (tmp_path / "public_items.jsonl").exists() and json.loads((tmp_path / "public_passed_over.json").read_text()) == []
    monkeypatch.setattr(rp, "Patram", FakeReader)
    run = tmp_path / "run"
    run.mkdir()
    hub.broken = {json.loads(line)["source"] for line in Path(b.path(rp.BENCH_LIST)).read_text().splitlines()[:1]}
    rp.worker("fp16-2gpu", ["public"], 60, run, str(bundle_dir))
    job = json.loads((run / "report_fp16-2gpu.json").read_text())["jobs"]["public"]
    assert (job["done"], job["left_out"]) == (4, 1) and len(lines(run / "cache/patram_public_fp16.jsonl")) == 4


def test_a_listed_page_that_looks_different_is_not_read(hub, bundle_dir, tmp_path):
    from PIL import Image
    out = tmp_path / "draw"
    out.mkdir()
    rp.public_items(tmp_path / "t", out, per_half=2)
    items = lines(out / "public_items.jsonl")[:3]
    items[0]["images"][0]["sha256"] = "0" * 64
    Image.new("RGB", (40, 30), (9, 9, 9)).save(hub.folder / items[1]["source"])
    b = add_list(bundle_dir, items)
    left = rp.public_items(tmp_path / "t2", tmp_path, bundle=b)
    assert [i["doc_id"] for i in left] == [items[2]["doc_id"]]
    assert [p["why"] for p in json.loads((tmp_path / "public_passed_over.json").read_text())] == ["its pages look different when they are drawn here", "the document is not the listed one"]
    hub.broken = {i["source"] for i in items}
    with pytest.raises(rp.BenchError, match="none of the 3 listed questions"):
        rp.public_items(tmp_path / "t3", tmp_path, bundle=b)


# ---------------------------------------------------------------- OCR baseline and packing

def test_ocr_line_has_the_same_fields(bundle_dir):
    b = rp.Bundle(str(bundle_dir))
    doc = [d for d in rb.documents("dev", b) if d[0] == "D2"][0]
    row = rb.ocr_line(b, "ocr_dev", doc, 1, "tesseract 5", read=lambda p, s: Path(p).stem + "\f")
    assert list(row) == LINE_FIELDS and row["raw_text"] == "b_p1\fb_p2" and row["reading"] == "ocr"
    assert rb.documents("stress", b)[0][1] == "blur" and rb.documents("stress_dev", b) == []


def test_mounted_weights_are_used_only_when_complete(tmp_path):
    folder = tmp_path / "rokpatra-weights" / "patram15"
    folder.mkdir(parents=True)
    for f in ("model.safetensors.index.json", "config.json", "model-00001-of-00003.safetensors", "model-00002-of-00003.safetensors"):
        (folder / f).write_text("{}")
    assert rp.local_weights(str(tmp_path)) is None
    (folder / "model-00003-of-00003.safetensors").write_text("")
    assert rp.local_weights(str(tmp_path)) == str(folder)


def test_model_files_are_copied_to_the_disk_of_the_session_once(tmp_path, monkeypatch):
    src, temp = tmp_path / "input", tmp_path / "temp"
    src.mkdir()
    for n in ("config.json", "model-00001-of-00003.safetensors"):
        (src / n).write_text(n)
    assert rp.on_this_disk(None, temp) is None and rp.on_this_disk(str(src), temp) == str(src)  # not on Kaggle: left where they are
    monkeypatch.setattr(rp, "ON_KAGGLE", True)
    to = Path(rp.on_this_disk(str(src), temp))
    assert to == temp / "patram15" and sorted(f.name for f in to.iterdir()) == sorted(f.name for f in src.iterdir())
    (to / "config.json").write_text("half")  # a cut file is copied again
    assert (Path(rp.on_this_disk(str(src), temp)) / "config.json").read_text() == "config.json"
    monkeypatch.setattr(rp.shutil, "disk_usage", lambda p: type("U", (), {"free": 0})())
    assert rp.on_this_disk(str(src), tmp_path / "full") == str(src)


def test_pack_refuses_gold_and_keys(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("token = 'hf_" + "a" * 30 + "'")
    with pytest.raises(SystemExit):
        pk.refuse_secrets({"kaggle/x.py": f})
    f.write_text("ok")
    pk.refuse_secrets({"kaggle/x.py": f})
    with pytest.raises(SystemExit):
        pk.refuse_secrets({"data/gold.jsonl": f})


def test_pack_builds_folders_with_config(tmp_path):
    out = pk.main(["--out", str(tmp_path / "ds"), "--push", str(tmp_path / "push"), "--jobs", "dev,dev_4bit"])
    files = json.loads((out / "bundle_manifest.json").read_text())["files"]
    assert "rokpatra/prompts.py" in files and not any("gold" in f or "labels" in f or "public_items" in f for f in files)
    asked = lines(out / rp.BENCH_LIST)
    kept = lines(ROOT / "data/public_items.jsonl")
    assert len(asked) == 150 and all(set(q) == set(pk.QUESTION_FIELDS) for q in asked) and not {"gold", "gold_dict"} & set(pk.QUESTION_FIELDS)
    assert [(q["doc_id"], q["question"], q["response_format"], q["images"]) for q in asked] == [(k["doc_id"], k["question"], k["response_format"], k["images"]) for k in kept]
    script = (tmp_path / "push/patram/run_patram.py").read_text(encoding="utf-8")
    assert '"jobs": ["dev", "dev_4bit"]' in script
    compile(script, "run_patram.py", "exec")
    assert json.loads((tmp_path / "push/patram/kernel-metadata.json").read_text())["is_private"] is True
    b = rp.Bundle(str(tmp_path / "ds"))
    assert rp.make_calls("dev", b, prompts, tmp_path, tmp_path)[0]["run"] == "patram_dev_fp16" and b.has(rp.BENCH_LIST) and Path(b.path(rp.BENCH_LIST)).is_file()
    with pytest.raises(SystemExit):
        pk.fresh(tmp_path, "bundle_manifest.json")  # a folder it did not make is left alone
