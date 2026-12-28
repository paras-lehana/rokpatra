// The inspection pack: a cover, one sheet for each order, the text of the law once, and the page pictures that are too tall for a sheet.
import { esc, url } from '../../ui/shell.js';
import { lawOf, standing, toUrl } from './logic.js';
import { chainHtml, conditionHtml, ctx, day, factsHtml, lawHtml, mark, nb, pictureHtml, pictureOf, questionsHtml, quoteHtml, scopeOf, sourceHtml } from './parts.js';

const TALL = 0.62;                                                              // height over width; a taller picture would push the text off its sheet
const LOGO = '<svg class="mark" viewBox="0 0 48 48" width="34" height="34" aria-hidden="true"><path class="mark-o" d="M15 3h18l12 12v18L33 45H15L3 33V15z"/><path class="mark-p" d="M15 12h13l6 6v18H15z"/><path class="mark-f" d="M28 12v6h6z"/><path class="mark-l" d="M19 23h11M19 28h11M19 33h7"/></svg>';

/** The QR code is made by another part of the product. Without it the sheet still carries the address in words. */
async function qrMaker() {
  try { return (await import(url('ui/qr.js'))).qrSvg; } catch { return null; }
}

export async function packHtml(entries, on) {
  const { t, registry, today } = ctx, qrSvg = await qrMaker(), annexes = new Map(), dot = ctx.lang === 'hi' ? '।' : '.';
  for (const e of entries) {
    const p = pictureOf(e);
    if (!p || (p.size && p.size[1] / p.size[0] <= TALL)) continue;
    if (!annexes.has(p.src)) annexes.set(p.src, { p, e, n: annexes.size + 1 });
  }
  const law = [...new Set(entries.flatMap(e => lawOf(e, ctx.sources)))].sort(), lawSheet = law.length ? entries.length + 2 : 0;
  const all = 1 + entries.length + (lawSheet ? 1 : 0) + annexes.size;
  const foot = n => `<footer><span>RokPatra, ${esc(t('chosenDay', { date: day(on) }))}</span><span>${esc(t('upto', { date: day(registry.covers_until) }))}</span><span>${esc(t('sheetOf', { n, all }))}</span></footer>`;
  const sheets = entries.map((e, i) => {
    const now = standing(e, on), link = new URL(toUrl({ on: on === today ? '' : on, id: e.id }), location.href.split(/[?#]/)[0]).href.replace('?#', '#');
    let qr = '';
    try { qr = qrSvg?.(link, { label: `${t('scan')}: ${e.no}` }) ?? ''; } catch { /* too long for a code: the address below is enough */ }
    const p = pictureOf(e), annex = p && annexes.get(p.src);
    return `<article class="sheet"><header><div><h2>${esc(nb(e.no))}</h2><p>${esc(day(e.date))}</p>
      <p class="stand">${mark(now, e)} <span>${esc(t('on', { date: day(on) }))}${now.since ? `, ${esc(t('since', { date: day(now.since) }))}` : ''}</span></p>${now.no !== e.no ? `<p class="small">${esc(t('then', { no: nb(now.no), date: day(now.date), own: nb(e.no) }))}</p>` : ''}</div>
      ${qr ? `<div class="qr">${qr}<p>${esc(t('scan'))}</p></div>` : ''}</header>
      <p class="raw">${esc(link)}</p>
      ${quoteHtml(e)}${conditionHtml(e)}${factsHtml(e)}
      <section><h3>${esc(t('chain'))}</h3>${chainHtml(e, on, false)}</section>${questionsHtml(e)}
      <section class="shot"><h3>${esc(t('picture'))}</h3>${!p ? `<p>${esc(t('noPicture'))}</p>` : annex ? `<p>${esc(t('annexAt', { n: annex.n }))}</p>` : pictureHtml(e, p)}</section>
      <section><h3>${esc(t('source'))}</h3>${sourceHtml(e, lawSheet)}</section>${foot(i + 2)}</article>`;
  });
  const cover = `<article class="sheet cover"><div class="masthead">${LOGO}<b>RokPatra</b></div><h1>${esc(t('packTitle'))}</h1>
    <p class="chosenday">${esc(t('when'))}<b>${esc(day(on))}</b></p>
    <p>${esc(t(entries.length === 1 ? 'packSub1' : 'packSub', { n: entries.length }))}${dot} ${esc(t('upto', { date: day(registry.covers_until) }))}${dot} ${esc(t('printed', { date: day(today) }))}${dot}</p>
    <table><thead><tr><th scope="col">${esc(t('sheet'))}</th><th scope="col">${esc(t('cNo'))}</th><th scope="col">${esc(t('cDrug'))}</th><th scope="col">${esc(t('cStatus'))}</th></tr></thead>
    <tbody>${entries.map((e, i) => `<tr><td>${i + 2}</td><td>${esc(nb(e.no))}<br>${esc(day(e.date))}</td><td><span lang="en">${esc(e.text)}</span>${scopeOf(e) ? `<br>${esc(scopeOf(e))}` : ''}</td><td>${mark(standing(e, on), e)}</td></tr>`).join('')}</tbody></table>
    <p class="small">${esc(t('packNote'))}</p>${foot(1)}</article>`;
  const last = [...annexes.values()].map(({ p, e, n }) => `<article class="sheet annex"><h2>${esc(t('annex', { n }))}</h2><p>${esc(nb(e.no))}, ${esc(day(e.date))}</p>${pictureHtml(e, p)}${foot(all - annexes.size + n)}</article>`);
  const words = lawSheet ? `<article class="sheet"><h2>${esc(t('words'))}</h2>${lawHtml(law)}${foot(lawSheet)}</article>` : '';
  return cover + sheets.join('') + words + last.join('');
}

/** An order with a long history is set a little smaller, so that it still ends on its own sheet. Below 80% it runs on to a second one. */
function fit(box) {
  box.classList.add('measure');
  const page = box.clientHeight;
  for (const s of box.querySelectorAll('.sheet')) if (s.offsetHeight > page) s.style.zoom = Math.max(.8, Math.floor(page / s.offsetHeight * 100) / 100);
  box.classList.remove('measure');
}

/** Fill the sheets, wait for the pictures, then open the print window. */
export async function printPack(box, entries, on) {
  box.innerHTML = await packHtml(entries, on);
  await Promise.race([Promise.allSettled([...box.querySelectorAll('img')].map(i => i.decode())), new Promise(done => { setTimeout(done, 8000); })]);
  fit(box);
  document.documentElement.classList.add('packing');
  window.addEventListener('afterprint', () => document.documentElement.classList.remove('packing'), { once: true });
  window.print();
}
