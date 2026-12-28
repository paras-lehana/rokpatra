// From a table to answers, without a screen: which column holds what, what one line says, and which group its answer goes to.
// The answer itself always comes from app/engine.js. Used by the worker, by the page and by the tests.
import { check, parseQuery, parseStrength, knownNames, readNames, plainPack, eventStatus, patients, GROUP_NAMES, TEST_KINDS } from '../../app/engine.js';
import { opened, period, products, read as readLikeAsk, tidy as likeAsk } from '../lib/ask.js';
import { answerKey } from '../../ui/status.js';
import { standing } from '../orders/logic.js';
import { excelDay } from '../lib/table_file.js';

export const ROLES = ['text', 'product', 'strength', 'form', 'batch', 'qty', 'bill', 'date', 'age', 'species', 'supplier'];
/** Groups of the result, worst first. "outside": orders name the medicine, but their conditions do not fit the line. */
export const GROUPS = ['stop', 'then', 'cond', 'ask', 'near', 'person', 'lifted', 'outside', 'unread', 'none'];
const GROUP_OF = { prohibited: 'stop', suspended: 'stop', restricted: 'cond', depends: 'ask', similar: 'near', person: 'person', unknown: 'person',
  allowed_again: 'lifted', stayed: 'lifted', outside: 'outside', unread: 'unread', not_found: 'none' };
export const isStop = a => a?.key === 'prohibited' || a?.key === 'suspended';
const MAX_TEXT = 600;                                                          // longer than any ingredient list we have seen in an order

/* ---------- which column holds what ---------- */
const HEAD = [                                                                 // tried from the top, so "Bill no" is not a batch and "Expiry date" is not a bill date
  ['age', /\bage\b|उम्र|आयु/],
  ['skip', /\b(?:exp(?:iry)?|mfg|mfd|mfr|manufactur\w*|mrp|rate|price|amount|value|gst|hsn|discount|disc|schedule|rack|company|maker|customer|patient|doctor|salesman|address|phone)\b|एक्सपायरी|समाप्ति|निर्माण|निर्माता|मूल्य|^दर|राशि|कीमत|मरीज|ग्राहक|डॉक्टर|कंपनी/],
  ['bill', /\b(?:bill|invoice|inv|voucher|vch|challan)\b.{0,3}\b(?:no|num|number|id)\b|^(?:bill|invoice|inv)$|बिल\s*(?:नं|नंबर|नम्बर|संख्या|क्र)/],
  ['date', /\bdate\b|\bdt\b|\bdated\b|\bsold on\b|दिनांक|तारीख|तारीख़|तिथि/],
  ['batch', /\bbatch\b|\bb\.?\s?no\b|\blot\b|बैच/],
  ['form', /\b(?:dosage|dose)\s*form\b|^form$|\bform\b|^type$|\bpack type\b|^रूप|प्रकार/],
  ['strength', /\bstrengths?\b|\bpotency\b|\bdose\b|\bdosage\b|^mg$|शक्ति|पावर|स्ट्रेंथ/],
  ['species', /\bspecies\b|\banimals?\b|\bhumans?\b|\bvet(?:erinary)?\b|^for$|^for whom$|^use$|^used for$|किसके लिए|पशु|इंसान/],
  ['supplier', /\bsupplier\b|\bstockists?\b|\bdistributor\b|\bvendor\b|\bparty\b|\bwholesaler\b|स्टॉकिस्ट|सप्लायर|आपूर्तिकर्ता|विक्रेता|पार्टी/],
  ['text', /\bcompo?si?tions?\b|\bsalts?\b|\bgenerics?\b|\bingredients?\b|\bmolecules?\b|\bcontents?\b|\bapi\b|\bcontains\b|घटक|सॉल्ट|साल्ट|संघटन|संरचना|जेनेरिक/],
  ['product', /\bproducts?\b|\bitems?\b|\bbrands?\b|\bmedicines?\b|\bdrugs?\b|\bparticulars\b|\bdescription\b|\bgoods\b|\bname\b|\btitle\b|दवा|उत्पाद|आइटम|वस्तु|ब्रांड|नाम|विवरण/],
  ['qty', /\bqty\b|\bquantity\b|\bstock\b|\bnos\b|\bpcs\b|\bbalance\b|\bclosing\b|मात्रा|संख्या|स्टॉक|नग/],
];
const headKind = head => {
  const h = String(head ?? '').toLowerCase().normalize('NFC').replace(/[_*:]+/g, ' ').replace(/\s+/g, ' ').trim();
  return h && h.length <= 48 ? HEAD.find(([, rx]) => rx.test(h))?.[0] ?? null : null;
};
const ONLY_HEAD = /^(?:(?:s\.?\s?no\.?|name|of|the|medicines?|drugs?|products?|items?|brands?|generics?|salts?|compositions?|ingredients?|contents?|description|particulars|details|list|stock|qty|quantity|batch|no\.?|दवा|दवाओं|का|के|की|नाम|घटक|उत्पाद|सूची|विवरण|बैच|मात्रा)[\s:/&]*)+$/i;
export const roleOf = head => { const k = headKind(head); return k === 'skip' ? null : k; };

