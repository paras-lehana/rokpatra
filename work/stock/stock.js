import { lang, translate, esc, day, toast, loadRegistry } from '../../ui/shell.js';
import { STATUS, statusHtml, statusWord } from '../../ui/status.js';
import { GROUP_NAMES, buildIndex, closest, eventStatus } from '../../app/engine.js';
import { PRINTED, translator, unitName } from '../../app/strings.js';
import { LIMITS } from '../lib/table_file.js';
import { ROLES, GROUPS, answerer, bodyRows, csv, differs, groupOf, isStop, orderBehind, readLine, stopsNow, twoAnswers } from './lines.js';
import { returnNote, stopSheet } from './print.js';
import { SAMPLE } from './sample.js';
import { ours } from '../orders/words.js';
import { WORDS } from './strings.js';

const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const L = lang(), t = translate(WORDS), te = (k, v) => esc(t(k, v)), num = x => x.toLocaleString('en-IN');
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s, glue = s => String(s ?? '').replace(/ /g, '\u00a0');
const now = new Date(), today = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(x => String(x).padStart(2, '0')).join('-');
const own = text => PRINTED[L]?.[text];
const app = translator(L);                                                   // questions and notes that the phone app has as well
const store = { get(k) { try { return JSON.parse(this.box(k).getItem(k)); } catch { return null; } }, set(k, v) { try { this.box(k).setItem(k, JSON.stringify(v)); return true; } catch { return false; } },
  drop(k) { try { this.box(k).removeItem(k); } catch { /* storage may be blocked */ } }, box: k => k === KEEP ? localStorage : sessionStorage };
const KEEP = 'rp-stock', TURN = 'rp-stock-turn';                              // kept on request; carried over a change of language and then removed
const PAGE = 50;

let reg = null, byId = null, idx = null, engine = null, worker = null;
let list = null;                                                               // { name, file, table, guess, order, opts, fix, rows, lines, answers, twins, sample }
const view = { group: 'all', find: '', sort: 'n', limit: {}, open: new Set(), sections: [] };

/* ---------- which part of the page is shown ---------- */
let busyTimer;
function show(part) {
  clearTimeout(busyTimer);
  for (const id of ['start', 'columns', 'busy', 'out']) $('#' + id).hidden = id !== part;
}
const busySoon = () => { clearTimeout(busyTimer); busyTimer = setTimeout(() => show('busy'), 150); };   // a short list never flashes the bar
const go = hash => { if (location.hash !== hash) history.pushState(null, '', hash || location.pathname); };
// #sample opens the sample once; taking it out of the address keeps the back button working.
const askedForSample = () => { const asked = location.hash === '#sample'; if (asked) history.replaceState(null, '', location.pathname); return asked; };
addEventListener('popstate', () => { if (location.hash === '#result' && list?.lines) show('out'); else if (askedForSample()) openSample(); else toStart(); });
function toStart() { stopWorker(); show('start'); $('#back').hidden = !list?.lines; drawKept(); }
function fail(code, where = '#file-err') {
  toStart();
  const e = $(where); e.textContent = t('e_' + code) === 'e_' + code ? t('e_broken') : t('e_' + code); e.hidden = false;
  e.scrollIntoView({ block: 'center' });
}

/* ---------- the worker ---------- */
async function send(message, on) {
  if (!reg) {
    try { reg = await loadRegistry(); } catch { return fail('registry', message.text ? '#lines-err' : '#file-err'); }
    byId = new Map(reg.entries.map(e => [e.id, e])); engine = answerer(reg, today);
  }
  if (!worker) { worker = new Worker(new URL('worker.js', import.meta.url), { type: 'module' }); message.registry = reg; }
  worker.onmessage = ({ data }) => data.type === 'error' ? (stopWorker(), fail(data.code)) : on(data);
  worker.onerror = () => { stopWorker(); fail('broken'); };
  worker.postMessage(message);
}
function stopWorker() { worker?.terminate(); worker = null; }

function readList({ file = null, text = null, name, sheet = null, sample = false }) {
  $('#file-err').hidden = $('#lines-err').hidden = true;
  if (file?.size > LIMITS.file) return fail('too_big');
  $('#busy-t').textContent = t('reading', { name }); $('#busy-n').textContent = ''; $('#bar').removeAttribute('value');
  busySoon();
  send({ type: 'read', file, text, sheet }, ({ table, guess, order }) => {
    list = { name, file, sample, table, guess, order, opts: { order: order === 'mdy' ? 'mdy' : 'dmy', species: '' }, fix: {} };
    if (guess.sure) return check();
    show('columns'); $('#columns').innerHTML = columnsHtml(true); $('#columns h2').focus();
  });
}

