// app/engine.js must answer exactly like rokpatra/lookup.py. 2,000 made-up questions go through both and the whole answers are compared.
// Needs Python (PYTHON=<path>, default "python", standard library only). SEED=<n> tries other questions.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { check } from '../../app/engine.js';

const root = fileURLToPath(new URL('../../', import.meta.url)), file = root + 'registry/registry.json', python = process.env.PYTHON || 'python';
const why = !existsSync(file) ? 'no registry yet' : spawnSync(python, ['--version'], { timeout: 15000 }).status !== 0 ? 'no Python' : false;
const RUN = `import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
from rokpatra.lookup import check
reg = json.load(open(sys.argv[1] + "registry/registry.json", encoding="utf-8"))
json.dump([check(q, reg, on) for q, on in json.load(sys.stdin)], sys.stdout, ensure_ascii=False)`;

test('engine.js and lookup.py give the same answers', { skip: why }, () => {
  const reg = JSON.parse(readFileSync(file, 'utf8'));
  let seed = Number(process.env.SEED || 7);
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648, pick = a => a[Math.floor(rnd() * a.length)];
  const names = [...new Set([...reg.entries.flatMap(e => e.ingredients.map(i => i.name)), ...Object.keys(reg.aliases)]), 'nimesulid', 'xyzomab', 'cetrizine'];
  const strengths = ['', ' 100 mg', ' 200mg', ' 0.2 g', ' 15mg', ' 1 mg', ' 1000 mg', ' 500 mcg', ' above 100 mg', ' 2%', ' 5 IU', ' (10 mg)', ' 1mg/2mg', ' १०० मिग्रा', ' 325 milligram'];
  const tails = ['', ' tablet', ' dispersible tablets', ' SR tablets', ' syrup for child', ' injection for cow', ' for adult', ' for a child of 8', ' 6 months old', ' for 11 years', ' गोली', ' बच्चे के लिए', ' is banned?',
    ' immediate release tablet', ' oral', ' eye drops', ' kit', ' पशु के लिए', ' IP',
    ' DT', ' film coated tablet', ' not dispersible tablet', ' mouth dissolving tablet', ' enteric coated tablet', ' non enteric coated capsules', ' ear drops', ' eye/ear drops', ' ear drops, eye drops', ' drops, tablets', ' eye ointment',
    ' skin ointment', ' topical spray', ' nasal spray', ' tonic', ' oral liquid', ' for a dog', ' for cattle', ' for cattle and dogs', ' for animals', ' कुत्ते के लिए', ' गाय के लिए', ' घुलनशील टैबलेट', ' कान की ड्रॉप्स', ' SR and IR tablets'];
  const groups = ['antihistamine', 'bronchodilators', 'anti-tussive', 'vitamins', 'pain killer', 'antacids', 'sulfa drugs', 'essential oils', 'ayurvedic medicine', 'आयुर्वेदिक दवा', 'laxative', 'penicillin', 'alcohol', 'herbal'];
  const kits = ['TB test kit', 'serological test for tuberculosis', 'टीबी टेस्ट किट', 'malaria rapid test', 'malaria antibody card', 'मलेरिया जांच', 'TB kit', 'tuberculosis IgG ELISA', 'malaria antigen test'];
  const steps = [...new Set(reg.entries.flatMap(e => e.chain).filter(c => c.no).map(c => `${c.no}|${c.date}`))];
  const joins = [' + ', ' and ', ', ', ' & ', '/', ' और ', ' with '];
  const asks = Array.from({ length: 2000 }, () => {
    const on = rnd() < 0.3 ? pick(['2012-01-01', '2016-03-12', '2017-06-01', '2018-10-01', '2020-05-05', '2026-01-09', '2009-01-01', '2025-12-29']) : null, r = rnd(), n = 1 + Math.floor(rnd() * 3);
    if (rnd() < 0.25) return [{ ingredients: Array.from({ length: n }, () => ({ name: pick(names), strength: pick(strengths).trim() || null })), species: pick([null, 'human', 'animal']), age: pick([null, 3, 8, 12, 18]),
      form: pick([null, 'tablet', 'syrup', 'injection', 'drops', 'kit', 'oral', 'dispersible tablet', 'plain tablet', 'ear drops', 'skin ointment', 'topical spray', 'tonic']), release: pick([null, 'modified', 'immediate']),
      coat: pick([null, null, 'enteric', 'none']), animal: pick([null, null, 'food', 'other']) }, on];
    const e = pick(reg.entries);
    if (r < 0.03) return [pick(kits) + pick(['', ' kit', ' for human']), on];
    if (r < 0.08) return [[pick(groups), pick(rnd() < 0.5 ? groups : names)].slice(0, n).join(pick(joins)) + pick(tails), on];
    if (r < 0.14) { const [no, day] = pick(steps).split('|'); return [pick([no, `${no} of ${day.slice(0, 4)}`, no.replace(/[.\s]/g, '')]), rnd() < 0.3 ? day : on]; }
    if (r < 0.2) return [pick([e.no, `${e.no} ${e.date.slice(0, 4)}`, e.no.replace(/[.\s]/g, ''), 'S.O. 99999(E)', 'so 4595', 'GSR 82(E) dated 10.02.2011']), on];
    let list = Array.from({ length: n }, () => pick(names) + pick(strengths));
    if (r < 0.6) {
      list = e.ingredients.map(i => { const s = Array.isArray(i.strength) ? pick(i.strength) : i.strength; return i.name + (s && rnd() < 0.7 ? ` ${s.value} ${s.unit}` : rnd() < 0.3 ? pick(strengths) : ''); });
      if (rnd() < 0.2) list.push(pick(names));
      if (rnd() < 0.15) list.pop();
    }
    return [list.join(pick(joins)) + pick(tails), on];
  });
  const py = spawnSync(python, ['-c', RUN, root], { input: JSON.stringify(asks), encoding: 'utf8', maxBuffer: 1 << 28, timeout: 60000 });
  assert.equal(py.status, 0, py.stderr);
  JSON.parse(py.stdout).forEach((want, i) => assert.deepEqual(JSON.parse(JSON.stringify(check(asks[i][0], reg, asks[i][1]))), want, JSON.stringify(asks[i])));
});
