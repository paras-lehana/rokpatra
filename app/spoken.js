// Finds medicine names in a spoken sentence, by sound. Mirrors rokpatra/spoken.py; both must pass data/spoken_cases.json.
// The reasons behind the tables and limits are written there. Keep the two files the same, line for line where possible.
//
// findNames(text, names, aliases) -> [{ name, heard, score }]
// Names that sound alike come back together with the same `heard`, best first. The person must choose; nothing is decided here.
import { canonical, key } from './engine.js';

const LIMIT = 10, LIMIT_JOINED = 6, LIMIT_FOUR = 5, SHORT_COST = 20, NEAR = 25, MAX_WORDS = 3;
const MIXED_UP = [/clofenac$/, /profen$/, /glitazone$/, /^gli.+ide$/, /predniso/];
const EVERYDAY_SOUNDS = ['rutin', 'mentol', 'laktas', 'selulas'];
const NOT_LISTED = ['azelnidipine', 'methimazole', 'nafcillin', 'ronidazole', 'sparfloxacin'];
export const LITTLE_WORDS = ('a an the is are was be of for from to in on at by and or not can may will it this that my we he she you i '
  + 'ka ke ki ko se par hai aur na का के की को से पर में है और ने न জন্য আর এবং এই সেই இந்த அந்த ஒரு மற்றும் '
  + 'ఈ ఆ మరియు కోసం અને આ છે માટે ಈ ಆ ಮತ್ತು എന്റെ ഈ ഒരു ਅਤੇ ਦਾ ਦੀ ਦੇ ਨੂੰ ਹੈ ଓ ଏହି ପାଇଁ').split(' ');

/* ---------- sound forms ---------- */
const table = (sounds, start) => new Map([...sounds].map((s, i) => [start + i, s]));
const LETTERS = table('aaiiuurleeeeoooo', 0x05);
const CONSONANTS = table('kkggnccjjnttddnttddnnpfbbmirrllZvsssh', 0x15);
const VOWEL_SIGNS = table('aiiuurreeeeoooo', 0x3E);
const VIRAMA = 0x4D, ANUSVARA = 0x02;
const TAMIL = { 'க': 'K', 'ச': 'S', 'ட': 'T', 'த': 'T', 'ப': 'P' };
const OWN_CONSONANTS = { 'য': 'j', 'ଯ': 'j', 'ୟ': 'i', 'ୱ': 'v', 'ੜ': 'r' };
const NO_VOWEL = { 'ৎ': 't', 'ੰ': 'n', 'ൺ': 'n', 'ൻ': 'n', 'ർ': 'r', 'ൽ': 'l', 'ൾ': 'l', 'ൿ': 'k', 'ॲ': 'e' };
const PAIRS = [['ஃப', '\u0bab'], ['ற்ற', 'ட'], ['റ്റ', 'ട'], ['ന്റ', 'ന്ട'], ['ड़', 'र'], ['ढ़', 'र'], ['ড়', 'র'], ['ঢ়', 'র'],
  ['ଡ଼', 'ର'], ['ଢ଼', 'ର'], ['য়', 'ୟ']].map(([a, b]) => [a.normalize('NFC'), b]);

const ENGLISH = [[/ph/g, 'f'], [/ght/g, 't'], [/ch(?=[lr]|o[ln])/g, 'k'], [/t?ch/g, 'C'], [/sh/g, 's'], [/^ps/, 's'], [/^x/, 'j'], [/x/g, 'ks'],
  [/qu?/g, 'kv'], [/c(?=[eiy])/g, 's'], [/c/g, 'k'], [/C/g, 'c'], [/g(?=[eiy])/g, 'j'], [/z/g, 'j'], [/w/g, 'v'],
  [/(?<=[^aeiouy])h/g, ''], [/(?<=[^aeiouy])e$/, ''], [/(?<=[^aeiouy])er$/, 'a'], [/ee|ea|ey/g, 'i'], [/oo|ou|eu|ew/g, 'u'],
  [/au|aw|oa|ow/g, 'o'], [/ai|ay|ae|oe/g, 'e'], [/y/g, 'i']];

