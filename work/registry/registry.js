import { day, esc, lang, loadRegistry, toast, translate, url } from '../../ui/shell.js';
import { statusHtml, statusWord } from '../../ui/status.js';
import { findOrders, toCsv } from './export.js';
import { ours } from '../../app/history.js';
import { S } from './strings.js';

const $ = id => document.getElementById(id), t = translate(S), l = lang();
const NB = '\u00a0', num = s => String(s ?? '').replace(/ /g, NB), en = s => `<span lang="en">${esc(s)}</span>`;
const web = u => /^https:\/\//.test(u ?? '') ? u : '';
const out = (u, text) => web(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${text}</a>` : text;
const orderUrl = id => url('work/orders/#' + encodeURIComponent(id));
const orderLink = (id, no) => id ? `<a href="${esc(orderUrl(id))}" lang="en">${esc(num(no))}</a>` : en(num(no));
const HELD = ['prohibited', 'suspended', 'restricted'], REST = ['allowed_again', 'unknown', 'stayed'];
const READERS = ['text-layer', 'patram', 'ai-reader', 'court', 'list', 'patram-pending'];
let facts, room;
document.documentElement.classList.add('ready');                                 // the "did not load" note is not needed

// ---- today ------------------------------------------------------------------------------------------------------------------
const marks = keys => keys.filter(k => facts.by_status[k]).map(k => `<li>${statusHtml(k, l)} <b>${facts.by_status[k]}</b></li>`).join('');
function today() {
  if (facts.entries == null) { $('say').innerHTML = `<p>${esc(t('nil'))}</p>`; return; }
  const sum = keys => keys.reduce((n, k) => n + (facts.by_status[k] ?? 0), 0), rest = sum(REST);
  $('say').innerHTML = `<p>${esc(t('now', { date: day(facts.built_on), n: '\u0001' })).replace('\u0001', `<b>${sum(HELD)}</b>`)}</p><ul class="marks">${marks(HELD)}</ul>
    ${rest ? `<p class="then">${esc(t(rest === 1 ? 'rest1' : 'rest', { n: rest }))}</p><ul class="marks then">${marks(REST)}</ul>` : ''}
    <p class="small">${esc(t('upto', { date: day(facts.covers_until), n: facts.sources }))}</p>`;
}
function contents() {
  const n = { waits: room.waiting.length, differs: room.differences.length };
  $('toc').innerHTML = `<ol>${[['waits', 'waitsT'], ['differs', 'diffT'], ['read', 'readT'], ['watch', 'watchT'], ['checks', 'checksT'], ['files', 'filesT'], ['report', 'reportT']]
    .map(([id, key]) => `<li><a href="#${id}"><span>${esc(t(key))}</span>${n[id] ? `<b class="num">${n[id]}</b>` : ''}</a></li>`).join('')}</ol>`;
  $('toc').hidden = false;
}

// ---- what waits -------------------------------------------------------------------------------------------------------------------
const GROUP = { unsettled: 'kOpen', list: 'kOpen', names: 'kOpen', correction: 'kFix', second: 'kRead', missing: 'kFile', gazette: 'kFile', new: 'kFile', replaced: 'kFile' };
const wide = matchMedia('(min-width:760px)').matches, FIRST = wide ? 8 : 5;
let shown = 'kAll', open = false;
const question = text => { const o = ours(text, l, 'open'); return o.lang === l ? esc(o.text) : en(o.text); };
function reason(w) {
  if (w.kind === 'unsettled') return `${statusHtml(w.status, l)} ${question(w.why)}`;
  if (w.kind === 'correction') {
    const [, no, date, says] = /^(.+?) of (\d{4}-\d\d-\d\d): (.+)$/s.exec(w.why) ?? [null, '', '', w.why];
    return `${esc(t('wFix', { no: num(no), date: day(date) }))} <q lang="en">${esc(says)}</q>`;
  }
  if (w.kind === 'list') return esc(t('wList', { row: w.row, official: t('o_' + w.official), ours: statusWord(w.status, l) }));
  if (w.kind === 'names') return `${esc(t('wNames', { row: w.row }))} <q lang="en">${esc(w.listed_text)}</q>`;
  if (w.kind === 'second') return w.how === 'scan' ? esc(t('wScan')) : w.how === 'nofile' ? esc(t('wNofile')) : question(w.why);
  return esc(t({ missing: w.draft ? 'wDraft' : 'wMissing', gazette: 'wGazette', new: 'wNew', replaced: 'wReplaced' }[w.kind]));
}
function action(w) {
  if (w.kind === 'second' && web(w.url)) return out(w.url, esc(t(w.how === 'scan' ? 'openScan' : 'openSource')));      // not the desk: it holds other pages
  if (w.id) return `<a href="${esc(orderUrl(w.id))}">${esc(t('openOrder'))}</a>`;
  return out(w.url, esc(t('openFile')));
}
function waitRow(w) {
  const file = !w.id, court = w.kind === 'second' && w.how === 'court';
  const who = court ? esc(t(Object.keys(S.en).find(k => /^(sc|hc-)/.test(k) && w.event.startsWith(k)) ?? 'court')) : '';
  const [, no, date] = file ? /^(.*?)(?: of (\d{4}-\d\d-\d\d).*)?$/s.exec(w.orders ?? '') : [0, w.no, w.date];   // "S.O. 1851(E) to 1855(E) of 2017-06-08 (5 orders)"
  const head = file ? en(num(no)) : court ? who : orderLink(w.id, no);
  return `<tr><td class="ord"><b>${head}</b>${date ? `<br><time datetime="${esc(date)}">${esc(day(date))}</time>` : ''}</td>
    <td class="med">${en(file ? w.title.replace(/_+/g, ' ') : w.text)}${w.more ? ` <span class="small">${esc(t('more', { n: w.more }))}</span>` : ''}</td>
    <td>${reason(w)}</td><td class="go${w.id && !court && w.how !== 'scan' && w.how !== 'nofile' ? ' same' : ''}">${action(w)}</td></tr>`;
}
function waits() {
  const groups = ['kAll', 'kOpen', 'kFix', 'kRead', 'kFile'], of = k => room.waiting.filter(w => k === 'kAll' || GROUP[w.kind] === k), rows = of(shown);
  $('kinds').innerHTML = groups.filter(k => of(k).length).map(k => `<button type="button" class="chip" data-kind="${k}" aria-pressed="${k === shown}">${esc(t(k))} <b>${of(k).length}</b></button>`).join('');
  $('waitlist').innerHTML = rows.length ? `<table class="tbl"><caption class="vh">${esc(t('waitsT'))}</caption><thead><tr><th scope="col">${esc(t('order'))}</th><th scope="col">${esc(t(shown === 'kFile' ? 'fileTitle' : 'med'))}</th><th scope="col">${esc(t('why'))}</th><th scope="col">${esc(t('todo'))}</th></tr></thead>
    <tbody>${rows.slice(0, open ? undefined : FIRST).map(waitRow).join('')}</tbody></table>${rows.length > FIRST ? `<button type="button" class="btn" id="more" aria-expanded="${open}">${esc(t(open ? 'fewer' : 'all', { n: rows.length }))}</button>` : ''}`
    : `<p class="empty">${esc(t(facts.waiting == null ? 'readNil' : 'noWait'))}</p>`;
}
$('waits').addEventListener('click', e => {
  const chip = e.target.closest('[data-kind]');
  if (chip) { shown = chip.dataset.kind; open = false; waits(); $('kinds').querySelector(`[data-kind="${shown}"]`).focus(); }
  if (e.target.closest('#more')) { open = !open; waits(); $('more').focus({ preventScroll: open }); }
});

// ---- the list and the later decisions ------------------------------------------------------------------------------------------------
/** The words of the list itself: its footnote, cut to the paragraph on this order, or the plain row. */
function quoted(d) {
  if (!d.note) return `${d.row}. ${d.listed_text} ${d.listed_ref}`;
  const parts = room.list.notes[d.note].text, no = new RegExp(`\\b${/\d+/.exec(d.listed_no)[0]} ?\\(E\\)`);
  return (parts.length > 1 && parts.find(p => no.test(p))) || parts.join(' ');
}
function decided(list) {
  const d = list[0], one = { no: num(d.by_no), date: day(d.since), n: list.length };
  const court = d.by ? t(Object.keys(S.en).find(k => /^(sc|hc-)/.test(k) && d.by.startsWith(k)) ?? 'court') : '';
  return court ? t(d.action === 'restore' ? 'restored' : 'byCourt', { ...one, no: d.by_no, court }) : t(list.length > 1 ? 'byMany' : 'byOne', one);
}
function differs() {
  const L = room.list, rows = room.differences;
  const early = L ? rows.filter(d => d.since <= L.status_on).length : 0;
  $('diffsay').textContent = !L ? t('diffNil') : rows.length ? t('diffSay', { date: day(L.status_on), n: rows.length - early }) + (early ? ' ' + t(early === 1 ? 'diffEarly1' : 'diffEarly', { n: early }) : '') : t('diffNone');
  if (!L) { $('diffcheck').hidden = true; return; }
  const groups = new Map();
  for (const d of [...rows].sort((a, b) => b.since.localeCompare(a.since) || a.row - b.row)) {
    const key = `${d.since}|${d.note ?? 'row' + d.row}`;
    groups.set(key, [...(groups.get(key) ?? []), d]);
  }
  $('difflist').innerHTML = [...groups.values()].map(g => {
    const d = g[0], items = `<ul class="items">${g.map(x => `<li><b>${orderLink(x.id, x.no)}</b> ${en(x.text)}<span class="small">${esc(x.no === x.listed_no ? t('rowNo', { row: x.row }) : t('rowOrder', { row: x.row, no: num(x.listed_no) }))}</span></li>`).join('')}</ul>`;
    return `<article class="turn"><div class="was"><h3><span>${esc(t('listSays'))}</span> <b>${esc(t('o_' + d.official))}</b></h3><div class="quote"><blockquote lang="en">${esc(quoted(d))}</blockquote>
        <p class="cite">${esc(d.note ? t('listCite', { page: L.notes[d.note].page, note: d.note }) : t('listRow', { page: d.page, row: d.row }))}</p></div></div>
      <div class="is"><h3><span>${esc(t(d.since > L.status_on ? 'later' : 'before'))}</span> ${statusHtml(d.ours, l)} ${esc(t('since', { date: day(d.since) }))}</h3><p>${esc(decided(g))}</p>
        <p class="small">${out(d.source_url, en(d.source_title))}${d.by_page ? `, ${esc(t('page', { n: d.by_page }))}` : ''}</p>
        ${d.pending.map(p => `<p class="pend">${esc(t('pending', { court: t('sc'), date: day(p.date) }))} ${out(p.url, esc(t('pendingSrc')))}</p>`).join('')}
        ${g.length > 3 ? `<details${wide ? ' open' : ''}><summary>${esc(t('nItems', { n: g.length }))}</summary>${items}</details>` : items}</div></article>`;
  }).join('');
  const gone = L.missing.map(m => ` ${esc(t('notHere', { row: m.row, text: '\u0001', no: num(m.orders[0]?.[0]), date: day(m.orders[0]?.[1]) })).replace('\u0001', en(m.text))}`).join('');
  $('diffcheck').innerHTML = `${esc(t('checked', { n: L.rows, found: L.found }))}${gone} ${out(L.url, esc(t('openList')))}`;
}

// ---- how each line was read --------------------------------------------------------------------------------------------------------------
function decades() {
  const first = room.first_page_read;
  if (!room.decades.length) { $('readsay').textContent = t('readNil'); return; }
  if (first) $('readsay').textContent = t('readSay', { date: day(first.date), ai: first.before['ai-reader'], list: first.before.list, pending: first.before['patram-pending'] });
  const look = room.patram_look;
  $('looksay').hidden = !look || look.accepted_other > 0;                  // the sentence below is only true while no accepted answer differs
  if (look) $('looksay').textContent = t('lookSay', { orders: look.orders, accepted: look.accepted.toLocaleString('en-IN'), compared: look.compared.toLocaleString('en-IN') });
  const total = d => READERS.reduce((n, r) => n + d[r], 0), key = r => `<svg class="key s-${r}" viewBox="0 0 14 14" aria-hidden="true"><rect width="14" height="14" rx="3"/></svg>\u2060`;
  const row = d => {
    let x = 0;
    const all = total(d), name = t('decade', { d: d.decade }), bars = READERS.filter(r => d[r]).map(r => {
      const w = 1000 * d[r] / all, bar = `<rect class="s-${r}" x="${x.toFixed(1)}" width="${Math.max(3, w).toFixed(1)}" height="16"><title>${esc(t('r_' + r))}: ${d[r]}</title></rect>`;
      x += w;
      return bar;
    }).join('');
    return `<tr><th scope="row">${esc(name)}</th><td class="share"><svg viewBox="0 0 1000 16" preserveAspectRatio="none" role="img" aria-label="${esc(name + ': ' + READERS.filter(r => d[r]).map(r => `${t('r_' + r)} ${d[r]}`).join(', '))}">${bars}</svg></td>
      ${READERS.map(r => `<td class="r${d[r] ? '' : ' none'}">${key(r)}<span class="lab">${esc(t('r_' + r))}</span> ${d[r]}</td>`).join('')}<td class="r"><span class="lab">${esc(t('total'))}</span> <b>${all}</b></td></tr>`;
  };
  $('decades').innerHTML = `<table class="tbl dec"><caption class="vh">${esc(t('readT'))}</caption><thead><tr><td></td><th scope="col">${esc(t('shareOf'))}</th>${READERS.map(r => `<th scope="col" class="r">${key(r)}${esc(t('r_' + r))}</th>`).join('')}<th scope="col" class="r">${esc(t('total'))}</th></tr></thead><tbody>${room.decades.map(row).join('')}</tbody></table>`;
}

// ---- watch and checks -----------------------------------------------------------------------------------------------------------------------
const facts2 = rows => `<dl class="pairs">${rows.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('')}</dl>`;
function watch() {
  const w = room.watch;
  if (!w || !facts.watch) { $('watchbody').innerHTML = `<p>${esc(t('watchNil'))}</p>`; return; }
  $('watchbody').innerHTML = `<p>${esc(t('watchSay', { date: day(w.looked_at.slice(0, 10)), time: w.looked_at.slice(11, 16) }))}</p>
    ${facts2([[t('newN'), facts.watch.new], [t('replacedN'), facts.watch.replaced], [t('askedN'), w.asked === w.unchanged ? t('allSame', { n: w.asked }) : t('unchangedN', { n: w.asked, same: w.unchanged })], [t('rowsN'), w.rows], [t('relevantN'), t('heldN', { n: w.relevant, held: w.relevant_held })], [t('unclearN'), w.cannot_tell]])}
    ${w.could_not_check.length ? `<p class="small">${esc(t('notChecked'))} ${w.could_not_check.map(c => out(c.url, en(c.what))).join('; ')}</p>` : ''}`;
}
function checks() {
  const e = facts.evaluation, name = [['accepted', 'cAccepted'], ['review', 'cPerson'], ['abstain', 'cUnanswered'], ['silent', 'cSilent']];
  if (!e) {
    $('checksbody').innerHTML = `<p class="notyet">${esc(t('notYet'))}</p><p class="small">${esc(t('willCount'))}</p><ul class="four">${name.map(([k, w]) => `<li>${esc(t(w))}${k === 'silent' ? `<span class="small">${esc(t('cSilentT'))}</span>` : ''}</li>`).join('')}</ul>`;
    return;
  }
  const per = x => (100 * x).toFixed(1).replace(/\.0$/, '');
  const range = (s, k) => s.intervals[k] ? t('span', { lo: per(s.intervals[k][0]), hi: per(s.intervals[k][1]) }) : k === 'silent' && !s.silent && s.documents_limit != null ? t('noneSeen', { hi: per(s.documents_limit) }) : '';
  $('checksbody').innerHTML = e.sets.map(s => `<h3>${esc(S.en[s.set] ? t(s.set) : s.set)}</h3><p class="small">${esc(t('docs', { d: s.docs, f: s.fields }))}</p>
    <dl class="pairs">${name.map(([k, w]) => `<dt>${esc(t(w))}${k === 'silent' ? `<span class="small">${esc(t('cSilentT'))}</span>` : ''}</dt><dd>${esc(t('of', { k: s[k], n: s.fields }))}<span class="small">${esc(range(s, k))}</span>${k === 'silent' && s.silent && s.critical != null ? `<span class="small">${esc(t('critical', { n: s.critical }))}</span>` : ''}</dd>`).join('')}</dl>`).join('') + `<p class="small">${esc(t('ciNote'))}</p>`;
}

// ---- files ------------------------------------------------------------------------------------------------------------------------------------
const FEEDS = [['feeds/orders.xml', 'fAtom'], ['feeds/orders.json', 'fFeed']];
function files() {
  const row = (title, text, button) => `<li><div><b>${esc(title)}</b><p class="small">${esc(text)}</p></div>${button}</li>`, get = esc(t('get'));
  $('filelist').innerHTML = row(t('fJson'), t('fJsonT', { n: facts.entries }), `<a class="btn" href="${url('app/registry.json')}" download="rokpatra-registry.json">${get}<span class="vh"> ${esc(t('fJson'))}</span></a>`)
    + row(t('fCsv'), t('fCsvT'), `<button type="button" class="btn" id="csv">${get}<span class="vh"> ${esc(t('fCsv'))}</span></button>`)
    + (room.list ? row(t('fList'), t('fListT', { n: room.list.rows, date: day(room.list.status_on) }), `<a class="btn" href="cdsco_list_2021.json" download>${get}<span class="vh"> ${esc(t('fList'))}</span></a>`) : '');
  // the feeds and the API page exist only where a server or a release has made them
  fetch(url(FEEDS[0][0])).then(r => {
    r.body?.cancel();
    if (r.ok && /xml/.test(r.headers.get('content-type'))) $('filelist').insertAdjacentHTML('beforeend', FEEDS.map(([path, key]) => row(t(key), t('fFeedT'), `<a class="btn" href="${url(path)}">${get}<span class="vh"> ${esc(t(key))}</span></a>`)).join('')
      + row(t('fApi'), t('fApiT'), `<a class="btn" href="${url('api/docs/')}">${esc(t('openIt'))}<span class="vh"> ${esc(t('fApi'))}</span></a>`));
  }).catch(() => {});
  $('csv').onclick = async e => {
    const b = e.currentTarget;
    b.setAttribute('aria-busy', 'true');
    try {
      const reg = await loadRegistry(), a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([toCsv(reg)], { type: 'text/csv' }));
      a.download = `rokpatra-registry-${reg.built_on}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      toast(t('made'));
    } catch { toast(t('failed')); }
    b.removeAttribute('aria-busy');
  };
}

