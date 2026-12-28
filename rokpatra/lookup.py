"""Look up one product in the registry. Exact comparison by code; a name is never guessed.

check(query, registry, on_date) -> {result, status, message, ask, matches, similar, ...}

result
  MATCH        an order applies to what was entered (read `status`: the order may since have been withdrawn)
  CONDITIONAL  an order exists for this drug, but it depends on strength, form, age or species: see `ask` and each match's `applies`
  SIMILAR      no order for these ingredients, but one for a product that differs by exactly one ingredient
  NOT_FOUND    "No ban found in the N orders we have read, up to DATE". This is not a clearance.
  NEED_MORE    a name we do not know, an order number that was used twice, or something a pharmacist has to decide

query: a string, or {text | ingredients:[{name, strength}], strength, form, release, coat, age, species, animal}.
  coat    "enteric" or "none": does the pack say that a part of the product is enteric coated?
  animal  "food" or "other": an animal that gives food, such as milk, eggs or meat (cattle, goats, poultry, fish), or another one (a dog, a cat)

Each match says how one order fits:
  applies     yes | no | depends (see `ask`) | class (a pharmacist has to decide, see `decide`)
  why_not     for "no": which of strength, form, age, species the order names differently. That is no statement about the product.
  misses      for a restriction: which of strength, form, age lies outside the conditions the order prints
  via, later  for a question about an order number: the step of the chain that carries this number, and what happened after it
app/engine.js mirrors this file. Both must pass data/lookup_cases.json.
"""
import re

from .drugs import canonical, clean, key, parse_combo, parse_strength

ACTIVE = ("prohibited", "suspended", "restricted")
STOPPED = ACTIVE[:2]                # a restricted medicine may still be sold on the conditions of its order
ASK_ORDER = ("name", "date", "strength", "form", "age", "species")

# ---- words in a typed or spoken question ------------------------------------------------------------------------------
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_B, _E = r"(?<![\w\u0900-\u097F])", r"(?![\w\u0900-\u097F])"            # word edges that also hold for Hindi


def _w(words):
    return re.compile(_B + "(?:" + words + ")" + _E, re.I)


# Units as people write them, also glued to the number: "500 mgs", "५०० मि.ग्रा.", "500mgm".
_UNITS = [(re.compile(rf"(?:(?<=[0-9])\s*|{_B})(?:{p}){_E}", re.I), " " + unit) for p, unit in (
    (r"मि\.?\s?ग्रा\.?|मिग्रा|मि(?:ली|लि)ग्राम|एम\.?\s?जी\.?|m\.\s?g\.?|mi+l+i[\s-]?gra+m+e?s?|mgs|mgms?", "mg"),
    (r"माइक्रो\s?ग्राम|एम\.?\s?सी\.?\s?जी\.?|mi+cro[\s-]?gra+m+e?s?|mcgs|[uµμ]gs?", "mcg"), (r"ग्राम|ग्रा\.?|gra+m+e?s?|gms?", "g"),
    (r"मि\.?\s?ली\.?|मिली(?:लीटर)?|एम\.?\s?एल\.?|mi+l+i[\s-]?lit(?:re|er)s?", "ml"), (r"आई\.?\s?यू\.?|i\.\s?u\.?", "iu"), (r"यूनिट", "units"))]
_AND = _w(r"और|व|एवं|तथा|प्लस|plus|aur")
_FOR = r"(?:(?:for|in|to|given\s+to)\s+)?(?:(?:(?<!vitamin\s)a|an|the|my|small|young|elderly)\s+)*"
_BABY = r"new[\s-]?borns?|neonat(?:es?|al)|infants?|nava?ja+t|shishu(?:on)?|नवजात|शिशु(?:ओं)?"
_KID = r"child(?:ren)?|kids?|ba+(?:c+h+)+[aeio]n?|बच्चा|बच्चे|बच्ची|बच्चों|बच्चो"
_CHILD = _w(_FOR + rf"(?:{_KID}|boys?|girls?|baby|babies|{_BABY}|toddlers?|paediatric|pediatric)(?:\s+(?:of|aged?|ages))?")
_ADULT = _w(_FOR + r"(?:adults?|grown[\s-]?up|man|woman|वयस्क|बड़ों|बड़े)")
_HUMAN = _w(_FOR + r"(?:human(?:s|\s+beings?|\s+use)?|person|people|patient|son|daughter|mother|father|wife|husband|बेटा|बेटे|बेटी|माँ|पिता|इंसान|मनुष्य|मानव)(?:\s+use)?")
_FOOD = (r"food[\s-]+(?:producing\s+)?animals?|cattle|cows?|calf|calves|bull|bullocks?|ox(?:en)?(?!\s+bile)|heifers?|buffalo(?:es)?|goats?|sheep|pigs?|poultry|chickens?|hens?|fish(?!\s+oil)|shrimps?|prawns?|livestock|"
         r"गाय|भैंस|बकरी|मुर्गी|बछड़ा|मछली|बैल(?:ों)?|सांड|साँड|भे(?:ड\u093c?|\u095c)(?:ें|ों)?|मुर्ग(?:ा|े|ों)|सूअर|सुअर")
_PET, _BEASTS = r"dogs?|cats?|pupp(?:y|ies)|kittens?|कुत्ता|कुत्ते|बिल्ली", r"horses?|camels?|donkeys?|elephants?|rabbits?"
_ANIMAL = _w(_FOR + rf"(?:{_FOOD}|{_PET}|animals?|veterinary|vet|horses?|camels?|donkeys?|elephants?|rabbits?|pashu(?:on|o)?|jaa?nwar(?:on|o)?|पशु|पशुओं?|जानवर|जानवरों|घो(?:ड\u093c?|\u095c)(?:ा|े|ी|ों)|ऊ[ंँ]ट(?:ों)?|गध(?:ा|े|ों)|हाथी)(?:\s+use)?")
# "Not for veterinary use" stands on packs for people, "not for human use" on packs for animals. "Bull brand", "CAT 4512" and "Vet Pharma Ltd" are names, not patients.
_NOT_FOR_USE = r"(?:(?<!or )(?:not|never)\s+(?:(?:to\s+be\s+used|meant|intended|suitable|for\s+use)\s+)?(?:(?:for|in|on)\s+)?(?:the\s+)?|non[\s-]*)"
_PATIENTS = [(_w(rf"{_NOT_FOR_USE}(?:vet(?:erinary)?|animals?)(?:\s+(?:use|purposes?))?|no\s+(?:vet(?:erinary)?|animals?)\s+use|(?:पशु|पशुओं|जानवर|जानवरों)\s+के\s+लिए\s+नहीं|(?:pashu(?:on|o)?|jaa?nwar(?:on|o)?)\s+ke\s+liye\s+nahin?"), " human "),
             (_w(rf"{_NOT_FOR_USE}(?:humans?|people|persons?)(?:\s+(?:use|consumption|beings?))*|no\s+human\s+use|(?:इंसान|इंसानों|मनुष्य|मनुष्यों|मानव)\s+के\s+लिए\s+नहीं|insa+n(?:on|o)?\s+ke\s+liye\s+nahin?"), " animal "),
             (_w(rf"(?:{_FOOD}|{_PET}|horses?|camels?|elephants?|हाथी)\s+(?:brand|marka|chha+p|ब्रांड|मार्का|छाप)|cat\.?\s*(?:(?:no\.?|number|#)\s*[0-9]+|[0-9]{{3,6}})(?!\s*(?:%|mg|mcg|gm?|ml|iu|kg))|"
                 r"vet(?:erinary)?\s+(?:pharma(?:ceuticals?)?|labs?|laborator(?:y|ies)|biotech|life\s?sciences?|health\s?care|remedies)(?:\s+(?:pvt|private|ltd|limited|india|co)\.?)*"), " "),
             (_w(rf"{_NOT_FOR_USE}(?:{_FOOD}|{_PET}|{_BEASTS})(?:\s+use)?|(?:other\s+than|except|excluding|apart\s+from)\s+(?:(?:for|in|the|use)\s+)*(?:{_FOOD}|{_PET}|{_BEASTS}|vet(?:erinary)?|animals?)(?:\s+use)?|"
                 rf"(?:{_FOOD}|{_PET}|{_BEASTS})\s+(?:ke\s+liye\s+nahin?|के\s+लिए\s+नहीं)"), " ")]                # "not for cow" does not say for whom, so that is asked
_FOOD, _PET = _w(_FOOD), _w(_PET)
_PER_5_ML = re.compile(r"(?:/|\bper)\s*5\s*ml\b", re.I)                  # one spoon: the way the orders print liquid strengths
_PER_ML = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:/|per)\s*(?:\d+(?:\.\d+)?\s*)?ml\b", re.I)   # cannot be compared, so the strength stays open
_FILL = _w(r"dry(?!\s+extract)|bolus(?:es)?|बोलस|premix(?:es)?|(?:oral\s+)?(?<!dovers\s)powders?|पाउडर|granules?|sachets?|pouch(?:es)?|feed\s+supplements?|can\s+(?:i|we|you)\s+(?:give|take|use|sell|buy|have)|kya|hain?|ke\s+liye|के\s+लिए|के|की|का|को|में|है|क्या|उम्र|बंद|प्रतिबंधित|is|are|banned|ban|prohibited|allowed|safe|सुरक्षित|in\s+india|given\s+to|aged?|of\s+age|years?\s+old|umra?|umar|band|bill|rx|ds|forte|tabs?|caps?|पर|रोक|rok")
_MODIFIED = _w(r"(?:sustained|extended|modified|controlled|prolonged)(?:[\s-]*release)?|sr|er|xr|cr|pr")
_IMMEDIATE = _w(r"(?:immediate|normal|plain)[\s-]*release|ir")
# Forms. The first that fits is taken, so a kind ("eye drops") stands before the form it belongs to ("drops").
_T = r"(?:tablets?|tabs?|गोली|गोलियां|गोलियाँ|टैबलेट|टेबलेट)"
_COATED = _w(r"(?P<no>(?:not|non)[\s-]*)?(?:(?:enteric|gastro)[\s-]+(?:coated|resistant)|ec)")
_SAID = [(_w(rf"(?:not|non)[\s-]*(?:a\s+)?dispersible(?:\s+{_T})?"), " plain tablet "),
         (_w(rf"(?:oro[\s-]?dispersible|mouth[\s-]+(?:dissolving|dispersible)|orally?[\s-]+disintegrating)(?:\s+{_T})?"), " tablet "),      # another kind than "dispersible"
         (_w(r"(?:(?:eye|ear|nasal|nose)\s*(?:/|,|&|\+|and|or)\s*)+(?:eye|ear|nasal|nose)\s+drops?"), " drops "),
         (_w(r"oral\s+drops?"), " oral liquid ")]
_LAST = r"(?=(?:\s+(?:umra?|umar|aged?|उम्र|आयु|is|are|ban|banned|prohibited|allowed|band|kya|hai|for|ke\s+liye|है|क्या|बंद|प्रतिबंधित|पर|रोक|के\s+लिए))*\s*[?!।]*\s*$)"       # "gel" and "soap" are forms at the end, and parts of names before it
_FORMS = [("eye ointment", r"(?:eye|ophthalmic)\s+ointment"), ("skin ointment", r"skin\s+ointment"),
          ("ear drops", r"ear\s+drops?|कान\s+(?:की|के|का)\s+(?:ड्रॉप्स?|ड्राप्स?|बूंदें?|बूँदें?)"),
          ("eye drops", r"(?:eye|ophthalmic)\s+drops?|(?:आँख|आंख|आँखों|आंखों)\s+(?:की|के|का)\s+(?:ड्रॉप्स?|ड्राप्स?|बूंदें?|बूँदें?)"),
          ("nasal drops", r"(?:nasal|nose)\s+drops?"), ("drops", r"drops?|ड्रॉप्स?|ड्राप्स?"), ("oral liquid", r"oral\s+(?:liquid|solution)"), ("tonic", r"tonics?|टॉनिक"),
          ("dispersible tablet", rf"(?:(?:uncoated|chewable|film[\s-]+coated)\s+)?(?:dispersible|घुलनशील|डिस्पर्सिबल)(?:\s+(?:uncoated|chewable|film[\s-]+coated))?(?:\s+{_T})?|{_T}\s+dispersible|dt(?:\s+{_T})?"),
          ("plain tablet", rf"(?:(?:film|sugar|enteric)[\s-]+coated|chewable|plain|ordinary|conventional)\s+{_T}"),
          ("tablet", rf"(?:uncoated\s+)?{_T}"), ("capsule", r"capsules?|caps?|कैप्सूल"), ("syrup", r"syrups?|syp|syr|सिरप"),
          ("suspension", r"suspensions?|susp|सस्पेंशन"), ("injection", r"(?:i\.?\s?v\.?\s+)?(?:injections?|inj|injectable|infusion|vial|ampoule)|इंजेक्शन|सुई"),
          ("ointment", r"ointments?|oint|मरहम"), ("cream", r"creams?|क्रीम"), ("lotion", r"lotion"), ("topical spray", r"(?:topical|skin)\s+spray"), ("nasal spray", r"(?:nasal|nose)\s+spray"),
          ("spray", r"spray"), ("kit", r"(?:combi\s?)?kit"),
          ("inhaler", r"inhalers?|rotacaps?"), ("gel", rf"gel{_LAST}"), ("soap", rf"(?:soap|bathing\s+bar){_LAST}"), ("oral", r"oral(?!\s+rehydration)|by\s+mouth")]
_FORMS = [(n, _w(p)) for n, p in _FORMS]
_KIT = next(rx for n, rx in _FORMS if n == "kit")
_KIND = {"eye ointment": "ointment", "skin ointment": "ointment", "ear drops": "drops", "eye drops": "drops", "nasal drops": "drops", "dispersible tablet": "tablet", "plain tablet": "tablet",
         "topical spray": "spray", "nasal spray": "spray"}
