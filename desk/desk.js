// The review desk. One value at a time: read the page, uncover the two readings, choose.
// With serve.py the answers go to data/reviews.jsonl. On a plain web host they stay in this browser and can be saved as a file.

const $ = s => document.querySelector(s);
const store = {
  get: (k, other) => { try { return JSON.parse(localStorage.getItem(k)) ?? other; } catch { return other; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch { return false; } },
};
const LOCAL = 'rp-desk-answers';

/** A small element builder. Text is always set as text, so nothing read from a page can become markup. */
function el(tag, set = {}, ...inside) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(set)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...inside.filter(x => x != null && x !== false));
  return e;
}

// name: on the strip. ask: the question. look: where on the page the answer is printed.
const FIELD = {
  notification_no: { name: 'Number', ask: 'What is the number of this order?', look: 'It stands at the start of the English order: S.O. or G.S.R., a number, then (E).', type: 'For example S.O. 4616(E)' },
  order_date: { name: 'Order date', ask: 'What is the date of this order?', look: 'Use the line “New Delhi, the …” above the English order, not the line under the big title.' },
  publication_date: { name: 'Print date', ask: 'On which day was this gazette printed?', look: 'Use the line under the big title: NEW DELHI, the weekday, then the date.' },
  legal_section: { name: 'Section', ask: 'Which section of the law gives the power?', look: 'Look after “in exercise of the powers conferred by section …”.', type: 'For example 26A' },
  action: { name: 'What it does', ask: 'What does this order do?', look: 'Look after “the Central Government hereby …”.' },
  drugs: { name: 'Drugs', ask: 'Which drugs does this order name?', look: 'Check every item, every ingredient in it, and every strength.', type: 'One drug or combination on each line, with + between ingredients' },
  scope: { name: 'Limits', ask: 'Who or what is the order limited to?', look: 'For example an age, animals, one form, or one use.', type: 'The words on the page' },
  acts_on: { name: 'Earlier orders', ask: 'Which earlier orders does this one change or cancel?', look: 'Look for “notification number … dated …” in the order itself, not in a footnote.', type: 'One on each line, for example S.O. 4616(E), 7 September 2018' },
};
// Shown while the readings are covered, so none of these gives a value away.
const WHY = {
  readings_differ: 'The two readings do not say the same',
  low_probability: 'Patram was not sure enough of reading A',
  hindi_differs: 'The Hindi half of the page says something else',
  cut_off: 'An answer was cut off here',
  no_reading: 'One of the two readings is missing',
  not_answered: 'Reading A left this out',
  bad_form: 'A value does not look complete',
  dates_out_of_order: 'The dates are in an order that cannot be',
  earlier_order_left_out: 'One reading names an earlier order that the other left out',
  words_left: 'The order has words that neither the drugs nor the limit show',
  scope_of_some: 'The limit is printed with some entries of the list only',
  one_or_two: 'These may be separate drugs and not one combination',
  order_not_seen: 'The copied words hold no order, so it may be on another page',
  line_left_out: 'A line of the order is partly in Hindi and was not used',
  number_left_out: 'The copied words name another order that was not given',
  ocr_shows_more: 'Ordinary OCR shows something else, or something more',
  own_number_given: 'One reading gave this order\'s own number, or the next one, as an earlier order',
  not_in_the_order: 'An earlier order is named on the page, but not in the order itself',
  ocr_lacks_number: 'The page can show the next order\'s number too, and ordinary OCR does not confirm this one',
  limit_words: 'The order has words that limit it, and the readings may have missed them',
  only_one_act: 'The order may stop only making or only selling',
  strength_not_placed: 'A printed strength was not placed with an ingredient',
  list_has_a_gap: 'An entry of the list seems to be missing',
  not_copied: 'One reading gives words that the other did not copy',
  other_words: 'The order also has words that speak of something else',
  should_be_there: 'An order of this kind has this, and none was read',
  start_not_copied: 'The start of the order was not copied, so an earlier order may be missing',
  weekday_differs: 'The weekday printed on the page does not fit the date',
  days_apart: 'The order and its publication are more than 60 days apart',
};
// Shown only after the readings are uncovered. A null is left out, because the readings themselves show it.
const ALSO = {
  hindi_agrees: 'The Hindi half of the page agrees with reading A',
  hindi_is_next: 'The Hindi here belongs to the next order',
  no_second_witness: 'There is no Hindi number or date to compare with',
  no_token_probability: 'We do not know how sure Patram was, so that check did not run',
  series_filled: 'The letters before a number were taken from another reading',
  readings_agree: null, not_stated: null,
};
const CHOICE = { a: 'Reading A is right', b: 'Reading B is right', other: 'Something else', unreadable: 'It cannot be read', undo: 'Undone' };

