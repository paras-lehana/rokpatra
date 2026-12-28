"""A reply for a phone with no app: someone sends the ingredients of a medicine as a text message and gets the order back.

reply(text, registry, lang=None, on=None) -> {text, parts, result, lang}

`result` is the code of lookup.check() (MATCH, CONDITIONAL, SIMILAR, NOT_FOUND, NEED_MORE), or HELP, ADVICE (a question for a doctor),
BAD_DATE (a day that does not exist, has no year or is still to come) or TOO_LONG. A reply never takes more than two SMS parts: 306 letters of the plain phone alphabet, or 134 when it holds Indian letters. When it
would, the name of the medicine is shortened first, then the words of the order. The order number, its date and the day the data runs up to
always stay. No phone number is connected: this file only writes the words. work/lib/message.js mirrors it; both must pass
data/message_cases.json.
"""
import math
import re
from itertools import chain, product

from .drugs import unit_name
from .lookup import ACTIVE, GROUP_NAMES, _DOSE_PACK, _same_strength, made_on
from .search import (_N, _RX, _SOME_AMOUNT, _and, _fill, _w, ADVICE, SWALLOWED, BANNED, BODY, ahead, asked_about, asked_day, asked_number, beside_number, by_number, cap, day, did, drug, for_use, form_words, head, import_only, known_part,
                     language, limit_words, look_up, not_started, opened, order_days, order_then, period, products, read, stopped_anyway, strange, tidy)

LONGEST = 480                               # letters in one incoming message: about three SMS
PARTS = 2
# The plain phone alphabet (GSM 03.38). A letter of the second set takes two places.
GSM = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
GSM_TWO = set("^{}\\[~]|€")

HELP = re.compile("^" + _N + r"(?:help|start|info|menu|hi+|hello|hey|namaste|namaskar|ok|okay|thanks|thank you|madad|sahayata|मदद|सहायता|हेल्प|नमस्ते|नमस्कार|धन्यवाद)?" + _N + "$", _RX)
HINDI, ENGLISH = _w("hindi|हिंदी|हिन्दी"), _w("english|angrezi|अंग्रेजी|इंग्लिश")
EXAMPLE = "NIMESULIDE 200 MG TABLET"
# What is missing: in English, in Hindi, and what stands for it in the message to send again.
ASK = {"strength": ("strength", "मात्रा", ".. MG"), "form": ("tablet or syrup", "रूप", "TABLET"), "kind": ("the exact form", "रूप", "SR TABLET"),
       "age": ("age", "उम्र", ".. YEARS"), "species": ("person or animal", "इंसान/पशु", "PERSON"), "animal": ("the animal", "पशु कौन सा", "CATTLE")}
# The kinds of a form to choose from: for the message to send again, and the question in Hindi, where the message to send again seldom fits.
KINDS = {"dispersible tablet": ("DISPERSIBLE OR PLAIN TABLET", "dispersible या नहीं"), "ear drops": ("EAR OR EYE DROPS", "कान की या आँख की"), "eye ointment": ("EYE OR SKIN OINTMENT", "आँख का या त्वचा का"),
         "topical spray": ("SKIN OR NASAL SPRAY", "त्वचा का या नाक का"), "with enteric coated tablet": ("ENTERIC COATED TABLET", "enteric या नहीं"),
         "with enteric coated granules": ("ENTERIC COATED TABLET", "enteric या नहीं"), "syrup, suspension, oral liquid": ("ORAL DROPS OR EYE DROPS", "पीने की ड्रॉप्स या आँख की"), "kit": ("KIT", "किट या नहीं"), "tablet": ("TABLET", "गोली या नहीं"), "capsule": ("CAPSULE", "कैप्सूल या नहीं"),
         "suspension": ("SUSPENSION", "सस्पेंशन या नहीं"), "injection": ("INJECTION", "इंजेक्शन या नहीं"), None: ("SR TABLET", "SR या नहीं")}
