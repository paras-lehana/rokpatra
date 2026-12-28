// node android/check_on_phone.mjs <apk> [adb serial] [folder for screenshots]
// Installs the app on a connected test phone or emulator, turns on airplane mode and walks through it.
// Needs adb (ANDROID_HOME) and a debug APK, because only debug builds let us look inside the page.
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

const [apk, serial = 'emulator-5554', shots] = process.argv.slice(2);
const APP = 'in.lehana.rokpatra';
const adbPath = join(process.env.ANDROID_HOME ?? '', 'platform-tools', 'adb');
const adb = (...args) => execFileSync(adbPath, ['-s', serial, ...args], { maxBuffer: 1 << 26 });
const shell = cmd => adb('shell', cmd).toString().trim();
const onTop = () => shell('dumpsys activity activities').match(/topResumedActivity=.* (\S+\/\S+) /)?.[1] ?? '';
const inFront = () => until(() => onTop().startsWith(APP));
const otherInFront = () => until(() => { const top = onTop(); return !top.startsWith(APP) && top; });
const back = () => shell('input keyevent KEYCODE_BACK');

const ports = [];
process.on('exit', () => {
  for (const port of ports) adb('forward', '--remove', `tcp:${port}`);
  shell('cmd connectivity airplane-mode disable');
});

let failed = 0;
function check(what, ok, seen = '') {
  if (!ok) failed++;
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${seen === '' ? '' : `  [${seen}]`}`);
}
async function until(test, seconds = 10) {
  for (const end = Date.now() + seconds * 1000; Date.now() < end; await wait(200)) {
    const value = await test();
    if (value) return value;
  }
  return null;
}
async function shot(name) {
  if (!shots) return;
  await wait(900);                                   // a slow phone draws a little later than the page says
  mkdirSync(shots, { recursive: true });
  writeFileSync(join(shots, `${name}.png`), adb('exec-out', 'screencap', '-p'));
}

/** Presses a button in one of Android's own windows, found by the end of its id. */
async function press(id) {
  const found = await until(() => {
    try { shell('uiautomator dump /sdcard/window.xml'); } catch { return null; }
    return shell('cat /sdcard/window.xml').match(new RegExp(`${id}"[^>]*bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]`));
  }, 15);
  if (!found) throw new Error(`no button ${id} on the screen`);
  const [left, top, right, bottom] = found.slice(1).map(Number);
  shell(`input tap ${(left + right) / 2} ${(top + bottom) / 2}`);
}

