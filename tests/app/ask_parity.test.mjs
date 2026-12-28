// The question page and the message reply answer the same in JavaScript and in Python. Made-up questions go through both and the whole answers are compared.
// Needs Python (PYTHON=<path>, default "python", standard library only). SEED=<n> tries other questions.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { unitName } from '../../app/engine.js';
import { ask } from '../../work/lib/ask.js';
import { reply } from '../../work/lib/message.js';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = process.env.PYTHON || 'python', files = ['registry/registry.json', 'work/ask/passages.json'];
const why = !files.every(f => existsSync(root + f)) ? 'no registry or passages yet' : spawnSync(python, ['--version'], { timeout: 15000 }).status !== 0 ? 'no Python' : false;
const RUN = `import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
from rokpatra.messages import reply
from rokpatra.search import ask
reg, passages = (json.load(open(sys.argv[1] + f, encoding="utf-8")) for f in sys.argv[2:])
json.dump([[ask(q, reg, passages, on), reply(q, reg, None, on)] for q, on in json.load(sys.stdin)], sys.stdout, ensure_ascii=False)`;

test('questions and messages: the same answer in both languages of the code', { skip: why }, () => {
  const [reg, passages] = files.map(f => JSON.parse(readFileSync(root + f, 'utf8')));
  let seed = Number(process.env.SEED || 5);
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648, pick = a => a[Math.floor(rnd() * a.length)];
  const cases = JSON.parse(readFileSync(root + 'data/lookup_cases.json', 'utf8')).cases.map(c => c.query).filter(q => typeof q === 'string');
  const names = [...new Set(reg.entries.flatMap(e => e.ingredients.map(i => i.name)))], steps = [...new Set(reg.entries.flatMap(e => e.chain).filter(c => c.no).map(c => `${c.no}|${c.date.slice(0, 4)}`))];
  const tails = ['', ' banned?', ' kya band hai', ' for dog', ' for gaay', ' tablet', ' dispersible tablet', ' SR tablet for adult', ' के लिए', ' कुत्ते के लिए', ' injection', ' why', ' drops', ' पर रोक', ' enteric coated', ' syrup for child of 3', ' for animals',
    ' on 1 May 2016', ' 31/01/2020', ' tablet 2017', ' in March 2016', ' before 2016', ' since 2018', ' mfg 05/2016 exp 04/2018', ' 15 सितंबर 2018 को', ' for adult on 1 May 2030'];
  const groups = ['antihistamine', 'bronchodilator', 'vitamins', 'painkiller', 'antacid', 'laxative', 'ayurvedic medicine', 'essential oil'];
  const make = () => {
    const r = rnd();
    if (r < 0.3) { const [no, y] = pick(steps).split('|'); return pick([no, `${no} ${y}`, `${no} kya hai`, `what happened to ${no}`]); }
    if (r < 0.4) return pick(groups) + pick([' + ', ' and ']) + pick([...names, ...groups]) + pick(tails);
    const e = pick(reg.entries), list = r < 0.8 ? e.ingredients.map(i => { const s = [i.strength].flat()[0]; return i.name + (s && rnd() < 0.6 ? ` ${s.value} ${unitName(s.unit)}` : rnd() < 0.2 ? ' 4 mg' : ''); }) : [pick(names), pick(names)];
    return list.join(pick([' + ', ', ', ' and '])) + pick(tails);
  };
  const asks = [...cases, ...Array.from({ length: 250 }, make)].map(q => [q, rnd() < 0.2 ? pick(['2017-01-15', '2012-01-01', '2018-10-01', '2026-01-09', '2018-07-15', '2009-01-01']) : null]);
  const py = spawnSync(python, ['-c', RUN, root, ...files], { input: JSON.stringify(asks), encoding: 'utf8', maxBuffer: 1 << 28, timeout: 90000 }), plain = x => JSON.parse(JSON.stringify(x));
  assert.equal(py.status, 0, py.stderr);
  JSON.parse(py.stdout).forEach(([answer, message], i) => {
    const [q, on] = asks[i];
    assert.deepEqual(plain(ask(q, reg, passages, on)), answer, `ask ${JSON.stringify(asks[i])}`);
    assert.deepEqual(plain(reply(q, reg, null, on)), message, `message ${JSON.stringify(asks[i])}`);
  });
});

test('a number of 2016, a strength no order names and the name of a group, in words', { skip: why }, () => {
  const [reg, passages] = files.map(f => JSON.parse(readFileSync(root + f, 'utf8'))), say = q => ask(q, reg, passages, null).text;
  assert.match(say('S.O. 815(E)'), /prohibited.*1 Dec 2016: set aside by the Delhi High Court; 15 Dec 2017: sent by the Supreme Court .*4711\(E\)/);
  assert.match(say('glimepiride 4 mg + pioglitazone 15 mg + metformin 500 mg'), /conditions name only certain strengths, and the one you wrote is not among them/);
  assert.match(say('antihistamine + bronchodilator'), /the name of a group, not of a medicine/);
});

test('ask and message say import only, the kind of animal, and what a past day means', { skip: why }, () => {
  const [reg, passages] = files.map(f => JSON.parse(readFileSync(root + f, 'utf8')));
  const say = (q, on = null, lang = null) => ask(q, reg, passages, on, lang).text, sms = (q, on = null, lang = null) => reply(q, reg, lang, on).text;
  for (const no of ['G.S.R. 433(E)', 'G.S.R. 884(E)', 'G.S.R. 1074(E)']) {
    assert.match(say(no), /import only/, no); assert.match(sms(no), /import only/, no);
    assert.match(say(no, null, 'hi'), /सिर्फ़ आयात/, no); assert.match(sms(no, null, 'hi'), /सिर्फ़ आयात/, no);
  }
  // An import order that names its drug is not "a whole class of medicines".
  for (const text of [say('ursodeoxycholic acid 300 mg tablet'), sms('ursodeoxycholic acid 300 mg tablet')]) { assert.match(text, /G\.S\.R\. 180\(E\) of 16 Mar 2020 stops import only: .*porcine/); assert.doesNotMatch(text, /whole class/); }
  for (const no of ['S.O. 2607(E)', 'S.O. 3339(E)']) assert.match(say(no) + sms(no), /(for food producing animals|kit).*\1/, no);
  assert.match(say('G.S.R. 411(E)', '2018-07-15'), /had not started on that day/); assert.match(say('G.S.R. 411(E)', '2018-04-20'), /had not been made on that day/);
  assert.match(say('G.S.R. 602(E)', '2018-07-15'), /had not started on that day/);
  const mix = 'clotrimazole + ofloxacin + lignocaine + glycerine and propylene glycol';
  assert.doesNotMatch(say(mix, '2018-09-15') + sms(mix, '2018-09-15'), /today/);
  // Colistin the day before its order: "not found in the orders we have read" would be wrong.
  for (const text of [say('colistin for cow', '2019-07-18'), sms('colistin for cow', '2019-07-18')]) { assert.match(text, /no order in force on that day/); assert.match(text, /S\.O\. 2607\(E\) of 19 Jul 2019/); assert.doesNotMatch(text, /not found/); }
  assert.match(say('S.O. 850(E) of 2018'), /S\.O\. 850\(E\) of 2018 is not among/);
  assert.match(say('diclofenac 75 mg injection multi dose vial'), /G\.S\.R\. 558\(E\)/);
});
