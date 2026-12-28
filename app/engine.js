// The lookup, on the phone. Mirrors rokpatra/lookup.py and rokpatra/drugs.py; both must pass data/lookup_cases.json.
// It compares names by code. It never guesses, and it never says that a medicine is fine to use.

/* ---------- reading what was typed (same rules as rokpatra/drugs.py) ---------- */
const UNIT = '(?:%\\s*[wv]\\s*/\\s*[wv]|%|mg|mcg|µg|μg|gm|g|ml|i\\.?u\\.?|miu|sp\\s+units?|units?|crores?|million\\s+spores|billion|meq|mmol)';
const NUM = '\\d[\\d,]*(?:\\.\\d+)?';
const STRENGTH = new RegExp(`(\\b(?:above|exceeding|more\\s+than|greater\\s+than|over|below|less\\s+than|up\\s*to)\\s+)?(\\(?\\s*${NUM}\\s*(?:${UNIT}(?![a-z]))?(?:\\s*/\\s*${NUM}\\s*(?:${UNIT}(?![a-z]))?)*\\s*\\)?)`, 'gi');
const HAS_UNIT = new RegExp(`\\d\\s*${UNIT}(?![a-z])`, 'i');
const FORM_TAIL = /\s+(injections?|syrups?|suspensions?|tablets?|capsules?|oral\s+liquids?|eye\s+ointment|ointment|cream|lotion|topical\s+spray|(?:(?:ear|eye|nasal)\s+)?drops?|soap(?=\s*$))\s*$/i;
const LEAD = /^\s*(?:(?:the|all|any|said|following|drugs?|products?)\s+)*(?:(?:combi\s*kit|fix(?:ed|es)?[\s-]+dose(?:\s+of)?\s+combinations?|fdcs?|combinations?)(?:\s*\((?:fdcs?|hereinafter[^)]*)\))?\s*(?:drugs?\s+)?(?:of|containing)?\s+(?:the\s+)?(?:drugs?\s+)?)*/i;

export function clean(text) {
  return String(text ?? '').replace(/\uFFFE/g, '-').replace(/\u00ad|\u200b/g, '').replace(/\u00a0/g, ' ')
    .replace(/[“”„]/g, '"').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim();
}
export function splitForm(text) {
  const m = FORM_TAIL.exec(text);
  return m ? [text.slice(0, m.index).trim(), m[1].toLowerCase().replace(/\s+/g, ' ')] : [text.trim(), null];
}
const trimEnds = (s, chars) => { let a = 0, b = s.length; while (a < b && chars.includes(s[a])) a++; while (b > a && chars.includes(s[b - 1])) b--; return s.slice(a, b); };

export function parseCombo(text) {
  const c = clean(text);
  const [body] = splitForm(trimEnds(c.slice(LEAD.exec(c)[0].length), ' "\'.,;:'));
  const plus = body.includes('+');
  const joined = body.replace(/\s+(?:&|and)\s+/gi, ' + ').replace(/(?<!flavored)(?<!flavoured)\s+with\s+(?!beta)/gi, ' + ');
  const out = [];
  for (let part of joined.split(plus ? /\+/ : /\+|,(?!\d)|;/)) {
    part = trimEnds(part, ' ,;.');
    if (!/[\p{L}\p{N}_]/u.test(part)) continue;
    let strength = null;
    for (const m of part.matchAll(STRENGTH)) {
      if (!HAS_UNIT.test(m[2])) continue;
      strength = ((m[1] || '') + m[2]).replace(/\s+/g, ' ').trim();
      if (strength.startsWith('(') !== strength.endsWith(')')) strength = trimEnds(strength, '() ');
      if (strength.startsWith('(')) strength = strength.slice(1, -1).trim();
      part = part.slice(0, m.index) + ' ' + part.slice(m.index + m[0].length);
      break;
    }
    let name = trimEnds(part.replace(/\s+/g, ' '), ' -,;.');
    if ((name.match(/\(/g) || []).length !== (name.match(/\)/g) || []).length) name = name.replace(/[()]/g, ' ');
    name = trimEnds(name.replace(/\(\s*\)/g, '').replace(/\s+/g, ' '), ' -,;.');
    if (name) out.push({ name, strength });
  }
  return out;
}

export function parseStrength(text) {
  if (text == null || text === '') return null;
  if (typeof text === 'object') return text;
  const t = clean(text).toLowerCase();
  const op = /^(above|exceeding|more than|greater than|over)\b/.test(t) ? '>' : /^(below|less than)\b/.test(t) ? '<' : '=';
  const found = [...t.matchAll(new RegExp(`(${NUM})\\s*(${UNIT}(?![a-z]))?`, 'gi'))].map(m => [m[1], m[2]]);
  const last = found.map(f => f[1]).filter(Boolean).pop();
  if (!last) return null;
  const vals = found.map(([n, u]) => ({ op, value: Number(n.replace(/,/g, '')), unit: (u || last).replace(/\s+/g, '').replace(/μ/g, 'µ') }));
  return vals.length === 1 ? vals[0] : vals;
}

