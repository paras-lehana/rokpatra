import { ACTIVE, check, parseCombo, parseQuery, parseStrength, canonical, buildIndex, suggest, closest, plainPack, eventStatus, namesVitamin, respelt, FORMS, GROUP_NAMES } from './engine.js';
import { LANGS, PRINTED, loadLang, translator, unitName } from './strings.js';
import { SAMPLES } from './samples.js';
import { amounts } from './amounts.js';
import { ours } from './history.js';
import { native } from './native.js';
import { packBox } from './packbox.js';
import { leaveReader, showReader } from './reader.js';
import { findRooms, findServer } from './server.js';
import { readAloud, stopReading } from './speak.js';
import { canSpeak, voiceBox } from './voicebox.js';
import { drawNews, listed, showWatch, watch } from './watch.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const link = u => /^https:\/\//.test(u || '') ? esc(u) : null;
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage may be blocked */ } } };

let lang = LANGS[store.get('rp-lang')] ? store.get('rp-lang') : /^hi\b/i.test(navigator.language) ? 'hi' : 'en';      // the language of the phone, until a person chooses one
let t = translator(lang);
/** A line for the page. One that a draft language does not have yet is English and marked as English. told() takes a line that is already made. */
const told = line => t.english.has(line) ? `<span lang="en">${esc(line)}</span>` : esc(line);
const say = (key, vars) => told(t(key, vars));
let reg = null, idx = null, waiting = 'loading', assets = { proofs: {}, audio: [], shell: [] };
const PACK = { form: null, release: null, coat: null, animal: null };      // what the pack or the person said besides names, strengths and age
const state = { items: [], who: 'any', age: '', ...PACK };

/* ---------- small helpers ---------- */
const ICON = {
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 1h9L23 7.500v9L16.500 23h-9L1 16.500v-9z"/><path class="k" d="M6 10.300h12v3.400H6z"/></svg>',
  half: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .8 23.200 12 12 23.200.8 12z"/><path class="k" d="M10.500 6h3v7.500h-3zM10.500 15.200h3v3h-3z"/></svg>',
  none: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22m0 3.400a7.600 7.600 0 1 1 0 15.200 7.600 7.600 0 0 1 0-15.200"/></svg>',
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>',
  eye: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/></svg>',
  sound: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11"/></svg>',
};
const day = iso => {
  if (!iso) return '';
  const d = new Date(iso + 'T12:00:00Z');
  if (Number.isNaN(+d)) return iso;
  try { return new Intl.DateTimeFormat(`${lang}-IN-u-nu-latn-ca-gregory`, { day: 'numeric', month: lang === 'en' ? 'short' : 'long', year: 'numeric', timeZone: 'UTC' }).format(d).replace(/ /g, '\u00a0'); } catch { return iso; }
};
const num = no => String(no || '').replace(/ /g, '\u00a0');          // "S.O. 4471(E)" must not break over two lines
/** English text from the registry, with its dates the way people write them. */
const inEnglish = s => String(s ?? '').replace(/\b\d{4}-\d\d-\d\d\b/g, d => new Date(d + 'T12:00:00Z').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }));
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;
const strengthText = s => {
  if (!s) return '';
  if (Array.isArray(s) && s.every(x => x.value === s[0].value && x.unit === s[0].unit)) return strengthText(s[0]);   // 15mg/ 15mg/ 15mg
  if (Array.isArray(s)) { const u = new Set(s.map(x => x.unit)); return u.size === 1 ? `${s.map(x => x.value).join(' / ')} ${unitName(s[0].unit)}` : s.map(strengthText).join(' / '); }
  const n = `${s.value} ${unitName(s.unit)}`;
  return s.op === '>' ? t('above', { n }) : s.op === '<' ? t('below', { n }) : n;
};
/** An amount as it was typed. "above 100 mg" is said in the language of the page. */
const asTyped = s => { const p = parseStrength(s); return p?.op && p.op !== '=' ? strengthText(p) : s; };
const comboText = items => items.map(i => cap(i.shown || i.name) + (i.strength ? ' ' + (typeof i.strength === 'string' ? asTyped(i.strength) : strengthText(i.strength)) : '')).join(' + ');
const drugOf = e => e.match !== 'class' && e.ingredients?.length ? e.ingredients.map(i => cap(i.name) + (i.strength ? ' ' + strengthText(i.strength) : '')).join(' + ') : e.text;

const namesOf = e => e.match === 'class' ? e.text : e.ingredients.map(i => cap(i.name)).join(' + ');
const own = text => PRINTED[lang]?.[text];                            // our words for a printed form or condition, if we have them
const formWord = f => cap(t.form(f));
const scoped = (name, e) => t.scope(e) ? `${name} (${t.scope(e)})` : name;
const importOnly = e => /^Import only/.test(e?.condition_text || '');   // the order stops the import and nothing else
const orderKey = (kind, e) => 'o_' + (kind === 'prohibited' && importOnly(e) ? 'import' : kind);

/* The form of the pack changes the answer, so it always stands beside the names: one that was typed for an earlier pack must not stay in the check unseen. */
const FORM_WORD = { tablet: 'fTablet', capsule: 'fCapsule', syrup: 'fLiquid', suspension: 'fLiquid', 'oral liquid': 'fLiquid', injection: 'fInjection', cream: 'fOnlyCream', ointment: 'fOintment', spray: 'fSpray', drops: 'fDrops', kit: 'fKit',
  'dispersible tablet': 'fDispersible', 'plain tablet': 'fNotDispersible' };
function formText({ form, release, coat }) {
  const sr = form === 'tablet' && release === 'modified';
  return [sr ? t('fTabletSR') : form && (FORM_WORD[form] ? t(FORM_WORD[form]) : formWord(form)), sr ? '' : release === 'modified' ? 'SR / ER' : release && !form ? 'IR' : '', coat && t(coat === 'enteric' ? 'coatYes' : 'coatNo')].filter(Boolean).join(', ');
}

/* ---------- language ---------- */
function applyLang() {
  document.documentElement.lang = lang;
  t = translator(lang);
  for (const el of $$('[data-t]')) { el.textContent = t(el.dataset.t); if (t.own(el.dataset.t)) el.removeAttribute('lang'); else el.lang = 'en'; }
  for (const el of $$('[data-t-label]')) el.setAttribute('aria-label', t(el.dataset.tLabel));
  const draft = $('#draft');
  draft.hidden = !LANGS[lang].draft;
  draft.innerHTML = LANGS[lang].draft ? `${say('draft')}${t.gaps ? ' ' + say('draftGap') : ''}` : '';
  drawSamples(); drawStrip(); drawFresh(); drawMore(); drawNews(ui);
  document.documentElement.classList.remove('wait');
}
function setupLang() {
  $('#lang').innerHTML = Object.entries(LANGS).map(([k, v]) => `<option value="${k}" lang="${k}">${v.name}</option>`).join('');
  $('#lang').value = lang;
  $('#lang').onchange = async e => {
    const next = e.target.value;
    try { await loadLang(next); } catch { e.target.value = lang; return toast(t('noData')); }
    if ($('#lang').value !== next) return;                              // a later choice won
    lang = next; store.set('rp-lang', lang); stopReading(); applyLang(); route(false); tellSW('audio ' + lang);
  };
}

