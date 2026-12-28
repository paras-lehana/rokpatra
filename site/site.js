import { translate, lang, url, esc, day } from './ui/shell.js';
import { HI, N, BOX, READY } from './words.js';
import { fill } from './answer.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const root = document.documentElement, l = lang();

/* ---------- words ---------- */
// English is what the page already says, so it is read from the page and never kept twice.
const en = {};
for (const e of $$('[data-t]')) en[e.dataset.t] ??= e.textContent;
for (const e of $$('[data-t-label]')) en[e.dataset.tLabel] ??= e.getAttribute('aria-label');
translate({ en, hi: HI });
if (l === 'hi') { for (const e of $$('[data-t-alt]')) e.alt = HI[e.dataset.tAlt]; for (const e of $$('[data-hi]')) e.src = e.dataset.hi; }
for (const e of $$('.soon')) e.hidden = e.dataset.f.split(' ').every(f => READY.includes(Number(f)));
root.classList.remove('wait');

/* ---------- numbers, when there are any ---------- */
const spots = $$('[data-n]');
if (spots.length) fetch(url('ui/facts.json')).then(r => r.ok ? r.json() : null).then(f => {
  if (!f) return;
  const n = v => Number.isFinite(v) ? v.toLocaleString('en-IN') : null, by = f.lines_by_reader ?? {};
  const vars = { covers: f.covers_until && day(f.covers_until), entries: n(f.entries), sources: n(f.sources), text: n(by['text-layer']), ai: n(by['ai-reader']), list: n(by.list), court: n(by.court), patram: n(by.patram), pending: n(by['patram-pending']) };
  for (const e of spots) { const line = fill(N[l][e.dataset.n === 'lines' && !by.patram ? 'lines0' : e.dataset.n], vars); if (line) e.textContent = line; }
}).catch(() => { /* the sentences read well without them */ });

/* ---------- the lens over the 1991 page ---------- */
const stage = $('#stage');
if (stage && root.classList.contains('fx')) {
  const W = 1043, move = $('#move'), ring = $('#ring'), pic = $('.print img', stage);
  const rows = $$('.under g', stage).map(g => ({ x: +g.dataset.x, y: +g.dataset.y, print: g.dataset.p, see: $$('text', g).map(t => [t.textContent, t.classList.contains('w')]) }));
  let at = { x: 0, y: 0 }, row = -1;
  const scale = () => pic.getBoundingClientRect().width / W, tall = () => stage.clientHeight / scale();
  const half = () => { const rim = 7 / scale(); return { x: ring.offsetWidth / scale() / 2 + rim, y: ring.offsetHeight / scale() / 2 + rim }; };
  const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
  function show(i) {
    if (i === row) return;
    row = i;
    const { print, see } = rows[i], printed = print.split(' ');
    const mark = (words, wrong) => words.map((w, k) => wrong(k) ? `<b>${esc(w)}</b>` : esc(w)).join(' ');
    const even = printed.length === see.length;                        // word for word only where both lines have as many words
    $('#r-see').innerHTML = mark(see.map(s => s[0]), k => see[k][1]);
    $('#r-print').innerHTML = mark(printed, k => even && see[k][1]);
    move.value = i;
    move.setAttribute('aria-valuetext', `${$('.read dt').textContent}: ${print}. ${$('.read .see dt').textContent}: ${see.map(s => s[0]).join(' ')}`);
  }
  function to(x, y, glide = false) {
    const h = half();
    at = { x: clamp(x, h.x, W - h.x), y: clamp(y, h.y, tall() - h.y) };
    stage.classList.toggle('glide', glide);
    stage.style.setProperty('--x', at.x.toFixed(1)); stage.style.setProperty('--y', at.y.toFixed(1));
    show(rows.reduce((best, r, i) => Math.abs(r.y - y) < Math.abs(rows[best].y - y) ? i : best, 0));
  }
  const last = () => rows.findLastIndex(r => r.y < tall() - 10);
  const step = i => { i = clamp(i, 0, last()); to(rows[i].x, rows[i].y, true); };
  const spot = e => { const b = stage.getBoundingClientRect(); return [(e.clientX - b.left) / scale(), (e.clientY - b.top) / scale()]; };
  // a mouse moves the lens by hovering; a finger drags the lens itself or taps a place, so the page still scrolls
  stage.addEventListener('pointermove', e => { if (e.pointerType === 'mouse') to(...spot(e)); });
  stage.addEventListener('click', e => { if (e.detail) to(...spot(e), true); });
  let grip = null;
  ring.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse') return; const [x, y] = spot(e); grip = { x: x - at.x, y: y - at.y }; ring.setPointerCapture(e.pointerId); });
  ring.addEventListener('pointermove', e => { if (!grip) return; const [x, y] = spot(e); to(x - grip.x, y - grip.y); });
  for (const end of ['pointerup', 'pointercancel']) ring.addEventListener(end, () => { grip = null; });
  move.addEventListener('keydown', e => {
    const go = { ArrowDown: [0, 1], ArrowUp: [0, -1], ArrowRight: [130, 0], ArrowLeft: [-130, 0] }[e.key];
    if (!go) return;
    e.preventDefault();                                                // the arrows follow the page, not the slider's own up and down
    if (go[1]) step(row + go[1]); else to(at.x + go[0], at.y, true);
  });
  move.addEventListener('input', () => step(+move.value));
  addEventListener('resize', () => to(at.x, at.y));
  move.max = last();
  to(rows[3].x, 270);                                                  // between two printed lines, so neither is cut
}