/* ---------- names ---------- */
/** Lower case, no brackets, no "IP" or "BP" after the name, single spaces. */
export function key(name) {
  const k = trimEnds(clean(name).toLowerCase().replace(/\([^)]*\)/g, ' ').replace(/[^\p{L}\p{N}_\s%\u0900-\u097F-]/gu, ' ').replace(/\s+/g, ' '), ' -');
  return k.replace(/(?:\s(?:i\s?p|b\s?p|u\s?s\s?p))+$/, '');
}
export function canonical(name, aliases = {}) {
  let k = key(name);
  const seen = new Set();
  while (Object.hasOwn(aliases, k) && !seen.has(k)) { seen.add(k); k = aliases[k]; }
  return k;
}

/* ---------- words in a typed or spoken question (rokpatra/lookup.py) ---------- */
export const ACTIVE = ['prohibited', 'suspended', 'restricted'];
const ASK_ORDER = ['name', 'date', 'strength', 'form', 'age', 'species'];
const B = '(?<![\\p{L}\\p{N}_\\u0900-\\u097F])', E = '(?![\\p{L}\\p{N}_\\u0900-\\u097F])';   // word edges that also hold for Hindi
const w = words => new RegExp(B + '(?:' + words + ')' + E, 'iu');
const all = rx => new RegExp(rx.source, rx.flags + 'g');
const UNITS = [[w('मि\\.?\\s?ग्रा\\.?|मिग्रा|मिलीग्राम|एमजी'), 'mg'], [/(?<=\d)\s*(?:मि\.?\s?ग्रा\.?|मिग्रा|मिलीग्राम|एमजी)/u, ' mg'],
  [w('milligrams?|mgs|m\\.g\\.'), 'mg'], [w('micrograms?|ug'), 'mcg'], [w('grams?|gms?'), 'g']];
const AND = w('और|व|एवं|तथा|प्लस|plus|aur');
const AGE = new RegExp('(\\d{1,3})\\s*-?\\s*(years?|yrs?|months?|साल|वर्ष|महीने|माह)' + E + '(?:\\s*-?\\s*(?:old|of\\s+age))?', 'iu');
const FOR = '(?:(?:for|in|to|given\\s+to)\\s+)?(?:(?:a|an|the|my|small|young|elderly)\\s+)*';
const CHILD_N = new RegExp(B + FOR + '(?:child|kid|boy|girl|baby|son|daughter)\\s+(?:of|aged?)\\s+(\\d{1,2})' + E, 'iu');
const CHILD = w(FOR + '(?:child(?:ren)?|kids?|boy|girl|baby|babies|infants?|toddlers?|paediatric|pediatric|बच्चा|बच्चे|बच्ची|बच्चों|शिशु)(?:\\s+(?:of|aged?))?');
const ADULT = w(FOR + '(?:adults?|grown[\\s\\-]?up|man|woman|वयस्क|बड़ों|बड़े)');
const HUMAN = w(FOR + '(?:human(?:s|\\s+beings?|\\s+use)?|person|people|patient|son|daughter|mother|father|wife|husband|बेटा|बेटे|बेटी|माँ|पिता|इंसान|मनुष्य|मानव)(?:\\s+use)?');
const ANIMAL = w(FOR + '(?:animals?|veterinary|vet|cattle|cows?|calf|calves|bull|buffalo(?:es)?|goats?|sheep|pigs?|poultry|chickens?|hens?|fish|dogs?|cats?|horses?|' +
  'livestock|गाय|भैंस|पशु|पशुओं|जानवर|बकरी|मुर्गी|कुत्ता|कुत्ते|बछड़ा)(?:\\s+use)?');
const PER_5_ML = /(?:\/|\bper)\s*5\s*ml\b/gi;                      // one spoon: the way the orders print liquid strengths
const PER_ML = /\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:\/|per)\s*(?:\d+(?:\.\d+)?\s*)?ml\b/gi;   // cannot be compared, so the strength stays open
const perVolume = text => text.replace(PER_5_ML, ' ').replace(PER_ML, ' ');
const FILL = w('can\\s+(?:i|we|you)\\s+(?:give|take|use|sell|buy|have)|kya|hai|ke\\s+liye|के\\s+लिए|के|की|का|को|में|है|क्या|उम्र|बंद|प्रतिबंधित|is|are|banned|ban|prohibited|allowed|safe|सुरक्षित|in\\s+india|given\\s+to|aged?|of\\s+age|years?\\s+old');
const MODIFIED = w('(?:sustained|extended|modified|controlled|prolonged)(?:[\\s\\-]*release)?|sr|er|xr|cr|pr');
const IMMEDIATE = w('(?:immediate|normal|plain)[\\s\\-]*release|ir');
const FORMS = [['eye ointment', 'eye\\s+ointment'], ['drops', '(?:eye|ear|nasal)\\s+drops?|drops'], ['oral liquid', 'oral\\s+(?:liquid|solution)'],
  ['tablet', '(?:(?:dispersible|chewable|uncoated|(?:film|enteric)[\\s\\-]+coated)\\s+)?tablets?|tabs?|गोली|गोलियां|टैबलेट'], ['capsule', 'capsules?|caps?|कैप्सूल'], ['syrup', 'syrups?|सिरप'],
  ['suspension', 'suspensions?|सस्पेंशन'], ['injection', 'injections?|inj|injectable|vial|ampoule|इंजेक्शन|सुई'],
  ['ointment', 'ointment'], ['cream', 'cream'], ['lotion', 'lotion'], ['spray', '(?:topical\\s+)?spray'], ['kit', '(?:combi\\s?)?kit'],
  ['inhaler', 'inhalers?|rotacaps?'], ['gel', 'gel(?=\\s*$)'], ['soap', 'soap(?=\\s*$)'], ['oral', 'oral|by\\s+mouth']].map(([n, p]) => [n, w(p)]);
