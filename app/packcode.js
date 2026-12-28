// Reads the text inside the code on a medicine pack and proposes the generic names in it. Nothing here opens a link, looks a number up
// or decides anything: a person compares every value with the pack before a check runs.
// India's rule 96(7) says WHAT a code must hold (code, generic name, brand, maker, batch, two dates, licence) but not in what format,
// so several shapes are read. Cases: data/packcode_cases.json.
import { canonical, parseQuery, plainPack } from './engine.js';

const LONGEST = 5000;                  // more than any QR code can hold as letters
const MOST_NAMES = 20;

/* ---------- labels ---------- */
// A space also stands for a dot, a dash, an underscore or nothing, so "Batch No", "B.No" and "batchNo" need one entry each.
const LABELS = {
  generic: ['proper and generic name of the drug', 'proper and generic name', 'generic name of the drug', 'generic name of drug', 'generic name', 'proper name', 'generic', 'gn',
    'composition', 'salt composition', 'active ingredients', 'active ingredient', 'ingredients', 'ingredient', 'api name', 'name of the api', 'name of api', 'salt name', 'salt',
    'molecule', 'जेनेरिक नाम', 'सामान्य नाम', 'घटक', 'संघटन'],
  product: ['product name', 'name of the product', 'product', 'medicine name', 'drug name', 'name of the drug', 'name of drug', 'drug', 'medicine', 'item name', 'item', 'name', 'दवा का नाम', 'नाम'],
  brand: ['brand name', 'brand', 'trade name', 'proprietary name', 'ब्रांड नाम', 'ब्रांड का नाम', 'ब्रांड'],
  strength: ['strength', 'potency', 'मात्रा'],
  batch: ['batch number', 'batch no', 'batch', 'lot number', 'lot no', 'lot', 'b no', 'bn', 'बैच नंबर', 'बैच नं', 'बैच संख्या', 'बैच'],
  made: ['date of manufacturing', 'date of manufacture', 'date of mfg', 'manufacturing date', 'manufacture date', 'mfg date', 'mfg dt', 'mfd date', 'mfd dt', 'mfg on', 'mfd on',
    'manufactured on', 'production date', 'mfg', 'mfd', 'dom', 'निर्माण की तारीख़', 'निर्माण की तारीख', 'निर्माण तिथि', 'निर्माण तारीख'],
  expires: ['date of expiry or retesting', 'date of expiry', 'expiry date', 'expiry dt', 'expiry', 'expires on', 'expires', 'exp date', 'exp dt', 'exp', 'use before', 'use by', 'best before',
    'retest date', 'date of retesting', 'doe', 'समाप्ति की तारीख़', 'समाप्ति की तारीख', 'समाप्ति तिथि', 'एक्सपायरी डेट', 'एक्सपायरी'],
  maker: ['name and address of the manufacturer', 'name and address of manufacturer', 'manufacturer name and address', 'manufacturer name', 'manufacturer', 'manufactured by',
    'mfd by', 'mfg by', 'made by', 'maker', 'निर्माता का नाम और पता', 'निर्माता'],
  // these end the value before them and are then dropped: an excipient or a colour must never look like an ingredient
  other: ['unique product identification code', 'unique product code', 'product identification code', 'product code', 'item code', 'upic', 'upi code', 'uid', 'gtin', 'serial number', 'serial no',
    'serial', 'sr no', 'serial shipping container code', 'sscc', 'batch size', 'manufacturing licence number', 'manufacturing license number', 'manufacturing licence no', 'manufacturing license no',
    'import licence no', 'import license no', 'mfg licence no', 'mfg license no', 'mfg lic no', 'mfd lic no', 'licence number', 'license number', 'licence no', 'license no', 'lic no', 'm l no', 'm l',
    'mrp', 'price', 'details of excipients', 'excipients', 'excipient', 'inactive ingredients', 'inactive ingredient', 'colours', 'colour', 'colors', 'color', 'flavour', 'flavor',
    'special storage conditions required', 'special storage conditions', 'storage conditions', 'storage', 'schedule', 'dosage form', 'dosage', 'form', 'pack size', 'pack', 'net quantity', 'net qty',
    'net content', 'quantity', 'qty', 'marketed by', 'mktd by', 'distributed by', 'imported by', 'address', 'website', 'url', 'customer care', 'helpline', 'warning', 'caution', 'indication', 'version',
    'सहायक पदार्थ', 'लाइसेंस नंबर', 'लाइसेंस नं', 'लाइसेंस संख्या', 'पता', 'मूल्य'],
};
const squash = s => s.toLowerCase().replace(/[\s._-]/g, '');
const KIND = new Map(Object.entries(LABELS).flatMap(([kind, list]) => list.map(l => [squash(l), kind])));
const LABEL = new RegExp('(?<![\\p{L}\\p{M}\\p{N}])(' + Object.values(LABELS).flat().sort((a, b) => b.length - a.length).map(l => l.replace(/ /g, '[\\s._-]{0,2}')).join('|') +
  ')(?![\\p{L}\\p{M}\\p{N}])(?:\\(s\\))?\\.?\\s*([:=]|-(?=[\\s\\d]))?\\s*', 'giu');
