// The ask room: one question, one answer with its orders; and the reply a phone without the app would get.
import { translate, loadRegistry, lang, esc, url } from '../../ui/shell.js';
import { answerKey, statusHtml } from '../../ui/status.js';
import { listen, voiceSupported } from '../../app/voice.js';
import { unitName } from '../../app/engine.js';
import { ask, cap, day as dayIn, language, limitWords, opened, period, read, terms, tidy } from '../lib/ask.js';
import { reply, measure } from '../lib/message.js';
import { ours } from '../orders/words.js';
import { WORDS, QUESTIONS, MESSAGES } from './words.js';

const t = translate(WORDS), page = lang(), $ = id => document.getElementById(id), day = iso => dayIn(iso, page);
const FEW = 8;                                                            // rows shown before "Show more"
const [box, out, note, go, mic] = ['q', 'answer', 'note', 'go', 'mic'].map($);
document.title = `${t('h1')}: RokPatra`;

const passages = fetch(new URL('passages.json', import.meta.url)).then(r => { if (!r.ok) throw new Error(`passages.json: ${r.status}`); return r.json(); });
const files = Promise.all([loadRegistry(), passages]);
files.catch(() => {});                                                    // told when a question is asked

/* ---------- the answer ---------- */
const room = id => esc(url('work/orders/#' + encodeURIComponent(id)));
/** The registry entry an order belongs to: its own, or one whose chain it changed. */
const holder = (registry, no, date) => registry.entries.find(e => e.id.split('#')[0] === `${no}|${date}`) ?? registry.entries.find(e => e.chain.some(s => s.no === no && s.date === date));

const marked = (text, wanted) => text.split(/([\p{L}\p{N}]+)/u).map((w, i) => i % 2 && w.length > 3 && wanted(w) ? `<mark>${esc(w)}</mark>` : esc(w)).join('');

function quote(q, registry, wanted) {
  const held = holder(registry, q.no, q.date), name = held ? `<a href="${room(held.id)}">${esc(q.no)}</a>` : `<b>${esc(q.no)}</b>`;
  return `<figure class="quote gaz"><blockquote lang="en">${marked(q.text, wanted)}</blockquote>
<figcaption class="cite">${q.draft ? `<span class="tag">${t('draft')}</span>` : ''}<span>${name}, ${esc(day(q.date))}, ${t('page', { n: +q.page })}</span>
${/^https:\/\//.test(q.url) ? `<a href="${esc(q.url)}#page=${+q.page}" target="_blank" rel="noopener noreferrer">${t('pdf')}</a>` : ''}
${q.also ? `<span>${t(q.also === 1 ? 'also1' : 'also', { n: q.also })}</span>` : ''}</figcaption></figure>`;
}

function table(rows, registry, on) {
  const byId = new Map(registry.entries.map(e => [e.id, e])), timed = rows.some(r => r.when);
  const line = (r, n) => {
    const at = byId.get(r.id)?.chain.find(s => s.no === r.no && s.page)?.page, step = timed && ours(r.what, page), where = [r.when !== r.date && day(r.date), at && t('page', { n: +at })], limits = cap(limitWords(byId.get(r.id), page).slice(2));      // what the printed name leaves out: animals that give food, import only
    return `<tr${n >= FEW ? ' hidden' : ''}>${timed ? `<td><b class="num">${esc(day(r.when))}</b><span class="sub" lang="${step.lang}">${esc(step.text)}</span></td>` : ''}
<td><span class="drug" lang="en">${esc(r.text)}</span>${limits && `<span class="sub">${esc(limits)}</span>`}</td>
<td><a href="${room(r.id)}">${esc(r.no)}</a>${where.filter(Boolean).map(w => `<span class="sub num">${esc(w)}</span>`).join('')}</td>
<td>${statusHtml(r.status, page)}${r.when === r.since ? '' : `<span class="sub num">${esc(t('since', { date: day(r.since) }))}</span>`}</td></tr>`;
  };
  return `<table class="tbl${timed ? ' timed' : ''}"><caption class="vh">${t('caption')}</caption><thead><tr>${[timed && 'change', 'drug', 'order', 'status'].filter(Boolean).map(k => `<th scope="col">${k === 'status' && on ? esc(day(on)) : t(k)}</th>`).join('')}</tr></thead>
<tbody>${rows.map(line).join('')}</tbody></table>${rows.length > FEW ? `<div class="acts"><button type="button" class="btn" data-more>${t('more', { n: rows.length - FEW })}</button></div>` : ''}`;
}

