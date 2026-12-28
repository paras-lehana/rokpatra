"""Find medicine names in a spoken sentence, by sound. app/spoken.js mirrors this file; both must pass data/spoken_cases.json.

find_names(text, names, aliases) -> [{name, heard, score}]

The sentence comes from a speech recogniser, in any of ten scripts, with spelling mistakes and split words ("met formin").
Every word and every name is turned into one simple sound form, and the two are compared by a weighted edit distance.
Names that sound alike come back together with the same `heard`, best first, so the person can choose. Nothing is decided here.
Names on the list only. When nothing is close enough the answer is an empty list, never the nearest guess.

What it cannot do: a medicine that is on neither list and sounds almost like a listed one can come back as the listed one (see NOT_LISTED),
and a name that was garbled too much is simply not there. So the screen must show the whole sentence next to the names, and ask.
Names of more than three words are not found.
"""
import re
import unicodedata
from functools import lru_cache

from .drugs import canonical, key

# ---- limits, chosen on the cases that are not held out, and by taking each name off the list and saying it ----------------
LIMIT = 10          # a name is heard when the difference is at most this per cent of the name
LIMIT_JOINED = 6    # stricter when several words were joined to make one name
LIMIT_FOUR = 5      # stricter for a name with only four consonants
SHORT_COST = 20     # with three, only vowels may differ, and only a little; with fewer, or in Latin letters, only the written name counts
NEAR = 25           # once a name is heard, every name within this per cent is offered with it
MAX_WORDS = 3

# Names people mix up although some sound further apart than NEAR. When one is heard, the others on the list are offered too.
MIXED_UP = [re.compile(p) for p in (r"clofenac$", r"profen$", r"glitazone$", r"^gli.+ide$", r"predniso")]
# Sounds of names that are also everyday words: rutin and "routine", menthol and "mental", lactase and "lactose", cellulase and "cellulose".
# These names count only when written exactly.
EVERYDAY_SOUNDS = {"rutin", "mentol", "laktas", "selulas"}
# Medicines in neither the list nor the alias table that sound almost like a listed one: 937 names were tried, these came back as another.
# They compete for the words like any other name, and are then left out: "methimazole" must not come back as metamizole, which is analgin.
NOT_LISTED = ("azelnidipine", "methimazole", "nafcillin", "ronidazole", "sparfloxacin")
# A name made of several words does not start or end with one of these: "for material" is not formoterol.
LITTLE_WORDS = set("a an the is are was be of for from to in on at by and or not can may will it this that my we he she you i "
                   "ka ke ki ko se par hai aur na का के की को से पर में है और ने न জন্য আর এবং এই সেই இந்த அந்த ஒரு மற்றும் "
                   "ఈ ఆ మరియు కోసం અને આ છે માટે ಈ ಆ ಮತ್ತು എന്റെ ഈ ഒരു ਅਤੇ ਦਾ ਦੀ ਦੇ ਨੂੰ ਹੈ ଓ ଏହି ପାଇଁ".split())

# ---- sound forms -------------------------------------------------------------------------------------------------------
# One letter per sound: k g c j t d n p b f m r l v s h and a e i o u. "c" is the sound in "chair"; z is written j, w is v, sh is s.
# "@" is the short vowel an Indian letter carries without writing it. K S T P are Tamil letters that stand for k/g, ch/s/j, t/d, p/b.
# Z is the Tamil and Malayalam zh (as in "Tamizh"). No foreign word is written with it, so it matches nothing.

# The nine Indian scripts are laid out alike in Unicode, so one table by position in the block covers them all.
_LETTERS = dict(enumerate("aaiiuurleeeeoooo", 0x05))
_CONSONANTS = dict(enumerate("kkggnccjjnttddnttddnnpfbbmirrllZvsssh", 0x15))
_VOWEL_SIGNS = dict(enumerate("aiiuurreeeeoooo", 0x3E))
_VIRAMA, _ANUSVARA = 0x4D, 0x02
_TAMIL = {"க": "K", "ச": "S", "ட": "T", "த": "T", "ப": "P"}
_OWN_CONSONANTS = {"য": "j", "ଯ": "j", "ୟ": "i", "ୱ": "v", "ੜ": "r"}
_NO_VOWEL = {"ৎ": "t", "ੰ": "n", "ൺ": "n", "ൻ": "n", "ർ": "r", "ൽ": "l", "ൾ": "l", "ൿ": "k", "ॲ": "e"}
# Letter pairs that are read as one sound. U+0BAB is an empty place in the Tamil block, where the shared table has f.
_PAIRS = (("ஃப", "\u0bab"), ("ற்ற", "ட"), ("റ്റ", "ട"), ("ന്റ", "ന്ട"), ("ड़", "र"), ("ढ़", "र"), ("ড়", "র"), ("ঢ়", "র"),
          ("ଡ଼", "ର"), ("ଢ଼", "ର"), ("য়", "ୟ"))
