// Reads the file and checks the lines away from the screen, so the page stays smooth. The page stops the work by ending this worker.
import { readTable, readText, LIMITS } from '../lib/table_file.js';
import { answerer, dateOrder, guessColumns, reader, readLine } from './lines.js';

let registry;
self.onmessage = async ({ data }) => {
  try {
    if (data.registry) registry = data.registry;
    if (data.type === 'read') await read(data);
    if (data.type === 'check') await run(data);
  } catch (e) {
    self.postMessage({ type: 'error', code: e?.code ?? 'broken' });
  }
};

async function read({ file, text, sheet }) {
  if (file?.size > LIMITS.file) throw Object.assign(new Error(), { code: 'too_big' });
  const table = file ? await readTable(new Uint8Array(await file.arrayBuffer()), { sheet }) : readText(text, { pasted: true });
  const guess = guessColumns(table.rows, reader(registry)), dates = guess.map.indexOf('date');
  const order = dates < 0 ? 'dmy' : dateOrder(table.rows.slice(guess.head + 1).map(r => r.cells[dates]));
  self.postMessage({ type: 'table', table, guess, order });
}

async function run({ rows, layout, opts, today, from }) {
  const { answers, ctx } = answerer(registry, today), sent = new Map();
  let lines = [], fresh = [], last = performance.now();
  const index = a => { if (!sent.has(a)) { sent.set(a, sent.size); fresh.push(a); } return sent.get(a); };
  for (let i = from; i < rows.length; i++) {
    const line = readLine(rows[i], layout, opts, ctx), { a, now } = answers(line);
    lines.push([line, index(a), index(now)]);
    if (performance.now() - last < 80 && i < rows.length - 1) continue;
    self.postMessage({ type: 'lines', lines, fresh, done: i + 1 });            // an answer that many lines share is sent once
    lines = []; fresh = []; last = performance.now();
  }
  self.postMessage({ type: 'done' });
}
