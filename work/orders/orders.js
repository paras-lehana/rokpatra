import { esc, lang, loadRegistry, toast, translate, url } from '../../ui/shell.js';
import { STATUS, statusHtml } from '../../ui/status.js';
import { buildIndex, canonical, closest, key } from '../../app/engine.js';
import { translator } from '../../app/strings.js';
import * as watch from '../lib/watchlist.js';
import { lookUp, sayAnswer, swapName } from './answer.js';
import { KINDS, PACK_MAX, READERS, STATUSES, buildRows, matcher, openById, ownStep, readUrl, standing, toUrl, view, yearSpan } from './logic.js';
import { WORDS, ours } from './words.js';
import { chainHtml, conditionHtml, ctx, day, factsHtml, mark, names, nb, pictureHtml, pictureOf, questionsHtml, quoteHtml, scopeOf, sourceHtml } from './parts.js';
import { printPack } from './pack.js';

const $ = s => document.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const t = translate(WORDS), app = translator(lang()), wide = matchMedia('(min-width:1080px)');
const SLICE = 60, X = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>';
const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const many = (n, one, more) => t(n === 1 ? one : more, { n });
const session = { get: () => { try { return JSON.parse(sessionStorage.getItem('rp-pack')) ?? []; } catch { return []; } }, set: v => { try { sessionStorage.setItem('rp-pack', JSON.stringify(v)); } catch { /* the ticks then last until the page is closed */ } } };

let reg, rows, index, first, years, state, shown, asked = null, drawn = 0, listKey = '', scrollBefore = 0, cameFromList = false;
const picked = new Set();
const onDay = () => state.on || ctx.today;

/* ---------- moving about ---------- */
/** push = a step the back button can undo; typing replaces the address instead, or every letter would be a step. */
function go(patch, push = true) {
  const next = { ...state, ...patch };
  if (toUrl(next) === toUrl(state)) return;                            // some browsers report the same date twice
  if (next.id && !state.id) { scrollBefore = scrollY; cameFromList = true; }
  state = next;
  history[push ? 'pushState' : 'replaceState'](null, '', toUrl(state));
  draw();
}
const hrefTo = id => esc(toUrl({ ...state, id }));
function closeSide() { if (cameFromList) history.back(); else go({ id: '' }); }
addEventListener('popstate', () => {
  if (location.hash === '#main') { history.replaceState(null, '', toUrl(state)); $('#main').focus(); return; }   // the skip link is not an order
  const before = state.id;
  state = readUrl(location.search, location.hash, first, ctx.today);
  if (state.id && !before) scrollBefore = scrollY;
  draw();
  if (before && !state.id) { cameFromList = false; if (!wide.matches) scrollTo(0, scrollBefore); $('[data-back]')?.focus({ preventScroll: true }); }
});

/* ---------- the whole page ---------- */
function draw() {
  ctx.on = onDay();
  document.documentElement.classList.toggle('open', !!state.id);
  const { id, ...rest } = state, k = JSON.stringify(rest);
  if (k !== listKey) { listKey = k; drawControls(); drawList(); }
  drawSide();
  for (const a of $$('#list a.entry')) a.ariaCurrent = a.dataset.id === state.id ? 'true' : null;
}
function drawControls() {
  if ($('#q') !== document.activeElement) $('#q').value = state.q;
  $('#on').value = onDay(); $('#today').hidden = !state.on; dayError('');
  document.documentElement.classList.toggle('past', !!state.on);
  for (const k of ['who', 'kind', 'read']) $('#' + k).value = state[k];
  $('#wait').setAttribute('aria-pressed', state.wait === '1');
  const n = ['who', 'kind', 'read', 'wait'].filter(k => state[k]).length;
  $('#fopen').textContent = n ? t('filtersN', { n }) : t('filters');
}
function dayError(text) { const e = $('#onerr'); e.textContent = text; e.hidden = !text; $('#on').ariaInvalid = String(!!text); }