/* ---------- the strip ---------- */
const isKnown = name => idx ? idx.known.has(respelt(canonical(name, reg.aliases), reg.aliases, idx.known, state.items.some(i => namesVitamin(i.name)))) : true;
function addItems(list) {
  const fresh = [];
  for (const it of list) {
    const k = canonical(it.name, reg?.aliases);
    const old = state.items.find(x => canonical(x.name, reg?.aliases) === k);
    if (old) { if (it.strength) old.strength = it.strength; continue; }
    state.items.push({ name: it.name, strength: it.strength || null });
    fresh.push(state.items.length - 1);
  }
  drawStrip(fresh);
}
function drawStrip(fresh = []) {
  const cells = $('#cells'), extra = [[formText(state), 'cForm', 'noform'], [state.animal && whoText(state), 'cUse', 'noanimal']].filter(([word]) => word);
  if (!state.items.length && !extra.length) {
    cells.innerHTML = '<li class="ghost"></li><li class="ghost"></li><li class="ghost"></li>';
  } else {
    cells.innerHTML = state.items.map((it, i) => {
      const known = isKnown(it.name);
      return `<li class="${known ? '' : 'odd'}${fresh.includes(i) ? ' new' : ''}">
        <button type="button" class="cell-main" data-edit="${i}" aria-label="${esc(t('editName', { drug: it.name }))}"><b>${esc(cap(it.name))}</b><span>${esc(it.strength ? asTyped(it.strength) : t('noStrength'))}</span></button>
        <button type="button" class="cell-x" data-del="${i}" aria-label="${esc(t('removeName', { drug: it.name }))}">${ICON.x}</button></li>`;
    }).join('') + extra.map(([word, label, off]) => `<li class="kind"><p class="cell-kind"><b>${told(word)}</b><span>${esc(t(label))}</span></p>
        <button type="button" class="cell-x" data-${off} aria-label="${esc(t('removeName', { drug: word }))}">${ICON.x}</button></li>`).join('');
  }
  const hint = $('#strip-hint');
  const odd = state.items.map((it, i) => ({ it, i })).filter(x => !isKnown(x.it.name));
  hint.className = 'strip-hint';
  if (!odd.length) { hint.textContent = t('stripHint'); return; }
  const { it, i } = odd[0];
  const near = closest(it.name, idx);
  hint.className = 'strip-hint maybe';
  hint.innerHTML = `${esc(t('oddName', { drug: cap(it.name) }))} ${near.length ? '<br>' : ''}${near.map(n => `<button type="button" data-fix="${i}" data-to="${esc(n)}">${esc(t('didYouMean', { drug: n }))}</button>`).join('')}`;
}
function setErr(id, msg) { const e = $(id); e.textContent = msg || ''; e.hidden = !msg; }

function takeInput() {
  const q = $('#q'), text = plainPack(amounts(q.value));
  if (!text) return false;
  const p = parseQuery(text, reg?.aliases || {});
  if (p.number) { q.value = ''; closeSug(); location.hash = '#/answer?' + new URLSearchParams({ no: text.slice(0, 40) }); return 'number'; }
  if (p.species === 'animal') setWho('animal');
  else if (p.child || (p.age != null && p.age < 18)) { if (p.age != null) state.age = String(Math.floor(p.age)); setWho('child'); }
  else if (p.age != null) setWho('adult');
  else if (p.ages?.[1] != null && p.ages[1] <= 18) setWho('child');         // "below 12 years": a child, and the age is asked when an order needs it
  for (const k of Object.keys(PACK)) if (p[k]) state[k] = p[k];
  const items = p.ingredients.map(i => ({ name: i.typed, strength: i.raw }));
  if (!items.length && !Object.keys(PACK).some(k => p[k]) && !p.child && p.age == null && !p.species) return false;
  addItems(items); q.value = ''; closeSug(); setErr('#qerr'); q.removeAttribute('aria-invalid');
  return true;
}
function complain(msg) { setErr('#qerr', msg); $('#q').setAttribute('aria-invalid', 'true'); $('#q').focus(); }
/** Takes what stands in the box. Text that holds no ingredient is never dropped without a word: false, and a line under the box. */
function takeTyped() {
  const text = $('#q').value.trim(), took = takeInput();
  if (text && !took) complain(t('oddText', { text: text.slice(0, 60) }));
  return took || !text;
}

/* suggestions: a plain listbox on the part being typed after the last "+" */
let sugAt = -1, sugList = [];
function closeSug() { $('#sug').hidden = true; sugAt = -1; sugList = []; $('#q').setAttribute('aria-expanded', 'false'); $('#q').removeAttribute('aria-activedescendant'); }
function drawSug() {
  const last = $('#q').value.split(/\+/).pop().replace(/\s*\d.*$/, '').trim();
  sugList = idx && last.length >= 2 ? suggest(last, idx, 5) : [];
  if (!sugList.length) return closeSug();
  sugAt = -1;
  $('#sug').innerHTML = sugList.map((s, i) => `<li role="option" id="sug-${i}" aria-selected="false" data-i="${i}"><span>${esc(cap(s.name))}</span>${s.via ? `<small>${esc(s.via)}</small>` : ''}</li>`).join('');
  $('#sug').hidden = false; $('#q').setAttribute('aria-expanded', 'true');
}
function pickSug(i) {
  const q = $('#q'), parts = q.value.split('+'), last = parts.pop();
  const num = /\d.*$/.exec(last);
  q.value = [...parts, `${sugList[i].name}${num ? ' ' + num[0] : ''}`].map(s => s.trim()).filter(Boolean).join(' + ');
  takeInput(); q.focus();
}
function markSug(d) {
  if (!sugList.length) return;
  sugAt = (sugAt + d + sugList.length) % sugList.length;
  $$('#sug li').forEach((li, i) => li.setAttribute('aria-selected', i === sugAt));
  $('#q').setAttribute('aria-activedescendant', `sug-${sugAt}`);
}

/* ---------- dialogs ---------- */
const dlg = $('#dlg');
function openDlg(title, body, wide) {
  dlg.className = 'dlg' + (wide ? ' wide' : '');
  dlg.innerHTML = `<div class="dlg-in"><button type="button" class="x" data-close aria-label="${esc(t('close'))}">${ICON.x}</button><h2 id="dlg-h">${esc(title)}</h2>${body}</div>`;
  if (!dlg.open) dlg.showModal();
}
dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('[data-close]')) dlg.close(); });

const UNITS = ['mg', 'mcg', 'g', 'ml', '%', 'iu', 'units'];
function editDialog(i) {
  const it = state.items[i], s = parseStrength(it.strength);
  const one = Array.isArray(s) ? s[0] : s, units = [...new Set([...one ? [one.unit] : [], ...UNITS])];      // the unit it already has must stay a choice
  openDlg(t('editTitle'), `<form id="ed"><div class="row"><label>${esc(t('nameLabel'))}<input name="n" value="${esc(it.name)}" autocomplete="off" autocapitalize="off" spellcheck="false" required></label></div>
    <div class="row"><label>${esc(t('strengthLabel'))}<input name="v" type="number" inputmode="decimal" min="0" step="any" value="${one ? one.value : ''}"></label>
    <label>${esc(t('unitLabel'))}<select name="u">${units.map(u => `<option${one && one.unit === u ? ' selected' : ''}>${esc(unitName(u))}</option>`).join('')}</select></label></div>
    <button class="btn-main">${esc(t('save'))}</button></form>`);
  $('#ed').onsubmit = e => {
    e.preventDefault();
    const f = new FormData(e.target), n = f.get('n').trim();
    const same = one && (one !== s || one.op !== '=') && Number(f.get('v')) === one.value && f.get('u') === unitName(one.unit);      // untouched: "above 100 mg" and "100/200 mg" stay as they were
    if (n) state.items[i] = { name: n, strength: same ? it.strength : f.get('v') ? `${Number(f.get('v'))} ${f.get('u')}` : null };
    dlg.close(); drawStrip([i]);
  };
}

