// The Registry room: what is written about the items that wait, and where each of them is settled.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { ours } from '../../app/history.js';
import { S } from '../../work/registry/strings.js';

const read = path => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8');
const { waiting } = JSON.parse(read('work/registry/room.json'));

test('the page says that its waiting list and the review desk are two lists, and where each is settled', () => {
  const page = read('work/registry/index.html');
  assert.ok(page.includes(S.en.twoLists), 'the note stands in the page itself, so it is there before the script runs');
  assert.ok(page.indexOf('data-t="twoLists"') < page.indexOf('id="waitlist"'), 'and above the list');
  assert.match(S.en.twoLists, /two different things.+settled when.+registry\. The desk holds pages that Patram read.+a person answers there/);
  assert.match(S.hi.twoLists, /दो अलग चीज़ें.+रजिस्टर में जोड़.+समीक्षा में वे पन्ने.+कोई व्यक्ति/);
  for (const s of [S.en.twoLists, S.hi.twoLists]) assert.doesNotMatch(s, /\d/, 'no count that the next build of the data would make wrong');
});

test('every link to the review desk says that the desk is in English', () => {
  assert.match(S.en.toDesk, /in English/); assert.match(S.hi.toDesk, /अंग्रेज़ी/);
  assert.match(read('work/registry/index.html'), /id="desk"[^>]*hreflang="en"/);
  const shell = read('ui/shell.js');
  assert.match(shell, /समीक्षा \(अंग्रेज़ी\)/); assert.match(shell, /In English only\./); assert.match(shell, /सिर्फ़ अंग्रेज़ी में है/);
});

test('no waiting row sends a reader to the desk, which holds other pages', () => {
  const code = read('work/registry/registry.js');
  assert.doesNotMatch(code, /desk\//);
  assert.ok(waiting.length && waiting.every(w => w.id || /^https:\/\//.test(w.url ?? '')), 'each row has an order or a source to open instead');
});

test('a Hindi page gives the reason of every waiting item in Hindi', () => {
  const said = waiting.filter(w => w.kind === 'unsettled' || (w.kind === 'second' && w.how === 'court'));
  assert.ok(said.length > 10);
  for (const w of said) assert.equal(ours(w.why, 'hi', 'open').lang, 'hi', w.why);
});
