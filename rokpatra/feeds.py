"""What changed and when: the steps of all chains put together, and the same as an Atom feed and a JSON Feed 1.1.

One court decision can touch hundreds of orders. It is one change here, with the list of orders it touched.
"""
import json
import re
import uuid
from urllib.parse import quote
from xml.etree import ElementTree as ET

from .bulk import limits_of

ATOM = "http://www.w3.org/2005/Atom"
TITLE = "RokPatra: drug orders and court decisions in India"
WAITS = "Read once, waiting for a check."
NOTE = "A medicine that is not in this list was not found in the orders we have read. That does not clear it."
IN_FEED, NAMED = 100, 20                # changes in a feed, orders named in one item


def changes(registry, since=None):
    """[{date, what, no, read_by, waiting, source, orders: [{id, text, limits, status, page}]}], newest first. `since` is a day and counts too.
    The date is that of the order or judgment, not the day on which we read it."""
    found = {}
    for e in registry["entries"]:
        for s in e["chain"]:
            if since and s["date"] < since:
                continue
            c = found.setdefault((s["date"], s["what"], s["no"]), {
                "date": s["date"], "what": s["what"], "no": s["no"], "read_by": s["read_by"], "waiting": False,
                "source": {"title": s["source_title"], "url": s["source_url"], "page": s["page"]}, "orders": []})
            c["waiting"] |= s["status"] == "review"
            c["orders"].append({"id": e["id"], "text": e["text"], "limits": limits_of(e), "status": e["status"], "page": s["page"]})
    return sorted(sorted(found.values(), key=lambda c: (c["what"], c["no"] or "")), key=lambda c: c["date"], reverse=True)


def named(order):
    """'Zanamivir (for animals)'"""
    return order["text"] + (f" ({order['limits']})" if order["limits"] else "")


def _items(registry, base):
    """What both feeds say about each change. base is the address of the site, or None when the feed file does not know it."""
    for c in changes(registry)[:IN_FEED]:
        orders, source, limits = c["orders"], c["source"], {o["limits"] for o in c["orders"]}
        about = named(orders[0]) if len(orders) == 1 else f"{len(orders)} entries" + (f", {limits.pop()}" if len(limits) == 1 and None not in limits else "")
        lines = [*map(named, orders[:NAMED]), f"and {len(orders) - NAMED} more" if len(orders) > NAMED else "", WAITS if c["waiting"] else "",
                 f"Source: {source['title']}" + (f", page {source['page']}" if source["page"] else "")]
        yield {"id": uuid.uuid5(uuid.NAMESPACE_URL, f"rokpatra|{c['date']}|{c['no']}|{c['what']}").urn, "when": c["date"] + "T00:00:00+05:30",
               "title": f"{c['what']}: {about}", "text": "\n".join(filter(None, lines)),
               "official": source["url"], "page": f"{base}app/#/order/{quote(orders[0]['id'], safe='')}" if base else None}


def atom(registry, base=None):
    """The feed as bytes. Item ids stay the same from release to release, so a reader shows each change once."""
    clean = lambda text: re.sub(r"[^\t\n\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", " ", text)       # noqa: E731   letters XML cannot hold
    feed = ET.Element("feed", {"xmlns": ATOM, "xml:lang": "en"})

    def put(parent, name, text=None, **attributes):
        ET.SubElement(parent, name, attributes).text = text and clean(text)

    put(feed, "id", uuid.uuid5(uuid.NAMESPACE_URL, "rokpatra|orders").urn)
    put(feed, "title", TITLE)
    put(feed, "subtitle", f"Data up to {registry['covers_until']}. {NOTE}")
    put(feed, "updated", registry["built_on"] + "T00:00:00+05:30")
    put(ET.SubElement(feed, "author"), "name", "RokPatra")
    if base:
        put(feed, "link", rel="self", type="application/atom+xml", href=base + "feeds/orders.xml")
        put(feed, "link", rel="alternate", type="text/html", href=base)
    for i in _items(registry, base):
        entry = ET.SubElement(feed, "entry")
        put(entry, "id", i["id"])
        put(entry, "title", i["title"])
        put(entry, "updated", i["when"])
        put(entry, "link", rel="alternate", href=i["page"] or i["official"])
        if i["page"]:
            put(entry, "link", rel="via", href=i["official"])
        put(entry, "content", i["text"], type="text")
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True)


def json_feed(registry, base=None):
    """JSON Feed 1.1 (jsonfeed.org) as bytes."""
    feed = {"version": "https://jsonfeed.org/version/1.1", "title": TITLE, "description": f"Data up to {registry['covers_until']}. {NOTE}", "language": "en",
            "authors": [{"name": "RokPatra"}]}
    if base:
        feed |= {"home_page_url": base, "feed_url": base + "feeds/orders.json"}
    feed["items"] = [{"id": i["id"], **({"url": i["page"]} if i["page"] else {}), "external_url": i["official"], "title": i["title"], "content_text": i["text"],
                      "date_published": i["when"]} for i in _items(registry, base)]
    return json.dumps(feed, ensure_ascii=False, indent=1).encode("utf-8")