/* what the parts in their own files need from here */
const ui = {
  $, $$, esc, say, told, cap, day, num, ICON, dlg, openDlg, toast, setErr, addItems, rowHtml, hashFor, state, server: undefined,
  formText, t: Object.assign((...a) => t(...a), { own: key => t.own(key) }), kindOf: c => kindOfEvent(c), toneOf: c => tagTone(kindOfEvent(c)),
  get lang() { return lang; }, get reg() { return reg; }, get idx() { return idx; }, names: [],
};
/* samples */
function drawSamples() {
  $('#samples').innerHTML = SAMPLES.map(s => `<li><button type="button" data-sample="${s.id}"><img src="${s.img}" width="480" height="320" alt="" loading="lazy" decoding="async"><span>${esc(t(s.title))}</span></button></li>`).join('');
}
function sampleDialog(id) {
  const s = SAMPLES.find(x => x.id === id);
  if (s.kind === 'notice') {
    openDlg(t(s.title), `<img src="${s.big || s.img}" width="${s.w}" height="${s.h}" alt="${esc(t('noticeAlt', { no: s.no, date: day(s.date) }))}">
      <dl class="facts gap"><dt>${esc(t('fNo'))}</dt><dd>${esc(s.no)}</dd><dt>${esc(t('fDate'))}</dt><dd>${esc(day(s.date))}</dd></dl>
      <p><b>${esc(t('noticePick'))}</b></p><div class="picks">${s.drugs.map((d, i) => `<button type="button" class="btn" data-nd="${i}">${esc(d.label)}</button>`).join('')}</div>`);
    $$('[data-nd]', dlg).forEach(b => { b.onclick = () => { const d = s.drugs[b.dataset.nd]; loadStrip(d.items, d.who, d.age, d.form); dlg.close(); }; });
    return;
  }
  openDlg(t(s.title), `<img src="${s.img}" width="480" height="320" alt="${esc(comboText(s.items))}">
    <p><b>${esc(t('packReads'))}</b></p><div class="picks">${s.items.map(i => `<p class="heard one" lang="en">${esc(cap(i.name))} ${esc(i.strength || '')}</p>`).join('')}</div>
    <button type="button" class="btn-main" id="use">${esc(t('packUse'))}</button>`);
  $('#use').onclick = () => { loadStrip(s.items, s.who, s.age, s.form); dlg.close(); };
}
function loadStrip(items, who = 'any', age = '', form = null) {
  Object.assign(state, PACK, { form });
  state.items = items.map(i => ({ ...i })); state.age = String(age ?? '');
  setWho(who); drawStrip(items.map((_, i) => i)); setErr('#qerr');
  $('#strip').scrollIntoView({ block: 'center' });
  $('.go').focus({ preventScroll: true });
}
function setWho(who) {
  state.who = who; if (who !== 'animal') state.animal = null;
  $$('[name=who]').forEach(r => { r.checked = r.value === who; });
  $('#age-row').hidden = who !== 'child'; $('#age').value = state.age;
}

/* ---------- answer ---------- */
const TONE = { prohibited: 'red', suspended: 'red', restricted: 'amber', depends: 'amber', similar: 'amber', lifted: 'amber', restored: 'red', noted: 'grey', stayed: 'amber', unknown: 'amber', person: 'amber', twice: 'grey', many: 'grey', notfound: 'grey', more: 'grey' };
const SHAPE = { red: 'stop', amber: 'half', grey: 'none' };
/** Results whose recorded sentence is true and complete without the name, the number and the date. "Not found" is not one of them: it needs its date. */
const WHOLE = ['prohibited', 'suspended', 'restricted', 'depends', 'similar', 'lifted', 'stayed', 'unknown', 'person', 'more'];
const STATUS_KIND = { prohibited: 'prohibited', suspended: 'suspended', restricted: 'restricted', allowed_again: 'lifted', stayed: 'stayed', unknown: 'unknown' };
const tagTone = k => TONE[k] === 'grey' ? '' : TONE[k];

function hashFor(q) {
  const p = new URLSearchParams();
  p.set('q', q.items.map(i => i.name + (i.strength ? ' ' + i.strength : '')).join(' + '));
  if (q.who !== 'any') p.set('who', q.who);
  if (q.who === 'child' && q.age !== '') p.set('age', q.age);
  if (q.form) p.set('form', q.form);
  if (q.release) p.set('rel', q.release);
  if (q.coat) p.set('coat', q.coat);
  if (q.animal && q.who === 'animal') p.set('animal', q.animal);
  return '#/answer?' + p;
}
const LONGEST = 4000;                                                  // letters; no real pack comes near. A longer list is refused, never cut
function readHash(params) {
  const pick = (k, list, other) => list.includes(params.get(k)) ? params.get(k) : other;
  const age = /^\d{1,2}$/.test(params.get('age') || '') ? params.get('age') : '';
  const names = params.get('q') || '';
  return { no: (params.get('no') || '').slice(0, 40), long: names.length > LONGEST, items: names.length > LONGEST ? [] : parseCombo(plainPack(amounts(names))), who: pick('who', ['adult', 'child', 'animal'], 'any'), age,
    form: pick('form', FORMS.map(([name]) => name), null), release: pick('rel', ['modified', 'immediate'], null), coat: pick('coat', ['enteric', 'none'], null), animal: pick('animal', ['food', 'other'], null) };
}
const toQuery = q => q.no ? { text: q.no } : {
  ingredients: q.items,
  species: q.who === 'animal' ? 'animal' : q.who === 'any' ? null : 'human',
  age: q.who === 'adult' ? 18 : q.who === 'child' && q.age !== '' ? Number(q.age) : null,
  form: q.form, release: q.release, coat: q.coat, animal: q.who === 'animal' ? q.animal : null,
};
const byId = id => reg.entries.find(e => e.id === id);

