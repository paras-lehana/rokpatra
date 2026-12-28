"""Make one HTML file in which a person can check labels against the printed page.

    python scripts/label_check_page.py            writes results/label_check.html

20 documents: every test scan and six digital ones. Page images are inside the file, so it opens offline and can be
sent to a checker. Answers stay in the checker's browser until they press Download, which saves them as JSON.
The six digital documents were picked because their labels were hard to settle or matter most in the app. They are
not a random sample, so do not quote the share marked right as the accuracy of all digital labels.
"""
import argparse
import base64
import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DIGITAL = ["SO-6091E-2025", "SO-697E-2019", "SO-4595E-2026", "SO-3266E-2024", "SO-6161E-2018", "GSR-255E-2021"]
ASK = ["notification_no", "order_date", "action", "drugs", "scope", "acts_on"]
# Page on which the English text of the notification starts. The viewer opens there.
ENGLISH_PAGE = {"GSR-377E-2013": 2, "GSR-378E-2013": 2, "GSR-520E-2013": 3, "GSR-425E": 2, "SO-6091E-2025": 2,
                "SO-697E-2019": 2, "SO-4595E-2026": 2, "SO-3266E-2024": 2, "SO-6161E-2018": 2, "GSR-255E-2021": 2}
MAX_BYTES = 5_900_000


def load():
    gold = {}
    raw = (ROOT / "data/gold.jsonl").read_bytes()
    for line in raw.decode("utf-8").splitlines():
        if line.strip():
            g = json.loads(line)
            gold[g["doc_id"]] = g
    docset = {d["doc_id"]: d for d in json.loads((ROOT / "data/docset.json").read_text(encoding="utf-8"))}
    ids = [i for i, d in docset.items() if d["set"] == "test_scan"] + DIGITAL
    missing = [i for i in ids if i not in gold or i not in docset]
    if missing:
        raise SystemExit(f"no label or page for: {', '.join(missing)}")
    return ids, gold, docset, hashlib.sha256(raw).hexdigest()


def jpeg(path, width, quality):
    im = Image.open(path).convert("L")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build(width, quality):
    ids, gold, docset, sha = load()
    docs = []
    for i in ids:
        g = gold[i]
        # Legal section is asked only where the two AI readers differed on it.
        ask = ASK + [f for f in g["changed_in_adjudication"] if f not in ASK]
        docs.append({"id": i, "set": g["set"], "fields": g["fields"], "ask": ask, "start": ENGLISH_PAGE.get(i, 1),
                     "settled": g["changed_in_adjudication"], "note": g["label_note"],
                     "pages": [jpeg(ROOT / p, width, quality) for p in docset[i]["images"]]})
    data = json.dumps({"labels_sha256": sha, "docs": docs}, ensure_ascii=False).replace("<", "\\u003c")
    return HTML.replace("/*DATA*/", data), docs


HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RokPatra label check</title>
<style>
:root{--ink:#1d2430;--soft:#5a6475;--line:#d5dae2;--bg:#f3f4f7;--card:#fff;--pick:#1f4e96;--bad:#9c2323;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;height:100dvh;display:flex;flex-direction:column;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,"Segoe UI",sans-serif}
button,input,textarea,select{font:inherit;color:inherit}
button{min-height:40px;padding:6px 14px;border:1px solid #aab2c0;border-radius:6px;background:#fff;cursor:pointer}
button:hover{border-color:var(--ink)}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:3px solid #7aa5ea;outline-offset:1px}
header{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;padding:10px 16px;background:var(--card);border-bottom:1px solid var(--line)}
h1{font-size:17px;margin:0}
#progress{color:var(--soft);font-variant-numeric:tabular-nums}
header .grow{flex:1}
#who{width:150px;min-height:40px;padding:6px 10px;border:1px solid #aab2c0;border-radius:6px}
.main{background:var(--pick);border-color:var(--pick);color:#fff}
main{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) minmax(360px,440px)}
#left{min-width:0;min-height:0;display:flex;flex-direction:column;border-right:1px solid var(--line)}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px 12px;background:var(--card);border-bottom:1px solid var(--line)}
.bar button{min-height:36px;padding:4px 11px}
.bar .grow{flex:1}
#jump{display:flex;flex-wrap:wrap;gap:6px}
#pages{flex:1;min-height:0;overflow:auto;padding:12px;background:#dfe3ea}
#pages figure{margin:0 0 16px}
#pages figcaption{font-size:14px;color:var(--soft);margin-bottom:4px}
#pages img{display:block;width:100%;height:auto;background:#fff;border:1px solid #c3c9d4}
#right{min-height:0;overflow:auto;padding:14px 16px 24px;background:var(--card)}
.nav{display:flex;gap:8px;align-items:center;margin-bottom:12px}
.nav select{flex:1;min-width:0;min-height:40px;border:1px solid #aab2c0;border-radius:6px;background:#fff;padding:4px 8px}
.hint{color:var(--soft);font-size:14px;margin:0 0 12px}
.field{border-top:1px solid var(--line);padding:12px 0}
.field h2{font-size:15px;margin:0}
.field .where{color:var(--soft);font-size:14px;margin:1px 0 6px}
.value{font-size:17px;overflow-wrap:anywhere;margin:0 0 9px}
.value ul{margin:0;padding-left:20px}
.value small{display:block;color:var(--soft);font-size:14px}
.pick{display:flex;gap:8px}
.pick button{flex:1}
.pick button[aria-pressed=true]{color:#fff;font-weight:600}
.pick .r[aria-pressed=true]{background:var(--pick);border-color:var(--pick)}
.pick .w[aria-pressed=true]{background:var(--bad);border-color:var(--bad)}
.says{margin-top:8px}
label{display:block;font-size:14px;color:var(--soft);margin-bottom:3px}
.says input,textarea{width:100%;border:1px solid #aab2c0;border-radius:6px;padding:8px 10px;background:#fff}
textarea{min-height:76px;resize:vertical}
details{border-top:1px solid var(--line);padding:10px 0;font-size:14px}
summary{cursor:pointer;min-height:28px}
.foot{display:flex;gap:8px;margin-top:14px}
.foot button{flex:1}
[hidden]{display:none!important}
@media (max-width:820px){
 body{height:auto;min-height:100dvh}
 main{display:block}
 #left{border-right:0}
 #pages{height:56dvh;flex:none}
 #right{overflow:visible}
 header .grow{display:none}
}
</style>
</head>
<body>
<header>
 <h1>RokPatra label check</h1>
 <span id="progress" role="status"></span>
 <span class="grow"></span>
 <input id="who" placeholder="Your initials" aria-label="Your initials" autocomplete="off">
 <button id="save" class="main">Download answers</button>
</header>
<main>
 <section id="left" aria-label="Page image">
  <div class="bar"><span id="jump"></span><span class="grow"></span>
   <button id="out" aria-label="Zoom out">&minus;</button><button id="fit">Fit</button><button id="in" aria-label="Zoom in">+</button></div>
  <div id="pages" tabindex="0" aria-label="Pages, scroll to read"></div>
 </section>
 <section id="right" aria-label="Labels">
  <div class="nav"><button id="prev">Back</button><select id="pickdoc" aria-label="Document"></select><button id="next">Next</button></div>
  <p class="hint" id="hint"></p>
  <div id="fields"></div>
  <div class="field"><label for="note">Note on this document</label><textarea id="note"></textarea></div>
  <details><summary>Also labelled, not asked here</summary><p id="also"></p></details>
  <details><summary>What the AI readers noted</summary><p id="ainote"></p></details>
  <div class="foot"><button id="prev2">Back</button><button id="next2" class="main">Next document</button></div>
 </section>
</main>
<script type="application/json" id="data">/*DATA*/</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent), docs = D.docs, $ = id => document.getElementById(id);
const KEY = 'rokpatra-label-check-' + D.labels_sha256.slice(0, 12);
const NAMES = {
 notification_no: ['Notification number', 'At the start of the English notification'],
 order_date: ['Order date', 'The line "New Delhi, the ..." above the number'],
 action: ['What the order does', 'From the sentence with "hereby"'],
 drugs: ['Drugs', 'Every drug and ingredient, spelled as printed'],
 scope: ['Who, what use, form or exception', 'Short on purpose. Duties on the maker are left out'],
 acts_on: ['Earlier order it changes or cancels', 'Only the order acted upon, not the footnote history'],
 legal_section: ['Section of the Act this order says it uses', 'Not a section printed only for an earlier order'],
 publication_date: ['Masthead date', '']
};
const ACTION = {prohibit: 'Bans making, selling or importing', suspend: 'Suspends', restrict: 'Restricts: a condition or label warning applies',
 revoke: 'Cancels or lifts an earlier order', amend: 'Changes an earlier drug order; no new ban, and the ban is not lifted',
 correct: 'Corrects a mistake in an earlier order', draft: 'Draft, asks for objections', none: 'Not about banning, restricting or lifting a ban'};
const EMPTY = {drugs: 'None. The order names no drug', scope: 'None stated', acts_on: 'None', legal_section: 'None stated', notification_no: 'None', publication_date: 'Masthead page not included'};
let state = {at: 0, who: '', docs: {}}, zoom = 100;
try { state = Object.assign(state, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) {}
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };
const of = id => state.docs[id] || (state.docs[id] = {answers: {}, note: ''});
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
const day = iso => { const [y, m, d] = iso.split('-').map(Number);
 return d + ' ' + ['January','February','March','April','May','June','July','August','September','October','November','December'][m - 1] + ' ' + y; };
const total = docs.reduce((n, d) => n + d.ask.length, 0);
const answered = d => d.ask.filter(f => (of(d.id).answers[f] || {}).verdict).length;

function value(field, v) {
 const box = el('div', null, 'value');
 if (v == null || (Array.isArray(v) && !v.length)) { box.textContent = EMPTY[field] || 'Not stated'; return box; }
 if (field === 'order_date' || field === 'publication_date') box.textContent = day(v);
 else if (field === 'action') { box.textContent = v; box.append(el('small', ACTION[v])); }
 else if (field === 'drugs') { const ul = el('ul'); for (const x of v) { const li = el('li', x.ingredients.map(i => i.name + (i.strength ? ' ' + i.strength : '')).join(' + '));
   if (x.text !== li.textContent) li.append(el('small', 'Printed: ' + x.text)); ul.append(li); } box.append(ul); }
 else if (field === 'acts_on') box.textContent = v.map(x => x.notification_no + ' of ' + (x.date ? day(x.date) : 'no date')).join('; ');
 else box.textContent = v;
 return box;
}
function count() {
 const done = docs.reduce((n, d) => n + answered(d), 0);
 $('progress').textContent = done + ' of ' + total + ' answered';
 [...$('pickdoc').options].forEach((o, i) => { const d = docs[i], a = answered(d);
  o.textContent = (i + 1) + '. ' + d.id + (a === d.ask.length ? ' (done)' : a ? ' (' + a + ' of ' + d.ask.length + ')' : ''); });
}
function setZoom(z) { zoom = Math.min(300, Math.max(60, z)); document.querySelectorAll('#pages img').forEach(i => i.style.width = zoom + '%'); }
function goPage(n) { const p = $('pages'), f = p.children[n - 1]; if (f) p.scrollTop = f.offsetTop - p.offsetTop - 6; }

function show(i) {
 state.at = Math.min(docs.length - 1, Math.max(0, i)); keep();
 const d = docs[state.at], mine = of(d.id);
 $('pages').replaceChildren(...d.pages.map((src, k) => { const f = el('figure'), im = new Image();
  im.src = src; im.alt = d.id + ', page ' + (k + 1); f.append(el('figcaption', 'Page ' + (k + 1) + ' of ' + d.pages.length), im); return f; }));
 $('jump').replaceChildren(...d.pages.map((_, k) => { const b = el('button', 'Page ' + (k + 1)); b.onclick = () => goPage(k + 1); return b; }));
 setZoom(zoom);
 Promise.all([...document.querySelectorAll('#pages img')].map(im => im.decode().catch(() => {}))).then(() => { if (docs[state.at] === d) { $('pages').scrollLeft = 0; goPage(d.start); } });
 $('hint').textContent = 'The English text starts on page ' + d.start + '.' + (d.id.includes('600E') || d.id.includes('3266E') ? ' There are two orders here. Check the first English one.' : '') +
  ' If you cannot tell, leave it blank and say why in the note.';
 $('fields').replaceChildren(...d.ask.map(f => {
  const box = el('div', null, 'field'), row = el('div', null, 'pick'), says = el('div', null, 'says');
  const r = el('button', 'Right', 'r'), w = el('button', 'Wrong', 'w'), inp = el('input'), lab = el('label', 'What does the page say?');
  row.setAttribute('role', 'group'); row.setAttribute('aria-label', NAMES[f][0]);
  inp.id = 'says-' + f; lab.htmlFor = inp.id; inp.autocomplete = 'off'; says.append(lab, inp);
  const paint = () => { const a = mine.answers[f] || {}; r.setAttribute('aria-pressed', a.verdict === 'right'); w.setAttribute('aria-pressed', a.verdict === 'wrong');
   says.hidden = a.verdict !== 'wrong'; inp.value = a.page_says || ''; };
  const set = v => { const a = mine.answers[f] || {}; a.verdict = a.verdict === v ? null : v; a.at = new Date().toISOString(); mine.answers[f] = a; keep(); paint(); count(); };
  r.onclick = () => set('right'); w.onclick = () => { set('wrong'); if (!says.hidden) inp.focus(); };
  inp.oninput = () => { mine.answers[f].page_says = inp.value; keep(); };
  row.append(r, w); box.append(el('h2', NAMES[f][0]), el('p', NAMES[f][1], 'where'), value(f, d.fields[f]), row, says); paint(); return box;
 }));
 $('note').value = mine.note;
 $('also').textContent = ['publication_date', 'legal_section'].filter(f => !d.ask.includes(f)).map(f => NAMES[f][0] + ': ' + value(f, d.fields[f]).textContent).join('. ') + '. If one is wrong, say so in the note.';
 $('ainote').textContent = (d.note || 'Nothing.') + (d.settled.length ? ' The two AI readers differed on: ' + d.settled.map(f => NAMES[f][0].toLowerCase()).join(', ') + '.' : '');
 $('pickdoc').value = state.at; $('right').scrollTop = 0;
 $('prev').disabled = $('prev2').disabled = state.at === 0; $('next').disabled = $('next2').disabled = state.at === docs.length - 1;
 count();
}
function answers() {
 const rows = docs.flatMap(d => d.ask.map(f => { const a = of(d.id).answers[f] || {};
  return {doc_id: d.id, set: d.set, field: f, label: d.fields[f], verdict: a.verdict || null, page_says: a.verdict === 'wrong' ? (a.page_says || '') : null, answered_at: a.verdict ? a.at : null}; }));
 const n = v => rows.filter(r => r.verdict === v).length;
 return {kind: 'rokpatra-label-check', labels_sha256: D.labels_sha256, checked_by: state.who.trim() || null, downloaded_at: new Date().toISOString(),
  counts: {asked: rows.length, right: n('right'), wrong: n('wrong'), not_answered: n(null)},
  notes: docs.filter(d => of(d.id).note.trim()).map(d => ({doc_id: d.id, note: of(d.id).note.trim()})), answers: rows};
}
$('save').onclick = () => {
 if (!state.who.trim()) { $('who').focus(); $('progress').textContent = 'Add your initials first, then download.'; return; }
 const a = el('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(answers(), null, 1)], {type: 'application/json'}));
 a.download = 'label_check_answers.json'; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); count();
};
$('who').value = state.who; $('who').oninput = () => { state.who = $('who').value; keep(); count(); };
$('note').oninput = () => { of(docs[state.at].id).note = $('note').value; keep(); };
$('pickdoc').append(...docs.map((d, i) => { const o = el('option'); o.value = i; return o; }));
$('pickdoc').onchange = () => show(+$('pickdoc').value);
$('prev').onclick = $('prev2').onclick = () => show(state.at - 1);
$('next').onclick = $('next2').onclick = () => { show(state.at + 1); if (innerWidth <= 820) scrollTo(0, 0); };
$('in').onclick = () => setZoom(zoom + 30); $('out').onclick = () => setZoom(zoom - 30); $('fit').onclick = () => setZoom(100);
show(state.at);
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "results/label_check.html"))
    out = Path(ap.parse_args().out)
    for width, quality in ((1240, 45), (1240, 35), (1100, 40), (1100, 32), (1000, 35), (1000, 28)):
        html, docs = build(width, quality)
        size = len(html.encode("utf-8"))
        if size <= MAX_BYTES:
            break
    else:
        raise SystemExit(f"page is {size / 1e6:.1f} MB even at the smallest image size")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    print(f"{out}: {len(docs)} documents, {sum(len(d['pages']) for d in docs)} pages, "
          f"{sum(len(d['ask']) for d in docs)} questions, {size / 1e6:.2f} MB (images {width} px wide, JPEG {quality})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