function check(from = 0) {
  const { table, guess, opts } = list, head = guess.heads[guess.map.indexOf('strength')] ?? '';
  const layout = { map: guess.map, heads: guess.heads, width: guess.width ?? Infinity, kind: table.kind };
  opts.unit = /\b(mg|mcg|g|iu)\b|%/i.exec(head)?.[0].toLowerCase() ?? '';
  if (!from) { list.rows = bodyRows(table.rows, guess); list.layout = layout; list.lines = []; list.answers = []; }
  $('#columns').textContent = '';
  const { rows, lines, answers } = list, pool = [];
  let stops = stopsNow(answers);
  const tell = () => { $('#busy-t').textContent = t('checking', { n: num(lines.length), m: num(rows.length) }); $('#busy-n').textContent = t('soFar', { n: num(stops) }); $('#bar').max = rows.length || 1; $('#bar').value = lines.length; };
  tell(); busySoon();
  send({ type: 'check', rows, layout, opts, today, from }, data => {
    if (data.type === 'done') return finish();
    pool.push(...data.fresh);
    for (const [line, a, b] of data.lines) { lines.push(line); answers.push({ a: pool[a], now: pool[b] }); stops += stopsNow(answers.slice(-1)); }
    tell();
  });
}
$('#halt').onclick = () => {
  stopWorker();
  if (list?.lines?.length) finish(); else toStart();
};
function finish() {
  if (Object.keys(list.fix).length) list.lines.forEach((line, i) => { if (list.fix[line.n]) answerLine(i); });
  Object.assign(view, { group: 'all', find: '', sort: 'n', limit: {}, open: new Set() });
  $('#find').value = ''; $('#sort').value = 'n';
  findTwins(); drawTop(true); arrange();
  show('out'); go('#result');
  scrollTo(0, 0); $('#top').focus({ preventScroll: true });
}

/* ---------- one line ---------- */
function answerLine(i) {
  list.lines[i] = readLine(list.rows[i], list.layout, list.opts, engine.ctx, list.fix[list.rows[i].n]);
  list.answers[i] = engine.answers(list.lines[i]);
}
const twinKey = line => line.query ? JSON.stringify(line.query) : `?${line.shown}`;
function findTwins() {
  list.twins = new Map();
  list.lines.forEach((line, i) => { const k = twinKey(line); if (!list.twins.has(k)) list.twins.set(k, []); list.twins.get(k).push(i); });
}
const noteOf = line => t('u_' + line.note, { names: (line.said ?? line.unknown).map(x => `"${x.slice(0, 80)}"`).join(', ') });
const namesOf = line => line.parts.length ? line.parts.map(p => cap(p.name) + (p.strength ? ` ${p.strength}` : '')).join(' + ') : line.shown;
const FORM_WORD = { tablet: 'fTablet', capsule: 'fCapsule', syrup: 'fLiquid', suspension: 'fLiquid', 'oral liquid': 'fLiquid', injection: 'fInjection', cream: 'fCream', ointment: 'fCream', drops: 'fDrops', kit: 'fKit' };
/** Item, form, animal and patient, because an order may stop a medicine for one of these only. */
function about(line) {
  const q = line.query ?? {}, f = list.fix[line.n] ?? {}, sr = q.release === 'modified' && q.form === 'tablet';
  const form = f.formText ?? (line.formRaw || (FORM_WORD[q.form] ? t(sr ? 'fTabletSR' : FORM_WORD[q.form]) : q.form && app.form(q.form))), age = f.ageText ?? line.ageRaw;
  return [line.product !== namesOf(line) && line.product, form, q.species === 'animal' && t('forAnimal'), age && t('patient', { n: age })].filter(Boolean).join(', ');
}
/** The answer that needs action first: a stop today is never behind an older, milder answer. */
const lead = ({ a, now }) => isStop(now) && !isStop(a) ? now : a;
const keyOf = a => a.key === 'unread' && a.group === 'ask' ? 'again' : a.key;             // every name is known, so "Name not known" would be wrong
const word = key => key === 'outside' ? t('w_outside') : key === 'again' ? t('g_ask') : statusWord(key, L);
const mark = key => key === 'outside' || key === 'again' ? `<span class="st${key === 'again' ? ' amber' : ''}">${STATUS[key === 'again' ? 'depends' : 'not_found'].icon}<span>${esc(word(key))}</span></span>` : statusHtml(key, L);
const orderName = e => `<span lang="en">${esc(glue(e.no))}</span>, ${esc(glue(day(e.date)))}`;

/** "Vitamin + antacid": names of groups, which stand for many medicines. The names on the pack are needed. */
const groupsOf = line => line.parts.filter(p => GROUP_NAMES.has(p.canon)).map(p => cap(p.name));
function say(line, a) {
  const e = byId.get(a.id), groups = groupsOf(line);
  if (groups.length) return [app('s_group', { drug: groups.join(', ') }), a.key === 'person' ? app('n_group', { no: glue(e.no), date: day(e.date) }) : ''].filter(Boolean).join(' ');
  if (a.key === 'unread') return noteOf(line);
  const names = e?.match === 'class' ? e.text : e?.ingredients.map(i => cap(i.name)).join(' + ');
  const text = t('y_' + a.key, { no: glue(a.order?.no), date: day(a.order?.date ?? reg.covers_until), since: day(a.since), names, n: num(reg.sources_count) });
  if (a.key === 'person' && a.decide && a.decide !== 'group') return app({ use: 's_use', form: 's_form', kind: 's_kind' }[a.decide], { no: glue(a.order.no), drug: names, form: app.form(e.form) });
  if (a.key === 'person' && /^Import only/.test(e.condition_text ?? '')) return app('s_importOnly', { no: glue(a.order.no), date: day(a.order.date), text: e.text.replace(/\.$/, '') });
  const more = { not_found: a.mentions && t('mentions', { n: num(a.mentions) }), restricted: a.misses.map(k => app('m_' + k)).join(' '), outside: app('notNamed') }[a.key];
  return more ? `${text} ${more}` : text;
}
const nearText = d => t('dif_' + d.kind, { yours: cap(d.yours), order: cap(d.order) });

