// The parts around the lookup: heard sentences, reading aloud, the watch list, the offline copy and the colours that once hid the names.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { GROUP_NAMES, buildIndex, knownNames, readAge } from '../../app/engine.js';
import { understand } from '../../app/heard.js';
import { amounts, limits, whole } from '../../app/amounts.js';
import { clipOf, plan } from '../../app/speak.js';
import { wavFile } from '../../app/record.js';

const read = f => readFileSync(new URL('../../' + f, import.meta.url), 'utf8');
const reg = JSON.parse(read('app/registry.json')), names = [...knownNames(reg)].filter(n => !GROUP_NAMES.has(n)).sort();      // the list app.js gives to the voice box
const heard = (text, others = []) => understand(text, others, names, reg.aliases);

test('a heard sentence becomes one question for each word that sounds like a medicine', () => {
  const r = heard('nemesulide 200 milligram and paracetamol and blue moon');
  assert.equal(r.text, 'nemesulide 200 milligram and paracetamol and blue moon');
  assert.deepEqual(r.groups.map(g => [g.heard, g.names[0], g.strength, g.other]), [['nemesulide', 'nimesulide', '200 mg', false], ['paracetamol', 'paracetamol', null, false]]);
  assert.deepEqual(r.left, ['blue', 'moon'], 'what was not understood is given back');
});
test('Hindi, with Devanagari digits, and a sentence without a medicine', () => {
  const r = heard('निमेसुलाइड २०० मिलीग्राम');
  assert.equal(r.groups[0].names[0], 'nimesulide'); assert.equal(r.groups[0].strength, '200 mg');
  assert.deepEqual(heard('what a nice day').groups, []);
});
test('another guess of the recogniser is its own question, and is marked', () => {
  const r = heard('new salad', ['nimesulide']);
  assert.ok(r.groups.some(g => g.other && g.names[0] === 'nimesulide'));
  assert.equal(heard('nimesulide', ['nimesulide', 'nimesulide']).groups.length, 1, 'the same name is asked once');
});

test('an amount goes to its own name, before or after it, and one that cannot be placed is listed', () => {
  const of = text => { const r = heard(text); return [r.groups.map(g => g.strength), r.left]; };
  assert.deepEqual(of('200 mg nimesulide 325 mg paracetamol'), [['200 mg', '325 mg'], []], 'amounts before their names');
  assert.deepEqual(of('nimesulide 200 mg,paracetamol 325 mg'), [['200 mg', '325 mg'], []], 'no space after the comma');
  assert.deepEqual(of('200 mg nimesulide 325 mg'), [[null], ['200', '325']], 'one on each side: we do not choose');
  assert.deepEqual(of('nimesulide 100mg and nimesulide 200mg'), [['100mg'], ['200mg']], 'a second amount is not dropped');
});
test('an amount that begins with a point or a comma keeps its size', () => {
  assert.equal(amounts('betamethasone .5 mg + x (.25 mg) .5'), 'betamethasone 0.5 mg + x (0.25 mg) 0.5');
  assert.equal(amounts('x 0,5 mg'), 'x 0.5 mg');
  for (const same of ['S.O.4471(E)', 'x 1,000 mg', 'x 10.5 mg', 'x 5 mg.', 'x 100,000 iu', 'x 10,5']) assert.equal(amounts(same), same);
  assert.equal(heard('nimesulide .5 mg').groups[0].strength, '0.5 mg');
});

const PARTS = [{ key: 'result_prohibited', text: 'Prohibited.' }, { text: 'Nimesulide 200 mg matches S.O. 6091(E).' }, { key: 'safety', text: 'Do not stop.' }];
const CLIPS = ['result_prohibited', 'safety'].map(k => clipOf(k, 'hi')), said = p => p?.map(x => x.clip ?? x.text);
test('read aloud: never half a message', () => {
  assert.deepEqual(said(plan(PARTS, 'hi', [], true, true)), PARTS.map(p => p.text), 'a voice and no clips: all of it');
  assert.deepEqual(said(plan(PARTS, 'hi', CLIPS, true, true)), [CLIPS[0], PARTS[1].text, CLIPS[1]], 'clips and a voice: all of it, in order');
  assert.deepEqual(said(plan(PARTS, 'hi', CLIPS, false, true)), CLIPS, 'clips alone: only when the fixed sentences are the whole truth');
  assert.equal(plan(PARTS, 'hi', CLIPS, false, false), null, 'a result that needs its date or its names is not said by clips alone');
  assert.equal(plan(PARTS, 'hi', CLIPS.slice(0, 1), false, true), null, 'one clip missing: nothing, not a half');
  assert.equal(plan(PARTS, 'hi', [], false, true), null, 'no voice and no clips: the screen says so');
  assert.deepEqual(said(plan(PARTS, 'hi', CLIPS, null, false)), PARTS.map(p => p.text), 'a voice we are not sure of: no clip begins what might stop there');
});

