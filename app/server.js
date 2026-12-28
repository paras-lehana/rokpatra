// Is there a RokPatra server behind this page? Only then can a page be read or sound be heard by a model. The Android app never asks: it has no network.
import { native } from './native.js';

const HOSTED = /\/app\/(?:index\.html)?$/;       // the server and the plain web copy both keep the app at /app/, beside the rooms
export const ROOMS = [['rStock', 'work/stock/'], ['rOrders', 'work/orders/'], ['rAsk', 'work/ask/'], ['rRegistry', 'work/registry/'], ['rPoster', 'work/poster/']];
const beside = () => !native() && HOSTED.test(location.pathname) && navigator.onLine !== false;
const up = path => new URL('../' + path, location.href.split(/[?#]/)[0]).href;
const wait = s => AbortSignal.timeout(s * 1000);

/** { api, host, reader: "cache" | "patram" | null, asr: "shrutam" | null }, or null when there is no server */
export async function findServer() {
  if (!beside()) return null;
  for (const api of [up('api/v1/'), up('api/')]) {
    try {
      const r = await fetch(api + 'health', { cache: 'no-store', signal: wait(5) }), json = /json/.test(r.headers.get('content-type') ?? '');
      if (r.ok && json) {
        const h = await r.json();
        return h?.ok === true ? { api, host: location.host, reader: ['cache', 'patram'].includes(h.reader) ? h.reader : null, asr: h.asr === 'shrutam' ? 'shrutam' : null } : null;
      }
      if (!json) return null;                    // a plain web host. serve.py answers in JSON and has the same calls at /api/
    } catch { return null; }
  }
  return null;
}
/** The rooms that are really there: [[key of the word, address], ...] */
export async function findRooms() {
  if (!beside()) return [];
  const there = ([, path]) => fetch(up(path), { method: 'HEAD', cache: 'no-store', signal: wait(5) }).then(r => r.ok, () => false);
  if (!await there(ROOMS[0])) return [];
  const all = await Promise.all(ROOMS.map(there));
  return ROOMS.filter((_, i) => all[i]).map(([key, path]) => [key, up(path)]);
}

/** The answer of the server, or an Error whose message is the server's own sentence, empty when it could not be reached. */
async function ask(address, options = {}, seconds = 30) {
  const r = await fetch(address, { cache: 'no-store', signal: wait(seconds), ...options }).catch(() => { throw new Error(''); });
  const body = await r.json().catch(() => null);
  if (!r.ok || !body) throw new Error(typeof body?.error === 'string' ? body.error : '');
  return body;
}
const base64 = blob => new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result.slice(f.result.indexOf(',') + 1)); f.onerror = () => no(new Error('')); f.readAsDataURL(blob); });
/** Hands the picture files over exactly as they are, because a saved reading is found by the bytes. Gives the number of the job. */
export async function sendPages(server, files) {
  const pages = await Promise.all(files.map(base64));
  return (await ask(server.api + 'read', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ pages, kind: 'notice' }) }, 120)).job;
}
export const jobState = (server, job) => ask(server.api + 'read/' + encodeURIComponent(job));
/** Documents that this server has read and still shows at its review desk: [{ id, pages: [file name] }] */
export async function readPages(server) {
  const { items = [] } = await ask(server.api + 'queue');
  return [...new Map(items.map(i => [i.doc_id, i.pages]))].map(([id, pages]) => ({ id, pages })).filter(d => d.pages?.length);
}
export async function pageFile(name) {
  const r = await fetch(up('pages/' + encodeURIComponent(name)), { signal: wait(30) }).catch(() => null);
  if (!r?.ok) throw new Error('');
  return r.blob();
}
export const SHRUTAM = ['hi', 'mr', 'ta', 'te', 'ml', 'kn', 'or', 'bn', 'as', 'gu', 'pa'];      // of the app's languages; it does not take English
export const hearSound = (server, wav, lang) => ask(`${server.api}listen?lang=${lang}`, { method: 'POST', headers: { 'content-type': 'audio/wav' }, body: wav }, 120);