# Test kits have no ingredients. The two kinds that orders name, and the plain words that leave the kind open.
TEST_KINDS = {"tuberculosis test": "serodiagnostic test for tuberculosis", "malaria test": "malaria antibody rapid test"}
_TB, _MALARIA = _w(r"tb|t\.b\.|tuberculosis|tubercular|टीबी|टी\.?\s?बी\.?|तपेदिक|क्षय(?:\s*रोग)?"), _w(r"malarial?|मलेरिया")
_TEST = _w(r"tests?|testing|rdts?|diagnostics?|diagnosis|sero[\s-]?diagnostics?|serological|serology|elisa|जांच|जाँच|टेस्ट")
_SERO = _w(r"sero[\s-]?diagnostics?|serological|serology|antibod(?:y|ies)|igg|igm|एंटीबॉडी|एंटीबाडी")
_KIT_REST = _w(r"kits?|rapid|cards?|strips?|devices?|blood|serum|based|detecting|detection|routine|commercial|antigens?|pf|pv|pan|ag|ab|on|for|of|the|or|किट|रैपिड|खून|ब्लड|ip|bp|usp")
# The Hindi half prints सा.का.नि. and का.आ. "SO-4711(E)" and "so4711e" are the same number, and "so 10 strips" is none.
_NUMBER = re.compile(_B + r"(?:(?P<g>g\.?\s?s\.?\s?r|सा\.?\s?का\.?\s?नि|जी\.?\s?एस\.?\s?आर)|s\.?\s?o|का\.?\s?आ|एस\.?\s?ओ)\.?\s*(?:no\.?|number|संख्या|सं\.?)?\s*[-–:]?\s*(?P<n>\d{1,5})(?:\s*\(?\s*(?:e|अ|ई)\s*\)?|"
                     r"(?!\s*(?:%|(?:mg|mcg|gm?|ml|iu|kg|units?|tab(?:let)?s?|cap(?:sule)?s?|strips?|box(?:es)?|packs?|packets?|nos|pcs|pieces?|bottles?|vials?|sachets?|goli(?:ya+n?)?|times|days?|months?|years?|yrs?|गोली|गोलियां|गोलियाँ|पत्ते|डिब्बे|दिन|महीने|साल)(?![a-z\u0900-\u097F])))\s*)(?=[\s,.;)]|$)", re.I)
_SIGN = re.compile(r"(?<=[\u0904-\u0963])०(?![०-९0-9])")                   # "का०आ०": the sign for a shortened word, typed as a zero
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")
_DOSE_PACK = _w(r"(?:single|multi(?:ple)?|unit)[\s-]*(?:unit[\s-]+)?(?:dose|use)(?:[\s-]*(?:packs?|packing|containers?|units?))?")      # words for the size of a pack, never a name
_COSTS = r"(?:m\.?r\.?p|prices?|cost|rate|कीमत|दाम|मूल्य|ki+mat|ke+mat|da+m)"
_RUPEES, _SUM = r"(?:rs\.?|inr|rupees?|rupa?ye|₹|रु\.?|रुपये|रुपए|रुपया)", r"[0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]+)?(?![./-]?[0-9])"
_PACK = _w(rf"(?:{_COSTS}(?:\s|[.:=(-])*)?{_RUPEES}(?:\s|[):=-])*{_SUM}(?:\s*/-)?|{_COSTS}(?:\s|[.:=-])*{_SUM}(?!\s*(?:%|(?:mg|mcg|gm?|ml|iu|days?|weeks?|months?|years?|yrs?)(?![a-z])))(?:\s*(?:/-|{_RUPEES}))?|{_SUM}\s*(?:/-|{_RUPEES})|"      # "MRP Rs. 45", "price 45", "strip of 10", "x 10", "10's"
           r"(?:(?:strips?|packs?|box(?:es)?|blisters?|cartons?|packets?|bottles?|jars?)\s+of\s+|(?:[0-9]{1,4}\s*)?x\s*)[0-9]{1,4}(?:\s*x\s*[0-9]{1,4})?(?![0-9.,]*\s*(?:%|[µμg]|m(?!rp|f[gd])|i\.?u|units?|sp\b|मि|एम|माइ))|[0-9]{1,4}\s*['’]\s*s")
_LABEL = re.compile(r"\b(?:(?:each\s+(?:\d+\s*(?:ml|gm?)\s+)?(?:of\s+)?)?contains?|composition)\b\s*:?|\bexcipients?\b(?:\s*q\.?\s*s\b\.?)?", re.I)   # pack words
ORAL = ("tablet", "capsule", "syrup", "suspension", "oral liquid", "tonic", "oral")
LIQUID = ("syrup", "suspension", "oral liquid", "tonic")


def _test_kit(text):
    """(name of the test, the other words), or (None, text). "TB kit" alone can be a box of medicines, so a word for a test is needed."""
    for disease, name in ((_TB, "tuberculosis test"), (_MALARIA, "malaria test")):
        if disease.search(text) and (_TEST.search(text) or _SERO.search(text)):
            name = TEST_KINDS[name] if _SERO.search(text) else name
            for rx in (disease, _SERO, _TEST, _KIT_REST):
                text = rx.sub(" ", text)
            return name, text
    return None, text


# ---- the words of an order around its drugs ------------------------------------------------------------------------------------
# People copy a line of the Gazette: "any preparation containing the drug X", "X and its formulations for human use". A limit (a strength, an age, a form, an animal) always stays in the text.
_SPACES = re.compile(r"[\s\x1c-\x1f\x85\ufeff]+")                 # what either language takes for a space
_DASH = r"[\s\u2010-\u2014-]{0,3}"                                      # "N‑Acetyl–L—Cysteine", as Word and PDF files print it
_ONE_LETTER = re.compile(r"(?<![a-z0-9])([lns])[\u2010-\u2014](?=[a-z])", re.I)      # "L–Arginine"
_MADE, _KINDS = r"(?:formulations?|preparations?|products?|medicines?|drugs?)", r"(?:formulations?|preparations?|salts?|esters?|derivatives?)"
_ANY_WAY, _NAMES = r"(?:name|manner|dosage\s+form)", r"(?<!-)[a-z0-9][a-z0-9-]*(?:(?:\s*[+,&]\s*|\s)[a-z0-9-]+){0,14}"
_ROUTE = r"(?:oral|injectables?|injections?|parenterals?|topical|nasal|rectal|intravenous|intramuscular)(?:\s+(?:routes?|use))?"
# A form that the line says it is not ("no parenteral", "not a kit", "tablet, not SR", "combipack ke bina") is no form, so the form is asked. "Not dispersible" and "not enteric coated" say more, and parse_query() reads them.
_NOT = r"(?:(?<!or )(?:not|isn['’]?t|aren['’]?t|never|neither|nor|no|without|excluding|except|other\s+than|apart\s+from)\s+(?:(?:to|be|used?|meant|intended|suitable|given|for|as|by|via|through|in|any|an?|the)\s+)*|non[\s-]*|(?:bina|बिना)\s+)"
_NOT_BEHIND = r"\s+(?:(?:ke|के)\s+(?:bina|बिना|ala+[wv]a|अलावा|si[wv]a+y?|सिवाय?)|(?:(?:ko|को)\s+)?(?:chh?od\s?kar|छो(?:ड\u093c?|\u095c)कर)|(?:nahi+n?|नहीं)(?:\s+(?:hai|hain|है|हैं))?(?=\s*(?:$|[,.;)?!।])))"
_KITS = r"(?:combi[\s-]*(?:packs?|kits?)|kits?)"
_PACK_NOT = r"combi[\s-]*packs?(?:\s+(?:nahi+n?|नहीं)|[\s-]+free)"                      # here the "nahi" may stand before more words
_NO_KIT = _w(rf"{_NOT}{_KITS}|{_KITS}{_NOT_BEHIND}|{_PACK_NOT}")
_A_FORM = (r"(?:(?:parenterals?|injections?|injectables?|इंजेक्शन|(?:flavou?red\s+)?syrupy?\s+base(?:\s+q\.?\s*s\.?)?|(?:sustained|extended|modified|controlled|prolonged)(?:[\s-]*release)?|sr|er|xr|cr|pr|"
           r"(?:(?:eye|ear|nasal|nose|skin|topical|oral)\s+)?(?:drops?|ointments?|sprays?)|oral\s+(?:liquids?|solutions?)|oral(?!\s+(?:rehydration|contracept))|tablets?|capsules?|syrups?|suspensions?|creams?|lotions?|gels?|soaps?|tonics?|inhalers?)"
           r"(?:\s+(?:tablets?|capsules?|routes?|use|forms?|preparations?|formulations?|administration))*)")
_SOLID = r"(?:dispersible|(?:enteric|film|sugar)[\s-]+coated|chewable)"
_FORMS_LISTED = rf"(?:{_A_FORM}|{_KITS})(?:(?:\s*/\s*|\s+(?:or|nor|and|and/or|ya|aur|या|और)\s+)(?:an?\s+)?(?:{_A_FORM}|{_KITS}))*"          # "not oral or injectable"
_NO_FORM = (rf"{_NOT}{_FORMS_LISTED}|(?:{_SOLID}\s+)?{_FORMS_LISTED}{_NOT_BEHIND}|{_SOLID}{_NOT_BEHIND}|(?:oral\s+(?:and|or)\s+)?parenterals?(?:[\s-]+free|(?:\s+use)?\s+(?:nahi+n?|नहीं))|{_PACK_NOT}|"
            rf"(?:(?:without|excluding|except|other\s+than|apart\s+from)|(?<!or )(?:not|never)\s+(?:to\s+be|for|as|in|meant|intended|suitable))\s+(?:(?:be|used?|for|as|in|any|an?|the)\s+)*dispersible(?:\s+tablets?)?")
# "its salts" and "liquid oral" in the middle of a list ("A and its salts, B tablet") stay unread: the names of a list are not one product.
_NO_NAME_NEXT = (rf"(?!\s*(?:[,;&/]|(?:and|or|aur|और)\s)\s*(?!(?:for|in|by|as|to|with|is|are|was|not|never|other|except|all|any|of|used?|including|whichever|when|shall|banned|prohibited|allowed|kya|ke|ka|ki|sustained|extended|modified|controlled|prolonged|immediate|"
                 rf"animals?|veterinary|human|children|adults?|oral|{_A_FORM}){_E})[a-z])")
_SERO_FOR = r"serodiagnostic\s+(?:test\s+)?(?:kits?|tests?)\s+for(?:\s+(?:the\s+)?diagnosis\s+of)?\s+"
_FOLATE = rf"(?:(?:l{_DASH})?(?:5{_DASH})?methyl{_DASH}tetra{_DASH}hydro{_DASH}fol(?:ate|ic\s+acid)|(?:l{_DASH})?5{_DASH}mthf|l{_DASH}methyl{_DASH}folate|levomefol(?:ate|ic\s+acid))(?:\s+calcium(?!\s+(?:carbonate|citrate|phosphate)))?"
_ANOTHER = _w(rf"(?:and|or|aur|और)\s+(?:(?:all|any|other)\s+)*{_MADE}\s+(?:(?:that|which)\s+)?contain(?:s|ing)?")
_ORDER_WORDS = [(_w(p), plain) for p, plain in (
    (rf"({_NAMES})\s+and\s+(?:(?:all|any|other)\s+)*{_MADE}\s+containing\s+(?:\1|it)", r"\1"),                # "X and all formulations containing X", also when X is a combination
    (_NO_FORM, " "),
    (rf"(?:(?:,|&|and|or|aur)\s*)?(?:all\s+(?:of\s+)?)?(?:it'?s|their|[ui]ske|[ui]nke)\s+(?:all\s+)?{_KINDS}(?:\s*(?:,|&|and|or)\s*(?:(?:its|their)\s+)?{_KINDS})*{_NO_NAME_NEXT}", " "),
    (r"(?:और\s+)?(?:इसके|उसके|इनके|उनके)\s+(?:सभी\s+)?(?:फॉर्मूलेशन|फॉर्म्यूलेशन|फार्मूलेशन|योग|लवण|साल्ट)", " "),
    (rf"in\s+any\s+{_ANY_WAY}(?:(?:\s*,\s*|\s+(?:or|and)\s+){_ANY_WAY})*", " "),
    (rf"(?:pharmaceutical\s+)?{_MADE}\s+(?:(?:that|which)\s+)?contain(?:s|ing)?(?:\s+(?:the|said))*(?:\s+drugs?)?|(?:formulations?|preparations?)\s+of", " "),
    (rf"by\s+any\s+route(?:\s+including\s+{_ROUTE}(?:(?:\s*[,/&]\s*|\s+(?:and|or|and/or)\s+){_ROUTE})*(?:\s*,(?=\s*[0-9]))?)?", " "),            # only the routes: a drug, an amount, an age or an animal behind them stays
    (r"formulations?|preparations?|dosage\s+forms?|as\s+a\s+drug|for\s+systemic\s+use|(?:w/w|v/v|w/v)\s+or\s+(?:w/w|v/v|w/v)|whichever\s+is\s+appropriate", " "),
    (r"shall\s+be\s+(?:sold\s+)?in\s+(.*?)\s+only", r" \1 "),
    (r"parenterals?(?:\s+use)?", " injection "), (r"penicillins", "penicillin"), (r"(?:skin\s*/\s*eye|eye\s*/\s*skin)\s+ointments?", "eye ointment"),          # an order names the eye ointment, or every ointment
    (r"(?:hard|soft)[\s-]+gelatine?(?:\s+shells?)?", " "), (r"inner\s+(?:[a-z]+\s+){0,2}capsules?(?=\s*\()(.*)$", r"\1 capsule"),          # "A & Inner HPMC capsule (B + C)" is one capsule in another
    (rf"(?:liquid\s+orals?|oral\s+liquids?)(?:\s+liquids?)?{_NO_NAME_NEXT}", " oral liquid "), (r"(?:in\s+)?(?:an?\s+)?(?:flavou?red\s+)?syrupy?\s+base(?:\s+q\.?\s*s\.?)?", " syrup "),
    (r"from\s+an?\s+organic\s+source|\(\s*(?:from\s+)?oyster\s+shells?\s*\)|(?:eq\.?|equivalent)\s*to\s+elemental\s+[a-z]+(?:\s+[0-9.]+\s*(?:mg|mcg|g))?", " "),      # the amount of the element is not that of the salt
    (_SERO_FOR + r"(?:tb|tuberculosis)", "serodiagnostic test for tuberculosis"), (_SERO_FOR + "malaria", "malaria antibody rapid test"),
    (r"dover(?:'?\s?s)?\s+powders?", "dovers powder"), (r"(?:methisazone\s*/\s*)?metisazone(?:\s*/\s*methisazone)?", "methisazone"),        # one name in two spellings
    (rf"n{_DASH}acetyl{_DASH}l{_DASH}cysteine?", "acetylcysteine"), (rf"{_FOLATE}(?:\s+(?:eq\.?|equivalent)\s*to\s+{_FOLATE})?", "methylfolate"),
    (r"combi[\s-]*(?:packs?|kits?)(?:\s+of)?|kits?\s+of", " kit "))]
