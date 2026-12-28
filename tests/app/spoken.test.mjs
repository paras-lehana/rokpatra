// node --test "tests/app/*.test.mjs"   The same cases as tests/test_spoken.py, run on the phone's copy of the code.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { findNames, soundForm } from '../../app/spoken.js';

const read = path => readFileSync(new URL('../../' + path, import.meta.url), 'utf8');
const aliases = JSON.parse(read('data/aliases.json'));
const { cases } = JSON.parse(read('data/spoken_cases.json'));
const ingredients = list => list.flatMap(x => x.ingredients.map(i => i.name));
const names = [...new Set([...Object.values(aliases),
  ...read('data/gold.jsonl').trim().split('\n').flatMap(line => ingredients(JSON.parse(line).fields.drugs)),
  ...(existsSync(new URL('../../registry/registry.json', import.meta.url)) ? ingredients(JSON.parse(read('registry/registry.json')).entries) : [])])].sort();

/** One list of names for each part of the sentence that was heard as a medicine, best name first. */
function heard(text) {
  const groups = [];
  let last;
  for (const hit of findNames(text, names, aliases)) {
    if (hit.heard !== last) groups.push([]);
    groups.at(-1).push(hit.name);
    last = hit.heard;
  }
  return groups;
}

for (const { id, text, names: want } of cases.filter(c => !c.held_out)) {
  test(`${id} ${text}`, () => {
    const got = heard(text);
    assert.deepEqual(got.map(g => g[0]), want.map(w => w[0]));
    want.forEach((w, i) => assert.ok(w.every(name => got[i].includes(name)), `${w} not all in ${got[i]}`));
  });
}

test('held-out cases: no medicine that nobody said', () => {
  for (const { id, text, names: want } of cases.filter(c => c.held_out)) {
    for (const [first] of heard(text)) assert.ok(want.some(w => w[0] === first), `${id}: ${first}`);
  }
});

test('questions of the voice test', () => {
  const { _about, ...languages } = JSON.parse(read('data/voice_questions.json'));
  for (const [text, want] of Object.values(languages).flat()) {
    assert.deepEqual(heard(text).map(g => g[0]), want, text);
  }
});

test('the fixed sentences of the app hold no medicine', () => {
  const { _about, ...languages } = JSON.parse(read('data/voice_lines.json'));
  for (const line of Object.values(languages).flatMap(l => Object.values(l))) assert.deepEqual(heard(String(line)), [], line);
});

test('everyday words are not medicines', () => {
  for (const text of ['my routine check', 'मेरी रूटीन जाँच', 'mental health', '28 dec', 'coding class', 'कफन', 'लंदन', '', '...', '\u200d']) {
    assert.deepEqual(heard(text), [], text);
  }
});

test('one sound form for all scripts', () => {
  assert.equal(soundForm('nimesulide'), 'nimesulid');
  for (const word of ['निमेसुलाइड', 'নিমেসুলাইড', 'નિમેસુલાઇડ', 'ਨਿਮੇਸੁਲਾਈਡ', 'ନିମେସୁଲାଇଡ']) assert.equal(soundForm(word), 'nimesulaid');
});
