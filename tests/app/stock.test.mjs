// The stock check without a browser: odd files, columns, dates, one line, the answers and the CSV. Run: node --test tests/app/
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { deflateRawSync } from 'node:zlib';
import { check } from '../../app/engine.js';
import { ask } from '../../work/lib/ask.js';
import { answerKey } from '../../ui/status.js';
import { readTable, readText, excelDay, LIMITS } from '../../work/lib/table_file.js';
import { answerer, bodyRows, csv, csvCell, dateOrder, differs, groupOf, GROUPS, guessColumns, isStop, narrow, orderBehind, parseDate, reader, readLine, roleOf, stopsNow, twoAnswers } from '../../work/stock/lines.js';
import { SAMPLE } from '../../work/stock/sample.js';
import { WORDS } from '../../work/stock/strings.js';
import { returnNote, stopSheet } from '../../work/stock/print.js';

const registry = JSON.parse(readFileSync(new URL('../../app/registry.json', import.meta.url), 'utf8'));
const TODAY = '2026-12-28', reads = reader(registry), { answers, ctx } = answerer(registry, TODAY);
const bytes = s => new TextEncoder().encode(s), code = c => e => e.code === c;

/** The whole way from a table to answered lines, as the worker does it. */
function run(table, opts = {}, fix = {}) {
  const guess = guessColumns(table.rows, reads), layout = { ...guess, kind: table.kind };
  return bodyRows(table.rows, guess).map(r => { const line = readLine(r, layout, { order: 'dmy', species: '', ...opts }, ctx, fix[r.n]); return { line, ...answers(line) }; });
}
const paste = (text, opts, fix) => run(readText(text, { pasted: true }), opts, fix);
const one = (text, opts) => { const x = paste(text, opts)[0]; return { ...x, group: groupOf(x) }; };