/* ---------- a real check, loaded when someone reaches for it ---------- */
const form = $('#try');
if (form) {
  const q = $('#q'), out = $('#out'), err = $('#q-err'), empty = out.innerHTML, w = BOX[l];
  let parts;
  const json = path => fetch(url(path)).then(r => { if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); });   // not loadRegistry(): that one remembers a failure, and a second press could never work
  const load = () => parts ??= Promise.all([import(url('app/engine.js')), import(url('app/strings.js')), import(url('ui/status.js')), import('./answer.js'), json('app/registry.json'), json('app/assets.json')])
    .catch(e => { parts = null; throw e; });
  form.addEventListener('focusin', () => load().catch(() => { /* told on the button press */ }), { once: true });
  const fail = text => { err.textContent = text ?? ''; err.hidden = !text; if (text) q.setAttribute('aria-invalid', 'true'); else q.removeAttribute('aria-invalid'); };
  async function run() {
    const text = q.value.trim(), go = $('button', form);
    fail();
    go.setAttribute('aria-busy', 'true');
    try {
      const [engine, strings, status, words, registry, assets] = await load();
      const t = strings.translator(l), typed = engine.parseQuery(engine.plainPack(text), registry.aliases);
      if (!typed.number && !typed.ingredients.length) { out.innerHTML = empty; fail(t('needOne')); q.focus(); return; }
      const r = engine.check(engine.plainPack(text), registry), x = words.explain(r, typed, registry, t, day, engine.GROUP_NAMES), key = status.answerKey(r), e = x.entry;
      const cells = typed.number ? [text] : typed.ingredients.map(words.shown), size = assets.proofs[e?.proof?.img];
      const near = Object.values(x.near ?? {}).flat();
      out.innerHTML = `<div class="strip"><ul class="cells" lang="en">${cells.map(c => `<li><b>${esc(c)}</b></li>`).join('')}</ul></div>
        <article class="ans ${status.STATUS[key].tone || 'grey'}">
          <div class="ans-top"><h3>${status.statusHtml(key, l)}</h3><p>${esc(x.say)}</p>${x.note ? `<p>${esc(x.note)}</p>` : ''}</div>
          ${x.asks?.length ? `<ul class="asks">${x.asks.map(a => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
          ${near.length ? `<div class="chips">${near.map(n => `<button type="button" class="chip" data-q="${esc(n)}">${esc(w.use.replace('{drug}', n))}</button>`).join('')}</div>` : ''}
          ${e ? `<div class="quote gaz"><blockquote lang="en">${esc(e.text)}</blockquote><cite>${esc(e.no)}, ${esc(day(e.date))}${e.proof?.page ? `, ${esc(t('page', { n: e.proof.page }))}` : ''}</cite></div>` : ''}
          ${size ? `<img src="${esc(url('app/' + e.proof.img))}" width="${Number(size[0])}" height="${Number(size[1])}" alt="${esc(t('proofAlt', { no: e.no, date: day(e.date) }))}">` : ''}
          <p class="never">${esc(t('safety'))}</p>
          <p class="more"><a class="btn" href="${esc(words.appLink(text, typed))}">${esc(x.asks?.length ? t('answer') : w.full)}</a><span class="small">${esc(t('dataUpTo', { date: day(registry.covers_until) }))}</span></p>
        </article>`;
      if (innerWidth < 900) out.scrollIntoView({ block: 'start', behavior: root.classList.contains('fx') ? 'smooth' : 'auto' });
    } catch { fail(w.loadFail); } finally { go.removeAttribute('aria-busy'); }
  }
  form.addEventListener('submit', e => { e.preventDefault(); run(); });
  $('#check').addEventListener('click', e => { const b = e.target.closest('[data-q]'); if (b) { q.value = b.dataset.q; run(); } });
  q.addEventListener('input', () => { if (!err.hidden) fail(); });
}

/* ---------- the diabetes tablet: the last step above the middle of the screen sets the stage ---------- */
const story = $('#story');
if (story && root.classList.contains('fx')) {
  const stamp = $('#stamp'), steps = $$('#steps li');
  const set = li => {
    if (story.dataset.step === li.dataset.step) return;
    story.dataset.step = li.dataset.step;
    stamp.replaceChildren($('.st', li).cloneNode(true));
  };
  // worked out from the places, because a jump down the page passes over steps that never cross the middle
  const see = new IntersectionObserver(() => set(steps.findLast(s => s.getBoundingClientRect().top < innerHeight * .56) ?? steps[0]), { rootMargin: '-55% 0px -44% 0px' });
  steps.forEach(s => see.observe(s));
  set(steps[0]);
}

/* ---------- six people: one question is always open ---------- */
for (const s of $$('#six summary')) s.addEventListener('click', e => { if (s.parentElement.open) e.preventDefault(); });

/* ---------- from a computer to the phone: a code to scan, drawn here when the end of the page comes near ---------- */
const qr = $('#qr');
if (qr && matchMedia('(min-width:900px)').matches && !/^(localhost|127\.|\[)/.test(location.hostname)) new IntersectionObserver(async ([e], seen) => {
  if (!e.isIntersecting) return;
  seen.disconnect();
  const { qrSvg } = await import(url('ui/qr.js'));
  $('span', qr).innerHTML = qrSvg(url('app/'), { label: $('figcaption', qr).textContent });
  qr.classList.add('on');
}, { rootMargin: '600px' }).observe(qr);