_S_FORM = re.compile(rf"(?<![a-z0-9'-])s{_DASH}\(\s*\+\s*\){_DASH}(?=[a-z]{{4}}|[\u0900-\u097F]{{4}})|(?:(?<=^)|(?<=[+,;&(])|(?<=[+,;&(]\s))s\s?\+{_DASH}(?=etodolac)", re.I)       # "S(+) Etodolac", "S-(+)-Etodolac", "S+ Etodolac": this plus joins nothing
_S_HINDI = _w("s [एइ]टोडोलैक")
_COUNT_OF = _w(r"([0-9]{1,3})\s+(tablets?|capsules?)\s+of(?=\s+[a-z])")
_FLAVOUR = r"(?:cardamom|caraway|cinnamon|clove|ginger)\s+oil"                                               # the ones that S.O. 3299(E) prints
_FLAVOURED = _w(rf"\(\s*flavou?red\s+with\s+{_FLAVOUR}(?:(?:\s*[,&]\s*|\s+and\s+|\s+){_FLAVOUR})*\s*\)|flavou?red\s+with\s+{_FLAVOUR}(?:(?:\s*[,&]\s*|\s+and\s+|\s+){_FLAVOUR})*")
_FLAVOUR = re.compile(_FLAVOUR, re.I)
_FULL_STOP = re.compile(r"(?<=[a-z]{3})\.\s*$", re.I)
# One of these stands in every line that the rules below change: any other line costs one quick look.
_ORDER_SAYS = ("formulation", "preparation", "contain", "its ", "it's ", "their ", "ske ", "nke ", "सके ", "नके ", "in any ", "dosage form", "as a drug", "systemic", "any route", "w/w", "v/v", "shall be", "parenteral", "inject", "penicillins", "flavored", "flavoured",
               "base", "skin", "eye", "gelatin", "inner ", "liquid", "organic", "oyster", "elemental", "serodiag", "dover", "metisazone", "cystein", "fol", "mthf", "(+)", "( +", "(+ ", "s+", "s +", "tablet of ", "tablets of ", "capsule of ", "capsules of ",
               "combi", "kit", "not ", "never ", "no ", "non", "without ", "exclud", "except", "other than", "apart from", "isn", "aren", "neither", "nor ", "bina", "बिना", "nahi", "नहीं", "alaa", "alaw", "alav", "अलावा", "siw", "siv", "सिवा", "chod", "chhod", "छो")
_ALCOHOL = re.compile(r"(?<![a-z])(?<!yl )(?<!wool )(?<!no )(?<!non )(?<!non-)(?<!without )alcohol(?!s?[\s-]*free)|(?<!phenyl )(?<![a-z])ethyl alcohol", re.I)       # benzyl alcohol is another substance, and "alcohol free" is none
_IN_A_LIST = re.compile(r"[;&]|,(?![0-9])|/(?=\s*(?:[0-9]{1,3}\s+(?:tablets?|capsules?)\s+of\s|[a-z]{4}))|(?<![\w])(?:and|aur|और)(?![\w])", re.I)
_ANY_ROUTE = _w(r"by\s+any\s+route")
_APART = re.compile(r"[;&]|,(?![0-9])|" + _B + "(?:and|aur|और|एवं|तथा)" + _E, re.I)
_KIT_SAID = _w(rf"{_KITS}(?:\s+of)?")


def packs_of(text):
    """The packs of a line that counts them: "3 tablets of A + B & 2 tablets of C" is [(3, "tablet"), (2, "tablet")]."""
    return [(int(m[1]), m[2].lower().rstrip("s")) for m in _COUNT_OF.finditer(text)]


def _uncounted(text):
    """ "1 tablet of A + 1 tablet of B" is one product, and the form stays. Any other line with several names may be a list of packs ("3 tablets of A + B and 2 capsules of C"): it is left as it is, so the names are asked."""
    packs, plus = list(_COUNT_OF.finditer(text)), text.count("+")
    listed = bool(packs) and any(plus or m[0] in ",;" or m.start() < packs[0].start() for m in _IN_A_LIST.finditer(text))        # "10 tablets of A and B" may be one product, "A tablets / 10 tablets of B" is a list
    if not packs or listed or len(packs) > 1 and not (plus == len(packs) - 1 and all(text[:m.start()].rstrip().endswith("+") for m in packs[1:])):
        return text
    same = len({form for _, form in packs_of(text)}) == 1
    return _COUNT_OF.sub(r" \2 " if same else " ", text)


def order_words(text):
    """The line without the words that an order prints around its drugs, and with its longer spellings in the short one. Every door reads a line through this: parse_query() and read() in search.py.
    The twin is orderWords() in app/engine.js."""
    text = _ONE_LETTER.sub(r"\1-", _SPACES.sub(" ", text))
    low = text.lower().strip()
    if not (low.endswith(".") or any(w in low for w in _ORDER_SAYS)):
        return text
    text = _uncounted(_S_HINDI.sub("s-etodolac", _S_FORM.sub("s ", _FULL_STOP.sub("", text))))
    alcohol = bool(_ALCOHOL.search(text))                         # an order names some oils with alcohol. In any other product a flavour is no ingredient
    if alcohol or "alcohol" not in low:                           # beside another alcohol the flavour stays unread, so it is asked
        text = _FLAVOURED.sub(lambda m: "with " + ", ".join(_FLAVOUR.findall(m[0])) if alcohol else " ", text)
    (again, name), *others = _ORDER_WORDS
    text = again.sub(name, text)
    if _ANOTHER.search(text):                                     # "A and formulations containing B": not one product of both
        return text
    for rx, plain in others:
        text = rx.sub(plain, text)
    return text


def packs_in_kit(text, names):
    """The packs of a line that calls several of them one kit, "kit of A + B and C + D", or []. names(part): the names in a part of the line. Joined into one product, a stopped pack would not be found."""
    parts = [(p, len(names(p))) for p in _APART.split(_KIT_SAID.sub(" ", text))]
    return [p.strip() for p, n in parts if n] if sum(n > 0 for _, n in parts) > 1 and any(n > 1 for _, n in parts) else []


def by_mouth(names, entries):
    """Does an order about exactly these drugs name the oral form? Then "by any route" is that form too."""
    return any(e["match"] != "class" and "oral" in (e["form"] or "").split(", ") and {i["name"] for i in e["ingredients"]} == set(names) for e in entries)


def kit_of(names, entries):
    """The order that names exactly these drugs as one kit, or None."""
    return next((e for e in entries if e["form"] == "kit" and e["match"] == "exact" and sorted(i["name"] for i in e["ingredients"]) == sorted(names)), None)


# ---- ages ----------------------------------------------------------------------------------------------------------------
# One reader for all the ways an age is written: "5 years", "18 months", "2 1/2 yrs", "below 12", "6-12 years", "डेढ़ साल", "infant".
# A limit or a range is not an exact age. It stays [from, to), and an order whose own limit lies between the two asks for the age.
_YEARS = r"(?:years?|yrs?|y\s?/\s?o|yo|y|साल(?:ों)?|वर्ष(?:ों)?|बरस|sa+l(?:on)?|varsh|baras)"
_MONTHS = r"(?:months?|mths?|mos?|महीन(?:े|ा|ों)|माह|mahi?n(?:e|a|on)|ma+h)"
_AGE_U = rf"(?:{_YEARS}|{_MONTHS}){_E}"
_AGE_N = r"([0-9]{1,3}(?:\.[0-9]+)?)"
_AGE_TO = r"(?:\s*(?:[-–—/]|to|or|and|से|se|या|ya|और|aur)\s*|,)"
_AGE_WORD = r"(?:ages?|aged|umar|umra?|उम्र|आयु)"
_OLD = rf"(?:[\s-]*(?:old|of\s+age){_E}|\s+(?:की|के|का|ki|ke|ka)(?:\s+{_AGE_WORD}(?:\s+(?:की|के|का|ki|ke|ka))?)?{_E})?"
_UPTO = r"(?:up\s?to|till|until|at\s+most|max(?:imum)?\.?)"
_ABOVE = r"(?:above|over|beyond|at\s+least|min(?:imum)?\.?|(?:more|older|elder|greater)\s+than)"
_BELOW = r"(?:below|under|(?:less|younger|lower|smaller)\s+than)"
_LIMIT = rf"(?:({_B}{_UPTO}|<=|≤)|({_B}{_ABOVE}|>=|≥|>)|({_B}{_BELOW}|<))[\s-]*(?:the\s+)?(?:{_AGE_WORD}\s+(?:of\s+)?)?"
_FROM_BY = r"\s*(?:(?:से|se)\s+)?"
_LIMIT_AFTER = (rf"(?:({_FROM_BY}(?:कम|छोट(?:े|ा|ी|ों)|नीचे|kam|chh?ot(?:e|a|i|on)|ni+che|neeche)(?:\s+{_AGE_WORD})?{_E})|(\s*(?:(?:and|or|&)\s+(?:below|under|younger|less)|तक|tak){_E})|"
                rf"((?:\s*(?:and|or|&)\s+(?:above|over|older|more|up|upwards?)|\s*onwards?|{_FROM_BY}(?:ऊपर|(?:ज\u093c?|\u095b)्यादा|अधिक|ब(?:ड\u093c?|\u095c)(?:े|ा|ी|ों)|u+par|oopar|zya+da|jya+da|adhik|bad(?:e|a|i|on)|aage)){_E}|\s?\+(?=\s*(?:$|[,.;)?]))))?")
_NO_AMOUNT = (rf"(?![0-9]|[.,/][0-9]|{_AGE_TO}[0-9]|\s*-?\s*(?:%|(?:mg|mgs|mcg|µg|μg|ug|gm?|gms|grams?|ml|iu|i\.u|units?|sp|percent|crores?|million|billion|tabs?|tablets?|caps?|capsules?|goli|goliya+n?|strips?|times?|"
              rf"doses?|days?|weeks?|din|drops?|spoons?|teaspoons?|x|एमजी|मिग्रा|मि|गोली|गोलियां|गोलियाँ|दिन|हफ्ते|बार|चम्मच){_E}))")
_AGE_FROM_TO = re.compile(rf"(?:{_B}between\s+)?(?<![A-Za-z0-9.,])(?<!\b[a-z]\s){_AGE_N}[\s-]*({_AGE_U})?{_AGE_TO}{_AGE_N}[\s-]*({_AGE_U}){_OLD}", re.I)
_AGE_ONE = re.compile(rf"(?:{_LIMIT})?(?<![A-Za-z0-9.,]){_AGE_N}(\+)?[\s-]*({_AGE_U})(?:[\s,]*(?:(?:and|और|aur)\s+)?([0-9]{{1,2}})[\s-]*{_MONTHS}{_E})?{_OLD}{_LIMIT_AFTER}", re.I)
_SHORT_AGE = re.compile(rf"(?<![A-Za-z0-9.,]){_AGE_N}[\s-]*(weeks?|wks?|days?|हफ्त(?:े|ा|ों)|सप्ताह|दिन|hafte|din){_E}(?=[\s-]*old{_E}|(?:\s+(?:की|के|का|ki|ke|ka))?\s+(?:{_KID}|baby|{_BABY}){_E})(?:[\s-]*old{_E})?", re.I)
# "child of 5", "children below 12", "बच्चा 5", "age 5 to 12": no unit, so the words before it have to speak of a child or an age.
_AGE_BARE = re.compile(rf"({_B}(?:({_KID}|boys?|girls?|baby|babies|son|daughter|बेटा|बेटे|बेटी|beta|beti)|{_AGE_WORD})(?:\s+(?:{_AGE_WORD}|of|is|who|whose|are|hai|है|की|के|का|ki|ke|ka))*{_E}[\s:=(,-]*)"
                       rf"(?:{_LIMIT})?{_AGE_N}(?:{_AGE_TO}{_AGE_N})?{_NO_AMOUNT}{_LIMIT_AFTER}", re.I)
