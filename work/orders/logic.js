// The orders room without the screen: how one entry stood on a day, search, filters, the year counts and the address bar.
// Every status comes from entryStatus() in app/engine.js. Nothing here decides whether an order covers a product.
import { ACTIVE, canonical, clean, entryStatus, eventStatus, key, orderThen } from '../../app/engine.js';

export const STATUSES = ['prohibited', 'suspended', 'restricted', 'allowed_again', 'stayed', 'unknown'];
export const KINDS = ['prohibit', 'suspend', 'restrict'];
export const READERS = ['text-layer', 'cdsco-list', 'patram', 'patram-pending', 'ai-reader', 'court-record'];
const NONE = { on: '', q: '', year: '', status: '', who: '', kind: '', read: '', wait: '', id: '' };

export const isDay = s => /^\d{4}-\d\d-\d\d$/.test(s ?? '') && !Number.isNaN(Date.parse(s)) && new Date(s).toISOString().startsWith(s);

/** The step of the chain that made this entry's own order. */
export const ownStep = e => e.chain.find(s => s.what.includes(e.no)) ?? e.chain.find(s => s.no === e.no) ?? null;
export const isWaiting = e => e.chain.some(s => s.status === 'review');

/** What a step did to the entries: a stop or condition was made, a court set one aside, or something else moved. null for a note. */
export function stepKind(step) {
  const now = eventStatus(step.what);
  if (/^Quashed/.test(step.what)) return 'court';
  if (!now) return null;
  return ACTIVE.includes(now) && !/^Ban restored/.test(step.what) ? 'made' : 'other';
}

/** One entry on one day: its status, since when, the step that gave it, and the order that carried it then
 *  (before S.O. 4471(E) of 2018 the same product stood under S.O. 806(E) of 2016). status is null when nothing was in place yet. */
export function standing(e, on) {
  const [status, since] = entryStatus(e, on), [no, date] = orderThen(e, on);
  return { status, since, basis: e.chain.findLast(s => s.date <= on && eventStatus(s.what) === status) ?? null, no, date };
}

