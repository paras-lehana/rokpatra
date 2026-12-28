// The lookup, on the phone. Mirrors rokpatra/lookup.py and rokpatra/drugs.py; both must pass data/lookup_cases.json.
// It compares names by code. It never guesses, and it never says that a medicine is fine to use.

import { DOTTED, UPTO, limits, listed, whole, withoutVolume } from './amounts.js';

/* ---------- reading what was typed (same rules as rokpatra/drugs.py) ---------- */
const UNIT = '(?:%\\s*[wv]\\s*/\\s*[wv]|%|mg|mcg|µg|μg|gm|g|ml|i\\.?u\\.?|miu|sp\\s+units?|units?|crores?|million\\s+spores|billion|meq|mmol)';
const NUM = '\\d[\\d,]*(?:\\.\\d+)?';
const STRENGTH = new RegExp(`(\\b(?:above|exceeding|more\\s+than|greater\\s+than|over|below|less\\s+than|up\\s*to)\\s+)?(\\(?\\s*${NUM}\\s*(?:${UNIT}(?![a-z]))?(?:\\s*/\\s*${NUM}\\s*(?:${UNIT}(?![a-z]))?)*\\s*\\)?)`, 'gi');
const HAS_UNIT = new RegExp(`\\d\\s*${UNIT}(?![a-z])`, 'i');
const FORM_TAIL = /\s+(injections?|syrups?|suspensions?|tablets?|capsules?|oral\s+liquids?|eye\s+ointment|ointment|cream|lotion|topical\s+spray|(?:(?:ear|eye|nasal)\s+)?drops?|soap(?=\s*$))\s*$/i;
const LEAD = /^\s*(?:(?:the|all|any|said|following|drugs?|products?)\s+)*(?:(?:combi\s*kit|fix(?:ed|es)?[\s-]+dose(?:\s+of)?\s+combinations?|fdcs?|combinations?)(?:\s*\((?:fdcs?|hereinafter[^)]*)\))?\s*(?:drugs?\s+)?(?:of|containing)?\s+(?:the\s+)?(?:drugs?\s+)?)*/i;

/** A unit as people write it. The registry keeps units in one word. Same as unit_name() in rokpatra/drugs.py. */
export const unitName = unit => ({ spunits: 'SP units', millionspores: 'million spores' })[unit] ?? unit;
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
const STOPPED = ACTIVE.slice(0, 2);      // a restricted medicine may still be sold on the conditions of its order
const ASK_ORDER = ['name', 'date', 'strength', 'form', 'age', 'species'];
const B = '(?<![\\p{L}\\p{N}_\\u0900-\\u097F])', E = '(?![\\p{L}\\p{N}_\\u0900-\\u097F])';   // word edges that also hold for Hindi
const w = words => new RegExp(B + '(?:' + words + ')' + E, 'iu');
const all = rx => new RegExp(rx.source, rx.flags + 'g');
// Units as people write them, also glued to the number: "500 mgs", "५०० मि.ग्रा.", "500mgm".
const UNITS = [['मि\\.?\\s?ग्रा\\.?|मिग्रा|मि(?:ली|लि)ग्राम|एम\\.?\\s?जी\\.?|m\\.\\s?g\\.?|mi+l+i[\\s\\-]?gra+m+e?s?|mgs|mgms?', 'mg'],
  ['माइक्रो\\s?ग्राम|एम\\.?\\s?सी\\.?\\s?जी\\.?|mi+cro[\\s\\-]?gra+m+e?s?|mcgs|[uµμ]gs?', 'mcg'], ['ग्राम|ग्रा\\.?|gra+m+e?s?|gms?', 'g'],
  ['मि\\.?\\s?ली\\.?|मिली(?:लीटर)?|एम\\.?\\s?एल\\.?|mi+l+i[\\s\\-]?lit(?:re|er)s?', 'ml'], ['आई\\.?\\s?यू\\.?|i\\.\\s?u\\.?', 'iu'], ['यूनिट', 'units']]
  .map(([p, unit]) => [new RegExp(`(?:(?<=[0-9])\\s*|${B})(?:${p})${E}`, 'iu'), ` ${unit}`]);
/** A strength in the units the orders use: "100 milligrams" is 100 mg. */
export const plainUnits = text => UNITS.reduce((s, [rx, unit]) => s.replace(all(rx), unit), text);
const AND = w('और|व|एवं|तथा|प्लस|plus|aur');
const FOR = '(?:(?:for|in|to|given\\s+to)\\s+)?(?:(?:(?<!vitamin\\s)a|an|the|my|small|young|elderly)\\s+)*';
const BABY = 'new[\\s-]?borns?|neonat(?:es?|al)|infants?|nava?ja+t|shishu(?:on)?|नवजात|शिशु(?:ओं)?';
const KID = 'child(?:ren)?|kids?|ba+(?:c+h+)+[aeio]n?|बच्चा|बच्चे|बच्ची|बच्चों|बच्चो';
const CHILD = w(`${FOR}(?:${KID}|boys?|girls?|baby|babies|${BABY}|toddlers?|paediatric|pediatric)(?:\\s+(?:of|aged?|ages))?`);
const ADULT = w(FOR + '(?:adults?|grown[\\s\\-]?up|man|woman|वयस्क|बड़ों|बड़े)');
const HUMAN = w(FOR + '(?:human(?:s|\\s+beings?|\\s+use)?|person|people|patient|son|daughter|mother|father|wife|husband|बेटा|बेटे|बेटी|माँ|पिता|इंसान|मनुष्य|मानव)(?:\\s+use)?');
const FOOD_WORDS = 'food[\\s\\-]+(?:producing\\s+)?animals?|cattle|cows?|calf|calves|bull|bullocks?|ox(?:en)?(?!\\s+bile)|heifers?|buffalo(?:es)?|goats?|sheep|pigs?|poultry|chickens?|hens?|fish(?!\\s+oil)|shrimps?|prawns?|livestock|' +
  'गाय|भैंस|बकरी|मुर्गी|बछड़ा|मछली|बैल(?:ों)?|सांड|साँड|भे(?:ड\\u093c?|\\u095c)(?:ें|ों)?|मुर्ग(?:ा|े|ों)|सूअर|सुअर', PET_WORDS = 'dogs?|cats?|pupp(?:y|ies)|kittens?|कुत्ता|कुत्ते|बिल्ली', BEASTS = 'horses?|camels?|donkeys?|elephants?|rabbits?';
const ANIMAL = w(`${FOR}(?:${FOOD_WORDS}|${PET_WORDS}|animals?|veterinary|vet|horses?|camels?|donkeys?|elephants?|rabbits?|pashu(?:on|o)?|jaa?nwar(?:on|o)?|पशु|पशुओं?|जानवर|जानवरों|घो(?:ड\\u093c?|\\u095c)(?:ा|े|ी|ों)|ऊ[ंँ]ट(?:ों)?|गध(?:ा|े|ों)|हाथी)(?:\\s+use)?`);
const FOOD = w(FOOD_WORDS), PET = w(PET_WORDS);
// "Not for veterinary use" stands on packs for people, "not for human use" on packs for animals. "Bull brand", "CAT 4512" and "Vet Pharma Ltd" are names, not patients.
const NOT_FOR_USE = '(?:(?<!or )(?:not|never)\\s+(?:(?:to\\s+be\\s+used|meant|intended|suitable|for\\s+use)\\s+)?(?:(?:for|in|on)\\s+)?(?:the\\s+)?|non[\\s\\-]*)';
const PATIENTS = [[`${NOT_FOR_USE}(?:vet(?:erinary)?|animals?)(?:\\s+(?:use|purposes?))?|no\\s+(?:vet(?:erinary)?|animals?)\\s+use|(?:पशु|पशुओं|जानवर|जानवरों)\\s+के\\s+लिए\\s+नहीं|(?:pashu(?:on|o)?|jaa?nwar(?:on|o)?)\\s+ke\\s+liye\\s+nahin?`, ' human '],
  [`${NOT_FOR_USE}(?:humans?|people|persons?)(?:\\s+(?:use|consumption|beings?))*|no\\s+human\\s+use|(?:इंसान|इंसानों|मनुष्य|मनुष्यों|मानव)\\s+के\\s+लिए\\s+नहीं|insa+n(?:on|o)?\\s+ke\\s+liye\\s+nahin?`, ' animal '],
  [`(?:${FOOD_WORDS}|${PET_WORDS}|horses?|camels?|elephants?|हाथी)\\s+(?:brand|marka|chha+p|ब्रांड|मार्का|छाप)|cat\\.?\\s*(?:(?:no\\.?|number|#)\\s*[0-9]+|[0-9]{3,6})(?!\\s*(?:%|mg|mcg|gm?|ml|iu|kg))|`
    + 'vet(?:erinary)?\\s+(?:pharma(?:ceuticals?)?|labs?|laborator(?:y|ies)|biotech|life\\s?sciences?|health\\s?care|remedies)(?:\\s+(?:pvt|private|ltd|limited|india|co)\\.?)*', ' '],
  // "not for cow" does not say for whom, so that is asked
  [`${NOT_FOR_USE}(?:${FOOD_WORDS}|${PET_WORDS}|${BEASTS})(?:\\s+use)?|(?:other\\s+than|except|excluding|apart\\s+from)\\s+(?:(?:for|in|the|use)\\s+)*(?:${FOOD_WORDS}|${PET_WORDS}|${BEASTS}|vet(?:erinary)?|animals?)(?:\\s+use)?|`
    + `(?:${FOOD_WORDS}|${PET_WORDS}|${BEASTS})\\s+(?:ke\\s+liye\\s+nahin?|के\\s+लिए\\s+नहीं)`, ' ']].map(([p, plain]) => [new RegExp(w(p).source, 'giu'), plain]);
/** The text with "human" for "not for veterinary use" and "animal" for "not for human use", and without animals that are only part of a brand, a company or a code. */
export const patients = text => PATIENTS.reduce((s, [rx, plain]) => s.replace(rx, plain), text);
const PER_5_ML = /(?:\/|\bper)\s*5\s*ml\b/gi;                      // one spoon: the way the orders print liquid strengths
const PER_ML = /\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:\/|per)\s*(?:\d+(?:\.\d+)?\s*)?ml\b/gi;   // cannot be compared, so the strength stays open
const perVolume = text => text.replace(PER_5_ML, ' ').replace(PER_ML, ' ');
const FILL = w('dry(?!\\s+extract)|bolus(?:es)?|बोलस|premix(?:es)?|(?:oral\\s+)?(?<!dovers\\s)powders?|पाउडर|granules?|sachets?|pouch(?:es)?|feed\\s+supplements?|can\\s+(?:i|we|you)\\s+(?:give|take|use|sell|buy|have)|kya|hain?|ke\\s+liye|के\\s+लिए|के|की|का|को|में|है|क्या|उम्र|बंद|प्रतिबंधित|is|are|banned|ban|prohibited|allowed|safe|सुरक्षित|in\\s+india|given\\s+to|aged?|of\\s+age|years?\\s+old|umra?|umar|band|bill|rx|ds|forte|tabs?|caps?|पर|रोक|rok');
const MODIFIED = w('(?:sustained|extended|modified|controlled|prolonged)(?:[\\s\\-]*release)?|sr|er|xr|cr|pr');
const IMMEDIATE = w('(?:immediate|normal|plain)[\\s\\-]*release|ir');
const LAST = '(?=(?:\\s+(?:umra?|umar|aged?|उम्र|आयु|is|are|ban|banned|prohibited|allowed|band|kya|hai|for|ke\\s+liye|है|क्या|बंद|प्रतिबंधित|पर|रोक|के\\s+लिए))*\\s*[?!।]*\\s*$)';      // "gel" and "soap" are forms at the end, and parts of names before it
// Forms. The first that fits is taken, so a kind ("eye drops") stands before the form it belongs to ("drops").
const T = '(?:tablets?|tabs?|गोली|गोलियां|गोलियाँ|टैबलेट|टेबलेट)';
const COATED = w('((?:not|non)[\\s\\-]*)?(?:(?:enteric|gastro)[\\s\\-]+(?:coated|resistant)|ec)');
const SAID = [[w(`(?:not|non)[\\s\\-]*(?:a\\s+)?dispersible(?:\\s+${T})?`), ' plain tablet '],
  [w(`(?:oro[\\s\\-]?dispersible|mouth[\\s\\-]+(?:dissolving|dispersible)|orally?[\\s\\-]+disintegrating)(?:\\s+${T})?`), ' tablet '],      // another kind than "dispersible"
  [w('(?:(?:eye|ear|nasal|nose)\\s*(?:\\/|,|&|\\+|and|or)\\s*)+(?:eye|ear|nasal|nose)\\s+drops?'), ' drops '], [w('oral\\s+drops?'), ' oral liquid ']];
