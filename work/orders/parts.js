// Pieces of an order as HTML, for the screen and for the printed pack. Everything that comes from data goes through esc().
import { PRINTED, unitName } from '../../app/strings.js';
import { esc, url } from '../../ui/shell.js';
import { statusHtml } from '../../ui/status.js';
import { ACT, lawOf, ownStep } from './logic.js';
import { dayLong, ours } from './words.js';

/** What every piece needs: words, language, data. Set once by orders.js. */
export const ctx = { t: null, lang: 'en', registry: null, sources: null, sizes: {}, today: '', on: '' };

export const nb = s => String(s ?? '').replace(/ /g, '\u00a0');                 // a number or a date must not break over two lines
export const day = iso => nb(dayLong(iso, ctx.lang));
export const link = u => /^https:\/\//.test(u ?? '') ? esc(u) : null;
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : '';
const animals = e => ctx.t(e.animals === 'food' ? 'uFood' : 'uAnimal');              // some orders name only animals that give food
const own = text => PRINTED[ctx.lang]?.[text];                                  // our Hindi for a condition or a form, where the app has it
const NOT_YET = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M7.500 1h9L23 7.500v9L16.500 23h-9L1 16.500v-9zm1.200 3L4 8.700v6.600L8.700 20h6.600l4.700-4.700V8.700L15.300 4z"/></svg>';

export const mark = (now, e) => now.status ? statusHtml(now.status, ctx.lang)
  : `<span class="st">${NOT_YET}<span>${esc(ctx.t(now.date > ctx.on ? 'notYet' : 'notForce'))}</span></span>`;

const strength = s => {
  if (Array.isArray(s)) return new Set(s.map(x => `${x.value} ${x.unit}`)).size === 1 ? strength(s[0]) : s.map(strength).join(' / ');
  const n = `${s.value} ${unitName(s.unit)}`;
  return s.op === '>' ? ctx.t('above', { n }) : s.op === '<' ? ctx.t('below', { n }) : n;
};
export function scopeOf(e) {
  const { t } = ctx;
  return [e.species === 'animal' ? animals(e) : '', e.age_below && e.action !== 'restrict' ? t('ageUnder', { n: e.age_below }) : '', own(e.form) ?? e.form, /^Import only/.test(e.condition_text ?? '') ? t('uImport') : ''].filter(Boolean).map(cap).join(', ');
}
export const names = e => e.match === 'class' ? e.text : e.ingredients.map(i => cap(i.name)).join(' + ');

export function quoteHtml(e) {
  const { t } = ctx, step = ownStep(e), wordsAreOurs = e.open_questions.some(q => q.includes('the wording here is ours'));
  const label = wordsAreOurs ? 'q_ours' : step?.read_by === 'cdsco-list' ? 'q_list' : 'q_order', page = step?.page ?? e.proof?.page;
  return `<div class="quote ${wordsAreOurs ? '' : 'gaz'}"><p class="small">${esc(t(label))}</p><blockquote lang="en">${esc(e.text)}</blockquote>
    <p class="cite">${esc(nb(e.no))}, ${esc(day(e.date))}${page ? `, ${esc(t('page', { n: page }))}` : ''}</p></div>`;
}
export function factsHtml(e) {
  const { t } = ctx, rows = [[t('cUse'), e.species === 'animal' ? animals(e) : t(e.species === 'both' ? 'uBoth' : 'uHuman')]];
  if (e.age_below && e.action !== 'restrict') rows.push([t('cAge'), t('ageUnder', { n: e.age_below })]);
  if (e.form) rows.push([t('cForm'), cap(own(e.form) ?? e.form)]);
  const given = e.ingredients.filter(i => i.strength);
  if (given.length) rows.push([t('cStrength'), given.map(i => `${cap(i.name)} ${strength(i.strength)}`).join(', ')]);
  const set = { contains: 'setContains', contains_with_other: 'setWithOther', class: 'setClass', exact: e.ingredients.length > 1 ? 'setExact' : null }[e.match];
  if (set) rows.push([t('cSet'), t(set)]);
  return `<dl class="facts">${rows.map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl>`;
}
export function conditionHtml(e, tag = 'h3') {
  if (!e.condition_text) return '';
  const hindi = own(e.condition_text);
  return `<section class="cond"><${tag}>${esc(ctx.t('cond'))}</${tag}>${hindi ? `<p>${esc(hindi)}</p>` : ''}<p${hindi ? ' class="small"' : ''} lang="en">${esc(e.condition_text)}</p></section>`;
}
const HOW = { 'text-layer': 'h_text', 'cdsco-list': 'h_list', 'court-record': 'h_court', patram: 'h_patram', 'patram-pending': 'h_pending', 'ai-reader': 'h_ai' };
export const howRead = by => HOW[by] ? ctx.t(HOW[by]) : '';

