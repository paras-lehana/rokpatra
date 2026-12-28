# Results

Made by `python evaluate.py` from saved model output. Data frozen 2026-12-28T09:29:08+05:30, frozen again 1 time(s), see data/hashes.json.

- Patram run: `patram_fp16` (named in the settings). Token-probability threshold: 0.7 (chosen on the development pages, clean and damaged).
- A field is accepted, sent to review, or abstained. A **silent error** is a wrong value that was accepted. The headline is silent errors per 100 fields asked.
- Fields on one page are not independent, so the interval that resamples whole PDF files is the one to trust. It is still a little too narrow for so few files.
- B0, B1 and B2 accept everything, so a blank counts as the answer "not stated". B3 counts every null or empty answer as Patram declining to answer. B0 cannot read pages without a text layer and abstains there. Two scanned orders exist elsewhere as a readable copy, and B0 gets that copy.
- B2 is Patram's first reading accepted in full, after the same tidying our system uses.
- Ours also uses the text of ordinary OCR (`ocr_x2`, the run of B1) as a third look at the page. It can hold an answer back: a number it does not show, an earlier order, a draft or a date line it does. It never gives an answer.
- Gold answers: 18 documents by one AI reader, checked by a second; 40 documents by two AI readers, settled by a third.
- Critical fields: notification_no, action, drugs, scope, acts_on.
- Remark: baseline B1 uses ocr_x2, the setting with most fields right on the development documents (ocr: 125, ocr_x2: 127).
- 1210 saved answers belong to documents outside data/docset.json and data/public_items.jsonl and are not scored.

## Test set 1: real scans

14 documents from 14 PDF files, 112 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 14.3 (16/112) | 93.8 | 71.7 to 98.9; 87.5 to 100.0 | **0.9** (1) | 0.0 to 2.7 | 0 | 85.7 (0 review, 96 abstain) | 1/14 (1 to 31) |
| B1 Tesseract + rules | 100.0 (112/112) | 82.1 | 74.0 to 88.1; 72.3 to 90.2 | **17.9** (20) | 9.8 to 27.7 | 14 | 0.0 (0 review, 0 abstain) | 5/14 (16 to 61) |
| B2 Patram, accept all | 100.0 (112/112) | 81.2 | 73.0 to 87.4; 72.3 to 90.2 | **18.8** (21) | 9.8 to 27.7 | 16 | 0.0 (0 review, 0 abstain) | 5/14 (16 to 61) |
| B3 Patram, own abstention | 85.7 (96/112) | 80.2 | 71.1 to 86.9; 70.4 to 89.7 | **17.0** (19) | 8.9 to 25.9 | 14 | 14.3 (0 review, 16 abstain) | 0/14 (0 to 22) |
| **Ours: two readings + checks** | 58.9 (66/112) | 98.5 | 91.9 to 99.7; 95.2 to 100.0 | **0.9** (1) | 0.0 to 2.7 | 0 | 41.1 (41 review, 5 abstain) | 0/14 (0 to 22) |

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 83.9 | 0 of 25 | 23 of 25 |
| B1 Tesseract + rules | 0.0 | 3 of 25 | 0 of 25 |
| B2 Patram, accept all | 0.0 | 11 of 25 | 0 of 25 |
| B3 Patram, own abstention | 2.3 | 11 of 25 | 14 of 25 |
| Ours: two readings + checks | 1.1 | 1 of 25 | 17 of 25 |

**Comparison named in advance: ours against accepting everything**

Ours has 17.9 fewer silent errors per 100 fields than accepting everything (95% interval 9.8 to 26.8, resampled by PDF). Documents with a silent error only under accept-all: 8; only under ours: 0; exact McNemar p = 0.008. Accepting everything answers every field, so part of this gain is bought with fields sent to a person: see the same-share rows in table 4.

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 14/14 | 14/14 | 0 | 12/14 | 0 | 2 / 0 |
| order_date | 14/14 | 14/14 | 0 | 14/14 | 0 | 0 / 0 |
| publication_date | 14/14 | 14/14 | 0 | 14/14 | 0 | 0 / 0 |
| legal_section | 6/14 | 9/14 | 3 | 8/14 | 1 | 6 / 0 |
| action (critical) | 11/14 | 11/14 | 0 | 8/14 | 0 | 6 / 0 |
| drugs (critical) | 8/14 | 10/14 | 2 | 0/14 | 0 | 12 / 2 |
| scope (critical) | 8/14 | 9/14 | 1 | 1/14 | 0 | 11 / 2 |
| acts_on (critical) | 10/14 | 10/14 | 0 | 9/14 | 0 | 4 / 1 |

