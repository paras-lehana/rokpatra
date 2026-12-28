"""Answer a question from the orders, by rules. No language model: a medicine goes to check(), a list comes from the registry, and
everything else is the exact words of an order or no answer.

ask(question, registry, passages, on=None, lang=None) -> {kind, text, rows, quotes, covers_until, total, key, check, on}

kind
  check    a medicine or an order number was looked up; `check` holds the whole answer of lookup.check()
  list     orders that fit the conditions in the question
  changes  what happened in a period; each row also has `when` and `what`
  quote    the words of an order; or, with key "word", our fixed line on what a word means
  none     the orders do not answer it (key "nothing"; "illness" when only an illness is named), or it is a question for a doctor or pharmacist (key "advice")

`rows` holds at most LIMIT entries, `total` says how many there are. `on` is the day the answer is for; without it, today's position.
`passages` is work/ask/passages.json (scripts/build_passages.py) or None. work/lib/ask.js mirrors this file; both must pass
data/ask_cases.json.
"""
import math
import re
import unicodedata
from datetime import date, timedelta

from .drugs import canonical, clean, unit_name
from .lookup import (ACTIVE, GROUP_NAMES, _ANY_ROUTE, _DOSE_PACK, _GROUP_WORDS, _KIT_SAID, _NO_KIT, _NUMBER as _ORDER_NO, _PACK, _SIGN, _UNITS, _forms_said, _known, by_mouth, check, distance, entry_status, for_children, limits, limits_of, made_on, numbered_in, order_then, order_words, packs_in_kit, packs_of, parse_query, patients,
                     names_vitamin, read_age, respelt, whole)
from .spoken import find_names

LIMIT = 100                                 # rows in one answer
LONGEST = 300                               # letters in one question
STRONG = 0.6                                # share of the question's weight a passage must hold before it is quoted
QUOTES = 3

_B, _E = r"(?<![\w\u0900-\u097F])", r"(?![\w\u0900-\u097F])"
_N = r"[^\w\u0900-\u097F]*"                # anything that is not a word, in both scripts
_RX = re.I | re.A                           # \w, \d, \s and \b mean the same here as in work/lib/ask.js


def _w(words):
    return re.compile(_B + "(?:" + words + ")" + _E, _RX)


# ---- words of a question -----------------------------------------------------------------------------------------------------
# Hindi written with English letters, and Hindi words lookup.py does not know, turned into words it does know.
PLAIN = [(_w(a), b) for a, b in (
    (r"maveshi\w*|ga+y|gai|bhains\w*|bakri\w*|murgi\w*|मवेशी|मवेशियों|मुर्गियों|भैंसों|गायों|cattles|livestocks", "cattle"), (r"kutt[aeo]\w*|billi\w*|कुत्तों|बिल्लियों", "dog"), (r"pashu\w*|jaa?nwar\w*|पशुओ|जानवरों", "animal"),
    (r"ba+(?:c+h+)+[aeio]n?|shishu\w*|बच्चो", "child"), (r"goli|goliya+n?|tikiya|गोलियों", "tablet"), (r"sui|injekshan", "injection"),
    (r"sa+l|varsh|बरस", "years"), (r"mahi?ne|ma+h|महीनों", "months"), (r"insa+n\w*|manushya\w*|इंसानों|मनुष्यों|लोगों|मां|माता|आदमी|औरत|admi|aadmi|aurat", "human"),
    (r"vayask|बड़ो", "adult"), (r"mi+li ?gra+m", "mg"))]
ROMAN_HINDI = _w("kya|hai|hain|kyu|kyun|kyon|kyo|liye|kaun|kaunsi|kaunse|konsi|konse|kitni|kitne|kitna|matlab|dikhao|batao|dawa|dawai|dawaiya+n?|goli|goliya+n?|pashu\\w*|"
                 "ja+nwar\\w*|ba+(?:c+h+)+[aeio]n?|adalat|sakte|sakta|sakti|nahi|nahin|mein|naya|naye|nayi|badla|pichhle|pichle|khurak|wala|wali|wale|aadesh|adesh|bech|gaay|gai")

ADVICE = _w(
    r"(?<!fixed )(?<!fixed-)(?<!fix )(?<!the no )dos(?:e|es|ing|age|ages)(?! forms?|\W*as directed)|over ?dose|side[\s-]?effects?|adverse \w+|"
    r"how (?:much|many)(?: \S+){0,3} (?:should|can|may|to|do|must|shall) (?:i|we|he|she|you|my|be|take|give|the|a)|how (?:often|long)|how many times|"
    r"instead(?: of)?|substitutes?|alternatives?|replace(?:ment|ments|d)?|in place of|switch to|which is better|better than|"
    r"what (?:should|can|do|could|must) (?:i|we|he|she|my \w+) (?:take|give|use|eat|do)|what to (?:take|give|use|do)|"
    r"which (?:medicine|tablet|drug|syrup|pill) (?:should|can|do) (?:i|we)|(?:good|useful|works?) for|cures?|best (?:medicine|tablet|drug|syrup|pill|treatment)|"
    r"should (?:i|we|he|she|my \w+) (?:stop|take|continue|keep|start|give|worry)|(?:stop|continue|keep|start) (?:taking|giving|using)|"
    r"(?:took|swallowed|ate) (?:it|one|two|this|a|my)|(?:is|are) it ok(?! to (?:sell|stock|keep|buy))|(?:have|has|had) (?:already )?taken|"
    r"(?<!नियत )(?<!निश्चित )खुराक|डोज|ओवरडोज|कितनी (?:मात्रा|गोली|गोलियां|बार|दवा|लेनी|देनी|खानी|खाऊं|दूं)|कितना (?:लेना|देना|खाना|लूं|दूं)|कितने (?:बार|दिन)|साइड ?इफेक्ट[\u0900-\u097F]*|"
    r"दुष्प्रभाव|दुष्परिणाम|नुकसान|(?:की|इसकी|उसकी) जगह|के बदले|बदले में|विकल्प|दूसरी दवा|क्या (?:लूं|लू|खाऊं|खाएं|दूं|दू|लेना चाहिए|देना चाहिए|खाना चाहिए)|"
    r"कौन सी दवा (?:लूं|लें|दूं|दें|खाऊं|अच्छी)|(?:लेना|खाना|देना) बंद|बंद कर (?:दूं|दें|दू)|"
    r"khura+k|doz|kitni (?:matra|goli|goliya+n?|baar|bar|dawa|dawai|leni|deni|khani|khau|lu|du)|kitna (?:lena|dena|khana|lu|du|mg)|kitne (?:mg|baar|bar|din)|nuksa+n|"
    r"ki jagah|ke badle|badle me(?:in)?|dusri dawa\w*|doosri dawa\w*|kya (?:lu|loon|lun|khau|khaun|khaye|du|doon|dun|lena chahiye|dena chahiye|khana chahiye)|"
    r"kaun ?si dawa\w* (?:lu|loon|le|khau|achhi|achi)|(?:lena|khana|dena) band|band kar (?:du|doon|dun|de)")
# Someone may have taken too much, or the wrong thing. "To be swallowed whole" on a pack is no such line.
_TOOK, _PIECES = r"(?:took|ate|eaten|drank|drunk|consumed|gulped|finished|have taken|has taken|had taken)", r"(?:tablets?|tabs?|pills?|capsules?|caps?|goli(?:ya+n?)?)"
_MANY = r"(?:[4-9]|[1-9][0-9]{1,2}|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|fifty|hundred|several|many|lots of|a lot of)"
_HI_TOOK = r"(?:खा|पी|निगल|गटक)\s?(?:ली|लीं|लिया|लिए|लिये|गया|गई|गयी|गए|गये|डाली|डालीं|डाला|चुका|चुकी)"
SWALLOWED = _w(r"(?<!be )swallowed(?! (?:whole|with))|poison(?:ed|ing)?|over ?dos(?:e|es|ed|ing|age)|accidental(?:ly)? (?:\S+ ){0,3}(?:ingest\w*|intake|took|taken|ate|eaten|drank|drunk|swallow\w*|gave|given|consum\w*)|"
               r"(?:took|taken|ate|eaten|drank|drunk|given|gave|consumed)\b.{0,60}\b(?:by mistake|accidentally)|" + _TOOK + r"\b.{0,30}\b(?:too (?:many|much)|(?:the |a )?(?:whole|full|entire)|all (?:the|my|his|her|our|of))\b.{0,60}|"
               + _TOOK + r" (?:(?:about|almost|nearly|around|over|more than|at least) )?" + _MANY + r"(?! ?(?:mgs?|mcg|gm?|ml|iu|%|days?|weeks?|months?|years?)\b) (?:\S+ ){0,4}" + _PIECES + "|"
               r"galti se|(?:zya+da|jya+da|pu+ri|poori|pu+ra|poora|sa+ri|bahut|[1-9][0-9]? (?:\S+ ){0,2}goli(?:ya+n?)?)\b.{0,40}\b(?:kha|pi|pee|nigal) ?(?:li|lee|liya|liye|lin|leen|gaya|gayi|gaye|dali|daali)|"
               r"गलती से|निगल[\u0900-\u097F]*|(?:पूरी|पूरा|पूरे|सारी|सारा|सारे|ज्यादा|अधिक|(?:[4-9]|[1-9][0-9]{1,2}|चार|पांच|छह|सात|आठ|नौ|दस|बीस|कई) (?:\S+ ){0,2}(?:गोली|गोलियां|टैबलेट|कैप्सूल))(?![\u0900-\u097F]).{0,40} " + _HI_TOOK)
FOR_USE = _w(r"(?:for|against) (?:a |my |the |mild |bad |high )*(?:fever|cold|cough|pain|headache|diabetes|sugar|bp|blood pressure|infection|allergy|acidity|gas|diarrh?oea|vomiting|rash|flu|cancer|tb|asthma|malaria|covid|dengue)|"
             r"(?:बुखार|खांसी|सर्दी|दर्द|सिरदर्द|शुगर|गैस|दस्त|उल्टी) के लिए|(?:bukhar|khansi|sardi|dard|sardard) ke liye")
BODY = _w(r"pregnan\w+|breast ?feed\w*|with (?:alcohol|milk|food)|alcohol with|drink\w*|शराब (?:के साथ|पी)|(?:sharab|daru) (?:ke sath|pi)|interactions?|empty stomach|(?:before|after) food|(?:medicine|tablet|syrup|pill|treatment|remedy|cure|good|treat) (?:for|against) "
          r"(?:a |my |the |mild |bad |high )*(?:fever|cold|cough|pain|headache|diabetes|sugar|bp|blood pressure|infection|allergy|acidity|gas|diarrh?oea|vomiting|rash|flu|cancer|tb|asthma|malaria|covid|dengue)|"
          r"गर्भवती|गर्भावस्था|(?:बुखार|खांसी|सर्दी|दर्द|सिरदर्द|शुगर|गैस|दस्त|उल्टी) (?:की|के लिए|में)|इलाज|ilaj|garbhvati|pregnant|(?:bukhar|khansi|sardi|dard|sardard) (?:ki|ke liye|me|mein)")
PRINTS = _w(r"warnings?|label\w*|retail\w*|imports?|exports?|penalt(?:y|ies)|punishment|advertis\w+|चेतावनी|लेबल|आयात|निर्यात|सजा|जुर्माना|विज्ञापन")        # what an order may say about its medicine
BANNED = _w(r"ban(?:ned|s|ning)?|prohibit(?:ed|s|ions?)?|stopp?(?:ed|s)?|illegal|legal|barred|blocked|restrict(?:ed|ions?)|suspend(?:ed)?|रोक|रोकी|रोके|बैन|प्रतिबंध|प्रतिबंधित|बंद|"
            r"band|bain|pratiban\w+|rok|roki|roke")
NOT_OK = _w(r"(?:not|isn't|aren't) (?:safe|allowed|permitted|ok)|unsafe")
WHY = _w(r"why|reasons?|grounds?|because|kyu|kyun|kyon|kyo|ka+ran|waja?h|vaja?h|क्यों|क्यूं|कारण|वजह")
MEANS = _w(r"mean(?:s|t|ing)?|defin(?:e|ed|ition)|explain|stands? for|full form|matlab|arth|मतलब|अर्थ|परिभाषा")
IS_WHAT = re.compile("^" + _N + r"(?:what\s+(?:is|are)\s+(?:an?\s+|the\s+)?(.+?)|(.+?)\s+(?:kya\s+(?:hai|hota\s+hai|hoti\s+hai|hain)|क्या\s+(?:है|होता\s+है|होती\s+है|हैं)))" + _N + "$", _RX)
NOT_STOPPED = _w(r"(?<!not )(?<!not be )(?:safe(?:ly)?|allowed(?! again)|legal(?:ly)?|permitted)|(?:not|isn't|aren't) (?:banned|prohibited|stopped|restricted|suspended)|सुरक्षित|(?:बैन|बंद|प्रतिबंधित|रोक) नहीं|(?:ban|bain|band|banned|rok|pratibandhit) (?:nahi|nahin)")
PRICE = _w(r"prices?|cost|mrp|manufacturer of|who makes|where (?:can|do) (?:i|we) (?:buy|get)|da+m|ki+mat|ke+mat|कीमत|दाम|मूल्य")
OLDEST = _w(r"first|oldest|earliest|sabse purana?i?|pe?hl[aei]|सबसे पुरान[\u0900-\u097F]|पहला|पहली")
ORDERS = _w(r"orders?|notifications?|a+desh|आदेश|आदेशों")
CHANGED = _w(r"chang(?:e|es|ed)|happen(?:ed|s)?|haal|new|newest|latest|recent(?:ly)?|updates?|updated|naya|naye|nayi|nai|badla|badli|badlav|taza|ta+za|नया|नए|नये|नई|ताजा|हाल|बदला|बदली|बदलाव")
LISTS = _w(r"anything|kya|क्या|who|kis|kisne|kin|किस|किसने|किन|where|which|what|what's|whats|list|show|all|every|how many|names?|orders|notifications|medicines|drugs|combinations|kaun|kaun ?s[iae]|kons[iae]|kitn[ie]|sabhi|sab|suchi|"
           r"dikhao|dikhaiye|batao|bataiye|aadesh|adesh|dawa|dawai|dawaiya+n?|dawao|कौन|कौनसी|कौनसे|कितनी|कितने|सभी|सब|सूची|लिस्ट|दिखाओ|दिखाएं|दिखाइए|बताओ|बताएं|बताइए|आदेश|आदेशों|दवा|दवाएं|दवाइयां|दवाइयों|दवाओं")
LISTS_NAME = _w(r"orders|notifications|list|all|every|combinations?|mixtures?|how many|when|which|history|kab|kab se|suchi|kaun ?s[iae]|kons[iae]|kitn[ie]|aadesh|adesh|कब|सूची|लिस्ट|सभी|कौन|कितने|कितनी|आदेश|आदेशों|मेल")
ONE_MIX = _w("combination|mixture")                                        # "combination of A and B" is one product, "combinations of A" are many
ILL = _w(r"cough|cold|flu|fever|pain|pain ?killers?|khaa?nsi|sardi|[zj]ukaa?m|bukhaa?r|dard|खांसी|खाँसी|सर्दी|ज़ुकाम|ज़ुकाम|जुकाम|बुखार|बुख़ार|दर्द")                            # what a family writes when it does not know the name of the medicine
MAY = _w(r"can|may|could|sell|sold|buy|take|give|legal|allowed|sakt[aei]|bech\w*|सकते|सकता|सकती|बेच|बेचना|बेचें|ले|दे|दें")
SAYS = _w(r"says?|said|text|read|quote|words?|written|printed|content|kya likha|likha|क्या लिखा|लिखा|शब्द|पाठ")
COURT = _w(r"courts?|high court|supreme court|judges?|judge?ments?|quash(?:ed)?|set(?:ting)? aside|struck down|stay(?:ed)?|ada+lat\w*|kort|nyayalay|अदालत|अदालतों|कोर्ट|कोर्टों|न्यायालय|हाईकोर्ट")
STAYED = _w(r"stay(?:ed)?|on hold|sthagit|स्थगित|स्टे|(?:अदालत|अदालतों|कोर्ट|न्यायालय) ने (?:\S+ ){0,3}रोक (?:लगाई|लगायी|लगा दी)")
UPHELD = _w(r"restored?|upheld|br(?:ing|ought) back|bahal|बहाल|(?:वापस|फिर(?: से)?|दोबारा) लागू")
LIFTED = _w(r"lift(?:ed|s)?|withdr(?:ew|awn|aw)|revoke[ds]?|rescind(?:ed|s)?|reversed|reversals?|cancell?ed|wa+pas|va+pas|hata|hati|hatai|hatayi|वापस|हटी|हटा|हटाई|हटाया")
SUSPENDED = _w(r"suspend(?:ed)?|suspensions? of|suspension|nilambit|निलंबित|निलंबन")
RESTRICTED = _w(r"restrict(?:ed|ions?)|conditions?|conditional|warnings?|shart\w*|शर्त|शर्तों|चेतावनी")
BENCHES = [("Supreme Court", _w(r"supreme(?: court)?|सुप्रीम|उच्चतम|सर्वोच्च")), ("Delhi High Court", _w("delhi|dilli|दिल्ली")),
           ("Karnataka High Court", _w("karnataka|कर्नाटक")), ("Madras High Court", _w("madras|chennai|मद्रास"))]

STOP = set(unicodedata.normalize("NFC", """
a an the is are was were be been being am do does did done has have had having can could may might must shall should will would to of in on at by for from with without within into onto about against and or not
no nor but if then than that this these those there here it its he she his her him they them their we our us you your i me my mine who whom whose what which when where why how any all some every each other another
same such anything something everything only also just still yet already ever never now today currently present please kindly tell show give let know want need see find get say says said mean means like so very too more most much many
above below under over than force effect delhi karnataka madras chennai dilli restore restored upheld brought bring back radd bahal रद्द बहाल दिल्ली कर्नाटक मद्रास first oldest earliest purana purani puran pehla pehli pehle पहला पहली पुराना पुरानी सबसे sabse happen happened happens haal kis kisne hatayi hatai hatana किस किसने mujhe muje hume humko isko usko unko inko lete leta leti liya khaya khate khati deta dete deti likha likhi hu hoon hun sir madam doctor physician directed each uncoated coated film bill bills invoice receipt batch mfg mfd exp expiry mrp rs lic licence license ji bhai didi namaste plz pls kripya jankari info information check चेक जानकारी really actually truly exactly currently officially sach asli नियम कानून niyam kanoon kanun सच वाकई मुझे हमें इसको उसको उनको लेता लेती लेते खाता खाती खाते खाया लिखा लिखी हूं डॉक्टर जी सर भाई दीदी नमस्ते कृपया hello hi hey thanks thank ok okay yes rx ds forte umar umr umra medicine medicines medicinal drug drugs pill pills product products pack packs strip strips brand brands generic combination combinations mixture mixtures fixed dose fdc fdcs
formulation formulations preparation preparations ingredient ingredients containing contain contains order orders notification notifications notice gazette government govt central india indian country rule rules act law section list lists name names named
ban bans banned banning prohibit prohibited prohibition prohibitions stop stops stopped restrict restricted restriction restrictions suspend suspended suspension revoke revoked lift lifted withdrawn withdrew
rescinded legal illegal allowed allow safe sale sales sell sells selling sold buy buying take takes taking taken use uses used using user cleared okay fine good bad reason reasons grounds because
print printed page pages text word words quote read written court courts high supreme judge judgment judgement set aside quashed stayed hold year years month months day days week weeks since after before
until between last past new newest latest recent recently change changes changed update updated old older came come comes coming issued made make found date dated number numbers entry entries thing things
shop chemist pharmacy patient patients person people someone kind type types off out up down long ago lately mg mcg ml iu tablet tablets capsule capsules syrup injection wife husband mother father son daughter
kya hai hain ho hota hoti hote tha thi the ka ki ke ko se me mein par pe aur ya bhi hi to toh na nahi nahin ye yeh wo woh is us iska uska iske liye kaun kaunsi kaunse kaunsa konsi konse konsa si sa kitni kitne kitna
kab kahan kaise kyu kyun kyon kyo karan wajah matlab batao bataiye bataye dikhao dikhaiye dikhaye suno sab sabhi suchi dawa dawai dawaiyan dawaiya dawaiyon dawao aadesh adesh band rok roki roke lagi laga lagayi lagai pratibandh
pratibandhit bain bharat sarkar sakte sakta sakti le lena de dena kha khana bech bechna bechne bikri kar karna kare raha rahi rahe gaya gayi gaye gya hua hui hue naya naye nayi nai badla badli badlav baad pehle tak
abhi aaj kal pichle pichhle pichla wala wali wale mai main hum aap mera meri mere apna apni apne adalat court ne diya di kiya wapas hata hati dukan medical store goli shart
क्या है हैं हो होता होती होते था थी थे का की के को से में पर और या भी ही तो न ना नहीं यह ये वह वे वो इस उस इसका इसकी इसके उसका लिए कौन कौनसी कौनसे सी सा कितनी कितने कितना कब कहां कैसे क्यों क्यूं कारण वजह मतलब अर्थ बताओ बताएं बताइए दिखाओ
दिखाएं दिखाइए सब सभी सूची दवा दवाएं दवाई दवाइयां दवाइयों दवाओं आदेश आदेशों बंद रोक रोकी रोके बैन लगी लगा लगाई लगाया प्रतिबंध प्रतिबंधित भारत सरकार सकते सकता सकती ले लेना दे देना दें खा खाना बेच बेचना बेचने बेचें बिक्री कर करना करें रहा रही रहे गया गई गए हुआ हुई हुए
नया नई नए नये आए आई आया आये ऑर्डर ऑर्डरों aaye aaya aayi aya aye ayi बदला बदली बदलाव बाद पहले तक अभी आज कल पिछले पिछली पिछला वाला वाली वाले मैं हम आप मेरा मेरी मेरे अपना अपनी अपने अदालत अदालतों कोर्ट ने दिया दी किया वापस हटी हटा हटाई दुकान मेडिकल स्टोर गोली लेकर शर्त साल वर्ष महीने दिन सीमा धारा साथ मिलेगी मिलेगा मिलती मिलता बिक देखिए कीजिए राजपत्र नाम जो कोई कुछ सकती बारे व एवं
थीं हुईं हुवा हुयी गयी गये गईं किए किये कीं करता करते करती करो करूं करने करनी करनी कराना करवाना कीजिये दिए दिये दीं दीजिए दीजिये दीजियेगा दो देते देता देती देनी देने दूं दें लिये लिया ली लीं लो लूं लेने लेनी लेंगे रहीं रहूं रहता रहती रहते सका सकी सके सकूं
सकेंगे सकेगा सकेगी मिलते मिलेंगी मिलेंगे मिल मिला मिली मिले बता बताए बताये बताना दिखा दिखाना किसे किसको किन किनको किन्हें कौनसा परसों हमारे हमारा हमारी आपके आपका आपकी आपको तुम तुम्हें तुम्हारा तुम्हारी तुम्हारे तू तेरा तेरी इन्हें उन्हें इनको उनको इनके उनके जिन जिनका जिनकी जिनके जिसकी जिसके जिसको
मत सन महीना महीनों लिस्ट हाई सुप्रीम जा जाना जाए जाये जाएं जाते जाती जाता जाओ जाऊं जाएगा जाएगी जाएंगे रख रखूं रखें रखा रखी रखे रखना रखने पास होगा होगी होंगे होगी होना होनी होने हूं हुं चाहिए चाहिये चाहते चाहता चाहती लागू लगाए लगाये लगाना लगाने हटाए हटाये हटाया हटायी हटाना हटाने आ आता आती आते
evam tatha va bare baare kin gyi gye karta karti karte karo karu kijiye dijiye dijie rakh sake saku lun loon hamare hamara hamari aapke aapka aapki tumhare quash
""").split())
SALTS = set("""hydrochloride hcl dihydrochloride sodium potassium maleate phosphate sulphate sulfate citrate tartrate succinate fumarate mesylate besylate magnesium""".split())
PRINTED = set("trihydrate dihydrate monohydrate anhydrous ip bp usp ep eq equivalent base micronised micronized".split())      # words a pack prints behind a name
UNITS = {"mg": "mg", "mgs": "mg", "mcg": "mcg", "ug": "mcg", "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "ml": "ml", "iu": "iu", "%": "%", "%ww": "%w/w", "%wv": "%w/v", "units": "units", "spunits": "sp units", "milligram": "mg", "milligrams": "mg",
         "microgram": "mcg", "micrograms": "mcg", "मिग्रा": "mg", "एमजी": "mg", "मिलीग्राम": "mg", "मिलि": "mg"}