/** Under the word of an answer: the order that gave it on that day, and what its condition says. A long condition is cut here; the opened line holds all of it. */
function behindHtml(a) {
  const { condition } = orderBehind(a, byId.get(a.id)), misses = (a.misses ?? []).map(k => app('m_' + k)).join(' '), ours = own(condition);
  return `${a.order ? `<p class="ref">${orderName(a.order)}</p>` : ''}${a.key === 'similar' ? `<p class="ref">${esc(nearText(a.near[0].difference))}</p>` : ''}${a.key === 'restricted' ? `${misses ? `<p class="ref">${esc(misses)}</p>` : ''}${condition ? `<p class="ref terms"><b>${te('condition')}:</b> <span${ours ? '' : ' lang="en"'}>${esc(ours ?? condition)}</span></p>` : ''}` : ''}`;
}
function rowHtml(i) {
  const line = list.lines[i], ans = list.answers[i], main = lead(ans), e = byId.get(main.id), open = view.open.has(i), names = namesOf(line);
  const facts = [['batch', line.batch], ['qty', line.qty], ['bill', [line.bill, line.date ? day(line.date) : line.dateRaw].filter(Boolean).join(', ')], ['from', line.supplier]].filter(x => x[1]);
  const two = line.date && twoAnswers(ans);
  return `<li class="line g-${groupOf(ans)}${open ? ' is-open' : ''}" data-i="${i}">
    <div class="line-top">
      <div class="line-name"><span class="line-n num">${te('row', { n: line.n })}</span>
        <button type="button" class="line-go" aria-expanded="${open}" data-open><span${line.query ? ' lang="en"' : ''}>${esc(names || t('noName'))}</span></button>
        <span class="line-p">${esc(about(line))}</span></div>
      <dl class="line-f">${facts.map(([k, v]) => `<div><dt>${te(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
      <div class="line-a">${two ? `<div class="then"><p><span class="when">${te('on', { date: day(line.date) })}</span> ${mark(keyOf(ans.a))}</p>${behindHtml(ans.a)}</div><div><p><span class="when">${te('today')}</span> ${mark(keyOf(ans.now))}</p>${behindHtml(ans.now)}</div>` : `<p>${mark(keyOf(main))}</p>${behindHtml(main)}`}</div>
      <svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9.500 6 6 6-6"/></svg>
    </div>
    ${line.dateNote ? `<p class="line-w">${te('d_' + line.dateNote, { raw: line.dateRaw.slice(0, 40), date: line.dateRaw.slice(0, 40) })}</p>` : ''}
    ${line.said && !(open && main.key === 'unread') ? `<p class="line-w">${esc(noteOf(line))}</p>` : ''}${fixHtml(line)}${askHtml(i)}${open ? moreHtml(i) : ''}</li>`;
}
function fixHtml(line) {
  const f = list.fix[line.n];
  if (!f) return '';
  const what = [f.text, ...Object.entries(f.strength ?? {}).map(([k, v]) => `${cap(k)} ${v}`), f.formText, f.species && t(f.species === 'animal' ? 'animal' : 'person'), f.animalText, f.ageText].filter(Boolean).join(', ');
  return `<p class="line-w">${te('yours', { what })} <button type="button" class="link" data-undo>${te('undo')}</button></p>`;
}

/* the question in the row: what the pack says first, who takes it last */
const UNITS = ['mg', 'mcg', 'g', 'ml', '%', 'iu', 'units'];
const picks = options => `<div class="chips">${options.map(([label, set]) => `<button type="button" class="chip" data-set="${esc(JSON.stringify(set))}">${esc(label)}</button>`).join('')}</div>`;
function askHtml(i) {
  const line = list.lines[i], { a, now } = list.answers[i], q = [a, now].find(x => x.key === 'depends');
  if (a.key === 'unread' || groupsOf(line).length) return `<div class="ask">${typeHtml(i, '')}</div>`;
  if (!q) return '';
  const ask = ['species', 'strength', 'form', 'age'].find(k => q.ask.includes(k));
  let title = t({ species: 'qSpecies', strength: 'qStrength', form: 'qForm', age: 'qAge' }[ask]), body = '';
  if (ask === 'species' && line.query.species === 'animal') {                 // the order names animals that give food
    title = app('qFood'); body = picks([['foodYes', 'food'], ['foodNo', 'other']].map(([k, animal]) => [app(k), { animal, animalText: app(k) }]));
  } else if (ask === 'species') body = picks([[t('person'), { species: 'human' }], [t('animal'), { species: 'animal' }]]);
  if (ask === 'form') {
    const [text, choices, unsure] = app.formAsk(q.forms, line.query), said = list.fix[line.n]?.formText;
    title = text; body = picks(choices.map(([label, set]) => [label, { ...set, formText: set.form ? label : [said, label].filter(Boolean).join(', ') }])) + (unsure ? `<p>${esc(app('formElse'))}</p>` : '');
  }
  if (ask === 'age') {
    const edges = [0, ...q.ages], label = (x, j) => j === 0 ? t('below', { n: edges[1] }) : j === edges.length - 1 ? t('from_age', { n: x }) : t('between', { a: x, b: edges[j + 1] - 1 });
    body = picks(edges.map((x, j) => [label(x, j), { age: x, ageText: label(x, j) }]));
  }
  if (ask === 'strength') {
    const names = q.lacks.length ? q.lacks : q.needs;
    body = `<form data-strength novalidate>${names.map((n, j) => `<div class="dose"><label for="d${i}-${j}">${esc(cap(n))}</label><span><input class="in" id="d${i}-${j}" name="${esc(n)}" type="number" inputmode="decimal" min="0" step="any" autocomplete="off"><select class="in" name="unit" aria-label="${te('unitOf', { name: cap(n) })}">${[...new Set([q.units[n] ?? 'mg', ...UNITS])].map(u => `<option>${esc(unitName(u))}</option>`).join('')}</select></span></div>`).join('')}<button class="btn">${te('check')}</button><p class="err" role="alert" hidden></p></form>`;
  }
  return `<div class="ask"><p class="ask-q">${esc(title)}</p>${body}${sameHtml(i)}</div>`;
}
const sameHtml = i => { const n = list.twins.get(twinKey(list.lines[i]))?.length ?? 1; return n > 1 ? `<label class="same"><input type="checkbox" data-same>${te('sameAll', { n: num(n) })}</label>` : ''; };
function typeHtml(i, value) {
  const line = list.lines[i], known = line.unknown.filter(x => x !== line.product && x.length < 60);
  return `<form class="type" data-type novalidate><label for="t${i}">${te('ingredients')}</label><div class="type-in"><input class="in" id="t${i}" name="text" value="${esc(value || (line.note === 'cells' ? [line.shown, ...line.said].join(' + ') : known.length || line.said ? line.shown : ''))}" lang="en" maxlength="600" autocomplete="off" autocapitalize="off" spellcheck="false"><button class="btn">${te('check')}</button></div>
    <div class="hint">${known.length ? hintHtml(known) : ''}</div><p class="err" role="alert" hidden></p>${line.query && !groupsOf(line).length ? '' : sameHtml(i)}</form>`;
}
const near = new Map(), LOOKED_UP = 3;           // names of one line that get close ones, so that a cell full of nonsense costs nothing
function hintHtml(names) {
  idx ??= buildIndex(reg);
  const cut = names.length > LOOKED_UP ? `<p>${te('nearCut', { n: num(LOOKED_UP), m: num(names.length) })}</p>` : '';
  const out = names.slice(0, LOOKED_UP).flatMap(n => { if (!near.has(n)) near.set(n, closest(n, idx)); return near.get(n).map(to => [n, to]); });
  return out.length ? `<div class="chips">${out.map(([from, to]) => `<button type="button" class="chip" data-swap="${esc(JSON.stringify([from, to]))}">${te('use', { name: cap(to) })}</button>`).join('')}</div>${cut}` : cut;
}

/* the opened line */
function moreHtml(i) {
  const line = list.lines[i], { a, now } = list.answers[i], both = line.date && twoAnswers(list.answers[i]);
  const others = a.others ?? [];
  return `<div class="more">${both ? `<h3>${te('on', { date: day(line.date) })}</h3>` : ''}${answerHtml(line, a)}${both ? `<h3>${te('today')}</h3>${answerHtml(line, now)}` : ''}
    ${others.length ? `<details class="others"><summary>${te('others', { n: num(others.length + a.more) })}</summary><ul>${others.map(id => { const e = byId.get(id); return `<li><a href="${orderUrl(id)}" target="_blank" rel="noopener">${orderName(e)}<span class="vh"> ${te('tab')}</span></a> <span lang="en">${esc(e.text)}</span></li>`; }).join('')}</ul></details>` : ''}
    ${a.key !== 'unread' && !groupsOf(line).length ? typeHtml(i, namesOf(line)) : ''}</div>`;
}
/** The chain is quoted in English; other languages get our word for the step above it. */
const stepWord = what => L === 'en' ? '' : `<p><b>${esc(/^Ban restored/.test(what) ? t('restored') : eventStatus(what) ? word(eventStatus(what)) : t('noted'))}</b></p>`;
const orderUrl = id => `../orders/#${encodeURIComponent(id)}`;
function answerHtml(line, a) {
  const e = byId.get(a.id), url = /^https:\/\//.test(e?.proof?.url ?? '') ? e.proof.url : null;
  const must = ['restricted', 'depends'].includes(a.key) && e?.condition_text;
  return `<p class="say">${esc(say(line, a))}${a.key === 'similar' ? ` ${esc(nearText(a.near[0].difference))}` : ''}</p>
    ${must ? `<div class="must"><h4>${te('condition')}</h4>${own(must) ? `<p>${esc(own(must))}</p>` : ''}<p lang="en">${esc(must)}</p></div>` : ''}
    ${e ? `<div class="more-cols"><div><div class="quote gaz"><blockquote lang="en">${esc(e.text)}</blockquote><p class="cite">${te('printed')}: ${orderName(e)}${e.proof?.page ? `, ${te('page', { n: e.proof.page })}` : ''}</p></div>
      <div class="acts"><a class="btn" href="${orderUrl(e.id)}" target="_blank" rel="noopener">${te('openOrder')}<span class="vh"> ${te('tab')}</span></a>${url ? `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${te('openFile')}<span class="vh"> ${te('tab')}</span></a>` : ''}</div></div>
      <div><h4>${te('chain')}</h4><ol class="chain">${e.chain.map(c => `<li class="${c.status === 'review' ? 'open' : ''}"><time datetime="${esc(c.date)}">${esc(day(c.date))}</time>${stepWord(c.what)}${(s => `<p lang="${s.lang}">${esc(s.text)}</p>`)(ours(c.what, L))}${c.status === 'review' ? `<p class="src">${te('review')}</p>` : ''}</li>`).join('')}</ol></div></div>` : ''}`;
}

/* ---------- the result, from the top down ---------- */
const counts = () => { const c = Object.fromEntries(GROUPS.map(g => [g, 0])); c.changed = 0; list.answers.forEach((x, i) => { c[groupOf(x)]++; if (list.lines[i].date && differs(x)) c.changed++; }); return c; };
const plural = (k, n) => n === 1 ? t(k + '1') : t(k + 'N', { n: num(n) });
const stoppedToday = () => list.lines.map((line, i) => ({ line, now: list.answers[i].now, names: namesOf(line), about: about(line) })).filter(x => isStop(x.now));
function drawTop(landed = false) {
  const { lines, answers, rows, table, guess } = list, c = counts(), n = stopsNow(answers), bills = lines.some(l => l.date), covers = day(reg.covers_until);
  const before = answers.filter(x => isStop(x.now) && !isStop(x.a)).length, after = answers.filter(x => isStop(x.a) && !isStop(x.now)).length;
  const left = table.rows.length - (guess.head + 1) - rows.length;
  const notes = [n ? '' : t('zero', { date: covers }), t(bills ? 'checkedBills' : 'checked', { n: num(lines.length), today: day(today) }), n ? t('dataUpTo', { date: covers }) : '', before && plural('before', before), after && plural('after', after), left > 0 && plural('left', left)].filter(Boolean);
  $('#top').innerHTML = `<div class="src"><p><b>${esc(list.name)}</b></p><button type="button" class="btn" data-another>${te('another')}</button></div>
    <div class="verdict"><h1><span class="oct${n ? '' : ' none'}${landed ? ' landed' : ''} num">${num(n)}</span> <span>${te(n === 1 ? 'stop1' : n ? 'stopN' : 'stop0')}</span></h1><p>${notes.map(esc).join(' ')}</p></div>
    ${lines.length < rows.length ? `<p class="part"><b>${te('stopped', { n: num(lines.length), m: num(rows.length) })}</b> <button type="button" class="btn" data-rest>${te('goOn')}</button></p>` : ''}
    <div class="acts">${n ? `<button type="button" class="btn main" data-print="stop">${te('printStop', { n: num(n) })}</button><button type="button" class="btn" data-print="return">${te('printReturn', { n: num(n) })}</button>` : ''}
      <button type="button" class="btn" data-csv>${te('saveCsv')}</button><button type="button" class="btn" data-keep>${te(list.kept ? 'keptDrop' : 'keep')}</button></div>
    <details class="panel read" id="read"><summary>${te('mapTitle')}</summary>${columnsHtml(false)}</details>`;
  drawGroups(c);
}
const ICONS = { stop: 'prohibited', then: 'prohibited', cond: 'restricted', ask: 'depends', near: 'similar', person: 'person', lifted: 'allowed_again', outside: 'not_found', unread: 'unread', none: 'not_found' };
function drawGroups(c = counts()) {
  const button = (g, n, icon = '', tone = '') => `<button type="button" class="grp ${tone}" data-group="${g}" aria-pressed="${view.group === g}">${icon}<span>${te(g === 'all' || g === 'changed' ? g : 'g_' + g)}</span><b class="num">${num(n)}</b></button>`;
  $('#groups').innerHTML = button('all', list.lines.length) + GROUPS.filter(g => c[g] || view.group === g).map(g => button(g, c[g], STATUS[ICONS[g]].icon, STATUS[ICONS[g]].tone)).join('') + (c.changed ? button('changed', c.changed) : '');
}

const hay = i => { const l = list.lines[i], { a, now } = list.answers[i]; return `${namesOf(l)} ${l.product} ${l.batch} ${l.bill} ${l.supplier} ${a.id ?? ''} ${now.id ?? ''} ${l.n}`.toLowerCase(); };
function arrange() {
  const text = view.find.trim().toLowerCase(), by = new Map(GROUPS.map(g => [g, []]));
  list.lines.forEach((line, i) => {
    const ans = list.answers[i], g = groupOf(ans);
    if (view.group !== 'all' && view.group !== g && !(view.group === 'changed' && line.date && differs(ans))) return;
    if (!text || hay(i).includes(text)) by.get(g).push(i);
  });
  const field = { name: i => namesOf(list.lines[i]), batch: i => list.lines[i].batch, date: i => list.lines[i].date ?? '', supplier: i => list.lines[i].supplier }[view.sort];
  if (field) {
    const keys = new Map(), order = new Intl.Collator(L === 'hi' ? 'hi' : 'en', { numeric: true, sensitivity: 'base' });
    for (const ids of by.values()) { for (const i of ids) keys.set(i, field(i)); ids.sort((a, b) => !keys.get(a) - !keys.get(b) || order.compare(keys.get(a), keys.get(b)) || a - b); }
  }
  view.sections = [...by].filter(([, ids]) => ids.length);
  drawList();
}
function drawList() {
  const single = view.group !== 'all', covers = day(reg.covers_until);
  $('#list').innerHTML = view.sections.map(([g, ids]) => {
    const limit = view.limit[g] ?? (single || g === 'stop' ? PAGE : 10), rest = ids.length - limit;
    const bulk = g === 'ask' && !list.opts.species ? ids.filter(i => list.lines[i].query?.species === null && list.answers[i].a.ask?.includes('species')).length : 0;
    return `<section class="group"><header class="group-h"><h2>${te('g_' + g)} <span class="num">${num(ids.length)}</span></h2>${['then', 'none', 'lifted', 'outside', 'unread'].includes(g) ? `<p>${te('n_' + g, { date: covers })}</p>` : ''}</header>
      ${bulk > 1 ? `<div class="bulk"><p>${te('bulk', { n: num(bulk) })}</p><div class="chips"><button type="button" class="chip" data-all="human">${te('allHuman')}</button><button type="button" class="chip" data-all="animal">${te('allAnimal')}</button></div></div>` : ''}
      <ol class="lines">${ids.slice(0, limit).map(rowHtml).join('')}</ol>${rest > 0 ? `<button type="button" class="btn wide" data-more="${g}">${te('more', { n: num(Math.min(rest, 100)) })}</button>` : ''}</section>`;
  }).join('') || `<div class="empty panel"><p>${te('noHit', { q: view.find.trim() })}</p></div>`;
}
/** A changed line stays where it is, so the person sees the new answer; the counts above follow at once. */
function redraw(i) {
  const old = $(`.line[data-i="${i}"]`);
  if (!old) return;
  const box = document.createElement('template');
  box.innerHTML = rowHtml(i);
  const row = box.content.firstElementChild, home = view.sections.find(([, ids]) => ids.includes(i))?.[0], g = groupOf(list.answers[i]);
  if (home !== g) row.querySelector('.line-top').insertAdjacentHTML('afterend', `<p class="line-w moved">${te('moved', { group: t('g_' + g) })}</p>`);
  old.replaceWith(row);
  return row;
}
function settle(i, patch, all) {
  const ids = all ? list.twins.get(twinKey(list.lines[i])) : [i];
  for (const j of ids) {
    const n = list.lines[j].n, f = list.fix[n] ?? {};
    list.fix[n] = { ...f, ...patch, strength: patch.text ? undefined : { ...f.strength, ...patch.strength } };
    answerLine(j);
  }
  after(i, ids);
}
function after(i, ids) {
  findTwins(); drawTop(); ids.forEach(redraw);
  if (list.kept) store.set(KEEP, pack());
  const main = lead(list.answers[i]);
  $(`.line[data-i="${i}"] .line-go`)?.focus({ preventScroll: true });
  toast(t('nowIs', { n: list.lines[i].n, word: word(keyOf(main)) }));
}

/* ---------- columns ---------- */
function columnsHtml(step) {
  const { table, guess, opts, order } = list, { heads, map, head } = guess, body = table.rows.slice(head + 1);
  const examples = c => [...new Set(body.slice(0, 40).map(r => r.cells[c]).filter(Boolean))].slice(0, 2).map(x => x.length > 48 ? x.slice(0, 48) + '…' : x).join(' · ');
  const select = (name, label, options, value) => `<div class="f"><label for="o-${name}">${esc(label)}</label><select class="in" id="o-${name}" name="${name}">${options.map(([v, text]) => `<option value="${esc(v)}"${v === value ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select></div>`;
  return `<form id="map" novalidate>${step ? `<h2 tabindex="-1">${te('mapAsk')}</h2>` : ''}<p class="err" role="alert" hidden></p>
    ${head > 0 ? `<p class="small">${te('headAt', { n: table.rows[head].n })}</p>` : head < 0 && heads.length > 1 ? `<p class="small">${te('headNone')}</p>` : ''}
    <ul class="maps">${heads.map((h, c) => `<li><label for="c${c}">${esc(h || t('column', { n: c + 1 }))}</label><span class="eg">${esc(examples(c))}</span><select class="in" id="c${c}" data-col="${c}">${['', ...ROLES].map(r => `<option value="${r}"${(map[c] ?? '') === r ? ' selected' : ''}>${te('r_' + r)}</option>`).join('')}</select></li>`).join('')}</ul>
    <div class="m-opts">${table.sheets.length > 1 && list.file ? select('sheet', t('sheet'), table.sheets.map(s => [s, s]), table.sheet) : ''}
      ${select('species', t('whoList'), [['', t('whoNone')], ['human', t('whoHuman')], ['animal', t('whoAnimal')]], opts.species)}
      ${order === 'unsure' ? select('order', t('dateList'), [['dmy', t('dmy')], ['mdy', t('mdy')]], opts.order) : ''}</div>
    <button class="btn main">${te(step ? 'mapGo' : 'mapAgain')}</button></form>`;
}
document.addEventListener('change', e => {
  if (e.target.matches('#map [data-col]')) {                                   // one column for each thing; only the ingredients may sit in several
    const { value } = e.target;
    if (value && value !== 'text') for (const s of $$('#map [data-col]')) if (s !== e.target && s.value === value) s.value = '';
  }
  if (e.target.id === 'o-sheet') readList({ file: list.file, name: list.name, sheet: e.target.value });
});
document.addEventListener('submit', e => {
  e.preventDefault();
  const form = e.target;
  if (form.id === 'map') {
    const map = $$('[data-col]', form).map(s => s.value || null), err = $('.err', form);
    if (!map.includes('text') && !map.includes('product')) { err.textContent = t('mapNeed'); err.hidden = false; $('[data-col]', form).focus(); return; }
    list.guess = { ...list.guess, map };
    list.opts = { ...list.opts, species: form.elements.species.value, order: form.elements.order?.value ?? list.opts.order };
    return check();
  }
  const row = form.closest('.line'), i = row && Number(row.dataset.i), all = Boolean($('[data-same]', form.closest('.ask') ?? form)?.checked);
  if (form.matches('[data-strength]')) {
    const boxes = $$('input[type=number]', form), empty = boxes.find(b => !(Number(b.value) > 0)), units = $$('select', form);
    if (empty) return wrong(form, empty, t('needStrength', { name: cap(empty.name) }));
    settle(i, { strength: Object.fromEntries(boxes.map((b, j) => [b.name, `${Number(b.value)} ${units[j].value}`])) }, all);
  }
  if (form.matches('[data-type]')) {
    const box = form.elements.text, text = box.value.trim(), trial = text && readLine(list.rows[i], list.layout, list.opts, engine.ctx, { text });
    if (!text || trial.note) { if (text) $('.hint', form).innerHTML = hintHtml(trial.unknown); return wrong(form, box, text && trial.note === 'names' ? t('stillNo', { names: trial.unknown.map(x => `"${x}"`).join(', ') }) : text ? noteOf(trial) : t('n_unread')); }
    settle(i, { text }, all);
  }
});
function wrong(form, field, text) {
  const err = $('.err', form); err.textContent = text; err.hidden = false;
  field.setAttribute('aria-invalid', 'true'); field.focus();
}

/* ---------- clicks ---------- */
$('#out').addEventListener('click', e => {
  const b = e.target.closest('button'), row = e.target.closest('.line'), i = row && Number(row.dataset.i);
  if (!b) return;
  const d = b.dataset;
  if ('open' in d) { view.open.has(i) ? view.open.delete(i) : view.open.add(i); redraw(i)?.querySelector('.line-go').focus({ preventScroll: true }); }
  else if (d.set) settle(i, JSON.parse(d.set), Boolean($('[data-same]', row)?.checked));
  else if (d.swap) { const [from, to] = JSON.parse(d.swap), form = b.closest('form'), box = form.elements.text; box.value = (box.value || list.lines[i].shown).split(from).join(to); form.requestSubmit(); }
  else if ('undo' in d) { delete list.fix[list.lines[i].n]; answerLine(i); after(i, [i]); }
  else if (d.group) { view.group = d.group; view.limit = {}; drawGroups(); arrange(); $(`[data-group="${d.group}"]`).focus({ preventScroll: true }); const top = $('#list').getBoundingClientRect().top; if (top < 0) $('#list').scrollIntoView(); }
  else if (d.more) { const at = view.limit[d.more] ?? b.previousElementSibling.children.length; view.limit[d.more] = at + 100; drawList(); $$(`.line.g-${d.more} .line-go`)[at]?.focus({ preventScroll: true }); }
  else if (d.all) { list.opts.species = d.all; check(); }
  else if (d.print) print(d.print);
  else if ('csv' in d) saveCsv();
  else if ('keep' in d) keep();
  else if ('rest' in d) check(list.lines.length);
  else if ('another' in d) { go(''); toStart(); scrollTo(0, 0); $('#lines').focus({ preventScroll: true }); }
});
let findTimer;
$('#find').oninput = e => { clearTimeout(findTimer); findTimer = setTimeout(() => { view.find = e.target.value; view.limit = {}; arrange(); }, 150); };
$('#sort').innerHTML = ['n', 'name', 'batch', 'date', 'supplier'].map(k => `<option value="${k}">${te('s_' + k)}</option>`).join('');
$('#sort').onchange = e => { view.sort = e.target.value; arrange(); };

/* ---------- what leaves the page: two sheets and a CSV ---------- */
const partial = () => list.lines.length < list.rows.length ? { n: num(list.lines.length), m: num(list.rows.length) } : null;
function print(kind) {
  const h = { t, esc, day: d => glue(day(d)), entry: id => byId.get(id), word, lang: L, today, covers: reg.covers_until, sample: list.sample, part: partial() }, title = document.title;
  $('#sheet').innerHTML = kind === 'stop' ? stopSheet(stoppedToday(), h) : returnNote(stoppedToday(), h);
  document.title = `${t(kind === 'stop' ? 'p_stopTitle' : 'p_returnTitle')} ${today}`;                 // becomes the name of the PDF
  document.body.classList.add('printing');
  addEventListener('afterprint', () => { document.title = title; document.body.classList.remove('printing'); }, { once: true });
  window.print();
}
function saveCsv() {
  const head = ['p_no', 'r_product', 'c_read', 'r_form', 'batch', 'qty', 'r_bill', 'r_date', 'r_supplier', 'c_for', 'c_answer', 'c_no', 'c_date', 'c_since', 'c_text', 'c_cond', 'c_page', 'c_link', 'c_today', 'n_no', 'n_date', 'n_since', 'n_cond', 'c_open', 'c_typed', 'c_data'].map(k => t(k));
  const rows = list.rows.map((r, i) => {
    const l = list.lines[i];
    if (!l) return [r.n, '', r.cells.filter(Boolean).join(' '), '', '', '', '', '', '', '', t('c_not'), ...Array(14).fill(''), reg.covers_until];
    const ans = list.answers[i], a = ans.a, then = orderBehind(a, byId.get(a.id)), now = orderBehind(ans.now, byId.get(ans.now.id)), f = list.fix[l.n], asks = [a, ans.now].find(x => x.key === 'depends');
    const open = asks && a.key !== 'unread' ? asks.ask.map(k => k === 'species' && l.query.species === 'animal' ? app('qFood') : t({ species: 'qSpecies', strength: 'qStrength', form: 'qForm', age: 'qAge' }[k])).join(' ') : a.key === 'unread' || groupsOf(l).length ? say(l, a) : a.key === 'restricted' ? a.misses.map(k => app('m_' + k)).join(' ') : '';
    return [l.n, l.product, namesOf(l), l.query?.form ?? '', l.batch, l.qty, l.bill, l.date ?? l.dateRaw, l.supplier, l.date ?? today, word(keyOf(a)), then.no, then.date, then.since, then.text, then.condition, then.page, then.url,
      word(keyOf(ans.now)), now.no, now.date, now.since, now.condition, open, f ? [f.text, ...Object.entries(f.strength ?? {}).map(x => x.join(' ')), f.formText, f.species, f.animalText, f.ageText].filter(Boolean).join(', ') : '', reg.covers_until];
  });
  const url = URL.createObjectURL(new Blob([csv([head, ...rows])], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a');
  a.href = url; a.download = `${t('fileStem')}-${today}.csv`; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/* ---------- keeping the list, only when asked ---------- */
const pack = () => ({ name: list.name, sample: list.sample, table: list.table, guess: list.guess, order: list.order, opts: list.opts, fix: list.fix, kept: list.kept ?? null });
function restore(saved) {
  if (!Array.isArray(saved?.table?.rows) || !Array.isArray(saved.guess?.map)) return false;
  list = { ...saved, name: saved.sample ? t('sampleName') : saved.name, file: null };
  check();
  return true;
}
function keep() {
  if (list.kept) { list.kept = null; store.drop(KEEP); toast(t('removed')); return drawTop(); }
  list.kept = today;
  if (store.set(KEEP, pack())) toast(t('keptNow')); else { list.kept = null; store.drop(KEEP); toast(t('keepBig')); }
  drawTop(); $('[data-keep]').focus();
}
function drawKept() {
  const k = store.get(KEEP), box = $('#kept');
  box.hidden = !k?.table;
  if (k?.table) box.innerHTML = `<div><h2>${te('keptTitle')}</h2><p>${te('keptText', { name: k.name, n: num(k.table.rows.length - (k.guess.head + 1)), date: day(k.kept) })}</p></div><div class="acts"><button type="button" class="btn main" id="kept-open">${te('keptOpen')}</button><button type="button" class="btn" id="kept-drop">${te('keptDrop')}</button></div>`;
}
$('#kept').onclick = e => {
  if (e.target.id === 'kept-open' && !restore(store.get(KEEP))) { store.drop(KEEP); drawKept(); }
  if (e.target.id === 'kept-drop') { store.drop(KEEP); if (list) { list.kept = null; if (list.lines) drawTop(); } drawKept(); toast(t('removed')); $('#lines').focus(); }
};
// The language button loads the page again. The open list goes along for that one load and is then removed.
document.addEventListener('click', e => { if (e.target.closest('[data-lang]') && list?.lines && !$('#out').hidden) store.set(TURN, pack()); }, true);

/* ---------- the start ---------- */
$('#paste').onsubmit = e => {
  const text = $('#lines').value, err = $('#lines-err');
  err.hidden = Boolean(text.trim());
  if (!text.trim()) { err.textContent = t('needLines'); $('#lines').focus(); return; }
  readList({ text, name: t('pasted') });
};
$('#file').onchange = e => { const [file] = e.target.files; e.target.value = ''; if (file) readList({ file, name: file.name }); };
const openSample = () => readList({ text: SAMPLE, name: t('sampleName'), sample: true });
$('#sample').onclick = openSample;
$('#back').onclick = () => { go('#result'); drawTop(); show('out'); };
let over = 0;
const dragging = e => [...(e.dataTransfer?.types ?? [])].includes('Files');
addEventListener('dragenter', e => { if (dragging(e)) { over++; document.body.classList.add('dropping'); } });
addEventListener('dragleave', e => { if (dragging(e) && --over <= 0) { over = 0; document.body.classList.remove('dropping'); } });
addEventListener('dragover', e => { if (dragging(e)) e.preventDefault(); });
addEventListener('drop', e => {
  if (!dragging(e)) return;
  e.preventDefault(); over = 0; document.body.classList.remove('dropping');
  const [file] = e.dataTransfer.files;
  if (file) readList({ file, name: file.name });
});

document.title = `${t('title')} | RokPatra`;
$('#start').inert = false;
$('#stuck').remove();
$('#kinds').textContent = t('fileKinds', { n: num(LIMITS.rows) });
const turned = store.get(TURN);
store.drop(TURN);
if (!(turned && restore(turned))) { if (askedForSample()) openSample(); else { if (location.hash) history.replaceState(null, '', location.pathname); drawKept(); } }