let queue, live, docs = [], at = 0, covered = true, busy = false, me = store.get('rp-desk-me', null), lastSaved = null;
let page = 0, zoom = 1, ready = false;

const item = () => queue.items[at];
const last = i => i.history.at(-1);
const answered = i => !!i.history.length && last(i).choice !== 'undo';
const sameText = i => i.readings.length === 2 && !i.marked.a.some(p => p[1]) && !i.marked.b.some(p => p[1]);
const plain = pieces => pieces.map(p => p[0]).join('');
const docNo = i => docs.indexOf(i.doc_id) + 1;
const longDate = iso => new Date(iso + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
const when = iso => new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

/* ---------- loading ---------- */
async function load() {
  live = true;
  const wait = () => AbortSignal.timeout(20000);
  let res = await fetch('../api/queue', { signal: wait() }).catch(() => null);
  const none = res?.ok && (await res.clone().json().catch(() => null))?.server === false;      // the web copy says so itself, whatever type its host gives the file
  if (none || !res || !res.headers.get('content-type')?.includes('json')) {      // no server behind this page
    live = false;
    res = await fetch('queue.json', { cache: 'no-store', signal: wait() }).catch(() => null);
  }
  const got = await res?.json().catch(() => null);
  if (!res?.ok || !got?.items) {
    return showState('The list could not be loaded', got?.error || 'Start the server with “python serve.py”, or write the list with “python serve.py --write-queue”. Then look again.');
  }
  queue = got;
  if (!live) for (const line of store.get(LOCAL, [])) queue.items.find(i => i.doc_id === line.doc_id && i.field === line.field)?.history.push(line);
  docs = [...new Set(queue.items.map(i => i.doc_id))];
  $('#made-up').hidden = !queue.made_up;
  $('#static').hidden = live || !queue.items.length;
  $('#open-list').hidden = !queue.items.length;
  drawMe(); drawTally();
  const first = queue.items.findIndex(i => !answered(i));
  if (first < 0) return finished();
  go(first, false);
  if (!me) $('#who').showModal();
}

function finished() {
  if (!queue.run) return showState('No readings yet', live
    ? 'Patram has not read any page here yet. When its answers are in the cache folder, every value that the checks could not settle will wait here for a person.'
    : 'This copy of the desk was written before Patram had read any page.');
  if (!queue.items.length) return showState('Nothing waits for a person', 'The checks settled every value they could, and left the rest without an answer.');
  showState('Every value has an answer', live ? 'The answers are saved in data/reviews.jsonl. You can still change any of them.' : 'Save them as a file with the button at the top. You can still change any of them.');
}

function showState(title, text) {
  $('#desk').hidden = true;
  $('#state').hidden = false;
  $('#state-title').textContent = title;
  $('#state-text').textContent = text;
  const c = queue?.run ? queue.counts : null;
  $('#counts').hidden = !c;
  if (c) $('#counts').replaceChildren(...[[c.documents, 'documents read twice'], [c.accepted, 'values where every check agreed'], [c.review, 'values sent to a person'], [c.unanswered, 'values left without an answer']]
    .map(([n, what]) => el('div', {}, el('dt', {}, what), el('dd', {}, String(n)))));
  drawRemarks($('#remarks'));
  $('#again').hidden = false;
  $('#state-list').hidden = !queue?.items.length;
  $('#state-title').focus();
}

/* ---------- moving about ---------- */
function go(i, focus = true) {
  const newDoc = item()?.doc_id !== queue.items[i].doc_id || $('#desk').hidden;
  at = i;
  covered = !answered(item());
  $('#state').hidden = true;
  $('#desk').hidden = false;
  if (newDoc) showPage(0);
  draw();
  $('.work').scrollTop = 0;
  if (focus) $('#ask').focus({ preventScroll: true });
}
const step = d => go((at + d + queue.items.length) % queue.items.length);
function nextWaiting() {
  const n = queue.items.length;
  for (let k = 1; k <= n; k++) if (!answered(queue.items[(at + k) % n])) return go((at + k) % n);
  finished();
}

/* ---------- the page picture ---------- */
function showPage(n) {
  page = n;
  ready = false;
  const { pages } = item(), img = $('#page');
  img.alt = `Page ${n + 1} of ${pages.length} of this document`;
  img.src = (live ? '../pages/' : '../data/pages/') + encodeURIComponent(pages[n]);
  $('#page-error').hidden = true;
  $('#view').scrollTo(0, 0);
  const focused = $('#pages').contains(document.activeElement);
  $('#pages').replaceChildren(...pages.map((_, k) => el('button', { type: 'button', 'aria-pressed': String(k === n), onclick: () => showPage(k) }, `Page ${k + 1}`)));
  if (focused) $('#pages').children[n].focus();
}
function setZoom(z) {
  const v = $('#view'), old = zoom;
  zoom = Math.min(5, Math.max(1, z));
  const x = v.scrollLeft + v.clientWidth / 2, y = v.scrollTop + v.clientHeight / 2, k = zoom / old;
  $('#page').style.width = zoom * 100 + '%';
  v.scrollTo(x * k - v.clientWidth / 2, y * k - v.clientHeight / 2);      // what was in the middle stays there
  $('#smaller').disabled = zoom === 1;
  $('#bigger').disabled = zoom === 5;
}
$('#page').addEventListener('load', () => { ready = true; if (covered || $('#choices button').disabled) drawChoices(); });
$('#page').addEventListener('error', () => { ready = false; $('#page-error').hidden = false; drawChoices(); });
$('#bigger').onclick = () => setZoom(zoom * 1.3);
$('#smaller').onclick = () => setZoom(zoom / 1.3);
$('#fit').onclick = () => setZoom(1);
$('#view').addEventListener('wheel', e => { if (e.ctrlKey) { e.preventDefault(); setZoom(zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15)); } }, { passive: false });
$('#page').addEventListener('pointerdown', e => {                          // drag with a mouse; a finger scrolls by itself
  if (e.pointerType !== 'mouse' || e.button) return;
  const v = $('#view'), img = e.currentTarget, from = [e.clientX + v.scrollLeft, e.clientY + v.scrollTop];
  const move = m => v.scrollTo(from[0] - m.clientX, from[1] - m.clientY);
  img.setPointerCapture(e.pointerId);
  img.addEventListener('pointermove', move);
  img.addEventListener('lostpointercapture', () => img.removeEventListener('pointermove', move), { once: true });
});