const ENDINGS = {
  0x0900: 'वर ला चा ची चे च्या ने मध्ये साठी', 0x0980: 'ের র কে তে ে টা টি', 0x0A80: 'ની નો નું ના ને માં થી પર', 0x0B00: 'ର କୁ ରେ ଟି',
  0x0B80: 'ுக்கு க்கு ும் ின் ில் ை ால்', 0x0C00: 'పై కు కి ను ని లో తో', 0x0C80: 'ಗೆ ಕ್ಕೆ ನ್ನು ದ ನಲ್ಲಿ', 0x0D00: 'ിന് ിനെ ിന്റെ ിൽ ിനും ും' };

const WORD = /[A-Za-z0-9]+|[\u0900-\u0963\u0966-\u0d7f\u200c\u200d]+/g;
const GAP = /^[ \t\r\n\u00a0-]+$/;
const VOWELS = 'aeiou@';
const block = word => word.charCodeAt(0) & ~0x7F;
const noJoiners = s => s.replace(/[\u200c\u200d]/g, '');

const tidy = sound => sound.replace(/N(?=[pbfP]|$)/g, 'm').replace(/N/g, 'n').replace(/ei/g, 'i').replace(/(.)\1+/g, '$1').replace(/@$/, '');

export function soundForm(word) {
  if (/[0-9]/.test(word)) return '';
  if (/^[a-z]/.test(word)) return tidy(ENGLISH.reduce((w, [rx, sound]) => w.replace(rx, sound), word));
  for (const [pair, one] of PAIRS) word = word.replaceAll(pair, one);
  const out = [];
  for (const ch of word) {
    const place = ch.charCodeAt(0) % 0x80;
    const consonant = OWN_CONSONANTS[ch] || TAMIL[ch] || CONSONANTS.get(place);
    if (NO_VOWEL[ch]) out.push(NO_VOWEL[ch]);
    else if (consonant) {
      if (out.at(-1) === '+' && (consonant === 'i' || 'যଯ'.includes(ch))) out.push('@');   // y after another consonant only colours the vowel
      else out.push(consonant, '@');
    } else if (VOWEL_SIGNS.has(place) || place === VIRAMA) {
      if (out.at(-1) === '@') out.pop();
      out.push(VOWEL_SIGNS.get(place) ?? '+');
    } else if (LETTERS.has(place)) out.push(LETTERS.get(place));
    else if (place === ANUSVARA) out.push('N');
    else if (place >= 0x66 && place <= 0x6F) return '';
  }
  if (!out.length) return '';
  if ([0x0B80, 0x0C00, 0x0C80].includes(block(word)) && out.at(-1) === 'u') out.pop();
  const sound = out.join('').replaceAll('+', '');
  return tidy(block(word) === 0x0B80 ? sound.replace(/(?<=[KTP])[iu](?=[lr])/g, '@') : sound);
}

/** The sound of some words said as one, with and without a joined ending on the last word. */
function heardForms(words) {
  const sounds = words.map(soundForm);
  if (!sounds.every(Boolean)) return [];
  const last = words.at(-1), end = sounds.pop();
  const cut = (ENDINGS[block(last)] || '').split(' ').filter(e => e && last.endsWith(e) && last.length > e.length + 3).map(e => last.slice(0, -e.length));
  return [...new Set([end, ...cut.map(soundForm)].map(e => tidy(sounds.join('') + e)))];
}

/* ---------- comparing two sound forms ---------- */
const CLOSE = { pb: 30, td: 30, kg: 30, pf: 30, bv: 20, fv: 40, sj: 20, cs: 30, cj: 30, gj: 30, ck: 50, mn: 30, rl: 50, dr: 50,
  Pp: 6, Pb: 6, Pf: 20, Pv: 40, Tt: 6, Td: 6, Kk: 6, Kg: 6, Kh: 20, Sc: 6, Ss: 6, Sj: 10 };
