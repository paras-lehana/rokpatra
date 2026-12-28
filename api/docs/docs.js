// The API page, written from openapi.json. The examples in that file are real answers, so this page also works where no server runs.
import { day, esc, lang, toast, translate } from '../../ui/shell.js';
import { S, hindi } from './words.js';

const t = translate(S), $ = id => document.getElementById(id);
const say = text => esc(lang() === 'hi' ? hindi[text] ?? text : text);          // a line of openapi.json, in the language of the page
const ROOT = new URL('../../', import.meta.url), at = path => new URL(path.slice(1), ROOT).href;
const LONGEST = 40_000;                                                        // letters of an answer that are shown
const ARROW = '<svg class="arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
const json = x => esc(JSON.stringify(x, null, 2)).replace(/^( *)(&quot;.*?&quot;):/gm, '$1<i>$2</i>:');
let spec;

const deref = s => s?.$ref ? spec.components.schemas[s.$ref.split('/').pop()] : s ?? {};
/** The schema that says something, out of "this or null". */
const real = s => { const all = (s?.anyOf ?? [s]).filter(x => x?.type !== 'null'); return { ...deref(all[0]), one: all.length === 1 }; };
const kind = s => {
  const r = real(s);
  if (r.enum) return r.enum.join(' | ');
  if (r.const) return r.const;
  if (r.type === 'array') return t('listOf', { what: kind(r.items) });
  return t('k_' + (r.format === 'date' ? 'date' : r.properties ? 'object' : r.type ?? 'any'));
};

/** Every field of an answer as one flat list: matches[].source.page */
function fields(schema, before = '', deep = 0) {
  const r = real(schema);
  if (r.type === 'array') return fields(r.items, before && before + '[]', deep);
  if (!r.properties || deep > 3) return [];
  return Object.entries(r.properties).flatMap(([name, s]) => {
    const path = before ? `${before}.${name}` : name;
    return [[path, kind(s), s.description ?? real(s).description], ...fields(s, path, deep + 1)];
  });
}
const released = () => spec.paths['/api/v1/releases'].get.responses[200].content['application/json'].example?.releases.length;
const list = rows => `<dl class="fields">${rows.map(([name, what, text]) => `<div><dt><code>${esc(name)}</code> <small>${esc(what)}</small></dt><dd>${text ? say(text) : ''}</dd></div>`).join('')}</dl>`;

