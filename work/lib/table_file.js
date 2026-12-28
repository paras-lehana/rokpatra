// Reads a table from a CSV, TSV or XLSX file without a library. The same code runs in a worker, in a page and in Node.
// A file is hostile until it is read: its type comes from its bytes, never from its name, and every size has a limit.
// Workers have no DOMParser, so the few tags a sheet needs are read by a small scanner that can stop early.
export const LIMITS = { file: 10e6, unzipped: 60e6, text: 30e6, rows: 20000, columns: 200, cell: 32767 };

/** code: empty, too_big, unzipped_too_big, too_many_rows, too_many_columns, old_xls, web_table, not_table, broken */
export class TableError extends Error {
  constructor(code) { super(code); this.name = 'TableError'; this.code = code; }
}

/** -> { kind: 'xlsx'|'text', sheets: [name], sheet: name|null, rows: [{ n, cells: [string] }] }, n is the row number the file shows. */
export async function readTable(bytes, { sheet = null, limits = LIMITS } = {}) {
  const lim = { ...LIMITS, ...limits };
  if (!bytes.length) throw new TableError('empty');
  if (bytes.length > lim.file) throw new TableError('too_big');
  const starts = (...b) => b.every((x, i) => bytes[i] === x);
  if (starts(0x50, 0x4b, 3, 4)) {
    try { return await readXlsx(bytes, sheet, lim); } catch (e) { throw e instanceof TableError ? e : new TableError('broken'); }
  }
  if (starts(0xd0, 0xcf, 0x11, 0xe0)) throw new TableError('old_xls');      // the old .xls, or an .xlsx locked with a password
  return readText(decodeText(bytes), { limits: lim });
}

/* ---------- text ---------- */
function decodeText(b) {
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder('utf-16le').decode(b);
  if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder('utf-16be').decode(b);
  if (b.subarray(0, 65536).some(x => x < 9 || (x > 13 && x < 32 && x !== 26 && x !== 27))) throw new TableError('not_table');   // a picture, a PDF, a program
  try { return new TextDecoder('utf-8', { fatal: true }).decode(b); } catch { return new TextDecoder('windows-1252').decode(b); }
}

