// A copy of work/lib/watchlist.js, made by build.mjs. Change it there.
// The watch list: ingredient names a person follows. Kept on this device only, under "rp-watch".
import { canonical, entryStatus } from './engine.js';

const KEY = 'rp-watch', MAX = 200;
function read() {
  try {
    const d = JSON.parse(localStorage.getItem(KEY)) ?? {};
    return { names: Array.isArray(d.names) ? d.names.filter(n => typeof n === 'string').slice(0, MAX) : [], looked: /^\d{4}-\d\d-\d\d$/.test(d.looked) ? d.looked : null };
  } catch { return { names: [], looked: null }; }                    // blocked storage or a damaged value: an empty list
}
function write(d) { try { localStorage.setItem(KEY, JSON.stringify(d)); return true; } catch { return false; } }

/** Names in the order they were added. */
export const list = () => read().names;
/** false when the name is empty, already there, or could not be kept. */
export function add(name) {
  const d = read(), n = String(name ?? '').trim().toLowerCase().slice(0, 120);
  return n && !d.names.includes(n) && d.names.length < MAX ? write({ ...d, names: [...d.names, n] }) : false;
}
export function remove(name) { const d = read(); return write({ ...d, names: d.names.filter(n => n !== name) }); }

/** The day up to which the person has seen the data, or null. */
export const lastLook = () => read().looked;
/** Pass the registry's covers_until: an order made before today may reach the data later, and must still count as new. */
export function markLooked(upTo = new Date().toISOString().slice(0, 10)) { return write({ ...read(), looked: upTo }); }

/** Every line added to a chain after isoDate, newest first. names = null means all orders. status is where the order stands today. */
export function changes(registry, isoDate, names = null) {
  const want = names?.map(n => [n, canonical(n, registry.aliases)]), out = [];
  for (const e of registry.entries) {
    const hit = want ? want.find(([, c]) => e.ingredients.some(i => i.name === c)) : [e.text];
    if (!hit) continue;
    for (const s of e.chain) if (s.date > isoDate) out.push({ name: hit[0], id: e.id, no: e.no, date: s.date, what: s.what, status: entryStatus(e, registry.covers_until)[0] });
  }
  return out.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0) || a.no.localeCompare(b.no, 'en', { numeric: true }));
}
export const changedSince = (registry, isoDate) => changes(registry, isoDate, list());
