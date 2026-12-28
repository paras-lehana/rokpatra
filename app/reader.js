// Reads a gazette page on the RokPatra server and shows its answer beside the page, field by field, exactly as it came.
// The button that leads here exists only when a server with a reader answered. Nothing that is read here enters the orders on this phone.
import { jobState, pageFile, readPages, sendPages } from './server.js';

const FIELDS = ['notification_no', 'order_date', 'publication_date', 'legal_section', 'action', 'drugs', 'scope', 'acts_on'];
const GROUPS = [['accept', 'rdAccept'], ['review', 'rdReview'], ['abstain', 'rdAbstain']];
const MOST_PAGES = 6, MOST_BYTES = 12e6;
const wait = ms => new Promise(ok => setTimeout(ok, ms));

let last = null, turn = 0;                            // { urls, state, message, answer }: a change of language loses nothing
/** A page that is still being read is forgotten when the person goes elsewhere; a finished answer stays for this visit. */
export function leaveReader() { if (last && last.state !== 'done') { turn++; last = null; } }

export function showReader(ui) {
  const { $, $$, esc, say } = ui, box = $('#v-read'), server = ui.server;
  if (!server?.reader) { box.innerHTML = `<h1 tabindex="-1">${say('rdTitle')}</h1>${server === undefined ? '' : `<p>${say('rdNone')}</p>`}`; return; }
  const picker = (id, key, more) => `<label class="btn file"><input type="file" id="${id}" class="vh" accept="image/png,image/jpeg" ${more}><span>${say(key)}</span></label>`;
  box.innerHTML = `<h1 tabindex="-1">${say('rdTitle')}</h1><p>${say(server.reader === 'patram' ? 'rdPatram' : 'rdCache')}</p><p class="small">${say('rdSent', { host: server.host })}</p>
    <div class="sheet"><div class="btns">${picker('rdpick', 'rdPick', 'multiple')}${server.reader === 'patram' ? picker('rdshot', 'rdPhoto', 'capture="environment"') : ''}</div><p class="small">${say('rdLimits')}</p>
      <p class="err" role="alert" id="rderr" hidden></p><div id="rdknown"></div></div><div id="rdout"></div>`;
  for (const id of ['#rdpick', '#rdshot']) if ($(id)) $(id).onchange = e => { const files = [...e.target.files]; e.target.value = ''; if (files.length) begin(files); };
  readPages(server).then(docs => {
    if (!docs.length || !$('#rdknown')) return;
    $('#rdknown').innerHTML = `<h2>${say('rdKnown')}</h2><div class="btns">${docs.slice(0, 8).map((d, i) => `<button type="button" class="btn" data-doc="${i}" lang="en">${esc(d.id)}</button>`).join('')}</div>`;
    $$('[data-doc]', box).forEach(b => { b.onclick = async () => { try { begin(await Promise.all(docs[b.dataset.doc].pages.map(pageFile))); } catch { ui.setErr('#rderr', ui.t('rdGone')); } }; });
  }).catch(() => { /* without this list the pages can still be chosen by hand */ });
  if (last) draw();

  async function begin(files) {
    ui.setErr('#rderr', files.some(f => !/^image\/(png|jpeg)$/.test(f.type)) ? ui.t('rdType') : files.length > MOST_PAGES || files.reduce((a, f) => a + f.size, 0) > MOST_BYTES ? ui.t('rdTooMany') : '');
    if (!$('#rderr').hidden) return;
    last?.urls.forEach(u => URL.revokeObjectURL(u));
    const me = ++turn, set = more => { if (me === turn) { Object.assign(last, more); draw(); } };
    last = { urls: files.map(f => URL.createObjectURL(f)), state: 'queued' };
    draw(); $('#rdout').scrollIntoView({ block: 'start' });
    try {
      const job = await sendPages(server, files);
      for (let i = 0; me === turn; i++) {
        const a = await jobState(server, job);
        if (me === turn && a.state !== last.state) set({ state: a.state, message: a.message, answer: a });
        if (!['queued', 'running'].includes(a.state)) return;
        await wait(i < 5 ? 400 : 2000);
      }
    } catch (e) { set({ state: 'gone', message: e.message }); }
  }

  /* ---------- the answer ---------- */
  function value(field, v) {
    if (v === null || v === undefined || v === '' || (Array.isArray(v) && !v.length)) return null;
    if (field === 'action') return say('a_' + v);
    if (/_date$/.test(field)) return esc(ui.day(v));
    if (field === 'drugs') return `<ul class="openq" lang="en">${v.map(d => `<li>${esc(d.text ?? d)}</li>`).join('')}</ul>`;
    if (field === 'acts_on') return `<ul class="openq">${v.map(o => `<li><span lang="en">${esc(ui.num(o.notification_no))}</span>${o.date ? `, ${esc(ui.day(o.date))}` : ''}</li>`).join('')}</ul>`;
    return `<span lang="en">${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</span>`;
  }
  /** "readings_differ: the server's sentence (detail)". The server speaks English; in another language our own words come first. */
  function why(r) {
    const [, code, text] = /^(\w+):\s*(.*)$/s.exec(r) ?? [null, '', r];
    return `<li>${ui.lang !== 'en' && ui.t.own('y_' + code) ? `${say('y_' + code)} ` : ''}<span lang="en">${esc(ui.cap(text))}</span></li>`;
  }
  function fieldHtml(field, f) {
    const head = `<h3>${say('f_' + field)}</h3>`, reasons = f?.reasons?.length ? `<ul class="whys">${f.reasons.map(why).join('')}</ul>` : '';
    if (!f) return `<li>${head}<p>${say('rdMissing')}</p></li>`;
    if (f.status === 'accept') return `<li>${head}<div class="val">${value(field, f.value) ?? say('rdNotStated')}</div>${reasons}</li>`;
    const both = `<dl class="ab"><div><dt>${say('rdA')}</dt><dd>${value(field, f.a) ?? say('rdNothing')}</dd></div><div><dt>${say('rdB')}</dt><dd>${value(field, f.b) ?? say('rdNothing')}</dd></div></dl>`;
    return `<li>${head}${f.status === 'abstain' ? `<p>${say('rdLeft')}</p>` : ''}${both}${reasons}</li>`;
  }
  /** A field without a status we know counts as unanswered, never as accepted. */
  const statusOf = f => (GROUPS.some(([g]) => g === f?.status) ? f.status : 'abstain');
  function answerHtml(a) {
    const from = a.source === 'patram' ? say('rdNow', { n: Math.round(a.seconds ?? 0) }) : ['kaggle', 'playground'].includes(a.source) ? say('rdSaved') : say('rdFixture');
    return `<p class="small">${from}${a.run ? ` <span lang="en">${esc(a.run)}</span>` : ''}</p>${GROUPS.map(([name, key]) => {
      const mine = FIELDS.filter(f => statusOf(a.fields?.[f]) === name);
      return `<section class="got ${name}"><h2>${say(key)} <span class="tag">${mine.length}</span></h2>${mine.length ? `<ul>${mine.map(f => fieldHtml(f, a.fields?.[f])).join('')}</ul>` : `<p>${say('rdNoneHere')}</p>`}</section>`;
    }).join('')}`;
  }
  function draw() {
    const out = $('#rdout');
    if (!out || !last) return;
    const { urls, state, message, answer } = last;
    const right = state === 'done' ? answerHtml(answer)
      : state === 'queued' || state === 'running' ? `<p class="busy">${say(state === 'queued' ? 'rdQueued' : 'rdRunning')}</p>`
        : state === 'unknown_page' ? `<h2>${say('rdUnknown')}</h2><p>${say('rdUnknownT')}</p>`
          : state === 'gone' && !message ? `<p>${say('rdGone')}</p>` : `<h2>${say('rdError')}</h2>${message ? `<p lang="en">${esc(message)}</p>` : ''}<p>${say('rdErrorT')}</p>`;
    const label = i => ({ n: i + 1, m: urls.length });
    out.innerHTML = `<div class="sheet beside"><div class="look"><div class="pages" id="rdpages" tabindex="0" role="region" aria-label="${esc(ui.t('proof'))}">${urls.map((u, i) => `<figure><img src="${u}" alt="${esc(ui.t('rdPage', label(i)))}">${urls.length > 1 ? `<figcaption>${say('rdPage', label(i))}</figcaption>` : ''}</figure>`).join('')}</div>
      <button type="button" class="btn" id="rdzoom">${say('rdLarger')}</button></div><div class="says" role="status">${right}</div></div>`;
    $('#rdzoom').onclick = () => { $('#rdzoom').innerHTML = say($('#rdpages').classList.toggle('big') ? 'rdSmaller' : 'rdLarger'); };
  }
}
