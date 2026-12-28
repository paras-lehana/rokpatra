# AGENTS.md: RokPatra

## Scope
A dated, cited registry of drug bans, restrictions, suspensions and reversals in India, read from Gazette of India pages with Patram 1.5, checked field by field, and carried on a phone that works offline. Entry for the Patram Innovision Hackathon 2026, Track 3 (zero silent errors).

## Architecture
Page images -> `rokpatra/prompts.py` (two readings) -> Patram on a GPU (`kaggle/run_patram.py`) -> `cache/*.jsonl` -> `parse.py`, `normalise.py`, `gate.py` with `copied.py` (accept, review, abstain) -> `registry/events.jsonl` -> `events.py` (status on a date) -> `registry/registry.json` -> `app/` (static, offline).
`evaluate.py` replays the cache. It needs no GPU and no network.

## Critical project rules
1. A field is accepted, sent to a person, or left unanswered. Never fill a gap silently.
2. The app never says "safe", "allowed" or "approved". Not found means "no ban found in the orders we have read, up to <date>".
3. Match on every ingredient. A near match is shown as "similar, not the same".
4. The key of an order is number plus date. Numbers repeat across years (S.O. 4595(E) is one order in 2018 and another in 2026).
5. Series decides the gazette sub-section (G.S.R. in (i), S.O. in (ii)); it does not decide whether an order bans or lifts.
6. Labels never come from Patram. Thresholds come from dev documents only. Freeze with `scripts/freeze.py` before a test run.
7. Say "AI readers" for AI labels. "Checked by a person" only when a person did it.
8. `docs/` is private and ignored by git. No secrets, private data or media files in git.
9. Do not start a product name with Patram, Param, BharatGen, Shrutam or Sooktam (their licence page).

## Browser Test Cases
Run at 390x844 and 1366x768.
1. Search "nimesulide", choose tablet 200 mg, adult -> prohibited, S.O. 6091(E), 29 December 2025, with the page image.
2. Search "nimesulide" with no strength -> asks for strength, form and age; gives no verdict.
3. Search "nimesulide", child of 8 -> prohibited, G.S.R. 82(E), 10 February 2011.
4. Search glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg -> prohibited, chain shows 2018, quashed 2019, restored 9 January 2026, and "Supreme Court petition pending when last reported". The same three names without strengths -> asks for the strength. With metformin 500 mg -> restricted, S.O. 4711(E) of 7 September 2018 with its condition, never "allowed".
5. Search paracetamol + caffeine + phenylephrine + chlorpheniramine -> shows S.O. 697(E) lifted S.O. 4616(E), plus the 2026 warning for children under four.
6. Search one ingredient different from a listed combination -> "similar, not the same", with the difference named.
7. Search "paracetamol" -> not found wording with the date, never "safe".
8. Turn the network off and reload -> tests 1 to 7 still work.
9. Switch to Hindi -> every label on the answer card is in Hindi.
10. At 390 px type "nim" -> the letters in the box and in the list are dark on white. (They were once white on white and no test saw it; `browser.cjs colour` measures it now.)
11. Microphone, say "nimesulide 200 milligram and paracetamol" -> the whole sentence is shown, each heard name is its own question with "None of these", nothing is chosen beforehand, words that are no medicine are listed, and nothing goes on the strip before a tap. Another language can be chosen.
12. Pack code, paste `Generic Name: Nimesulide Tablets IP 200 mg` with a batch and a link -> a proposal to compare with the pack; after the tap the normal answer. Only a link -> its host as plain text, never opened. The scan button is there only where the browser can read codes.
13. Answer of test 1, "Add to watch list" -> the first screen stays quiet. Set `looked` in `rp-watch` to an older day and reload -> the first screen says how many changes, "Show" lists them, "Mark as seen" makes it quiet again.
14. The app on a plain host or in the Android app -> no "Read a gazette page" button, no links to rooms, nothing about Shrutam-2; `#/read` says that no page reader is here. From `python -m server` -> the button is there, says whether the server reads or only replays, and shows accepted, sent to a person and unanswered beside the page.
15. Read aloud with no voice for the language -> a line under the button says so. Never silence, never half a message.
16. Text at 200% at 390 px and 320 px -> the word of the result is in one piece, in English and Hindi.
17. Type "nimesulide syrup 50 mg" -> the strip shows the name and "Syrup or liquid". Remove the name, type another -> the form is gone too. Every answer shows the form it was asked for, next to the names.
18. With a name on the strip type only "200 mg" and press Check -> a line under the box, no answer. Type ".5 mg" after a name -> 0.5 mg, never 5 mg.
19. A list of 32 ingredients -> all 32 are checked and shown. A list of more than 4,000 letters -> "too long", nothing is checked.
20. "oseltamivir" (order lifted, another one in force) -> "Other orders" is open, not folded away.

## Required validation
- `python -m pytest -q` and `node --test "tests/app/*.test.mjs"` (Node 24 does not take the bare folder)
- `python evaluate.py` finishes with matching hashes
- Browser tests above, with screenshots looked at

## Known operational notes
- CDSCO links return a one-line page with an iframe; `scripts/fetch_gazettes.py` follows it.
- CDSCO's index sometimes prints the gazette issue number instead of the notification number.
- Always render pages. Some stored images are flipped inside the PDF.
- The English text layer of recent gazettes is clean; the Hindi one uses old fonts and is unreadable. 2002 to 2011 files are mostly pictures.