/** pasted: lines typed or copied by a person. Commas there usually sit between ingredients, so only tabs split a line. */
export function readText(text, { pasted = false, limits = LIMITS } = {}) {
  const lim = { ...LIMITS, ...limits };
  text = text.replace(/^\uFEFF/, '');
  if (text.length > lim.text) throw new TableError('too_big');
  const said = /^sep=(.)\r?\n/i.exec(text);
  if (said) text = text.slice(said[0].length);
  if (/^\s*(?:<\?xml|<!doctype|<html|<table|<meta)/i.test(text.slice(0, 500))) throw new TableError('web_table');
  if (/^%PDF|^\{\\rtf/.test(text)) throw new TableError('not_table');
  const rows = finish(parseDelimited(text, said?.[1] ?? sniff(text, pasted ? ['\t'] : [',', ';', '\t', '|']), lim), lim);
  return { kind: 'text', sheets: [], sheet: null, rows };
}

/** The separator that cuts the first lines into the same number of cells. None: every line is one cell. */
function sniff(text, options) {
  const sample = text.slice(0, 20000);
  let best = null, top = 0;
  for (const d of options) {
    const sizes = parseDelimited(sample, d, { ...LIMITS, rows: 30 }, true).map(r => r.cells.length);
    if (sizes.length > 2) sizes.pop();                                        // the sample may end in the middle of a line
    const most = [...new Set(sizes)].map(s => [sizes.filter(x => x === s).length / sizes.length, s]).filter(x => x[1] > 1).sort((a, b) => b[0] - a[0] || b[1] - a[1])[0];
    if (most && most[0] >= 0.6 && most[0] + most[1] / 1000 > top) { top = most[0] + most[1] / 1000; best = d; }
  }
  return best;
}

function parseDelimited(text, d, lim, sample = false) {
  const rows = [];
  let cells = [], at = 0, n = 0;
  const end = () => {
    n++;
    if (cells.some(c => /[\p{L}\p{N}]/u.test(c))) {                            // rules like "-----" and lines of bare commas hold nothing
      if (cells.length > lim.columns && cells.slice(lim.columns).some(c => c.trim())) throw new TableError('too_many_columns');
      rows.push({ n, cells: cells.slice(0, lim.columns) });
      if (rows.length > lim.rows) throw new TableError('too_many_rows');
    }
    cells = [];
  };
  const stop = d === null ? /[\r\n]/g : new RegExp(`[\\r\\n${d === '\t' ? '\\t' : '\\' + d}]`, 'g');
  while (at < text.length) {
    if (sample && rows.length >= lim.rows) break;
    let cell = '';
    const quoted = d !== null && text[at] === '"' && quotedCell(text, at, d, lim.cell);
    if (quoted) { cell = quoted.cell; at = quoted.next; }
    stop.lastIndex = at;
    const m = stop.exec(text), to = m ? m.index : text.length;
    if (!quoted) cell = text.slice(at, to);
    cells.push(cell);
    at = to + 1;
    if (!m) break;
    if (m[0] === d) { if (at >= text.length) cells.push(''); continue; }
    if (m[0] === '\r' && text[at] === '\n') at++;
    end();
  }
  if (cells.length) end();
  return rows;
}
/** A quoted cell, or null when the quote is only an inch mark or is never closed. */
function quotedCell(text, at, d, max) {
  let cell = '', from = at + 1;
  for (;;) {
    const q = text.indexOf('"', from);
    if (q < 0 || q - at > max) return null;
    cell += text.slice(from, q);
    if (text[q + 1] === '"') { cell += '"'; from = q + 2; continue; }
    const after = /[^ ]/.exec(text.slice(q + 1, q + 40))?.[0] ?? '\n';
    return [d, '\r', '\n'].includes(after) ? { cell, next: q + 1 } : null;
  }
}

/** Trims, and counts the text: a small file can repeat one long text in every cell. */
function finish(rows, lim) {
  let total = 0;
  for (const r of rows) {
    r.cells = r.cells.map(c => { const s = String(c ?? '').slice(0, lim.cell).trim(); total += s.length; return s; });
    if (total > lim.text) throw new TableError('unzipped_too_big');
  }
  if (!rows.length) throw new TableError('empty');
  return rows;
}

/* ---------- XLSX: a zip of XML parts ---------- */
function directory(b) {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength), files = new Map();
  let p = b.length - 22;
  for (const stop = Math.max(0, p - 65535); v.getUint32(p, true) !== 0x06054b50; p--) if (p <= stop) throw new TableError('broken');
  const count = v.getUint16(p + 10, true);
  let at = v.getUint32(p + 16, true);
  for (let i = 0; i < count; i++) {
    if (v.getUint32(at, true) !== 0x02014b50) throw new TableError('broken');
    const [nameLen, extra, note] = [28, 30, 32].map(o => v.getUint16(at + o, true));
    const name = new TextDecoder().decode(b.subarray(at + 46, at + 46 + nameLen)), local = v.getUint32(at + 42, true);
    files.set(name.replace(/^\//, '').toLowerCase(), { method: v.getUint16(at + 10, true), packed: v.getUint32(at + 20, true), local });
    at += 46 + nameLen + extra + note;
  }
  return files;
}
/** Unpacks one part and stops when the budget is used up, whatever size the file claims. */
async function unpack(b, file, budget) {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  if (v.getUint32(file.local, true) !== 0x04034b50 || ![0, 8].includes(file.method)) throw new TableError('broken');
  const from = file.local + 30 + v.getUint16(file.local + 26, true) + v.getUint16(file.local + 28, true);
  let stream = new Blob([b.subarray(from, from + file.packed)]).stream();
  if (file.method === 8) stream = stream.pipeThrough(new DecompressionStream('deflate-raw'));
  const reader = stream.getReader(), text = new TextDecoder(), out = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    budget.left -= value.length;
    if (budget.left < 0) { reader.cancel().catch(() => {}); throw new TableError('unzipped_too_big'); }
    out.push(text.decode(value, { stream: true }));
  }
  return out.join('') + text.decode();
}

const TAG = /<(\/?)(?:[\w.-]+:)?([\w.-]+)((?:[^<>"']|"[^"]*"|'[^']*')*?)(\/?)>/g;
const finders = new Map();                                                    // one pattern for each attribute name, made once
function attr(attrs, name) {
  if (!finders.has(name)) finders.set(name, new RegExp(`\\s(?:[\\w.-]+:)?${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`));
  const m = finders.get(name).exec(attrs);
  return m ? plain(m[1] ?? m[2]) : null;
}
const ENTITY = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };
const plain = s => !/[&_]|<!/.test(s) ? s : s.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1').replace(/&(?:#(\d+)|#x([\da-f]+)|(\w+));/gi, (all, d, x, name) => {
  const code = d ? Number(d) : x ? parseInt(x, 16) : 0;
  return name ? ENTITY[name] ?? all : code > 0 && code < 0x110000 ? String.fromCodePoint(code) : '';
}).replace(/_x000[dD]_/g, '');

async function readXlsx(b, wanted, lim) {
  const files = directory(b), budget = { left: lim.unzipped };
  const part = async path => files.has(path.toLowerCase()) ? unpack(b, files.get(path.toLowerCase()), budget) : '';
  const links = async (path, base) => [...(await part(path)).matchAll(TAG)].filter(m => m[2] === 'Relationship' && attr(m[3], 'TargetMode') !== 'External').map(m => {
    const to = attr(m[3], 'Target') ?? '';
    return { id: attr(m[3], 'Id'), type: (attr(m[3], 'Type') ?? '').split('/').pop(), path: (to.startsWith('/') ? to.slice(1) : base + to).replace(/[^/]+\/\.\.\//g, '') };
  });
  const book = (await links('_rels/.rels', '')).find(r => r.type === 'officeDocument')?.path ?? 'xl/workbook.xml';
  if (!files.has(book.toLowerCase()) || !/\.xml$/i.test(book)) throw new TableError('not_table');
  const base = book.replace(/[^/]*$/, ''), xml = await part(book);
  const rels = await links(`${base}_rels/${book.slice(base.length)}.rels`, base), tags = [...xml.matchAll(TAG)];
  const d1904 = tags.some(m => m[2] === 'workbookPr' && ['1', 'true'].includes(attr(m[3], 'date1904')));
  const sheets = tags.filter(m => m[2] === 'sheet' && !['hidden', 'veryHidden'].includes(attr(m[3], 'state')))
    .map(m => ({ name: attr(m[3], 'name') ?? '', path: rels.find(r => r.id === attr(m[3], 'id') && r.type === 'worksheet')?.path })).filter(s => s.path);
  if (!sheets.length) throw new TableError('not_table');
  const of = type => rels.find(r => r.type === type)?.path ?? '';
  const shared = sharedStrings(await part(of('sharedStrings'))), kinds = styleKinds(await part(of('styles')));
  for (const s of wanted == null ? sheets : sheets.filter(x => x.name === wanted)) {
    const rows = sheetRows(await part(s.path), shared, kinds, d1904, lim);
    if (rows.length) return { kind: 'xlsx', sheets: sheets.map(x => x.name), sheet: s.name, rows: finish(rows, lim) };
  }
  throw new TableError('empty');                                              // the first sheet with something in it is opened, if there is one
}

function sharedStrings(xml) {
  const out = [];
  let text = null, from = 0, ruby = false;
  for (const m of xml.matchAll(TAG)) {
    const [all, close, name, , self] = m;
    if (name === 'si') { if (self) out.push(''); else if (close) out.push(text); else text = ''; }
    else if (name === 'rPh') ruby = !close;                                   // reading aids for Japanese, not part of the text
    else if (name === 't' && !self && !ruby) { if (close) text += plain(xml.slice(from, m.index)); else from = m.index + all.length; }
  }
  return out;
}
/** For every cell style: 'date', 'percent' or null. */
function styleKinds(xml) {
  const custom = new Map(), out = [];
  let inCells = false;
  for (const [, close, name, attrs] of xml.matchAll(TAG)) {
    if (name === 'numFmt') custom.set(attr(attrs, 'numFmtId'), attr(attrs, 'formatCode') ?? '');
    else if (name === 'cellXfs') inCells = !close;
    else if (name === 'xf' && inCells && !close) {
      const id = attr(attrs, 'numFmtId') ?? '0', n = Number(id), code = (custom.get(id) ?? '').replace(/"[^"]*"|\\.|\[[^\]]*\]/g, '');
      out.push((n >= 14 && n <= 17) || n === 22 || (n >= 27 && n <= 36) || (n >= 50 && n <= 58) || /[dy]/i.test(code) ? 'date' : n === 9 || n === 10 || code.includes('%') ? 'percent' : null);
    }
  }
  return out;
}
/** Excel counts days. 43997 is 15 June 2020. */
export const excelDay = (n, d1904 = false) => new Date(Date.UTC(1899, 11, 30) + (Math.floor(n) + (d1904 ? 1462 : 0)) * 864e5).toISOString().slice(0, 10);

const place = ref => { const m = /^([A-Z]{1,3})(\d{1,7})$/i.exec(ref ?? ''); return m && [[...m[1].toUpperCase()].reduce((a, c) => a * 26 + c.charCodeAt(0) - 64, 0) - 1, Number(m[2])]; };
function sheetRows(xml, shared, kinds, d1904, lim) {
  const rows = [], merges = [];
  let n = 0, cells = null, col = -1, type = null, kind = null, value = '', from = 0, ruby = false;
  const put = () => {
    if (value === '') return;
    if (type === 's') value = shared[Number(value)] ?? '';
    else if (type === 'b') value = value === '1' ? 'TRUE' : 'FALSE';
    else if (type === 'd') value = value.slice(0, 10);
    else if ((type === null || type === 'n') && Number.isFinite(Number(value))) {
      const x = Number(value);
      value = kind === 'date' && x >= 1 && x < 2958466 ? excelDay(x, d1904) : kind === 'percent' ? `${Number((x * 100).toPrecision(12))}%` : String(Number(x.toPrecision(15)));
    }
    if (!value.trim()) return;
    if (col >= lim.columns) throw new TableError('too_many_columns');
    while (cells.length < col) cells.push('');
    cells[col] = value;
  };
  for (const m of xml.matchAll(TAG)) {
    const [all, close, name, attrs, self] = m;
    if (name === 'c' && cells) {
      if (close) { put(); continue; }
      col = place(attr(attrs, 'r'))?.[0] ?? col + 1; type = attr(attrs, 't'); kind = kinds[Number(attr(attrs, 's') ?? 0)]; value = '';
    } else if (name === 'rPh') ruby = !close;
    else if ((name === 'v' || name === 't') && !self && !ruby) { if (close) value += plain(xml.slice(from, m.index)); else from = m.index + all.length; }
    else if (name === 'row' && !close) { n = Number(attr(attrs, 'r')) || n + 1; cells = self ? null : []; col = -1; }
    else if (name === 'row' && cells) {
      if (cells.length) rows.push({ n, cells });
      if (rows.length > lim.rows) throw new TableError('too_many_rows');
      cells = null;
    } else if (name === 'mergeCell' && merges.length < 5000) merges.push(attr(attrs, 'ref'));
  }
  fillMerged(rows, merges);
  return rows;
}
/** A cell merged downwards ("Stockist" over ten rows, a heading over two) holds for each of its rows. */
function fillMerged(rows, merges) {
  const at = new Map(rows.map((r, i) => [r.n, i]));
  let left = 200000;
  for (const ref of merges) {
    const [a, b] = (ref ?? '').split(':').map(place);
    const value = a && b && rows[at.get(a[1])]?.cells[a[0]];
    if (!value) continue;
    for (let i = at.get(a[1]) + 1; i < rows.length && rows[i].n <= b[1] && left-- > 0; i++) {
      const c = rows[i].cells;
      while (c.length < a[0]) c.push('');
      c[a[0]] ||= value;
    }
  }
}