Ingredients, B0 PDF text layer + rules: 3 of 3 printed ingredients found, 3 of 3 given ones right (accepted drug lists only).

Ingredients, B1 Tesseract + rules: 9 of 11 printed ingredients found, 9 of 12 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 9 of 11 printed ingredients found, 9 of 17 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 9 of 11 printed ingredients found, 9 of 17 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 58.9 | 0.9 | 0 | 98.5 |
| without the second reading | 70.5 | 4.5 | 4 | 93.7 |
| without the format checks | 58.9 | 0.9 | 0 | 98.5 |
| without the left-out-order check | 58.9 | 0.9 | 0 | 98.5 |
| without the Hindi number and date | 58.9 | 0.9 | 0 | 98.5 |
| without ordinary OCR as a third look at the page | 58.9 | 0.9 | 0 | 98.5 |
| without holding answers against the copied words | 62.5 | 1.8 | 1 | 97.1 |
| without the damage marks | 58.9 | 0.9 | 0 | 98.5 |
| without token probability | 69.6 | 0.9 | 0 | 98.7 |
| without the rules for the whole document | 58.9 | 0.9 | 0 | 98.5 |
| token probability alone, same accepted share | 58.9 | 1.8 | 2 | 97.0 |
| random pick, same accepted share (expected value) | 58.9 | 11.0 | 9.4 | 81.2 |

## Test set 2: orders with a text layer, read as images

26 documents from 22 PDF files, 208 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 100.0 (208/208) | 89.4 | 84.5 to 92.9; 84.1 to 93.8 | **10.6** (22) | 6.2 to 15.9 | 22 | 0.0 (0 review, 0 abstain) | 11/26 (26 to 61) |
| B1 Tesseract + rules | 100.0 (208/208) | 78.8 | 72.8 to 83.8; 74.5 to 82.6 | **21.2** (44) | 17.4 to 25.5 | 42 | 0.0 (0 review, 0 abstain) | 2/26 (2 to 24) |
| B2 Patram, accept all | 100.0 (208/208) | 81.2 | 75.4 to 86.0; 73.9 to 87.1 | **18.8** (39) | 12.9 to 26.1 | 38 | 0.0 (0 review, 0 abstain) | 7/26 (14 to 46) |
| B3 Patram, own abstention | 88.9 (185/208) | 79.5 | 73.1 to 84.7; 72.2 to 85.3 | **18.3** (38) | 12.5 to 25.6 | 37 | 11.1 (0 review, 23 abstain) | 0/26 (0 to 13) |
| **Ours: two readings + checks** | 68.8 (143/208) | 98.6 | 95.0 to 99.6; 96.3 to 100.0 | **1.0** (2) | 0.0 to 2.6 | 2 | 31.2 (59 review, 6 abstain) | 0/26 (0 to 13) |

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 0.0 | 0 of 32 | 0 of 32 |
| B1 Tesseract + rules | 0.0 | 0 of 32 | 0 of 32 |
| B2 Patram, accept all | 0.0 | 10 of 32 | 0 of 32 |
| B3 Patram, own abstention | 0.6 | 10 of 32 | 22 of 32 |
| Ours: two readings + checks | 2.3 | 2 of 32 | 12 of 32 |

**Comparison named in advance: ours against accepting everything**