OTHER_UNITS = {"million", "billion", "crore", "crores", "lakh", "lakhs", "lac", "miu", "meq", "mmol", "kg", "cm", "mm", "cc", "litre", "liter", "ltr", "spores", "cfu"}      # a number in front of these is no number of mg
# Words that people write beside a medicine and that are no part of it. A word that is on none of these lists is said back to the person: it may be a name.
ORDINARY = set(unicodedata.normalize("NFC", """
cough coughing cold fever pain pains painful painkiller painkillers sugar diabetes diabetic bp headache allergy allergies allergic kaf acidity gas gastric vomiting vomit nausea diarrhoea diarrhea loose motion motions infection
infections infected flu viral virus bacterial bacteria fungal worms itching itch rash rashes skin eye eyes ear ears nose nasal throat sore stomach belly abdominal tummy chest heart cardiac liver kidney kidneys lung lungs brain
bone bones joint joints knee knees neck shoulder leg legs foot feet hand hands tooth teeth dental muscle muscles muscular body blood pressure cholesterol weight obesity asthma breathing cancer tb malaria dengue typhoid covid
corona pneumonia ulcer ulcers piles wound wounds injury burn burns swelling inflammation arthritis gout migraine epilepsy fits anxiety depression stress sleep sleeping insomnia weakness anaemia anemia period periods menstrual
runny running dry wet chronic acute severe mild low level levels disease diseases disorder symptom symptoms illness sick treatment treat treating treated therapy operation surgery problem problems issue issues condition market
markets marketed available availability stock stocks stocked stockist stockists stores shops counter retail retailer retailers wholesale wholesaler wholesalers distributor distributors distribution distribute supplier suppliers
supplied supply manufacture manufacturer manufacturers manufacturing company companies firm firms factory hospital hospitals clinic clinics nursing home warehouse godown shelf rack customer customers client clients buyer seller
sellers bought purchased purchase receive received return returned returning returns refund deliver delivered delivery online website app near nearby everywhere anywhere city town village district state states place places area
world keep keeping kept leftover remaining left unsold expired unexpired dispense dispensed dispensing prescribe prescribed prescription prescriptions quantity qty pcs pieces piece nos pkt pkts packet packets bottle bottles box
boxes carton cartons tube tubes jar unit half double single couple few several total gel soap kit shampoo paste patch lozenge lozenges softgel softgels till yesterday tomorrow tonight morning evening night noon afternoon daily
weekly monthly once twice thrice times hour hours minute minutes sunday monday tuesday wednesday thursday friday saturday again soon later earlier possible possibly correct wrong true false confirm confirmed clarify clear clearly
guide guidance help helps suggest suggestion advise urgent urgently important immediately immediate status position situation case cases matter matters question questions query answer reply detail details checking checked verify
verified valid invalid family relative relatives uncle aunt aunty grandmother grandfather grandma grandpa brother sister friend friends neighbour neighbor boss staff nurse owner officer inspector inspection police department
authority cdsco dcgi fda ministry minister health public private official go goes going gone went work works working worked ask asked asking start started starting begin began continue continued put send sent sending got getting
receiving gives giving given wants wanted needed needs think thought believe hear heard seen look looking looks feel feeling mention mentioned write writes carry carried open opened close closed permit permitted permission apply
applies applied applicable affect affected affects cover covers covered include includes included exclude excluded excludes fall falls pass passed launch launched discontinue discontinued recall recalled recalls remove removed
destroy destroyed dispose disposed regarding concerning related per via etc eg ie vs whether though although however therefore both either neither one two three four five six seven eight nine ten second third whole entire full
part parts mainly general generally common commonly normal normally regular regularly special specific certain particular different similar separate separately together alone combined big small large little short fresh better
cheap costly expensive strong heavy dangerous danger harmful serious easily easy quick quickly else exact proper properly sure actual manufactured pvt ltd limited pharma pharmaceutical pharmaceuticals laboratories labs flavour
flavor flavoured flavored colour color red blue yellow white pink import imports imported importer export exports exporter penalty penalties punishment jail label labels labelling labeling packaging packing barcode qr code
advertising advertisement warning warnings vaccine vaccines antibiotic antibiotics steroid steroids khansi bukhar dard sardi zukam jukam pet sar kamar ghutne jodon gala aankh kaan naak daant chot sujan khujli ulti dast neend
kamzori khoon chahiye chahie milega milegi milta milti mila mili mil bhejo likho rakha rakhi rakhe rakh rakhna bacha bachi pada padi pade bahut bahot thoda thodi zyada jyada kam accha acha achha theek thik sahi galat pata malum
maloom poochna puchna puch chalega chalegi chal turant jaldi subah shaam raat roz ghar gaon shehar bazaar bazar mandi dukaan dukandar grahak yahan wahan kisi kisko kiska jab agar lekin magar kyunki isliye phir fir dobara waise
aise jaise batana bataya bolo bola kehte kaha hoga hogi honge hona hone rahna rehna kijiye karo karein karen karte karta karti dijiye lao laya laye ek teen char paanch sath saath bina tarah sarkari daktar marij mareez log purane
wapasi lautana lautaya aata aati jata jati jaata jaati stockme gayab chalta chalti bikta bikti कफ खांसी बुखार दर्द सर्दी जुकाम शुगर पेट सिर सिरदर्द कमर पीठ घुटने घुटनों जोडों जोड़ों गला गले आंख आंखों कान नाक दांत दांतों चोट सूजन
खुजली उल्टी दस्त गैस एसिडिटी एलर्जी नींद कमजोरी शरीर मधुमेह रक्तचाप बीपी दिल हृदय गुर्दे लीवर त्वचा संक्रमण फ्लू मलेरिया डेंगू कैंसर दमा अस्थमा टीबी बीमारी लक्षण आयात निर्यात जुर्माना सजा लेबल चेतावनी विज्ञापन अस्पताल अस्पतालों
टीका टीके बाजार मार्केट उपलब्ध स्टॉक स्टाक मिल मिला मिली मिले मिलना चाहिए चाहिये रखा रखी रखे रखना रखने पड़ा पड़ी पड़े बची बचा बचे पुराने लौटाया लौटाई लौटाना वापसी ग्राहक ग्राहकों मरीज मरीजों घर गांव शहर राज्य जगह हर जरूरी तुरंत
जल्दी होगा होगी होंगे होना होने लगता लगती लगे चल चलेगा चलेगी चलता चलती जाना जाए जाएगी जाएगा जाती जाता पता मालूम पूछना बताना बताया कहा कहते बोला सुना ठीक सही गलत अच्छा अच्छी बहुत ज्यादा कम थोड़ा थोड़ी अगर लेकिन मगर क्योंकि इसलिए
ताकि फिर दोबारा वैसे ऐसे ऐसी जैसे यहां वहां जब तब अब जिस जिसमें जिसे जिसका उसे इसे इन उन इनका उनका किसी किसको किसका किसके एक दो तीन चार पांच छह सात आठ नौ दस सुबह शाम रात रोज बार घंटे हफ्ते सप्ताह बिल बिना तरह तारीख नंबर संख्या
कंपनी ब्रांड डिब्बा डिब्बे पत्ता पत्ते पैक पैकेट बोतल शीशी ट्यूब पिताजी माताजी दादी दादा नानी नाना चाचा चाची भैया बहन दोस्त पड़ोसी परिवार सरकारी विभाग मंत्रालय अधिसूचना जारी लागू अनुमति इजाजत छूट बनाना बनाने बनी बनती इस्तेमाल
उपयोग प्रयोग खरीद खरीदी खरीदा खरीदना खरीदने बिकती बिकता बिकने दवाखाना केमिस्ट फार्मासिस्ट gave took run runs holding lying lie lies lay finding lost seized seize seizure raid raided caught arrest arrested cancelled canceled cancel
cancellation licences licenses licensed crime criminal offence offense countries abroad foreign overseas neighbouring global worldwide usa uk uae america american europe european china japan germany france canada australia
pakistan bangladesh nepal bhutan lanka singapore malaysia gulf dubai africa mumbai bombay kolkata calcutta bangalore bengaluru hyderabad pune ahmedabad surat jaipur lucknow kanpur nagpur indore bhopal patna ranchi chandigarh
gurgaon gurugram noida ghaziabad faridabad agra varanasi meerut ludhiana amritsar srinagar jammu dehradun shimla guwahati bhubaneswar cuttack raipur kochi cochin trivandrum thiruvananthapuram coimbatore madurai mysore mysuru vizag
visakhapatnam vijayawada vadodara rajkot nashik aurangabad thane goa jodhpur kota udaipur gwalior jabalpur allahabad prayagraj rajasthan gujarat maharashtra kerala tamil nadu telangana andhra pradesh odisha orissa bengal bihar
jharkhand assam punjab haryana uttarakhand himachal kashmir ladakh sikkim tripura manipur meghalaya mizoram nagaland arunachal chhattisgarh madhya uttar puducherry north south east west northern southern eastern western cipla
lupin alkem mankind torrent zydus cadila abbott glenmark intas macleods ranbaxy pfizer sanofi novartis gsk biocon wockhardt ipca ajanta lady ladies gentleman gentlemen teenager teenagers teens boyfriend girlfriend spouse mum mom
dad papa mummy daddy parents parent niece nephew cousin colleague teacher student students driver worker workers farmer farmers villager villagers tourist traveller farm farms farming feed feeding shrimp shrimps aquaculture
milking dairy hatchery kennel shelter zoo sahab saheb sahib sahiba karu karun karoon paas bachhi bachhe bachcha likh likhe likhna kaisa kaisi kahin wahi yahi yehi voh unka unki unke inka inki inke mujhko tumhare tumhara tera teri
kehna kehta kehti sunna suna dekha dekho dekhna samajh samjhao jawab prashn chinta khatra khatarnak nuksan kanooni gairkanooni niyamon desh videsh rajya zila tehsil लिख लिखना गैरकानूनी कानूनी देश विदेश बछड़े बछड़ा चिकित्सक मना
औरतों औरतें आदमियों लड़का लड़की लड़के लड़कों लड़कियों बीवी भाभी बहू दामाद पड़ोसन साहब साहिब मैडम पुलिस इंस्पेक्टर निरीक्षक ड्रग ड्रग्स नर्स वैद्य हकीम कंपाउंडर क्लिनिक
कैसा कैसी गठिया गठिये चालू शुरू चुका चुकी चुके छपा छपी छपे धन्यवाद शुक्रिया नमस्कार पकड़ा पकड़ी पकड़े पर्चा पर्चे पर्ची पूछा पूछी पूछे पूछ फेंक फेंकना फेंकूं फेंके बना
बने बनता बनाते बनाई मंगा मंगाना मंगवाना मंगवा मंगाई मंगाया मांग मांगा मांगी मांगे मांगते मैंने मैने तूने तुमने आपने उसने उन्होंने इसने इन्होंने हमने रहेगा रहेगी रहेंगे
लौटा लौटाऊं हट हटे सुनी पढ़ी देखी लाया लाई लाये लाए रखता रखते चलाना आएगी इंडिया मंत्री शिकायत रिपोर्ट दोपहर रोजाना हफ्तों दिनों सालों देर नयी अच्छे खराब बुरा बुरी छाती
लिवर किडनी खून ब्लड प्रेशर मोटापा वजन पत्ती बोतलें नामक रसीद पैसे मुफ्त जहां इधर उधर यदि समझाइए बताइये बतायें भेजो भेजें भेजना प्रश्न
मनाही स्ट्रिप स्ट्रिप्स दुकानदार लाइसेंस जब्त छापा अपराध जानना मुंबई कोलकाता चेन्नई जयपुर लखनऊ पटना राजस्थान गुजरात महाराष्ट्र बिहार पंजाब हरियाणा उत्तर मध्य प्रदेश बंगाल केरल able across added advice afraid ahead alive almost
always among amongst amount angry announce announced announcement annual anyone anybody apart appear appears approach argue around arrive arrived article articles attention authorities authorised authorized avoid avoided aware
away awaiting basis became become becomes behind belong belongs beside besides best beware beyond bit bodies book books bottom budget build busy calendar call called calling calls cannot careful carefully catch caused causes
causing chance chances channel cheaper child chose circular circulars citizen citizens civil claim claims closely collect collected comment comments commission committee community compare compared comparison complain complaint
complaints complete completed completely concern concerned consider considered consult consulted consumer consumers contact context contrary controversy copies copy count course create created credit current cut damage data
database dealer dealers dealing deals dear death deaths debate decide decided decision decisions decline deep defect defective defence delay delayed demand demanded depend depends describe described description desk despite
destination develop developed die died difference differences difficult difficulty direct direction directions directly director discuss discussed discussion display distant doc docs document documents domestic doubt doubts dozen
draft due duplicate duration during duty early earn economy edition editor effective effects effort efforts elderly electronic eligible email emails emergency employee employees enforce enforced enforcement enforcing enough
enquire enquiry ensure enter entered equal error errors especially establish even event events eventually everybody everyone evidence exam examine example examples except exception exceptions existing expect expected expert
experts explain explained explanation express extra face facing fact facts factual fail failed fair fairly faith fake famous far fault favour favourite fear feature federal feedback fees fifth fight file filed files fill filled
final finally finance financial finish finished fired firmly fit fix follow followed following follows forbidden forget forgot forward fourth fraud freely frequent frequently front fully function funds further future game gazettes
gazetted genuine glad globally governments grade grant granted great greater ground group groups grow growing guess guideline guidelines guilty hall handle handling happy hardly head heading herself himself history hope hopefully
hoping hot hotel household huge hundred idea ideas identify ignore illegally imagine impact impose imposed improve inform informed initially inside instead institute instruction instructions intend intended interest interested
internal internet introduce introduced investigate investigation involve involved item items itself join journal journalist justice key kinds knowing knowledge known lab labour lack language largest late latter laws lawful
lawfully lawyer lead leader leading learn learned learnt least leave leaving led legally legislation letter letters liability liable line lines link links listed listing literature live lives load loan local locally location
locked logo longer lose loss lot lots loud love lower lucky machine magazine mail major majority maker makers makes making manage manager manner mass master material meaning meant measure measures mechanism media meet meeting
member members memo mental mentioning message messages method methods middle mind minor misuse misused mode model modern module moment money monitor mostly motive move moved movement multiple myself namely nation national
nationwide native natural nature necessary negative network nevertheless newly news newspaper newspapers next nice nobody none note noted notes nothing noticed notices notified notify obey object objection objections obligation
observe obtain obtained obvious obviously occur occurred offer offered offers offices officials often ongoing onward operate operating opinion opinions opportunity oppose opposite option options ordered ordering ordinary
organisation organization original originally others otherwise ought ourselves outside outstanding overall owing own owned paid paper papers paragraph pardon partial partially parties partly partner party passenger path pay paying
payment pending percent perhaps permanent permanently personal personally persons petition petitions phone photo photos physical physicians picture pictures planned planning plans play pleased plenty point pointed points policy
political poor popular portal portion positive possess possession possibility post posted posting poster potential powers practice practices practitioner practitioners precise prefer preferred prepare prepared presence presented
press presume pretty prevent prevented previous previously primary principal printing prior priority prison privately probable probably procedure proceed proceedings process processed processing produce produced producer producers
producing production professional professor profit program programme progress project promise promised promote prompt proof protect protected protection prove proved proven provide provided provider provides providing provision
provisions publication publish published pull punish punished purpose purposes push qualified quality quarter quoted raise raised range rare rarely rate rates rather reach reached reaction reactions reader reading ready real
reasonable reduce reduced refer reference referred refers reform refuse refused regard regards region register registered registration registry regret regulate regulated regulation regulations regulator regulators regulatory
reject rejected released relevant reliable reliance relied rely remain remains remark remarks remember remind reminder removal rename reopen repeat repeated replace replacement replied replies report reported reportedly reporting
reports represent representative representatives request requested requests require required requirement requirements requires research researcher reserve resident residents resolve resource resources respect respective respond
response responsible responsibility result resulted results resume resumed reveal revealed reverse review reviewed reviews revise revised revision right rights risk risks risky role room rough round route row ruled ruling rumour
rumor rumours rumors rural satisfied satisfy save saved saying schedule scheduled schedules scheme school science scientific scientist scope screen search searched searching seat secret sections sector secure security seem seemed
seems seldom self senior sense sentence serial series serve service services session sets setting settle settled share shared sharing sheet shift ship shipment shipped shipping shut side sign signature signed similarly simple
simply site sites sixth size skip slip slow slowly social society sole solely solution solve sort sorts source sources space speak speaking spell spelling spend spent spite split spoke spoken spread square stage stand standard
standards standing stands statement statements station statutory stay step steps stick stopping story strange stranger strict strictly strike string structure struck study style subject subjected submission submit submitted
subsequent subsequently substance substances succeed success successful sudden suddenly suffer suffering sufficient suitable sum summary super supervision support supported supporting suppose supposed surely surprise surprised
suspect suspected suspicious switch system systems talk talked talking target task tax teach team technical telephone telling tells temporary temporarily tend term terms test tested testing themselves thinks thorough thoroughly
thousand thousands threat throughout throw thrown thus ticket tie tied tight tiny title told tool tools topic topics totally touch toward towards trace track trade trader traders trading tradition traditional traffic training
transfer transferred transit translate translation transport travel travelling tribunal tried trouble truck trust truth try trying turn turned typical typically ultimately unable uncertain unclear undergo underneath understand
understanding understood undertake unfortunately unhappy uniform union unique united university unknown unlawful unless unlike unlikely unsafe unsure unusual updates upload upon upper urban usage useful useless users usual usually
vague value variety various vehicle vendor vendors verdict verification version versions victim victims video view views violate violated violation violations virtual visit visited visiting voice voluntary vote wait waited waiting
walk wanting warn warned waste watch watched weekend welcome well whatever whatsapp whenever wherever whichever whoever wholly wide widely willing window wish wished withdraw withdrawal witness woman women wonder wondering worded
wording workplace worried worry worse worst worth wrote yard yeah young younger yours yourself dosage dosing as ab du sun amazon flipkart excipient excipients titanium dioxide talc sunset tartrazine erythrosine ponceau lake
temperature celsius moisture light killer killers
hard gelatin shell shells incl inclusive taxes free mfr mktd mkt healthcare medicals resell reselling along mixed dr patta patte dibba dibbe sthiti bd od tds tid qid sos
swallow swallowed swallowing whole water shopkeeper shopkeepers pharmacist pharmacists chemists druggist druggists price prices pricing cost costs priced
पापा मम्मी बाबा अम्मा बेटा बेटी बेटे बेटियों बच्ची पति पत्नी सास ससुर मामा मामी मौसी ताऊ रिश्तेदार महिला महिलाएं महिलाओं पुरुष पुरुषों व्यक्ति व्यक्तियों लोग बूढ़ा बूढ़ी बूढ़े बूढ़ों बुजुर्ग बुजुर्गों नवजात गर्भवती गर्भावस्था मलहम क्रीम जेल
खतरनाक खतरा नुकसान नुकसानदेह नुकसानदायक हानिकारक हानि जहर जहरीली अवैध वैध गैरकानूनी कानूनन फैसला फैसले मुकदमा मुकदमे केस मामला मामले खुराक खुराकें डोज बेची बेचा बेचे बेचता बेचती बेचते बेचनी बेचूं बेचो बिकेगी बिकेगा खरीदें खरीदूं खरीदते खरीदनी
खाई खायी खाऊं खाएं खाये खाए खाओ खानी खाने खिला खिलाना खिलाई खिलाया खिलाएं खिलाऊं खिलाते पी पिया पीना पीनी पीने पीते पीता पीती पिएं पिला पिलाना पिलाई पिलाया पिलाएं पिलाऊं पिलाते इलाज इलाजों उपचार स्थगित निलंबित निलंबन रुका रुकी रुके रोकना रोका छोड़ना छोड़
किट डिब्बी पुड़िया गोलियों दाम कीमत मूल्य रुपये रुपए रुपया महंगी महंगा सस्ती सस्ता असली नकली नया पुरानी एक्सपायर एक्सपायरी तारीखें दिनांक दि ता समय टाइम मिनट घंटा घंटों हफ्ता महीनेभर सालभर बीमार बीमारियों तबीयत तबियत हालत बुखारी सलाह सुझाव राय मदद सहायता सवाल जवाब
सरकारी प्राइवेट ऑनलाइन ऑफलाइन गोदाम माल सप्लाई सप्लायर थोक खुदरा कानूनी धाराएं सूचना खबर अखबार समाचार टीवी इंटरनेट वेबसाइट मोबाइल फोन व्हाट्सएप मैसेज संदेश फोटो लिखकर पढ़ा पढ़ना पढ़कर देखा देखना देखकर देखो समझ समझा समझना समझाओ सोच सोचा शायद जरूर बिल्कुल बिलकुल वास्तव असल
आजकल फिलहाल अभीतक हमेशा कभी अक्सर बारबार अचानक सिर्फ केवल बस खाली पेटदर्द सिरदर्द बदनदर्द जोड़ सांस एलर्जिक चक्कर कब्ज अपच घबराहट बेचैनी चिंता डर परेशान परेशानी दिक्कत समस्या तकलीफ जानवर कृषि किसान किसानों खेत डेयरी दूध अंडे मांस पूरा पूरी पूरे सारा सारी सारे आधा आधी कितना इतना इतनी इतने उतना
दूसरा दूसरी दूसरे अलग अलगअलग वही यही वैसा ऐसा ओर तरफ नीचे ऊपर अंदर बाहर आगे पीछे बीच सामने दौरान खिलाफ विरुद्ध मुताबिक अनुसार अलावा सिवाय बजाय वरना नहीतो चूंकि ताकि कि wef dinank
""").split())
CLASSES = {"vaccine", "vaccines", "antibiotic", "antibiotics", "steroid", "steroids", "टीका", "टीके"}      # ordinary in a question, an ingredient we cannot name when it is joined to one
_STEROID, _ANTIBIOTIC = re.compile(r"(?:sone|olone|onide|betasol)$"), re.compile(r"cillin|mycin|micin|floxacin|cycline|penem|^cef|nidazole|phenicol|zolid")
_OF_CLASS = {"steroid": _STEROID, "steroids": _STEROID, "antibiotic": _ANTIBIOTIC, "antibiotics": _ANTIBIOTIC}      # "dexamethasone steroid tablet" says what it is; "paracetamol steroid tablet" names a second medicine
RELEASE = {"sr", "er", "xr", "cr", "pr"}
SLOW = RELEASE | {"sustained", "extended", "modified", "controlled", "prolonged", "immediate", "release"}
EATEN = RELEASE | {"tablet", "tablets"}        # words that some printed names end in ("fluconazole tablet"), and that also say what the product is
JOINS = {"+", ",", "/", "&", ";", "and", "with", "plus", "aur", "evam", "tatha", "और", "एवं", "तथा"}
MARKS = set("+,;/&()[]:|=")
_ASKS = set("is are the a in india kya hai hain है हैं क्या".split())
_LESS, _HOLDING = {"without", "no", "not", "minus", "excluding", "bina", "बिना"}, {"containing", "contain", "contains", "with", "any", "the", "added", "having"}      # "A without B", "A not containing B"
_LESS_FIRST = _w(r"(?:without|no|not|minus|excluding|bina|बिना)")
_NUMBER = re.compile(r"[<>]?\d{1,7}(?:\.\d{1,4})?", re.A)
_BOUND = re.compile(r"\b(above|below)\s+(\d{1,7}(?:\.\d{1,4})?)\s*(?=%|mgs?\b|mcg\b|gm?\b|iu\b|(?:sp\s+)?units?\b)", _RX)          # limits() in lookup.py writes every limit like this
USUAL = {"10", "12", "14", "15", "20", "28", "30"}                          # tablets in a pack: "metformin 10 tablets" says how many, not how strong
PIECES = {"tablets", "goli", "goliyan", "goliya", "गोली", "गोलियां", "capsules"}
COUNTED = PIECES | {"times", "strips", "strip", "pcs", "pieces", "nos", "packs", "packets", "boxes", "bottles", "vials", "sachets", "years", "year", "yrs", "yr", "months", "month", "days", "day", "old",
           "saal", "sal", "mahine", "din", "साल", "वर्ष", "महीने", "दिन"}
