// The pack code reader against made-up codes, hostile ones too, and the camera loop against a pretend camera.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { buildIndex, check } from '../../app/engine.js';
import { parsePackCode, scanFormats, scanPack } from '../../app/packcode.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const registry = read('../../app/registry.json'), idx = buildIndex(registry);
const { cases } = read('../../data/packcode_cases.json');
const EMPTY = { kind: 'unknown', names: [], brand: null, batch: null, made: null, expires: null, maker: null, host: null, form: null, release: null, coat: null };

test('there are enough cases, each with its own id', () => {
  assert.ok(cases.length >= 25);
  assert.equal(new Set(cases.map(c => c.id)).size, cases.length);
});
for (const c of cases) test(`code: ${c.id}`, () => assert.deepEqual(parsePackCode(c.text, c.names_list ? idx : null), { ...EMPTY, ...c.expect }));

test('the index never hides an ingredient that the plain reading finds', () => {
  for (const c of cases) assert.ok(parsePackCode(c.text, idx).names.length >= (c.expect.names?.length ?? 0), c.id);
});

test('a proposal goes straight into the lookup', () => {
  const pack = parsePackCode(cases.find(c => c.id === 'labels-on-lines').text, idx);
  const answer = check({ ingredients: pack.names, form: pack.form, release: pack.release, age: 30, species: 'human' }, registry);
  assert.equal(answer.result, 'MATCH');
  assert.equal(answer.status, 'prohibited');
});

test('odd input never throws and never takes long', () => {
  const long = ['Generic Name: ' + 'Nimesulide 100 mg + '.repeat(400), 'batch '.repeat(2000), ' '.repeat(9000) + 'x', '('.repeat(6000), '1/'.repeat(4000), '|'.repeat(6000), '['.repeat(6000),
    'a, '.repeat(3000), 'equivalent to '.repeat(500), '01' + '9'.repeat(6000), ']d2' + '10'.repeat(3000), '{"a":'.repeat(1500), 'https://' + 'a.'.repeat(3000), 'Nimesulide IP '.repeat(600), '\u0915\u094d'.repeat(4000)];
  for (const value of [null, undefined, 5, {}, [], ...long]) {
    let best = Infinity;                                       // the first call also pays for compiling the patterns, so the best of three counts
    for (let i = 0; i < 3; i++) { const start = performance.now(); assert.ok(parsePackCode(value, idx).names.length <= 20); best = Math.min(best, performance.now() - start); }
    assert.ok(best < 300, `${String(value).slice(0, 20)} took ${Math.round(best)} ms`);
  }
});

/* ---------- the camera ---------- */
function pretend({ formats = ['qr_code', 'data_matrix'], frames = [], refuse = null }) {
  const track = { stopped: false, stop() { this.stopped = true; } }, video = { play: async () => {}, srcObject: null };
  let n = 0;
  globalThis.BarcodeDetector = class { static getSupportedFormats = async () => formats; detect = async () => frames[Math.min(n++, frames.length - 1)] ?? []; };
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { mediaDevices: { getUserMedia: async () => { if (refuse) throw Object.assign(new Error(), { name: refuse }); return { getTracks: () => [track] }; } } } });
  return { track, video };
}
test('without a detector the scan says that it is not available', async () => {
  delete globalThis.BarcodeDetector;
  assert.deepEqual(await scanFormats(), []);
  assert.deepEqual(await scanPack({}), { ok: false, why: 'unavailable' });
  pretend({ formats: [] });
  assert.deepEqual(await scanPack({}), { ok: false, why: 'unavailable' });
});
test('a QR code wins over the plain product number beside it, and the camera is switched off', async () => {
  const { track, video } = pretend({ frames: [[], [{ rawValue: '8901234567894', format: 'ean_13' }], [{ rawValue: '8901234567894', format: 'ean_13' }, { rawValue: 'Generic: Nimesulide 200 mg', format: 'qr_code' }]] });
  const hit = await scanPack(video);
  assert.equal(hit.ok, true);
  assert.equal(hit.format, 'qr_code');
  assert.deepEqual(hit.pack.names, [{ name: 'Nimesulide', strength: '200 mg' }]);
  assert.equal(track.stopped, true);
  assert.equal(video.srcObject, null);
});
test('a refused camera, a missing camera, no code and a stop are told apart', async () => {
  assert.equal((await scanPack(pretend({ refuse: 'NotAllowedError' }).video)).why, 'blocked');
  assert.equal((await scanPack(pretend({ refuse: 'NotFoundError' }).video)).why, 'no-camera');
  assert.equal((await scanPack(pretend({}).video, { seconds: 0.2 })).why, 'nothing');
  const stop = new AbortController(), { track, video } = pretend({});
  setTimeout(() => stop.abort(), 50);
  assert.equal((await scanPack(video, { signal: stop.signal })).why, 'stopped');
  assert.equal(track.stopped, true);
});
