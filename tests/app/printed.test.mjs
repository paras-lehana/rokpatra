// The words that every order prints, typed as they stand into the check, the question page and the stock room. A person who copies them from the Gazette
// must be led to that order. The twin is tests/test_printed.py, with the same numbers.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { check } from '../../app/engine.js';
import { ask } from '../../work/lib/ask.js';
import { readText } from '../../work/lib/table_file.js';
import { answerer, bodyRows, groupOf, guessColumns, readLine, reader } from '../../work/stock/lines.js';

const json = file => JSON.parse(readFileSync(new URL(`../../${file}`, import.meta.url), 'utf8')), reg = json('app/registry.json'), pages = json('work/ask/passages.json');
// How many entries of the other kinds name themselves. They print groups, exceptions and uses, which a person has to judge. These numbers may only go up.
const FLOOR = { contains: { check: 74, ask: 81 }, class: { check: 14, ask: 21 }, contains_with_other: { check: 0, ask: 7 } };
const DOORS = { check: text => check(text, reg).matches ?? [], ask: text => ask(text, reg, pages).rows };

for (const [door, named] of Object.entries(DOORS)) test(`${door}: the printed words of an order name that order`, () => {
  const lost = reg.entries.filter(e => !named(e.text).some(m => m.id === e.id)), of = (list, kind) => list.filter(e => e.match === kind);
  assert.deepEqual(of(lost, 'exact').map(e => e.id), []);
  for (const [kind, floor] of Object.entries(FLOOR)) {
    const n = of(reg.entries, kind).length - of(lost, kind).length;
    assert.ok(n >= floor[door], `${kind}: ${n} name their order, not among them: ${of(lost, kind).map(e => e.id)}`);
  }
});

const TODAY = '2026-12-28', reads = reader(reg), { answers, ctx } = answerer(reg, TODAY);
/** One line of a stock list, the whole way. */
function line(text) {
  const table = readText(`Ingredients\n${text}`, { pasted: true }), guess = guessColumns(table.rows, reads);
  const read = readLine(bodyRows(table.rows, guess)[0], { ...guess, kind: table.kind }, { order: 'dmy', species: '' }, ctx), said = answers(read);
  return { read, no: said.now?.order?.no, group: groupOf({ line: read, ...said }) };
}
test('stock room: the printed words of an order are read', () => {
  const lost = reg.entries.filter(e => e.match === 'exact').map(e => ({ id: e.id, ...line(e.text) })).filter(x => ['unread', 'none'].includes(x.group) || x.read.note);
  assert.deepEqual(lost.map(x => [x.id, x.group, x.read.note]), []);
});
test('stock room: the wordings that used to be unread', () => {
  for (const [text, no] of [['Sodium Citrate + Citric Acid + Alcohol + Cardamom Oil + Clove Oil', 'S.O. 3299(E)'], ['S-(+)-Etodolac + Paracetamol', 'S.O. 3284(E)'], ['Naproxen 500 mg + Pantoprazole 20 mg (hard gelatin capsule)', 'S.O. 3267(E)'],
    ['streptomycin with penicillins injection', 'G.S.R. 93(E)'], ['Terbutaline + N-Acetyl-L-Cysteine + Guaifenesin', 'S.O. 4647(E)'], ['L-5-Methyltetrahydrofolate + Escitalopram', 'S.O. 4456(E)'], ['Demeclocycline liquid oral preparation', 'G.S.R. 322(E)'],
    ["Dover's Powder Tablets I.P.", 'G.S.R. 612(E)'], ['Methisazone/ Metisazone for animals', 'S.O. 4338(E)'], ['Sibutramine and its formulations for human use', 'G.S.R. 82(E)'], ['any preparation containing the drug Hydroxychloroquine', 'G.S.R. 219(E)'],
    ['All oral formulations containing Nimesulide above 100 mg in immediate release dosage form', 'S.O. 6091(E)']]) assert.equal(line(text).no, no, text);
  const [kit, two] = ['Fluconazole Tablet, Azithromycin Tablet and Ornidazole Tablet', 'Fluconazole Tablet, Azithromycin Tablet and Paracetamol Tablet'].map(line);
  assert.equal(kit.group, 'stop');
  assert.equal(two.read.note, 'several');
});
test('stock room: the words around the drugs take nothing else out', () => {
  for (const [text, no] of [['paracetamol by any route including oral + nimesulide 200 mg tablet', 'S.O. 6091(E)'], ['nimesulide by any route including oral for a child of 8', 'G.S.R. 82(E)'],
    ['cefixime + azithromycin and formulations containing cefixime + azithromycin', 'S.O. 4422(E)'], ['cefixime + azithromycin (flavoured with clove oil)', 'S.O. 4422(E)'], ['nimesulide 200 mg tablet (flavoured with mint)', 'S.O. 6091(E)'],
    ['2 tablets of nimesulide 200 mg + 1 tablet of pantoprazole 40 mg for adult', 'S.O. 6091(E)'], ['2 tablets of cefixime tablets + 1 tablet of azithromycin tablets', 'S.O. 4422(E)'],
    ['10 tablets of paracetamol + tapentadol, 6 tablets of ambroxol + cetirizine', 'S.O. 4405(E)'], ['Cefixime + N\u2013Acetyl\u2013L\u2013Cysteine', 'S.O. 3413(E)'], ['serodiagnostic kit for malaria', 'S.O. 1352(E)']]) {
    const got = line(text);
    assert.deepEqual([got.no, got.group], [no, 'stop'], text);
  }
  for (const text of ['fluconazole syrup, azithromycin syrup, ornidazole syrup', '10 fluconazole tablets, 5 azithromycin tablets, 5 ornidazole tablets', 'Fluconazole 150 mg tablet 10 strips, Azithromycin 500 mg tablet 5 strips, Ornidazole 500 mg tablet 3 strips']) assert.equal(line(text).read.note, 'several', text);
  for (const text of ['streptomycin + penicillin not for parenteral use', 'Mefenamic Acid + Paracetamol (non parenteral)']) assert.equal(line(text).group, 'ask', text);
});
