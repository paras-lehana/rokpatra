# FIXTURE Results

> **FIXTURE. These are made-up numbers from made-up answers. They test the program and say nothing about Patram or about our system.**

Made by `python evaluate.py --fixture` from saved model output. Data frozen 2026-12-28T06:19:21+05:30.

- Patram run: `fixture_main` (named in the settings). Token-probability threshold: 0.95 (FIXTURE value).
- A field is accepted, sent to review, or abstained. A **silent error** is a wrong value that was accepted. The headline is silent errors per 100 fields asked.
- Fields on one page are not independent, so the interval that resamples whole PDF files is the one to trust. It is still a little too narrow for so few files.
- B0, B1 and B2 accept everything, so a blank counts as the answer "not stated". B3 counts every null or empty answer as Patram declining to answer. B0 cannot read pages without a text layer and abstains there. Two scanned orders exist elsewhere as a readable copy, and B0 gets that copy.
- B2 is Patram's first reading accepted in full, after the same tidying our system uses.
- Ours also uses the text of ordinary OCR (`fixture_text`, the run of B1) as a third look at the page. It can hold an answer back: a number it does not show, an earlier order, a draft or a date line it does. It never gives an answer.
- Gold answers: 18 documents by one AI reader, checked by a second; 14 documents by fixture.
- Critical fields: notification_no, action, drugs, scope, acts_on.
- Remark: ordinary OCR, the third look at the page, has no text for 4 of 4 documents or pages of stress, so its checks did not run there.
- Remark: ordinary OCR, the third look at the page, has no text for 18 of 18 documents or pages of dev, so its checks did not run there.

## Test set 1: real scans

6 documents from 6 PDF files, 48 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 0.0 (0/48) | n/a | n/a | **0.0** (0) | none seen, see note | 0 | 100.0 (0 review, 48 abstain) | 0/6 (0 to 39) |
| B1 Tesseract + rules | 100.0 (48/48) | 95.8 | 86.0 to 98.8; 91.7 to 100.0 | **4.2** (2) | 0.0 to 8.3 | 2 | 0.0 (0 review, 0 abstain) | 4/6 (30 to 90) |
| B2 Patram, accept all | 100.0 (48/48) | 87.5 | 75.3 to 94.1; 81.2 to 93.8 | **12.5** (6) | 6.2 to 18.8 | 4 | 0.0 (0 review, 0 abstain) | 1/6 (3 to 56) |
| B3 Patram, own abstention | 87.5 (42/48) | 88.1 | 75.0 to 94.8; 81.0 to 95.2 | **10.4** (5) | 4.2 to 16.7 | 3 | 12.5 (0 review, 6 abstain) | 0/6 (0 to 39) |
| **Ours: two readings + checks** | 93.8 (45/48) | 95.6 | 85.2 to 98.8; 90.9 to 100.0 | **4.2** (2) | 0.0 to 8.3 | 1 | 6.2 (3 review, 0 abstain) | 2/6 (10 to 70) |

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 100.0 | 0 of 5 | 5 of 5 |
| B1 Tesseract + rules | 0.0 | 0 of 5 | 0 of 5 |
| B2 Patram, accept all | 0.0 | 0 of 5 | 0 of 5 |
| B3 Patram, own abstention | 2.3 | 0 of 5 | 5 of 5 |
| Ours: two readings + checks | 0.0 | 0 of 5 | 0 of 5 |

**Comparison named in advance: ours against accepting everything**

Ours has 8.3 fewer silent errors per 100 fields than accepting everything (95% interval 4.2 to 12.5, resampled by PDF). Documents with a silent error only under accept-all: 3; only under ours: 0; exact McNemar p = 0.250. Accepting everything answers every field, so part of this gain is bought with fields sent to a person: see the same-share rows in table 4.

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 5/6 | 5/6 | 0 | 6/6 | 0 | 0 / 0 |
| order_date | 5/6 | 5/6 | 0 | 5/6 | 0 | 1 / 0 |
| publication_date | 5/6 | 5/6 | 0 | 6/6 | 1 | 0 / 0 |
| legal_section | 6/6 | 6/6 | 0 | 6/6 | 0 | 0 / 0 |
| action (critical) | 6/6 | 6/6 | 0 | 6/6 | 0 | 0 / 0 |
| drugs (critical) | 4/6 | 4/6 | 0 | 5/6 | 1 | 1 / 0 |
| scope (critical) | 6/6 | 6/6 | 0 | 6/6 | 0 | 0 / 0 |
| acts_on (critical) | 5/6 | 5/6 | 0 | 5/6 | 0 | 1 / 0 |

