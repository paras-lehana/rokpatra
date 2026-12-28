"""The legal status of one order's subject on a given day, worked out from dated events. No model takes part in this.

An event: {event_id, date, effective, notification_no, action, subjects:[{key, ...}], acts_on, source, read_by, status, note}.
`key` is the order under which the ban is known today: "S.O. 4471(E)|2018-09-07", with "#2" for the second item of a list order.
The 2016 order for the same combination carries the 2018 key too, so one chain tells the whole story.
A number alone is never a key, because numbers start again every year.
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


def status_on(subject_key, date, events):
    """-> {status, since, chain, open_questions}. Status is None when nothing had happened yet on that day."""
    mine = [e for e in events if _touches(e, subject_key)]
    mine.sort(key=lambda e: (e.get("effective") or e["date"], e["date"]))
    chain = [e for e in mine if (e.get("effective") or e["date"]) <= date]
    status, since, questions, settled, legal = None, None, [], None, set()
    for e in chain:
        new = EFFECT[e["action"]]
        if new:
            if new != status:
                since = e.get("effective") or e["date"]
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