const DROP = Object.fromEntries([...[...'kgcjtdnpbfmrlvsKSTPZ'].map(s => [s, 100]), ['h', 40], ...[...'aeiou'].map(s => [s, 20]), ['@', 4]]);

function swapCost(a, b) {
  if (a === b) return 0;
  const va = VOWELS.includes(a), vb = VOWELS.includes(b);
  if (va && vb) {
    if ([a, b].sort().join('') === '@a') return 4;
    [a, b] = [a.replace('@', 'a'), b.replace('@', 'a')];
    return Math.abs('ieaou'.indexOf(a) - 'ieaou'.indexOf(b)) === 1 ? 10 : 20;
  }
  if (va || vb) return ['uv', 'vu'].includes(a + b) ? 30 : 120;
  return CLOSE[a + b] ?? CLOSE[b + a] ?? 100;
}
const SOUNDS = Object.keys(DROP);
const SWAP = Object.fromEntries(SOUNDS.map(a => [a, Object.fromEntries(SOUNDS.map(b => [b, swapCost(a, b)]))]));

/** 3 up to and including the second consonant, then 2: a wrong start is worse than a wrong end. */
function factors(sound) {
  let seen = 0;
  const out = [...sound].map(s => { const f = seen < 2 ? 3 : 2; if (!VOWELS.includes(s)) seen++; return f; });
  return [...out, 2];
}
const weigh = sound => { const f = factors(sound); return [...sound].reduce((sum, s, i) => sum + f[i] * DROP[s], 0); };

/** Cheapest way from the name to what was heard, or null when it costs more than `most`. */
function distance(name, f, heard, most) {
  let row = [0];
  for (const h of heard) row.push(row.at(-1) + 3 * DROP[h]);
  for (let i = 0; i < name.length; i++) {
    const drop = f[i] * DROP[name[i]], swap = SWAP[name[i]], above = row;
    row = [above[0] + drop];
    for (let j = 0; j < heard.length; j++) {
      row.push(Math.min(above[j] + f[i] * swap[heard[j]], above[j + 1] + drop, row[j] + f[i + 1] * DROP[heard[j]]));
    }
    if (Math.min(...row) > most) return null;
  }
  return row.at(-1) <= most ? row.at(-1) : null;
}

/* ---------- the list of names ---------- */
const plain = name => (noJoiners(key(name).normalize('NFC')).match(WORD) || []).join(' ');

function buildIndex(names, aliases) {
  const listed = new Set(names.map(n => canonical(n, aliases)));
  const known = Object.entries(aliases).flat().filter(n => n.length > 4);
  const written = new Map([...names, ...known, ...NOT_LISTED].map(n => [plain(n), canonical(n, aliases)]));
  const forms = new Map();
  for (const [spelling, name] of written) {
    const words = spelling.split(' ').filter(Boolean), sounds = words.map(soundForm);
    if (!words.length || words.length > MAX_WORDS || !sounds.every(s => s.length > 2)) continue;
    const sound = tidy(sounds.join('')), id = sound + ' ' + name;
    if (!EVERYDAY_SOUNDS.includes(sound)) forms.set(id, { sound, name, words: Math.min(words.length, forms.get(id)?.words ?? MAX_WORDS) });
  }
  const entries = [...forms.values()].map(e => ({ ...e, factors: factors(e.sound), weight: weigh(e.sound),
    consonants: [...e.sound].filter(s => !VOWELS.includes(s)).length }));
  return { written, entries, listed };
}
let last = {};
function indexOf(names, aliases) {                  // the list is the same for the life of the page, so one is kept
  if (last.names !== names || last.aliases !== aliases) last = { names, aliases, index: buildIndex(names, aliases) };
  return last.index;
}

/** The largest difference at which this name still counts as heard; below 0 means never. */
function mostFor(entry, words, latin) {
  if (entry.consonants < (latin ? 4 : 3)) return -1;
  if (entry.consonants === 3) return words <= entry.words ? SHORT_COST : -1;
  if (entry.consonants === 4) return words <= entry.words ? Math.floor(entry.weight * LIMIT_FOUR / 100) : -1;
  return Math.floor(entry.weight * (words > entry.words ? LIMIT_JOINED : LIMIT) / 100);
}
const scoreOf = (entry, cost) => Math.max(0, Math.floor((200 * (entry.weight - cost) + entry.weight) / (2 * entry.weight)));