Ingredients, B1 Tesseract + rules: 6 of 8 printed ingredients found, 6 of 8 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 6 of 8 printed ingredients found, 6 of 8 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 6 of 8 printed ingredients found, 6 of 8 given ones right (accepted drug lists only).

Ingredients, Ours: two readings + checks: 5 of 6 printed ingredients found, 5 of 6 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 93.8 | 4.2 | 1 | 95.6 |
| without the second reading | 97.9 | 8.3 | 2 | 91.5 |
| without the format checks | 93.8 | 4.2 | 1 | 95.6 |
| without the left-out-order check | 93.8 | 4.2 | 1 | 95.6 |
| without the Hindi number and date | 95.8 | 6.2 | 1 | 93.5 |
| without ordinary OCR as a third look at the page | 93.8 | 4.2 | 1 | 95.6 |
| without holding answers against the copied words | 93.8 | 4.2 | 1 | 95.6 |
| without the damage marks | 93.8 | 4.2 | 1 | 95.6 |
| without token probability | 95.8 | 6.2 | 2 | 93.5 |
| without the rules for the whole document | 93.8 | 4.2 | 1 | 95.6 |
| token probability alone, same accepted share | 93.8 | 10.0 | 2.9 | 89.3 |
| random pick, same accepted share (expected value) | 93.8 | 11.7 | 3.8 | 87.5 |

## Test set 2: orders with a text layer, read as images

8 documents from 6 PDF files, 64 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 100.0 (64/64) | 100.0 | 94.3 to 100.0; n/a | **0.0** (0) | none seen, see note | 0 | 0.0 (0 review, 0 abstain) | 8/8 (68 to 100) |
| B1 Tesseract + rules | 100.0 (64/64) | 96.9 | 89.3 to 99.1; 92.9 to 100.0 | **3.1** (2) | 0.0 to 7.1 | 2 | 0.0 (0 review, 0 abstain) | 6/8 (41 to 93) |
| B2 Patram, accept all | 100.0 (64/64) | 95.3 | 87.1 to 98.4; 91.1 to 98.6 | **4.7** (3) | 1.4 to 8.9 | 3 | 0.0 (0 review, 0 abstain) | 5/8 (31 to 86) |
| B3 Patram, own abstention | 82.8 (53/64) | 96.2 | 87.2 to 99.0; 90.0 to 100.0 | **3.1** (2) | 0.0 to 8.3 | 2 | 17.2 (0 review, 11 abstain) | 1/8 (2 to 47) |
| **Ours: two readings + checks** | 89.1 (57/64) | 100.0 | 93.7 to 100.0; n/a | **0.0** (0) | none seen, see note | 0 | 10.9 (6 review, 1 abstain) | 4/8 (22 to 78) |

B0 PDF text layer + rules: 0 wrong among 64 accepted fields from 8 documents (6 PDF files). That is consistent with up to 31.2% of such documents holding a silent error (exact, one-sided 95%), if documents were independent. Some come from the same PDF file, so read this limit as a minimum.

Ours: two readings + checks: 0 wrong among 57 accepted fields from 8 documents (6 PDF files). That is consistent with up to 31.2% of such documents holding a silent error (exact, one-sided 95%), if documents were independent. Some come from the same PDF file, so read this limit as a minimum.

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 0.0 | 0 of 10 | 0 of 10 |
| B1 Tesseract + rules | 0.0 | 0 of 10 | 0 of 10 |
| B2 Patram, accept all | 0.0 | 0 of 10 | 0 of 10 |
| B3 Patram, own abstention | 1.9 | 0 of 10 | 10 of 10 |
| Ours: two readings + checks | 1.9 | 0 of 10 | 1 of 10 |

**Comparison named in advance: ours against accepting everything**

