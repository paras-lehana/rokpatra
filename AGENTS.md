# AGENTS.md: RokPatra

## Scope
A dated, cited registry of drug bans, restrictions, suspensions and reversals in India, read from Gazette of India pages by plain code and, for old scans, by an AI reader that is not Patram, and carried on a phone that works offline. Patram 1.5 reads scanned pages in the evaluation and in `read_page.py`, and every field of its reading is checked. Entry for the Patram Innovision Hackathon 2026, Track 3 (zero silent errors).

## Architecture
Page images -> `rokpatra/prompts.py` (two readings) -> Patram on a GPU (`kaggle/run_patram.py`) -> `cache/*.jsonl` -> `parse.py`, `normalise.py`, `gate.py` with `copied.py` (accept, review, abstain) -> the review desk and the evaluation.
The registry has its own path: `scripts/build_registry.py` (PDF text, the AI reader's rows, CDSCO's lists, court decisions) -> `registry/events.jsonl` -> `events.py` (status on a date) -> `registry/registry.json` -> `app/` (static, offline).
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
5. Search paracetamol + caffeine + phenylephrine + chlorpheniramine, with no age and then for an adult -> "Restricted" by S.O. 4595(E) both times: its label rule holds for every pack. The older S.O. 4616(E), lifted by S.O. 697(E), stands below under the other orders.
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
17. Nimesulide 100 mg + paracetamol 325 mg, tablet -> asks if the tablet is dispersible. Dispersible -> prohibited, S.O. 2394(E). Not dispersible -> no stop; the card shows the form that order names and says that what was entered is not named there.
18. Glimepiride 4 mg + pioglitazone 15 mg + metformin 500 mg -> restricted, S.O. 4711(E), "the one you entered is not among them", and the 2018 orders that name other strengths only.
19. Order number "S.O. 815(E)" -> what the 2016 order did, 1 December 2016, 15 December 2017, then S.O. 4711(E). A 2016 number is never "not found".
20. "vitamin + antacid" -> the name of a group: asks for the names on the pack, no verdict.
21. Chloramphenicol, for an animal -> asks if the animal gives food. Yes -> prohibited, S.O. 1158(E).
22. "TB test kit" -> both G.S.R. 432(E) (section 26A) and G.S.R. 433(E) (import only), and a person has to decide.
23. A copy made by `scripts/build_web.py`, on a host that knows nothing of the project -> every page opens in English and Hindi with no 404 line and no error in the console.
24. Stock room, sample list -> the number in the red sign, on the print button and of rows on the printed stop-sale sheet and in the group "Stop sale" is the same (8). One line that was stopped on its bill day only has its own group, "Stopped on the bill date".
25. Poster -> "This sheet shows the {n} newest orders.", no total. "For children" and the question "which orders are for children" name the same orders.
26. Answer card in Hindi -> every step of the history is a Hindi sentence, order and case numbers as printed.
27. Ask room: "glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg on 1 May 2016" -> starts with "On 1 May 2016:" and names S.O. 807(E); the last column is headed with that day, not "Today". The same as a text message. With "mfg 05/2016 exp 04/2018" in it instead -> today's answer: dates printed on a pack are not the day that is asked about.
28. Ask room: "nimesulide 100 mg + paracetamol 325 mg tablet for adult", then "Give the details in Check" -> the strip already shows the form and "adult", and only dispersible or not is asked.
29. Orders room, type "nimesulide 200 mg" -> the answer of the lookup stands above the list ("Depends", what it depends on), then "Orders this answer names" with S.O. 6091(E). Type "nimesulyde" -> "Name not known" and a button "Use Nimesulide" that fills the search box. Never "Not found" for a medicine the lookup knows. "6091", "2018" and "delhi high court" stay plain searches of the list.
30. Orders room, 31 January 2020, "glimepiride 2 mg + pioglitazone 15 mg + metformin 1000 mg" -> "Restricted" for that day, S.O. 4711(E) with its condition, and "Today: Prohibited" below.
31. Stock room, sample list, line 5 (bill of 15 June 2020) -> S.O. 4711(E) and its condition beside "On 15 Jun 2020", S.O. 4472(E) beside "Today". The CSV has both orders and the condition in the same row.
32. A phone set to Hindi, nothing chosen yet -> the front page, the app and every room open in Hindi. Tap "English" once -> every page is in English from then on, also after a reload. A phone set to any other language starts in English.
33. Registry room -> above the list of what waits a note says that this list and the review desk are two different things and where each is settled. The desk button says "in English". No row of the list leads to the desk. In Hindi every reason is a Hindi sentence.
34. Front page at 320, 390 and 1440 px in both languages -> no sideways scrolling, both readings in the table can be read, and nothing that works carries "Being built".