_TABS = PIECES | {"tab", "tabs", "cap", "caps", "box"}
_FORM = _w(r"oral\s+liquids?|tab(?:let)?s?|cap(?:sule)?s?|syrups?|syp|susp(?:ensions?)?|inj(?:ections?)?|drops?|gels?|creams?|ointments?|lotions?|sprays?|goli(?:ya+n?)?|गोली|गोलियां|टैबलेट|कैप्सूल|सिरप|इंजेक्शन|ड्राप्स?|ड्रॉप्स?|मलहम|मरहम|क्रीम|जेल")
_SOME_AMOUNT = re.compile(r"\d\s*(?:mg|mcg|gm?|ml|iu|%)(?![a-z])", _RX)
_BARE = r"([0-9]{1,7}(?:\.[0-9]+)?)"
_NOT_MG = r"(?![0-9.,/-]|\s*(?:mgs?|mcg|gm?|iu|%|sp|units?|strips?|packs?|box(?:es)?|bottles?|pcs|pieces|years?|months?|days?|rs|rupees)(?![a-z]))"
_ABOVE = re.compile(rf"(?:{_B}(?:above|over|exceeding|(?:more|greater|higher)\s+than)\s+|>\s*){_BARE}{_NOT_MG}|(?<![\w.,/-]){_BARE}\s+(?:(?:से|के|se|ke)\s+)?(?:ज\u093c?्यादा|अधिक|ऊपर|zya+da|jya+da|u+par|oopar|adhik){_E}", _RX)
_BELOW = re.compile(rf"(?:{_B}(?:below|under|(?:less|lower)\s+than)\s+|<\s*){_BARE}{_NOT_MG}|(?<![\w.,/-]){_BARE}\s+(?:(?:से|के|se|ke)\s+)?(?:कम|नीचे|kam|ni+che|neeche){_E}", _RX)
# What stands on a bill beside the product: the number of the batch or the bill, "2000 nos", "IP 2022", "Schedule H1", "45 M" for a man of 45.
_NO_CODE = r"(?:on|of|dt|is|was|in|for|exp|mfg|mfd|pkd|and|the|no|not|to|by|at|tab|cap|syp|inj|old|new|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
_NO, _CODE = r"(?:no\.?|number|code|#|नं\.?|नंबर|संख्या)", r"\s*[:#.-]*\s*(?=[a-z/-]*[0-9])[a-z0-9/-]+"
_NOT_AN_AMOUNT = r"(?!\s*(?:%|(?:mgs?|mcg|gm?|ml|iu|units?|एमजी|मिग्रा)(?![a-z])))"
_BILL = re.compile("|".join((
    _B + r"(?:batch|lot|बैच|b\.?\s?n(?=[o.\s-]))(?:\.?\s?" + _NO + r")?o?\.?\s*[:#.-]*\s*(?:(?!" + _NO_CODE + _E + r")[a-z]{1,3}\s+)?" + _CODE + r"(?:\s+[0-9]{1,2}[/-](?:[0-9]{4}|[0-9]{2})(?![0-9/-]))?" + _E,      # "AB12 05/2026": the month is on the pack too
    _B + r"(?:bill|invoice|challan|receipt|licen[cs]e|lic|gst|serial|sr|s|ref|sales\s+order|बिल|लाइसेंस)\.?\s?" + _NO + _CODE + _E,
    _B + r"hsn(?:\s?code)?" + _CODE + _E,
    r"(?<![\w+./-])(?<!\+ )[a-z]{1,3}-?[0-9]{4,6}[a-z]?(?![\w/-])" + _NOT_AN_AMOUNT,                                                     # "T-4512": the batch in a stock list
    _B + r"sch(?:edule|\.)?\s+[a-z][0-9]?" + _E,
    _B + r"(?:qty|quantity|मात्रा)\s*[:=.-]?\s*[0-9]{1,6}(?![0-9]|[./-][0-9])" + _NOT_AN_AMOUNT,
    _B + r"(?:i\.?p|b\.?p|u\.?s\.?p|e\.?p)\.?[\s,:'(-]*(?:19|20)[0-9]{2}(?![0-9])|" + _B + r"(?:(?:i|b|u\.\s?s|e)\.\s?p|q\.\s?s)(?![a-z])\.?",
    r"(?<![\w.])(?<!in )(?<!of )(?<!since )(?:1[89]|20)[0-9]{2}\s*(?=(?:nos|pcs|pieces|tablets?|tabs?|capsules?|caps?|strips?|boxes|packs|packets|bottles|vials|sachets|goli(?:ya+n?)?|गोली|गोलियां|पत्ते|डिब्बे|स्ट्रिप)" + _E + ")",
    r"(?<![\w./-])(?:[0-9]{1,3}\s?/?\s?[mf]|[mf]\s?/\s?[0-9]{1,3})(?![\w/-])",
    r"(?<![\w./-])[0-9]{1,3}\s?[ts](?![\w/-])",                                                                                         # "15 T" and "10S" count tablets
    r"(?<![\w.])[me]\s?[.:]\s?[0-9]{1,2}[/-][0-9]{2,4}(?![\w/-])",                                                                       # "M.05/25 E.04/27"
    r"(?:(?:below|under|above|exceeding|at)\s+)?(?<![\w.])[0-9]{1,2}\s?(?:[°º]|deg(?:rees?)?\.?)\s?c(?![a-z])|(?:below|under|exceeding)\s+[0-9]{1,2}\s?c(?![a-z])")), _RX)


def without_bill(text):
    """The text without prices, pack sizes and the numbers of bills and batches. They go before a day is looked for: "2000 nos" and "bill no 2025" name no year."""
    return _BILL.sub(" ", _PACK.sub(" ", text))


# Words in a question -> the word the orders use.
GLOSS = dict(p.split("=") for p in """लेबल=label चेतावनी=warning chetavani=warning विज्ञापन=advertisement vigyapan=advertisement आयात=import aayat=import ayat=import निर्यात=export niryat=export अस्पताल=hospital
अस्पतालों=hospital aspatal=hospital समिति=committee बोर्ड=board शराब=alcohol sharab=alcohol टीका=vaccine टीके=vaccine tika=vaccine जोखिम=risk khatra=risk खतरा=risk सरकारी=public आयुर्वेदिक=ayurvedic निर्माण=manufacture
बनाना=manufacture banana=manufacture मानक=standards जांच=test केमिस्ट=retail खुदरा=retail khudra=retail chemists=retail pharmacies=retail बारकोड=barcodes एंटीबायोटिक=antimicrobial antibiotic=antimicrobial antibiotics=antimicrobial कैंसर=cancer cancers=cancer""".split())


def tidy(text):
    text = re.sub("[\u200b-\u200f\u2060\ufeff\u00ad]", "", unicodedata.normalize("NFC", str(text or "")))
    text = clean("".join(" " if unicodedata.category(c) in ("Cc", "Cf") else c for c in text))
    text = _SIGN.sub(".", text).translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    text = re.sub("[\uff0b\ufe62]", "+", text)
    return re.sub(r"(?<![डढ])\u093c", "", whole(text)).replace("ँ", "ं")      # letters people leave out: the dot below, and the moon over a vowel


def language(text):
    return "hi" if re.search(r"[\u0900-\u097F]", text) or ROMAN_HINDI.search(text) else "en"


# ---- the medicine in a question -------------------------------------------------------------------------------------------------
_facts_of = (None, None)


def _facts(registry):
    global _facts_of
    if _facts_of[0] is not registry:
        _facts_of = (registry, _read_facts(registry))
    return _facts_of[1]


def _read_facts(registry):
    """(names we know, {name: units its orders print}, {name: amounts in mg its orders print}, names that one order prints twice, {names of a kit: (the kinds of form its order prints for each, the packs it counts)}).
    Words for a whole group are no names here: the orders are searched for them."""
    units, printed, twice, kits = {}, {}, set(), {}
    for e in registry["entries"]:
        listed = [i["name"] for i in e["ingredients"]]
        twice.update(n for n in listed if listed.count(n) > 1)
        if e["form"] == "kit" and e["match"] == "exact":
            kits[frozenset(listed)] = ({_kind(w) for w in _FORM.findall(e["text"])} if len(_FORM.findall(e["text"])) >= len(listed) else set(), packs_of(e["text"]))
        for i in e["ingredients"]:
            s = [x for x in (i["strength"] if isinstance(i["strength"], list) else [i["strength"]]) if x]
            units.setdefault(i["name"], set()).update(x["unit"] for x in s)
            printed.setdefault(i["name"], set()).update(x["value"] for x in s if x["unit"] == "mg")
    return _known(registry) - GROUP_NAMES - {"alcohol"}, units, printed, twice, kits


def _spoken(text, known, aliases):
    """Names written in Indian letters. One that sounds exactly like a name is taken; anything less is only offered."""
    offers = {}
    if any(w not in STOP and w not in ORDINARY for w in re.findall(r"[\u0900-\u0D7F]+", text)):
        groups = {}
        for hit in find_names(text, sorted(known), aliases):
            groups.setdefault(hit["heard"], []).append(hit)
        for heard, hits in groups.items():
            if not re.search(r"[\u0900-\u0D7F]", heard) or all(w in STOP or w in ORDINARY for w in heard.lower().split()):
                continue
            if hits[0]["score"] == 1:
                text = text.replace(heard, f" {hits[0]['name']} ")
            else:
                offers[heard] = [h["name"] for h in hits][:3]
    return text, offers


def _apart(text, known, aliases):
    """ "Paracetamol-alprazolam" are two names when both sides are names we know. "Co-trimoxazole" stays one."""
    named = lambda ways: any(canonical(" ".join(w), aliases) in known for w in ways if w)

    def one(m):
        left, right = (re.findall("[a-z0-9]+", s.lower()) for s in (m.string[:m.start()], m.string[m.end():]))
        return " + " if named(left[-n:] for n in (1, 2, 3)) and named(right[:n] for n in (1, 2, 3)) else m[0]
    return re.sub(r"(?<=[a-z0-9])\s?-\s?(?=[a-z]{3})", one, text, flags=_RX) if "-" in text else text


def _kind(word):
    return "tablet" if re.match("tab|goli|गोल|टै", word, _RX) else "capsule" if re.match("cap|कै", word, _RX) else word.lower()


def read(text, registry):
    """read_words() for a line without the words that an order prints around its drugs. In a line that names no drug they are the question itself: "which parenterals are banned"."""
    plain = order_words(text)
    found = read_words(plain, registry, text)
    return found if found["names"] or plain == text else read_words(text, registry, text)


