"""Compare CDSCO's public list of gazettes with what we hold, and say in plain words what needs a look.

No network and no files here: scripts/watch_gazette.py fetches and saves, this module reads and compares.
Everything is sorted into three groups: likely relevant (a ban, a restriction or its lifting), not relevant, cannot tell.
"Cannot tell" is always listed. A page that could not be read is reported as such, never as "nothing new".
"""
import html
import re
from datetime import date, datetime, timedelta

from .normalise import find_dates
from .rules import extract_fields, split_orders

RELEVANT, NOT_RELEVANT, CANNOT_TELL = "likely relevant", "not relevant", "cannot tell"
BAN_ACTIONS = ("prohibit", "suspend", "restrict", "revoke")

# ---- one list page ---------------------------------------------------------------------------------------------------


def read_list(page):
    """HTML of one CDSCO list -> (rows, number of rows we could not read)."""
    rows, unread = [], 0
    for part in re.split(r"<tr\b[^>]*>", page, flags=re.I)[1:]:      # not <tr>...</tr>: a row left open would swallow the next one
        row = re.split(r"</(?:tr|table)\b", part, maxsplit=1, flags=re.I)[0]
        if "<td" not in row.lower():                    # the heading row
            continue
        cells = [_plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        link = re.search(r"""href=["'](/[^"']*download_file[^"']*)["']""", row)       # only an address on CDSCO's own site
        day = _listed_day(cells[2]) if len(cells) > 2 else None
        if link and day and cells[1]:
            rows.append({"title": cells[1], "listed_on": day, "path": html.unescape(link[1])})
        else:
            unread += 1
    return rows, unread


def _plain(cell):
    # Titles are English, or Hindi. Anything else is a damaged character left over from copying.
    text = re.sub(r"[\u00ad\u200b-\u200d\ufeff]", "", html.unescape(re.sub(r"<[^>]+>", " ", cell)))      # marks that nobody sees
    return re.sub(r"[^\x21-\x7e\u0900-\u097f]+", " ", text).strip()


def _listed_day(text):
    try:
        return datetime.strptime(text, "%Y-%b-%d").date().isoformat()
    except ValueError:
        return None


# ---- numbers and dates in a title --------------------------------------------------------------------------------------
_E = r"(?P<e>\s*\(\s*E\s*\)|\s?E\b)?"
_SERIES = r"(?<![A-Za-z])(?P<s>G\.?\s?S\.?\s?R|S\.?\s?O)[\s.]*(?:SO\s*)?(?:No\w?\.?\s*)?"
_FIRST = re.compile(rf"{_SERIES}(?P<n>\d{{1,5}})(?!\d){_E}", re.I)
_NEXT = re.compile(rf"\s*(?P<sep>,|and\b|&|to\b)?\s*(?:{_SERIES})?(?P<n>\d{{3,5}})(?!\d){_E}", re.I)
_DAY = re.compile(r"\d{1,5}\s?[./-]\s?\d{1,2}\s?[./-]\s?\d{2,4}")
_CITED = re.compile(r"\bvide\b|\bcase of\b|\b(?:to|of)\s*$", re.I)
_ITS_DATE = re.compile(r"\s*(?:dated|dt)\b", re.I)


def _series(printed):
    return re.sub(r"[^A-Z]", "", printed.upper())


def number(series, n, extraordinary=True):
    return f"{'G.S.R.' if series == 'GSR' else 'S.O.'} {n}{'(E)' if extraordinary else ''}"


def key(no):
    """'S.O. 4595(E)' -> ('SO', 4595)"""
    return _series(no.split("(")[0]), int(re.search(r"\d+", no)[0])


def _groups(text):
    """Runs of numbers such as 'S.O. 3285(E) to 3440(E)' or 'S.O. 4972,4973 4974' -> (start, end, [numbers])."""
    text, out, pos = _DAY.sub(lambda m: " " * len(m[0]), text), [], 0
    while (m := _FIRST.search(text, pos)):
        series = _series(m["s"])
        found, start, pos, has_e = [int(m["n"])], m.start(), m.end(), bool(m["e"])
        while (m := _NEXT.match(text, pos)):
            n = int(m["n"])
            if (m["s"] and _series(m["s"]) != series) or (not m["e"] and 1900 < n < 2100):
                break                                   # another series, or a year
            is_range = (m["sep"] or "").lower() == "to" and found[-1] < n <= found[-1] + 400
            found += range(found[-1] + 1, n + 1) if is_range else [n]
            pos = m.end()
        out.append((start, pos, [number(series, n, has_e) for n in found]))
    return out


def read_title(title, listed_on):
    """-> {orders: numbers of the order itself, date, dated: False when the title gives no date and `date` is the day of
    listing, cites: [{no|None, date|None}] other orders the title names}"""
    text = title.replace("_", " ")
    groups = _groups(text)
    start, end, numbers = groups[0] if groups else (0, 0, [])
    # "2027.01.05 Stay on S.O. 4616(E) dated 07.09.2018": a number with a date of its own is an earlier order.
    earlier = find_dates(text[:start]) and _ITS_DATE.match(text, end)
    own = [] if earlier or _CITED.search(text[:start]) else numbers
    cited = groups[1:] if own else groups
    head = text[:cited[0][0]] if cited else text
    printed = find_dates(head)
    day = printed[0] if printed else listed_on
    cites, cited_days = [], set()
    for i, (_, end, numbers) in enumerate(cited):
        stop = cited[i + 1][0] if i + 1 < len(cited) else len(text)
        near = (find_dates(text[end:min(stop, end + 30)]) or [None])[0]
        cited_days.add(near)
        cites += [{"no": n, "date": near} for n in numbers]
    # "Corrigendums to S.O. dated 07.09.2018" gives a date and no number.
    cites += [{"no": None, "date": d} for d in find_dates(text) if d != day and d not in cited_days]
    return {"orders": own, "date": day, "dated": bool(printed), "cites": cites}


# ---- what we hold ------------------------------------------------------------------------------------------------------


class OurData:
    """The orders in registry/events.jsonl and in the labelled documents of data/docset.json."""

    def __init__(self, events, labelled):
        self.orders, self.urls, drugs = {}, set(), set()
        for e in events:
            self.urls.add(e["source"].get("url"))
            drugs |= {i["name"].lower() for s in e["subjects"] for i in s.get("ingredients") or [] if len(i["name"]) > 4}
            if re.match(r"G\.S\.R\.|S\.O\.", e["notification_no"] or ""):
                self._add(e["notification_no"], e["date"], e["action"], e["read_by"] != "cdsco-list", e["source"].get("file"))
        for g in labelled:
            f = g["fields"]
            if f["notification_no"] and f["order_date"]:
                self._add(f["notification_no"], f["order_date"], f["action"], True, g["src"])
        self._drug = re.compile(r"\b(?:%s)\b" % "|".join(sorted(map(re.escape, drugs), key=len, reverse=True)), re.I) if drugs else None

    def _add(self, no, day, action, gazette_read, file):
        same = self.orders.setdefault(key(no), {})
        order = same.setdefault(day, {"no": no, "date": day, "actions": set(), "gazette_read": False, "files": set()})
        order["actions"].add(action)
        order["gazette_read"] |= gazette_read
        order["files"].add(file)

    def find(self, no, day):
        """Numbers start again every January, so number and year name one order. Titles often print the publication date
        and not the order date, so the day itself may differ, also across New Year. Without a date: every order with that number."""
        return [o for d, o in self.orders.get(key(no), {}).items() if day is None or d[:4] == day[:4] or abs(_days(d, day)) <= 31]

    def on(self, day):
        return [o for same in self.orders.values() for d, o in same.items() if d == day]

    def from_file(self, file):
        return [o for same in self.orders.values() for o in same.values() if file in o["files"]]

    def drugs_in(self, title):
        return sorted({m.lower() for m in self._drug.findall(title)}) if self._drug else []


def _is_ban(order):
    return bool(order["actions"] - {"none"})


def _days(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


# ---- does it matter? -----------------------------------------------------------------------------------------------------
_BAN_WORD = re.compile(r"prohib|\bban(?:s|ned|ning)?\b|restrict|revo[ck]|rescind|withdraw|\bsuspend|suspension of|cancel|quash|set aside|\bstay(?:ed)?\b|\bstop|discontinu|sec(?:tion)?\.?\s?(?:10|26)\s?A\b", re.I)
_OTHER_BAN = re.compile(r"animal testing|suspension and cancellation of licen", re.I)
_SALE_RULE = re.compile(r"\bsch(?:edule)?\s?(?:H|H1|H2|X)\b|section\s?26\s?B", re.I)
_OTHER_SUBJECT = re.compile(
    r"analyst|inspector|\bGA\b|medical devices?|\bMD[ORT]\b|\bMDT[OL]\b|\bMD rules|cosmetic|\bfees?\b|airport|\bports?\b|\bICDs?\b|"
    r"43A|\bDTAB\b|laborator|\b(?:CDL|CDTL|RDTL|NIB)\b|clinical trial|clinical research|\bBA\b.{0,5}\bBE\b|QR code|bar code|shelf life|"
    r"brand|jan vishwas|compounding|licen[cs]|registration|SUGAM|schedule[- ]*M|\bsch M\b|colou?r|gelatin|stem cell|committee|"
    r"regulari[sz]ation|procedure to|declared as rational", re.I)


def judge(title, listed_on, facts, ours):
    """-> (verdict, reason in plain words, our orders that the title names)"""
    own = [o for n in facts["orders"] for o in ours.find(n, facts["date"])]
    cited = [o for c in facts["cites"] for o in (ours.find(c["no"], c["date"]) if c["no"] else ours.on(c["date"])) if _is_ban(o)]
    # A file listed long after the order it names is not that order. It may be its withdrawal.
    late = [o for o in own if _is_ban(o) and _days(o["date"], listed_on) > 90]
    text = title.replace("_", " ")
    if any(map(_is_ban, own)) and not late:
        return RELEVANT, f"our data has {spans(own)}", []
    cited += late
    if cited:
        return RELEVANT, f"the title names {spans(cited)}, which our data has", cited
    if (word := _OTHER_BAN.search(text)):
        return NOT_RELEVANT, f'the title is about "{word[0]}"', []
    if (word := _BAN_WORD.search(text)):
        return RELEVANT, f'the title says "{word[0]}"', []
    if own:
        return NOT_RELEVANT, f"we have read {spans(own)} and found no ban, restriction or lifting in it", []
    drugs = ours.drugs_in(text)
    also = f"; it names {', '.join(drugs)}, and our data has orders on that" if drugs else ""
    if (word := _SALE_RULE.search(text)):
        return CANNOT_TELL, f'the title says "{word[0]}": this changes how a drug may be sold, and may limit it' + also, []
    if not drugs and (word := _OTHER_SUBJECT.search(text)):
        return NOT_RELEVANT, f'the title is about "{word[0]}"', []
    return CANNOT_TELL, "the title does not say what the order does" + also, []


def spans(orders):
    """A list of our orders in few words: 'S.O. 705(E) to 1048(E) of 2016-03-10 (344 orders)'."""
    found = sorted({(o["date"] or "", *key(o["no"]), "(E)" in o["no"]) for o in orders})
    runs = []                                           # [date, series, first, last, printed with (E)]
    for day, series, n, has_e in found:
        if runs and runs[-1][:2] == [day, series] and runs[-1][3:] == [n - 1, has_e]:
            runs[-1][3] = n
        else:
            runs.append([day, series, n, n, has_e])
    parts = [number(s, a, e) + (f" to {b}{'(E)' if e else ''}" if b > a else "") + (f" of {d}" if d else "") for d, s, a, b, e in runs]
    shown = ", ".join(parts[:3]) + (f" and {len(parts) - 3} more" if len(parts) > 3 else "")
    return shown + (f" ({len(found)} orders)" if len(found) > 3 else "")


# ---- the text of a file --------------------------------------------------------------------------------------------------
_CHANGE = re.compile(r"\b(?:for|after) the (?:words?|figures?|letters?|entry|entries|brackets?)\b.{5,400}?(?=[\s.–—-]*(?:\[\s*F|$))", re.I)


def read_pages(pages):
    """Text of every page -> {has_text, picture_pages, orders: the gazette orders printed in it,
    names: dated order numbers in a list or a notice}"""
    text = re.sub(r"\s+", " ", " ".join(pages))
    orders = []
    for o in split_orders(pages):
        f, words = extract_fields(o["text"]), re.sub(r"\s+", " ", o["text"])
        change = _CHANGE.search(words) if f["acts_on"] else None
        orders.append({"notification_no": o["no"], "date": o["date"], "action": f["action"], "page": o["pages"][0],
                       "drugs": [d["text"] for d in f["drugs"]] if f["action"] in BAN_ACTIONS else [],
                       "acts_on": f["acts_on"], "change": change[0] if change else None})
    names = {}
    for m in _FIRST.finditer(text) if not orders else []:
        day = find_dates(text[m.end():m.end() + 30])
        if m["e"] and day:
            no = number(_series(m["s"]), int(m["n"]))
            names[no, day[0]] = {"no": no, "date": day[0]}
    return {"has_text": bool(orders) or len(re.findall(r"\b[A-Za-z]{4,}\b", text)) > 40, "orders": orders, "names": list(names.values()),
            "picture_pages": sum(len(p.strip()) < 20 for p in pages)}


# ---- one row of the list against our data ---------------------------------------------------------------------------------


def assess(row, ours, text=None):
    """Everything we can say about one listed file. `text` is what read_pages gave, when we hold the file."""
    facts = read_title(row["title"], row["listed_on"])
    verdict, why, named_ours = judge(row["title"], row["listed_on"], facts, ours)
    day = facts["date"] if facts["dated"] else None
    named = [{"no": n, "date": day or row["listed_on"]} for n in facts["orders"]] or [c for c in facts["cites"] if c["no"]]
    missing = [n for n in named if not ours.find(n["no"], n["date"])]
    out = {**row, "verdict": verdict, "why": why, "date": day, "orders": spans(named if day else [{**n, "date": None} for n in named]) or None,
           "draft": bool(re.search(r"draft", row["title"], re.I)), "in_our_data": not missing if named else row["url"] in ours.urls}
    if facts["orders"] and not missing:                 # a notice that only names orders is not their gazette
        out["gazette_read"] = all(o["gazette_read"] for n in named for o in ours.find(n["no"], n["date"]))
    if missing and len(missing) < len(named):
        out["missing_orders"] = spans(missing)
    if not out["in_our_data"] and (hint := _perhaps(facts, ours)):
        out["perhaps"] = hint
    touched = [(o, row["title"]) for o in named_ours]
    if text:
        touched = _use_text(out, text, ours, named, touched)
    if touched:
        out["may_change"] = [{"notification_no": o["no"], "date": o["date"], "because": because} for o, because in touched]
    return out


def _perhaps(facts, ours):
    """A lead for the person who looks at it: why the order may be in our data after all."""
    if facts["orders"] and not facts["dated"]:
        same = [o for n in facts["orders"] for o in ours.find(n, None)]
        return f"the title gives no date; our data has {spans(same)}" if same else None
    if any("(E)" in n for n in facts["orders"]) or not facts["dated"]:
        return None
    day = date.fromisoformat(facts["date"])
    near = [o for n in (-1, 0, 1) for o in ours.on((day + timedelta(n)).isoformat())]
    # CDSCO sometimes prints the issue number of the gazette, without (E), instead of the number of the order.
    return f"the title gives no full order number; around that day our data has {spans(near)}" if near else None


def _use_text(out, text, ours, named, touched):
    """Add what the text of the file says. It can raise the verdict and never lowers it. Returns [(our order, why it may change)]."""
    out["file"], reading = text["file"], text["orders"]
    if text["same_as"]:
        out["same_file_as"] = text["same_as"]
    if not text["has_text"]:
        out["text"] = "the pages are pictures; Patram has to read them"
        return touched
    if text["picture_pages"]:
        out["pages_not_read"] = text["picture_pages"]
    if not reading:
        out["text"] = f"a list or a notice, not an order; it gives {len(text['names'])} order numbers with a date"
        unknown = [n for n in text["names"] if not ours.find(n["no"], n["date"])]
        if unknown:
            out["names_orders_not_in_our_data"] = spans(unknown)
        return touched
    actions = sorted({r["action"] for r in reading})
    out["text"] = f"{len(reading)} order(s) in the file; plain rules read the action as: {', '.join(actions)}"
    out["draft"] |= actions == ["draft"]
    if len(reading) <= 5:
        out["reading"] = reading
    printed = {key(r["notification_no"]) for r in reading}
    if named and not printed & {key(n["no"]) for n in named}:
        out["number_differs"] = f"the title says {spans(named)}, the file says {', '.join(number(*k) for k in sorted(printed))}"
    from_text, unknown = [], []
    for r in reading:
        if ours.find(r["notification_no"], r["date"]):  # a file can hold several orders, some of them in our data already
            continue
        because = f"{r['notification_no']} of {r['date']}: {r['change'] or ('names this order' if r['action'] == 'none' else r['action'])}"
        for a in r["acts_on"]:
            found = ours.find(a["notification_no"], a["date"])
            from_text += [(o, because) for o in found]
            unknown += [] if found else [{"no": a["notification_no"], "date": a["date"]}]
    if unknown:
        out["acts_on_not_in_our_data"] = spans(unknown)
    if out["verdict"] != RELEVANT and (from_text or set(actions) & set(BAN_ACTIONS)):
        out["verdict"], out["why"] = RELEVANT, f"{out['why']}; the text of the file reads as: {', '.join(actions)}"
    # The text is more exact than the title, but only when it names an earlier order for everything in the file.
    return from_text if all(r["acts_on"] for r in reading) else from_text + touched


# ---- the report -------------------------------------------------------------------------------------------------------------


def build_report(looked_at, pages, previous, covers_until, ours, texts=None, known=(), not_saved=(), since=None):
    """pages: [{page, url, rows|None, unread, error}]. previous: the last results/watch.json or None. texts: {url: read_pages(...)}.
    known: the files we hold that were asked about again. not_saved: rows whose file could not be fetched."""
    previous, texts = previous or {}, texts or {}
    before = previous.get("seen", {})                   # {page: {id: title}}

    def is_new(row, page):                              # a known row with another title is new too
        if since:
            return row["listed_on"] >= since
        return before[page].get(row["id"]) != row["title"] if page in before else row["listed_on"] > covers_until

    could_not = [{"what": f"the {p['page']} list", "url": p["url"], "reason": p["error"]} for p in pages if p["error"]]
    could_not += [{"what": f"{p['unread']} row(s) of the {p['page']} list", "url": p["url"], "reason": "no readable title, date or link"}
                  for p in pages if p["unread"]]
    gone = {p["page"]: [title for i, title in before.get(p["page"], {}).items() if i not in {r["id"] for r in p["rows"]}]
            for p in pages if not p["error"]}
    could_not += [{"what": f"{len(gone[p['page']])} file(s) that were on the {p['page']} list before", "url": p["url"],
                   "reason": "they are not on it now, so files were removed or the list is not complete"} for p in pages if gone.get(p["page"])]
    could_not += [{"what": k["title"], "url": k["url"], "reason": k["error"]} for k in (*known, *not_saved) if k["error"]]

    rows, new, seen = {}, [], dict(before)              # a list that failed keeps its earlier rows, so nothing is missed next time
    for p in pages:
        if p["error"]:
            continue
        seen[p["page"]] = {r["id"]: r["title"] for r in p["rows"]}
        for r in p["rows"]:
            if r["url"] not in rows:
                rows[r["url"]] = assess(r, ours, texts.get(r["url"]))
                if is_new(r, p["page"]):
                    new.append(rows[r["url"]])
                    if (earlier := before.get(p["page"], {}).get(r["id"], r["title"])) != r["title"]:
                        rows[r["url"]]["earlier_title"] = earlier
    _use_lists(rows, texts, ours)

    relevant = [r for r in rows.values() if r["verdict"] == RELEVANT]
    missing = [r for r in relevant if not r["in_our_data"]]
    from_list = [{"orders": r["orders"], "title": r["title"], "url": r["url"]} for r in relevant if r.get("gazette_read") is False]
    unclear = [r for r in rows.values() if r["verdict"] == CANNOT_TELL and not r["in_our_data"]]
    asked = {k["url"] for k in known if not k["error"]}  # what we could not ask about stays as we last found it
    replaced = [k for k in known if k["replaced"]] + [k for k in previous.get("replaced", []) if k["url"] not in asked]
    after_ours = [r for r in rows.values() if r["listed_on"] > covers_until]       # a notice has no number that our data could hold
    report = {
        "looked_at": looked_at,
        "compared_with": f"nothing earlier: files listed since {since} count as new" if since else f"our look of {previous['looked_at']}" if before else
                         f"the last day our registry covers, {covers_until} (no earlier look is saved)",
        "pages": [{"page": p["page"], "url": p["url"], "rows": len(p["rows"] or []), "rows_not_read": p["unread"], "gone": gone.get(p["page"], []),
                   "error": p["error"] or None}
                  for p in pages],
        "could_not_check": could_not,
        "new": new,
        "replaced": replaced,
        "files_we_hold": {"asked": len(known), "unchanged": sum(not k["replaced"] and not k["error"] for k in known)},
        "our_orders_to_check_again": _to_check_again(new + missing + after_ours, replaced, ours),
        "coverage": {"rows_read": len(rows), "not_relevant": sum(r["verdict"] == NOT_RELEVANT for r in rows.values()),
                     "likely_relevant": len(relevant), "likely_relevant_in_our_data": len(relevant) - len(missing),
                     "of_these_gazette_not_read_by_us": len(from_list), "likely_relevant_not_in_our_data": len(missing),
                     "of_these_with_an_order_number": sum(bool(r["orders"]) for r in missing),
                     "cannot_tell_and_not_in_our_data": len(unclear)},
        "not_in_our_data": missing,
        "gazette_not_read_by_us": from_list,
        "cannot_tell": sorted(unclear, key=lambda r: "it names" not in r["why"]),
        "seen": seen}
    return {"looked_at": looked_at, "in_plain_words": in_plain_words(report), **report}


def _use_lists(rows, texts, ours):
    """Many titles are only a number and a date. When one of CDSCO's own lists of prohibited drugs names that order, it is relevant."""
    named = {(key(n["no"]), n["date"][:4]): rows[url]["title"] for url, t in texts.items() if rows.get(url, {}).get("verdict") == RELEVANT
             for n in t["names"] if not ours.find(n["no"], n["date"])}
    for r in rows.values():
        facts = read_title(r["title"], r["listed_on"])
        lists = [named[k] for n in facts["orders"] if (k := (key(n), facts["date"][:4])) in named]
        if lists and r["verdict"] != RELEVANT:
            r["verdict"], r["why"] = RELEVANT, f"CDSCO names this order in: {lists[0]}"


def _to_check_again(rows, replaced, ours):
    """Our orders that may be out of date, grouped by the reason: one new order can touch hundreds."""
    reasons = {}
    for r in rows:
        for o in r.get("may_change", []):
            reasons.setdefault((o["notification_no"], o["date"]), {})[o["because"]] = None
    for k in replaced:
        for o in ours.from_file(k["file"]):
            reasons.setdefault((o["no"], o["date"]), {})[f"the file was replaced: {k['title']}"] = None
    groups = {}
    for (no, day), why in reasons.items():
        groups.setdefault(tuple(why), []).append({"no": no, "date": day})
    return [{"orders": spans(os), "count": len(os), "because": list(why)} for why, os in groups.items()]


def in_plain_words(r):
    lines = [f"Looked at {r['looked_at']}. Compared with {r['compared_with']}."]
    lines += [f"COULD NOT CHECK {c['what']}: {c['reason']}." for c in r["could_not_check"]]
    all_read = not any(p["error"] or p["rows_not_read"] or p["gone"] for p in r["pages"])
    groups = {v: [n for n in r["new"] if n["verdict"] == v] for v in (RELEVANT, CANNOT_TELL, NOT_RELEVANT)}
    if r["new"]:
        lines.append(f"New files: {len(r['new'])}. " + ", ".join(f"{v}: {len(g)}" for v, g in groups.items()) + ".")
    elif all_read:
        lines.append("No new files on the lists.")
    else:
        lines.append("No new files in the part we could read. The rest is not known.")
    for v in (RELEVANT, CANNOT_TELL):
        lines += [f"New, {v}: {n['title']} ({n['why']})." + (f" It was listed before as: {n['earlier_title']}." if "earlier_title" in n else "") for n in groups[v]]
    lines += [f"REPLACED: {k['title']}. The file at the same address is not the one we read." for k in r["replaced"]]
    held = r["files_we_hold"]
    lines.append(f"Files we hold: {held['asked']} asked about again, {held['unchanged']} unchanged." if held["asked"] else
                 "The files we hold were not asked about again in this run.")
    lines += [f"May be out of date in our data: {g['orders']}. Reason: {' | '.join(g['because'])}" for g in r["our_orders_to_check_again"]]
    lines += [f"Not in our data: {m.get('missing_orders') or m['orders']}{' (draft)' if m['draft'] else ''}: {m['title']}" for m in r["not_in_our_data"] if m["orders"]]
    lines += [f"CDSCO names orders that are not in our data: {m['names_orders_not_in_our_data']}. Where: {m['title']}"
              for m in r["not_in_our_data"] if "names_orders_not_in_our_data" in m]
    c = r["coverage"]
    lines.append(f"Of {c['likely_relevant']} files that look relevant, {c['likely_relevant_not_in_our_data']} are not in our data "
                 f"({c['of_these_with_an_order_number']} of them give an order number). The other {c['likely_relevant_in_our_data']} hold or name orders that we have, "
                 f"but {c['of_these_gazette_not_read_by_us']} of these we know only from a CDSCO list: we have not read the gazette itself. "
                 f"For {c['cannot_tell_and_not_in_our_data']} more files, the title does not tell.")
    return lines
