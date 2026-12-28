import { STATUS } from '../../ui/status.js';
import { esc, lang, loadRegistry, translate, url } from '../../ui/shell.js';
import { qrSvg } from '../../ui/qr.js';
import { LANGS, PRINTED, S, loadLang } from '../../app/strings.js';
import { MOST, SHOWS, countOrders, pick, publicAddress, todo, without } from './pick.js';
import { FROM_APP, PAPER, SCREEN } from './strings.js';

document.documentElement.classList.add('ready');                                 // the "did not load" note is not needed
const $ = s => document.querySelector(s);
const SMALLEST = 0.82, LARGEST = 1.75;                                 // of the type size in poster.css; below the smallest a name cannot be read from two metres
const MANY = 6, LONG = 115;                                           // more names than this, or a longer text, is set small under a count
const t = translate(SCREEN), ask = new URLSearchParams(location.search);
const stored = (() => { try { return localStorage.getItem('rp-lang'); } catch { return null; } })();
const state = {
  show: SHOWS.includes(ask.get('show')) ? ask.get('show') : 'latest',
  most: MOST.includes(Number(ask.get('most'))) ? Number(ask.get('most')) : 6,
  paper: Object.hasOwn(LANGS, ask.get('lang') ?? '') ? ask.get('lang') : Object.hasOwn(LANGS, stored ?? '') ? stored : lang(),
};
let registry, watched = [];

const fill = (line, vars) => line.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');
/** A line for the paper: ours in English and Hindi, the phone app's own line in a draft language, else English. Gives the words and their language. */
function line(key, vars = {}) {
  const l = state.paper;
  if (PAPER[l]) return [fill(PAPER[l][key] ?? S[l][key], vars), l];
  const own = S[l]?.[FROM_APP[key] ?? (key in PAPER.en ? '' : key)];
  if (own) return [fill(own, vars) + (vars.cond ? `: ${vars.cond}` : ''), l];
  return [fill(PAPER.en[key] ?? S.en[key], vars), 'en'];
}
const say = (key, vars) => { const [text, l] = line(key, vars); return l === state.paper ? esc(text) : `<span lang="en">${esc(text)}</span>`; };
const dayIn = (iso, l) => new Intl.DateTimeFormat(`${l}-IN-u-nu-latn-ca-gregory`, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(iso + 'T00:00:00Z'));
const printed = text => PRINTED[state.paper]?.[text] ?? text;

function row(item) {
  const day = iso => dayIn(iso, state.paper), [key, vars] = todo(item), s = STATUS[item.status];
  const many = item.texts.length > MANY, small = many || item.texts.join('').length > LONG;
  const drugs = many ? esc(item.texts.join(item.texts.some(x => /[,+]/.test(x)) ? '; ' : ', ')) : item.texts.map(x => `<span>${esc(x)}</span>`).join('');
  const who = item.age != null ? say('age', { n: item.age }) : item.child ? say('child') : say({ human: 'uHuman', animal: 'uAnimal' }[item.species] ?? 'uBoth');
  return `<li class="row ${s.tone}"><div class="sign">${s.icon}<span>${esc((S[state.paper] ?? S.en)['w_' + item.status] ?? S.en['w_' + item.status])}</span></div>
<div>${many ? `<p class="drug">${say('many', { n: item.texts.length })}</p>` : ''}<p class="drug${small ? ' names' : ''}" lang="en">${drugs}</p><p class="do">${say(key, vars.cond ? { cond: printed(vars.cond) } : vars)}</p></div>
<div class="ref"><b lang="en">${esc(item.no)}</b><span>${esc(day(item.date))}</span>${item.since > item.date ? `<span>${say('again', { date: day(item.since).replaceAll(' ', '\u00a0') })}</span>` : ''}<span>${who}${item.form ? `, ${esc(printed(item.form))}` : ''}</span></div></li>`;
}
function code() {
  const address = publicAddress(url('app/'));
  if (!address) return ['', ''];
  try { return [`<div class="code">${qrSvg(address, { label: address })}</div>`, `<span class="url" lang="en">${esc(address.replace(/^https?:\/\//, ''))}</span>`]; } catch { return ['', '']; }   // an address too long for a code
}
function sheet(items, shown) {
  const date = dayIn(registry.covers_until, state.paper), [qr, address] = code();
  const draft = !PAPER[state.paper], top = draft && state.show === 'latest';   // a draft language has one sentence for the date: at the top, or below when the line at the top has the date in it already
  return `<article class="sheet${draft ? ' tall' : ''}" lang="${state.paper}" aria-label="${esc(t('sheet'))}">
<header class="mast"><h2><span>${say('head')}</span></h2><p class="dateline"><b>${say(state.show, { date })}</b>${top ? '' : `<span>${say('upto', { date })}</span>`}</p></header>
<ol class="rows">${shown.map(row).join('')}</ol>
<footer class="tail"><div>${address && `<p class="check">${say('h1')}${address}</p>`}<p class="safety">${say('safety')}</p>
<p>${say('shows', { n: countOrders(shown), m: countOrders(items) })}</p>${draft && !top ? '' : `<p>${say('dataUpTo', { date })}</p>`}<p>RokPatra. ${say('footWho')}</p></div>${qr}</footer></article>`;
}