/* ---------- years ---------- */
const UP = 46, TOP = 18, HIGH = 2 * (UP + TOP) + 1;
const bar = (n, max, up) => {
  if (!n) return '';
  const h = Math.max(3, Math.round(n / max * UP)), r = Math.min(4, h), y = up ? TOP + UP - h : TOP + UP + 1;
  const d = up ? `M4 ${y + h}V${y + r}a${r} ${r} 0 0 1 ${r}-${r}h${16 - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}V${y + h}z` : `M4 ${y}V${y + h - r}a${r} ${r} 0 0 0 ${r} ${r}h${16 - 2 * r}a${r} ${r} 0 0 0 ${r}-${r}V${y}z`;
  const label = n >= max / 10 ? `<text x="12" y="${up ? y - 4 : y + h + 11}">${n}</text>` : '';
  return `<path class="${up ? 'k1' : 'k2'}" d="${d}"/>${label}`;
};
const zero = { made: 0, court: 0, other: 0 };
const yearText = (y, c) => t('yearPick', { year: y, made: c.made, court: c.court }) + (c.other ? t('yearOther', { n: c.other }) : '');
function drawYears(counts) {
  const strip = $('#strip'), had = strip.children.length, keep = strip.scrollLeft, now = onDay().slice(0, 4), focus = document.activeElement?.dataset?.y;
  strip.innerHTML = years.list.map(y => {
    const c = counts.get(y) ?? zero, on = state.year === y;
    return `<button type="button" data-y="${y}" aria-pressed="${on}" aria-label="${esc(yearText(y, c))}" tabindex="${y === (state.year || focus || years.list.at(-1)) ? 0 : -1}"${y > now ? ' disabled' : ''}>
      <svg viewBox="0 0 24 ${HIGH}" width="24" height="${HIGH}" aria-hidden="true">${bar(c.made, years.max, true)}${bar(c.court, years.max, false)}</svg><span>${on || (y % 5 === 0 && Math.abs(y - state.year) !== 1) ? y : ''}</span></button>`;
  }).join('');
  if (focus) strip.querySelector(`[data-y="${focus}"]`)?.focus({ preventScroll: true });
  strip.scrollLeft = had ? keep : strip.scrollWidth;
  $('#ytab').innerHTML = `<table class="tbl"><thead><tr><th scope="col">${esc(t('yearCol'))}</th><th scope="col" class="r">${esc(t('made'))}</th><th scope="col" class="r">${esc(t('court'))}</th><th scope="col" class="r">${esc(t('otherCol'))}</th></tr></thead><tbody>${years.list.filter(y => counts.has(y)).reverse()
    .map(y => { const c = counts.get(y); return `<tr><td>${y}</td><td class="r" data-l="${esc(t('made'))}">${c.made}</td><td class="r" data-l="${esc(t('court'))}">${c.court}</td><td class="r" data-l="${esc(t('otherCol'))}">${c.other}</td></tr>`; }).join('')}</tbody></table>`;
  yearLine();
}
function yearLine(y = state.year) {
  $('#yline').textContent = y ? yearText(y, shown.years.get(y) ?? zero) : '';
}

/* ---------- the answer above the list ---------- */
/** The search text as a medicine, for the chosen day; null when it is an order number, a court, a year or another word of the orders. */
function ask(on = state.on || null) {
  const words = matcher(state.q, reg.aliases, rows);
  return state.q ? lookUp(state.q, reg, index, on, () => rows.some(words)) : null;
}
const wordFor = (a, big) => `<span class="${big ? 'big' : ''}">${a.word ? `<span class="st ${STATUS[a.key].tone}">${STATUS[a.key].icon}<span>${esc(a.word)}</span></span>` : statusHtml(a.key, lang())}</span>`;
function drawAnswer() {
  const box = $('#answer'), how = on => ({ registry: reg, app, own: t, day, on });
  box.hidden = !asked;
  if (!asked) { box.textContent = ''; return; }
  const a = sayAnswer(asked, how(state.on || null)), now = state.on && a.key !== 'unread' ? sayAnswer(ask(null), how(null)) : null;
  const near = Object.entries(asked.near).flatMap(([typed, list]) => list.map(name => `<button type="button" class="btn" data-swap="${esc(typed)}" data-to="${esc(name)}">${esc(app('didYouMean', { drug: cap(name) }))}</button>`)).join('');
  box.innerHTML = `<h2 lang="en">${esc(a.drug)}</h2>
    <p class="is">${a.key === 'unread' ? '' : `<span class="small">${esc(t('on', { date: day(onDay()) }))}</span> `}${wordFor(a, true)}</p>
    ${a.lines.map(l => `<p>${esc(l)}</p>`).join('')}
    ${a.asks.length ? `<ul class="asks">${a.asks.map(q => `<li>${esc(q)}</li>`).join('')}</ul><p class="small">${esc(t('aExample', { q: '\u0001' })).replace('\u0001', `<b lang="en">${esc(a.example)}</b>`)}</p>` : ''}
    ${near ? `<div class="acts">${near}</div>` : ''}${a.key === 'restricted' ? conditionHtml(a.entry) : ''}
    ${now && now.key !== a.key ? `<p class="small now">${esc(t('nowIs'))}: ${wordFor(now)}</p>` : ''}`;
}

