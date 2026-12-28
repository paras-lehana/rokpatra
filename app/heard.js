// Turns a heard sentence into questions for the person: which medicine names could each part be, and which words were not understood.
// Nothing is chosen here. The names come from the registry and its list of other spellings.
import { parseQuery } from './engine.js';
import { findNames, LITTLE_WORDS } from './spoken.js';
import { amounts } from './amounts.js';

const DIGITS = /[\u0966-\u096f\u09e6-\u09ef\u0a66-\u0a6f\u0ae6-\u0aef\u0b66-\u0b6f\u0be6-\u0bef\u0c66-\u0c6f\u0ce6-\u0cef\u0d66-\u0d6f]/g;
const MG = /মিলি ?গ্রাম|মিলি ?গ্ৰাম|மில்லி ?கிராம்|మిల్లీ ?గ్రాము?లు?|ಮಿಲಿ ?ಗ್ರಾಂ?|മില്ലി ?ഗ്രാം|મિલી?ગ્રામ|ਮਿਲੀ ?ਗ੍ਰਾਮ|ମିଲି ?ଗ୍ରାମ/g;
const plain = text => amounts(String(text ?? '').normalize('NFC').replace(DIGITS, d => String((d.charCodeAt(0) & 0x7f) - 0x66)).replace(MG, 'mg').replace(/\s+/g, ' ').trim());
const same = (a, b) => a.toLowerCase() === b.toLowerCase();

/** [{ heard, names: [best first] }] in the order they were said */
function groupsIn(text, names, aliases) {
  const out = [];
  for (const { name, heard } of findNames(text, names, aliases)) {
    if (out.at(-1)?.heard !== heard) out.push({ heard, names: [] });
    out.at(-1).names.push(name);
  }
  return out;
}
const amountIn = words => parseQuery(`x ${words}`, {}).ingredients[0]?.raw ?? null;
/** An amount that follows a name belongs to it: "nimesulide 200 milligram". Gives [amount or null, the rest]. */
function amountFirst(rest) {
  const m = /^[\s,]*(\d[\d.,]*\s*[^\s,;/+]*(?:\s*\/\s*\d+\s*[^\s,;/+]+)?)/u.exec(rest);
  if (!m) return [null, rest];
  const amount = amountIn(m[1]);
  if (amount) return [amount, rest.slice(m[0].length)];
  const two = /^[\s,]*(\d[\d.,]*\s+[^\s,;/+]+)/u.exec(rest), later = two && amountIn(two[1]);
  return later ? [later, rest.slice(two[0].length)] : [null, rest];
}
/** "200 milligram nimesulide": the amount that stands right before a name. */
function amountLast(before) {
  const m = /(\d[\d.,]*\s*[^\s\d,;/+]*)(?:\s+of)?[\s,]*$/iu.exec(before), amount = m && amountIn(m[1]);
  return amount ? [amount, before.slice(0, m.index)] : [null, before];
}
/** A word that says who takes it, the form, or nothing at all is not a missed medicine. Everything else is shown to the person. */
const isLeft = word => /\d/.test(word) || /\p{L}/u.test(word) && !LITTLE_WORDS.includes(word.toLowerCase()) && !/^(?:mg|mcg|g|ml|iu|%)$/i.test(word) && parseQuery(word, {}).ingredients.length > 0;

/**
 * { text, groups: [{ heard, names, strength, other }], left: [words] }
 * others: further guesses of the recogniser for the same sentence. A name that is only in one of them comes as its own group with other = true.
 */
export function understand(said, others, names, aliases) {
  const text = plain(said), groups = groupsIn(text, names, aliases);
  const gaps = [];                                   // the words before each name, and after the last one
  let rest = text;
  for (const g of groups) {
    const at = rest.toLowerCase().indexOf(g.heard.toLowerCase());
    gaps.push(rest.slice(0, Math.max(at, 0)));
    if (at >= 0) rest = rest.slice(at + g.heard.length);
  }
  gaps.push(rest);
  // All amounts before their names, or all after. When a sentence has both, no amount is given to a name: it is listed as not understood.
  const before = groups.length > 0 && amountLast(gaps[0])[0] !== null, after = amountFirst(gaps.at(-1))[0] !== null;
  groups.forEach((g, i) => {
    g.other = false; g.strength = null;
    if (before && !after) [g.strength, gaps[i]] = amountLast(gaps[i]);
    if (!before) [g.strength, gaps[i + 1]] = amountFirst(gaps[i + 1]);
  });
  let left = gaps.join(' ');
  for (const g of groups) left = left.replaceAll(g.heard, ' ');        // said twice
  const known = new Set(groups.flatMap(g => g.names));
  for (const guess of (others ?? []).map(plain)) {
    for (const g of groupsIn(guess, names, aliases)) {
      if (g.names.some(n => known.has(n)) || groups.some(x => same(x.heard, g.heard))) continue;
      g.names.forEach(n => known.add(n));
      groups.push({ ...g, strength: null, other: true });
    }
  }
  return { text, groups, left: left.split(/[\s,.;:!?।]+/).filter(isLeft) };
}