_PAIRS = [(unicodedata.normalize("NFC", a), b) for a, b in _PAIRS]

# English spelling to sound, applied in this order.
_ENGLISH = [(re.compile(a), b) for a, b in (
    (r"ph", "f"), (r"ght", "t"), (r"ch(?=[lr]|o[ln])", "k"), (r"t?ch", "C"), (r"sh", "s"), (r"^ps", "s"), (r"^x", "j"), (r"x", "ks"),
    (r"qu?", "kv"), (r"c(?=[eiy])", "s"), (r"c", "k"), (r"C", "c"), (r"g(?=[eiy])", "j"), (r"z", "j"), (r"w", "v"),
    (r"(?<=[^aeiouy])h", ""), (r"(?<=[^aeiouy])e$", ""), (r"(?<=[^aeiouy])er$", "a"), (r"ee|ea|ey", "i"), (r"oo|ou|eu|ew", "u"),
    (r"au|aw|oa|ow", "o"), (r"ai|ay|ae|oe", "e"), (r"y", "i"))]

# Endings that Indian languages join to a noun ("nimesulide-ka", "-ko", "-par"). Tried with and without.
_ENDINGS = {
    0x0900: "वर ला चा ची चे च्या ने मध्ये साठी".split(), 0x0980: "ের র কে তে ে টা টি".split(), 0x0A80: "ની નો નું ના ને માં થી પર".split(),
    0x0B00: "ର କୁ ରେ ଟି".split(), 0x0B80: "ுக்கு க்கு ும் ின் ில் ை ால்".split(), 0x0C00: "పై కు కి ను ని లో తో".split(),
    0x0C80: "ಗೆ ಕ್ಕೆ ನ್ನು ದ ನಲ್ಲಿ".split(), 0x0D00: "ിന് ിനെ ിന്റെ ിൽ ിനും ും".split()}

_WORD = re.compile(r"[A-Za-z0-9]+|[\u0900-\u0963\u0966-\u0d7f\u200c\u200d]+")
_GAP = re.compile(r"[ \t\r\n\u00a0-]+")              # not \s, which is a different set of characters in JavaScript
_VOWELS = "aeiou@"


def _tidy(sound):
    sound = re.sub(r"N(?=[pbfP]|$)", "m", sound).replace("N", "n")
    return re.sub(r"@$", "", re.sub(r"(.)\1+", r"\1", sound.replace("ei", "i")))


def sound_form(word):
    """'nimesulide' -> 'nimesulid', 'निमेसुलाइड' -> 'nimesulaid'. Empty when there is a digit in the word or nothing to say."""
    if re.search(r"[0-9]", word):
        return ""
    if re.match(r"[a-z]", word):
        for rx, sound in _ENGLISH:
            word = rx.sub(sound, word)
        return _tidy(word)
    for pair, one in _PAIRS:
        word = word.replace(pair, one)
    out = []
    for ch in word:
        place = ord(ch) % 0x80
        consonant = _OWN_CONSONANTS.get(ch) or _TAMIL.get(ch) or _CONSONANTS.get(place)
        if ch in _NO_VOWEL:
            out.append(_NO_VOWEL[ch])
        elif consonant:
            joined = out and out[-1] == "+"             # y after another consonant only colours the vowel: "nyu", "pya"
            out += ["@"] if joined and (consonant == "i" or ch in "যଯ") else [consonant, "@"]
        elif place in _VOWEL_SIGNS or place == _VIRAMA:
            if out and out[-1] == "@":
                out.pop()
            out.append(_VOWEL_SIGNS.get(place, "+"))
        elif place in _LETTERS:
            out.append(_LETTERS[place])
        elif place == _ANUSVARA:
            out.append("N")
        elif 0x66 <= place <= 0x6F:
            return ""
    if not out:
        return ""
    block = ord(word[0]) & ~0x7F
    if block in (0x0B80, 0x0C00, 0x0C80) and out[-1] == "u":       # Tamil, Telugu and Kannada close a foreign word with a silent u
        out.pop()
    sound = "".join(out).replace("+", "")
    if block == 0x0B80:                                             # Tamil puts a vowel into "gl", "pr" and the like
        sound = re.sub(r"(?<=[KTP])[iu](?=[lr])", "@", sound)
    return _tidy(sound)


