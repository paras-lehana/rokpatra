// node --test "tests/app/*.test.mjs"      The phone's lookup, on a small fixture and, when present, on data/lookup_cases.json with the real registry.
import test from 'node:test';
import assert from 'node:assert/strict';
import { isDeepStrictEqual } from 'node:util';
import { existsSync, readFileSync } from 'node:fs';
import { plainPack, check, parseCombo, parseQuery, parseStrength, buildIndex, suggest, hear, key, entryStatus } from '../../app/engine.js';
import reg from './fixture-registry.mjs';

const root = new URL('../../', import.meta.url);
const q = (text, extra = {}) => check({ text, ...extra }, reg);

test('a plain ban matches', () => {
  const r = q('Sibutramine 10 mg');
  assert.equal(r.result, 'MATCH'); assert.equal(r.status, 'prohibited');
});
test('strength decides nimesulide: 200 mg is in, exactly 100 mg is not', () => {
  assert.equal(q('nimesulide 200 mg tablet for adult').result, 'MATCH');
  const r = q('nimesulide 100 mg tablet for adult');
  assert.equal(r.result, 'CONDITIONAL'); assert.deepEqual(r.ask, []);
});
test('missing facts are asked for, never assumed', () => {
  assert.deepEqual(q('nimesulide').ask, ['strength', 'form', 'age', 'species']);
  assert.equal(q('ketoprofen').ask[0], 'species');
  assert.equal(q('ketoprofen', { species: 'animal' }).result, 'MATCH');
});
test('age decides: 8 is in, 12 is not', () => {
  assert.equal(q('nimesulide 100 mg + paracetamol 325 mg', { species: 'human', age: 8, form: 'tablet' }).result, 'MATCH');
  assert.equal(q('nimesulide 100 mg', { species: 'human', age: 12, form: 'tablet' }).result, 'CONDITIONAL');
});
test('a combination needs the whole set: one ingredient more is not a match', () => {
  assert.equal(q('glimepiride 2 mg + pioglitazone 15 mg + metformin 1000 mg').matches[0].id, 'S.O. 4471(E)|2018-09-07');
  const r = q('cetirizine + phenylephrine + acetaminophen + sibutramine');
  assert.ok(!r.matches.some(m => m.id === 'S.O. 4595(E)|2018-09-07'));
  assert.equal(q('cetirizine + phenylephrine').result, 'SIMILAR');
});
test('status on a day follows the chain', () => {
  const e = reg.entries.find(x => x.no === 'S.O. 4471(E)');
  assert.deepEqual(['2018-01-01', '2018-10-01', '2020-01-01', '2026-12-28'].map(d => entryStatus(e, d)[0]), [null, 'prohibited', 'allowed_again', 'prohibited']);
});
test('a class of drugs always goes to a person', () => assert.equal(q('meropenem for cow').result, 'NEED_MORE'));
test('an unknown name is never dropped', () => {
  const r = q('nimesulid 200 mg');
  assert.equal(r.result, 'NEED_MORE'); assert.deepEqual(r.suggestions, { nimesulid: ['nimesulide'] });
  assert.equal(q('sibutramine + xyzomab').result, 'NEED_MORE');
});
test('the same number in two years is asked back', () => assert.deepEqual(q('S.O. 4595(E)').ask, ['date']));
test('Hindi names and words are understood', () => {
  const p = parseQuery('निमेसुलाइड २०० मिग्रा गोली बच्चे के लिए', reg.aliases);
  assert.equal(p.ingredients[0].name, 'nimesulide'); assert.deepEqual(p.ingredients[0].strength, { op: '=', value: 200, unit: 'mg' });
  assert.equal(p.form, 'tablet'); assert.equal(p.child, true);
});
test('reading a printed line', () => {
  assert.deepEqual(parseCombo('Fixed dose combination of Glimepiride 1mg/ 2mg + Metformin 850 mg'), [{ name: 'Glimepiride', strength: '1mg/ 2mg' }, { name: 'Metformin', strength: '850 mg' }]);
  assert.deepEqual(parseStrength('above 100 mg'), { op: '>', value: 100, unit: 'mg' });
  assert.equal(key('Nimesulide (BP)'), 'nimesulide');
});
test('typing help and heard words only propose', () => {
  const idx = buildIndex(reg);
  assert.equal(suggest('nime', idx)[0].name, 'nimesulide');
  const h = hear('nemesulide 200 milligram and paracetamol', idx);
  assert.deepEqual(h.map(x => [x.name, x.strength]), [['nimesulide', '200 mg'], ['paracetamol', null]]);
  assert.equal(h[0].heard, 'nemesulide');
  assert.deepEqual(hear('hello how are you', idx), []);
});
test('words that packs print around the names', () => {
  const read = s => { const p = parseQuery(plainPack(s), {}); return [p.ingredients.map(i => [i.typed, i.raw]), p.form]; };
  assert.deepEqual(read('Each uncoated tablet contains: Nimesulide BP 100 mg, Paracetamol IP 325 mg'), [[['Nimesulide BP', '100 mg'], ['Paracetamol IP', '325 mg']], 'tablet']);
  assert.deepEqual(read('Each 5 ml contains: Paracetamol 125 mg + Phenylephrine 2.5 mg'), [[['Paracetamol', '125 mg'], ['Phenylephrine', '2.5 mg']], null]);
  assert.deepEqual(read('paracetamol 125mg/5ml syrup'), [[['paracetamol', '125mg']], 'syrup']);
  assert.deepEqual(read('ketoprofen 100 mg/ml injection'), [[['ketoprofen', null]], 'injection'], 'a strength per ml cannot be compared, so it stays open');
});
test('no answer says that a medicine is fine to use', () => {
  for (const t of ['paracetamol 500 mg', 'nimesulide 100 mg tablet for adult', 'pioglitazone 15 mg tablet']) assert.doesNotMatch(q(t).message, /\b(safe|approved)\b|\ballowed\b/i);
});

