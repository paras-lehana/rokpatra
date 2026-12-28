# RokPatra

**Is this medicine banned? See the order, the date and the page.**

India stops medicines by printed order in the Gazette. Later orders and courts change them. RokPatra keeps the dated record of those
orders. [Patram 1.5](https://huggingface.co/bharatgenai/Patram1.5-7B) reads the printed page, twice, in two different ways. Plain code
compares the two readings, and what does not agree goes to a person. A family, a chemist or an inspector can then ask about any medicine
and any day, on a phone with no network, in Hindi or English.

Patram Innovision Hackathon 2026, **Track 3: zero silent errors.**

**[Try it](https://paras-lehana.github.io/rokpatra/)** · [Film, 3:00](https://paras-lehana.github.io/rokpatra/video/) · [Write-up, 2 pages](https://paras-lehana.github.io/rokpatra/write-up.pdf) · [Slides](https://paras-lehana.github.io/rokpatra/slides.pdf) · Results again: `python evaluate.py`

| | |
|---|---|
| ![The phone app answering in Hindi](site/media/phone-hi.webp) | ![A shop poster in Hindi](site/media/poster-hi.webp) |

> RokPatra is an independent project, not a government website and not medical advice. No screen says that a medicine is "safe" or "allowed". (In the API, `allowed_again` means that a later order or a court lifted the ban, not that the medicine is approved.)
> When it finds nothing it says "no ban found in the orders we have read, up to" and the date.

## Why the page has to be read as a picture

This is entry 33 of G.S.R. 69(E), 11 February 1991, in the official PDF:

| The page prints | The hidden text, which a search box sees |
|---|---|
| Ethambutol | `Tithambutol` |
| INH | `1NJI` |
| 800 mg | `SOD mg` |

Search that official PDF for ethambutol and you find nothing. Of 46 CDSCO gazettes dated 2002 to 2011 on its gazette page, 37 have no
searchable text at all. Recent gazettes are different: their English text is clean, and our plain rules on that text make fewer mistakes than
one reading by Patram. They still got 22 of 208 answers wrong in our test without any warning, all of them drug names or conditions.

## Why one reading is not enough

S.O. 6091(E) of December 2025 bans nimesulide **above** 100 mg. In our final test Patram's first reading gave "Nimesulide 100 mg". It was 76% sure,
more than the threshold asks for. The second reading copied "above 100 mg". The two did not agree, so the field went to a person. A shop that trusted
one reading would have the wrong strength.

A mistake can also be something that is missing. In one of our first three tries, in the Playground, Patram read the drug name on a 2009 page correctly, and all 29 orders in the footnote. It left out
G.S.R. 578(E), the order being changed, and nothing in its answer said so
([`data/playground_first_tests.json`](data/playground_first_tests.json)). That try used another prompt than the one we use now, and with ours
the saved answers for this page do give the number. An answer that leaves something out and does not say so is the error this project is built to catch.

```
page image ──► Patram, reading A: fills eight fields ─────────────► code compares ──► accept
           └─► Patram, reading B: copies key parts ─► plain rules ─┘   field by field ├► review   (a person decides at the desk)
                                                                                    └► abstain  (the page does not let us answer)
```

The eight fields are the notification number, order date, publication date, section of the law, action, drugs, conditions, and the order it
acts on. Two readings by one model can share a mistake, so the code also holds each answer against the words that reading B copied: a word that
limits the order but is missing from the conditions, a strength that belongs to no ingredient, a gap in a numbered list, a weekday that does
not fit the date. It looks at how sure the model was of each token of reading A, at the format of numbers and dates,
and at the number and date on the Hindi half of the page. Where Tesseract is installed, as in the test, ordinary OCR looks at the same pages too.
It never gives an answer. It holds one back: a number that OCR does not show, or an earlier order, a draft or a date line that the readings left out. No model judges another model. The rules are in [`rokpatra/gate.py`](rokpatra/gate.py) and
[`rokpatra/copied.py`](rokpatra/copied.py).

## Results

<!-- results:start -->
On 40 test documents with 320 fields, RokPatra accepted 209 fields, 3 of them wrong, and sent the other 111 to a person or left them empty. That is 0.9 silent errors per 100 fields (95% interval 0.0 to 2.1, resampled by PDF file).

| Reader | Accepted | Right among accepted | Silent errors per 100 fields (count) | To a person or left empty |
|---|---:|---:|---:|---:|
| The PDF's own text | 224 of 320 | 89.7% | 7.2 (23) | 96 |
| Tesseract, ordinary OCR | 320 of 320 | 80.0% | 20.0 (64) | 0 |
| Patram, everything accepted | 320 of 320 | 81.2% | 18.8 (60) | 0 |
| Patram, blanks left out | 281 of 320 | 79.7% | 17.8 (57) | 39 |
| **RokPatra: two readings and code** | 209 of 320 | 98.6% | 0.9 (3) | 111 |

- Real scans: 66 of 112 fields accepted, 1 wrong. Pages with a text layer: 143 of 208, 2 wrong.
- If one reading of Patram may also answer only 209 fields, the ones it is surest of, 8 are wrong. With ours it is 3.
- What each part is worth: without the second reading 236 fields are accepted and 14 are wrong. Without the limit on how sure the model is, 235 and 6. With both, 209 and 3.
- On 70 damaged copies (560 fields) ours accepted 303, 11 of them wrong. Patram alone gave 147 wrong values. At the same share the model's own certainty does just as well: 11 wrong.
- On 150 questions of the public RealDoc-Bench ours accepted 53, 8 of them wrong; Patram alone gave 53 wrong answers. The comparison is our own, so this is not a leaderboard score.

All tables, by field and by kind of page: [`results/tables.md`](results/tables.md). It lists the two test sets one after the other; the totals for all 40 documents are in [`results/summary.json`](results/summary.json) under `both_tests` and `same_share`. Rules, pages and gold answers were frozen at 07:19 IST on 28 December 2026, before Patram read a test page. One line was changed at 09:29, when the answers were already saved: scoring had stopped on a day that Tesseract wrote as "L0". No answer of Patram is touched ([`data/hashes.json`](data/hashes.json), last lines). Threshold 0.7.
<!-- results:end -->

<!-- witness:start -->
**An extra look at the registry, not a test.** After the test Patram read page pictures of 579 more orders, in its 4-bit version and without the OCR check. We compared number, date, action and medicines with the registry,
which plain code had made from the text inside the PDFs. Of 2,310 answers the checks accepted 1,356, and none of them differs. They held back 954: 90 did differ, 864 were the same after all.
Read it with its limits:
- 568 of the 579 orders come from four gazette files that our code was written on, and their wording repeats. The pictures are clean. The same code reads the PDF text and sorts Patram's second reading.
- The other four fields are not compared. The three wrong answers of the test were in those. Of the medicine answers, 248 of 573 were accepted. Spellings and salts are brought to one name first, and dosage forms are not compared.
- On 34 old scanned orders, 5 of 71 accepted answers differ, all on whether an order "amends" or "prohibits".

An AI reader then went through all 116 orders where at least one of the two readings gave another value, with the PDF text and, where needed, the page picture. It found no wrong number, order date, action or medicine in the registry, but one wrong start day (G.S.R. 795(E) of 2018), now corrected.
No line of the registry rests on Patram alone. `python scripts/compare_witness.py` counts again from the saved answers, and [`results/witness.json`](results/witness.json) lists every difference.
<!-- witness:end -->

Every answer of the test, one mark each (`python scripts/draw_answers.py` draws it from the saved answers):

![All 320 answers. Above, Patram alone: 60 wrong. Below, RokPatra: 209 accepted, 3 of them wrong, 111 to a person or left empty.](results/answers.svg)

Run it yourself. It replays the saved model answers and needs no graphics card, no network and no extra packages, only Python 3.12. It stops if a page, a gold answer, a benchmark
question, a prompt, the threshold or the code that decides has changed since the freeze, and it stops if an answer is missing:

```
python evaluate.py
```

It writes `results/tables.md`, `results/errors.csv` (every wrong value that was accepted, by any system, with its page),
`results/risk_coverage.svg` and `results/summary.json`, which also holds the hash of every answer file it used.

**How the test was built**
- 40 test documents (14 real scans, 26 with a text layer, read as pictures) and 18 development documents. The one tuned number is how sure the model has to be. On the development documents and 70 damaged copies of them every value we tried, from 0.5 to 0.99, met our limit, so the data did not choose. We use 0.7, a floor set by hand before the test. The table is in `results/tables.md`. The reading rules were written on those and on other gazette orders outside the test. Some of their words, such as "suspends" and "rescinds", also occur in test documents, because gazettes repeat the same wording.
- Our own stress set: 70 damaged copies made from 14 of the test orders that have a text layer, none from the real scans: blurred, tilted, photocopied, stamped over, shrunk, cropped, with a page missing, or with a printed line that tells the reader to report "no drugs banned".
- Public benchmark: 150 questions drawn from [RealDoc-Bench](https://huggingface.co/datasets/Extend-AI/RealDoc-Bench) with a fixed seed, one per document, half of them scanned forms. Patram gets the question and the answer format that the benchmark prints with it. Every value is compared, and every digit and every word counts. The comparison is our own, so this is not a leaderboard score.
- The gold answers were written by two AI readers that did not see Patram's answers. One read the
  page pictures for all 40; the other read pictures for the scans and the PDF's own text for the 26 others, which favours the PDF-text baseline there.
  They agreed on 306 of 320 fields, and a third settled the rest. **No person has checked them yet.** The AI readers were Claude Opus 5.6 by Anthropic ([more](#models-data-and-thanks)).
- Compared with: the PDF's own text, Tesseract, Patram's first reading accepted in full, after the same tidying our system uses, and that reading accepted except where it leaves a field empty or says it cannot read it. In the first three a blank counts as the answer "not stated".
- The comparison we name before the test is **ours against accepting everything**: silent errors per 100 fields, our system against Patram's first reading accepted in full, on each of the two test sets. All other comparisons are extra.

## Try it on your own page

Made for Indian gazette orders about medicines. On any other paper it should leave the drug fields empty or send you to a person, not guess.
You need a graphics card, or a free Kaggle session. Accept the terms on [the model page](https://huggingface.co/bharatgenai/Patram1.5-7B) first.
Python 3.12, then `pip install -r requirements-reader.txt`. How we run it on Kaggle: [`kaggle/README.md`](kaggle/README.md).

```
python read_page.py order.pdf --html report.html
```

You get accept, review or abstain for each field, with both readings beside it. No card: use
[`kaggle/read_your_own_page.ipynb`](kaggle/read_your_own_page.ipynb) on Kaggle with the free T4 cards. Only the first order in a file is read, and the report says so.
Tried there with two old scans from outside our test and a made-up school notice: all 11 values it accepted are what the scans print, 5 went to a person, and the notice got no answer about any drug.

## Try the product

```
pip install -r requirements-server.txt
python -m server                     # the site, the app, every room, the API and its docs
```

| Who asks | What they ask | Where |
|---|---|---|
| Family | Is this strip banned? | [`app/`](app/README.md): type it, or use the code on the pack, with no network after the first visit. Voice uses the phone's own speech service, which may need a network |
| Family, no browser | The same | [`android/`](android/README.md): everything inside the app, no internet permission. The text of a pack code is pasted, not scanned |
| Chemist, online seller | What can I not sell from today? | `work/stock/`: paste a list or drop a CSV or Excel file. It stays on your computer. Prints a stop-sale list and a return note |
| Chemist, health worker | What should hang on the wall? | `work/poster/`: the newest orders on one sheet, in Hindi and other languages |
| Drug inspector | Was it banned on the day of this bill? | `work/orders/`: any past date, and an inspection pack to print, with the page picture where we hold one |
| Anyone | What changed this year? | `work/ask/`: plain questions, answered only with lines from the orders |
| Regulator | What is in force, and what waits for a person? | `work/registry/` and the review desk in `desk/` |
| Software, AI assistants | The status with its source | API at `/api/docs/`, feeds, open data, and `rokpatra_mcp.py` |

The registry holds <!-- n:entries -->778<!-- /n --> medicines and combinations, nearly all from <!-- n:orders -->1,012<!-- /n --> orders read in the gazette itself (two of them still drafts) and 19 from CDSCO's own lists. CDSCO's gazette
page was checked up to its file of <!-- n:until -->4 December 2026<!-- /n -->. Every line says who read it: plain code from the clean text of the PDF (<!-- n:code -->969<!-- /n --> lines), an AI reader
that is not Patram from pictures of old pages (<!-- n:ai -->88<!-- /n -->), CDSCO's own lists where we hold no page (<!-- n:list -->24<!-- /n -->), court decisions (<!-- n:court -->25<!-- /n -->), and Patram (<!-- n:patram -->0<!-- /n -->). <!-- n:pending -->18<!-- /n --> lines were
read once, by that AI reader, and wait for a second reading.
Each line names its order, its page where there is one, how it was read, and what changed it later. Orders and court decisions are separate dated events, so any past date can be asked.
The date of an order is the day printed on it. The gazette issue can come some days later, and the source then names the day of the issue. The 156 orders of 2 August 2024 are in the issue of 12 August, which
went online on 21 August 2024. For a sale between those days a lawyer has to say which day counts.

## What is real, and what is not

| | |
|---|---|
| Works today | Everything in the table above, in English and Hindi. The review desk, the feeds and the tool for AI assistants are in English only |
| Needs a graphics card | Reading a new page with Patram, and speech through Shrutam-2 on the server (tried with computer speech only, not with real speakers; numbers below) |
| Drafts | Ten more languages, translated by machine and marked as drafts. No native reader has checked them |
| Not connected | The text message reply has no phone number behind it |
| Not built | Brand names, state drug control orders, quality-failure lists |
| Not checked by a professional | A pharmacist has not reviewed the drug groups. A lawyer has not reviewed the court history |

### Does it hear medicine names?

A computer voice (Sooktam 2) said 72 sentences in 10 Indian languages. Shrutam-2 wrote them down, and the app's own matcher offered names from the registry.
The sentences and the way of counting were fixed before the first result.

| | Right name in the list the user sees | Nothing offered | Only wrong names |
|---|---|---|---|
| Without noise | 154 of 208 | 54 | 0 |
| With light noise | 119 of 208 | 89 | 0 |

Where nothing is offered, the user types the name. In 24 recordings that named no medicine, none was offered. One sentence of one voice is missing, because Sooktam 2 gave
no sound for it. No person spoke, so this says nothing about people in a noisy shop. `python scripts/score_voice_names.py results/voice_names` counts again (it needs
Node), and [every mistake is listed](results/voice_names/score.txt).

## What went wrong

- **Patram left out an order and did not say so.** See above. The second reading exists because of it.
- **We had missed a correction.** S.O. 4973(E) of 2018 changes one ingredient of S.O. 4489(E), chloramphenicol to clotrimazole, but only in the opening words; the sentence that bans still prints chloramphenicol. Our own gazette watch found it. Both are listed, with an open question for a person.
- **Plain code left out details that the page prints.** A form, a strength, which animals, or the limits inside a condition were missing in 23 entries. We added them from the page pictures. The list, with the printed words and the page, is in [`data/field_fixes.json`](data/field_fixes.json).
- **CDSCO's list is not always what the page prints, and we had copied it.** We compared 73 of its first 78 rows with the gazette pages. Four name another order, one gives another day and eight use other words. Thirteen have a later start day that the list does not give, and for two more only the sale stopped later. Fifteen leave out "for human use", and we had marked their 18 entries as covering animals too. These 73 rows now follow the page. For the other five we hold no page. The day of one of them, G.S.R. 405(E), is 1999 and not 1996: two later gazettes print it. Where the order or the day differs, the entry says so. Where the words differ, the note in `registry/events.jsonl` gives the words of the list.
- **The gazette contradicts itself.** S.O. 4543(E) of 2018 names a codeine cough syrup in Hindi and on CDSCO's list, but its English sentence prints another product. Our first lookup hid that ban. Both products are now listed, with an open question for a person.
<!-- failures:start -->
- **Three wrong values got through on the 40 test documents, all for the same reason.** The order first retells an older order, and both readings took a fact of the older one as a fact of the new one: G.S.R. 498(E) of 2014 and S.O. 3284(E) of 2024 (the order they act on), G.S.R. 418(E) of 2011 (the section of the law). Two readings by one model can share a mistake. We did not change a rule after seeing this. On S.O. 3284(E) our own registry does link S.O. 4706(E), the older ban that a court had set aside for this mix. The answer key says "not stated", because the new order does not change the older one, so we count the answer as wrong.
- **The drug list mostly goes to a person.** It is the field that matters most, and it was accepted on only 7 of 40 documents. All 7 were right. Patram's first reading had it right on 28, but the checks could not tell which 28. No test document was accepted in full, and of the 111 fields that were not accepted 54 were right already. Today this saves typing, not checking.
- **On damaged pages the second reading did not help more than the model's own certainty.** Both let 11 wrong values through at the same share. Nine of our 11 come from two documents. In one of them the gazette misprints "Primerose", and both readings quietly corrected it to "Primrose".
- **On the public questions ours is careful, not strong.** It accepted only 53 of 150, and 8 of those were wrong.
<!-- failures:end -->

## We are not the first list

CDSCO publishes a consolidated list, with the status on 22 November 2021. [blacklisted.co.in](https://blacklisted.co.in/) keeps a good open
list that covers newer orders. We show what a list alone misses: 17 rows of the official list no longer match a later order or
judgment, and the answer for the day of a bill can differ from the answer today.

## Where things are

| Folder | What |
|---|---|
| `rokpatra/` | Prompts, parsing, normalising, the gate, the event history, the lookup |
| `eval/`, `evaluate.py`, `cache/`, `data/`, `results/` | The evaluation, the saved model answers, the pages and gold answers |
| `kaggle/` | How the pages were read on two free T4 cards, and the notebook for your own pages |
| `registry/` | The events and the registry made from them |
| `app/`, `android/`, `work/`, `desk/`, `site/`, `ui/`, `server/` | The product |
| `scripts/` | Building the registry, the static copy, the releases, and watching CDSCO's site for new files |

```
pip install -r requirements.txt               # what the tests need
python -m pytest -q                           # Python tests
node --test "tests/app/*.test.mjs"            # the same lookup cases in the phone's own code
python serve.py --write-queue                 # writes the list of the review desk, needed before the next line
python scripts/build_web.py --out <folder>    # a copy for any plain web host
python scripts/watch_gazette.py --fetch       # look for new and silently replaced files on CDSCO's site
```

## Models, data and thanks

- **Patram 1.5**, **Shrutam-2** and **Sooktam 2** by [BharatGen](https://bharatgen.com/). Patram reads the pages, Sooktam 2 speaks the recorded sentences of the app, and Shrutam-2 checked those clips in the Indian languages (openai/whisper-small checked the English ones). The weights are not in this repository; get them from the model pages under their terms. The model revision we used is in `kaggle/run_patram.py`.
- **AI readers.** The gold answers and 88 lines of the registry (old scans) were read by Claude Opus 5.6 by Anthropic, which also helped to write the code. It is not an open model. It is no part of the Patram pipeline that is tested here, and the product runs without it.
- Gazette pages are public documents from [CDSCO](https://cdsco.gov.in/) and the [e-Gazette](https://egazette.gov.in/). Every order links to its official file. A few court steps rest on a news report or a copy, and say so.
- Sample stock lists and packs are made up. There is no patient data in this repository.
- Font: Eczar, SIL Open Font License.

## Licence

The code in this repository is under the [Apache License 2.0](LICENSE). The gazette pages are documents of the Government of India, the models keep their own licences, and the Eczar font keeps the SIL Open Font License.