/* ---------- a small XLSX writer for the tests ---------- */
function zip(parts, { claim } = {}) {
  const local = [], central = [];
  let at = 0;
  for (const [name, data] of Object.entries(parts)) {
    const body = Buffer.isBuffer(data) ? data : Buffer.from(data), packed = deflateRawSync(body), n = Buffer.from(name);
    const head = Buffer.alloc(30); head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(8, 8); head.writeUInt32LE(packed.length, 18); head.writeUInt32LE(claim ?? body.length, 22); head.writeUInt16LE(n.length, 26);
    const dir = Buffer.alloc(46); dir.writeUInt32LE(0x02014b50, 0); dir.writeUInt16LE(8, 10); dir.writeUInt32LE(packed.length, 20); dir.writeUInt32LE(claim ?? body.length, 24); dir.writeUInt16LE(n.length, 28); dir.writeUInt32LE(at, 42);
    local.push(head, n, packed); central.push(dir, n); at += 30 + n.length + packed.length;
  }
  const size = central.reduce((a, b) => a + b.length, 0), end = Buffer.alloc(22), count = Object.keys(parts).length;
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(count, 8); end.writeUInt16LE(count, 10); end.writeUInt32LE(size, 12); end.writeUInt32LE(at, 16);
  return new Uint8Array(Buffer.concat([...local, ...central, end]));
}
const STYLES = '<styleSheet><numFmts count="2"><numFmt numFmtId="164" formatCode="dd\\-mmm\\-yyyy"/><numFmt numFmtId="165" formatCode="0&quot; days&quot;"/></numFmts><cellStyleXfs><xf numFmtId="14"/></cellStyleXfs><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="9"/><xf numFmtId="165"/></cellXfs></styleSheet>';
function book(sheets, { shared = [], x = '', d1904 = false, ...more } = {}) {
  const names = Object.keys(sheets), tag = s => x + s, state = { ...more.state };
  return zip({
    '[Content_Types].xml': '<Types/>',
    '_rels/.rels': '<Relationships><Relationship Id="r1" Type="http://x/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    'xl/workbook.xml': `<?xml version="1.0"?><${tag('workbook')}><${tag('workbookPr')}${d1904 ? ' date1904="1"' : ''}/><${tag('sheets')}>${names.map((n, i) => `<${tag('sheet')} name="${n}" sheetId="${i + 1}"${state[n] ? ` state="${state[n]}"` : ''} r:id="rId${i + 1}"/>`).join('')}</${tag('sheets')}></${tag('workbook')}>`,
    'xl/_rels/workbook.xml.rels': `<Relationships>${names.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://x/worksheet" Target="${i ? '/xl/' : ''}worksheets/sheet${i + 1}.xml"/>`).join('')}<Relationship Id="s" Type="http://x/styles" Target="styles.xml"/><Relationship Id="t" Type="http://x/sharedStrings" Target="sharedStrings.xml"/></Relationships>`,
    'xl/styles.xml': STYLES, 'xl/sharedStrings.xml': `<sst>${shared.join('')}</sst>`,
    ...Object.fromEntries(names.map((n, i) => [`xl/worksheets/sheet${i + 1}.xml`, `<${tag('worksheet')}><${tag('sheetData')}>${sheets[n]}</${tag('sheetData')}></${tag('worksheet')}>`])),
  });
}
const t = (ref, text) => `<c r="${ref}" t="inlineStr"><is><t>${text}</t></is></c>`;

/* ---------- text files ---------- */
test('CSV: a byte order mark, semicolons, quotes with line breaks and doubled quotes', async () => {
  const f = await readTable(bytes('\uFEFFIngredients;Batch;Quantity\r\n"Nimesulide 200 mg\r\ntablet";"A ""1""";10\r\nCisapride;B;5\r\n'));
  assert.deepEqual(f.rows.map(r => r.cells), [['Ingredients', 'Batch', 'Quantity'], ['Nimesulide 200 mg\r\ntablet', 'A "1"', '10'], ['Cisapride', 'B', '5']]);
  const [a, b] = run(f);
  assert.equal(a.a.key, 'prohibited'); assert.equal(b.a.key, 'prohibited'); assert.equal(a.line.batch, 'A "1"');
});
test('CSV: an inch mark or a quote that is never closed does not swallow the lines below', async () => {
  const f = await readTable(bytes('Item,Batch\n"Gauze 4" roll,G1\n"Broken,G2\nCisapride 10 mg,G3\n'));
  assert.equal(f.rows.length, 4); assert.equal(f.rows[3].cells[0], 'Cisapride 10 mg');
});
test('text: UTF-16 from Excel, an old Windows code page, sep= line, old Mac line ends', async () => {
  const utf16 = new Uint8Array([0xff, 0xfe, ...Buffer.from('घटक\tबैच\nNimesulide 200 mg tablet\tक1\n', 'utf16le')]);
  assert.equal(run(await readTable(utf16))[0].a.key, 'prohibited');
  assert.equal((await readTable(new Uint8Array([...bytes('Item,Note\nCisapride,caf'), 0xe9, 10]))).rows[1].cells[1], 'café');
  assert.deepEqual((await readTable(bytes('sep=|\nItem|Batch\nCisapride|1\n'))).rows[1].cells, ['Cisapride', '1']);
  assert.equal((await readTable(bytes('Item,Batch\rCisapride,1\rRimonabant,2'))).rows.length, 3);
});
test('a renamed or unusable file is named for what it is', async () => {
  await assert.rejects(readTable(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10, 0, 0])), code('not_table'));
  await assert.rejects(readTable(bytes('%PDF-1.7 something')), code('not_table'));
  await assert.rejects(readTable(new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 1, 2])), code('old_xls'));
  await assert.rejects(readTable(bytes('<html><table><tr><td>Cisapride</td></tr></table></html>')), code('web_table'));
  await assert.rejects(readTable(zip({ 'word/document.xml': '<a/>' })), code('not_table'));
  await assert.rejects(readTable(new Uint8Array([0x50, 0x4b, 3, 4, 9, 9, 9])), code('broken'));
  await assert.rejects(readTable(new Uint8Array()), code('empty'));
  await assert.rejects(readTable(bytes(' \n , \n')), code('empty'));
  assert.equal((await readTable(bytes('Item,Batch\nCisapride,1'))).kind, 'text', 'a CSV named .xlsx is still a CSV');
});
test('text limits: rows, columns, size', async () => {
  await assert.rejects(readTable(bytes('a\n'.repeat(LIMITS.rows + 1))), code('too_many_rows'));
  await assert.rejects(readTable(bytes('a,'.repeat(LIMITS.columns + 2) + 'b\n' + 'a,'.repeat(LIMITS.columns + 2) + 'b')), code('too_many_columns'));
  await assert.rejects(readTable(new Uint8Array(20), { limits: { file: 10 } }), code('too_big'));
});

/* ---------- XLSX ---------- */
test('XLSX: shared and inline text, dates, gaps, percent, numbers and entities', async () => {
  const f = await readTable(book({ Stock: `<row r="1">${t('A1', 'Ingredients')}${t('B1', 'Bill date')}${t('D1', 'Qty')}</row><row r="4"><c r="A4" t="s"><v>0</v></c><c r="B4" s="1"><v>43997</v></c><c r="D4"><v>12</v></c></row>
    <row r="5"><c r="A5" t="s"><v>1</v></c><c r="B5" s="2"><v>43998.5</v></c><c r="D5" s="3"><v>0.05</v></c></row><row r="6"><c r="A6" t="str"><f>A5&amp;"x"</f><v>A &amp; B</v></c><c r="B6" s="4"><v>43999</v></c></row>` },
  { shared: ['<si><r><t>Nime</t></r><r><t xml:space="preserve">sulide 200 mg</t></r><rPh sb="0" eb="1"><t>no</t></rPh></si>', '<si><t>Cisapride</t></si>'] }));
  assert.deepEqual(f.rows, [{ n: 1, cells: ['Ingredients', 'Bill date', '', 'Qty'] }, { n: 4, cells: ['Nimesulide 200 mg', '2020-06-15', '', '12'] }, { n: 5, cells: ['Cisapride', '2020-06-16', '', '5%'] }, { n: 6, cells: ['A & B', '43999'] }]);
  assert.equal(excelDay(42535, true), '2020-06-15');
});
test('XLSX: a merged title, a merged heading over two rows, a stockist merged over lines, prefixed tags', async () => {
  const rows = `<x:row r="1">${t('A1', 'Stock statement').replace(/<(\/?)(\w)/g, '<$1x:$2')}</x:row><x:row r="2">${(t('A2', 'Salt') + t('B2', 'Batch no.') + t('C2', 'Stockist')).replace(/<(\/?)(\w)/g, '<$1x:$2')}</x:row><x:row r="3"/>
    <x:row r="4">${(t('A4', 'Cisapride 10 mg') + t('B4', 'B1') + t('C4', 'Sample A')).replace(/<(\/?)(\w)/g, '<$1x:$2')}</x:row><x:row r="5">${(t('A5', 'Rimonabant 20 mg') + t('B5', 'B2')).replace(/<(\/?)(\w)/g, '<$1x:$2')}</x:row></x:sheetData><x:mergeCells><x:mergeCell ref="A1:C1"/><x:mergeCell ref="C4:C5"/></x:mergeCells><x:sheetData>`;
  const lines = run(await readTable(book({ S: rows }, { x: 'x:' })));
  assert.deepEqual(lines.map(x => [x.line.n, x.line.batch, x.line.supplier, x.a.key]), [[4, 'B1', 'Sample A', 'prohibited'], [5, 'B2', 'Sample A', 'prohibited']]);
});
test('XLSX: empty and hidden sheets are passed over, a named sheet is opened, a file of empty sheets says so', async () => {
  const data = `<row r="1">${t('A1', 'Cisapride')}</row>`, file = book({ Empty: '', Hidden: data, Real: data, Other: `<row r="1">${t('A1', 'Rimonabant')}</row>` }, { state: { Hidden: 'hidden' } });
  const f = await readTable(file);
  assert.equal(f.sheet, 'Real'); assert.deepEqual(f.sheets, ['Empty', 'Real', 'Other']);
  assert.equal((await readTable(file, { sheet: 'Other' })).rows[0].cells[0], 'Rimonabant');
  await assert.rejects(readTable(book({ A: '', B: '<row r="1"><c r="A1"/></row>' })), code('empty'));
});
test('XLSX: a zip bomb stops at the limit, even when the file lies about its size', async () => {
  const parts = Buffer.alloc(80e6, 0x20), bomb = zip({ 'xl/workbook.xml': parts }, { claim: 10 });
  assert.ok(bomb.length < 200000);
  await assert.rejects(readTable(bomb), code('unzipped_too_big'));
});
test('XLSX: one long text repeated in every cell stops at the limit', async () => {
  const row = n => `<row r="${n}">${Array.from({ length: 20 }, (_, i) => `<c r="${String.fromCharCode(65 + i)}${n}" t="s"><v>0</v></c>`).join('')}</row>`;
  await assert.rejects(readTable(book({ S: Array.from({ length: 200 }, (_, i) => row(i + 1)).join('') }, { shared: [`<si><t>${'x'.repeat(30000)}</t></si>`] })), code('unzipped_too_big'));
});
test('XLSX: far cells, too many rows and a cut file', async () => {
  await assert.rejects(readTable(book({ S: `<row r="1">${t('XFD1', 'x')}</row>` })), code('too_many_columns'));
  await assert.rejects(readTable(book({ S: `<row r="1">${t('A1', 'x')}</row>`.repeat(30) }), { limits: { rows: 20 } }), code('too_many_rows'));
  const good = book({ S: `<row r="1">${t('A1', 'x')}</row>` });
  await assert.rejects(readTable(good.slice(0, good.length - 60)), code('broken'));
});

/* ---------- columns and dates ---------- */
test('headings in English and Hindi', () => {
  const want = { 'Salt Composition': 'text', 'Generic Name': 'text', 'Item Name': 'product', Particulars: 'product', 'Batch No.': 'batch', 'B.No': 'batch', 'Bill No': 'bill', 'Invoice Date': 'date', Date: 'date', 'Exp. Date': null, 'Mfg Date': null, MRP: null, Qty: 'qty', 'Closing stock': 'qty',
    'Dosage form': 'form', 'Patient Age': 'age', 'Patient name': null, 'Supplier name': 'supplier', 'Animal or person': 'species', घटक: 'text', 'दवा का नाम': 'product', 'बैच नंबर': 'batch', 'बिल की तारीख': 'date', 'बिल नंबर': 'bill', 'एक्सपायरी तारीख': null, उम्र: 'age' };
  for (const [head, role] of Object.entries(want)) assert.equal(roleOf(head), role, head);
});
test('Hindi headings; मात्रा is the strength when its cells carry a unit, else the quantity', () => {
  assert.deepEqual(guessColumns(readText('दवा\tमात्रा\tबैच\nNimesulide\t200 mg\tक1', { pasted: true }).rows, reads).map, ['product', 'strength', 'batch']);
  assert.deepEqual(guessColumns(readText('दवा\tमात्रा\tबैच\nNimesulide\t20\tक1', { pasted: true }).rows, reads).map, ['product', 'qty', 'batch']);
  assert.equal(paste('घटक\tमात्रा\tरूप\tकिसके लिए\nNimesulide\t200 mg\tगोली\tइंसान')[0].a.key, 'prohibited');
});
test('without headings the page asks, and ingredients cut at commas are put together again', async () => {
  const f = await readTable(bytes('Paracetamol 500 mg,Nimesulide 100 mg\nCaffeine 30 mg,Paracetamol 325 mg\n'));
  const g = guessColumns(f.rows, reads);
  assert.deepEqual(g.map, ['text', 'text']); assert.equal(g.sure, false); assert.equal(g.head, -1);
  assert.equal(run(f)[0].line.parts.length, 2);
});
test('dates', () => {
  for (const s of ['15/06/2020', '15-6-20', '15.06.2020', '2020-06-15', '2020-06-15T10:00', '15 Jun 2020', '15-Jun-20', 'June 15, 2020', '20200615', '43997', '१५/०६/२०२०', '15 जून 2020']) assert.equal(parseDate(s), '2020-06-15', s);
  for (const s of ['', '31/02/2020', '15/15/2020', 'soon', '12', '99999', '5 Foo 2020']) assert.equal(parseDate(s), null, s);
  assert.equal(parseDate('06/15/2020', 'mdy'), '2020-06-15');
  assert.equal(dateOrder(['04/05/2020', '15/05/2020']), 'dmy'); assert.equal(dateOrder(['04/05/2020', '04/15/2020']), 'mdy'); assert.equal(dateOrder(['04/05/2020']), 'unsure');
});

/* ---------- one line ---------- */
test('the diabetes combination: 850 mg, 500 mg, no strength, and a bill of 2020', () => {
  const combo = mg => `glimepiride 2 mg + pioglitazone 15 mg + metformin ${mg} mg tablet`;
  assert.equal(one(combo(850)).group, 'stop');
  assert.notEqual(one(combo(500)).group, 'stop');
  const open = one('glimepiride + pioglitazone + metformin');
  assert.equal(open.group, 'ask'); assert.deepEqual(open.a.lacks, ['glimepiride', 'pioglitazone', 'metformin']);
  const billed = one(`Ingredients\tBill date\n${combo(850)}\t15/06/2020`);
  assert.ok(!isStop(billed.a) && isStop(billed.now) && differs(billed)); assert.equal(billed.group, 'stop', 'a stop today is never hidden behind the bill date');
});
test('an old bill names the order of that day, and the CSV its page and file', () => {
  const [x] = paste('Ingredients\tBill date\nglimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg tablet\t01/05/2016');
  assert.deepEqual([x.a.order.no, x.a.order.date, x.a.since], ['S.O. 807(E)', '2016-03-10', '2016-03-10']);
  const step = registry.entries.find(e => e.id === x.a.id).chain.find(s => s.no === 'S.O. 807(E)');
  assert.deepEqual([x.a.order.page, x.a.order.url], [step.page, step.source_url]);
  assert.deepEqual([x.now.order.no, x.now.order.date], ['S.O. 4472(E)', '2018-09-07']);
});
test('beside the word for the bill day stands the order of that day and its condition, not the order of today', () => {
  const byId = new Map(registry.entries.map(e => [e.id, e])), x = paste(SAMPLE).find(l => l.line.date === '2020-06-15' && !isStop(l.a) && isStop(l.now));
  const then = orderBehind(x.a, byId.get(x.a.id)), now = orderBehind(x.now, byId.get(x.now.id));
  assert.equal(x.a.key, 'restricted'); assert.ok(twoAnswers(x));
  assert.deepEqual([then.no, then.date], ['S.O. 4711(E)', '2018-09-07']); assert.match(then.condition, /Metformin 500 ?mg/); assert.ok(then.page && then.url);
  assert.deepEqual([now.no, now.date, now.condition], ['S.O. 4472(E)', '2018-09-07', '']);
  const same = one('Ingredients\tBill date\nglimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg tablet\t01/05/2016');
  assert.ok(!differs(same) && twoAnswers(same), 'stopped then and now, by two orders: both are named');
  assert.ok(!twoAnswers(one('Ingredients\tBill date\ncisapride 10 mg tablet\t01/05/2020')));
  assert.deepEqual(Object.values(orderBehind({ key: 'unread' }, undefined)), ['', '', '', '', '', '', '']);
});
test('a strength column is shared out; a count that does not fit is asked, never guessed', () => {
  const row = s => one(`Ingredients\tStrength\nGlimepiride + Pioglitazone + Metformin\t${s}`);
  assert.equal(row('2/15/850 mg').group, 'stop'); assert.equal(row('2 mg + 15 mg + 850 mg').group, 'stop');
  assert.equal(row('850 mg').group, 'ask'); assert.equal(row('2/850').group, 'ask');
  assert.equal(one('Ingredients\tStrength (mg)\tForm\tFor\nNimesulide\t200\tTab\tHuman', { unit: 'mg' }).group, 'stop');
});
test('a product name is used only when it is the generic name or carries it in brackets', () => {
  assert.equal(one('Item\tBatch\nNimesulide 200 mg Tab 10x10\t1').group, 'stop');
  assert.equal(one('Item\tBatch\nSample item (Cisapride 10 mg)\t1').group, 'stop');
  assert.equal(one('Item\tBatch\nSample item forte\t1').group, 'unread');
  assert.equal(one('Item\tIngredients\nNimesulide 200 mg\tParacetamol + Unknownium').group, 'unread', 'an unknown ingredient is not skipped by reading the product name');
});
test('several products in one cell are never read as one combination', () => {
  for (const text of ['cefadroxil + probenecid tab; pantoprazole tab; metformin tab', '1. cefadroxil + probenecid tab 2. pantoprazole tab 3. metformin tab', 'cefadroxil + probenecid tablet, pantoprazole tablet, metformin tablet']) {
    const x = one(text);
    assert.equal(x.group, 'stop', text); assert.equal(x.now.order.no, 'S.O. 3082(E)', text); assert.equal(x.line.said.length, 3, text);
  }
  assert.equal(run(readText('Ingredients;Batch\n"cefadroxil + probenecid tab\npantoprazole tab";1\n'))[0].now.order.no, 'S.O. 3082(E)');      // a new line inside the cell
  for (const text of ['azithromycin 500 mg tablet, cefixime 200 mg tablet', 'cetirizine 10 mg tablet / dextromethorphan syrup', 'cetirizine 10 mg tablet; phenylephrine drops', 'amoxicillin 500 mg capsule, serratiopeptidase 10 mg tablet']) {
    const x = one(text);
    assert.equal(x.group, 'ask', text); assert.equal(x.line.note, 'several', text);
  }
  for (const text of ['paracetamol 500 mg, alprazolam 0.5 mg tablet', 'Each tablet contains: Paracetamol 500 mg; Alprazolam 0.5 mg']) assert.equal(one(text).line.note, null, text);
});
test('a product cell that names another medicine than the ingredients is asked, a trade name is not', () => {
  for (const row of ['Nimesulide 200 mg + Paracetamol 325 mg Tablet\tParacetamol 325 mg', 'NIMULID (Nimesulide 200 mg)\tParacetamol 500 mg']) {
    const x = one(`Product\tComposition\n${row}`);
    assert.equal(x.group, 'ask', row); assert.equal(x.line.note, 'cells', row); assert.deepEqual(x.line.said, ['nimesulide'], row);
  }
  for (const row of ['Dolo 650 Tab\tParacetamol 650 mg', 'Iron + Folic Acid Tab\tFerrous ascorbate 100 mg + Folic acid 1.5 mg', 'Vitamin B12 Inj\tMethylcobalamin 1500 mcg', 'Calcium + Vitamin D3 Tab\tCalcium carbonate 1250 mg + Cholecalciferol 250 IU', 'Multivitamin Tab\tVitamin A 5000 IU + Vitamin C 75 mg'])
    assert.equal(one(`Product\tComposition\n${row}`).line.note, null, row);
  assert.equal(paste('Product\tComposition\nNIMULID (Nimesulide 200 mg)\tParacetamol 500 mg', {}, { 2: { text: 'Nimesulide 200 mg tablet' } })[0].now.key, 'prohibited', 'what a person types wins');
});
test('"not for veterinary use" and "non-vet" are for people, "not for human use" for animals', () => {
  const at = (drug, species) => one(`Composition\tForm\tSpecies\n${drug}\t${species}`);
  for (const s of ['Not for veterinary use', 'Non-vet', 'Human (not for animal use)', 'Human']) {
    assert.equal(at('Diclofenac 75 mg\tInjection', s).now.order.no, 'G.S.R. 558(E)', s); assert.equal(at('Diclofenac 75 mg\tInjection', s).line.query.species, 'human', s);
  }
  for (const s of ['Not for human use', 'Veterinary', 'Vet', 'Cattle']) assert.equal(at('Diclofenac 75 mg\tInjection', s).line.query.species, 'animal', s);
  assert.equal(at('Diclofenac 75 mg\tInjection', 'Human, animal').line.query.species, null, 'both: it is asked');
  assert.equal(one('Product\tComposition\tForm\nVet Pharma Ltd\tDiclofenac 75 mg\tInjection').line.query.species, null);
});
test('bill text beside the ingredients is no part of a name', () => {
  for (const text of ['cefadroxil + probenecid tablet 05-2027', 'cefadroxil + probenecid tablet EXP DEC/26', 'cefadroxil-probenecid tablet']) assert.equal(one(text).now.order?.no, 'S.O. 3082(E)', text);
  assert.equal(one('nimesulide 200 mg tablet so 10 strips').now.order.no, 'S.O. 6091(E)');
  assert.equal(one('glucosamine + methylsulfonylmethane + sodium borate + copper sulphate + manganese sulfate + vitamin d3').now.order.no, 'S.O. 3425(E)');
  assert.equal(one('pioglitazone + metformin 10 tablets').group, 'ask', 'a count is no strength');
  assert.equal(one('paracetamol 500 mg tablet SO No. 4512').group, 'none', 'a sales order is no gazette order');
});
test('nothing is answered on part of a line', () => {
  assert.equal(one('Paracetamol (Nimesulide 100 mg)').line.note, 'brackets');
  assert.equal(one('Paracetamol + ' + 'x'.repeat(700)).line.note, 'long');
  assert.equal(one('Ferrous SO 4').group, 'unread', 'not taken for order number S.O. 4');
  assert.equal(run(readText('Ingredients,Batch\nCisapride,1\nParacetamol, Caffeine,2'))[1].line.note, 'shifted');
  assert.equal(paste('Ingredients\tBatch\n\tB7')[0].line.note, 'empty');
});
test('blank lines, repeated headings and totals are left out; other lines never are', () => {
  assert.deepEqual(paste('Item\tQty\nCisapride\t1\n\nItem\tQty\nXyz\t2\nGrand total\t3').map(x => x.line.product), ['Cisapride', 'Xyz']);
});
test('a bill date that cannot be used falls back to today and says so', () => {
  const rows = paste('Ingredients\tBill date\nCisapride\t99/99/2020\nCisapride\t01/01/2030\nCisapride\t01/01/2005');
  assert.deepEqual(rows.map(x => [x.line.date, x.line.dateNote]), [[null, 'bad'], [null, 'future'], ['2005-01-01', null]]);
  assert.ok(isStop(rows[0].a) && isStop(rows[1].a) && !isStop(rows[2].a) && isStop(rows[2].now));
});
test('what a person types or picks wins', () => {
  const text = 'Item\tForm\nSample item forte\tTablet';
  assert.equal(paste(text, {}, { 2: { text: 'nimesulide 200 mg' } })[0].a.key, 'prohibited');
  assert.equal(paste('Diclofenac 50 mg', {}, { 1: { species: 'animal' } })[0].a.key, 'prohibited');
  assert.equal(groupOf(paste('glimepiride + pioglitazone + metformin', {}, { 1: { strength: { glimepiride: '2 mg', pioglitazone: '15 mg', metformin: '850 mg' } } })[0]), 'stop');
});

test('the kind of a form, of an animal and of a test is asked or left to a person, never assumed', () => {
  const row = (names, form, who = 'Human') => one(`Ingredients\tStrength\tForm\tFor\tPatient age\n${names}\t${names.includes('+') ? '100 mg / 325 mg' : ''}\t${form}\t${who}\t${who === 'Human' ? 40 : ''}`);
  const pair = 'Nimesulide + Paracetamol', plain = row(pair, 'Tablet');
  assert.equal(plain.group, 'ask'); assert.deepEqual([plain.a.ask, plain.a.forms], [['form'], ['dispersible tablet']]);
  assert.equal(row(pair, 'Dispersible tablet').group, 'stop'); assert.equal(row(pair, 'Film coated tablet').group, 'outside');
  assert.equal(one(`Item\tIngredients\tStrength\tForm\tPatient age\nSample dispersible tablets\t${pair}\t100 mg / 325 mg\tTablet\t40`).group, 'stop', 'the text says more than the column');
  assert.equal(row('Chloramphenicol', 'Injection', 'Cattle').group, 'stop'); assert.equal(row('Chloramphenicol', 'Injection', 'Dog').group, 'outside');
  assert.deepEqual(row('Chloramphenicol', 'Injection', 'Animal').a.ask, ['species']);
  const kit = one('TB test kit'); assert.equal(kit.group, 'person'); assert.equal(kit.a.decide, 'kind'); assert.match(kit.a.id, /432/); assert.match(kit.a.others.join(), /433/);
  const group = one('Antihistamine + Bronchodilator'); assert.equal(group.group, 'person'); assert.match(group.a.id, /^G\.S\.R\./);
});
test('a strength outside the conditions of a restriction is told', () => {
  const x = one('Ingredients\tStrength\tForm\nGlimepiride + Pioglitazone + Metformin\t4 mg / 15 mg / 500 mg\tTablet');
  assert.equal(x.group, 'cond'); assert.deepEqual(x.a.misses, ['strength']);
});

test('a group of medicines, an age in words and a bare M are read as the check page reads them', () => {
  const groups = { 'Ibuprofen 400mg + Multivitamin': 'person', 'Pain killer + Diazepam 5mg': 'person', 'आयुर्वेदिक दवा + paracetamol': 'person', 'Vitamin B1 + B6 + B12': 'stop', 'Codeine 10mg+CPM4mg syrup 100 ml': 'stop',
    'Nimesulide 50mg/5ml suspension for children below 12 years': 'stop', 'Nimesulide suspension for infants 60 ml': 'stop', 'Nimesulide 100 mg tablet for age above 12 years': 'outside', 'Nimesulide 100 mg tablet': 'ask',
    'rosiglitazone for human & cattle': 'stop', 'chlorpheniramine + phenylephrine for human and cattle': 'cond' };
  for (const [text, group] of Object.entries(groups)) assert.equal(one(text).group, group, text);
  const aged = age => one(`Ingredients\tStrength\tForm\tPatient age\nNimesulide\t100 mg\tTablet\t${age}`).group;
  for (const age of ['45 M', '45M', '45/M', '6M']) assert.equal(aged(age), 'ask', `${age} may be a man of 45`);
  assert.deepEqual(['45 Y', '6 months', '६ माह'].map(aged), ['outside', 'stop', 'stop']);
});

/* ---------- the answers are the engine's answers ---------- */
test('every pinned question that fits on one line gets the answer of check(), or of the question page when check() does not read the line', () => {
  const cases = JSON.parse(readFileSync(new URL('../../data/lookup_cases.json', import.meta.url), 'utf8')).cases.filter(c => typeof c.query === 'string' && c.query.trim());
  let n = 0;
  for (const { query } of cases) {
    const [x, more] = paste(query);
    if (more || x.line.note) continue;                                          // several cells, or a name we do not know: then the line has no answer
    const alone = check(query, registry, TODAY), r = alone.ask.includes('name') ? ask(query, registry, { passages: [], orders: [] }, TODAY).check : alone; n++;
    assert.equal(x.a.key, r.result === 'CONDITIONAL' && !r.ask.length ? 'outside' : answerKey(r), query);
  }
  assert.ok(n > 200);
});
test('the shortened registry gives the same answers as the whole one', () => {
  const part = narrow(registry), pool = [...new Set(registry.entries.flatMap(e => e.ingredients.map(i => i.name)))];
  let seed = 7;
  const pick = () => pool[(seed = (seed * 48271) % 2147483647) % pool.length];
  const sets = [...registry.entries.filter((e, i) => i % 9 === 0 && e.ingredients.length).map(e => e.ingredients.map(i => i.name)), ['tuberculosis test'], ['malaria test'], ['vitamin'], ['antihistamine', 'bronchodilator'],
    ...Array.from({ length: 60 }, (_, i) => Array.from({ length: 1 + i % 4 }, pick))];
  for (const names of sets) for (const on of [TODAY, '2018-10-01', '2005-01-01']) {
    const q = { ingredients: names.map(name => ({ name, strength: '10 mg' })), species: 'human', age: null, form: null, release: null };
    const [a, b] = [registry, part([...new Set(names)]).registry].map(r => { const x = check(q, r, on); return JSON.stringify([answerKey(x), x.since, x.ask, x.mentions, x.matches, x.similar]); });
    assert.equal(b, a, `${names.join(' + ')} on ${on}`);
  }
});
test('a name the page calls unknown is unknown to the engine too', () => {
  for (const text of ['Unknownium 5 mg', 'Sample item forte', 'Paracetamol + Unknownium']) {
    assert.equal(one(text).group, 'unread'); assert.equal(answerKey(check(text, registry, TODAY)), 'unread');
  }
});
test('the sample shows every group and carries the lines it promises', () => {
  const lines = paste(SAMPLE), groups = new Set(lines.map(groupOf));
  assert.ok(lines.length >= 38 && lines.length <= 45);
  for (const g of GROUPS) assert.ok(groups.has(g), g);
  assert.ok(lines.some(x => x.line.date === '2020-06-15' && !isStop(x.a) && isStop(x.now)));
  assert.ok(lines.some(x => x.line.date === '2018-11-20' && isStop(x.a) && !isStop(x.now)));
  assert.ok(lines.every(x => /^Sample/.test(x.line.product)));
});

test('the red sign, the print button and the group hold the same number: what is stopped today', () => {
  const lines = paste(SAMPLE), group = lines.filter(x => groupOf(x) === 'stop');
  assert.equal(stopsNow(lines), 8); assert.equal(group.length, 8, 'the group holds what the red sign counts'); assert.equal(lines.filter(x => groupOf(x) === 'then').length, 1, 'one line of the sample was stopped on its bill date only');
  assert.equal(stopsNow(group), 8, 'nothing outside the group is stopped today');
  const page = readFileSync(new URL('../../work/stock/stock.js', import.meta.url), 'utf8');
  assert.match(page, /\bn = stopsNow\(answers\)/, 'the sign and the words beside it take one number from here');
});

/* ---------- words, CSV, printed sheets ---------- */
test('English and Hindi have the same lines and the same blanks, and no word that clears a medicine', () => {
  assert.deepEqual(Object.keys(WORDS.hi).sort(), Object.keys(WORDS.en).sort());
  for (const [k, en] of Object.entries(WORDS.en)) assert.deepEqual((WORDS.hi[k].match(/\{\w+\}/g) ?? []).sort(), (en.match(/\{\w+\}/g) ?? []).sort(), k);
  assert.doesNotMatch(Object.values(WORDS.en).join(' '), /\b(?:safe|allowed|approved|first ever|AI-powered|seamless)\b|!/i);
  assert.doesNotMatch(Object.values(WORDS.hi).join(' '), /सुरक्षित|अनुमति|स्वीकृत|!/);
});
test('CSV cells cannot run as formulas', () => {
  for (const s of ['=1+1', '+1', '-1', '@x', '\tx', '\rx']) assert.ok(csvCell(s).replace(/^"/, '').startsWith("'"), JSON.stringify(s));
  assert.equal(csvCell('a "b", c'), '"a ""b"", c"'); assert.equal(csvCell('a\t=1+1'), '"a\t=1+1"', 'a tab inside may not start a new cell'); assert.equal(csvCell(null), ''); assert.equal(csvCell('Nimesulide 200 mg'), 'Nimesulide 200 mg');
  assert.ok(csv([['a', '=b']]).startsWith('\uFEFFa,\'=b\r\n'));
});
test('the printed sheets escape what came from the file and hold only lines stopped today', () => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const rows = paste('Ingredients\tBatch\tSupplier\nCisapride\t<img src=x>\tA<b>\nRimonabant\tR1\tB').map(x => ({ ...x, names: x.line.shown, about: '' }));
  const h = { t: (k, v = {}) => WORDS.en[k].replace(/\{(\w+)\}/g, (_, x) => v[x] ?? ''), esc, day: d => d, entry: id => registry.entries.find(e => e.id === id), word: k => k, lang: 'en', today: TODAY, covers: registry.covers_until, sample: false, part: null };
  const stop = stopSheet(rows, h), back = returnNote(rows, h);
  assert.doesNotMatch(stop + back, /<img|<b>\W*<\/dd>/); assert.equal(back.match(/<article/g).length, 2, 'one note for each stockist');
  assert.match(back, /blockquote lang="en">Cisapride/);
});
