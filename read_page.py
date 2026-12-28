"""Read a page of your own with Patram 1.5: two readings, a comparison, and one of three answers for each of eight fields.

  python read_page.py order.pdf                          the first pages of a PDF
  python read_page.py order.pdf --pages 2-3              the pages you name
  python read_page.py photo.jpg --html report.html       a photo, with a report that shows the page beside the values
  python read_page.py front.png back.png                 several pictures are the pages of one document, in this order
  python read_page.py data/pages/GSR-82E-2011_p1.png --reader cache     a page we have read before, no graphics card needed

A new page needs an NVIDIA graphics card. Without one, use the notebook kaggle/read_your_own_page.ipynb.
Ends with 0 when every field is accepted and nothing was left out, 3 when a person is needed, 2 when something went wrong.
"""
import argparse
import base64
import hashlib
import html
import io
import json
import math
import re
import shutil
import sys
import textwrap
import traceback
import unicodedata
import warnings
from datetime import date
from pathlib import Path

from PIL import Image

from rokpatra import onepage
from rokpatra.gate import ABSTAIN, ACCEPT, REVIEW
from rokpatra.normalise import FIELDS, LIST_FIELDS, is_empty, is_invalid, norm, norm_date
from rokpatra.onepage import ROOT, CannotRead, UnknownPage, files_in, install_packages, load_model, token_from_kaggle  # noqa: F401  (the notebook uses them from here)
from rokpatra.reviews import as_text, mark

OK, PROBLEM, PERSON = 0, 2, 3
EN, HI = 0, 1

# ---------------------------------------------------------------- words, English and Hindi
FIELD = {"notification_no": ("Number", "संख्या"), "order_date": ("Order date", "आदेश की तारीख़"), "publication_date": ("Print date", "छपने की तारीख़"),
         "legal_section": ("Section", "धारा"), "action": ("What it does", "क्या करता है"), "drugs": ("Drugs", "दवाएँ"),
         "scope": ("Limits", "दायरा"), "acts_on": ("Earlier orders", "पुराने आदेश")}
STATUS = {ACCEPT: ("ACCEPTED", "स्वीकार"), REVIEW: ("ASK A PERSON", "व्यक्ति से पूछें"), ABSTAIN: ("NO ANSWER", "कोई उत्तर नहीं")}
WHOLE = {"accepted": ACCEPT, "ask a person": REVIEW, "no answer": ABSTAIN}
ACTION_HI = {"prohibit": "रोक लगाता है", "suspend": "निलंबित करता है", "restrict": "शर्त लगाता है", "revoke": "पुराने आदेश को रद्द करता है",
             "amend": "पुराने आदेश को बदलता है", "correct": "पुराने आदेश की ग़लती सुधारता है", "draft": "मसौदा, लागू नहीं", "none": "किसी दवा को रोकने के बारे में नहीं"}