STATUS = {"prohibited": ("PROHIBITED", "प्रतिबंधित"), "suspended": ("SUSPENDED", "निलंबित"), "restricted": ("RESTRICTED", "शर्त लागू"),
          "allowed_again": ("ORDER LIFTED", "रोक हटी"), "stayed": ("ORDER ON HOLD", "आदेश स्थगित"), "unknown": ("NOT SETTLED", "तय नहीं")}
TAILS = [(" Show your doctor or pharmacist. Orders read up to {until}.", " डॉक्टर या फ़ार्मासिस्ट को दिखाएँ। {until} तक के आदेश।"),
         (" Show your doctor or pharmacist. Read up to {until}.", " डॉक्टर/फ़ार्मासिस्ट को दिखाएँ। आदेश {until} तक।")]
SHORT_TAIL = [(" Read up to {until}.", " आदेश {until} तक।")]
LAST_TAIL = [(" Show your doctor. Read up to {until}.", " डॉक्टर को दिखाएँ। आदेश {until} तक।")]              # only when nothing fits with the others
SAY = {
    "on_day": ("On {day}, ", "{day} को "),
    "now": ("Today: ", "आज: "),
    "stopped": ("{drug}: {status} by {no} of {date}.{text}", "{drug}: {status}, {no}, {date}।{text}"),
    "allowed_again": ("{drug}: ORDER LIFTED. {no} of {date} was withdrawn or set aside on {since}. This does not clear the medicine.{text}{after}", "{drug}: रोक हटी, {since}। {no}, {date}।{text}{after} पर हरी झंडी नहीं।"),
    "stayed": ("{drug}: ORDER ON HOLD. {no} of {date} stopped it, and a court has put that order on hold.{text}{after}", "{drug}: {no}, {date} की रोक अदालत ने स्थगित की है।{text}{after}"),
    "unknown": ("{drug}: NOT SETTLED. {no} of {date} is an order against it. Where it stands is not clear.{text}{after}", "{drug}: {no}, {date} का आदेश, स्थिति तय नहीं।{text}{after}"),
    "left_out": ("{drug}: NOT SETTLED. {no} of {date} leaves it out by its own words.{text}{after}", "{drug}: स्थिति तय नहीं। {no}, {date} के शब्द इसे बाहर रखते हैं।{text}{after}"),
    "sale": (" On that day only its making was stopped; its sale was stopped from {day}.", " तब सिर्फ़ बनाना बंद था; बिक्री {day} से बंद।"),
    "import": (" Import only.", " सिर्फ़ आयात।"),
    "conditions": (" Read the conditions in the order.", " शर्तें भी हैं।"),
    "misses": {"strength": (" The strength you sent is not in its conditions.", " यह मात्रा शर्त से बाहर।"), "form": (" The form you sent is not in its conditions.", " यह रूप शर्त से बाहर।"),
               "age": (" Its conditions name adults only.", " शर्त: सिर्फ़ वयस्क।")},
    "below": (" The label must warn: not for children below {age}.", " लेबल: {age} साल से छोटे को नहीं।"),
    "depends": ("{drug}: {no} of {date} may cover it.{after}{text}", "{drug}: {no}, {date} लागू हो सकता है।{after}{text}"),
    "depends_short": ("{drug}: {no} of {date} may cover it.{after}{text}", "{drug}: {no}, {date} शायद लागू।{after}{text}"),
    "again": (" Send again with {ask}: {example}.", " ऐसे भेजें: {example}।"),
    "also": (" Send also {ask}.", " लिखें: {ask}।"),
    "outside": ("{drug}: orders name it, such as {no} of {date}, but not for what you sent.{after} This does not clear the medicine.", "{drug}: {no}, {date} में आपकी बात नहीं है।{after} यह हरी झंडी नहीं।"),
    "outside_later": ("{drug}: orders name it, but not for what you sent.{after} This does not clear the medicine.", "{drug}: आदेश हैं, इस पर नहीं।{after} हरी झंडी नहीं।"),
    "similar": ("{drug}: no exact match. Almost the same product is {status} by {no} of {date}: {text}.{after}", "{drug}: यही नहीं, पर लगभग ऐसी दवा {status}: {no}, {date}।{after}"),
    "import_only": ("{drug}: {no} of {date} stops import only: {text}. A pharmacist has to decide if yours is covered.{after}", "{drug}: {no}, {date} सिर्फ़ आयात पर रोक लगाता है।{after}"),
    "person": ("{drug}: {no} of {date} covers a whole class of medicines. A pharmacist has to decide if this one belongs to it.{text}{after}", "{drug}: {no}, {date} दवाओं के पूरे वर्ग पर है।{text}{after}"),
    "use": ("{drug}: {no} of {date} covers some uses only. A pharmacist has to decide if it covers yours.{after}", "{drug}: {no}, {date} कुछ ही इस्तेमाल पर है।{after}"),
    "one_form": ("{drug}: {no} of {date} covers one kind of form only: {form}. A pharmacist has to decide if yours is of that kind.{after}", "{drug}: {no}, {date} एक ही रूप पर है: {form}।{after}"),
    "one_test": ("{drug}: {no} of {date} covers one kind of this test only. A pharmacist has to decide if yours is of that kind.{after}", "{drug}: {no}, {date} एक ही क़िस्म के टेस्ट पर है।{after}"),
    "group": ("{drug}: the name of a group, not of a medicine.{text} Send every name printed on the pack, like: {example}.", "{drug}: वर्ग का नाम है, दवा का नहीं।{text} पैक पर छपे सभी नाम भेजें।"),
    "whole": (" Orders cover whole groups, such as {no} of {date}.", " वर्गों पर भी आदेश हैं, जैसे {no}, {date}।"),
    "came_later": (" {no} of {date} came later and may cover it.", " बाद में {no}, {date}।"),
    "starts_later": (" {no} of {date} may cover it, but only from {starts}.", " {no}, {date}, पर {starts} से लागू।"),
    "not_then": ("{drug}: no order in force on that day found.{after}{text}", "{drug}: उस दिन लागू आदेश नहीं मिला।{after}{text}"),
    "on_day_not_then": ("{drug}: no order in force found.{after}{text}", "{drug}: लागू आदेश नहीं मिला।{after}{text}"),       # the day itself was already said
    "not_found": ("{drug}: not found in the orders we have read. This does not clear the medicine.{text}", "{drug}: हमारे पढ़े आदेशों में नहीं मिला। यह हरी झंडी नहीं है।{text}"),
    "part": (" Stopped combinations contain it: send every ingredient on the pack.", " सभी घटक भेजें।"),
    "offer": ("We do not know the name {drug}. Did you mean {offer}? Send the right name with the strength.", "{drug} नाम नहीं मिला। क्या यह {offer} है? सही नाम और मात्रा भेजें।"),
    "unread": ("We do not know the name {drug}. Send the ingredients printed on the pack, not the brand name, like: {example}.", "{drug} नाम नहीं मिला। ब्रांड नहीं, घटक लिखें, जैसे: {example}।"),
    "unread_stopped": ("We do not know the name {drug}. Without it: {text}: {status} by {no} of {date}.", "{drug} नाम नहीं मिला। बाकी {text}: {status}, {no}, {date}।"),
    "several": ("You sent {n} products. Send them one at a time, like: {example}. If it is one product, join its ingredients with +.", "आपने {n} दवाएँ भेजीं। एक-एक करके भेजें। अगर एक ही दवा है, तो घटक + से जोड़ें।"),
    "one_of": ("You sent {n} products. At least {stopped} of them stopped: ", "{n} में से कम से कम {stopped} पर रोक: "),
    "order": ("{no} of {date}: {text}. {status} since {since}.", "{no}, {date}: {text}। {status}, {since} से।"),
    "order_same": ("{no}, {status} since {date}: {text}.", "{no}, {date} से {status}: {text}।"),                      # the same day said once, for a long name
    "new": ("New order {no}", "अब {no}"),
    "not_yet": ("{no} of {date} had not been made on that day.{text}", "उस दिन तक {no}, {date} नहीं आया था।{text}"),
    "not_started": ("{no} of {date} had not started on that day.{text}", "उस दिन तक {no}, {date} लागू नहीं हुआ था।{text}"),
    "before": (" Before it: {no} of {date}, {text}. {status} since {since}.", " पहले {no}, {date}: {status}।"),
    "many": ("{no} of {date} covers {n} entries. Send the name of the medicine.", "{no}, {date} में {n} प्रविष्टियाँ हैं। दवा का नाम भेजें।"),
    "twice": ("{no} was used on {days}. Send the year too, like: {example}.", "{no}: {days}। साल भी लिखें, जैसे: {example}।"),
    "more_orders": (" Send each order on its own.", " हर आदेश अलग भेजें।"),
    "no_number": ("{no} is not among the orders we have read.", "{no} हमारे पढ़े आदेशों में नहीं है।"),
    "help": ("RokPatra tells you if a government order stops a medicine. Send the ingredients printed on the pack, one medicine at a time, like: {example}. For Hindi, send HINDI.",
             "RokPatra: पैक पर छपे घटक भेजें, एक बार में एक दवा, जैसे: {example}। For English, send ENGLISH."),
    "advice": ("Please ask your doctor or pharmacist about dose, side effects or another medicine. We only read the orders. To check a medicine, send: {example}.",
               "खुराक, साइड इफ़ेक्ट या दूसरी दवा के बारे में डॉक्टर या फ़ार्मासिस्ट से पूछें। हम सिर्फ़ आदेश पढ़ते हैं।"),
    "urgent": ("If someone has swallowed too much or the wrong medicine, go to a hospital or call a doctor now. We only read the orders.", "गलत या ज़्यादा दवा निगल ली हो तो अभी अस्पताल जाएँ या डॉक्टर को बुलाएँ। हम सिर्फ़ आदेश पढ़ते हैं।"),
    "odd_day": ("We cannot read {day} as a day. Write it like 15 June 2020, with the year.", "{day}: यह तारीख़ समझ नहीं आई। साल के साथ ऐसे लिखें: 15 जून 2020।"),
    "future": ("{day} is still to come, so no order can be checked for it. Ask for today or for a day that has passed.", "{day} अभी आया नहीं है, इसलिए उस दिन का जवाब नहीं दे सकते। आज का या किसी बीते दिन का सवाल भेजें।"),
    "long": ("That message is too long. Send one medicine at a time, like: {example}.", "संदेश बहुत लंबा है। एक बार में एक दवा भेजें, जैसे: {example}।"),
}