const NUMBER = new RegExp(B + '(g\\.?\\s?s\\.?\\s?r|s\\.?\\s?o)\\.?\\s*(?:no\\.?|number)?\\s*(\\d{1,5})\\s*(?:\\(\\s*e\\s*\\))?(?=[\\s,.;)]|$)', 'iu');
const YEAR = /(?<!\d)((?:19|20)\d\d)(?!\d)/;
const LABEL = /\b(?:(?:each\s+(?:\d+\s*(?:ml|gm?)\s+)?(?:of\s+)?)?contains?|composition)\b\s*:?|\bexcipients?\b(?:\s*q\.?\s*s\b\.?)?/gi;   // pack words
const ORAL = ['tablet', 'capsule', 'syrup', 'suspension', 'oral liquid', 'oral'];
const LIQUID = ['syrup', 'suspension', 'oral liquid'];

export function parseQuery(query, aliases) {
  const q = typeof query === 'string' ? { text: query } : { ...query };
  let text = clean(q.text || '').replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966));
  const out = { number: null, year: null, form: q.form || null, release: q.release || null, age: q.age ?? null, species: q.species || null, child: false, ingredients: [] };
  const m = NUMBER.exec(text);
  if (m) {
    const y = YEAR.exec(text.slice(m.index + m[0].length));
    out.number = [m[1].toUpperCase().replace(/[^A-Z]/g, ''), Number(m[2])];
    out.year = y ? y[1] : null;
    return out;
  }
  const take = rx => {
    const hit = rx.exec(text);
    if (hit) text = text.slice(0, hit.index) + ' ' + text.slice(hit.index + hit[0].length);
    return hit;
  };
  for (const [rx, unit] of UNITS) text = text.replace(all(rx), unit);
  text = perVolume(text).replace(all(AND), ' + ').replace(/(?<=[A-Za-z]{4})\s*\/\s*(?=[A-Za-z]{4})/g, ' + ');
  const age = take(AGE);
  if (age) {
    const months = age[2].toLowerCase().startsWith('month') || ['महीने', 'माह'].includes(age[2]);
    out.age = months ? Number(age[1]) / 12 : Number(age[1]);
  } else {
    const c = take(CHILD_N);
    if (c) out.age = Number(c[1]);
  }
  // "for adults & children", "human / cattle", "SR and IR", "drops, tablets": two answers to one question leave the question open.
  const [child, adult, person, animal] = [CHILD, ADULT, HUMAN, ANIMAL].map(rx => Boolean(take(rx)));
  const human = person || child || adult;
  out.child = child;
  if (adult && !child) out.age = out.age ?? 18;
  if (!out.species && human !== animal) out.species = animal ? 'animal' : 'human';
  const modified = Boolean(take(MODIFIED)), immediate = Boolean(take(IMMEDIATE));
  if (!out.release && modified !== immediate) out.release = modified ? 'modified' : 'immediate';
  for (const [name, rx] of FORMS) if (take(rx)) {
    const other = FORMS.some(([n, r]) => ![name, 'oral', 'kit'].includes(n) && r.test(text));
    out.form = out.form || (other ? null : name);
    break;
  }
  text = text.replace(LABEL, ' ').replace(all(FILL), ' ').replace(/[?!।]/g, ' ').replace(/\(\s*\)/g, ' ').replace(/(?:^|\s)(?:for|in|to)\s*$/, ' ');
  let parts = q.ingredients?.length ? q.ingredients : parseCombo(text);
  if (q.strength && parts.length === 1) parts = [{ name: parts[0].name, strength: q.strength }];
  for (const p of parts) out.ingredients.push({ name: canonical(p.name, aliases), typed: p.name, raw: p.strength ?? null, strength: parseStrength(p.strength) });
  if (out.age != null && out.species == null && !animal) out.species = 'human';
  return out;
}

