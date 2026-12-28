// A small registry in the agreed shape, for tests that must not depend on the real data. Texts are from the orders themselves.
const S = (value, unit = 'mg', op = '=') => ({ op, value, unit });
const step = (date, what, no, extra = {}) => ({ date, what, no, source_title: 'Gazette of India', source_url: 'https://cdsco.gov.in/', page: 2, read_by: 'text-layer', status: 'accepted', ...extra });
const entry = (no, date, action, text, ingredients, extra = {}) => ({
  id: `${no}|${date}${extra.item ? '#' + extra.item : ''}`, no, date, action, text, ingredients: ingredients.map(i => Array.isArray(i) ? { name: i[0], strength: i[1] } : { name: i, strength: null }),
  match: 'contains', form: null, species: 'human', age_below: null, condition_text: null, status: { prohibit: 'prohibited', suspend: 'suspended', restrict: 'restricted' }[action], status_since: date,
  chain: [step(date, { prohibit: 'Prohibited', suspend: 'Suspended', restrict: 'Restricted' }[action], no)], open_questions: [], proof: { img: null, url: 'https://cdsco.gov.in/', page: 2 }, ...extra,
});
export default {
  built_on: '2026-12-28', covers_until: '2026-12-04', sources_count: 9,
  entries: [
    entry('S.O. 6091(E)', '2025-12-29', 'prohibit', 'All oral formulations containing Nimesulide above 100 mg in immediate release dosage form.', [['nimesulide', S(100, 'mg', '>')]], { form: 'oral, immediate release' }),
    entry('S.O. 5633(E)', '2024-12-30', 'prohibit', 'Nimesulide and its formulation for animal use', ['nimesulide'], { species: 'animal' }),
    entry('G.S.R. 82(E)', '2011-02-10', 'prohibit', 'Nimesulide formulations for human use in children below 12 years of age.', ['nimesulide'], { item: 1, age_below: 12 }),
    entry('G.S.R. 82(E)', '2011-02-10', 'prohibit', 'Sibutramine and its formulations for human use', ['sibutramine'], { item: 5 }),
    entry('S.O. 3448(E)', '2023-07-31', 'prohibit', 'Ketoprofen and its formulations for animal use', ['ketoprofen'], { item: 1, species: 'animal' }),
    entry('S.O. 4471(E)', '2018-09-07', 'prohibit', 'Glimepiride 1mg/ 2mg/ 3mg + Pioglitazone 15mg + Metformin 1000mg', [['glimepiride', [S(1), S(2), S(3)]], ['pioglitazone', S(15)], ['metformin', S(1000)]], {
      match: 'exact', status_since: '2026-01-09', open_questions: ['A petition is pending in the Supreme Court.'],
      chain: [step('2018-09-07', 'Prohibited', 'S.O. 4471(E)'), step('2019-02-13', 'Quashed by the Delhi High Court', null, { read_by: 'cdsco-list' }), step('2026-01-09', 'Ban restored by the Delhi High Court', 'LPA 671/2019', { read_by: 'court-record' }), step('2026-02-23', 'Noted: the Supreme Court issued notice', 'SLP (C) 6591/2026', { read_by: 'court-record', status: 'review' })],
    }),
    entry('G.S.R. 379(E)', '2013-06-18', 'suspend', 'Pioglitazone and formulations containing pioglitazone', ['pioglitazone'], { status: 'allowed_again', status_since: '2013-07-31', chain: [step('2013-06-18', 'Suspended', 'G.S.R. 379(E)'), step('2013-07-31', 'Withdrawn, with label conditions', 'G.S.R. 520(E)')] }),
    entry('S.O. 4595(E)', '2026-08-18', 'restrict', 'All formulations of fixed dose combinations containing Chlorpheniramine Maleate and Phenylephrine Hydrochloride', ['chlorpheniramine', 'phenylephrine'], { condition_text: 'The label must carry the warning: "fixed dose combination shall not be used in children below four years of age".' }),
    entry('S.O. 4595(E)', '2018-09-07', 'prohibit', 'Cetirizine + Phenylephrine + Paracetamol', ['cetirizine', 'phenylephrine', 'paracetamol'], { match: 'exact' }),
    entry('S.O. 4338(E)', '2025-09-23', 'prohibit', 'Carbapenems, for animal use', ['meropenem'], { match: 'class', species: 'animal' }),
  ],
  aliases: { 'निमेसुलाइड': 'nimesulide', 'chlorpheniramine maleate': 'chlorpheniramine', 'phenylephrine hydrochloride': 'phenylephrine', acetaminophen: 'paracetamol', 'metformin hydrochloride': 'metformin' },
};