test('the app and the rooms keep one watch list', async () => {
  assert.equal(read('app/watchlist.js').split('\n').slice(1).join('\n'), read('work/lib/watchlist.js').replaceAll('../../app/', './'), 'run node app/build.mjs');
  const kept = new Map(); globalThis.localStorage = { getItem: k => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) };
  const app = await import('../../app/watchlist.js'), room = await import('../../work/lib/watchlist.js');
  assert.ok(app.add('Nimesulide')); app.markLooked('2025-01-01');
  assert.deepEqual([room.list(), room.lastLook()], [['nimesulide'], '2025-01-01']);
  assert.deepEqual(app.changedSince(reg, '2025-01-01'), room.changedSince(reg, '2025-01-01'));
  assert.ok(app.changedSince(reg, '2025-01-01').length > 0);
  assert.ok(room.remove('nimesulide')); assert.deepEqual(app.list(), []);
});

test('the watch list takes names in the orders, and nothing that can never change', () => {
  const { known, listed } = buildIndex(reg);
  for (const g of [...GROUP_NAMES, 'neem']) assert.ok(known.has(g) && !listed.has(g), g);
  for (const e of reg.entries) for (const i of e.ingredients) assert.ok(listed.has(i.name), i.name);
  assert.deepEqual(heard('vitamin and nimesulide').groups.map(g => g.names[0]), ['nimesulide'], 'a word for a group is no name to choose');
});

test('the offline copy answers only for files of the app', () => {
  const on = {}, answered = [], self = { ROK: null, addEventListener: (k, f) => { on[k] = f; }, registration: { scope: 'https://x.test/app/' }, clients: {} };
  const files = [read('app/precache.js'), read('app/sw.js').replace(/importScripts\([^)]*\);/, '')].join('\n');
  new Function('self', 'importScripts', 'caches', 'fetch', files)(self, () => {}, { open: async () => ({ match: async () => ({}) }) }, async () => ({}));
  const ask = (path, mode = 'cors', method = 'GET') => { answered.length = 0; on.fetch({ request: { url: 'https://x.test' + path, mode, method }, respondWith: p => { answered.push(p); p.catch?.(() => {}); }, waitUntil() {} }); return answered.length === 1; };
  assert.ok(ask('/app/', 'navigate') && ask('/app/registry.json') && ask('/app/' + self.ROK.proofs[0]));
  for (const p of ['/', '/desk/', '/work/stock/', '/api/v1/health', '/pages/1.png', '/app/api/v1/read', '/app/new-file.json', '/ui/kit.css']) assert.ok(!ask(p), p);
  assert.ok(!ask('/app/registry.json', 'cors', 'POST'));
});

test('white boxes on the blue panel have their own ink', () => {
  const css = read('app/app.css');
  assert.match(css, /button,input,select\{font:inherit;color:inherit\}/);
  assert.match(css, /\.search,\.sug[^{]*\{color:var\(--ink\)\}/, 'without this line typed names are white on white; tests/app/browser.cjs colour measures it');
});
test('the recorded sound is one channel, 16 bits, 16,000 a second', async () => {
  const b = Buffer.from(await wavFile(new Float32Array(16000)).arrayBuffer());
  assert.deepEqual([b.toString('latin1', 0, 4), b.readUInt16LE(22), b.readUInt32LE(24), b.readUInt16LE(34), b.readUInt32LE(40), b.length], ['RIFF', 1, 16000, 16, 32000, 32044]);
});

test('ages and amounts in every spelling (the same cases as in tests/test_lookup.py)', () => {
  const cases = JSON.parse(read('data/number_cases.json')), near = (a, b) => a === b || (a !== null && b !== null && Math.abs(a - b) < 1e-4);
  for (const [text, age, span] of cases.ages) {
    const [, exact, between] = readAge(text);
    assert.ok(near(exact, age), `${text}: ${exact}`);
    assert.deepEqual(between, span, text);
  }
  for (const [text, said] of cases.amounts) assert.equal(limits(whole(text)).split(/\s+/).filter(Boolean).join(' '), said, text);
});
