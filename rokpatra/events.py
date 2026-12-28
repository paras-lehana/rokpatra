"""The legal status of one order's subject on a given day, worked out from dated events. No model takes part in this.

An event: {event_id, date, effective, notification_no, action, subjects:[{key, ...}], acts_on, source, read_by, status, note}.
`key` is the order under which the ban is known today: "S.O. 4471(E)|2018-09-07", with "#2" for the second item of a list order.
The 2016 order for the same combination carries the 2018 key too, so one chain tells the whole story.
A number alone is never a key, because numbers start again every year.
A subject can carry its own `effect` (a status) and `what` (the chain line), for an order that does different things to its items:
a correction that swaps one drug name for another ends the ban on the first wording and starts it on the second.
"""

# What each event does to the status. None means: it is part of the story but changes nothing by itself.
EFFECT = {
    "prohibit": "prohibited", "suspend": "suspended", "restrict": "restricted", "revoke": "allowed_again",
    "quash": "allowed_again", "stay": "stayed", "restore": "prohibited", "unclear": "unknown",
    "amend": None, "correct": None, "draft": None, "none": None, "notice": None,
}
# First words of a chain line ("what"). lookup.py and app/engine.js read the status on an earlier day from these.
WHAT = {
    "prohibit": "Prohibited", "suspend": "Suspended", "restrict": "Restricted", "revoke": "Withdrawn", "quash": "Quashed",
    "stay": "Stayed", "restore": "Ban restored", "unclear": "Not settled", "amend": "Changed", "correct": "Corrected",
    "draft": "Draft", "none": "Noted", "notice": "Noted",
}


def make_key(notification_no, date, item=None):
    return f"{notification_no}|{date}" + (f"#{item}" if item else "")


def _touches(event, subject_key):
    """An event on the whole order also touches each of its items."""
    order = subject_key.split("#")[0]
    return any(s.get("key") in (subject_key, order) for s in event.get("subjects", []))


def _day(event):
    return event.get("effective") or event["date"]


def effect_on(event, subject_key):
    """What an event does to one entry: the item's own effect when it has one, otherwise that of the action."""
    own = next((s["effect"] for s in event.get("subjects", []) if s.get("key") == subject_key and s.get("effect")), None)
    return own or EFFECT[event["action"]]


def held_back(event, chain):
    """True for an order printed before a court stayed it, when the day it was to take force comes while the stay still runs.
    That day changes nothing: the stay holds. `chain` is sorted by day."""
    if not EFFECT[event["action"]]:
        return False
    before = [e for e in chain if _day(e) < _day(event) and EFFECT[e["action"]]]
    return bool(before) and before[-1]["action"] == "stay" and event["date"] < _day(before[-1])


def status_on(subject_key, date, events):
    """-> {status, since, chain, open_questions}. Status is None when nothing had happened yet on that day."""
    mine = [e for e in events if _touches(e, subject_key)]
    mine.sort(key=lambda e: (_day(e), e["date"]))
    chain = [e for e in mine if _day(e) <= date]
    status, since, questions, settled, legal = None, None, [], None, set()
    for e in chain:
        new = None if held_back(e, chain) else effect_on(e, subject_key)
        if new:
            if new != status:
                since = _day(e)
            status, settled = new, len(questions)
        if e.get("open_question"):
            questions.append(e["open_question"])
            if e.get("read_by") == "court-record" or e["action"] == "unclear":
                legal.add(e["open_question"])
        elif e.get("status") == "review":
            questions.append(f"{e.get('notification_no') or e['event_id']} of {e['date']} was read once and waits for a second reading.")
    if status not in ("unknown", "stayed"):     # a later clear order answers what an earlier case or unclear order left open, but not a doubt about what we read
        questions = [q for i, q in enumerate(questions) if i >= (settled or 0) or q not in legal]
    return {"status": status, "since": since, "chain": chain, "open_questions": list(dict.fromkeys(questions))}
