// Real-browser check of the app. Needs a Playwright that is already installed somewhere:
//   PLAYWRIGHT=<path to node_modules/playwright> AXE=<path to axe.min.js> node tests/app/browser.cjs [part ...]
// Parts: nine, use, kinds, offline, voice, colour, code, watch, server, alone, native, big, look, rooms, front, drafts1, drafts2, axe. Each starts its own small server, so they can run side by side.
// rooms and front make a copy for a plain web host with scripts/build_web.py first and need PYTHON=<path to python>.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const APP = path.resolve(process.env.APP || path.join(__dirname, '../../app')), SHOTS = process.env.SHOTS || '';
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json', '.mp3': 'audio/mpeg' };
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }, DESK = { viewport: { width: 1366, height: 768 } };
let failed = 0;
const PACK = 'Generic Name: Nimesulide Tablets IP 200 mg\nBrand Name: Nimtest 200\nBatch No: NT2041\nMfg: 05/2025\nExp: 04/2028\nhttps://track.example.org/p/NT2041';
/** A browser that hears this sentence. */
const LISTENS = said => { window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { setTimeout(() => { const r = [[{ transcript: said }]]; r[0].isFinal = true; this.onresult?.({ results: r, resultIndex: 0 }); this.onend?.(); }, 50); } abort() {} }; };
/** What stands beside the app, per part. `next` replaces the answer of the reader. */
const ANSWER = require('./fixture-read.json').answer, room = '<!doctype html><title>room</title>';
let running = null;
const BESIDE = {
  server: { '/api/v1/health': { ok: true, version: '1', reader: 'cache', asr: 'shrutam', covers_until: '2026-01-01' }, '/api/v1/queue': { items: [] }, '/api/v1/read': { job: 'j1' }, '/api/v1/read/j1': () => running.next ?? ANSWER,
    '/api/v1/listen': { text: 'निमेसुलाइड', names: [], source: 'shrutam' }, '/work/stock/': room, '/work/orders/': room, '/desk/': room, '/pages/1.png': room, '/': room },
};
const ok = (yes, name, more = '') => { if (!yes) failed++; console.log(`${yes ? 'PASS' : 'FAIL'}  ${name}${more !== '' ? '  [' + more + ']' : ''}`); };

/** beside: { address: answer }. Then the app is at /app/, the way the RokPatra server and the web copy host it, next to those addresses. */
function serve(beside) {
  const hits = [], bodies = {};
  const s = http.createServer(async (q, r) => {
    const all = decodeURIComponent(new URL(q.url, 'http://x').pathname), p = beside && all.startsWith('/app/') ? all.slice(4) : all, f = path.join(APP, p === '/' ? 'index.html' : p);
    hits.push(all);
    if (beside && p === all) {
      const parts = []; for await (const b of q) parts.push(b); bodies[all] = Buffer.concat(parts);
      const a = beside[all], got = typeof a === 'function' ? a(q) : a, page = typeof got === 'string';
      r.writeHead(got ? 200 : 404, { 'content-type': page || !got ? 'text/html' : 'application/json' }); return r.end(page ? got : got ? JSON.stringify(got) : 'no');
    }
    if (!f.startsWith(APP) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
    const b = fs.readFileSync(f), t = TYPES[path.extname(f)] || 'application/octet-stream', z = /text|json|svg|manifest/.test(t);
    r.writeHead(200, { 'content-type': t, 'cache-control': 'no-cache', ...(z ? { 'content-encoding': 'gzip' } : {}) }); r.end(z ? zlib.gzipSync(b) : b);
  });
  return new Promise(ok => s.listen(0, '127.0.0.1', () => ok({ s, hits, bodies, url: `http://127.0.0.1:${s.address().port}/${beside ? 'app/' : ''}` })));
}
async function open(b, url, opt, { lang, init, hash = '', arg } = {}) {
  const c = await b.newContext(opt);
  if (lang) await c.addInitScript(l => { try { localStorage.getItem('rp-lang') || localStorage.setItem('rp-lang', l); } catch { /* no storage */ } }, lang);
  if (init) await c.addInitScript(init, arg);
  const p = await c.newPage(); p.errs = [];
  p.on('console', m => { if (m.type() === 'error' || /Content Security/.test(m.text())) p.errs.push(m.text()); });
  p.on('pageerror', e => p.errs.push('PAGE ' + e.message));
  await p.goto(url + hash); await p.waitForFunction(() => /\d/.test(document.querySelector('#fresh').textContent));
  return p;
}
/** Recorded sentences end at once and are counted, so a test does not wait for the sound. */
const QUICK = () => { window.clips = 0; window.Audio = class { play() { window.clips++; setTimeout(() => this.onended(), 5); return Promise.resolve(); } pause() {} }; };
const verdict = p => p.locator('#verdict h1').innerText();
const kind = p => p.locator('#v-answer .card').getAttribute('class');

/** The copy for a plain web host, served from its own port the way such a host would. */
async function webCopy() {
  const folder = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'rokpatra-copy-')), missed = [];
  require('node:child_process').execFileSync(process.env.PYTHON || 'python', [path.join(__dirname, '../../scripts/build_web.py'), '--out', folder], { timeout: 120000 });
  const host = http.createServer((q, r) => {
    let f = path.join(folder, decodeURIComponent(new URL(q.url, 'http://x').pathname)); if (f.endsWith(path.sep)) f += 'index.html';
    if (!f.startsWith(folder) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { missed.push(q.url); r.writeHead(404, { 'content-type': 'text/html' }); return r.end('no'); }
    r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); r.end(fs.readFileSync(f));
  });
  await new Promise(done => host.listen(0, '127.0.0.1', done));
  return { at: `http://127.0.0.1:${host.address().port}/`, missed, close() { host.closeAllConnections(); host.close(); fs.rmSync(folder, { recursive: true, force: true }); } };
}
/** room() opens one page of that copy for a person who has chosen a language. */
const visitor = (b, at, part) => ({
  async room(where, lang, size = PHONE) {
    const c = await b.newContext({ ...size, serviceWorkers: 'block' }), p = await c.newPage(); p.errs = [];
    await c.addInitScript(l => { try { localStorage.setItem('rp-lang', l); } catch { /* no storage */ } }, lang);
    p.on('console', m => { if (m.type() === 'error') p.errs.push(m.text()); }); p.on('pageerror', e => p.errs.push('PAGE ' + e.message));
    await p.goto(at + where); await p.waitForLoadState('networkidle'); return p;
  },
  shot: (p, name) => SHOTS && p.screenshot({ path: path.join(SHOTS, `${part}-${name}.png`) }),
});

/** Every main screen at one width: nothing wider than the phone, no cut words, big targets, nothing jumping. */
const SIZES = { 320: { ...PHONE, viewport: { width: 320, height: 640 } }, 390: PHONE, 1366: DESK };
async function looks(b, url, plan) {
  const pages = { home: '#/', red: '#/answer?q=nimesulide+200+mg&who=adult&form=tablet', ask: '#/answer?q=nimesulide', amber: '#/answer?q=chlorpheniramine+1+mg+%2B+phenylephrine+2.5+mg+%2B+paracetamol+125+mg&who=child&age=3&form=syrup', grey: '#/answer?q=paracetamol+500+mg&who=adult', changes: '#/changes', how: '#/how', watch: '#/watch' };
  for (const [name, langs] of plan) for (const lang of langs) {
    const size = SIZES[name];
    const wide = [], small = [], shift = [];
    const p = await open(b, url, { ...size, serviceWorkers: 'block' }, { lang, init: () => { window.cls = 0; new PerformanceObserver(l => l.getEntries().forEach(e => { if (!e.hadRecentInput) window.cls += e.value; })).observe({ type: 'layout-shift', buffered: true }); } });
    for (const [k, h] of Object.entries(pages)) {
      await p.goto('about:blank'); await p.goto(url + h); await p.waitForFunction(() => /\d/.test(document.querySelector('#fresh').textContent)); await p.waitForTimeout(350);
      const r = await p.evaluate(width => ({
        over: document.documentElement.scrollWidth - width,      // not innerWidth: a phone browser widens that to fit whatever sticks out
        cut: [...document.querySelectorAll('button,a,h1,h2,label span,.tag')].filter(e => e.checkVisibility() && !e.closest('.vh') && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent.trim().slice(0, 25)),
        small: [...document.querySelectorAll('button,.btn,select,input:not([type=radio]):not([type=checkbox]),summary,.tabs a')].filter(e => e.checkVisibility()).map(e => [e.textContent.trim().slice(0, 18) || e.id, e.getBoundingClientRect()]).filter(([, r]) => r.height < 44 || r.width < 44).map(([t, r]) => `${t}:${Math.round(r.width)}x${Math.round(r.height)}`), cls: window.cls }), size.viewport.width);
      if (r.over > 0) wide.push(`${k}+${r.over}`); if (r.cut.length) wide.push(`${k} cut ${r.cut.slice(0, 3)}`); if (r.small.length) small.push(`${k} ${r.small.slice(0, 3)}`); if (r.cls > 0.02) shift.push(`${k} ${r.cls.toFixed(3)}`);
    }
    ok(!wide.length, `${name} ${lang}: nothing wider than the screen`, wide.join('; ')); ok(!small.length, `${name} ${lang}: touch targets 44 px or more`, small.join('; ')); ok(!shift.length, `${name} ${lang}: layout shift under 0.02`, shift.join('; '));
    await p.context().close();
  }
}