_AGE_THEN_KID = re.compile(rf"(?:({_B}{_ABOVE}|>)|({_B}{_BELOW}|<))[\s-]*{_AGE_N}(?:s{_E}|(?=\s+(?:{_KID}|boys?|girls?|babies){_E}))", re.I)
# "nimesulide 100 mg below 12": the strength is there already, so the bare number is an age. Without a strength it may be one itself, and is left alone.
_AGE_UNDER = re.compile(rf"{_B}{_BELOW}\s+{_AGE_N}{_NO_AMOUNT}(?!\s*(?:orders?|conditions?|rules?|sections?|schedules?|acts?|names?|brands?|entries){_E})|(?<![A-Za-z0-9.,]){_AGE_N}\s*(?:से|se)\s+(?:कम|छोट(?:े|ा|ी|ों)|नीचे|kam|chh?ot(?:e|a|i|on)|ni+che|neeche){_E}", re.I)
_HAS_AMOUNT = re.compile(rf"[0-9]\s*(?:%|(?:mg|mgs|mcg|µg|μg|ug|gm?|gms|grams?|iu|एमजी|मिग्रा){_E})", re.I)
_BABY_ONLY, _WITH_BABY = _w(rf"({_BABY})|toddlers?"), _w(rf"(?:{_KID}|adults?|वयस्क|ब(?:ड\u093c?|\u095c)े)\s*(?:and|or|&|,|/|और|या|aur|ya)\s*(?:{_BABY}|toddlers?)|(?:{_BABY}|toddlers?)\s*(?:and|or|&|,|/|और|या|aur|ya)\s*(?:{_KID}|adults?|वयस्क|ब(?:ड\u093c?|\u095c)े)")
_NO_AGE_BEFORE = re.compile(r"\s*" + _B + r"(?:best\s+before|use\s+(?:before|within)|shelf(?:[\s-]+life)?|expir(?:y|es)|exp|valid(?:ity)?|within|warranty|stor(?:e|ed|age)|last|past|previous)" + _E + r"[^0-9]{0,12}$", re.I)
_NO_AGE_AFTER = re.compile(r"^[\s,-]*(?:ago|back|from\s+(?:the\s+)?(?:date|day|mfg|manufactur|packing)|पहले|pehle|"                 # the age of the stock, not of the patient
                           r"(?:stock|expiry|exp|shelf|left(?!\s+(?:ear|eye|leg|knee|hand|arm|foot|side|shoulder))|remaining|warranty|valid(?:ity)?|to\s+expir[ey]|पुरान[ाेी]|purana|purane|purani|बचे|बाकी|बाक़ी)" + _E + ")", re.I)
_NOT_FOR = re.compile(_B + r"(?:not|never|except|avoid)" + _E + r"[^.;:]{0,40}$", re.I)            # "not for children below 12", copied from a label, is no age of a patient

_ONES = {n: i for i, names in enumerate(("one एक ek", "two दो do", "three तीन teen tin", "four चार chaar char", "five पांच पाँच paanch panch", "six छह छः छे chhah chhe chah che",
                                         "seven सात saat sat", "eight आठ aath ath", "nine नौ nau"), 1) for n in names.split()}
_TEENS = {n: i for i, names in enumerate(("ten दस das dus", "eleven ग्यारह gyarah gyaarah", "twelve बारह barah baarah", "thirteen तेरह terah", "fourteen चौदह chaudah", "fifteen पंद्रह पन्द्रह pandrah",
                                          "sixteen सोलह solah", "seventeen सत्रह satrah", "eighteen अठारह atharah atthaarah", "nineteen उन्नीस unnis"), 10) for n in names.split()}
_TENS = {n: 10 * i for i, names in enumerate(("twenty बीस bees bis", "thirty तीस tees tis", "forty चालीस chalis chaalis", "fifty पचास pachas pachaas", "sixty साठ", "seventy सत्तर sattar", "eighty अस्सी assi"), 2) for n in names.split()}
_PART_OF = {"सा\u0922\u093cे": 0.5, "सा\u095dे": 0.5, "साढे": 0.5, "saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "sade": 0.5, "सवा": 0.25, "sawa": 0.25, "sava": 0.25, "पौने": -0.25, "paune": -0.25}
_HALVES = {"डे\u0922\u093c": 1.5, "डे\u095d": 1.5, "डेढ": 1.5, "dedh": 1.5, "derh": 1.5, "ढाई": 2.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5, "आधा": 0.5, "आधे": 0.5, "aadha": 0.5, "adha": 0.5}
_any = lambda words: "(?:" + "|".join(sorted(words, key=lambda w: (-len(w), w))) + ")"
_ENGLISH = [w for w in (*_ONES, *_TEENS, *_TENS) if w.isascii() and w in "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty".split()]
_NEXT = rf"(?=[\s-]*{_AGE_U}|{_AGE_TO}[0-9]{{1,2}}[\s-]*{_AGE_U})"
_NUMBER_WORDS = re.compile(rf"{_B}(?:({_any(_PART_OF)})\s+)?(?:({_any(_TENS)})(?:[\s-]+({_any(_ONES)}))?|({_any(_TEENS)})|({_any(_ONES)})|({_any(_HALVES)})){_E}(\s+and\s+(?:a\s+)?half{_E})?{_NEXT}", re.I)
_AFTER_KID = re.compile(rf"({_B}(?:of|aged?|under|below|over|above|उम्र){_E}\s+(?:age\s+)?)({_any(_ENGLISH)}){_E}(?!\s+(?:of|the|a|an){_E})", re.I)


def _number_word(m):
    part, tens, ones, teen, one, half, more = m.groups()
    n = _TENS[tens.lower()] + _ONES[ones.lower()] * bool(ones) if tens and ones else _TENS[tens.lower()] if tens else _TEENS[teen.lower()] if teen else _ONES[one.lower()] if one else _HALVES[half.lower()]
    return f"{n + (_PART_OF[part.lower()] if part else 0) + (0.5 if more else 0):g}"


def _plain_ages(text):
    """Halves and number words in front of a unit of age, in digits: "2 1/2 years" -> "2.5 years", "ढाई साल" -> "2.5 साल"."""
    text = re.sub(r"\s*½", " 1/2", text)
    for _ in range(2):                                   # "two to four years": the second number first
        text = _NUMBER_WORDS.sub(_number_word, text)
    text = re.sub(rf"(?<![A-Za-z0-9.,/])([0-9]{{1,2}})\s+(?:and\s+(?:a\s+)?)?(?:1\s*/\s*2|half){_NEXT}", r"\1.5", text, flags=re.I)
    text = re.sub(rf"(?<![0-9.,/])(?:1\s*/\s*2|{_B}half(?:\s+an?)?)(?=[\s-]*{_AGE_U})", "0.5", text, flags=re.I)
    text = re.sub(rf"{_B}(?:a|an)\s+(?=(?:year|month)[\s-]+old{_E})", "1 ", text, flags=re.I)
    return _AFTER_KID.sub(lambda m: m[1] + str({**_ONES, **_TEENS, **_TENS}[m[2].lower()]), text) if _w(rf"{_KID}|boys?|girls?|baby|son|daughter|{_AGE_WORD}").search(text) else text


def read_age(text):
    """(text without the age, exact age in years or None, [from, to) or None). An age range has None for "no upper end".
    Two different ages in one question leave it open: both are None. The twin is readAge() in app/engine.js."""
    text, found = _plain_ages(text), []

    def years(n, unit, more=0):                          # more=1: "up to 12 years" takes in the whole of the last year or month
        return (float(n) + more) / 12 if re.fullmatch(_MONTHS, unit, re.I) else float(n) + more

    def add(span, before, after):
        if _NO_AGE_BEFORE.search(before) or _NO_AGE_AFTER.search(after):
            return
        if span[0] != span[1] and _NOT_FOR.search(before):
            span = (0, None)
        if span not in found:
            found.append(span)

    def limited(below, up_to, above, exact, end):
        return (0, exact) if below else (0, end) if up_to else (exact, None) if above else (exact, exact)

    def cut(before, after):                              # "best before 24 months" goes as a whole
        return _NO_AGE_BEFORE.sub("", before) + " " + after

    while m := next((m for m in _AGE_FROM_TO.finditer(text) if years(m[1], m[2] or m[4]) < years(m[3], m[4])), None):
        before, after = text[:m.start()], text[m.end():]
        add((years(m[1], m[2] or m[4]), years(m[3], m[4], 1)), before, after)
        text = cut(before, after)
    while m := _AGE_ONE.search(text):
        up_to, above, below, n, plus, unit, months, below2, up_to2, above2 = m.groups()
        before, after = text[:m.start()], text[m.end():]
        exact, end = [years(float(n) * 12 + int(months) + more, "month") if months else years(n, unit, more) for more in (0, 1)]
        add(limited(below or below2, up_to or up_to2, above or above2 or plus, exact, end), before, after)
        text = cut(before, after)
    while m := _SHORT_AGE.search(text):
        old = float(m[1]) * (7 if re.match("[wh\u0938\u0939]", m[2], re.I) else 1) / 365
        add((old, old), "", "")
        text = text[:m.start()] + " " + text[m.end():]
    while m := next((m for m in _AGE_BARE.finditer(text) if not m[2] or float(m[7] or m[6]) <= 18), None):
        up_to, above, below, n, last, below2, up_to2, above2 = m.groups()[2:]
        before, after = text[:m.start()] + m[1], text[m.end():]
        add((float(n), float(last) + 1) if last and float(n) < float(last) else limited(below or below2, up_to or up_to2, above or above2, float(n), float(n) + 1), text[:m.start()], after)
        text = before + " " + after
    while m := _AGE_THEN_KID.search(text):
        add((float(m[3]), None) if m[1] else (0, float(m[3])), text[:m.start()], text[m.end():])
        text = text[:m.start()] + ("" if m[1] else " child ") + text[m.end():]
    if not found and _HAS_AMOUNT.search(text) and (m := _AGE_UNDER.search(text)) and float(m[1] or m[2]) <= 18:
        add((0, float(m[1] or m[2])), text[:m.start()], text[m.end():])
        text = text[:m.start()] + " " + text[m.end():]
    if not found and (m := _BABY_ONLY.search(text)) and not _WITH_BABY.search(text) and not _ADULT.search(text):
        found.append((0, 2) if m[1] else (1, 4))
    if len(found) != 1 or found[0] == (0, None):
        return text, None, None
    low, high = found[0]
    if low == high and low < 18 and _ADULT.search(text) and not _CHILD.search(text):      # "adult for 2 years": how old and how long cannot be told apart, so the age is asked
        return _ADULT.sub(" person ", text), None, None
    return (text, int(low) if low == int(low) else low, None) if low == high else (text, None, (low, high))


# ---- amounts ---------------------------------------------------------------------------------------------------------------
_UNIT = r"(?:%|(?:mg|mcg|µg|μg|gm|g|i\.?u\.?|miu|sp\s+units?|units?|crores?|million|billion|meq|mmol)(?![a-z]))"
_NUM = r"[0-9][0-9,]*(?:\.[0-9]+)?"
_WRITTEN = r"(?:ml(?![a-z])|mi+l+i|mi+cro|m\.\s?g|mgm?s?(?![a-z])|mcgs|[uµμ]g|gra+m|gms|मि|माइक्रो|एम|ग्रा|आई|यूनिट)"        # units that _UNITS puts in one spelling later
_COMMAS = re.compile(rf"(?<![0-9.,])(?:[0-9]+(?:,[0-9]+)+(?=(?:\.[0-9]+)?\s*(?:{_UNIT}|{_WRITTEN}))|[0-9]{{1,3}}(?:,[0-9]{{3}})*,000(?![0-9.,]))", re.I)
_THOUSANDS = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}")


def amounts(text):
    """Amounts the way people write them: ".25%" is 0.25 %, "0,5 mg" is 0.5 mg, and "2,5 mg" or "100,200 mg" is no number of its own: it may be a list, so it
    becomes "2/5 mg" and the strength stays open. "1,000 mg" and "1,00,000 IU" are left as they are. The twin is app/amounts.js."""
    text = re.sub(r"(^|[\s(+/,;:=<>-])\.(?=[0-9])", r"\g<1>0.", text)
    text = re.sub(r"(?<![0-9.,])0,(?=[0-9])", "0.", text)
    text = re.sub(rf"(?<![0-9.,])([0-9]{{1,3}})\s(?=000\s*(?:{_UNIT}|{_WRITTEN}))", r"\1", text, flags=re.I)                             # "1 000 mg"
    alone = bool(re.search(r"[+&]|\s(?:and|with)\s", text, re.I)) and len(re.findall(rf"{_NUM}\s*{_UNIT}", text, re.I)) == 1         # "glimepiride + metformin 2,500 mg"

    def one(m):
        s = m[0]
        lone = re.fullmatch(r"[0-9]{3},[0-9]{3}", s) or alone and re.fullmatch(r"[0-9]{1,2},[0-9]{3}", s)
        return s if _THOUSANDS.fullmatch(s) and (s.endswith("000") or not lone) else s.replace(",", "/")
    return _COMMAS.sub(one, text)


def whole(text):
    """ "1,000 mg" without the comma."""
    return _COMMAS.sub(lambda m: m[0].replace(",", ""), amounts(text))


_AMOUNT = rf"({_NUM}\s*{_UNIT})"
_MORE = r"(?:(?:ज\u093c?|\u095b)्यादा|अधिक|ऊपर|zya+da|jya+da|u+par|oopar|adhik)"
_OPEN_END = re.compile(rf"(?:{_B}(?:{_UPTO}|at\s+least|min(?:imum)?\.?|not\s+(?:above|over|below|under|exceeding|(?:more|less)\s+than))|>=|<=|≥|≤)\s*{_AMOUNT}|"
                       rf"{_AMOUNT}\s*(?:(?:and|or|&)\s+(?:above|over|more|higher|below|under|less|lower)|तक|tak){_E}|"
                       rf"{_NUM}(?:\s?\+\s*{_UNIT}|(?:\s*{_UNIT})?\+(?=\s*(?:$|[,.;)?!]|(?:tab(?:let)?s?|cap(?:sule)?s?|गोली){_E})))", re.I)      # "100+ mg", "100mg+ tablet"