function input(p, id, live) {
  const r = real(p.schema), value = p.example ?? '', off = live ? '' : ' disabled';
  if (r.enum) return `<select class="in" id="${id}" name="${esc(p.name)}"${off}><option value=""></option>${r.enum.map(v => `<option${v === value ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
  const type = r.format === 'date' ? 'date' : /integer|number/.test(r.type) ? 'number' : 'text';
  return `<input class="in" id="${id}" name="${esc(p.name)}" type="${type}" value="${esc(value)}" autocomplete="off" spellcheck="false"${type === 'number' ? ' step="any"' : ''}${off}>`;
}

function endpoint([path, method, work], live) {
  const id = `${method}-${path.replace(/^\/(api\/v1\/)?/, '').replace(/\W+/g, '-').replace(/-$/, '')}`;
  const head = `<span class="how ${method}">${method.toUpperCase()}</span><span class="path">${esc(path)}</span><span class="does">${say(work.summary)}</span>`;
  const answer = work.responses[200] ?? work.responses[202], made = answer?.content?.['application/json'];
  if (!made?.schema) return { id, path, method, html: `<div class="ep row" id="${id}">${head}${path.endsWith('releases.jsonl') && !released() ? '' : `<a class="btn" href="${esc(at(path))}">${t('open')}</a>`}</div>` };
  const tryIt = live && !['Reading', 'Review desk'].includes(work.tags[0]);     // those are for the pages of this server
  const body = work.requestBody && (work.requestBody.content['application/json'] ?? {}), asks = work.parameters ?? [], sample = body?.example ?? real(body?.schema).examples?.[0];
  const rows = asks.map((p, n) => `<div class="f"><label for="${id}-${n}"><code>${esc(p.name)}</code> <small>${esc([real(p.schema).enum ? '' : kind(p.schema), p.required ? t('needed') : ''].filter(Boolean).join(', '))}</small></label>${input(p, `${id}-${n}`, tryIt)}<p>${say(p.description ?? '')}</p></div>`);
  if (sample) rows.push(`<div class="f"><label for="${id}-body">${t('body')}</label><textarea class="in" id="${id}-body" name="body" rows="9" spellcheck="false"${tryIt ? '' : ' disabled'}>${esc(JSON.stringify(sample, null, 2))}</textarea></div>`);
  const sent = body?.schema && fields(body.schema), codes = Object.entries(work.responses).filter(([code]) => code >= 400);
  return { id, path, method, html: `<details class="ep" id="${id}" data-path="${esc(path)}" data-how="${method}"><summary>${head}${ARROW}</summary><div class="in-ep">
<form class="asks" novalidate>${rows.join('') || `<p class="small">${t(body ? 'raw' : 'noAsk')}</p>`}${tryIt ? `<div class="acts"><button class="btn main">${t('send')}</button><button class="btn" type="button" data-curl>${t('curl')}</button></div>` : ''}</form>
<div class="got"><div class="got-head"><h4>${t(made.example === undefined ? 'fields' : 'example')}</h4></div>${made.example === undefined ? list(fields(made.schema)) : `<pre class="code" tabindex="0">${json(made.example)}</pre>`}</div>
<details class="more"><summary>${t('all')}</summary>${sent?.length ? `<h4>${t('ask')}</h4>${list(sent)}` : ''}${made.example === undefined ? '' : `<h4>${t('fields')}</h4>${list(fields(made.schema))}`}<h4>${t('wrong')}</h4>${list(codes.map(([code, r]) => [code, '', r.description]))}</details>
</div></details>` };
}

/** What the form asks, as {url, options, curl}. */
function question(ep) {
  const form = ep.querySelector('form'), how = ep.dataset.how.toUpperCase(), query = new URLSearchParams();
  let path = ep.dataset.path;
  for (const e of form.querySelectorAll('.in:not([name=body])')) {
    const value = e.value.trim(), slot = `{${e.name}}`;
    if (path.includes(slot)) path = path.replace(slot, () => encodeURIComponent(value).replace(/[()'!*]/g, c => '%' + c.charCodeAt(0).toString(16)));
    else if (value) query.set(e.name, value);
  }
  const url = at(path) + (query.size ? '?' + query : ''), body = form.elements.body?.value;
  if (body === undefined) return { url, options: {}, curl: `curl "${url}"` };
  return { url, options: { method: how, headers: { 'Content-Type': 'application/json' }, body }, curl: `curl "${url}" -H "Content-Type: application/json" -d '${body.replace(/'/g, "'\\''")}'` };
}

async function send(ep) {
  const { url, options } = question(ep), button = ep.querySelector('form .main'), got = ep.querySelector('.got');
  button.setAttribute('aria-busy', 'true'); button.disabled = true;
  const start = performance.now();
  let head, text, bad = true;
  try {
    const r = await fetch(url, options);
    text = await r.text(); bad = !r.ok;
    try { text = JSON.stringify(JSON.parse(text), null, 2); } catch { /* shown as it came */ }
    head = `${r.status} · ${t('took', { n: Math.round(performance.now() - start) })}`;
  } catch { head = t('noAnswer'); }
  const cut = text?.length > LONGEST;
  got.innerHTML = `<div class="got-head" role="status"><h4${bad ? ' class="bad"' : ''}>${esc(t(bad ? 'refused' : 'answer'))}</h4><span class="small num">${esc(head)}</span></div>${text ? `<pre class="code" tabindex="0">${esc(text.slice(0, LONGEST)).replace(/^( *)(&quot;.*?&quot;):/gm, '$1<i>$2</i>:')}</pre>` : ''}${cut ? `<p class="small">${esc(t('cut', { n: LONGEST.toLocaleString('en-IN') }))}</p>` : ''}`;
  button.removeAttribute('aria-busy'); button.disabled = false;
}

const copy = text => navigator.clipboard.writeText(text).then(() => toast(t('copied')), () => toast(t('noCopy')));

const MCP = JSON.stringify({ mcpServers: { rokpatra: { command: 'python', args: ['/path/to/rokpatra/rokpatra_mcp.py'] } } }, null, 2);
const mcp = () => `<section class="part" id="mcp"><h2>${t('mcpT')}</h2><p>${t('mcpSay')}</p><div class="panel mcp">
<div class="got"><div class="got-head"><h4>${t('mcpSet')}</h4><button class="btn" type="button" data-mcp>${t('copy')}</button></div><pre class="code" tabindex="0">${json(JSON.parse(MCP))}</pre></div>
<div><h4>${t('mcpTools')}</h4><dl class="fields">${['check_medicine', 'get_order', 'orders_changed_since', 'search_orders'].map(n => `<div><dt><code>${n}</code></dt><dd>${t(n)}</dd></div>`).join('')}</dl></div></div></section>`;

function show(live) {
  const all = Object.entries(spec.paths).flatMap(([path, works]) => Object.entries(works).map(([method, work]) => [path, method, work]));
  const parts = spec.tags.map((tag, n) => ({ id: 'part-' + (n + 1), tag, eps: all.filter(([, , w]) => w.tags[0] === tag.name).map(x => endpoint(x, live)) }));
  $('toc').innerHTML = `<ul>${parts.map(p => `<li><a class="group" href="#${p.id}">${t(p.tag.name)}</a><ul>${p.eps.map(e => `<li><a href="#${e.id}">${e.method === 'post' ? 'POST ' : ''}${esc(e.path.replace('/api/v1', ''))}</a></li>`).join('')}</ul></li>`).join('')}<li><a class="group" href="#mcp">${t('mcpT')}</a></li></ul>`;
  $('body').removeAttribute('aria-live');
  $('body').innerHTML = (live ? '' : `<p class="hatch">${t('noServer')}</p>`) + parts.map(p => `<section class="part" id="${p.id}"><h2>${t(p.tag.name)}</h2><p>${say(p.tag.description)}</p><div class="eps">${p.eps.map(e => e.html).join('')}</div></section>`).join('') + mcp();
  const h = spec.paths['/api/v1/health'].get.responses[200].content['application/json'].example;
  if (h.covers_until) $('upto').textContent = t('upto', { date: day(h.covers_until), n: h.entries, m: h.orders_read });
  $('logs').hidden = !live;
  const go = () => {
    const target = location.hash && document.getElementById(location.hash.slice(1));
    if (target?.matches('details')) target.open = true;
    target?.scrollIntoView();
  };
  if (location.hash) go(); else document.querySelector('#get-check').open = true;
  addEventListener('hashchange', go);
}

document.addEventListener('submit', e => { e.preventDefault(); const ep = e.target.closest('.ep'); if (ep) send(ep); });
document.addEventListener('click', e => {
  if (e.target.closest('[data-curl]')) copy(question(e.target.closest('.ep')).curl);
  if (e.target.closest('[data-mcp]')) copy(MCP);
  const link = e.target.closest('.toc a');
  if (link?.hash === location.hash) document.querySelector(link.hash + ':is(details)')?.setAttribute('open', '');
});
document.title = `${t('title')} | RokPatra`;

try {
  const r = await fetch('../v1/openapi.json');
  if (!r.ok) throw new Error(r.status);
  spec = await r.json();
  show(!spec['x-no-server']);
} catch (why) {
  console.error(why);
  $('body').parentElement.classList.add('failed');
  $('body').innerHTML = `<p class="err">${t('failed')}</p><p><a class="btn" href="">${t('again')}</a></p>`;
}