/** The address of the check page with everything the question said: names, strengths, form and person or animal. */
function checkPage(a, question, registry) {
  const { form, release, coat, age, species, animal, child } = read(period(opened(tidy(question), registry)[0], registry.built_on)[1], registry);      // the same line that ask() reads
  const who = species === 'animal' ? 'animal' : age >= 18 ? 'adult' : age != null || child ? 'child' : null;
  const amount = s => Array.isArray(s) ? s.map(amount).join('/') : `${s.op === '=' ? '' : `${s.op} `}${s.value} ${unitName(s.unit)}`;      // "above 100 mg" stays above
  const said = { q: a.check.ingredients.map(i => i.name + (i.strength ? ` ${amount(i.strength)}` : '')).join(' + '), who, age: who === 'child' && age != null ? Math.floor(age) : null, form, rel: release, coat, animal: who === 'animal' ? animal : null };
  return 'app/#/answer?' + new URLSearchParams(Object.entries(said).filter(([, x]) => x != null));
}

/** What can be asked next: the printed reason, a name that was nearly right, or the missing details. */
function next(a, question, registry, held) {
  const again = [], [top] = a.rows;
  const whyOf = r => page === 'hi' ? `${r.no} ${r.date.slice(0, 4)} क्यों?` : `Why ${r.no} of ${r.date.slice(0, 4)}?`;
  if (['MATCH', 'CONDITIONAL'].includes(a.check?.result) && top && ask(whyOf(top), registry, held).key === 'why') again.push(`<button type="button" class="btn" data-ask="${esc(whyOf(top))}">${esc(t('why', { no: top.no }))}</button>`);
  if (a.key === 'depends' && !a.on) {                                     // Check answers for today only, so a question about a past day stays here
    again.unshift(`<a class="btn main" href="${esc(url(checkPage(a, question, registry)))}">${t('detail')}</a>`);
  }
  const names = Object.entries(a.check?.suggestions ?? {}).flatMap(([wrong, near]) => near.slice(0, 3).map(name => `<button type="button" class="chip" data-wrong="${esc(wrong)}" data-name="${esc(name)}">${esc(cap(name))}</button>`));
  return (names.length ? `<div class="chips" role="group" aria-label="${t('mean')}">${names.join('')}</div>` : '') + (again.length ? `<div class="acts">${again.join('')}</div>` : '');
}

function show(a, question, registry, held, said) {
  const { kind, key, rows, quotes: lines } = a, stems = new Set(terms(question).filter(s => !/^\d/.test(s))), word = a.text.split(':')[0].toLowerCase();
  const wanted = key === 'word' ? w => word.includes(w.toLowerCase()) : w => stems.has(terms(w)[0]) || [...stems].some(s => s.length > 5 && w.toLowerCase().startsWith(s));
  const sure = kind === 'check' && a.check.result === 'MATCH' && a.check.matches.some(m => m.applies !== 'yes') ? new Set(a.check.matches.filter(m => m.applies === 'yes').map(m => m.id)) : null;
  const main = sure ? rows.filter(r => sure.has(r.id)) : rows, others = sure ? rows.filter(r => !sure.has(r.id)) : [];
  const from = key === 'word' ? t('word') : key === 'advice' ? t('person') : ['unread', 'quote', 'several', 'odd_day'].includes(key) ? '' : kind === 'none' ? t('no_answer') : lines.length ? t('quoted', { no: lines[0].no }) : t('from');
  const mark = kind === 'check' && !['twice', 'many', 'outside'].includes(key) ? statusHtml(answerKey(a.check), page) : '';
  out.innerHTML = `${from && `<p class="from">${esc(from)}</p>`}${mark}<p class="say" lang="${said}">${esc(a.text)}</p>
${lines.length ? `${key === 'word' ? `<h3>${t('used')}</h3>` : ''}<div>${lines.map(q => quote(q, registry, wanted)).join('')}</div>` : ''}
${rows.length ? `${kind === 'quote' ? `<h3>${t(rows.length > 1 ? 'about_n' : 'about')}</h3>` : ''}<div>${table(main, registry, a.on)}</div>` : ''}
${others.length ? `<h3>${t('others')}</h3><div>${table(others, registry, a.on)}</div>` : ''}
${kind === 'check' ? next(a, question, registry, held) + (rows.length ? `<p class="small">${t('safety')}</p>` : '') : ''}${a.total > rows.length ? `<p><a href="${esc(url('work/orders/'))}">${t('all')}</a></p>` : ''}`;
  out.hidden = false;
}

function failed(place) {
  place.innerHTML = `<p class="say">${t('failed')}</p><button type="button" class="btn" data-reload>${t('again')}</button>`;
  place.hidden = false;
}