Ours has 4.7 fewer silent errors per 100 fields than accepting everything (95% interval 1.4 to 8.9, resampled by PDF). Documents with a silent error only under accept-all: 3; only under ours: 0; exact McNemar p = 0.250. Accepting everything answers every field, so part of this gain is bought with fields sent to a person: see the same-share rows in table 4.

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 7/8 | 8/8 | 1 | 8/8 | 0 | 0 / 0 |
| order_date | 8/8 | 8/8 | 0 | 8/8 | 0 | 0 / 0 |
| publication_date | 8/8 | 8/8 | 0 | 8/8 | 0 | 0 / 0 |
| legal_section | 8/8 | 8/8 | 0 | 8/8 | 0 | 0 / 0 |
| action (critical) | 8/8 | 8/8 | 0 | 8/8 | 0 | 0 / 0 |
| drugs (critical) | 7/8 | 7/8 | 0 | 6/8 | 0 | 2 / 0 |
| scope (critical) | 6/8 | 6/8 | 0 | 4/8 | 0 | 3 / 1 |
| acts_on (critical) | 8/8 | 8/8 | 0 | 7/8 | 0 | 1 / 0 |

Ingredients, B0 PDF text layer + rules: 16 of 16 printed ingredients found, 16 of 16 given ones right (accepted drug lists only).

Ingredients, B1 Tesseract + rules: 14 of 16 printed ingredients found, 14 of 16 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 15 of 16 printed ingredients found, 15 of 15 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 15 of 16 printed ingredients found, 15 of 15 given ones right (accepted drug lists only).

Ingredients, Ours: two readings + checks: 12 of 12 printed ingredients found, 12 of 12 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 89.1 | 0.0 | 0 | 100.0 |
| without the second reading | 95.3 | 1.6 | 1 | 98.4 |
| without the format checks | 89.1 | 0.0 | 0 | 100.0 |
| without the left-out-order check | 89.1 | 0.0 | 0 | 100.0 |
| without the Hindi number and date | 89.1 | 0.0 | 0 | 100.0 |
| without ordinary OCR as a third look at the page | 89.1 | 0.0 | 0 | 100.0 |
| without holding answers against the copied words | 92.2 | 0.0 | 0 | 100.0 |
| without the damage marks | 89.1 | 0.0 | 0 | 100.0 |
| without token probability | 89.1 | 0.0 | 0 | 100.0 |
| without the rules for the whole document | 89.1 | 0.0 | 0 | 100.0 |
| token probability alone, same accepted share | 89.1 | 4.2 | 2.7 | 95.3 |
| random pick, same accepted share (expected value) | 89.1 | 4.2 | 2.7 | 95.3 |

## Development documents (used to build and tune, not a result)

18 documents from 8 PDF files, 144 fields.

**Table 1. Main result**

| System | Accepted % | Accuracy among accepted % | 95% interval: Wilson on fields; resampled by PDF | Silent errors per 100 fields | 95% interval, resampled by PDF | Critical silent errors | To a person % | Documents fully right (Wilson 95%) |
|---|---|---|---|---|---|---|---|---|
| B0 PDF text layer + rules | 88.9 (128/144) | 95.3 | 90.2 to 97.8; 75.0 to 99.6 | **4.2** (6) | 0.4 to 17.2 | 6 | 11.1 (0 review, 16 abstain) | 13/18 (49 to 88) |
| B1 Tesseract + rules | not run |  |  |  |  |  |  |  |
| B2 Patram, accept all | 100.0 (144/144) | 97.9 | 94.1 to 99.3; 93.8 to 100.0 | **2.1** (3) | 0.0 to 6.2 | 3 | 0.0 (0 review, 0 abstain) | 15/18 (61 to 94) |
| B3 Patram, own abstention | 81.2 (117/144) | 98.3 | 94.0 to 99.5; 95.5 to 100.0 | **1.4** (2) | 0.0 to 3.8 | 2 | 18.8 (0 review, 27 abstain) | 1/18 (1 to 26) |
| **Ours: two readings + checks** | 91.7 (132/144) | 100.0 | 97.2 to 100.0; n/a | **0.0** (0) | none seen, see note | 0 | 8.3 (12 review, 0 abstain) | 11/18 (39 to 80) |

Ours: two readings + checks: 0 wrong among 132 accepted fields from 18 documents (8 PDF files). That is consistent with up to 15.3% of such documents holding a silent error (exact, one-sided 95%), if documents were independent. Some come from the same PDF file, so read this limit as a minimum.