const parts = {
  /** The first nine browser test cases of AGENTS.md, at both sizes, then again with the server gone and the radio off. */
  async nine(b, url, srv) {
    const THREE = m => `#/answer?q=${encodeURIComponent(`glimepiride 2 mg + pioglitazone 15 mg + metformin ${m} mg`)}&who=adult&form=tablet`;
    const pages = [];
    for (const [size, name] of [[PHONE, 'phone'], [DESK, 'desktop']]) { const p = await open(b, url, size); await p.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 20000 }); await p.goto(url + '#/how'); await p.click('#saveproofs'); await p.waitForFunction(() => /^(\d+) of \1$/.test(document.querySelector('#saved').textContent), null, { timeout: 40000 }); pages.push([p, name]); }
    const walk = async (p, name) => {
      const see = async h => { await p.goto('about:blank'); await p.goto(url + h); await p.waitForSelector('#verdict'); const card = p.locator('#v-answer .card'); return { word: (await verdict(p)).trim(), text: (await card.innerText()).replace(/\u00a0/g, ' '), tone: await card.getAttribute('class') }; };
      await p.goto('about:blank'); await p.goto(url); await p.waitForFunction(() => /\d/.test(document.querySelector('#fresh').textContent));
      await p.fill('#q', 'nimesulide 200 mg tablet'); await p.click('#add'); await p.locator('label:has([name=who][value=adult])').click(); await p.click('.go'); await p.waitForSelector('#verdict');
      let text = (await p.locator('#v-answer').innerText()).replace(/\u00a0/g, ' '); await p.locator('.proof img').scrollIntoViewIfNeeded();
      const picture = await p.waitForFunction(() => document.querySelector('.proof img')?.naturalWidth > 0, null, { timeout: 5000 }).then(() => true, () => false);
      ok(/^Prohibited/m.test(text) && /S\.O\. 6091\(E\)/.test(text) && /29 Dec 2025/.test(text) && picture, `${name} 1: nimesulide 200 mg, adult`);
      let r = await see('#/answer?q=nimesulide'); ok(r.word === 'Depends' && await p.locator('.asks').count() === 1, `${name} 2: no strength, a question and no verdict`, r.word);
      r = await see('#/answer?q=nimesulide&who=child&age=8'); ok(r.word === 'Prohibited' && /G\.S\.R\. 82\(E\)/.test(r.text) && /10 Feb 2011/.test(r.text), `${name} 3: nimesulide, child of 8`);
      r = await see(THREE(850)); ok(r.word === 'Prohibited' && /2018/.test(r.text) && /2019/.test(r.text) && /9 Jan 2026/.test(r.text) && /Supreme Court/.test(r.text), `${name} 4: the 850 mg set, with its chain`);
      r = await see('#/answer?q=glimepiride+%2B+pioglitazone+%2B+metformin&who=adult&form=tablet'); ok(r.word === 'Depends' && await p.locator('.asks [data-ask=strength]').count() === 1, `${name} 4: without strengths it asks`, r.word);
      r = await see(THREE(500)); ok(r.word === 'Restricted' && /S\.O\. 4711\(E\)/.test(r.text) && /7 Sept? 2018/.test(r.text) && await p.locator('.must').count() === 1 && !/\ballowed\b/i.test(r.text.replace(/^.*lang.*$/gm, '')), `${name} 4: with 500 mg the condition`, r.word);
      const FOUR = '#/answer?q=paracetamol+%2B+caffeine+%2B+phenylephrine+%2B+chlorpheniramine'; r = await see(FOUR); ok(r.word === 'Restricted' && /4595\(E\)/.test(r.text) && /children below four years/.test(r.text) && await p.locator('.asks').count() === 0, `${name} 5: the label rule of 2026 holds for every pack, so no age is asked`, r.word);
      r = await see(FOUR + '&who=adult'); const others = await p.locator('.others').allTextContents(); ok(r.word === 'Restricted' && /4595\(E\)/.test(r.text) && others.some(o => /4616\(E\)/.test(o)), `${name} 5: for an adult the same, with the older order that was lifted below`, r.word);
      r = await see('#/answer?q=aceclofenac+%2B+paracetamol+%2B+ranitidine&who=adult&form=tablet'); ok(r.word === 'Almost a match' && /Yours|The order also/.test(r.text), `${name} 6: one ingredient different`, `${r.word}: ${(await p.locator('#verdict').innerText()).split('\n').pop()}`);
      r = await see('#/answer?q=paracetamol+500+mg&who=adult'); ok(r.word === 'Not found' && /up to 4 Dec 2026|up to \d+ \w+ 20\d\d/.test(r.text) && !/\bsafe\b/i.test(r.text), `${name} 7: not found, with the date`);
      await p.evaluate(() => localStorage.setItem('rp-lang', 'hi')); r = await see('#/answer?q=nimesulide+200+mg&who=adult&form=tablet');
      const english = await p.evaluate(() => [...document.querySelectorAll('#v-answer .card h1,#v-answer .card h2,#v-answer .card dt,#v-answer .card button,#v-answer .card summary,#v-answer .card .tag,#v-answer .card .never,#v-answer .card .dates')].filter(e => !e.closest('[lang=en]') && e.checkVisibility() && !/[\u0900-\u097F]/.test(e.innerText)).map(e => e.innerText));
      ok(r.word === 'प्रतिबंधित' && !english.length, `${name} 9: every label in Hindi`, english.join('; ')); await p.evaluate(() => localStorage.setItem('rp-lang', 'en'));
    };
    for (const [p, name] of pages) await walk(p, name);
    srv.s.closeAllConnections(); await new Promise(r => srv.s.close(r));
    for (const [p, name] of pages) { await p.context().setOffline(true); await walk(p, `offline (case 8), ${name}`); ok(!p.errs.length, `${name}: no errors`, p.errs.slice(0, 3).join(' | ')); }
  },
  async use(b, url) {
    const p = await open(b, url, PHONE);
    await p.click('.go');
    ok(await p.locator('#qerr').isVisible() && await p.evaluate(() => document.activeElement.id) === 'q', 'empty check: message and focus on the box');
    await p.fill('#q', 'nime'); await p.waitForSelector('#sug li');
    ok(/nimesulide/i.test(await p.locator('#sug li').first().innerText()), 'suggestion for "nime"');
    await p.keyboard.press('ArrowDown'); await p.keyboard.press('Enter');
    ok(await p.locator('#cells .cell-main').count() === 1, 'arrow and Enter add the suggestion');
    await p.locator('[data-edit]').first().click(); await p.fill('#ed [name=v]', '200'); await p.click('#ed .btn-main');
    ok(/200 mg/.test(await p.locator('#cells').innerText()), 'strength edited in the dialog');
    await p.fill('#q', 'paracitamoll 325mg'); await p.keyboard.press('Enter');
    ok(await p.locator('[data-fix]').count() > 0, 'a misspelt name is flagged and offered, not changed', await p.locator('#strip-hint').innerText());
    await p.locator('[data-fix]').first().click();
    ok(/Paracetamol/.test(await p.locator('#cells').innerText()), 'the offer replaces the name');
    await p.locator('[data-del]').nth(1).click();
    ok(await p.locator('#cells .cell-main').count() === 1, 'remove works');
    await p.locator('label:has([name=who][value=child])').click(); await p.click('.go');
    ok(await p.locator('#ageerr').isVisible(), 'child without an age: message');
    await p.fill('#age', '8'); await p.click('.go'); await p.waitForSelector('#verdict');
    ok(/is-red/.test(await kind(p)), 'nimesulide 200 mg, child of 8', await verdict(p));
    ok(/Do not stop or change a medicine on your own\. Show this to your doctor or pharmacist\./.test(await p.locator('#v-answer').innerText()), 'safety line on the card');
    ok(await p.evaluate(() => document.activeElement.id) === 'verdict', 'focus moves to the result');
    await p.goBack(); await p.waitForSelector('#v-check:not([hidden])');
    ok(await p.locator('#cells .cell-main').count() === 1, 'back keeps the strip');
    // every sample ends in an answer
    const want = { nime200: 'red', nimepara: 'red', gpm: 'red', keto: 'red', cold: 'amber', para: 'grey' };
    for (const id of await p.locator('[data-sample]').evaluateAll(l => l.map(x => x.dataset.sample))) {
      await p.goto(url + '#/'); await p.locator(`[data-sample=${id}]`).click();
      if (await p.locator('#use').count()) await p.click('#use'); else await p.locator('[data-nd]').nth(1).click();
      if (id === 'cold' && !await p.locator('[name=who]:checked').count()) await p.locator('label:has([name=who][value=child])').click();
      await p.click('.go'); await p.waitForSelector('#verdict');
      ok(!want[id] || (await kind(p)).includes('is-' + want[id]), 'sample ' + id, (await verdict(p)).trim());
    }
    await p.goto(url + '#/'); await p.evaluate(() => { document.querySelectorAll('[data-del]').forEach(() => document.querySelector('[data-del]').click()); });
    await p.fill('#q', 'S.O. 4471(E)'); await p.keyboard.press('Enter'); await p.waitForSelector('#verdict');
    ok(/4471/.test(await p.locator('#v-answer').innerText()), 'an order number opens the order', (await verdict(p)).trim());
    // questions one at a time to a firm answer
    await p.goto(url + '#/answer?q=nimesulide'); await p.waitForSelector('.asks');
    const seen = [];
    for (let i = 0; i < 5 && await p.locator('.asks').count(); i++) {
      seen.push((await p.locator('.asks .q p').first().innerText()).trim());
      if (await p.locator('.asks [data-ask=strength]').count()) { await p.fill('.asks [name=v]', '200'); await p.click('.asks form button'); } else await p.locator('.asks [data-set]').first().click();
      await p.waitForTimeout(80);
    }
    ok(/is-red/.test(await kind(p)), 'nimesulide: questions lead to an answer', seen.join(' > '));
    // the form of the pack is part of the question, so it is always on the screen and never left over from another pack
    const cells = () => p.locator('#cells').innerText().then(t => t.replace(/\n+/g, ' '));
    await p.goto(url + '#/'); await p.evaluate(() => { document.querySelectorAll('[data-del]').forEach(() => document.querySelector('[data-del]').click()); });
    await p.fill('#q', 'nimesulide syrup 50 mg'); await p.click('#add'); ok(/Nimesulide 50 mg Syrup or liquid Form/.test(await cells()), 'a form that was typed stands on the strip', await cells());
    await p.locator('[data-del]').first().click(); await p.fill('#q', 'ketoprofen .5 mg'); await p.click('#add'); ok(/^Ketoprofen 0\.5 mg$/.test((await cells()).trim()), 'and goes with the last name; .5 mg stays 0.5 mg', await cells());
    await p.fill('#q', 'tablet SR'); await p.click('#add'); ok(/SR or ER tablet/.test(await cells()), 'a form alone is taken', await cells());
    await p.locator('label:has([name=who][value=adult])').click(); await p.click('.go'); await p.waitForSelector('#verdict'); ok(/SR or ER tablet/.test(await p.locator('.strip-mini').innerText()), 'the answer says for which form it is', (await p.locator('.strip-mini').innerText()).replace(/\n+/g, ' '));
    await p.goto(url + '#/'); await p.click('[data-noform]'); ok(!/tablet/.test(await cells()) && /Ketoprofen/.test(await cells()), 'the form can be taken away');
    // what cannot be read is said, and nothing is cut off
    await p.fill('#q', '200 mg'); await p.click('.go'); ok(await p.locator('#qerr').isVisible() && /200 mg/.test(await p.locator('#qerr').innerText()) && !/answer/.test(await p.evaluate(() => location.hash)), 'an amount without a name stops the check', await p.locator('#qerr').innerText());
    const many = Array.from({ length: 30 }, (_, i) => `some other substance ${i} 10 mg`).concat('nimesulide 200 mg').join(' + ');
    await p.fill('#q', many); await p.click('.go'); await p.waitForSelector('#verdict'); ok(await p.locator('.strip-mini li:not(.for)').count() === 32 && /Nimesulide 200 mg/.test(await p.locator('.strip-mini').innerText()), 'a list of 32 names is checked whole');
    await p.goto(url + '#/answer?q=' + 'x'.repeat(4100)); await p.waitForSelector('#v-answer h1'); ok(/too long/.test(await p.locator('#v-answer').innerText()) && !await p.locator('#verdict').count(), 'a longer one is refused, not cut', await p.locator('#v-answer h1').innerText());
    await p.goto(url + '#/answer?q=nimesulide+2+%25&who=adult&form=tablet'); await p.waitForSelector('#verdict'); ok(await p.locator('.asks [data-ask=strength]').count() === 1, 'an amount that cannot be compared with the order is asked again');
    // hostile address bar
    await p.goto(url + '#/answer?q=' + encodeURIComponent('<img src=x onerror=window.hit=1> 5 mg')); await p.waitForSelector('#verdict');
    ok(!await p.evaluate(() => window.hit) && !await p.locator('#v-answer img[src=x]').count(), 'markup in the address is shown as text');
    await p.goto(url + '#/order/nothing'); await p.waitForSelector('#v-changes:not([hidden])'); ok(true, 'unknown order goes to the list');
    for (const f of ['animal', 'human', 'all']) { await p.locator(`label:has([name=flt][value=${f}])`).click(); ok(await p.locator('.chg').count() > 0, 'filter ' + f, await p.locator('.chg').count() + ' groups'); }
    await p.selectOption('#lang', 'ta'); await p.waitForFunction(() => document.documentElement.lang === 'ta');
    ok(await p.locator('#draft').isVisible() && /[஀-௿]/.test(await p.locator('#v-changes h1').innerText()), 'Tamil loads on demand with the draft note');
    ok(!p.errs.length, 'no console or CSP errors', p.errs.slice(0, 3).join(' | '));
  },

  /** Orders that name one form, one kind of animal or certain strengths, order numbers of 2016, and names of groups. */
  async kinds(b, url) {
    const p = await open(b, url, PHONE), at = async h => { await p.goto('about:blank'); await p.goto(url + h); await p.waitForSelector('#verdict'); };
    const tap = async n => { await p.locator('.asks [data-set]').nth(n).click(); await p.waitForTimeout(120); }, card = () => p.locator('#v-answer').innerText();
    const pair = '#/answer?q=nimesulide+100+mg+%2B+paracetamol+325+mg&who=adult';
    await at(pair); await tap(0); ok(/Dispersible tablet/.test(await p.locator('.asks').innerText()), 'a tablet of nimesulide + paracetamol: asks if it is dispersible');
    await tap(1); ok(!/is-red/.test(await kind(p)) && /S\.O\.\s2394\(E\) \(dispersible tablet\)/.test(await card()) && /not a statement about your product/.test(await card()), 'not dispersible: no flat stop, the order and its form are shown');
    await at(pair); await tap(0); await tap(0); ok(/is-red/.test(await kind(p)), 'dispersible: prohibited');
    await at('#/answer?no=S.O.+815(E)');
    ok(/1\sDec\s2016: set aside by the Delhi High Court/.test(await card()) && /15\sDec\s2017: sent by the Supreme Court/.test(await card()) && /4711/.test(await card()), 'a 2016 number: what became of the order');
    await at('#/answer?q=glimepiride+4+mg+%2B+pioglitazone+15+mg+%2B+metformin+500+mg');
    ok(/other strengths only: S\.O\.\s4471\(E\), S\.O\.\s4472\(E\)/.test(await card()) && /not a statement about your product/.test(await card()), 'a strength that no order names');
    await at('#/answer?q=chloramphenicol&who=animal'); await tap(0); ok(/is-red/.test(await kind(p)), 'an animal that gives food: prohibited');
    await at('#/answer?q=chloramphenicol&who=animal'); await tap(1); ok(!/is-red/.test(await kind(p)), 'another animal: the order names animals that give food');
    await at('#/answer?q=antihistamine+%2B+bronchodilator'); ok(/name of a group/.test(await card()) && /290/.test(await card()), 'names of groups find the group orders');
    await at('#/answer?q=tb+test+kit'); ok(/432/.test(await card()) && /433/.test(await card()) && /Import only/.test(await card()), 'a TB test kit: the ban and the import ban');
    // whatever changes the answer stands beside the names, and can be taken away on the first screen
    const mini = () => p.locator('.strip-mini').innerText(), cells = () => p.locator('#cells').innerText();
    await at('#/answer?q=chloramphenicol&who=animal'); await tap(0); ok(/Animals that give food/.test(await mini()), 'the strip says which kind of animal', (await mini()).replace(/\n+/g, ' '));
    await p.goto(url + '#/'); ok(/Animals that give food/.test(await cells()), 'the first screen says it too'); await p.click('[data-noanimal]'); ok(/Chloramphenicol/.test(await cells()) && !/give food/.test(await cells()), 'and it can be taken away');
    await at('#/answer?q=chloramphenicol&who=animal&animal=food'); await p.goto(url + '#/'); await p.locator('label:has([name=who][value=adult])').click(); ok(!/give food/.test(await cells()), 'it goes away when the medicine is for a person');
    await at('#/answer?q=nimesulide+100+mg+%2B+paracetamol+325+mg&who=adult&form=dispersible+tablet&coat=none'); ok(/Dispersible tablet, Not enteric coated/.test(await mini()), 'form and coating are on the strip');
    await p.goto(url + '#/'); await p.click('[data-noform]'); ok(!/oated|ispersible/.test(await cells()), 'one press takes away both');
    await at('#/answer?q=serratiopeptidase+10000+sp+units&who=adult'); await p.goto(url + '#/'); await p.click('[data-edit="0"]'); ok(await p.locator('[name=u]').inputValue() === 'SP units', 'the unit of the pack stays in the box'); await p.click('#ed .btn-main'); ok(/10000 SP units/.test(await cells()), 'and after saving');
    await at('#/answer?q=nimesulide+above+100+mg&who=adult'); await p.goto(url + '#/'); await p.click('[data-edit="0"]'); await p.click('#ed .btn-main'); ok(/(above|over|more than) 100 mg/i.test(await cells()), 'an amount "above 100 mg" is still one after saving', (await cells()).replace(/\n+/g, ' '));
    await p.goto(url + '#/watch'); await p.fill('#wn', 'vitamin'); await p.click('#wf .btn'); ok(/name of a group/.test(await p.locator('#werr').innerText()), 'the name of a group cannot be watched');
    await p.selectOption('#lang', 'bn'); await p.waitForFunction(() => document.documentElement.lang === 'bn'); await at('#/answer?q=antihistamine+%2B+bronchodilator'); ok(await p.locator('#verdict p span[lang=en]').count() === 2, 'a line that the Bengali draft does not have is marked as English');
    ok(!p.errs.length, 'no errors', p.errs.join(' | '));
  },

  async offline(b, url, srv) {
    const p = await open(b, url, PHONE), c = p.context();
    await p.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 20000 });
    await p.waitForFunction(async () => (await caches.keys()).some(k => k.startsWith('rok-shell-')));
    await p.waitForTimeout(500);
    const cdp = await c.newCDPSession(p), man = await cdp.send('Page.getAppManifest'), inst = await cdp.send('Page.getInstallabilityErrors').catch(e => ({ installabilityErrors: [{ errorId: e.message }] }));
    const why = inst.installabilityErrors.map(e => e.errorId).filter(e => e !== 'in-incognito');          // a test browser is always incognito
    ok(!man.errors.length && !why.length, 'can be installed', [...man.errors.map(e => e.message), ...why].join(', '));
    const all = JSON.parse(fs.readFileSync(path.join(APP, 'assets.json'), 'utf8')), n = Object.keys(all.proofs).length;
    await p.goto(url + '#/how'); if (n) await p.click('#saveproofs');
    if (n) await p.waitForFunction(async n => { let s = 0; for (const k of await caches.keys()) if (k.startsWith('rok-media-')) s = (await (await caches.open(k)).keys()).filter(r => r.url.includes('/proof/')).length; return s >= n; }, n, { timeout: 60000 }).catch(() => {});
    if (n) { await p.waitForTimeout(300); ok(new RegExp(`${n}\\D+${n}`).test(await p.locator('#saved').innerText()), 'all proof pages saved', await p.locator('#saved').innerText()); }
    await p.close();
    srv.s.closeAllConnections(); await new Promise(r => srv.s.close(r)); await c.setOffline(true);       // the server is gone and the radio is off
    const q = await c.newPage(); q.errs = []; q.on('console', m => { if (m.type() === 'error') q.errs.push(m.text()); }); q.on('pageerror', e => q.errs.push(e.message));
    await q.goto(url); await q.waitForFunction(() => /\d/.test(document.querySelector('#fresh').textContent));
    ok(true, 'a new tab opens with no network', await q.locator('#fresh').innerText());
    await q.fill('#q', 'ketoprofen 100 mg/ml injection for cattle'); await q.keyboard.press('Enter'); await q.click('.go'); await q.waitForSelector('#verdict');
    ok(/is-red/.test(await kind(q)), 'offline answer', (await verdict(q)).trim());
    await q.goto(url + '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'); await q.waitForSelector('#verdict');
    if (n) { await q.waitForTimeout(400); ok(await q.locator('.proof img').evaluate(i => i.complete && i.naturalWidth > 0).catch(() => false), 'offline proof picture shows'); }
    await q.selectOption('#lang', 'bn'); await q.waitForFunction(() => document.documentElement.lang === 'bn'); ok(true, 'a drafted language opens offline');
    await q.goto(url + '#/changes'); ok(await q.locator('.chg').count() > 5, 'offline list of changes');
    await q.goto(url + '#/how'); await q.waitForTimeout(300); ok(await q.locator('.duel img').evaluate(async i => { i.loading = 'eager'; await i.decode(); return i.naturalWidth > 0; }), 'offline page picture');
    await q.reload(); ok(await q.locator('#v-how h1').isVisible(), 'reload works offline');
    ok(!q.errs.length, 'no errors offline', q.errs.slice(0, 3).join(' | '));
    if (SHOTS) await q.screenshot({ path: SHOTS + '/offline-how.png' });
  },

  async voice(b, url) {
    const init = said => {
      window.langs = [];
      window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { window.langs.push(this.lang); setTimeout(() => { const r = [said.map(transcript => ({ transcript }))]; r[0].isFinal = true; this.onresult?.({ results: r, resultIndex: 0 }); this.onend?.(); }, 50); } stop() {} abort() {} };
      window.spoken = [];
      const voices = [{ lang: 'en-IN', name: 'x' }];
      Object.defineProperty(window, 'speechSynthesis', { value: { getVoices: () => voices, cancel() {}, speak(u) { window.spoken.push(u.text); setTimeout(() => u.onend?.(), 5); }, addEventListener() {} } });
      window.SpeechSynthesisUtterance = class { constructor(t) { this.text = t; } };
    };
    const p = await open(b, url, { ...PHONE, serviceWorkers: 'block' }, { init, arg: ['nemesulide 200 milligram and paracetamol and blue moon', 'nemesulide and ketoprofen'] });
    await p.click('#mic'); await p.waitForSelector('#vf');
    ok(await p.locator('#heard').innerText() === 'nemesulide 200 milligram and paracetamol and blue moon', 'the whole heard sentence is shown');
    ok(await p.locator('#vf input:checked').count() === 0, 'no heard name is chosen beforehand', (await p.locator('#vf').innerText()).replace(/\n+/g, ' '));
    ok(/blue, moon/.test(await p.locator('#vf .missed').innerText()), 'words that are no medicine are named', await p.locator('#vf .missed').innerText());
    ok(await p.locator('#vf fieldset').count() === 3 && /^Or it was: ketoprofen/.test(await p.locator('#vf fieldset').nth(2).innerText()), 'a name from another guess comes as its own question');
    ok(!/answer/.test(await p.evaluate(() => location.hash)) && !await p.locator('#cells .cell-main').count(), 'speech alone adds nothing and gives no answer');
    if (SHOTS) await p.screenshot({ path: SHOTS + '/voice.png' });
    const pick = (g, text) => p.locator('#vf fieldset').nth(g).locator('label', { hasText: text }).click();
    await pick(0, 'Nimesulide'); await p.click('#vf .btn-main');
    ok(await p.locator('#verr').isVisible() && !await p.locator('#cells .cell-main').count(), 'a heard word without an answer: nothing is added');
    await pick(1, 'None of these'); await pick(2, 'None of these'); await p.click('#vf .btn-main');
    ok(await p.locator('#cells .cell-main').count() === 1 && /Nimesulide\s+200 mg/.test(await p.locator('#cells').innerText()), 'only the chosen name goes on the strip, with its strength');
    ok(await p.evaluate(() => window.langs.join()) === 'en-IN', 'listening starts in the language of the app');
    await p.click('#mic'); await p.selectOption('#vlang', 'bn'); await p.waitForFunction(() => window.langs.length > 2);
    ok(await p.evaluate(() => window.langs.at(-1)) === 'bn-IN', 'another language can be chosen');
    await p.click('[data-close]');
    await p.evaluate(QUICK); await p.goto(url + '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'); await p.click('#read'); await p.waitForFunction(() => window.spoken.length && !document.querySelector('#read').dataset.on);
    const said = await p.evaluate(() => window.spoken);
    ok(said.length === 1 && /S\.O\.\s6091\(E\)/.test(said[0]) && await p.evaluate(() => window.clips) === 2, 'read aloud: the result and the safety line as recorded, the names and numbers by the voice', said.join(' / '));
    await p.route('**/assets.json', async r => { const a = await (await r.fetch()).json(); a.audio = []; return r.fulfill({ json: a }); }); await p.reload(); await p.waitForSelector('#read'); await p.click('#read'); await p.waitForFunction(() => window.spoken.length === 3);
    ok(/Do not stop or change/.test(await p.evaluate(() => window.spoken[2])), 'without recorded sentences the voice reads all three', (await p.evaluate(() => window.spoken)).join(' / ')); await p.unroute('**/assets.json'); await p.reload(); await p.waitForSelector('#read');
    await p.selectOption('#lang', 'or'); await p.waitForFunction(() => document.documentElement.lang === 'or'); await p.click('#read'); await p.waitForSelector('#said:not([hidden])', { timeout: 6000 }).catch(() => {});
    ok(await p.locator('#said').isVisible(), 'no Odia voice: a line says so, or that only the result was read', await p.locator('#said').innerText());
    // recorded sentences and no voice: the result is said whole; "not found" is not, because its clip has no date
    await p.route('**/assets.json', async r => { const a = await (await r.fetch()).json(); a.audio = ['hi/result_prohibited', 'hi/result_notfound', 'hi/safety'].map(x => `audio/${x}.mp3`); return r.fulfill({ json: a }); });
    await p.route('**/audio/**', r => r.fulfill({ contentType: 'audio/mpeg', body: 'x' }));
    await p.evaluate(() => { localStorage.setItem('rp-lang', 'hi'); }); await p.reload(); await p.waitForSelector('#read');
    await p.evaluate(QUICK);
    await p.click('#read'); await p.waitForSelector('#said:not([hidden])');
    ok(await p.evaluate(() => window.clips) === 2 && !await p.evaluate(() => window.spoken.length), 'clips without a voice: result and safety line, and the screen says that no name was read', await p.locator('#said').innerText());
    await p.goto(url + '#/answer?q=paracetamol+500+mg&who=adult'); await p.waitForFunction(() => document.querySelector('.is-grey')); await p.click('#read'); await p.waitForSelector('#said:not([hidden])');
    ok(await p.evaluate(() => window.clips) === 2, '"not found" is never said without its date', await p.locator('#said').innerText());
    ok(!p.errs.length, 'no errors', p.errs.join(' | '));
  },

  /** Letters against what is really behind them. White names in a white box passed every other test once. */
  async colour(b, url) {
    const measure = () => {
      const parse = c => { const n = c.match(/[\d.]+/g).map(Number); return { rgb: n.slice(0, 3), a: n[3] ?? 1 }; };
      const over = (top, under) => top.rgb.map((v, i) => v * top.a + under[i] * (1 - top.a));
      const light = rgb => { const [r, g, b] = rgb.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
      const behind = e => { for (let x = e, layers = []; ; x = x.parentElement) {
        const s = x && getComputedStyle(x), c = x ? parse(s.backgroundColor) : { rgb: [255, 255, 255], a: 1 }, picture = x && /gradient/.test(s.backgroundImage) && /rgb\([^)]*\)/.exec(s.backgroundImage);
        if (picture && x.tagName !== 'SELECT') c.rgb = parse(picture[0]).rgb, c.a = 1;
        if (c.a > 0) layers.push(c); if (c.a === 1) return layers.reverse().reduce((under, l) => over(l, under), [255, 255, 255]);
      } };
      const bad = []; let seen = 0;
      for (const e of document.querySelectorAll('body *')) {
        const words = e.matches('input,textarea,select') ? e.value : [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.data.trim()).join('');
        if (!words || e.closest('.vh,svg,video,option') || e.matches('[type=radio],[type=checkbox]') || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
        const s = getComputedStyle(e), under = behind(e), a = light(over(parse(s.color), under)), z = light(under), ratio = (Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05), px = parseFloat(s.fontSize);
        seen++; if (ratio < (px >= 24 || (px >= 18.66 && s.fontWeight >= 700) ? 3 : 4.5)) bad.push(`${words.slice(0, 24)} ${ratio.toFixed(1)}`);
      }
      return { bad, seen };
    };
    for (const [size, name] of [[PHONE, 'phone'], [DESK, 'desktop']]) {
      const p = await open(b, url, { ...size, serviceWorkers: 'block' }, { init: LISTENS, arg: 'nemesulide and blue moon' });
      const look = async what => { const { bad, seen } = await p.evaluate(measure); ok(seen > 12 && !bad.length, `${name}: letters can be read, ${what}`, bad.slice(0, 4).join('; ') || seen + ' texts'); };
      await p.fill('#q', 'nim'); await p.waitForSelector('#sug li'); await look('typed name and suggestions');
      await p.fill('#q', ''); await p.click('.go'); await look('message under the box');
      await p.fill('#q', 'paracitamoll 5 mg'); await p.keyboard.press('Enter'); await look('a name we do not know');
      await p.click('#mic'); await p.waitForSelector('#vf'); await p.click('#vf .btn-main'); await look('voice box'); await p.click('[data-close]');
      await p.click('#code'); await p.fill('#pct', PACK); await p.click('#pcf .btn'); await p.waitForSelector('#pcok'); await look('pack code'); await p.click('[data-close]');
      await p.evaluate(() => localStorage.setItem('rp-watch', '{"names":["nimesulide"],"looked":"2020-01-01"}')); await p.reload(); await p.waitForSelector('#news:not([hidden])'); await look('first screen with news');
      for (const h of ['#/watch', '#/changes', '#/how', '#/answer?q=nimesulide', '#/answer?q=nimesulide+200+mg&who=adult&form=tablet', '#/answer?q=paracetamol+500+mg']) { await p.goto(url + h); await p.waitForTimeout(400); await look(h.slice(0, 40)); }
      await p.context().close();
    }
  },

  async code(b, url) {
    let p = await open(b, url, PHONE);
    await p.click('#code'); await p.waitForSelector('#pcwhy:not([hidden])');
    ok(!await p.locator('#pcgo').isVisible() && await p.locator('#pct').isVisible(), 'no code reader in this browser: no scan button, the text can be pasted', await p.locator('#pcwhy').innerText());
    await p.click('#pcf .btn'); ok(await p.locator('#pcerr').isVisible(), 'empty text: message');
    await p.fill('#pct', PACK); await p.click('#pcf .btn'); await p.waitForSelector('#pcok');
    const box = await p.locator('#pcok').innerText();
    ok(/Nimesulide\s+200 mg/.test(box) && /NT2041/.test(box) && /04\/2028/.test(box), 'the pasted text becomes a proposal', box.replace(/\n+/g, ' ').slice(0, 160));
    ok(!/answer/.test(await p.evaluate(() => location.hash)), 'no answer before the person confirms');
    ok(/track\.example\.org/.test(box) && !await p.locator('#dlg a').count(), 'a web address is plain text, not a link');
    await p.locator('#pcok label').first().click(); await p.click('#pcok .btn-main'); ok(await p.locator('#pcnone').isVisible(), 'every name taken away: message');
    await p.locator('#pcok label').first().click(); await p.click('#pcok .btn-main'); await p.waitForSelector('#verdict');
    ok(/Nimesulide 200 mg/.test(await p.locator('#v-answer .strip-mini').innerText()), 'then the normal check runs', (await verdict(p)).trim());
    await p.goto(url + '#/'); await p.click('#code'); await p.fill('#pct', 'Generic Name: Diclofenac 50 mg + Serratiopeptidase 15000 SP Units Enteric Coated Tablets\nBatch No: EC-1'); await p.click('#pcf .btn'); await p.waitForSelector('#pcok');
    ok(/Enteric coated/.test(await p.locator('#pcok').innerText()), 'the coating is in the proposal'); await p.click('#pcok .btn-main'); await p.waitForSelector('#verdict'); ok(/coat=enteric/.test(await p.evaluate(() => location.hash)) && /Enteric coated/.test(await p.locator('.strip-mini').innerText()), 'and goes into the check');
    await p.goto(url + '#/'); await p.click('#code'); await p.fill('#pct', 'https://track.example.org/p/1'); await p.click('#pcf .btn');
    ok(/only a web address: track\.example\.org/.test(await p.locator('#pcres').innerText()) && !await p.locator('#pcok').count(), 'only a link: said, not opened');
    await p.fill('#pct', '<img src=x onerror=window.hit=1> 8901234567894'); await p.click('#pcf .btn'); ok(/no medicine name/.test(await p.locator('#pcres').innerText()) && !await p.evaluate(() => window.hit), 'no name in the code: said');
    ok(!p.errs.length, 'no errors', p.errs.join(' | ')); await p.context().close();
    // a browser with a reader, and the camera of the test browser
    const reader = text => { window.BarcodeDetector = class { static async getSupportedFormats() { return ['qr_code']; } async detect() { this.n = (this.n ?? 0) + 1; return this.n > 3 ? [{ rawValue: text, format: 'qr_code' }] : []; } }; };
    p = await open(b, url, PHONE, { lang: 'hi', init: reader, arg: PACK });
    await p.click('#code'); await p.click('#pcgo'); await p.waitForSelector('#pccam:not([hidden])'); await p.waitForSelector('#pcok');
    ok(await p.locator('#pcok input:checked').count() === 1 && await p.evaluate(() => !document.querySelector('#pcv').srcObject), 'scanned with the camera, which is then off', (await p.locator('#pcok .picks').innerText()).replace(/\n/g, ' '));
    await p.evaluate(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('no', 'NotAllowedError')); }); await p.click('#pcgo'); await p.waitForSelector('#pcwhy:not([hidden])');
    ok(/कैमरा बंद/.test(await p.locator('#pcwhy').innerText()), 'blocked camera, in Hindi', await p.locator('#pcwhy').innerText());
    await p.evaluate(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('no', 'NotFoundError')); }); await p.click('#pcgo'); await p.waitForFunction(() => /कैमरा नहीं/.test(document.querySelector('#pcwhy').textContent)); ok(true, 'no camera, in Hindi');
    await p.context().close();
  },

  async watch(b, url) {
    const p = await open(b, url, PHONE);
    ok(!await p.locator('#news').isVisible(), 'quiet when nobody watches anything');
    await p.goto(url + '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'); await p.click('#watchit');
    ok(await p.locator('.acts a').innerText() === 'On your watch list', 'added from the answer');
    const kept = JSON.parse(await p.evaluate(() => localStorage.getItem('rp-watch'))), until = JSON.parse(fs.readFileSync(path.join(APP, 'registry.json'), 'utf8')).covers_until;
    ok(kept.names.join() === 'nimesulide' && kept.looked === until, 'kept under rp-watch, seen up to the last day of the data', JSON.stringify(kept));
    await p.goto(url + '#/'); await p.reload(); await p.waitForFunction(() => /\d/.test(document.querySelector('#fresh').textContent)); ok(!await p.locator('#news').isVisible(), 'quiet when nothing has changed since');
    await p.evaluate(() => { const d = JSON.parse(localStorage.getItem('rp-watch')); localStorage.setItem('rp-watch', JSON.stringify({ ...d, looked: '2025-01-01' })); }); await p.reload(); await p.waitForSelector('#news:not([hidden])');
    ok(/changed since you last looked: \d+/.test(await p.locator('#news').innerText()), 'the first screen says that something changed', await p.locator('#news span').innerText());
    await p.click('#news a'); await p.waitForSelector('#wchg .rows'); ok(/S\.O\.\s6091\(E\)/.test(await p.locator('#wchg').innerText()), 'the change is shown with its order');
    await p.click('#wseen'); ok(await p.locator('#wchg .rows').count() === 0 && /No order or decision dated after/.test(await p.locator('#wchg').innerText()), 'mark as seen', await p.locator('#wchg p').first().innerText());
    await p.fill('#wn', 'zzzz'); await p.click('#wf .btn'); ok(await p.locator('#werr').isVisible(), 'a name we do not know is not taken');
    await p.fill('#wn', 'Ketoprofen'); await p.click('#wf .btn'); ok(await p.locator('.watched li').count() === 2, 'added by name');
    await p.locator('[data-drop=nimesulide]').click(); ok(await p.locator('.watched li').count() === 1, 'taken off');
    await p.goto(url + '#/'); ok(!await p.locator('#news').isVisible(), 'quiet again'); ok(!p.errs.length, 'no errors', p.errs.join(' | '));
  },

  async server(b, url, srv) {
    const p = await open(b, url, PHONE, { lang: 'hi' });
    await p.waitForSelector('#readpage:not([hidden])'); await p.waitForFunction(() => document.querySelectorAll('#more li').length > 2);
    ok(await p.locator('#more li').count() === 3, 'only the rooms that are really there are linked', await p.locator('#more').innerText().then(t => t.replace(/\n+/g, ', ')));
    const late = await open(b, url, PHONE, { hash: '#/changes' }); await late.waitForFunction(() => document.querySelectorAll('#more li').length > 2); ok(await late.locator('#older').innerText() === 'Show older', 'the rooms do not land in the button of the list'); await late.context().close();
    await p.click('#readpage a'); await p.waitForSelector('#rdpick', { state: 'attached' });
    ok(/पहले से सहेजे गए पाठ/.test(await p.locator('#v-read').innerText()) && !await p.locator('#rdshot').count(), 'a server that only replays says so');
    await p.selectOption('#lang', 'en'); await p.waitForFunction(() => document.documentElement.lang === 'en'); await p.waitForSelector('#rdpick', { state: 'attached' });
    const page = { name: 'page.png', mimeType: 'image/png', buffer: Buffer.from('89504e470d0a1a0a0000000d49484452000000010000000108000000003a7e9b550000000a49444154789c6360000000020001e221bc330000000049454e44ae426082', 'hex') };
    await p.setInputFiles('#rdpick', page); await p.waitForSelector('.got');
    const says = await p.locator('.says').innerText(), count = c => p.locator(`.got.${c} li h3`).count();
    ok(await count('accept') === 6 && await count('review') === 1 && await count('abstain') === 1, 'accepted, sent to a person and unanswered fields, all eight', says.replace(/\n+/g, ' ').slice(0, 200));
    ok(/Made-up test data/.test(says) && /another value \(2008-07-04\)/.test(says) && await p.locator('.pages img').count() === 1, 'the source and the reasons are the server\'s, with the page beside them');
    ok(JSON.parse(srv.bodies['/api/v1/read']).pages[0] === page.buffer.toString('base64'), 'the picture goes to the server byte for byte');
    await p.setInputFiles('#rdpick', { ...page, name: 'a.gif', mimeType: 'image/gif' }); ok(await p.locator('#rderr').isVisible(), 'another kind of file is refused');
    srv.next = { state: 'unknown_page', message: '' }; await p.setInputFiles('#rdpick', page); await p.waitForFunction(() => /No answer for this page/.test(document.querySelector('.says')?.textContent)); ok(!await p.locator('.got').count(), 'a page without a saved reading gets no fields');
    // Shrutam-2 is offered only here, and only for a language it knows
    await p.goto(url + '#/'); await p.click('#mic'); ok(!await p.locator('#vsrv').isVisible(), 'Shrutam-2 is not offered for English');
    await p.selectOption('#vlang', 'hi'); await p.waitForSelector('#vsrv:not([hidden])'); ok(new RegExp(new URL(url).host).test(await p.locator('#vsrv').innerText()), 'it says where the sound goes');
    await p.click('#vsrvgo'); await p.waitForFunction(() => /Recording/.test(document.querySelector('#heard').textContent)); await p.waitForTimeout(700); await p.click('#vsrvgo'); await p.waitForSelector('#vf');
    const wav = srv.bodies['/api/v1/listen']; ok(wav?.toString('latin1', 0, 4) === 'RIFF' && wav.readUInt32LE(24) === 16000 && wav.readUInt16LE(22) === 1 && wav.length > 8000, 'the sound arrives as one channel at 16,000 a second', wav?.length + ' bytes');
    ok(/Nimesulide/.test(await p.locator('#vf').innerText()) && !await p.locator('#cells .cell-main').count(), 'its words are only a proposal too', await p.locator('#vres .small').first().innerText());
    await p.click('[data-close]');
    // the offline copy answers for the app and for nothing else
    await p.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 20000 });
    const before = srv.hits.length, got = await p.evaluate(async () => { const out = []; for (const a of ['../api/v1/health', '../desk/', '../work/stock/', '../pages/1.png', '../']) for (let i = 0; i < 2; i++) out.push((await fetch(a)).status); let kept = 0; for (const k of await caches.keys()) kept += (await (await caches.open(k)).keys()).filter(r => !/\/app\//.test(r.url)).length; return { out, kept }; });
    ok(srv.hits.slice(before).filter(h => !h.startsWith('/app/')).length === 10 && got.kept === 0, 'desk, server, pages, rooms and site always come from the network', JSON.stringify(got));
    ok(!p.errs.filter(e => !/404/.test(e)).length, 'no errors', p.errs.filter(e => !/404/.test(e)).join(' | '));
  },
  /** The same folder on a plain host: nothing on the screen may promise a server. */
  async alone(b, url, srv) {
    const p = await open(b, url, PHONE); await p.waitForTimeout(800);
    ok(!await p.locator('#readpage').isVisible() && await p.locator('#more li').count() === 1, 'no server: no page reader and no rooms');
    await p.goto(url + '#/read'); await p.waitForTimeout(300); ok(/no page reader here/.test(await p.locator('#v-read').innerText()), 'a saved link to the reader says why it is not there', await p.locator('#v-read p').innerText());
    ok(!srv.hits.some(h => h.includes('/api/')), 'and nothing asked for a server that cannot be there'); ok(!p.errs.length, 'no errors', p.errs.join(' | '));
  },

  /** Inside the Android app: a stand-in for the bridge of android/BRIDGE.md. */
  async native(b, url) {
    const p = await open(b, url, { ...PHONE, serviceWorkers: 'block' }, { init: () => {
      window.calls = []; let id = 0; const tell = e => window.onRokPatraNative(JSON.stringify(e));
      delete window.speechSynthesis;
      window.RokPatraNative = { appInfo: () => '{"version":"0.1.0","android":36,"canListen":true}', stopListening() {}, stopSpeaking() {}, share() {},
        listen(lang) { const me = ++id; window.calls.push('listen ' + lang); setTimeout(() => { if (lang === 'en-IN') return tell({ type: 'listen', id: me, state: 'fail', reason: 'no-language' }); if (lang === 'ta-IN') return tell({ type: 'listen', id: me, state: 'fail', reason: 'no-language' }); tell({ type: 'listen', id: me, state: 'ready', onDevice: lang === 'en-US' }); setTimeout(() => tell({ type: 'listen', id: me, state: 'done', text: 'nemesulide', others: [] }), 40); }, 10); return me; },
        speak(text, lang) { const me = ++id; window.calls.push(`speak ${lang}: ${text}`); setTimeout(() => tell(lang === 'en' ? { type: 'speak', id: me, state: 'done' } : { type: 'speak', id: me, state: 'fail', reason: 'no-voice' }), 10); return me; } };
    } });
    ok(/works without a network/.test(await p.locator('#fresh').innerText()), 'ready offline without a service worker', await p.locator('#fresh').innerText());
    await p.click('#mic'); await p.waitForSelector('#vf');
    ok((await p.evaluate(() => window.calls.join())) === 'listen en-IN,listen en-US' && /stays on this phone/.test(await p.locator('#vpriv').innerText()), 'the phone listens; en-US when en-IN is missing', await p.locator('#vpriv').innerText());
    await p.selectOption('#vlang', 'ta'); await p.waitForFunction(() => /cannot listen/.test(document.querySelector('#heard').textContent)); ok(/தமிழ்/.test(await p.locator('#heard').innerText()), 'a language the phone lacks is named', await p.locator('#heard').innerText());
    await p.selectOption('#vlang', 'hi'); await p.waitForSelector('#vf'); ok(/may send the sound/.test(await p.locator('#vpriv').innerText()), 'and when the sound may leave the phone, that is said'); await p.click('[data-close]');
    await p.click('#code'); await p.waitForSelector('#pcwhy:not([hidden])'); ok(!await p.locator('#pcgo').isVisible(), 'no scan button in the Android app'); await p.click('[data-close]');
    ok(!await p.locator('#readpage').isVisible() && await p.locator('#more li').count() === 1, 'no page reader and no rooms');
    await p.goto(url + '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'); await p.evaluate(QUICK); await p.click('#read'); await p.waitForFunction(() => window.clips === 2); const by = await p.evaluate(() => window.calls.filter(c => c.startsWith('speak')));
    ok(by.length === 1 && /^speak en: .*Nimesulide/i.test(by[0]), 'recorded result and safety line, and the phone reads the names between them', by.join(' / '));
    await p.selectOption('#lang', 'hi'); await p.waitForFunction(() => document.documentElement.lang === 'hi'); await p.click('#read'); await p.waitForSelector('#said:not([hidden])'); ok(/सिर्फ़ नतीजा/.test(await p.locator('#said').innerText()) && await p.evaluate(() => window.clips) === 4, 'no Hindi voice: the recorded sentences, and a line that says so', await p.locator('#said').innerText());
    await p.selectOption('#lang', 'or'); await p.waitForFunction(() => document.documentElement.lang === 'or'); await p.click('#read'); await p.waitForSelector('#said:not([hidden])'); ok(await p.evaluate(() => window.clips) === 4, 'no Odia voice and no Odia recording: nothing is said, and a line says so', await p.locator('#said').innerText());
    await p.goto(url + '#/how'); await p.waitForTimeout(200); const n = Object.keys(JSON.parse(fs.readFileSync(path.join(APP, 'assets.json'), 'utf8')).proofs).length;
    ok(!await p.locator('#saveproofs').count() && new RegExp(`${n}\\D+${n}`).test(await p.locator('#saved').innerText()), 'all page pictures are in the app: full number, no save button', await p.locator('#saved').innerText());
    ok(!p.errs.length, 'no errors', p.errs.join(' | '));
  },

  /** Text at twice its size: the word of a result stays in one piece and nothing sticks out. */
  async big(b, url) {
    for (const lang of ['en', 'hi']) for (const width of [390, 320]) {
      const p = await open(b, url, { ...PHONE, viewport: { width, height: 844 }, serviceWorkers: 'block' }, { lang }), bad = [], words = [];
      for (const h of ['#/', '#/answer?q=nimesulide+200+mg&who=adult&form=tablet', '#/answer?q=chlorpheniramine+1+mg+%2B+phenylephrine+2.5+mg&who=child&age=3', '#/answer?q=paracetamol+500+mg&who=adult', '#/answer?q=nimesulide', '#/changes', '#/how', '#/watch']) {
        await p.goto(url + h); await p.evaluate(() => { document.documentElement.style.fontSize = '200%'; dispatchEvent(new Event('resize')); }); await p.waitForTimeout(200);
        const r = await p.evaluate(w => {
          const s = document.querySelector('#v-answer:not([hidden]) #verdict h1 span'), cut = [], range = document.createRange(); let at = 0;
          for (const x of s ? s.textContent.split(' ') : []) { range.setStart(s.firstChild, at); range.setEnd(s.firstChild, at + x.length); at += x.length + 1; if (new Set([...range.getClientRects()].map(q => Math.round(q.top))).size > 1) cut.push(x); }
          return { over: document.documentElement.scrollWidth - w, cut, word: s?.textContent }; }, width);
        if (r.over > 0) bad.push(`${h.slice(0, 20)} +${r.over}`); if (r.cut.length) bad.push('cut ' + r.cut); if (r.word) words.push(r.word);
      }
      ok(!bad.length && words.length === 4, `200% text, ${lang}, ${width} px wide`, bad.join('; ') || words.join(', ')); await p.context().close();
    }
  },

  look: (b, url) => looks(b, url, [['320', ['en', 'hi']], ['390', ['en', 'hi']], ['1366', ['en', 'hi']]]),
  /** The copy for a plain web host: every page opens and no address is missing. Then what the stock room, the poster, the ask room and the Hindi card say about numbers and steps. */
  async rooms(b) {
    const { at, missed, close } = await webCopy(), { room, shot } = visitor(b, at, 'rooms');
    try {
      for (const lang of ['en', 'hi']) {
        const bad = [];
        for (const where of ['', 'privacy.html', 'app/', 'app/#/how', 'desk/', 'work/stock/', 'work/orders/', 'work/ask/', 'work/registry/', 'work/poster/', 'api/docs/']) {
          const p = await room(where, lang); if (p.errs.length || missed.length) bad.push(`${where || 'front page'}: ${[...p.errs, ...missed.splice(0)].join(', ')}`); await p.context().close();
        }
        ok(!bad.length, `the copy without a server, ${lang}: no missing address and no error on any page`, bad.join(' | '));
      }
      for (const [lang, size, name] of [['en', DESK, 'stock-en-wide'], ['hi', PHONE, 'stock-hi']]) {
        const p = await room('work/stock/', lang, size); await p.locator('main button', { hasText: /sample|नमूना/i }).first().click(); await p.waitForSelector('.verdict .oct');
        await p.waitForSelector('[data-print="stop"]'); const sign = await p.locator('.verdict .oct').innerText(), words = await p.locator('[data-print="stop"]').innerText(), all = await p.locator('.verdict h1').innerText();
        await shot(p, name); await p.evaluate(() => { window.print = () => {}; }); await p.click('[data-print="stop"]'); const sheet = await p.locator('#sheet .t-stop tbody tr').count();
        ok(sheet > 0 && Number(sign) === sheet && Number(words.match(/\d+/)?.[0]) === sheet, `stock room, ${lang}: the red sign counts the lines on the stop-sale sheet`, `${all.replace(/\s+/g, ' ')} / ${words} / ${sheet} on the sheet`); await p.context().close();
      }
      for (const [lang, line] of [['en', /This sheet shows the (\d+) newest orders\./], ['hi', /इस पन्ने पर (\d+) सबसे नए आदेश हैं।/]]) {
        const p = await room('work/poster/', lang), rows = await p.locator('#stage .row').count(), foot = await p.locator('#stage .tail').innerText();
        ok(rows > 0 && Number(foot.match(line)?.[1]) >= rows, `poster, ${lang}: the count is of the orders on the sheet`, `${rows} rows: ${foot.match(line)?.[0]}`); await shot(p, 'poster-' + lang); await p.context().close();
      }
      const nos = text => [...new Set(text.match(/(?:G\.S\.R|S\.O)\.\s\d+\(E\)/g)?.map(x => x.replace(/\s/g, ' ')))].sort().join();
      const w = await room('work/poster/?show=children', 'en'), wall = nos(await w.locator('#stage').innerText()); await shot(w, 'poster-children'); await w.context().close();
      const a = await room('work/ask/', 'en'); await a.fill('#q', 'which orders are for children'); await a.click('#go'); await a.waitForFunction(() => /\(E\)/.test(document.querySelector('#answer').innerText));
      ok(wall && nos(await a.locator('#answer').innerText()) === wall, 'the ask room and the poster name the same orders for children', wall); await shot(a, 'ask-children'); await a.context().close();
      for (const [lang, lead, head] of [['en', 'On 1 May 2016: ', '1 May 2016'], ['hi', '1 मई 2016 को: ', '1 मई 2016']]) {
        const d = await room('work/ask/', lang); await d.fill('#q', 'glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg on 1 May 2016'); await d.click('#go'); await d.waitForSelector('#answer .say');
        const says = await d.locator('#answer .say').innerText(), column = await d.locator('#answer thead th').last().innerText();
        ok(says.startsWith(lead) && /S\.O\. 807\(E\)/.test(says) && column === head, `the ask room, ${lang}: a day in the question is the day that is answered`, `${says} / ${column}`); await shot(d, 'ask-day-' + lang); await d.context().close();
      }
      const k = await room('work/ask/', 'en'); await k.fill('#q', 'nimesulide 100 mg + paracetamol 325 mg tablet for adult'); await k.click('#go'); await k.click('#answer .btn.main'); await k.waitForSelector('#v-answer .sec');
      const kept = await k.locator('#v-answer .strip-mini').innerText(); ok(/Tablet/.test(kept) && /adult/i.test(kept) && /ispersible/.test(await k.locator('#v-answer').innerText()), 'from the ask room to the check page: form and person go along, only dispersible or not is asked', kept.replace(/\s+/g, ' ')); await k.context().close();
      const h = await room('app/#/answer?q=glimepiride+4+mg+%2B+pioglitazone+15+mg+%2B+metformin+500+mg&who=adult', 'hi'); await h.waitForSelector('.chain', { state: 'attached' });
      const steps = await h.locator('.chain > li').evaluateAll(all => all.map(li => [...li.querySelectorAll('p:not(.src)')].map(p => p.textContent).join(' ')));
      ok(steps.length > 1 && steps.every(s => /[\u0900-\u097F]/.test(s) && !/\b(?:by|the|of|and)\b/.test(s)) && steps.some(s => /\(E\)/.test(s)), 'the history on the Hindi card is in Hindi, order numbers as printed', steps.join(' | ')); await h.context().close();
    } finally { close(); }
  },
  async front(b) {
    const { at, close } = await webCopy(), { room, shot } = visitor(b, at, 'front'), said = async l => (await l.innerText()).replace(/\s+/g, ' ').trim();
    try {
      // the language of a first visit, and a choice that is kept
      const pages = ['', 'privacy.html', 'app/', 'work/stock/', 'work/orders/', 'work/ask/', 'work/registry/', 'work/poster/'];
      for (const [phone, first, other] of [['hi-IN', 'hi', 'en'], ['en-IN', 'en', 'hi']]) {
        const seen = [], after = [];
        for (const where of pages) {
          const c = await b.newContext({ ...PHONE, locale: phone, serviceWorkers: 'block' }), p = await c.newPage(); await p.goto(at + where); await p.waitForLoadState('networkidle');
          const l = await p.evaluate(() => [document.documentElement.lang, localStorage.getItem('rp-lang')].join()); if (l !== first + ',') seen.push(`${where || 'front page'}: ${l}`);
          await c.close();
        }
        ok(!seen.length, `a ${phone} phone sees ${first} on the first visit of every page, and nothing is stored`, seen.join(' | '));
        const c = await b.newContext({ ...PHONE, locale: phone, serviceWorkers: 'block' }), p = await c.newPage(); await p.goto(at); await p.waitForLoadState('networkidle');
        await p.click('[data-lang]'); await p.waitForFunction(l => document.documentElement.lang === l, other); await p.waitForLoadState('networkidle');
        for (const where of pages) { await p.goto(at + where); await p.waitForLoadState('networkidle'); const l = await p.evaluate(() => document.documentElement.lang); if (l !== other) after.push(`${where || 'front page'}: ${l}`); }
        ok(!after.length, `the same phone after choosing ${other}: every page keeps the choice`, after.join(' | ')); await c.close();
      }
      // the front page
      for (const lang of ['en', 'hi']) {
        const wide = [];
        for (const [name, size] of [['320', SIZES[320]], ['390', PHONE], ['1440', { viewport: { width: 1440, height: 900 } }]]) for (const where of ['', 'privacy.html', 'work/registry/', 'work/orders/?q=nimesulide+200+mg', 'work/stock/']) {
          const p = await room(where, lang, size), w = await p.evaluate(width => ({ over: document.documentElement.scrollWidth - width, out: [...document.querySelectorAll('.cmp')].filter(t => t.getBoundingClientRect().right > width).length }), size.viewport.width);
          if (w.over > 0 || w.out) wide.push(`${where || 'front page'} at ${name}: +${w.over}`);
          if (!where && name === '390') {
            const marks = await p.locator('.soon').evaluateAll(all => all.filter(e => !e.hidden).map(e => e.dataset.f));
            ok(!marks.length, `front page, ${lang}: nothing that works is marked as being built`, marks.join(' | '));
            await p.locator('#how .tested').scrollIntoViewIfNeeded(); await shot(p, 'tested-' + lang);
          }
          await p.context().close();
        }
        ok(!wide.length, `front page and rooms, ${lang}: nothing wider than the screen at 320, 390 and 1440 px`, wide.join(' | '));
      }
      // the Orders room answers a medicine name the way the other rooms do
      for (const [lang, depends, unread, then, head] of [['en', 'Depends', 'Name not known', 'Restricted', 'Orders this answer names'], ['hi', 'निर्भर करता है', 'नाम पहचाना नहीं', 'शर्त लागू', 'इस जवाब में आए आदेश']]) {
        const p = await room('work/orders/', lang), answer = p.locator('#answer');
        await p.fill('#q', 'nimesulide 200 mg'); await answer.waitFor(); const a = await said(answer), rows = await said(p.locator('#list'));
        ok(a.includes(depends) && rows.startsWith(head) && /S\.O\. 6091\(E\)/.test(rows), `orders room, ${lang}: nimesulide 200 mg gets the answer of the lookup and the orders it names`, a.slice(0, 160)); await shot(p, 'orders-depends-' + lang);
        await p.fill('#q', 'nimesulyde'); await p.waitForSelector('#answer [data-swap]'); const u = await said(answer);
        await p.click('#answer [data-swap]'); await p.waitForFunction(() => !document.querySelector('#answer [data-swap]')); const fixed = await p.inputValue('#q');
        ok(u.includes(unread) && /^nimesulide$/i.test(fixed) && await p.locator('#list .entry').count() > 0, `orders room, ${lang}: a name that is not known offers the close spelling, and the tap searches for it`, `${u.slice(0, 90)} -> ${fixed}`);
        const plain = [];
        for (const [q, no] of [['6091', 'S.O. 6091(E)'], ['2018', ''], ['delhi high court', '']]) {
          await p.goto(at + 'work/orders/?q=' + encodeURIComponent(q)); await p.waitForSelector('#sum b'); const rows = await said(p.locator('#list'));
          if (!await p.locator('#answer').isHidden() || !/\(E\)/.test(rows) || !rows.replace(/\s/g, ' ').includes(no)) plain.push(`${q}: ${rows.slice(0, 60)}`);
        }
        ok(!plain.length, `orders room, ${lang}: a number, a year and the name of a court are plain searches`, plain.join(' | '));
        await p.context().close();
        const d = await room('work/orders/?q=glimepiride+2+mg+%2B+pioglitazone+15+mg+%2B+metformin+1000+mg&on=2020-01-31', lang); await d.waitForSelector('#answer:not([hidden])'); const s = await said(d.locator('#answer'));
        ok(s.includes(then) && /S\.O\. 4711\(E\)/.test(s) && /Metformin 500 ?mg/.test(s), `orders room, ${lang}: a past day shows the order and the condition of that day`, s.slice(0, 160)); await shot(d, 'orders-day-' + lang); await d.context().close();
      }
      // Stock check: the bill day has its own order, in the row and in the file
      for (const lang of ['en', 'hi']) {
        const p = await room('work/stock/', lang); await p.locator('main button', { hasText: /sample|नमूना/i }).first().click(); await p.waitForSelector('.line');
        const row = p.locator('.line').filter({ has: p.locator('.then', { hasText: 'S.O. 4711(E)' }) }).first(), then = await said(row.locator('.then')), all = await said(row.locator('.line-a'));
        ok(/Metformin 500 ?mg/i.test(then) && /S\.O\. 4472\(E\)/.test(all.slice(then.length)), `stock room, ${lang}: the row names the order of the bill day with its condition, and beside it the order of today`, all.slice(0, 220)); await row.scrollIntoViewIfNeeded(); await shot(p, 'stock-row-' + lang);
        const [file] = await Promise.all([p.waitForEvent('download'), p.click('[data-csv]')]), csv = fs.readFileSync(await file.path(), 'utf8').split(/\r?\n/).filter(l => /S\.O\. 4711\(E\)/.test(l) && /S\.O\. 4472\(E\)/.test(l));
        ok(csv.length === 1 && csv[0].indexOf('4711(E)') < csv[0].indexOf('4472(E)') && /Metformin 500 ?mg/i.test(csv[0]), `stock room, ${lang}: the CSV carries both orders and the condition`, csv.join(' / ').slice(0, 260)); await p.context().close();
      }
      // the registry page: two lists, and reasons in the language of the page
      for (const [lang, two, desk] of [['en', 'two different things', 'in English'], ['hi', 'दो अलग चीज़ें', 'अंग्रेज़ी']]) {
        const p = await room('work/registry/', lang), note = await said(p.locator('#waits .two')), why = await p.locator('#waitlist td:nth-child(3)').allInnerTexts(), to = await p.locator('#waitlist a').evaluateAll(all => all.map(a => a.getAttribute('href')));
        ok(note.includes(two) && (await said(p.locator('#desk'))).includes(desk) && to.length && !to.some(h => /desk\//.test(h)), `registry, ${lang}: the waiting list and the desk are told apart, and no row leads to the desk`, note.slice(0, 120));
        if (lang === 'hi') ok(why.length && why.every(w => !/\b(?:the|that|and|says)\b/.test(w)), 'registry, hi: every reason is a Hindi sentence', why[0]); await shot(p, 'registry-' + lang); await p.context().close();
      }
    } finally { close(); }
  },
  drafts1: (b, url) => looks(b, url, [['320', ['bn', 'ta', 'te', 'mr', 'gu']]]),
  drafts2: (b, url) => looks(b, url, [['320', ['kn', 'ml', 'pa', 'or', 'as']]]),

  async axe(b, url) {
    const src = fs.readFileSync(process.env.AXE, 'utf8');
    for (const [lang, size] of [['en', PHONE], ['hi', PHONE], ['en', DESK]]) {
      const p = await open(b, url, { ...size, bypassCSP: true, serviceWorkers: 'block' }, { lang });
      for (const h of ['#/', '#/answer?q=nimesulide+200+mg&who=adult&form=tablet', '#/answer?q=nimesulide', '#/answer?q=paracetamol', '#/changes', '#/how', '#/watch', 'dialog', 'code']) {
        if (h === 'dialog') { await p.goto(url + '#/'); await p.locator('[data-sample]').first().click(); } else if (h === 'code') { await p.keyboard.press('Escape'); await p.click('#code'); await p.fill('#pct', PACK); await p.click('#pcf .btn'); await p.waitForSelector('#pcok'); } else await p.goto(url + h);
        await p.waitForTimeout(500); await p.evaluate(src);
        const v = await p.evaluate(() => axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }).then(r => r.violations.map(v => `${v.id} x${v.nodes.length}: ${v.nodes[0].target} ${v.nodes[0].any[0]?.message || ''}`)));
        ok(!v.length, `axe ${lang} ${size === DESK ? 'desktop' : 'phone'} ${h.slice(0, 24)}`, v.join(' | ').slice(0, 400));
      }
      await p.context().close();
    }
  },
};
(async () => {
  const names = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(parts);
  for (const n of names) {
    const srv = await serve(BESIDE[n]), b = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] });
    running = srv; console.log(`-- ${n}`);
    try { await parts[n](b, srv.url, srv); } catch (e) { ok(false, `${n} stopped`, e.message.split('\n').slice(0, 3).join(' ')); }
    await b.close(); srv.s.closeAllConnections(); srv.s.close();
  }
  console.log(failed ? `${failed} failed` : 'all passed'); process.exit(failed ? 1 : 0);
})();