export const FORMS = [['eye ointment', '(?:eye|ophthalmic)\\s+ointment'], ['skin ointment', 'skin\\s+ointment'],
  ['ear drops', 'ear\\s+drops?|कान\\s+(?:की|के|का)\\s+(?:ड्रॉप्स?|ड्राप्स?|बूंदें?|बूँदें?)'],
  ['eye drops', '(?:eye|ophthalmic)\\s+drops?|(?:आँख|आंख|आँखों|आंखों)\\s+(?:की|के|का)\\s+(?:ड्रॉप्स?|ड्राप्स?|बूंदें?|बूँदें?)'],
  ['nasal drops', '(?:nasal|nose)\\s+drops?'], ['drops', 'drops?|ड्रॉप्स?|ड्राप्स?'], ['oral liquid', 'oral\\s+(?:liquid|solution)'], ['tonic', 'tonics?|टॉनिक'],
  ['dispersible tablet', `(?:(?:uncoated|chewable|film[\\s\\-]+coated)\\s+)?(?:dispersible|घुलनशील|डिस्पर्सिबल)(?:\\s+(?:uncoated|chewable|film[\\s\\-]+coated))?(?:\\s+${T})?|${T}\\s+dispersible|dt(?:\\s+${T})?`],
  ['plain tablet', `(?:(?:film|sugar|enteric)[\\s\\-]+coated|chewable|plain|ordinary|conventional)\\s+${T}`],
  ['tablet', `(?:uncoated\\s+)?${T}`], ['capsule', 'capsules?|caps?|कैप्सूल'], ['syrup', 'syrups?|syp|syr|सिरप'],
  ['suspension', 'suspensions?|susp|सस्पेंशन'], ['injection', '(?:i\\.?\\s?v\\.?\\s+)?(?:injections?|inj|injectable|infusion|vial|ampoule)|इंजेक्शन|सुई'],
  ['ointment', 'ointments?|oint|मरहम'], ['cream', 'creams?|क्रीम'], ['lotion', 'lotion'], ['topical spray', '(?:topical|skin)\\s+spray'], ['nasal spray', '(?:nasal|nose)\\s+spray'],
  ['spray', 'spray'], ['kit', '(?:combi\\s?)?kit'],
  ['inhaler', 'inhalers?|rotacaps?'], ['gel', 'gel' + LAST], ['soap', '(?:soap|bathing\\s+bar)' + LAST], ['oral', 'oral(?!\\s+rehydration)|by\\s+mouth']].map(([n, p]) => [n, w(p)]);
const KIT = FORMS.find(([n]) => n === 'kit')[1];
const KIND = { 'eye ointment': 'ointment', 'skin ointment': 'ointment', 'ear drops': 'drops', 'eye drops': 'drops', 'nasal drops': 'drops', 'dispersible tablet': 'tablet', 'plain tablet': 'tablet',
  'topical spray': 'spray', 'nasal spray': 'spray' };
const kindOf = form => KIND[form] ?? form;
// Test kits have no ingredients. The two kinds that orders name, and the plain words that leave the kind open.
export const TEST_KINDS = { 'tuberculosis test': 'serodiagnostic test for tuberculosis', 'malaria test': 'malaria antibody rapid test' };
const TB = w('tb|t\\.b\\.|tuberculosis|tubercular|टीबी|टी\\.?\\s?बी\\.?|तपेदिक|क्षय(?:\\s*रोग)?'), MALARIA = w('malarial?|मलेरिया');
const TEST = w('tests?|testing|rdts?|diagnostics?|diagnosis|sero[\\s\\-]?diagnostics?|serological|serology|elisa|जांच|जाँच|टेस्ट');
const SERO = w('sero[\\s\\-]?diagnostics?|serological|serology|antibod(?:y|ies)|igg|igm|एंटीबॉडी|एंटीबाडी');
const KIT_REST = w('kits?|rapid|cards?|strips?|devices?|blood|serum|based|detecting|detection|routine|commercial|antigens?|pf|pv|pan|ag|ab|on|for|of|the|or|किट|रैपिड|खून|ब्लड|ip|bp|usp');
// The Hindi half prints सा.का.नि. and का.आ. "SO-4711(E)" and "so4711e" are the same number, and "so 10 strips" is none.
export const NUMBER = new RegExp(B + '(?:(g\\.?\\s?s\\.?\\s?r|सा\\.?\\s?का\\.?\\s?नि|जी\\.?\\s?एस\\.?\\s?आर)|s\\.?\\s?o|का\\.?\\s?आ|एस\\.?\\s?ओ)\\.?\\s*(?:no\\.?|number|संख्या|सं\\.?)?\\s*[\\-–:]?\\s*(\\d{1,5})(?:\\s*\\(?\\s*(?:e|अ|ई)\\s*\\)?|'
  + '(?!\\s*(?:%|(?:mg|mcg|gm?|ml|iu|kg|units?|tab(?:let)?s?|cap(?:sule)?s?|strips?|box(?:es)?|packs?|packets?|nos|pcs|pieces?|bottles?|vials?|sachets?|goli(?:ya+n?)?|times|days?|months?|years?|yrs?|गोली|गोलियां|गोलियाँ|पत्ते|डिब्बे|दिन|महीने|साल)(?![a-z\\u0900-\\u097F])))\\s*)(?=[\\s,.;)]|$)', 'iu');
/** "का०आ०": the sign for a shortened word, typed as a zero. */
export const signs = text => text.replace(/(?<=[\u0904-\u0963])०(?![०-९0-9])/g, '.');
const YEAR = /(?<!\d)((?:19|20)\d\d)(?!\d)/;
const DOSE_PACK = w('(?:single|multi(?:ple)?|unit)[\\s\\-]*(?:unit[\\s\\-]+)?(?:dose|use)(?:[\\s\\-]*(?:packs?|packing|containers?|units?))?');      // words for the size of a pack, never a name
export const withoutDosePack = text => text.replace(all(DOSE_PACK), ' ');
const COSTS = '(?:m\\.?r\\.?p|prices?|cost|rate|कीमत|दाम|मूल्य|ki+mat|ke+mat|da+m)', RUPEES = '(?:rs\\.?|inr|rupees?|rupa?ye|₹|रु\\.?|रुपये|रुपए|रुपया)', SUM = '[0-9]+(?:,[0-9]{2,3})*(?:\\.[0-9]+)?(?![./\\-]?[0-9])';
const PACK = w(`(?:${COSTS}(?:\\s|[.:=(\\-])*)?${RUPEES}(?:\\s|[):=\\-])*${SUM}(?:\\s*/-)?|${COSTS}(?:\\s|[.:=\\-])*${SUM}(?!\\s*(?:%|(?:mg|mcg|gm?|ml|iu|days?|weeks?|months?|years?|yrs?)(?![a-z])))(?:\\s*(?:/-|${RUPEES}))?|${SUM}\\s*(?:/-|${RUPEES})|`      // "MRP Rs. 45", "price 45", "strip of 10", "x 10", "10's"
  + '(?:(?:strips?|packs?|box(?:es)?|blisters?|cartons?|packets?|bottles?|jars?)\\s+of\\s+|(?:[0-9]{1,4}\\s*)?x\\s*)[0-9]{1,4}(?:\\s*x\\s*[0-9]{1,4})?(?![0-9.,]*\\s*(?:%|[µμg]|m(?!rp|f[gd])|i\\.?u|units?|sp\\b|मि|एम|माइ))|[0-9]{1,4}\\s*[\'’]\\s*s');
export const withoutPack = text => text.replace(all(PACK), ' ');
const LABEL = /\b(?:(?:each\s+(?:\d+\s*(?:ml|gm?)\s+)?(?:of\s+)?)?contains?|composition)\b\s*:?|\bexcipients?\b(?:\s*q\.?\s*s\b\.?)?/gi;   // pack words
const ORAL = ['tablet', 'capsule', 'syrup', 'suspension', 'oral liquid', 'tonic', 'oral'];
const LIQUID = ['syrup', 'suspension', 'oral liquid', 'tonic'];

/** [name of the test, the other words], or [null, text]. "TB kit" alone can be a box of medicines, so a word for a test is needed. */
function testKit(text) {
  for (const [disease, plain] of [[TB, 'tuberculosis test'], [MALARIA, 'malaria test']]) if (disease.test(text) && (TEST.test(text) || SERO.test(text))) {
    const name = SERO.test(text) ? TEST_KINDS[plain] : plain;
    return [name, [disease, SERO, TEST, KIT_REST].reduce((t, rx) => t.replace(all(rx), ' '), text)];
  }
  return [null, text];
}

/* ---------- the words of an order around its drugs ---------- */
// People copy a line of the Gazette: "any preparation containing the drug X", "X and its formulations for human use". A limit (a strength, an age, a form, an animal) always stays in the text.
const SPACES = /[\s\x1c-\x1f\x85\ufeff]+/g;                                   // what either language takes for a space
const DASH = String.raw`[\s\u2010-\u2014\-]{0,3}`, ONE_LETTER = /(?<![a-z0-9])([lns])[\u2010-\u2014](?=[a-z])/gi;                // "N‑Acetyl–L—Cysteine" and "L–Arginine", as Word and PDF files print it
const MADE = '(?:formulations?|preparations?|products?|medicines?|drugs?)', KINDS = '(?:formulations?|preparations?|salts?|esters?|derivatives?)', ANY_WAY = String.raw`(?:name|manner|dosage\s+form)`;
const NAMES = String.raw`(?<!-)[a-z0-9][a-z0-9\-]*(?:(?:\s*[+,&]\s*|\s)[a-z0-9\-]+){0,14}`, ROUTE = String.raw`(?:oral|injectables?|injections?|parenterals?|topical|nasal|rectal|intravenous|intramuscular)(?:\s+(?:routes?|use))?`;
// A form that the line says it is not ("no parenteral", "not a kit", "tablet, not SR", "combipack ke bina") is no form, so the form is asked. "Not dispersible" and "not enteric coated" say more, and parseQuery() reads them.
const NOT = String.raw`(?:(?<!or )(?:not|isn['’]?t|aren['’]?t|never|neither|nor|no|without|excluding|except|other\s+than|apart\s+from)\s+(?:(?:to|be|used?|meant|intended|suitable|given|for|as|by|via|through|in|any|an?|the)\s+)*|non[\s\-]*|(?:bina|बिना)\s+)`;
const NOT_BEHIND = String.raw`\s+(?:(?:ke|के)\s+(?:bina|बिना|ala+[wv]a|अलावा|si[wv]a+y?|सिवाय?)|(?:(?:ko|को)\s+)?(?:chh?od\s?kar|छो(?:ड\u093c?|\u095c)कर)|(?:nahi+n?|नहीं)(?:\s+(?:hai|hain|है|हैं))?(?=\s*(?:$|[,.;)?!।])))`;
const KITS = String.raw`(?:combi[\s\-]*(?:packs?|kits?)|kits?)`, PACK_NOT = String.raw`combi[\s\-]*packs?(?:\s+(?:nahi+n?|नहीं)|[\s\-]+free)`, SAID_NO_KIT = all(w(`${NOT}${KITS}|${KITS}${NOT_BEHIND}|${PACK_NOT}`));
const A_FORM = String.raw`(?:(?:parenterals?|injections?|injectables?|इंजेक्शन|(?:flavou?red\s+)?syrupy?\s+base(?:\s+q\.?\s*s\.?)?|(?:sustained|extended|modified|controlled|prolonged)(?:[\s\-]*release)?|sr|er|xr|cr|pr|`
  + String.raw`(?:(?:eye|ear|nasal|nose|skin|topical|oral)\s+)?(?:drops?|ointments?|sprays?)|oral\s+(?:liquids?|solutions?)|oral(?!\s+(?:rehydration|contracept))|tablets?|capsules?|syrups?|suspensions?|creams?|lotions?|gels?|soaps?|tonics?|inhalers?)`
  + String.raw`(?:\s+(?:tablets?|capsules?|routes?|use|forms?|preparations?|formulations?|administration))*)`;
const SOLID = String.raw`(?:dispersible|(?:enteric|film|sugar)[\s\-]+coated|chewable)`;
const FORMS_LISTED = String.raw`(?:${A_FORM}|${KITS})(?:(?:\s*\/\s*|\s+(?:or|nor|and|and\/or|ya|aur|या|और)\s+)(?:an?\s+)?(?:${A_FORM}|${KITS}))*`;          // "not oral or injectable"
const NO_FORM = String.raw`${NOT}${FORMS_LISTED}|(?:${SOLID}\s+)?${FORMS_LISTED}${NOT_BEHIND}|${SOLID}${NOT_BEHIND}|(?:oral\s+(?:and|or)\s+)?parenterals?(?:[\s\-]+free|(?:\s+use)?\s+(?:nahi+n?|नहीं))|${PACK_NOT}|`
  + String.raw`(?:(?:without|excluding|except|other\s+than|apart\s+from)|(?<!or )(?:not|never)\s+(?:to\s+be|for|as|in|meant|intended|suitable))\s+(?:(?:be|used?|for|as|in|any|an?|the)\s+)*dispersible(?:\s+tablets?)?`;
