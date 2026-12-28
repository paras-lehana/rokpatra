// The public site: every word in both languages, no claim the data does not carry, no outside request, and the check box logic.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { GROUP_NAMES, check, parseQuery, plainPack } from '../../app/engine.js';
import { translator } from '../../app/strings.js';
import { appLink, explain, fill } from '../../site/answer.js';
import { BOX, HI, N, READY } from '../../site/words.js';
import fixture from './fixture-registry.mjs';

const root = new URL('../../', import.meta.url), at = p => fileURLToPath(new URL(p, root)), read = p => readFileSync(at(p), 'utf8');
const PAGES = ['index.html', 'privacy.html', '404.html'], html = Object.fromEntries(PAGES.map(p => [p, read('site/' + p)]));
const all = (s, re) => [...s.matchAll(re)].map(m => m[1]);
const text = s => s.replace(/<(script|style)[\s\S]*?<\/\1>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const registry = JSON.parse(read('app/registry.json')), entry = id => registry.entries.find(e => e.id === id);

test('every line of the pages has Hindi, and no Hindi is left over', () => {
  const used = new Set(PAGES.flatMap(p => all(html[p], /data-t(?:-label|-alt)?="(\w+)"/g)));
  assert.ok(used.size > 150, `only ${used.size} keys`);
  for (const k of used) assert.ok(HI[k]?.trim(), `no Hindi for ${k}`);
  for (const k of Object.keys(HI)) assert.ok(used.has(k), `${k} is not on any page`);
  assert.deepEqual(Object.keys(N.hi), Object.keys(N.en));
  assert.deepEqual(Object.keys(BOX.hi), Object.keys(BOX.en));
  for (const k of Object.keys(N.en)) assert.deepEqual(all(N.hi[k], /\{(\w+)\}/g).sort(), all(N.en[k], /\{(\w+)\}/g).sort(), k);
});

test('the same key says the same English everywhere', () => {
  const said = {};
  for (const p of PAGES) for (const [, k, v] of html[p].matchAll(/data-t="(\w+)"[^>]*>([^<]*)</g)) assert.equal(said[k] ??= v, v, `${p}: ${k}`);
});

test('no word that clears a medicine or claims too much', () => {
  const en = [...PAGES.map(p => text(html[p]) + all(html[p], /content="([^"]*)"/g).filter(c => !/default-src/.test(c)).join(' ')), ...Object.values(N.en), ...Object.values(BOX.en)].join('\n');
  const none = (words, re) => assert.deepEqual(words.match(re) ?? [], []);
  none(en, /\b(safe|safely|allowed|approved|seamless|AI-powered|powerful|accuracy|accurate|zero silent errors|human verified|no list exists|the only|(?:the|India's) first (?!visit))\b/gi);
  const hi = [...Object.values(HI), ...Object.values(N.hi), ...Object.values(BOX.hi)].join('\n');
  none(hi, /सुरक्षित|मंज़ूर|मंजूर|अनुमति|स्वीकृत/g);
  for (const words of [en, hi]) none(words, /.{20}!/g);
  assert.doesNotMatch(read('site/site.css'), /#(?:0[0-9a-f]a0|2e7d32|0f0)\b|\bgreen\b/i);
});

test('the policy of the app holds here too: nothing inline, nothing from outside', () => {
  const policy = s => s.match(/<meta http-equiv="Content-Security-Policy" content="([^"]+)"/)[1], app = policy(read('app/index.html'));
  for (const p of PAGES) {
    assert.equal(policy(html[p]), app, p);
    assert.doesNotMatch(html[p], /\sstyle=|\son\w+=|<style|<script(?![^>]*src=)/, p);
    for (const u of all(html[p], /<(?:script|img|link rel="(?:stylesheet|preload|modulepreload|icon|apple-touch-icon)")[^>]*?(?:src|href)="([^"]+)"/g)) assert.doesNotMatch(u, /^(https?:)?\/\//, u);
  }
  for (const f of ['site.js', 'boot.js', 'answer.js', 'words.js', 'site.css']) assert.doesNotMatch(read('site/' + f), /https?:\/\//, f);
});

test('every link leads somewhere, outside links open apart', () => {
  const later = [];
  for (const p of PAGES) {
    for (const [tag, u] of [...html[p].matchAll(/<(?:a|img|link|script)\b[^>]*?(?:href|src)="([^"]+)"[^>]*>/g)].map(m => [m[0], m[1]])) {
      if (/^https:\/\/rokpatra\.example\//.test(u)) continue;                              // the host, filled in at release
      if (/^https?:/.test(u)) { assert.match(u, /^https:/); assert.match(tag, /target="_blank" rel="noopener noreferrer"/, u); continue; }
      const path = decodeURIComponent(u.replace(/[#?].*$/, '').replace(/^\.?\//, '')), base = /^(app|ui|work|desk)\//.test(path) ? '' : 'site/', file = base + (path === 'api/docs/' ? '../server/docs/' : path) + (/\/$|^$/.test(path) ? 'index.html' : '');
      if (existsSync(at(file))) continue;
      assert.match(file, /^work\//, `${p}: ${u}`); later.push(file);
    }
    assert.doesNotMatch(html[p], /(?<!api\/)docs\//, 'docs/ is private');
  }
  if (later.length) console.log('  rooms not built yet:', [...new Set(later)].join(', '));
});

test('the five changes are the ones in the registry, on the right place of the line', () => {
  const e = entry('S.O. 4471(E)|2018-09-07'), page = html['index.html'], story = page.slice(page.indexOf('id="steps"'), page.indexOf('class="five-end"'));
  const steps = [...story.matchAll(/<li data-step="\d"><time datetime="([\d-]+)"[\s\S]*?data-t="(stopped|lifted)"/g)].map(m => [m[1], m[2]]);
  assert.deepEqual(steps, [['2016-03-10', 'stopped'], ['2016-12-01', 'lifted'], ['2018-09-07', 'stopped'], ['2019-02-13', 'lifted'], ['2026-01-09', 'stopped']]);
  for (const [date] of steps) assert.ok(e.chain.some(c => c.date === date), `${date} is not in the chain`);
  assert.equal(e.status, 'prohibited'); assert.equal(e.status_since, '2026-01-09');
  for (const u of all(story, /href="([^"]+)"/g)) assert.ok(e.chain.some(c => c.source_url === u) || u.includes('medicaldialogues.in'), u);
  const days = d => (Date.parse(d) - Date.parse('2016-01-01')) / 864e5, wide = Number(page.match(/viewBox="0 0 (\d+) 10"/)[1]);
  const red = [...page.matchAll(/<rect x="(\d+)" width="(\d+)" height="10"/g)].map(m => [Number(m[1]), Number(m[1]) + Number(m[2])]);
  assert.deepEqual(red, [[days('2016-03-10'), days('2016-12-01')], [days('2018-09-07'), days('2019-02-13')], [days('2026-01-09'), wide]]);
  const needle = all(read('site/site.css'), /\.needle\{translate:([\d.]+)cqw\}/g).map(Number);
  assert.equal(needle.length, 5);
  needle.forEach((x, i) => assert.ok(Math.abs(x - days(steps[i][0]) / wide * 100) < .02, `needle ${i + 1}`));
  assert.equal(entry('S.O. 4711(E)|2018-09-07').status, 'restricted');
});

test('the line shown to builders is a line of the registry', () => {
  const shown = JSON.parse(html['index.html'].match(/<pre class="code"[^>]*><code>([\s\S]*?)<\/code>/)[1]), real = entry(`${shown.no}|${shown.date}`);
  for (const [k, v] of Object.entries(shown)) if (k !== 'chain') assert.deepEqual(real[k], v, k);
  shown.chain.forEach((c, i) => { for (const [k, v] of Object.entries(c)) assert.deepEqual(real.chain[i][k], v, k); });
});

test('"Being built" goes when the feature list says built', t => {
  if (!existsSync(at('docs/FEATURES.md'))) return t.skip('the private feature list is not here');
  const built = [...read('docs/FEATURES.md').matchAll(/^\|\s*(\d+)\s*\|.*\|\s*(built\b[^|]*)\|\s*$/gm)].map(m => Number(m[1]));
  assert.deepEqual(READY, built, `set READY in site/words.js to [${built.join(', ')}]`);
  for (const f of all(html['index.html'], /class="soon" data-f="([\d ]+)"/g).flatMap(s => s.split(' '))) assert.ok(f >= 1 && f <= 29, f);
});

test('nothing that works is still marked, and nothing is promised that is not there', () => {
  for (const f of all(html['index.html'], /class="soon" data-f="([\d ]+)"/g).flatMap(s => s.split(' '))) assert.ok(READY.includes(Number(f)), `the page still shows "Being built" for ${f}`);
  assert.ok([10, 28, 29].every(f => READY.includes(f)), 'the Android app, Shrutam-2 behind a server and the recorded voice');
  assert.ok(existsSync(at('android/build.gradle.kts'))); assert.ok(JSON.parse(read('app/assets.json')).audio.length > 100, 'the recorded voice is inside the app');
  const [en] = html['index.html'].match(/data-t="b1t">[^<]*/), data = [en, HI.b1t].join(' ');
  if (!existsSync(at('registry/releases.jsonl'))) assert.doesNotMatch(data, /release|fingerprint|संस्करण|फ़िंगरप्रिंट/i, 'no release of the data has been made');
});

test('the check box: words for each kind of answer', () => {
  const t = translator('en'), day = d => d;
  const ask = q => { const typed = parseQuery(plainPack(q), fixture.aliases); return { ...explain(check(plainPack(q), fixture), typed, fixture, t, day), link: appLink(q, typed) }; };
  const nim = ask('nimesulide 200 mg tablet');
  assert.equal(nim.entry.no, 'S.O. 6091(E)'); assert.match(nim.say, /Nimesulide 200 mg/); assert.equal(nim.link, 'app/#/answer?q=nimesulide+200+mg&form=tablet');
  assert.ok(ask('nimesulide').asks.length >= 2);
  const none = ask('paracetamol 500 mg');
  assert.equal(none.entry, null); assert.match(none.say, /up to 2026-12-04/); assert.match(none.say, /does not clear/);
  assert.match(ask('zzqx').say, /not in our orders/i);
  assert.equal(ask('S.O. 4471(E)').entry.no, 'S.O. 4471(E)');
  assert.match(ask('S.O. 1(E)').say, /not among/);
  assert.equal(ask('nimesulide 50 mg child 5 years').link.includes('who=child'), true);
});

test('the check box: an old order number, a strength no order names, one form, animals, groups and tests', () => {
  for (const lang of ['en', 'hi']) {
    const t = translator(lang), ask = q => { const typed = parseQuery(plainPack(q), registry.aliases); return { ...explain(check(plainPack(q), registry), typed, registry, t, d => d, GROUP_NAMES), link: appLink(q, typed) }; };
    const has = (x, ...rx) => { for (const r of rx) assert.match([x.say, x.note, ...x.asks ?? []].join(' '), r); assert.doesNotMatch([x.say, x.note].join(' '), /undefined|\{|null/); };
    has(ask('S.O. 815(E)'), /815\(E\)/, /2016-12-01/, /2017-12-15/, /4711\(E\)/);
    has(ask('glimepiride 4 mg + pioglitazone 15 mg + metformin 500 mg'), /4711/, /4471\(E\), S\.O\.\s4472\(E\)/, lang === 'en' ? /not a statement about your product/ : /कोई राय नहीं/);
    has(ask('nimesulide 100 mg + paracetamol 325 mg film coated tablet for adult'), /2394\(E\) \(/);
    has(ask('chloramphenicol for animals'), lang === 'en' ? /Does this animal give food/ : /दूध, अंडे या मांस/); assert.match(ask('chloramphenicol for a dog').link, /animal=other/);
    has(ask('antihistamine + bronchodilator'), /Antihistamine, Bronchodilator/, /290\(E\)/); has(ask('ursodeoxycholic acid tablet'), /180\(E\)/, lang === 'en' ? /stops import only: .*porcine/ : /सिर्फ़ आयात .*porcine/); has(ask('TB test kit'), /432\(E\)/); has(ask('G.S.R. 433(E)'), lang === 'en' ? /stops the import/ : /आयात/);
  }
});

test('a sentence with a number is used only when the number is there', () => {
  assert.equal(fill('{a} of {b}', { a: '1', b: '2' }), '1 of 2');
  assert.equal(fill('{a} of {b}', { a: '1' }), null);
  assert.equal(fill('{a}', { a: null }), null);
});

test('the first view stays light and the head is complete', () => {
  const size = p => statSync(at(p)).size;
  const first = ['site/index.html', 'site/boot.js', 'site/site.js', 'site/site.css', 'site/words.js', 'site/answer.js', 'site/media/gsr-69e-1991.webp', 'ui/tokens.css', 'ui/kit.css', 'ui/shell.js', 'ui/facts.json', 'app/fonts/eczar-latin.woff2', 'app/fonts/eczar-devanagari.woff2'].reduce((s, p) => s + size(p), 0);
  assert.ok(first < 400_000, `${first} bytes`);
  for (const f of readdirSync(at('site/media'))) assert.ok(size('site/media/' + f) < 130_000, `${f} is heavy`);
  for (const p of PAGES) { assert.match(html[p], /<title>[^<]{10,60}<\/title>/); assert.match(html[p], /<meta name="description" content="[^"]{20,200}"/); assert.equal(all(html[p], /(<h1)\b/g).length, 1); }
  assert.match(html['index.html'], /og:image" content="https:\/\/[^"]+\/media\/share\.jpg"/);
  for (const tag of all(PAGES.map(p => html[p]).join(''), /(<img\b[^>]*>)/g)) assert.match(tag, /width="\d+" height="\d+".*alt="[^"]+"/, tag);
});

test('the numbers of our test are the ones in results/summary.json', () => {
  const { both_tests: S } = JSON.parse(read('results/summary.json')).sets, { fields, accepted, silent, review, abstain, docs } = S.OURS;
  for (const [name, text] of [['English', html['index.html']], ['Hindi', JSON.stringify(HI)]]) {
    const part = name === 'English' ? text.slice(text.indexOf('class="tested"'), text.indexOf('data-t="lines"')) : [HI.tH, HI.t1n, HI.t1, HI.tEnd].join(' ');
    const wants = name === 'English' ? [docs, fields, accepted, silent, review + abstain, S.B2.silent] : [docs, fields, accepted, silent];
    for (const n of wants) assert.match(part, new RegExp(`(?<!\\d)${n}(?!\\d)`), `${name}: ${n}`);
  }
});
