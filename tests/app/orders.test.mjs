// The orders room: status on any day, search, filters, the address bar, the watch list and the inspection pack.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const store = new Map();
globalThis.localStorage = { getItem: k => store.get(k) ?? null, setItem: (k, v) => { store.set(k, String(v)); } };
globalThis.HTMLElement = class {};                                              // ui/shell.js defines the bar when it is loaded
globalThis.customElements = { define() {} };
globalThis.location = new URL('https://rokpatra.example/work/orders/?q=x#y');

const file = path => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8');
const registry = JSON.parse(file('app/registry.json')), sources = JSON.parse(file('work/orders/sources.json'));
const { entryStatus } = await import('../../app/engine.js');
const L = await import('../../work/orders/logic.js');
const { WORDS, dayLong, ours } = await import('../../work/orders/words.js');
const watch = await import('../../work/lib/watchlist.js');
const parts = await import('../../work/orders/parts.js');
const { packHtml } = await import('../../work/orders/pack.js');
const { S } = await import('../../app/strings.js');

const TODAY = '2026-12-28', FIRST = '1980-01-01', BLANK = L.readUrl('', '', FIRST, TODAY);
const rows = L.buildRows(registry), see = (patch = {}) => L.view(rows, { ...BLANK, ...patch }, TODAY, registry.aliases);
const get = id => registry.entries.find(e => e.id === id), GLIPIO = 'S.O. 4471(E)|2018-09-07';
const reread = s => { const u = L.toUrl(s), at = u.indexOf('#'); return L.readUrl(at < 0 ? u : u.slice(0, at), at < 0 ? '' : u.slice(at), FIRST, TODAY); };

test('S.O. 4471(E) on the three days that matter', () => {
  const e = get(GLIPIO), on = d => { const s = L.standing(e, d); return [s.status, s.since, s.no]; };
  assert.deepEqual(on('2018-12-01'), ['prohibited', '2018-09-07', 'S.O. 4471(E)']);
  assert.deepEqual(on('2020-01-01'), ['allowed_again', '2019-02-13', 'S.O. 4471(E)']);
  assert.deepEqual(on('2026-02-01'), ['prohibited', '2026-01-09', 'S.O. 4471(E)']);
  assert.equal(on('2016-06-01')[2], 'S.O. 806(E)', 'before 2018 the same product stood under the order of 2016');
  assert.deepEqual(on('2016-03-09').slice(0, 2), [null, null], 'the day before the first order');
  assert.equal(on('2016-03-10')[0], 'prohibited', 'an order counts from its own day');
});

test('S.O. 4595(E) exists twice, and each link opens its own order', () => {
  const both = registry.entries.filter(e => e.no === 'S.O. 4595(E)').map(e => e.date).sort();
  assert.deepEqual(both, ['2018-09-07', '2026-08-18']);
  for (const d of both) assert.equal(L.openById(registry, reread({ ...BLANK, id: `S.O. 4595(E)|${d}` }).id).e.date, d);
});

test('an address that names no order gives the orders with that number, or nothing', () => {
  const near = L.openById(registry, 'S.O. 4595(E)|2019-01-01');
  assert.equal(near.e, null); assert.equal(near.near.length, 2);
  assert.equal(L.openById(registry, 'so 4595').near.length, 2, 'typed by hand');
  assert.deepEqual(L.openById(registry, 'S.O. 815(E)|2016-03-10').near.map(e => e.id), ['S.O. 4711(E)|2018-09-07'], 'an order of 2016 that lives on in the chain of a later one');
  for (const bad of ['', 'S.O. 99999(E)|2018-01-01', '<img src=x onerror=alert(1)>', '%E0%A4%A', '__proto__', 'x'.repeat(5000)]) assert.deepEqual(L.openById(registry, bad), { e: null, near: [] });
});