// "its salts" and "liquid oral" in the middle of a list ("A and its salts, B tablet") stay unread: the names of a list are not one product.
const NO_NAME_NEXT = String.raw`(?!\s*(?:[,;&\/]|(?:and|or|aur|और)\s)\s*(?!(?:for|in|by|as|to|with|is|are|was|not|never|other|except|all|any|of|used?|including|whichever|when|shall|banned|prohibited|allowed|kya|ke|ka|ki|sustained|extended|modified|controlled|prolonged|immediate|`
  + String.raw`animals?|veterinary|human|children|adults?|oral|${A_FORM})${E})[a-z])`;
const SERO_FOR = String.raw`serodiagnostic\s+(?:test\s+)?(?:kits?|tests?)\s+for(?:\s+(?:the\s+)?diagnosis\s+of)?\s+`;
const FOLATE = String.raw`(?:(?:l${DASH})?(?:5${DASH})?methyl${DASH}tetra${DASH}hydro${DASH}fol(?:ate|ic\s+acid)|(?:l${DASH})?5${DASH}mthf|l${DASH}methyl${DASH}folate|levomefol(?:ate|ic\s+acid))(?:\s+calcium(?!\s+(?:carbonate|citrate|phosphate)))?`;
const ANOTHER = w(String.raw`(?:and|or|aur|और)\s+(?:(?:all|any|other)\s+)*${MADE}\s+(?:(?:that|which)\s+)?contain(?:s|ing)?`);
const ORDER_WORDS = [
  [String.raw`(${NAMES})\s+and\s+(?:(?:all|any|other)\s+)*${MADE}\s+containing\s+(?:\1|it)`, '$1'],                // "X and all formulations containing X", also when X is a combination
  [NO_FORM, ' '],
  [String.raw`(?:(?:,|&|and|or|aur)\s*)?(?:all\s+(?:of\s+)?)?(?:it'?s|their|[ui]ske|[ui]nke)\s+(?:all\s+)?${KINDS}(?:\s*(?:,|&|and|or)\s*(?:(?:its|their)\s+)?${KINDS})*${NO_NAME_NEXT}`, ' '],
  [String.raw`(?:और\s+)?(?:इसके|उसके|इनके|उनके)\s+(?:सभी\s+)?(?:फॉर्मूलेशन|फॉर्म्यूलेशन|फार्मूलेशन|योग|लवण|साल्ट)`, ' '],
  [String.raw`in\s+any\s+${ANY_WAY}(?:(?:\s*,\s*|\s+(?:or|and)\s+)${ANY_WAY})*`, ' '],
  [String.raw`(?:pharmaceutical\s+)?${MADE}\s+(?:(?:that|which)\s+)?contain(?:s|ing)?(?:\s+(?:the|said))*(?:\s+drugs?)?|(?:formulations?|preparations?)\s+of`, ' '],
  [String.raw`by\s+any\s+route(?:\s+including\s+${ROUTE}(?:(?:\s*[,\/&]\s*|\s+(?:and|or|and\/or)\s+)${ROUTE})*(?:\s*,(?=\s*[0-9]))?)?`, ' '],            // only the routes: a drug, an amount, an age or an animal behind them stays
  [String.raw`formulations?|preparations?|dosage\s+forms?|as\s+a\s+drug|for\s+systemic\s+use|(?:w\/w|v\/v|w\/v)\s+or\s+(?:w\/w|v\/v|w\/v)|whichever\s+is\s+appropriate`, ' '],
  [String.raw`shall\s+be\s+(?:sold\s+)?in\s+(.*?)\s+only`, ' $1 '],
  [String.raw`parenterals?(?:\s+use)?`, ' injection '], ['penicillins', 'penicillin'], [String.raw`(?:skin\s*\/\s*eye|eye\s*\/\s*skin)\s+ointments?`, 'eye ointment'],          // an order names the eye ointment, or every ointment
  [String.raw`(?:hard|soft)[\s\-]+gelatine?(?:\s+shells?)?`, ' '], [String.raw`inner\s+(?:[a-z]+\s+){0,2}capsules?(?=\s*\()(.*)$`, '$1 capsule'],          // "A & Inner HPMC capsule (B + C)" is one capsule in another
  [String.raw`(?:liquid\s+orals?|oral\s+liquids?)(?:\s+liquids?)?${NO_NAME_NEXT}`, ' oral liquid '], [String.raw`(?:in\s+)?(?:an?\s+)?(?:flavou?red\s+)?syrupy?\s+base(?:\s+q\.?\s*s\.?)?`, ' syrup '],
  [String.raw`from\s+an?\s+organic\s+source|\(\s*(?:from\s+)?oyster\s+shells?\s*\)|(?:eq\.?|equivalent)\s*to\s+elemental\s+[a-z]+(?:\s+[0-9.]+\s*(?:mg|mcg|g))?`, ' '],      // the amount of the element is not that of the salt
  [SERO_FOR + '(?:tb|tuberculosis)', 'serodiagnostic test for tuberculosis'], [SERO_FOR + 'malaria', 'malaria antibody rapid test'],
  [String.raw`dover(?:'?\s?s)?\s+powders?`, 'dovers powder'], [String.raw`(?:methisazone\s*\/\s*)?metisazone(?:\s*\/\s*methisazone)?`, 'methisazone'],        // one name in two spellings
  [String.raw`n${DASH}acetyl${DASH}l${DASH}cysteine?`, 'acetylcysteine'], [String.raw`${FOLATE}(?:\s+(?:eq\.?|equivalent)\s*to\s+${FOLATE})?`, 'methylfolate'],
  [String.raw`combi[\s\-]*(?:packs?|kits?)(?:\s+of)?|kits?\s+of`, ' kit '],
].map(([p, plain]) => [all(w(p)), plain]);
// "S(+) Etodolac", "S-(+)-Etodolac", "S+ Etodolac": this plus joins nothing
const S_FORM = new RegExp(String.raw`(?<![a-z0-9'\-])s${DASH}\(\s*\+\s*\)${DASH}(?=[a-z]{4}|[\u0900-\u097F]{4})|(?:(?<=^)|(?<=[+,;&(])|(?<=[+,;&(]\s))s\s?\+${DASH}(?=etodolac)`, 'gi'), S_HINDI = all(w('s [एइ]टोडोलैक'));
const COUNT_OF = all(w(String.raw`([0-9]{1,3})\s+(tablets?|capsules?)\s+of(?=\s+[a-z])`)), FULL_STOP = /(?<=[a-z]{3})\.\s*$/i;
const FLAVOUR = String.raw`(?:cardamom|caraway|cinnamon|clove|ginger)\s+oil`, FLAVOURS = String.raw`flavou?red\s+with\s+${FLAVOUR}(?:(?:\s*[,&]\s*|\s+and\s+|\s+)${FLAVOUR})*`;      // the ones that S.O. 3299(E) prints
const FLAVOURED = all(w(String.raw`\(\s*${FLAVOURS}\s*\)|${FLAVOURS}`));
// One of these stands in every line that the rules above change: any other line costs one quick look.
const ORDER_SAYS = ['formulation', 'preparation', 'contain', 'its ', "it's ", 'their ', 'ske ', 'nke ', 'सके ', 'नके ', 'in any ', 'dosage form', 'as a drug', 'systemic', 'any route', 'w/w', 'v/v', 'shall be', 'parenteral', 'inject', 'penicillins', 'flavored', 'flavoured',
  'base', 'skin', 'eye', 'gelatin', 'inner ', 'liquid', 'organic', 'oyster', 'elemental', 'serodiag', 'dover', 'metisazone', 'cystein', 'fol', 'mthf', '(+)', '( +', '(+ ', 's+', 's +', 'tablet of ', 'tablets of ', 'capsule of ', 'capsules of ',
  'combi', 'kit', 'not ', 'never ', 'no ', 'non', 'without ', 'exclud', 'except', 'other than', 'apart from', 'isn', 'aren', 'neither', 'nor ', 'bina', 'बिना', 'nahi', 'नहीं', 'alaa', 'alaw', 'alav', 'अलावा', 'siw', 'siv', 'सिवा', 'chod', 'chhod', 'छो'];
const ALCOHOL = /(?<![a-z])(?<!yl )(?<!wool )(?<!no )(?<!non )(?<!non-)(?<!without )alcohol(?!s?[\s\-]*free)|(?<!phenyl )(?<![a-z])ethyl alcohol/i;       // benzyl alcohol is another substance, and "alcohol free" is none
const IN_A_LIST = /[;&]|,(?![0-9])|\/(?=\s*(?:[0-9]{1,3}\s+(?:tablets?|capsules?)\s+of\s|[a-z]{4}))|(?<![\p{L}\p{N}_])(?:and|aur|और)(?![\p{L}\p{N}_])/giu;
const ANY_ROUTE = w(String.raw`by\s+any\s+route`), APART = new RegExp(`[;&]|,(?![0-9])|${B}(?:and|aur|और|एवं|तथा)${E}`, 'iu'), KIT_SAID = all(w(String.raw`${KITS}(?:\s+of)?`));
export const byAnyRoute = text => ANY_ROUTE.test(text), saysNoKit = text => text.search(SAID_NO_KIT) >= 0, withoutNoKit = text => text.replace(SAID_NO_KIT, ' '), withoutKit = text => text.replace(KIT_SAID, ' ');

/** The packs of a line that counts them: "3 tablets of A + B & 2 tablets of C" is "3 tablet, 2 tablet". '' without any. */
export const packsOf = text => [...text.matchAll(COUNT_OF)].map(m => `${Number(m[1])} ${m[2].toLowerCase().replace(/s$/, '')}`).join(', ');
/** "1 tablet of A + 1 tablet of B" is one product, and the form stays. Any other line with several names may be a list of packs ("3 tablets of A + B and 2 capsules of C"): it is left as it is, so the names are asked. */
function uncounted(text) {
  const packs = [...text.matchAll(COUNT_OF)], plus = text.split('+').length - 1;
  const listed = packs.length > 0 && [...text.matchAll(IN_A_LIST)].some(m => plus || [',', ';'].includes(m[0]) || m.index < packs[0].index);        // "10 tablets of A and B" may be one product, "A tablets / 10 tablets of B" is a list
  if (!packs.length || listed || (packs.length > 1 && !(plus === packs.length - 1 && packs.slice(1).every(m => text.slice(0, m.index).trimEnd().endsWith('+'))))) return text;
  const same = new Set(packs.map(m => m[2].toLowerCase().replace(/s$/, ''))).size === 1;
  return text.replace(COUNT_OF, same ? ' $2 ' : ' ');
}
/** The line without the words that an order prints around its drugs, and with its longer spellings in the short one. Every door reads a line through this: parseQuery() and read() in work/lib/ask.js.
 *  Mirrors order_words() in rokpatra/lookup.py. */
export function orderWords(text) {
  text = text.replace(SPACES, ' ').replace(ONE_LETTER, '$1-');
  const low = text.toLowerCase().trim();
  if (!low.endsWith('.') && !ORDER_SAYS.some(x => low.includes(x))) return text;
  text = uncounted(text.replace(FULL_STOP, '').replace(S_FORM, 's ').replace(S_HINDI, 's-etodolac'));
  const alcohol = ALCOHOL.test(text);                             // an order names some oils with alcohol. In any other product a flavour is no ingredient
  if (alcohol || !low.includes('alcohol')) text = text.replace(FLAVOURED, said => alcohol ? `with ${said.match(new RegExp(FLAVOUR, 'gi')).join(', ')}` : ' ');              // beside another alcohol the flavour stays unread, so it is asked
  const [[again, name], ...others] = ORDER_WORDS;
  text = text.replace(again, name);
  return ANOTHER.test(text) ? text : others.reduce((s, [rx, plain]) => s.replace(rx, plain), text);              // "A and formulations containing B": not one product of both
}
/** The packs of a line that calls several of them one kit, "kit of A + B and C + D", or []. names(part): the names in a part of the line. Joined into one product, a stopped pack would not be found. */
export function packsInKit(text, names) {
  const parts = withoutKit(text).split(APART).map(p => [p.trim(), names(p).length]).filter(([, n]) => n);
  return parts.length > 1 && parts.some(([, n]) => n > 1) ? parts.map(([p]) => p) : [];
}
/** Does an order about exactly these drugs name the oral form? Then "by any route" is that form too. */
export const byMouth = (names, entries) => entries.some(e => e.match !== 'class' && (e.form ?? '').split(', ').includes('oral') && sameNames(e.ingredients.map(i => i.name), names));
const sameNames = (a, b) => new Set(a).size === new Set(b).size && a.every(n => b.includes(n));
/** The order that names exactly these drugs as one kit, or undefined. */
const kitOf = (names, entries) => entries.find(e => e.form === 'kit' && e.match === 'exact' && e.ingredients.map(i => i.name).sort(byText).join('+') === [...names].sort(byText).join('+'));