/** Turns the engine's answer into what the card shows. The words come from strings.js, never from the engine's English message. */
function explain(r, q) {
  const list = r.matches.map(m => byId(m.id)), top = list[0], drug = comboText(q.items);
  const base = e => ({ no: num(e?.no || q.no), date: day(e?.date || reg.covers_until), since: day(r.since), drug });
  const close = r.similar.map(x => byId(x.id)), first = r.matches[0], via = r.matches.map(m => m.via);
  if (r.result === 'MATCH' && q.no && list.length > 1) return { kind: 'many', others: list, say: t('s_many', { ...base(top), ...via[0] && { no: num(via[0].no), date: day(via[0].date) }, n: list.length }) };
  const [note, named] = t.notes(r);
  if (r.result === 'MATCH') {
    const kind = STATUS_KIND[r.status] || 'unknown', key = q.no ? orderKey(kind, top) : kind === 'prohibited' && importOnly(top) ? 's_import' : 's_' + kind;
    const say = t(key, { ...base(top), drug: scoped(q.no ? drugOf(top) : drug, top) });
    // a number that lives on in the story of a later order: first what became of it, then where the medicine stands today
    return { kind, entry: top, others: list.slice(1), close: TONE[kind] === 'red' ? [] : close, say: via[0] ? t.older(first, day) : say, note: via[0] ? t('now', { word: say }) : note, named: via[0] ? [] : named };
  }
  if (r.result === 'CONDITIONAL') return { kind: 'depends', fixed: r.ask.length > 0, entry: top, others: list.slice(1), close, asks: r.ask, matches: r.matches, say: t(r.ask.length ? 's_depends' : 's_outside', { ...base(top), drug: namesOf(top) }), note, named };
  if (r.result === 'SIMILAR') {
    const d = r.similar[0].difference;
    return { kind: 'similar', entry: close[0], others: [...close.slice(1), ...list], say: t('s_similar'), note: t('d_' + d.kind, { yours: cap(d.yours), order: cap(d.order) }) };
  }
  if (r.result === 'NEED_MORE' && r.ask[0] === 'date') return { kind: 'twice', others: list, via, say: t('s_twice', { no: num(q.no) }) };
  const groups = r.ingredients.filter(i => GROUP_NAMES.has(i.name)).map(i => cap(i.name));       // "vitamin" stands for many medicines
  if (groups.length) return { kind: top ? 'person' : 'more', fixed: !!top, others: list, say: t('s_group', { drug: groups.join(', ') }), note: first?.applies === 'class' ? t('n_group', base(top)) : '' };
  if (r.result === 'NEED_MORE' && top) return { kind: 'person', entry: top, others: list.slice(1), close, say: t({ use: 's_use', form: 's_form', kind: 's_kind' }[first.decide] ?? (importOnly(top) ? 's_importOnly' : 's_person'), { ...base(top), text: top.text.replace(/\.$/, ''), form: formWord(top.form) }) };
  if (r.result === 'NEED_MORE') return { kind: 'more', others: [], near: r.suggestions, say: t('s_more', { drug: r.unknown_names.map(cap).join(', ') }) };
  return { kind: 'notfound', others: [], say: t(q.no ? 's_nonumber' : 's_notfound', { ...base(null), n: reg.sources_count }), note: r.mentions ? t('mentions', { n: r.mentions }) : '' };
}

function whoText(q) { return q.who === 'child' ? (q.age !== '' ? t('childAge', { n: q.age }) : t('child')) : q.who === 'animal' ? t({ food: 'uFood', other: 'animalOther' }[q.animal] ?? 'animal') : q.who === 'adult' ? t('adult') : ''; }

/** One of our own sentences about a step or an open question: Hindi on the Hindi page, else English and marked so. An order number stays as printed. */
const ourLine = (text, kind, tag, after = '') => { const l = lang === 'hi' ? ours(text, 'hi', kind) : { text: inEnglish(text), lang: 'en' }; return `<${tag} lang="${l.lang}">${esc(l.text)}${after}</${tag.split(' ')[0]}>`; };
function chainHtml(e) {
  const badge = { 'text-layer': 'rbText', patram: 'rbPatram', 'patram-pending': 'rbPending', 'cdsco-list': 'rbList', 'court-record': 'rbCourt', 'ai-reader': 'rbAi' };
  return `<ol class="chain">${(e.chain || []).map(c => {
    const u = link(c.source_url);
    return `<li class="${c.status === 'review' ? 'open' : ''}"><time datetime="${esc(c.date)}">${esc(day(c.date))}</time>
      ${lang === 'en' || lang === 'hi' ? '' : `<p><b>${esc(t('w_' + kindOfEvent(c)))}</b></p>`}${ourLine(c.what, 'step', 'p', c.no && !String(c.what).includes(c.no) ? `, ${esc(num(c.no))}` : '')}
      <p class="src">${c.status === 'review' ? `<span class="tag rev">${esc(t('inReview'))}</span> ` : ''}${badge[c.read_by] ? say(badge[c.read_by]) : ''}
      ${u ? `<br><a href="${u}" target="_blank" rel="noopener noreferrer" lang="en">${esc(c.source_title || c.source_url)}${c.page ? `, p. ${esc(c.page)}` : ''}</a>` : c.source_title ? `<br><span lang="en">${esc(c.source_title)}</span>` : ''}</p></li>`;
  }).join('')}</ol>`;
}
function factsHtml(e) {
  const rows = [];
  const strengths = (e.ingredients || []).filter(i => i.strength);
  if (strengths.length) rows.push([t('cStrength'), strengths.map(i => `${cap(i.name)} ${strengthText(i.strength)}`).join(', ')]);
  if (e.form) rows.push([t('cForm'), own(e.form) || e.form, own(e.form) ? '' : 'en']);
  rows.push([t('cUse'), t(e.species === 'animal' ? (e.animals === 'food' ? 'uFood' : 'uAnimal') : e.species === 'both' ? 'uBoth' : 'uHuman')]);
  rows.at(-1).push(t.english.has(rows.at(-1)[1]) ? 'en' : '');
  if (e.age_below && e.action !== 'restrict') rows.push([t('cAge'), t('ageUnder', { n: e.age_below })]);
  if (e.match === 'contains') rows.push([t('cSet'), t('setContains')]);
  if (e.match === 'contains_with_other') rows.push([t('cSet'), t('setWithOther')]);
  if (e.match === 'exact' && e.ingredients?.length > 1) rows.push([t('cSet'), t('setExact')]);
  return `<dl class="facts">${rows.map(([a, b, l]) => `<dt>${esc(a)}</dt><dd${l ? ` lang="${l}"` : ''}>${esc(b)}</dd>`).join('')}</dl>
    <div class="printed"><p>${esc(t('asPrinted'))}</p><blockquote lang="en">${esc(e.text)}</blockquote></div>`;
}
function proofHtml(e) {
  const p = e.proof || {}, u = link(p.url), size = assets.proofs[p.img] || [];
  if (!p.img && !u) return '';
  return `<section class="sec proof"><h2>${esc(t('proof'))}</h2><figure>
    ${p.img ? `<button type="button" data-zoom="${esc(p.img)}" aria-label="${esc(t('zoom'))}"><img src="${esc(p.img)}" ${size[0] ? `width="${size[0]}" height="${size[1]}"` : ''} alt="${esc(t('proofAlt', { no: num(e.no), date: day(e.date) }))}"><span>${esc(t('zoom'))}</span></button>` : `<p>${esc(t('noProof'))}</p>`}
    <figcaption>${esc(num(e.no))}, ${esc(day(e.date))}${p.page ? `, ${esc(t('page', { n: p.page }))}` : ''}${u ? `<br><a href="${u}" target="_blank" rel="noopener noreferrer">${esc(t('openPdf'))}</a>` : ''}</figcaption></figure></section>`;
}
function rowHtml(e, event, via) {
  const k = STATUS_KIND[e.status] || 'unknown', scope = [t.scope(e), importOnly(e) ? t('uImport') : ''].filter(Boolean).map(told).join(', '), same = event && (k === event || (event === 'restored' && k === 'prohibited'));
  const status = same ? '' : `<span class="tag ${tagTone(k)}">${esc(event ? t('now', { word: t('w_' + k) }) : t('w_' + k))}</span>`;
  return `<li><a class="rowlink" href="#/order/${encodeURIComponent(e.id)}"><b lang="en">${esc(drugOf(e))}</b>${scope ? `<span class="scope">${scope}</span>` : ''}<span class="meta">${status}<span>${via ? `${esc(num(via.no))}, ${esc(day(via.date))}; ` : ''}${esc(num(e.no))}, ${esc(day(e.date))}</span></span></a></li>`;
}