/** Tells a list of ingredients that we know from other text. */
export function reader(registry) {
  const known = knownNames(registry);
  return text => {
    const t = tidy(text);
    if (!t || t.length > MAX_TEXT) return false;
    const q = readNames(t, registry, known);
    return !q.number && q.ingredients.length > 0 && q.ingredients.every(i => known.has(i.name));
  };
}

/** -> { head: index of the heading row or -1, heads: [text], map: [role|null] per column, width: cells in the heading, sure } */
export function guessColumns(rows, reads) {
  const top = rows.slice(0, 15), width = Math.max(...rows.slice(0, 200).map(r => r.cells.length));
  const scores = top.map((r, i) => {
    const roles = new Set(r.cells.filter(c => !reads(c)).map(headKind).filter(Boolean)), filled = r.cells.filter(Boolean);
    const title = filled.length === 1 && !top.slice(i + 1).every(x => x.cells.filter(Boolean).length <= 1);   // "Stock list" above the table
    return title || i === rows.length - 1 || (roles.size === 1 && !filled.every(c => ONLY_HEAD.test(c))) ? 0 : roles.size;
  });
  const best = Math.max(0, ...scores), alike = scores.filter(s => s === best).length;
  const head = best && (alike <= 2 || alike <= top.length * 0.3) ? scores.indexOf(best) : -1;   // when many rows look like headings, they are lines
  const heads = Array.from({ length: width }, (_, c) => rows[head]?.cells[c] ?? ''), body = rows.slice(head + 1, head + 61);
  const cells = c => body.map(r => r.cells[c]).filter(Boolean);
  const share = (c, test) => { const v = cells(c); return v.length ? v.filter(test).length / v.length : 0; };
  const map = heads.map(roleOf);
  const only = role => {                                                      // one column for each thing; the first with something in it wins
    const all = map.map((r, c) => r === role ? c : -1).filter(c => c >= 0), keep = all.find(c => cells(c).length) ?? all[0];
    for (const c of all) if (c !== keep) map[c] = null;
  };
  for (const [c, h] of heads.entries()) if (map[c] === 'qty' && /मात्रा/.test(h) && share(c, x => /\d\s*(?:mg|mcg|g|ml|iu|%)/i.test(x)) > 0.5) map[c] = 'strength';   // the Hindi word means both
  if (!map.includes('text')) {
    const like = heads.map((_, c) => map[c] === null || head < 0 ? share(c, reads) : 0);
    if (Math.max(...like) >= 0.4) like.forEach((s, c) => { if (s >= 0.4) map[c] = 'text'; });   // "Paracetamol 500 mg, Caffeine 30 mg" cut at the comma is put together again
  }
  if (head < 0) for (let c = 0; c < width; c++) if (map[c] === null && !map.includes('date') && share(c, x => /\D/.test(x) && parseDate(x)) > 0.7) map[c] = 'date';
  if (width === 1) map[0] = map[0] ?? 'text';
  for (const role of ROLES) if (role !== 'text') only(role);
  return { head, heads, map, width: rows[head]?.cells.length ?? Infinity, sure: width === 1 || (head >= 0 && (map.includes('text') || map.includes('product'))) };
}

