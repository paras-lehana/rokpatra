# How the labels were settled

Two AI readers labelled the 40 test documents (14 scans, 26 digital) without seeing each other's work. Reader 1 used the page images for all 40. Reader 2 used the page images for the scans and the PDF text for the digital documents. A third AI reader settled every difference from the page image. **No person has checked these labels yet.** `scripts/label_check_page.py` builds a page for that.

The 18 dev documents had one reader. The third reader checked them against the PDF text, or against the page image where there is no usable text. Their `labelled_by` therefore says "one AI reader, checked by a second".

Raw agreement is in `agreement.json`: 306 of 320 fields (95.6%). Scans 108 of 112, digital 198 of 208. In 55 of the 306 agreements both readers left the field empty; without those it is 251 of 265 (94.7%). Agreement is not accuracy: both readers are AI models and can share a mistake.

In `gold.jsonl`, `changed_in_adjudication` lists each field where the settled value differs from what at least one reader wrote.

## Rules used for all 58 documents

1. **Operative part first.** Section, drugs, scope and action come from the sentence that gives the order. Recitals and footnotes are not used.
2. **legal_section** is the section this order says it uses. If a section is printed only as the power behind an earlier order, the value is null. A rule number (rule 122L) is not a section.
3. **drugs.text.** A quoted or numbered item is copied whole, without its number, outer quotes or end punctuation. In a running sentence it is the drug phrase, from "all formulations of", "fixed dose combination of" or "FDC of" to the last ingredient or form; "for human use" then goes in scope only.
4. **ingredients.** Salts, "S(+)" and "R-" stay in the name. The pharmacopoeia mark "IP" does not.
5. **drugs is []** when the order names only a product type (all vaccines, blood grouping sera, diagnostic devices). Drug classes that are themselves listed as banned items (Carbapenems) are kept.
6. **scope** holds who, use, form or exception, as short printed strings. Different scopes are joined with ";" in printed order. Duties on the maker (where to print a warning, donor records, bioequivalence) go in `label_note`. For an order that lifts another, scope is what is lifted.
7. **acts_on** holds only the order this one rescinds, amends, corrects or supersedes. Recited drafts, orders set aside by a court and footnote history are left out.

## The 14 differences

Result: reader 1 kept in 8, reader 2 in 4, a new value in 2. Nine are scope, three are drug text, two are legal section. The readers never differed on number, dates, action, ingredients or acted-on orders.

### 1. GSR-418E-2011, legal_section

- Reader 1: null
- Reader 2: "26A"
- **Decision: reader 1.**
- Why: Page 2: the operative sentence is 'on the basis of the recommendations of the Expert Committee ... the Central Government hereby amends item No. (4)'. It names no section. 26A is printed once, for the earlier order ('prohibited ... by a notification No. G.S.R. 82(E)'). The field is the power this order says it uses; not stated is null.

### 2. GSR-418E-2011, scope

- Reader 1: "for human use except its (i) Topical application for wound healing, and (ii) Injection for pelvic inflammatory disease"
- Reader 2: "for human use except its (i) Topical application for wound healing, and (ii) Injection for pelvic inflammatory disease subject to the condition that the manufacturers of Human Placental Extract and its formulations for human use shall maintain meticulous details and traceability of the donors of the Placenta so as to ensure that the Placenta is collected from the donors who are free from HIV, HBsAg, HCV and other viruses"
- **Decision: reader 1.**
- Why: Both copied the who and the two exceptions correctly. Reader 2 went on into the donor-record condition, which is a duty on manufacturers. Scope is a short string for who, use, form or exception. The condition is quoted in label_note.

### 3. GSR-520E-2013, legal_section

- Reader 1: null
- Reader 2: "26A"
- **Decision: reader 1.**
- Why: Page 3: 'on the basis of the recommendations of the Drugs Technical Advisory Board, the Central Government hereby revokes the notification G.S.R. 379(E)'. No section is named. 26A is printed once, for the earlier suspension. Same rule as G.S.R. 418(E).

### 4. GSR-520E-2013, scope

- Reader 1: "for human use"
- Reader 2: "for human use is allowed to be manufactured for sale, sale and distribution subject to the condition that the manufacturers shall mention the following on their package insert and promotional literature of the drug"
- **Decision: reader 1.**
- Why: For an order that lifts another, scope is what is lifted: 'for human use'. The rest of reader 2's string is the opening of a list of label duties (two conditions, four advice points) and stops before any of them. The conditions are in label_note.