function questionHtml(text) {
  const once = /^(.+) of (\d{4}-\d\d-\d\d) was read once and waits for a second reading\.$/.exec(text);
  return once ? `<li>${esc(t('qOnce', { no: num(once[1]), date: day(once[2]) }))}</li>` : ourLine(text, 'question', 'li');
}
/** Names in the orders only: another name, or the word for a group, can never change, so watching it would be an empty promise. */
const toWatch = names => [...new Set(names.map(n => canonical(n, reg.aliases)))].filter(n => idx.listed.has(n));
const watchHtml = names => !names.length ? '' : names.every(n => listed(n, reg)) ? `<a class="btn" href="#/watch">${ICON.eye}<span>${say('wOn')}</span></a>` : `<button type="button" class="btn" id="watchit">${ICON.eye}<span>${say('wAdd')}</span></button>`;
function cardHtml({ kind, say: sentence, entry, asks = '', others = [], close = [], note = '', names = [], named = [], via = [] }) {
  const tone = TONE[kind];
  // a restriction is only useful with its condition, so that comes before the facts
  const must = entry?.condition_text ? `<section class="sec must"><h2>${esc(t('cCond'))}</h2>${own(entry.condition_text) ? `<p><b>${esc(own(entry.condition_text))}</b></p>` : ''}${lang !== 'en' && /^(namely|\(i\))/.test(entry.condition_text) ? `<p class="small">${esc(t('asPrinted'))}</p>` : ''}<p lang="en">${esc(entry.condition_text)}</p></section>` : '';
  const left = `${named.length ? `<section class="sec"><h2>${say('named')}</h2><ul class="openq">${named.slice(0, -1).map(l => `<li>${told(l)}</li>`).join('')}</ul><p><b>${told(named.at(-1))}</b></p></section>` : ''}${asks}${must}${entry ? `<section class="sec"><h2>${esc(t('cond'))}</h2>${factsHtml(entry)}</section>` : ''}
    ${entry?.chain?.length ? `<section class="sec"><h2>${esc(t('changed'))}</h2>${chainHtml(entry)}</section>` : ''}
    ${entry?.open_questions?.length ? `<section class="sec"><h2>${esc(t('openQ'))}</h2><ul class="openq">${entry.open_questions.map(questionHtml).join('')}</ul></section>` : ''}`;
  const proof = entry ? proofHtml(entry) : '';
  // an order in force must not lie in a closed list under a weaker result, nor the import order beside the one on making and selling
  const unfold = !entry || others.some(importOnly) || (tone !== 'red' && others.some(e => ACTIVE.includes(e.status)));
  return `<article class="card new is-${tone}">
    <div class="verdict" tabindex="-1" id="verdict"><h1>${ICON[SHAPE[tone]]}<span>${esc(t('w_' + kind))}</span></h1><p>${told(sentence)}</p>${note ? `<p>${told(note)}</p>` : ''}</div>
    <p class="never">${esc(t('safety'))}</p>
    <div class="acts"><button type="button" class="btn" id="read">${ICON.sound}<span>${esc(t('readAloud'))}</span></button>${watchHtml(names)}<div id="said" class="said" role="status" hidden></div></div>
    ${entry ? `<div class="card-cols"><div>${left}</div><div>${proof}</div></div>` : left}
    ${close.length ? `<section class="sec others"><h2>${esc(t('w_similar'))}</h2><ul class="rows">${close.map(e => rowHtml(e)).join('')}</ul></section>` : ''}
    ${['many', 'twice'].includes(kind) ? `<section class="sec others"><ul class="rows">${others.map((e, i) => [e, via[i]]).sort(([a], [b]) => drugOf(a).localeCompare(drugOf(b))).map(([e, step]) => rowHtml(e, null, step)).join('')}</ul></section>`
      : others.length ? `<section class="sec others"><details${unfold ? ' open' : ''}><summary>${esc(t('otherOrders', { n: others.length }))}</summary><ul class="rows">${others.slice(0, 80).map(e => rowHtml(e)).join('')}</ul></details></section>` : ''}
    <p class="dates">${esc(t('dataUpTo', { date: day(reg.covers_until) }))}</p></article>`;
}
function wireCard({ kind, say: sentence, entry, note, whole = false, fixed = true, names = [], named = [] }) {
  const b = $('#read'), label = $('span', b), said = $('#said');
  const tell = html => { said.innerHTML = html; said.hidden = !html; };
  // the recorded sentence for a stop speaks of making and selling, so an order that stops only the import is read with the sentence on the screen
  const clip = fixed && !(kind === 'prohibited' && importOnly(entry)) ? { key: 'result_' + kind } : {};
  const start = away => {
    b.dataset.on = 1; label.textContent = t('stopRead'); tell('');
    readAloud([{ ...clip, text: t('w_' + kind) + '.' }, { text: [sentence, note, ...named].filter(Boolean).join(' ') }, { key: 'safety', text: t('safety') }], lang, assets.audio, { whole: whole && !!clip.key, away, onend: how => {
      delete b.dataset.on; label.textContent = t('readAloud');
      tell(how === 'no-voice' ? say(t.own('noVoiceT') ? 'noVoiceT' : 'noVoice', { lang: LANGS[lang].name }) : how === 'clips' ? say('clipsOnly') : how === 'broken' ? say('readBroke')
        : how === 'away' ? `<p>${say('voiceAway')}</p><button type="button" class="btn" id="anyway">${say('voiceAnyway')}</button>` : '');
      if (how === 'away') $('#anyway').onclick = () => start(true);
    } });
  };
  b.onclick = () => { if (b.dataset.on) stopReading(); else start(false); };
  if ($('#watchit')) $('#watchit').onclick = e => {
    if (names.filter(n => !listed(n, reg)).map(n => watch(n, reg)).includes(false)) return toast(t('wNoStore'));
    e.currentTarget.outerHTML = watchHtml(names); $('.acts a').focus();
  };
  fitVerdict();
  $('.proof img')?.addEventListener('error', e => { const p = document.createElement('p'); p.textContent = t('noProof'); e.target.closest('button').replaceWith(p); });
  $('[data-zoom]')?.addEventListener('click', e => { const src = e.currentTarget.dataset.zoom; const s = assets.proofs[src] || []; openDlg(t('proof'), `<div class="zoom" tabindex="0" role="region" aria-label="${esc(t('proof'))}"><img src="${esc(src)}" ${s[0] ? `width="${s[0]}" height="${s[1]}"` : ''} alt="${esc(t('proof'))}"></div>`, true); });
}

/** At a large text size the long word of a result must stay in one piece: first the sign moves above it, then the letters shrink just enough. */
function fitVerdict() {
  const h = $('#verdict h1'), word = h && $('span', h);
  if (!word) return;
  const wide = () => word.scrollWidth > h.clientWidth + 1 || word.scrollWidth > word.clientWidth + 1;
  h.classList.remove('stack'); h.style.fontSize = '';
  if (wide()) h.classList.add('stack');
  // Android's text size setting enlarges every size we set once more, so the result is measured again instead of trusted
  for (let i = 0, set = parseFloat(getComputedStyle(h).fontSize); wide() && i < 6; i++) {
    set = Math.floor(set * Math.min(0.96, h.clientWidth / word.scrollWidth));
    h.style.fontSize = `${set}px`;
  }
}
addEventListener('resize', fitVerdict);
document.fonts?.ready.then(fitVerdict);