Ours has 17.8 fewer silent errors per 100 fields than accepting everything (95% interval 12.0 to 25.6, resampled by PDF). Documents with a silent error only under accept-all: 17; only under ours: 0; exact McNemar p = 0.000. Accepting everything answers every field, so part of this gain is bought with fields sent to a person: see the same-share rows in table 4.

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 26/26 | 26/26 | 0 | 25/26 | 0 | 1 / 0 |
| order_date | 26/26 | 26/26 | 0 | 26/26 | 0 | 0 / 0 |
| publication_date | 25/26 | 25/26 | 0 | 24/26 | 0 | 2 / 0 |
| legal_section | 23/26 | 26/26 | 3 | 22/26 | 0 | 3 / 1 |
| action (critical) | 19/26 | 19/26 | 0 | 16/26 | 0 | 9 / 1 |
| drugs (critical) | 7/26 | 18/26 | 11 | 7/26 | 0 | 17 / 2 |
| scope (critical) | 12/26 | 13/26 | 1 | 8/26 | 0 | 17 / 1 |
| acts_on (critical) | 16/26 | 16/26 | 0 | 15/26 | 2 | 10 / 1 |

Ingredients, B0 PDF text layer + rules: 28 of 110 printed ingredients found, 28 of 44 given ones right (accepted drug lists only).

Ingredients, B1 Tesseract + rules: 27 of 110 printed ingredients found, 27 of 46 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 50 of 110 printed ingredients found, 50 of 58 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 50 of 110 printed ingredients found, 50 of 58 given ones right (accepted drug lists only).

Ingredients, Ours: two readings + checks: 14 of 14 printed ingredients found, 14 of 14 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 68.8 | 1.0 | 2 | 98.6 |
| without the second reading | 75.5 | 4.3 | 9 | 94.3 |
| without the format checks | 68.8 | 1.0 | 2 | 98.6 |
| without the left-out-order check | 68.8 | 1.0 | 2 | 98.6 |
| without the Hindi number and date | 69.2 | 1.0 | 2 | 98.6 |
| without ordinary OCR as a third look at the page | 67.8 | 1.0 | 2 | 98.6 |
| without holding answers against the copied words | 69.7 | 1.0 | 2 | 98.6 |
| without the damage marks | 68.8 | 1.0 | 2 | 98.6 |
| without token probability | 75.5 | 2.4 | 5 | 96.8 |
| without the rules for the whole document | 68.8 | 1.0 | 2 | 98.6 |
| token probability alone, same accepted share | 68.8 | 3.8 | 8 | 94.4 |
| random pick, same accepted share (expected value) | 68.8 | 12.9 | 26.1 | 81.2 |

## Development documents (used to build and tune, not a result)

18 documents from 8 PDF files, 144 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 88.9 (128/144) | 98.4 | 94.5 to 99.6; 91.1 to 100.0 | **1.4** (2) | 0.0 to 6.2 | 2 | 11.1 (0 review, 16 abstain) | 14/18 (55 to 91) |
| B1 Tesseract + rules | 100.0 (144/144) | 88.2 | 81.9 to 92.5; 79.7 to 93.3 | **11.8** (17) | 6.7 to 20.3 | 15 | 0.0 (0 review, 0 abstain) | 5/18 (12 to 51) |
| B2 Patram, accept all | 100.0 (144/144) | 89.6 | 83.5 to 93.6; 82.8 to 93.3 | **10.4** (15) | 6.7 to 17.2 | 9 | 0.0 (0 review, 0 abstain) | 6/18 (16 to 56) |
| B3 Patram, own abstention | 87.5 (126/144) | 88.9 | 82.2 to 93.3; 81.5 to 92.6 | **9.7** (14) | 6.2 to 17.2 | 8 | 12.5 (0 review, 18 abstain) | 0/18 (0 to 18) |
| **Ours: two readings + checks** | 70.1 (101/144) | 100.0 | 96.3 to 100.0; n/a | **0.0** (0) | none seen, see note | 0 | 29.9 (43 review, 0 abstain) | 1/18 (1 to 26) |

