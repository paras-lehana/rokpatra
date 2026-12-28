"""Write kaggle/read_your_own_page.ipynb: the page reader for a free Kaggle session. Run: python scripts/make_judge_notebook.py

The notebook is made from this file so that its code can be read, changed and tested here. tests/test_read_page.py runs every
cell that needs no graphics card, with a stand-in for the model, and checks that the saved notebook is the one written here.
"""
import json
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "kaggle" / "read_your_own_page.ipynb"

# (kind, id, text). A code cell whose id starts with "kaggle-" works only on Kaggle; the test leaves it out.
CELLS = [
    ("markdown", "start", """# Read your own page with RokPatra

Patram 1.5 reads each page twice, code compares the two readings, and every value ends as **ACCEPTED**, **ASK A PERSON** or **NO ANSWER**.
Any document may go in. One that is not an Indian drug order should end without an answer about drugs.

**Before you press Run All**
1. On the right, under *Session options*: accelerator **GPU T4 x2**, internet **on**.
2. Open [the model page](https://huggingface.co/bharatgenai/Patram1.5-7B) with your Hugging Face account and accept its terms. Then in Kaggle: *Add-ons > Secrets*, add your read token under the name `HF_TOKEN` and attach it to this notebook. It stays in your account and is never shown here.
3. For your own pages: *Add Input > Upload*, then PDF, PNG, JPEG, TIFF or WebP files. One file is one document, and one document is one order: of a longer PDF the first 4 pages are read, and of several orders only the first. The answer says so."""),

    ("markdown", "settings-text", "**Settings.** The address of the code, and the folder where Kaggle puts your files."),
    ("code", "settings", """REPO = "https://github.com/OWNER/rokpatra"   # the address of the project
MY_FILES = "/kaggle/input"                   # everything you uploaded is found under this folder
SAVE_IN = "/kaggle/working/answers"          # the reports and the JSON answers, also in the Output tab"""),

    ("markdown", "code-text", "**The code.** Fetches the project and the packages it was made with. An attached dataset that holds the project is used instead of GitHub."),
    ("code", "kaggle-code", """import glob, os, subprocess, sys

attached = glob.glob("/kaggle/input/**/read_page.py", recursive=True)
CODE = os.path.dirname(attached[0]) if attached else "/kaggle/working/rokpatra"
if not attached and not os.path.isdir(CODE):
    if "OWNER" in REPO:
        raise RuntimeError("Put the address of the project into REPO in the cell above.")
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", REPO, CODE], check=True)
sys.path.insert(0, CODE)
import read_page
read_page.install_packages()"""),

    ("markdown", "token-text", "**Your token.** Taken from Kaggle Secrets into this session only."),
    ("code", "token", """if read_page.token_from_kaggle():
    print("The token is there.")
else:
    print("No secret named HF_TOKEN is attached. The next cell works only if the model files are attached as an input.")"""),

    ("markdown", "model-text", "**The model.** 15.5 GB. The files go to the local disk first, because loading straight from `/kaggle/input` is slow. This is the longest step."),
    ("code", "model", "model = read_page.load_model()"),

    ("markdown", "sample-text", "**One gazette page first.** G.S.R. 82(E) of 10 February 2011, a scan. It is one of our development pages, so it shows how the answer looks and proves nothing about accuracy."),
    ("code", "sample", """read_page.show(f"{CODE}/data/pages/GSR-82E-2011_p1.png", model, SAVE_IN)"""),

    ("markdown", "yours-text", "**Your files.** Each one with its table, and its report under the table. If you add files later, run only this cell again. For other pages of one file, add a cell with `read_page.show(\"/kaggle/input/.../file.pdf\", model, SAVE_IN, pages=\"5-6\")`."),
    ("code", "yours", """files = read_page.files_in(MY_FILES, most=20)
print(len(files), "files of yours" if files else "files of yours. Use Add Input > Upload, then run this cell again.")
for file in files:
    read_page.show(file, model, SAVE_IN)"""),

    ("markdown", "end", "ACCEPTED is about the reading, not about the medicine: it means that both readings gave the same value and no check spoke against it. Both readings can still be wrong in the same way. How often that happens is measured with `python evaluate.py`, and only the numbers in `results/` count."),
]


def notebook():
    cells = []
    for kind, name, text in CELLS:
        cell = {"cell_type": kind, "id": name, "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            cell |= {"execution_count": None, "outputs": []}
        cells.append(cell)
    return {"cells": cells, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"},
        "kaggle": {"accelerator": "nvidiaTeslaT4", "dataSources": [], "isGpuEnabled": True, "isInternetEnabled": True, "language": "python", "sourceType": "notebook"}},
        "nbformat": 4, "nbformat_minor": 5}


def text():
    return json.dumps(notebook(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    TARGET.write_text(text(), encoding="utf-8", newline="\n")
    print(f"{len(CELLS)} cells -> {TARGET}")