// ---- the note ------------------------------------------------------------------------------------------------------------------------------------
let picked = null, reg = null;
const nameList = async () => {
  if (reg) return;
  reg = await loadRegistry();
  $('orders').innerHTML = reg.entries.map(e => `<option value="${esc(e.id)}">${esc(e.text)}</option>`).join('');
};
async function pick() {
  const typed = $('n-order').value;
  picked = null;
  try { await nameList(); } catch { $('n-found').textContent = t('failed'); return; }
  if (typed !== $('n-order').value) return;
  const found = findOrders(reg.entries, typed);
  if (found.length === 1) picked = found[0];
  $('n-found').innerHTML = picked ? `<p class="found">${en(picked.text)} ${statusHtml(picked.status, l)}</p>`
    : found.length ? `<p class="small">${esc(t('manyOrders'))}</p><div class="chips many">${found.map(e => `<button type="button" class="chip" data-id="${esc(e.id)}" lang="en">${esc(e.text)}${found[0].date === found.at(-1).date ? '' : `, ${esc(day(e.date))}`}</button>`).join('')}</div>`
      : typed.trim() ? `<p class="small">${esc(t('noOrder'))}</p>` : '';
}
function noteText() {
  const e = picked, c = e.chain.findLast(x => x.date <= e.status_since) ?? e.chain[0];       // the step that made the status, not a later report
  return [t('tTitle'), '', `${t('tEntry')}: ${e.id}`, `${t('tMed')}: ${e.text}`, `${t('tShow')}: ${statusWord(e.status, l)}, ${t('since', { date: day(e.status_since) })}`,
    `${t('tSource')}: ${c.source_title}${c.page ? `, ${t('page', { n: c.page })}` : ''}`, c.source_url, t('tData', { built: day(reg.built_on), upto: day(reg.covers_until) }), '',
    `${t('tWrong')}:`, $('n-wrong').value.trim(), ...($('n-proof').value.trim() ? ['', `${t('tProof')}:`, $('n-proof').value.trim()] : [])].join('\n');
}
async function ready() {
  await pick();
  const bad = !picked ? ['n-order', 'needOrder'] : !$('n-wrong').value.trim() ? ['n-wrong', 'needWrong'] : null;
  for (const id of ['n-order', 'n-wrong']) $(id).removeAttribute('aria-invalid');
  $('n-err').hidden = !bad;
  if (!bad) return true;
  $('n-err').textContent = t(bad[1]);
  $(bad[0]).setAttribute('aria-invalid', 'true');
  $(bad[0]).focus();
  return false;
}
function report() {
  let timer;
  $('n-order').onfocus = () => nameList().catch(() => {});
  $('n-order').oninput = () => { clearTimeout(timer); timer = setTimeout(pick, 200); };
  $('n-found').onclick = e => { const b = e.target.closest('[data-id]'); if (b) { $('n-order').value = b.dataset.id; pick(); $('n-wrong').focus(); } };
  $('note').onsubmit = async e => {
    e.preventDefault();
    if (!await ready()) return;
    try { await navigator.clipboard.writeText(noteText()); toast(t('copied')); } catch { toast(t('noCopy')); }
  };
  $('n-print').onclick = async () => {
    if (!await ready()) return;
    $('sheet').textContent = noteText();
    document.body.classList.add('print-note');
    window.print();
  };
  window.addEventListener('afterprint', () => document.body.classList.remove('print-note'));
  const asked = new URLSearchParams(location.search).get('order');       // other rooms can link here: ?order=<id>#report
  if (asked) { $('n-order').value = asked.slice(0, 80); pick(); }
}

// ---- start -----------------------------------------------------------------------------------------------------------------------------------------
async function start() {
  try {
    const get = p => fetch(url(p)).then(r => { if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); });
    [facts, room] = await Promise.all([get('ui/facts.json'), get('work/registry/room.json')]);
  } catch {
    $('say').innerHTML = `<p>${esc(t('failed'))}</p><button type="button" class="btn main" id="again">${esc(t('again'))}</button>`;
    $('again').onclick = () => location.reload();
    return;
  }
  document.title = `${t('h1')} | RokPatra`;
  today();
  if (facts.entries == null) return;                                       // nothing below can be true without the registry
  for (const part of [contents, waits, differs, decades, watch, checks, files, report]) part();
  $('body').hidden = false;
  if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}
start();