def _heard_forms(words):
    """The sound of some words said as one, with and without a joined ending on the last word."""
    sounds = [sound_form(w) for w in words]
    if not all(sounds):
        return set()
    last = words[-1]
    cut = [last[:-len(e)] for e in _ENDINGS.get(ord(last[0]) & ~0x7F, ()) if last.endswith(e) and len(last) > len(e) + 3]
    return {_tidy("".join(sounds[:-1]) + end) for end in [sounds[-1], *map(sound_form, cut)]}


# ---- comparing two sound forms -----------------------------------------------------------------------------------------
# Cost of hearing one sound as another, in hundredths of a consonant. Pairs not listed cost 100.
_CLOSE = {"pb": 30, "td": 30, "kg": 30, "pf": 30, "bv": 20, "fv": 40, "sj": 20, "cs": 30, "cj": 30, "gj": 30, "ck": 50, "mn": 30, "rl": 50, "dr": 50,
          "Pp": 6, "Pb": 6, "Pf": 20, "Pv": 40, "Tt": 6, "Td": 6, "Kk": 6, "Kg": 6, "Kh": 20, "Sc": 6, "Ss": 6, "Sj": 10}    # one letter for several sounds proves less
_DROP = {**dict.fromkeys("kgcjtdnpbfmrlvsKSTPZ", 100), "h": 40, **dict.fromkeys("aeiou", 20), "@": 4}


def _swap(a, b):
    if a == b:
        return 0
    if a in _VOWELS and b in _VOWELS:
        if {a, b} == {"a", "@"}:
            return 4
        a, b = a.replace("@", "a"), b.replace("@", "a")
        return 10 if abs("ieaou".index(a) - "ieaou".index(b)) == 1 else 20
    if a in _VOWELS or b in _VOWELS:
        return 30 if {a, b} == {"v", "u"} else 120
    return _CLOSE.get(a + b, _CLOSE.get(b + a, 100))


_SWAP = {a: {b: _swap(a, b) for b in _DROP} for a in _DROP}


def _factors(name):
    """3 up to and including the second consonant, then 2: a wrong start is worse than a wrong end."""
    out, seen = [], 0
    for s in name:
        out.append(3 if seen < 2 else 2)
        seen += s not in _VOWELS
    return out + [2]


def _weight(sound):
    return sum(f * _DROP[s] for f, s in zip(_factors(sound), sound))


def _distance(name, factors, heard, most):
    """Cheapest way from the name to what was heard, or None when it costs more than `most`."""
    row = [0]
    for h in heard:
        row.append(row[-1] + 3 * _DROP[h])
    for s, f, after in zip(name, factors, factors[1:]):
        drop, swap = f * _DROP[s], _SWAP[s]
        above, row = row, [row[0] + drop]
        for j, h in enumerate(heard):
            row.append(min(above[j] + f * swap[h], above[j + 1] + drop, row[j] + after * _DROP[h]))
        if min(row) > most:
            return None
    return row[-1] if row[-1] <= most else None


# ---- the list of names -------------------------------------------------------------------------------------------------
def _plain(name):
    """The words of a name with single spaces: 'R-Sibutramine' -> 'r sibutramine'."""
    return " ".join(_WORD.findall(re.sub(r"[\u200c\u200d]", "", unicodedata.normalize("NFC", key(name)))))


@lru_cache(maxsize=4)
def _index(names, aliases):
    """({written form: name}, [sound forms to compare with], names on the list). The first two also hold known names that are not on the list."""
    aliases = dict(aliases)
    listed = {canonical(n, aliases) for n in names}
    # Aliases of four letters or fewer are abbreviations. "dec" and "inh" would turn December and "in" into medicines.
    known = [n for pair in aliases.items() for n in pair if len(n) > 4]
    written = {_plain(n): canonical(n, aliases) for n in (*names, *known, *NOT_LISTED)}
    forms = {}
    for spelling, name in written.items():
        words = spelling.split()
        sounds = [sound_form(w) for w in words]
        # "vitamin a" and "vitamin e" are one vowel apart, and "विटामिन सी" sounds like "vitamins".
        # So names with a digit or a letter, also a letter that is spelled out, count only when written exactly.
        if not words or len(words) > MAX_WORDS or not all(sounds) or min(map(len, sounds)) < 3:
            continue
        form = (_tidy("".join(sounds)), name)
        if form[0] not in EVERYDAY_SOUNDS:
            forms[form] = min(len(words), forms.get(form, MAX_WORDS))
    entries = []
    for (sound, name), words in sorted(forms.items()):
        entries.append({"name": name, "sound": sound, "words": words, "factors": _factors(sound), "weight": _weight(sound),
                        "consonants": sum(s not in _VOWELS for s in sound)})
    return written, entries, listed