def read_words(text, registry, typed):
    """What a line says about one product: {names: [{name, typed, strength}], unknown, joined, pressed, alone, apart, offers, kit, form, release, coat, age, ages, species, animal, child}.

    `unknown` is every word we have no meaning for: strange() takes the ordinary ones out, and what is left is said back. `joined` are those that stand next to a plus sign,
    a comma or an amount, so they belong to the product, and `pressed` those next to a plus sign. `alone` are ordinary words that stand where only a name can stand: "nice 100 mg tablet". `kit`: the names are
    the kit of one order, and the line calls them a kit, counts the packs like the order or writes only a form of that order behind each. `typed` is the line as it was written. A number without a unit is read as mg, and only when the orders give the strength of that medicine in mg. Two amounts for one name ("100/200 mg", "100 mg or 200 mg") are both kept, and an amount that finds no name takes the others out: the strength stays open."""
    known, units, printed, twice, kits = _facts(registry)
    aliases = registry["aliases"]
    text, age, ages = read_age(patients(without_bill(text)))
    for rx, unit in _UNITS:
        text = rx.sub(unit, text)
    text, offers = _spoken(text, known, aliases)
    text = _apart(text, known, aliases)
    t = re.sub(r"(?<![\w/])w/(?=\s)", "with", text, flags=_RX)
    t = re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:/|per)\s*(?!5\s*ml)(?:\d+(?:\.\d+)?\s*)?ml\b|(?:/|\bper)\s*5\s*ml\b", " ", t, flags=_RX)    # a strength per ml cannot be compared
    t = _BOUND.sub(lambda m: f" {'>' if m[1].lower() == 'above' else '<'}{m[2]} ", limits(t))
    said = _SOME_AMOUNT.search(t)
    for rx, sign in ((_ABOVE, ">"), (_BELOW, "<")):                                       # "above 100", "100 se upar". It may be an age when it is small, or when the amount was said: then it stays open
        t = rx.sub(lambda m: f" {sign}{m[1] or m[2]} " if not said and float(m[1] or m[2]) >= 19 else " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)|(?<=[a-z0-9])'s(?![a-z])|[?!।\"“”'*#{}\\_~^@$–—•·∙●…]|[<>](?!\d)|(?<![\w\u0900-\u0D7F])-+|-+(?![\w\u0900-\u0D7F])", " ", t, flags=_RX)
    t = re.sub(r"(\d)\s*%\s*(?:w\s*/\s*([wv])|\(\s*w\s*/\s*([wv])\s*\))(?![a-z])", lambda m: f"{m[1]} %w{(m[2] or m[3]).lower()} ", t, flags=_RX)      # 2% w/w, 2% (w/w)
    t = re.sub(r"([+,;/&()\[\]:|=])", r" \1 ", t)
    t = re.sub(r"(\d)\s*-?\s*(mg|mcg|gm|g|ml|iu|%)(?![a-z])", r"\1 \2 ", t, flags=_RX)
    t = re.sub(r"(\d)\s*(sp\s+)?units?(?![a-z])", lambda m: f"{m[1]} {'sp' if m[2] else ''}units ", t, flags=_RX)              # serratiopeptidase 10000 SP units
    t = re.sub(r"(?<=[a-z]{4})-?(?=\d)(?!\d-[a-z]{4})", " ", t, flags=_RX)
    t = re.sub(r"(?<![a-z\d-])([a-z]{2,3}|vit(?:amin)?\s+(?:[ace]|[bdk]\d{1,2}(?=-)|(?:b12|b[1-79]|d[23]|k[12])(?!0)|k))-?(?=\d+(?:\.\d+)? (?:mg|mcg|gm|g|iu|%)(?![a-z]))", r"\1 ", t, flags=_RX)      # CPM4mg, PCM325mg, vitamin C500mg, vitamin K110mg
    tokens = t.split()
    low = [w.lower() for w in tokens]
    names, rest, spare, closes, unsaid, apart, first, end, i, vitamins, less, last_less = [], [], [], set(), False, False, None, 0, 0, names_vitamin(t), [], False
    at = lambda k: low[k] if 0 <= k < len(low) else ""
    is_number = lambda k: bool(_NUMBER.fullmatch(at(k)))
    is_count = lambda k: at(k + 1) in COUNTED and not (float(low[k].strip("<>")) >= 10 and at(k + 1) in PIECES) or low[k] in USUAL and at(k + 1) in _TABS
    while i < len(tokens):
        hit = None
        for n in range(min(6, len(tokens) - i), 0, -1):
            part = low[i:i + n]
            if any(w in MARKS for w in part) or part[0][0].isdigit() and n == 1 and not re.match(r"\d-[a-z]{4}", part[0]) or n == 1 and part[0] in STOP:
                continue
            phrase = " ".join(part)
            name, beside = canonical(phrase, aliases), at(i - 1) in JOINS or at(i + n) in JOINS
            if name not in known and (n == 1 and beside or n > 1 and "sul" in phrase):
                name = respelt(name, aliases, known, vitamins and at(i - 1) in JOINS)                 # "vitamin C + E", but not "diclofenac K + vitamin C"
            if name not in known and {at(i - 1), at(i + n)} & {"+", "&", "with", "plus"}:             # "pain killer + diazepam" names a group; "which pain killer is banned" does not
                name = next((g for g, rx in _GROUP_WORDS if rx.fullmatch(phrase)), name)
            if name in GROUP_NAMES and n > 1 or name in known and (len(phrase) > 3 or tokens[i].isupper() or beside or is_number(i + n)):      # "nac" and "cpm" are names beside another one or an amount
                hit = (n, name, phrase)
                break
        if not hit:
            if is_number(i) and at(i + 1) in UNITS:
                spare.append(f"{tokens[i]} {UNITS[low[i + 1]]}")
                i += 2
                continue
            rest.append(i)
            i += 1
            continue
        n, name, phrase = hit
        start = i
        added, first, apart = at(i - 1) in JOINS, i if first is None else first, apart or bool(names) and "|" in low[end:i]
        i += n
        release = phrase.split()[-1] if phrase.split()[-1] in EATEN else None
        while at(i) in SALTS | PRINTED:
            i += 1
        k = i
        while at(k) in SLOW | SALTS | PRINTED | {"(", ")"}:                               # "metformin (SR) 850 mg"
            k += 1
        if k > i and is_number(k) and at(k + 1) in UNITS:
            rest.extend(n for n in range(i, k) if low[n] in SLOW)
            i = k
        j = i
        while at(j) in ("(", ":", "="):
            j += 1
        found = []                                                                       # [[amount, unit or None], ...]
        while is_number(j):
            unit = UNITS.get(at(j + 1))
            if at(j + 1) in OTHER_UNITS or not unit and is_count(j):
                break
            found.append([low[j], unit])
            i = j = j + (2 if unit else 1)
            again = at(j) == "/" and at(j + 2) not in COUNTED or unit and at(j) in (",", ";", "&", "+", "and", "or") and at(j + 2) in UNITS and (j + 3 >= len(low) or low[j + 3] in MARKS or low[j + 3] in STOP)
            if not again or not is_number(j + 1):
                break
            j += 1
        unsaid = unsaid or bool(found) and not any(u for _, u in found)
        last = next((u for _, u in reversed(found) if u), "mg" if "mg" in units.get(name, ()) else None)
        strength = "/".join(f"{n.strip('<>') if len(found) > 1 else n} {u or last}" for n, u in found) if last and found else None
        same = next((x for x in names if x["name"] == name), None)
        if not same or added and name in twice:                                          # "metoprolol tartrate + metoprolol succinate"
            names.append({"name": name, "typed": phrase, "strength": strength})
        elif strength and strength != same["strength"]:                                 # "nimesulide 100 mg or nimesulide 200 mg"
            same["strength"] = "/".join(s.strip("<>") for s in (same["strength"], strength) if s)
        end = i
        closes.add(i - 1)
        if release:
            rest.append(release)
        k = start - 1
        while at(k) in _HOLDING:
            k -= 1
        missing = at(k) in _LESS and at(k - 1) != "or"
        if missing or at(start - 1) != "+" and (at(i) in ("ke", "के") and at(i + 1) in ("bina", "बिना") or at(i) == "free") or last_less and at(start - 1) in ("or", "nor", "/", "and", "&", "ya", "या", "aur", "और"):
            less.append(name)
            last_less = True
        else:
            last_less = False
    without = [f"without {x['typed']}" for x in names if x["name"] in less]                # "A without B" is not A + B: B is said back, and only A is looked up
    if len(without) < len(names):
        names = [x for x in names if x["name"] not in less]
    else:
        without = []
    words = [w if isinstance(w, str) else tokens[w] for w in rest]
    bare = [w for w in words if _NUMBER.fullmatch(w)]
    packs = [s for s in dict.fromkeys(spare) if not s.endswith(" ml") and not (s.endswith(" g") and float(s[:-2].strip("<>")) >= 5)]                # "60 ml" and "15 g" are the size of a bottle and a tube
    placed = False
    if len(names) == 1 and packs:
        kept = [s for s in (names[0]["strength"], *packs) if s]
        names[0]["strength"] = "/".join(dict.fromkeys(s.strip("<>") if len(kept) > 1 else s for s in kept))
    elif len(names) > 1:
        tail, series = names[-1]["strength"] or "", []
        if re.search(r"/\d", tail) and not any(x["strength"] for x in names[:-1]):         # "glimepiride + metformin 1 mg/500 mg"
            series = re.split(r"/(?=\d)", tail)
        elif not any(x["strength"] for x in names) and len(bare) + len(spare) == len(names) and "/" in words:        # "2/15/850 mg"
            series = [v + " mg" for v in re.findall(r"\d+(?:\.\d+)?", re.search(r"\d[\d./\s]*", t)[0])]
        if len(series) == len(names):                                                    # one amount for each name, in their order, unless all may be strengths of the last one
            has = lambda x, s: s.endswith(" mg") and float(s[:-3]) in printed.get(x["name"], ())
            placed = all(has(x, s) for x, s in zip(names, series)) or not all(has(names[-1], s) for s in series)
            if placed:
                for x, s in zip(names, series):
                    x["strength"] = s if s.split(" ", 1)[1] in units.get(x["name"], ()) else None
    loose = [float(low[k].strip("<>")) for k in rest if isinstance(k, int) and names and k > first and is_number(k) and at(k + 1) not in COUNTED and not is_count(k)]
    if not placed and (len(names) > 1 and packs or any(n >= 19 or unsaid for n in loose)):      # an amount that belongs to nobody: none of the others is sure. "200 mg 10" is a count
        for x in names:
            x["strength"] = None
    line = " ".join(words)
    for rx, plain in PLAIN:
        line = rx.sub(plain, line)
    q = parse_query({"text": line, "age": age, "ages": ages, "plain": True}, {})
    spread = next((low[k] for k in rest if names and isinstance(k, int) and k >= end and low[k] in ("gel", "soap") and at(k + 1) not in JOINS), None)      # "vitamin E soap for back pain": not at the end, where check() takes it for the form
    left = {w.lower().strip("-.%") for x in q["ingredients"] for w in x["typed"].split()}
    unknown, joined, pressed, alone = [], [], [], []
    only = not names and sum(any(c.isalpha() for c in low[k]) and low[k] not in UNITS and not _FORM.fullmatch(low[k]) for k in rest) == 1      # nothing else in the line can be the name
    for k in rest:
        w = k if isinstance(k, str) else low[k]
        if isinstance(k, str) or w in unknown or not any(c.isalpha() for c in w) or w in STOP or w in PRINTED or w in SLOW or w in UNITS or w in OTHER_UNITS or w.strip("-.%") not in left:
            continue
        n = k + 1 + is_number(k + 1)                                                      # "oflox 200 + ..." and "oflox 200 mg + ..."
        amount = n > k + 1 and at(n) in UNITS
        sides = (at(k - 1) if k > 1 else "", at(n + amount)) if names else ()
        if (w in SALTS or names and _FORM.fullmatch(w)) and "+" not in sides or len(w) == 1 and not names:      # "... + magnesium" is an ingredient, "(as sodium)" is not, and a second form ("ointment drops") is no name
            continue
        unknown.append(w)
        if amount or any(s in JOINS for s in sides):
            joined.append(w)
        if "+" in sides:
            pressed.append(w)
        if w in ORDINARY and not isinstance(k, str):
            last = not at(n + amount) or bool(_FORM.fullmatch(at(n + amount)))
            if only or amount and (not names or at(k - 1) in JOINS) or last and k - 2 in closes and at(k - 1) in ("and", "&", "plus", "aur", "और", ",") or last and at(k - 1) in JOINS and _FORM.fullmatch(at(n + amount)) or (
                    w in _OF_CLASS and last and k - 1 in closes and not _OF_CLASS[w].search(names[-1]["name"])):
                alone.append(w)
    for heard in offers:                                                                 # what sounds nearly like a name counts as one word
        unknown = [w for w in unknown if w not in heard.lower().split()] + [heard]
        joined.append(heard)
    unknown, joined = unknown + without, joined + without
    printed_forms, counts = kits.get(frozenset(x["name"] for x in names), (None, None))
    forms, said_kit = [_kind(w) for w in low if _FORM.fullmatch(w)], q["kit"] or bool(counts) and packs_of(typed) == counts
    each = counts is not None and not any(x["strength"] for x in names) and not _NO_KIT.search(typed) and len(forms) >= len(names) and set(forms) <= (printed_forms or {"tablet", "capsule"}) and all(      # a number of strips, a strength or a dose beside a name: these are packs of their own
        isinstance(k, str) or low[k] in MARKS | JOINS | _ASKS or _FORM.fullmatch(low[k]) or BANNED.fullmatch(low[k]) for k in rest)
    kit = counts is not None and (said_kit or each)
    form = "kit" if kit and (said_kit or printed_forms) else q["form"] or spread
    if form in (None, "kit") and not kit and _ANY_ROUTE.search(typed) and by_mouth([x["name"] for x in names], registry["entries"]):
        form = "oral"
    return {"names": names, "unknown": unknown, "joined": joined, "pressed": pressed, "alone": alone, "apart": apart, "offers": offers, "kit": kit, "form": form,
            "release": q["release"], "coat": q["coat"], "age": q["age"], "ages": q["ages"], "species": q["species"], "animal": q["animal"], "child": q["child"]}


def near(word, registry):
    """Up to three names we know that are close to this word."""
    if len(word) < 5:
        return []
    known = _facts(registry)[0]
    pool = {**{n: n for n in known}, **registry["aliases"]}
    found = sorted((d, n) for k, n in pool.items() if (d := distance(word, k)) <= (1 if len(word) < 7 else 2))
    return list(dict.fromkeys(n for _, n in found))[:3]


def strange(product):
    """Words beside the medicine that we do not understand and that are on no list of ordinary words. They may be part of the product, so they are never dropped: they are said back."""
    of_a_class = lambda w: w in CLASSES or any(i["name"] in GROUP_NAMES for i in parse_query(w, {})["ingredients"])      # "gel" and "kit" are no ingredient at all
    return [w for w in product["unknown"] if w not in ORDINARY or w in product["pressed"] or w in product["alone"] or w in product["joined"] and of_a_class(w)]


def doubtful(product, line, registry):
    """Strange words that are probably names: joined to the product, close to a name we know, or next to a name in a short line."""
    brief = product["names"] and len(line.split()) <= 5
    return [w for w in strange(product) if brief or w in product["joined"] or near(w, registry)]


def look_up(product, extra, registry, on=None):
    """check() for what read() found. `extra` are the words that may be names we do not know."""
    names = [{"name": x["typed"], "strength": x["strength"]} for x in product["names"]] + [{"name": w, "strength": None} for w in extra]
    for n in names:                                                                      # ">100 mg" is "above 100 mg" for the lookup
        if n["strength"] and n["strength"][0] in "<>":
            n["strength"] = ("above " if n["strength"][0] == ">" else "below ") + n["strength"][1:]
    a = check({"ingredients": names, "odd": extra, **{k: product[k] for k in ("form", "release", "coat", "age", "ages", "species", "animal")}}, registry, on)
    for word, offered in product["offers"].items():
        if word in a["suggestions"]:
            a["suggestions"][word] = offered
    return a


def known_part(product, registry, on=None):
    """check() for the names we know in a line that also holds one we do not, when an order stops them. The word we do not know must never hide a ban."""
    a = look_up({**product, "offers": {}}, [], registry, on) if product["names"] else None
    return a if a and a["result"] == "MATCH" and a["status"] in ACTIVE[:2] else None


def stopped_anyway(text, registry, on=None):
    """check() for the product in a question about a dose or side effects, when an order stops it. None: only the advice is given.
    "Oxytetracycline syrup for cough" asks nothing about a dose: there an open question and a name we do not know are said too."""
    use = for_use(text)
    found = read(text if use else asked_about(text), registry)
    odd = strange(found)
    if not found["names"] or found["apart"] and not use:
        return None
    a = look_up(found, odd, registry, on)
    if odd and not use and a["result"] != "MATCH" and not known_part(found, registry, on):
        return None
    return a if a["result"] == "MATCH" and a["status"] in ACTIVE[:2] or odd and not use or use and a["result"] != "NOT_FOUND" and (a["ask"] or a["result"] != "CONDITIONAL") else None


def asked_about(text):
    """The line without the words about dose and side effects. A bar stands for them: "nimesulide instead of paracetamol" does not join the two."""
    return BODY.sub(" | ", ADVICE.sub(" | ", text))


def for_use(text):
    """Is it only said what the product is for? "Tablet for fever" beside a name is no question about a dose."""
    return not ADVICE.search(_DOSE_PACK.sub(" ", text)) and not BODY.search(FOR_USE.sub(" ", text))


# ---- dates in a question ----------------------------------------------------------------------------------------------------------
_MONTHS = {m: i for i, names in enumerate((
    "january jan जनवरी janvari", "february feb फरवरी farvari", "march mar मार्च", "april apr अप्रैल", "may मई", "june jun जून joon", "july jul जुलाई julai", "august aug अगस्त agast",
    "september sep sept सितंबर सितम्बर sitambar", "october oct अक्टूबर अक्तूबर aktubar", "november nov नवंबर नवम्बर navambar", "december dec दिसंबर दिसम्बर disambar"), 1) for m in names.split()}
_MON = "(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + ")" + _E
_NO_UNIT = r"\s*(?:%|(?:mgs?|mcg|ug|µg|g|gms?|ml|iu|i\.u|sp|units?|million)(?![a-z]))"
# What written_days() leaves: a day as 2024-06-15, a month as "june 2024", and a year alone.
_DATE = re.compile(rf"(?<![\w./-])(\d{{4}})-(\d\d)-(\d\d)(?![\w-])|{_B}({_MON})\s+(\d{{4}})(?!\d)|(?<![\w.])((?:1[89]|20)\d\d)(?!\w|\.\d|{_NO_UNIT})", _RX)
# A day that belongs to the pack ("Mfg. 05/2025", "expired in May 2026", "made in India 2025") says nothing about the day that is asked for.
_PACK_DAY = re.compile(_B + r"(?:(?:mfg|mfd|mfr|mkd|pkd|manufactur(?:e|ed|ing)|pack(?:ed|ing)|produc(?:ed|tion)|exp(?:iry|ires?|ired|iring)?|best before|use (?:before|by)|एक्सपायरी|समाप्ति|निर्माण|(made|printed))" + _E + _N
                       + r"(?:(?:date|dt|day|month|year|on|by|no|is|was|in|of|the|before|till|until|up ?to|india)" + _E + _N + r")*|(?:valid(?:ity)?|batch|lot|b\.?\s?no)" + _E + _N
                       + r"(?:(?:date|dt|on|by|no|is|till|until|up ?to)" + _E + _N + r")*)(?:\d{1,2}[./-])?$", _RX)
_RULES = _w(r"orders?|notifications?|rules?|bans?|changes?|lists?|आदेश|आदेशों")
# Words that only say that a day follows. They go with the day: "दिनांक" is on every Hindi bill and is no name of a medicine.
_DAY_LABEL = re.compile(_B + r"(?:as\s+(?:of|on)|दिनांक|दि\.?|ता\.?|तारीख|सन्?|w\.?\s?e\.?\s?f\.?|dated?|dt\.?)[\s.:-]*$", _RX)
_SPANS = r"(days?|weeks?|months?|years?|yrs?|din|hafte|hafta|mahi?n[ea]|sa+l|दिनों|दिन|हफ्ते|हफ्ता|हफ्तों|सप्ताह|महीनों|महीने|महीना|सालों|साल|वर्षों|वर्ष)"
_AGO = re.compile(_B + r"(?:last|past|previous|pich?h?l[aei]|पिछले|पिछली|पिछला|बीते)\s+(?:(\d{1,3}|one|two|three|six|ek|do|teen|एक|दो|तीन|छह|छः)\s+)?"
                  + _SPANS + _E, _RX)
_WAS = r"\s+(?:ago|back|pe?hle|pahle|पहले|पूर्व)" + _E
_NUMBERS = "an?|one|two|three|four|five|six|ten|ek|do|teen|cha+r|pa+nch|एक|दो|तीन|चार|पाँच|पांच|छह|छः|दस"
_LONG_AGO = re.compile(r"(?<![\w\u0900-\u097F./-])(?:(\d{1,3})\s*|(" + _NUMBERS + r")\s+)" + _SPANS + _WAS, _RX)
_THIS = re.compile(_B + r"(?:this|is|इस)\s+(year|month|week|sa+l|mahi?ne|hafte|साल|वर्ष|महीने|हफ्ते|सप्ताह)" + _E, _RX)
_FROM_BEFORE, _FROM_AFTER = re.compile(r"(?:since|from|after|post|between)" + _N + r"(?:the\s+)?$", _RX), re.compile("^" + _N + r"(?:ke|के)?\s*(?:se|से|ba+d|बाद|onwards?|and later)" + _E, _RX)
_TO_BEFORE, _TO_AFTER = re.compile(r"(?:before|until|till|up\s?to|by)" + _N + r"(?:the\s+)?$", _RX), re.compile("^" + _N + r"(?:tak|तक|se\s+pe?hle|से\s+पहले)" + _E, _RX)
_COUNT = {"one": 1, "two": 2, "three": 3, "six": 6, "ek": 1, "do": 2, "teen": 3, "एक": 1, "दो": 2, "तीन": 3, "छह": 6, "छः": 6,
          "a": 1, "an": 1, "four": 4, "five": 5, "ten": 10, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "चार": 4, "पाँच": 5, "पांच": 5, "दस": 10}