_OVER = re.compile(rf"(?:{_B}(?:above|over|exceeding|(?:more|greater|higher)\s+than)\s*|>\s*){_AMOUNT}|{_AMOUNT}\s+(?:(?:से|के|se|ke)\s+)?{_MORE}{_E}", re.I)
_LESS = re.compile(rf"(?:{_B}(?:below|under|(?:less|lower)\s+than)\s*|<\s*){_AMOUNT}|{_AMOUNT}\s+(?:(?:से|के|se|ke)\s+)?(?:कम|नीचे|kam|ni+che|neeche){_E}", re.I)
_VOLUME = re.compile(rf"(?<![A-Za-z0-9.,/]){_NUM}\s*ml(?![a-z])(?:\s+(?:bottles?|vials?|ampoules?|packs?){_E})?", re.I)
_EITHER = r"\s*(?:/|-|–|—|or|to|से|se|या|ya)\s*"
_FROM_TO = re.compile(rf"(?<![A-Za-z0-9.,])(?<!\b[a-z]\s){_NUM}(?:\s*{_UNIT})?(?:{_EITHER}{_NUM}(?:\s*{_UNIT})?)*{_EITHER}{_NUM}\s*{_UNIT}", re.I)
_LISTED = re.compile(rf"(?<![A-Za-z0-9.,]){_NUM}\s*{_UNIT}(?:\s*(?:\+|,|;|&|and|/)\s*{_NUM}\s*{_UNIT})+(?=\s*(?:$|[+,;)\]]))", re.I)


def limits(text):
    """Limits and ranges of an amount in one spelling: "over 100 mg" and "100 mg se zyada" become "above 100 mg", "100 to 200 mg" becomes "100/200 mg".
    "Up to 100 mg" and "100 mg or more" take the 100 in, which no order compares, so the amount is left out and asked for."""
    text = _OPEN_END.sub(" ", text)
    text = _OVER.sub(lambda m: f" above {m[1] or m[2]} ", text)
    text = _LESS.sub(lambda m: f" below {m[1] or m[2]} ", text)
    return _FROM_TO.sub(lambda m: re.sub(rf"(?<=[0-9a-z%µμ.]){_EITHER}(?=[0-9])", "/", m[0], flags=re.I), text)


def patients(text):
    """The text with "human" for "not for veterinary use" and "animal" for "not for human use", and without animals that are only part of a brand, a company or a code."""
    for rx, plain in _PATIENTS:
        text = rx.sub(plain, text)
    return text


def parse_query(query, aliases):
    """Pull form, release, coat, age and species out of the words, and read what is left as ingredients with strengths."""
    q = dict(query) if isinstance(query, dict) else {"text": query}
    text = _SIGN.sub(".", clean(_SPACES.sub(" ", q.get("text") or ""))).translate(_DIGITS)
    out = {"number": None, "year": None, "form": q.get("form") or None, "release": q.get("release") or None, "coat": q.get("coat") or None,
           "age": q.get("age"), "ages": q.get("ages"), "species": q.get("species") or None, "animal": q.get("animal") or None, "child": False, "kit": False, "ingredients": []}
    m = _NUMBER.search(text)
    if m:
        y = _YEAR.search(text, m.end())
        out["number"] = ("GSR" if m["g"] else "SO", int(m["n"]))
        out["year"] = y[1] if y else None
        return out

    def take(rx):
        nonlocal text
        hit = rx.search(text)
        if hit:
            text = text[:hit.start()] + " " + text[hit.end():]
        return hit

    text, age, ages = read_age(patients(_PACK.sub(" ", text if q.get("plain") else order_words(text))))              # plain: the caller has read the words of the order
    if age is not None:
        out["age"], out["ages"] = age, None
    elif ages and out["age"] is None:
        out["ages"] = ages
    for rx, unit in _UNITS:
        text = rx.sub(unit, text)
    text = limits(whole(text))
    text = _PER_ML.sub(" ", _PER_5_ML.sub(" ", text))
    text = _AND.sub(" + ", text)
    text = re.sub(r"(?<=[A-Za-z]{4})\s*/\s*(?=[A-Za-z]{4})", " + ", text)
    # "for adults & children", "human / cattle", "SR and IR", "drops, tablets": two answers to one question leave the question open.
    food, pet = bool(_FOOD.search(text)), bool(_PET.search(text))
    child, adult, human, animal = [bool(take(rx)) for rx in (_CHILD, _ADULT, _HUMAN, _ANIMAL)]
    for rx in (_CHILD, _ADULT, _HUMAN, _ANIMAL):                 # "human placental extract for my mother": said twice
        text = rx.sub(" ", text)
    out["child"], human = child, human or child or adult
    if adult and not child and out["age"] is None and out["ages"] is None:
        out["age"] = 18
    if not out["animal"] and food != pet and not human:
        out["animal"] = "food" if food else "other"
    if not out["species"] and human != (animal or bool(q.get("animal"))):
        out["species"] = "human" if human else "animal"
    modified, immediate = bool(take(_MODIFIED)), bool(take(_IMMEDIATE))
    if not out["release"] and modified != immediate:
        out["release"] = "modified" if modified else "immediate"
    test, text = _test_kit(text)
    text = _DOSE_PACK.sub(" ", text)
    for rx, form in _SAID:
        text = rx.sub(form, text)
    coated = _COATED.search(text)
    if coated and not out["coat"]:
        out["coat"] = "none" if coated["no"] else "enteric"
    for name, rx in _FORMS:
        if take(rx):
            kind = _KIND.get(name, name)
            others = [n for n, r in _FORMS if n not in (name, kind, "oral", "kit") and r.search(text)]
            named = name if not others else kind if all(_KIND.get(n) == kind for n in others) else None       # "eye drops, ear drops" are drops, "drops, tablets" are open
            out["form"] = named if out["form"] is None or (named and _KIND.get(named) == out["form"]) else out["form"]        # the words may say more than the field
            text = rx.sub(" ", text)                              # "injection, 10 ml vial": the same form said twice
            if name != kind:                                      # "tablet A + tablet B dispersible"
                text = next(r for n, r in _FORMS if n == kind).sub(" ", text)
            break
    out["kit"] = out["form"] == "kit" or bool(_KIT.search(text))
    text = _KIT.sub(" ", text)                                    # "A tablet + B tablet kit"
    out["form"] = out["form"] or ("kit" if out["kit"] else None)
    take(_COATED)
    text = re.sub(r"[?!।]", " ", _FILL.sub(" ", _LABEL.sub(" ", text)))
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"(?:(?:^|\s)(?:for\s+(?:an?|the|my|our|his|her)|for|in|to|and|or|not|with|से|se))+\s*$", " ", text, flags=re.I)
    if len(re.findall(_AMOUNT, text, re.I)) > 0:                 # "125 mg ... 60 ml bottle": the size of the bottle is no part of a name
        text = _VOLUME.sub(" ", text)
    text = _LISTED.sub(lambda m: re.sub(r"\s*(?:\+|,|;|&|and)\s*(?=[0-9])", "/", m[0], flags=re.I), text)         # "100 mg, 200 mg": two packs, so nothing is dropped
    text = re.sub(r"[\s+]+$", "", text)                          # "a, b plus tablet"
    if "+" in text:
        text = re.sub(r",(?!\d)", " + ", text)                   # "a, b + c" are three names
    parts = q.get("ingredients") or [{"name": test}] * bool(test) + parse_combo(text)
    if q.get("strength") and len(parts) == 1:
        parts = [{"name": parts[0]["name"], "strength": q["strength"]}]
    for p in parts:
        s = p.get("strength")
        name = canonical(p["name"], aliases)
        name = _test_kit(p["name"])[0] or next((g for g, rx in _GROUP_WORDS if name not in aliases and rx.fullmatch(name)), name)
        out["ingredients"].append({"name": name, "typed": p["name"], "strength": parse_strength(limits(whole(s))) if isinstance(s, str) else s})
    if (out["age"] is not None or out["ages"]) and out["species"] is None and not animal:
        out["species"] = "human"
    return out


# ---- status on a day ----------------------------------------------------------------------------------------------------
_WHAT = (("Prohibited", "prohibited"), ("Ban restored", "prohibited"), ("Suspended", "suspended"), ("Restricted", "restricted"),
         ("Withdrawn", "allowed_again"), ("Quashed", "allowed_again"), ("Stayed", "stayed"), ("Not settled", "unknown"))


def entry_status(entry, on_date=None):
    """(status, since) of an entry. Before `status_since` the chain is read line by line. (None, None): the order did not exist yet."""
    if not on_date or on_date >= entry["status_since"]:
        return entry["status"], entry["status_since"]
    status = since = None
    for step in entry["chain"]:
        if step["date"] > on_date:
            break
        new = next((s for w, s in _WHAT if step["what"].startswith(w)), None)
        if new:
            since = step["date"] if new != status else since
            status = new
    return status, since


# ---- does one entry apply? "yes", "no" or "depends" -------------------------------------------------------------------------
_TO_MG = {"g": 1000.0, "gm": 1000.0, "mg": 1.0, "mcg": 0.001, "µg": 0.001}


def _same_strength(rule, have):
    """True / False, or None when the units cannot be compared."""
    a, b = rule["unit"].lower(), have["unit"].lower()
    if a in _TO_MG and b in _TO_MG:
        x, y = rule["value"] * _TO_MG[a], have["value"] * _TO_MG[b]
    elif a.rstrip("s") == b.rstrip("s") or "%" in (a, b) and a[0] == b[0]:      # "2%" on a cream is the "2 %w/w" of the order
        x, y = rule["value"], have["value"]
    else:
        return None
    op = have.get("op", "=")
    if op != "=":                                # "above 50 mg" on one side and a rule on the other: only a clear yes or a clear no counts
        beyond = y >= x - 1e-9 if op == ">" else y <= x + 1e-9
        return (True if beyond else None) if rule["op"] == op else False if beyond else None
    return y > x + 1e-9 if rule["op"] == ">" else y < x - 1e-9 if rule["op"] == "<" else abs(x - y) < 1e-6


def _pairs(entry, ings):
    """Pair each ingredient of the order with one of the product (same canonical name, each used once)."""
    left, out = list(ings), []
    for e in entry["ingredients"]:
        hit = next((i for i in left if i["name"] == e["name"]), None)
        if hit is None:
            return None
        left.remove(hit)
        out.append((e, hit))
    return out, left


def _flavours(entry):
    """The flavours that an order prints beside its drugs: "Citric Acid Monohydrate Flavored with Cardamom Oil, Clove Oil + Alcohol". For this order they make no other product."""
    said = re.search(r"\bflavou?red\s+with\s+([^+]*)", entry["text"], re.I)
    return {n.strip().lower() for n in re.split(r",|\band\b", said[1])} if said else set()


def _strength(pairs):
    """Orders print several strengths as columns: 'Glimepiride 1mg/2mg + Metformin 850mg/850mg' means 1+850 and 2+850."""
    need = [(e["strength"], i["strength"]) for e, i in pairs if e["strength"]]
    if not need:
        return "yes"
    lens = {len(s) for s, _ in need if isinstance(s, list)}
    n = max(lens, default=1)
    together = len(lens) <= 1
    seen = set()
    for col in range(n):
        verdict = "yes"
        for rule, have in need:
            rules = rule if isinstance(rule, list) else [rule]
            rules = [rules[col]] if together and len(rules) > 1 else rules
            if have is None or isinstance(have, list):
                verdict = "depends" if verdict != "no" else "no"
                continue
            same = [_same_strength(r, have) for r in rules]
            if True not in same:
                verdict = "no" if None not in same else ("depends" if verdict != "no" else "no")
        seen.add(verdict)
    return "yes" if "yes" in seen else "depends" if "depends" in seen else "no"


def _one_of(named, q):
    """Does the form on the pack belong to the forms an order names? "depends" when the pack may be of the kind the order names."""
    have, kind, best = q["form"], _KIND.get(q["form"], q["form"]), "no"
    if have is None or have == "kit":                      # a kit holds tablets, capsules or vials, and the word does not say which
        return "depends"
    for n in named:
        if n in (have, kind) or (n == "oral" and kind in ORAL) or (n == "oral liquid" and kind in LIQUID):
            return "yes"
        if n == "dispersible tablet" and q["release"] == "modified":        # a sustained release tablet is not a dispersible one
            continue
        if _KIND.get(n) == have or (n in LIQUID and (kind in LIQUID or have == "drops")) or (have == "oral" and _KIND.get(n, n) in ORAL):
            best = "depends"
    return best


def _form(want, q):
    """`want`: the forms an order names, with commas between them. "person": whether it fits is not for us to say."""
    if not want:
        return "yes"
    verdicts, named = [], []
    for part in (p.strip() for p in want.lower().split(",")):
        if part == "immediate release":         # a pack that is not of the plain kind has to say so, hence no question here
            verdicts.append("no" if q["release"] == "modified" else "yes")
        elif part == "sustained release":
            verdicts.append("yes" if q["release"] == "modified" else "no" if q["release"] == "immediate" else "depends")
        elif part == "kit":
            verdicts.append("yes" if q["form"] == "kit" else "depends")
        elif part.startswith("with enteric coated"):                # one drug of the combination is printed as enteric coated
            verdicts.append({"enteric": "yes", "none": "no"}.get(q["coat"], "depends"))
        elif part == "tonic":                   # no order says what a tonic is
            verdicts.append("yes" if q["form"] == "tonic" else "person" if q["form"] is None or _KIND.get(q["form"], q["form"]) in ORAL else "no")
        else:
            named.append(part)
    if named:
        verdicts.append(_one_of(named, q))
    return next((v for v in ("no", "depends", "person") if v in verdicts), "yes")