### 5. SO-4595E-2026, drugs

- Reader 1: "fixed dose combinations containing Chlorpheniramine Maleate and Phenylephrine Hydrochloride"
- Reader 2: "all formulations of fixed dose combinations containing Chlorpheniramine Maleate and Phenylephrine Hydrochloride"
- **Decision: reader 2.**
- Why: Page 3 prints 'restricts the manufacture, sale or distribution of all formulations of fixed dose combinations containing ...'. 'All formulations of' says how far the order reaches and is part of the drug phrase, like 'and its formulations' elsewhere. Ingredients were the same in both.

### 6. SO-4595E-2026, scope

- Reader 1: "shall not be used in children below four years of age"
- Reader 2: "subject to the condition that the manufacturers of such drugs shall mention the warning “fixed dose combination shall not be used in children below four years of age” on the label and package insert or the promotional literature of the drug"
- **Decision: reader 1.**
- Why: The limit on who is 'shall not be used in children below four years of age'. Reader 2 also copied where the warning must be printed, which is a duty on manufacturers. Kept in label_note.

### 7. SO-1717E-2025, drugs

- Reader 1: "fixed dose combination of Chlorpheniramine Maleate + Phenylephrine Hydrochloride"
- Reader 2: "all formulations of fixed dose combination of Chlorpheniramine Maleate + Phenylephrine Hydrochloride"
- **Decision: reader 2.**
- Why: Page 2 prints 'restricts the manufacture, sale or distribution of all formulations of fixed dose combination of ...'. Same rule as S.O. 4595(E). Ingredients were the same in both.

### 8. SO-1717E-2025, scope

- Reader 1: "shall not be used in children below four years of age"
- Reader 2: "subject to the following condition, that the manufacturers shall mention the warning “fixed dose combination shall not be used in children below four years of age” on the label and package insert or the promotional literature of the drug"
- **Decision: reader 1.**
- Why: Same rule as S.O. 4595(E).

### 9. SO-3266E-2024, scope

- Reader 1: "in adults for the symptomatic treatment of osteoarthritis rheumatoid arthritis and ankylosing spondylitis"
- Reader 2: "subject to the following conditions, namely:— (i) Naproxen shall be in an enteric coated form. (ii) The FDC shall be indicated in adults for the symptomatic treatment of osteoarthritis rheumatoid arthritis and ankylosing spondylitis, in patients who are at risk for developing non-steroidal anti-inflammatory drug (NSAID)-associated gastric and/or duodenal ulcers, to reduce the risk of developing gastric and duodenal ulcers and as per treatment guidelines. (iii) Bioequivalence of this FDC shall be demonstrated with the internationally available innovator’s FDC within one year time."
- **Decision: new value.** "Naproxen shall be in an enteric coated form; in adults for the symptomatic treatment of osteoarthritis rheumatoid arthritis and ankylosing spondylitis, in patients who are at risk for developing non-steroidal anti-inflammatory drug (NSAID)-associated gastric and/or duodenal ulcers"
- Why: Pages 2 and 3. Reader 1 stopped before 'in patients who are at risk for developing ... ulcers', which is part of who, and left out the form in condition (i). Reader 2 copied all three conditions, including the bioequivalence duty. The settled value holds the form and the full who and use, copied word for word, joined with ';'.

### 10. SO-6091E-2025, scope

- Reader 1: "All oral formulations containing Nimesulide above 100 mg in immediate release dosage form"
- Reader 2: "All oral formulations containing Nimesulide above 100 mg in immediate release dosage form; for human use"
- **Decision: reader 1.**
- Why: Page 2: the quoted operative item does not say 'for human use'; those words are in the recital above it. Scope is copied from the operative part only, as for S.O. 1717(E) and 4595(E), which also print 'for human use' only in a recital.

### 11. SO-6161E-2018, drugs

- Reader 1: "Buclizine and its formulations"
- Reader 2: "Buclizine and its formulations for use in human beings"
- **Decision: reader 1.**
- Why: Page 2 is a running sentence, not a quoted item: 'of Buclizine and its formulations for use in human beings subject to the conditions'. In running sentences the drug phrase goes in text and the use goes in scope. Both readers did this for S.O. 3068, 3074 and 3080 of 2026.

### 12. SO-6161E-2018, scope

