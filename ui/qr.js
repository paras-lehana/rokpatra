// A small QR code maker: bytes (UTF-8), versions 1 to 10, error correction M, the best of the eight masks. Written from ISO/IEC 18004.
// qrSvg(text, { label }) gives an SVG as a string. No library, nothing leaves the page.

/* [codewords for correction in each block, data codewords of each block] for level M, versions 1 to 10 */
const BLOCKS = [[10, [16]], [16, [28]], [26, [44]], [18, [32, 32]], [24, [43, 43]], [16, [27, 27, 27, 27]], [18, [31, 31, 31, 31]], [22, [38, 38, 39, 39]], [22, [36, 36, 36, 37, 37]], [26, [43, 43, 43, 43, 44]]];
const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
const sum = list => list.reduce((a, b) => a + b, 0);
/** The longest text that fits, in UTF-8 bytes. */
export const QR_BYTES = sum(BLOCKS[9][1]) - 3;

/* ---------- Reed-Solomon over GF(256), polynomial 0x11d ---------- */
const EXP = [], LOG = [];
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x = x << 1 ^ (x & 128 ? 0x11d : 0); }
const times = (a, b) => a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0;
function correction(data, n) {
  let gen = [1];
  for (let i = 0; i < n; i++) gen = [...gen, 0].map((c, j) => c ^ times(gen[j - 1] ?? 0, EXP[i]));
  const rest = [...data, ...Array(n).fill(0)];
  for (let i = 0; i < data.length; i++) { const lead = rest[i]; gen.forEach((g, j) => { rest[i + j] ^= times(g, lead); }); }
  return rest.slice(data.length);
}

