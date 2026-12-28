"""A reply for a phone with no app: someone sends the ingredients of a medicine as a text message and gets the order back.

reply(text, registry, lang=None, on=None) -> {text, parts, result, lang}

`result` is the code of lookup.check() (MATCH, CONDITIONAL, SIMILAR, NOT_FOUND, NEED_MORE), or HELP, ADVICE (a question for a doctor) or
TOO_LONG. A reply never takes more than two SMS parts: 306 letters of the plain phone alphabet, or 134 when it holds Indian letters. When it
would, the name of the medicine is shortened first, then the words of the order. The order number, its date and the day the data runs up to
always stay. No phone number is connected: this file only writes the words. work/lib/message.js mirrors it; both must pass
data/message_cases.json.
"""
import math
import re
from itertools import product

from .lookup import check, parse_query
from .search import (_N, _RX, _and, _fill, _w, ADVICE, BANNED, BODY, ORDINARY, cap, day, doubtful, drug, head, import_only, language, look_up, order_days, order_then, read,
                     tidy)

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
       "age": ("age", "उम्र", "40 YEARS"), "species": ("person or animal", "इंसान/पशु", "PERSON")}
STATUS = {"prohibited": ("PROHIBITED", "प्रतिबंधित"), "suspended": ("SUSPENDED", "निलंबित"), "restricted": ("RESTRICTED", "शर्त लागू"),
          "allowed_again": ("ORDER LIFTED", "रोक हटी"), "stayed": ("ORDER ON HOLD", "आदेश स्थगित"), "unknown": ("NOT SETTLED", "तय नहीं")}
TAILS = [(" Show your doctor or pharmacist. Orders read up to {until}.", " डॉक्टर या फ़ार्मासिस्ट को दिखाएँ। {until} तक के आदेश।"),
         (" Show your doctor or pharmacist. Read up to {until}.", " डॉक्टर/फ़ार्मासिस्ट को दिखाएँ। आदेश {until} तक।")]