- Reader 1: "Not to be used as appetite stimulant"
- Reader 2: "for use in human beings subject to the conditions that the manufacturer shall label the container of Buclizine and its formulation and also mention in conspicuous manner on the package insert and promotional literature of Buclizine and its formulation with the words “Not to be used as appetite stimulant”"
- **Decision: new value.** "for use in human beings; Not to be used as appetite stimulant"
- Why: The operative sentence gives both who ('for use in human beings') and the limit on use ('Not to be used as appetite stimulant'). Reader 1 had only the second. Reader 2 had both, inside a long copy of the labelling duty. The settled value keeps the two short phrases as printed.

### 13. GSR-255E-2021, scope

- Reader 1: "for internal use except for preparations meant for meter dose inhalers and dry powder inhalers"
- Reader 2: "[excluding Fixed Dose Combination of Tamsulosin HCI 0.4 mg (as film coated modified release tablet) + Deflazacort 30mg in hard gelatin capsule] for internal use except for preparations meant for meter dose inhalers and dry powder inhalers"
- **Decision: reader 2.**
- Why: Page 3, item 14. The bracket 'excluding Fixed Dose Combination of Tamsulosin HCI 0.4 mg ... + Deflazacort 30mg ...' is an exception, and it is the one thing this order changes. Exceptions belong in scope, as in G.S.R. 418(E).

### 14. GSR-607E-2026, scope

- Reader 1: "packed and sold in packings or bottles of more than 30 milliliters"
- Reader 2: "All oral formulations containing more than 12% alcohol v/v (Ethyl Alcohol) packed and sold in packings or bottles of more than 30 milliliters"
- **Decision: reader 2.**
- Why: Page 3, entry 52. Form ('oral formulations'), strength and pack size are all limits. The shortest printed string holding them is the whole entry, as for S.O. 6091(E). Reader 1 had only the pack size.

## Dev: drug text reworded in six documents

S.O. 4425, 4578, 4596, 4637, 4651 and 4703 of 2018 print "prohibits the manufacture for sale, sale or distribution for human use of drug fixed dose combination of X + Y". Reader 1 had only "X + Y" here but kept "fixed dose combination of" in the test documents. By rule 3 the text now starts with "fixed dose combination of". Ingredients did not change, and scoring uses ingredients.

## Action, rule 3a, whole set

| Action | Documents | Printed basis |
|---|---|---|
| prohibit (32) | test: G.S.R. 218, 499, 910, 498, 180, 390; S.O. 3284, 4338, 5633, 3448, 6091, 2607, 3342, 3348, 3393, 3068, 3074, 3080. dev: G.S.R. 82, 885 and the 12 batch orders of 2018 and 2019 | "hereby prohibits", or a new entry in the list of banned drugs |
| suspend (4) | G.S.R. 377, 378, 379, 752 | "hereby suspends" |
| restrict (5) | S.O. 4595, 1717, 3266, 6161; dev G.S.R. 411 | "restricts", "regulates ... subject to the conditions", "shall be manufactured ... in the manner specified below" |
| revoke (3) | G.S.R. 520; S.O. 697, 476 | "revokes", "rescinds" |
| amend (2) | G.S.R. 418, 255 | "hereby amends item No. (4)", "for item 14 ... shall be substituted" |
| correct (2) | G.S.R. 733, 423 | heading CORRIGENDUM; wrong words replaced |
| draft (3) | S.O. 2298, 4996; dev G.S.R. 745 | "draft notification", "draft rules" |
| none (7) | G.S.R. 45, 425, 600, 95, 607; dev G.S.R. 258, S.O. 722 | schedules, new-drug rule, delegation, board |

Borderline cases. Both readers chose the same action in all of the test ones.

- **G.S.R. 418(E) and 255(E), amend.** Each keeps a ban and takes something out of it (two uses of placental extract; tamsulosin + deflazacort). One could call that a partial revoke. Both are treated the same way because the banned item itself stays in force.
- **G.S.R. 180(E) and 390(E), prohibit.** They add entries to G.S.R. 577(E), the import list. Rule 3a names only 578(E). The mechanism is the same and a new ban results, so they are treated like G.S.R. 885(E).
- **G.S.R. 423(E), correct.** Headed NOTIFICATION, but it only repairs an amendment number and a reference. "None" is the alternative.
- **S.O. 476(E), revoke.** The page does not say what the earlier order did. The label rests on "rescinds".
- **S.O. 2607(E), prohibit.** Clause (a) bans the stated use and clause (b) adds a label warning. The ban decides.
- **S.O. 6161(E), restrict.** The verb is "regulates". A recital speaks of prohibiting one use, but the order only asks for a label warning.
- **S.O. 3266(E), restrict.** The Hindi operative verb reads as prohibits. English followed.
- **G.S.R. 607(E), none.** A schedule change that also narrows an exemption. "Restrict" is the alternative.
- **G.S.R. 745(E), draft.** The final version would be "none" (a schedule change). Draft rules are labelled draft whatever their subject.
- **G.S.R. 411(E), dev, restrict.** The file name calls it a prohibition. The order sets six conditions on who may make and sell Oxytocin.