/* ---------- ages (rokpatra/lookup.py has the same patterns, one by one) ---------- */
// One reader for all the ways an age is written: "5 years", "18 months", "2 1/2 yrs", "below 12", "6-12 years", "डेढ़ साल", "infant".
// A limit or a range is not an exact age. It stays [from, to), and an order whose own limit lies between the two asks for the age.
const r = String.raw, rx = (source, flags = 'iu') => new RegExp(source, flags);
const YEARS = r`(?:years?|yrs?|y\s?/\s?o|yo|y|साल(?:ों)?|वर्ष(?:ों)?|बरस|sa+l(?:on)?|varsh|baras)`;
const MONTHS = r`(?:months?|mths?|mos?|महीन(?:े|ा|ों)|माह|mahi?n(?:e|a|on)|ma+h)`;
const AGE_U = r`(?:${YEARS}|${MONTHS})${E}`, AGE_N = r`([0-9]{1,3}(?:\.[0-9]+)?)`, AGE_TO = r`(?:\s*(?:[-–—/]|to|or|and|से|se|या|ya|और|aur)\s*|,)`;
const AGE_WORD = r`(?:ages?|aged|umar|umra?|उम्र|आयु)`;
const OLD = r`(?:[\s-]*(?:old|of\s+age)${E}|\s+(?:की|के|का|ki|ke|ka)(?:\s+${AGE_WORD}(?:\s+(?:की|के|का|ki|ke|ka))?)?${E})?`;
const OVER = r`(?:above|over|beyond|at\s+least|min(?:imum)?\.?|(?:more|older|elder|greater)\s+than)`;
const UNDER = r`(?:below|under|(?:less|younger|lower|smaller)\s+than)`;
const LIMIT = r`(?:(${B}${UPTO}|<=|≤)|(${B}${OVER}|>=|≥|>)|(${B}${UNDER}|<))[\s-]*(?:the\s+)?(?:${AGE_WORD}\s+(?:of\s+)?)?`;
const FROM_BY = r`\s*(?:(?:से|se)\s+)?`;
const LIMIT_AFTER = r`(?:(${FROM_BY}(?:कम|छोट(?:े|ा|ी|ों)|नीचे|kam|chh?ot(?:e|a|i|on)|ni+che|neeche)(?:\s+${AGE_WORD})?${E})|(\s*(?:(?:and|or|&)\s+(?:below|under|younger|less)|तक|tak)${E})|`
  + r`((?:\s*(?:and|or|&)\s+(?:above|over|older|more|up|upwards?)|\s*onwards?|${FROM_BY}(?:ऊपर|${DOTTED.ज}्यादा|अधिक|ब${DOTTED.ड}(?:े|ा|ी|ों)|u+par|oopar|zya+da|jya+da|adhik|bad(?:e|a|i|on)|aage))${E}|\s?\+(?=\s*(?:$|[,.;)?]))))?`;
const NO_AMOUNT = r`(?![0-9]|[.,/][0-9]|${AGE_TO}[0-9]|\s*-?\s*(?:%|(?:mg|mgs|mcg|µg|μg|ug|gm?|gms|grams?|ml|iu|i\.u|units?|sp|percent|crores?|million|billion|tabs?|tablets?|caps?|capsules?|goli|goliya+n?|strips?|times?|`
  + r`doses?|days?|weeks?|din|drops?|spoons?|teaspoons?|x|एमजी|मिग्रा|मि|गोली|गोलियां|गोलियाँ|दिन|हफ्ते|बार|चम्मच)${E}))`;
const AGE_FROM_TO = rx(r`(?:${B}between\s+)?(?<![A-Za-z0-9.,])(?<!\b[a-z]\s)${AGE_N}[\s-]*(${AGE_U})?${AGE_TO}${AGE_N}[\s-]*(${AGE_U})${OLD}`, 'giu');
const AGE_ONE = rx(r`(?:${LIMIT})?(?<![A-Za-z0-9.,])${AGE_N}(\+)?[\s-]*(${AGE_U})(?:[\s,]*(?:(?:and|और|aur)\s+)?([0-9]{1,2})[\s-]*${MONTHS}${E})?${OLD}${LIMIT_AFTER}`);
const SHORT_AGE = rx(r`(?<![A-Za-z0-9.,])${AGE_N}[\s-]*(weeks?|wks?|days?|हफ्त(?:े|ा|ों)|सप्ताह|दिन|hafte|din)${E}(?=[\s-]*old${E}|(?:\s+(?:की|के|का|ki|ke|ka))?\s+(?:${KID}|baby|${BABY})${E})(?:[\s-]*old${E})?`);
// "child of 5", "children below 12", "बच्चा 5", "age 5 to 12": no unit, so the words before it have to speak of a child or an age.
const AGE_BARE = rx(r`(${B}(?:(${KID}|boys?|girls?|baby|babies|son|daughter|बेटा|बेटे|बेटी|beta|beti)|${AGE_WORD})(?:\s+(?:${AGE_WORD}|of|is|who|whose|are|hai|है|की|के|का|ki|ke|ka))*${E}[\s:=(,-]*)`
  + r`(?:${LIMIT})?${AGE_N}(?:${AGE_TO}${AGE_N})?${NO_AMOUNT}${LIMIT_AFTER}`, 'giu');
const AGE_THEN_KID = rx(r`(?:(${B}${OVER}|>)|(${B}${UNDER}|<))[\s-]*${AGE_N}(?:s${E}|(?=\s+(?:${KID}|boys?|girls?|babies)${E}))`);
// "nimesulide 100 mg below 12": the strength is there already, so the bare number is an age. Without a strength it may be one itself, and is left alone.
const AGE_UNDER = rx(r`${B}${UNDER}\s+${AGE_N}${NO_AMOUNT}(?!\s*(?:orders?|conditions?|rules?|sections?|schedules?|acts?|names?|brands?|entries)${E})|(?<![A-Za-z0-9.,])${AGE_N}\s*(?:से|se)\s+(?:कम|छोट(?:े|ा|ी|ों)|नीचे|kam|chh?ot(?:e|a|i|on)|ni+che|neeche)${E}`);
const HAS_AMOUNT = rx(r`[0-9]\s*(?:%|(?:mg|mgs|mcg|µg|μg|ug|gm?|gms|grams?|iu|एमजी|मिग्रा)${E})`);
const GROWN = r`adults?|वयस्क|ब${DOTTED.ड}े`, LITTLE = r`${BABY}|toddlers?`, JOIN = r`\s*(?:and|or|&|,|/|और|या|aur|ya)\s*`;
const BABY_ONLY = w(`(${BABY})|toddlers?`), WITH_BABY = w(`(?:${KID}|${GROWN})${JOIN}(?:${LITTLE})|(?:${LITTLE})${JOIN}(?:${KID}|${GROWN})`);
const NO_AGE_BEFORE = rx(r`\s*${B}(?:best\s+before|use\s+(?:before|within)|shelf(?:[\s-]+life)?|expir(?:y|es)|exp|valid(?:ity)?|within|warranty|stor(?:e|ed|age)|last|past|previous)${E}[^0-9]{0,12}$`);
const NO_AGE_AFTER = rx(r`^[\s,-]*(?:ago|back|from\s+(?:the\s+)?(?:date|day|mfg|manufactur|packing)|पहले|pehle|`                 // the age of the stock, not of the patient
  + r`(?:stock|expiry|exp|shelf|left(?!\s+(?:ear|eye|leg|knee|hand|arm|foot|side|shoulder))|remaining|warranty|valid(?:ity)?|to\s+expir[ey]|पुरान[ाेी]|purana|purane|purani|बचे|बाकी|बाक़ी)${E})`);
const NOT_FOR = rx(r`${B}(?:not|never|except|avoid)${E}[^.;:]{0,40}$`);            // "not for children below 12", copied from a label, is no age of a patient

const counted = (first, step, ...names) => Object.fromEntries(names.flatMap((line, i) => line.split(' ').map(n => [n, first + step * i])));
const ONES = counted(1, 1, 'one एक ek', 'two दो do', 'three तीन teen tin', 'four चार chaar char', 'five पांच पाँच paanch panch', 'six छह छः छे chhah chhe chah che', 'seven सात saat sat', 'eight आठ aath ath', 'nine नौ nau');
const TEENS = counted(10, 1, 'ten दस das dus', 'eleven ग्यारह gyarah gyaarah', 'twelve बारह barah baarah', 'thirteen तेरह terah', 'fourteen चौदह chaudah', 'fifteen पंद्रह पन्द्रह pandrah',
  'sixteen सोलह solah', 'seventeen सत्रह satrah', 'eighteen अठारह atharah atthaarah', 'nineteen उन्नीस unnis');
const TENS = counted(20, 10, 'twenty बीस bees bis', 'thirty तीस tees tis', 'forty चालीस chalis chaalis', 'fifty पचास pachas pachaas', 'sixty साठ', 'seventy सत्तर sattar', 'eighty अस्सी assi');
const PART_OF = { 'सा\u0922\u093cे': 0.5, 'सा\u095dे': 0.5, 'साढे': 0.5, saadhe: 0.5, sadhe: 0.5, saade: 0.5, sade: 0.5, 'सवा': 0.25, sawa: 0.25, sava: 0.25, 'पौने': -0.25, paune: -0.25 };
const HALVES = { 'डे\u0922\u093c': 1.5, 'डे\u095d': 1.5, 'डेढ': 1.5, dedh: 1.5, derh: 1.5, 'ढाई': 2.5, dhai: 2.5, dhaai: 2.5, adhai: 2.5, 'आधा': 0.5, 'आधे': 0.5, aadha: 0.5, adha: 0.5 };
const anyOf = words => `(?:${words.sort((a, b) => b.length - a.length || (a < b ? -1 : 1)).join('|')})`;
const ENGLISH = { ...ONES, ...TEENS, ...TENS }, PLAIN_ENGLISH = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty'.split(' ');
const NEXT = r`(?=[\s-]*${AGE_U}|${AGE_TO}[0-9]{1,2}[\s-]*${AGE_U})`;
const NUMBER_WORDS = rx(r`${B}(?:(${anyOf(Object.keys(PART_OF))})\s+)?(?:(${anyOf(Object.keys(TENS))})(?:[\s-]+(${anyOf(Object.keys(ONES))}))?|(${anyOf(Object.keys(TEENS))})|(${anyOf(Object.keys(ONES))})|(${anyOf(Object.keys(HALVES))}))${E}(\s+and\s+(?:a\s+)?half${E})?${NEXT}`, 'giu');
const AFTER_KID = rx(r`(${B}(?:of|aged?|under|below|over|above|उम्र)${E}\s+(?:age\s+)?)(${anyOf([...PLAIN_ENGLISH])})${E}(?!\s+(?:of|the|a|an)${E})`, 'giu');
const AGE_IN_WORDS = w(`${KID}|boys?|girls?|baby|son|daughter|${AGE_WORD}`);
const DIGIT_HALF = rx(r`(?<![A-Za-z0-9.,/])([0-9]{1,2})\s+(?:and\s+(?:a\s+)?)?(?:1\s*/\s*2|half)${NEXT}`, 'giu'), HALF = rx(r`(?<![0-9.,/])(?:1\s*/\s*2|${B}half(?:\s+an?)?)(?=[\s-]*${AGE_U})`, 'giu'), ONE_OLD = rx(r`${B}(?:a|an)\s+(?=(?:year|month)[\s-]+old${E})`, 'giu');

/** Halves and number words in front of a unit of age, in digits: "2 1/2 years" -> "2.5 years", "ढाई साल" -> "2.5 साल". */
function plainAges(text) {
  const word = (_, part, tens, ones, teen, one, half, more) => String((tens ? TENS[tens.toLowerCase()] + (ones ? ONES[ones.toLowerCase()] : 0) : teen ? TEENS[teen.toLowerCase()] : one ? ONES[one.toLowerCase()] : HALVES[half.toLowerCase()])
    + (part ? PART_OF[part.toLowerCase()] : 0) + (more ? 0.5 : 0));
  text = text.replace(/\s*½/g, ' 1/2').replace(NUMBER_WORDS, word).replace(NUMBER_WORDS, word)                     // "two to four years": the second number first
    .replace(DIGIT_HALF, '$1.5').replace(HALF, '0.5').replace(ONE_OLD, '1 ');
  return AGE_IN_WORDS.test(text) ? text.replace(AFTER_KID, (_, before, n) => before + ENGLISH[n.toLowerCase()]) : text;
}

const IS_MONTHS = rx(`^${MONTHS}$`);
/** [text without the age, exact age in years or null, [from, to) or null]. A range has null for "no upper end".
 *  Two different ages in one question leave it open: both are null. The twin is read_age() in rokpatra/lookup.py. */