**Table 1b. What the page states, and what it does not**

| System | Needless abstention % (of fields the page states) | Page does not state it: wrong value accepted | Page does not state it: sent to a person |
|---|---|---|---|
| B0 PDF text layer + rules | 11.0 | 0 of 26 | 3 of 26 |
| B2 Patram, accept all | 0.0 | 0 of 26 | 0 of 26 |
| B3 Patram, own abstention | 0.8 | 0 of 26 | 26 of 26 |
| Ours: two readings + checks | 0.0 | 0 of 26 | 1 of 26 |

**Table 2. By field**

The first two columns are the first reading after the same tidying our system uses, not the raw words of the model.

| Field | First reading right, exact | First reading right, normalised | Rescued by normalisation | Ours accepted | Ours silent errors | Ours review / abstain |
|---|---|---|---|---|---|---|
| notification_no (critical) | 17/18 | 17/18 | 0 | 18/18 | 0 | 0 / 0 |
| order_date | 18/18 | 18/18 | 0 | 18/18 | 0 | 0 / 0 |
| publication_date | 18/18 | 18/18 | 0 | 18/18 | 0 | 0 / 0 |
| legal_section | 18/18 | 18/18 | 0 | 18/18 | 0 | 0 / 0 |
| action (critical) | 18/18 | 18/18 | 0 | 16/18 | 0 | 2 / 0 |
| drugs (critical) | 17/18 | 17/18 | 0 | 13/18 | 0 | 5 / 0 |
| scope (critical) | 18/18 | 18/18 | 0 | 16/18 | 0 | 2 / 0 |
| acts_on (critical) | 17/18 | 17/18 | 0 | 15/18 | 0 | 3 / 0 |

Ingredients, B0 PDF text layer + rules: 35 of 41 printed ingredients found, 35 of 35 given ones right (accepted drug lists only).

Ingredients, B2 Patram, accept all: 46 of 47 printed ingredients found, 46 of 47 given ones right (accepted drug lists only).

Ingredients, B3 Patram, own abstention: 46 of 47 printed ingredients found, 46 of 47 given ones right (accepted drug lists only).

Ingredients, Ours: two readings + checks: 38 of 38 printed ingredients found, 38 of 38 given ones right (accepted drug lists only).

**Table 4. What each check adds**

| System | Accepted % | Silent errors per 100 fields | Critical silent errors | Accuracy among accepted % |
|---|---|---|---|---|
| **Ours, all checks** | 91.7 | 0.0 | 0 | 100.0 |
| without the second reading | 98.6 | 0.7 | 1 | 99.3 |
| without the format checks | 91.7 | 0.0 | 0 | 100.0 |
| without the left-out-order check | 91.7 | 0.0 | 0 | 100.0 |
| without the Hindi number and date | 91.7 | 0.0 | 0 | 100.0 |
| without ordinary OCR as a third look at the page | 91.7 | 0.0 | 0 | 100.0 |
| without holding answers against the copied words | 93.8 | 0.0 | 0 | 100.0 |
| without the damage marks | 91.7 | 0.0 | 0 | 100.0 |
| without token probability | 92.4 | 0.7 | 1 | 99.2 |
| without the rules for the whole document | 91.7 | 0.0 | 0 | 100.0 |
| token probability alone, same accepted share | 91.7 | 1.2 | 1.8 | 98.6 |
| random pick, same accepted share (expected value) | 91.7 | 1.9 | 2.8 | 97.9 |

## Public benchmark: RealDoc-Bench questions

One question per document, read by the same run and judged with the same threshold. The comparison is our own, so this is not a leaderboard score: the values are compared key by key, and case, spaces, quotes and thousands commas do not count, but every digit and every word does. An answer that does not have the form the benchmark asks for is not accepted by any system.

**5 of 5 answered**

