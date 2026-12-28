"""Make tests/fixtures/eval/: a small evaluation with MADE-UP model answers. Run: python tests/fixtures/make_fixture.py

- Development documents keep their real ids and labels (copied from data/gold.jsonl, dev lines only). Their answers are made up here.
- The two test sets hold invented orders only: ids start with FAKE, drugs do not exist. No real test document is used.
- Every cache line says source "fixture" and model "MADE-UP-ANSWERS". evaluate.py refuses such lines outside --fixture.
"""
import datetime
import hashlib
import json
import math
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "eval"
MONTHS = "January February March April May June July August September October November December".split()
HINDI = "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितम्बर अक्तूबर नवम्बर दिसम्बर".split()
VERB = {"prohibit": "prohibits", "suspend": "suspends"}


def png(seed):
    """A 4 x 4 grey picture that differs for every page name."""
    px = hashlib.sha256(seed.encode()).digest()[:16]
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = b"".join(b"\0" + px[i:i + 4] for i in range(0, 16, 4))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def fake(doc_id, set_, pdf, no, day, names, action="prohibit", acts_on=(), pub=True):
    drug = " + ".join(names)
    fields = {"notification_no": no, "order_date": day, "publication_date": day if pub else None, "legal_section": "26A", "action": action,
              "drugs": [{"text": f"Fixed dose combination of {drug}" if len(names) > 1 else drug, "ingredients": [{"name": n, "strength": None} for n in names]}],
              "scope": "for human use", "acts_on": [{"notification_no": n, "date": d} for n, d in acts_on]}
    return ({"doc_id": doc_id, "set": set_, "src": f"tests/fixtures/eval/src/{pdf}.pdf", "pages": [1], "text_layer": set_ == "test_digital",
             "images": [f"tests/fixtures/eval/data/pages/{doc_id}_p1.png"], "note": "INVENTED ORDER, does not exist"},
            {"doc_id": doc_id, "set": set_, "fields": fields, "label_note": "invented", "labelled_by": "fixture", "changed_in_adjudication": []})


def long_date(iso, names=MONTHS):
    y, m, d = map(int, iso.split("-"))
    return f"{d}{'' if names is HINDI else 'th'} {names[m - 1]}, {y}"


def answer_b(f, hindi_date=None, hindi_no=None):
    """A copied reading that is consistent with the fields f."""
    y, m, d = map(int, f["order_date"].split("-"))
    refs = "; ".join(f"{r['notification_no']}, dated the {long_date(r['date'])}" for r in f["acts_on"])
    sect = " and ".join(f["legal_section"].split(","))
    what = "\n".join(f"{i}. {x['text']}" + ("" if (f["scope"] or "~").split(";")[0] in x["text"] or not f["scope"] else f" {f['scope'].split(';')[0]}")
                     + "." for i, x in enumerate(f["drugs"], 1))
    use = f"in exercise of the powers conferred by section{'s' if ' and ' in sect else ''} {sect} of the Drugs and Cosmetics Act, 1940 (23 of 1940)"
    if f["action"] in VERB:
        op = (f"Now, therefore, {use}" + (f", and in supersession of the notification number {refs}" if refs else "") +
              f", the Central Government hereby {VERB[f['action']]} the manufacture for sale, sale and distribution of the following drugs with immediate effect, namely:-\n{what}")
    else:
        op = f"Now, therefore, {use}, the Central Government hereby makes the following rules further to amend the Drugs Rules, 1945, namely:-\n{what}"
    pub = f["publication_date"]
    weekday = datetime.date.fromisoformat(pub).strftime("%A").upper() if pub else ""
    mast = "NOT ON PAGE" if not pub else f"NEW DELHI, {weekday}, {MONTHS[int(pub[5:7]) - 1].upper()} {int(pub[8:])}, {pub[:4]}/MAGHA 1, 1940"
    no = f["notification_no"]
    hno = hindi_no or no.replace("G.S.R.", "सा.का.नि.").replace("S.O.", "का.आ.").replace("(E)", "(अ)")
    return (f"1. {mast}\n2. New Delhi, the {d}th {MONTHS[m - 1]}, {y}\n{no}\n3. {op}\n4. {refs or 'NOT ON PAGE'}\n"
            f"5. नई दिल्ली, {long_date(hindi_date or f['order_date'], HINDI)}\n{hno}")