/* ---------- status on a day ---------- */
const WHAT = [['Prohibited', 'prohibited'], ['Ban restored', 'prohibited'], ['Suspended', 'suspended'], ['Restricted', 'restricted'],
  ['Withdrawn', 'allowed_again'], ['Quashed', 'allowed_again'], ['Stayed', 'stayed'], ['Not settled', 'unknown']];
export const eventStatus = what => WHAT.find(([start]) => String(what).startsWith(start))?.[1] ?? null;

export function entryStatus(entry, onDate) {
  if (!onDate || onDate >= entry.status_since) return [entry.status, entry.status_since];
  let status = null, since = null;
  for (const step of entry.chain) {
    if (step.date > onDate) break;
    const now = eventStatus(step.what);
    if (now) { if (now !== status) since = step.date; status = now; }
  }
  return [status, since];
}

/* ---------- does one entry apply? "yes", "no" or "depends" ---------- */
const TO_MG = { g: 1000, gm: 1000, mg: 1, mcg: 0.001, 'µg': 0.001 };
function sameStrength(rule, have) {
  const a = rule.unit.toLowerCase(), b = have.unit.toLowerCase();
  let x, y;
  if (a in TO_MG && b in TO_MG) { x = rule.value * TO_MG[a]; y = have.value * TO_MG[b]; }
  else if (a.replace(/s+$/, '') === b.replace(/s+$/, '')) { x = rule.value; y = have.value; }
  else return null;
  return rule.op === '>' ? y > x + 1e-9 : rule.op === '<' ? y < x - 1e-9 : Math.abs(x - y) < 1e-6;
}
function pairUp(entry, ings) {
  const left = [...ings], out = [];
  for (const e of entry.ingredients) {
    const i = left.findIndex(x => x.name === e.name);
    if (i < 0) return null;
    out.push([e, left.splice(i, 1)[0]]);
  }
  return [out, left];
}
/** Orders print several strengths as columns: "Glimepiride 1mg/2mg + Metformin 850mg/850mg" means 1+850 and 2+850. */
function strengthFits(pairs) {
  const need = pairs.filter(([e]) => e.strength).map(([e, i]) => [e.strength, i.strength]);
  if (!need.length) return 'yes';
  const lens = new Set(need.filter(([s]) => Array.isArray(s)).map(([s]) => s.length));
  const n = lens.size ? Math.max(...lens) : 1, together = lens.size <= 1, seen = new Set();
  for (let col = 0; col < n; col++) {
    let verdict = 'yes';
    for (const [rule, have] of need) {
      let rules = Array.isArray(rule) ? rule : [rule];
      if (together && rules.length > 1) rules = [rules[col]];
      if (have == null || Array.isArray(have)) { if (verdict !== 'no') verdict = 'depends'; continue; }
      const same = rules.map(r => sameStrength(r, have));
      if (!same.includes(true)) verdict = !same.includes(null) ? 'no' : verdict !== 'no' ? 'depends' : 'no';
    }
    seen.add(verdict);
  }
  return seen.has('yes') ? 'yes' : seen.has('depends') ? 'depends' : 'no';
}
function formFits(wanted, q) {
  if (!wanted) return 'yes';
  const want = wanted.toLowerCase(), v = [];
  if (want.includes('immediate release')) v.push(q.release === 'modified' ? 'no' : 'yes');   // a pack that is not of the plain kind has to say so
  if (want.includes('sustained release')) v.push(q.release === 'modified' ? 'yes' : q.release === 'immediate' ? 'no' : 'depends');
  if (want.includes('kit')) v.push(q.form === 'kit' ? 'yes' : 'depends');
  const names = FORMS.map(f => f[0]).filter(n => new RegExp(`\\b${n}\\b`).test(want));
  if (names.length) {
    const both = (a, b) => a.some(x => b.includes(x));
    if (!q.form) v.push('depends');
    else if (names.includes(q.form) || (names.includes('oral') && ORAL.includes(q.form))) v.push('yes');
    else if ((LIQUID.includes(q.form) && both(names, LIQUID)) || (q.form === 'oral' && both(names, ORAL))) v.push('depends');
    else v.push('no');
  }
  return v.includes('no') ? 'no' : v.includes('depends') ? 'depends' : 'yes';
}
function applies(entry, pairs, q) {
  const v = {};
  if (entry.species === 'animal') v.species = q.species === 'animal' ? 'yes' : q.species === 'human' ? 'no' : 'depends';
  else if (entry.species === 'human' && q.species === 'animal') v.species = 'no';
  if (entry.age_below != null && q.species !== 'animal') v.age = q.age == null ? 'depends' : q.age < entry.age_below ? 'yes' : 'no';
  v.strength = strengthFits(pairs);
  v.form = formFits(entry.form, q);
  if (Object.values(v).includes('no')) return ['no', []];
  const ask = ASK_ORDER.filter(k => v[k] === 'depends');
  return [ask.length ? 'depends' : 'yes', ask];
}