/** Sets the largest type at which everything fits, and takes the last order off when even the smallest does not. Nothing is ever cut. */
function fit(items) {
  let shown = items.slice(0, state.most);
  for (;;) {
    $('#stage').innerHTML = sheet(items, shown);
    const page = $('.sheet'), rows = page.querySelector('.rows'), h = page.querySelector('h2'), size = (k, v) => page.style.setProperty(k, v);
    size('--h', Math.min(1, h.clientWidth / h.firstElementChild.offsetWidth));
    const fits = k => { size('--k', k); return rows.scrollHeight <= rows.clientHeight; };
    let low = SMALLEST, high = LARGEST;
    if (fits(low) || shown.length === 1) {
      for (let i = 0; i < 8; i++) { const mid = (low + high) / 2; if (fits(mid)) low = mid; else high = mid; }
      fits(low); size('--s', Math.min(1.4, Math.max(.82, low)));
      while (!fits(low) && low > .3) low -= .02;                      // the sign grew, or a single very long order: smaller type, but whole
      return shown;
    }
    shown = shown.slice(0, -1);
  }
}

function controls() {
  for (const b of document.querySelectorAll('[data-show]')) b.setAttribute('aria-pressed', b.dataset.show === state.show);
  $('#most').value = state.most; $('#paper').value = state.paper;
}
function draw() {
  controls();
  const items = pick(registry, state.show, watched), upTo = dayIn(registry.covers_until, lang()), notes = [];
  document.title = t('title', { date: registry.covers_until });
  if (LANGS[state.paper].draft) notes.push(`<span class="st wait">${STATUS.waiting.icon}<span>${esc(t('draft'))}</span></span>${esc(t('draftNote'))}`);
  if (state.show === 'watch' && items.length) { const none = without(registry, watched); if (none.length) notes.push(esc(t('noneFor', { date: upTo, names: none.join(', ') }))); }
  if (items.length) {
    const shown = fit(items);
    if (shown.length < Math.min(items.length, state.most)) notes.push(esc(t('fits', { n: shown.length })));
  } else $('#stage').innerHTML = `<p class="empty">${esc(t('empty', { date: upTo }))}</p>`;
  $('#print').hidden = !items.length;
  $('#notes').innerHTML = notes.map(n => `<p>${n}</p>`).join('');
}
async function change(part) {
  Object.assign(state, part);
  await loadLang(state.paper);
  draw();
  try { history.replaceState(null, '', '?' + new URLSearchParams({ show: state.show, most: state.most, lang: state.paper })); } catch { /* a page opened from a file */ }
}

async function start() {
  try {
    registry = await loadRegistry();
    watched = await import('../lib/watchlist.js').then(m => m.list(), () => []);
    await Promise.all([loadLang(state.paper), document.fonts.load('700 20px Sheet'), document.fonts.load('700 20px Sheet', 'क')].map(p => p.catch?.(() => {}) ?? p));
    await document.fonts.ready;
  } catch {
    $('#stage').innerHTML = `<div class="empty"><p>${esc(t('fail'))}</p><button type="button" class="btn">${esc(t('retry'))}</button></div>`;
    $('#stage .btn').onclick = () => location.reload();
    return;
  }
  $('[data-show=watch]').hidden = !watched.length;
  if (state.show === 'watch' && !watched.length) state.show = 'latest';
  draw();
}

$('#paper').innerHTML = Object.entries(LANGS).map(([k, l]) => `<option value="${k}" lang="${k}">${esc(l.name)}${l.draft ? ` · ${esc(t('draft'))}` : ''}</option>`).join('');
controls();
$('#show').onclick = e => { const b = e.target.closest('[data-show]'); if (b && registry) change({ show: b.dataset.show }); };
$('#most').onchange = e => registry && change({ most: Number(e.target.value) });
$('#paper').onchange = e => registry && change({ paper: e.target.value });
$('#print').onclick = () => print();
new ResizeObserver(([box]) => $('#stage').style.setProperty('--z', box.contentRect.width / (210 / 25.4 * 96))).observe($('#stage'));
start();