export function readAge(text) {
  text = plainAges(text);
  const found = [], years = (n, unit, more = 0) => IS_MONTHS.test(unit) ? (Number(n) + more) / 12 : Number(n) + more;            // more = 1: "up to 12 years" takes in the whole of the last year or month
  const add = ([low, high], before, after) => {
    if (NO_AGE_BEFORE.test(before) || NO_AGE_AFTER.test(after)) return;
    const span = low !== high && NOT_FOR.test(before) ? [0, null] : [low, high];
    if (!found.some(f => f[0] === span[0] && f[1] === span[1])) found.push(span);
  };
  const limited = (below, upTo, above, exact, end) => below ? [0, exact] : upTo ? [0, end] : above ? [exact, null] : [exact, exact];
  const around = m => [text.slice(0, m.index), text.slice(m.index + m[0].length)];
  const cut = (before, after) => `${before.replace(NO_AGE_BEFORE, '')} ${after}`;                    // "best before 24 months" goes as a whole
  for (let m; (m = [...text.matchAll(AGE_FROM_TO)].find(x => years(x[1], x[2] ?? x[4]) < years(x[3], x[4])));) {
    const [before, after] = around(m);
    add([years(m[1], m[2] ?? m[4]), years(m[3], m[4], 1)], before, after);
    text = cut(before, after);
  }
  for (let m; (m = AGE_ONE.exec(text));) {
    const [, upTo, above, below, n, plus, unit, months, below2, upTo2, above2] = m, [before, after] = around(m);
    const [exact, end] = [0, 1].map(more => months ? (Number(n) * 12 + Number(months) + more) / 12 : years(n, unit, more));
    add(limited(below || below2, upTo || upTo2, above || above2 || plus, exact, end), before, after);
    text = cut(before, after);
  }
  for (let m; (m = SHORT_AGE.exec(text));) {
    const old = Number(m[1]) * (/^[wh\u0938\u0939]/i.test(m[2]) ? 7 : 1) / 365;
    add([old, old], '', '');
    text = around(m).join(' ');
  }
  for (let m; (m = [...text.matchAll(AGE_BARE)].find(x => !x[2] || Number(x[7] ?? x[6]) <= 18));) {
    const [, words, , upTo, above, below, n, last, below2, upTo2, above2] = m, [before, after] = around(m);
    add(last && Number(n) < Number(last) ? [Number(n), Number(last) + 1] : limited(below || below2, upTo || upTo2, above || above2, Number(n), Number(n) + 1), before, after);
    text = `${before}${words} ${after}`;
  }
  for (let m; (m = AGE_THEN_KID.exec(text));) {
    const [before, after] = around(m);
    add(m[1] ? [Number(m[3]), null] : [0, Number(m[3])], before, after);
    text = before + (m[1] ? '' : ' child ') + after;
  }
  const under = !found.length && HAS_AMOUNT.test(text) && AGE_UNDER.exec(text), top = under && Number(under[1] ?? under[2]);
  if (under && top <= 18) {
    const [before, after] = around(under);
    add([0, top], before, after);
    text = `${before} ${after}`;
  }
  const little = !found.length && BABY_ONLY.exec(text);
  if (little && !WITH_BABY.test(text) && !ADULT.test(text)) found.push(little[1] ? [0, 2] : [1, 4]);
  if (found.length !== 1 || (found[0][0] === 0 && found[0][1] === null)) return [text, null, null];
  const [low, high] = found[0];
  if (low === high && low < 18 && ADULT.test(text) && !CHILD.test(text)) return [text.replace(all(ADULT), ' person '), null, null];      // "adult for 2 years": how old and how long cannot be told apart, so the age is asked
  return low === high ? [text, low, null] : [text, null, [low, high]];
}

export function parseQuery(query, aliases) {
  const q = typeof query === 'string' ? { text: query } : { ...query };
  let text = signs(clean((q.text || '').replace(SPACES, ' '))).replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966));
  const out = { number: null, year: null, form: q.form || null, release: q.release || null, coat: q.coat || null, age: q.age ?? null, ages: q.ages ?? null, species: q.species || null,
    animal: q.animal || null, child: false, kit: false, ingredients: [] };
  const m = NUMBER.exec(text);
  if (m) {
    const y = YEAR.exec(text.slice(m.index + m[0].length));
    out.number = [m[1] ? 'GSR' : 'SO', Number(m[2])];
    out.year = y ? y[1] : null;
    return out;
  }
  const take = rx => {
    const hit = rx.exec(text);
    if (hit) text = text.slice(0, hit.index) + ' ' + text.slice(hit.index + hit[0].length);
    return hit;
  };
  let age, ages;
  [text, age, ages] = readAge(patients(withoutPack(q.plain ? text : orderWords(text))));              // plain: the caller has read the words of the order
  if (age !== null) Object.assign(out, { age, ages: null }); else if (ages && out.age === null) out.ages = ages;
  text = perVolume(limits(whole(plainUnits(text)))).replace(all(AND), ' + ').replace(/(?<=[A-Za-z]{4})\s*\/\s*(?=[A-Za-z]{4})/g, ' + ');
  // "for adults & children", "human / cattle", "SR and IR", "drops, tablets": two answers to one question leave the question open.
  const food = FOOD.test(text), pet = PET.test(text);
  const [child, adult, person, animal] = [CHILD, ADULT, HUMAN, ANIMAL].map(rx => Boolean(take(rx)));
  for (const rx of [CHILD, ADULT, HUMAN, ANIMAL]) text = text.replace(all(rx), ' ');               // "human placental extract for my mother": said twice
  const human = person || child || adult;
  out.child = child;
  if (adult && !child && out.age === null && !out.ages) out.age = 18;
  if (!out.animal && food !== pet && !human) out.animal = food ? 'food' : 'other';
  if (!out.species && human !== (animal || Boolean(q.animal))) out.species = human ? 'human' : 'animal';
  const modified = Boolean(take(MODIFIED)), immediate = Boolean(take(IMMEDIATE));
  if (!out.release && modified !== immediate) out.release = modified ? 'modified' : 'immediate';
  let test;
  [test, text] = testKit(text);
  text = withoutDosePack(text);
  for (const [rx, form] of SAID) text = text.replace(all(rx), form);
  const coated = COATED.exec(text);
  if (coated && !out.coat) out.coat = coated[1] ? 'none' : 'enteric';
  for (const [name, rx] of FORMS) if (take(rx)) {
    const kind = kindOf(name), others = FORMS.filter(([n, r]) => ![name, kind, 'oral', 'kit'].includes(n) && r.test(text));
    const said = !others.length ? name : others.every(([n]) => KIND[n] === kind) ? kind : null;       // "eye drops, ear drops" are drops, "drops, tablets" are open
    if (!out.form || (said && KIND[said] === out.form)) out.form = said;                              // the words may say more than the field
    text = text.replace(all(rx), ' ');                       // "injection, 10 ml vial": the same form said twice
    if (name !== kind) text = text.replace(all(FORMS.find(([n]) => n === kind)[1]), ' ');              // "tablet A + tablet B dispersible"
    break;
  }
  out.kit = out.form === 'kit' || KIT.test(text);
  text = text.replace(all(KIT), ' ');                        // "A tablet + B tablet kit"
  if (out.kit) out.form ??= 'kit';
  take(COATED);
  text = text.replace(LABEL, ' ').replace(all(FILL), ' ').replace(/[?!।]/g, ' ').replace(/\(\s*\)/g, ' ').replace(/(?:(?:^|\s)(?:for\s+(?:an?|the|my|our|his|her)|for|in|to|and|or|not|with|से|se))+\s*$/i, ' ');
  text = listed(withoutVolume(text)).replace(/[\s+]+$/, '');         // "a, b plus tablet"
  if (text.includes('+')) text = text.replace(/,(?!\d)/g, ' + ');       // "a, b + c" are three names
  let parts = q.ingredients?.length ? q.ingredients : [...test ? [{ name: test }] : [], ...parseCombo(text)];
  if (q.strength && parts.length === 1) parts = [{ name: parts[0].name, strength: q.strength }];
  for (const p of parts) {
    const name = canonical(p.name, aliases), group = Object.hasOwn(aliases, name) ? null : GROUP_WORDS.find(([, rx]) => rx.test(name));
    out.ingredients.push({ name: testKit(p.name)[0] ?? group?.[0] ?? name, typed: p.name, raw: p.strength ?? null, strength: parseStrength(typeof p.strength === 'string' ? limits(whole(p.strength)) : p.strength) });
  }
  if ((out.age != null || out.ages) && out.species == null && !animal) out.species = 'human';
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
export function sameStrength(rule, have) {
  const a = rule.unit.toLowerCase(), b = have.unit.toLowerCase();
  let x, y;
  if (a in TO_MG && b in TO_MG) { x = rule.value * TO_MG[a]; y = have.value * TO_MG[b]; }
  else if (a.replace(/s+$/, '') === b.replace(/s+$/, '') || ([a, b].includes('%') && a[0] === b[0])) { x = rule.value; y = have.value; }      // "2%" on a cream is the "2 %w/w" of the order
  else return null;
  const op = have.op ?? '=';
  if (op !== '=') {                            // "above 50 mg" on one side and a rule on the other: only a clear yes or a clear no counts
    const beyond = op === '>' ? y >= x - 1e-9 : y <= x + 1e-9;
    return rule.op === op ? beyond || null : beyond ? false : null;
  }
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
/** The flavours that an order prints beside its drugs: "Citric Acid Monohydrate Flavored with Cardamom Oil, Clove Oil + Alcohol". For this order they make no other product. */
const flavours = entry => (/\bflavou?red\s+with\s+([^+]*)/i.exec(entry.text)?.[1] ?? '').split(/,|\band\b/).map(n => n.trim().toLowerCase());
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
/** Does the form on the pack belong to the forms an order names? "depends" when the pack may be of the kind the order names. */
function oneOf(named, q) {
  const have = q.form, kind = kindOf(have);
  if (!have || have === 'kit') return 'depends';      // a kit holds tablets, capsules or vials, and the word does not say which
  let best = 'no';
  for (const n of named) {
    if (n === have || n === kind || (n === 'oral' && ORAL.includes(kind)) || (n === 'oral liquid' && LIQUID.includes(kind))) return 'yes';
    if (n === 'dispersible tablet' && q.release === 'modified') continue;        // a sustained release tablet is not a dispersible one
    if (KIND[n] === have || (LIQUID.includes(n) && (LIQUID.includes(kind) || have === 'drops')) || (have === 'oral' && ORAL.includes(kindOf(n)))) best = 'depends';
  }
  return best;
}
/** `wanted`: the forms an order names, with commas between them. "person": whether it fits is not for us to say. */
function formFits(wanted, q) {
  if (!wanted) return 'yes';
  const v = [], named = [];
  for (const part of wanted.toLowerCase().split(',').map(p => p.trim())) {
    if (part === 'immediate release') v.push(q.release === 'modified' ? 'no' : 'yes');   // a pack that is not of the plain kind has to say so
    else if (part === 'sustained release') v.push(q.release === 'modified' ? 'yes' : q.release === 'immediate' ? 'no' : 'depends');
    else if (part === 'kit') v.push(q.form === 'kit' ? 'yes' : 'depends');
    else if (part.startsWith('with enteric coated')) v.push({ enteric: 'yes', none: 'no' }[q.coat] ?? 'depends');          // one drug of the combination is printed as enteric coated
    else if (part === 'tonic') v.push(q.form === 'tonic' ? 'yes' : !q.form || ORAL.includes(kindOf(q.form)) ? 'person' : 'no');    // no order says what a tonic is
    else named.push(part);
  }
  if (named.length) v.push(oneOf(named, q));
  return ['no', 'depends', 'person'].find(x => v.includes(x)) ?? 'yes';
}
/** An order that stops a drug for one use only, or for all but some uses. The use is not printed on a pack, so a person decides. */
function byUse(entry, q, status, onDate) {
  const use = entry.by_use;
  if (!use || !ACTIVE.includes(status) || (onDate && use.from && onDate < use.from)) return 'yes';
  return use.forms?.length ? { yes: 'person', no: 'yes' }[oneOf(use.forms, q)] ?? 'depends' : 'person';
}
/** Is the patient below the age that an order names? A range of ages with that age inside leaves the question open. */
function belowAge(limit, q) {
  if (q.age != null) return q.age < limit ? 'yes' : 'no';
  const [low, high] = q.ages ?? [0, null];
  return high != null && high <= limit ? 'yes' : low >= limit ? 'no' : 'depends';
}
/** -> [applies, questions still open, what the order names differently, who decides] */
function applies(entry, pairs, q, status, onDate) {
  const v = {};
  if (entry.species === 'animal') {
    v.species = q.species === 'animal' ? 'yes' : q.species === 'human' ? 'no' : 'depends';
    if (entry.animals === 'food' && q.species === 'animal') v.species = { food: 'yes', other: 'no' }[q.animal] ?? 'depends';
  } else if (entry.species === 'human' && q.species === 'animal') v.species = 'no';
  if (entry.age_below != null && q.species !== 'animal' && entry.action !== 'restrict') v.age = belowAge(entry.age_below, q);      // a warning on the label is there for every buyer
  v.strength = strengthFits(pairs);
  const form = formFits(entry.form, q), use = byUse(entry, q, status, onDate);
  v.form = form === 'no' ? 'no' : [form, use].includes('depends') ? 'depends' : form;
  if (Object.values(v).includes('no')) return ['no', [], ASK_ORDER.filter(k => v[k] === 'no'), null];
  const ask = ASK_ORDER.filter(k => v[k] === 'depends');
  if (!ask.length && [form, use].includes('person')) return ['class', [], [], use === 'person' ? 'use' : 'form'];
  return [ask.length ? 'depends' : 'yes', ask, [], null];
}
/** What was entered and lies outside the conditions a restriction prints. An answer that is still open is no miss: the conditions are shown. */
function missed(entry, pairs, q) {
  const only = entry.condition_fields ?? {}, out = [];
  if (only.strength && strengthFits(pairs.map(([e, i]) => [{ strength: only.strength[e.name] }, i])) === 'no') out.push('strength');
  if (only.form && formFits(only.form, q) === 'no') out.push('form');
  if (only.age_from && belowAge(only.age_from, q) === 'yes') out.push('age');
  return out;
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
/** Worked out once for each registry. */
const once = make => { const kept = new WeakMap(); return registry => kept.get(registry) ?? kept.set(registry, make(registry)).get(registry); };
/** Names that orders or our spelling list use. Only these are offered while typing. */
const listedNames = once(registry => new Set([...registry.entries.flatMap(e => e.ingredients.map(i => i.name)), ...Object.values(registry.aliases)]));
export const knownNames = once(registry => new Set([...listedNames(registry), ...Object.entries(TEST_KINDS).flat(), ...Object.values(GROUPS).flatMap(g => [...g])]));
export const namesVitamin = text => /\bvit|विट/i.test(text);
/** "b6" in a list of names is vitamin B6, and "sulph" and "sulf" are two spellings of one word: the orders print both. Another spelling of one name, never another name:
 *  a bare letter is a vitamin only when the list names a vitamin. The K of "diclofenac K" is potassium. */
export function respelt(name, aliases, known, vitamins = false) {
  const sulf = name.replaceAll('sulph', 'sulf'), ways = [sulf, sulf.replaceAll('sulf', 'sulph'), ...((vitamins ? /^(?:[acek]|[bdk][0-9]{1,2})$/ : /^[bdk][0-9]{1,2}$/).test(name) ? [`vitamin ${name}`] : [])].map(x => canonical(x, aliases));
  return ways.find(x => known.has(x)) ?? name;
}
/** parseQuery(), with every name in the spelling of the registry: what check() reads. */
// The day of an order right behind its number.
const ITS_DAY = /^[\s.,:/()-]*(?:of|dated?|dt|दिनांक)?[\s.,:/-]*(?:[0-9]{1,2}(?:st|nd|rd|th)?[\s.,/-]*(?:[a-z]{3,9}|[0-9]{1,2})[\s.,/-]+)?(?:19|20)[0-9][0-9](?![0-9])/i;
/** parseQuery(), but a number beside a medicine that this order does not name is left out: "paracetamol 500 mg tablet SO No. 4512" is a sales order.
 *  The word "kit", or the counts that an order prints ("3 tablets of A + B & 2 tablets of C"), make the form a kit when an order names exactly this kit. */
function readQuery(query, registry, known) {
  const q = parseQuery(query, registry.aliases), ask = typeof query === 'string' ? { text: query } : query;
  if (!q.number) {
    const packs = packsOf(ask.text ?? ''), one = q.kit ? q : packs.includes(',') ? parseQuery({ ...ask, text: ask.text.replace(COUNT_OF, ' ') }, registry.aliases) : null;
    const order = one && !ask.form && kitOf(one.ingredients.map(i => i.name), registry.entries);
    if ([null, 'kit'].includes(q.form) && !order && ANY_ROUTE.test(ask.text ?? '') && byMouth(q.ingredients.map(i => i.name), registry.entries)) return { ...q, form: 'oral' };
    return order && (q.kit || packsOf(order.text) === packs) ? { ...one, form: 'kit' } : q;
  }
  const text = signs(clean(ask.text)).replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966)), m = NUMBER.exec(text);
  const rest = parseQuery({ ...ask, text: `${text.slice(0, m.index)} ${text.slice(m.index + m[0].length).replace(ITS_DAY, ' ')}` }, registry.aliases);
  const names = rest.ingredients.map(i => i.name).filter(n => known.has(n));
  const named = registry.entries.some(e => names.every(n => e.ingredients.some(i => i.name === n)) && numberedIn(e, q.number, q.year));
  return names.length && !named ? rest : q;
}
/** The query as it is typed, with each name spelt as the orders spell it. */
export function readNames(query, registry, known = knownNames(registry)) {
  const q = readQuery(query, registry, known), vitamins = q.ingredients.some(i => namesVitamin(i.typed)), odd = query?.odd ?? [];      // odd: words that the caller has read and did not understand
  for (const i of q.ingredients) if (!known.has(i.name)) i.name = respelt(i.name, registry.aliases, known, vitamins && !odd.includes(i.typed));
  return q;
}
function suggestions(name, registry, known) {
  if (name.length < 4) return [];
  const limit = name.length < 6 ? 1 : 2;
  const pool = new Map([...known].filter(n => !GROUP_NAMES.has(n)).map(n => [n, n]));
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
  unknown: 'was stopped, and its position {day} is not settled',
};
const LEFT_OUT = 'is left out by the words of that order, and its position {day} is not settled';
// G.S.R. 191(E) stopped the making of astemizole and terfenadine on 5 March 2003, and their sale only on 1 April 2003. The registry gives one day for both.
const SALE_FROM = { 'G.S.R. 191(E)|2003-03-05#74': '2003-04-01', 'G.S.R. 191(E)|2003-03-05#75': '2003-04-01' };
const QUESTION = {
  strength: 'What strength is printed on the pack?', form: 'Which form is it: tablet, SR tablet, syrup, injection?', age: 'How old is the patient?',
  species: 'Is it for a person or for an animal?', date: 'Which year is the order from?',
  name: 'Please check the spelling, or type the ingredients printed on the pack (not the brand name).',
};
const NOT_CLEARANCE = 'This does not mean the product is cleared for use.';
const NOT_NAMED = 'What you entered is not named there, which is not a statement about your product.';
const MISS = {
  strength: 'The conditions name only certain strengths, and the one you entered is not among them.',
  form: 'The conditions name another form than the one you entered.', age: 'The conditions name adults only.',
};
const PART = { 'with enteric coated tablet': 'one drug as an enteric coated tablet', 'with enteric coated granules': 'one drug as enteric coated granules' };
export const formsSaid = want => want.split(',').map(p => p.trim()).map(p => PART[p] ?? p).join(', ');
/** What an order leaves out of its drug name, in words: "for animals, injection". A name alone would say too much. null when nothing is left out.
 *  Takes an entry of the registry or a match of check(). */