/* ---------- names that are close ---------- */
export function distance(a, b, limit = 2) {
  if (Math.abs(a.length - b.length) > limit) return limit + 1;
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next.push(Math.min(next[j - 1] + 1, row[j] + 1, row[j - 1] + (a[i - 1] !== b[j - 1] ? 1 : 0)));
    row = next;
  }
  return row[b.length];
}
const byText = (a, b) => a < b ? -1 : a > b ? 1 : 0;
export const knownNames = registry => new Set([...registry.entries.flatMap(e => e.ingredients.map(i => i.name)), ...Object.values(registry.aliases)]);
function suggestions(name, registry, known) {
  if (name.length < 4) return [];
  const limit = name.length < 6 ? 1 : 2;
  const pool = new Map([...known].map(n => [n, n]));
  for (const [k, v] of Object.entries(registry.aliases)) pool.set(k, v);
  const bare = name.replace(/(?:\s+\d+)+$/, '');       // "nimesulide 200": the unit is missing, so the number is not read as a strength
  if (bare !== name && pool.has(bare)) return [canonical(bare, registry.aliases)];
  const near = [];
  for (const [k, canon] of pool) { const d = distance(name, k); if (d <= limit) near.push([d, canon]); }
  near.sort((a, b) => a[0] - b[0] || byText(a[1], b[1]));
  return [...new Set(near.map(x => x[1]))].slice(0, 3);
}
/** Orders in force for a product that differs by exactly one ingredient: one more, one fewer, or one swapped. */
function similarOrders(ings, entries, onDate) {
  const mine = ings.map(i => i.name).sort(byText), out = [];
  if (mine.length < 2) return [];
  for (const e of entries) {
    const [status, since] = entryStatus(e, onDate);
    if (e.match !== 'exact' || !ACTIVE.includes(status)) continue;
    const extra = [...mine], short = [];
    for (const { name } of e.ingredients) { const i = extra.indexOf(name); if (i >= 0) extra.splice(i, 1); else short.push(name); }
    const shared = mine.length - extra.length;
    const alike = extra.length === 1 && short.length === 1 && distance(extra[0], short[0]) <= 2;
    if (!(extra.length || short.length) || extra.length > 1 || short.length > 1 || !(shared >= 2 || (shared === 1 && alike))) continue;
    const kind = extra.length && short.length ? 'swapped' : extra.length ? 'added' : 'missing';
    out.push([alike ? 0 : kind === 'swapped' ? 1 : 2, e.id, { id: e.id, text: e.text, status, since, difference: { kind, yours: extra[0] ?? null, order: short[0] ?? null } }]);
  }
  return out.sort((a, b) => a[0] - b[0] || byText(a[1], b[1])).map(x => x[2]).slice(0, 5);
}

/* ---------- the answer ---------- */
const SAYS = {
  prohibited: 'is prohibited', suspended: 'is suspended', restricted: 'is restricted: it may be sold only on the conditions in the order',
  allowed_again: 'was stopped earlier; that order was later withdrawn or set aside', stayed: 'was stopped, and a court has put that order on hold',
  unknown: 'was stopped, and its position today is not settled',
};
const QUESTION = {
  strength: 'What strength is printed on the pack?', form: 'Which form is it: tablet, SR tablet, syrup, injection?', age: 'How old is the patient?',
  species: 'Is it for a person or for an animal?', date: 'Which year is the order from?',
  name: 'Please check the spelling, or type the ingredients printed on the pack (not the brand name).',
};
const NOT_CLEARANCE = 'This does not mean the product is cleared for use.';

