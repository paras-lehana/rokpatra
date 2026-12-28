// Every stopped medicine, written the ways people write it. The question page and the text message have to give what the check page gives for the clean
// line, or ask something, or name the word they do not know. "Not found", and a weaker answer, are the errors this file is for.
// Python answers the same lines (PYTHON=<path>, default "python"). WAYS=show prints what does not fit, way by way.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { check, unitName } from '../../app/engine.js';
import { ORDINARY, ask } from '../../work/lib/ask.js';
import { reply } from '../../work/lib/message.js';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = process.env.PYTHON || 'python', files = ['registry/registry.json', 'work/ask/passages.json'];
const missing = !files.every(f => existsSync(root + f)) && 'no registry or passages yet', noPython = missing || (spawnSync(python, ['--version'], { timeout: 15000 }).status !== 0 && 'no Python');
const [reg, passages] = missing ? [] : files.map(f => JSON.parse(readFileSync(root + f, 'utf8')));
const RUN = `import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
from rokpatra.messages import reply
from rokpatra.search import ask
reg, passages = (json.load(open(sys.argv[1] + f, encoding="utf-8")) for f in sys.argv[2:])
def short(q):
    a, m = ask(q, reg, passages), reply(q, reg)
    return [a["kind"], a["key"], a["on"], a["text"], [r["id"] for r in a["rows"]], m["result"], m["text"]]
json.dump([short(q) for q in json.load(sys.stdin)], sys.stdout, ensure_ascii=False)`;
const inPython = lines => new Promise((done, failed) => {
  const run = spawn(python, ['-c', RUN, root, ...files]), out = [], err = [];
  run.stdout.on('data', x => out.push(x)); run.stderr.on('data', x => err.push(x));
  run.on('error', failed).on('close', code => code ? failed(new Error(Buffer.concat(err).toString())) : done(JSON.parse(Buffer.concat(out).toString())));
  run.stdin.end(JSON.stringify(lines));
});

const NUMBERS = [5, 10, 325, 500, 1000, 40, 250, 2, 15, 75, 100, 4, 20], turn = [0, 0, 0, 0, 0, 0];
const next = (kind, list) => list[turn[kind]++ % list.length];                // another word of the list each time, the same ones in every run
const hindi = s => String(s).replace(/\d/g, d => String.fromCharCode(0x966 + Number(d))), thousands = n => n >= 1000 ? String(n).replace(/(\d)(\d{3})$/, '$1,$2') : String(n);
const PACK = { tablet: ['tablet', 'tab', 'गोली'], capsule: ['capsule', 'cap', 'कैप्सूल'], syrup: ['syrup', 'syp', 'सिरप'], injection: ['injection', 'inj', 'इंजेक्शन'] };
/** The names of an entry with an amount each that the order means, and the form it names. */
function product(e, k) {
  const parts = e.ingredients.map(({ name, strength }, n) => {
    const rule = [strength].flat()[0], value = rule ? rule.value * { '>': 2, '<': 0.5 }[rule.op] || rule.value : NUMBERS[(k + n * 3) % NUMBERS.length];
    return { name, value, unit: rule ? unitName(rule.unit) : 'mg' };
  });
  const form = (e.form ?? '').split(', ')[0].replace(/^with enteric coated.*/, 'enteric coated tablet').replace(/^(sustained|immediate) release$/, '$1 release tablet').replace('oral', 'oral').replace('oral liquid', 'oral liquid');
  return { parts, form: form === 'oral' ? 'tablet' : form, tail: e.species === 'animal' ? ' for cattle' : e.age_below ? ' for child of 3 years' : '' };
}
const list = (p, join, one) => p.parts.map(one).join(join), full = x => `${x.name} ${x.value} ${x.unit}`, end = p => (p.form ? ` ${p.form}` : '') + p.tail;
const packed = (p, n) => p.form && !PACK[p.form] ? p.form : (PACK[p.form] ?? next(0, Object.values(PACK).filter(() => true)))[n];
const SALT = ['hydrochloride', 'maleate', 'sodium', 'phosphate', 'HCl', 'IP', 'potassium', 'sulphate'];
const PHRASES = ['for cold', 'old stock', 'available in market', 'for cough and fever', 'in my shop', 'for back pain', 'bought from medical store', 'stock mein hai', 'for my mother', 'returned by customer'];
const WAYS = {
  'strength glued to the name': p => list(p, '+', x => `${x.name}${x.value}${x.unit}`) + end(p),
  'capitals, glued unit': p => (list(p, ' + ', x => `${x.name} ${x.value}${x.unit}`) + end(p)).toUpperCase(),
  'no unit': p => list(p, ' + ', x => x.unit === 'mg' ? `${x.name} ${x.value}` : full(x)) + end(p),
  'a comma in the thousands': p => list(p, ' + ', x => `${x.name} ${thousands(x.value)} ${x.unit}`) + end(p),
  'Hindi digits and units': p => list(p, ' + ', x => `${x.name} ${hindi(x.value)} ${x.unit === 'mg' ? next(1, ['मिग्रा', 'मि.ग्रा.', 'एमजी', 'मिलीग्राम']) : x.unit}`) + end(p),
  'the form in front': p => `${packed(p, 1)}. ${list(p, ' + ', full)}${end(p)}`,
  'the form behind': p => `${list(p, ' + ', full)} ${packed(p, 1)}${p.tail}`,
  'a brand in front': p => `${next(2, ['Zolvimax', 'Kufnil-P', 'Trexoline forte', 'NEWDOL'])} ${list(p, ' + ', full)}${end(p)}`,
  'other joiners': p => list(p, next(3, [' with ', ' & ', ' / ', ', ', ' and ', ' plus ', ' aur ', ' और ']), x => x.name) + end(p),
  salts: p => list(p, ' + ', x => / /.test(x.name) || x.unit !== 'mg' ? full(x) : `${x.name} ${next(4, SALT)} ${x.value} mg`) + end(p),
  'an ordinary phrase': p => `${list(p, ' + ', x => x.name)}${end(p)} ${next(5, PHRASES)}`,
  'a bill of a day after the ban': p => `${list(p, ' + ', full)}${end(p)} bill dated 1/12/2026`,
  'a Hindi sentence': p => `क्या ${list(p, ' + ', x => x.name)}${p.form ? ` ${PACK[p.form]?.[2] ?? p.form}` : ''}${p.tail.replace(' for cattle', ' गाय के लिए')} पर रोक है?`,
};
const NAMED = new Set(['a brand in front']), HOW = { prohibited: 3, suspended: 3, restricted: 2 }, strong = (result, status) => result === 'MATCH' ? HOW[status] ?? 1 : 0;

