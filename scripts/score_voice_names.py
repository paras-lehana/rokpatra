"""Did the medicine names that Shrutam-2 wrote down reach the person? Counts the transcripts of kaggle/run_voice_names.py. Needs Node, no graphics card.

  python scripts/score_voice_names.py FOLDER                 FOLDER holds transcripts.jsonl and run.json
  python scripts/score_voice_names.py FOLDER --json FILE     also writes the counts

Everything below was written down on 28 December 2026, before any clip existed, and is not changed after the first result.

THE LIST is data/voice_names.json: 72 sentences in 10 languages, 66 with medicines (106 names, 51 different ones, all in the registry) and 6 with none.
  - Hindi: the 20 questions of data/voice_questions.json, written before this test was planned; then 16 more products of the registry, 14 of them as bare names,
    because the voice box asks for the names only. Among them are names that are easily mixed up and names that stand in many orders.
  - Marathi, Bengali, Tamil, Telugu: the 5 questions each of data/voice_questions.json.
  - Gujarati, Kannada, Malayalam, Punjabi, Odia: nimesulide, and glimepiride with metformin.
  - Names that are said together stand together in one order.
Every sentence is said in two voices and heard twice, without noise and with light noise: 288 files, 424 names said.

THE MATCHER is the one the phone uses: understand() in app/heard.js, with the phone's own list of names. It gets the transcript and nothing else.
For each part of the sentence that sounds like a medicine the person sees a short list, at most five names, best first, with "None of these" at the end.

THE MEASURE. Every name that was said falls into exactly one box:
  first     the right name is the first of its short list
  listed    the right name is in its short list, but another name stands above it
  other     only other names are offered in its place
  nothing   nothing is offered in its place
"In the list the person sees" is first + listed. "A wrong name on top" is listed + other. A list counts for one name only, because the person can tap one name of it.
A list that belongs to no name that was said is an extra: a medicine that nobody said. The sentences without a medicine are there for this.
The number to quote is "in the list the person sees", without and with noise, over all languages. "first" and "other" are always quoted beside it, and Hindi on its own.
A file without a transcript is no hit and no miss: it is counted as missing, and a run with missing files says so in its first line.

WHAT IT CANNOT SAY. The speech was made by a computer and is clearer than a person in a shop. A mistake can also come from Sooktam 2 saying a name badly.
The two voices are two recordings of BharatGen, so Shrutam-2 may know them. No speaker of these languages has checked the sentences.
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kaggle"))
from run_voice_names import LANGUAGES, NOISES, VOICES, fingerprint  # noqa: E402

BOXES = ("first", "listed", "other", "nothing")
SHOWN = 5                                              # FEW in app/voicebox.js: further names open with a tap
IN_WORDS = {"quiet": "without noise", "noisy": "with light noise"}
PHONE = """
import { readFileSync } from 'node:fs';
const [{ buildIndex, GROUP_NAMES }, { understand }] = await Promise.all(process.argv.slice(1).map(file => import(file)));
const { registry, texts } = JSON.parse(readFileSync(0, 'utf8'));
const names = [...buildIndex(registry).known].filter(n => !GROUP_NAMES.has(n)).sort();         // as in app/app.js
process.stdout.write(JSON.stringify(texts.map(text => understand(text, [], names, registry.aliases).groups.map(g => ({ heard: g.heard, names: g.names })))));
"""


def matcher(texts, root=ROOT):
    """For each transcript what the phone asks: [{"heard": words, "names": [best first]}, ...]"""
    registry = json.loads((root / "app/registry.json").read_text(encoding="utf-8"))
    files = [(root / "app" / name).as_uri() for name in ("engine.js", "heard.js")]
    done = subprocess.run(["node", "--input-type=module", "-e", PHONE, *files], input=json.dumps({"registry": registry, "texts": texts}), capture_output=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit("The phone's matcher did not run: " + done.stderr[-600:])
    return json.loads(done.stdout)


def judge(said, groups):
    """([box for each name that was said], [the lists that belong to none of them])"""
    left, boxes = [g["names"][:SHOWN] for g in groups], [None] * len(said)
    for box, right in (("first", lambda names, name: names[0] == name), ("listed", lambda names, name: name in names)):
        for i, name in enumerate(said):
            mine = next((g for g in left if boxes[i] is None and right(g, name)), None)
            if mine:
                boxes[i] = box
                left.remove(mine)
    for i, box in enumerate(boxes):                    # what is offered in place of a missing name: the lists that are left, in the order they were heard
        if box is None:
            boxes[i] = "other" if left else "nothing"
            left = left[1:]
    return boxes, left


def count(rows):
    """{first, listed, other, nothing, names, extra, files} over some transcripts that judge() has seen"""
    boxes = Counter(box for r in rows for box in r["boxes"])
    return {**{b: boxes[b] for b in BOXES}, "names": boxes.total(), "extra": sum(len(r["extra"]) for r in rows), "files": len(rows)}


def score(folder, sentences, match=matcher):
    folder = Path(folder)
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if run["list_sha256"] != fingerprint(sentences):
        raise SystemExit("These transcripts were made from another list of sentences than data/voice_names.json. Nothing is counted.")
    lines = [json.loads(line) for line in (folder / "transcripts.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    said, rows = {s["id"]: s for s in sentences}, {}
    for r in lines:
        if "heard" in r:
            rows[r["id"], r["voice"], r["noise"]] = dict(r, names=said[r["id"]]["names"], text=said[r["id"]]["text"], lang=said[r["id"]]["lang"])
    rows, planned = list(rows.values()), len(sentences) * len(VOICES) * len(NOISES)
    if not rows:
        raise SystemExit("There is no transcript to count.")
    for row, groups in zip(rows, match([r["heard"] for r in rows]), strict=True):
        row["offered"] = [{"heard": g["heard"], "names": g["names"][:SHOWN]} for g in groups]
        row["boxes"], row["extra"] = judge(row["names"], groups)
    written = [dict(names=s["names"], **dict(zip(("boxes", "extra"), judge(s["names"], g)))) for s, g in zip(sentences, match([s["text"] for s in sentences]), strict=True)]
    names, none = [r for r in rows if r["names"]], [r for r in rows if not r["names"]]
    part = lambda keep: {noise: count([r for r in names if r["noise"] == noise and keep(r)]) for noise in NOISES}  # noqa: E731
    return dict(
        speech=run["speech"], models=run["models"], dry=run.get("dry"), planned=planned, heard=len(rows), missing=planned - len(rows), stopped=run.get("stopped"), sample=run.get("sample"),
        sentences=len(sentences), languages=len({r["lang"] for r in rows}), all=part(lambda r: True),
        by_language={lang: part(lambda r: r["lang"] == lang) for lang in LANGUAGES if any(r["lang"] == lang for r in names)},
        by_voice={voice: part(lambda r: r["voice"] == voice) for voice in VOICES},
        without_a_medicine={noise: count([r for r in none if r["noise"] == noise]) for noise in NOISES},
        as_written=count([w for w in written if w["names"]]),
        mistakes=[{k: r[k] for k in ("id", "lang", "voice", "noise", "names", "text", "heard", "offered", "boxes")} for r in sorted(rows, key=lambda r: (r["id"], r["voice"], r["noise"]))
                  if r["extra"] or set(r["boxes"]) - {"first"}])


def public_words(result):
    """The sentences for a page, in English and Hindi. They always say that no person spoke."""
    q, n, few = result["all"]["quiet"], result["all"]["noisy"], result["missing"]
    seen = lambda c: c["first"] + c["listed"]  # noqa: E731
    en = (f"A computer voice (Sooktam 2) said medicine names in {result['languages']} Indian languages, and Shrutam-2 wrote them down. Without noise the right name was in the list "
          f"that you see {seen(q)} of {q['names']} times, and {q['first']} times on top. With light noise: {seen(n)} of {n['names']}, and {n['first']} on top. "
          f"Only wrong names were offered {q['other']} times without noise and {n['other']} times with it. No person spoke, so this does not show how well it hears people in a shop.")
    hi = (f"कंप्यूटर की आवाज़ (Sooktam 2) ने {result['languages']} भारतीय भाषाओं में दवाओं के नाम बोले और Shrutam-2 ने उन्हें लिखा। बिना शोर के, {q['names']} में से {seen(q)} बार सही नाम "
          f"उस सूची में था जो आपको दिखती है, और {q['first']} बार सबसे ऊपर। हल्के शोर में, {n['names']} में से {seen(n)} बार सूची में, और {n['first']} बार सबसे ऊपर। "
          f"सिर्फ़ गलत नाम बिना शोर के {q['other']} बार और शोर में {n['other']} बार दिखे। यह किसी इंसान की आवाज़ नहीं थी, इसलिए इससे यह पता नहीं चलता कि दुकान में बोलने वालों को यह कितना सही सुनता है।")
    if few:
        en += f" {few} of {result['planned']} recordings are missing from this count."
        hi += f" {result['planned']} में से {few} रिकॉर्डिंग इस गिनती में नहीं हैं।"
    return en, hi


def report(result):
    out = ["THIS IS A DRY RUN: " + result["dry"]] if result["dry"] else []
    out += [f"{result['heard']} of {result['planned']} files have a transcript." + (f" NOT COMPLETE: {result['missing']} are missing ({result['stopped'] or 'failed'})." if result["missing"] else ""),
            "The speech was made by a computer (Sooktam 2), no person spoke. It is clearer than a person in a shop.",
            *([f"Shrutam-2 on its own sample recording: {result['sample']['heard']}"] if result["sample"] else []), "",
            f"{'':<30}{'names said':>11}{'in the list':>13}{'first':>8}{'wrong on top':>14}{'only wrong':>12}{'nothing':>9}{'extra':>7}"]

    def line(title, c):
        out.append(f"{title:<30}{c['names']:>11}{c['first'] + c['listed']:>13}{c['first']:>8}{c['listed'] + c['other']:>14}{c['other']:>12}{c['nothing']:>9}{c['extra']:>7}")
    for noise, words in IN_WORDS.items():
        line("All, " + words, result["all"][noise])
    for lang, parts in result["by_language"].items():
        for noise, words in IN_WORDS.items():
            line(f"{LANGUAGES[lang]}, {words}", parts[noise])
    for voice, parts in result["by_voice"].items():
        for noise, words in IN_WORDS.items():
            line(f"Voice {voice}, {words}", parts[noise])
    line("The sentences as written", result["as_written"])
    for noise, words in IN_WORDS.items():
        c = result["without_a_medicine"][noise]
        out.append(f"No medicine said, {words}: {c['files']} files, {c['extra']} times a medicine was offered.")
    out += ["", f"Files with a mistake: {len(result['mistakes'])}"]
    for m in result["mistakes"]:
        offered = "; ".join(f"{g['heard']} -> {', '.join(g['names'])}" for g in m["offered"]) or "nothing"
        out += [f"  {m['id']} voice {m['voice']}, {m['noise']}: said {' + '.join(m['names']) or 'no medicine'} [{', '.join(m['boxes'])}]",
                f"     sentence   {m['text']}", f"     transcript {m['heard']}", f"     offered    {offered}"]
    return "\n".join([*out, "", "For a page:", *public_words(result)])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", help="the output of kaggle/run_voice_names.py")
    ap.add_argument("--json", metavar="FILE", help="write the counts to this file")
    a = ap.parse_args(argv)
    result = score(a.folder, json.loads((ROOT / "data/voice_names.json").read_text(encoding="utf-8"))["sentences"])
    print(report(result))
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