function answer(result, message, registry, q, more = {}) {
  const base = {
    result, status: null, since: null, message, ask: [], questions: [], matches: [], similar: [], unknown_names: [], suggestions: {},
    ingredients: q.ingredients.map(i => ({ name: i.name, strength: i.strength })), mentions: 0,
    covers_until: registry.covers_until, orders_read: registry.sources_count, ...more,
  };
  base.questions = base.ask.map(a => QUESTION[a]);
  return base;
}
/** The conditions shown are those of the present order, so a past day with another status shows none. */
function asMatch(e, fits, ask, onDate) {
  const [status, since] = entryStatus(e, onDate);
  return { id: e.id, text: e.text, action: e.action, applies: fits, ask, status, since, strengths: e.ingredients.map(i => i.strength), form: e.form,
    age_below: e.age_below, species: e.species, condition_text: status === e.status ? e.condition_text : null, open_questions: e.open_questions };
}
/* ---------- orders that name only groups of drugs ("vitamins with analgesics") ---------- */
// Members are ours, not the order's, so a hit is never a verdict: the answer is always that a pharmacist has to decide.
const GROUPS = Object.fromEntries(Object.entries({
  "vitamin": 'vitamin a|thiamine|riboflavin|nicotinamide|calcium pantothenate|pyridoxine|biotin|folic acid|methylfolate|cyanocobalamin|mecobalamin|vitamin c|vitamin d3|calcitriol|vitamin e|vitamin k1',
  "analgesic": 'paracetamol|aspirin|ibuprofen|diclofenac|aceclofenac|nimesulide|naproxen|ketoprofen|dexketoprofen|ketorolac|mefenamic acid|meloxicam|piroxicam|lornoxicam|tenoxicam|indomethacin|etoricoxib|celecoxib|etodolac|s-etodolac|analgin|propyphenazone|antipyrine|tramadol|tapentadol|pentazocine|codeine|morphine|tolfenamic acid|oxyphenbutazone|sodium salicylate|flupirtine',
  "sedative": 'diazepam|chlordiazepoxide|lorazepam|clonazepam|alprazolam|nitrazepam|etizolam|phenobarbitone|zolpidem|buspirone|chlormezanone|chlorpromazine|trifluoperazine|haloperidol',
  "antihistamine": 'chlorpheniramine|cetirizine|levocetirizine|fexofenadine|bilastine|ebastine|rupatadine|diphenhydramine|promethazine|pheniramine|cyproheptadine|hydroxyzine|triprolidine|buclizine|meclizine|doxylamine|methdilazine|terfenadine|ketotifen|loratadine|desloratadine|azelastine|acrivastine',
  "cough suppressant": 'codeine|dextromethorphan|pholcodine|noscapine',
  "antidiarrhoeal": 'loperamide|diphenoxylate|racecadotril|kaolin|pectin|attapulgite|activated charcoal',
  "electrolyte": 'oral rehydration salts|sodium chloride|potassium chloride',
  "h2 blocker": 'ranitidine|famotidine|cimetidine|nizatidine|roxatidine|lafutidine',
  "antacid": 'aluminium hydroxide|magnesium hydroxide|magnesium trisilicate|magnesium carbonate|calcium carbonate|magaldrate|sodium bicarbonate',
  "tb drug": 'isoniazid|rifampicin|pyrazinamide|ethambutol|ethionamide',
  "worm medicine": 'albendazole|mebendazole|levamisole|pyrantel|praziquantel|diethylcarbamazine|ivermectin',
  "laxative": 'bisacodyl|lactulose|isabgol|docusate|sodium picosulfate|senna|liquid paraffin',
  "antispasmodic": 'dicyclomine|hyoscine|drotaverine|mebeverine|camylofin|propantheline|pitofenone|fenpiverinium|clidinium',
  "enzyme": 'pancreatin|pancrelipase|lipase|amylase|protease|papain|fungal diastase|pepsin|lactase',
}).map(([k, v]) => [k, new Set(v.split('|'))]));
const GROUP_ORDERS = {                          // order -> pairs of groups it joins
  "G.S.R. 578(E)|1983-07-23#2": [["vitamin", "analgesic"], ["vitamin", "sedative"]],
  "G.S.R. 578(E)|1983-07-23#9": [["antihistamine", "antidiarrhoeal"]],
  "G.S.R. 578(E)|1983-07-23#11": [["vitamin", "analgesic"]],
  "G.S.R. 578(E)|1983-07-23#17": [["vitamin", "tb drug"]],
  "G.S.R. 999(E)|1990-12-26#28": [["sedative", "analgesic"]],
  "G.S.R. 999(E)|1990-12-26#30": [["h2 blocker", "antacid"]],
  "G.S.R. 69(E)|1991-02-11#34": [["antihistamine", "antihistamine"]],
  "G.S.R. 69(E)|1991-02-11#35": [["worm medicine", "laxative"]],
  "G.S.R. 69(E)|1991-02-11#37": [["laxative", "enzyme"], ["antispasmodic", "enzyme"]],
  "G.S.R. 731(E)|1994-09-30#51": [["antidiarrhoeal", "electrolyte"]],
  "G.S.R. 395(E)|1999-05-19#39": [["cough suppressant", "antihistamine"]],
};
/** Could a product with these ingredient names (a set) fall under this class order? */
function inClass(e, names) {
  const pairs = GROUP_ORDERS[e.id];
  if (pairs) {
    if (e.id.endsWith('#17') && names.size === 2 && names.has('isoniazid') && names.has('pyridoxine')) return false;   // the order itself leaves this pair out
    const all = [...names];
    return pairs.some(([a, b]) => all.some(x => GROUPS[a].has(x) && all.some(y => y !== x && GROUPS[b].has(y))));
  }
  // an order about combinations says nothing about a product with one ingredient
  return e.ingredients.some(i => names.has(i.name)) && (names.size > 1 || !e.text.toLowerCase().includes('combination'));
}
/** Which order is named first. An outright stop, even one that still needs an answer, comes before a restriction.
 *  An order about animals waits behind the others until we know that the patient is an animal. */
