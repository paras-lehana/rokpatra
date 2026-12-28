"""The fields that wait for a person, and what people said about them.

data/reviews.jsonl only grows. Every answer, every change and every undo is a new line; the newest line of a field
counts and the earlier ones stay as its history.
"""
import json
import os
import re
import threading
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher

from rokpatra.gate import ACCEPT, REVIEW
from rokpatra.normalise import FIELDS, LIST_FIELDS, canonical, check_format, find_refs, is_empty, is_invalid, norm, norm_date, norm_no
from rokpatra.parse import parse_combo
from rokpatra.readers import judge, sha256

CHOICES = ("a", "b", "other", "unreadable", "undo")
MAX_TYPED, MAX_NAME = 4000, 60
MONTHS = "January February March April May June July August September October November December".split()
ACTION_WORDS = {"prohibit": "Prohibits", "suspend": "Suspends", "restrict": "Restricts", "revoke": "Cancels an earlier order",
                "amend": "Changes an earlier order", "correct": "Corrects an earlier order", "draft": "Draft, not in force",
                "none": "Not about stopping a drug"}


class BadAnswer(ValueError):
    """The answer cannot be saved. The message is shown to the person who gave it."""


class BrokenHistory(Exception):
    """data/reviews.jsonl has a line that cannot be read. Skipping it would lose a person's answer without a word."""


# ---------------------------------------------------------------- showing two readings
def _day(value):
    iso = norm_date(value)
    if not iso or is_invalid(iso):
        return str(value or "no date")
    year, month, day = map(int, iso.split("-"))
    return f"{day} {MONTHS[month - 1]} {year}"


def _drug(drug):
    if not isinstance(drug, dict):
        return str(drug)
    names = [" ".join(filter(None, (i.get("name"), i.get("strength")))) for i in drug.get("ingredients") or []]
    return " + ".join(names) or str(drug.get("text"))


def as_text(field, value):
    """A value as a person reads it. Lists have one entry per line. '' means that the page does not give it."""
    if is_empty(field, value):
        return ""
    if field in ("order_date", "publication_date"):
        return _day(value)
    if field == "action":
        return ACTION_WORDS.get(norm("action", value), str(value))
    if field in LIST_FIELDS and isinstance(value, list):
        return "\n".join(_drug(v) if field == "drugs" else f"{v['notification_no']} of {_day(v['date'])}" for v in value)
    return str(value)


def _aligned(a, b):
    """(piece of a, piece of b, same?) in reading order. Upper and lower case count as the same, as they do in gate.py.

    A model that repeats itself gives very long answers. Those are compared roughly, because an exact comparison takes
    minutes. Roughly means that more is marked than needed, never less."""
    low = lambda parts: [p.lower() for p in parts]
    pairs = SequenceMatcher(None, low(a), low(b), autojunk=len(a) * len(b) > 100_000)
    return [(a[i1:i2], b[j1:j2], op == "equal") for op, i1, i2, j1, j2 in pairs.get_opcodes()]


def mark(a, b, whole=False):
    """([[piece, differs], ...] of a, the same of b). Words are lined up first, then the letters inside a changed word.

    An empty piece that differs means: the other reading has something here and this one has nothing.
    whole=True is for a fixed choice, such as the action: it is the same or it is not, letters mean nothing there."""
    if whole or a.lower() == b.lower():
        return [[a, whole and a != b]], [[b, whole and a != b]]
    left, right = [], []
    words = lambda text: re.findall(r"\s+|\S+", text)
    for wa, wb, same in _aligned(words(a), words(b)):
        wa, wb = "".join(wa), "".join(wb)
        close = not same and max(len(wa), len(wb)) < 300 and SequenceMatcher(None, wa.lower(), wb.lower(), autojunk=False).ratio() >= 0.6
        for pa, pb, equal in _aligned(wa, wb) if close else [(wa, wb, same)]:
            left.append([pa, not equal])
            right.append([pb, not equal])
    return left, right


# ---------------------------------------------------------------- the queue
def _pages(base, slot):
    """File names of the pages that were read, or None when a page image is no longer the one that was read."""
    images = (slot.get("A") or slot["B"])["images"]
    files = [base / "data" / "pages" / im["path"].rsplit("/", 1)[-1] for im in images]
    same = all(f.is_file() and sha256(f.read_bytes()) == im["sha256"] for f, im in zip(files, images))
    return [f.name for f in files] if same else None