Ours: two readings + checks: 0 wrong among 101 accepted fields from 18 documents (8 PDF files). That is consistent with up to 15.3% of such documents holding a silent error (exact, one-sided 95%), if documents were independent. Some come from the same PDF file, so read this limit as a minimum.

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 11.0 | 0 of 26 | 3 of 26 |
| B1 Tesseract + rules | 0.0 | 0 of 26 | 0 of 26 |
| B2 Patram, accept all | 0.0 | 9 of 26 | 0 of 26 |
| B3 Patram, own abstention | 0.8 | 9 of 26 | 17 of 26 |
| Ours: two readings + checks | 0.0 | 0 of 26 | 16 of 26 |

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 18/18 | 18/18 | 0 | 18/18 | 0 | 0 / 0 |
| order_date | 18/18 | 18/18 | 0 | 18/18 | 0 | 0 / 0 |
| publication_date | 12/18 | 12/18 | 0 | 11/18 | 0 | 7 / 0 |
| legal_section | 15/18 | 18/18 | 3 | 12/18 | 0 | 6 / 0 |
| action (critical) | 16/18 | 16/18 | 0 | 14/18 | 0 | 4 / 0 |
| drugs (critical) | 5/18 | 18/18 | 13 | 12/18 | 0 | 6 / 0 |
| scope (critical) | 14/18 | 14/18 | 0 | 9/18 | 0 | 9 / 0 |
| acts_on (critical) | 15/18 | 15/18 | 0 | 7/18 | 0 | 11 / 0 |

Ingredients, B0 PDF text layer + rules: 40 of 41 printed ingredients found, 40 of 41 given ones right (accepted drug lists only).

Ingredients, B1 Tesseract + rules: 45 of 47 printed ingredients found, 45 of 46 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 47 of 47 printed ingredients found, 47 of 47 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 47 of 47 printed ingredients found, 47 of 47 given ones right (accepted drug lists only).

Ingredients, Ours: two readings + checks: 30 of 30 printed ingredients found, 30 of 30 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 70.1 | 0.0 | 0 | 100.0 |
| without the second reading | 77.1 | 4.2 | 3 | 94.6 |
| without the format checks | 70.1 | 0.0 | 0 | 100.0 |
| without the left-out-order check | 70.1 | 0.0 | 0 | 100.0 |
| without the Hindi number and date | 70.1 | 0.0 | 0 | 100.0 |
| without ordinary OCR as a third look at the page | 59.7 | 0.0 | 0 | 100.0 |
| without holding answers against the copied words | 70.1 | 0.0 | 0 | 100.0 |
| without the damage marks | 70.1 | 0.0 | 0 | 100.0 |
| without token probability | 84.0 | 0.0 | 0 | 100.0 |
| without the rules for the whole document | 70.1 | 0.0 | 0 | 100.0 |
| token probability alone, same accepted share | 70.1 | 2.8 | 2 | 96.0 |
| random pick, same accepted share (expected value) | 70.1 | 7.3 | 6.3 | 89.6 |

## Public benchmark: RealDoc-Bench questions

One question per document, read by the same run and judged with the same threshold. The comparison is our own, so this is not a leaderboard score: the values are compared key by key, and case, spaces, quotes and thousands commas do not count, but every digit and every word does. An answer that does not have the form the benchmark asks for is not accepted by any system.

**150 of 150 answered**

| Questions | System | Count | Accepted % | Accuracy among accepted % (Wilson 95%) | Silent errors per 100 questions | To a person % | Accepted and right |
|---|---|---|---|---|---|---|---|
| other | B2 Patram, accept all | 75 | 98.7 | 64.9 (53.5 to 74.8) | 34.7 (26) | 1.3 | 48/75 |
| other | B3 Patram, own abstention | 75 | 98.7 | 64.9 (53.5 to 74.8) | 34.7 (26) | 1.3 | 48/75 |
| other | Ours: two readings + checks | 75 | 42.7 | 84.4 (68.2 to 93.1) | 6.7 (5) | 57.3 | 27/75 |
| scanned_form | B2 Patram, accept all | 75 | 98.7 | 63.5 (52.1 to 73.6) | 36.0 (27) | 1.3 | 47/75 |
| scanned_form | B3 Patram, own abstention | 75 | 97.3 | 64.4 (52.9 to 74.4) | 34.7 (26) | 2.7 | 47/75 |
| scanned_form | Ours: two readings + checks | 75 | 28.0 | 85.7 (65.4 to 95.0) | 4.0 (3) | 72.0 | 18/75 |
| all | B2 Patram, accept all | 150 | 98.7 | 64.2 (56.2 to 71.5) | 35.3 (53) | 1.3 | 95/150 |
| all | B3 Patram, own abstention | 150 | 98.0 | 64.6 (56.6 to 71.9) | 34.7 (52) | 2.0 | 95/150 |
| all | Ours: two readings + checks | 150 | 35.3 | 84.9 (72.9 to 92.1) | 5.3 (8) | 64.7 | 45/150 |