export function limitsOf(e) {
  const said = e.text.toLowerCase(), forms = new Map((e.form ?? '').split(', ').filter(Boolean)                                  // part -> is it in the drug name?
    .map(p => [p, (p.match(/[a-z]{3,}/g) ?? []).filter(x => x !== 'with').every(x => said.includes(x.replace(/s+$/, '')))]));
  const kinds = [...forms.keys()].filter(p => p !== 'kit' && !p.includes(' release') && !p.startsWith('with '));
  if (kinds.some(p => forms.get(p))) for (const p of kinds) forms.set(p, true);          // "syrup, suspension, oral liquid" are other words for one thing: one of them is enough
  return [e.animals === 'food' && !said.includes('food') ? 'for food producing animals' : e.species === 'animal' && !said.includes('animal') ? 'for animals' : '',
    e.age_below && e.action !== 'restrict' && !said.includes('children') ? `for children below ${e.age_below} years` : '', formsSaid([...forms].filter(([, there]) => !there).map(([p]) => p).join(', ')),
    e.import_only || (e.condition_text ?? '').startsWith('Import only') ? 'import only' : ''].filter(Boolean).join(', ') || null;
}
const says = (m, onDate) => (m.import_only && m.status === 'prohibited' ? 'may not be imported' : m.left_out ? LEFT_OUT : SAYS[m.status]).replace('{day}', onDate ? `on ${onDate}` : 'today');
/** The words of the order with what they leave out: "Colistin and its formulations, for food producing animals". */
function scoped(m) {
  const limits = (limitsOf(m) ?? '').split(', ').filter(p => p && p !== 'import only');            // says() names the import
  return [limits.length ? m.text.replace(/\.+$/, '') : m.text, ...limits].join(', ');
}
/** The date of the order behind a step of a chain. A step stands on the day the order took force; when the order is older, the step says ", printed on 2001-03-12". */
export const madeOn = step => /printed on ([0-9]{4}-[0-9]{2}-[0-9]{2})/.exec(step.what ?? '')?.[1] ?? step.date;
/** The day on which the entry's own order took force. G.S.R. 603(E) of 24 August 2001 starts on 1 September 2002. */
const startsOn = entry => entry.chain.find(s => s.no === entry.no && madeOn(s) === entry.date)?.date ?? entry.date;
/** [number, date] of the order that carried this entry on that day. Before S.O. 4471(E) of 2018 it was S.O. 806(E) of 2016.
 *  Every answer about a past day takes the number and the date from here: check(), the rooms and the messages. The twin is order_then() in rokpatra/lookup.py. */
export function orderThen(entry, onDate = null) {
  const step = onDate && onDate < startsOn(entry) && entry.chain.findLast(s => s.date <= onDate && /^(?:S\.O\.|G\.S\.R\.)/.test(s.no) && /^(?:Prohibited|Suspended|Restricted|Not settled)/.test(s.what));      // an order that was made before the day and starts after it does not carry the entry yet
  return step ? [step.no, madeOn(step)] : [entry.no, entry.date];
}
/** The words of the order, then its number and date: "Colistin and its formulations, for food producing animals (S.O. 2607(E), 2019-07-19)". */
const namedOrder = (m, entry, onDate) => `${scoped(m)} (${orderThen(entry, onDate).join(', ')})`;
const joined = words => [words.slice(0, -1).join(', '), words.at(-1)].filter(Boolean).join(' and ');
/** The conditions as printed, closed with a full stop so that our next sentence does not run into them. */
const stop = text => text && (text.endsWith('.') ? text : `${text}.`);

/** What the orders that do not fit name instead: "S.O. 4471(E) names it only in other strengths". */
function otherwise(matches, entries, onDate) {
  const ways = new Map();
  for (const m of matches) {
    if (m.applies !== 'no' || !ACTIVE.includes(m.status)) continue;
    const words = { strength: 'in other strengths', form: m.form ? `as ${formsSaid(m.form)}` : '', age: `for patients below ${m.age_below} years`,
      species: m.animals === 'food' ? 'for food producing animals' : m.species === 'animal' ? 'for animals' : 'for people' };
    const way = joined(m.why_not.map(k => words[k])), [no] = orderThen(entries.find(e => e.id === m.id), onDate);
    if (!ways.has(way)) ways.set(way, []);
    if (!ways.get(way).includes(no)) ways.get(way).push(no);
  }
  return ways.size ? [...[...ways].map(([way, numbers]) => `${joined(numbers)} ${numbers.length > 1 ? 'name' : 'names'} it only ${way}.`), NOT_NAMED].join(' ') : '';
}
/** The next question. Once the plain form is known, it names the kind that the order prints. */
function question(kind, q, matches) {
  if (kind === 'species' && q.species === 'animal') return 'Is it an animal that gives food, such as milk, eggs or meat (cattle, buffalo, goats, pigs, poultry, fish)?';
  if (kind === 'form' && (q.form || q.release)) {
    const named = [...new Set(matches.filter(m => m.ask.includes('form') && m.form).map(m => formsSaid(m.form)))];
    if (named.length) return `The order names this form: ${named.join('; ')}. Is that what the pack says?`;
  }
  return QUESTION[kind];
}

const CHILDREN = /\b(?:child(?:ren)?|infants?|pa?ediatric)\b/i;
/** Does the order speak of children, by an age limit or by the word itself? The question page and the poster both ask here (for_children() in rokpatra/lookup.py).
 *  `age`: only the orders about a child of that age. An order that says "for pediatric use" gives no age, so it always counts. */
export function forChildren(entry, age = null) {
  if (entry.age_below != null) return age == null || age < entry.age_below;
  return CHILDREN.test(`${entry.text} ${entry.condition_text ?? ''}`);
}

/**
 * For a past day on which no order in force was found: the first order that started after it and may cover the product today. { no, date } or null.
 * "No ban found in the orders we have read" would be wrong when one of them came a day later. `date` is the date of the order; `starts` is added when it
 * took force on another day, or was in force again from that day.
 */