/* ---------- dates ---------- */
const MONTHS = [/^jan|^जन/, /^feb|^फ़?रव|^फ़रव/, /^mar|^मार्च/, /^apr|^अप्रै/, /^may|^मई/, /^jun|^जून/, /^jul|^जुल/, /^aug|^अग/, /^sep|^सित/, /^oct|^अक्/, /^nov|^नव/, /^dec|^दिस/];
const digits = s => String(s ?? '').replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966));
function iso(y, m, d) {
  const year = y < 70 ? 2000 + y : y < 100 ? 1900 + y : y, leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const last = m === 2 ? (leap ? 29 : 28) : [4, 6, 9, 11].includes(m) ? 30 : 31;
  return year >= 1940 && year <= 2100 && m >= 1 && m <= 12 && d >= 1 && d <= last ? `${year}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}` : null;
}
const NUMERIC = /^(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)/;
/** Any common way to write a day -> 2020-06-15, or null. order says how 04/05/2020 is read. */
export function parseDate(text, order = 'dmy') {
  const s = digits(text).trim();
  let m;
  if (s.length > 40) return null;
  if ((m = /^(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})(?!\d)/.exec(s) ?? /^(\d{4})(\d\d)(\d\d)$/.exec(s))) return iso(+m[1], +m[2], +m[3]);
  if ((m = NUMERIC.exec(s))) return order === 'mdy' ? iso(+m[3], +m[1], +m[2]) : iso(+m[3], +m[2], +m[1]);
  if (/^\d{5}(?:\.\d+)?$/.test(s)) return +s >= 20000 && +s < 73000 ? excelDay(+s) : null;      // a day kept as an Excel number
  const word = /[a-z\u0900-\u097F]{3,}/i.exec(s)?.[0].toLowerCase(), month = word ? MONTHS.findIndex(rx => rx.test(word)) + 1 : 0;
  const nums = s.match(/\d+/g) ?? [];
  if (!month || nums.length < 2) return null;
  return nums[0].length === 4 ? iso(+nums[0], month, +nums[1]) : iso(+nums[1], month, +nums[0]);
}
/** Day first or month first, for a whole column. "unsure" when no line settles it; day first is then used, and the page says so. */
export function dateOrder(values) {
  const pairs = values.map(v => NUMERIC.exec(digits(v).trim())).filter(Boolean).map(m => [+m[1], +m[2]]);
  if (pairs.some(([a]) => a > 12)) return 'dmy';
  if (pairs.some(([, b]) => b > 12)) return 'mdy';
  return pairs.some(([a, b]) => a !== b) ? 'unsure' : 'dmy';
}

