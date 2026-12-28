// Which language a page opens in. Four places hold the rule, because each has to work without the others: the two scripts that run before the
// first paint, the phone app (also offline and inside the Android app, which carries a copy of app/) and the bar of the rooms and the site.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const read = path => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8');
/** [phone, chosen, the rooms and the site, the app] */
const CASES = [
  ['hi-IN', null, 'hi', 'hi'], ['hi', null, 'hi', 'hi'], ['HI-in', null, 'hi', 'hi'], ['en-IN', null, 'en', 'en'], ['ta-IN', null, 'en', 'en'], ['hil-PH', null, 'en', 'en'], ['', null, 'en', 'en'], [undefined, null, 'en', 'en'],
  ['hi-IN', 'en', 'en', 'en'], ['en-IN', 'hi', 'hi', 'hi'], ['hi-IN', 'hi', 'hi', 'hi'], ['hi-IN', 'ta', 'en', 'ta'], ['en-IN', 'ta', 'en', 'ta'], ['hi-IN', 'blocked', 'hi', 'hi'], ['en-IN', 'blocked', 'en', 'en'],
];
const storage = chosen => ({ getItem: () => { if (chosen === 'blocked') throw new Error('blocked'); return chosen; } });

/** Runs a script that stands in the head of a page, and gives back the language it set. */
function boot(code, phone, chosen) {
  const root = { lang: 'en', classList: { add() {}, remove() {} } }, el = () => ({ style: {} });
  const document = { documentElement: root, currentScript: { src: 'https://rokpatra.example/boot.js' }, createElement: el, head: { append() {}, appendChild() {} } };
  vm.runInNewContext(code, { document, navigator: { language: phone }, localStorage: storage(chosen), location: { hash: '' }, setTimeout() {}, URL, matchMedia: () => ({ matches: false }), window: {} });
  return root.lang;
}

test('the rooms and the site: a Hindi phone gets Hindi, a choice wins, any other phone gets English', async () => {
  globalThis.HTMLElement = class {}; globalThis.customElements = { define() {} };
  const { lang } = await import('../../ui/shell.js');
  for (const [phone, chosen, rooms] of CASES) {
    Object.defineProperty(globalThis, 'navigator', { value: { language: phone }, configurable: true }); globalThis.localStorage = storage(chosen);
    assert.equal(lang(), rooms, `phone ${phone}, chosen ${chosen}`);
    assert.equal(boot(read('site/boot.js'), phone, chosen), rooms, `site/boot.js: phone ${phone}, chosen ${chosen}`);
  }
});

test('the phone app follows the same rule, before the first paint and after it', () => {
  const line = /^let lang = (.+?;)/m.exec(read('app/app.js'))[1];
  for (const [phone, chosen, , app] of CASES) {
    assert.equal(boot(read('app/boot.js'), phone, chosen), app, `app/boot.js: phone ${phone}, chosen ${chosen}`);
    const store = { get: () => chosen === 'blocked' ? null : chosen };
    assert.equal(vm.runInNewContext(line, { store, LANGS: { en: 1, hi: 1, ta: 1 }, navigator: { language: phone } }), app, `app/app.js: phone ${phone}, chosen ${chosen}`);
  }
});

test('no page reads the choice by itself, and none but a button writes it', () => {
  const walk = dir => readdirSync(new URL(`../../${dir}/`, import.meta.url), { withFileTypes: true }).flatMap(f => f.isDirectory() ? walk(`${dir}/${f.name}`) : [`${dir}/${f.name}`]);
  const files = ['app', 'site', 'ui', 'work', 'server/docs'].flatMap(walk).filter(f => /\.(?:js|html)$/.test(f));
  assert.deepEqual(files.filter(f => /['"]rp-lang['"]/.test(read(f))).sort(), ['app/app.js', 'app/boot.js', 'site/boot.js', 'ui/shell.js', 'work/poster/poster.js']);
  const writes = files.flatMap(f => read(f).split('\n').filter(l => /set(?:Item)?\('rp-lang'/.test(l)).map(l => [f, l.trim()]));
  assert.deepEqual(writes.map(w => w[0]).sort(), ['app/app.js', 'ui/shell.js']);
  for (const page of ['site/index.html', 'site/privacy.html', 'site/404.html']) assert.match(read(page), /<script src="\/?boot\.js"><\/script>/, page);
  assert.match(read('android/build.gradle.kts'), /into\(assets\.dir\("app"\)\)/, 'the Android app is a copy of app/, so it has the same rule');
});