test('the address bar keeps a view, and drops what it does not know', () => {
  const s = { ...BLANK, on: '2020-01-01', q: 'दवा + "x" & y', year: '2018', status: 'allowed_again', who: 'animal', kind: 'suspend', read: 'cdsco-list', wait: '1', id: 'G.S.R. 82(E)|2011-02-10#1' };
  assert.deepEqual(reread(s), s);
  assert.deepEqual(L.readUrl('?on=2020-02-30&year=1&status=cleared&for=me&kind=x&read=__proto__&wait=2&zz=1', '', FIRST, TODAY), BLANK);
  for (const on of ['2999-01-01', '1900-01-01', '2020-13-01', TODAY, "2020-01-01'--"]) assert.equal(L.readUrl(`?on=${on}`, '', FIRST, TODAY).on, '');
  assert.equal(L.readUrl('?q=' + 'a'.repeat(9000), '', FIRST, TODAY).q.length, 200);
  assert.equal(L.readUrl('', '#%E0%A4%A', FIRST, TODAY).id, '%E0%A4%A', 'a broken code does not stop the page');
});

test('on every day each entry is in the list or still to come, and the counts agree', () => {
  for (const on of ['1983-07-23', '2011-02-10', '2016-12-01', '2018-12-01', '2020-01-01', '2026-02-01', '']) {
    const v = see({ on });
    assert.equal(v.rows.length + v.later, registry.entries.length);
    assert.equal(Object.values(v.counts).reduce((a, b) => a + b, 0), v.rows.length);
    for (const s of L.STATUSES) assert.equal(see({ on, status: s }).rows.length, v.counts[s]);
    for (const r of v.rows) {
      assert.deepEqual([r.now.status, r.now.since], entryStatus(r.e, on || TODAY), r.e.id);
      assert.ok(r.now.basis?.date <= (on || TODAY), r.e.id);
    }
  }
  assert.equal(see().later, 0);
});

test('the year strip counts what the year filter shows', () => {
  const all = see(), span = L.yearSpan(registry);
  assert.ok(span.every((y, i) => !i || +y === +span[i - 1] + 1), 'no year is left out');
  for (const [y, c] of all.years) {
    const inYear = see({ year: y });
    assert.ok(span.includes(y) && inYear.rows.length > 0 && inYear.rows.length <= c.made + c.court + c.other, y);
    assert.deepEqual(inYear.years, all.years, 'choosing a year does not change the strip');
  }
  assert.equal([...see({ on: '2018-12-31' }).years.keys()].sort().at(-1), '2018', 'nothing after the chosen day is counted');
  assert.equal(see({ year: '1981' }).rows.length, 0);
});

test('kinds of steps', () => {
  const kind = what => L.stepKind({ what });
  assert.equal(kind('Prohibited by S.O. 806(E)'), 'made'); assert.equal(kind('Suspended by G.S.R. 377(E)'), 'made');
  assert.equal(kind('Quashed by the Delhi High Court'), 'court');
  assert.equal(kind('Ban restored by the Delhi High Court, LPA 671/2019: the judgment of 13 February 2019 is set aside'), 'other');
  assert.equal(kind('Withdrawn by G.S.R. 520(E)'), 'other'); assert.equal(kind('Noted: notice issued'), null); assert.equal(kind('Draft: S.O. 2298(E) asks for objections'), null);
});

test('search by name, other names, number and words', () => {
  const ids = q => see({ q }).rows.map(r => r.e.id), nos = q => [...new Set(see({ q }).rows.map(r => r.e.no))];
  for (const q of ['nimesulide', 'NIMESULIDE ', 'निमेसुलाइड']) assert.ok(ids(q).length > 0 && see({ q }).rows.every(r => /nimesulide/i.test(r.e.text)), q);
  assert.deepEqual(ids('acetaminophen').sort(), ids('paracetamol').sort());
  for (const q of ['S.O. 4471(E)', 'so 4471', 'S.O.4471', 's.o. no. 4471 (E)']) assert.deepEqual(nos(q), ['S.O. 4471(E)'], q);
  assert.ok(ids('S.O. 806').includes(GLIPIO), 'found by the older order in its chain');
  assert.deepEqual(ids('glimepiride + pioglitazone').sort(), ids('pioglitazone + glimepiride').sort());
  assert.ok(see({ q: 'glimepiride + pioglitazone' }).rows.every(r => ['glimepiride', 'pioglitazone'].every(n => r.e.ingredients.some(i => i.name === n))));
  assert.ok(ids('animal use').length > 0); assert.ok(ids('9 January 2026').includes(GLIPIO));
  assert.equal(ids('zzzz').length, 0); assert.equal(ids('').length, registry.entries.length);
  for (const q of ['.*', '(((', '\\', '+', '%', '<script>', '__proto__', 'constructor', '#', '|'.repeat(200)]) assert.ok(Array.isArray(ids(q)), q);
});