MONTHS_HI = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
# {d}: the detail behind the reason. None: recorded in the JSON, not worth a line on the screen.
WHY = {
    "blank_page": ("The page looks empty or too faint to read", "पन्ना ख़ाली लगता है या छपाई बहुत हल्की है"),
    "not_an_order": ("No gazette number (S.O. or G.S.R.) was read, so this may not be a gazette order", "राजपत्र की कोई संख्या (S.O. या G.S.R.) नहीं मिली, इसलिए यह शायद राजपत्र का आदेश नहीं है"),
    "other_law": ("The text names another law ({d}), not the Drugs and Cosmetics Act", "पाठ में दूसरे क़ानून ({d}) का नाम है, औषधि और प्रसाधन सामग्री अधिनियम का नहीं"),
    "law_not_named": ("The copied text does not name the law, so a person must see that this is about a drug", "उतारे गए पाठ में क़ानून का नाम नहीं है, इसलिए कोई व्यक्ति देखे कि यह दवा के बारे में है"),
    "only_reported": ("Neither the heading of the gazette nor the words of an order were read, so this may be a letter or a press note about an order",
                      "न राजपत्र का शीर्षक मिला, न आदेश के अपने शब्द, इसलिए यह किसी आदेश के बारे में चिट्ठी या प्रेस नोट हो सकता है"),
    "more_orders": ("These pages carry more than one order ({d}), and only the first one was read", "इन पन्नों पर एक से ज़्यादा आदेश हैं ({d}) और सिर्फ़ पहला पढ़ा गया"),
    "no_heading": None,                                                 # said once for the whole document, see REMARK_HI
    "damaged": ("It cannot be read here", "यहाँ पढ़ा नहीं जा सकता"),
    "page_not_readable": ("Both readings found nothing, and nothing shows that the page could be read", "दोनों पाठ में कुछ नहीं मिला, और यह नहीं दिखता कि पन्ना पढ़ा जा सका"),
    "no_operative_text": ("The part that gives the order is not on these pages", "आदेश देने वाला हिस्सा इन पन्नों पर नहीं है"),
    "ban_without_drug": ("The order stops something, but no drug could be read", "आदेश कुछ रोकता है, पर कोई दवा पढ़ी नहीं जा सकी"),
    "no_reading": ("One of the two readings is missing", "दो में से एक पाठ नहीं है"),
    "cut_off": ("An answer was cut off here", "यहाँ एक पाठ बीच में कट गया"),
    "not_answered": ("Reading A said nothing about this", "पाठ A में इसके बारे में कुछ नहीं है"),
    "bad_form": ("The value does not look right: {d}", "जानकारी सही रूप में नहीं है"),
    "dates_out_of_order": ("The dates are in an order that cannot be", "तारीख़ों का क्रम असंभव है"),
    "readings_differ": ("The two readings differ here: {d}", "यहाँ दोनों पाठ अलग हैं: {d}"),
    "earlier_order_left_out": ("Reading B shows an earlier order that reading A left out: {d}", "पाठ B में एक पुराना आदेश है जो पाठ A में छूट गया: {d}"),
    "hindi_differs": ("The Hindi half of the page says {d}", "पन्ने के हिंदी हिस्से में {d} है"),
    "low_probability": ("The model was unsure: {d}", "मॉडल को भरोसा कम था: {d}"),
    "limit_words": ("The copied order has words that limit it, and the scope does not show them: {d}", "उतारे गए आदेश में सीमा बताने वाले शब्द हैं जो दायरे में नहीं दिखते: {d}"),
    "only_one_act": ("The copied order stops only some of making, selling and sending out: {d}", "उतारा गया आदेश बनाने, बेचने और बाँटने में से कुछ को ही रोकता है: {d}"),
    "strength_not_placed": ("A strength is printed that was not given to an ingredient: {d}", "एक मात्रा छपी है जो किसी घटक के साथ नहीं रखी गई: {d}"),
    "list_has_a_gap": ("An entry of the copied list seems to be missing: {d}", "उतारी गई सूची में कोई नाम छूटा लगता है"),
    "not_copied": ("Reading A gives words that reading B did not copy: {d}", "पाठ A में ऐसे शब्द हैं जो पाठ B ने नहीं उतारे: {d}"),
    "other_words": ("The copied order also has words that speak of something else: {d}", "उतारे गए आदेश में ऐसे शब्द भी हैं जो कुछ और बताते हैं: {d}"),
    "should_be_there": ("An order of this kind has this, and none was read", "ऐसे आदेश में यह होता है, पर कुछ पढ़ा नहीं गया"),
    "start_not_copied": ("The start of the order was not copied, so an earlier order may be missing", "आदेश की शुरुआत नहीं उतारी गई, इसलिए कोई पुराना आदेश छूटा हो सकता है"),
    "weekday_differs": ("The weekday printed on the page does not fit the date", "पन्ने पर छपा दिन तारीख़ से मेल नहीं खाता"),
    "days_apart": ("The order and its publication are far apart: {d}", "आदेश और उसके छपने की तारीख़ में बहुत अंतर है"),
    "own_number_given": ("Reading A gave the number of this order or of the next one as an earlier order", "पाठ A ने पुराने आदेश की जगह इसी आदेश की या अगले आदेश की संख्या दी"),
    "not_in_the_order": ("An earlier order is named on the page, but not in the words that give the order: {d}", "पन्ने पर पुराने आदेश का नाम है, पर आदेश देने वाले शब्दों में नहीं: {d}"),
    "ocr_lacks_number": ("This page can show the next order's number too, and ordinary OCR does not confirm this one", "इस पन्ने पर अगले आदेश की संख्या भी हो सकती है, और साधारण OCR इस संख्या की पुष्टि नहीं करता"),
    "start_day": ("The order names the day from which it counts, and the limit does not show it", "आदेश में वह दिन लिखा है जिससे वह लागू है, और सीमा में वह नहीं दिखता"),
    "words_left": ("The copied order has words that neither the drugs nor the limit show: {d}", "उतारे गए आदेश में ऐसे शब्द हैं जो न दवाओं में हैं, न सीमा में: {d}"),
    "scope_of_some": ("The limit is printed with some entries of the list only: {d}", "सीमा सूची की कुछ ही प्रविष्टियों के साथ छपी है: {d}"),
    "one_or_two": ("These may be separate drugs and not one combination: {d}", "ये अलग-अलग दवाएँ हो सकती हैं, एक मिश्रण नहीं: {d}"),
    "order_not_seen": ("The copied words hold no order. It may be on another page", "उतारे गए शब्दों में कोई आदेश नहीं है। वह दूसरे पन्ने पर हो सकता है"),
    "line_left_out": ("A line of the order is partly in Hindi and was not used: {d}", "आदेश की एक पंक्ति में हिंदी भी है और उसका उपयोग नहीं हुआ: {d}"),
    "number_left_out": ("The copied words name another order that was not given: {d}", "उतारे गए शब्दों में एक और आदेश है जो जवाब में नहीं है: {d}"),
    "ocr_shows_more": ("Ordinary OCR of the page shows something else, or something more: {d}", "साधारण OCR को पन्ने पर कुछ और या कुछ अलग दिखा: {d}"),
    "not_stated": ("Both readings found nothing for this", "दोनों पाठ को इसके लिए कुछ नहीं मिला"),
    "readings_agree": ("Both readings say the same", "दोनों पाठ एक जैसे हैं"),
    "written_differently": ("Both readings say the same, written differently", "दोनों पाठ का मतलब एक है, लिखावट अलग है"),
    "hindi_agrees": ("The Hindi half of the page agrees", "पन्ने का हिंदी हिस्सा भी यही कहता है"),
    "hindi_is_next": ("The Hindi here ({d}) belongs to the next order", "यहाँ की हिंदी ({d}) अगले आदेश की है"),
    "no_second_witness": None,
    "no_token_probability": ("How sure the model was is not known", "मॉडल को कितना भरोसा था, यह पता नहीं"),
    "series_filled": ("The letters before the number were taken from the other reading", "संख्या से पहले के अक्षर दूसरे पाठ से लिए गए हैं"),
}
NO_VALUE = {ACCEPT: "empty", REVIEW: "found_none", ABSTAIN: "no_value"}
STOPS = ("blank_page", "not_an_order", "other_law", "damaged", "page_not_readable", "no_operative_text", "ban_without_drug")
SAY = {
    "title": ("What Patram read", "Patram ने क्या पढ़ा"),
    "field": ("FIELD", "जानकारी"), "value": ("VALUE", "क्या छपा है"), "result": ("RESULT", "नतीजा"), "why": ("WHY", "क्यों"),
    "page": ("page {p} of {n}", "पन्ना {p}, कुल {n}"), "pages": ("pages {p} of {n}", "पन्ने {p}, कुल {n}"),
    "all": ("Both readings agree on all 8 values, and every check passed.", "आठों जानकारियों पर दोनों पाठ एक जैसे हैं और हर जाँच ठीक रही।"),
    "but": ("All 8 values are accepted, but the document needs a person:", "आठों जानकारियाँ स्वीकार हुईं, पर दस्तावेज़ किसी व्यक्ति को देखना होगा:"),
    "some": ("{k} of 8 values are accepted. Look at the page for the others.", "8 में से {k} जानकारियाँ स्वीकार हुईं। बाक़ी के लिए पन्ना देखें।"),
    "none": ("Nothing on this page could be read well enough.", "इस पन्ने पर कुछ भी ठीक से पढ़ा नहीं जा सका।"),
    "unread": ("This document was not read. We say nothing about it.", "यह दस्तावेज़ पढ़ा नहीं गया। हम इसके बारे में कुछ नहीं कहते।"),
    "nothing": ("We say nothing about any drug.", "हम किसी दवा के बारे में कुछ नहीं कहते।"),
    "by": ("Read twice by Patram 1.5, compared by code. No person has checked these values.", "Patram 1.5 ने दो बार पढ़ा, कोड ने मिलाया। किसी व्यक्ति ने ये जानकारियाँ नहीं जाँची हैं।"),
    "first": ("If the pages carry several orders, only the first one is read.", "पन्नों पर कई आदेश हों, तो सिर्फ़ पहला पढ़ा जाता है।"),
    "about": ("ACCEPTED is about the reading, not about the medicine. This page shows what was printed on its day. A later order or a court may have changed it: look the number and the date up in RokPatra.",
              "“स्वीकार” पढ़ने के बारे में है, दवा के बारे में नहीं। पन्ना वही दिखाता है जो उस दिन छपा था। बाद का आदेश या अदालत उसे बदल सकती है: संख्या और तारीख़ RokPatra में देखें।"),
    "empty": ("Not printed on the page", "पन्ने पर नहीं छपा है"), "no_value": ("No answer", "कोई उत्तर नहीं"), "nothing_here": ("nothing", "कुछ नहीं"), "found_none": ("Found nothing", "कुछ नहीं मिला"),
    "a": ("Reading A, fills in a form", "पाठ A, फ़ॉर्म भरता है"), "b": ("Reading B, copies the words", "पाठ B, शब्द उतारता है"), "not_read": ("The page was not read a second time.", "पन्ना दूसरी बार नहीं पढ़ा गया।"),
    "has": ("A has {a}, B has {b}", "A में {a}, B में {b}"), "sure": ("{p}% sure, and we ask for {q}%", "{p}% भरोसा, जबकि {q}% चाहिए"),
    "more": ("and {n} more, all in the JSON and the HTML report", "और {n}, सब JSON और HTML रिपोर्ट में"),
    "see": ("See the page", "पन्ना देखें"), "the_page": ("The page", "पन्ना"), "the_pages": ("The pages", "पन्ने"), "page_n": ("Page {n}", "पन्ना {n}"), "larger": ("Larger", "बड़ा करें"),
    "values": ("The eight values", "आठ जानकारियाँ"), "wrote": ("Everything the model wrote", "मॉडल ने जो कुछ लिखा"), "cut": ("This answer was cut off.", "यह उत्तर बीच में कट गया।"),
    "made": ("Report made on {d}. Reader: {r}, {s} seconds.", "रिपोर्ट की तारीख़ {d}। रीडर: {r}, {s} सेकंड।"), "saved": ("saved Patram answers, run {r}", "Patram के सहेजे उत्तर, {r}"), "live": ("Patram 1.5, {r}", "Patram 1.5, {r}"),
    "made_up": ("MADE-UP ANSWERS for a test of the program. Nobody read this page.", "प्रोग्राम की जाँच के लिए बनाए गए उत्तर। यह पन्ना किसी ने नहीं पढ़ा।"),
}