/* ---------- one line ---------- */
const PACKS = /\b\d{1,4}\s*[x×*]\s*\d{1,4}(?:\s*[x×*]\s*\d{1,4})?\s*(?:tab\w*|cap\w*|ml)?\b(?!\s*(?:mg|mcg|g|%))|\b\d{1,4}\s?['’]?s\b(?!\s*r\b)|\b(?:strips?|pack|box|bottles?|vials?)\s+of\s+\d+\b|^\s*(?:\d{1,4}[.)]\s+|[-•*]\s+)/gi;
const INSIDE = /\(([^()]*?)\s*(\d[\d.,]*\s*(?:mg|mcg|g|ml|iu|%))\s*\)/gi;
/** Without list numbers and pack sizes ("10 x 10", "15's"), which are not strengths. "(as X 500 mg)" gives its strength to the name before it. */
const tidy = text => plainPack(String(text ?? '').replace(PACKS, ' ').replace(INSIDE, '($1) $2'));
const SHORT_FORM = { tab: 'tablet', tabs: 'tablet', cap: 'capsule', caps: 'capsule', inj: 'injection', syp: 'syrup', syr: 'syrup', susp: 'suspension', oint: 'ointment', crm: 'cream', liq: 'oral liquid', liquid: 'oral liquid', drop: 'drops', 'e/d': 'drops', sol: 'oral liquid', soln: 'oral liquid' };
/** What a short cell says about the form or the animal. */
function readForm(text, { registry, forms }) {
  if (!forms.has(text)) {
    const q = parseQuery(text.slice(0, 80), registry.aliases);
    forms.set(text, { form: q.form ?? SHORT_FORM[text.toLowerCase().replace(/\.$/, '').trim()] ?? null, release: q.release, coat: q.coat, animal: q.animal });
  }
  return forms.get(text);
}
function readSpecies(text) {
  const s = patients(String(text ?? '').trim().toLowerCase()).trim();         // "not for veterinary use" and "non-vet" are for people
  if (!s) return null;
  const animal = /^(?:a|v)$|\bvet|animal|cattle|poultry|livestock|cow|buffalo|goat|dog|पशु|जानवर|गाय|भैंस|मवेशी/.test(s), human = /^(?:h|p)$|human|person|people|patient|adult|child|इंसान|मनुष्य|मानव|मरीज|मरीज़|व्यक्ति/.test(s);
  return animal === human ? null : animal ? 'animal' : 'human';                // "human, animal": both, so it is asked
}
function readAge(text) {
  const s = digits(text).trim(), n = /^(\d{1,3})(?:\.\d+)?\s*(?:y\w*|साल|वर्ष)?\.?$/i.exec(s), m = /^(\d{1,3})\s*(?:mo|mth|mths|months?|माह|महीने)\.?$/i.exec(s);      // "45 M" is a man of 45, so a bare M is asked
  const age = n ? +n[1] : m ? +m[1] / 12 : /^(?:adult|वयस्क)$/i.test(s) ? 18 : null;
  return age !== null && age <= 120 ? age : null;
}
/** Joins a strength column to its ingredients: "2/15/850 mg" beside three names. A count that does not fit is left open, so it is asked. */
function giveStrengths(parts, column, unit) {
  const s = plainPack(column);
  if (!s || parts.some(p => p.strength)) return parts;
  const withUnit = x => /[a-z%µμ]/i.test(x) ? x : unit ? `${x} ${unit}` : x;
  if (parts.length === 1) return [{ ...parts[0], strength: withUnit(s) }];
  const list = s.split(/\s*[+/,;&|]\s*/).filter(Boolean);
  if (list.length !== parts.length) return parts;
  const last = /[a-zµμ%]+$/i.exec(list.at(-1))?.[0];
  return parts.map((p, i) => ({ ...p, strength: /[a-z%µμ]/i.test(list[i]) ? list[i] : withUnit(last ? `${list[i]} ${last}` : list[i]) }));
}
/** The medicines that a product cell names, also in its brackets: "NIMULID (Nimesulide 200 mg)". A group and an unknown word are no reason to doubt the line. */
function namesIn(product, { registry, known, forms }) {
  const k = `\u0001${product}`;
  if (!forms.has(k)) forms.set(k, product.length > MAX_TEXT ? [] : [product.replace(/\([^()]*\)?/g, ' '), ...[...product.matchAll(/\(([^()]{3,200})\)/g)].map(m => m[1])]
    .flatMap(s => readNames(tidy(s), registry, known).ingredients).filter(i => known.has(i.name) && !GROUP_NAMES.has(i.name)));
  return forms.get(k);
}
/** "iron" on the pack and "ferrous ascorbate" or "iron polymaltose" in the composition are no contradiction. */
const FAMILY = [/iron|ferr/, /cobalamin/], alike = (a, b) => a.startsWith(b) || b.startsWith(a) || FAMILY.some(rx => rx.test(a) && rx.test(b));
/** The question page's reading of a cell, for one that also holds bill text: "2000 nos", "exp 05/2027", "MRP 45". null when any word is left that it does not know. */
function withoutRest(text, { registry, today }) {
  if (!/\d|-/.test(text)) return null;
  const [line, odd, order] = opened(likeAsk(text), registry), q = odd || order ? null : readLikeAsk(period(line, today)[1], registry);
  if (!q?.names.length || q.unknown.length) return null;
  return { ...q, number: null, ingredients: q.names.map(({ name, typed, strength }) => ({ name, typed, raw: strength?.replace(/^>/, 'above ').replace(/^</, 'below ') ?? null })) };
}
/** A bracket is only a remark for the engine. When it names another ingredient, the line must not be answered without it. */
function hidesName(text, q, registry, known) {
  const mine = new Set(q.ingredients.map(i => i.name));
  return [...text.matchAll(/\(([^()]{3,200})\)/g)].some(m => parseQuery(m[1], registry.aliases).ingredients.some(i => known.has(i.name) && !mine.has(i.name)));
}

export const SKIP = /^(?:(?:grand|sub)[\s-]*)?total\b|^कुल/i;
/** The lines of a table that hold something, without the heading, repeated headings and totals. */
export function bodyRows(rows, { head, heads, map }) {
  const names = map.map((r, c) => r === 'text' || r === 'product' ? c : -1).filter(c => c >= 0), same = heads.join('\u0001');
  return rows.slice(head + 1).filter(r => !(head >= 0 && r.cells.join('\u0001') === same) && !names.some(c => SKIP.test(r.cells[c] ?? '')));
}

/**
 * What one row says. fix holds what a person typed or picked for this line and always wins.
 * -> { n, shown, product, batch, qty, bill, supplier, formRaw, ageRaw, date, dateRaw, dateNote, note, parts, query|null }
 * note: 'empty' no name, 'long', 'shifted' more cells than headings, 'brackets', 'names' a name we do not know (then `unknown` lists them),
 *       'several' more than one product in the cell, each with its own query in `several`, 'cells' the product cell names a medicine that the ingredients lack. `said` lists them
 */
export function readLine(row, { map, width, kind }, opts, ctx, fix = {}) {
  const { registry, known, today } = ctx, col = role => { const i = map.indexOf(role); return i < 0 ? '' : row.cells[i] ?? ''; };
  const written = map.map((r, c) => r === 'text' ? row.cells[c] : '').filter(Boolean).join(' + '), product = col('product');
  const line = { n: row.n, product, batch: col('batch'), qty: col('qty'), bill: col('bill'), supplier: col('supplier'), formRaw: col('form'), ageRaw: col('age'), dateRaw: col('date'), date: null, dateNote: null, note: null, unknown: [], parts: [], query: null };
  const day = parseDate(line.dateRaw, opts.order);
  if (day && day <= today) line.date = day; else if (line.dateRaw) line.dateNote = day ? 'future' : 'bad';   // today is used then, and the line says so
  const good = q => !q.number && q.ingredients.length && q.ingredients.every(i => known.has(i.name)), read = text => { const q = readNames(tidy(text), registry, known); return good(q) ? q : withoutRest(text, ctx) ?? q; };
  let source = fix.text ?? written, q = null;
  if (!source && product) {                                                    // only a product name: it may be the generic name, or carry it in brackets
    const inside = /\(([^()]{4,})\)[^()]*$/.exec(product)?.[1];
    source = [product, inside].find(t => t && t.length <= MAX_TEXT && good(read(t)) && (t === inside || !hidesName(t, read(t), registry, known))) ?? '';
  }
  line.shown = source || written || product;
  if (!source) { line.note = product ? 'names' : 'empty'; line.unknown = product ? [product] : []; return line; }
  if (source.length > MAX_TEXT) { line.note = 'long'; return line; }
  if (!fix.text && kind === 'text' && row.cells.slice(width).some(Boolean)) { line.note = 'shifted'; return line; }
  const several = products(likeAsk(source.replace(/\s*[\r\n]+\s*/g, ' ¶ ')), registry);      // joined, they would be another product
  if (several.length) {
    const alone = text => readLine({ n: row.n, cells: [text] }, { map: ['text'], width: 1 }, opts, ctx).query;
    return { ...line, note: 'several', said: several, several: several.map(alone) };
  }
  q = read(source);
  if (!good(q)) {
    line.note = 'names'; line.unknown = q.number ? [source] : q.ingredients.filter(i => !known.has(i.name)).map(i => i.typed);
    if (!line.unknown.length) line.unknown = [source];
    return line;
  }
  if (!fix.text && hidesName(source, q, registry, known)) { line.note = 'brackets'; return line; }
  const extra = fix.text || source === product ? [] : namesIn(product, ctx).filter(i => !q.ingredients.some(x => alike(x.name, i.name)));
  if (extra.length) return { ...line, note: 'cells', said: [...new Set(extra.map(i => i.name))] };
  let parts = q.ingredients.map(i => ({ name: i.typed, canon: i.name, strength: i.raw }));
  if (!fix.text) parts = giveStrengths(parts, col('strength'), opts.unit);
  if (fix.strength) parts = parts.map(p => ({ ...p, strength: fix.strength[p.canon] ?? p.strength }));
  const own = readForm(col('form'), ctx), named = readForm(product, ctx), who = readForm(col('species'), ctx);
  // "Tablet" in the column and "dispersible tablet" in the text: the text says more
  const form = own.form && [q.form, named.form].find(f => f && f !== own.form && parseQuery({ text: f, form: own.form }, registry.aliases).form === f);
  const age = fix.age ?? readAge(col('age')) ?? q.age;
  line.parts = parts;
  line.query = {
    ingredients: parts.map(p => ({ name: p.name, strength: p.strength })),
    form: fix.form ?? form ?? own.form ?? q.form ?? named.form ?? null, release: fix.release ?? own.release ?? q.release ?? named.release ?? null,
    coat: fix.coat ?? own.coat ?? q.coat ?? named.coat ?? null, animal: fix.animal ?? who.animal ?? q.animal ?? null,
    species: fix.species ?? readSpecies(col('species')) ?? q.species ?? (/\bvet(?:erinary)?\b/i.test(patients(product)) ? 'animal' : age != null ? 'human' : opts.species || null), age, ages: age == null ? q.ages : null,
  };
  return line;
}

/* ---------- the answers ---------- */
/** The largest step that is not above the value: between two steps the answer cannot change. */
const floorTo = (steps, value) => { let lo = 0, hi = steps.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (steps[mid] <= value) lo = mid + 1; else hi = mid; } return steps[lo - 1] ?? null; };