function tier(m) {
  if (m.applies === 'class') return 5;
  if (m.applies === 'no') return 9;
  const asks = m.applies === 'depends' ? 1 : 0;
  if (asks && m.ask.includes('species')) return 6;
  if (ACTIVE.includes(m.status)) return (m.status === 'restricted' ? 2 : 0) + asks;
  return ['unknown', 'stayed'].includes(m.status) ? 4 + 2 * asks : 7 + asks;
}
function byNumber(q, registry, onDate) {
  const [series, n] = q.number;
  let hits = registry.entries.filter(e => e.no.split('(')[0].replace(/[^A-Z]/g, '') === series && Number(/\d+/.exec(e.no)[0]) === n);
  if (q.year) hits = hits.filter(e => e.date.startsWith(q.year));
  const matches = hits.map(e => asMatch(e, 'yes', [], onDate));
  const days = [...new Set(hits.map(e => e.date))].sort();
  const printed = `${[...series].join('.')}. ${n}(E)`;
  if (!hits.length) return answer('NOT_FOUND', `${printed} is not among the ${registry.sources_count} orders we have read, up to ${registry.covers_until}.`, registry, q);
  if (days.length > 1) return answer('NEED_MORE', `${printed} was used ${days.length} times, on ${days.join(' and ')}. They are different orders.`, registry, q, { ask: ['date'], matches });
  if (hits.length > 1) {
    const states = new Set(matches.map(m => m.status));
    return answer('MATCH', `${hits[0].no} of ${hits[0].date} covers ${hits.length} entries. Read the one for your product.`, registry, q, { matches, status: states.size === 1 ? matches[0].status : null });
  }
  const e = hits[0], m = matches[0];
  return answer('MATCH', `${e.no} of ${e.date}: ${e.text} ${SAYS[m.status] ?? 'had not been acted on yet'}.`, registry, q, { matches, status: m.status, since: m.since });
}

export function check(query, registry, onDate = null) {
  const q = parseQuery(query, registry.aliases), { entries } = registry;
  if (q.number) return byNumber(q, registry, onDate);
  const ings = q.ingredients, known = knownNames(registry), unknown = ings.filter(i => !known.has(i.name));
  if (!ings.length || unknown.length) {
    const names = unknown.map(i => i.typed), near = Object.fromEntries(unknown.map(i => [i.typed, suggestions(i.name, registry, known)]));
    const text = names.length ? `We do not know the name ${names.map(n => `'${n}'`).join(', ')}.` : 'Type the ingredients printed on the pack.';
    const hint = Object.entries(near).filter(([, s]) => s.length).map(([n, s]) => `'${n}': did you mean ${s.join(' or ')}?`).join('; ');
    return answer('NEED_MORE', [text, hint].filter(Boolean).join(' '), registry, q, { ask: ['name'], unknown_names: names, suggestions: near });
  }
  const matches = [], mine = new Set(ings.map(i => i.name));
  let classes = [];
  for (const e of entries) {
    if (entryStatus(e, onDate)[0] === null) continue;
    if (e.match === 'class') {
      if (inClass(e, mine)) classes.push(asMatch(e, 'class', [], onDate));
      continue;
    }
    const paired = pairUp(e, ings);
    if (!paired) continue;
    const [pairs, rest] = paired;
    if ((e.match === 'exact' && rest.length) || (e.match === 'contains_with_other' && !rest.length)) continue;
    matches.push(asMatch(e, ...applies(e, pairs, q), onDate));
  }
  classes = classes.filter(c => !(c.species === 'animal' && q.species === 'human') && !(c.species === 'human' && q.species === 'animal'));
  const found = [...matches, ...classes].sort((a, b) => tier(a) - tier(b) || byText(b.since, a.since) || byText(a.id, b.id));
  const near = similarOrders(ings, entries, onDate);
  // A close product that is stopped is always shown next to a weaker hit. It is the answer when the only orders found are about
  // part of the product and do not fit (say, an animal order for one ingredient).
  const whole = found.some(m => m.strengths.length === ings.length);
  if (found.length && (found[0].applies !== 'no' || whole || !near.length)) {
    const top = found[0], [no, rest] = top.id.split('|'), first = `${top.text} (${no}, ${rest.split('#')[0]})`;
    const more = { matches: found, status: top.status, since: top.since, similar: near };
    if (top.applies === 'yes') {
      let tail = top.condition_text ? ` ${top.condition_text}` : '';
      if (!['prohibited', 'suspended'].includes(top.status)) tail += ` ${NOT_CLEARANCE}`;
      return answer('MATCH', `${first} ${SAYS[top.status]}, since ${top.since}.${tail}`, registry, q, more);
    }
    if (top.applies === 'class') return answer('NEED_MORE', `An order covers a whole class of drugs: ${first}. A pharmacist has to decide whether this product belongs to it.`, registry, q, more);
    if (top.applies === 'depends') {
      const ask = ASK_ORDER.filter(a => found.some(m => m.applies === 'depends' && m.ask.includes(a)));
      return answer('CONDITIONAL', `An order exists, and whether it applies depends on what is on the pack or who takes it: ${first} ${SAYS[top.status]}.`, registry, q, { ask, ...more });
    }
    return answer('CONDITIONAL', `Orders exist for this drug, but their conditions do not fit what you entered. ${NOT_CLEARANCE}`, registry, q, more);
  }
  const none = `No ban found in the ${registry.sources_count} orders we have read, up to ${registry.covers_until}.`;
  if (near.length) {
    const d = near[0].difference;
    const how = { swapped: `yours has ${d.yours} where the order has ${d.order}`, added: `yours also has ${d.yours}`, missing: `the order also has ${d.order}` }[d.kind];
    return answer('SIMILAR', `${none} But a very close product is stopped: ${near[0].text} (${how}). Ask a pharmacist.`, registry, q, { similar: near, matches: found });
  }
  const seen = entries.filter(e => e.match === 'exact' && ACTIVE.includes(entryStatus(e, onDate)[0]) && [...mine].every(n => e.ingredients.some(i => i.name === n))).length;
  const extra = seen ? ` The same name is part of ${seen} stopped combinations, so enter every ingredient on the pack.` : '';
  return answer('NOT_FOUND', `${none}${extra} ${NOT_CLEARANCE}`, registry, q, { mentions: seen });
}