const CELL = /[|~^\t\x1d#$*;\n]/;
const CELL_START = /(?:^|[|~^\t\x1d#$*;,\n])\s*$/;

/* ---------- small values ---------- */
const MONTH = 'jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec';
/** "05/2027", "MAY-27", "31.05.2027", "2027-05-31" -> "2027-05" or "2027-05-31". Day comes before month, as printed in India. A date that cannot exist is null. */
function isoDate(text) {
  const s = String(text).replace(/[०-९]/g, d => d.charCodeAt(0) - 0x966).trim().toLowerCase();
  let y, m, d, hit;
  if ((hit = /^(\d{4})([-/.])(\d{1,2})(?:\2(\d{1,2}))?(?!\d)/.exec(s))) [y, m, d] = [hit[1], hit[3], hit[4]];
  else if ((hit = /^(\d{1,2})([-/. ])(\d{1,2})\2(\d{4}|\d\d)(?!\d)/.exec(s))) [d, m, y] = [hit[1], hit[3], hit[4]];
  else if ((hit = /^(\d{1,2})\s?[-/.]\s?(\d{4}|\d\d)(?![\d/.-])/.exec(s))) [m, y] = [hit[1], hit[2]];
  else if ((hit = new RegExp(`^(?:(\\d{1,2})[\\s./-]?)?(${MONTH})[a-z]*[\\s.,/'-]{0,2}(\\d{4}|\\d\\d)(?!\\d)`).exec(s))) [d, m, y] = [hit[1], MONTH.split('|').indexOf(hit[2]) + 1, hit[3]];
  else return null;
  return real(y, m, d);
}
function real(y, m, d) {
  y = Number(y) < 100 ? 2000 + Number(y) : Number(y); m = Number(m); d = d == null ? null : Number(d);
  if (y < 2000 || y > 2099 || m < 1 || m > 12 || (d !== null && (d < 1 || d > new Date(Date.UTC(y, m, 0)).getUTCDate()))) return null;
  return [y, m, d].filter(n => n !== null).map(n => String(n).padStart(2, '0')).join('-');
}
const batchNo = v => /^[\p{L}\p{N}][\p{L}\p{N}/._-]{0,24}(?![\p{L}\p{N}])/u.exec(v)?.[0].replace(/[._/-]+$/, '') ?? null;
const line = (v, most = 160) => v.replace(/\s*\n\s*/g, ', ').replace(/\s+/g, ' ').replace(/^[\s,;:|.=-]+|[\s,;:|=-]+$/g, '').slice(0, most).trim() || null;

/* ---------- names and strengths ---------- */
const AMOUNT = '\\d[\\d,]*(?:\\.\\d+)?\\s*(?:mg|mcg|µg|μg|gm|g|ml|i\\.?u\\.?|%|million\\s+spores|billion)(?![\\p{L}])';
const HAS_AMOUNT = new RegExp(AMOUNT, 'iu');
const BOOK = /(?<![\p{L}\p{N}.])(?:I\.?P|B\.?P|U\.?S\.?P|Ph\.?\s?Eur|N\.?F)\.?(?![\p{L}\p{N}])/gu;      // the drug standard after a generic name
const IN_BOOK = new RegExp(BOOK.source, 'u');
const NOT_A_NAME = /^(?:excipients?|q\.?\s?s|colou?rs?|flavou?r|approved colou?rs?|preservatives?|water|base|tablets?|capsules?|strip|pack|each|contains?)\b/i;
/** "Nimesulide + Paracetamol (100 mg / 325 mg)": the amounts stand apart from the names, so each has to be given back to its own name. */
const APART = new RegExp(`\\(?\\s*(\\d[\\d.]*\\s*(?:mg|mcg|g|iu)?(?:\\s*[/+]\\s*\\d[\\d.]*\\s*(?:mg|mcg|g|iu)?)+)(?![\\p{L}\\d])\\s*\\)?`, 'iu');

const PER_ML = new RegExp(`${AMOUNT}\\s*\\/\\s*(?:\\d+\\s*)?ml(?!\\p{L})`, 'giu');        // cannot be compared with an order, so the amount stays open
const TAIL = /(?:\s+(?:oral|topical|gel|solution|drops?|for|use|only))+$/i;
const spaced = s => s.replace(/(\d)(?=[a-zµμ%])/i, '$1 ');

/** Adds the names in `value` to `out`. `all`: the text sits under a label for ingredients, so every part is one. In running text the parts after
 *  the last amount, "IP" or known name are left out (a company, a town). When in doubt a part is shown: a person can remove it, but cannot miss it. */
function namesIn(value, all, idx, out) {
  const plain = plainPack(value).replace(PER_ML, ' ');
  let body = plain.replace(/(?<=\p{L}{4})\s*\/\s*(?=\p{L}{4})/gu, ' + '), apart = null;
  const hit = APART.exec(body);
  if (hit && hit.index) {
    apart = hit[1].split(/[/+]/).map(s => s.trim());
    const unit = /[a-z]+$/i.exec(apart.at(-1))?.[0];
    apart = unit ? apart.map(s => spaced(/[a-z]$/i.test(s) ? s : s + unit)) : [];
    body = body.slice(0, hit.index) + ' ' + body.slice(hit.index + hit[0].length);
  }
  let found = [], last = -1;
  body.split(/\+|\s(?:&|and|with|एवं|और|व)\s/iu).forEach((chunk, c) => chunk.split(/[;\n]|,(?!\d)/).forEach((part, i) => {
    part = part.replace(/^.*\b(?:equivalent|equiv|eq)\.?\s*to\s+(?=\p{L})/iu, '');          // "X hydrochloride equivalent to X 15 mg" is one ingredient
    const one = parseQuery(part.replace(BOOK, ' '), {}).ingredients[0];
    if (!one) return;
    const ours = all ? null : fromOurName(one.typed, idx);
    const name = (ours ?? one.typed).replace(/\(\s*(?:as)?\s*\)/g, ' ').replace(/^[\s:.\d)-]+/, '').replace(/\s+/g, ' ').trim().replace(TAIL, '');
    if (!(all ? /\p{L}/u : /\p{L}.*\p{L}.*\p{L}/u).test(name) || /^(?:x\s*)?\d*$/i.test(name) || name.length > 80 || NOT_A_NAME.test(name) || /https?:|www\.|@/i.test(name)) return;
    if (all || ours || one.raw || IN_BOOK.test(part) || (c > 0 && i === 0)) last = found.length;
    found.push({ name, strength: one.raw ? spaced(one.raw) : null });
  }));
  found = found.slice(0, last + 1);
  if (apart) found.forEach((f, i) => { f.strength = apart.length === found.length ? apart[i] : null; });
  for (const f of found) {
    const same = out.names.find(n => squash(n.name) === squash(f.name));
    if (!same) { if (out.names.length < MOST_NAMES) out.names.push(f); }
    else if (!same.strength) same.strength = f.strength;
    else if (f.strength && squash(f.strength) !== squash(same.strength)) same.strength = null;      // two amounts for one name: the person reads the pack
  }
  if (!found.length) return;
  const whole = parseQuery(plain.replace(BOOK, ' ').replace(new RegExp(AMOUNT, 'giu'), ' '), {});
  out.form ??= whole.form; out.release ??= whole.release; out.coat ??= whole.coat;
}
/** "SAMPLE P Nimesulide" -> "Nimesulide": the text from the longest name in our orders to the end. Nothing after the name is cut, because
 *  "Insulin Glargine" is not "Insulin". Needs the app's index (buildIndex); null when no name is known. The word for a group ("vitamin") is no name here. */
function fromOurName(typed, idx) {
  if (!idx) return null;
  const words = typed.split(' ').slice(0, 14);
  for (let n = Math.min(6, words.length); n > 0; n--) {
    for (let i = words.length - n; i >= 0; i--) {
      const run = words.slice(i, i + n).join(' ');
      if (run.length > 3 && idx.listed.has(canonical(run, idx.registry.aliases))) return [run, ...words.slice(i + n).filter(w => !/^[\d.]+$/.test(w))].join(' ');
    }
  }
  return null;
}

/* ---------- the shapes a code comes in: each gives [kind, value] pairs ---------- */
function fromJson(text) {
  if (!/^[[{]/.test(text)) return null;
  let data;
  try { data = JSON.parse(text); } catch { return fromLabels(text.replace(/"\s*,\s*"/g, '\n').replace(/["{}[\]]/g, ' ')); }     // cut off by a bad scan
  const out = [];
  (function walk(v, label, depth) {
    if (out.length > 200 || depth > 5 || v == null) return;
    if (Array.isArray(v)) v.forEach(x => walk(x, label, depth + 1));
    else if (typeof v !== 'object') out.push([KIND.get(squash(label)) ?? 'other', String(v)]);
    else if (KIND.get(squash(label)) === 'generic' && typeof v.name === 'string') out.push(['generic', [v.name, v.strength, v.unit].filter(x => typeof x !== 'object').join(' ')]);
    else for (const k of Object.keys(v)) walk(v[k], k, depth + 1);
  })(data, '', 0);
  return out;
}
const webAddress = s => { try { const u = new URL(/^https?:/i.test(s) ? s : 'https://' + s); return /^https?:$/.test(u.protocol) && u.hostname.includes('.') ? u : null; } catch { return null; } };
const LINK = /(?:https?:\/\/|www\.)[^\s|<>"']+/i;
/** GS1 Digital Link (/01/<number>/10/<batch>?17=270531) and labelled values after the question mark. */
function fromLink(u) {
  const out = [], parts = u.pathname.split('/').map(p => { try { return decodeURIComponent(p); } catch { return ''; } });
  const at = parts.findIndex((p, i) => p === '01' && /^\d{8,14}$/.test(parts[i + 1] ?? ''));
  const field = (ai, v) => out.push(...gs1Field(ai, v));
  if (at >= 0) for (let i = at + 2; i + 1 < parts.length; i += 2) field(parts[i], parts[i + 1]);
  for (const [k, v] of [...u.searchParams].slice(0, 60)) if (/^\d{2,4}$/.test(k)) field(k, v); else out.push([KIND.get(squash(k)) ?? 'other', v]);
  return out;
}
const gs1Date = v => { const m = /^(\d\d)(\d\d)(\d\d)$/.exec(v); return m ? real(m[1], m[2], m[3] === '00' ? null : m[3]) ?? '' : ''; };      // day 00 = only the month is given
function gs1Field(ai, v) {
  if (ai === '10') return [['batch', v]];
  if (ai === '11') return [['made', gs1Date(v)]];
  if (ai === '17') return [['expires', gs1Date(v)]];
  return ai === '240' || /^9\d$/.test(ai) ? [['free', v]] : [];        // GS1 has no field for a name; these are the maker's own
}
const checkDigit = n => [...n.slice(0, -1)].reverse().reduce((sum, d, i) => sum + d * (i % 2 ? 1 : 3), 0);
/** Element strings: "(01)0890...(17)270531(10)AB12" or the raw form, where a field of open length ends at the GS character. */
function fromGs1(text) {
  const out = [], printed = /^\(01\)\s?\d{14}/.test(text);
  if (printed) { for (const m of text.matchAll(/\((\d{2,4})\)([^(]*)/g)) out.push(...gs1Field(m[1], m[2].trim())); return out; }
  const s = text.replace(/^\][A-Za-z]\d/, '').replace(/^\x1d/, '');
  const sure = s !== text || (/^01\d{14}/.test(s) && (checkDigit(s.slice(2, 16)) + Number(s[15])) % 10 === 0);
  if (!sure || !/^\d\d/.test(s)) return null;
  const fixed = { '00': 20, '01': 16, '02': 16, '03': 16, '04': 18, 20: 4, 41: 16 };
  for (let i = 0; i < s.length;) {
    if (s[i] === '\x1d') { i++; continue; }
    const two = s.slice(i, i + 2), length = fixed[two] ?? (/^1[1-9]$/.test(two) ? 8 : /^3[1-6]$/.test(two) ? 10 : null);
    if (!/^\d\d$/.test(two)) break;
    let end = length ? i + length : s.indexOf('\x1d', i);
    if (end < 0) end = s.length;
    const ai = /^2[3-5]|^4|^7/.test(two) ? s.slice(i, i + 3) : two;
    out.push(...gs1Field(ai, s.slice(i + ai.length, end)));
    i = end;
  }
  return out;
}
/** "Generic Name: ... Batch No: ...", on lines or run together. A value runs to the next label. */
function fromLabels(text) {
  const hits = [];
  text = text.replace(/&(?=[\w .-]{2,40}=)/g, '\n');
  for (const m of text.matchAll(LABEL)) {
    const kind = KIND.get(squash(m[1])), after = m.index + m[0].length, starts = CELL_START.test(text.slice(Math.max(0, m.index - 6), m.index));
    const dated = (kind === 'made' || kind === 'expires') && isoDate(text.slice(after, after + 24));
    if (m[2] || dated || (starts && /[\s.]$/.test(m[0]) && !['made', 'expires', 'product'].includes(kind)) || /(?:no|number|by)$|^mrp$/.test(squash(m[1]))) hits.push({ kind, from: m.index, after });
  }
  if (!hits.length) return null;
  const out = [['head', text.slice(0, hits[0].from)]];
  hits.forEach((h, i) => out.push([h.kind, text.slice(h.after, hits[i + 1]?.from ?? text.length)]));
  return out;
}
/** Values with a separator and no labels. The rule's own order (code, generic, brand, maker, batch, made, expiry, licence) is used only when the two dates stand where it puts them. */
function fromCells(text) {
  const sep = ['|', '~', '^', '\t', '\x1d', '#', '$', '*', ';', '\n', ','].find(d => text.split(d).length >= 5);
  if (!sep) return null;
  const cells = text.split(sep).slice(0, 40).map(c => c.trim()), dates = cells.map(c => c.length < 20 ? isoDate(c) : null);
  const at = dates.flatMap((d, i) => d ? [i] : []);
  const out = [];
  if (at.length === 2 && dates[at[0]] < dates[at[1]]) out.push(['made', cells[at[0]]], ['expires', cells[at[1]]]);
  if (out.length && at[1] === at[0] + 1 && (at[0] === 4 || at[0] === 5)) {
    let [generic, brand, maker, batch] = cells.slice(at[0] - 4, at[0]);
    const official = c => IN_BOOK.test(c) || HAS_AMOUNT.test(c);
    if (!official(generic) && official(brand)) [generic, brand] = [brand, generic];
    out.push(['generic', generic], ['brand', brand], ['maker', maker], ['batch', batch]);
  } else for (const c of cells) out.push(['free', c]);
  return out;
}

/**
 * What a pack code says, as a proposal. kind: "names" when at least one generic name was found, "link" when there is only a web address, else "unknown".
 * Batch and dates are filled in whenever the code has them. `idx` (buildIndex of the registry) is optional and helps with text that has no labels.
 */
export function parsePackCode(raw, idx = null) {
  const out = { kind: 'unknown', names: [], brand: null, batch: null, made: null, expires: null, maker: null, host: null, form: null, release: null, coat: null };
  let text = String(raw ?? '').slice(0, LONGEST).replace(/<GS>|\{GS\}|\u241d/g, '\x1d').replace(/\r\n?/g, '\n')
    .replace(/[\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g, '')        // hidden marks that can turn text around
    .replace(/[\0-\x08\x0b\x0c\x0e-\x1c\x1e\x1f\x7f-\x9f<>]/g, ' ').replace(/\d{90,}/g, ' ').replace(/ {2,}/g, ' ').trim();
  if (!text) return out;
  const json = fromJson(text);
  if (!json) text = text.replace(/(?:\\r)?\\n|\\r/g, '\n');                  // line breaks that were written out as \n
  const link = LINK.exec(text), url = link ? webAddress(link[0]) : /^[a-z0-9.-]+\.[a-z]{2,}\/\S*$/i.test(text) ? webAddress(text) : null;
  if (url) out.host = url.hostname;
  const alone = url && (!link || link[0] === text), rest = link ? text.replace(link[0], '\n').trim() : text;
  const pairs = json ?? (alone ? fromLink(url) : fromGs1(rest) ?? fromLabels(rest) ?? fromCells(rest) ?? [['free', rest]]);

  let strength = null;
  const loose = [];
  for (const [kind, long] of pairs) {
    const v = long.trim();
    if (!v) continue;
    if (kind === 'generic') namesIn(v.split(/[|~^\t\x1d#$*]/)[0], true, idx, out);
    else if (kind === 'free' || kind === 'head') loose.push(v);
    else if (kind === 'product') { loose.push(v); out.product ??= line(v.split(CELL)[0], 80); }
    else if (kind === 'brand') { out.brand ??= line(v.split(CELL)[0], 80); loose.push(IN_BOOK.test(v) ? v : ''); }
    else if (kind === 'strength') strength ??= line(v.split(/[|~^\t\x1d#$*;\n]/)[0], 60);
    else if (kind === 'batch') out.batch ??= batchNo(v);
    else if (kind === 'made' || kind === 'expires') out[kind] ??= isoDate(v);
    else if (kind === 'maker') out.maker ??= line(v.split(/[|~^\t\x1d#$*;]/)[0]);
  }
  if (!out.names.length) for (const v of loose) if (HAS_AMOUNT.test(v) || IN_BOOK.test(v) || fromOurName(line(v) ?? '', idx)) for (const cell of v.split(CELL)) namesIn(cell, false, idx, out);
  if (strength && out.names.every(n => !n.strength)) {                 // "Strength: 100 mg + 325 mg" next to names without amounts
    const each = strength.split(/\s*[+/,]\s*/).filter(s => /\d/.test(s));
    if (each.length === out.names.length) out.names.forEach((n, i) => { n.strength = HAS_AMOUNT.test(each[i]) ? spaced(each[i]) : null; });
  }
  if (out.product && !out.names.some(n => squash(out.product).includes(squash(n.name)))) out.brand ??= out.product;
  delete out.product;
  out.kind = out.names.length ? 'names' : out.host ? 'link' : 'unknown';
  return out;
}

/* ---------- the camera ---------- */
const FORMATS = ['qr_code', 'data_matrix', 'code_128', 'ean_13'];
const wait = ms => new Promise(done => setTimeout(done, ms));
/** The code formats this browser can read with the camera; an empty list means "not available on this phone". */
export async function scanFormats() {
  if (!globalThis.BarcodeDetector || !globalThis.navigator?.mediaDevices?.getUserMedia) return [];
  try { return (await BarcodeDetector.getSupportedFormats()).filter(f => FORMATS.includes(f)); } catch { return []; }
}
/**
 * Shows the back camera in `video` until a code is read. Gives { ok: true, text, format, pack } or { ok: false, why }, where why is
 * "unavailable" (not available on this phone), "blocked" (no permission), "no-camera", "nothing" (no code in `seconds`) or "stopped" (signal).
 * The camera is switched off in every case. The picture never leaves the page.
 */
export async function scanPack(video, { idx = null, signal = null, seconds = 45 } = {}) {
  const formats = await scanFormats();
  if (!formats.length) return { ok: false, why: 'unavailable' };
  let stream = null, plain = null;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } } });
    video.muted = true; video.playsInline = true; video.srcObject = stream;
    await video.play();
    const detector = new BarcodeDetector({ formats }), end = Date.now() + seconds * 1000;
    while (!signal?.aborted && Date.now() < end) {
      const hits = (await detector.detect(video).catch(() => [])).filter(h => h.rawValue).map(h => ({ ok: true, text: h.rawValue, format: h.format, pack: parsePackCode(h.rawValue, idx) }));
      const useful = hits.find(h => h.pack.kind === 'names') ?? hits.find(h => h.pack.kind === 'link');
      if (useful) return useful;
      // A pack often has a plain product number beside the QR code, so a bare number has to wait for something better.
      if (hits.length) plain ??= { ...hits[0], since: Date.now() };
      if (plain && Date.now() - plain.since > 2500) { const { since, ...hit } = plain; return hit; }
      await wait(150);
    }
    return { ok: false, why: signal?.aborted ? 'stopped' : 'nothing' };
  } catch (e) {
    return { ok: false, why: signal?.aborted ? 'stopped' : ['NotAllowedError', 'SecurityError'].includes(e?.name) ? 'blocked' : 'no-camera' };
  } finally {
    stream?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
  }
}