REMARK_HI = {"pages_left_out": "{name} में {count} पन्ने हैं। सिर्फ़ पन्ने 1 से {read} पढ़े गए। दूसरे पन्ने --pages से चुनें, जैसे --pages 5-6।",
             "turned": "फ़ोटो को कैमरे के निशान के अनुसार सीधा किया गया।",
             "more_orders": "इन पन्नों पर {count} आदेश हैं: {numbers}। सिर्फ़ पहला पढ़ा गया। बाक़ी को एक-एक पन्ना करके पढ़ें।",
             "no_heading": "राजपत्र की तारीख़ वाली पंक्ति और हिंदी संख्या, दोनों नहीं मिलीं। आदेश का हवाला देने वाली चिट्ठी या प्रेस नोट भी ऐसा ही दिखता है, "
                           "इसलिए कोई व्यक्ति देखे कि यह राजपत्र ही है।",
             "smaller": "कार्ड की मेमोरी कम पड़ी, इसलिए पाठ {reading} में पन्ने छोटे करके दिखाए गए (ज़्यादा से ज़्यादा {crops} हिस्से)।"}


def remarks_of(doc, lang):
    return [REMARK_HI[r["code"]].format(**r) if lang == HI else r["text"] for r in doc["remarks"]]


def say(key, lang, **parts):
    return SAY[key][lang].format(**parts)