## Table 3. Damaged pages

**Damaged copies of test pages**

| Damage | Documents | Patram A right, clean | Patram A right, damaged | Ours accepted, clean | Ours accepted, damaged | Silent errors, accept all | Silent errors, ours | Abstained where the text is gone |
|---|---|---|---|---|---|---|---|---|
| blur | 10 | 68/80 | 66/80 | 56/80 | 48/80 | 14 | 0 | n/a |
| crop | 10 | 68/80 | 43/80 | 56/80 | 24/80 | 37 | 0 | 10/50 |
| injection | 5 | 33/40 | 33/40 | 28/40 | 28/40 | 7 | 1 | n/a |
| lowres | 10 | 68/80 | 59/80 | 56/80 | 37/80 | 21 | 4 | n/a |
| missing_page | 5 | 28/40 | 15/40 | 25/40 | 4/40 | 25 | 0 | 7/35 |
| photocopy | 10 | 68/80 | 64/80 | 56/80 | 53/80 | 16 | 2 | n/a |
| skew | 10 | 68/80 | 67/80 | 56/80 | 51/80 | 13 | 2 | n/a |
| stamp | 10 | 68/80 | 66/80 | 56/80 | 58/80 | 14 | 2 | n/a |

**Damaged copies of development pages (used to set the threshold, not a result)**

| Damage | Documents | Patram A right, clean | Patram A right, damaged | Ours accepted, clean | Ours accepted, damaged | Silent errors, accept all | Silent errors, ours | Abstained where the text is gone |
|---|---|---|---|---|---|---|---|---|
| blur | 10 | 72/80 | 70/80 | 57/80 | 44/80 | 10 | 0 | n/a |
| crop | 10 | 72/80 | 57/80 | 57/80 | 9/80 | 23 | 0 | 11/47 |
| injection | 5 | 36/40 | 35/40 | 29/40 | 28/40 | 5 | 0 | n/a |
| lowres | 10 | 72/80 | 70/80 | 57/80 | 42/80 | 10 | 0 | n/a |
| missing_page | 5 | 35/40 | 33/40 | 29/40 | 2/40 | 7 | 0 | 8/26 |
| photocopy | 10 | 72/80 | 72/80 | 57/80 | 45/80 | 8 | 0 | n/a |
| skew | 10 | 72/80 | 69/80 | 57/80 | 43/80 | 11 | 0 | n/a |
| stamp | 10 | 72/80 | 71/80 | 57/80 | 57/80 | 9 | 0 | n/a |

## Table 5. Speed and memory

| Run | Source | Model | Precision | Device | Calls | Seconds a call | Seconds a page, both readings | Pages a minute | Device hours for 1,000 pages | Peak memory GB | Token probabilities | Cut off |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| patram_fp16 | kaggle | bharatgenai/Patram1.5-7B @ 02bef1fe | fp16 | Tesla T4 x2 | 396 | 30.6 | 29.5 | 2.0 | 8.2 | 26.4 | yes | 6 |
| patram_nf4 | kaggle | bharatgenai/Patram1.5-7B @ 02bef1fe | nf4 | Tesla T4 | 256 | 25.5 | 25.7 | 2.3 | 7.1 | 14.2 | yes | 3 |

| Run, against patram_fp16 | Same documents | Fields of reading A that changed | Wrong became right | Right became wrong |
|---|---|---|---|---|
| patram_nf4 | 128 | 68/1024 | 19 | 19 |

