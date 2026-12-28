// Words on the screen: nothing missing in English or Hindi, the drafts only use known keys, and nothing ever clears a medicine.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { LANGS, S, loadLang, translator } from '../../app/strings.js';
import { DRAFTS } from '../../app/strings-drafts.js';

const read = f => readFileSync(new URL('../../app/' + f, import.meta.url), 'utf8');
const vars = s => [...s.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort().join();
const code = ['app.js', 'index.html', 'samples.js', 'voicebox.js', 'packbox.js', 'watch.js', 'reader.js'].map(read).join('\n');

test('English and Hindi have the same keys, and the same blanks to fill', () => {
  assert.deepEqual(Object.keys(S.hi).sort(), Object.keys(S.en).sort());
  for (const k of Object.keys(S.en)) assert.equal(vars(S.hi[k]), vars(S.en[k]), k);
});
test('every key the page asks for exists', () => {
  const used = [...code.matchAll(/\b(?:t|say)\('(\w+)'/g), ...code.matchAll(/data-t(?:-label)?="(\w+)"/g), ...code.matchAll(/title: '(\w+)'/g)].map(m => m[1]).filter(k => !/_$/.test(k));
  assert.ok(used.length > 60, `only ${used.length} keys found`);
  for (const k of new Set(used)) assert.ok(k in S.en, k);
  for (const [, k] of code.matchAll(/'((?:v|pc|w|rd|r)[A-Z]\w+)'/g)) assert.ok(k in S.en, k);      // keys that are chosen in a condition
});
test('every reason the reader can give has our own words', () => {
  const gate = readFileSync(new URL('../../rokpatra/gate.py', import.meta.url), 'utf8'), codes = [.../^REASONS = \{([\s\S]*?)^\}/m.exec(gate)[1].matchAll(/^ {4}"(\w+)":/gm)].map(m => m[1]);
  assert.ok(codes.length > 10);
  for (const c of codes) assert.ok(`y_${c}` in S.hi, c);
});
test('ten machine drafts: marked as drafts, only known keys, same blanks', async () => {
  const drafts = Object.keys(LANGS).filter(l => LANGS[l].draft);
  assert.deepEqual(drafts.sort(), Object.keys(DRAFTS).sort());
  assert.equal(drafts.length, 10);
  for (const [l, d] of Object.entries(DRAFTS)) {
    assert.deepEqual(Object.keys(d).sort(), Object.keys(DRAFTS.bn).sort(), l);
    assert.ok(d.draft && d.safety, l);
    for (const [k, v] of Object.entries(d)) { assert.ok(k in S.en, `${l}.${k}`); assert.equal(vars(v), vars(S.en[k]), `${l}.${k}`); }
  }
  await loadLang('ta');
  assert.equal(translator('ta')('safety'), DRAFTS.ta.safety);
  assert.equal(translator('ta')('h1a'), S.en.h1a, 'a missing line falls back to English');
});
test('the safety line is the fixed one', () => {
  assert.equal(S.en.safety, 'Do not stop or change a medicine on your own. Show this to your doctor or pharmacist.');
});
test('no word on the page clears a medicine', () => {
  for (const [k, v] of Object.entries(S.en)) assert.doesNotMatch(v, /\b(safe|approved|allowed|zero silent errors|human verified|no list exists)\b/i, k);
  for (const [k, v] of Object.entries(S.hi)) assert.doesNotMatch(v, /सुरक्षित|मंज़ूर|मंजूर|अनुमति|स्वीकृत/, k);
  assert.doesNotMatch(read('index.html'), /\b(safe|approved|allowed)\b(?!-)/i);
});
test('nothing is fetched from another host', () => {
  for (const f of readdirSync(new URL('../../app/', import.meta.url)).filter(f => /\.(js|css|html|webmanifest)$/.test(f)))
    assert.doesNotMatch(read(f), /(?:src|href|import|url\(|fetch\()\s*[=(]?\s*["'(]*https?:\/\//i, f);
});
test('the offline list matches the files on disk (run node app/build.mjs)', () => {
  const self = {}; new Function('self', read('precache.js'))(self);
  for (const f of [...self.ROK.shell, ...self.ROK.proofs, ...self.ROK.audio]) readFileSync(new URL('../../app/' + f, import.meta.url));
  assert.ok(self.ROK.shell.includes('registry.json') && self.ROK.shell.includes('index.html') && self.ROK.shell.includes('strings-drafts.js'));
  assert.equal(JSON.parse(read('assets.json')).version, self.ROK.version);
});