def _month_end(y, m):
    return date(y + m // 12, m % 12 + 1, 1) - timedelta(1)


def _back(day, n, unit):
    """The day n units before."""
    u = unit.lower()
    if u[0] in "dद":
        return day - timedelta(n)
    if u[0] in "whहस" and not u.startswith(("sa", "सा")):
        return day - timedelta(7 * n)
    months = day.year * 12 + day.month - 1 - (n * 12 if u[0] in "ysसव" else n)
    y, m = divmod(months, 12)
    return date(y, m + 1, min(day.day, _month_end(y, m + 1).day))


def _of_the_pack(before):
    """Does the text in front of a day say that it is a day of the pack? "Orders made in 2018" speaks of orders."""
    m = _PACK_DAY.search(before)
    return bool(m) and not (m[1] and _RULES.search(before))


def period(text, base):
    """({from, to, open, asked}, the text without the dates) or (None, text). `open`: it said since or after. `asked`: a word such as "on" or "in" makes it the day of the question."""
    today, m = date.fromisoformat(base), _LONG_AGO.search(text)
    if m:                                                                   # "2 years ago" is one day; "the last 2 years" are all the days since
        then = _back(today, int(m[1]) if m[1] else _COUNT[m[2].lower()], m[3]).isoformat()
        return {"from": then, "to": then, "open": False, "asked": True}, text[:m.start()] + " " + text[m.end():]
    m = _AGO.search(text)
    if m:
        n = _COUNT.get((m[1] or "").lower()) or int(m[1] or 1)
        return {"from": _back(today, n, m[2]).isoformat(), "to": None, "open": True, "asked": True}, text[:m.start()] + " " + text[m.end():]
    m = _THIS.search(text)
    if m:
        first = m[1].lower()[0]
        start = base[:4] + "-01-01" if first in "ysसव" and m[1] != "सप्ताह" else base[:8] + "01" if first in "mम" else _back(today, 1, "week").isoformat()
        return {"from": start, "to": None, "open": True, "asked": True}, text[:m.start()] + " " + text[m.end():]
    found, spans = [], []
    for m in _DATE.finditer(text):
        g = m.groups()
        try:
            if g[0]:
                a = b = date(int(g[0]), int(g[1]), int(g[2]))
            elif g[3]:
                a = date(int(g[4]), _MONTHS[g[3].lower()], 1)
                b = _month_end(a.year, a.month)
            else:
                a, b = date(int(g[5]), 1, 1), date(int(g[5]), 12, 31)
        except ValueError:
            continue
        before, after = text[:m.start()], text[m.end():]
        label = _DAY_LABEL.search(before)
        spans.append((label.start() if label else m.start(), m.end()))
        count = g[5] and not (_DAY_NEAR[0].search(before) or _DAY_NEAR[1].match(after)) and (g[5] == "2000" or _FORM.match(after.strip()))       # "2000 injection" is no year
        if not count and not _of_the_pack(before):
            found.append((m.start(), m.end(), a, b))
    rest = "".join(text[x:y] + " " for x, y in zip([0] + [s[1] for s in spans], [s[0] for s in spans] + [len(text)])) if spans else text
    if not found:
        return None, rest
    start, end, a, b = found[0]
    before, after = text[:start], text[end:]
    if len(found) > 1:
        return {"from": a.isoformat(), "to": found[1][3].isoformat(), "open": False, "asked": True}, rest
    lead = _FROM_BEFORE.search(before)
    if lead or _FROM_AFTER.match(after) and not _TO_AFTER.match(after):
        later = re.match(r"after|post", lead[0], _RX) if lead else re.search(r"ba+d|बाद|later", _FROM_AFTER.match(after)[0], _RX)
        return {"from": (b + timedelta(1) if later else a).isoformat(), "to": None, "open": True, "asked": True}, rest
    trail = _TO_BEFORE.search(before)
    if trail or _TO_AFTER.match(after):
        earlier = re.match("before", trail[0], _RX) if trail else re.search(r"pe?hle|पहले", _TO_AFTER.match(after)[0])
        return {"from": None, "to": (a - timedelta(1) if earlier else b).isoformat(), "open": False, "asked": True}, rest
    return {"from": a.isoformat(), "to": b.isoformat(), "open": False, "asked": bool(_DAY_NEAR[0].search(before) or _DAY_NEAR[1].match(after))}, rest


# ---- a day as people write it, in the one spelling that period() reads
_MON_ANY = "(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")(?![A-Za-z\u0900-\u097F])"
_MON_SURE = "(?:" + "|".join(sorted((m for m in _MONTHS if m != "may"), key=len, reverse=True)) + r")(?![A-Za-z\u0900-\u097F])"        # "may" is a verb too
_ST = r"(?:\s?(?:st|nd|rd|th))?"
_AFTER_DAY = r"(?![\d/-]|\.\d|" + _NO_UNIT + ")"
_YEAR = r"((?:19|20)\d\d)"
_YMD = re.compile(r"(?<![\w./-])(\d{4})([./-])(\d{1,2})\2(\d{1,2})" + _AFTER_DAY, _RX)
_YYYYMMDD = re.compile(r"(?<![\w.,/-])" + _YEAR + r"(0[1-9]|1[0-2])([0-3]\d)" + _AFTER_DAY, _RX)
_DMY = re.compile(r"(?<![\w./-])(\d{1,2})\s?([./-])\s?(\d{1,2})\s?\2\s?((?:19|20)\d\d|\d\d)" + _AFTER_DAY, _RX)      # the same sign twice: "7.5/1000 mg" are two strengths
_D_MON_Y = re.compile(r"(?<![\w./-])(\d{1,2})" + _ST + r"[\s.,/-]*(?:of\s+)?" + _MON_ANY + r"[\s.,'/-]*(\d{4}|\d\d)" + _AFTER_DAY, _RX)
_MON_D_Y = re.compile(_B + _MON_ANY + r"[\s.]*(\d{1,2})" + _ST + r"[\s,]+(\d{4}|'\d\d)" + _AFTER_DAY, _RX)
_Y_MON_D = re.compile(r"(?<![\w./-])" + _YEAR + r"[\s,./-]+" + _MON_ANY + r"[\s.-]*(\d{1,2})" + _ST + _AFTER_DAY, _RX)
_Y_MON = re.compile(r"(?<![\w./-])" + _YEAR + r"[\s,./-]+(?:(" + _MON_SURE + r")(?!\s*\d)|(may|मई)(?=\s*(?:[?.,;।]|$|(?:में|को|me|mein|ko)" + _E + ")))", _RX)
_DDMMYYYY = re.compile(r"(?<![\w.,/-])(\d\d)(\d\d)" + _YEAR + _AFTER_DAY, _RX)
_D_M_Y = re.compile(r"(?<![\w./-])(\d{1,2})\s+(\d{1,2})\s+" + _YEAR + _AFTER_DAY, _RX)
_FY = re.compile(r"(?:(?<![\w\u0900-\u097F])(f\.?\s?y\.?|(?:financial|fiscal)\s+year|वित्त(?:ीय)?\s+वर्ष)[\s.:-]*)?(?<![\w./-])(?:" + _YEAR + r"|(\d\d))(?:\s?[–/-]\s?((?:19|20)\d\d|\d{1,2}))?" + _AFTER_DAY, _RX)
_M_Y = re.compile(r"(?<![\w./-])(\d{1,2})\s?[/-]\s?" + _YEAR + _AFTER_DAY + r"|(?<![\w./-])(\d\d)\." + _YEAR + _AFTER_DAY, _RX)
_MM_YY = re.compile(r"(?<![\w./-])(0[1-9])\s?[/-]\s?(\d\d)" + _AFTER_DAY, _RX)                       # "05/27" on a pack: with the zero it is no strength
_MON_Y = re.compile(_B + _MON_ANY + r"\s?[-'.,/]\s?'?((?:19|20)\d\d|\d\d)" + _AFTER_DAY, _RX)
_IN_MON_Y = re.compile(r"(?<![\w\u0900-\u097F])((?:in|during|year)\s+)" + _MON_ANY + r"\s+'?(\d\d)" + _AFTER_DAY, _RX)
_SHORT_YEAR = re.compile(r"(?<![\w\u0900-\u097F])((?:in|of|since|from|before|after|until|till|year)\s+)['’](\d\d)" + _AFTER_DAY, _RX)
_PART_OF_YEAR = re.compile(r"(?<![\w\u0900-\u097F])(?:early|mid|middle\s+of|late|(?:beginning|start)\s+of)[\s-]+(?:the\s+year\s+)?(?:" + _MON_ANY + r"[\s,.-]*)?" + _YEAR + "(?!\\d)|(?<!\\d)" + _YEAR + r"\s+(?:की|के|ke|ki)\s+(?:शुरुआत|शुरू|शुरु|बीच|मध्य|shuru\w*|beech)" + _E, _RX)
_BESIDE_YEAR = re.compile(r"(?<![\w./-])\d{1,2}[\s,./-]+" + _YEAR + _AFTER_DAY, _RX)
_LONE_M_Y = re.compile(r"(?<![\w./-])(?:0?[1-9]|1[0-2])-[12]\d(?=\s*[?.।]*\s*$)", _RX)
_JOINED = re.compile(r"[+,;&]|" + _B + "(?:and|with|plus|aur|और|एवं|तथा)" + _E, _RX)      # what stands between two names
_SPAN_OF_AGES = _w(r"ages?|aged|years?|yrs?|old|child(?:ren)?|kids?|umar|umra?|sa+l|उम्र|साल|वर्ष|बच्च[ाेोीं]*")
_BILLED = r"(?:bill(?:ed)?|invoice|receipt|sold|bought|purchased?|बिल)"
_NO_YEAR = re.compile(r"(?<![\w./-])\d{1,2}" + _ST + r"[\s-]*(?:of\s+)?" + _MON_SURE + "|" + _B + _MON_SURE + r"\s*\d{1,2}" + _ST + _AFTER_DAY + "|"
                      + _B + r"on\s+(?:\d{1,2}" + _ST + r"\s*(?:of\s+)?may|may\s+\d{1,2})" + _E + "|" + r"(?<![\w./-])\d{1,2}(?:st|nd|rd|th)\s+(?:of\s+)?may" + _E + "|"
                      + _B + r"(?:(?:since|after|before|until|till|by|from)\s+may\s+\d{1,2}" + _E + r"|may\s+\d{1,2}(?=\s*[?.।]*\s*$))|"
                      + _B + r"(?:in|since|after|before|until|till|during)\s+" + _MON_ANY + r"(?!\s*\d)|" + _B + _MON_SURE + r"\s+(?:में|से|तक|को|me|mein|se|tak|ko)" + _E + "|"
                      + _B + r"(?:on|dated?|dt|दिनांक|" + _BILLED + r"(?:\s+(?:of|on|dated?|dt|का|की|दिनांक))?)" + _E + r"[\s.:]*\d{1,2}[./-]\d{1,2}" + _AFTER_DAY + r"|(?<![\w./-])\d{1,2}[./-]\d{1,2}(?=\s*(?:ko|को)" + _E + ")", _RX)
_SOME_AGO = re.compile(r"(?:(?<![\w\u0900-\u097F])(?:some|(?:a\s+)?few|many|several|(?:a\s+)?couple\s+of|kuch|kai|कुछ|कई|" + _NUMBERS + r"|\d+(?:\s*(?:-|to|से)\s*\d+)?)\s+)?(?<![\w\u0900-\u097F])" + _SPANS + _WAS, _RX)
_HALF_AGO = re.compile(r"(?<![\w\u0900-\u097F./-])(?:(\d{1,2}|" + _NUMBERS + r")\s+(?:(years?|yrs?|months?)\s+and\s+a\s+half|(?:and\s+a\s+half|1/2)\s+(years?|yrs?|months?))|(\d{1,2})\.5\s*" + _SPANS + r"|(d[ae]dh|derh|a?dha+i|डेढ\u093c?|ढाई)\s+" + _SPANS
                       + r"|(?:sa+d(?:h)?e|साढ\u093c?े)\s+(\d{1,2}|" + _NUMBERS + r")\s+" + _SPANS + r"|half\s+an?\s+(year|month))(" + _WAS + ")", _RX)
_ODD_MONTH = re.compile(r"(?:(?<![\w./-])(\d{1,2})" + _ST + r"[\s.,-]*(?:of\s+)?)?(?<![A-Za-z\u0900-\u097F])([A-Za-z\u0900-\u097F]{3,11})[\s.,'-]*(?:19|20)\d\d" + _AFTER_DAY, _RX)
_TWO_MONTHS = re.compile(rf"(?<![\w\u0900-\u097F]){_MON}\s+\d{{4}}\s+{_MON}\s+\d{{4}}(?!\w)", _RX)
_GLUED = re.compile(r"(?<![a-z])(exp|mfg|mfd|pkd|mkd|dt|dtd|on)\.?(?=\d)", _RX)
_MAY27 = re.compile(r"(?<![a-z-])(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?=\d\d(?![\w.]))", _RX)
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()
_ORDINAL = r"(?:(twenty|thirty)[\s-]+)?(" + "|".join([*_ORDINALS, "thirtieth", "पहली", "pe?hli"]) + ")"
_ORDINAL_DAY = re.compile(_B + _ORDINAL + r"\s+(?:of\s+)?(?=" + _MON_SURE + r"|(?:may|मई)[\s,.]*\d)|" + _B + _MON_ANY + r"\s+(?:the\s+)?" + _ORDINAL + r"(?=[\s,]+(?:19|20)\d\d)", _RX)
_DAY_NEAR = (re.compile(_B + r"(?:on|in|at|dated?|dt|of|since|from|after|before|until|till|up ?to|by|between|as|year|during|दिनांक|दि|ता|तारीख|सन्?|साल|w\.?\s?e\.?\s?f|" + _BILLED + ")" + _N + "$", _RX),
             re.compile("^" + _N + r"(?:को|से|तक|में|का|की|के|ko|se|tak|me|mein|ka|ki|ke)" + _E, _RX))


def _nearly_a_month(word, day_before):
    """ "Agust", "Setember", "अगसत": a month with a letter or two wrong. Read as no month at all, "5 Agust 2018" would be the whole of 2018."""
    w = word.lower()
    return w not in STOP and w not in ORDINARY and w not in _MONTHS and any(
        m[0] == w[0] and distance(w, m) <= (2 if len(m) > 4 else 1 if day_before else 0) for m in _MONTHS)


def _half_ago(m):
    """ "A year and a half ago" and "डेढ़ साल पहले" are 18 months ago."""
    n, u1, u2, n2, u3, half, u4, n3, u5, u6, was = m.groups()
    count = _COUNT.get((n or n2 or n3 or "").lower()) or int(n or n2 or n3 or (0 if u6 else 1 if half[:2] in ("de", "da", "डे") else 2))
    unit = (u1 or u2 or u3 or u4 or u5 or u6).lower()
    return f"{count * 12 + 6} months{was}" if unit[0] in "ysसव" and unit != "सप्ताह" else f"{count * 30 + 15} days{was}" if unit[0] in "mम" else m[0]


def _ordinal(m):
    tens, word, month, tens2, word2 = m.groups()
    word, tens = (word or word2).lower(), (tens or tens2 or "").lower()
    n = _ORDINALS.index(word) + 1 if word in _ORDINALS else 30 if word == "thirtieth" else 1
    n += {"twenty": 20, "thirty": 30}.get(tens, 0)
    return f"{month} {n}" if month else f"{n} "


def written_days(text):
    """(text with every day as 2024-06-15 and every month as "june 2024", the first day that cannot be read or None). A day of the pack, after "exp" or "mfg", is taken out.
    A day that does not exist, or one without a year, is never dropped without a word: the answer would be for today and look like the answer for that day."""
    odd = []

    def real(y, m, d):
        try:
            return date(int(y), int(m), int(d)).isoformat() if 1900 <= int(y) <= 2099 else None
        except ValueError:
            return None

    def full(y):                                                            # "24" is 2024 and "94" is 1994
        y = y.lstrip("'")
        return y if len(y) == 4 else ("20" if int(y) < 70 else "19") + y

    def turn(rx, make):
        nonlocal text

        def one(m):
            if _of_the_pack(m.string[:m.start()]):
                return " "
            made = make(m)
            if made is None:                                                # not a day at all: "40/5/12"
                return m[0]
            if not made:
                odd.append(m[0].strip(" .,"))
            return f" {made or ''} "
        text = rx.sub(one, text)

    def numbers(m):                                                         # two figures for the year are no day when they cannot be one, or when they may be the strengths of three names
        before = m.string[:m.start()]
        if len(m[4]) == 2 and not _DAY_NEAR[0].search(before):
            if int(m[1]) > 31 or int(m[3]) > 12 or not (_DAY_NEAR[1].match(m.string[m.end():]) or _SOME_AMOUNT.search(m.string)) and len(_JOINED.findall(before)) == 2:
                return None
        return real(full(m[4]), m[3], m[1]) or ""

    def years(m):                                                           # "2018-19" is the year from April to March, "2016-05" is May 2016
        said, y, short, end = m.groups()
        if not said and (short or not end):
            return None
        y = int(y or full(short))
        if end and int(full(end) if len(end) > 1 else 0) == y + 1:
            return f"{y}-04-01 {y + 1}-03-31"
        return None if end and len(end) == 4 and not said else month(int(end), str(y)) if end and not said and 1 <= int(end) <= 12 else ""

    month = lambda n, y: f"{list(_MONTHS)[list(_MONTHS.values()).index(n)]} {full(y)}"
    text = _ORDINAL_DAY.sub(_ordinal, _HALF_AGO.sub(_half_ago, _GLUED.sub(r"\1 ", _MAY27.sub(r"\1/", text))))
    turn(_PART_OF_YEAR, lambda m: "")                                       # "early 2016" is no day, and the last day of that year may have another answer
    turn(_YMD, lambda m: (real(m[1], m[3], m[4]) or "") if m[1][:2] in ("19", "20") else None)
    turn(_FY, years)
    turn(_YYYYMMDD, lambda m: real(m[1], m[2], m[3]))
    turn(_DMY, numbers)
    turn(_D_MON_Y, lambda m: real(full(m[3]), _MONTHS[m[2].lower()], m[1]) or "")
    turn(_MON_D_Y, lambda m: real(full(m[3]), _MONTHS[m[1].lower()], m[2]) or "")
    turn(_Y_MON_D, lambda m: real(m[1], _MONTHS[m[2].lower()], m[3]) or "")
    turn(_Y_MON, lambda m: month(_MONTHS[(m[2] or m[3]).lower()], m[1]))
    turn(_DDMMYYYY, lambda m: real(m[3], m[2], m[1]))
    turn(_D_M_Y, lambda m: real(m[3], m[2], m[1]) or "")
    turn(_M_Y, lambda m: month(int(m[1] or m[3]), m[2] or m[4]) if 1 <= int(m[1] or m[3]) <= 12 else "" if _DAY_NEAR[0].search(m.string[:m.start()]) else None)
    turn(_MM_YY, lambda m: month(int(m[1]), m[2]))
    turn(_MON_Y, lambda m: month(_MONTHS[m[1].lower()], m[2]))
    turn(_IN_MON_Y, lambda m: m[1] + month(_MONTHS[m[2].lower()], m[3]))
    turn(_SHORT_YEAR, lambda m: m[1] + full(m[2]))
    turn(_ODD_MONTH, lambda m: "" if _nearly_a_month(m[2], m[1]) else None)
    turn(_NO_YEAR, lambda m: "")
    turn(_BESIDE_YEAR, lambda m: "")                                        # "15 2016": something beside the year was meant to be a part of the day
    turn(_LONE_M_Y, lambda m: None if _JOINED.search(m.string[:m.start()]) or _SPAN_OF_AGES.search(m.string) else "")
    turn(re.compile(_B + _MON_ANY, _RX), lambda m: None)                    # "EXP DEC": the month of the pack, not diethylcarbamazine
    turn(_SOME_AGO, lambda m: None if _LONG_AGO.match(m[0]) else "")
    turn(_TWO_MONTHS, lambda m: None if _DAY_NEAR[0].search(m.string[:m.start()]) else " ")        # "05/25 04/27": made and expires
    return text, odd[0] if odd else None


_A_DAY = rf"(\d{{4}}-\d\d-\d\d|{_MON}\s+\d{{4}}|(?:19|20)\d\d)(?![\w-]|\.\d)"
_OWN_DAY = (re.compile(rf"§[\s,.;:()\[\]-]*(?:(of|dated?|dt|दिनांक|year|साल)" + _E + r")?[\s,.:(-]*" + _A_DAY + r"(?!\s*(?:को|में|से|तक|ko|me|mein|se|tak)" + _E + ")", _RX),
            re.compile(r"(?<![\w.-])" + _A_DAY + r"\s*(का|के|की|ka|ke|ki)\s*§", _RX))


def opened(text, registry):
    """(the line without bill text and with every day written out, the first day that nobody can read, the order number it names or None).
    A day right behind the number, or after "of" and "dated", is the day of the order: {number, year, more}. Any other day is the day of the question and stays in the line."""
    found = list(_ORDER_NO.finditer(text))
    if not found:
        return (*written_days(without_bill(text)), None)
    numbers = list(dict.fromkeys(("GSR" if m["g"] else "SO", int(m["n"])) for m in found))
    order = {"number": numbers[0], "year": None, "more": len(numbers) > 1}
    line, odd = written_days(without_bill(_ORDER_NO.sub(" § ", text)))
    for rx, d, mark in ((_OWN_DAY[0], 2, 1), (_OWN_DAY[1], 1, 2)):
        m = rx.search(line)
        year = m and re.search(r"(?:19|20)\d\d", m[d])[0]
        if m and (m[mark] or order_days_of(registry, numbers[0], m[d] if m[d][4:5] == "-" else year)):
            order["year"], line = year, line[:m.start()] + " " + line[m.end():]
            break
    return line.replace("§", " "), odd, order


def order_days_of(registry, number, year=None):
    """The days on which orders with this number came out."""
    return sorted({made_on(via) if via else e["date"] for e in registry["entries"] if (via := numbered_in(e, number, year)) is not None})


def printed(order):
    return f"{'.'.join(order['number'][0])}. {order['number'][1]}(E)"


def by_number(order, product, registry, on=None):
    """check() for the order number in a line, or None when the line is about a medicine and the number only stands beside it: "SO No. 4512" on a bill is a sales order."""
    names, entries = {x["name"] for x in product["names"]}, registry["entries"]
    if names:
        entries = [e for e in entries if numbered_in(e, order["number"], order["year"]) is not None and names <= {i["name"] for i in e["ingredients"]}]
        if not entries or product["form"] or any(x["strength"] for x in product["names"]):
            return None
    return check(f"{printed(order)} {order['year'] or ''}", {**registry, "entries": entries}, on)


def beside_number(order, a, registry, lang):
    """What is said about the number when the answer is about the medicine."""
    held = [e["id"] for e in registry["entries"] if numbered_in(e, order["number"]) is not None]
    return "" if any(m["id"] in held for m in a["matches"]) else _fill(SAY["other_order" if held else "not_read"], lang, no=printed(order))


_ONE_PRODUCT = _w(r"contain(?:s|ing)?|composition|each|kits?|combi(?:pack|kit|nations?|ned)?|mixtures?|fdcs?|किट")
_PARENTERAL, _LIQUID_ORAL = _w("parenterals?"), _w(r"liquid\s+orals?")
_ITEM = re.compile(r"(?<!\S)\d{1,2}[.)]\s*(?=[a-z\u0900-\u097F])", _RX)
_BETWEEN = re.compile(r"[,&|]|/(?!\s*(?:[wv]|tab(?:let)?|cap(?:sule)?)(?![a-z]))|" + _B + "(?:and|aur|और|एवं|तथा)" + _E + "|" + _FORM.pattern + r"\s+(?=[^\W\d]{3})", _RX)      # or only a form word: "A tablet B tablet"


def products(line, registry):
    """The products of a line that names several, each with its own form word or on its own line: "A tablet, B syrup", "A tab; B tab", "1. A 2. B". [] for one product.
    Read as one, two ordinary medicines look like a banned combination, and a banned product is not found."""
    line = _PARENTERAL.sub("injection", _LIQUID_ORAL.sub("oral liquid", _NO_KIT.sub(" ", line)))
    one_pack = _KIT_SAID.sub(" ", line)
    if one_pack != line and not _ONE_PRODUCT.search(one_pack):                                      # "kit of A + B and C + D", unless one order names all of them together
        found = read(line, registry)
        return [] if found["kit"] or known_part(found, registry) else packs_in_kit(line, lambda s: read(s, registry)["names"])
    listed = len(_ITEM.findall(line)) > 1 or bool(re.search(r"\S\s+[2-9][.)]\s*[a-z\u0900-\u097F]", line, _RX)) and bool(_FORM.search(line))
    if _ONE_PRODUCT.search(line) or not listed and not re.search("[¶;]", line) and not (_FORM.search(line) and _BETWEEN.search(line)):
        return []
    line = re.sub(r"\s*¶\s*(?=[+&,/(])|(?<=[+&,/])\s*¶\s*", " ", _ITEM.sub(" ¶ ", line) if listed else line)
    behind = lambda s: any(m.start() for m in _FORM.finditer(s.strip()))              # "tab. A, B tablet" is one product
    named = lambda s: bool((found := read(s, registry))["names"] or any(w not in ORDINARY for w in found["unknown"]))
    parts = [s.strip() for s in re.split("[¶;]", line) if s.strip()]
    parts = [s for s in parts if named(s)] if len(parts) > 1 else []
    if len(parts) > 1 and (listed or any(_FORM.search(s) for s in parts[:-1]) or any("+" in s for s in parts)):       # "A 325 mg; B 0.25 mg tablet" may be one product
        return parts
    out, part, at = [], "", 0
    for m in [*_BETWEEN.finditer(line), None]:
        word = bool(m) and bool(_FORM.match(m[0]))
        if word and not line[at:m.start()].strip(" ,"):                                             # "tab A": the word stands before its name
            continue
        end = m.end() if m and word else m.start() if m else len(line)
        piece = line[at:end]
        if part and _FORM.match(piece.strip()) and named(part) and named(piece):                    # "tab A, cap B"
            out, part = [*out, part], ""
        part += piece
        if behind(part) and read(part, registry)["names"] and (not word or (behind(line[end:]) or "+" in line[end:]) and named(line[end:])):
            out, part = [*out, part], ""
        elif m and not word and part.strip():
            part += m[0]
        at = m.end() if m else at
    if part.strip() and out:
        out = [*out, part] if named(part) else [*out[:-1], out[-1] + " , " + part]
    for k in range(len(out) - 1, 0, -1):                                                            # "A tablet, no B": B is no product of the line
        if _LESS_FIRST.match(out[k].strip(" ,")):
            out[k - 1:k + 1] = [out[k - 1] + " , " + out[k].strip(" ,")]
    if len(out) > 1 and (found := read(line, registry))["kit"] and not strange(found):             # "A tablet, B tablet and C tablet" are together the kit that one order names
        return []
    return [s.strip() for s in out] if len(out) > 1 else []