def _by_use(entry, q, status, on_date):
    """An order that stops a drug for one use only, or for all but some uses. The use is not printed on a pack, so a person decides."""
    use = entry.get("by_use")
    if not use or status not in ACTIVE or (on_date and use.get("from") and on_date < use["from"]):
        return "yes"
    if not use.get("forms"):
        return "person"
    return {"yes": "person", "no": "yes"}.get(_one_of(use["forms"], q), "depends")


def _below(limit, q):
    """Is the patient below the age that an order names? A range of ages with that age inside leaves the question open."""
    if q["age"] is not None:
        return "yes" if q["age"] < limit else "no"
    low, high = q["ages"] or (0, None)
    return "yes" if high is not None and high <= limit else "no" if low >= limit else "depends"


def _applies(entry, pairs, q, status, on_date):
    """-> (applies, [questions still open], [what the order names differently], who decides)"""
    verdict = {}
    if entry["species"] == "animal":
        verdict["species"] = "yes" if q["species"] == "animal" else "no" if q["species"] == "human" else "depends"
        if entry.get("animals") == "food" and q["species"] == "animal":
            verdict["species"] = {"food": "yes", "other": "no"}.get(q["animal"], "depends")
    elif entry["species"] == "human" and q["species"] == "animal":
        verdict["species"] = "no"
    if entry["age_below"] is not None and q["species"] != "animal" and entry["action"] != "restrict":      # a warning on the label is there for every buyer
        verdict["age"] = _below(entry["age_below"], q)
    verdict["strength"] = _strength(pairs)
    form, use = _form(entry["form"], q), _by_use(entry, q, status, on_date)
    verdict["form"] = "no" if form == "no" else "depends" if "depends" in (form, use) else form
    if "no" in verdict.values():
        return "no", [], [k for k in ASK_ORDER if verdict.get(k) == "no"], None
    ask = [k for k in ASK_ORDER if verdict.get(k) == "depends"]
    if not ask and "person" in (form, use):
        return "class", [], [], "use" if use == "person" else "form"
    return ("depends" if ask else "yes"), ask, [], None


def _misses(entry, pairs, q):
    """What was entered and lies outside the conditions a restriction prints. An answer that is still open is no miss: the conditions are shown."""
    only, out = entry.get("condition_fields") or {}, []
    if only.get("strength") and _strength([({"strength": only["strength"].get(e["name"])}, i) for e, i in pairs]) == "no":
        out.append("strength")
    if only.get("form") and _form(only["form"], q) == "no":
        out.append("form")
    if only.get("age_from") and _below(only["age_from"], q) == "yes":
        out.append("age")
    return out


# ---- names that are close ---------------------------------------------------------------------------------------------------
def distance(a, b, limit=2):
    """Edit distance, stopped early above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def _listed(registry):
    """Names that orders or our spelling list use. Only these are offered while typing."""
    return {i["name"] for e in registry["entries"] for i in e["ingredients"]} | set(registry["aliases"].values())


def _known(registry):
    return _listed(registry) | set(TEST_KINDS) | set(TEST_KINDS.values()) | set().union(*GROUPS.values())


def names_vitamin(text):
    return bool(re.search(r"\bvit|विट", text, re.I))


# The day of an order right behind its number.
_ITS_DAY = re.compile(r"^[\s.,:/()-]*(?:of|dated?|dt|दिनांक)?[\s.,:/-]*(?:[0-9]{1,2}(?:st|nd|rd|th)?[\s.,/-]*(?:[a-z]{3,9}|[0-9]{1,2})[\s.,/-]+)?(?:19|20)[0-9][0-9](?![0-9])", re.I)


def read_query(query, registry, known):
    """parse_query(), but a number beside a medicine that this order does not name is left out: "paracetamol 500 mg tablet SO No. 4512" is a sales order.
    The word "kit", or the counts that an order prints ("3 tablets of A + B & 2 tablets of C"), make the form a kit when an order names exactly this kit."""
    q, ask = parse_query(query, registry["aliases"]), query if isinstance(query, dict) else {"text": query}
    if not q["number"]:
        packs = packs_of(ask.get("text") or "")
        one = q if q["kit"] else parse_query({**ask, "text": _COUNT_OF.sub(" ", ask["text"])}, registry["aliases"]) if len(packs) > 1 else None
        order = one and not ask.get("form") and kit_of([i["name"] for i in one["ingredients"]], registry["entries"])
        if q["form"] in (None, "kit") and not order and _ANY_ROUTE.search(ask.get("text") or "") and by_mouth([i["name"] for i in q["ingredients"]], registry["entries"]):
            return {**q, "form": "oral"}
        return {**one, "form": "kit"} if order and (q["kit"] or packs_of(order["text"]) == packs) else q
    text = _SIGN.sub(".", clean(ask["text"])).translate(_DIGITS)
    m = _NUMBER.search(text)
    rest = parse_query({**ask, "text": text[:m.start()] + " " + _ITS_DAY.sub(" ", text[m.end():])}, registry["aliases"])
    names = {i["name"] for i in rest["ingredients"]} & known
    named = [e for e in registry["entries"] if names <= {i["name"] for i in e["ingredients"]} and numbered_in(e, q["number"], q["year"]) is not None]
    return rest if names and not named else q


def respelt(name, aliases, known, vitamins=False):
    """ "b6" in a list of names is vitamin B6, and "sulph" and "sulf" are two spellings of one word: the orders print both. Another spelling of one name, never another name:
    a bare letter is a vitamin only when the list names a vitamin. The K of "diclofenac K" is potassium."""
    ways = (name.replace("sulph", "sulf"), name.replace("sulph", "sulf").replace("sulf", "sulph"), *(["vitamin " + name] if re.fullmatch(r"[acek]|[bdk][0-9]{1,2}" if vitamins else r"[bdk][0-9]{1,2}", name) else []))
    return next((c for w in ways if (c := canonical(w, aliases)) in known), name)


def read_names(query, registry, known):
    """The query as it is typed, with each name spelt as the orders spell it."""
    q = read_query(query, registry, known)
    vitamins, odd = any(names_vitamin(i["typed"]) for i in q["ingredients"]), query.get("odd", ()) if isinstance(query, dict) else ()
    for i in q["ingredients"]:                                                          # odd: words that the caller has read and did not understand
        i["name"] = i["name"] if i["name"] in known else respelt(i["name"], registry["aliases"], known, vitamins and i["typed"] not in odd)
    return q


def _suggest(name, registry, known):
    limit = 1 if len(name) < 6 else 2
    if len(name) < 4:
        return []
    pool = {n: n for n in known if n not in GROUP_NAMES} | registry["aliases"]
    bare = re.sub(r"(?:\s+\d+)+$", "", name)         # "nimesulide 200": the unit is missing, so the number is not read as a strength
    if bare != name and bare in pool:
        return [canonical(bare, registry["aliases"])]
    near = sorted((distance(name, k), canon) for k, canon in pool.items() if distance(name, k) <= limit)
    return list(dict.fromkeys(c for _, c in near))[:3]


def _similar(ings, entries, on_date):
    """Orders in force for a product that differs by exactly one ingredient: one more, one fewer, or one swapped."""
    mine, out = sorted(i["name"] for i in ings), []
    for e in entries:
        status, since = entry_status(e, on_date)
        if e["match"] != "exact" or status not in ACTIVE or len(mine) < 2:
            continue
        theirs = [i["name"] for i in e["ingredients"]]
        extra, short = list(mine), []
        for n in theirs:
            if n in extra:
                extra.remove(n)
            else:
                short.append(n)
        shared = len(mine) - len(extra)
        alike = len(extra) == len(short) == 1 and distance(extra[0], short[0]) <= 2
        if not (extra or short) or len(extra) > 1 or len(short) > 1 or not (shared >= 2 or (shared == 1 and alike)):
            continue
        kind = "swapped" if extra and short else "added" if extra else "missing"
        out.append((0 if alike else 1 if kind == "swapped" else 2, e["id"], {
            "id": e["id"], "text": e["text"], "status": status, "since": since,
            "difference": {"kind": kind, "yours": extra[0] if extra else None, "order": short[0] if short else None}}))
    return [x for _, _, x in sorted(out, key=lambda t: t[:2])][:5]


# ---- orders that name only groups of drugs ("vitamins with analgesics") -------------------------------------------------------
# Members are ours, not the order's, so a hit is never a verdict: the answer is always that a pharmacist has to decide.
GROUPS = {
    "vitamin": "vitamin a|thiamine|riboflavin|nicotinamide|calcium pantothenate|pyridoxine|biotin|folic acid|methylfolate|cyanocobalamin|mecobalamin|vitamin c|vitamin d3|calcitriol|vitamin e|vitamin k1",
    "analgesic": "paracetamol|aspirin|ibuprofen|diclofenac|aceclofenac|nimesulide|naproxen|ketoprofen|dexketoprofen|ketorolac|mefenamic acid|meloxicam|piroxicam|lornoxicam|tenoxicam|indomethacin|"
                 "etoricoxib|celecoxib|etodolac|s-etodolac|analgin|propyphenazone|antipyrine|tramadol|tapentadol|pentazocine|codeine|morphine|tolfenamic acid|oxyphenbutazone|sodium salicylate|flupirtine",
    "sedative": "diazepam|chlordiazepoxide|lorazepam|clonazepam|alprazolam|nitrazepam|etizolam|phenobarbitone|zolpidem|buspirone|chlormezanone|chlorpromazine|trifluoperazine|haloperidol",
    "antihistamine": "chlorpheniramine|cetirizine|levocetirizine|fexofenadine|bilastine|ebastine|rupatadine|diphenhydramine|promethazine|pheniramine|cyproheptadine|hydroxyzine|triprolidine|buclizine|"
                     "meclizine|doxylamine|methdilazine|terfenadine|ketotifen|loratadine|desloratadine|azelastine|acrivastine",
    "cough suppressant": "codeine|dextromethorphan|pholcodine|noscapine",
    "antidiarrhoeal": "loperamide|diphenoxylate|racecadotril|kaolin|pectin|attapulgite|activated charcoal",
    "electrolyte": "oral rehydration salts|sodium chloride|potassium chloride",
    "h2 blocker": "ranitidine|famotidine|cimetidine|nizatidine|roxatidine|lafutidine",
    "antacid": "aluminium hydroxide|magnesium hydroxide|magnesium trisilicate|magnesium carbonate|calcium carbonate|magaldrate|sodium bicarbonate",
    "tb drug": "isoniazid|rifampicin|pyrazinamide|ethambutol|ethionamide",
    "worm medicine": "albendazole|mebendazole|levamisole|pyrantel|praziquantel|diethylcarbamazine|ivermectin",
    "laxative": "bisacodyl|lactulose|isabgol|docusate|sodium picosulfate|senna|liquid paraffin",
    "antispasmodic": "dicyclomine|hyoscine|drotaverine|mebeverine|camylofin|propantheline|pitofenone|fenpiverinium|clidinium",
    "enzyme": "pancreatin|pancrelipase|lipase|amylase|protease|papain|fungal diastase|pepsin|lactase",
}
_MORE_GROUPS = {
    "bronchodilator": "salbutamol|levosalbutamol|terbutaline|formoterol|salmeterol|theophylline|etofylline|aminophylline|doxofylline|acebrophylline|choline theophyllinate|bambuterol|ephedrine|ipratropium|tiotropium",
    "penicillin": "penicillin|penicillin v|amoxicillin|ampicillin|cloxacillin|dicloxacillin|flucloxacillin|piperacillin",
    "sulphonamide": "sulfamethoxazole|sulfadiazine|sulfadoxine|sulfadimidine|sulfaguanidine|phthalylsulfathiazole|succinylsulfathiazole",
    "tetracycline": "tetracycline|oxytetracycline|demeclocycline|doxycycline|minocycline|chlortetracycline",
    "ascorbic acid": "vitamin c",
    "stimulant": "caffeine|strychnine|nikethamide",
    "glycerophosphate": "sodium glycerophosphate|calcium glycerophosphate|potassium glycerophosphate|manganese glycerophosphate|iron glycerophosphate",
    "essential oil": "eucalyptus oil|peppermint oil|clove oil|cinnamon oil|cardamom oil|caraway oil|ginger oil|anise oil|dill oil|fennel oil|lemon oil|orange oil|lavender oil|tea tree oil",
    "alcohol": "alcohol",
    "ayurvedic drug": "ashwagandha|shatavari|brahmi|tulsi|triphala|guggul|arjuna|giloy|shilajit|neem|amla|punarnava|gokhru|safed musli|kutki|vasaka|bhringraj|haritaki|trikatu|herbal",
}
# The words for a group, when they are typed in place of a name. They find the orders about the group and never a product.
_GROUP_WORDS = [(g, _w(p)) for g, p in {
    "vitamin": r"(?:multi[\s-]?)?vitamins?|विटामिन", "analgesic": r"analgesics?|anti[\s-]?inflammator(?:y|ies)|nsaids?|pain[\s-]?killers?|दर्द[\s-]?(?:निवारक|नाशक)|antipyretics?", "sedative": r"sedatives?|tranquilli[sz]ers?|hypnotics?|anxiolytics?",
    "antihistamine": r"anti[\s-]?histamin(?:es?|ics?)", "cough suppressant": r"anti[\s-]?tussives?|cough\s+suppressants?", "antidiarrhoeal": r"anti[\s-]?diarrh?o?eals?", "electrolyte": r"electrolytes?",
    "h2 blocker": r"h[\s-]?2\s+(?:blockers?|(?:receptor\s+)?antagonists?)", "antacid": r"antacids?", "tb drug": r"anti[\s-]?(?:tb|tubercular)(?:\s+(?:drugs?|medicines?))?|tb\s+(?:drugs?|medicines?)",
    "worm medicine": r"anthelmintics?|de?worm(?:ing|er)s?(?:\s+medicines?)?|worm\s+medicines?", "laxative": r"laxatives?|purgatives?|cathartics?", "antispasmodic": r"anti[\s-]?spasmodics?", "enzyme": r"(?:digestive\s+)?enzymes?",
    "bronchodilator": r"broncho[\s-]?dilators?", "sulphonamide": r"sul(?:ph|f)onamides?|sul(?:ph|f)a\s+drugs?", "stimulant": r"(?:cns\s+|central\s+nervous\s+system\s+)?stimulants?",
    "glycerophosphate": r"glycero\s?phosphates?", "essential oil": r"essential\s+oils?", "ayurvedic drug": r"(?:ayurvedic|siddha|unani)(?:\s+(?:drugs?|medicines?))?|आयुर्वेदिक(?:\s+(?:दवा|दवाई|औषधि))?",
}.items()]
GROUP_NAMES = {g for g, _ in _GROUP_WORDS}
GROUPS = {k: set(v.split("|")) | ({k} & GROUP_NAMES) for k, v in (GROUPS | _MORE_GROUPS).items()}
GROUP_ORDERS = {                                # order -> pairs of groups it joins. "*": any other name. None: the group alone is enough
    "G.S.R. 578(E)|1983-07-23#2": [("vitamin", "analgesic"), ("vitamin", "sedative")],
    "G.S.R. 578(E)|1983-07-23#9": [("antihistamine", "antidiarrhoeal")],
    "G.S.R. 578(E)|1983-07-23#10": [("penicillin", "sulphonamide")],
    "G.S.R. 578(E)|1983-07-23#11": [("vitamin", "analgesic")],
    "G.S.R. 578(E)|1983-07-23#12": [("tetracycline", "ascorbic acid")],
    "G.S.R. 578(E)|1983-07-23#17": [("vitamin", "tb drug")],
    "G.S.R. 999(E)|1990-12-26#28": [("sedative", "analgesic")],
    "G.S.R. 999(E)|1990-12-26#30": [("h2 blocker", "antacid")],
    "G.S.R. 999(E)|1990-12-26#31": [("essential oil", "alcohol")],
    "G.S.R. 69(E)|1991-02-11#34": [("antihistamine", "antihistamine")],
    "G.S.R. 69(E)|1991-02-11#35": [("worm medicine", "laxative")],
    "G.S.R. 69(E)|1991-02-11#37": [("laxative", "enzyme"), ("antispasmodic", "enzyme")],
    "G.S.R. 731(E)|1994-09-30#51": [("antidiarrhoeal", "electrolyte")],
    "G.S.R. 633(E)|1995-09-13#56": [("ayurvedic drug", "*")],
    "G.S.R. 69(E)|1991-02-11#39": [("cough suppressant", "antihistamine")],
    "G.S.R. 69(E)|1991-02-11#40": [("cough suppressant", "bronchodilator"), ("antihistamine", "bronchodilator")],      # cough that comes with asthma
    "G.S.R. 69(E)|1991-02-11#41": [("glycerophosphate", None), ("stimulant", "vitamin")],
    "G.S.R. 290(E)|2008-04-16#36": [("bronchodilator", "cough suppressant"), ("bronchodilator", "antihistamine")],
}
GROUP_FORMS = {"G.S.R. 69(E)|1991-02-11#41": LIQUID + ("oral",)}          # "liquid oral tonic preparations"


def _in_class(entry, names, form=None):
    """Could a product with these ingredient names (a set) fall under this class order?"""
    if form and form not in GROUP_FORMS.get(entry["id"], (form,)):
        return False
    if entry["id"].endswith("#17") and names == {"isoniazid", "pyridoxine"}:
        return False                            # the order itself leaves this pair out
    for a, b in GROUP_ORDERS.get(entry["id"], ()):
        mine, rest = names & GROUPS[a], names - GROUPS[a]
        if mine and (b is None or (rest if b == "*" else any(x != y for x in mine for y in names & GROUPS[b]))):
            return True
        if len(names) == 1 and names <= {a, b} & GROUP_NAMES:              # only the word for the group was typed
            return True
    # an order about combinations says nothing about a product with one ingredient
    return bool(names & {i["name"] for i in entry["ingredients"]}) and (len(names) > 1 or "combination" not in entry["text"].lower())


# ---- the answer -----------------------------------------------------------------------------------------------------------------
_SAYS = {"prohibited": "is prohibited", "suspended": "is suspended", "restricted": "is restricted: it may be sold only on the conditions in the order",
         "allowed_again": "was stopped earlier; that order was later withdrawn or set aside", "stayed": "was stopped, and a court has put that order on hold",
         "unknown": "was stopped, and its position {day} is not settled"}
_LEFT_OUT = "is left out by the words of that order, and its position {day} is not settled"
# G.S.R. 191(E) stopped the making of astemizole and terfenadine on 5 March 2003, and their sale only on 1 April 2003. The registry gives one day for both.
_SALE_FROM = {"G.S.R. 191(E)|2003-03-05#74": "2003-04-01", "G.S.R. 191(E)|2003-03-05#75": "2003-04-01"}
_QUESTION = {"strength": "What strength is printed on the pack?", "form": "Which form is it: tablet, SR tablet, syrup, injection?",
             "age": "How old is the patient?", "species": "Is it for a person or for an animal?",
             "date": "Which year is the order from?", "name": "Please check the spelling, or type the ingredients printed on the pack (not the brand name)."}
_NOT_CLEARANCE = "This does not mean the product is cleared for use."
_NOT_NAMED = "What you entered is not named there, which is not a statement about your product."
_MISS = {"strength": "The conditions name only certain strengths, and the one you entered is not among them.",
         "form": "The conditions name another form than the one you entered.", "age": "The conditions name adults only."}
_PART = {"with enteric coated tablet": "one drug as an enteric coated tablet", "with enteric coated granules": "one drug as enteric coated granules"}


def _forms_said(want):
    return ", ".join(_PART.get(p, p) for p in (p.strip() for p in want.split(",")))


def limits_of(e):
    """What an order leaves out of its drug name, in words: "for animals, injection". A name alone would say too much. None when nothing is left out.
    Takes an entry of the registry or a match of check()."""
    said = e["text"].lower()
    forms = {p: all(w.rstrip("s") in said for w in re.findall(r"[a-z]{3,}", p) if w != "with") for p in (e["form"] or "").split(", ") if p}      # part -> is it in the drug name?
    kinds = {p for p in forms if p != "kit" and " release" not in p and not p.startswith("with ")}
    if any(forms[p] for p in kinds):            # "syrup, suspension, oral liquid" are other words for one thing: one of them is enough
        forms |= dict.fromkeys(kinds, True)
    parts = ["for food producing animals" if e.get("animals") == "food" and "food" not in said else "for animals" if e["species"] == "animal" and "animal" not in said else "",
             f"for children below {e['age_below']} years" if e["age_below"] and e["action"] != "restrict" and "children" not in said else "", _forms_said(", ".join(p for p, there in forms.items() if not there)),
             "import only" if e.get("import_only") or (e["condition_text"] or "").startswith("Import only") else ""]
    return ", ".join(filter(None, parts)) or None


def _says(m, on_date):
    said = "may not be imported" if m["import_only"] and m["status"] == "prohibited" else _LEFT_OUT if m["left_out"] else _SAYS[m["status"]]
    return said.replace("{day}", f"on {on_date}" if on_date else "today")


def _scoped(m):
    """The words of the order with what they leave out: "Colistin and its formulations, for food producing animals"."""
    limits = [p for p in (limits_of(m) or "").split(", ") if p and p != "import only"]            # _says() names the import
    return ", ".join([m["text"].rstrip(".") if limits else m["text"], *limits])


def made_on(step):
    """The date of the order behind a step of a chain. A step stands on the day the order took force; when the order is older, the step says ", printed on 2001-03-12"."""
    printed = re.search(r"printed on ([0-9]{4}-[0-9]{2}-[0-9]{2})", step["what"])
    return printed[1] if printed else step["date"]


def starts_on(entry):
    """The day on which the entry's own order took force. G.S.R. 603(E) of 24 August 2001 starts on 1 September 2002."""
    return next((s["date"] for s in entry["chain"] if s["no"] == entry["no"] and made_on(s) == entry["date"]), entry["date"])