def measure(text):
    """(letters, parts) of a text message."""
    if all(c in GSM or c in GSM_TWO for c in text):
        letters, one, more = len(text) + sum(c in GSM_TWO for c in text), 160, 153
    else:
        letters, one, more = len(text.encode("utf-16-le")) // 2, 70, 67
    return letters, 1 if letters <= one else math.ceil(letters / more)


def _plain(text):
    """The orders print long dashes and curved quotes; the plain phone alphabet has neither."""
    for a, b in zip("–—−’‘“”µμ×", "---''\"\"uux"):
        text = text.replace(a, b)
    return text


def _cut(text, most):
    """Whole words of a text, with three dots when some are left out."""
    if len(text) <= most:
        return text
    whole = re.sub(r"[\s,;:+(]+$", "", re.sub(r"\S*$", "", text[:most - 2]))
    return (whole or text[:most - 3]) + "..."


def _wordings(ingredients, lang):
    """The medicine, longest wording first."""
    names = [cap(i["name"]) for i in ingredients]
    more = f" + {len(names) - 1} {'और' if lang == 'hi' else 'more'}"
    return [_plain(n) for n in [drug(ingredients, lang), " + ".join(names)] + ([names[0] + more, _cut(names[0], 12) + more, _cut(names[0], 9) + more] if len(names) > 1 else [_cut(names[0], 24), _cut(names[0], 16)])]


