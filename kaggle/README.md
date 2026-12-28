# Reading pages with Patram 1.5

Two things live here: a notebook that reads **your own** pages, and the scripts of our own measured runs.

## Read your own page

**No graphics card:** `read_your_own_page.ipynb`, made for a free Kaggle session.
1. In Kaggle: *Create > Import notebook*, choose this file, then set the accelerator to **GPU T4 x2** and the internet to **on**.
2. Accept the terms on [the model page](https://huggingface.co/bharatgenai/Patram1.5-7B), then add your own Hugging Face read token under *Add-ons > Secrets* as `HF_TOKEN`. The notebook never prints it.
3. *Add Input > Upload* your PDFs or pictures, press *Run All*. A 2011 gazette page comes first, then your files. Reports and JSON are in the Output tab.

**With an NVIDIA card:** install torch and torchvision for your card, then

```
pip install transformers==4.57.6 accelerate einops pillow pypdfium2 bitsandbytes==0.51.0
export HF_TOKEN=...            # your own token; in PowerShell: $env:HF_TOKEN = "..."

python read_page.py order.pdf --html report.html            # one card with more than 20 GB (for example 24 GB), or two cards: 16 bits
python read_page.py order.pdf --html report.html --4bit     # one T4 or another card with 16 GB: 4 bits
python read_page.py order.pdf --pages 2-3 --json out.json   # chosen pages, answer as JSON
python read_page.py front.jpg back.jpg --lang hi            # pictures of one document, table in Hindi
python read_page.py data/pages/GSR-82E-2011_p1.png --reader cache    # one of our own pages with its saved answer, no card needed
```

`--model-files FOLDER` uses files you already have. The command ends with 0 when every field is accepted, 3 when a person is needed, 2 on an error.
On Kaggle's two T4 cards the notebook took 30 to 40 seconds a page for both readings, after about three minutes to start (28 December 2026). We gave it two
old scans from outside our test, G.S.R. 395(E) of 1999 and G.S.R. 780(E) of 2003, and a made-up school notice. All 11 values it accepted on the scans are
what the pages print, 5 went to a person, and the notice got no answer about any drug. We have not run it on a 24 GB card. Measured accuracy is in `results/`.

**How it decides.** The two readings, the comparison and the checks are the functions that `evaluate.py` scores (`rokpatra/readers.py`, `gate.py`).
One step comes on top, because people hand in anything (`rokpatra/onepage.py`): it takes answers back when

| What it sees | What you get |
|---|---|
| the picture is empty or too faint | no answer at all, whatever the model wrote |
| no reading has a gazette number (S.O., G.S.R.) | no answer about drugs; the rest is for a person |
| the order uses the powers of another law | no answer about drugs; number and dates stay |
| a ban, but the copied text names no law | everything about the drug is for a person |

`read_page.py` also runs Tesseract on the pages when it is installed, as our test does; the notebook installs it. Without it that look is left out
(`document.ocr` in the JSON is then false), and an order in the middle of a gazette, where the Hindi on the page belongs to the next order, has its number sent to a person.

It never adds an answer. What it took back, and the status before, is in the JSON under `document.held`. The rest of the JSON has the shape of the
server's `/api/read` answer.

Three things send the whole document to a person even when all eight values are accepted. They are said above the values and are in the JSON under `document.remarks`:
- a PDF has more pages than were read;
- the PDF's own text shows more than one order on the pages. Only the first is read. A scan has no such text, so every answer says that only the first order is read;
- neither the gazette's date line nor a Hindi number was read. A letter or press note that quotes an order looks like this.

**It cannot catch** an order that both readings invent in the same words on a page that is not empty, or a letter that also copies the gazette's heading.

The notebook is written by `python scripts/make_judge_notebook.py`. Change it there. `tests/test_read_page.py` runs its cells with a stand-in for the model.

# Our own runs on Kaggle

Everything below is private: one dataset with our pages, one kernel that runs Patram 1.5, one that runs the OCR baseline.
Nothing in this folder uploads by itself. The answers come back as files and `python evaluate.py` scores them on any PC.

| File | What it does |
|---|---|
| `run_patram.py` | Reads every document twice (A: fields as JSON, B: printed words copied) on GPU T4 x2 |
| `run_baselines.py` | Tesseract English on the same images, on a CPU kernel; also checks that the benchmark pages look on Kaggle as they are listed |
| `read_your_own_page.ipynb` | The notebook above. It is not part of our runs |
| `kernel-metadata.*.json` | Kernel settings. `scripts/pack_kaggle.py` copies them into the push folders |

## Order of work

1. **Damaged pages, once.** `data/stress_manifest.json` starts with damaged copies of development pages only. The real set:
   `python scripts/make_stress.py --set test_digital`. It keeps the development cases. Look at a few pictures, change nothing.
   This step needs the gazette PDFs, which are not in the repository; `scripts/fetch_gazettes.py`, `scripts/fetch_scans.py` and
   `scripts/fetch_text_copies.py` get them from the official sites. The damaged pages of our run are already in `data/stress/`, so you can
   go on with step 2.
2. **Pack.** `python scripts/pack_kaggle.py --jobs dev` builds `kaggle_pack/ds` (the dataset) and
   `kaggle_pack/push/{patram,baselines}`. Gold answers and labels are never packed; the script refuses them, and
   anything that looks like a key. The 150 benchmark questions go along as `data/public_questions.jsonl`: question, wanted format and
   pages from `data/public_items.jsonl`, without the benchmark's answers.
3. **Upload the dataset.** First time `kaggle datasets create -p kaggle_pack/ds --dir-mode zip`, later
   `kaggle datasets version -p kaggle_pack/ds --dir-mode zip -m "..."`. Datasets are private unless `-u` is given: do not give it.
   Wait until `kaggle datasets status paraslehana/rokpatra-work` says ready.
4. **Baseline kernel first** (`kaggle kernels push -p kaggle_pack/push/baselines`). It costs no GPU time. Look at `benchmark` in
   `baseline_summary.json`: `questions` must be 150 and `passed_over` 0. If pages look different there, see "Public benchmark" below. Copy its
   `cache/ocr_*.jsonl` into `cache/`, also the ones for `stress` and `stress_dev`: our system uses this text for the notification number.
5. **Development run**: pack with `--jobs dev,stress_dev`, push (`kaggle kernels push -p kaggle_pack/push/patram`) and copy
   `cache/*.jsonl` into `cache/`. The clean development pages and their damaged copies must be read in the same precision as the test pages later.
6. **Threshold.** `python evaluate.py --choose-threshold`. It stops when one of these readings is missing.
7. **Freeze.** First look that `data/public_items.jsonl` is in place, then `python scripts/freeze.py`. From here on nothing may change: pages, gold
   answers, benchmark questions, prompts, threshold, and the code of the rules and the scoring. Push the commit with `data/hashes.json` before the test run
   starts. Its public time is the only proof of the order.
8. **Full run.** Pack again without `--jobs`, new dataset version, push again. Add `--resume` to carry the finished calls along.
9. **Collect.** `kaggle kernels output paraslehana/rokpatra-read-gazettes -p <folder>`, then copy `cache/*.jsonl` into `cache/`. Nothing goes into `data/`.
   `python evaluate.py` stops when a reading is missing and says which one. Run the kernel again with `--resume`, or use `--partial`; then every table says so.

**The same run on your own machine** (one card with more than 20 GB for 16 bits; `--jobs dev_4bit` for one T4):
`python scripts/pack_kaggle.py --jobs dev`, then `HF_TOKEN=... python kaggle/run_patram.py --input kaggle_pack/ds --out kaggle_out --jobs dev`.
The first folder is where the pack script puts its bundle.

On Windows set `PYTHONUTF8=1` before the Kaggle command. A kernel's title must turn into its id (`rokpatra read gazettes` ->
`rokpatra-read-gazettes`); the pack script checks this. A kernel started from the command line shows its output only when it ends.