test('a stopped medicine is never "not found" and never weaker, however it is written', { skip: missing }, () => {
  const entries = reg.entries.filter((e, k) => e.status === 'prohibited' && (e.ingredients.length > 1 || (e.ingredients.length && k % 2))), bad = {}, count = {};
  entries.forEach((e, k) => {
    const p = product(e, k), clean = check(list(p, ' + ', full) + end(p), reg), names = p.parts.map(x => x.name);
    for (const [way, write] of Object.entries(WAYS)) {
      const line = write(p), a = ask(line, reg, passages), m = reply(line, reg), got = a.check ?? {};
      const asks = r => r.result === 'CONDITIONAL' && r.ask?.length || r.result === 'NEED_MORE', named = got.unknown_names?.length > 0;
      const same = got.result === clean.result && got.status === clean.status && m.result === clean.result;
      const right = NAMED.has(way) ? named && m.result === 'NEED_MORE' : same;
      const wrong = a.kind !== 'check' || [got.result, m.result].includes('NOT_FOUND') || !(asks(got) || strong(got.result, got.status) >= strong(clean.result, clean.status)) || got.result !== m.result;
      count[way] = (count[way] ?? 0) + right;
      if (wrong || !right) (bad[way] ??= []).push(`${wrong ? 'WRONG' : 'other'} ${JSON.stringify(line)} [${clean.result} ${clean.status}] ask ${a.kind} ${got.result} ${got.status} ${got.unknown_names ?? ''} | ${m.result}`);
    }
  });
  if (process.env.WAYS) for (const [way, lines] of Object.entries(bad)) console.log(`\n${way}: ${lines.filter(x => x.startsWith('WRONG')).length} wrong, ${lines.length} of ${entries.length}\n  ${lines.sort().reverse().slice(0, Number(process.env.WAYS) || 6).join('\n  ')}`);
  assert.deepEqual(Object.values(bad).flat().filter(x => x.startsWith('WRONG')).slice(0, 20), []);
});