const choices = list => `<div class="opts">${list.map(([label, set]) => `<button type="button" class="btn" data-set="${esc(JSON.stringify(set))}">${told(label)}</button>`).join('')}</div>`;
function askHtml(x, q) {
  if (x.near) {
    const fixes = Object.entries(x.near).flatMap(([typed, list]) => list.map(n => [t('didYouMean', { drug: n }), { rename: [typed, n] }]));
    return `<section class="sec asks"><h2>${esc(t('checkName'))}</h2><p>${esc(t('checkNameT'))}</p>${fixes.length ? choices(fixes) : ''}</section>`;
  }
  if (!x.asks?.length) return '';
  const rows = x.matches.filter(m => m.ask.includes('strength')), MASS = ['g', 'gm', 'mg', 'mcg', 'µg'], bare = u => u.toLowerCase().replace(/s+$/, '');
  // an amount that is missing, or one that cannot be compared with the order's ("2 %" against "100 mg")
  const open = (i, rule) => { const mine = parseStrength(i.strength), [a, b] = [mine?.unit ?? '', [rule].flat()[0].unit].map(bare); return !mine || Array.isArray(mine) || mine.op !== '=' || (a !== b && !(MASS.includes(a) && MASS.includes(b))); };
  const asked = i => rows.flatMap(m => byId(m.id).ingredients).filter(e => e.strength && e.name === canonical(i.name, reg.aliases)).map(e => e.strength).find(rule => open(i, rule));
  const need = q.items.filter(asked), unit = need.length ? [asked(need[0])].flat()[0].unit : 'mg';      // the unit that the order prints comes first
  const numberForm = (kind, extra, label) => `<form data-ask="${kind}" ${extra}><label>${esc(label)}<input name="v" type="number" inputmode="decimal" min="0" ${kind === 'age' ? 'max="17"' : 'step="any"'} required></label>${kind === 'age' ? '' : `<label>${esc(t('unitLabel'))}<select name="u">${[...new Set([unit, ...UNITS])].map(u => `<option>${esc(unitName(u))}</option>`).join('')}</select></label>`}<button class="btn">${esc(t('answer'))}</button></form>`;
  const food = q.who === 'animal';                                        // an order for animals that give food, and we know only that it is an animal
  const who = () => `<p>${say(food ? 'qFood' : x.asks.includes('age') ? 'qAge' : 'qSpecies')}</p>${food ? choices([[t('foodYes'), { animal: 'food' }], [t('foodNo'), { animal: 'other' }]]) : x.asks.includes('age') ? choices([[t('adult'), { who: 'adult' }], ...(q.who === 'child' ? [] : [[t('animal'), { who: 'animal' }]])]) + numberForm('age', '', `${t('child')}: ${t('ageLabel')}`) : choices([[t('person'), { who: 'adult' }], [t('animal'), { who: 'animal' }]])}`;
  const form = () => { const [text, list, unsure] = t.formAsk(x.matches.filter(m => m.ask.includes('form')).map(m => m.form), q); return `<p>${told(text)}</p>${choices(list)}${unsure ? `<p>${say('formElse')}</p>` : ''}`; };
  // one question at a time; the answer page asks the next one if it still matters
  const next = x.asks.some(a => a === 'age' || a === 'species') ? who()
    : x.asks.includes('strength') && need.length ? `<p>${esc(t('qStrength', { drug: cap(need[0].name) }))}</p>${numberForm('strength', `data-name="${esc(need[0].name)}"`, t('strengthLabel'))}`
      : x.asks.includes('form') ? form() : x.asks.includes('strength') ? `<p>${say('formElse')}</p>` : '';      // a unit that cannot be compared with the order's
  return next && `<section class="sec asks"><h2>${esc(t('oneMore'))}</h2><div class="q">${next}</div></section>`;
}

function showAnswer(params) {
  const q = readHash(params), box = $('#v-answer');
  if (q.long) { box.innerHTML = `<section class="sheet"><h1 tabindex="-1">${say('tooLong')}</h1><p class="gap"><a class="btn" href="#/">${esc(t('change'))}</a></p></section>`; return; }
  if (!q.items.length && !q.no) { location.replace('#/'); return; }
  const x = explain(check(toQuery(q), reg), q);
  x.names = q.no ? [] : toWatch(q.items.map(i => i.name));
  x.whole = !q.no && WHOLE.includes(x.kind) && (x.kind !== 'depends' || x.asks.length > 0);
  const tags = q.no ? `<li>${esc(q.no)}</li>` : q.items.map(i => `<li>${esc(cap(i.name))}${i.strength ? ' ' + esc(asTyped(i.strength)) : ''}</li>`).join('');
  box.innerHTML = `<div class="strip-mini"><ul>${tags}${[whoText(q), q.no ? '' : formText(q)].filter(Boolean).map(w => `<li class="for">${told(w)}</li>`).join('')}</ul><a class="btn" href="#/">${esc(t('change'))}</a></div>
    ${cardHtml({ ...x, asks: askHtml(x, q) })}
    <a class="btn-main as-link" href="#/" id="fresh-start">${esc(t('again'))}</a>`;
  wireCard(x);
  const go = patch => { location.hash = hashFor({ ...q, ...patch }); };
  $$('[data-set]', box).forEach(b => { b.onclick = () => {
    const { rename, ...s } = JSON.parse(b.dataset.set);
    if (s.who) s.age = '';
    if (rename) s.items = q.items.map(i => i.name === rename[0] ? { ...i, name: rename[1] } : i);
    go(s);
  }; });
  $$('[data-ask]', box).forEach(f => { f.onsubmit = ev => {
    ev.preventDefault(); const d = new FormData(f);
    if (f.dataset.ask === 'age') return go({ who: 'child', age: String(Math.floor(+d.get('v'))) });
    go({ items: q.items.map(i => i.name === f.dataset.name ? { ...i, strength: `${Number(d.get('v'))} ${d.get('u')}` } : i) });
  }; });
  if (!q.no) { state.items = q.items.map(i => ({ ...i })); state.age = q.age; for (const k of Object.keys(PACK)) state[k] = q[k]; setWho(q.who); drawStrip(); }
  $('#fresh-start').onclick = clearStrip;
}
function clearStrip() { state.items = []; state.age = ''; Object.assign(state, PACK); setWho('any'); drawStrip(); }

function showOrder(id) {
  const e = byId(id), box = $('#v-answer');
  if (!e) { location.replace('#/changes'); return; }
  const kind = STATUS_KIND[e.status] || 'unknown';
  const x = { kind, entry: e, others: [], say: t(orderKey(kind, e), { drug: scoped(drugOf(e), e), no: num(e.no), date: day(e.date), since: day(e.status_since) }), note: e.match === 'class' && !importOnly(e) ? t('s_person', { no: num(e.no) }) : '', names: toWatch(e.ingredients.map(i => i.name)) };
  box.innerHTML = cardHtml(x);
  wireCard(x);
}

