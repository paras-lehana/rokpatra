// The answer above the list: when the search box holds medicine names, the shared lookup of app/engine.js is asked for the chosen day.
// No page in here, so the tests can run it. The sentences are those of the phone app (app/strings.js); only what is about a day is our own.
import { amounts } from '../../app/amounts.js';
import { GROUP_NAMES, check, hear, orderThen, parseQuery, plainPack, readNames } from '../../app/engine.js';
import { unitName } from '../../app/strings.js';
import { answerKey } from '../../ui/status.js';

const cap = s => s ? s[0].toUpperCase() + s.slice(1) : '';
const joined = no => String(no ?? '').replace(/ /g, '\u00a0');
const importOnly = e => /^Import only/.test(e.condition_text ?? '');
const SENTENCE = { prohibited: 's_prohibited', suspended: 's_suspended', restricted: 's_restricted', allowed_again: 's_lifted', stayed: 's_stayed' };
const DECIDE = { use: 's_use', form: 's_form', kind: 's_kind' };

/** "nimesulide 200": an amount without its unit is not part of the name. It is left out, never taken for mg, so the lookup asks for the strength
 *  where that decides. A year stays: "nimesulide 2018" is a plain search. */
function unitless(text, aliases, index) {
  for (const { typed, name } of parseQuery(text, aliases).ingredients) {
    const [, bare, n] = /^(.*\p{L}.*?)\s+(\d+(?:\.\d+)?)$/u.exec(typed) ?? [];
    if (bare && !index.known.has(name) && !/^(?:19|20)\d\d$/.test(n) && index.known.has(parseQuery(bare, aliases).ingredients[0]?.name)) text = swapName(text, typed, bare);
  }
  return text;
}

/** What the lookup says about the search text, or null when the text is no medicine: an order number, a year, a court, the first letters of a name.
 *  inWords: whether the plain word search finds the text. A name we do not know is reported only when that finds nothing either.
 *  -> { r: check(), typed, names: the names we know, ids: every entry the answer names, best first, near: { typed name: [names we know] } } */
export function lookUp(q, registry, index, on, inWords) {
  const text = unitless(plainPack(amounts(q)), registry.aliases, index), typed = readNames(text, registry, index.known);
  if (typed.number || !typed.ingredients.some(i => /\p{L}/u.test(i.typed))) return null;
  const odd = typed.ingredients.filter(i => !index.known.has(i.name));
  if (odd.length && inWords()) return null;
  const r = check(text, registry, on), near = {};
  for (const { typed: name } of odd) near[name] = r.suggestions[name]?.length ? r.suggestions[name] : [...new Set(hear(name, index).map(h => h.name))].slice(0, 3);   // "nimesulide quashed"
  return { r, typed, near, names: typed.ingredients.filter(i => !odd.includes(i)).map(i => i.name), ids: [...new Set([...r.matches, ...r.similar].map(m => m.id))] };
}

/** The search text with one name put in the place of another; the amount beside it stays. */
export function swapName(q, typed, name) {
  const words = typed.trim().split(/\s+/).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+'), rx = new RegExp(`(?<![\\p{L}\\p{N}])${words}(?![\\p{L}\\p{N}])`, 'iu');
  return rx.test(q) ? q.replace(rx, () => name) : name;
}

/** The word, the sentences and the entry they are about. app: translator of app/strings.js. own: the words of this room. on: null for today.
 *  -> { key: into STATUS, word: our own word for the mark or null, drug, entry, lines: [text], asks: [text], example } */
export function sayAnswer({ r, typed, near }, { registry, app, own, day, on }) {
  const byId = id => registry.entries.find(e => e.id === id), entry = byId((r.matches[0] ?? r.similar[0])?.id) ?? null, [top] = r.matches;
  const drug = typed.ingredients.map(i => cap(i.typed) + (i.raw ? ` ${i.raw}` : '')).join(' + '), [no, date] = entry ? orderThen(entry, on) : [];
  const vars = { no: joined(no), date: day(date ?? registry.covers_until), drug, n: registry.sources_count };
  const out = (key, lines, more = {}) => ({ key, word: null, drug, entry, asks: [], example: '', ...more, lines: lines.flat(2).filter(Boolean) });
  const after = r.came_later ? own(r.came_later.starts ? 'aStarts' : 'aLater', { no: joined(r.came_later.no), date: day(r.came_later.date), starts: day(r.came_later.starts ?? r.came_later.date) }) : '';

  const odd = Object.keys(near);
  if (odd.length) return out('unread', [own('odd', { name: odd.join('”, “') }), app('checkNameT')], { entry: null });
  if (r.result === 'MATCH') return out(answerKey(r), [
    r.status === 'prohibited' && importOnly(entry) ? app('s_import', vars) : SENTENCE[r.status] ? app(SENTENCE[r.status], vars) : own(top.left_out ? 'aLeftOut' : 'aUnknown', vars),
    top.sale_from && app('n_sale', { date: day(top.sale_from) }), app.notes(r)]);
  if (r.result === 'CONDITIONAL') {
    const names = entry.match === 'class' ? entry.text : entry.ingredients.map(i => cap(i.name)).join(' + ');
    if (!r.ask.length) return out('outside', [app('s_outside'), app.notes(r)]);
    const blank = typed.ingredients.find(i => !i.raw), forms = r.matches.filter(m => m.applies === 'depends' && m.ask.includes('form')).map(m => m.form);
    const ask = { strength: () => app('qStrength', { drug: cap(blank?.name) }), form: () => app.formAsk(forms, typed)[0], age: () => app('qAge'), species: () => app(typed.species === 'animal' ? 'qFood' : 'qSpecies') };
    return out('depends', [own('aDepends', { names })], { asks: r.ask.map(a => ask[a]()), example: example(typed, r.ask, entry) });
  }
  if (r.result === 'SIMILAR') {
    const d = r.similar[0].difference;
    return out('similar', [app('s_similar'), app('d_' + d.kind, { yours: cap(d.yours), order: cap(d.order) }), after]);
  }
  const groups = r.ingredients.filter(i => GROUP_NAMES.has(i.name)).map(i => cap(i.name));
  if (groups.length) return out(top ? 'person' : 'unread', [app('s_group', { drug: groups.join(', ') }), top?.applies === 'class' && app('n_group', vars)]);
  if (r.result === 'NEED_MORE') return out('person', [app(DECIDE[top.decide] ?? (importOnly(entry) ? 's_importOnly' : 's_person'), { ...vars, text: entry.text.replace(/\.$/, ''), form: app.form(entry.form) })]);
  return out('not_found', [own(after ? 'aNotThen' : 'aNone', { ...vars, date: day(registry.covers_until) }), r.mentions ? app('mentions', { n: r.mentions }) : '', after], { word: own('noBan') });
}

/** A search text that answers the open questions: "nimesulide 100 mg tablet adult". The amount is only an example, in the unit of the order. */
function example(typed, asks, entry) {
  const have = new Set(asks), animal = typed.species === 'animal', amount = i => { const [s] = [entry.ingredients.find(x => x.name === i.name)?.strength ?? []].flat(); return s ? ` ${s.value} ${unitName(s.unit)}` : ' 100 mg'; };
  return [typed.ingredients.map(i => i.typed + (i.raw ? ` ${i.raw}` : have.has('strength') ? amount(i) : '')).join(' + '),
    typed.release === 'modified' ? 'SR' : '', typed.form ?? (have.has('form') ? 'tablet' : ''), animal ? 'cattle' : have.has('age') || have.has('species') || typed.species === 'human' ? 'adult' : ''].filter(Boolean).join(' ');
}