def _most(entry, words, latin):
    """The largest difference at which this name still counts as heard; below 0 means never."""
    # A recogniser that writes Latin letters can spell "zinc". What only sounds like it is another word, such as Hindi "jinke".
    if entry["consonants"] < (4 if latin else 3):
        return -1
    if entry["consonants"] == 3:
        return SHORT_COST if words <= entry["words"] else -1
    if entry["consonants"] == 4:
        return entry["weight"] * LIMIT_FOUR // 100 if words <= entry["words"] else -1
    return entry["weight"] * (LIMIT_JOINED if words > entry["words"] else LIMIT) // 100


def _score(entry, cost):
    """100 for the same sound (one silent vowel more or less does not count), less in proportion to the difference. Whole numbers, so that both files agree."""
    return max(0, (200 * (entry["weight"] - cost) + entry["weight"]) // (2 * entry["weight"]))


def _best(forms, entries, most):
    """{name: score} for every entry within `most(entry)` of one of the heard forms."""
    found = {}
    heard_forms = [(f, _weight(f)) for f in sorted(forms)]
    for entry in entries:
        limit = most(entry)
        for heard, weight in heard_forms:
            if limit < 0 or abs(weight - entry["weight"]) > limit + 100:        # far too long or too short: skip the slow part
                continue
            cost = _distance(entry["sound"], entry["factors"], heard, limit)
            if cost is not None:
                found[entry["name"]] = max(found.get(entry["name"], 0), _score(entry, cost))
    return found


def _offer(forms, entries, found):
    """{name: score} for the heard name and every name that is easily mixed up with it."""
    name = min(found, key=lambda n: (-found[n], n))
    close = {**_best(forms, entries, lambda e: e["weight"] * NEAR // 100), **found}
    for family in MIXED_UP:
        if family.search(name):
            mates = [e for e in entries if family.search(e["name"]) and e["name"] not in close]
            close.update(_best(forms, mates, lambda e: e["weight"]))
            for e in mates:
                close.setdefault(e["name"], 0)
    return close


def find_names(text, names, aliases):
    text = unicodedata.normalize("NFC", text)
    written, entries, listed = _index(tuple(names), tuple(aliases.items()))
    words = list(_WORD.finditer(text))
    windows = []
    for i in range(len(words)):
        for n in range(1, MAX_WORDS + 1):
            part = words[i:i + n]
            if len(part) < n or (n > 1 and not _GAP.fullmatch(text[part[-2].end():part[-1].start()])):
                break                                   # a comma or a full stop ends a name
            said = [re.sub(r"[\u200c\u200d]", "", m[0].lower()) for m in part]
            forms = _heard_forms(said)
            exact = written.get(" ".join(said))
            if n > 1 and not exact and (said[0] in LITTLE_WORDS or said[-1] in LITTLE_WORDS):
                continue
            found = {exact: 100} if exact else _best(forms, entries, lambda e: _most(e, n, said[-1].isascii()))
            if found:
                windows.append((-max(found.values()), n, i, forms, found))
    owner, groups = {}, {}                              # word number -> the group it belongs to; first word of a group -> its names
    for _, n, i, forms, found in sorted(windows, key=lambda w: (w[0], -w[1], w[2])):
        mine = range(i, i + n)
        group = next((owner[w] for w in mine if w in owner), None)
        if group is None:
            owner.update(dict.fromkeys(mine, i))
            groups[i] = (text[words[i].start():words[i + n - 1].end()], _offer(forms, entries, found))
        else:                                           # "chlor pheniramine" also holds pheniramine: offer both
            offered = groups[group][1]
            offered.update({name: min(s, max(offered.values()) - 1) for name, s in found.items() if name not in offered})
    hits, said = [], set()
    for _, (heard, offered) in sorted(groups.items()):
        on_list = {name: score for name, score in offered.items() if name in listed}
        if heard.lower() in said or max(on_list.values(), default=-1) < max(offered.values()):
            continue                                    # said before, or nearer to a medicine that is not on the list
        said.add(heard.lower())
        hits += [{"name": name, "heard": heard, "score": score / 100} for name, score in sorted(on_list.items(), key=lambda o: (-o[1], o[0]))]
    return hits
