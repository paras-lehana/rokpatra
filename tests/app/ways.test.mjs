// Every stopped medicine, written the ways people write it. The question page and the text message have to give what the check page gives for the clean
// line, or ask something, or name the word they do not know. "Not found", a weaker answer, and an answer for a part of the product are the errors
// this file is for. Python answers the same lines (PYTHON=<path>, default "python"). WAYS=6 prints, way by way, six lines that do not get the clean answer.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawn, spawnSync } from 'node:child_process';
import { availableParallelism } from 'node:os';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { fileURLToPath } from 'node:url';
import { check, knownNames, parseQuery, unitName } from '../../app/engine.js';
import { WORDS_OF, ask } from '../../work/lib/ask.js';
import { reply } from '../../work/lib/message.js';

const root = fileURLToPath(new URL('../../', import.meta.url)), python = process.env.PYTHON || 'python', files = ['registry/registry.json', 'work/ask/passages.json'];
const missing = !files.every(f => existsSync(root + f)) && 'no registry or passages yet', noPython = missing || !isMainThread || (spawnSync(python, ['--version'], { timeout: 15000 }).status !== 0 && 'no Python');
const [reg, passages] = missing ? [] : files.map(f => JSON.parse(readFileSync(root + f, 'utf8'))), known = missing ? null : knownNames(reg);
const cores = availableParallelism(), WORKERS = Math.max(1, Math.min(4, cores >> 1)), PYTHONS = Math.max(2, Math.min(8, cores - WORKERS));      // thousands of lines in a few seconds
const START = `import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
from rokpatra import lookup, search
from rokpatra.messages import reply
def once(module, name):                         # the four brand names are looked for hundreds of times
    real, seen = getattr(module, name), {}
    setattr(module, name, lambda word, *rest: seen[word] if word in seen else seen.setdefault(word, real(word, *rest)))
once(lookup, "_suggest"); once(search, "near")
reg, passages = (json.load(open(sys.argv[1] + f, encoding="utf-8")) for f in sys.argv[2:])
`;
const LINES = `def short(q):
    a, m = search.ask(q, reg, passages), reply(q, reg)
    return [a["kind"], a["key"], a["text"], [r["id"] for r in a["rows"]], m["result"], m["text"]]
json.dump([short(q) for q in json.load(sys.stdin)], sys.stdout, ensure_ascii=False)`;
const short = (a, m) => [a.kind, a.key, a.text, a.rows.map(r => r.id), m.result, m.text];
const inPython = (code, input) => new Promise((done, failed) => {
  const run = spawn(python, ['-c', START + code, root, ...files]), out = [], err = [];
  run.stdout.on('data', x => out.push(x)); run.stderr.on('data', x => err.push(x));
  run.on('error', failed).on('close', code => code ? failed(new Error(Buffer.concat(err).toString())) : done(JSON.parse(Buffer.concat(out).toString())));
  run.stdin.end(JSON.stringify(input));
});

/* ---------- the products ---------- */
const AMOUNTS = [5, 10, 325, 500, 1000, 40, 250, 2, 15, 75, 100, 4, 20];
/** The names of an entry with an amount each that the order means, the form it names, and who it is for. */
function product(e, k) {
  const parts = e.ingredients.map(({ name, strength }, n) => {
    const rule = [strength].flat()[0];
    return { name, value: rule ? rule.value * ({ '>': 2, '<': 0.5 }[rule.op] ?? 1) : AMOUNTS[(k + n * 3) % AMOUNTS.length], unit: rule ? unitName(rule.unit) : 'mg' };
  });
  const form = (e.form ?? '').split(', ')[0].replace(/^with enteric coated.*/, 'enteric coated tablet').replace(/^(sustained|immediate) release$/, '$1 release tablet').replace(/^oral$/, 'tablet');
  return { k, parts, form, tail: e.species === 'animal' ? ' for cattle' : e.age_below ? ' for child of 3 years' : '' };
}
const list = (p, join, one) => p.parts.map(one).join(join), full = x => `${x.name} ${x.value} ${x.unit}`, bare = x => x.name, end = p => (p.form ? ` ${p.form}` : '') + p.tail;
const clean = p => list(p, ' + ', full) + end(p);