/* ---------- what changed lately ---------- */
let filter = 'all', shown = 40;
/** What one line of the chain did. Lines that change nothing by themselves (a correction, a court notice) are "noted". */
const kindOfEvent = c => /^Ban restored/.test(c.what) ? 'restored' : STATUS_KIND[eventStatus(c.what)] || 'noted';
let groupsCache = {};
function changeGroups() {
  if (groupsCache[filter]) return groupsCache[filter];
  const g = new Map();
  for (const e of reg.entries) {
    if (filter !== 'all' && e.species !== filter && e.species !== 'both') continue;
    for (const c of e.chain?.length ? e.chain : [{ date: e.date, what: { prohibit: 'Prohibited', suspend: 'Suspended', restrict: 'Restricted' }[e.action], no: e.no }]) {
      const kind = kindOfEvent(c), k = `${c.date}|${kind}|${kind === 'noted' ? c.what : ''}`;
      if (!g.has(k)) g.set(k, { date: c.date, kind, entries: new Set(), what: new Set(), review: c.status === 'review' });
      g.get(k).entries.add(e); g.get(k).what.add(c.what);
    }
  }
  return groupsCache[filter] = [...g.values()].sort((a, b) => b.date.localeCompare(a.date));
}
function showChanges() {
  const box = $('#v-changes'), all = changeGroups(), part = all.slice(0, shown);
  let yr = '';
  box.innerHTML = `<h1 tabindex="-1">${esc(t('navChanges'))}</h1><p>${esc(t('chSub', { date: day(reg.covers_until) }))}</p><p><a class="btn" href="#/watch">${ICON.eye}<span>${say('watch')}</span></a></p>
    <div class="seg" role="group" aria-label="${esc(t('chFilter'))}">${['all', 'human', 'animal'].map(f => `<label><input type="radio" name="flt" value="${f}"${f === filter ? ' checked' : ''}><span>${esc(t({ all: 'fAll', human: 'fHuman', animal: 'fAnimal' }[f]))}</span></label>`).join('')}</div>
    ${part.map(g => {
      const y = (g.date || '').slice(0, 4), head = y !== yr ? `<h2 class="yr">${esc(yr = y)}</h2>` : '';
      const list = [...g.entries], rows = `<ul class="rows">${list.map(e => rowHtml(e, g.kind)).join('')}</ul>`;
      return `${head}<div class="chg"><div class="head"><time datetime="${esc(g.date)}">${esc(day(g.date))}</time><span class="tag ${tagTone(g.kind)}">${esc(t('w_' + g.kind))}</span>${g.review ? `<span class="tag rev">${esc(t('inReview'))}</span>` : ''}</div>
        ${g.what.size === 1 && list.length > 1 || g.kind === 'noted' ? ourLine([...g.what][0], 'step', 'p class="why"') : ''}
        ${list.length > 4 ? `<details><summary>${esc(t('nItems', { n: list.length }))}</summary>${rows}</details>` : rows}</div>`;
    }).join('') || `<p>${esc(t('chNone'))}</p>`}
    ${all.length > shown ? `<button type="button" class="btn more" id="older">${esc(t('older'))}</button>` : ''}`;
  $$('[name=flt]', box).forEach(r => { r.onchange = () => { filter = r.value; shown = 40; showChanges(); $(`[name=flt][value=${filter}]`).focus(); }; });
  if ($('#older')) $('#older').onclick = () => { const y = scrollY; shown += 40; showChanges(); scrollTo(0, y); };
}

/* ---------- how we know ---------- */
function showHow() {
  const n = reg.entries.length, box = $('#v-how'), pages = Object.keys(assets.proofs).length;
  const review = reg.entries.filter(e => (e.chain || []).some(c => c.status === 'review')).length;
  const P = k => `<p>${say(k)}</p>`, canSave = !native() && 'serviceWorker' in navigator && !!navigator.serviceWorker;      // in the Android app every page is there already
  // counted from the data, so this page can never claim a reading that did not happen
  const read = {};
  for (const e of reg.entries) for (const c of e.chain || []) (read[c.read_by] ??= new Set()).add(`${c.no}|${c.date}`);
  const sources = [['hsText', 'text-layer'], ['hsList', 'cdsco-list'], ['hsAi', 'ai-reader'], ['hsCourt', 'court-record'], ['hsPatram', 'patram'], ['hsPending', 'patram-pending']];
  box.innerHTML = `<h1 tabindex="-1">${say('navHow')}</h1><p>${say('howLede')}</p>${t('howOnly') ? `<p class="small">${say('howOnly')}</p>` : ''}
    <section class="sheet"><h2>${say('h1Title')}</h2><ol class="steps"><li>${say('h1a')}</li><li>${say('h1b')}</li><li>${say('h1c')}</li><li>${say('h1d')}</li></ol>
      <h3>${say('hsTitle')}</h3><dl class="tally">${sources.map(([k, by]) => `<div><dt>${say(k)}</dt><dd>${read[by]?.size || 0}</dd></div>`).join('')}</dl></section>
    <section class="sheet"><h2>${say('h2Title')}</h2><dl class="outcomes"><div><dt>${say('oAccept')}</dt><dd>${say('oAcceptT')}</dd></div><div><dt>${say('oReview')}</dt><dd>${say('oReviewT')}</dd></div><div><dt>${say('oAbstain')}</dt><dd>${say('oAbstainT')}</dd></div></dl></section>
    <section class="sheet"><h2>${say('h3Title')}</h2>${P('h3a')}<div class="duel"><figure><figcaption>${say('h3Page')}</figcaption><img src="img/rimonabant-page.webp" width="1008" height="256" alt="${esc(t('h3Alt'))}" loading="lazy" decoding="async"></figure>
      <figure><figcaption>${say('h3Text')}</figcaption><pre lang="en">number and entry shall be inserted, namely :-
" 60. <mark>Rirnonabant</mark>."</pre></figure></div><p class="gap">${say('h3b')}</p></section>
    <section class="sheet"><h2>${say('h4Title')}</h2><ul class="limits">${['l1', 'l2', 'l3', ui.server?.reader ? 'l4Srv' : 'l4', 'l5', 'l6'].map(k => `<li>${say(k)}</li>`).join('')}</ul>${ui.server?.reader ? `<p class="gap"><a class="btn" href="#/read">${say('rdOpen')}</a></p>` : ''}</section>
    <section class="sheet"><h2>${say('h5Title')}</h2><dl class="facts"><dt>${say('dUpTo')}</dt><dd>${esc(day(reg.covers_until))}</dd><dt>${say('dBuilt')}</dt><dd>${esc(day(reg.built_on))}</dd><dt>${say('dOrders')}</dt><dd>${n}</dd><dt>${say('dReview')}</dt><dd>${review}</dd><dt>${say('dSources')}</dt><dd>${esc(reg.sources_count)}</dd><dt>${say('dVersion')}</dt><dd>${esc(assets.version || '-')}</dd><dt>${say('dProofs')}</dt><dd id="saved">${native() ? esc(t('nOfM', { n: pages, m: pages })) : '-'}</dd></dl>
      ${canSave ? `<button type="button" class="btn gap" id="saveproofs">${esc(t('saveProofs', { mb: mb() }))}</button>` : ''}</section>`;
  if (!canSave) return;
  $('#saveproofs').onclick = () => tellSW('proofs');
  tellSW('count');
}
const mb = () => (Object.values(assets.proofs).reduce((a, p) => a + (p[2] || 0), 0) / 1048576).toFixed(1);