def ahead(when, registry):
    """The day of a question when it is still to come, or None. The one day more is for people whose clock is ahead of ours."""
    start = when and when["from"]
    return start if start and start > max(registry["built_on"], (date.today() + timedelta(1)).isoformat()) else None


def asked_day(when, registry):
    """The past day a question about one medicine is for: the day it names, or the last day of its month or year. None: where it stands today."""
    last = when and when["to"]
    return last if last and last < registry["covers_until"] else None


# ---- what we say ------------------------------------------------------------------------------------------------------------------
_SHORT = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()}
STATUS = {"prohibited": ("prohibited", "प्रतिबंधित"), "suspended": ("suspended", "निलंबित"), "restricted": ("restricted", "शर्त लागू"), "allowed_again": ("order lifted", "रोक हटी"),
          "stayed": ("order on hold", "आदेश स्थगित"), "unknown": ("not settled", "तय नहीं")}
CHECK = {
    "order": ("{no} of {date}: {text}. Where it stands: {status}, since {since}.", "{date} का {no}: {text}। स्थिति: {status}, {since} से।"),
    "numbered": ("{no} of {date}: {did}.{then} Where it stands: {text}: {status}, since {since}.", "{date} का {no}: {did}।{then} स्थिति: {text}: {status}, {since} से।"),
    "then": (" After that: {steps}.", " इसके बाद: {steps}।"),
    "not_yet": ("{no} of {date} had not been made on that day.", "उस दिन तक {date} का {no} नहीं आया था।"),
    "not_started": ("{no} of {date} had not started on that day.", "उस दिन तक {date} का {no} लागू नहीं हुआ था।"),
    "before": (" Before it came {no} of {date}: {text}. On that day: {status}, since {since}.", " उससे पहले {date} का {no} था: {text}। उस दिन: {status}, {since} से।"),
    "left_out": ("{no} of {date} stopped this group of medicines, but its words leave out {drug}. Where it stands is not settled.", "{date} के {no} ने इस वर्ग की दवाओं पर रोक लगाई, पर उसके शब्द {drug} को बाहर रखते हैं। स्थिति तय नहीं है।"),
    "sale": (" On that day only making was stopped; sale and distribution stopped on {day}.", " उस दिन सिर्फ़ बनाना बंद था; बिक्री और वितरण {day} से बंद हुए।"),
    "prohibited": ("{drug} matches {no} of {date}: prohibited.", "{drug} {date} के {no} से मेल खाती है: प्रतिबंधित।"),
    "suspended": ("{drug} matches {no} of {date}: suspended.", "{drug} {date} के {no} से मेल खाती है: निलंबित।"),
    "restricted": ("{no} of {date} puts a condition on {drug}.{misses} {condition}", "{date} का {no} {drug} पर एक शर्त लगाता है।{misses} {condition}"),
    "allowed_again": ("{no} of {date} was an order against {drug}. It was withdrawn or set aside on {since}. This does not clear the medicine.",
                      "{date} का {no} {drug} के ख़िलाफ़ आदेश था। वह {since} को वापस लिया गया या रद्द हुआ। इससे दवा को हरी झंडी नहीं मिलती।"),
    "stayed": ("{no} of {date} stopped {drug}, and a court has put that order on hold.", "{date} के {no} ने {drug} पर रोक लगाई थी, पर अदालत ने उस आदेश को फ़िलहाल स्थगित किया है।"),
    "unknown": ("{no} of {date} is an order against {drug}. Where it stands is not settled.", "{date} का {no} {drug} के ख़िलाफ़ आदेश है। उसकी स्थिति तय नहीं है।"),
    "import": ("This order is about import only.", "यह आदेश सिर्फ़ आयात के बारे में है।"),
    "depends": ("There are orders that may cover {drug}. That depends on {ask}.", "{drug} पर लागू हो सकने वाले आदेश मिले। यह इन बातों पर निर्भर है: {ask}।"),
    "outside": ("Orders name {drug}, but for {other}. What you wrote is not named there, which is not a statement about the medicine. This does not clear it.",
                "{drug} पर आदेश हैं, पर उनमें {other} की बात है। आपने जो लिखा उसका नाम वहाँ नहीं है, और यह दवा के बारे में कोई राय नहीं है। इससे दवा को हरी झंडी नहीं मिलती।"),
    "similar": ("No order matches exactly {drug}. An order in force covers a product that is almost the same. Show both to a pharmacist.",
                "ठीक {drug} पर कोई आदेश नहीं मिला। पर लगभग ऐसी ही एक दवा पर आदेश लागू है। दोनों फ़ार्मासिस्ट को दिखाएँ।"),
    "person": ("{no} of {date} covers a whole class of medicines. A pharmacist or drug inspector has to decide if {drug} belongs to it.",
               "{date} का {no} दवाओं के पूरे वर्ग पर है। {drug} उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।"),
    "import_only": ("{no} of {date} stops import only: {text}. A pharmacist or drug inspector has to decide if {drug} is covered.",
                    "{date} का {no} सिर्फ़ आयात पर रोक लगाता है: {text}। {drug} उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।"),
    "use": ("{no} of {date} covers {drug} for some uses only, or leaves some uses out. A pharmacist or drug inspector has to decide if it covers yours.",
            "{date} का {no} {drug} के कुछ ही इस्तेमाल पर है, या कुछ इस्तेमाल छोड़ देता है। आपकी दवा उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।"),
    "one_form": ("{no} of {date} covers {drug} in one kind of form only: {form}. A pharmacist or drug inspector has to decide if yours is of that kind.",
                 "{date} का {no} {drug} के एक ही रूप पर है: {form}। आपकी दवा उस रूप की है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।"),
    "one_test": ("{no} of {date} covers one kind of this test only: {text}. A pharmacist or drug inspector has to decide if yours is of that kind.",
                 "{date} का {no} इस टेस्ट की एक ही क़िस्म पर है: {text}। आपका टेस्ट उस क़िस्म का है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।"),
    "group": ("{names}: the name of a group, not of a medicine. {no} of {date} covers whole groups: {text}. Type every name printed on the pack.",
              "{names}: यह वर्ग का नाम है, दवा का नहीं। {date} का {no} पूरे वर्गों पर है: {text}। पैक पर छपे सभी नाम लिखें।"),
    "only_group": ("{names}: the name of a group, not of a medicine. Type every name printed on the pack.", "{names}: यह वर्ग का नाम है, दवा का नहीं। पैक पर छपे सभी नाम लिखें।"),
    "not_found": ("{drug}: not found in the {orders} orders we have read, up to {until}. This does not clear the medicine.",
                  "{drug}: {until} तक हमारे पढ़े {orders} आदेशों में नहीं मिला। इससे दवा को हरी झंडी नहीं मिलती।"),
    "not_then": ("{drug}: no order in force on that day found in the {orders} orders we have read. This does not clear the medicine.",
                 "{drug}: उस दिन लागू कोई आदेश हमारे पढ़े {orders} आदेशों में नहीं मिला। इससे दवा को हरी झंडी नहीं मिलती।"),
    "came_later": (" An order that came later may cover it: {no} of {date}.", " बाद में आया एक आदेश इस पर लागू हो सकता है: {date} का {no}।"),
    "starts_later": (" An order that started later may cover it: {no} of {date}, in force from {starts}.", " एक आदेश इस पर लागू हो सकता है, पर वह {starts} से लागू हुआ: {date} का {no}।"),
    "part": (" Stopped combinations that include it: {n}. Add every ingredient on the pack.", " यह {n} प्रतिबंधित संयोजनों का हिस्सा है: पैक के सभी घटक लिखें।"),
    "unread": ("We do not know the name {drug}. Compare the spelling with the pack, and type the ingredients, not the brand name.",
               "{drug} नाम हमारी सूची में नहीं है। वर्तनी पैक से मिलाएँ, और ब्रांड का नाम नहीं, घटकों के नाम लिखें।"),
    "offer": (" Did you mean {names}?", " क्या आपका मतलब {names} है?"),
    "twice": ("{no} was used {n} times, on {days}. They are different orders.", "{no} संख्या {n} बार इस्तेमाल हुई है: {days}। ये अलग-अलग आदेश हैं।"),
    "many": ("{no} of {date} covers {n} entries.", "{date} के {no} में {n} प्रविष्टियाँ हैं।"),
    "no_number": ("{no} is not among the {orders} orders we have read, up to {until}.", "{until} तक हमारे पढ़े {orders} आदेशों में {no} नहीं है।"),
    "other_days": (" An order with this number is of {days}.", " इस संख्या का आदेश {days} का है।"),
}
ASK = {"strength": ("the strength", "मात्रा"), "form": ("the form", "रूप (गोली, सिरप, इंजेक्शन)"), "age": ("the age of the patient", "मरीज़ की उम्र"),
       "species": ("whether it is for a person or an animal", "दवा इंसान के लिए है या पशु के लिए")}
ASK_KIND = {"form": ("the form (the order names: {form})", "रूप (आदेश में लिखा है: {form})"), "forms": ("the form (the orders name: {form})", "रूप (आदेशों में लिखा है: {form})"), "species": ("the animal: one that gives food, such as milk, eggs or meat, or another one", "पशु कौन सा है: खाद्य उत्पादक (दूध, अंडे या मांस देने वाला) या कोई और")}
OTHER = {"strength": ("another strength", "दूसरी मात्रा"), "form": ("another form", "दूसरे रूप"), "age": ("another age", "दूसरी उम्र"), "species": ("another kind of patient", "दूसरे मरीज़ (इंसान या पशु)")}
# Our Hindi for a condition, the same as PRINTED in app/strings.js. A condition that is not here is a legal text: it stays as printed, and the answer says so.
CONDITION_HI = {
    'The manufacturer must print the warning "fixed dose combination shall not be used in children below four years of age" on the label and package insert or the promotional literature.': 'निर्माता को लेबल और पैकेज इंसर्ट या प्रचार सामग्री पर यह चेतावनी छापनी होगी: "यह मिश्रित दवा चार साल से कम उम्र के बच्चों को नहीं देनी है"।',
    'The label must say "Not to be used as appetite stimulant".': 'लेबल पर लिखा होना चाहिए: "भूख बढ़ाने के लिए इस्तेमाल न करें"।',
    "Retail sale only on the conditions for Schedule H1 drugs: a prescription, and a record kept by the shop.": "दुकान से बिक्री सिर्फ़ शेड्यूल H1 की शर्तों पर: डॉक्टर की पर्ची ज़रूरी है और दुकान को रिकॉर्ड रखना है।",
    "the manufacture, sale or distribution of the said drug shall be for suspension only": "यह दवा सिर्फ़ सस्पेंशन के रूप में बनाई, बेची या बाँटी जा सकती है।",
    "An injection for people may be sold only in packs that hold a single dose. For animals the drug is prohibited by G.S.R. 499(E).": "इंसानों का इंजेक्शन सिर्फ़ ऐसे पैक में बिक सकता है, जिसमें एक ही ख़ुराक हो। पशुओं के लिए इस दवा पर G.S.R. 499(E) से प्रतिबंध है।",
}
CONDITION_AS_PRINTED = "आदेश में शर्त, जैसी छपी है (अंग्रेज़ी): "
MISSES = {"strength": (" The conditions name only certain strengths, and the one you wrote is not among them.", " शर्तों में कुछ ही मात्राओं का नाम है, और आपकी लिखी मात्रा उनमें नहीं है।"),
          "form": (" The conditions name another form.", " शर्तों में दूसरे रूप का नाम है।"), "age": (" The conditions name adults only.", " शर्तों में सिर्फ़ वयस्कों का नाम है।")}
FORM_HI = dict(p.split("=") for p in """tablet=गोली;dispersible tablet=पानी में घुलने वाली गोली (dispersible);capsule=कैप्सूल;syrup=सिरप;suspension=सस्पेंशन;oral liquid=पीने की दवा;oral=मुँह से ली जाने वाली दवा;tonic=टॉनिक;
injection=इंजेक्शन;ointment=मरहम;eye ointment=आँख का मरहम;ear drops=कान की ड्रॉप्स;topical spray=त्वचा का स्प्रे;soap=साबुन;kit=किट;sustained release=SR (sustained release);immediate release=साधारण गोली (immediate release);
one drug as an enteric coated tablet=एक दवा enteric coated गोली में;one drug as enteric coated granules=एक दवा enteric coated दानों में""".replace("\n", "").split(";"))
# What a step of the chain did, in a few words. A step that only notes something is left out.
_COURT = {"Delhi": "दिल्ली", "Karnataka": "कर्नाटक", "Madras": "मद्रास"}
DID = [(re.compile(a), en, hi) for a, en, hi in (
    (r"^Quashed by the (Delhi|Karnataka|Madras) High Court", "set aside by the {a} High Court", "{b} हाई कोर्ट ने रद्द किया"), (r"^Quashed: the Supreme Court", "set aside by the Supreme Court", "सुप्रीम कोर्ट ने रद्द किया"),
    (r"^(?:Noted|Not settled): the Supreme Court sends .* Drugs Technical Advisory Board", "sent by the Supreme Court for a fresh review by the Drugs Technical Advisory Board", "सुप्रीम कोर्ट ने दोबारा जाँच के लिए औषधि तकनीकी सलाहकार बोर्ड को भेजा"),
    (r"^Stayed by the (Delhi|Karnataka|Madras) High Court", "put on hold by the {a} High Court", "{b} हाई कोर्ट ने स्थगित किया"), (r"^Ban restored by the (Delhi) High Court", "ban restored by the {a} High Court", "{b} हाई कोर्ट ने प्रतिबंध फिर लागू किया"),
    (r"^Prohibited by (\S+ \d+\(E\))", "prohibited by {a}", "{a} से प्रतिबंध"), (r"^Restricted by (\S+ \d+\(E\))", "restricted by {a}", "{a} से शर्त"), (r"^Suspended by (\S+ \d+\(E\))", "suspended by {a}", "{a} से निलंबन"),
    (r"^Withdrawn by (\S+ \d+\(E\))", "withdrawn by {a}", "{a} से वापस"), (r"^Changed by (\S+ \d+\(E\))", "changed by {a}", "{a} से बदलाव"), (r"^Corrected by (\S+ \d+\(E\))", "corrected by {a}", "{a} से सुधार"),
    (r"^Draft: (\S+ \d+\(E\))", "{a} was a draft", "{a} मसौदा था"), (r"^Not settled", "not settled", "तय नहीं"))]
