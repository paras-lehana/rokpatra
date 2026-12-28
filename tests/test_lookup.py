"""pytest tests/test_lookup.py     data/lookup_cases.json on the real registry, and the lookup rules on a small one."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.lookup import GROUP_ORDERS, GROUPS, check, distance, parse_query  # noqa: E402

CASES = json.loads((ROOT / "data/lookup_cases.json").read_text(encoding="utf-8"))["cases"]
REAL = json.loads((ROOT / "registry/registry.json").read_text(encoding="utf-8"))


def wrong(r, want):
    """What differs from the expected answer, as a list of lines."""
    ids, near, out = [m["id"] for m in r["matches"]], [s["id"] for s in r["similar"]], []

    def need(ok, what):
        if not ok:
            out.append(what)
    for k in ("result", "status", "ask"):
        need(k not in want or r[k] == want[k], f"{k}: {r[k]!r}, expected {want.get(k)!r}")
    need("first" not in want or ids[:1] == [want["first"]], f"first match: {ids[:1]}")
    need(not want.get("none_apply") or all(m["applies"] == "no" for m in r["matches"]), "a match applies")
    need(set(want.get("ids_include", [])) <= set(ids), f"matches: {ids}")
    need(not set(want.get("ids_exclude", [])) & set(ids), f"matches: {ids}")
    for i, s in want.get("ids_status", {}).items():
        need([m["status"] for m in r["matches"] if m["id"] == i] == [s], f"status of {i}")
    need(set(want.get("ask_include", [])) <= set(r["ask"]), f"ask: {r['ask']}")
    need("similar_first" not in want or near[:1] == [want["similar_first"]], f"similar: {near}")
    need(set(want.get("similar_include", [])) <= set(near), f"similar: {near}")
    need(not set(want.get("similar_exclude", [])) & set(near), f"similar: {near}")
    diffs = [s["difference"] for s in r["similar"]][:1 if "similar_first" in want else None]
    need("difference" not in want or want["difference"] in diffs, f"difference: {diffs}")
    need("difference_kind" not in want or want["difference_kind"] in [d["kind"] for d in diffs], f"difference: {diffs}")
    need(want.get("message_has", "") in r["message"], f"message: {r['message']}")
    need("message_lacks" not in want or want["message_lacks"] not in r["message"], f"message: {r['message']}")
    need(r["mentions"] > want.get("mentions_over", -1), f"mentions: {r['mentions']}")
    need("suggest" not in want or any(want["suggest"] in s for s in r["suggestions"].values()), f"suggestions: {r['suggestions']}")
    need(not want.get("open_question") or bool(r["matches"] and r["matches"][0]["open_questions"]), "no open question")
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    assert wrong(check(case["query"], REAL, case.get("on_date")), case["expect"]) == []


def test_at_least_forty_cases_with_unique_ids():
    assert len(CASES) >= 40 and len({c["id"] for c in CASES}) == len(CASES)


def test_every_order_is_found_by_its_own_ingredients():
    """Enter each combination exactly as the registry holds it: its own order must be among the matches."""
    lost = []
    for e in REAL["entries"]:
        if e["match"] != "exact":
            continue
        ings = [{"name": i["name"], "strength": i["strength"][0] if isinstance(i["strength"], list) else i["strength"]} for i in e["ingredients"]]
        r = check({"ingredients": ings, "species": e["species"] if e["species"] != "both" else None}, REAL)
        if e["id"] not in [m["id"] for m in r["matches"] if m["applies"] != "no"]:
            lost.append(e["id"])
    assert lost == []


# Drugs whose names really are this close. Any other close pair in the registry is a misprint that hides an order, and belongs in data/aliases.json.
CLOSE = """acetic lactic|amantadine rimantadine|amoxicillin ampicillin|arteether artemether|benzoyl benzyl|betamethasone dexamethasone|buclizine meclizine|cefepime cefixime|cetyl methyl|
citalopram escitalopram|citric cupric|clobetasol halobetasol|cloxacillin dicloxacillin|dihydralazine hydralazine|dimethicone simethicone|disodium sodium|econazole miconazole|
esomeprazole omeprazole|etodolac ketorolac|etodolac s-etodolac|faropenem meropenem|gatifloxacin gemifloxacin|lansoprazole pantoprazole|menthol methyl|nizatidine tizanidine|
norfloxacin ofloxacin|ornidazole tinidazole|papain pepsin|pectin pepsin|prednisolone prednisone|r-sibutramine sibutramine"""


def test_no_misprinted_name_hides_an_order():
    first = {i["name"].split()[0] for e in REAL["entries"] for i in e["ingredients"]}
    known = first | {v.split()[0] for v in REAL["aliases"].values()}
    close = {" ".join(sorted((a, b))) for a in first if len(a) > 5 for b in known if a != b and distance(a, b) <= 2}
    assert close - set(CLOSE.replace("\n", "").split("|")) == set()


def test_group_orders_exist_and_their_members_are_known_names():
    ids, known = {e["id"] for e in REAL["entries"] if e["match"] == "class"}, set(REAL["aliases"].values()) | {i["name"] for e in REAL["entries"] for i in e["ingredients"]}
    assert set(GROUP_ORDERS) <= ids
    assert {n for g in GROUPS.values() for n in g} <= known


def test_no_answer_clears_a_medicine():
    """The words safe, allowed and approved never come from us. The printed text of an order may hold them, so it is taken out first."""
    texts = [c["query"] for c in CASES] + sorted(REAL["aliases"])[::3]
    for t in texts:
        r = check(t, REAL)
        said = r["message"]
        for m in r["matches"] + r["similar"]:
            said = said.replace(m["text"], "")
        assert not re.search(r"\b(safe|allowed|approved)\b", said + " ".join(r["questions"]), re.I), (t, said)


def test_not_found_names_the_count_and_the_date():
    r = check("paracetamol", REAL)
    assert r["message"].startswith(f"No ban found in the {REAL['sources_count']} orders we have read, up to {REAL['covers_until']}.")


def entry(no, day, ings, **x):
    e = {"id": f"{no}|{day}", "no": no, "date": day, "action": "prohibit", "text": " + ".join(ings), "match": "exact", "form": None, "species": "human", "age_below": None,
         "ingredients": [{"name": n, "strength": s} for n, s in ings.items()], "condition_text": None, "status": "prohibited", "status_since": day,
         "chain": [{"date": day, "what": f"Prohibited by {no}", "no": no}], "open_questions": []}
    return e | x


mg = lambda v, op="=": {"op": op, "value": v, "unit": "mg"}
SMALL = {"covers_until": "2026-01-01", "sources_count": 3, "aliases": {"alphaa": "alpha", "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta"}, "entries": [
    entry("S.O. 1(E)", "2020-01-01", {"alpha": [mg(1), mg(2)], "beta": [mg(10), mg(20)]}),
    entry("S.O. 2(E)", "2021-01-01", {"gamma": None}, match="contains", species="animal"),
    entry("S.O. 3(E)", "2022-01-01", {"delta": mg(5, ">")}, match="contains")]}


def test_strength_columns_are_read_together():
    assert check("alpha 2 mg + beta 20 mg", SMALL)["result"] == "MATCH"
    r = check("alpha 1 mg + beta 20 mg", SMALL)             # first column of one drug, second of the other
    assert (r["result"], r["matches"][0]["applies"]) == ("CONDITIONAL", "no")


def test_above_a_strength_is_strictly_above():
    assert check("delta 5 mg", SMALL)["matches"][0]["applies"] == "no"
    assert check("delta 5.1 mg", SMALL)["result"] == "MATCH"
    assert check("delta 5 mg/ml", SMALL)["result"] == "CONDITIONAL"      # units that cannot be compared are asked about, not guessed


def test_animal_order_that_does_not_fit_lets_the_close_product_show():
    r = check("alpha + gamma for an adult", SMALL)
    assert r["result"] in ("NOT_FOUND", "CONDITIONAL")
    assert not [m for m in r["matches"] if m["applies"] == "yes"]


def test_words_around_the_name_are_read():
    q = parse_query("is nimesulide 100mg syrup banned for my 5 year old daughter?", REAL["aliases"])
    assert (q["age"], q["species"], q["form"], [i["name"] for i in q["ingredients"]]) == (5, "human", "syrup", ["nimesulide"])