## Second look at every scan

All 23 pages of the 14 test scans were opened again, whether or not the readers agreed. Number, order date, masthead date and drug names were read from the print. **No agreed value was overturned.**

| Document | Number | Order date | Masthead date | Drugs as printed |
|---|---|---|---|---|
| GSR-218E-2011 | G.S.R. 218(E) | 2011-03-16 | 2011-03-16 | Gatifloxacin; Tegaserod |
| GSR-377E-2013 | G.S.R.377 (E) | 2013-06-18 | 2013-06-18 | Flupenthixol + Melitracen |
| GSR-378E-2013 | G.S.R. 378(E) | 2013-06-18 | 2013-06-18 | Analgin |
| GSR-379E-2013 | G.S.R. 379(E) | 2013-06-18 | 2013-06-18 | Pioglitazone |
| GSR-418E-2011 | G.S.R. 418(E) | 2011-05-30 | 2011-05-30 | Human Placental Extract |
| GSR-499E-2008 | G.S.R. 499(E) | 2008-07-04 | 2008-07-05 | Diclofenac |
| GSR-520E-2013 | G.S.R. 520(E) | 2013-07-31 | 2013-07-31 | Pioglitazone |
| GSR-752E-2011 | G.S.R. 752(E) | 2011-10-12 | 2011-10-12 | Letrozole |
| GSR-910E-2010 | G.S.R. 910(E) | 2010-11-12 | 2010-11-12 | Rosiglitazone |
| GSR-733E | G.S.R. 733(E) | 2011-09-29 | 2011-09-29 | none named |
| GSR-45E-2011 | G.S.R. 45(E) | 2011-01-24 | 2011-01-24 | none named |
| GSR-425E | G.S.R. 425(E) | 2011-06-02 | 2011-06-02 | none named |
| GSR-423E-2009 | G.S.R. 423(E) | 2009-06-16 | 2009-06-16 | none named |
| GSR-600E-601E-2002 | G.S.R. 600(E) | 2002-08-27 | 2002-08-27 | none named |

What could mislead a reader of these pages:

- **G.S.R. 600(E):** the Hindi date line has lost its first digit and reads "7 अगस्त, 2002". The English line and the masthead both print 27.
- **G.S.R. 378(E) and 379(E):** the Hindi prints section "26 के", without the letter for A. The English prints 26A.
- **G.S.R. 499(E):** order dated 4 July 2008, masthead 5 July 2008.
- **G.S.R. 520(E):** skewed pages with broken letters. The second look read "Pioglitazone" and both numbers without doubt.
- **G.S.R. 733(E):** names two earlier numbers, 426(E) and 263(E). Only 426(E) is corrected.

## Dev documents

- G.S.R. 82(E), S.O. 722(E) and G.S.R. 885(E) were checked on the page images. All values hold.
- The text layer of G.S.R. 885(E) is poor machine reading of a scan ("Rirnonabant" for Rimonabant). `docset.json` marks it `text_layer: true`, so a text baseline will do badly there for that reason.
- The other 15 were checked against the PDF text: number, order date, masthead date (or its absence), every drug text and ingredient, and every acted-on number with its date were found as labelled.

## Text check on digital documents

The same check was run on the 26 digital test documents. Everything was found except one string: the strength "more than 12% v/v" in G.S.R. 607(E), which is put together from the printed "more than 12% alcohol v/v". The pages behind the ten digital differences were opened. The other 19 digital documents rest on two agreeing readings, one from the image and one from the text, plus this check.

## Limits

- All three readers are AI. A person should go through the check page before anyone writes "checked by a person".
- Scope is the least certain field (31 of 40 agreed). Its length is a matter of rule, not only of reading. Report it apart from the other fields.
- The two null sections (G.S.R. 418(E) and 520(E)) are a rule choice. A system that answers 26A there has read a section that is on the page, but for the earlier order.
- The readers saw document ids and some source file names, which hint at number, year and subject.