function cameLater(query, registry, onDate) {
  if (!onDate || onDate >= registry.covers_until) return null;
  const steps = [];
  for (const m of check(query, registry).matches) {
    const e = registry.entries.find(x => x.id === m.id);
    if (m.applies === 'no' || ACTIVE.includes(entryStatus(e, onDate)[0])) continue;
    const s = e.chain.find(x => x.date > onDate && /^(?:Prohibited|Suspended|Restricted|Ban restored)/.test(x.what));
    if (!s) continue;                                                        // a court restores a ban without a number of its own: then it is the order of the entry
    const [no, date] = s.what.startsWith('Ban restored') || !s.no ? [e.no, e.date] : [s.no, madeOn(s)];
    steps.push({ no, date, starts: s.date, forImport: +s.what.includes('import only') });
  }
  const [first] = steps.sort((a, b) => byText(a.starts, b.starts) || a.forImport - b.forImport || byText(a.no, b.no) || byText(a.date, b.date));          // of two orders of one day, the one on making and selling is named
  return first ? { no: first.no, date: first.date, ...first.starts === first.date ? {} : { starts: first.starts } } : null;
}
/** The order that came later, in a sentence. The day on which it starts is never given as its date. */
const laterSaid = after => !after ? '' : after.starts ? `An order that started later may cover it: ${after.no} of ${after.date}, in force from ${after.starts}.` : `An order that came later may cover it: ${after.no} of ${after.date}.`;