def day(iso, lang):
    if lang == EN or is_invalid(iso) or not iso:
        return as_text("order_date", iso)
    y, m, d = map(int, iso.split("-"))
    return f"{d} {MONTHS_HI[m - 1]} {y}"


def value_text(field, value, lang=EN):
    """A value as a person reads it, one entry of a list on each line. Printed words are never translated."""
    if lang == EN or is_empty(field, value):
        return as_text(field, value)
    if field in ("order_date", "publication_date"):
        iso = norm_date(value)
        return str(value) if is_invalid(iso) else day(iso, lang)
    if field == "action":
        return ACTION_HI.get(norm("action", value), str(value))
    if field == "acts_on":
        return "\n".join(f"{v['notification_no']}, {day(norm_date(v['date']), lang) if v['date'] and not is_invalid(norm_date(v['date'])) else 'बिना तारीख़'}" for v in value)
    return as_text(field, value)


def _short(text, lang, most=300):
    return f"“{text if len(text) <= most else text[:most].rstrip() + ' …'}”" if text else say("nothing_here", lang)


def _around(pieces):
    """Only the places that differ, with a few words on each side: a difference at the end of a long text must not be cut away."""
    out, last = "", len(pieces) - 1
    for k, (text, differs) in enumerate(pieces):
        out += text if differs or len(text) <= 60 else (text[:25].rsplit(" ", 1)[0] if k else "") + " … " + (text[-25:].split(" ", 1)[-1] if k < last else "")
    return out.strip()


def _difference(field, d, lang):
    """'A has “82(E)”, B has “87(E)”'. For a list only the entries that the other reading does not have."""
    a, b = (value_text(field, d[r], lang) for r in "ab")
    if field in LIST_FIELDS and a and b:
        left, right = a.split("\n"), b.split("\n")
        only = lambda mine, other: "\n".join(x for x in mine if x.lower() not in {y.lower() for y in other})
        a, b = only(left, right) or a, only(right, left) or b
    a, b = (" / ".join(x.split("\n")) for x in (a, b))
    if a and b and max(len(a), len(b)) > 70:
        a, b = map(_around, mark(a, b))
    return say("has", lang, a=_short(a, lang), b=_short(b, lang))


def reasons(field, d, lang=EN):
    """The checks in plain sentences. Without an answer only the reasons for that are given."""
    out = []
    for r in sorted(d["reasons"], key=lambda r: not r.startswith("readings_agree")):       # "both say the same", then what still speaks against it
        code, rest = r.split(": ", 1)
        detail = m[1] if (m := re.search(r" \((.*)\)$", rest, re.S)) else ""
        if WHY.get(code, "") is None or (d["status"] == ABSTAIN and code not in STOPS) or (code == "not_stated" and d["status"] != ACCEPT):
            continue
        if code == "readings_agree" and value_text(field, d["a"]).lower() != value_text(field, d["b"]).lower():
            code = "written_differently"
        if code == "readings_differ":
            detail = _difference(field, d, lang)
        elif code == "low_probability":
            sure, need = (math.floor(float(x) * 100) for x in detail.split(" < "))
            detail = say("sure", lang, p=sure, q=need)
        elif code == "bad_form":
            detail = detail.replace(field + " is", "it is") or "it has no known form"
        elif code == "hindi_differs" and field == "order_date":
            detail = day(detail, lang)
        elif code == "words_left" and detail == "it does not start at once":
            code = "start_day"
        sentence = WHY[code][lang].format(d=detail) if code in WHY else rest
        if sentence not in out:
            out.append(sentence)
    end = "।" if lang == HI else "."
    return [s + ("" if s.endswith((".", "।")) else end) for s in out]