## Required validation
- `python -m pytest -q` and `node --test "tests/app/*.test.mjs"` (Node 24 does not take the bare folder)
- `python evaluate.py` finishes with matching hashes
- Browser tests above, with screenshots looked at

## Known operational notes
- After a registry change, in this order: `scripts/build_registry.py --check`, the same without `--check`, `node app/build.mjs`, `scripts/build_passages.py`, `work/orders/make_sources.py`, `scripts/compare_witness.py`, `scripts/build_facts.py`. The builder writes nothing while one of its own checks fails.
- `data/manifest_new.csv` lists the files in `data/gazettes/new/` that the registry uses. `fetch_gazettes.py` rewrites `manifest.csv`, so a file the watcher found does not belong there.
- S.O. 4489(E) of 7 September 2018 was corrected on 25 September 2018 (chloramphenicol to clotrimazole). It has two entries, and the answer for each day is written down in `swapped()` in `scripts/build_registry.py`. A correction is never carried back to the first day of the order.
- An order that a court stayed before its first day does not end the stay on that day (`held_back()` in `rokpatra/events.py`; oxytocin, G.S.R. 411(E)).
- The printed text sometimes names a form, strength, age, use or animal that the fields built from it do not carry. Those rows are in `data/field_fixes.json` (`was` and `now` for each field, the printed words, the file and page); the builder stops if `was` no longer matches. Add a row only after reading the page image.
- `read_by` in `registry/events.jsonl` says who read a line: `text-layer` (code, from the PDF text), `cdsco-list` (we hold no page of the order), `ai-reader` (an AI reader, from the page picture; compared with CDSCO's list), `patram`, `patram-pending`, `court-record`. A new value needs its label in `app/strings.js`, `server/state.py`, `work/orders/words.js`, `work/registry/strings.js` and `scripts/build_facts.py`.
- The date of an order is the day printed on the order, not the day of the gazette issue. When the two differ, the source title names the day of the issue (`ISSUED` for single orders, the titles in `BATCHES` for whole issues, both in `scripts/build_registry.py`), or a line on the entry does (S.O. 4595(E) of 2026, G.S.R. 510(E) of 2005). An order that starts later carries `effective`, and its step ends with "printed on <day>".
- CDSCO's list of 2018, rows 1 to 78, is not always right: rows 39 to 42 belong to G.S.R. 69(E) of 1991, row 54 is of 1999, row 78 of 25 July 2005, start days and "for human use" are missing. The tables above `old_rows()` in `scripts/build_registry.py` hold what the pages print; `listed_as` in the event keeps the number and day of the list. The build compares our words with the text under the page where there is one.
- Rows 26, 44, 45, 54, 61 of that list and S.O. 2394(E) to 2407(E) of 2023 still rest on lists only. Gazette footnotes name amending orders that nobody here has read, among them G.S.R. 700(E) of 1988, 111(E) and 848(E) of 1994, 590(E) and 704(E) of 1999, 648(E) and 732(E) of 2002.
- A court step taken from a news report has `source_kind` `secondary` and waits in review, and the source beside it names the paper. A step about what may still be sold also says "as news reports say" in its own words.
- `rokpatra/lookup.py` and `app/engine.js` answer the same. Every changed rule needs a case in `data/lookup_cases.json`; `tests/app/parity.test.mjs` compares them. The words for one step of an order's history are in `app/steps.js`, used by the app, the site and `work/`.
- A pack that the user calls a "kit" gets a question about the form, never "no", when the order names other forms (S.O. 4513(E)). Words about the pack ("multi dose vial", "single unit dose pack") are not drug names.
- A question about a past day never says "today", and never "No ban found in the orders we have read" when a later order may cover the product: `came_later` in the answer names it. An order that was made but had not started yet says so (G.S.R. 411(E), July 2018).
- An answer to an order number says what the drug name leaves out: import only, animals that give food, a kit, an age. `limits_of()` in `rokpatra/lookup.py` and `limitsOf()` in `app/engine.js` hold this rule for the app, the question page, the messages, the API and the MCP server.
- Order numbers are also read as the Hindi half prints them (सा.का.नि. and का.आ.).
- The days on which the Delhi High Court set aside S.O. 4429(E), 4479(E) and 4379(E) come from page 33 of CDSCO's list of 22 November 2021. The three have different days.
- `kaggle/run_voice_names.py` tests Shrutam-2 on spoken medicine names with computer speech; `scripts/score_voice_names.py` counts through `app/heard.js`. List and measure were fixed before the first result. The numbers say nothing about real voices.
- The counts in `README.md` between `<!-- n:... -->` marks come from `ui/facts.json`. Change them there after every registry change.
- `node tests/app/browser.cjs kinds` runs browser tests 17 to 22, `rooms` 23 to 28 and `front` 29 to 34 (`PLAYWRIGHT` names the module folder, `PYTHON` the interpreter; `rooms` and `front` build the copy themselves).
- The language of a first visit is one rule in four places: `lang()` in `ui/shell.js`, `site/boot.js`, `app/boot.js` and `app/app.js`. `tests/app/language.test.mjs` runs the same cases through all four. The Android app carries a copy of `app/`, so it has the rule after its next build.
- "What is waiting" in the registry room comes from the registry (`scripts/build_facts.py`); the questions of the review desk come from pages Patram read in the tests. Eleven orders are in both; an answer at the desk does not change the registry.
- For a past day the answer names the order that stood on that day: `order_then()` in `rokpatra/lookup.py`, `orderThen()` in `app/engine.js`. Search, messages, orders room and stock room use these two and no copy of their own.
- A day in a question or a text message is found by `asked_day()` in `rokpatra/search.py` and `askedDay()` in `work/lib/ask.js`; it wins over the `on` that was set, the answer says it first and returns it as `on`. A day from the last order day on gets today's answer. A number before a unit ("2000 iu") is no year.
- Hindi for a condition stands in `PRINTED` (`app/strings.js`) and, for conditions of orders that restrict, again in `CONDITION_HI` (`rokpatra/search.py`); `tests/test_search.py` compares the two. A legal text without Hindi stays as printed, and the answer says that it is one.
- Only prohibited and suspended combinations count as "stopped combinations"; a restricted one may still be sold on its conditions.
- "About children" is one rule: `for_children()` in `rokpatra/lookup.py`, `forChildren()` in `app/engine.js` (an age limit, or a word for children in the printed line).
- The Hindi of every step and open question in a history is in `app/history.js`; `tests/app/orders.test.mjs` fails when the data holds a sentence without a Hindi form.
- CDSCO's list of 22 November 2021, page 33, note 4 names a Supreme Court order of 14 February 2019 for four combinations. We do not hold that order and the page does not say what it ordered, so S.O. 4411(E), 4532(E), 4687(E) and 4689(E) are "not settled" from that day. Change this only with the order itself.
- A list sent to `/api/v1/bulk` gets close spellings for its first 2,000 unknown names (`MAX_SPELLED` in `rokpatra/bulk.py`); later lines say so and carry `not_spelled`. The stock room looks up close names for 3 names of a line and says so when there are more.
- `buildIndex()` gives `known` (every name we can say something about, words for groups too) and `listed` (names in the orders). Only `listed` names can change, so the watch lists and the pack code reader use those.
- Free text (`rokpatra/search.py`, `work/lib/ask.js`): every word beside a medicine is understood, named back ("We do not know the name ...") or on the list of ordinary words. A word joined with "+" or carrying an amount is never ordinary. The two word lists must stay the same; `tests/app/ways.test.mjs` compares them and writes every stopped product in many ways, in both languages.
- The words an order prints around its drugs ("any preparation containing the drug X", "X and its formulations", "3 tablets of A + B & 2 tablets of C") are read in one place: `order_words()` in `rokpatra/lookup.py`, `orderWords()` in `app/engine.js`. Every door goes through it. It never takes out a drug, an amount, a limit, an age, a form or an animal. "A or B", "A and formulations containing B" and "with any other drug" stay unread there, because reading them as "+" would name a ban for a product that has only one of the two. "Calcium carbonate eq. to calcium" stays as typed: an element is not its salt.
- A word that takes a product out of an order never puts it in. A form behind or before a "not" ("no parenteral", "tablet, not SR", "combipack ke bina", "not oral or injectable") is dropped there, so the form is asked (`_NO_FORM`, `NO_FORM`). "Not for cow" and "other than for animals" leave the species open. In free text a drug behind "without", "not containing" or "bina" is not in the product and is said back ("without X").
- "By any route" is the oral form only when an order about exactly these drugs names that form (`by_mouth()`, `byMouth()`). "Its salts" and "liquid oral" in the middle of a list stay unread, so a list of medicines is never one product.
- `order_words()` runs once on a line (`plain` in `parse_query()` for words that `read()` has already cleaned). Its patterns see `\s` alike in both languages because `_SPACES` / `SPACES` comes first; a new sign goes there. Other dashes than the keyboard's are read only inside the names that need them (`_DASH` / `DASH`): "zinc–carnosine" is two words to some rules.
- A question that names no medicine is read again without `order_words()`, so "which parenterals are banned" names the word back. The full list is never the answer to a narrower question.
- Flavours that an order prints ("Flavored with A, B") make no other product for that order only (S.O. 3299(E)): its five oils, in a line with alcohol. Every other flavour in brackets is left out of the check. Benzyl or cetyl alcohol and "alcohol free" are not that alcohol: beside them the flavour stays unread and the line is asked.
- Counted packs ("3 tablets of A + B & 2 tablets of C") and products with a form word each are one product only when they are exactly the kit of one order: the word kit, combi pack or combipack stands there, or the counts are the printed ones, or each name has the printed form and nothing else beside it, no strength either (`read_query()` in `rokpatra/lookup.py`, `kit` in `read_words()`). "1 tablet of A + 1 tablet of B" is one product and keeps its form. Any other list of packs is asked one at a time, never "no ban found": also behind a bar "/", and also "kit of A + B and C + D" (`packs_in_kit()`, `packsInKit()`).
- `tests/test_printed.py` and `tests/app/printed.test.mjs` type the printed words of every entry: each `exact` entry must name itself, and the floors for the other kinds only go up.
- A line that names several products is never joined into one: the answer names the stopped one and asks for the others one at a time. Expiry, making and printing dates, bill and batch numbers, prices and pack counts are not a day asked about and not a strength. A day that cannot be read is named back; today's answer never takes its place.
- An order number asked with a day is answered for that day. Overdose words give the hospital sentence before anything else.
- Some cases in `data/ask_cases.json` hold counts of the present registry (757, 344, 423, 449, 366, 350): update them when the registry changes.
- The registry writes units in one word (`spunits`). `unitName()` in `app/engine.js` and `unit_name()` in `rokpatra/drugs.py` print them; a printed amount must be one that the lookup reads again.
- Section 10A orders stop import only. They are `class` entries with "import only" in the first line and "Import only, under section 10A." as the condition. A screen never says "covers a whole class of medicines" about them: `s_importOnly` in `app/strings.js` and `import_only` in the question page and the messages give the printed words instead.
- CDSCO links return a one-line page with an iframe; `scripts/fetch_gazettes.py` follows it.
- CDSCO's index sometimes prints the gazette issue number instead of the notification number.
- Always render pages. Some stored images are flipped inside the PDF.
- The English text layer of recent gazettes is clean; the Hindi one uses old fonts and is unreadable. 2002 to 2011 files are mostly pictures.