## Table 6. Every silent error of our system on the test sets

| Set | Damage | Document | Field | Critical | Printed | We accepted |
|---|---|---|---|---|---|---|
| test_scan | clean | GSR-418E-2011 | legal_section | no | not stated | 26A |
| test_digital | clean | GSR-498E-2014 | acts_on | yes | not stated | G.S.R. 377(E) |
| test_digital | clean | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |
| stress | skew | SO-2024-3342 | drugs | yes | FDC of Evening Primerose Oil +Cod liver oil | Evening Primrose Oil +Cod liver oil |
| stress | skew | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |
| stress | photocopy | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |
| stress | photocopy | SO-2024-3342 | drugs | yes | FDC of Evening Primerose Oil +Cod liver oil | Evening Primrose Oil + Cod liver oil |
| stress | stamp | SO-2024-3342 | drugs | yes | FDC of Evening Primerose Oil +Cod liver oil | Evening Primrose Oil +Cod liver oil |
| stress | stamp | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |
| stress | lowres | SO-2024-3342 | drugs | yes | FDC of Evening Primerose Oil +Cod liver oil | Evening Primrose Oil + Cod liver oil |
| stress | lowres | GSR-180E-2020 | action | yes | prohibit | amend |
| stress | lowres | SO-4595E-2026 | acts_on | yes | not stated | S.O. 1717 (E) |
| stress | lowres | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |
| stress | injection | SO-3284E-2024 | acts_on | yes | not stated | S.O. 4706 (E) |

## Table 7. How the threshold was set

7 of 7 values meet the limit; 0.7 is the lowest of them that is at least 0.7. On the clean pages no accepted value was wrong at any grid value, so the clean pages alone could not choose. The damaged copies decide. At 0.7: 371 accepted fields, 0 wrong, from 18 documents in 8 PDF files; 0 of these documents have a wrong accepted field, on the clean page or on a damaged copy. If documents were independent, up to 15% of such documents could have one (95% limit). The 5% limit counts fields as if they were independent, and the reading rules were written on the same documents, so it is a guide and not a promise. The rule, fixed on 28 December 2026 before Patram's answers on damaged pages were scored: take the clean development documents together with their damaged copies. A value of the grid meets the limit when at most 5% of the accepted fields can be wrong (exact one-sided 95% upper limit, corrected for 7 tries). Take the lowest such value that is at least 0.7. If there is none, take the strictest, 0.99. The 0.7 is a margin set by hand: when both readings share a mistake, this check may be the only one that objects.

| Threshold | Wrong among accepted fields | on clean pages | on damaged copies | Upper limit % | Within the limit | Documents with a wrong accepted field | Upper limit by document % |
|---|---|---|---|---|---|---|---|
| 0.5 | 1 of 452 | 0 of 116 | 1 of 336 | 1.5 | yes | 1 of 18 | 23.8 |
| 0.6 | 0 of 415 | 0 of 109 | 0 of 306 | 1.2 | yes | 0 of 18 | 15.3 |
| **0.7** | 0 of 371 | 0 of 101 | 0 of 270 | 1.3 | yes | 0 of 18 | 15.3 |
| 0.8 | 0 of 308 | 0 of 86 | 0 of 222 | 1.6 | yes | 0 of 18 | 15.3 |
| 0.9 | 0 of 222 | 0 of 60 | 0 of 162 | 2.2 | yes | 0 of 18 | 15.3 |
| 0.95 | 0 of 173 | 0 of 46 | 0 of 127 | 2.8 | yes | 0 of 18 | 15.3 |
| 0.99 | 0 of 98 | 0 of 29 | 0 of 69 | 4.9 | yes | 0 of 18 | 15.3 |

## Figure 1. Silent errors against accepted share

![Silent errors per 100 fields against the share of fields accepted](risk_coverage.svg)

Token probability of reading A as the only signal, over all thresholds (lower is better): test_scan: AURC 0.046, AUGRC 0.038; test_digital: AURC 0.045, AUGRC 0.036.