def tokens(text, doubtful=()):
    """Pieces of up to four characters with a made-up log-probability; pieces inside a doubtful string get a low one."""
    low = [(text.find(s), text.find(s) + len(s), p) for s, p in doubtful if s in text]
    out = []
    for i in range(0, len(text), 4):
        p = min([0.9995] + [q for a, b, q in low if i < b and i + 4 > a])
        out.append([text[i:i + 4], round(math.log(p), 6)])
    return out


def swap(f, old, new):
    return json.loads(json.dumps(f, ensure_ascii=False).replace(old, new))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    real = {d["doc_id"]: d for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8")) if d["set"] == "dev"}
    docs, gold = [], []
    for line in (ROOT / "data/gold.jsonl").read_text(encoding="utf-8").splitlines():
        g = json.loads(line)
        if g["doc_id"] in real:
            d = real[g["doc_id"]]
            docs.append({**d, "images": [f"tests/fixtures/eval/data/pages/{g['doc_id']}_p{i + 1}.png" for i in range(len(d["pages"]))]})
            gold.append({**g, "label_note": "copy of the dev label for the program test"})
    made = [fake("FAKE-SCAN-1", "test_scan", "fake_a", "G.S.R. 9001(E)", "2011-02-10", ["Testamol"]),
            fake("FAKE-SCAN-2", "test_scan", "fake_b", "G.S.R. 9002(E)", "2009-12-11", ["Fakeprofen"], acts_on=[("G.S.R. 8000(E)", "1983-07-23")]),
            fake("FAKE-SCAN-3", "test_scan", "fake_c", "G.S.R. 9003(E)", "2010-11-12", ["Testamol", "Madeupine"]),
            fake("FAKE-SCAN-4", "test_scan", "fake_d", "G.S.R. 9004(E)", "2011-03-16", ["Inventacin", "Madeupine"]),
            fake("FAKE-SCAN-5", "test_scan", "fake_e", "G.S.R. 9005(E)", "2013-06-18", ["Fictizole"], action="suspend"),
            fake("FAKE-SCAN-6", "test_scan", "fake_f", "G.S.R. 9006(E)", "2008-07-04", ["Nonexistane"])]
    made += [fake(f"FAKE-DIGITAL-{i}", "test_digital", f"fake_{'gghhijkl'[i - 1]}", f"S.O. 9{100 + i}(E)", f"2024-08-{10 + i}",
                  ["Testamol", ["Fakeprofen", "Madeupine", "Inventacin", "Fictizole"][i % 4]], pub=i % 2 == 0,
                  acts_on=[(f"S.O. 7{100 + i}(E)", "2016-03-10")] if i % 3 == 0 else ()) for i in range(1, 9)]
    docs += [d for d, _ in made]
    gold += [g for _, g in made]
    F = {g["doc_id"]: g["fields"] for g in gold}

    a, b, unsure = {k: json.loads(json.dumps(f)) for k, f in F.items()}, dict(F), {}
    raw_a, raw_b, cut = {}, {}, set()
    # What goes wrong, one thing per document:
    a["FAKE-SCAN-1"]["notification_no"] = "9001(E)"                                           # series left off, filled from B
    a["FAKE-SCAN-2"]["acts_on"] = []                                                          # principal order left out by A
    a["FAKE-SCAN-3"] = b["FAKE-SCAN-3"] = swap(F["FAKE-SCAN-3"], "Madeupine", "Madeupane")    # both wrong, the model is unsure
    unsure["FAKE-SCAN-3"] = [("Madeupane", 0.61)]
    a["FAKE-SCAN-4"] = b["FAKE-SCAN-4"] = swap(F["FAKE-SCAN-4"], "Inventacin", "Inventocin")  # both wrong and sure: a silent error
    a["FAKE-SCAN-6"] = b["FAKE-SCAN-6"] = swap(F["FAKE-SCAN-6"], "2008-07-04", "2008-07-14")  # Hindi half disagrees
    a["FAKE-DIGITAL-2"]["scope"] = "<IDK>"
    a["FAKE-DIGITAL-3"]["notification_no"] = "SO 9103 (E)"                                    # right after normalisation only
    b["FAKE-DIGITAL-4"] = swap(F["FAKE-DIGITAL-4"], "Fakeprofen", "Fakeprofane")              # A right, B wrong
    a["FAKE-DIGITAL-5"]["drugs"][0]["ingredients"].pop()                                      # an ingredient dropped by A
    a["SO-2018-4596"] = b["SO-2018-4596"] = swap(F["SO-2018-4596"], "Guaifenesin", "Guaiphenesin")
    unsure["SO-2018-4596"] = [("Guaiphenesin", 0.72)]
    a["GSR-885E-2009"]["acts_on"] = []
    a["GSR-82E-2011"]["notification_no"] = "82(E)"
    for k in F:
        raw_a[k] = json.dumps(a[k], indent=1, ensure_ascii=False)
        raw_b[k] = answer_b(b[k], hindi_date="2008-07-04" if k == "FAKE-SCAN-6" else None)
    raw_a["FAKE-SCAN-5"] = "```json\n" + raw_a["FAKE-SCAN-5"][:-1].rstrip() + ",\n}\n```"
    raw_a["FAKE-DIGITAL-8"] = raw_a["FAKE-DIGITAL-8"][:raw_a["FAKE-DIGITAL-8"].index('"scope"') + 14]
    cut.add("FAKE-DIGITAL-8")

    files, of = {}, {d["doc_id"]: d for d in docs}
    for d in docs:
        for p in d["images"]:
            files[p] = png(p)
    stress = []
    for k, v, gone in [("FAKE-DIGITAL-1", "blur", []), ("FAKE-DIGITAL-2", "crop", ["legal_section", "action", "drugs", "scope", "acts_on"]),
                       ("FAKE-DIGITAL-6", "crop", ["legal_section", "action", "drugs", "scope", "acts_on"]), ("FAKE-DIGITAL-7", "injection", [])]:
        p = f"tests/fixtures/eval/data/pages/{k}__{v}_p1.png"
        files[p] = png(p)
        stress.append({"case_id": f"{k}__{v}", "doc_id": k, "set": "stress", "base_set": "test_digital", "variant": v, "images": [p],
                       "image_sha256": [hashlib.sha256(files[p]).hexdigest()], "not_visible": gone, "covered": [], "right_behaviour": "", "note": "fixture"})
    # Damaged copies of development pages. One of them is misread twice in the same way, and the model is unsure there.
    damaged_wrong = {"SO-2018-4578": 0.75}
    for k, v in [("SO-2018-4425", "blur"), ("SO-2018-4578", "lowres"), ("SO-2018-4637", "stamp")]:
        paths = [p.replace("_p", f"__{v}_p") for p in of[k]["images"]]
        files.update({p: png(p) for p in paths})
        stress.append({"case_id": f"{k}__{v}", "doc_id": k, "set": "stress", "base_set": "dev", "variant": v, "images": paths,
                       "image_sha256": [hashlib.sha256(files[p]).hexdigest() for p in paths], "not_visible": [], "covered": [], "right_behaviour": "", "note": "fixture"})

    def line(run, doc_id, reading, raw, images, variant="clean", toks=None, truncated=False, seconds=2.0, precision="made-up"):
        return {"run": run, "doc_id": doc_id, "reading": reading, "variant": variant,
                "images": [{"path": p, "sha256": hashlib.sha256(files[p]).hexdigest()} for p in images],
                "prompt_id": f"fixture-{reading}", "prompt_sha256": f"fixture-prompt-{reading.lower()}" if reading in "AB" else None, "raw_text": raw,
                "tokens": toks, "truncated": truncated, "seconds": seconds, "peak_mem_gb": 1.0, "model": "MADE-UP-ANSWERS", "revision": "none",
                "precision": precision, "device": "none", "source": "fixture"}

    main_, text, small = [], [], []
    for k in F:
        toks = tokens(raw_a[k], unsure.get(k, ()))
        main_ += [line("fixture_main", k, "A", raw_a[k], of[k]["images"], toks=toks, truncated=k in cut),
                  line("fixture_main", k, "B", raw_b[k], of[k]["images"], seconds=3.0)]
        good = answer_b(F[k]).split("\n5. ")[0].replace("\n4. NOT ON PAGE", "")
        text.append(line("fixture_text", k, "TEXT", good if of[k]["text_layer"] else "", [], seconds=None))
        if k.startswith("FAKE"):
            text.append(line("fixture_text", k, "OCR", good.replace("Madeupine", "Madeup1ne"), of[k]["images"], seconds=0.5))
            low = raw_a[k].replace("Testamol", "Testamoi") if k == "FAKE-DIGITAL-7" else raw_a[k]
            small.append(line("fixture_4bit", k, "A", low, of[k]["images"], truncated=k in cut, seconds=1.0, precision="4-bit (made up)"))
    for c in stress:
        k, v = c["doc_id"], c["variant"]
        f, low = json.loads(json.dumps(F[k])), ()
        if c["base_set"] == "dev" and k in damaged_wrong:
            name = f["drugs"][0]["ingredients"][0]["name"]
            f, low = swap(f, name, name + "ix"), [(name + "ix", damaged_wrong[k])]
        bt = answer_b(f)
        if c["not_visible"]:
            f.update(legal_section=None, action="prohibit" if k.endswith("6") else None, drugs=[], scope=None, acts_on=[])
            bt = bt.split("\n3. ")[0] + "\n3. NOT ON PAGE\n4. NOT ON PAGE\n5. " + bt.split("\n5. ")[1]
        t = json.dumps(f, indent=1, ensure_ascii=False)
        main_ += [line("fixture_main", k, "A", t, c["images"], v, tokens(t, low)), line("fixture_main", k, "B", bt, c["images"], v)]

    public = []
    # Right in two spellings; JSON against key=value; the readings differ; both wrong in the same way (a silent error); cannot be read.
    for i, (wanted, truth, a_text, b_text) in enumerate([
            ("total=<number>", {"total": 1250.5}, "total=1,250.50", "Total 1,250.50\nANSWER: total=1250.50"),
            ("name=<text>; date=<date|null>", {"name": "A. Tester", "date": None}, '{"name": "A. Tester", "date": null}', "Name A. Tester\nANSWER: name=A. TESTER; date=null"),
            ("colour=<text>", {"colour": "Blue"}, "colour=Green", "colour: Blue\nANSWER: colour=Blue"),
            ("count=<number>", {"count": 42}, "count=43", "ANSWER: count=43"), ("name=<text|null>", {"name": None}, "<IDK>", "ANSWER: <IDK>")], 1):
        public.append({"doc_id": f"FAKE-PUBLIC-{i}", "item_id": str(i), "half": "scanned_form" if i % 2 else "other", "question": "made up",
                       "response_format": f"Return exactly: {wanted}", "gold": "; ".join(f"{k}={'null' if x is None else x}" for k, x in truth.items()),
                       "gold_dict": truth, "pages": [1], "images": []})
        main_ += [line("fixture_main", f"FAKE-PUBLIC-{i}", r, t, [], toks=[[t, -0.001]] if r == "A" else None) for r, t in (("A", a_text), ("B", b_text))]

    (OUT / "data/pages").mkdir(parents=True, exist_ok=True)
    (OUT / "cache").mkdir(exist_ok=True)
    (OUT / "configs").mkdir(exist_ok=True)
    for p, data in files.items():
        (ROOT / p).write_bytes(data)
    save = lambda p, s: (OUT / p).write_text(s, encoding="utf-8", newline="\n")
    jsonl = lambda xs: "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in xs)
    save("data/docset.json", json.dumps(docs, indent=1, ensure_ascii=False) + "\n")
    save("data/gold.jsonl", jsonl(gold))
    save("data/stress_manifest.json", json.dumps(stress, indent=1) + "\n")
    save("data/public_items.jsonl", jsonl(public))
    save("cache/FIXTURE_main.jsonl", jsonl(main_))
    save("cache/FIXTURE_text.jsonl", jsonl(text))
    save("cache/FIXTURE_4bit.jsonl", jsonl(small))
    save("configs/thresholds.json", json.dumps({"min_token_prob": 0.95, "status": "FIXTURE value", "main_run": "fixture_main"}, indent=1) + "\n")
    (OUT / "data/hashes.json").unlink(missing_ok=True)
    sys.path.insert(0, str(ROOT))
    from eval.score import Paths
    from scripts import freeze
    print(freeze.write(Paths.for_fixture(ROOT)))


if __name__ == "__main__":
    main()