let turn = 0;
async function answer(question, { keep = true } = {}) {
  const mine = ++turn;
  box.value = question; note.textContent = '';
  if (keep && new URLSearchParams(location.search).get('q') !== question) history.pushState(null, '', '?q=' + encodeURIComponent(question));
  go.setAttribute('aria-busy', 'true');
  try {
    const [registry, held] = await files;
    await new Promise(done => setTimeout(done, 20));                      // lets the button show that it is working
    if (mine !== turn) return;
    const said = page === 'hi' ? 'hi' : language(question), a = ask(question, registry, held, null, said);
    if (a.key === 'empty' || a.key === 'long') { out.hidden = true; note.textContent = a.text; return; }
    show(a, question, registry, held, said);
    if ($('ask').getBoundingClientRect().top < 60 || out.getBoundingClientRect().top > innerHeight * .8) $('ask').scrollIntoView();
  } catch (e) {
    console.error(e);
    if (mine === turn) failed(out);
  } finally {
    if (mine === turn) go.removeAttribute('aria-busy');
    document.body.classList.toggle('answered', !out.hidden);
    document.body.classList.remove('first');
  }
}

$('ask').onsubmit = e => {
  e.preventDefault();
  quiet();
  const question = box.value.trim();
  if (!question) { note.textContent = t('empty'); box.focus(); return; }
  if (matchMedia('(pointer:coarse)').matches) box.blur();                 // puts the keyboard away, so the answer is in view
  answer(question);
};
for (const [field, form] of [[box, $('ask')], [$('m'), $('send')]]) field.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } };
document.addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  const { ask: question, name, wrong } = b.dataset;
  if (question) answer(question);
  else if (name) {
    const at = box.value.toLowerCase().indexOf(wrong);
    answer(at < 0 ? name : box.value.slice(0, at) + name + box.value.slice(at + wrong.length));
  } else if ('more' in b.dataset) {
    const hidden = [...b.closest('.acts').previousElementSibling.querySelectorAll('tr[hidden]')];
    hidden.forEach(r => { r.hidden = false; });
    hidden[0].querySelector('a').focus({ preventScroll: true });
    b.remove();
  } else if ('reload' in b.dataset) location.reload();
});
function fromAddress() {
  const question = (new URLSearchParams(location.search).get('q') ?? '').slice(0, 600);
  if (question.trim()) return answer(question, { keep: false });
  turn++; box.value = ''; out.hidden = true; document.body.classList.remove('answered', 'first');
}
addEventListener('popstate', fromAddress);

$('tries').innerHTML = QUESTIONS[page].map(q => `<li><button type="button" data-ask="${esc(q)}">${esc(q)}</button></li>`).join('');

/* ---------- a spoken question ---------- */
let stop = null;
function quiet(words = '') {
  stop?.(); stop = null;
  mic.setAttribute('aria-pressed', 'false'); mic.lastElementChild.textContent = t('speak'); note.textContent = words;
}
mic.hidden = !voiceSupported();
mic.onclick = () => {
  if (stop) return quiet();
  mic.setAttribute('aria-pressed', 'true'); mic.lastElementChild.textContent = t('stop'); note.textContent = t('listening');
  stop = listen({
    lang: page === 'hi' ? 'hi-IN' : 'en-IN',
    partial: words => { box.value = words; },
    done: words => { quiet(t('heard')); box.value = words; go.focus(); },
    fail: why => quiet(t(why === 'not-allowed' ? 'no_mic' : why === 'network' ? 'no_net' : 'no_speech')),
  });
};

/* ---------- a phone with no app ---------- */
async function send(text) {
  const talk = $('talk');
  try {
    const r = reply(text, await loadRegistry());
    talk.innerHTML = `<p class="lab">${t('you')}</p><p class="out">${esc(text)}</p><p class="lab">${t('reply')}</p><p class="back" lang="${r.lang}">${esc(r.text)}</p><p class="count num">${t('count', { n: measure(r.text)[0], p: r.parts })}</p>`;
    talk.scrollTop = 0;
  } catch (e) {
    console.error(e);
    failed(talk);
  }
}
$('send').onsubmit = e => { e.preventDefault(); const text = $('m').value.trim(); if (text) { send(text); $('m').value = ''; } $('m').focus(); };
$('texts').innerHTML = MESSAGES[page].map(m => `<button type="button" class="chip">${esc(m)}</button>`).join('');
$('texts').onclick = e => { const b = e.target.closest('button'); if (b) send(b.textContent); };

loadRegistry().then(r => { $('upto').textContent = t('upto', { n: r.sources_count, date: day(r.covers_until) }); }, () => {});
send(MESSAGES[page][0]);
document.body.classList.toggle('first', new URLSearchParams(location.search).has('q'));
document.documentElement.classList.add('ready');
fromAddress();