/* ---------- the ways ---------- */
const turn = [0, 0, 0, 0, 0, 0, 0], next = (kind, words) => words[turn[kind]++ % words.length];      // another word of the list each time, the same ones in every run
const hindi = s => String(s).replace(/\d/g, d => String.fromCharCode(0x966 + Number(d))), thousands = n => String(n).replace(/(\d)(?=(\d{3})+$)/g, '$1,');
const PACK = { tablet: ['tab', 'गोली'], capsule: ['cap', 'कैप्सूल'], syrup: ['syp', 'सिरप'], injection: ['inj', 'इंजेक्शन'] };
const packed = (p, n) => PACK[p.form]?.[n] ?? (p.form || next(0, Object.values(PACK))[n]);
const BRANDS = ['Zolvimax', 'Kufnil-P', 'Trexoline forte', 'NEWDOL'], SALTS = ['hydrochloride', 'maleate', 'sodium', 'phosphate', 'HCl', 'IP', 'potassium', 'sulphate'];
const PHRASES = ['for cold', 'old stock', 'available in market', 'for cough and fever', 'in my shop', 'for back pain', 'bought from medical store', 'stock mein hai', 'for my mother', 'returned by customer'];
/** A salt behind the name, unless the two words together are another medicine: "zinc sulphate". */
const salted = name => { const line = `${name} ${next(4, SALTS)}`, read = parseQuery(line, reg.aliases).ingredients[0]?.name; return / /.test(name) || (read !== name && known.has(read)) ? name : line; };
const WAYS = {
  'strength glued to the name': p => list(p, '+', x => `${x.name}${x.value}${x.unit}`) + end(p),
  'capitals and a glued unit': p => (list(p, ' + ', x => `${x.name} ${x.value}${x.unit}`) + end(p)).toUpperCase(),
  'no unit': p => list(p, ' + ', x => x.unit === 'mg' ? `${x.name} ${x.value}` : full(x)) + end(p),
  'a comma in the thousands': p => list(p, ' + ', x => `${x.name} ${thousands(x.value)} ${x.unit}`) + end(p),
  'Hindi digits and units': p => list(p, ' + ', x => `${x.name} ${hindi(x.value)} ${x.unit === 'mg' ? next(1, ['मिग्रा', 'मि.ग्रा.', 'एमजी', 'मिलीग्राम']) : x.unit}`) + end(p),
  'the form in front': p => `${packed(p, 0)}. ${clean(p)}`,
  'the form behind, short': p => `${list(p, ' + ', full)} ${packed(p, 0)}${p.tail}`,
  'a brand in front': p => `${BRANDS[p.k % 4]} ${clean(p)}`,
  'other joiners': p => list(p, next(3, [' with ', ' & ', ' / ', ', ', ' and ', ' plus ', ' aur ', ' और ']), bare).replace(' with alcohol', ' + alcohol') + end(p),      // "with alcohol" asks for advice
  salts: p => list(p, ' + ', x => `${x.unit === 'mg' ? salted(x.name) : x.name} ${x.value} ${x.unit}`) + end(p),
  'an ordinary phrase': p => `${list(p, ' + ', bare)}${end(p)} ${next(5, PHRASES)}`,
  'an ordinary phrase in front': p => `${next(6, ['please check', 'customer wants', 'we have', 'kya hum bech sakte hain', 'is it ok to sell'])} ${clean(p)}`,
  'the words of an order': p => `fixed dose combination of ${list(p, ' and ', full)}${end(p)}`,
  'a bill of a day after the ban': p => `${clean(p)} bill dated 1/12/2026`,
  'the text of a bill and a pack': p => `${clean(p)} ${next(6, ['2000 nos', 'EXP DEC/26', 'expired may 2026', 'MRP 2000', 'batch AB12 05/2026', 'qty 2000', 'price 45', 'bill no 2025', 'mfg in may 2025', 'SO No. 4512'])}`,
  'a Hindi sentence': p => `क्या ${list(p, ' + ', bare)}${p.form ? ` ${PACK[p.form]?.[1] ?? p.form}` : ''}${p.tail.replace(' for cattle', ' गाय के लिए')} पर रोक है?`,
};
const EACH = 10, STRENGTHLESS = new Set(['other joiners', 'an ordinary phrase', 'a Hindi sentence']);      // these ways leave the amounts out, so an order with an amount has to ask

/** Every combination that an order stops, and every second single drug: { way, line, clean: the answer of check(), names }. */
function everyLine() {
  const ways = Object.entries(WAYS);
  return reg.entries.filter((e, k) => e.status === 'prohibited' && (e.ingredients.length > 1 || (e.ingredients.length && k % 2))).flatMap((e, k) => {
    const p = product(e, k), answer = check(clean(p), reg);
    if (!answer.matches.some(m => m.id === e.id)) return [];                 // an order about a group, or "with other drugs", says nothing about one name of it
    return Array.from({ length: EACH }, (_, n) => ways[(k + n) % ways.length]).map(([way, write]) => ({ way, line: write(p), answer, brand: way === 'a brand in front' && BRANDS[p.k % 4] }));
  }).filter(x => x.line.length <= 300);                                     // a longer question is sent back: one short question
}
const HOW = { prohibited: 3, suspended: 3, restricted: 2 }, strong = r => r.result === 'MATCH' ? HOW[r.status] ?? 1 : 0;
const asks = r => (r.result === 'CONDITIONAL' && r.ask.length > 0) || r.result === 'NEED_MORE', namesOf = r => new Set(r.ingredients.map(i => i.name));

