// The two printed sheets: the stop-sale list for the shelf and the return note for the stockist. Text in, HTML text out.
// h: { t, esc, day, entry(id), word(key), lang, today, covers, sample, part: null | { n, m } }
import { isStop, sinceStep } from './lines.js';
import { ours } from '../orders/words.js';

const short = value => String(value).length > 160 ? `${String(value).slice(0, 160)}…` : value;   // one runaway cell must not fill the sheet
const cell = (h, value, lang) => `<td${lang ? ` lang="${lang}"` : ''}>${h.esc(short(value))}</td>`;
const signs = (h, who) => `<div class="signs">${who.map(w => `<dl>${w ? `<dt class="who">${h.esc(w)}</dt><dd class="who"></dd>` : ''}${['p_name', 'p_sign', 'p_date'].map(k => `<dt>${h.esc(h.t(k))}</dt><dd></dd>`).join('')}</dl>`).join('')}</div>`;
const foot = h => `<p class="sheet-foot">${h.sample ? `<b>${h.esc(h.t('p_sample'))}.</b> ` : ''}${h.esc(h.t('p_foot'))}</p>`;
const facts = rows => `<dl class="sheet-facts">${rows.join('')}</dl>`;
const fact = (h, k, value) => `<div><dt>${h.esc(h.t(k))}</dt><dd>${value === null ? '' : h.esc(value)}</dd></div>`;
const part = h => h.part ? `<p><b>${h.esc(h.t('p_part', h.part))}</b></p>` : '';
const medicine = (h, x) => `<td><b lang="en">${h.esc(x.names)}</b>${x.about ? `<br>${h.esc(short(x.about))}` : ''}</td>`;
const number = e => String(e.no).replace(/ /g, '\u00a0');                       // "S.O. 4471(E)" must not break over two lines

/** rows: [{ line, now, names, about }], only lines that are stopped today. */
export function stopSheet(rows, h) {
  const { t, esc, day } = h;
  return `<article class="sheet"><header><h1>${esc(t('p_stopTitle'))}</h1><p>${esc(t('p_stopLede'))}</p></header>${part(h)}
    ${facts([fact(h, 'p_shop', null), fact(h, 'p_checked', day(h.today)), fact(h, 'p_data', day(h.covers)), fact(h, 'p_lines', rows.length)])}
    <table class="sheet-t t-stop"><thead><tr>${['p_no', 'p_medicine', 'batch', 'qty', 'p_order', 'p_off'].map(k => `<th>${esc(t(k))}</th>`).join('')}</tr></thead><tbody>
    ${rows.map(x => { const e = h.entry(x.now.id); return `<tr>${cell(h, x.line.n)}${medicine(h, x)}${cell(h, x.line.batch)}${cell(h, x.line.qty)}
      <td><b>${esc(h.word(x.now.key))}</b><br><span lang="en">${esc(number(e))}</span>, ${esc(day(e.date))}${x.now.since === e.date ? '' : `<br>${esc(t('p_since', { date: day(x.now.since) }))}`}${e.proof?.page ? `<br>${esc(t('page', { n: e.proof.page }))}` : ''}</td><td class="tick"><span></span></td></tr>`; }).join('')}
    </tbody></table>${signs(h, [''])}${foot(h)}</article>`;
}

/** One note for each stockist, with the items under the order that stops them. */
export function returnNote(rows, h) {
  const { t, esc, day } = h, notes = Map.groupBy(rows.filter(x => isStop(x.now)), x => x.line.supplier.trim());
  return [...notes].map(([to, items]) => `<article class="sheet"><header><h1>${esc(t('p_returnTitle'))}</h1><p>${esc(t('p_returnLede'))}</p></header>${part(h)}
    ${facts([fact(h, 'p_to', to || null), fact(h, 'p_fromShop', null), fact(h, 'p_date', day(h.today)), fact(h, 'p_data', day(h.covers))])}
    ${[...Map.groupBy(items, x => x.now.id)].map(([id, list]) => {
      const e = h.entry(id), now = list[0].now, step = sinceStep(e, now.since);
      return `<section class="sheet-order"><div class="quote gaz"><blockquote lang="en">${esc(e.text)}</blockquote>
        <p class="cite"><b>${esc(h.word(now.key))}: <span lang="en">${esc(number(e))}</span>, ${esc(day(e.date))}${e.proof?.page ? `, ${esc(t('page', { n: e.proof.page }))}` : ''}</b>, ${esc(t('p_since', { date: day(now.since) }))}${step && now.since !== e.date ? `: ${esc(ours(step.what, h.lang).text)}` : ''}
        ${/^https:/.test(e.proof?.url ?? '') ? `<br><span class="url">${esc(e.proof.url)}</span>` : ''}</p></div>
        <table class="sheet-t t-return"><thead><tr>${['p_no', 'p_medicine', 'batch', 'qty', 'r_bill', 'r_date'].map(k => `<th>${esc(t(k))}</th>`).join('')}</tr></thead><tbody>
        ${list.map(x => `<tr>${cell(h, x.line.n)}${medicine(h, x)}${cell(h, x.line.batch)}${cell(h, x.line.qty)}${cell(h, x.line.bill)}${cell(h, x.line.date ? day(x.line.date) : x.line.dateRaw)}</tr>`).join('')}
        </tbody></table></section>`;
    }).join('')}${signs(h, [t('p_by'), t('p_got')])}${foot(h)}</article>`).join('');
}
