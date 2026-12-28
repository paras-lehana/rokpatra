// work/lib/ask.js and work/lib/message.js: the shared cases, the same answers as Python, and the words of the ask room.
// The comparison needs Python (PYTHON=<path>, default "python", standard library only). SEED=<n> tries other questions.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { check } from '../../app/engine.js';
import { WORDS_OF, ask, language } from '../../work/lib/ask.js';
import { reply, measure } from '../../work/lib/message.js';
import { WORDS, QUESTIONS, MESSAGES } from '../../work/ask/words.js';

const root = fileURLToPath(new URL('../../', import.meta.url)), json = file => JSON.parse(readFileSync(root + file, 'utf8'));
const reg = json('app/registry.json'), pages = json('work/ask/passages.json');
const { cases: questions, everyday_hindi: hindi } = json('data/ask_cases.json'), messages = json('data/message_cases.json').cases;
const long = (text, chars) => chars ? text.repeat(Math.floor(chars / text.length) + 1).slice(0, chars) : text;

for (const c of questions) test(`ask: ${c.id}`, () => {
  const q = long(c.question, c.chars), a = ask(q, reg, pages, c.on ?? null, c.lang ?? null), want = c.expect, [row] = a.rows, [quote] = a.quotes;
  const got = { kind: a.kind, key: a.key, first: row?.no, status: row?.status, rows: a.rows.length, quotes: a.quotes.length, quote: quote?.no, page: quote?.page, lang_is: c.lang ?? language(q) };
  for (const k of Object.keys(got)) if (k in want) assert.equal(got[k], want[k], `${k}: ${a.text}`);
  for (const w of want.text_has ?? []) assert.ok(a.text.includes(w), a.text);
  assert.ok(!want.quote_has || quote.text.includes(want.quote_has), quote?.text);
});

for (const c of messages) test(`message: ${c.id}`, () => {
  const r = reply(long(c.text, c.chars), reg, c.lang ?? null), want = c.expect;
  assert.equal(r.result, want.result, r.text);
  assert.ok(r.parts <= (want.parts ?? 2) && r.parts === measure(r.text)[1], r.text);
  assert.equal(r.lang, want.lang_is ?? r.lang);
  for (const w of want.has ?? []) assert.ok(r.text.includes(w), r.text);
  for (const w of want.lacks ?? []) assert.ok(!r.text.includes(w), r.text);
});

test('everyday Hindi sentences name the ban', () => {
  assert.ok(hindi.sentences.length >= 100);
  for (const q of hindi.sentences) {
    assert.equal(ask(q, reg, pages).rows[0]?.status, 'prohibited', q);
    assert.ok(reply(q, reg).text.includes(hindi.order), q);
  }
});

test('a list for a day we have not read yet gives the position on the last day we have', () => {
  const last = reg.covers_until, after = new Date(Date.parse(last) + 864e5).toISOString().slice(0, 10), { total } = ask('which medicines are banned today', reg, pages);
  for (const day of [last, after, reg.built_on]) for (const q of [`which medicines are banned on ${day}`, `${day} को कौन सी दवाएँ बंद हैं`]) {
    const a = ask(q, reg, pages);
    assert.deepEqual([a.kind, a.total, a.on], ['list', total, null], a.text);
  }
});

test('no word of the lists stops the answer', () => {
  const words = new Set([...Object.values(WORDS_OF).flatMap(l => [...l]), ...'gel soap kit dry bacha shrimp child excipient syrup drops cream injection'.split(' ')]);
  for (const w of words) assert.ok(ask(`nimesulide ${w}/tablet`, reg, pages).text && reply(`nimesulide ${w}, 3 tablets`, reg).text, w);      // "nimesulide gel/tablet" once gave no answer at all
});

const python = process.env.PYTHON || 'python', none = spawnSync(python, ['--version'], { timeout: 15000 }).status !== 0 ? 'no Python' : false;
const RUN = `import json, sys
sys.dont_write_bytecode = True
root = sys.argv[1]; sys.path.insert(0, root)
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
from rokpatra.messages import reply
from rokpatra.search import ask
load = lambda f: json.load(open(root + f, encoding="utf-8"))
reg, pages, asked = load("app/registry.json"), load("work/ask/passages.json"), json.load(sys.stdin)
json.dump([[ask(q, reg, pages, on, lang), reply(q, reg, lang, on)] for q, on, lang in asked], sys.stdout, ensure_ascii=False)`;