test('filters', () => {
  assert.ok(see({ who: 'animal' }).rows.every(r => r.e.species !== 'human')); assert.ok(see({ who: 'human' }).rows.every(r => r.e.species !== 'animal'));
  for (const k of L.KINDS) assert.ok(see({ kind: k }).rows.every(r => r.e.action === k));
  assert.equal(L.READERS.reduce((n, r) => n + see({ read: r }).rows.length, 0) + rows.filter(r => !r.own).length, registry.entries.length, 'every way of reading has a filter');
  assert.ok(see({ wait: '1' }).rows.every(r => r.e.chain.some(s => s.status === 'review')));
});

test('both languages have every word, with the same blanks', () => {
  assert.deepEqual(Object.keys(WORDS.hi).sort(), Object.keys(WORDS.en).sort());
  const blanks = s => (s.match(/\{\w+\}/g) ?? []).sort().join();
  for (const k of Object.keys(WORDS.en)) { assert.equal(blanks(WORDS.hi[k]), blanks(WORDS.en[k]), k); assert.ok(WORDS.hi[k].trim(), k); }
  const said = Object.values(WORDS).flatMap(w => Object.entries(w)).map(([k, s]) => ['ai-reader', 'h_ai'].includes(k) ? s.replace('AI', '') : s);      // who read the page is said by name
  for (const s of said) assert.doesNotMatch(s, /\bsafe|\ballowed|\bapproved|\bAI\b|seamless|!|accura|सुरक्षित|मंज़ूर/i);
  assert.equal(dayLong('2018-09-07'), '7 September 2018'); assert.equal(dayLong('2018-09-07', 'hi'), '7 सितंबर 2018');
});

test('every line of ours in the data has a Hindi form', () => {
  const missing = new Set();
  for (const e of registry.entries) {
    for (const s of e.chain) if (ours(s.what, 'hi').lang !== 'hi') missing.add(s.what);
    for (const q of e.open_questions) if (ours(q, 'hi', 'question').lang !== 'hi') missing.add(q);
  }
  assert.deepEqual([...missing], []);
});

test('a Hindi line names the same orders and case numbers as the English one, as printed', () => {
  const numbers = s => (s.match(/(?:S\.O\.|G\.S\.R\.) \d+\(E\)|\b\d+\/\d{4}\b/g) ?? []).sort();
  for (const e of registry.entries) for (const [text, kind] of [...e.chain.map(s => [s.what, 'step']), ...e.open_questions.map(q => [q, 'question'])]) assert.deepEqual(numbers(ours(text, 'hi', kind).text), numbers(text), text);
});

test('watch list', () => {
  store.clear();
  assert.deepEqual(watch.list(), []); assert.equal(watch.lastLook(), null);
  assert.equal(watch.add(' Pioglitazone '), true); assert.equal(watch.add('pioglitazone'), false); assert.equal(watch.add('  '), false); assert.equal(watch.add(null), false);
  watch.add('निमेसुलाइड');
  assert.deepEqual(watch.list(), ['pioglitazone', 'निमेसुलाइड']);
  const changed = watch.changedSince(registry, '2026-01-01');
  assert.ok(changed.some(c => c.id === GLIPIO && c.date === '2026-01-09' && c.name === 'pioglitazone' && c.no === 'S.O. 4471(E)' && c.status === 'prohibited' && /^Ban restored/.test(c.what)));
  assert.ok(changed.every((c, i) => c.date > '2026-01-01' && (!i || c.date <= changed[i - 1].date)), 'newest first');
  assert.ok(watch.changedSince(registry, '').some(c => c.name === 'निमेसुलाइड'), 'a Hindi name goes through the alias list');
  assert.deepEqual(watch.changedSince(registry, registry.covers_until), []);
  watch.markLooked('2026-12-04'); assert.equal(watch.lastLook(), '2026-12-04');
  watch.remove('pioglitazone'); assert.deepEqual(watch.list(), ['निमेसुलाइड']); assert.equal(watch.lastLook(), '2026-12-04');
  for (const bad of ['{', 'null', '[]', '{"names":"x","looked":5}', '{"names":[1,null,"a"],"looked":"<b>"}']) { store.set('rp-watch', bad); assert.ok(watch.list().every(n => typeof n === 'string'), bad); assert.equal(watch.lastLook(), null); }
  const keep = globalThis.localStorage, no = () => { throw new Error('blocked'); };
  globalThis.localStorage = { getItem: no, setItem: no };
  assert.deepEqual(watch.list(), []); assert.equal(watch.add('x'), false);
  globalThis.localStorage = keep; store.clear();
});