SAY = {
    "stopped": ("{drug}: {status} by {no} of {date}.{text}", "{drug}: {status}, {no}, {date}।{text}"),
    "allowed_again": ("{drug}: ORDER LIFTED. {no} of {date} was withdrawn or set aside on {since}. This does not clear the medicine.{text}", "{drug}: रोक हटी, {since}। {no}, {date}।{text} पर हरी झंडी नहीं।"),
    "stayed": ("{drug}: ORDER ON HOLD. {no} of {date} stopped it, and a court has put that order on hold.{text}", "{drug}: {no}, {date} की रोक अदालत ने स्थगित की है।{text}"),
    "unknown": ("{drug}: NOT SETTLED. {no} of {date} is an order against it. Where it stands today is not clear.{text}", "{drug}: {no}, {date} का आदेश, स्थिति तय नहीं।{text}"),
    "import": (" Import only.", " सिर्फ़ आयात।"),
    "conditions": (" Read the conditions in the order.", " शर्तें भी हैं।"),
    "below": (" Not for children below {age}, says the order.", " आदेश: {age} साल से छोटे बच्चों को नहीं।"),
    "depends": ("{drug}: {no} of {date} may cover it.{text}", "{drug}: {no}, {date} लागू हो सकता है।{text}"),
    "again": (" Send again with {ask}: {example}.", " ऐसे भेजें: {example}।"),
    "also": (" Send also {ask}.", " लिखें: {ask}।"),
    "outside": ("{drug}: orders name it, such as {no} of {date}, but not for what you sent. This does not clear the medicine.", "{drug}: {no}, {date} इस पर लागू नहीं, पर हरी झंडी भी नहीं।"),
    "similar": ("{drug}: no exact match. Almost the same product is {status} by {no} of {date}: {text}.", "{drug}: यही नहीं, पर लगभग ऐसी दवा {status}: {no}, {date}।"),
    "person": ("{drug}: {no} of {date} covers a whole class of medicines. A pharmacist has to decide if this one belongs to it.", "{drug}: {no}, {date} दवाओं के पूरे वर्ग पर है।"),
    "not_found": ("{drug}: not found in the orders we have read. This does not clear the medicine.{text}", "{drug}: हमारे पढ़े आदेशों में नहीं मिला। यह हरी झंडी नहीं है।{text}"),
    "part": (" Stopped combinations contain it: send every ingredient on the pack.", " सभी घटक भेजें।"),
    "offer": ("We do not know the name {drug}. Did you mean {offer}? Send the right name with the strength.", "{drug} नाम नहीं मिला। क्या यह {offer} है? सही नाम और मात्रा भेजें।"),
    "unread": ("We do not know the name {drug}. Send the ingredients printed on the pack, not the brand name, like: {example}.", "{drug} नाम नहीं मिला। ब्रांड नहीं, घटक लिखें, जैसे: {example}।"),
    "order": ("{no} of {date}: {text}. {status} since {since}.", "{no}, {date}: {text}। {status}, {since} से।"),
    "many": ("{no} of {date} covers {n} entries. Send the name of the medicine.", "{no}, {date} में {n} प्रविष्टियाँ हैं। दवा का नाम भेजें।"),
    "twice": ("{no} was used on {days}. Send the year too, like: {example}.", "{no}: {days}। साल भी लिखें, जैसे: {example}।"),
    "no_number": ("{no} is not among the orders we have read.", "{no} हमारे पढ़े आदेशों में नहीं है।"),
    "help": ("RokPatra tells you if a government order stops a medicine. Send the ingredients printed on the pack, one medicine at a time, like: {example}. For Hindi, send HINDI.",
             "RokPatra: पैक पर छपे घटक भेजें, एक बार में एक दवा, जैसे: {example}। For English, send ENGLISH."),
    "advice": ("Please ask your doctor or pharmacist about dose, side effects or another medicine. We only read the orders. To check a medicine, send: {example}.",
               "खुराक, साइड इफ़ेक्ट या दूसरी दवा के बारे में डॉक्टर या फ़ार्मासिस्ट से पूछें। हम सिर्फ़ आदेश पढ़ते हैं।"),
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
    return [_plain(n) for n in [drug(ingredients, lang), " + ".join(names)] + ([names[0] + more, _cut(names[0], 12) + more] if len(names) > 1 else [_cut(names[0], 24)])]


def _echo(names):
    """Unknown words that are fit to send back: letters only, and short."""
    words = [re.sub(r"[^A-Za-z\u0900-\u0D7F -]", "", n)[:20].strip(" -") for n in names]
    return ", ".join([w for w in words if w][:3])


def _again(ingredients, want, form):
    """The message to send next time, with a gap or a sample for what is missing."""
    names = " + ".join(drug([i]).upper() + (f" {ASK['strength'][2]}" if "strength" in want and not i["strength"] else "") for i in ingredients)
    return " ".join([_plain(names)] + ([form.upper()] if form and "kind" not in want else []) + [ASK[k][2] for k in want if k != "strength"])


def reply(text, registry, lang=None, on=None):
    line = tidy(text)
    lang = "hi" if HINDI.search(line) else "en" if ENGLISH.search(line) else lang or language(line)
    line = ENGLISH.sub(" ", HINDI.sub(" ", line)).strip()
    hi = lang == "hi"

    def date(iso):
        y, m, d = iso.split("-")
        return f"{int(d)}.{int(m)}.{y}" if hi else day(iso)

    def send(key, result, tail=True, drugs=("",), texts=("",), example=EXAMPLE, **values):
        """The fullest wording that fits in two parts."""
        for words, name, end in product(texts, drugs, TAILS if tail else [("", "")]):
            out = _plain(_fill(SAY[key], lang, example=example, text=words, drug=name, **values)) + _fill(end, lang, until=date(registry["covers_until"]))
            if measure(out)[1] <= PARTS:
                break
        return {"text": out, "parts": measure(out)[1], "result": result, "lang": lang}

    if len(line) > LONGEST:
        return send("long", "TOO_LONG", tail=False)
    if HELP.search(line):
        return send("help", "HELP", tail=False)
    number = parse_query(line, {})["number"]
    found = read(line, registry)
    if ADVICE.search(line) or BODY.search(line) and not (BANNED.search(line) and found["names"]):
        return send("advice", "ADVICE", tail=False)
    if number:
        a = check(line, registry, on)
    elif found["names"]:
        a = look_up(found, doubtful(found, line, registry), registry, on)
    elif 0 < len(unknown := [w for w in found["unknown"] if w not in ORDINARY]) <= 4:
        a = look_up(found, unknown, registry, on)
    else:
        return send("help", "HELP", tail=False)
    result, matches = a["result"], a["matches"]

    if "name" in a["ask"]:
        names = _echo(a["unknown_names"])
        offered = list(dict.fromkeys(cap(n) for near in a["suggestions"].values() for n in near))[:2]
        if not names:
            return send("help", "HELP", tail=False)
        if offered:
            return send("offer", result, tail=False, drugs=[names, _cut(names, 20)], offer=(" या " if hi else " or ").join(offered))
        return send("unread", result, tail=False, drugs=[names, _cut(names, 20)])

    if number:
        if not matches:
            return send("no_number", result, no=a["message"].split(" is not among")[0])
        no, _ = head(matches[0]["id"])
        days = order_days(matches)
        if len(days) > 1:
            return send("twice", result, tail=False, no=no, days=_and([date(d) for d in days], lang), example=f"{no.split('(')[0]} {days[-1][:4]}")
        if len(matches) > 1:
            return send("many", result, no=no, date=date(days[0]), n=len(matches))
        m = matches[0]
        return send("order", result, texts=[_cut(m["text"].rstrip("."), n) for n in (200, 120, 60, 24)], no=no, date=date(days[0]), status=STATUS[m["status"] or "unknown"][hi],
                    since=date(m["since"] or days[0]))

    drugs = _wordings(a["ingredients"], lang)
    if result == "NOT_FOUND":
        return send("not_found", result, drugs=drugs, texts=[_fill(SAY["part"], lang), ""] if a["mentions"] else [""])
    top = (matches if result != "SIMILAR" else a["similar"])[0]
    entry = next(e for e in registry["entries"] if e["id"] == top["id"])
    no, made = order_then(entry, on)
    where = {"no": no, "date": date(made)}
    if result == "SIMILAR":
        return send("similar", result, drugs=drugs, texts=[_cut(top["text"].rstrip("."), n) for n in (120, 60, 30)], status=STATUS[top["status"]][hi], **where)
    if top["applies"] == "class":
        return send("person", result, drugs=drugs, **where)
    if result == "CONDITIONAL":
        if not a["ask"]:
            return send("outside", result, drugs=drugs, **where)
        want = ["kind" if k == "form" and found["form"] else k for k in a["ask"] if k != "species" or "age" not in a["ask"]]     # an age says that it is for a person
        asks = lambda some: ", ".join(ASK[k][1] for k in some) if hi else _and([ASK[k][0] for k in some], lang)
        texts = [_fill(SAY["again"], lang, ask=asks(want), example=_again(a["ingredients"], want, found["form"]))] + [_fill(SAY["also"], lang, ask=asks(some)) for some in (want, want[:2])]
        return send("depends", result, drugs=drugs, texts=texts, **where)      # what does not fit is asked after the next message
    key = top["status"] or "unknown"
    if key == "prohibited" and import_only(entry):
        texts = [_fill(SAY["import"], lang)]
    elif top["condition_text"]:
        texts = [_fill(SAY["conditions"], lang)]
        if key == "restricted" and top["age_below"]:
            texts.insert(0, _fill(SAY["below"], lang, age=top["age_below"]))
        if not hi:
            texts.insert(0, " " + top["condition_text"])
        if key in ("allowed_again", "unknown"):
            texts.append("")
    else:
        texts = [""]
    return send(key if key in SAY else "stopped", result, drugs=drugs, texts=texts, status=STATUS[key][hi], since=date(top["since"]), **where)