/* ---------- the list ---------- */
function drawList() {
  asked = ask();
  drawAnswer();
  shown = view(rows, state, ctx.today, reg.aliases, asked);
  const { rows: found, counts, later } = shown, whole = state.on ? view(rows, { ...state, on: '' }, ctx.today, reg.aliases, asked) : shown;
  years.max = Math.max(8, ...[...whole.years.values()].flatMap(c => [c.made, c.court]));          // the date does not change the scale, so two days can be compared
  $('#status').innerHTML = STATUSES.map(s => `<button type="button" class="chip" data-status="${s}" aria-pressed="${state.status === s}"${counts[s] || state.status === s ? '' : ' disabled'}><i class="dot ${STATUS[s].tone}">${STATUS[s].icon}</i>${esc(STATUS[s][lang()])} <b>${counts[s]}</b></button>`).join('');
  drawYears(shown.years);
  const said = t(state.year ? 'sumYear' : 'sum', { n: many(found.length, 'n1', 'n'), year: state.year, date: day(onDay()) });
  $('#sum').hidden = Boolean(asked && Object.keys(asked.near).length);                                                              // a name that is not known has no count
  $('#sum').innerHTML = `<b>${esc(said)}</b>${later ? ` ${esc(t('later', { n: later }))}` : ''}`;
  $('#clear').hidden = !(state.q || state.year || state.status || state.who || state.kind || state.read || state.wait);
  const box = $('#list'), few = found.length > 1 && found.length <= PACK_MAX;
  $('#tickall').hidden = !few; $('#tickall').textContent = few ? t('tickAll', { n: found.length }) : '';
  box.textContent = ''; drawn = 0;
  if (!found.length) box.innerHTML = `<div class="empty"><h3>${esc(t('none'))}</h3><p>${esc(later ? t('noneLater', { n: later, date: day(onDay()) }) : asked && Object.keys(asked.near).length ? t('noneName') : t('noneT', { date: day(reg.covers_until) }))}</p>${later ? `<button type="button" class="btn" data-today>${esc(t('toToday'))}</button>` : ''}</div>`;
  drawMore();
}
/** How an entry the answer names stands to what was typed. */
const fitOf = id => asked.r.matches.find(m => m.id === id)?.applies ?? 'similar';
function rowHtml({ e, now, waiting, named }) {
  const scope = scopeOf(e), no = nb(now.no), mine = named !== null;
  return `<li><label class="tick"><input type="checkbox" data-tick="${esc(e.id)}"${picked.has(e.id) ? ' checked' : ''} aria-label="${esc(t('tick', { no, drug: names(e) }))}"></label>
    <a class="entry" href="${hrefTo(e.id)}" data-id="${esc(e.id)}"${state.id === e.id ? ' aria-current="true"' : ''}><span class="no num">${esc(mine ? `${no}, ${day(now.date)}` : no)}</span><b lang="en">${esc(cap(e.text))}</b>${scope ? `<span class="small">${esc(scope)}</span>` : ''}${mine ? `<span class="small fit">${esc(t('fit_' + fitOf(e.id)))}</span>` : ''}</a>
    <span class="marks">${statusHtml(now.status, lang())}${waiting ? `<span class="wait">${esc(t('review'))}</span>` : ''}</span></li>`;
}
/** 764 rows are drawn a slice at a time: first the entries the answer names, then the rest by the date of the order. */
const groupOf = r => r.named !== null ? 'named' : r.now.date;
function drawMore() {
  const box = $('#list'), { rows: found } = shown, end = Math.min(drawn + SLICE, found.length);
  let html = '', open = box.lastElementChild?.dataset.date;
  const put = () => { if (!html) return; let ul = box.lastElementChild?.dataset.date === open ? box.lastElementChild.querySelector('ul') : null;
    if (!ul) { const s = document.createElement('section'), n = found.filter(r => groupOf(r) === open).length, rest = open !== 'named' && box.children.length === 1 && box.firstElementChild.dataset.date === 'named';
      s.dataset.date = open; s.innerHTML = `${rest ? `<p class="rest">${esc(t('rest'))}</p>` : ''}<h3>${esc(open === 'named' ? t('named') : day(open))} <small>${esc(many(n, 'n1', 'n'))}</small></h3><ul></ul>`; box.append(s); ul = s.lastElementChild; }
    ul.insertAdjacentHTML('beforeend', html); html = ''; };
  for (let i = drawn; i < end; i++) { if (groupOf(found[i]) !== open) { put(); open = groupOf(found[i]); } html += rowHtml(found[i]); }
  put(); drawn = end; $('#more').hidden = drawn >= found.length;
}