test('fingerprints and sections are well formed and belong to this registry', () => {
  const urls = new Set(registry.entries.flatMap(e => e.chain.map(s => s.source_url))), orders = new Set(registry.entries.map(e => `${e.no}|${e.date}`));
  for (const [u, sha] of Object.entries(sources.files)) { assert.match(sha, /^[0-9a-f]{64}$/); assert.ok(urls.has(u), u); }
  for (const [id, s] of Object.entries(sources.sections)) { assert.ok(orders.has(id), id); assert.ok(s.split('+').every(x => L.ACT[x]?.text), s); }
  assert.deepEqual(L.lawOf(get(GLIPIO), sources), ['26A']); assert.deepEqual(L.lawOf(get(GLIPIO), null), []);
});

const setUp = lang => {
  store.set('rp-lang', lang);
  const t = (k, v = {}) => (WORDS[lang][k] ?? k).replace(/\{(\w+)\}/g, (_, x) => v[x] ?? '');
  Object.assign(parts.ctx, { t, lang, registry, sources, sizes: JSON.parse(file('app/assets.json')).proofs ?? {}, today: TODAY, on: '2020-01-01' });
};
for (const lang of ['en', 'hi']) test(`inspection pack: ${lang}`, async () => {
  setUp(lang);
  const chosen = [get(GLIPIO), get('S.O. 4595(E)|2026-08-18')], html = await packHtml(chosen, '2020-01-01'), sheets = html.split('<article').slice(1);
  assert.ok(sheets.length >= 4, 'cover, one sheet for each order, the law');
  assert.ok(sheets[0].includes(parts.day('2020-01-01')));
  assert.match(sheets[1], /Glimepiride/); assert.ok(sheets[1].includes('https://rokpatra.example/work/orders/?on=2020-01-01#S.O.%204471(E)%7C2018-09-07'));
  assert.match(sheets[1], /class="qr"><svg/); assert.match(sheets[1], /app\/proof\//); assert.ok(sheets[1].includes(sources.files[L.ownStep(chosen[0]).source_url]));
  assert.ok(sheets[2].includes(WORDS[lang].notYet), 'an order of 2026 was not made yet in 2020');
  assert.equal(html.split(L.ACT['26A'].text).length, 2, 'the law is printed once');
  assert.doesNotMatch(html, /undefined|null|NaN|\[object/);
});

for (const lang of ['en', 'hi']) test(`an import ban says so beside the ban on making and selling of the same day: ${lang}`, () => {
  setUp(lang);
  assert.equal(parts.scopeOf(get('G.S.R. 433(E)|2012-06-07')), WORDS[lang].uImport);
  assert.equal(parts.scopeOf(get('G.S.R. 432(E)|2012-06-07#91')), '');
  assert.match(S[lang].o_import, lang === 'en' ? /stops the import of/ : /आयात/);
});

test('nothing in the data can become markup', async () => {
  setUp('en');
  const x = '"><img src=x onerror=alert(1)>', e = structuredClone(get(GLIPIO));
  Object.assign(e, { id: x, no: x, text: x, form: x, condition_text: x, open_questions: [x], proof: { img: `proof/${x}`, url: x, page: x } });
  e.ingredients = [{ name: x, strength: { op: '=', value: x, unit: x } }];
  e.chain = [{ date: '2018-09-07', what: `Prohibited by ${x}`, no: x, source_title: x, source_url: `javascript:${x}`, page: x, read_by: x, status: 'accepted' }];
  const html = await packHtml([e], TODAY) + parts.chainHtml(e, TODAY, true) + parts.sourceHtml(e);
  assert.doesNotMatch(html, /<img src=x/); assert.doesNotMatch(html, /href="javascript/);
});

test('a new view of the whole registry is quick', () => {
  see();
  const t0 = performance.now(); for (let i = 0; i < 5; i++) see({ on: `201${i}-06-01` });
  assert.ok((performance.now() - t0) / 5 < 250);
});