def order_then(entry, on_date=None):
    """(number, date) of the order that carried this entry on that day. Before S.O. 4471(E) of 2018 it was S.O. 806(E) of 2016.
    Every answer about a past day takes the number and the date from here: check(), search.py and messages.py. The twin is orderThen() in app/engine.js."""
    if on_date and on_date < starts_on(entry):                             # an order that was made before the day and starts after it does not carry the entry yet
        for s in reversed(entry["chain"]):
            if s["date"] <= on_date and str(s["no"]).startswith(("S.O.", "G.S.R.")) and s["what"].startswith(("Prohibited", "Suspended", "Restricted", "Not settled")):
                return s["no"], made_on(s)
    return entry["no"], entry["date"]


def _named(m, by_id, on_date):
    """The words of the order, then its number and date: "Colistin and its formulations, for food producing animals (S.O. 2607(E), 2019-07-19)"."""
    return "{} ({}, {})".format(_scoped(m), *order_then(by_id[m["id"]], on_date))


def _stop(text):
    """The conditions as printed, closed with a full stop so that our next sentence does not run into them."""
    return text and (text if text.endswith(".") else text + ".")


def _joined(words):
    return " and ".join(filter(None, [", ".join(words[:-1]), words[-1]]))


def _otherwise(matches, by_id, on_date):
    """What the orders that do not fit name instead: "S.O. 4471(E) names it only in other strengths". Orders about the whole product only."""
    ways = {}
    for m in matches:
        if m["applies"] != "no" or m["status"] not in ACTIVE:
            continue
        words = {"strength": "in other strengths", "form": f"as {_forms_said(m['form'])}" if m["form"] else "", "age": f"for patients below {m['age_below']} years",
                 "species": "for food producing animals" if m["animals"] == "food" else "for animals" if m["species"] == "animal" else "for people"}
        no, _ = order_then(by_id[m["id"]], on_date)
        numbers = ways.setdefault(_joined([words[k] for k in m["why_not"]]), [])
        if no not in numbers:
            numbers.append(no)
    said = [f"{_joined(numbers)} {'name' if len(numbers) > 1 else 'names'} it only {way}." for way, numbers in ways.items()]
    return " ".join([*said, _NOT_NAMED]) if said else ""


def _question(kind, q, matches):
    """The next question. Once the plain form is known, it names the kind that the order prints."""
    if kind == "species" and q["species"] == "animal":
        return "Is it an animal that gives food, such as milk, eggs or meat (cattle, buffalo, goats, pigs, poultry, fish)?"
    if kind == "form" and (q["form"] or q["release"]):
        named = list(dict.fromkeys(_forms_said(m["form"]) for m in matches if "form" in m["ask"] and m["form"]))
        if named:
            return f"The order names this form: {'; '.join(named)}. Is that what the pack says?"
    return _QUESTION[kind]


_CHILDREN = re.compile(r"\b(?:child(?:ren)?|infants?|pa?ediatric)\b", re.I | re.ASCII)


def for_children(entry, age=None):
    """Does the order speak of children, by an age limit or by the word itself? The question page and the poster both ask here (forChildren() in app/engine.js).
    `age`: only the orders about a child of that age. An order that says "for pediatric use" gives no age, so it always counts."""
    if entry["age_below"] is not None:
        return age is None or age < entry["age_below"]
    return bool(_CHILDREN.search(f"{entry['text']} {entry['condition_text'] or ''}"))


def _came_later(query, registry, on_date, by_id):
    """For a past day on which no order in force was found: the first order that started after it and may cover the product today. {no, date} or None.
    "No ban found in the orders we have read" would be wrong when one of them came a day later. `date` is the date of the order; `starts` is added when it
    took force on another day, or was in force again from that day. Of two orders of one day, the one on making and selling is named and not the one on import."""
    if not on_date or on_date >= registry["covers_until"]:
        return None
    steps = []
    for m in check(query, registry)["matches"]:
        if m["applies"] != "no" and entry_status(by_id[m["id"]], on_date)[0] not in ACTIVE:
            e = by_id[m["id"]]
            s = next((s for s in e["chain"] if s["date"] > on_date and s["what"].startswith(("Prohibited", "Suspended", "Restricted", "Ban restored"))), None)
            if s:                                # a court restores a ban without a number of its own: then it is the order of the entry
                no, made = (e["no"], e["date"]) if s["what"].startswith("Ban restored") or not s["no"] else (s["no"], made_on(s))
                steps.append((s["date"], "import only" in s["what"], no, made))
    first = min(steps, default=None)
    return first and {"no": first[2], "date": first[3]} | ({"starts": first[0]} if first[0] != first[3] else {})


def _later(after):
    """The order that came later, in a sentence. The day on which it starts is never given as its date."""
    if not after:
        return ""
    return (f"An order that started later may cover it: {after['no']} of {after['date']}, in force from {after['starts']}." if after.get("starts")
            else f"An order that came later may cover it: {after['no']} of {after['date']}.")


def _answer(result, message, registry, q, **more):
    base = {"result": result, "status": None, "since": None, "message": message, "ask": [], "questions": [], "matches": [], "similar": [],
            "unknown_names": [], "suggestions": {}, "ingredients": [{"name": i["name"], "strength": i["strength"]} for i in q["ingredients"]],
            "mentions": 0, "came_later": None, "covers_until": registry["covers_until"], "orders_read": registry["sources_count"]}
    base.update(more)
    base["questions"] = [_question(a, q, base["matches"]) for a in base["ask"]]
    return base