/* ---------- beside the list: an order, a wrong address, or the watch list ---------- */
function drawSide() {
  const side = $('#side'), k = `${state.id}|${onDay()}`;
  if (side.dataset.k === k && state.id && state.id !== 'watch') return;
  const moved = side.dataset.k?.split('|').slice(0, -1).join('|') !== state.id;
  side.dataset.k = k;
  const back = wide.matches ? `<button type="button" class="shut" data-close aria-label="${esc(t('close'))}">${X}</button>` : `<button type="button" class="btn back" data-close>${esc(t('back'))}</button>`;
  if (!state.id || state.id === 'watch') side.innerHTML = (state.id && !wide.matches ? back : '') + watchHtml();
  else {
    const { e, near } = openById(reg, state.id);
    side.innerHTML = back + (e ? orderHtml(e) : goneHtml(near));
    side.querySelector('.shot img')?.addEventListener('error', ev => { ev.target.closest('.shot').innerHTML = `<h3>${esc(t('picture'))}</h3><p>${esc(t('noPicture'))}</p>`; });
  }
  if (!moved) return;
  side.scrollTop = 0;
  if (state.id) { if (!wide.matches) scrollTo(0, 0); side.focus({ preventScroll: true }); }
  document.title = state.id && state.id !== 'watch' ? `${state.id.split('|')[0]}: RokPatra` : t('tab');
}
function orderHtml(e) {
  const on = onDay(), now = standing(e, on), whole = reg.entries.filter(x => x.no === e.no && x.date === e.date).length, p = pictureOf(e);
  const today = standing(e, ctx.today), basis = now.basis && ours(now.basis.what, lang());
  const notes = [
    now.no !== e.no ? t('then', { no: nb(now.no), date: day(now.date), own: nb(e.no) }) : '',
    !now.status ? (on < e.date ? t('notYetT', { no: nb(e.no), date: day(e.date) }) : t('notForceT', { no: nb(e.no), date: day(e.date), from: day((ownStep(e) ?? e.chain[0]).date) })) : '',
    ['allowed_again', 'stayed', 'unknown'].includes(now.status) ? t('noClear') : '',
    on > reg.covers_until ? t('fresh', { date: day(reg.covers_until) }) : '',
  ].filter(Boolean);
  const mine = watch.list(), all = e.ingredients.map(i => i.name), followed = all.length && all.every(n => mine.includes(n));
  return `<h2>${esc(nb(e.no))}</h2><p class="dated">${esc(day(e.date))}</p>
    <div class="stand"><p><span>${esc(t('on', { date: day(on) }))}</span> ${mark(now, e)}</p>
      ${now.since ? `<p><span lang="${basis?.lang ?? 'en'}">${esc(basis?.text ?? '')}</span>, ${esc(t('since', { date: day(now.since) }))}</p>` : ''}
      ${notes.map(n => `<p class="small">${esc(n)}</p>`).join('')}
      ${state.on && today.status !== now.status ? `<p class="small">${esc(t('nowIs'))}: ${mark(today, e)}</p>` : ''}</div>
    <div class="acts"><label class="chip"><input type="checkbox" data-tick="${esc(e.id)}"${picked.has(e.id) ? ' checked' : ''}>${esc(t('inPack'))}</label>
      <button type="button" class="chip" data-copy>${esc(t('copy'))}</button>${all.length ? `<button type="button" class="chip" data-follow="${esc(all.join('|'))}"${followed ? ' disabled' : ''}>${esc(t(followed ? 'watching' : 'watchThese'))}</button>` : ''}</div>
    ${quoteHtml(e)}${conditionHtml(e)}
    <section><h3>${esc(t('cover'))}</h3>${factsHtml(e)}${whole > 1 ? `<p><button type="button" class="btn" data-whole="${esc(e.no)}">${esc(t('allLines', { n: whole, no: nb(e.no) }))}</button></p>` : ''}</section>
    <section><h3>${esc(t('chain'))}</h3>${chainHtml(e, on, true)}</section>${questionsHtml(e)}
    <section class="shot"><h3>${esc(t('picture'))}</h3>${p ? `<button type="button" data-big="${esc(e.id)}" aria-label="${esc(t('bigger'))}">${pictureHtml(e, p)}</button>` : `<p>${esc(t('noPicture'))}</p>`}</section>
    <section><h3>${esc(t('source'))}</h3>${sourceHtml(e)}</section>`;
}
function goneHtml(near) {
  return `<h2>${esc(t('gone'))}</h2><p>${esc(t('goneT', { id: state.id.split('|')[0].slice(0, 60), date: day(reg.covers_until) }))}</p>
    ${near.length ? `<section><h3>${esc(t('goneNear'))}</h3><ul class="plain">${near.slice(0, 40).map(e => `<li><a class="entry" href="${hrefTo(e.id)}" data-id="${esc(e.id)}"><span class="no num">${esc(nb(e.no))}, ${esc(day(e.date))}</span><b lang="en">${esc(cap(e.text))}</b></a></li>`).join('')}</ul></section>` : ''}`;
}