/** The dated chain. The chosen day sits in it as a line of its own, so what came later is seen to be later. */
export function chainHtml(e, on, buttons) {
  const { t, lang, today } = ctx, here = `<li class="chosen"><b>${esc(day(on))}</b> <span>${esc(t('yourDay'))}</span></li>`;
  let marked = on === today, out = '';
  for (const s of e.chain) {
    if (!marked && s.date > on) { out += here; marked = true; }
    const line = ours(s.what, lang), u = link(s.source_url), no = s.no && !s.what.includes(s.no) ? `${s.no}. ` : '';
    const time = `<time datetime="${esc(s.date)}">${esc(day(s.date))}</time>`;
    out += `<li class="${s.status === 'review' ? 'open ' : ''}${s.date > on ? 'after' : ''}">
      ${buttons ? `<button type="button" class="day" data-on="${esc(s.date)}" title="${esc(t('goDay', { date: day(s.date) }))}">${time}</button>` : time}
      <p lang="${line.lang}">${esc(line.text)}</p>
      <p class="src">${s.status === 'review' ? `<span class="wait">${esc(t('review'))}.</span> ` : ''}${esc(no)}${esc(howRead(s.read_by))}
      ${s.source_title ? `<br>${u && buttons ? `<a href="${u}" target="_blank" rel="noopener noreferrer" lang="en">${esc(s.source_title)}</a>` : `<span lang="en">${esc(s.source_title)}</span>`}${s.page ? `, ${esc(t('page', { n: s.page }))}` : ''}` : ''}</p></li>`;
  }
  return `<ol class="chain">${out}${marked ? '' : here}</ol>`;
}
export function questionsHtml(e, tag = 'h3') {
  if (!e.open_questions.length) return '';
  return `<section><${tag}>${esc(ctx.t('openQ'))}</${tag}><ul class="openq">${e.open_questions.map(q => { const l = ours(q, ctx.lang, 'question'); return `<li lang="${l.lang}">${esc(l.text)}</li>`; }).join('')}</ul></section>`;
}
export const pictureOf = e => { const img = e.proof?.img; return /^proof\/[\w.-]+$/.test(img ?? '') ? { src: url('app/' + img), size: ctx.sizes[img] ?? null } : null; };
export const pictureHtml = (e, p) => `<img src="${esc(p.src)}"${p.size ? ` width="${Number(p.size[0])}" height="${Number(p.size[1])}"` : ''} alt="${esc(ctx.t('pictureAlt', { no: nb(e.no), date: day(e.date) }))}">`;

/** Official file, how it was read, the fingerprint and the section. A line we cannot back is left out. lawSheet: the sheet of the pack that prints the law. */
export function sourceHtml(e, lawSheet) {
  const print = lawSheet !== undefined;
  const { t, sources } = ctx, step = ownStep(e), at = step?.source_url ?? e.proof?.url, u = link(at), sha = sources?.files?.[at], law = lawOf(e, sources), page = step?.page ?? e.proof?.page;
  const rows = [];
  if (u) rows.push([t('file'), `${print ? `<span class="raw">${u}</span>` : `<a href="${u}" target="_blank" rel="noopener noreferrer" lang="en">${esc(step?.source_title ?? at)}</a>`}${page ? `, ${esc(t('page', { n: page }))}` : ''}`]);
  if (step && howRead(step.read_by)) rows.push([t('how'), esc(howRead(step.read_by))]);
  if (/^[0-9a-f]{64}$/.test(sha ?? '')) rows.push([t('sha'), `<span class="raw">${sha}</span>`]);
  if (sources) rows.push([t('law'), law.length ? `${law.map(s => esc(t('section', { n: s }))).join(', ')}, ${esc(t('lawTerm'))}${step?.read_by === 'cdsco-list' ? `, ${esc(t('lawList'))}` : ''}${lawSheet ? `; ${esc(t('wordsAt', { n: lawSheet }))}` : ''}` : esc(t('lawNone'))]);
  return `<dl class="facts from">${rows.map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${b}</dd></div>`).join('')}</dl>`;
}
export function lawHtml(sections) {
  return sections.map(s => `<div class="law"><blockquote lang="en"><b>${s}. ${esc(ACT[s].title)}</b> ${esc(ACT[s].text)}</blockquote>
    <p class="cite"><span lang="en">${esc(ACT.title)}</span>, ${esc(ctx.t('page', { n: ACT[s].page }))}. ${s === '26A' ? esc(ctx.t('lawSince')) : ''}</p></div>`).join('') + `<p class="raw">${esc(ACT.url)}</p>`;
}