def _match(entry, applies, ask, on_date, why_not=(), decide=None, misses=(), via=None):
    """The conditions printed on a phone are those of the present order, so a past day with another status shows none."""
    status, since = entry_status(entry, on_date)
    condition = entry["condition_text"] if status == entry["status"] else None
    last = next((s["what"] for s in reversed(entry["chain"]) if not on_date or s["date"] <= on_date), "")
    return {"id": entry["id"], "text": entry["text"], "action": entry["action"], "applies": applies, "ask": ask, "why_not": list(why_not),
            "decide": "group" if applies == "class" and not decide else decide, "misses": list(misses) if status == entry["status"] else [], "status": status, "since": since,
            "strengths": [i["strength"] for i in entry["ingredients"]], "form": entry["form"], "age_below": entry["age_below"],
            "species": entry["species"], "animals": entry.get("animals"), "condition_text": condition,
            "import_only": (entry["condition_text"] or "").startswith("Import only"), "open_questions": entry["open_questions"],
            "left_out": status == "unknown" and "leaves out" in last,             # G.S.R. 578(E) stops chloramphenicol with other drugs, except with streptomycin
            "sale_from": _SALE_FROM.get(entry["id"]) if status and on_date and on_date < _SALE_FROM.get(entry["id"], "") else None,
            "via": via and {k: via[k] for k in ("no", "date", "what")},
            "later": [{k: c[k] for k in ("no", "date", "what")} for c in entry["chain"] if via and c["date"] > via["date"] and not (on_date and c["date"] > on_date)]}


def _tier(m):
    """Which order is named first. An outright stop, even one that still needs an answer, comes before a restriction.
    An order about animals waits behind the others until we know that the patient is an animal."""
    if m["applies"] == "class":
        return 5
    if m["applies"] == "no":
        return 9
    asks = m["applies"] == "depends"
    if asks and "species" in m["ask"]:
        return 6
    if m["status"] in ACTIVE:
        return (2 if m["status"] == "restricted" else 0) + asks
    return 4 + 2 * asks if m["status"] in ("unknown", "stayed") else 7 + asks


def _numbered(no, number):
    """Does this printed number, "S.O. 815(E)", carry the series and the number that were asked for?"""
    found = re.search(r"\d+", no or "")
    return bool(found) and (re.sub(r"[^A-Z]", "", no.split("(")[0]), int(found[0])) == number


def numbered_in(entry, number, year=None):
    """None, or the step of the chain that carries this order number. {} when it is the entry's own number.
    An order that was quashed, replaced, changed or withdrawn later lives on only in the chain of the entry it became."""
    if _numbered(entry["no"], number) and (not year or entry["date"].startswith(year)):
        return {}
    return next((c for c in entry["chain"] if _numbered(c["no"], number) and (not year or made_on(c).startswith(year))), None)


def _by_number(q, registry, on_date):
    series, n = q["number"]
    hits = [(e, via) for e in registry["entries"] if (via := numbered_in(e, q["number"], q["year"])) is not None]
    matches = [_match(e, "yes", [], on_date, via=via or None) for e, via in hits]
    days = sorted({made_on(via) if via else e["date"] for e, via in hits})
    printed = f"{'.'.join(series)}. {n}(E)"
    if not hits:
        other = sorted({made_on(via) if via else e["date"] for e in registry["entries"] if q["year"] and (via := numbered_in(e, q["number"])) is not None})
        said = f"{printed}{' of ' + q['year'] if q['year'] else ''} is not among the {registry['sources_count']} orders we have read, up to {registry['covers_until']}."
        return _answer("NOT_FOUND", said + (f" There is another order with this number, of {' and '.join(other)}." if other else ""), registry, q)
    if len(days) > 1:
        return _answer("NEED_MORE", f"{printed} was used {len(days)} times, on {' and '.join(days)}. They are different orders.", registry, q, ask=["date"], matches=matches)
    early = f"{printed} of {days[0]} had not been made yet on {on_date}." if on_date and on_date < days[0] else ""
    if len(hits) > 1:
        states = {m["status"] for m in matches}
        if not early and states == {None}:
            early = f"{printed} of {days[0]} had not started yet on {on_date}."
        return _answer("MATCH", early or f"{printed} of {days[0]} covers {len(hits)} entries. Read the one for your product.", registry, q,
                       matches=matches, status=matches[0]["status"] if len(states) == 1 else None)
    (e, via), m = hits[0], matches[0]
    if not early and on_date and on_date < (via["date"] if via else starts_on(e)):
        early = f"{printed} of {days[0]} had not started yet on {on_date}."
    more = dict(matches=matches, status=m["status"], since=m["since"])
    said = _scoped(m)
    stands = f"{said}{'' if said == m['text'] else ','} {_says(m, on_date)}" if m["status"] else f"{e['no']} of {e['date']} had not started yet on {on_date}"
    if early:                                   # the number is of a later day; an older order may have stood for the same product
        old, made = order_then(e, on_date)
        return _answer("MATCH", early + (f" Before it came {old} of {made}. On {on_date}: {stands}, since {m['since']}." if m["status"] else ""), registry, q, **more)
    if not via:
        return _answer("MATCH", " ".join(filter(None, [f"{e['no']} of {e['date']}: {stands}." if m["status"] else f"{stands}.", _stop(m["condition_text"])])), registry, q, **more)
    then = f" After that: {'; '.join(c['date'] + ', ' + c['what'] for c in m['later'])}." if m["later"] else ""
    since = f", since {m['since']}" if m["status"] else ""
    return _answer("MATCH", " ".join(filter(None, [f"{printed} of {days[0]}: {re.sub(', printed on [0-9-]+$', '', via['what'])}.{then} Where it stands {'on ' + on_date if on_date else 'today'}: {stands}{since}.", _stop(m["condition_text"])])),
                   registry, q, **more)


def check(query, registry, on_date=None, suggest=None):
    """suggest(name): close names for a name we do not know, when the caller has a quicker way or a limit (rokpatra/bulk.py). It must follow _suggest()."""
    entries, known = registry["entries"], _known(registry)
    q = read_names(query, registry, known)
    if q["number"]:
        return _by_number(q, registry, on_date)
    ings = q["ingredients"]
    unknown = [i for i in ings if i["name"] not in known]
    if not ings or unknown:
        names = [i["typed"] for i in unknown]
        near = {i["typed"]: suggest(i["name"]) if suggest else _suggest(i["name"], registry, known) for i in unknown}
        text = "We do not know the name " + ", ".join(f"'{n}'" for n in names) + "." if names else "Type the ingredients printed on the pack."
        hint = "; ".join(f"'{n}': did you mean {' or '.join(s)}?" for n, s in near.items() if s)
        return _answer("NEED_MORE", " ".join(x for x in (text, hint) if x), registry, q, ask=["name"], unknown_names=names, suggestions=near)

    matches, classes = [], []
    names, by_id = {i["name"] for i in ings}, {e["id"]: e for e in entries}
    for e in entries:
        status = entry_status(e, on_date)[0]
        if status is None:
            continue
        if e["match"] == "class":
            if _in_class(e, names, q["form"]):
                classes.append(_match(e, "class", [], on_date))
            continue
        paired = _pairs(e, ings)
        if paired is None:
            if len(names) == 1 and TEST_KINDS.get(ings[0]["name"]) in {i["name"] for i in e["ingredients"]}:       # a test, and the pack does not say of which kind
                classes.append(_match(e, "class", [], on_date, decide="kind"))
            continue
        pairs, rest = paired
        if (e["match"] == "exact" and rest and not {i["name"] for i in rest} <= _flavours(e)) or (e["match"] == "contains_with_other" and not rest):
            continue
        applies, ask, why_not, decide = _applies(e, pairs, q, status, on_date)
        matches.append(_match(e, applies, ask, on_date, why_not, decide, _misses(e, pairs, q) if applies == "yes" and status == "restricted" else ()))

    classes = [c for c in classes if not (c["species"] == "animal" and q["species"] == "human") and not (c["species"] == "human" and q["species"] == "animal")]
    kit = q["form"] == "kit"                    # for a kit, the order that names a kit comes first
    allm = sorted(matches + classes, key=lambda m: (_tier(m), m["import_only"], kit and m["form"] != "kit", [-int(x) for x in m["since"].split("-")], m["id"]))
    groups = [i["typed"] for i in ings if i["name"] in GROUP_NAMES]
    if groups:                                  # "antihistamine" stands for many drugs, so an order about one of them would be missed
        named = "'" + "' and '".join(groups) + ("' is the name of a group, not of a drug." if len(groups) == 1 else "' are names of groups, not of drugs.") + " Type each name printed on the pack."
        allm.sort(key=lambda m: m["applies"] != "class")
        first = f"{'Orders cover whole groups' if allm[0]['applies'] == 'class' else 'An order names a part of it'}: {_named(allm[0], by_id, on_date)}. " if allm else ""
        return _answer("NEED_MORE", first + named, registry, q, ask=[] if allm else ["name"], unknown_names=[] if allm else groups, suggestions={} if allm else {g: [] for g in groups},
                       matches=allm, status=allm[0]["status"] if allm else None, since=allm[0]["since"] if allm else None)
    if q["kit"] and not (allm and allm[0]["applies"] in ("yes", "depends") and allm[0]["status"] in STOPPED) and not kit_of([i["name"] for i in ings], entries):
        text = query if isinstance(query, str) else query.get("text") or ""
        if packs_in_kit(order_words(text), lambda p: parse_query(p, registry["aliases"])["ingredients"]):
            pack = f"kit of {ings[0]['typed']}"
            return _answer("NEED_MORE", f"We do not know the name '{pack}'. Type the ingredients of one pack at a time.", registry, q, ask=["name"], unknown_names=[pack], suggestions={pack: []})
    near = _similar(ings, entries, on_date)
    after = _came_later(query, registry, on_date, by_id) if not allm or allm[0]["applies"] in ("no", "class") or allm[0]["status"] not in ACTIVE else None
    # A close product that is stopped is always shown next to a weaker hit. It is the answer when the only orders found are about
    # part of the product and do not fit (say, an animal order for one ingredient).
    whole = any(len(m["strengths"]) == len(ings) for m in allm)
    if allm and (allm[0]["applies"] != "no" or whole or not near):
        top = allm[0]
        first = _named(top, by_id, on_date)
        more = dict(matches=allm, status=top["status"], since=top["since"], similar=near, came_later=after)
        if top["applies"] == "yes":
            stopped = top["status"] in ("prohibited", "suspended")
            sale = f"On that day only making was stopped; sale and distribution stopped on {top['sale_from']}." if top["sale_from"] else ""
            said = [f"{first} {_says(top, on_date)}, since {top['since']}.", sale, *(_MISS[k] for k in top["misses"]), _stop(top["condition_text"]), "" if stopped else _otherwise(allm, by_id, on_date), _later(after), "" if stopped else _NOT_CLEARANCE]
            return _answer("MATCH", " ".join(filter(None, said)), registry, q, **more)
        if top["applies"] == "class":
            covers = {"use": "An order covers this drug for some uses only, or leaves some uses out", "form": "An order covers this product in one kind of form only", "kind": "An order covers one kind of this test only"}.get(
                top["decide"], "An order stops import only" if top["import_only"] else "An order covers a whole class of drugs")
            whether = "belongs to it" if top["decide"] == "group" and not top["import_only"] else "is covered"
            return _answer("NEED_MORE", " ".join(filter(None, [f"{covers}: {first}.", _stop(top["condition_text"]) if top["decide"] in ("use", "kind") else "", f"A pharmacist has to decide whether this product {whether}.", _later(after)])),
                           registry, q, **more)
        if top["applies"] == "depends":
            ask = [a for a in ASK_ORDER if any(a in m["ask"] for m in allm if m["applies"] == "depends")]
            return _answer("CONDITIONAL", " ".join(filter(None, [f"An order exists, and whether it applies depends on what is on the pack or who takes it: {first} {_says(top, on_date)}.", _later(after)])),
                           registry, q, ask=ask, **more)
        return _answer("CONDITIONAL", " ".join(filter(None, ["Orders exist for this drug, but their conditions do not fit what you entered.", _otherwise(allm, by_id, on_date), _later(after), _NOT_CLEARANCE])), registry, q, **more)

    none = f"No ban found in the {registry['sources_count']} orders we have read, up to {registry['covers_until']}."
    if after:
        none = f"No ban in force on {on_date} found in the {registry['sources_count']} orders we have read. {_later(after)}"
    if near:
        d = near[0]["difference"]
        how = {"swapped": f"yours has {d['yours']} where the order has {d['order']}", "added": f"yours also has {d['yours']}",
               "missing": f"the order also has {d['order']}"}[d["kind"]]
        return _answer("SIMILAR", f"{none} But a very close product is under an order: {near[0]['text']} ({how}). Ask a pharmacist.", registry, q, similar=near, matches=allm, came_later=after)
    # Orders that stop this name only together with others: an exact combination, "with any other drug", or a class of combinations.
    seen = sum(1 for e in entries if (e["match"] in ("exact", "contains_with_other") or e["match"] == "class" and "combination" in e["text"].lower())
               and entry_status(e, on_date)[0] in STOPPED and names <= {i["name"] for i in e["ingredients"]})
    extra = f" The same name is part of {seen} stopped combination{'s' if seen > 1 else ''}, so enter every ingredient on the pack." if seen else ""
    return _answer("NOT_FOUND", f"{none}{extra} {_NOT_CLEARANCE}", registry, q, mentions=seen, came_later=after)