/* ---------- watch list ---------- */
let odd = '';
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : '';
const daysBefore = (iso, n) => new Date(Date.parse(iso) - n * 864e5).toISOString().slice(0, 10);
function changeRows(list, withName) {
  return `<ul class="plain">${list.map(c => { const l = ours(c.what, lang()); return `<li><a class="entry" href="${hrefTo(c.id)}" data-id="${esc(c.id)}"><span class="no num">${esc(day(c.date))}</span><b${withName ? '' : ' lang="en"'}>${esc(withName ? `${cap(c.name)}, ${nb(c.no)}` : cap(c.name))}</b><span class="small" lang="${l.lang}">${esc(l.text)}</span>${withName ? `<span class="small">${esc(t('nowIs'))}: ${statusHtml(c.status, lang())}</span>` : ''}</a></li>`; }).join('')}</ul>`;
}
function watchHtml() {
  const mine = watch.list(), looked = watch.lastLook(), upTo = reg.covers_until, from = daysBefore(upTo, 90);
  const each = mine.map(n => {
    const c = canonical(n, reg.aliases), hits = reg.entries.filter(e => e.ingredients.some(i => i.name === c)), last = hits.flatMap(e => e.chain.map(s => s.date)).sort().at(-1);
    return `<li><button type="button" class="entry" data-name="${esc(n)}"><b>${esc(cap(n))}</b><span class="small">${esc(hits.length ? many(hits.length, 'names1', 'names') : t('names0'))}${last ? `. ${esc(t('last', { date: day(last) }))}` : ''}</span></button>
      <button type="button" class="drop" data-drop="${esc(n)}" aria-label="${esc(t('drop', { name: n }))}">${X}</button></li>`;
  }).join('');
  const changed = mine.length && looked ? watch.changedSince(reg, looked) : [], fresh = watch.changes(reg, from), before = fresh.length ? [] : watch.changes(reg, '').slice(0, 5);
  return `<h2 tabindex="-1">${esc(t('watch'))}</h2>
    <form id="wadd" autocomplete="off"><label class="vh" for="wname">${esc(t('watchName'))}</label><input class="in" id="wname" list="wnames" maxlength="80" autocapitalize="off" spellcheck="false" placeholder="${esc(t('watchPh'))}"><button class="btn">${esc(t('add'))}</button></form>
    <datalist id="wnames">${[...index.listed].sort().map(n => `<option value="${esc(n)}"></option>`).join('')}</datalist>
    <div id="wsay" role="status">${odd ? oddHtml() : ''}</div>
    ${mine.length ? `<ul class="plain mine">${each}</ul>` : `<p class="small">${esc(t('watchEmpty'))}</p>`}
    ${mine.length && looked ? `<section><h3>${esc(t('changed'))}</h3>${changed.length ? `<p class="small">${esc(t('upToDay', { date: day(looked) }))}</p>${changeRows(changed.slice(0, 60), true)}<button type="button" class="btn" data-seen>${esc(t('seen'))}</button>` : `<p>${esc(t('nothing', { date: day(looked) }))}</p>`}</section>` : ''}
    <section><h3>${esc(t('new90'))}</h3><p class="small">${esc(t('span', { a: day(from), b: day(upTo) }))}</p>${fresh.length ? changeRows(fresh.slice(0, 60)) : `<p>${esc(t('new0'))}</p><h4>${esc(t('before'))}</h4>${changeRows(before)}`}</section>`;
}
function oddHtml() {
  const near = closest(odd, index);
  return `<p>${esc(t('odd', { name: odd }))}</p><div class="acts">${near.map(n => `<button type="button" class="btn" data-use="${esc(n)}">${esc(t('useName', { name: cap(n) }))}</button>`).join('')}<button type="button" class="btn" data-use="${esc(odd)}">${esc(t('keepName', { name: odd }))}</button></div>`;
}
function follow(name, force) {
  const n = canonical(name, reg.aliases);
  if (!n) return false;
  if (!force && !index.listed.has(n)) { odd = key(name); return false; }
  odd = '';
  if (watch.list().includes(n)) { toast(t('have', { name: cap(n) })); return true; }
  if (!watch.add(n)) { toast(t('noStore')); return false; }
  if (!watch.lastLook()) watch.markLooked(reg.covers_until);
  return true;
}
function redrawWatch() {
  $('#towatch').textContent = watch.list().length ? t('watchN', { n: watch.list().length }) : t('watch');
  if (!state.id || state.id === 'watch') { $('#side').dataset.k = `${state.id}|`; drawSide(); }
}