/**
 * Gives check() only what can matter to one line: the orders that share a name with it, the orders about whole classes, and its own
 * names. The answer stays the same (tests/app/stock.test.mjs compares the two), and 10,000 lines take seconds instead of a minute.
 */
export function narrow(registry) {
  const byName = new Map(), always = [];
  registry.entries.forEach((e, i) => {
    if (e.match === 'class' || !e.ingredients.length) always.push(i);
    else for (const name of new Set(e.ingredients.map(x => x.name))) byName.set(name, [...(byName.get(name) ?? []), i]);
  });
  const memo = new Map();
  return names => {
    const k = [...new Set(names)].sort().join('\u0001');
    if (!memo.has(k)) {
      const entries = [...new Set([...always, ...names.flatMap(n => [n, TEST_KINDS[n]]).flatMap(n => byName.get(n) ?? [])])].sort((a, b) => a - b).map(i => registry.entries[i]);
      memo.set(k, { registry: { ...registry, entries, aliases: Object.fromEntries(names.map(n => [n, n])) }, days: [...new Set(entries.flatMap(e => [e.status_since, ...e.chain.map(c => c.date)]))].sort() });
    }
    return memo.get(k);
  };
}

/** answers(line) -> { a, now }: the answer for the bill date (or today) and, for a line with a bill date, the answer for today. */
export function answerer(registry, today) {
  const known = knownNames(registry), memo = new Map(), byId = new Map(registry.entries.map(e => [e.id, e])), part = narrow(registry);
  const ages = [...new Set(registry.entries.flatMap(e => [e.age_below, e.condition_fields?.age_from]).filter(x => x != null))].sort((a, b) => a - b);
  const unread = { key: 'unread', group: 'unread' }, asked = { key: 'unread', group: 'ask' }, read = new Map();      // asked: every name is known, and the line still has to be typed again
  const nameOf = typed => {                                                    // the name check() gives it: "multivitamin" is the group "vitamin", "b6" is pyridoxine
    if (!read.has(typed)) read.set(typed, readNames({ ingredients: [{ name: typed }] }, registry, known).ingredients[0].name);
    return read.get(typed);
  };
  const one = (query, on) => {
    const ingredients = query.ingredients.map(i => ({ name: nameOf(i.name), strength: i.strength }));
    const q = { ...query, ingredients, age: query.age == null ? null : floorTo(ages, query.age) ?? 0 };
    const mine = part(ingredients.map(i => i.name)), day = floorTo(mine.days, on) ?? '1900-01-01', k = JSON.stringify([q, day]);
    if (!memo.has(k)) memo.set(k, short(check(q, mine.registry, day), q, byId, day));
    return memo.get(k);
  };
  const answers = line => {
    if (line.several) {                                                        // one of them stopped: the line is, whatever else stands in it
      const all = line.several.map(query => answers({ query, date: line.date }));
      return all.find(x => isStop(x.now)) ?? all.find(x => isStop(x.a)) ?? { a: asked, now: asked };
    }
    if (!line.query) { const a = line.note === 'cells' ? asked : unread; return { a, now: a }; }
    const now = one(line.query, today);
    return { a: line.date ? one(line.query, line.date) : now, now };
  };
  return { answers, ctx: { registry, known, today, forms: new Map() } };
}
/** The part of the engine's answer that a line needs. `order` is the one in place on that day: an old bill stood under an earlier order than today's. */
function short(r, q, byId, on) {
  const key = r.result === 'CONDITIONAL' && !r.ask.length ? 'outside' : answerKey(r), open = r.matches.filter(m => m.applies === 'depends');
  const units = Object.fromEntries(open.filter(m => m.ask.includes('strength')).flatMap(m => byId.get(m.id).ingredients.filter(i => i.strength).map(i => [i.name, [i.strength].flat()[0].unit]))), needs = new Set(Object.keys(units));
  const id = r.matches[0]?.id ?? r.similar[0]?.id ?? null, entry = byId.get(id), at = entry && standing(entry, on);
  const step = at && at.no !== entry.no ? entry.chain.find(s => s.no === at.no && s.date === at.date) : null;
  return {
    key, group: GROUP_OF[key], id, order: entry ? { no: at.no, date: at.date, page: step ? step.page : entry.proof?.page, url: step ? step.source_url : entry.proof?.url } : null, since: r.since, ask: r.ask, mentions: r.mentions,
    others: r.matches.slice(1, 7).map(m => m.id), more: Math.max(0, r.matches.length - 7), near: r.similar.slice(0, 3).map(s => ({ id: s.id, difference: s.difference })),
    ages: [...new Set(open.filter(m => m.ask.includes('age')).map(m => m.age_below))].sort((a, b) => a - b),
    lacks: r.ingredients.filter(i => needs.has(i.name) && (i.strength == null || Array.isArray(i.strength) || i.strength.op !== '=')).map(i => i.name), needs: [...needs], units,
    forms: open.filter(m => m.ask.includes('form')).map(m => m.form), misses: r.matches[0]?.misses ?? [], decide: r.matches[0]?.decide ?? null,
  };
}
/** Stopped today comes first. A line stopped on its bill date only has a group of its own: a person has to look at that bill, and the shelf is not touched. */
export const groupOf = ({ a, now }) => isStop(now) ? 'stop' : isStop(a) ? 'then' : a.group;
/** The lines to take off the shelf now: the number in the red sign, on the print button and of the group "Stop sale". */
export const stopsNow = answers => answers.filter(x => isStop(x.now)).length;
export const differs = ({ a, now }) => a !== now && a.key !== now.key;
/** Two answers to show: the word changed since the bill, or the same word came from another order then. */
export const twoAnswers = ans => differs(ans) || (ans.a !== ans.now && ans.a.order && ans.now.order && (ans.a.order.no !== ans.now.order.no || ans.a.order.date !== ans.now.order.date));
/** The order behind one answer, on the day of that answer, for the row and the CSV. The condition is given when the answer turns on it. */
export function orderBehind(a, entry) {
  return { no: a.order?.no ?? '', date: a.order?.date ?? '', since: a.since ?? '', text: entry?.text ?? '', page: a.order?.page ?? '', url: a.order?.url ?? '', condition: ['restricted', 'depends'].includes(a.key) ? entry?.condition_text ?? '' : '' };
}

/** What the chain says happened on the day a status began: "Ban restored by ...". */
export const sinceStep = (entry, since) => entry?.chain.filter(c => c.date === since && eventStatus(c.what)).at(-1) ?? null;

/* ---------- CSV ---------- */
/** One cell that a spreadsheet will show as text and never run as a formula. */
export function csvCell(value) {
  let s = String(value ?? '');
  if (/^[=+\-@\t\r\n＝＋－＠]/.test(s)) s = "'" + s;
  return /[",\r\n;\t]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
export const csv = rows => '\uFEFF' + rows.map(r => r.map(csvCell).join(',')).join('\r\n') + '\r\n';
