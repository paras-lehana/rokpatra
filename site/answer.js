// From the engine's answer to the card in the check box. No page and no network in here, so the tests can run it.
// The words are those of the phone app (app/strings.js), so the site and the app never say different things.
const LINE = { prohibited: 'prohibited', suspended: 'suspended', restricted: 'restricted', allowed_again: 'lifted', stayed: 'stayed', unknown: 'unknown' };
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : '';
const joined = no => String(no ?? '').replace(/ /g, '\u00a0');            // "S.O. 4471(E)" stays on one line
export const shown = i => cap(i.typed ?? i.name) + (i.raw ? ' ' + i.raw : '');

/** r: check() of app/engine.js. typed: parseQuery() of the same text. t: translator of app/strings.js. day: ISO date to words. */
export function explain(r, typed, registry, t, day) {
  const byId = id => registry.entries.find(e => e.id === id);
  const entry = byId(r.matches[0]?.id), drug = typed.ingredients.map(shown).join(' + ');
  const vars = { no: joined(entry?.no), date: day(entry?.date ?? registry.covers_until), since: day(r.since), drug, n: registry.sources_count };
  if (r.result === 'MATCH' && typed.number) {
    return r.matches.length > 1 ? { entry: null, say: t('s_many', { ...vars, n: r.matches.length }) } : { entry, say: t('o_' + (LINE[r.status] ?? 'unknown'), { ...vars, drug: entry.text }) };
  }
  if (r.result === 'MATCH') return { entry, say: t('s_' + (LINE[r.status] ?? 'unknown'), vars) };
  if (r.result === 'CONDITIONAL') {
    const names = entry.match === 'class' ? entry.text : entry.ingredients.map(i => cap(i.name)).join(' + ');
    const blank = typed.ingredients.find(i => !i.raw);
    const ask = { strength: ['qStrength', { drug: cap(blank?.name) }], form: ['qForm'], age: ['qAge'], species: ['qSpecies'] };
    return { entry, say: t(r.ask.length ? 's_depends' : 's_outside', { ...vars, drug: names }), asks: r.ask.filter(a => ask[a]).map(a => t(...ask[a])) };
  }
  if (r.result === 'SIMILAR') {
    const near = byId(r.similar[0].id), d = r.similar[0].difference;
    return { entry: near, say: t('s_similar'), note: t('d_' + d.kind, { yours: cap(d.yours), order: cap(d.order) }) };
  }
  if (r.result === 'NEED_MORE' && r.ask[0] === 'date') return { entry: null, say: t('s_twice', vars) };
  if (r.result === 'NEED_MORE' && entry) return { entry, say: t('s_person', vars) };
  if (r.result === 'NEED_MORE') return { entry: null, say: t('s_more', { drug: r.unknown_names.map(cap).join(', ') }), note: t('checkNameT'), near: r.suggestions };
  return { entry: null, say: t(typed.number ? 's_nonumber' : 's_notfound', { ...vars, date: day(registry.covers_until) }), note: r.mentions ? t('mentions', { n: r.mentions }) : '' };
}

/** The same question in the phone app: app/#/answer?... */
export function appLink(text, typed) {
  if (typed.number) return 'app/#/answer?' + new URLSearchParams({ no: text.slice(0, 40) });
  const p = new URLSearchParams({ q: typed.ingredients.map(i => i.typed + (i.raw ? ' ' + i.raw : '')).join(' + ') });
  if (typed.species === 'animal') p.set('who', 'animal');
  else if (typed.child || (typed.age != null && typed.age < 18)) { p.set('who', 'child'); if (typed.age != null) p.set('age', Math.floor(typed.age)); }
  else if (typed.age != null) p.set('who', 'adult');
  if (typed.form) p.set('form', typed.form);
  if (typed.release) p.set('rel', typed.release);
  return 'app/#/answer?' + p;
}

/** Fills {name} from vars. Null when one is missing, so a sentence never shows a gap where a number should be. */
export function fill(line, vars) {
  let whole = true;
  const out = line.replace(/\{(\w+)\}/g, (_, k) => { if (vars[k] == null || vars[k] === '') whole = false; return vars[k]; });
  return whole ? out : null;
}