def _echo(names):
    """Unknown words that are fit to send back: letters only, and short."""
    words = [n if re.fullmatch(r"[A-Za-z][0-9]{1,2}", n) else re.sub(r"[^A-Za-z\u0900-\u0D7F -]", "", n)[:20].strip(" -") for n in names]      # "b12" keeps its number
    return ", ".join([w for w in words if w][:3])


def _again(ingredients, want, form, kind, then, printed):
    """The message to send next time, with a gap or a sample for what is missing. A day that was asked for stays in it.
    printed: {name: strength in the order}. An amount in a unit that cannot be compared with the order's, and two amounts for one name, are asked for again, in the order's unit."""
    def one(i):
        rule = printed.get(i["name"])
        if "strength" not in want or i["strength"] and not isinstance(i["strength"], list) and (not rule or _same_strength(rule, i["strength"]) is not None):
            return drug([i]).upper()
        return f"{cap(i['name'])} .. {unit_name(rule['unit']) if rule else 'mg'}".upper()
    names = " + ".join(map(one, ingredients))
    return " ".join([_plain(names)] + ([form.upper()] if form and "kind" not in want else []) + [kind if k == "kind" else ASK[k][2] for k in want if k != "strength"] + ([day(then).upper()] if then else []))


def _whom(found):
    """Who the medicine is for, when the message says so."""
    low = found["age"] if found["age"] is not None else (found["ages"] or (None,))[0]
    return ", पशु" if found["species"] == "animal" else ", वयस्क" if low is not None and low >= 18 else ", बच्चा" if found["child"] or low is not None and found["age"] is not None else ""