/* ---------- pack ---------- */
function drawPack() {
  session.set([...picked]);
  $('#packbar').hidden = !picked.size;
  document.documentElement.classList.toggle('has-pack', picked.size > 0);
  $('#picked').textContent = many(picked.size, 'ticked1', 'ticked');
  for (const c of $$('[data-tick]')) c.checked = picked.has(c.dataset.tick);
}
function pick(ids) {
  for (const id of ids) { if (picked.size >= PACK_MAX && !picked.has(id)) { toast(t('packFull', { n: PACK_MAX })); break; } picked.add(id); }
  drawPack();
}

/* ---------- wiring ---------- */
function wire() {
  let typing;
  $('#q').oninput = e => { clearTimeout(typing); typing = setTimeout(() => go({ q: e.target.value.trim() }, false), 160); };
  $('#q').onkeydown = e => { if (e.key === 'Enter') { clearTimeout(typing); go({ q: e.target.value.trim() }, false); e.target.blur(); } };
  $('#on').min = first; $('#on').max = ctx.today;
  $('#on').onchange = e => {
    const v = e.target.value;
    if (!v || v < first || v > ctx.today) return dayError(t('badDay', { a: day(first), b: day(ctx.today) }));
    go({ on: v === ctx.today ? '' : v });
  };
  $('#today').onclick = () => go({ on: '' });
  for (const k of ['who', 'kind', 'read']) $('#' + k).onchange = e => go({ [k]: e.target.value });
  $('#wait').onclick = () => go({ wait: state.wait ? '' : '1' });
  $('#fopen').onclick = () => { const open = $('#fset').classList.toggle('show'); $('#fopen').setAttribute('aria-expanded', open); };
  $('#ytopen').onclick = e => { const box = $('#ytable'); box.hidden = !box.hidden; e.target.setAttribute('aria-expanded', !box.hidden); };
  $('#clear').onclick = () => { $('#q').value = ''; go({ q: '', year: '', status: '', who: '', kind: '', read: '', wait: '' }); };
  $('#more').onclick = drawMore;
  addEventListener('beforeprint', () => { if (!document.documentElement.classList.contains('packing')) while (drawn < shown.rows.length) drawMore(); });
  const near = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting || $('#more').hidden) return;
    drawMore(); near.unobserve($('#more')); near.observe($('#more'));      // asked again, or a jump to the end would leave it waiting
  }, { rootMargin: '900px' });
  near.observe($('#more'));
  $('#towatch').onclick = () => { if (state.id !== 'watch') go({ id: 'watch' }); else $('#side').focus(); };
  $('#tickall').onclick = () => pick(shown.rows.map(r => r.e.id));
  $('#untick').onclick = () => { picked.clear(); drawPack(); };
  $('#print').onclick = async e => {
    const b = e.currentTarget, chosen = [...picked].map(id => reg.entries.find(x => x.id === id)).sort((a, z) => (a.date < z.date ? 1 : a.date > z.date ? -1 : 0) || a.no.localeCompare(z.no, 'en', { numeric: true }));
    b.setAttribute('aria-busy', 'true'); b.disabled = true; $('#picked').textContent = t('packing');
    try { await printPack($('#pack'), chosen, onDay()); } finally { b.removeAttribute('aria-busy'); b.disabled = false; drawPack(); }
  };

  const strip = $('#strip');
  strip.onclick = e => { const y = e.target.closest('[data-y]')?.dataset.y; if (y) go({ year: state.year === y ? '' : y }); };
  strip.onkeydown = e => {
    const step = { ArrowLeft: -1, ArrowRight: 1, Home: -99, End: 99 }[e.key], all = $$('[data-y]:not(:disabled)', strip);
    if (!step) return;
    e.preventDefault();
    const to = all[Math.max(0, Math.min(all.length - 1, all.indexOf(document.activeElement) + step))];
    for (const b of all) b.tabIndex = b === to ? 0 : -1;
    to.focus();
  };
  strip.onpointerover = strip.onfocus = e => yearLine(e.target.closest?.('[data-y]')?.dataset.y);
  strip.addEventListener('focusin', e => yearLine(e.target.dataset.y));
  strip.onpointerleave = () => yearLine();
  strip.addEventListener('focusout', () => yearLine());

  document.addEventListener('click', e => {
    const at = s => e.target.closest(s);
    let el;
    if ((el = at('a.entry')) && !(e.ctrlKey || e.metaKey || e.shiftKey || e.button)) { e.preventDefault(); $('[data-back]')?.removeAttribute('data-back'); el.dataset.back = ''; if (state.id !== el.dataset.id) go({ id: el.dataset.id }); }
    else if (at('[data-close]')) closeSide();
    else if ((el = at('[data-status]'))) go({ status: state.status === el.dataset.status ? '' : el.dataset.status });
    else if ((el = at('[data-swap]'))) { const q = swapName(state.q, el.dataset.swap, el.dataset.to); $('#q').value = q; go({ q }, false); $('#answer').focus({ preventScroll: true }); }
    else if (at('[data-today]')) go({ on: '' });
    else if ((el = at('.day'))) go({ on: el.dataset.on === ctx.today ? '' : el.dataset.on });
    else if ((el = at('[data-whole]'))) { $('#q').value = el.dataset.whole; go({ q: el.dataset.whole, year: '', status: '', who: '', kind: '', read: '', wait: '', id: wide.matches ? state.id : '' }); if (!wide.matches) scrollTo(0, 0); }
    else if (at('[data-copy]')) navigator.clipboard?.writeText(location.href).then(() => toast(t('copied')), () => toast(t('copyFail'))) ?? toast(t('copyFail'));
    else if ((el = at('[data-follow]'))) { const ok = el.dataset.follow.split('|').map(n => watch.list().includes(n) || follow(n, true)).every(Boolean); if (ok) { el.disabled = true; el.textContent = t('watching'); } redrawWatch(); }
    else if ((el = at('[data-big]'))) { const o = reg.entries.find(x => x.id === el.dataset.big), d = $('#big'); d.setAttribute('aria-label', t('picture')); d.innerHTML = `<button type="button" class="x" data-shut aria-label="${esc(t('close'))}">${X}</button><h2>${esc(nb(o.no))}</h2><div class="zoom" tabindex="0">${pictureHtml(o, pictureOf(o))}</div>`; d.showModal(); }
    else if (at('[data-shut]') || e.target === $('#big')) $('#big').close();
    else if ((el = at('[data-drop]'))) { watch.remove(el.dataset.drop); redrawWatch(); $('#wname')?.focus(); }
    else if (at('[data-seen]')) { watch.markLooked(reg.covers_until); redrawWatch(); }
    else if ((el = at('[data-use]'))) { follow(el.dataset.use, true); redrawWatch(); $('#wname')?.focus(); }
    else if ((el = at('[data-name]'))) { $('#q').value = el.dataset.name; go({ q: el.dataset.name, id: '' }); if (!wide.matches) scrollTo(0, 0); }
  });
  document.addEventListener('change', e => { const id = e.target.dataset?.tick; if (!id) return; if (e.target.checked) pick([id]); else { picked.delete(id); drawPack(); } });
  document.addEventListener('submit', e => { if (e.target.id !== 'wadd') return; e.preventDefault(); const v = $('#wname').value.trim(); if (!v) return $('#wname').focus(); follow(v); redrawWatch(); $('#wname')?.focus(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && state.id && !$('#big').open && !document.querySelector('.menu[open]') && wide.matches) closeSide(); });
  addEventListener('storage', e => { if (e.key === 'rp-watch') redrawWatch(); });
  wide.addEventListener('change', () => { $('#side').dataset.k = ''; drawSide(); });
}