/** Map of name to score for every entry within `most(entry)` of one of the heard forms. */
function bestOf(forms, entries, most) {
  const found = new Map(), heardForms = forms.map(f => [f, weigh(f)]);
  for (const entry of entries) {
    const limit = most(entry);
    for (const [heard, weight] of heardForms) {
      if (limit < 0 || Math.abs(weight - entry.weight) > limit + 100) continue;
      const cost = distance(entry.sound, entry.factors, heard, limit);
      if (cost !== null) found.set(entry.name, Math.max(found.get(entry.name) ?? 0, scoreOf(entry, cost)));
    }
  }
  return found;
}

const bestFirst = found => [...found].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));

/** Map of name to score for the heard name and every name that is easily mixed up with it. */
function offer(forms, entries, found) {
  const [name] = bestFirst(found)[0];
  const close = new Map([...bestOf(forms, entries, e => Math.floor(e.weight * NEAR / 100)), ...found]);
  for (const family of MIXED_UP) {
    if (!family.test(name)) continue;
    const mates = entries.filter(e => family.test(e.name) && !close.has(e.name));
    for (const [n, s] of bestOf(forms, mates, e => e.weight)) close.set(n, s);
    for (const e of mates) if (!close.has(e.name)) close.set(e.name, 0);
  }
  return close;
}

export function findNames(text, names, aliases) {
  text = text.normalize('NFC');
  const { written, entries, listed } = indexOf(names, aliases);
  const words = [...text.matchAll(WORD)].map(m => ({ said: noJoiners(m[0].toLowerCase()), start: m.index, end: m.index + m[0].length }));
  const windows = [];
  for (let i = 0; i < words.length; i++) {
    for (let n = 1; n <= MAX_WORDS && i + n <= words.length; n++) {
      if (n > 1 && !GAP.test(text.slice(words[i + n - 2].end, words[i + n - 1].start))) break;
      const said = words.slice(i, i + n).map(w => w.said);
      const forms = heardForms(said), exact = written.get(said.join(' '));
      if (n > 1 && !exact && (LITTLE_WORDS.includes(said[0]) || LITTLE_WORDS.includes(said.at(-1)))) continue;
      const found = exact ? new Map([[exact, 100]]) : bestOf(forms, entries, e => mostFor(e, n, /^[a-z]/.test(said.at(-1))));
      if (found.size) windows.push({ top: Math.max(...found.values()), n, i, forms, found });
    }
  }
  const owner = new Map(), groups = new Map();
  for (const { n, i, forms, found } of windows.sort((a, b) => b.top - a.top || b.n - a.n || a.i - b.i)) {
    const mine = Array.from({ length: n }, (_, k) => i + k);
    const taken = mine.find(w => owner.has(w));
    if (taken === undefined) {
      for (const w of mine) owner.set(w, i);
      groups.set(i, { heard: text.slice(words[i].start, words[i + n - 1].end), offered: offer(forms, entries, found) });
    } else {
      const { offered } = groups.get(owner.get(taken)), top = Math.max(...offered.values());
      for (const [name, s] of found) if (!offered.has(name)) offered.set(name, Math.min(s, top - 1));
    }
  }
  const hits = [], said = new Set();
  for (const [, { heard, offered }] of [...groups].sort((a, b) => a[0] - b[0])) {
    const onList = bestFirst(offered).filter(([name]) => listed.has(name));
    // said before, or nearer to a medicine that is not on the list
    if (said.has(heard.toLowerCase()) || !onList.length || onList[0][1] < Math.max(...offered.values())) continue;
    said.add(heard.toLowerCase());
    hits.push(...onList.map(([name, s]) => ({ name, heard, score: s / 100 })));
  }
  return hits;
}
