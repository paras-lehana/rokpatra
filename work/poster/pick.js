// Which orders go on the sheet and what each one tells the shop to do. No page here, so it can be tested in Node.
import { ACTIVE, canonical } from '../../app/engine.js';

export const SHOWS = ['latest', 'animals', 'children', 'watch'];
export const MOST = [4, 6, 8];
const CHILDREN = /\b(?:child(?:ren)?|infants?|pa?ediatric)\b/i;
const LONGEST_CONDITION = 170;                                       // a longer one cannot be read on a wall, and half a condition is worse than none

const forChildren = e => e.age_below != null || CHILDREN.test(`${e.text} ${e.condition_text ?? ''}`);
const names = (e, wanted) => e.ingredients.some(i => wanted.has(i.name));
/** The form of an order, when its own words do not already say it. */
const extraForm = e => e.form && !e.form.split(/[\s,]+/).some(w => e.text.toLowerCase().includes(w.slice(0, 5))) ? e.form : null;

/** Orders in force, newest first. One order that names many medicines on the same terms is one item. */
export function pick(registry, show, watched = []) {
  const wanted = new Set(watched.map(n => canonical(n, registry.aliases))), groups = new Map();
  for (const e of registry.entries) {
    if (!ACTIVE.includes(e.status)) continue;
    if ((show === 'animals' && e.species !== 'animal') || (show === 'children' && !forChildren(e)) || (show === 'watch' && !names(e, wanted))) continue;
    const child = forChildren(e) && e.species !== 'animal', form = extraForm(e);
    const key = JSON.stringify([e.no, e.date, e.status, e.status_since, e.species, e.age_below, child, e.condition_text, form]);
    if (!groups.has(key)) groups.set(key, { no: e.no, date: e.date, since: e.status_since, status: e.status, species: e.species, age: e.age_below, child, form, condition: e.condition_text || null, texts: [] });
    const g = groups.get(key);
    if (!g.texts.includes(e.text)) g.texts.push(e.text);
  }
  return [...groups.values()].sort((a, b) => (a.since < b.since ? 1 : a.since > b.since ? -1 : 0) || b.no.localeCompare(a.no, 'en', { numeric: true }));
}
/** Watched names that no order in force mentions. */
export function without(registry, watched) {
  const known = new Set(registry.entries.filter(e => ACTIVE.includes(e.status)).flatMap(e => e.ingredients.map(i => i.name)));
  return watched.filter(n => !known.has(canonical(n, registry.aliases)));
}
export const countOrders = items => new Set(items.map(i => `${i.no}|${i.date}`)).size;

/** The one line on what to do, as [key of PAPER, values]. Only an outright stop says "do not sell"; a stop with a limit shows the limit. */
export function todo(item) {
  const cond = item.condition;
  if (item.status === 'suspended') return ['hold', {}];
  if (item.status === 'restricted') return cond && cond.length <= LONGEST_CONDITION ? ['cond', { cond }] : ['condLong', {}];
  if (item.age != null) return ['stopAge', { n: item.age }];
  return cond ? ['stopLimit', { cond }] : ['stop', {}];
}

/** The address of the phone app for the QR code, or null when it only works on this computer or this network. */
export function publicAddress(address) {
  let u;
  try { u = new URL(address); } catch { return null; }
  const h = u.hostname.replace(/^\[|\]$/g, '');
  if (!/^https?:$/.test(u.protocol) || !h.includes('.') || h.includes(':') || /\.(?:local|localhost|internal|lan|home|test)$/.test(h)) return null;
  if (/^(?:0|10|127)\.|^192\.168\.|^169\.254\.|^172\.(?:1[6-9]|2\d|3[01])\.|^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(h) && /^[\d.]+$/.test(h)) return null;
  return u.origin + u.pathname;
}