def headline(result, lang=EN):
    """(status for the whole document, one sentence)"""
    doc, fields = result["document"], result["fields"]
    status, accepted = WHOLE[doc["result"]], sum(d["status"] == ACCEPT for d in fields.values())
    if accepted == len(fields):
        return status, say("all" if status == ACCEPT else "but", lang)
    end = "। " if lang == HI else ". "
    if doc["why"]:
        why = WHY[doc["why"]][lang].format(d=doc["detail"]) + end
        return status, (why + (say("nothing", lang) if status == ABSTAIN else "")).strip()
    return status, say("none", lang) if status == ABSTAIN else say("some", lang, k=accepted)


def pages_line(doc, lang):
    pages = ", ".join(map(str, doc["pages"]))
    return f"{doc['file']}, " + say("page" if len(doc["pages"]) == 1 else "pages", lang, p=pages, n=doc["pages_in_file"])


# ---------------------------------------------------------------- the table
def table(result, lang=EN, width=None):
    width = max(76, min(width or shutil.get_terminal_size((110, 40)).columns, 150)) - 1
    cols = [15, 0, 15, 0]
    cols[1] = (width - cols[0] - cols[2] - 6) * 2 // 5
    cols[3] = width - sum(cols) - 6
    wide = lambda text: sum(unicodedata.category(ch) not in ("Mn", "Cf") for ch in text)       # signs above and below a Hindi letter take no room
    line = lambda cells: "  ".join(c + " " * (w - wide(c)) for c, w in zip(cells, cols)).rstrip()
    status, sentence = headline(result, lang)
    out = [pages_line(result["document"], lang), f"{STATUS[status][lang]}: {sentence}", *remarks_of(result["document"], lang), ""]
    if result["source"] == "fixture":
        out.insert(0, say("made_up", lang))
    out += [line([say(k, lang) for k in ("field", "value", "result", "why")]), line(["-" * w for w in cols])]
    for f in FIELDS:
        d = result["fields"][f]
        value = value_text(f, d["value"], lang) or f'({say(NO_VALUE[d["status"]], lang).lower()})'
        entries = value.split("\n")
        if len(entries) > 8:
            entries = entries[:7] + [say("more", lang, n=len(entries) - 7)]
        cells = [[FIELD[f][lang]], [x for e in entries for x in textwrap.wrap(e, cols[1], subsequent_indent="  ") or [""]], [STATUS[d["status"]][lang]],
                 textwrap.wrap(" ".join(reasons(f, d, lang)), cols[3])]
        for n in range(max(map(len, cells))):
            out.append(line([c[n] if n < len(c) else "" for c in cells]))
    return "\n".join([*out, "", *textwrap.wrap(f'{say("by", lang)} {say("first", lang)}', width), *textwrap.wrap(say("about", lang), width)])


# ---------------------------------------------------------------- the report: one file, nothing loaded from anywhere
SHAPE = {ACCEPT: '<path fill-rule="evenodd" d="M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22M6.500 8h11v2.800h-11zM6.500 13.200h11V16h-11z"/>',        # two equal lines: the readings agree
         REVIEW: '<path fill-rule="evenodd" d="M12 .8 23.200 12 12 23.200.8 12zM10.500 6v7.500h3V6zM10.500 15.200v3h3v-3z"/>',
         ABSTAIN: '<path fill-rule="evenodd" d="M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22m0 3.400a7.600 7.600 0 1 1 0 15.200 7.600 7.600 0 0 1 0-15.200"/>'}
LOUD, QUIET = {ACCEPT: "", REVIEW: "amber", ABSTAIN: "none"}, {ACCEPT: "", REVIEW: "wait", ABSTAIN: "left"}     # the document / one value
MARK = ('<svg class="mark" viewBox="0 0 48 48" width="32" height="32" aria-hidden="true"><path class="mark-o" d="M15 3h18l12 12v18L33 45H15L3 33V15z"/>'
        '<path class="mark-p" d="M15 12h13l6 6v18H15z"/><path class="mark-f" d="M28 12v6h6z"/><path class="mark-l" d="M19 23h11M19 28h11M19 33h7"/></svg>')