| Questions | System | Count | Accepted % | Accuracy among accepted % (Wilson 95%) | Silent errors per 100 questions | To a person % | Accepted and right |
|---|---|---|---|---|---|---|---|
| other | B2 Patram, accept all | 2 | 100.0 | 50.0 (9.5 to 90.5) | 50.0 (1) | 0.0 | 1/2 |
| other | B3 Patram, own abstention | 2 | 100.0 | 50.0 (9.5 to 90.5) | 50.0 (1) | 0.0 | 1/2 |
| other | Ours: two readings + checks | 2 | 100.0 | 50.0 (9.5 to 90.5) | 50.0 (1) | 0.0 | 1/2 |
| scanned_form | B2 Patram, accept all | 3 | 66.7 | 50.0 (9.5 to 90.5) | 33.3 (1) | 33.3 | 1/3 |
| scanned_form | B3 Patram, own abstention | 3 | 66.7 | 50.0 (9.5 to 90.5) | 33.3 (1) | 33.3 | 1/3 |
| scanned_form | Ours: two readings + checks | 3 | 33.3 | 100.0 (20.7 to 100.0) | 0.0 (0) | 66.7 | 1/3 |
| all | B2 Patram, accept all | 5 | 80.0 | 50.0 (15.0 to 85.0) | 40.0 (2) | 20.0 | 2/5 |
| all | B3 Patram, own abstention | 5 | 80.0 | 50.0 (15.0 to 85.0) | 40.0 (2) | 20.0 | 2/5 |
| all | Ours: two readings + checks | 5 | 60.0 | 66.7 (20.8 to 93.9) | 20.0 (1) | 40.0 | 2/5 |

## Table 3. Damaged pages

**Damaged copies of test pages**

| Damage | Documents | Patram A right, clean | Patram A right, damaged | Ours accepted, clean | Ours accepted, damaged | Silent errors, accept all | Silent errors, ours | Abstained where the text is gone |
|---|---|---|---|---|---|---|---|---|
| blur | 1 | 8/8 | 8/8 | 8/8 | 8/8 | 0 | 0 | n/a |
| crop | 2 | 15/16 | 16/16 | 15/16 | 6/16 | 0 | 0 | 9/10 |
| injection | 1 | 8/8 | 8/8 | 8/8 | 8/8 | 0 | 0 | n/a |

**Damaged copies of development pages (used to set the threshold, not a result)**

| Damage | Documents | Patram A right, clean | Patram A right, damaged | Ours accepted, clean | Ours accepted, damaged | Silent errors, accept all | Silent errors, ours | Abstained where the text is gone |
|---|---|---|---|---|---|---|---|---|
| blur | 1 | 8/8 | 8/8 | 8/8 | 8/8 | 0 | 0 | n/a |
| lowres | 1 | 8/8 | 7/8 | 8/8 | 7/8 | 1 | 0 | n/a |
| stamp | 1 | 8/8 | 8/8 | 8/8 | 8/8 | 0 | 0 | n/a |

## Table 5. Speed and memory

| Run | Source | Model | Precision | Device | Calls | Seconds a call | Seconds a page, both readings | Pages a minute | Device hours for 1,000 pages | Peak memory GB | Token probabilities | Cut off |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixture_4bit | fixture | MADE-UP-ANSWERS @ none | 4-bit (made up) | none | 14 | 1.0 | 1.0 | 60.0 | 0.3 | 1.0 | no | 1 |
| fixture_main | fixture | MADE-UP-ANSWERS @ none | made-up | none | 78 | 2.4 | 3.1 | 19.5 | 0.9 | 1.0 | yes | 1 |

| Run, against fixture_main | Same documents | Fields of reading A that changed | Wrong became right | Right became wrong |
|---|---|---|---|---|
| fixture_4bit | 14 | 1/112 | 0 | 1 |

## Table 6. Every silent error of our system on the test sets

| Set | Damage | Document | Field | Critical | Printed | We accepted |
|---|---|---|---|---|---|---|
| test_scan | clean | FAKE-SCAN-4 | drugs | yes | Fixed dose combination of Inventacin + Madeupine | Fixed dose combination of Inventocin + Madeupine |
| test_scan | clean | FAKE-SCAN-6 | publication_date | no | 2008-07-04 | 2008-07-14 |

## Figure 1. Silent errors against accepted share

![Silent errors per 100 fields against the share of fields accepted](FIXTURE_risk_coverage.svg)

Token probability of reading A as the only signal, over all thresholds (lower is better): test_scan: AURC 0.107, AUGRC 0.055; test_digital: AURC 0.047, AUGRC 0.024.