/* ---------- text to codewords ---------- */
function codewords(bytes, version) {
  const [ecc, sizes] = BLOCKS[version - 1], room = sum(sizes), bits = [];
  const put = (value, n) => { while (n--) bits.push(value >> n & 1); };
  put(4, 4); put(bytes.length, version < 10 ? 8 : 16);
  for (const b of bytes) put(b, 8);
  put(0, Math.min(4, room * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 236; data.length < room; pad ^= 236 ^ 17) data.push(pad);
  let at = 0;
  const blocks = sizes.map(n => data.slice(at, at += n)), checks = blocks.map(b => correction(b, ecc));
  const woven = lists => Array.from({ length: Math.max(...lists.map(l => l.length)) }, (_, i) => lists.flatMap(l => l[i] ?? [])).flat();
  return [...woven(blocks), ...woven(checks)];
}

/* ---------- the square ---------- */
const MASKS = [(r, c) => (r + c) % 2, r => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => ((r >> 1) + Math.floor(c / 3)) % 2,
  (r, c) => r * c % 2 + r * c % 3, (r, c) => (r * c % 2 + r * c % 3) % 2, (r, c) => ((r + c) % 2 + r * c % 3) % 2];
/** Adds the check bits of a BCH code: used for the format (poly 0x537) and the version (poly 0x1f25). */
const bch = (value, poly, n) => { let v = value << n; for (let i = 31 - Math.clz32(v); i >= n; i--) if (v >> i & 1) v ^= poly << i - n; return value << n | v; };

function penalty(m) {
  const n = m.length, rows = [m, m.map((_, c) => m.map(row => row[c]))];
  let score = 0;
  for (const lines of rows) for (const row of lines) {
    const s = row.join('');
    for (const run of s.match(/0{5,}|1{5,}/g) ?? []) score += run.length - 2;
    for (let i = 0; i + 11 <= n; i++) { const part = s.slice(i, i + 11); if (part === '10111010000' || part === '00001011101') score += 40; }
  }
  for (let r = 1; r < n; r++) for (let c = 1; c < n; c++) if (m[r][c] === m[r - 1][c] && m[r][c] === m[r][c - 1] && m[r][c] === m[r - 1][c - 1]) score += 3;
  return score + 10 * Math.floor(Math.abs(sum(m.flat()) * 20 - n * n * 10) / (n * n));
}

/** The code as rows of 0 and 1. `mask` is for tests; the best one is chosen when it is left out. */
export function qrMatrix(text, mask = null) {
  const bytes = [...new TextEncoder().encode(String(text))];
  const version = 1 + BLOCKS.findIndex(([, sizes], i) => bytes.length + (i < 9 ? 2 : 3) <= sum(sizes));
  if (!bytes.length || !version) throw new RangeError(`A QR code here holds 1 to ${QR_BYTES} bytes, this text has ${bytes.length}.`);
  const n = version * 4 + 17, m = Array.from({ length: n }, () => Array(n).fill(null)), set = (r, c, v) => { if (r >= 0 && c >= 0 && r < n && c < n) m[r][c] = v ? 1 : 0; };
  for (const [r, c] of [[3, 3], [3, n - 4], [n - 4, 3]]) for (let i = -4; i <= 4; i++) for (let j = -4; j <= 4; j++) { const d = Math.max(Math.abs(i), Math.abs(j)); set(r + i, c + j, d < 2 || d === 3); }
  for (let i = 8; i < n - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  const spots = ALIGN[version - 1], far = spots.at(-1);
  for (const r of spots) for (const c of spots) if (!(r === 6 && (c === 6 || c === far)) && !(c === 6 && r === far)) for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) set(r + i, c + j, Math.max(Math.abs(i), Math.abs(j)) !== 1);
  if (version > 6) { const v = bch(version, 0x1f25, 12); for (let i = 0; i < 18; i++) { const a = Math.floor(i / 3), b = n - 11 + i % 3; set(a, b, v >> i & 1); set(b, a, v >> i & 1); } }
  const format = k => {                                              // level M is 00, so the five data bits are the mask number alone
    const f = bch(k, 0x537, 10) ^ 0x5412, bit = i => f >> i & 1;
    for (let i = 0; i < 15; i++) {
      if (i < 8) set(8, n - 1 - i, bit(i)); else set(n - 15 + i, 8, bit(i));
      if (i < 6) set(i, 8, bit(i)); else if (i < 8) set(i + 1, 8, bit(i)); else if (i === 8) set(8, 7, bit(i)); else set(8, 14 - i, bit(i));
    }
    set(n - 8, 8, 1);
  };
  format(0);
  const free = m.map(row => row.map(v => v === null)), stream = codewords(bytes, version).flatMap(b => [7, 6, 5, 4, 3, 2, 1, 0].map(i => b >> i & 1));
  let at = 0;
  for (let right = n - 1, up = true; right > 0; right -= 2, up = !up) {
    if (right === 6) right = 5;
    for (let i = 0; i < n; i++) for (const c of [right, right - 1]) { const r = up ? n - 1 - i : i; if (free[r][c]) m[r][c] = stream[at++] ?? 0; }
  }
  const flip = k => { for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (free[r][c] && MASKS[k](r, c) === 0) m[r][c] ^= 1; };
  let best = mask;
  if (best === null) {
    const scores = MASKS.map((_, k) => { flip(k); format(k); const s = penalty(m); flip(k); return s; });
    best = scores.indexOf(Math.min(...scores));
  }
  flip(best); format(best);
  return m;
}

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
/** An SVG with a title and the quiet edge of four squares. Colours are attributes on the shapes, so no page style can recolour them. Throws RangeError for a text that does not fit. */
export function qrSvg(text, { label = '' } = {}) {
  const m = qrMatrix(text), n = m.length + 8;
  const path = m.map((row, r) => { let d = ''; for (let c = 0; c < row.length; c++) if (row[c]) { let w = 1; while (row[c + w]) w++; d += `M${c + 4} ${r + 4}h${w}v1h-${w}z`; c += w; } return d; }).join('');
  const name = esc(label || text);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n} ${n}" role="img" aria-label="${name}" shape-rendering="crispEdges"><title>${name}</title><path fill="#fff" stroke="none" d="M0 0h${n}v${n}H0z"/><path fill="#000" stroke="none" d="${path}"/></svg>`;
}
