// The registry as a CSV file, made in the browser: the same table, cell for cell, as registry_csv() in rokpatra/bulk.py that the server sends.
// Pure functions: tests/test_facts.py runs them in Node and compares both.
import { unitName } from '../../app/engine.js';

const COLUMNS = ['id', 'number', 'date', 'action', 'drug_as_printed', 'ingredients', 'match', 'form', 'species', 'age_below', 'condition', 'status', 'status_since',
  'last_step', 'last_step_date', 'source_title', 'source_url', 'source_page', 'read_by', 'waits_for_a_check', 'not_settled'];

/** One cell. A cell that a spreadsheet would run as a formula gets a leading apostrophe. */
export function cell(value) {
  let s = String(value ?? '');
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
const strength = s => !s ? '' : Array.isArray(s) ? s.map(strength).join(' / ') : `${{ '>': 'above ', '<': 'below ' }[s.op] ?? ''}${s.value} ${unitName(s.unit)}`;
export function toCsv(registry) {
  const rows = registry.entries.map(e => {
    const step = e.chain.at(-1);
    return [e.id, e.no, e.date, e.action, e.text, e.ingredients.map(i => [i.name, strength(i.strength)].filter(Boolean).join(' ')).join('; '), e.match, e.form, e.species, e.age_below, e.condition_text,
      e.status, e.status_since, step.what, step.date, step.source_title, step.source_url, step.page, step.read_by, e.chain.some(c => c.status === 'review') ? 'yes' : 'no', e.open_questions.join(' ')];
  });
  return '\ufeff' + [COLUMNS, ...rows].map(r => r.map(cell).join(',') + '\r\n').join('');
}

/** Entries for what a person typed: an id, or an order number in any spelling ("SO 4471 E"). A number that no entry has as its own
 *  gives the entries that carry it in their story: S.O. 815(E) of 2016 lives on only there. */
export function findOrders(entries, typed) {
  const text = String(typed ?? '').trim();
  const exact = entries.find(e => e.id === text);
  if (exact) return [exact];
  const m = /^(s\.?\s*o|g\.?\s*s\.?\s*r)?[\s.]*(\d{1,5})\s*(?:\(?\s*e\s*\)?)?$/i.exec(text);
  if (!m) return [];
  const series = m[1] ? (/^s/i.test(m[1]) ? 'S.O.' : 'G.S.R.') : '';
  const has = no => /^(?:S\.O\.|G\.S\.R\.)/.test(no ?? '') && no.startsWith(series) && /\d+/.exec(no)?.[0] === m[2], own = entries.filter(e => has(e.no));
  return own.length ? own : entries.filter(e => e.chain?.some(s => has(s.no)));
}