/* ---------- for the screen only: suggestions while typing, and names in spoken text ---------- */
export function buildIndex(registry) {
  const known = knownNames(registry), rows = [...known].map(n => ({ find: n, name: n }));
  for (const [k, v] of Object.entries(registry.aliases)) if (k !== v) rows.push({ find: k, name: v, via: k });
  return { known, rows: rows.sort((a, b) => byText(a.find, b.find)), registry };
}
/** Words that packs print around the names: "Each uncoated tablet contains:", "125 mg/5 ml". */
export function plainPack(text) {
  return perVolume(clean(text).replace(/\beach\b([^:+,]*?)\bcontains?\b\s*:?/gi, (_, unit) => /tablet|capsule/i.exec(unit)?.[0].toLowerCase() ?? '')).trim();
}
export function suggest(typed, idx, max = 5) {
  const k = key(typed), seen = new Set(), out = [];
  if (!k) return out;
  const put = rows => { for (const r of rows) if (!seen.has(r.name) && out.length < max) { seen.add(r.name); out.push({ name: r.name, via: r.via && !r.name.startsWith(k) ? r.via : null }); } };
  put(idx.rows.filter(r => r.find.startsWith(k)));
  put(idx.rows.filter(r => r.find.includes(' ' + k)));
  if (!out.length && k.length >= 5) put(idx.rows.map(r => ({ r, d: distance(k, r.find.slice(0, k.length), 2) })).filter(x => x.d <= 1).map(x => x.r));
  return out;
}
export const closest = (name, idx) => suggestions(canonical(name, idx.registry.aliases), idx.registry, idx.known);

const sound = s => s.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '').replace(/ph/g, 'f').replace(/[yi]e?/g, 'i').replace(/[ck]h?/g, 'k').replace(/z/g, 's').replace(/(.)\1/g, '$1');
/** Names in spoken words. Every hit is only a proposal: the screen shows it with the words that were heard, and a person confirms. */
export function hear(text, idx) {
  let s = clean(text).replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966));
  for (const [rx, unit] of UNITS) s = s.replace(all(rx), unit);
  s = s.replace(all(AND), ' ').replace(/\b(?:and|with)\b/gi, ' ');
  const words = s.replace(/(\d)([a-z%])/gi, '$1 $2').split(/[\s,+/]+/).filter(Boolean), out = [];
  idx.sounds ??= idx.rows.filter(r => r.find.length > 3).map(r => ({ ...r, s: sound(r.find) }));
  for (let i = 0; i < words.length;) {
    let best = null;
    for (let n = Math.min(4, words.length - i); n >= 1; n--) {
      const heard = words.slice(i, i + n).join(' ');
      if (/^\d/.test(heard)) continue;
      const exact = canonical(heard, idx.registry.aliases);
      if (idx.known.has(exact)) { best = { n, heard, name: exact, score: 1 }; break; }
      const h = sound(heard);
      if (h.length < 5) continue;
      const limit = Math.floor(h.length / 4);
      for (const r of idx.sounds) {
        const d = distance(h, r.s, limit);
        if (d <= limit) { const score = 1 - d / Math.max(h.length, r.s.length); if (!best || score > best.score) best = { n, heard, name: r.name, score }; }
      }
    }
    if (!best) { i++; continue; }
    i += best.n;
    let strength = null;
    if (/^\d+(\.\d+)?$/.test(words[i] || '')) { const u = /^(mg|mcg|g|ml|iu|%)$/i.exec(words[i + 1] || ''); strength = u ? `${words[i]} ${u[1].toLowerCase()}` : null; i += u ? 2 : 1; }
    if (!out.some(o => o.name === best.name)) out.push({ heard: best.heard, name: best.name, strength, score: best.score });
  }
  return out;
}