## Model files

The kernel looks for these, in this order:

1. **Mounted files.** The output of the private kernel `rokpatra-weights`, listed under `kernel_sources`. No token is needed.
2. **A Hugging Face token** whose account has accepted the model's terms: the Kaggle secret `HF_TOKEN`, or a one-line file
   `hf_token.txt` in a private dataset of its own, deleted after the run. Never put it in the work dataset or in a script.
   We have not tested whether a kernel pushed from the command line keeps a secret that was attached in the browser.

The model is pinned to revision `02bef1fe7f87ee19288aacca852a7314567e3d96` with `transformers==4.57.6`. With mounted files the
revision in each cache line is the one the files were fetched from; the runner does not check it again.

## What a run does

- Jobs in order: `dev`, `test_scan`, `test_digital`, `stress`, `public`, `dev_4bit`. `stress_dev` runs only when it is asked for (`--jobs dev,stress_dev`); the threshold needs it.
- 16-bit over two cards first, then NF4 on one card for the last job. The vision tower, the adapter and `lm_head` stay unquantised, and the runner checks that.
- Each precision starts with one known development page. If the picture is not read, the run stops with an error.
- Greedy decoding set by hand, because the settings shipped with the model draw at random.
- One line per call is written at once, with the page, the reading, the prompt version and the log-probability of every token.
- It stops by itself before the time budget ends (500 minutes, `--budget-min`), after five failures in a row, or when an image differs from its hash.
- After a memory error the page is shown smaller (fewer crops) and that is written to `calls.jsonl`.