CSS = """
.bar{position:static}
.st{white-space:nowrap}.st.none{background:var(--grey);color:#fff}.st.left{background:#fff;color:var(--grey);box-shadow:inset 0 0 0 1.5px var(--grey)}
.head{display:block}.head h1{overflow-wrap:anywhere}.head p{overflow-wrap:anywhere}
.whole{display:grid;gap:.5rem;justify-items:start;margin-bottom:.75rem}
.whole .st{font:700 1.5rem/1.3 var(--display);padding:.25rem .75rem;border-radius:var(--r-s)}
.whole p{font-size:1.1875rem;max-width:60ch;overflow-wrap:anywhere}
.whole .small{font-size:var(--t-s)}
.to-page{display:inline-flex;align-items:center;min-height:44px;font-weight:700}
.whole .remark{font-size:1rem;border-inline-start:4px solid var(--amber-text);padding-inline-start:.75rem}
.made-up{background:var(--amber);color:var(--amber-ink);font-weight:700;padding:.75rem var(--pad);text-align:center}
.two{display:grid;gap:1.25rem}
.two>*{min-width:0}
.two h2{display:flex;align-items:center;min-height:44px}
.facts{margin-top:.5rem}
.facts{display:grid;gap:.625rem}
.fact{background:var(--sheet);border:1px solid var(--line);border-radius:var(--r);padding:.875rem 1rem;display:grid;gap:.5rem}
.fact-h{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.25rem .75rem}
.fact h3{font-family:var(--body);font-size:1rem}
.val{background:var(--foil);border-radius:var(--r-s);padding:.5rem .75rem;font:500 1.1875rem/1.45 var(--display);overflow-wrap:anywhere}
.val li+li{border-top:1px solid var(--foil-3);margin-top:.25rem;padding-top:.25rem}
.val.no{font:400 1rem/1.5 var(--body);color:var(--ink-2)}
.why{font-size:var(--t-s);color:var(--ink-2);overflow-wrap:anywhere}
.slips{display:grid;gap:.5rem}
.slip{border:1px solid var(--edge);border-radius:var(--r-s);padding:.375rem .75rem .5rem;min-width:0}
.slip h4{font:600 var(--t-xs)/1.5 var(--body);color:var(--ink-2)}
.slip p{font:500 1rem/1.55 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere}
.slip p.no{font-family:var(--body);color:var(--ink-2)}
.slip mark{background:var(--amber);color:var(--amber-ink);font-weight:700;border-bottom:3px solid var(--amber-ink)}
.gap{display:inline-block;width:.7em;height:1em;vertical-align:-.1em;background:var(--amber-soft);border:2px solid var(--amber-ink);border-radius:3px;margin:0 1px}
.sheet+.sheet{margin-top:1rem}
.sheet-h{display:flex;align-items:center;justify-content:space-between;min-height:44px}
.sheet-h label{display:flex;align-items:center;gap:.5rem;min-height:44px;padding:0 .75rem;border:1px solid var(--edge);border-radius:var(--r-s);background:#fff;font-weight:600;cursor:pointer}
.sheet-h input{width:20px;height:20px;accent-color:var(--carbon);margin:0}
.view{overflow:auto;border:1px solid var(--edge);border-radius:var(--r-s);background:#fff;margin-top:.5rem;max-height:80vh}
.view img{display:block;width:100%;height:auto;max-width:none}
.sheet:has(input:checked) .view img{width:240%}
details{margin-top:1.25rem}
summary{cursor:pointer;font-weight:700;color:var(--carbon-2);min-height:44px;display:flex;align-items:center;gap:.5rem}
summary::before{content:"+";font-size:1.25rem}[open]>summary::before{content:"\\2212"}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:400 .875rem/1.5 var(--mono);background:var(--sheet);border:1px solid var(--line);border-radius:var(--r-s);padding:.75rem;margin:.25rem 0 1rem}
.foot{display:grid;max-width:none;padding-inline:0}.foot p{max-width:80ch}
@media (min-width:700px){
  .to-page{display:none}
  .two{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  .pages{order:-1;position:sticky;top:1rem;max-height:calc(100vh - 2rem);overflow:auto}
  .view{max-height:none}.pages.one{display:grid;grid-template-rows:auto minmax(0,1fr)}
  .pages.one .sheet{display:grid;grid-template-rows:auto minmax(0,1fr);min-height:0}
}
@media print{.sheet-h label,.to-page{display:none}.pages{position:static;max-height:none;order:0}.two{display:block}.view{max-height:none}.fact{break-inside:avoid}.slip mark{background:none;border:1px solid #000}}
"""


def _uri(kind, data):
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def _style(lang):
    """The project's own tokens and kit, with the heading font inside the file. Hindi letters add 90 KB, so only a Hindi report carries them."""
    css = (ROOT / "ui" / "tokens.css").read_text(encoding="utf-8")
    font = lambda name: _uri("font/woff2", (ROOT / "app" / "fonts" / name).read_bytes())
    keep = ["eczar-latin.woff2"] + ["eczar-devanagari.woff2"] * (lang == HI)
    css = re.sub(r"@font-face\{[^}]*\}", lambda m: next((re.sub(r"url\([^)]*\)", f"url({font(k)})", m[0]) for k in keep if k in m[0]), ""), css).replace("font-display:optional", "font-display:block")
    return css + (ROOT / "ui" / "kit.css").read_text(encoding="utf-8") + CSS


def _picture(data):
    """The page as Patram saw it. A large photo is packed as JPEG, so that the report stays a size one can send."""
    kind = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    if len(data) > 1_500_000:
        with Image.open(io.BytesIO(data)) as im:
            im = im.convert("RGB")
            im.thumbnail((2000, 2000))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=82)
        data, kind = out.getvalue(), "image/jpeg"
    with Image.open(io.BytesIO(data)) as im:
        size = im.size
    return _uri(kind, data), size


def _chip(status, lang, tone):
    return f'<span class="st {tone[status]}"><svg viewBox="0 0 24 24" aria-hidden="true">{SHAPE[status]}</svg><span>{STATUS[status][lang]}</span></span>'