/* ---------- the value ---------- */
function draw() {
  const i = item(), f = FIELD[i.field], here = queue.items.filter(x => x.doc_id === i.doc_id);
  // The file name holds the number of the order, so it stays hidden until the readings are shown.
  $('#where').textContent = `Document ${docNo(i)} of ${docs.length}` + (covered ? '' : `: ${i.doc_id}`);
  $('#cells').replaceChildren(...here.map(x => el('li', {}, el('button', { type: 'button', class: answered(x) && 'done', 'aria-current': x === i && 'step', onclick: () => go(queue.items.indexOf(x)) },
    FIELD[x.field].name, answered(x) && el('span', { class: 'vh' }, ', answered')))));
  $('#cells').scrollLeft = $('#cells [aria-current]').parentElement.offsetLeft - $('#cells').offsetLeft - 40;   // on a phone the row is longer than the screen
  $('#ask').textContent = f.ask;
  $('#look').textContent = f.look + (i.pages.length > 1 ? ' If the pages hold more than one order, use the one whose English text starts first.' : '');
  $('#other').hidden = $('#problem').hidden = true;
  $('#choices').hidden = false;
  drawWhy(i); drawReadings(i); drawChoices(); drawEarlier(i);
}

/** "code: plain sentence (detail)" from the checks. The detail can hold a value, so it waits for the uncovering too. */
function drawWhy(i) {
  const lines = i.reasons.map(r => {
    const [, code, rest] = r.match(/^(\w+): (.*)$/s), detail = rest.match(/ \((.*)\)$/s)?.[1];
    if (code in ALSO) return covered || !ALSO[code] ? null : el('li', { class: 'also' }, ALSO[code] + '.');
    const [sure, need] = code === 'low_probability' && detail ? detail.split(' < ').map(p => Math.floor(p * 100)) : [];
    const more = covered || !detail ? '' : ': ' + (need ? `${sure}%, and we ask for ${need}%` : detail.replace(i.field, 'it').replace(/\d{4}-\d\d-\d\d/g, longDate));
    return el('li', {}, (WHY[code] || rest) + more + '.');
  });
  $('#why').replaceChildren(...lines.filter(Boolean));
}

