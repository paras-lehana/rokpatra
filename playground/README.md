# The same check, without code

`rokpatra_workflow.json` is a workflow for the builder at playground.bharatgen.com. It lets anyone try the idea on one gazette page:
two separate readings by Patram, a comparison by plain rules, and a person at the end.

**Open it:** in the workflow builder choose **Import...** and pick the file, or **Share**, paste the text under "Or paste one", **Open it**.
Then add a gazette page or PDF to the first block and run it.

| Block | What happens |
|---|---|
| Gazette notification | You add the file. The kind of document is not checked |
| Reading A: fill the fields | Patram fills number, dates, section, action, drugs, scope and earlier orders |
| Reading B: copy the printed words | Patram copies the number, dates, words of the order, each drug and the Hindi number |
| Compare the two readings | 14 rules in code: both readings agree on number, dates, section and drugs; the action (ban, suspend, lift, amend) fits the copied words; the Hindi number has the same digits; the order is not dated after its publication |
| A person looks at the page | Always. The person sees both readings, can correct them, and approves or turns them down |

Any rule that does not hold, or cannot be checked because something was not read, gives "Marked for human review". Two empty answers
never count as agreement. "Passes every check" means the two readings agree. It does not mean that the order was read correctly.

**Limits**

- One Extract block reads the first 8 pages of a file. For a batch gazette, cut out the pages of one order first.
- The Playground gives no token probabilities, so that rule of our full check is missing here.
- Both readings are Extract blocks, because the answer of a Chat block cannot be compared by a rule. They are more alike than the two
  prompts of the full run (`rokpatra/prompts.py`), so they can share a mistake more easily.
- An order that names no drug is always marked, because there is no drug name to compare. So is an order whose action is `restrict`,
  `correct`, `draft` or `none`: a simple word search cannot confirm those.
- Scope and earlier orders are read once and not compared. The person has to look at them.
- In the version of the site we read, an Extract block costs 5 credits by default, so one run costs about 10. Check and Review are free.

**Using an answer in the evaluation.** Chat takes at most two pages. Send them with the text of `PROMPT_A` or `PROMPT_B` in Chat, and save the raw reply as one line of
`cache/<run>.jsonl`, in the shape of the lines already there, with `"source": "playground"` and `"tokens": null`. Chat has its own, higher credit cost.

**What was checked.** The file was run through the site's own import and rule code, saved on 28 December 2026, outside the site:
it imports with no problems, all 14 rules are kept, made-up readings that agree pass, and each difference we tried (19 cases) is marked.
It has not been run on the site with a real page.