async function start() {
  document.title = t('tab');
  document.documentElement.classList.add('loading');
  if (location.hash.length > 1 && location.hash !== '#main') { document.documentElement.classList.add('open'); $('#side').innerHTML = `<p class="empty">${esc(t('loading'))}</p>`; }
  const small = path => fetch(path).then(r => r.ok ? r.json() : null).catch(() => null);           // the room works without these two
  const [registry, sources, assets] = await Promise.all([loadRegistry(), small('sources.json'), small(url('app/assets.json'))]);
  reg = registry; rows = buildRows(reg); index = buildIndex(reg);
  first = reg.entries.reduce((a, e) => e.chain.reduce((b, s) => s.date < b ? s.date : b, a), '9999');
  const now = localDay();
  Object.assign(ctx, { t, lang: lang(), registry: reg, sources, sizes: assets?.proofs ?? {}, today: now > reg.covers_until ? now : reg.covers_until });
  years = { list: yearSpan(reg), max: 0 };
  const options = (id, all, list) => { $('#' + id).innerHTML = [`<option value="">${esc(t(all))}</option>`, ...list.map(v => `<option value="${v}">${esc(t(v))}</option>`)].join(''); };
  options('who', 'whoAll', ['human', 'animal']); options('kind', 'kindAll', KINDS.filter(k => reg.entries.some(e => e.action === k)));
  options('read', 'readAll', READERS.filter(r => rows.some(x => x.own?.read_by === r)));
  $('#upto').textContent = t('upto', { date: day(reg.covers_until) });
  for (const id of session.get()) if (reg.entries.some(e => e.id === id)) picked.add(id);
  state = readUrl(location.search, location.hash, first, ctx.today);
  if (state.id === 'main') state.id = '';
  wire(); redrawWatch(); draw(); drawPack();
  document.documentElement.classList.add('ready');
}
start().catch(error => {
  console.error(error);
  document.documentElement.classList.add('failed');
  $('#list').innerHTML = `<div class="empty"><p class="err">${esc(t('fail'))}</p><button type="button" class="btn">${esc(t('again'))}</button></div>`;
  $('#list .btn').onclick = () => location.reload();
});
