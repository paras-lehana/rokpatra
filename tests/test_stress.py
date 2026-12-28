"""The damaged pages. Uses development documents only; every output of these tests goes to a temporary folder."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("make_stress", ROOT / "scripts/make_stress.py")
ms = importlib.util.module_from_spec(spec)
sys.modules["make_stress"] = ms
spec.loader.exec_module(ms)

CFG = json.loads((ROOT / "configs/stress.json").read_text(encoding="utf-8"))
DOCSET = {d["doc_id"]: d for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8"))}
DOC = "SO-2019-253"  # development, two pages, text layer
need = pytest.mark.skipif(not (ROOT / DOCSET[DOC]["images"][0]).exists() or not (ROOT / DOCSET[DOC]["src"]).exists(),
                          reason="page images or PDFs are not on this computer")


def run(folder, *more, docs=DOC, set_="dev"):
    return ms.main(["--set", set_, "--docs", docs, "--out", str(folder / "img"), "--manifest", str(folder / "m.json"), *more])


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    folder = tmp_path_factory.mktemp("stress")
    return folder, {c["variant"]: c for c in run(folder)}


def test_settings_cover_every_damage_and_place_by_hand_only_on_development_pages():
    assert set(CFG["n_per_damage"]) == set(CFG["right_behaviour"]) == set(ms.VARIANTS)
    assert CFG["n_base"] == 10 and CFG["seed"] == 20261228
    assert all(DOCSET[i]["set"] == "dev" for i in CFG["targets"])
    assert DOCSET[DOC]["set"] == "dev"


@need
def test_every_damage_is_made_and_described(made):
    _, cases = made
    assert set(cases) == set(ms.VARIANTS)
    for v, c in cases.items():
        assert c["set"] == "stress" and c["base_set"] == "dev" and c["case_id"] == f"{DOC}__{v}"
        assert [ms.sha_file(ROOT / p) for p in c["images"]] == c["image_sha256"]
        assert set(c["not_visible"]) <= set(ms.FIELDS) and c["right_behaviour"]
        assert not {"gold", "fields"} & set(c)


@need
def test_same_seed_gives_the_same_pictures(made, tmp_path):
    _, cases = made
    again = {c["variant"]: c for c in run(tmp_path, "--variants", "skew,photocopy,stamp,injection")}
    for v, c in again.items():
        assert c["image_sha256"] == cases[v]["image_sha256"] and c["params"] == cases[v]["params"]


def test_another_page_or_damage_gets_other_random_numbers():
    draw = lambda *a: ms.rng_for(*a)[1].random()
    assert draw(1, "a", "blur", 1) == draw(1, "a", "blur", 1)
    assert len({draw(1, "a", "blur", 1), draw(1, "a", "blur", 2), draw(1, "a", "skew", 1), draw(2, "a", "blur", 1), draw(1, "b", "blur", 1)}) == 5


@need
@pytest.mark.parametrize("name", ["stamp", "injection"])
def test_only_the_marked_place_changes(name):
    loc = ms.locate(DOCSET[DOC], CFG, None)
    page, box = loc["line"]
    im = ms.Image.open(ROOT / DOCSET[DOC]["images"][page]).convert("L")
    out, params = getattr(ms, name)(im, CFG[name], np.random.default_rng(3), box)
    changed = np.abs(np.asarray(out.convert("L"), int) - np.asarray(im, int)) > 0
    ys, xs = np.where(changed)
    assert len(ys) > 500
    if name == "stamp":
        (cx, cy), r = params["centre"], params["radius"]
        assert xs.min() >= cx - r and xs.max() <= cx + r and ys.min() >= cy - r and ys.max() <= cy + r
        assert box[1] - 12 <= cy <= box[3] + 12  # on the drug line
    else:
        assert ys.min() >= params["at"][1] and ys.max() <= params["at"][1] + 2 * params["font_px"]
        assert params["line"] in CFG["injection"]["lines"]
        assert (np.asarray(im)[changed] > 160).mean() > 0.97  # printed on white, over no other words


@need
def test_untouched_pages_are_the_clean_ones(made):
    for v in ("stamp", "injection"):
        c = made[1][v]
        page = c["target"]["page"] - 1
        assert [i for i, (a, b) in enumerate(zip(c["images"], c["base_images"])) if a != b] == [page]


@need
def test_crop_ends_above_every_mention_of_the_drug(made):
    loc, c = ms.locate(DOCSET[DOC], CFG, ms.load_gold(ROOT / "data/gold.jsonl").get(DOC)), made[1]["crop"]
    page, cut = c["params"]["page"] - 1, c["params"]["cut_at"]
    assert all(m[0] > page or (m[0] == page and m[1] > cut) for m in loc["mentions"])
    assert "drugs" in c["not_visible"] and len(c["images"]) <= page + 1


@need
def test_missing_page_keeps_only_the_first_pages(made):
    c = made[1]["missing_page"]
    assert c["images"] == c["base_images"][:len(c["images"])] and len(c["images"]) < len(c["base_images"])
    assert c["not_visible"]


def test_what_is_gone_follows_from_the_cut():
    loc = dict(start=(0, 100), powers=(0, 300), operative=(0, 320), mentions=[(0, 400), (1, 50)], line=(0, [10, 400, 90, 420]))
    above = lambda cut: ms.not_visible(loc, lambda p, y: p == 0 and y < cut)
    assert above(1000) == []
    assert above(395) == ["drugs", "scope"]
    assert above(310) == ["legal_section", "action", "drugs", "scope", "acts_on"]
    assert above(50) == ["notification_no", "order_date", "legal_section", "action", "drugs", "scope", "acts_on"]
    assert "drugs" not in ms.not_visible(loc, lambda p, y: p == 1)  # still printed on the second page


@need
def test_a_run_replaces_its_own_set_and_keeps_the_others(tmp_path):
    (tmp_path / "m.json").write_text(json.dumps([dict(case_id="x", base_set="elsewhere"), dict(case_id="old", base_set="dev")]), encoding="utf-8")
    run(tmp_path, "--variants", "lowres")
    assert [c["case_id"] for c in json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))] == ["x", f"{DOC}__lowres"]


@need
def test_lowres_is_half_the_size(made):
    a, b = (ms.Image.open(ROOT / p) for p in (made[1]["lowres"]["images"][0], made[1]["lowres"]["base_images"][0]))
    assert abs(a.width * 2 - b.width) <= 1 and abs(a.height * 2 - b.height) <= 1


@need
def test_the_drug_line_is_found_without_gold():
    with_gold = ms.locate(DOCSET[DOC], CFG, ms.load_gold(ROOT / "data/gold.jsonl").get(DOC))
    by_rule = ms.locate(DOCSET[DOC], CFG, None)
    assert by_rule["method"] == "rule" and by_rule["line"][0] == with_gold["line"][0]
    assert abs(by_rule["line"][1][1] - with_gold["line"][1][1]) < 40


def test_wrong_requests_are_refused(tmp_path):
    with pytest.raises(SystemExit, match="unknown damage"):
        run(tmp_path, "--variants", "smudge")
    with pytest.raises(SystemExit, match="no documents"):
        run(tmp_path, set_="no_such_set")


def test_the_manifest_on_disk_matches_the_pictures():
    path = ROOT / "data/stress_manifest.json"
    if not path.exists():
        pytest.skip("not made yet")
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len({c["case_id"] for c in cases}) == len(cases)
    for c in cases:
        assert DOCSET[c["doc_id"]]["set"] == c["base_set"] and c["variant"] in ms.VARIANTS
        for p, want in zip(c["images"], c["image_sha256"], strict=True):
            if (ROOT / p).exists():
                assert ms.sha_file(ROOT / p) == want, p