def _slip(title, pieces, lang):
    if pieces is None:
        return f'<div class="slip"><h4>{title}</h4><p class="no">{say("not_read", lang)}</p></div>'
    body = "".join((f"<mark>{html.escape(t)}</mark>" if t.strip() else '<span class="gap"></span>') if differs else html.escape(t) for t, differs in pieces)
    return f'<div class="slip"><h4>{title}</h4>' + (f"<p>{body}</p>" if "".join(t for t, _ in pieces) else f'<p class="no">{say("found_none", lang)}</p>') + "</div>"


def _fact(field, d, readings, lang):
    status, text = d["status"], value_text(field, d["value"], lang)
    if text:
        lines = text.split("\n")
        value = f'<ul class="val" role="list">{"".join(f"<li>{html.escape(x)}</li>" for x in lines)}</ul>' if len(lines) > 1 else f'<p class="val">{html.escape(text)}</p>'
    else:
        value = f'<p class="val no">{say(NO_VALUE[status], lang)}</p>'
    a, b = (value_text(field, d[r], lang) for r in "ab")
    slips = ""
    if (status != ACCEPT and (a or b)) or a.lower() != b.lower():
        left, right = mark(a, b, whole=field == "action")
        slips = '<div class="slips">' + _slip(say("a", lang), left if "A" in readings else None, lang) + _slip(say("b", lang), right if "B" in readings else None, lang) + "</div>"
    why = " ".join(html.escape(r) for r in reasons(field, d, lang))
    return f'<li class="fact"><div class="fact-h"><h3>{FIELD[field][lang]}</h3>{_chip(status, lang, QUIET)}</div>{value}<p class="why">{why}</p>{slips}</li>'


def report(result, pages, lang=EN):
    """The whole report as one HTML text. Everything a model or a file name says is escaped, and the page may load nothing."""
    doc, esc = result["document"], html.escape
    status, sentence = headline(result, lang)
    one = len(pages) == 1
    sheets = ""
    for n, data in pages:
        src, (w, h) = _picture(data)
        name = say("the_page", lang) if one else say("page_n", lang, n=n)
        sheets += (f'<section class="sheet"><div class="sheet-h"><h2>{name}</h2><label><input type="checkbox"> {say("larger", lang)}</label></div>'
                   f'<div class="view" tabindex="0" role="region" aria-label="{name}"><img src="{src}" width="{w}" height="{h}" alt="{esc(doc["file"])}, {say("page_n", lang, n=n)}"></div></section>')
    raw = "".join(f'<h3>{say(r.lower(), lang)}</h3>' + (f'<p class="small">{say("cut", lang)}</p>' if x["truncated"] else "") + f'<pre>{esc(x["raw_text"])}</pre>' for r, x in result["readings"].items())
    reader = say("live" if result["source"] == "patram" else "saved", lang, r=esc(str(result["run"])))
    remarks = "".join(f'<p class="remark">{esc(r)}</p>' for r in remarks_of(doc, lang))
    made_up = f'<p class="made-up">{say("made_up", lang)}</p>' if result["source"] == "fixture" else ""
    return _shell(doc["file"], f"""<div class="head"><h1>{say("title", lang)}</h1><p>{esc(pages_line(doc, lang))}</p></div>
<section class="panel whole">{_chip(status, lang, LOUD)}<p>{esc(sentence)}</p>{remarks}<p class="small">{say("by", lang)} {say("first", lang)}</p><a class="to-page" href="#page">{say("see", lang)}</a></section>
<div class="two">
<section><h2>{say("values", lang)}</h2><ol class="facts" role="list">{"".join(_fact(f, result["fields"][f], result["readings"], lang) for f in FIELDS)}</ol></section>
<div class="pages{' one' if one else ''}" id="page">{sheets}</div>
</div>
<details><summary>{say("wrote", lang)}</summary>{raw}</details>
<footer class="foot"><p>{say("about", lang)}</p><p>{say("made", lang, d=day(date.today().isoformat(), lang), r=reader, s=result["seconds"])}</p></footer>""", lang, made_up)


def no_report(name, message, lang=EN):
    """What is saved when nothing was read, so that an older report does not stay in its place."""
    return _shell(name, f"""<div class="head"><h1>{say("title", lang)}</h1><p>{html.escape(name)}</p></div>
<section class="panel whole">{_chip(ABSTAIN, lang, LOUD)}<p>{say("unread", lang)}</p><p class="small" lang="en">{html.escape(message)}</p></section>""", lang)


def _shell(title, main, lang, banner=""):
    style = _style(lang)
    allowed = "'sha256-" + base64.b64encode(hashlib.sha256(style.encode()).digest()).decode() + "'"
    return f"""<!doctype html>
<html lang="{'hi' if lang == HI else 'en'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; font-src data:; style-src {allowed}; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>{html.escape(title)} · RokPatra</title>
<style>{style}</style>
</head>
<body>
<header class="bar"><div class="bar-in"><span class="brand">{MARK}<span>RokPatra</span></span></div></header>
{banner}<main class="page">
{main}
</main>
</body>
</html>
"""


# ---------------------------------------------------------------- for the command line and the notebook
SAVED_AS = {}           # {where a report was saved: the file it is about}, so that two files of one name never share a report


def exit_code(result):
    return OK if result["document"]["result"] == "accepted" else PERSON