function pieces(list, exists) {
  if (!exists) return [el('span', { class: 'nothing' }, 'This page was not read a second time.')];
  if (!plain(list)) return [el('span', { class: 'nothing' }, 'This reading gives nothing here.')];
  return list.map(([text, differs]) => !differs ? text
    : text ? el('mark', {}, el('span', { class: 'vh' }, ' differs: '), text) : el('mark', { class: 'gap' }, el('span', { class: 'vh' }, ' nothing here ')));
}
function drawReadings(i) {
  const slip = (name, how, r) => el('section', { class: 'slip', 'aria-label': name }, el('h3', {}, name, el('small', {}, how)),
    covered ? el('div', { class: 'foil' }, 'Covered until you have read the page') : el('p', { class: 'value' + (plain(i.marked[r]).length > 60 ? ' long' : '') }, ...pieces(i.marked[r], i.readings.includes(r))));
  const both = !covered && sameText(i);
  $('#readings').replaceChildren(...both ? [slip('Both readings', 'they say the same', 'a')] : [slip('Reading A', 'filled in a form', 'a'), slip('Reading B', 'copied the words', 'b')]);
}
function uncover() {
  if (!covered || !ready) return;
  covered = false;
  draw();
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    for (const s of document.querySelectorAll('.slip')) {
      const foil = el('div', { class: 'foil lift', 'aria-hidden': 'true' });
      foil.addEventListener('animationend', () => foil.remove());
      s.append(foil);
    }
  }
  $('#readings').focus({ preventScroll: true });
  $('#readings').scrollIntoView({ block: 'nearest' });
}

function drawChoices() {
  const i = item();
  if (covered) {
    $('#choices').replaceChildren(el('button', { type: 'button', class: 'main wide', disabled: !ready, onclick: uncover }, 'I have read the page. Show both readings ', el('kbd', {}, 'Space')));
    return;
  }
  // An answer given to another run was about other readings, so no button is marked for it. It still stands in the list of answers.
  const mine = answered(i) && last(i).run === queue.run ? last(i).choice : null, both = sameText(i);
  const button = (choice, key, text, kind) => el('button', { type: 'button', class: kind, disabled: !ready || ('ab'.includes(choice) && !i.readings.includes(choice)), 'aria-pressed': String(mine === choice), onclick: () => choose(choice) }, el('kbd', {}, key), ' ' + text);
  $('#choices').replaceChildren(...both ? [button('a', '1', 'Both are right', 'main wide')] : [button('a', '1', 'A is right', 'main'), button('b', '2', 'B is right', 'main')],
    button('other', '3', 'Something else', 'plain'), button('unreadable', '4', 'It cannot be read', 'plain'));
}