function answer(result, message, registry, q, more = {}) {
  const base = {
    result, status: null, since: null, message, ask: [], questions: [], matches: [], similar: [], unknown_names: [], suggestions: {},
    ingredients: q.ingredients.map(i => ({ name: i.name, strength: i.strength })), mentions: 0, came_later: null,
    covers_until: registry.covers_until, orders_read: registry.sources_count, ...more,
  };
  base.questions = base.ask.map(a => question(a, q, base.matches));
  return base;
}
/** The conditions shown are those of the present order, so a past day with another status shows none. */
function asMatch(e, fits, ask, onDate, whyNot = [], decide = null, misses = [], via = null) {
  const [status, since] = entryStatus(e, onDate), step = ({ no, date, what }) => ({ no, date, what }), last = e.chain.findLast(s => !onDate || s.date <= onDate)?.what ?? '';
  return { id: e.id, text: e.text, action: e.action, applies: fits, ask, why_not: whyNot, decide: fits === 'class' ? decide ?? 'group' : decide, misses: status === e.status ? misses : [], status, since,
    strengths: e.ingredients.map(i => i.strength), form: e.form, age_below: e.age_below, species: e.species, animals: e.animals ?? null, condition_text: status === e.status ? e.condition_text : null,
    import_only: (e.condition_text ?? '').startsWith('Import only'), open_questions: e.open_questions,
    left_out: status === 'unknown' && last.includes('leaves out'),             // G.S.R. 578(E) stops chloramphenicol with other drugs, except with streptomycin
    sale_from: status && onDate && onDate < (SALE_FROM[e.id] ?? '') ? SALE_FROM[e.id] : null, via: via && step(via),
    later: via ? e.chain.filter(c => c.date > via.date && !(onDate && c.date > onDate)).map(step) : [] };
}
/* ---------- orders that name only groups of drugs ("vitamins with analgesics") ---------- */
// Members are ours, not the order's, so a hit is never a verdict: the answer is always that a pharmacist has to decide.
// The words for a group, when they are typed in place of a name. They find the orders about the group and never a product.
export const GROUP_WORDS = Object.entries({
  'vitamin': '(?:multi[\\s-]?)?vitamins?|विटामिन',
  'analgesic': 'analgesics?|anti[\\s\\-]?inflammator(?:y|ies)|nsaids?|pain[\\s-]?killers?|दर्द[\\s-]?(?:निवारक|नाशक)|antipyretics?',
  'sedative': 'sedatives?|tranquilli[sz]ers?|hypnotics?|anxiolytics?',
  'antihistamine': 'anti[\\s\\-]?histamin(?:es?|ics?)',
  'cough suppressant': 'anti[\\s\\-]?tussives?|cough\\s+suppressants?',
  'antidiarrhoeal': 'anti[\\s\\-]?diarrh?o?eals?',
  'electrolyte': 'electrolytes?',
  'h2 blocker': 'h[\\s\\-]?2\\s+(?:blockers?|(?:receptor\\s+)?antagonists?)',
  'antacid': 'antacids?',
  'tb drug': 'anti[\\s\\-]?(?:tb|tubercular)(?:\\s+(?:drugs?|medicines?))?|tb\\s+(?:drugs?|medicines?)',
  'worm medicine': 'anthelmintics?|de?worm(?:ing|er)s?(?:\\s+medicines?)?|worm\\s+medicines?',
  'laxative': 'laxatives?|purgatives?|cathartics?',
  'antispasmodic': 'anti[\\s\\-]?spasmodics?',
  'enzyme': '(?:digestive\\s+)?enzymes?',
  'bronchodilator': 'broncho[\\s\\-]?dilators?',
  'sulphonamide': 'sul(?:ph|f)onamides?|sul(?:ph|f)a\\s+drugs?',
  'stimulant': '(?:cns\\s+|central\\s+nervous\\s+system\\s+)?stimulants?',
  'glycerophosphate': 'glycero\\s?phosphates?',
  'essential oil': 'essential\\s+oils?',
  'ayurvedic drug': '(?:ayurvedic|siddha|unani)(?:\\s+(?:drugs?|medicines?))?|आयुर्वेदिक(?:\\s+(?:दवा|दवाई|औषधि))?',
}).map(([g, p]) => [g, new RegExp(`^(?:${p})$`, 'iu')]);
export const GROUP_NAMES = new Set(GROUP_WORDS.map(([g]) => g));
const GROUPS = Object.fromEntries(Object.entries({
  'vitamin': 'vitamin a|thiamine|riboflavin|nicotinamide|calcium pantothenate|pyridoxine|biotin|folic acid|methylfolate|cyanocobalamin|mecobalamin|vitamin c|vitamin d3|calcitriol|vitamin e|vitamin k1',
  'analgesic': 'paracetamol|aspirin|ibuprofen|diclofenac|aceclofenac|nimesulide|naproxen|ketoprofen|dexketoprofen|ketorolac|mefenamic acid|meloxicam|piroxicam|lornoxicam|tenoxicam|indomethacin|etoricoxib|celecoxib|etodolac|s-etodolac|analgin|propyphenazone|antipyrine|tramadol|tapentadol|pentazocine|codeine|morphine|tolfenamic acid|oxyphenbutazone|sodium salicylate|flupirtine',
  'sedative': 'diazepam|chlordiazepoxide|lorazepam|clonazepam|alprazolam|nitrazepam|etizolam|phenobarbitone|zolpidem|buspirone|chlormezanone|chlorpromazine|trifluoperazine|haloperidol',
  'antihistamine': 'chlorpheniramine|cetirizine|levocetirizine|fexofenadine|bilastine|ebastine|rupatadine|diphenhydramine|promethazine|pheniramine|cyproheptadine|hydroxyzine|triprolidine|buclizine|meclizine|doxylamine|methdilazine|terfenadine|ketotifen|loratadine|desloratadine|azelastine|acrivastine',
  'cough suppressant': 'codeine|dextromethorphan|pholcodine|noscapine',
  'antidiarrhoeal': 'loperamide|diphenoxylate|racecadotril|kaolin|pectin|attapulgite|activated charcoal',
  'electrolyte': 'oral rehydration salts|sodium chloride|potassium chloride',
  'h2 blocker': 'ranitidine|famotidine|cimetidine|nizatidine|roxatidine|lafutidine',
  'antacid': 'aluminium hydroxide|magnesium hydroxide|magnesium trisilicate|magnesium carbonate|calcium carbonate|magaldrate|sodium bicarbonate',
  'tb drug': 'isoniazid|rifampicin|pyrazinamide|ethambutol|ethionamide',
  'worm medicine': 'albendazole|mebendazole|levamisole|pyrantel|praziquantel|diethylcarbamazine|ivermectin',
  'laxative': 'bisacodyl|lactulose|isabgol|docusate|sodium picosulfate|senna|liquid paraffin',
  'antispasmodic': 'dicyclomine|hyoscine|drotaverine|mebeverine|camylofin|propantheline|pitofenone|fenpiverinium|clidinium',
  'enzyme': 'pancreatin|pancrelipase|lipase|amylase|protease|papain|fungal diastase|pepsin|lactase',
  'bronchodilator': 'salbutamol|levosalbutamol|terbutaline|formoterol|salmeterol|theophylline|etofylline|aminophylline|doxofylline|acebrophylline|choline theophyllinate|bambuterol|ephedrine|ipratropium|tiotropium',
  'penicillin': 'penicillin|penicillin v|amoxicillin|ampicillin|cloxacillin|dicloxacillin|flucloxacillin|piperacillin',
  'sulphonamide': 'sulfamethoxazole|sulfadiazine|sulfadoxine|sulfadimidine|sulfaguanidine|phthalylsulfathiazole|succinylsulfathiazole',
  'tetracycline': 'tetracycline|oxytetracycline|demeclocycline|doxycycline|minocycline|chlortetracycline',
  'ascorbic acid': 'vitamin c',
  'stimulant': 'caffeine|strychnine|nikethamide',
  'glycerophosphate': 'sodium glycerophosphate|calcium glycerophosphate|potassium glycerophosphate|manganese glycerophosphate|iron glycerophosphate',
  'essential oil': 'eucalyptus oil|peppermint oil|clove oil|cinnamon oil|cardamom oil|caraway oil|ginger oil|anise oil|dill oil|fennel oil|lemon oil|orange oil|lavender oil|tea tree oil',
  'alcohol': 'alcohol',
  'ayurvedic drug': 'ashwagandha|shatavari|brahmi|tulsi|triphala|guggul|arjuna|giloy|shilajit|neem|amla|punarnava|gokhru|safed musli|kutki|vasaka|bhringraj|haritaki|trikatu|herbal',
}).map(([k, v]) => [k, new Set([...v.split('|'), ...GROUP_NAMES.has(k) ? [k] : []])]));
const GROUP_ORDERS = {                          // order -> pairs of groups it joins. '*': any other name. null: the group alone is enough
  'G.S.R. 578(E)|1983-07-23#2': [['vitamin', 'analgesic'], ['vitamin', 'sedative']],
  'G.S.R. 578(E)|1983-07-23#9': [['antihistamine', 'antidiarrhoeal']],
  'G.S.R. 578(E)|1983-07-23#10': [['penicillin', 'sulphonamide']],
  'G.S.R. 578(E)|1983-07-23#11': [['vitamin', 'analgesic']],
  'G.S.R. 578(E)|1983-07-23#12': [['tetracycline', 'ascorbic acid']],
  'G.S.R. 578(E)|1983-07-23#17': [['vitamin', 'tb drug']],
  'G.S.R. 999(E)|1990-12-26#28': [['sedative', 'analgesic']],
  'G.S.R. 999(E)|1990-12-26#30': [['h2 blocker', 'antacid']],
  'G.S.R. 999(E)|1990-12-26#31': [['essential oil', 'alcohol']],
  'G.S.R. 69(E)|1991-02-11#34': [['antihistamine', 'antihistamine']],
  'G.S.R. 69(E)|1991-02-11#35': [['worm medicine', 'laxative']],
  'G.S.R. 69(E)|1991-02-11#37': [['laxative', 'enzyme'], ['antispasmodic', 'enzyme']],
  'G.S.R. 731(E)|1994-09-30#51': [['antidiarrhoeal', 'electrolyte']],
  'G.S.R. 633(E)|1995-09-13#56': [['ayurvedic drug', '*']],
  'G.S.R. 69(E)|1991-02-11#39': [['cough suppressant', 'antihistamine']],
  'G.S.R. 69(E)|1991-02-11#40': [['cough suppressant', 'bronchodilator'], ['antihistamine', 'bronchodilator']],
  'G.S.R. 69(E)|1991-02-11#41': [['glycerophosphate', null], ['stimulant', 'vitamin']],
  'G.S.R. 290(E)|2008-04-16#36': [['bronchodilator', 'cough suppressant'], ['bronchodilator', 'antihistamine']],
};
const GROUP_FORMS = { 'G.S.R. 69(E)|1991-02-11#41': [...LIQUID, 'oral'] };          // "liquid oral tonic preparations"
/** Could a product with these ingredient names (a set) fall under this class order? */
function inClass(e, names, form) {
  if (form && !(GROUP_FORMS[e.id] ?? [form]).includes(form)) return false;
  if (e.id.endsWith('#17') && names.size === 2 && names.has('isoniazid') && names.has('pyridoxine')) return false;   // the order itself leaves this pair out
  const each = [...names];
  for (const [a, b] of GROUP_ORDERS[e.id] ?? []) {
    const mine = each.filter(x => GROUPS[a].has(x));
    if (mine.length && (b === null || (b === '*' ? each.some(x => !GROUPS[a].has(x)) : mine.some(x => each.some(y => y !== x && GROUPS[b].has(y)))))) return true;
    if (each.length === 1 && GROUP_NAMES.has(each[0]) && [a, b].includes(each[0])) return true;              // only the word for the group was typed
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
/** Does this printed number, "S.O. 815(E)", carry the series and the number that were asked for? */
function numbered(no, [series, n]) {
  const found = /\d+/.exec(no ?? '');
  return Boolean(found) && no.split('(')[0].replace(/[^A-Z]/g, '') === series && Number(found[0]) === n;
}
/** null, or the step of the chain that carries this order number. {} when it is the entry's own number.
 *  An order that was quashed, replaced, changed or withdrawn later lives on only in the chain of the entry it became. */
export function numberedIn(entry, number, year = null) {
  if (numbered(entry.no, number) && (!year || entry.date.startsWith(year))) return {};
  return entry.chain.find(c => numbered(c.no, number) && (!year || madeOn(c).startsWith(year))) ?? null;
}
function byNumber(q, registry, onDate) {
  const [series, n] = q.number, hits = [];
  for (const e of registry.entries) { const step = numberedIn(e, q.number, q.year); if (step) hits.push([e, step.date ? step : null]); }
  const matches = hits.map(([e, via]) => asMatch(e, 'yes', [], onDate, [], null, [], via));
  const days = [...new Set(hits.map(([e, via]) => via ? madeOn(via) : e.date))].sort();
  const printed = `${[...series].join('.')}. ${n}(E)`;
  if (!hits.length) {
    const other = q.year ? [...new Set(registry.entries.flatMap(e => { const step = numberedIn(e, q.number); return step ? [step.date ? madeOn(step) : e.date] : []; }))].sort() : [];
    return answer('NOT_FOUND', `${printed}${q.year ? ` of ${q.year}` : ''} is not among the ${registry.sources_count} orders we have read, up to ${registry.covers_until}.`
      + (other.length ? ` There is another order with this number, of ${other.join(' and ')}.` : ''), registry, q);
  }
  if (days.length > 1) return answer('NEED_MORE', `${printed} was used ${days.length} times, on ${days.join(' and ')}. They are different orders.`, registry, q, { ask: ['date'], matches });
  let early = onDate && onDate < days[0] ? `${printed} of ${days[0]} had not been made yet on ${onDate}.` : '';
  if (hits.length > 1) {
    const states = new Set(matches.map(m => m.status));
    if (!early && states.size === 1 && states.has(null)) early = `${printed} of ${days[0]} had not started yet on ${onDate}.`;
    return answer('MATCH', early || `${printed} of ${days[0]} covers ${hits.length} entries. Read the one for your product.`, registry, q, { matches, status: states.size === 1 ? matches[0].status : null });
  }
  const [e, via] = hits[0], m = matches[0], more = { matches, status: m.status, since: m.since };
  if (!early && onDate && onDate < (via ? via.date : startsOn(e))) early = `${printed} of ${days[0]} had not started yet on ${onDate}.`;
  const words = scoped(m), stands = m.status ? `${words}${words === m.text ? '' : ','} ${says(m, onDate)}` : `${e.no} of ${e.date} had not started yet on ${onDate}`, said = (...parts) => parts.filter(Boolean).join(' ');
  if (early) {                                  // the number is of a later day; an older order may have stood for the same product
    const [old, made] = orderThen(e, onDate);
    return answer('MATCH', early + (m.status ? ` Before it came ${old} of ${made}. On ${onDate}: ${stands}, since ${m.since}.` : ''), registry, q, more);
  }
  if (!via) return answer('MATCH', said(m.status ? `${e.no} of ${e.date}: ${stands}.` : `${stands}.`, stop(m.condition_text)), registry, q, more);
  const then = m.later.length ? ` After that: ${m.later.map(c => `${c.date}, ${c.what}`).join('; ')}.` : '';
  return answer('MATCH', said(`${printed} of ${days[0]}: ${via.what.replace(/, printed on [0-9-]+$/, '')}.${then} Where it stands ${onDate ? `on ${onDate}` : 'today'}: ${stands}${m.status ? `, since ${m.since}` : ''}.`, stop(m.condition_text)), registry, q, more);
}

export function check(query, registry, onDate = null) {
  const known = knownNames(registry), q = readNames(query, registry, known), { entries } = registry;
  if (q.number) return byNumber(q, registry, onDate);
  const ings = q.ingredients;
  const unknown = ings.filter(i => !known.has(i.name));
  if (!ings.length || unknown.length) {
    const names = unknown.map(i => i.typed), near = Object.fromEntries(unknown.map(i => [i.typed, suggestions(i.name, registry, known)]));
    const text = names.length ? `We do not know the name ${names.map(n => `'${n}'`).join(', ')}.` : 'Type the ingredients printed on the pack.';
    const hint = Object.entries(near).filter(([, s]) => s.length).map(([n, s]) => `'${n}': did you mean ${s.join(' or ')}?`).join('; ');
    return answer('NEED_MORE', [text, hint].filter(Boolean).join(' '), registry, q, { ask: ['name'], unknown_names: names, suggestions: near });
  }
  const matches = [], mine = new Set(ings.map(i => i.name)), named = m => namedOrder(m, entries.find(e => e.id === m.id), onDate);
  let classes = [];
  for (const e of entries) {
    const [status] = entryStatus(e, onDate);
    if (status === null) continue;
    if (e.match === 'class') {
      if (inClass(e, mine, q.form)) classes.push(asMatch(e, 'class', [], onDate));
      continue;
    }
    const paired = pairUp(e, ings);
    if (!paired) {
      const kind = mine.size === 1 && TEST_KINDS[ings[0].name];       // a test, and the pack does not say of which kind
      if (kind && e.ingredients.some(i => i.name === kind)) classes.push(asMatch(e, 'class', [], onDate, [], 'kind'));
      continue;
    }
    const [pairs, rest] = paired;
    if ((e.match === 'exact' && rest.length && !rest.every(i => flavours(e).includes(i.name))) || (e.match === 'contains_with_other' && !rest.length)) continue;
    const [fits, ask, whyNot, decide] = applies(e, pairs, q, status, onDate);
    matches.push(asMatch(e, fits, ask, onDate, whyNot, decide, fits === 'yes' && status === 'restricted' ? missed(e, pairs, q) : []));
  }
  classes = classes.filter(c => !(c.species === 'animal' && q.species === 'human') && !(c.species === 'human' && q.species === 'animal'));
  const other = m => q.form === 'kit' && m.form !== 'kit';                    // for a kit, the order that names a kit comes first
  const found = [...matches, ...classes].sort((a, b) => tier(a) - tier(b) || a.import_only - b.import_only || other(a) - other(b) || byText(b.since, a.since) || byText(a.id, b.id));
  const groups = ings.filter(i => GROUP_NAMES.has(i.name)).map(i => i.typed);
  if (groups.length) {                        // "antihistamine" stands for many drugs, so an order about one of them would be missed
    const typed = `'${groups.join("' and '")}' ${groups.length === 1 ? 'is the name of a group, not of a drug' : 'are names of groups, not of drugs'}. Type each name printed on the pack.`;
    const [top] = found.sort((a, b) => (a.applies !== 'class') - (b.applies !== 'class'));
    const first = top ? `${top.applies === 'class' ? 'Orders cover whole groups' : 'An order names a part of it'}: ${named(top)}. ` : '';
    return answer('NEED_MORE', first + typed, registry, q, top ? { matches: found, status: top.status, since: top.since }
      : { ask: ['name'], unknown_names: groups, suggestions: Object.fromEntries(groups.map(g => [g, []])) });
  }
  if (q.kit && !(found.length && ['yes', 'depends'].includes(found[0].applies) && STOPPED.includes(found[0].status)) && !kitOf(ings.map(i => i.name), entries)
    && packsInKit(orderWords((typeof query === 'string' ? query : query.text) ?? ''), p => parseQuery(p, registry.aliases).ingredients).length) {
    const pack = `kit of ${ings[0].typed}`;
    return answer('NEED_MORE', `We do not know the name '${pack}'. Type the ingredients of one pack at a time.`, registry, q, { ask: ['name'], unknown_names: [pack], suggestions: { [pack]: [] } });
  }
  const near = similarOrders(ings, entries, onDate);
  const after = !found.length || ['no', 'class'].includes(found[0].applies) || !ACTIVE.includes(found[0].status) ? cameLater(query, registry, onDate) : null;
  // A close product that is stopped is always shown next to a weaker hit. It is the answer when the only orders found are about
  // part of the product and do not fit (say, an animal order for one ingredient).
  const whole = found.some(m => m.strengths.length === ings.length);
  if (found.length && (found[0].applies !== 'no' || whole || !near.length)) {
    const top = found[0], first = named(top);
    const more = { matches: found, status: top.status, since: top.since, similar: near, came_later: after };
    const say = (...parts) => parts.filter(Boolean).join(' ');
    if (top.applies === 'yes') {
      const open = !['prohibited', 'suspended'].includes(top.status);
      return answer('MATCH', say(`${first} ${says(top, onDate)}, since ${top.since}.`, top.sale_from && `On that day only making was stopped; sale and distribution stopped on ${top.sale_from}.`, ...top.misses.map(k => MISS[k]), stop(top.condition_text), open && otherwise(found, entries, onDate), laterSaid(after), open && NOT_CLEARANCE), registry, q, more);
    }
    if (top.applies === 'class') {
      const covers = { use: 'An order covers this drug for some uses only, or leaves some uses out', form: 'An order covers this product in one kind of form only', kind: 'An order covers one kind of this test only' }[top.decide]
        ?? (top.import_only ? 'An order stops import only' : 'An order covers a whole class of drugs');
      const whether = top.decide === 'group' && !top.import_only ? 'belongs to it' : 'is covered';
      return answer('NEED_MORE', say(`${covers}: ${first}.`, ['use', 'kind'].includes(top.decide) && stop(top.condition_text), `A pharmacist has to decide whether this product ${whether}.`, laterSaid(after)), registry, q, more);
    }
    if (top.applies === 'depends') {
      const ask = ASK_ORDER.filter(a => found.some(m => m.applies === 'depends' && m.ask.includes(a)));
      return answer('CONDITIONAL', say(`An order exists, and whether it applies depends on what is on the pack or who takes it: ${first} ${says(top, onDate)}.`, laterSaid(after)), registry, q, { ask, ...more });
    }
    return answer('CONDITIONAL', say('Orders exist for this drug, but their conditions do not fit what you entered.', otherwise(found, entries, onDate), laterSaid(after), NOT_CLEARANCE), registry, q, more);
  }
  const none = after ? `No ban in force on ${onDate} found in the ${registry.sources_count} orders we have read. ${laterSaid(after)}`
    : `No ban found in the ${registry.sources_count} orders we have read, up to ${registry.covers_until}.`;
  if (near.length) {
    const d = near[0].difference;
    const how = { swapped: `yours has ${d.yours} where the order has ${d.order}`, added: `yours also has ${d.yours}`, missing: `the order also has ${d.order}` }[d.kind];
    return answer('SIMILAR', `${none} But a very close product is under an order: ${near[0].text} (${how}). Ask a pharmacist.`, registry, q, { similar: near, matches: found, came_later: after });
  }
  // Orders that stop this name only together with others: an exact combination, "with any other drug", or a class of combinations.
  const together = e => e.match === 'exact' || e.match === 'contains_with_other' || (e.match === 'class' && e.text.toLowerCase().includes('combination'));
  const seen = entries.filter(e => together(e) && STOPPED.includes(entryStatus(e, onDate)[0]) && [...mine].every(n => e.ingredients.some(i => i.name === n))).length;
  const extra = seen ? ` The same name is part of ${seen} stopped combination${seen > 1 ? 's' : ''}, so enter every ingredient on the pack.` : '';
  return answer('NOT_FOUND', `${none}${extra} ${NOT_CLEARANCE}`, registry, q, { mentions: seen, came_later: after });
}

/* ---------- for the screen only: suggestions while typing, and names in spoken text ---------- */
/** known: every name we can say something about. listed: the names in the orders themselves; only those can ever change. */
export function buildIndex(registry) {
  const known = knownNames(registry), listed = listedNames(registry), rows = [...listed].map(n => ({ find: n, name: n }));
  for (const [k, v] of Object.entries(registry.aliases)) if (k !== v) rows.push({ find: k, name: v, via: k });
  return { known, listed, rows: rows.sort((a, b) => byText(a.find, b.find)), registry };
}
/** Words that packs print around the names: "Each uncoated tablet contains:", "125 mg/5 ml". The words for the form stay: some orders name dispersible or enteric coated tablets only. */
export function plainPack(text) {
  return perVolume(clean(text).replace(/\beach\b([^:+,]*?)\bcontains?\b\s*:?/gi, (_, unit) => /(?:(?:dispersible|enteric[\s-]+coated|chewable|film[\s-]+coated)\s+)?(?:tablet|capsule)/i.exec(unit)?.[0].toLowerCase() ?? '')).trim();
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
  let s = plainUnits(clean(text).replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966)));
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