SAY = {
    "on_day": ("On {day}: ", "{day} को: "),
    "now": ("Where it stands today: ", "आज की स्थिति: "),
    "without": (" Without that word: {text}", " उस शब्द के बिना: {text}"),
    "price": (" The orders say nothing about prices.", " आदेशों में क़ीमत की बात नहीं है।"),
    "several": ("This line names {n} products: {names}. Ask about one at a time. If it is one product, join its ingredients with +.", "इस पंक्ति में {n} दवाएँ लगती हैं: {names}। एक-एक करके पूछें। अगर यह एक ही दवा है, तो उसके घटकों को + से जोड़ें।"),
    "one_of": ("This line names {n} products. ", "इस पंक्ति में {n} दवाएँ लगती हैं। "),
    "others": (" Ask about the others one at a time.", " बाकी के बारे में एक-एक करके पूछें।"),
    "more_orders": (" The line names more than one order, and this is the first. Ask about the others one at a time.", " पंक्ति में एक से ज़्यादा आदेश हैं, यह पहला है। बाकी के बारे में एक-एक करके पूछें।"),
    "other_order": (" {no} is an order about another medicine.", " {no} किसी दूसरी दवा का आदेश है।"),
    "not_read": (" {no} is not among the orders we have read.", " {no} हमारे पढ़े आदेशों में नहीं है।"),
    "read_to": ("The orders we have read run up to {until}. On that day: ", "हमारे पढ़े आदेश {until} तक के हैं। उस दिन: "),
    "empty": ("Type a question.", "सवाल लिखें।"),
    "long": ("Ask one short question, up to 300 letters.", "एक छोटा सवाल पूछें, 300 अक्षरों तक।"),
    "advice": ("Please ask a doctor or pharmacist about dose, side effects or what to take instead; this page only reads the orders.",
               "खुराक, साइड इफ़ेक्ट या बदले की दवा के बारे में कृपया डॉक्टर या फ़ार्मासिस्ट से पूछें; यह पेज सिर्फ़ आदेश पढ़ता है।"),
    "urgent": ("If someone has swallowed too much or the wrong medicine, go to a hospital or call a doctor now. This page only reads the orders.", "अगर किसी ने गलत दवा या बहुत ज़्यादा दवा निगल ली है, तो अभी अस्पताल जाएँ या डॉक्टर को बुलाएँ। यह पेज सिर्फ़ आदेश पढ़ता है।"),
    "illness": ("The orders name ingredients, not what a medicine is for. Type the ingredients printed on the pack, like Nimesulide 200 mg tablet.",
                "आदेशों में दवा के घटक लिखे होते हैं, यह नहीं कि दवा किस बीमारी की है। पैक पर छपे घटक लिखें, जैसे Nimesulide 200 mg tablet।"),
    "nothing": ("The orders we have read, up to {until}, do not answer this.", "{until} तक हमारे पढ़े आदेशों में इसका जवाब नहीं है।"),
    "odd_day": ("We cannot read {day} as a day. Write it like 15 June 2020, with the year.", "{day}: यह तारीख़ समझ नहीं आई। साल के साथ ऐसे लिखें: 15 जून 2020।"),
    "future": ("{day} is still to come, so no order can be checked for it. Ask for today or for a day that has passed.", "{day} अभी आया नहीं है, इसलिए उस दिन का जवाब नहीं दे सकते। आज का या किसी बीते दिन का सवाल पूछें।"),
    "stopped_only": ("This page cannot say which medicines may be used. These are the ones that orders stop or limit. ", "कौन सी दवा ले सकते हैं, यह पेज नहीं बता सकता। ये वे दवाएँ हैं जिन पर आदेश रोक या शर्त लगाते हैं। "),
    "no_rows": ("Nothing in the orders we have read, up to {until}, fits this. This does not clear any medicine.",
                "{until} तक हमारे पढ़े आदेशों में ऐसा कुछ नहीं मिला। इससे किसी दवा को हरी झंडी नहीं मिलती।"),
    "no_rows_then": ("Nothing {span} in the orders we have read, up to {until}, fits this. This does not clear any medicine.",
                     "{until} तक हमारे पढ़े आदेशों में {span} ऐसा कुछ नहीं मिला। इससे किसी दवा को हरी झंडी नहीं मिलती।"),
    "quote": ("Quoted from {no} of {date}, page {page}.", "{date} के {no} से, पन्ना {page}, जैसा छपा है।"),
    "draft": (" It is only a draft, open for objections.", " यह सिर्फ़ मसौदा है, जिस पर आपत्तियाँ माँगी गई हैं।"),
    "later": (" The order has changed since: see where it stands today.", " इसके बाद आदेश की स्थिति बदली है: आज की स्थिति नीचे देखें।"),
    "alone": (" We have not followed what happened to it later.", " बाद में इसका क्या हुआ, यह हमने नहीं देखा है।"),
    "why": ("The reason printed in {no} of {date}, page {page}.", "{date} के {no} में छपा कारण, पन्ना {page}।"),
    "no_why": ("{no} of {date} prints no reason that we could read. This is what it says.", "{date} के {no} में हमें कोई कारण छपा नहीं मिला। उसमें यह लिखा है।"),
    "no_text": ("We hold {no} of {date} only as a picture or a list row, so we cannot quote it. Open the order to read the page.",
                "{date} का {no} हमारे पास सिर्फ़ चित्र या सूची की पंक्ति के रूप में है, इसलिए उसके शब्द नहीं दे सकते। पन्ना पढ़ने के लिए आदेश खोलें।"),
    "court": (" {n} of them are in force again today under a new order or a later judgment.", " इनमें से {n} पर आज नए आदेश या बाद के फ़ैसले से रोक या शर्त लागू है।"),
    "stands": (" Where it stands: {status}, {no} of {date}.", " स्थिति: {status}, {date} का {no}।"),
    "kinds": (" By kind: {kinds}.", " किस तरह के: {kinds}।"),
    "both": (" {n} more cover people and animals alike.", " {n} और प्रविष्टियाँ इंसान और पशु दोनों पर हैं।"),
    "ages": (" Orders that cover everyone also cover children.", " जो आदेश सब पर हैं, वे बच्चों पर भी लागू हैं।"),
    "newest": (" The newest {n} are shown.", " सबसे नई {n} दिखाई गई हैं।"),
    "oldest": (" The oldest {n} are shown.", " सबसे पुरानी {n} दिखाई गई हैं।"),
}
# What a word means: our own fixed lines. (pattern, name, English, Hindi, words that find it in an order, may be asked as "what is ...")
WORDS = [(_w(a), b, en, hi, re.compile(find, _RX) if find else None, plain) for a, b, en, hi, find, plain in (
    (r"stay(?:ed)?(?: orders?)?|on hold|स्टे|स्थगित|sthagit", "stayed", "Stayed: a court has put the order on hold until it decides. The order is not cancelled.",
     "स्थगित (stayed): अदालत ने फ़ैसला आने तक आदेश को रोक रखा है। आदेश रद्द नहीं हुआ है।", r"\bstayed\b", True),
    (r"quash(?:ed)?|set aside|struck down|रद्द|radd", "quashed", "Quashed: a court has cancelled the order.", "रद्द (quashed): अदालत ने आदेश को ख़त्म कर दिया है।", r"\bquashed\b", True),
    (r"restrict(?:ed|ion)?|शर्त के साथ|शर्त लागू|शर्त", "restricted", "Restricted: it may be sold only on the conditions printed in the order.", "शर्त लागू (restricted): इसे सिर्फ़ आदेश में छपी शर्तों पर बेचा जा सकता है।",
     r"hereby\W+restricts", False),
    (r"suspend(?:ed)?|suspension|निलंबित|निलंबन", "suspended", "Suspended: making and selling are stopped for now, until the government lifts the order or makes a new one.",
     "निलंबित (suspended): फ़िलहाल बनाना और बेचना रुका है, जब तक सरकार आदेश न हटाए या नया आदेश न दे।", r"hereby\W+suspends", False),
    (r"prohibit(?:ed|ion)?|ban(?:ned)?|प्रतिबंधित|प्रतिबंध", "prohibited", "Prohibited: an order of the central government stops what it names, such as making, selling or importing the medicine.",
     "प्रतिबंधित (prohibited): केंद्र सरकार का आदेश दवा को बनाने, बेचने या आयात करने जैसे काम पर रोक लगाता है।", r"hereby\W+prohibits", False),
    (r"revoke[d]?|rescind(?:ed)?|withdrawn|lifted|वापस|हटी", "withdrawn", "Withdrawn, revoked or rescinded: the government has taken back its own order.", "वापस लिया (rescinded, revoked): सरकार ने अपना ही आदेश वापस लिया है।",
     r"hereby\W+(?:rescinds|revokes)", False),
    (r"fdcs?|fixed[\s-]dose(?: combinations?)?|नियत खुराक(?: संयोजन)?", "fdc", "Fixed dose combination (FDC): two or more medicines in fixed amounts in one product.",
     "फ़िक्स्ड डोज़ कॉम्बिनेशन (FDC): एक ही दवा में तय मात्रा में दो या ज़्यादा दवाएँ।", r"\(hereinafter to be referred as FDC", True),
    (r"(?:section\s*|धारा\s*|dhara\s*)?26\s*-?\s*a|धारा 26क", "26A", "Section 26A of the Drugs and Cosmetics Act, 1940: the central government may prohibit, restrict or regulate a medicine in the public interest.",
     "औषधि और प्रसाधन सामग्री अधिनियम, 1940 की धारा 26A: केंद्र सरकार जनहित में किसी दवा पर रोक या शर्त लगा सकती है।", r"section 26 ?-?A\b", True),
    (r"(?:section\s*|धारा\s*|dhara\s*)?10\s*-?\s*a|धारा 10क", "10A", "Section 10A of the Drugs and Cosmetics Act, 1940: the central government may stop the import of a medicine.",
     "औषधि और प्रसाधन सामग्री अधिनियम, 1940 की धारा 10A: केंद्र सरकार किसी दवा का आयात रोक सकती है।", r"section 10 ?-?A\b", True),
    (r"dtab|drugs technical advisory board", "DTAB", "Drugs Technical Advisory Board (DTAB): the board under section 5 of the Drugs and Cosmetics Act that advises the government on medicines.",
     "ड्रग्स टेक्निकल एडवाइज़री बोर्ड (DTAB): अधिनियम की धारा 5 के तहत बना बोर्ड, जो दवाओं पर सरकार को सलाह देता है।", r"Board constituted under section 5\b", True),
    (r"(?:no )?therapeutic justification|irrational", "irrational", "No therapeutic justification, or irrational: the experts found no medical reason for the product.",
     "No therapeutic justification, irrational: विशेषज्ञों को इस दवा का कोई चिकित्सकीय औचित्य नहीं मिला।", r"no therapeutic justification", True),
    (r"immediate release", "immediate release", "Immediate release: an ordinary tablet that gives out its medicine at once. The slow kind says SR, ER, XR or CR on the pack.",
     "Immediate release: साधारण गोली, जो दवा एक साथ छोड़ती है। धीमी गोली के पैक पर SR, ER, XR या CR लिखा होता है।", r"immediate release", True),
    (r"schedule h ?1|शेड्यूल एच ?1", "Schedule H1", "Schedule H1: medicines sold only on a prescription, with a record kept by the shop.", "शेड्यूल H1: वे दवाएँ जो सिर्फ़ पर्चे पर बिकती हैं और जिनका रिकॉर्ड दुकान रखती है।", r"Schedule H1", True),
    (r"draft(?: notification| order)?|मसौदा", "draft", "Draft: a proposal. The government asks for objections before it makes the order.", "मसौदा (draft): प्रस्ताव। आदेश से पहले सरकार आपत्तियाँ माँगती है।", r"draft notification is hereby published", True),
    (r"g\.?\s?s\.?\s?r\.?|s\.?\s?o\.?", "S.O., G.S.R.", "S.O. (Statutory Order) and G.S.R. (General Statutory Rules) are the two series of numbers on gazette orders. (E) means an extraordinary issue.",
     "S.O. (Statutory Order) और G.S.R. (General Statutory Rules) राजपत्र के आदेशों की संख्या की दो शृंखलाएँ हैं। (E) यानी असाधारण अंक।", None, True),
    (r"(?:the )?gazette(?: of india)?|राजपत्र|rajpatra", "gazette", "Gazette of India: the paper in which the central government prints its orders.", "भारत का राजपत्र: वह प्रकाशन जिसमें केंद्र सरकार अपने आदेश छापती है।", None, True),
    (r"not settled|तय नहीं", "not settled", "Not settled: the orders and the reports of court decisions we have read do not say clearly where the order stands today.",
     "तय नहीं (not settled): हमारे पढ़े आदेश और अदालती फ़ैसलों के ब्योरे साफ़ नहीं बताते कि आदेश आज किस स्थिति में है।", None, True),
)]


def day(iso, lang="en"):
    y, m, d = iso.split("-")
    return f"{int(d)} {_SHORT[lang][int(m) - 1]} {y}"


def cap(name):
    return name[:1].upper() + name[1:]


def drug(ingredients, lang="en"):
    """What was looked up, with the amounts: 'Nimesulide 200 mg + Paracetamol'."""
    limit = {">": ("above #", "# से ज़्यादा"), "<": ("below #", "# से कम"), "=": ("#", "#")}
    out = []
    for i in ingredients:
        s = i["strength"]
        amounts = "/".join(limit[x["op"]][lang == "hi"].replace("#", f"{x['value']} {unit_name(x['unit'])}") for x in (s if isinstance(s, list) else [s]) if x)
        out.append(cap(i["name"]) + (f" {amounts}" if amounts else ""))
    return " + ".join(out)


def _fill(pair, lang, **values):
    text = pair[lang == "hi"]
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text.strip() if not pair[0].startswith(" ") else text.rstrip()


def _and(words, lang):
    return (" और " if lang == "hi" else " and ").join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def head(id_, lang="en"):
    no, rest = id_.split("|")
    return no, day(rest.split("#")[0], lang)


def asked_number(message, lang="en"):
    """The number that was asked for and is not in the registry: "S.O. 850(E) of 2018"."""
    no = message.split(" is not among")[0]
    return re.sub(r"^(.+) of (\d{4})$", r"\2 का \1", no) if lang == "hi" else no


def not_started(a):
    """(number, date) of an order that had been made by the day of an answer of check(), and whose first day was still to come. None otherwise."""
    found = re.search(r"(\S+ \S+) of ([0-9-]{10}) had not started yet on ", a["message"])
    return found and found.groups()


def order_days(matches):
    """The days on which orders with this number came out, oldest first."""
    return sorted({made_on(m["via"]) if m["via"] else m["id"].split("|")[1].split("#")[0] for m in matches})


def did(what, lang="en"):
    """What one step of the chain did, in a few words, or None for a step that only notes something."""
    for rx, en, hi in DID:
        m = rx.search(what)
        if m:
            a = m[1] if rx.groups else ""
            return _fill((en, hi), lang, a=a, b=_COURT.get(a, a))
    return None


def form_words(want, lang="en"):
    """The form an order names, in words."""
    return ", ".join(FORM_HI.get(p, p) if lang == "hi" else p for p in _forms_said(want).split(", "))


LIMIT_HI = ((r"for food producing animals", "खाद्य उत्पादक पशुओं के लिए"), (r"for animals", "पशुओं के लिए"), (r"for children below (\d+) years", r"\1 साल से छोटे बच्चों के लिए"), (r"import only", "सिर्फ़ आयात"))


def limit_words(m, lang="en"):
    """What an order leaves out of its drug name, to stand right after that name: ", for food producing animals". "" when nothing is left out."""
    parts = (limits_of(m) or "").split(", ")
    if lang == "hi":
        parts = [next((re.sub(rx, hi, p) for rx, hi in LIMIT_HI if re.fullmatch(rx, p)), FORM_HI.get(p, p)) for p in parts]
    return "".join(f", {p}" for p in parts if p)


def import_only(entry):
    return all("import only" in s["what"] for s in entry["chain"] if s["what"].startswith("Prohibited"))


def as_printed(text, lang):
    """The wording of an order in a Hindi answer: more than names of medicines is marked as English from the order."""
    return f'"{text}" (आदेश में अंग्रेज़ी में छपा है)' if lang == "hi" and _WORDING.search(text) else text


_WORDING = re.compile(r"\b(?:all|any|containing|contains?|formulations?|preparations?|drugs?|medicines?|for|with|other|than|except|used?|not|in|of|the|per)\b", _RX)


def say_check(a, registry, lang="en", on=None):
    """(key, sentence) for an answer of check() for the day `on`."""
    until, orders, matches = day(a["covers_until"], lang), a["orders_read"], a["matches"]
    name = drug(a["ingredients"], lang)
    groups = [i["name"] for i in a["ingredients"] if i["name"] in GROUP_NAMES]
    if groups:                                                              # "antihistamine" is the name of a group
        names = ", ".join(map(cap, groups))
        if not matches:
            return "unread", _fill(CHECK["only_group"], lang, names=names)
        no, made = order_then(next(e for e in registry["entries"] if e["id"] == matches[0]["id"]), on)
        return "person", _fill(CHECK["group"], lang, names=names, no=no, date=day(made, lang), text=as_printed(matches[0]["text"].rstrip("."), lang))
    if a["result"] == "NEED_MORE" and "name" in a["ask"]:
        text = _fill(CHECK["unread"], lang, drug=", ".join(a["unknown_names"]))
        offered = list(dict.fromkeys(cap(n) for near_ in a["suggestions"].values() for n in near_))
        if not a["unknown_names"]:
            return "nothing", _fill(SAY["nothing"], lang, until=until)
        return "unread", text + (_fill(CHECK["offer"], lang, names=(" या " if lang == "hi" else " or ").join(offered)) if offered else "")
    if not a["ingredients"]:                                                # an order number
        if not matches:
            other = re.findall(r"\d{4}-\d\d-\d\d", a["message"].split("There is another order")[1]) if "There is another order" in a["message"] else []
            return "no_number", _fill(CHECK["no_number"], lang, no=asked_number(a["message"], lang), orders=orders, until=until) + (_fill(CHECK["other_days"], lang, days=_and([day(d, lang) for d in other], lang)) if other else "")
        no, on_day = head(matches[0]["id"], lang)
        via = matches[0]["via"]
        if via:
            no, on_day = via["no"], day(made_on(via), lang)
        days = order_days(matches)
        if len(days) > 1:
            return "twice", _fill(CHECK["twice"], lang, no=no, n=len(days), days=_and([day(d, lang) for d in days], lang))
        words_of, before = as_printed(matches[0]["text"].rstrip("."), lang) + limit_words(matches[0], lang), ""
        if len(matches) == 1 and matches[0]["status"]:                      # an older order may have stood on that day
            old, made = order_then(next(e for e in registry["entries"] if e["id"] == matches[0]["id"]), on)
            before = _fill(CHECK["before"], lang, no=old, date=day(made, lang), text=words_of, status=STATUS[matches[0]["status"]][lang == "hi"], since=day(matches[0]["since"], lang))
        if " had not been made yet on " in a["message"]:
            return "not_yet", _fill(CHECK["not_yet"], lang, no=no, date=on_day) + before
        if waits := not_started(a):
            return "not_yet", _fill(CHECK["not_started"], lang, no=waits[0], date=day(waits[1], lang)) + before
        if len(matches) > 1:
            return "many", _fill(CHECK["many"], lang, no=no, date=on_day, n=len(matches))
        if via:
            steps = [f"{day(s['date'], lang)}: {words}" for s in matches[0]["later"] if (words := did(s["what"], lang))]
            first = (did(via["what"], lang) or via["what"]).replace(f" by {no}", "").replace(f"{no} से ", "")        # the number is already said
            return "order", _fill(CHECK["numbered"], lang, no=no, date=on_day, did=first, then=_fill(CHECK["then"], lang, steps="; ".join(steps)) if steps else "",
                                  text=words_of, status=STATUS[matches[0]["status"]][lang == "hi"], since=day(matches[0]["since"], lang))
        return "order", _fill(CHECK["order"], lang, no=no, date=on_day, text=words_of, status=STATUS[matches[0]["status"]][lang == "hi"], since=day(matches[0]["since"], lang))
    later = a["came_later"]
    after = _fill(CHECK["starts_later" if later.get("starts") else "came_later"], lang, no=later["no"], date=day(later["date"], lang), starts=day(later.get("starts") or later["date"], lang)) if later else ""
    if a["result"] == "NOT_FOUND":
        return "not_found", _fill(CHECK["not_then" if after else "not_found"], lang, drug=name, orders=orders, until=until) + (_fill(CHECK["part"], lang, n=a["mentions"]) if a["mentions"] else "") + after
    if a["result"] == "SIMILAR":
        return "similar", _fill(CHECK["similar"], lang, drug=name) + after
    top = matches[0]
    entry = next(e for e in registry["entries"] if e["id"] == top["id"])
    no, on_day = order_then(entry, on)
    on_day = day(on_day, lang)
    if top["applies"] == "class":
        said = _fill(CHECK[{"use": "use", "form": "one_form", "kind": "one_test"}.get(top["decide"], "import_only" if top["import_only"] else "person")], lang, no=no, date=on_day, drug=name, text=as_printed(top["text"].rstrip("."), lang), form=form_words(top["form"] or "", lang))
        return "person", said + (" " + _fill(CHECK["import"], lang) if top["import_only"] and top["decide"] != "group" else "") + after
    if a["result"] == "CONDITIONAL":
        if not a["ask"]:
            others = [m for m in matches if m["status"] in ACTIVE] or matches
            other = [OTHER[k][lang == "hi"] for k in OTHER if any(k in m["why_not"] for m in others)]
            return "outside", _fill(CHECK["outside"], lang, drug=name, other=_and(other, lang)) + after
        forms = list(dict.fromkeys(form_words(m["form"], lang) for m in matches if m["applies"] == "depends" and "form" in m["ask"] and m["form"]))
        which = "Is it an animal that gives food" in " ".join(a["questions"])
        asked = [_fill(ASK_KIND["forms" if k == "form" and len(forms) > 1 else k], lang, form=", ".join(forms)) if k == "form" and forms or k == "species" and which else ASK[k][lang == "hi"] for k in a["ask"]]
        return "depends", _fill(CHECK["depends"], lang, drug=name, ask=_and(asked, lang)) + after
    key = top["status"] or "unknown"
    condition = top["condition_text"] or ""
    if condition and lang == "hi":
        condition = CONDITION_HI.get(condition) or CONDITION_AS_PRINTED + condition
    text = _fill(CHECK["left_out" if top["left_out"] else key], lang, drug=name, no=no, date=on_day, since=day(top["since"] or a["covers_until"], lang), condition=condition, misses="".join(MISSES[k][lang == "hi"] for k in top["misses"]))
    if key == "prohibited" and import_only(entry):
        text += " " + _fill(CHECK["import"], lang)
    if top["sale_from"]:
        text += _fill(CHECK["sale"], lang, day=day(top["sale_from"], lang))
    return key, text + after


# ---- the words of the orders --------------------------------------------------------------------------------------------------------
def passage_text(passage, place):
    """The exact words of a passage as one order prints them. `place` is one item of passage["at"]."""
    values = iter(place[2:])
    return re.sub(r"\{\}", lambda _: next(values), passage["t"]) if len(place) > 2 else passage["t"]


def _terms(text):
    out = []
    for w in re.findall(r"[a-z0-9\u0900-\u097F]+(?:['’][a-z0-9]+)?", text.lower()):
        w = GLOSS.get(w, w)
        if w not in STOP and len(w) > 1:
            out.append(re.sub(r"(?<=\w{4})(?:ations?|ings?|ments?|ers?|ed|es|s|e|al)$", "", w, flags=re.A))
    return out


_index_of = (None, None)


def _index(passages):
    """Word counts of every passage, made once for each set of passages."""
    global _index_of
    if _index_of[0] is not passages:
        where, lengths = {}, []
        for n, p in enumerate(passages["passages"]):
            words = _terms(p["t"])
            lengths.append(len(words))
            for w in words:
                where.setdefault(w, {}).setdefault(n, 0)
                where[w][n] += 1
        _index_of = (passages, {"where": where, "lengths": lengths, "mean": sum(lengths) / max(1, len(lengths))})
    return _index_of[1]


def _find(terms, passages, must=()):
    """[passage number], best first, for a strong match only: most of the question's weight, and every word of `must`, has to be there."""
    ix = _index(passages)
    total, count = 0.0, len(ix["lengths"])
    score, held = {}, {}
    terms = list(dict.fromkeys(terms))
    for w in terms:
        hits = ix["where"].get(w, {})
        weight = math.log(1 + (count - len(hits) + 0.5) / (len(hits) + 0.5))
        total += weight
        for n, times in hits.items():
            score[n] = score.get(n, 0.0) + weight * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * ix["lengths"][n] / ix["mean"]))
            held[n] = held.get(n, 0.0) + weight
    need = [ix["where"].get(w, {}) for w in must]
    good = [n for n in score if held[n] >= STRONG * total - 1e-9 and all(n in h for h in need)]
    enough = len(terms) > 1 or terms and len(ix["where"].get(terms[0], {})) <= 12
    return sorted(good, key=lambda n: (-math.floor(score[n] * 1e6 + 0.5), n)) if enough else []


def _quote(passages, n, place):
    p = passages["passages"][n]
    no, on_day, file, draft = passages["orders"][place[0]]
    return {"no": no, "date": on_day, "page": place[1], "title": passages["files"][file]["title"], "url": passages["files"][file]["url"], "text": passage_text(p, place),
            "also": len(p["at"]) - 1, "draft": bool(draft)}


def _of_order(passages, no, on_day):
    """[(passage number, place)] of one order, as printed."""
    k = next((i for i, o in enumerate(passages["orders"]) if o[0] == no and o[1] == on_day), None) if passages else None
    if k is None:
        return []
    return sorted(((n, place) for n, p in enumerate(passages["passages"]) for place in p["at"] if place[0] == k), key=lambda x: (x[1][1], x[0]))


# ---- rows ----------------------------------------------------------------------------------------------------------------------------
def _row(e, on, step=None):
    status, since = entry_status(e, on)
    no, made = order_then(e, on)
    row = {"id": e["id"], "no": no, "date": made, "text": e["text"], "status": status, "since": since}
    return {**row, "when": step["date"], "what": step["what"]} if step else row


def _newest(rows):
    return sorted(sorted(rows, key=lambda r: r["id"]), key=lambda r: r.get("when") or r["date"], reverse=True)


def _holding(registry, no, on_day):
    """Entries whose chain holds this order."""
    return [e for e in registry["entries"] if (e["no"] == no and e["date"] == on_day) or any(s.get("no") == no and made_on(s) == on_day for s in e["chain"])]


def _about(registry, passages, n, names):
    """Is this passage from an order on exactly these ingredients, no more and no fewer?"""
    order = passages["orders"][passages["passages"][n]["at"][0][0]]
    return any({i["name"] for i in e["ingredients"]} == set(names) for e in _holding(registry, order[0], order[1]))


# ---- the answer ------------------------------------------------------------------------------------------------------------------------
REASON = re.compile(r"risk|therapeutic|justif|irrational|misuse|rational|harm|not to be used|safer alternative", _RX)