function said(line) {
  if (line.choice === 'undo' || line.choice === 'unreadable') return CHOICE[line.choice];
  return `${CHOICE[line.choice]}: ${line.text || 'the page does not give this'}`;
}
function drawEarlier(i) {
  $('#earlier').hidden = !i.history.length;
  $('#earlier summary').textContent = `Answers so far (${i.history.length})`;
  $('#earlier ol').replaceChildren(...i.history.map(l => el('li', {}, el('b', {}, said(l)), ` ${l.reviewer}, ${l.role}, ${when(l.at)}`)));
}

/* ---------- answering ---------- */
function choose(choice) {
  if (covered || !ready || busy || ('ab'.includes(choice) && !item().readings.includes(choice))) return;
  if (!me) return $('#who').showModal();
  if (choice === 'other') return openOther();
  save(item(), choice);
}

function openOther() {
  const i = item(), f = FIELD[i.field], form = $('#other');
  const typed = i.field === 'action' ? el('select', { id: 'typed' }, el('option', { value: '' }, 'Choose one'), ...Object.entries(queue.actions).map(([k, v]) => el('option', { value: k }, v)))
    : i.field.endsWith('_date') ? el('input', { id: 'typed', type: 'date' })
    : ['drugs', 'acts_on'].includes(i.field) ? el('textarea', { id: 'typed', rows: 3, maxlength: 4000 }) : el('input', { id: 'typed', maxlength: 4000, autocomplete: 'off', spellcheck: 'false' });
  const start = ['drugs', 'acts_on', 'scope', 'notification_no', 'legal_section'].includes(i.field) && ['a', 'b'].filter(r => plain(i.marked[r]))
    .map(r => el('button', { type: 'button', class: 'link', onclick: () => { typed.value = plain(i.marked[r]); typed.focus(); } }, `Start from reading ${r.toUpperCase()}`));
  const none = el('input', { type: 'checkbox', id: 'none', onchange: e => { typed.disabled = e.target.checked; } });
  form.replaceChildren(el('label', { for: 'typed' }, 'What does the page say?'), typed, f.type && el('p', { class: 'hint' }, f.type), start && el('div', { class: 'row' }, ...start),
    i.field !== 'action' && el('label', { class: 'switch' }, none, ' The page does not give this'),
    el('div', { class: 'row' }, el('button', { class: 'main' }, 'Save what I typed'), el('button', { type: 'button', class: 'plain', onclick: closeOther }, 'Back')));
  form.onsubmit = e => {
    e.preventDefault();
    if (!none.checked && !typed.value.trim()) return problem('Type what the page says, or say that the page does not give it.');
    save(i, 'other', none.checked ? null : typed.value);
  };
  form.hidden = false;
  $('#choices').hidden = true;                                           // one way to answer at a time
  form.scrollIntoView({ block: 'nearest' });
  typed.focus();
}
function closeOther() { $('#other').hidden = $('#problem').hidden = true; $('#choices').hidden = false; $('#readings').focus(); }
function problem(text) { $('#problem').textContent = text; $('#problem').hidden = false; }

/** One new line for this value. Only when it is really saved does the desk move on. */
async function save(i, choice, value = null) {
  if (busy) return;
  busy = true;
  const body = { choice, value, reviewer: me.name, role: me.role };
  try {
    if (live) {
      const res = await fetch(`../api/queue/${encodeURIComponent(i.doc_id)}/${i.field}`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }).catch(() => null);
      const got = await res?.json().catch(() => null);
      if (!res?.ok) return problem(`Not saved. ${got?.error || 'The server does not answer. Is it still running?'}`);
      i.history = got.history;
    } else {
      const copied = choice === 'a' || choice === 'b', typed = i.field.endsWith('_date') && value ? longDate(value) : queue.actions[value] ?? value ?? '', text = copied ? plain(i.marked[choice]) : typed;
      const line = { at: new Date().toISOString(), doc_id: i.doc_id, field: i.field, ...body, value: copied ? i[choice] : value, text, run: queue.run };
      if (!store.set(LOCAL, [...store.get(LOCAL, []), line])) return problem('Not saved. This browser does not let the page keep anything.');
      i.history.push(line);
    }
  } finally { busy = false; }
  lastSaved = choice === 'undo' ? null : i;
  $('#saved').textContent = choice === 'undo' ? 'Undone. This value waits again.' : `Saved for ${FIELD[i.field].name.toLowerCase()}, document ${docNo(i)}. `;
  $('.saved').hidden = false;
  $('#undo').hidden = choice === 'undo';
  drawTally();
  if (choice === 'undo') go(queue.items.indexOf(i)); else nextWaiting();
}
function undo() {
  const i = lastSaved || (answered(item()) ? item() : null);
  if (i && me) save(i, 'undo');
}