def reply(text, registry, lang=None, on=None):
    line = tidy(re.sub(r"\s*[\r\n]+\s*", " ¶ ", str(text or "").strip()))               # a new line may stand between two products
    lang = "hi" if HINDI.search(line) else "en" if ENGLISH.search(line) else lang or language(line)
    line = ENGLISH.sub(" ", HINDI.sub(" ", line)).strip()
    flat = line.replace(" ¶ ", " ")
    hi, lead, after, beside, dated = lang == "hi", "", "", "", ""

    def date(iso):
        y, m, d = iso.split("-")
        return f"{int(d)}.{int(m)}.{y}" if hi else day(iso)

    def send(key, result, tail=(TAILS, LAST_TAIL), drugs=("",), texts=("",), example=EXAMPLE, **values):
        """The fullest wording that fits in two parts. Several keys: the next one only when no text fits under the one before it."""
        keys = [key] if isinstance(key, str) else key
        for number, then_came, key, words, name, end in chain.from_iterable(product([number], [more], keys, texts, drugs, ends) for number in dict.fromkeys((beside, "")) for more in dict.fromkeys((after, "")) for ends in tail or ([("", "")],)):
            out = lead + _plain(_fill(SAY[key], lang, example=example, text=words, drug=name, after=then_came, **values)) + number + _fill(end, lang, until=date(registry["covers_until"]))
            if measure(out)[1] <= PARTS:
                break
        return {"text": out, "parts": measure(out)[1], "result": result, "lang": lang}

    if len(flat) > LONGEST:
        return send("long", "TOO_LONG", tail=False)
    if HELP.search(flat):
        return send("help", "HELP", tail=False)
    if SWALLOWED.search(flat):
        return send("urgent", "ADVICE", tail=False)
    line, odd, order = opened(line, registry)
    when, bare = period(line, on or registry["built_on"])
    to_come = ahead(when, registry)
    parts = [] if order else products(bare, registry)
    line, bare = line.replace("¶", " "), bare.replace("¶", " ")
    found = read(bare, registry)
    if to_come and (found["names"] or found["form"] or _SOME_AMOUNT.search(bare)) and not when["asked"]:                        # "05-2027" beside a product is a day on its pack
        when, dated = None, SAY["now"][hi]
    then = asked_day(when, registry)                                            # "1 May 2016" in the message: the answer is for that day and says so
    on = then or on
    if ADVICE.search(_DOSE_PACK.sub(" ", line)) or BODY.search(line) and not (BANNED.search(line) and found["names"]):
        if order or not stopped_anyway(bare, registry, on):
            return send("advice", "ADVICE", tail=False)
        if not for_use(bare):                                                   # an order stops this very product: that comes first
            found, parts = read(asked_about(bare), registry), []
    if odd:                                                                     # never dropped without a word: the answer would be for today
        return send("odd_day", "BAD_DATE", tail=False, day=odd)
    if to_come and when:
        return send("future", "BAD_DATE", tail=False, day=to_come[:4] if to_come[4:] == "-01-01" and when["to"] == to_come[:4] + "-12-31" else day(to_come, lang))
    if then:
        dated = SAY["on_day"][hi].replace("{day}", date(then))
    elif when and not when["to"] and not on:                                    # "last month" is no single day: the answer is for today and says so
        dated = SAY["now"][hi]
    if parts:                                                                   # each product alone: joined, they would be another product
        parts = [read(s, registry) for s in parts]
        stopped = [s for s in parts if (b := look_up(s, strange(s), registry, on))["result"] == "MATCH" and b["status"] in ACTIVE[:2]]
        if not stopped:
            return send("several", "NEED_MORE", tail=False, n=len(parts))
        found, lead = stopped[0], _fill(SAY["one_of"], lang, n=len(parts), stopped=len(stopped)) + " "
    number = by_number(order, found, registry, on) if order else None
    if number:
        a = number
        beside = SAY["more_orders"][hi] if order["more"] else ""
    elif (odd_words := strange(found)) and len(odd_words) <= 4 or found["names"]:      # a word we do not know is said back, never dropped
        a = look_up(found, odd_words, registry, on)
        beside = beside_number(order, a, registry, lang) if order else ""
    else:
        return send("help", "HELP", tail=False)
    result, matches = a["result"], a["matches"]

    groups = [i["name"] for i in a["ingredients"] if i["name"] in GROUP_NAMES]
    if groups:                                                                  # "antihistamine" is the name of a group
        words = [""]
        if matches:
            no, made = order_then(next(e for e in registry["entries"] if e["id"] == matches[0]["id"]), on)
            words.insert(0, _fill(SAY["whole"], lang, no=no, date=date(made)))
        return send("group", result, tail=False, drugs=[", ".join(map(cap, groups)), cap(groups[0])], texts=words)
    if "name" in a["ask"]:
        names = _echo(a["unknown_names"])
        offered = list(dict.fromkeys(cap(n) for near in a["suggestions"].values() for n in near))[:2]
        if not names:
            return send("help", "HELP", tail=False)
        if known := known_part(found, registry, on):                            # the word we do not know must never hide a ban
            top = known["matches"][0]
            no, made = order_then(next(e for e in registry["entries"] if e["id"] == top["id"]), on)
            return send("unread_stopped", result, drugs=[names, _cut(names, 20), _cut(names, 10)], texts=[dated + w for w in _wordings(known["ingredients"], lang)[hi and len(known["ingredients"]) > 1:]], status=STATUS[top["status"]][hi], no=no, date=date(made))
        if offered:
            return send("offer", result, tail=False, drugs=[names, _cut(names, 20)], offer=(" या " if hi else " or ").join(offered))
        return send("unread", result, tail=False, drugs=[names, _cut(names, 20)])

    lead += dated
    if number:
        if not matches:
            return send("no_number", result, no=asked_number(a["message"], lang))
        m = matches[0]
        no, days = m["via"]["no"] if m["via"] else head(m["id"])[0], order_days(matches)
        if len(days) > 1:
            return send("twice", result, tail=False, no=no, days=_and([date(d) for d in days], lang), example=f"{no.split('(')[0]} {days[-1][:4]}")
        before = []
        if len(matches) == 1 and m["status"]:                                    # an older order may have stood on that day
            old, made = order_then(next(e for e in registry["entries"] if e["id"] == m["id"]), on)
            before = [_fill(SAY["before"], lang, no=old, date=date(made), text=_cut(m["text"].rstrip("."), n) + limit_words(m, lang), status=STATUS[m["status"]][hi], since=date(m["since"])) for n in (120, 60, 24)]
        if " had not been made yet on " in a["message"]:
            return send("not_yet", result, no=no, date=date(days[0]), texts=before or [""])
        if waits := not_started(a):
            return send("not_started", result, no=waits[0], date=date(waits[1]), texts=before or [""])
        if len(matches) > 1:
            return send("many", result, no=no, date=date(days[0]), n=len(matches))
        texts = [_cut(m["text"].rstrip("."), n) + limit_words(m, lang) for n in (200, 120, 60, 24)]          # what the name leaves out is never cut
        alone = limit_words(m, lang)[2:]                                         # when even the shortest name does not fit: "for children below 4 years"
        if m["via"]:                                                            # what happened since: all of it, or the last step, or only where it stands
            steps = [(s["what"], f"{date(s['date'])}: {words}") for s in m["later"] if not s["what"].startswith("Not settled") and (words := did(s["what"], lang))]
            new, since_then = m["id"].split("|")
            more = ["; ".join(words for _, words in steps), "; ".join(words for what, words in steps if not what.startswith("Noted")), *[words for _, words in steps[-1:]], *([_fill(SAY["new"], lang, no=new)] if made_on(m["via"]) < since_then <= (on or since_then) else [])]
            texts = [f"{text}{'।' if hi else '.'} {words}" for text, words in product(texts[2:], filter(None, more))] + texts[2:]
        keys, facts = ["order"] + ["order_same"] * (m["since"] == days[0]), dict(no=no, date=date(days[0]), status=STATUS[m["status"]][hi], since=date(m["since"]))
        full = send(keys, result, texts=texts, **facts)
        return full if full["parts"] <= PARTS or not alone else send(keys, result, texts=[alone], **facts)

    drugs = _wordings(a["ingredients"], lang)
    if later := a["came_later"]:                                                # the date of an order is the day it was made; the day it starts is said apart
        starts = later.get("starts")
        after = _fill(SAY["starts_later" if starts else "came_later"], lang, no=later["no"], date=date(later["date"]), starts=date(starts or later["date"]))
    not_then = "on_day_not_then" if then else "not_then"
    if result == "NOT_FOUND":
        return send(not_then if later else "not_found", result, drugs=drugs, texts=[_fill(SAY["part"], lang), ""] if a["mentions"] else [""])
    top = (matches if result != "SIMILAR" else a["similar"])[0]
    entry = next(e for e in registry["entries"] if e["id"] == top["id"])
    no, made = order_then(entry, on)
    where = {"no": no, "date": date(made)}
    if result == "SIMILAR":
        return send("similar", result, drugs=drugs, texts=[_cut(top["text"].rstrip("."), n) for n in (120, 60, 30)], status=STATUS[top["status"]][hi], **where)
    if top["applies"] == "class" and top["decide"] == "group" and top["import_only"]:
        return send("import_only", result, drugs=drugs, texts=[_cut(top["text"].rstrip("."), n) for n in (120, 60, 30)], **where)
    if top["applies"] == "class":
        return send({"use": "use", "form": "one_form", "kind": "one_test"}.get(top["decide"], "person"), result, drugs=drugs, texts=[_fill(SAY["import"], lang) if top["import_only"] else ""], form=form_words(top["form"] or "", lang), **where)
    if result == "CONDITIONAL":
        if not a["ask"]:
            if hi and later:                                                    # the strength and the patient make the sentence true, so they come before the words about the doctor
                full = send("outside_later", result, tail=(SHORT_TAIL,), drugs=[drugs[0] + _whom(found), drugs[0]], **where)
                if full["parts"] <= PARTS and after in full["text"]:
                    return full
            return send(("outside", "outside_later") if later else "outside", result, drugs=drugs, **where)      # the order that came later is worth more than the one that does not fit
        which = "gives food" in " ".join(a["questions"])
        named = next((m["form"] for m in matches if "form" in m["ask"] and m["form"]), None)
        want = ["kind" if k == "form" and (found["form"] or named == "kit") else "animal" if k == "species" and which else k for k in a["ask"] if k != "species" or "age" not in a["ask"]]     # an age says that it is for a person
        sample, exact = KINDS.get(named, KINDS[None])
        forms = list(dict.fromkeys(form_words(m["form"], lang) for m in matches if "form" in m["ask"] and m["form"]))
        odd_form = "form" in want and forms and not any(re.search("tablet|capsule|oral|syrup|release|enteric|kit", m["form"]) for m in matches if "form" in m["ask"] and m["form"])      # a soap, a suspension, an injection
        words_of = {**ASK, "form": (f"the form on the pack (named in orders: {', '.join(forms)})", f"रूप (आदेश में: {', '.join(forms)})")} if odd_form else ASK
        asks = lambda some: ", ".join(exact if k == "kind" else words_of[k][1] for k in some) if hi else _and([words_of[k][0] for k in some], lang)
        first = next((m["id"] for m in matches if "strength" in m["ask"]), None)
        printed = {i["name"]: i["strength"][0] if isinstance(i["strength"], list) else i["strength"] for e in registry["entries"] if e["id"] == first for i in e["ingredients"]}
        texts = [_fill(SAY["again"], lang, ask=asks(want), example=_again(a["ingredients"], want, found["form"], sample, then, printed))] * (not odd_form) + [_fill(SAY["also"], lang, ask=asks(some)) for some in (want, want[:2], want[:1])] + [_fill(SAY["also"], lang, ask=ASK["form"][1] if hi else "the form on the pack")] * bool(odd_form)
        return send(("depends", "depends_short"), result, drugs=drugs, texts=texts, **where)      # what does not fit is asked after the next message
    key = top["status"] or "unknown"
    if key == "prohibited" and import_only(entry):
        texts = [_fill(SAY["import"], lang)]
    elif top["condition_text"]:
        texts = [_fill(SAY["conditions"], lang)]
        if key == "restricted" and top["age_below"]:
            texts.insert(0, _fill(SAY["below"], lang, age=top["age_below"]))
        if not hi:
            texts.insert(0, " " + re.sub(r"(?<![.!?\"])$", ".", top["condition_text"]))
        if top["misses"]:                                                       # said before the conditions themselves, so that it is never cut
            missed = "".join(SAY["misses"][k][hi] for k in top["misses"]).replace(" शर्त से बाहर। यह रूप", " और रूप")      # both: said in one sentence
            texts = [missed + t for t in texts] + [missed, SAY["misses"][top["misses"][0]][hi]]
        if key in ("allowed_again", "unknown"):
            texts.append("")
    else:
        texts = [_fill(SAY["sale"], lang, day=date(top["sale_from"]))] if top["sale_from"] else [""]
    return send("left_out" if top["left_out"] else key if key in SAY else "stopped", result, drugs=drugs, texts=texts, status=STATUS[key][hi], since=date(top["since"]), **where)