**Time.** The 40 test documents and 70 damaged copies, 220 readings, took 123.6 minutes on two T4 cards in 16 bits. Seconds per page, memory and the
4-bit comparison are in `results/tables.md`.

## Output

| File | Content |
|---|---|
| `cache/patram_<set>_fp16.jsonl`, `cache/patram_dev_nf4.jsonl` | the raw answers |
| `cache/ocr_<set>.jsonl`, `cache/ocr_x2_<set>.jsonl` | Tesseract on the page as it is, and on the page doubled in size. The better one on `dev` is the baseline |
| `public_passed_over.json` | benchmark questions that were left out, and why. It should be empty |
| `public_items.jsonl` | only when the bundle holds no list of questions: a new draw, with gold answers and hashes |
| `run_summary.json` | what was done, what was left, versions, 4-bit against 16-bit on the development documents |
| `calls.jsonl`, `failures.jsonl`, `smoke_<mode>.json` | tokens and memory per call, errors, the first test page |

## Public benchmark

RealDoc-Bench (`Extend-AI/RealDoc-Bench`), 150 questions, one per document, 75 tagged `scanned_form` and 75 not, seed 20261228,
documents of at most four pages, dataset commit `08dde9d2`. The questions were drawn once, on the CPU kernel, and are fixed in
`data/public_items.jsonl` with their wanted answer format, their answers and the hashes of document and page picture. The documents are
downloaded on Kaggle only. A page is read only when document and picture are exactly the listed ones.

If pages look different on Kaggle, a drawing library has changed there. Before the freeze: move `data/public_items.jsonl` away, pack, run the
CPU kernel (it then draws again, and commit and seed give the same 150 questions), and copy its `public_items.jsonl` into `data/`.

Both readings get the question and the wanted format, for example `Return exactly: page_number=<number>`. Values are compared key by key.
Case, spaces, quotes, thousands commas, and JSON instead of `key=value` do not count. Every digit and every word does. For a key that asks for a number, a
currency or percent sign does not count. An answer without the wanted keys is not accepted by any system. The comparison is our own, so the
result is not a leaderboard score.

# Shrutam-2 and spoken medicine names

A test of its own, apart from the pages: does Shrutam-2 write down a spoken medicine name well enough that the right one reaches the person?

| File | What it does |
|---|---|
| `data/voice_names.json` | 72 sentences in 10 languages: 66 with medicines from the registry, 6 with none. Chosen before any result |
| `run_voice_names.py` | One private T4 job. Sooktam 2 says every sentence in two voices, each is kept without noise and with light noise, Shrutam-2 writes down all 288 files |
| `kernel-metadata.voice_names.json` | The kernel settings. The model files come from the private kernel `rokpatra-voice-weights`, so no token is needed |
| `scripts/score_voice_names.py` | Counts on any PC with Node: the transcripts go through the matcher of the phone (`app/heard.js`). The measure is in its docstring |

Without the models: `python kaggle/run_voice_names.py --dry FOLDER`, then `python scripts/score_voice_names.py FOLDER`. This shows only that the steps fit together.
For Kaggle, put the content of `data/voice_names.json` in place of `__LIST__` in the script, because a kernel is a single file. Then
`kaggle kernels push -p <folder> --accelerator NvidiaTeslaT4`. The job writes one line after each file and stops by itself after 80 minutes; about 40 are expected.

**The speech is made by a computer.** It is clearer than a person in a shop, and Sooktam 2 may say a name badly. So the counts show how the parts work together,
and never how well Shrutam-2 hears people. The counting script puts this into every text that it prints.