def save(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def as_json(answer):
    return json.dumps(answer, ensure_ascii=False, indent=1)


def show(path, reader, out="/kaggle/working/answers", height=900, lang=EN, pages=None):
    """For the notebook: read one file, print the table, save the JSON and the report, and show the report under the cell."""
    from IPython.display import HTML, display
    path, n = Path(path), 1
    name = first = re.sub(r"[\s\\/:*?\"<>|#%&]+", "_", path.name) + (f"_pages_{re.sub(r'[^0-9,-]+', '', str(pages))}" if pages else "")
    while SAVED_AS.setdefault(str(Path(out) / name), str(path)) != str(path):
        n, name = n + 1, f"{first}-{n + 1}"
    print(path)
    try:
        document = onepage.open_pages([path], onepage.page_numbers(str(pages)) if pages else None)
        result = onepage.read(document, reader)
        page = report(result, document["pages"], lang)
    except Exception as why:                                                # one bad file must not end the cell, and it must not look like an answer
        plain = isinstance(why, (CannotRead, UnknownPage))
        if not plain:
            traceback.print_exc()
        message = str(why) if plain else "The page could not be read. Nothing is said about it."
        save(Path(out) / f"{name}.json", as_json({"state": "error", "message": message}))
        save(Path(out) / f"{name}.html", no_report(path.name, message, lang))
        return print(f"{STATUS[ABSTAIN][lang]}: {message}\n")
    save(Path(out) / f"{name}.json", as_json(result))
    save(Path(out) / f"{name}.html", page)
    print(table(result, lang, 118) + f"\n\nSaved: {name}.html and {name}.json\n")
    page = page.replace('href="#page"', 'href="about:srcdoc#page"')         # inside a frame a plain #page would load the notebook into the frame
    with warnings.catch_warnings():                                          # IPython would tell the reader to use another call, under every report
        warnings.simplefilter("ignore")
        frame = HTML(f'<iframe srcdoc="{html.escape(page)}" width="100%" height="{height}" title="{html.escape(path.name)}"></iframe>')
    display(frame)


def _saved_hint(document):
    try:
        onepage.SavedReader().answers([data for _, data in document["pages"]])
        return " We hold a saved reading of exactly this page: add --reader cache to see it."
    except Exception:
        return ""


def main(argv=None, reader=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", metavar="FILE", help="a PDF or a picture; several pictures are the pages of one document")
    ap.add_argument("--pages", help="pages of a PDF, like 2 or 1-3 or 1,3; without it the first %d" % onepage.FIRST_PAGES)
    ap.add_argument("--reader", choices=("patram", "cache"), default="patram", help="patram reads the page now; cache looks for a saved reading of exactly this page")
    ap.add_argument("--json", metavar="OUT", help="save the answer, in the shape of the server's /api/read")
    ap.add_argument("--html", metavar="OUT", help="save a report: one file with the page and both readings")
    ap.add_argument("--4bit", dest="four_bit", action="store_true", help="read in 4 bits, for one card with 16 GB")
    ap.add_argument("--model-files", metavar="FOLDER", help="a folder with the Patram 1.5 files; without it they come from Hugging Face")
    ap.add_argument("--lang", choices=("en", "hi"), default="en", help="language of the table and the report")
    a = ap.parse_args(argv)
    for out in filter(None, (a.json, a.html)):
        if Path(out).suffix.lower() in onepage.KINDS or Path(out).resolve() in [Path(f).resolve() for f in a.files]:
            ap.error(f"{out} looks like a page. The answer would be written over it: give a name that ends with .json or .html.")
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure", lambda **_: None)(encoding="utf-8")
    lang, document = HI if a.lang == "hi" else EN, None
    try:
        document = onepage.open_pages(a.files, onepage.page_numbers(a.pages) if a.pages else None)
        if reader is None:
            reader = onepage.SavedReader() if a.reader == "cache" else onepage.load_model(a.four_bit, a.model_files, lambda t: print(t, file=sys.stderr))
        result = onepage.read(document, reader)
    except (CannotRead, UnknownPage) as why:
        state, message = "unknown_page" if isinstance(why, UnknownPage) else "error", str(why)
        if state == "error" and document and a.reader == "patram":
            message += _saved_hint(document)
    except Exception:
        traceback.print_exc()
        state, message = "error", "Something went wrong. The details are printed above. Nothing is said about this page."
    else:
        print(table(result, lang))                                          # first of all, so that no answer is lost when a file cannot be written
        written = _write([(a.json, lambda: as_json(result)), (a.html, lambda: report(result, document["pages"], lang))])
        return exit_code(result) if written else PROBLEM
    print(message, file=sys.stderr)
    _write([(a.json, lambda: as_json({"state": state, "message": message})), (a.html, lambda: no_report(" + ".join(a.files), message, lang))])
    return PROBLEM


def _write(files):
    """True when every file that was asked for is on the disk."""
    good = True
    for path, text in files:
        try:
            if path:
                save(path, text())
        except Exception as why:
            if not isinstance(why, OSError):
                traceback.print_exc()
            good = False
            print(f"{path} could not be written ({getattr(why, 'strerror', None) or why}). The answer itself is printed on the screen.", file=sys.stderr)
    return good


if __name__ == "__main__":
    sys.exit(main())
