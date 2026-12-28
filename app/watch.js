// "Changed since you last looked": the same list as in the rooms (watchlist.js), shown quietly.
import { add, changes, lastLook, list, markLooked, remove } from './watchlist.js';
import { GROUP_NAMES, canonical, suggest } from './engine.js';

const FIRST = 25;
export const listed = (name, reg) => list().some(n => canonical(n, reg.aliases) === canonical(name, reg.aliases));
/** The first name starts the clock: everything in the data on that day counts as seen. */
export function watch(name, reg) {
  if (!lastLook()) markLooked(reg.covers_until);
  return add(canonical(name, reg.aliases));
}
const news = reg => (lastLook() ? changes(reg, lastLook(), list()) : []);

/** The line on the first screen. It is there only when something on the list has changed. */
export function drawNews(ui) {
  const box = ui.$('#news'), n = ui.reg ? news(ui.reg).length : 0;
  box.hidden = !n;
  box.innerHTML = n ? `<span>${ui.say('wNews', { n })}</span><a class="btn" href="#/watch">${ui.say('wShow')}</a>` : '';
}

let shown = FIRST;
export function showWatch(ui, focus) {
  const { $, $$, esc, t, say, reg, day } = ui, box = $('#v-watch'), names = list(), since = lastLook();
  if (names.length && !since) markLooked(reg.covers_until);
  const changed = names.length ? news(reg) : [], part = changed.slice(0, shown);
  const count = n => { const c = canonical(n, reg.aliases), hits = reg.entries.filter(e => e.ingredients.some(i => i.name === c)); return [hits.length, hits.flatMap(e => e.chain.map(s => s.date)).sort().at(-1)]; };
  box.innerHTML = `<h1 tabindex="-1">${say('watch')}</h1><p>${say('wSub', { date: day(reg.covers_until) })}</p>
    <form id="wf" class="sheet" novalidate><label class="full" for="wn">${say('wName')}</label><div class="with"><input id="wn" list="wnames" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="120" aria-describedby="werr"><datalist id="wnames"></datalist><button class="btn">${say('add')}</button></div><p class="err" role="alert" id="werr" hidden></p></form>
    ${names.length ? `<section class="sheet" id="wchg"><h2>${say('wChanged')}</h2><p>${changed.length ? say('wUpTo', { date: day(lastLook()) }) : say('wNothing', { date: day(lastLook()) })}</p>
      ${part.length ? `<ul class="rows">${part.map(c => { const e = reg.entries.find(x => x.id === c.id); return `<li><p class="day"><time datetime="${esc(c.date)}">${esc(day(c.date))}</time> <span class="tag ${ui.toneOf(c)}">${say('w_' + ui.kindOf(c))}</span></p>${ui.rowHtml(e, ui.kindOf(c)).replace(/^<li>|<\/li>$/g, '')}</li>`; }).join('')}</ul>
        <div class="btns">${changed.length > shown ? `<button type="button" class="btn" id="wmore">${say('wRest', { n: changed.length - shown })}</button>` : ''}<button type="button" class="btn" id="wseen">${say('wSeen')}</button></div>` : ''}</section>
    <section class="sheet"><h2>${say('watchN', { n: names.length })}</h2><ul class="watched">${names.map(n => { const [hits, last] = count(n); return `<li><p><b lang="en">${esc(ui.cap(n))}</b><small>${say('wHits', { n: hits })}${last ? `. ${say('wLast', { date: day(last) })}` : ''}</small></p><button type="button" class="cell-x" data-drop="${esc(n)}" aria-label="${esc(t('wDrop', { name: n }))}">${ui.ICON.x}</button></li>`; }).join('')}</ul></section>`
      : `<p class="gap">${say('wEmpty')}</p>`}`;
  const again = where => { drawNews(ui); showWatch(ui, where); };
  if (focus) $(focus)?.focus();
  $('#wn').oninput = e => { $('#wnames').innerHTML = e.target.value.trim().length > 1 ? suggest(e.target.value, ui.idx, 8).map(s => `<option value="${esc(s.name)}">`).join('') : ''; };
  $('#wf').onsubmit = e => {
    e.preventDefault();
    const name = $('#wn').value.trim(), c = canonical(name, reg.aliases);
    if (!name) return ui.setErr('#werr', t('needOne'));
    if (!ui.idx.listed.has(c)) return ui.setErr('#werr', t(GROUP_NAMES.has(c) ? 's_group' : 'oddName', { drug: ui.cap(name) }));      // only a name in the orders can ever change
    if (listed(name, reg)) return ui.setErr('#werr', t('wHave', { name: ui.cap(c) }));
    if (!watch(name, reg)) return ui.setErr('#werr', t('wNoStore'));
    again('#wn');
  };
  if ($('#wmore')) $('#wmore').onclick = () => { shown += FIRST * 4; showWatch(ui, '#wmore'); };
  if ($('#wseen')) $('#wseen').onclick = () => { if (!markLooked(reg.covers_until)) return ui.toast(t('wNoStore')); shown = FIRST; again('#v-watch h1'); };
  $$('[data-drop]', box).forEach(b => { b.onclick = () => { remove(b.dataset.drop); again('#wn'); }; });
}