const casesFile = new URL('data/lookup_cases.json', root), realFile = new URL('registry/registry.json', root);
test('data/lookup_cases.json on the real registry', { skip: !(existsSync(casesFile) && existsSync(realFile)) && 'files not built yet' }, async t => {
  const real = JSON.parse(readFileSync(realFile, 'utf8')), ids = new Set(real.entries.map(e => e.id));
  // Four rows of 1999 got the name of the order of 1991 that first printed them. The cases use the new name and are read with the old one on an older registry.
  const raw = JSON.parse([39, 40, 41, 42].reduce((s, n) => ids.has(`G.S.R. 69(E)|1991-02-11#${n}`) ? s : s.replaceAll(`G.S.R. 69(E)|1991-02-11#${n}`, `G.S.R. 395(E)|1999-05-19#${n}`), readFileSync(casesFile, 'utf8')));
  const same = (a, b, why) => assert.deepEqual(a, b, why), known = new Set(['result', 'status', 'ask', 'first', 'none_apply', 'ids_include', 'ids_exclude', 'ids_status', 'ask_include', 'similar_first',
    'similar_include', 'similar_exclude', 'difference', 'difference_kind', 'message_has', 'message_lacks', 'mentions_over', 'suggest', 'open_question', 'applies', 'why_not', 'import_only', 'decide', 'misses', 'via', 'later', 'came_later']);
  assert.ok(raw.cases.length > 0);
  for (const c of raw.cases) await t.test(c.id, () => {
    const r = check(c.query, real, c.on_date ?? null), x = c.expect, ids = r.matches.map(m => m.id), near = r.similar.map(m => m.id), list = v => Array.isArray(v) ? v : [v];
    for (const k of Object.keys(x)) assert.ok(known.has(k), `a new kind of check, add it here: ${k}`);
    for (const k of ['result', 'status', 'ask', 'came_later']) if (k in x) same(r[k], x[k], `${k}: ${c.why}`);
    if ('first' in x) same(ids[0], x.first, c.why);
    if (x.none_apply) assert.ok(r.matches.every(m => m.applies === 'no'), c.why);
    for (const id of list(x.ids_include ?? [])) assert.ok(ids.includes(id), id);
    for (const id of list(x.ids_exclude ?? [])) assert.ok(!ids.includes(id), id);
    for (const [id, st] of Object.entries(x.ids_status ?? {})) same(r.matches.find(m => m.id === id)?.status, st, id);
    for (const a of list(x.ask_include ?? [])) assert.ok(r.ask.includes(a), a);
    if ('similar_first' in x) same(near[0], x.similar_first, c.why);
    for (const id of list(x.similar_include ?? [])) assert.ok(near.includes(id), id);
    for (const id of list(x.similar_exclude ?? [])) assert.ok(!near.includes(id), id);
    if ('difference' in x) { const all = r.similar.map(m => m.difference); if ('similar_first' in x) same(all[0], x.difference); else assert.ok(all.some(d => isDeepStrictEqual(d, x.difference)), JSON.stringify(all)); }
    if ('difference_kind' in x) same(r.similar[0].difference.kind, x.difference_kind);
    for (const m of list(x.message_has ?? [])) assert.ok(r.message.includes(m), r.message);
    for (const m of list(x.message_lacks ?? [])) assert.ok(!r.message.includes(m), r.message);
    for (const k of ['applies', 'why_not', 'import_only']) for (const [id, v] of Object.entries(x[k] ?? {})) same(r.matches.find(m => m.id === id)?.[k], v, `${k} of ${id}`);
    for (const k of ['decide', 'misses']) if (k in x) same(r.matches[0][k], x[k], `${k}: ${c.why}`);
    if ('via' in x) same([r.matches[0].via.no, r.matches[0].via.date], x.via);
    if ('later' in x) same(r.matches[0].later.map(s => s.date), x.later);
    if ('mentions_over' in x) assert.ok(r.mentions > x.mentions_over, String(r.mentions));
    for (const n of list(x.suggest ?? [])) assert.ok(Object.values(r.suggestions).flat().includes(n), n);
    if (x.open_question) assert.ok(r.matches[0].open_questions.length > 0);
  });
});