/** Talks to the page inside the app through its debugging socket. `old` is a page that is ending: wait for the next one. */
async function openPage(old) {
  const pid = await until(() => { try { return shell(`pidof ${APP}`); } catch { return null; } });
  const port = adb('forward', 'tcp:0', `localabstract:webview_devtools_remote_${pid}`).toString().trim();
  ports.push(port);
  const target = await until(async () => {
    try { return (await (await fetch(`http://127.0.0.1:${port}/json`, { signal: AbortSignal.timeout(2000) })).json()).find(t => t.type === 'page' && t.id !== old); } catch { return null; }
  }, 60);        // a page that was ended can take over ten seconds to come back on a slow phone
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(open => { socket.onopen = open; });
  const waiting = new Map();
  let last = 0;
  socket.onmessage = m => { const r = JSON.parse(m.data); waiting.get(r.id)?.(r.result ?? r); waiting.delete(r.id); };
  const send = (method, params = {}) => new Promise(done => { waiting.set(++last, done); socket.send(JSON.stringify({ id: last, method, params })); });
  const run = async code => {
    const r = await send('Runtime.evaluate', { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true, userGesture: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? 'page error');
    return r.result?.value;
  };
  return { id: target.id, send, run, close: () => socket.close() };
}

async function start() {
  shell(`am force-stop ${APP}`);
  shell(`am start -W -n ${APP}/.MainActivity`);
  const page = await openPage();
  await until(() => page.run(`return /20\\d\\d/.test(document.querySelector('#fresh')?.textContent)`), 20);
  await page.run(`window.seen = []; const own = window.onRokPatraNative; window.onRokPatraNative = s => { seen.push(JSON.parse(s)); own(s); };`);      // the page still gets every event
  return page;
}
const events = (page, id) => page.run(`return seen.filter(e => e.id === ${id})`);
const endOf = (page, id, seconds = 20) =>
  until(async () => (await events(page, id)).find(e => e.state === 'done' || e.state === 'fail'), seconds);
const say = e => (e ? `${e.state} ${e.reason ?? e.text ?? ''}`.trim() : 'no answer');

/* ---------- the walk ---------- */
if (apk) adb('install', '-r', apk);
shell(`pm clear ${APP}`);
shell('cmd connectivity airplane-mode enable');
let page = await start();

const fresh = await page.run(`return document.querySelector('#fresh').textContent.trim()`);
check('airplane mode is on', shell('settings get global airplane_mode_on') === '1');
check('the orders are loaded with the network off', /20\d\d/.test(fresh), fresh);
check('the page says that it works without a network', /without a network/.test(fresh));
check('nothing is asked for at the start', await inFront(), onTop());
await shot('1-start');

const info = JSON.parse(await page.run('return RokPatraNative.appInfo()'));
check('appInfo gives the version', info.version === '0.1.0', JSON.stringify(info));

const [ink, paper] = await page.run(`return [getComputedStyle(document.querySelector('#q')).color, getComputedStyle(document.querySelector('.search')).backgroundColor]`);
check('typed names can be read', ink !== paper, `${ink} on ${paper}`);

// A real check through the page's own controls.
await page.run(`document.querySelector('[data-sample=nime200]').click()`);
await until(() => page.run(`return document.querySelector('dialog[open]')?.id`));
back();
check('back closes an open dialog', await until(() => page.run(`return !document.querySelector('dialog[open]')`)));
check('and stays in the app', onTop().startsWith(APP));
await page.run(`document.querySelector('[data-sample=nime200]').click(); document.querySelector('#use').click(); document.querySelector('.go').click()`);
const proof = await until(() => page.run(`const i = document.querySelector('.proof img'); i?.scrollIntoView(); return i?.naturalWidth`));
const card = await page.run(`return document.querySelector('#v-answer').innerText`);
check('nimesulide 200 mg shows the order that prohibits it', /Prohibited/.test(card) && card.includes('S.O. 6091(E)'));
check('the gazette page picture is shown', proof > 0, `${proof} px wide`);
await page.run('scrollTo(0, 0)');
await shot('2-answer');

await page.run(`location.href = 'http://example.org/'`);
await wait(500);
check('the app itself stays on its own page', (await page.run('return location.origin')) === 'https://rokpatra.invalid');
back();
check('back returns from the answer to the first page', await until(() => page.run(`return !location.hash.includes('answer')`)));

// The text of a pack code: pasted, compared, then checked. There is no camera in this app, so no scan button.
await page.run(`document.querySelector('#code').click()`);
await until(() => page.run(`return !document.querySelector('#pcwhy').hidden`));
check('no scan button', await page.run(`return document.querySelector('#pcgo').hidden`));
await page.run(`document.querySelector('#pct').value = 'Generic Name: Nimesulide Tablets IP 200 mg\\nBatch No: NT2041\\nExp: 04/2028'; document.querySelector('#pcf .btn').click()`);
await shot('3-pack-code');
await page.run(`document.querySelector('#pcok .btn-main').click()`);
check('a confirmed pack code leads to the normal answer', await until(() => page.run(`return location.hash.includes('answer') && document.querySelector('#v-answer .strip-mini').innerText.includes('Nimesulide 200 mg')`)));

// Reading aloud and the watch list, with the page's own buttons. The result and the safety line are recorded sentences; the phone's voice reads the names between them.
await page.run(`window.clips = 0; const play = HTMLMediaElement.prototype.play; HTMLMediaElement.prototype.play = function () { this.addEventListener('ended', () => window.clips++); return play.call(this); }; document.querySelector('#read').click()`);
const read = await until(() => page.run(`const all = seen.filter(e => e.type === 'speak' && (e.state === 'done' || e.state === 'fail')); return !document.querySelector('#read').dataset.on && all.length && all.map(e => e.reason ?? e.state).join() + ', recordings heard to the end: ' + window.clips + ' | ' + document.querySelector('#said').innerText`), 60);
check('the answer is read to the end, or a line says why not', /^done, recordings heard to the end: 2 \| $|\| \S/.test(read ?? ''), read);
await page.run(`document.querySelector('#watchit').click()`);
check('a name goes on the watch list', await page.run(`return JSON.parse(localStorage.getItem('rp-watch')).names.join() === 'nimesulide'`));
await page.run(`location.hash = '#/how'`);
const saved = await until(() => page.run(`return document.querySelector('#saved')?.innerText`));
check('all page pictures are there, without a save button', /^(\d+) of \1$/.test(saved ?? '') && !(await page.run(`return !!document.querySelector('#saveproofs')`)), saved);
await page.run(`history.go(-2)`);                                    // to the first page the way a person goes back
await until(() => page.run(`return !/answer|how/.test(location.hash)`));

// Speaking.
let id = await page.run(`return RokPatraNative.speak('Data up to 4 December 2026.', 'en')`);
check('English is read aloud or the page is told there is no voice', /done|no-voice/.test(say(await endOf(page, id))), say(await endOf(page, id)));
const first = say(await endOf(page, id));
// Android may end the speech engine to save memory. The page must not hear that the voice is gone.
for (const engine of shell('cmd package query-services --brief -a android.intent.action.TTS_SERVICE').matchAll(/(\S+)\/\S+/g)) shell(`am force-stop ${engine[1]}`);
id = await page.run(`return RokPatraNative.speak('Data up to 4 December 2026.', 'en')`);
check('reading aloud still works after Android ended the speech engine', say(await endOf(page, id)) === first, say(await endOf(page, id)));
id = await page.run(`return RokPatraNative.speak('x', 'sat')`);
check('a language with no voice is reported', say(await endOf(page, id)) === 'fail no-voice', say(await endOf(page, id)));

// Listening: ask once, take no for an answer, then try with a yes.
id = await page.run(`return RokPatraNative.listen('en-IN')`);
await press('permission_deny_button');
check('a refused microphone is reported', say(await endOf(page, id)) === 'fail not-allowed', say(await endOf(page, id)));
id = await page.run(`return RokPatraNative.listen('en-IN')`);
await press('permission_allow_foreground_only_button');
await until(async () => (await events(page, id)).length > 0, 15);
await page.run('RokPatraNative.stopListening()');
const heard = await until(async () => { const all = await events(page, id); return all.some(e => e.state === 'fail') && all; });
check('listening starts and ends once', heard?.filter(e => e.state === 'fail').length === 1, heard?.map(say).join(', '));
id = await page.run(`return RokPatraNative.listen('sat-IN')`);
await until(async () => (await events(page, id)).length > 0, 15);
await page.run('RokPatraNative.stopListening()');
await endOf(page, id);
const unknown = await events(page, id);
check('a language that is not on the phone is not heard as English', unknown.length > 0 && !unknown.some(e => e.onDevice), unknown.map(say).join(', '));

// The microphone button of the page.
await page.run(`document.querySelector('#mic').click()`);
const line = await until(() => page.run(`return !/^Listening$/.test(document.querySelector('#heard').innerText) && document.querySelector('#heard').innerText`), 25);
check('the voice box ends with words or with a reason', line, line);
check('and says where the sound goes', /stays on this phone|may send the sound/.test(await page.run(`return document.querySelector('#vpriv').innerText`)), await page.run(`return document.querySelector('#vpriv').innerText`));
await shot('4-voice');
await page.run(`document.querySelector('[data-close]').click()`);

// Sharing.
await page.run(`RokPatraNative.share('RokPatra test')`);
const sheet = await otherInFront();
check('the share sheet opens', /Chooser/i.test(sheet), sheet);
back();
await inFront();

back();
check('back on the first page leaves the app', await otherInFront());
page.close();

page = await start();
check('the watch list is still there after a restart', await page.run(`return localStorage.getItem('rp-watch').includes('nimesulide')`));
await page.run(`location.hash = '#/changes'`);
page.send('Page.crash');
page = await openPage(page.id);
check('the same page comes back when the phone ends its process', await until(() => page.run(`return location.hash === '#/changes' && /20\\d\\d/.test(document.querySelector('#v-changes')?.innerText)`)));

// A page from anywhere else gets nothing.
await page.send('Page.navigate', { url: 'https://example.org/' });
await until(() => page.run(`return location.protocol === 'chrome-error:'`));
await page.run(`window.RokPatraNative?.share('stolen')`);
await wait(2000);
check('another address loads nothing and cannot use the bridge', onTop().startsWith(APP) && (await page.run('return location.protocol')) === 'chrome-error:');
page.close();

// Android's largest text.
shell('settings put system font_scale 2.0');
page = await start();
await page.run(`location.hash = '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'`);
await until(() => page.run(`return !!document.querySelector('#verdict')`));
await wait(500);
const word = await page.run(`const s = document.querySelector('#verdict h1 span'), r = document.createRange(); r.selectNodeContents(s); return [new Set([...r.getClientRects()].map(q => Math.round(q.top))).size, Math.round(document.querySelector('.verdict').getBoundingClientRect().right - r.getBoundingClientRect().right), document.documentElement.scrollWidth - document.documentElement.clientWidth, getComputedStyle(document.querySelector('.verdict p')).fontSize]`);
check('at the largest text size the result is one whole word and nothing sticks out', word[0] === 1 && word[1] >= 0 && word[2] <= 0, `lines ${word[0]}, room on the right ${word[1]} px, page too wide by ${word[2]} px, text ${word[3]}`);
await shot('5-largest-text');
page.close();
shell('settings put system font_scale 1.0');

// Last, because the browser may cover the app for a while.
page = await start();
await page.run(`location.hash = '#/answer?q=nimesulide+200+mg&who=adult&form=tablet'`);
await until(() => page.run(`const a = document.querySelector('#v-answer a[href^="https://"]'); a?.click(); return !!a`));
const browser = await otherInFront();
check('an official file opens in the browser', browser, browser);
page.close();

console.log(failed ? `${failed} checks failed` : 'all checks passed');
process.exit(failed ? 1 : 0);