/* ---------- around the desk ---------- */
function drawTally() {
  const n = queue.items.filter(answered).length, all = queue.items.length;
  $('#tally').replaceChildren(el('b', {}, String(n)), ` of ${all}`, el('span', { class: 'wide-only' }, ' answered'));
  $('#bar').max = all || 1;
  $('#bar').value = n;
}
function drawMe() { $('#open-who').textContent = me ? me.name : 'Your name'; }
function drawRemarks(list) {
  const remarks = queue?.remarks || [];
  list.hidden = !remarks.length;
  list.replaceChildren(...remarks.map(r => el('li', {}, r)));
}
function openList() {
  drawRemarks($('#list-remarks'));
  $('#rows').replaceChildren(...queue.items.map((i, k) => el('tr', {},
    el('td', {}, answered(i) ? i.doc_id : `Document ${docNo(i)}`),
    el('td', {}, el('button', { type: 'button', class: 'link', onclick: () => { $('#list').close(); go(k); } }, FIELD[i.field].name)),
    el('td', {}, answered(i) ? said(last(i)) : 'Waiting'),
    el('td', {}, answered(i) ? `${last(i).reviewer}, ${last(i).role}` : ''))));
  $('#list').showModal();
}
function exportAnswers() {
  const lines = store.get(LOCAL, []).map(l => JSON.stringify(l) + '\n');
  const url = URL.createObjectURL(new Blob(lines, { type: 'application/x-ndjson' }));
  el('a', { href: url, download: 'reviews.jsonl' }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

$('#open-list').onclick = $('#state-list').onclick = openList;
$('#open-keys').onclick = () => $('#keys').showModal();
$('#open-who').onclick = () => { $('#name').value = me?.name || ''; $('#role').value = me?.role || ''; $('#who').showModal(); };
$('#who-form').onsubmit = () => { me = { name: $('#name').value.trim(), role: $('#role').value }; store.set('rp-desk-me', me); drawMe(); };
$('#who').addEventListener('close', () => { if (!$('#desk').hidden) $('#ask').focus({ preventScroll: true }); });
$('#export').onclick = exportAnswers;
$('#back').onclick = () => step(-1);
$('#next').onclick = () => step(1);
$('#undo').onclick = undo;
$('#again').onclick = load;
for (const b of document.querySelectorAll('[data-close]')) b.onclick = () => b.closest('dialog').close();
$('#use-keys').checked = store.get('rp-desk-keys', true);
$('#use-keys').onchange = e => store.set('rp-desk-keys', e.target.checked);

const KEYS = {
  ' ': uncover, 1: () => choose('a'), 2: () => { if (!sameText(item())) choose('b'); }, 3: () => choose('other'), 4: () => choose('unreadable'),
  z: undo, n: () => step(1), p: () => step(-1), '+': () => setZoom(zoom * 1.3), '=': () => setZoom(zoom * 1.3), '-': () => setZoom(zoom / 1.3), 0: () => setZoom(1),
  '[': () => { if (page > 0) showPage(page - 1); }, ']': () => { if (page < item().pages.length - 1) showPage(page + 1); },
};
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('#other').hidden) return closeOther();
  const act = KEYS[e.key.toLowerCase()];
  if (!act || e.ctrlKey || e.metaKey || e.altKey || !$('#use-keys').checked || $('#desk').hidden || document.querySelector('dialog[open]')) return;
  if (e.target.closest('input,textarea,select') || (e.key === ' ' && (!covered || e.target.closest('button,a,summary')))) return;
  e.preventDefault();
  act();
});

load();