test('Python and JavaScript give the same whole answers', { skip: none }, () => {
  let seed = Number(process.env.SEED || 7);
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648, pick = a => a[Math.floor(rnd() * a.length)];
  const names = [...new Set(reg.entries.flatMap(e => e.ingredients.map(i => i.name))), 'निमेसुलाइड', 'पैरासिटामोल', 'nimesulid', 'xyzol', 'fever', 'import', 'mother'];
  const shapes = ['{a}', '{a} {n} mg tablet', '{a} {n} {b} {n}', 'is {a} + {b} banned?', 'why was {a} banned', '{a} क्यों बंद है', '{a} ke aadesh', 'orders on {a} and {b}', 'orders on {a} since {y}', 'what changed since {m} {y}', '{y} me kya badla',
    'orders between {y} and {y}', '{no}', '{no} {y}', 'why {no}', 'what does {no} say about {w}', '{w} {w}', '{w} {w} {w} on {a}', 'which {w} were banned for animals', 'what did courts do about {a} in {y}', '{a} syrup {k} years', '{a} for cow {w}', 'Each tablet contains {a} IP {n} mg, {b} {n} mg'];
  const words = [...new Set(pages.passages.slice(0, 400).flatMap(p => p.t.match(/[A-Za-z]{4,}/g) ?? []))];
  const make = shape => shape.replace(/\{(\w+)\}/g, (_, k) => ({ a: pick(names), b: pick(names), n: pick([1, 5, 15, 50, 100, 200, 500, 0.5, 850]), y: 1983 + Math.floor(rnd() * 45), m: pick(['January', 'जून', '7 September', 'dec', '31 Feb']), no: pick(pages.orders)[0], w: pick(words), k: Math.floor(rnd() * 70) })[k]);
  const asked = [...questions.map(c => [long(c.question, c.chars), c.on ?? null, c.lang ?? null]), ...messages.map(c => [long(c.text, c.chars), null, c.lang ?? null]),
    ...Array.from({ length: 400 }, () => [make(pick(shapes)), rnd() < 0.2 ? pick(['2016-05-01', '2019-02-20', '2026-01-08']) : null, pick([null, null, 'hi', 'en'])])];
  const py = spawnSync(python, ['-c', RUN, root], { input: JSON.stringify(asked), encoding: 'utf8', maxBuffer: 1 << 28, timeout: 110000 });
  assert.equal(py.status, 0, py.stderr);
  JSON.parse(py.stdout).forEach((want, i) => {
    const [q, on, l] = asked[i], got = JSON.parse(JSON.stringify([ask(q, reg, pages, on, l), reply(q, reg, l, on)]));
    assert.deepEqual(got, want, JSON.stringify(asked[i]));
    assert.ok(got[1].parts <= 2, got[1].text);
  });
});

test('the room: both languages, and every example leads somewhere', () => {
  assert.deepEqual(Object.keys(WORDS.hi), Object.keys(WORDS.en));
  const all = JSON.stringify([WORDS, QUESTIONS, MESSAGES]);
  assert.doesNotMatch(all, /!|\bsafe\b|\ballowed\b|\bapproved\b|\bAI\b|N8N/i);
  for (const l of ['en', 'hi']) {
    assert.equal(QUESTIONS[l].length, 5);
    assert.deepEqual(QUESTIONS[l].map(q => ask(q, reg, pages, null, l).key), ['prohibited', 'list', 'changes', 'why', 'word']);
    assert.deepEqual(MESSAGES[l].map(m => reply(m, reg).result), ['MATCH', 'MATCH', 'CONDITIONAL', 'MATCH', 'HELP']);
  }
  const html = readFileSync(root + 'work/ask/index.html', 'utf8');
  for (const [, key] of html.matchAll(/data-t(?:-label|-ph)?="(\w+)"/g)) assert.ok(key in WORDS.en, key);
  assert.doesNotMatch(html, /<script(?![^>]*src=)|\sstyle=|\son\w+=|https?:/);
});

test('the first day of an order is never given as its date', () => {
  const late = structuredClone(reg);                                      // one order of 2001 that takes force in 2002, as it says itself
  for (const e of late.entries) if (e.no === 'G.S.R. 170(E)' && e.date === '2001-03-12') { e.status_since = e.chain[0].date = '2002-01-01'; e.chain[0].what = 'Prohibited by G.S.R. 170(E), printed on 2001-03-12'; }
  const drug = 'nitrofurantoin + trimethoprim on 1 June 2001', say = (q, lang = 'en', on = null) => ask(q, late, pages, on, lang).text;
  assert.deepEqual(check('nitrofurantoin + trimethoprim', late, '2001-06-01').came_later, { no: 'G.S.R. 170(E)', date: '2001-03-12', starts: '2002-01-01' });
  assert.match(say(drug), /may cover it: G\.S\.R\. 170\(E\) of 12 Mar 2001, in force from 1 Jan 2002\./);
  assert.match(say(drug, 'hi'), /वह 1 जनवरी 2002 से लागू हुआ: 12 मार्च 2001 का G\.S\.R\. 170\(E\)/);
  assert.equal(say('G.S.R. 170(E)', 'en', '2001-06-01'), 'G.S.R. 170(E) of 12 Mar 2001 had not started on that day.');
  assert.match(reply(drug, late).text, /G\.S\.R\. 170\(E\) of 12 Mar 2001 may cover it, but only from 1 Jan 2002\./);
  assert.match(reply(drug, late, 'hi').text, /G\.S\.R\. 170\(E\), 12\.3\.2001, पर 1\.1\.2002 से लागू।/);
});