def ask(question, registry, passages, on=None, lang=None):
    text = tidy(re.sub(r"\s*[\r\n]+\s*", " ¶ ", str(question or "").strip()))      # a new line may stand between two products
    flat = text.replace(" ¶ ", " ")
    lang = lang or language(text)
    until = day(registry["covers_until"], lang)
    then = None                                                             # the past day that the question itself names
    answer = lambda kind, key, words, rows=(), quotes=(), total=None, looked=None: {
        "kind": kind, "text": words, "rows": list(rows)[:LIMIT], "quotes": list(quotes), "covers_until": registry["covers_until"],
        "total": len(rows) if total is None else total, "key": key, "check": looked, "on": then}
    say = lambda key, **v: _fill(SAY[key], lang, until=until, **v)
    plain = lambda key: answer("none", key, say(key))

    def looked_up(a, product=None, end=""):
        key, words = say_check(a, registry, lang, on)
        if key in ("no_number", "nothing"):
            return answer("none", key, words + end)
        known = known_part(product, registry, on) if product and key == "unread" else None
        words = with_day(words, key) + (_fill(SAY["without"], lang, text=with_day(*say_check(known, registry, lang, on)[::-1])) if known else "") + end
        by_id = {e["id"]: e for e in registry["entries"]}
        shown = a["matches"] or a["similar"] or known and known["matches"] or []
        fits = [m for m in shown if m.get("applies") != "no"] or shown
        return answer("check", key, words, [_row(by_id[m["id"]], on) for m in fits], looked=a)

    def with_day(words, key):
        if then and key != "unread":
            return SAY["on_day"][lang == "hi"].replace("{day}", day(then, lang)) + words
        if key != "unread" and not on and (to_come or when and not when["to"]):      # "last month" is no single day, and "05-2027" on a pack is its last day: the answer is for today and says so
            return SAY["now"][lang == "hi"] + words
        return words

    def advised(line):                                                      # the advice, after the order when one stops this very product
        a = stopped_anyway(line, registry, on)
        if a and odd:
            return answer("none", "odd_day", say("odd_day", day=odd))
        return looked_up(a, read(line if for_use(line) else asked_about(line), registry), " " + say("advice")) if a else plain("advice")

    if not re.search(r"[^\W_]", text):
        return plain("empty")
    if len(flat) > LONGEST:
        return plain("long")
    if SWALLOWED.search(flat):
        return answer("none", "advice", say("urgent"))
    text, odd, order = opened(text, registry)
    when, bare = period(text, on or registry["built_on"])
    to_come = ahead(when, registry)
    parts = [] if order else products(bare, registry)
    text, bare = text.replace("¶", " "), bare.replace("¶", " ")
    product = read(bare, registry)
    names = [x["name"] for x in product["names"]]
    if to_come and (names or product["form"] or _SOME_AMOUNT.search(bare)) and not when["asked"]:                              # "05-2027" beside a product is a day on its pack
        when = None
    past = asked_day(when, registry)
    low, high = (product["age"], product["age"]) if product["age"] is not None else product["ages"] or (0, None)
    child = "named" if product["child"] or product["age"] is not None and high < 18 or product["ages"] and high is not None and high <= 18 else "limit" if re.search("age limit|उम्र|umar|umr", text, _RX) else None
    family = bool(child == "named" and not names and not odd and product["species"] != "animal" and ILL.search(text) and set(product["unknown"]) <= ORDINARY)      # "cough syrup for a 3 year old"

    def advised_child():                                                    # no medicine is named: the orders about children stand beside the advice
        a = listing(registry, [], None, low or None, child, None, None, on, lang, text, dict.fromkeys(("court", "stayed", "upheld", "lifted", "suspended", "restricted"))) if family else None
        return a and answer(a[0], a[1], say("advice") + " " + a[2], a[3], total=a[4])

    if ADVICE.search(_DOSE_PACK.sub(" ", text)):                            # "multi dose vial" is no question about a dose
        on, then = past or on, past
        return advised_child() or advised(bare)

    def quoted(found, key="quote"):
        """An answer made of passages: [(passage number, place)]."""
        quotes = [_quote(passages, n, place) for n, place in found]
        q = quotes[0]
        held = _holding(registry, q["no"], q["date"])
        named = [e for e in held if any(i["name"] in names for i in e["ingredients"])] or held
        rows = [r for r in (_row(e, on) for e in named) if r["status"]]
        words = say(key, no=q["no"], date=day(q["date"], lang), page=q["page"])
        if q["draft"]:
            words += say("draft")
        elif not held:
            words += say("alone")
        elif rows and all(r["status"] not in ACTIVE or r["no"] != q["no"] or r["date"] != q["date"] for r in rows):
            words += say("later")
        return answer("quote", key, words, rows[:5], quotes, len(rows))

    if odd:
        return answer("none", "odd_day", say("odd_day", day=odd))
    if to_come and when:
        return answer("none", "future", say("future", day=to_come[:4] if to_come[4:] == "-01-01" and when["to"] == to_come[:4] + "-12-31" else day(to_come, lang)))
    end = ""
    if order:
        a = by_number(order, product, registry, past or on)
        if a:
            on, then = past or on, past
            no = printed(order)
            listed = [o for o in passages["orders"] if o[0] == no and (not order["year"] or o[1].startswith(order["year"]))] if passages else []
            days = order_days(a["matches"])
            if len(days) < 2 and (WHY.search(text) or SAYS.search(text) or not a["matches"]) and len(listed) == 1:
                return why(listed[0][0], listed[0][1], quoted, say, passages, lang) if WHY.search(text) else quoted(
                    [x for x in _of_order(passages, no, listed[0][1]) if passages["passages"][x[0]]["k"] != "why"][:QUOTES] or _of_order(passages, no, listed[0][1])[:1])
            if passages and len(days) == 1 and (WHY.search(text) or SAYS.search(text)):
                return answer("none", "no_text", say("no_text", no=no, date=day(days[0], lang)), looked_up(a)["rows"])
            return looked_up(a, end=say("more_orders") if order["more"] else "")
        end = beside_number(order, look_up(product, [], registry, past or on), registry, lang)
    if parts:                                                               # each product alone: joined, they would be another product
        on, then = past or on, past
        found = [read(s, registry) for s in parts]
        looked = [look_up(x, strange(x), registry, on) for x in found]
        stopped = [a for a in looked if a["result"] == "MATCH" and a["status"] in ACTIVE[:2]]
        if stopped:
            key = say_check(stopped[0], registry, lang, on)[0]
            words = with_day(" ".join(say_check(a, registry, lang, on)[1] for a in stopped), key)
            ids = dict.fromkeys(m["id"] for a in stopped for m in a["matches"] if m["applies"] != "no")
            return answer("check", key, say("one_of", n=len(parts)) + " " + words + (say("others") if len(stopped) < len(parts) else ""), [_row(next(e for e in registry["entries"] if e["id"] == i), on) for i in ids], looked=stopped[0])
        return answer("none", "several", say("several", n=len(parts), names="; ".join(" ".join(filter(None, (drug(a["ingredients"], lang), x["form"] and form_words(x["form"], lang)))) for a, x in zip(looked, found))))

    short = IS_WHAT.match(text)
    if MEANS.search(text) or short:
        inner = text if MEANS.search(text) else (short[1] or short[2])
        for rx, _, en, hi, find, may_ask in WORDS:
            hit = rx.search(inner)
            if hit and (MEANS.search(text) or (may_ask and len(hit[0]) >= len(inner.strip()) - 2)):
                example = None
                if find and passages:
                    found = [(len(p["t"]), n) for n, p in enumerate(passages["passages"]) if find.search(p["t"])]
                    example = min(found)[1] if found else None
                return answer("quote", "word", hi if lang == "hi" else en, quotes=[_quote(passages, example, passages["passages"][example]["at"][0])] if example is not None else [])

    suspicious = doubtful(product, bare, registry)
    if PRICE.search(text):                                                  # "price 45" on the pack is gone by now
        a = look_up(product, strange(product), registry, past or on) if names else None
        if not a or not a["matches"]:
            return plain("nothing")
        on, then = past or on, past
        return looked_up(a, end=say("price"))
    if BODY.search(text) and not (BANNED.search(text) and (names or LISTS.search(text))):
        on, then = past or on, past
        return advised_child() or advised(bare)

    odd_words = strange(product)
    if WHY.search(text) and (names or suspicious):
        a = look_up(product, odd_words if names else suspicious, registry, past or on)
        if not passages or not a["matches"] and not a["similar"]:
            on, then = past or on, past
            return looked_up(a, product, end)
        top = (a["matches"] or a["similar"])[0]["id"]
        entry = next(e for e in registry["entries"] if e["id"] == top)
        step = next((s for s in reversed(entry["chain"]) if s["what"].startswith("Withdrawn")), None) if LIFTED.search(text) else None
        no, on_day = (step["no"], made_on(step)) if step else order_then(entry, past or on)
        if not _of_order(passages, no, on_day):
            return answer("none", "no_text", say("no_text", no=no, date=day(on_day, lang)), looked_up(a)["rows"])
        return why(no, on_day, quoted, say, passages, lang)

    # ---- lists and changes
    species = product["species"] if product["species"] == "animal" or re.search(_B + r"(?:humans?|people|इंसान|insan)" + _E, text, _RX) else None
    court, stayed, upheld, lifted = (rx.search(text) for rx in (COURT, STAYED, UPHELD, LIFTED))
    suspended, restricted = SUSPENDED.search(text), RESTRICTED.search(text)
    changed = CHANGED.search(text)
    state = bool(court or stayed or upheld or lifted or suspended or restricted)
    exact = any(x["strength"] for x in product["names"]) or product["form"]
    if names:
        wants = LISTS_NAME.search(ONE_MIX.sub(" ", text) if len(names) > 1 else text) and not exact or court or lifted or when and not (exact and past)        # one product on one day is looked up for that day
    else:
        wants = changed or when or LISTS.search(text) and (species or child or state or BANNED.search(text) or ORDERS.search(text))
    kids = family or bool(child == "named" and not names and (BANNED.search(text) or NOT_OK.search(text)) and set(product["unknown"]) <= ORDINARY)        # "which cold medicine is banned for children"
    meant = lambda w: any(rx.fullmatch(w) for rx in (COURT, STAYED, UPHELD, LIFTED, SUSPENDED, RESTRICTED, CHANGED, LISTS))      # words that the list has used
    if (wants or kids) and not suspicious and not product["alone"] and (names or kids or all(map(meant, product["unknown"]))):
        state, first = dict(court=court, stayed=stayed, upheld=upheld, lifted=lifted, suspended=suspended, restricted=restricted), ""
        a = listing(registry, names, species, low or None, child, when, changed, on, lang, text, state)
        if not a and when and when["to"] and not names and not changed:    # no order came on that day: the question is what stood then
            if past:
                on = then = past
            else:                                                           # we have not read so far: the position on the last day we have
                first = say("read_to") + " "
            a = listing(registry, names, species, low or None, child, None, changed, on if past else registry["covers_until"], lang, text, state)
        if a:
            kind, key, words, rows, total = a
            words = first + words
            if not names and NOT_STOPPED.search(text):                      # "which medicines are safe for children": the list is of the others
                words = SAY["stopped_only"][lang == "hi"] + words
            return answer(kind, key, words, rows, total=total)
        if not names:
            return answer("none", "no_rows", say("no_rows_then", span=_span(when, lang))) if when else plain("no_rows")

    if not names and all(map(ILL.fullmatch, [*suspicious, *product["alone"]])) and ILL.search(text) and not SAYS.search(text) and not _SOME_AMOUNT.search(bare) and all(w in ORDINARY or ILL.fullmatch(w) for w in product["unknown"]):
        return plain("illness")                                             # "which painkillers are banned": a passage that holds the word is no answer

    # ---- the words of the orders, then one medicine. A day in the question is never dropped: the answer is for that day and says so
    on, then = past or on, past
    topic = [w for w in dict.fromkeys(_terms(" ".join(product["unknown"]) + (" warning" if re.search("warning|चेतावनी", text, _RX) else "")
                                      + (" animal" if species == "animal" and product["unknown"] else "")))]
    seen = _index(passages)["where"] if passages else {}
    known_topic = [w for w in topic if w in seen]
    if names:
        a = look_up(product, [], registry, on)
        stopped = a["result"] == "MATCH" and a["status"] in ACTIVE[:2]                          # a ban is said first, whatever else the line says
        if known_topic and (odd_words or PRINTS.search(text)) and not (stopped or suspicious or product["alone"]) and (PRINTS.search(text) or not product["form"] and not _SOME_AMOUNT.search(bare)) and set(_terms(" ".join(odd_words))) <= set(seen) and not BANNED.search(text) and not all(x["strength"] for x in product["names"]):        # with every strength given it is a medicine to look up
            must = [w for x in product["names"] for w in _terms(x["name"])[:1]]
            found = [n for n in _find(known_topic + must, passages, must) if _about(registry, passages, n, names)]
            if found:
                return quoted(_places(passages, found))
        return looked_up(look_up(product, odd_words, registry, on) if odd_words else a, product, end)
    sold = odd_words and (product["form"] or product["alone"] or _SOME_AMOUNT.search(bare))      # "Nise tablet 200 mg": a product, even when no word of it is known
    pack = suspicious or sold or BANNED.search(text) or MAY.search(text) or NOT_STOPPED.search(text) or len(bare.split()) <= 3
    if topic and (len(known_topic) == len(topic) or not pack) and not suspicious and not sold:
        found = _find(topic, passages) if passages else []
        if found:
            return quoted(_places(passages, found))
    if odd_words and pack and (suspicious or len(odd_words) <= 4):
        return looked_up(look_up(product, odd_words, registry, on), end=end)
    return plain("nothing")


def _places(passages, found):
    """The best passage and up to two more, each from another order; the newest order that prints it comes first in `at`."""
    out, used = [], set()
    for n in found:
        place = passages["passages"][n]["at"][0]
        if place[0] not in used:
            used.add(place[0])
            out.append((n, place))
        if len(out) == QUOTES:
            break
    return out


def why(no, on_day, quoted, say, passages, lang):
    """The reason one order prints, or what it says when it prints none."""
    here = _of_order(passages, no, on_day)
    reasons = [x for x in here if passages["passages"][x[0]]["k"] == "why" and REASON.search(passages["passages"][x[0]]["t"])]
    if reasons:
        return quoted(reasons[:2], "why")
    return quoted([x for x in here if passages["passages"][x[0]]["k"] != "why"][:1] or here[:1], "no_why")


# ---- lists -----------------------------------------------------------------------------------------------------------------------------
def _span(when, lang):
    hi = lang == "hi"
    a, b = when["from"], when["to"]
    if a and b and a[:4] == b[:4] and a[5:] == "01-01" and b[5:] == "12-31":
        return f"{a[:4]} में" if hi else f"in {a[:4]}"
    if a and a == b:
        return f"{day(a, lang)} को" if hi else f"on {day(a)}"
    if a and b:
        return f"{day(a, lang)} से {day(b, lang)} तक" if hi else f"from {day(a)} to {day(b)}"
    if a:
        return f"{day(a, lang)} से अब तक" if hi else f"since {day(a)}"
    return f"{day(b, lang)} तक" if hi else f"up to {day(b)}"


CHANGE = {"Stayed": ("put on hold by a court", "अदालत से स्थगित"), "Ban restored": ("where a court brought the ban back", "जिन पर अदालत ने रोक फिर लागू की"),
          "Withdrawn": ("withdrawn by the government", "सरकार ने वापस लीं"), "Suspended": ("suspended at some time", "कभी निलंबित हुईं"), "Quashed": ("set aside by a court", "अदालत से रद्द हुईं")}
ISSUED = ("Prohibited", "Restricted", "Suspended", "Withdrawn", "Changed by")      # what an order does; the rest is done by a court or is a note


ORDER_KINDS = {"Prohibited": ("prohibited", "प्रतिबंध"), "Suspended": ("suspended", "निलंबन"), "Restricted": ("restricted", "शर्त"), "Withdrawn": ("order withdrawn", "आदेश वापस"), "Changed by": ("order changed", "आदेश में बदलाव")}


def listing(registry, names, species, age, child, when, changed, on, lang, text, state):
    """(kind, key, sentence, rows, total) or None when nothing fits. `child`: "named" for orders that speak of children, "limit" when only the age limit was asked for."""
    hi, tail, who = lang == "hi", "", species
    upheld = state["upheld"]
    found = [e for e in registry["entries"] if entry_status(e, on)[0]]
    found = [e for e in found if set(names) <= {i["name"] for i in e["ingredients"]}]
    if species == "animal":
        both = [e for e in found if e["species"] == "both" and entry_status(e, on)[0] in ACTIVE]
        found = [e for e in found if e["species"] == "animal"]
    elif species:
        found = [e for e in found if e["species"] != "animal"]
    if child:
        found = [e for e in found if for_children(e, age) and (child == "named" or e["age_below"] is not None)]
    court = state["court"] and next((c for c, rx in BENCHES if rx.search(text)), "Court")
    want = [w for w, on_ in (("Stayed", state["stayed"]), ("Ban restored", upheld), ("Withdrawn", state["lifted"] and not court), ("Suspended", state["suspended"])) if on_]
    if court and not want:
        want = ["Quashed"] + (["Stayed", "Ban restored", "Not settled"] if not re.search(r"quash|set\w* aside|struck|रद्द|radd", text, _RX) else [])
    limits = (lambda d: d <= (on or "9999") and (not when or (not when["from"] or d >= when["from"]) and (not when["to"] or d <= when["to"])))
    kind = "changes" if changed or when and when.get("open") else "list"
    if want or when or changed:
        steps = [(e, s) for e in found for s in e["chain"] if not s["what"].startswith("Noted") and limits(s["date"]) and (not want or s["what"].startswith(tuple(want)))
                 and (not court or upheld or "Court" in s["what"] and court in s["what"])]
        if kind == "list" and not want:
            steps = [(e, s) for e, s in steps if s["what"].startswith(ISSUED)]
        if state["restricted"] and not want:
            steps = [(e, s) for e, s in steps if s["what"].startswith("Restricted")]
        rows = _newest([_row(e, on, s) for e, s in steps])
        if changed and not when and not want and rows:                      # "what is new": the three newest days
            days = sorted({r["when"] for r in rows}, reverse=True)[:3]
            rows = [r for r in rows if r["when"] >= days[-1]]
            when = {"from": days[-1], "to": None}
    else:
        rows = [_row(e, on) for e in found]
        if state["restricted"]:
            rows = [r for r in rows if r["status"] == "restricted"]
        elif not names:
            rows = [r for r in rows if r["status"] in ACTIVE]
        rows = _newest(rows)
    if not rows and species == "animal" and not (want or when or changed or names):      # only orders for people and animals alike: they are the answer
        rows, who = _newest([r for r in (_row(e, on) for e in both) if not state["restricted"] or r["status"] == "restricted"]), "both"
    if not rows:
        return None
    if OLDEST.search(text):
        rows.reverse()
    total, single = len(rows), len({r["id"] for r in rows}) == len(rows)
    what = CHANGE[want[0]] if len(want) == 1 else ("decided by a court", "जिन पर अदालत का फ़ैसला आया") if court else ("restricted by a condition", "शर्त वाली") if state["restricted"] else None
    if what and court and court != "Court" and all(court in r["what"] for r in rows):
        what = (what[0].replace("a court", f"the {court}"), what[1].replace("अदालत", court))
    label = " + ".join(cap(n) for n in names)
    today = not (want or when or changed or names or state["restricted"])
    dated = not when and on                                                 # the list is for this day, so no word of "today"
    past = on if dated and on < registry["covers_until"] else None
    who = {"animal": ("for animals", "पशुओं के लिए"), "human": ("for people", "इंसानों के लिए"), "both": ("for people and animals alike", "इंसान और पशु दोनों के लिए"), None: ("", "")}[who]
    span, one = _span(when, lang) if when else "", total == 1
    if hi:
        noun = "बदलाव" if kind == "changes" or not single else "प्रविष्टि" if one else "प्रविष्टियाँ"
        parts = [span, f"{label} वाली" if names else "", "आज" if today and not dated else "", who[1], {"named": "बच्चों के बारे में", "limit": "उम्र की सीमा वाली"}.get(child, ""), what[1] if what else ""]
        words = " ".join(p for p in parts if p) + (f" {total} {noun} लागू {'है' if one else 'हैं'}।" if today else f": {total} {noun}।")
        words = words.strip()
    else:
        noun = ("change" if one else "changes") if kind == "changes" or not single else "entry" if one else "entries"
        parts = [f"{total} {noun}", "in force" if today and dated else "in force today" if today else "", f"that name{'s' if one else ''} {label}{',' if what else ''}" if names else "", who[0], {"named": "about children", "limit": "with an age limit"}.get(child, ""), what[0] if what else "", span]
        words = " ".join(p for p in parts if p) + "."
    active = len({r["id"] for r in rows if r["status"] in ACTIVE})
    if past:
        words = SAY["on_day"][hi].replace("{day}", day(past, lang)) + words
    if "Quashed" in want and active and not past:
        tail += _fill(SAY["court"], lang, n=active)
    if kind == "list" and when and not want and BANNED.search(text):        # "banned in 2017": an order that lifts a ban is no ban
        kinds = {k: n for k in ORDER_KINDS if (n := sum(r["what"].startswith(k) for r in rows))}
        if set(kinds) - {"Prohibited", "Suspended"}:
            tail += _fill(SAY["kinds"], lang, kinds=", ".join(f"{ORDER_KINDS[k][hi]}: {n}" for k, n in kinds.items()))
    if one and rows[0]["status"]:
        tail += _fill(SAY["stands"], lang, status=STATUS[rows[0]["status"]][hi], no=rows[0]["no"], date=day(rows[0]["date"], lang))
    if species == "animal" and both and who[0] == "for animals" and not want and not when and not names:
        tail += _fill(SAY["both"], lang, n=len(both))
    if child:
        tail += _fill(SAY["ages"], lang)
    if total > LIMIT:
        tail += _fill(SAY["oldest" if OLDEST.search(text) else "newest"], lang, n=LIMIT)
    return kind, "changes" if kind == "changes" else "list", words + tail, rows, total