/* ---------- routes ---------- */
function route(move = true) {
  stopReading();
  if (dlg.open) dlg.close();
  const [path, qs] = (location.hash.slice(1) || '/').split('?');
  const view = path.startsWith('/answer') ? 'answer' : path.startsWith('/order/') ? 'order' : ['changes', 'how', 'watch', 'read'].find(v => path === '/' + v) ?? 'check';
  document.documentElement.classList.remove('deep');
  for (const v of ['check', 'answer', 'changes', 'how', 'watch', 'read']) $('#v-' + v).hidden = v !== (view === 'order' ? 'answer' : view);
  const tab = { order: 'changes', watch: 'changes', answer: 'check', read: 'how' }[view] ?? view;
  if (view !== 'read') leaveReader();
  $$('.tabs a').forEach(a => a.dataset.tab === tab ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (!['check', 'read'].includes(view) && !reg) { $('#v-' + (view === 'order' ? 'answer' : view)).innerHTML = `<p>${esc(t(waiting))}</p>`; return; }
  if (['answer', 'order'].includes(view)) {
    $('#v-answer').innerHTML = '';                                      // the last answer must never stand in for one that did not come
    try {
      if (view === 'answer') showAnswer(new URLSearchParams(qs || ''));
      else { let id = ''; try { id = decodeURIComponent(path.slice(7)); } catch { /* bad link */ } showOrder(id); }
    } catch (e) { console.error(e); $('#v-answer').innerHTML = `<section class="sheet"><h1 tabindex="-1">${say('broke')}</h1><p class="never">${esc(t('safety'))}</p></section>`; }
  }
  if (view === 'changes') showChanges();
  if (view === 'how') showHow();
  if (view === 'watch') showWatch(ui);
  if (view === 'read') showReader(ui);
  const title = { check: t('h1'), answer: t('navCheck'), order: t('navChanges'), changes: t('navChanges'), how: t('navHow'), watch: t('watch'), read: t('rdTitle') }[view];
  document.title = `${title} | RokPatra`;
  if (move) { scrollTo(0, 0); ($('#v-' + (view === 'order' ? 'answer' : view) + ' [tabindex="-1"]') || $('#main')).focus({ preventScroll: true }); }
}

/* ---------- things that are only there beside a RokPatra server or its rooms ---------- */
let rooms = [];
function drawMore() {
  const reader = !!ui.server?.reader;
  $('#mic').hidden = !canSpeak(ui.server);
  $('#readpage').hidden = !reader;
  $('#readnote').innerHTML = say(reader ? 'readNoteSrv' : 'readNote');
  $('#more').innerHTML = `<h2>${say('more')}</h2><ul><li><a href="#/watch">${say('watch')}</a></li>${rooms.map(([key, address]) => `<li><a href="${esc(address)}">${say(key)}</a></li>`).join('')}</ul>`;
}
async function lookAround() {
  ui.server = await findServer(); drawMore();
  if (/^#\/(read|how)/.test(location.hash)) route(false);
  rooms = await findRooms(); drawMore();
}
addEventListener('storage', e => { if (e.key !== 'rp-watch') return; drawNews(ui); if (location.hash === '#/watch' && reg) showWatch(ui); });

/* ---------- offline ---------- */
let ready = false;
function drawFresh() {
  $('#fresh').textContent = reg ? `${t('fresh', { date: day(reg.covers_until), n: reg.entries.length })} ${ready ? t('offReady') : ''}` : t(waiting);
}
function toast(msg, action, fn) {
  const el = $('#toast');
  el.innerHTML = `<span>${esc(msg)}</span>${action ? `<button type="button">${esc(action)}</button>` : ''}`;
  el.hidden = false;
  if (action) $('button', el).onclick = fn; else setTimeout(() => { el.hidden = true; }, 5000);
}
const tellSW = m => navigator.serviceWorker?.controller?.postMessage(m);
async function setupSW() {
  if (native()) { ready = true; drawFresh(); return; }                 // every file is already in the Android app, so there is nothing to save
  if (!('serviceWorker' in navigator)) return;
  try {
    const had = !!navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener('message', e => {
      if (e.data.type === 'proofs' && $('#saved')) $('#saved').textContent = t('nOfM', { n: e.data.have, m: e.data.all });
    });
    const sw = await navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' });
    sw.addEventListener('updatefound', () => {
      const w = sw.installing;
      w?.addEventListener('statechange', () => { if (w.state === 'installed' && had) toast(t('newData'), t('reload'), () => { w.postMessage('skip'); navigator.serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true }); }); });
    });
    await navigator.serviceWorker.ready;
    ready = true; drawFresh();
    const save = navigator.connection?.saveData || /2g/.test(navigator.connection?.effectiveType || '');
    if (!save) setTimeout(() => { tellSW('proofs'); tellSW('audio ' + lang); }, 3000);
  } catch { /* the page still works online */ }
}

/* ---------- start ---------- */
$('#form').addEventListener('submit', e => {
  e.preventDefault();
  if (e.submitter && e.submitter.id === 'add') return;
  const took = takeTyped();
  if (!took || took === 'number') return;
  if (!state.items.length) return complain(t('needOne'));
  if (state.who === 'child') {
    const a = $('#age').value.trim();
    if (!/^\d{1,2}$/.test(a) || +a > 17) { setErr('#ageerr', t('needAge')); $('#age').setAttribute('aria-invalid', 'true'); $('#age').focus(); return; }
    state.age = String(+a); setErr('#ageerr'); $('#age').removeAttribute('aria-invalid');
  }
  if (!reg) return toast(t(waiting));
  location.hash = hashFor(state);
});
$('#q').addEventListener('input', drawSug);
$('#q').addEventListener('blur', () => setTimeout(closeSug, 150));
$('#q').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { e.preventDefault(); markSug(1); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); markSug(-1); }
  else if (e.key === 'Escape') closeSug();
  else if (e.key === 'Enter') { if (sugAt >= 0) { e.preventDefault(); pickSug(sugAt); } else if (e.target.value.trim()) { e.preventDefault(); takeTyped(); } }
});
$('#sug').addEventListener('pointerdown', e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pickSug(+li.dataset.i); } });
$('#add').addEventListener('click', () => { if (!$('#q').value.trim()) complain(t('needOne')); else takeTyped(); });
$('#mic').addEventListener('click', () => { stopReading(); voiceBox(ui); });
$('#code').addEventListener('click', () => { stopReading(); packBox(ui); });
$('#strip').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b || b.id === 'code') return;
  if (b.dataset.del) { state.items.splice(+b.dataset.del, 1); if (!state.items.length) Object.assign(state, PACK); drawStrip(); $('#q').focus(); }
  else if ('noform' in b.dataset) { state.form = state.release = state.coat = null; drawStrip(); $('#q').focus(); }
  else if ('noanimal' in b.dataset) { state.animal = null; drawStrip(); $('#q').focus(); }
  else if (b.dataset.edit) editDialog(+b.dataset.edit);
  else if (b.dataset.fix) { state.items[+b.dataset.fix].name = b.dataset.to; drawStrip([+b.dataset.fix]); }
});
$$('[name=who]').forEach(r => { r.onchange = () => { setWho(r.value); drawStrip(); if (r.value === 'child') $('#age').focus(); }; });
$('#age').addEventListener('input', e => { state.age = e.target.value; setErr('#ageerr'); });
$('#samples').addEventListener('click', e => { const b = e.target.closest('[data-sample]'); if (b) sampleDialog(b.dataset.sample); });

try { await loadLang(lang); } catch { lang = 'en'; }
setupLang(); applyLang(); route(false);
addEventListener('hashchange', () => route());
try {
  const [r, a] = await Promise.all([fetch('registry.json').then(x => x.json()), fetch('assets.json').then(x => x.json()).catch(() => assets)]);
  if (!r.entries?.length || !r.covers_until) throw new Error('no orders');       // an empty file would answer "not found" to everything
  idx = buildIndex(r); reg = r; assets = a; ui.names = [...idx.known].filter(n => !GROUP_NAMES.has(n)).sort();      // "syrup" or "vitamin" is no name to pick from a sentence
  drawStrip(); drawFresh(); drawNews(ui); route(false);
} catch { waiting = 'noData'; drawFresh(); route(false); }
setupSW(); lookAround();