def build_queue(base, saved, made_up=False):
    """Every field that the checks sent to a person, in document order.

    The value the checks would have picked is left out on purpose: the person must read the page, not agree with us."""
    cases, items, count, remarks = saved.runs.get(saved.main, {}), [], Counter(), list(saved.remarks)
    for doc in json.loads((base / "data" / "docset.json").read_text(encoding="utf-8")):
        doc_id = doc["doc_id"]
        slot = cases.get((doc_id, "clean"))
        if not slot:
            continue
        pages = _pages(base, slot)
        if pages is None:
            remarks.append(f"{doc_id} is left out: a page picture is missing or has changed since it was read.")
            continue
        count["documents"] += 1
        for field, got in judge(slot, saved.thresholds).items():
            count[got["status"]] += 1
            if got["status"] == REVIEW:
                a, b = mark(as_text(field, got["a"]), as_text(field, got["b"]), whole=field == "action")
                items.append({"doc_id": doc_id, "field": field, "pages": pages, "reasons": got["reasons"], "readings": [r.lower() for r in "AB" if r in slot],
                              "a": got["a"], "b": got["b"], "marked": {"a": a, "b": b}, "history": []})
    counts = {"documents": count["documents"], "accepted": count[ACCEPT], "review": count[REVIEW],
              "unanswered": count.total() - count["documents"] - count[ACCEPT] - count[REVIEW]}
    return {"made_up": made_up, "run": saved.main, "counts": counts, "actions": ACTION_WORDS, "remarks": remarks, "items": items}


def with_history(queue, history):
    """The same queue with what people have answered so far."""
    return {**queue, "items": [{**i, "history": history.get((i["doc_id"], i["field"]), [])} for i in queue["items"]]}


def is_answered(item):
    return bool(item["history"]) and item["history"][-1]["choice"] != "undo"


# ---------------------------------------------------------------- answers
def _typed(field, text):
    """What a person typed, in the shape the field has everywhere else. None means "the page does not give this"."""
    if text is None or (isinstance(text, str) and text.strip() and is_empty(field, text)):
        return [] if field in LIST_FIELDS else None
    if not isinstance(text, str) or not text.strip():
        raise BadAnswer("Type what the page says, or say that the page does not give it.")
    if len(text) > MAX_TYPED:
        raise BadAnswer(f"That is too long. The limit is {MAX_TYPED} letters.")
    if field == "drugs":
        return [{"text": line.strip(), "ingredients": parse_combo(line)} for line in text.splitlines() if line.strip()]
    if field == "acts_on":
        return canonical(field, [ref for line in text.splitlines() if line.strip() for ref in _orders(line)])
    return canonical(field, text.strip())


def _orders(line):
    """The earlier orders in one typed line. A line or a date that we do not understand is refused, not dropped."""
    refs = find_refs(line)
    if not refs or (any(r["date"] is None for r in refs) and len(re.findall(r"\d+", line)) > len(refs)):
        raise BadAnswer(f"We cannot use the line “{line.strip()[:80]}”. Type the number and the date, for example S.O. 4616(E), 7 September 2018.")
    return refs


def _slip(field, value):
    """True for a typed value that no order can have: a number without G.S.R. or S.O., or a year far from our orders."""
    if field == "notification_no":
        return bool(value) and not re.match(r"[A-Z]", norm_no(value))
    return field in ("order_date", "publication_date") and bool(check_format(field, value))


def _name(body, key):
    value = body.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NAME:
        raise BadAnswer(f"Say who is checking: a name and a role, each at most {MAX_NAME} letters.")
    return " ".join(value.split())


def answer_line(item, body, run):
    """The line to save for one answer. For "a" and "b" the value comes from our own copy of the reading, not from the sender."""
    choice, field = body.get("choice"), item["field"]
    if choice not in CHOICES:
        raise BadAnswer("Choose one of: " + ", ".join(CHOICES) + ".")
    if choice in ("a", "b") and choice not in item["readings"]:
        raise BadAnswer(f"There is no reading {choice.upper()} of this page.")
    if choice == "undo" and not is_answered(item):
        raise BadAnswer("There is no answer to undo here.")
    value = item[choice] if choice in ("a", "b") else _typed(field, body.get("value")) if choice == "other" else None
    if is_invalid(norm(field, value)) or (choice == "other" and _slip(field, value)):
        raise BadAnswer("We cannot use this as it is. Type the full value as the page gives it, for example "
                        + {"notification_no": "S.O. 4616(E)", "acts_on": "S.O. 4616(E), 7 September 2018", "legal_section": "26A",
                           "drugs": "Nimesulide 200 mg + Paracetamol"}.get(field, "7 September 2018") + ".")
    return {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "doc_id": item["doc_id"], "field": field, "choice": choice,
            "value": value, "text": as_text(field, value), "reviewer": _name(body, "reviewer"), "role": _name(body, "role"), "run": run}


class Reviews:
    """data/reviews.jsonl. Lines are only ever added."""

    def __init__(self, path):
        self.path, self._lock = path, threading.Lock()

    def history(self):
        """{(doc_id, field): [line, ...]}, oldest first."""
        out = {}
        if self.path.exists():
            with open(self.path, encoding="utf-8") as f:
                for n, text in enumerate(f, 1):
                    if not text.strip():
                        continue
                    try:
                        line = json.loads(text)
                        out.setdefault((line["doc_id"], line["field"]), []).append(line)
                    except (ValueError, TypeError, KeyError):
                        raise BrokenHistory(f"Line {n} of data/{self.path.name} is broken. Mend it, then open this page again.") from None
        return out

    def add(self, line):
        data = (json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock, open(self.path, "ab+") as f:
            if f.tell():
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":                                  # a line added by hand; ours must not run into it
                    data = b"\n" + data
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