/* ---------- search ---------- */
const NUMBER = /(?<![a-z])(g\.?\s?s\.?\s?r|s\.?\s?o)\.?\s*(?:no\.?\s*)?(\d{1,5})(?!\d)\s*(?:\(\s*e\s*\))?/gi;
const numbers = text => text.replace(NUMBER, (_, series, n) => ` #${series.toLowerCase().replace(/[^a-z]/g, '')}${Number(n)}# `);
const plain = text => ' ' + numbers(clean(text).toLowerCase()).replace(/[^\p{L}\p{M}\p{N}#.%]+/gu, ' ').trim() + ' ';

const dayText = ['en', 'hi'].map(l => new Intl.DateTimeFormat(`${l}-IN-u-nu-latn`, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }));
export function buildRows(registry) {
  const seen = new Map();                                             // the same court lines and dates come back hundreds of times
  const once = (text, make = plain) => { if (!seen.has(text)) seen.set(text, make(text)); return seen.get(text); };
  const day = iso => plain([iso, ...dayText.map(f => f.format(new Date(iso)))].join(' '));
  return registry.entries.map(e => ({
    e, own: ownStep(e), waiting: isWaiting(e),
    find: [plain([e.no, e.text, e.form, e.condition_text, ...e.ingredients.map(i => i.name)].filter(Boolean).join(' | ')),
      once(e.date, day), ...e.chain.flatMap(s => [once(s.no ?? ''), once(s.what)])].join(''),
  }));
}
/** Every word has to be there, at the start of a word; other names of a drug go through the shared alias list.
 *  A number that is still being typed ("S.O. 44") finds the numbers that begin with it, unless that very number exists. A bare number
 *  ("6091", "6091(E)") also finds the order with that number, in either series. */
export function matcher(q, aliases, rows) {
  const part = text => {
    const words = plain(text.replace(/(\d)\s*\(\s*e\s*\)/gi, '$1')).trim().split(/\s+/).filter(w => /[\p{L}\p{N}]/u.test(w) && !['and', 'with', 'mg', 'और'].includes(w));
    const whole = canonical(text, aliases), other = whole !== key(text) ? plain(whole) : null;
    const tests = words.map(w => {
      if (w.startsWith('#')) return [rows.some(r => r.find.includes(` ${w} `)) ? ` ${w} ` : ' ' + w.slice(0, -1)];
      if (/^\d{1,5}$/.test(w)) return [' ' + w, ...['so', 'gsr'].map(s => ` #${s}${Number(w)}# `)];
      return [' ' + w, ' ' + canonical(w, aliases)];
    });
    return find => (other && find.includes(other)) || tests.every(t => t.some(x => find.includes(x)));
  };
  const parts = q.split(/[+,]/).filter(p => /[\p{L}\p{N}]/u.test(p)).map(part);
  return row => parts.every(p => p(row.find));
}

/* ---------- filters ---------- */
const order = no => Number(/\d+/.exec(no)?.[0] ?? 0), line = id => Number(id.split('#')[1] ?? 0);
/** { rows, later, counts, years }: the list for this view, how many matching entries came after the day,
 *  the status counts without the status filter, and the year counts without the year filter.
 *  asked: lookUp() of answer.js when the search text is a medicine. The entries it names come first (row.named: their place), then every
 *  entry with all these names, whatever amount or form was typed: "nimesulide 200 mg" stands in no order in just these words. */
export function view(all, state, today, aliases, asked = null) {
  const on = state.on || today, words = matcher(state.q, aliases, all), place = new Map(asked?.ids.map((id, i) => [id, i]));
  const together = asked && !Object.keys(asked.near).length && asked.names.length > 0;
  const hit = r => words(r) || (asked !== null && (place.has(r.e.id) || (together && asked.names.every(n => r.e.ingredients.some(i => i.name === n)))));
  const rows = [], counts = Object.fromEntries(STATUSES.map(s => [s, 0])), years = new Map();
  let later = 0;
  for (const r of all) {
    const { e } = r;
    if (state.who && e.species !== state.who && e.species !== 'both') continue;
    if (state.kind && e.action !== state.kind) continue;
    if (state.read && r.own?.read_by !== state.read) continue;
    if (state.wait && !r.waiting) continue;
    if (!hit(r)) continue;
    const now = standing(e, on);
    if (!now.status) { later++; continue; }
    const moved = e.chain.filter(s => s.date <= on && stepKind(s)), inYear = !state.year || moved.some(s => s.date.startsWith(state.year));
    if (inYear) counts[now.status]++;
    if (state.status && now.status !== state.status) continue;
    for (const s of moved) {
      const y = s.date.slice(0, 4), c = years.get(y) ?? { made: 0, court: 0, other: 0 };
      c[stepKind(s)]++; years.set(y, c);
    }
    if (inYear) rows.push({ ...r, now, named: place.get(e.id) ?? null });
  }
  rows.sort((a, b) => (a.named ?? Infinity) - (b.named ?? Infinity) || (a.now.date < b.now.date ? 1 : a.now.date > b.now.date ? -1 : 0) || order(a.now.no) - order(b.now.no) || line(a.e.id) - line(b.e.id));
  return { rows, later, counts, years };
}
/** Every year from the first order to the last, so that empty years are seen too. */
export function yearSpan(registry) {
  const y = registry.entries.flatMap(e => e.chain.map(s => Number(s.date.slice(0, 4))));
  const from = Math.min(...y), to = Math.max(...y);
  return Array.from({ length: to - from + 1 }, (_, i) => String(from + i));
}

/* ---------- the address bar ---------- */
const decode = s => { try { return decodeURIComponent(s); } catch { return s; } };
/** Anything we do not know is dropped, so a hand-made or broken link still opens the room. */
export function readUrl(search, hash, first, today) {
  const p = new URLSearchParams(search), pick = (k, list) => list.includes(p.get(k)) ? p.get(k) : '';
  const on = p.get('on');
  return {
    ...NONE, q: (p.get('q') ?? '').slice(0, 200),
    on: isDay(on) && on >= first && on < today ? on : '',
    year: /^(19|20)\d\d$/.test(p.get('year') ?? '') ? p.get('year') : '',
    status: pick('status', STATUSES), who: pick('for', ['human', 'animal']), kind: pick('kind', KINDS), read: pick('read', READERS),
    wait: p.get('wait') === '1' ? '1' : '', id: decode(hash.replace(/^#/, '')).slice(0, 200),
  };
}
export function toUrl(s) {
  const p = new URLSearchParams();
  for (const [k, v] of [['on', s.on], ['q', s.q], ['year', s.year], ['status', s.status], ['for', s.who], ['kind', s.kind], ['read', s.read], ['wait', s.wait]]) if (v) p.set(k, v);
  return `?${p}${s.id ? '#' + encodeURIComponent(s.id) : ''}`;
}
/** An order asked for by a link. A link that names no order we hold gets the orders with the same number, if there are any,
 *  or the orders that carry it in their story: S.O. 815(E) of 2016 was set aside and lives on only in the chain of S.O. 4711(E). */
export function openById(registry, id) {
  const e = registry.entries.find(x => x.id === id);
  if (e) return { e, near: [] };
  const want = plain(id.split('|')[0]).trim();
  const own = no => plain(no ?? '').trim() === want, near = /^#\w+#$/.test(want) ? registry.entries.filter(x => own(x.no)) : [];
  return { e: null, near: near.length || !/^#\w+#$/.test(want) ? near : registry.entries.filter(x => x.chain.some(s => own(s.no))) };
}

/* ---------- inspection pack ---------- */
export const PACK_MAX = 40;
/** The words of the Act, copied from CDSCO's printed edition. The square brackets are printed there and mark words put in later. */
export const ACT = {
  title: 'The Drugs and Cosmetics Act, 1940 (23 of 1940), as amended up to 31 December 2016, printed by CDSCO',
  url: 'https://cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/acts_rules/2016DrugsandCosmeticsAct1940Rules1945.pdf',
  '10A': { page: 12, title: 'Power of Central Government to prohibit import of drugs and cosmetics in public interest.', text: 'Without prejudice to any other provision contained in this Chapter, if the Central Government is satisfied that the use of any drug or cosmetic is likely to involve any risk to human beings or animals or that any drug does not have the therapeutic value claimed for it or contains ingredients and in such quantity for which there is no therapeutic justification and that in the public interest it is necessary or expedient so to do then, that Government may, by notification in the Official Gazette, prohibit the import of such drug or cosmetic.' },
  '26A': { page: 20, title: 'Power of Central Government to prohibit manufacture, etc., of drug and cosmetic in public interest.', text: 'Without prejudice to any other provision contained in this Chapter, if the Central Government is satisfied, that the use of any drug or cosmetic is likely to involve any risk to human beings or animals or that any drug does not have the therapeutic value claimed or purported to be claimed for it or contains ingredients and in such quantity for which there is no therapeutic justification and that in the public interest it is necessary or expedient so to do, then, that Government may, by notification in the Official Gazette, [regulate, restrict or prohibit] the manufacture, sale or distribution of such drug or cosmetic.' },
  '26B': { page: 20, title: 'Powers of Central Government to regulate or restrict, manufacture, etc., of drug in public interest.', text: 'Without prejudice to any other provision contained in this Chapter, if the Central Government is satisfied that a drug is essential to meet the requirements of an emergency arising due to epidemic or natural calamities and that in the public interest it is necessary or expedient so to do, then, that Government may, by notification in the Official Gazette, regulate or restrict the manufacture, sale or distribution of such drug.' },
};
export const lawOf = (e, sources) => (sources?.sections?.[`${e.no}|${e.date}`] ?? '').split('+').filter(s => ACT[s]?.text);
