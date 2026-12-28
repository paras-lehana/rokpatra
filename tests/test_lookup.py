"""pytest tests/test_lookup.py     data/lookup_cases.json on the real registry, and the lookup rules on a small one."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rokpatra.drugs import canonical  # noqa: E402
from rokpatra.lookup import _FORMS, GROUP_ORDERS, GROUPS, check, distance, limits, numbered_in, order_then, parse_query, read_age, whole  # noqa: E402

REAL = json.loads((ROOT / "registry/registry.json").read_text(encoding="utf-8"))
IDS = {e["id"] for e in REAL["entries"]}
OLD = ("G.S.R. 69(E)|1991-02-11#%d", "G.S.R. 395(E)|1999-05-19#%d")         # the same four rows, before and after they got the name of the order that first printed them
CASES = (ROOT / "data/lookup_cases.json").read_text(encoding="utf-8")
for n in range(39, 43):
    CASES = CASES if OLD[0] % n in IDS else CASES.replace(OLD[0] % n, OLD[1] % n)
CASES = json.loads(CASES)["cases"]
READ_FORMS = {n for n, _ in _FORMS} | {"immediate release", "sustained release", "with enteric coated tablet", "with enteric coated granules"}


def listed(want, k):
    v = want.get(k, [])
    return v if isinstance(v, list) else [v]


def wrong(r, want):
    """What differs from the expected answer, as a list of lines."""
    ids, near, out = [m["id"] for m in r["matches"]], [s["id"] for s in r["similar"]], []

    def need(ok, what):
        if not ok:
            out.append(what)
    for k in ("result", "status", "ask", "came_later"):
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
    need(all(m in r["message"] for m in listed(want, "message_has")), f"message: {r['message']}")
    need(not any(m in r["message"] for m in listed(want, "message_lacks")), f"message: {r['message']}")
    for k in ("applies", "why_not", "import_only"):
        for i, v in want.get(k, {}).items():
            need([m[k] for m in r["matches"] if m["id"] == i] == [v], f"{k} of {i}")
    for k in ("decide", "misses"):
        need(k not in want or bool(r["matches"]) and r["matches"][0][k] == want[k], f"{k} of the first match")
    need("via" not in want or [r["matches"][0]["via"][k] for k in ("no", "date")] == want["via"], "the step with this number")
    need("later" not in want or [c["date"] for c in r["matches"][0]["later"]] == want["later"], "the steps after it")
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


def test_group_orders_exist_and_their_members_are_written_as_we_write_them():
    """A member that the spelling list turns into another name would never be found."""
    classes = {e["id"] for e in REAL["entries"] if e["match"] == "class"}
    names = {OLD[k] % n: OLD[1 - k] % n for n in range(39, 43) for k in (0, 1)}        # rows with two names: one of them is enough
    assert [i for i in GROUP_ORDERS if i not in classes and names.get(i) not in classes] == []
    assert {a for pairs in GROUP_ORDERS.values() for pair in pairs for a in pair} - {"*", None} <= set(GROUPS)
    assert [n for g in GROUPS.values() for n in g if canonical(n, REAL["aliases"]) != n] == []


def test_no_class_order_is_out_of_reach():
    """Every order that names a class is found by a drug name, by the word for the group or by the name of a test."""
    lost = [e["id"] for e in REAL["entries"] if e["match"] == "class" and not e["ingredients"] and e["id"] not in GROUP_ORDERS]
    assert lost == []


def test_every_form_in_the_registry_is_one_that_the_lookup_reads():
    """A form that no rule knows would read as "no" for every pack, and hide the order."""
    parts = {p.strip() for e in REAL["entries"] for f in (e["form"], (e.get("condition_fields") or {}).get("form")) if f for p in f.lower().split(",")}
    parts |= {f for e in REAL["entries"] for f in (e.get("by_use") or {}).get("forms") or []}
    assert parts <= READ_FORMS


def test_every_order_that_names_a_form_fits_that_form_and_asks_when_none_is_given():
    wrong_ones = []
    for e in REAL["entries"]:
        if not e["form"] or e["match"] == "class" or e["form"] == "tonic":
            continue
        one = lambda s: s[0] if isinstance(s, list) else s
        q = {"ingredients": [{"name": i["name"], "strength": one(i["strength"])} for i in e["ingredients"]] + [{"name": "xylitol"}] * (e["match"] == "contains_with_other")}
        plain = next((m for m in check(q, REAL)["matches"] if m["id"] == e["id"]), None)
        if plain and plain["applies"] == "yes" or not plain and e["match"] != "contains_with_other":
            wrong_ones.append((e["id"], e["form"]))
    assert wrong_ones == []


def test_every_order_number_in_a_chain_is_found():
    """An order of 2016 lives on in the chain of the order that replaced it. Its number has to lead there."""
    numbers = {(c["no"], c["date"]) for e in REAL["entries"] for c in e["chain"] if re.match(r"(?:S\.O|G\.S\.R)\. \d+\(E\)", c["no"] or "")}
    of_2016 = {int(re.search(r"\d+", no)[0]) for no, day in numbers if day == "2016-03-10"}
    assert set(range(705, 1049)) <= of_2016
    lost = []
    for no, day in sorted(numbers):
        series, n = no.split(" ")
        number = series.replace(".", ""), int(n.split("(")[0])
        holders = [e for e in REAL["entries"] if any(c["no"] == no and c["date"] == day for c in e["chain"])]
        if any(numbered_in(e, number, (e["date"] if e["no"] == no else day)[:4]) is None for e in holders):      # an order may start in a later year than its own
            lost.append((no, day))
    assert lost == []


def test_a_number_of_2016_tells_what_happened_to_it():
    for n in range(705, 1049):
        r = check(f"S.O. {n}(E) of 2016", REAL)
        assert r["result"] == "MATCH", n
        for m in r["matches"]:
            steps = [m["via"], *m["later"]] if m["via"] else next(e["chain"] for e in REAL["entries"] if e["id"] == m["id"])
            said = " ".join(s["what"] for s in steps)
            assert "Quashed by the Delhi High Court with the other orders of 10 March 2016" in said, n
            assert "Supreme Court" in said or not m["via"], n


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


def test_a_past_day_never_names_an_order_that_came_later():
    """Every combination that stood under an older order, asked on days when only the older one was there."""
    first = {}                                                              # number -> the first day we know an order with it
    for e in REAL["entries"]:
        for no, day in ((e["no"], e["date"]), *((s["no"], s["date"]) for s in e["chain"] if s["no"])):
            first[no] = min(day, first.get(no, day))
    old = [e for e in REAL["entries"] if order_then(e, "2016-05-01")[0] != e["no"]]
    assert len(old) > 300
    for n, e in enumerate(old):
        tail = ("", " for a dog", " cream", " injection for an adult")[n % 4]
        text = " + ".join(i["name"] for i in e["ingredients"]) + tail
        for day in ("2016-05-01", "2017-05-01"):
            said = check(text, REAL, day)["message"].split("An order that came later")[0].split("An order that started later")[0]
            assert [no for no in re.findall(r"[GS]\.[SO]\.(?:R\.)? \d+\(E\)", said) if first[no] > day] == [], (text, day, said)


NUMBERS = json.loads((ROOT / "data" / "number_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,age,span", NUMBERS["ages"], ids=[c[0] for c in NUMBERS["ages"]])
def test_ages_in_every_spelling(text, age, span):
    _, exact, between = read_age(text)
    assert exact == (None if age is None else pytest.approx(age, abs=1e-4)) and (between and list(between)) == span


@pytest.mark.parametrize("text,said", NUMBERS["amounts"], ids=[c[0] for c in NUMBERS["amounts"]])
def test_amounts_in_every_spelling(text, said):
    assert " ".join(limits(whole(text)).split()) == said


def started_later(registry):
    """The registry with one order of 2001 that takes force on 1 January 2002, as G.S.R. 170(E) of 12 March 2001 says itself."""
    out = json.loads(json.dumps(registry))
    for e in out["entries"]:
        if (e["no"], e["date"]) == ("G.S.R. 170(E)", "2001-03-12"):
            e["status_since"] = e["chain"][0]["date"] = "2002-01-01"
            e["chain"][0]["what"] = "Prohibited by G.S.R. 170(E), printed on 2001-03-12"
    return out


def test_the_first_day_of_an_order_is_never_given_as_its_date():
    reg, drug = started_later(REAL), "nitrofurantoin + trimethoprim"
    r = check(drug, reg, "2001-06-01")
    assert (r["result"], r["came_later"]) == ("NOT_FOUND", {"no": "G.S.R. 170(E)", "date": "2001-03-12", "starts": "2002-01-01"})
    assert "An order that started later may cover it: G.S.R. 170(E) of 2001-03-12, in force from 2002-01-01." in r["message"] and "of 2002-01-01" not in r["message"]
    assert check(drug, reg, "2001-12-31")["result"] == "NOT_FOUND"
    on = check(drug, reg, "2002-01-01")
    assert (on["status"], on["since"]) == ("prohibited", "2002-01-01") and "(G.S.R. 170(E), 2001-03-12)" in on["message"]
    assert "had not started yet on 2001-06-01" in check("G.S.R. 170(E)", reg, "2001-06-01")["message"]
    assert "had not been made yet on 2001-01-01" in check("G.S.R. 170(E)", reg, "2001-01-01")["message"]


def test_an_order_that_starts_later_does_not_carry_the_entry_yet():
    """The order was printed in 2001, starts in 2002 and rewrites an entry of 1991: on a day in between the older order stands."""
    e = entry("S.O. 9(E)", "2001-08-24", {"alpha": None}) | {"status_since": "1991-02-11", "chain": [
        {"date": "1991-02-11", "what": "Prohibited by S.O. 5(E)", "no": "S.O. 5(E)"}, {"date": "2002-09-01", "what": "Prohibited by S.O. 9(E), printed on 2001-08-24", "no": "S.O. 9(E)"}]}
    assert order_then(e, "2002-03-01") == ("S.O. 5(E)", "1991-02-11") and order_then(e, "2002-09-01") == ("S.O. 9(E)", "2001-08-24") and order_then(e) == ("S.O. 9(E)", "2001-08-24")
