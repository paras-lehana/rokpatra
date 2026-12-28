// Amounts the way people write them. Everything that is typed, spoken or pasted passes here first. The twin in Python is in rokpatra/lookup.py.
const r = String.raw, B = r`(?<![\p{L}\p{N}_\u0900-\u097F])`, E = r`(?![\p{L}\p{N}_\u0900-\u097F])`;
const UNIT = r`(?:%|(?:mg|mcg|µg|μg|gm|g|i\.?u\.?|miu|sp\s+units?|units?|crores?|million|billion|meq|mmol)(?![a-z]))`;
const NUM = r`[0-9][0-9,]*(?:\.[0-9]+)?`;
const WRITTEN = r`(?:ml(?![a-z])|mi+l+i|mi+cro|m\.\s?g|mgm?s?(?![a-z])|mcgs|[uµμ]g|gra+m|gms|मि|माइक्रो|एम|ग्रा|आई|यूनिट)`;        // units that plainUnits() in engine.js puts in one spelling later
const COMMAS = new RegExp(r`(?<![0-9.,])(?:[0-9]+(?:,[0-9]+)+(?=(?:\.[0-9]+)?\s*(?:${UNIT}|${WRITTEN}))|[0-9]{1,3}(?:,[0-9]{3})*,000(?![0-9.,]))`, 'giu');
const SPACED = new RegExp(r`(?<![0-9.,])([0-9]{1,3})\s(?=000\s*(?:${UNIT}|${WRITTEN}))`, 'giu');                                             // "1 000 mg"
const THOUSANDS = /^(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})$/;
const EACH = new RegExp(r`${NUM}\s*${UNIT}`, 'giu');

/** ".25%" is 0.25 %, "0,5 mg" is 0.5 mg, and "2,5 mg" or "100,200 mg" is no number of its own: it may be a list, so it becomes "2/5 mg" and the
 *  strength stays open. "1,000 mg" and "1,00,000 IU" are left as they are. */
export function amounts(text) {
  text = String(text ?? '').replace(/(^|[\s(+/,;:=<>-])\.(?=[0-9])/g, (_, before) => before + '0.').replace(/(?<![0-9.,])0,(?=[0-9])/g, '0.').replace(SPACED, '$1');
  const alone = /[+&]|\s(?:and|with)\s/i.test(text) && (text.match(EACH) ?? []).length === 1;         // "glimepiride + metformin 2,500 mg"
  return text.replace(COMMAS, s => {
    const lone = /^[0-9]{3},[0-9]{3}$/.test(s) || (alone && /^[0-9]{1,2},[0-9]{3}$/.test(s));
    return THOUSANDS.test(s) && (s.endsWith('000') || !lone) ? s : s.replaceAll(',', '/');
  });
}
/** "1,000 mg" without the comma. */
export const whole = text => amounts(text).replace(COMMAS, s => s.replaceAll(',', ''));

/* ---------- limits, ranges and lists of amounts ---------- */
export const UPTO = r`(?:up\s?to|till|until|at\s+most|max(?:imum)?\.?)`, DOTTED = { ज: r`(?:ज\u093c?|\u095b)`, ड: r`(?:ड\u093c?|\u095c)` };      // letters with and without the dot below
const AMOUNT = r`(${NUM}\s*${UNIT})`, MORE = r`(?:${DOTTED.ज}्यादा|अधिक|ऊपर|zya+da|jya+da|u+par|oopar|adhik)`;
const OPEN_END = new RegExp(r`(?:${B}(?:${UPTO}|at\s+least|min(?:imum)?\.?|not\s+(?:above|over|below|under|exceeding|(?:more|less)\s+than))|>=|<=|≥|≤)\s*${AMOUNT}|`
  + r`${AMOUNT}\s*(?:(?:and|or|&)\s+(?:above|over|more|higher|below|under|less|lower)|तक|tak)${E}|`
  + r`${NUM}(?:\s?\+\s*${UNIT}|(?:\s*${UNIT})?\+(?=\s*(?:$|[,.;)?!]|(?:tab(?:let)?s?|cap(?:sule)?s?|गोली)${E})))`, 'giu');         // "100+ mg", "100mg+ tablet"
const OVER = new RegExp(r`(?:${B}(?:above|over|exceeding|(?:more|greater|higher)\s+than)\s*|>\s*)${AMOUNT}|${AMOUNT}\s+(?:(?:से|के|se|ke)\s+)?${MORE}${E}`, 'giu');
const LESS = new RegExp(r`(?:${B}(?:below|under|(?:less|lower)\s+than)\s*|<\s*)${AMOUNT}|${AMOUNT}\s+(?:(?:से|के|se|ke)\s+)?(?:कम|नीचे|kam|ni+che|neeche)${E}`, 'giu');
const EITHER = r`\s*(?:/|-|–|—|or|to|से|se|या|ya)\s*`;
const FROM_TO = new RegExp(r`(?<![A-Za-z0-9.,])(?<!\b[a-z]\s)${NUM}(?:\s*${UNIT})?(?:${EITHER}${NUM}(?:\s*${UNIT})?)*${EITHER}${NUM}\s*${UNIT}`, 'giu');
const BETWEEN = new RegExp(r`(?<=[0-9a-z%µμ.])${EITHER}(?=[0-9])`, 'giu');
const LISTED = new RegExp(r`(?<![A-Za-z0-9.,])${NUM}\s*${UNIT}(?:\s*(?:\+|,|;|&|and|/)\s*${NUM}\s*${UNIT})+(?=\s*(?:$|[+,;)\]]))`, 'giu');

/** Limits and ranges of an amount in one spelling: "over 100 mg" and "100 mg se zyada" become "above 100 mg", "100 to 200 mg" becomes "100/200 mg".
 *  "Up to 100 mg" and "100 mg or more" take the 100 in, which no order compares, so the amount is left out and asked for. */
export const limits = text => text.replace(OPEN_END, ' ').replace(OVER, (_, a, b) => ` above ${a ?? b} `).replace(LESS, (_, a, b) => ` below ${a ?? b} `)
  .replace(FROM_TO, run => run.replace(BETWEEN, '/'));
const VOLUME = new RegExp(r`(?<![A-Za-z0-9.,/])${NUM}\s*ml(?![a-z])(?:\s+(?:bottles?|vials?|ampoules?|packs?)${E})?`, 'giu'), ONE = new RegExp(AMOUNT, 'iu');
/** "125 mg ... 60 ml bottle": the size of the bottle is no part of a name. */
export const withoutVolume = text => ONE.test(text) ? text.replace(VOLUME, ' ') : text;
/** "100 mg, 200 mg" behind one name: two packs, so nothing is dropped and the strength stays open. */
export const listed = text => text.replace(LISTED, run => run.replace(/\s*(?:\+|,|;|&|and)\s*(?=[0-9])/gi, '/'));