/** null when the answers are right, or what is wrong with them. */
function wrong({ answer, brand }, a, m) {
  const got = a.check;
  if (a.kind !== 'check' || !got) return `the page gives ${a.kind} ${a.key}`;
  if (got.result !== m.result) return `the page says ${got.result}, the message ${m.result}`;
  if (got.result === 'NOT_FOUND') return 'not found';
  if (brand) return got.unknown_names.join(' ').toLowerCase().includes(brand.split(/[ -]/)[0].toLowerCase()) && m.text.toLowerCase().includes(brand.slice(0, 6).toLowerCase()) ? null : 'the brand is not named';
  if (got.unknown_names.length) return null;
  if (!namesOf(answer).isSubsetOf(namesOf(got))) return `answers only for ${[...namesOf(got)].join(' + ')}`;
  return asks(got) || strong(got) >= strong(answer) ? null : `${got.result} ${got.status} is weaker than ${answer.result} ${answer.status}`;
}

/** One share of the lines, answered here: [[what is wrong or null, the same as the clean line?, the answers], ...]. */
const answers = lines => lines.map(x => {
  const a = ask(x.line, reg, passages), m = reply(x.line, reg);
  return [wrong(x, a, m), a.check?.result === x.answer.result && a.check.status === x.answer.status, short(a, m)];
});
const share = (lines, n, of) => lines.slice(Math.floor(n * lines.length / of), Math.floor((n + 1) * lines.length / of));
const inWorker = n => new Promise((done, failed) => { new Worker(new URL(import.meta.url), { workerData: { ways: n } }).once('message', done).once('error', failed); });

if (!isMainThread) parentPort.postMessage(answers(share(everyLine(), workerData.ways, WORKERS)));
else test('stopped medicines, however they are written: never "not found", never weaker, never a part, and the same in both languages', { skip: missing }, async () => {
  const theirs = lines => noPython ? null : Promise.all(Array.from({ length: PYTHONS }, (_, n) => inPython(LINES, share(lines, n, PYTHONS).map(x => x.line))));
  const lines = everyLine(), [mine, others] = (await Promise.all([Promise.all(Array.from({ length: WORKERS }, (_, n) => inWorker(n))), theirs(lines)])).map(x => x?.flat());
  const bad = [], other = {}, count = {};
  for (const [n, { way, line, answer }] of lines.entries()) {
    const [why, same, [, key, text]] = mine[n], c = count[way] ??= [0, 0];
    if (why) bad.push(`${way}: ${JSON.stringify(line)}: ${why}`);
    c[0] += same; c[1]++;
    if (!same) (other[way] ??= []).push(`${JSON.stringify(line)} ${answer.result} ${answer.status} -> ${key}: ${text.slice(0, 120)}`);
  }
  if (process.env.WAYS) for (const [way, [same, all]] of Object.entries(count)) console.log(`${way}: ${same} of ${all}${(other[way] ?? []).slice(0, Number(process.env.WAYS)).map(x => `\n  ${x}`).join('')}`);
  assert.ok(lines.length > 6000, `${lines.length} lines`);
  assert.deepEqual(bad.slice(0, 20), [], `${bad.length} of ${lines.length} lines`);
  for (const [way, [same, all]] of Object.entries(count)) if (way !== 'a brand in front') assert.ok(same / all >= (STRENGTHLESS.has(way) ? 0.9 : 0.98), `${way}: only ${same} of ${all} get the answer of the clean line`);
  const at = others ? mine.findIndex((x, n) => JSON.stringify(x[2]) !== JSON.stringify(others[n])) : -1;
  if (at >= 0) assert.deepEqual([lines[at].line, others[at]], [lines[at].line, mine[at][2]], 'Python and JavaScript differ');
});

if (isMainThread) test('the word lists are the same in both languages, and no ordinary word is the name of a medicine', { skip: noPython }, async () => {
  const theirs = await inPython('json.dump({k: sorted(getattr(search, k)) for k in json.load(sys.stdin)} | {"known": sorted(lookup._known(reg))}, sys.stdout, ensure_ascii=False)', Object.keys(WORDS_OF));
  const plain = list => [...new Set(list)].sort((a, b) => a < b ? -1 : 1);      // Python and JavaScript sort letters in another order
  for (const k of Object.keys(WORDS_OF)) assert.deepEqual(plain(WORDS_OF[k]), plain(theirs[k]), k);
  assert.deepEqual(plain(known), plain(theirs.known), 'the known names');
  assert.deepEqual([...WORDS_OF.ORDINARY, ...WORDS_OF.STOP].filter(x => known.has(x)), []);
});
