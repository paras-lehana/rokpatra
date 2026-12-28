// Answers a question from the orders, by rules. Mirrors rokpatra/search.py, where the result is described; both must pass data/ask_cases.json.
// No language model: a medicine goes to check(), a list comes from the registry, and everything else is the exact words of an order or no answer.
import { ACTIVE, GROUP_NAMES, GROUP_WORDS, NUMBER as ORDER_NO, byAnyRoute, byMouth, canonical, check, clean, distance, entryStatus, forChildren, formsSaid, knownNames, limitsOf, madeOn, namesVitamin, numberedIn, orderThen, orderWords, packsInKit, packsOf, parseQuery, patients, plainUnits, readAge, respelt, saysNoKit, signs, unitName, withoutDosePack, withoutKit, withoutNoKit, withoutPack } from '../../app/engine.js';
import { limits, whole } from '../../app/amounts.js';
import { PRINTED } from '../../app/strings.js';
import { standing } from '../orders/logic.js';
import { findNames } from '../../app/spoken.js';
import { did } from '../../app/steps.js';

export { did };
const LIMIT = 100, LONGEST = 300, STRONG = 0.6, QUOTES = 3;
const B = '(?<![\\w\\u0900-\\u097F])', E = '(?![\\w\\u0900-\\u097F])';
const w = words => new RegExp(`${B}(?:${words})${E}`, 'i'), gi = source => new RegExp(source, 'gi'), r = String.raw;
const byText = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const split = text => text.split(/\s+/).filter(Boolean);
const starts = (text, list) => list.some(x => text.startsWith(x));

/* ---------- words of a question (the same lists as in rokpatra/search.py) ---------- */
// Hindi written with English letters, and Hindi words the engine does not know, turned into words it does know.
const PLAIN = [[w('maveshi\\w*|ga+y|gai|bhains\\w*|bakri\\w*|murgi\\w*|मवेशी|मवेशियों|मुर्गियों|भैंसों|गायों|cattles|livestocks'), 'cattle'],
  [w('kutt[aeo]\\w*|billi\\w*|कुत्तों|बिल्लियों'), 'dog'],
  [w('pashu\\w*|jaa?nwar\\w*|पशुओ|जानवरों'), 'animal'],
  [w('ba+(?:c+h+)+[aeio]n?|shishu\\w*|बच्चो'), 'child'],
  [w('goli|goliya+n?|tikiya|गोलियों'), 'tablet'],
  [w('sui|injekshan'), 'injection'],
  [w('sa+l|varsh|बरस'), 'years'],
  [w('mahi?ne|ma+h|महीनों'), 'months'],
  [w('insa+n\\w*|manushya\\w*|इंसानों|मनुष्यों|लोगों|मां|माता|आदमी|औरत|admi|aadmi|aurat'), 'human'],
  [w('vayask|बड़ो'), 'adult'],
  [w('mi+li ?gra+m'), 'mg']];
const ROMAN_HINDI = w('kya|hai|hain|kyu|kyun|kyon|kyo|liye|kaun|kaunsi|kaunse|konsi|konse|kitni|kitne|kitna|matlab|dikhao|batao|dawa|dawai|dawaiya+n?|'
  + 'goli|goliya+n?|pashu\\w*|ja+nwar\\w*|ba+(?:c+h+)+[aeio]n?|adalat|sakte|sakta|sakti|nahi|nahin|mein|naya|naye|nayi|badla|pichhle|pichle|khurak|wala|wali|wale|'
  + 'aadesh|adesh|bech|gaay|gai');
export const ADVICE = w('(?<!fixed )(?<!fixed-)(?<!fix )(?<!the no )dos(?:e|es|ing|age|ages)(?! forms?|\\W*as directed)|over ?dose|side[\\s-]?effects?|'
  + 'adverse \\w+|how (?:much|many)(?: \\S+){0,3} (?:should|can|may|to|do|must|shall) (?:i|we|he|she|you|my|be|take|give|the|a)|how (?:often|long)|'
  + 'how many times|instead(?: of)?|substitutes?|alternatives?|replace(?:ment|ments|d)?|in place of|switch to|which is better|better than|'
  + 'what (?:should|can|do|could|must) (?:i|we|he|she|my \\w+) (?:take|give|use|eat|do)|what to (?:take|give|use|do)|'
  + 'which (?:medicine|tablet|drug|syrup|pill) (?:should|can|do) (?:i|we)|(?:good|useful|works?) for|cures?|'
  + 'best (?:medicine|tablet|drug|syrup|pill|treatment)|should (?:i|we|he|she|my \\w+) (?:stop|take|continue|keep|start|give|worry)|'
  + '(?:stop|continue|keep|start) (?:taking|giving|using)|(?:took|swallowed|ate) (?:it|one|two|this|a|my)|(?:is|are) it ok(?! to (?:sell|stock|keep|buy))|'
  + '(?:have|has|had) (?:already )?taken|(?<!नियत )(?<!निश्चित )खुराक|डोज|ओवरडोज|कितनी (?:मात्रा|गोली|गोलियां|बार|दवा|लेनी|देनी|खानी|खाऊं|दूं)|'
  + 'कितना (?:लेना|देना|खाना|लूं|दूं)|कितने (?:बार|दिन)|साइड ?इफेक्ट[\\u0900-\\u097F]*|दुष्प्रभाव|दुष्परिणाम|नुकसान|(?:की|इसकी|उसकी) जगह|के बदले|बदले में|'
  + 'विकल्प|दूसरी दवा|क्या (?:लूं|लू|खाऊं|खाएं|दूं|दू|लेना चाहिए|देना चाहिए|खाना चाहिए)|कौन सी दवा (?:लूं|लें|दूं|दें|खाऊं|अच्छी)|(?:लेना|खाना|देना) बंद|'
  + 'बंद कर (?:दूं|दें|दू)|khura+k|doz|kitni (?:matra|goli|goliya+n?|baar|bar|dawa|dawai|leni|deni|khani|khau|lu|du)|kitna (?:lena|dena|khana|lu|du|mg)|'
  + 'kitne (?:mg|baar|bar|din)|nuksa+n|ki jagah|ke badle|badle me(?:in)?|dusri dawa\\w*|doosri dawa\\w*|'
  + 'kya (?:lu|loon|lun|khau|khaun|khaye|du|doon|dun|lena chahiye|dena chahiye|khana chahiye)|kaun ?si dawa\\w* (?:lu|loon|le|khau|achhi|achi)|'
  + '(?:lena|khana|dena) band|band kar (?:du|doon|dun|de)');
// Someone may have taken too much, or the wrong thing. "To be swallowed whole" on a pack is no such line.
const TOOK = '(?:took|ate|eaten|drank|drunk|consumed|gulped|finished|have taken|has taken|had taken)', PILLS = '(?:tablets?|tabs?|pills?|capsules?|caps?|goli(?:ya+n?)?)';
const MANY = '(?:[4-9]|[1-9][0-9]{1,2}|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|fifty|hundred|several|many|lots of|a lot of)';
const HI_TOOK = r`(?:खा|पी|निगल|गटक)\s?(?:ली|लीं|लिया|लिए|लिये|गया|गई|गयी|गए|गये|डाली|डालीं|डाला|चुका|चुकी)`;
export const SWALLOWED = w(r`(?<!be )swallowed(?! (?:whole|with))|poison(?:ed|ing)?|over ?dos(?:e|es|ed|ing|age)|accidental(?:ly)? (?:\S+ ){0,3}(?:ingest\w*|intake|took|taken|ate|eaten|drank|drunk|swallow\w*|gave|given|consum\w*)|`
  + r`(?:took|taken|ate|eaten|drank|drunk|given|gave|consumed)\b.{0,60}\b(?:by mistake|accidentally)|${TOOK}\b.{0,30}\b(?:too (?:many|much)|(?:the |a )?(?:whole|full|entire)|all (?:the|my|his|her|our|of))\b.{0,60}|`
  + r`${TOOK} (?:(?:about|almost|nearly|around|over|more than|at least) )?${MANY}(?! ?(?:mgs?|mcg|gm?|ml|iu|%|days?|weeks?|months?|years?)\b) (?:\S+ ){0,4}${PILLS}|`
  + r`galti se|(?:zya+da|jya+da|pu+ri|poori|pu+ra|poora|sa+ri|bahut|[1-9][0-9]? (?:\S+ ){0,2}goli(?:ya+n?)?)\b.{0,40}\b(?:kha|pi|pee|nigal) ?(?:li|lee|liya|liye|lin|leen|gaya|gayi|gaye|dali|daali)|`
  + r`गलती से|निगल[\u0900-\u097F]*|(?:पूरी|पूरा|पूरे|सारी|सारा|सारे|ज्यादा|अधिक|(?:[4-9]|[1-9][0-9]{1,2}|चार|पांच|छह|सात|आठ|नौ|दस|बीस|कई) (?:\S+ ){0,2}(?:गोली|गोलियां|टैबलेट|कैप्सूल))(?![\u0900-\u097F]).{0,40} ${HI_TOOK}`);
const FOR_USE = w('(?:for|against) (?:a |my |the |mild |bad |high )*(?:fever|cold|cough|pain|headache|diabetes|sugar|bp|blood pressure|infection|allergy|acidity|gas|diarrh?oea|vomiting|rash|flu|cancer|tb|asthma|malaria|covid|dengue)|'
  + '(?:बुखार|खांसी|सर्दी|दर्द|सिरदर्द|शुगर|गैस|दस्त|उल्टी) के लिए|(?:bukhar|khansi|sardi|dard|sardard) ke liye');
export const BODY = w('pregnan\\w+|breast ?feed\\w*|with (?:alcohol|milk|food)|alcohol with|drink\\w*|शराब (?:के साथ|पी)|(?:sharab|daru) (?:ke sath|pi)|'
  + 'interactions?|empty stomach|(?:before|after) food|'
  + '(?:medicine|tablet|syrup|pill|treatment|remedy|cure|good|treat) (?:for|against) (?:a |my |the |mild |bad |high )*(?:fever|cold|cough|pain|headache|diabetes|sugar|bp|blood pressure|infection|allergy|acidity|gas|diarrh?oea|vomiting|rash|flu|cancer|tb|asthma|malaria|covid|dengue)|'
  + 'गर्भवती|गर्भावस्था|(?:बुखार|खांसी|सर्दी|दर्द|सिरदर्द|शुगर|गैस|दस्त|उल्टी) (?:की|के लिए|में)|इलाज|ilaj|garbhvati|pregnant|'
  + '(?:bukhar|khansi|sardi|dard|sardard) (?:ki|ke liye|me|mein)');
const PRINTS = w('warnings?|label\\w*|retail\\w*|imports?|exports?|penalt(?:y|ies)|punishment|advertis\\w+|चेतावनी|लेबल|आयात|निर्यात|सजा|जुर्माना|विज्ञापन');        // what an order may say about its medicine
export const BANNED = w('ban(?:ned|s|ning)?|prohibit(?:ed|s|ions?)?|stopp?(?:ed|s)?|illegal|legal|barred|blocked|restrict(?:ed|ions?)|suspend(?:ed)?|रोक|'
  + 'रोकी|रोके|बैन|प्रतिबंध|प्रतिबंधित|बंद|band|bain|pratiban\\w+|rok|roki|roke');
const NOT_OK = w("(?:not|isn't|aren't) (?:safe|allowed|permitted|ok)|unsafe");
const WHY = w('why|reasons?|grounds?|because|kyu|kyun|kyon|kyo|ka+ran|waja?h|vaja?h|क्यों|क्यूं|कारण|वजह');
const MEANS = w('mean(?:s|t|ing)?|defin(?:e|ed|ition)|explain|stands? for|full form|matlab|arth|मतलब|अर्थ|परिभाषा');
const IS_WHAT = /^[^\w\u0900-\u097F]*(?:what\s+(?:is|are)\s+(?:an?\s+|the\s+)?(.+?)|(.+?)\s+(?:kya\s+(?:hai|hota\s+hai|hoti\s+hai|hain)|क्या\s+(?:है|होता\s+है|होती\s+है|हैं)))[^\w\u0900-\u097F]*$/i;
const NOT_STOPPED = w("(?<!not )(?<!not be )(?:safe(?:ly)?|allowed(?! again)|legal(?:ly)?|permitted)|(?:not|isn't|aren't) (?:banned|prohibited|stopped|restricted|suspended)|सुरक्षित|(?:बैन|बंद|प्रतिबंधित|रोक) नहीं|(?:ban|bain|band|banned|rok|pratibandhit) (?:nahi|nahin)");
const PRICE = w('prices?|cost|mrp|manufacturer of|who makes|where (?:can|do) (?:i|we) (?:buy|get)|da+m|ki+mat|ke+mat|कीमत|दाम|मूल्य');
const OLDEST = w('first|oldest|earliest|sabse purana?i?|pe?hl[aei]|सबसे पुरान[\\u0900-\\u097F]|पहला|पहली');
const ORDERS = w('orders?|notifications?|a+desh|आदेश|आदेशों');
const CHANGED = w('chang(?:e|es|ed)|happen(?:ed|s)?|haal|new|newest|latest|recent(?:ly)?|updates?|updated|naya|naye|nayi|nai|badla|badli|badlav|taza|'
  + 'ta+za|नया|नए|नये|नई|ताजा|हाल|बदला|बदली|बदलाव');
const LISTS = w('anything|kya|क्या|who|kis|kisne|kin|किस|किसने|किन|where|which|what|what\'s|whats|list|show|all|every|how many|names?|orders|notifications|medicines|'
  + 'drugs|combinations|kaun|kaun ?s[iae]|kons[iae]|kitn[ie]|sabhi|sab|suchi|dikhao|dikhaiye|batao|bataiye|aadesh|adesh|dawa|dawai|dawaiya+n?|dawao|कौन|'
  + 'कौनसी|कौनसे|कितनी|कितने|सभी|सब|सूची|लिस्ट|दिखाओ|दिखाएं|दिखाइए|बताओ|बताएं|बताइए|आदेश|आदेशों|दवा|दवाएं|दवाइयां|दवाइयों|दवाओं');
const ONE_MIX = new RegExp(`${B}(?:combination|mixture)${E}`, 'gi');      // "combination of A and B" is one product, "combinations of A" are many
const LISTS_NAME = w('orders|notifications|list|all|every|combinations?|mixtures?|how many|when|which|history|kab|kab se|suchi|kaun ?s[iae]|kons[iae]|'
  + 'kitn[ie]|aadesh|adesh|कब|सूची|लिस्ट|सभी|कौन|कितने|कितनी|आदेश|आदेशों|मेल');
const ILL = w('cough|cold|flu|fever|pain|pain ?killers?|khaa?nsi|sardi|[zj]ukaa?m|bukhaa?r|dard|खांसी|खाँसी|सर्दी|ज़ुकाम|ज़ुकाम|जुकाम|बुखार|बुख़ार|दर्द');      // what a family writes when it does not know the name of the medicine
const MAY = w('can|may|could|sell|sold|buy|take|give|legal|allowed|sakt[aei]|bech\\w*|सकते|सकता|सकती|बेच|बेचना|बेचें|ले|दे|दें');
const SAYS = w('says?|said|text|read|quote|words?|written|printed|content|kya likha|likha|क्या लिखा|लिखा|शब्द|पाठ');
const COURT = w('courts?|high court|supreme court|judges?|judge?ments?|quash(?:ed)?|set(?:ting)? aside|struck down|stay(?:ed)?|ada+lat\\w*|kort|'
  + 'nyayalay|अदालत|अदालतों|कोर्ट|कोर्टों|न्यायालय|हाईकोर्ट');
const STAYED = w('stay(?:ed)?|on hold|sthagit|स्थगित|स्टे|(?:अदालत|अदालतों|कोर्ट|न्यायालय) ने (?:\\S+ ){0,3}रोक (?:लगाई|लगायी|लगा दी)');
const UPHELD = w('restored?|upheld|br(?:ing|ought) back|bahal|बहाल|(?:वापस|फिर(?: से)?|दोबारा) लागू');
const LIFTED = w('lift(?:ed|s)?|withdr(?:ew|awn|aw)|revoke[ds]?|rescind(?:ed|s)?|reversed|reversals?|cancell?ed|wa+pas|va+pas|hata|hati|hatai|hatayi|'
  + 'वापस|हटी|हटा|हटाई|हटाया');
const SUSPENDED = w('suspend(?:ed)?|suspensions? of|suspension|nilambit|निलंबित|निलंबन');
const RESTRICTED = w('restrict(?:ed|ions?)|conditions?|conditional|warnings?|shart\\w*|शर्त|शर्तों|चेतावनी');
const BENCHES = [['Supreme Court', w('supreme(?: court)?|सुप्रीम|उच्चतम|सर्वोच्च')], ['Delhi High Court', w('delhi|dilli|दिल्ली')], ['Karnataka High Court', w('karnataka|कर्नाटक')], ['Madras High Court', w('madras|chennai|मद्रास')]];
const STOP = new Set(`a an the is are was were be been being am do does did done has have had having can could may might must shall should will would to of in on at by for from with
without within into onto about against and or not no nor but if then than that this these those there here it its he she his her him they them their we our us you
your i me my mine who whom whose what which when where why how any all some every each other another same such anything something everything only also just still yet already ever never now today
currently present please kindly tell show give let know want need see find get say says said mean means like so very too more most much many above below under over
than force effect delhi karnataka madras chennai dilli restore restored upheld brought bring back radd bahal रद्द बहाल दिल्ली कर्नाटक मद्रास first oldest earliest
purana purani puran pehla pehli pehle पहला पहली पुराना पुरानी सबसे sabse happen happened happens haal kis kisne hatayi hatai hatana किस किसने mujhe muje hume humko
isko usko unko inko lete leta leti liya khaya khate khati deta dete deti likha likhi hu hoon hun sir madam doctor physician directed each uncoated coated film bill bills
invoice receipt batch mfg mfd exp expiry mrp rs lic licence license ji bhai didi namaste plz pls kripya jankari info information check चेक जानकारी really actually truly exactly currently
officially sach asli नियम कानून niyam kanoon kanun सच वाकई मुझे हमें इसको उसको उनको लेता लेती लेते खाता खाती खाते खाया लिखा लिखी हूं डॉक्टर जी सर भाई दीदी नमस्ते
कृपया hello hi hey thanks thank ok okay yes rx ds forte umar umr umra medicine medicines medicinal drug drugs pill pills product products pack packs strip strips brand brands generic
combination combinations mixture mixtures fixed dose fdc fdcs formulation formulations preparation preparations ingredient ingredients containing contain contains
order orders notification notifications notice gazette government govt central india indian country rule rules act law section list lists name names named ban bans
banned banning prohibit prohibited prohibition prohibitions stop stops stopped restrict restricted restriction restrictions suspend suspended suspension revoke
revoked lift lifted withdrawn withdrew rescinded legal illegal allowed allow safe sale sales sell sells selling sold buy buying take takes taking taken use uses used
using user cleared okay fine good bad reason reasons grounds because print printed page pages text word words quote read written court courts high supreme judge
judgment judgement set aside quashed stayed hold year years month months day days week weeks since after before until between last past new newest latest recent
recently change changes changed update updated old older came come comes coming issued made make found date dated number numbers entry entries thing things shop
chemist pharmacy patient patients person people someone kind type types off out up down long ago lately mg mcg ml iu tablet tablets capsule capsules syrup injection
wife husband mother father son daughter kya hai hain ho hota hoti hote tha thi the ka ki ke ko se me mein par pe aur ya bhi hi to toh na nahi nahin ye yeh wo woh is
us iska uska iske liye kaun kaunsi kaunse kaunsa konsi konse konsa si sa kitni kitne kitna kab kahan kaise kyu kyun kyon kyo karan wajah matlab batao bataiye bataye
dikhao dikhaiye dikhaye suno sab sabhi suchi dawa dawai dawaiyan dawaiya dawaiyon dawao aadesh adesh band rok roki roke lagi laga lagayi lagai pratibandh
pratibandhit bain bharat sarkar sakte sakta sakti le lena de dena kha khana bech bechna bechne bikri kar karna kare raha rahi rahe gaya gayi gaye gya hua hui hue
naya naye nayi nai badla badli badlav baad pehle tak abhi aaj kal pichle pichhle pichla wala wali wale mai main hum aap mera meri mere apna apni apne adalat court ne
diya di kiya wapas hata hati dukan medical store goli shart क्या है हैं हो होता होती होते था थी थे का की के को से में पर और या भी ही तो न ना नहीं यह ये वह वे वो इस
उस इसका इसकी इसके उसका लिए कौन कौनसी कौनसे सी सा कितनी कितने कितना कब कहां कैसे क्यों क्यूं कारण वजह मतलब अर्थ बताओ बताएं बताइए दिखाओ दिखाएं दिखाइए सब सभी सूची दवा
दवाएं दवाई दवाइयां दवाइयों दवाओं आदेश आदेशों बंद रोक रोकी रोके बैन लगी लगा लगाई लगाया प्रतिबंध प्रतिबंधित भारत सरकार सकते सकता सकती ले लेना दे देना दें खा खाना बेच
बेचना बेचने बेचें बिक्री कर करना करें रहा रही रहे गया गई गए हुआ हुई हुए नया नई नए नये आए आई आया आये ऑर्डर ऑर्डरों aaye aaya aayi aya aye ayi बदला बदली बदलाव बाद पहले
तक अभी आज कल पिछले पिछली पिछला वाला वाली वाले मैं हम आप मेरा मेरी मेरे अपना अपनी अपने अदालत अदालतों कोर्ट ने दिया दी किया वापस हटी हटा हटाई दुकान मेडिकल स्टोर गोली
लेकर शर्त साल वर्ष महीने दिन सीमा धारा साथ मिलेगी मिलेगा मिलती मिलता बिक देखिए कीजिए राजपत्र नाम जो कोई कुछ सकती बारे व एवं
थीं हुईं हुवा हुयी गयी गये गईं किए किये कीं करता करते करती करो करूं करने करनी कराना करवाना कीजिये दिए दिये दीं दीजिए दीजिये दीजियेगा दो देते देता देती देनी
देने दूं लिये लिया ली लीं लो लूं लेने लेनी लेंगे रहीं रहूं रहता रहती रहते सका सकी सके सकूं सकेंगे सकेगा सकेगी मिलते मिलेंगी मिलेंगे मिल मिला मिली मिले बता
बताए बताये बताना दिखा दिखाना किसे किसको किन किनको किन्हें कौनसा परसों हमारे हमारा हमारी आपके आपका आपकी आपको तुम तुम्हें तुम्हारा तुम्हारी तुम्हारे तू तेरा
तेरी इन्हें उन्हें इनको इनके उनके जिन जिनका जिनकी जिनके जिसकी जिसके जिसको मत सन महीना महीनों लिस्ट हाई सुप्रीम जा जाना जाए जाये जाएं जाते जाती जाता जाओ जाऊं
जाएगा जाएगी जाएंगे रख रखूं रखें रखा रखी रखे रखना रखने पास होगा होगी होंगे होना होनी होने हुं चाहिए चाहिये चाहते चाहता चाहती लागू लगाए लगाये लगाना लगाने हटाए
हटाये हटाया हटायी हटाना हटाने आ आता आती आते evam tatha va bare baare kin gyi gye karta karti karte karo karu kijiye dijiye dijie rakh sake saku lun loon
hamare hamara hamari aapke aapka aapki tumhare quash`.split(/\s+/));
const SALTS = new Set(`hydrochloride hcl dihydrochloride sodium potassium maleate phosphate sulphate sulfate citrate tartrate succinate fumarate mesylate besylate magnesium`.split(' '));
const BEHIND = new Set('trihydrate dihydrate monohydrate anhydrous ip bp usp ep eq equivalent base micronised micronized'.split(' '));      // words a pack prints behind a name
const UNITS = { mg: 'mg', mgs: 'mg', mcg: 'mcg', ug: 'mcg', g: 'g', gm: 'g', gms: 'g', gram: 'g', grams: 'g', ml: 'ml', iu: 'iu', '%': '%', '%ww': '%w/w', '%wv': '%w/v', units: 'units', spunits: 'sp units', milligram: 'mg', milligrams: 'mg', microgram: 'mcg', micrograms: 'mcg', 'मिग्रा': 'mg', 'एमजी': 'mg', 'मिलीग्राम': 'mg', 'मिलि': 'mg' };
export const ORDINARY = new Set(`cough coughing cold fever pain pains painful painkiller painkillers sugar diabetes diabetic bp headache allergy allergies allergic kaf acidity gas gastric vomiting vomit nausea diarrhoea diarrhea loose motion motions infection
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
hard gelatin shell shells incl inclusive taxes free mfr mktd mkt healthcare medicals resell reselling along mixed dr patta patte dibba dibbe sthiti bd od tds
tid qid sos swallow swallowed swallowing water shopkeeper shopkeepers pharmacist pharmacists chemists druggist druggists price prices pricing cost costs
priced पापा मम्मी बाबा अम्मा बेटा बेटी बेटे बेटियों बच्ची पति पत्नी सास ससुर मामा मामी मौसी ताऊ रिश्तेदार महिला महिलाएं महिलाओं पुरुष पुरुषों व्यक्ति
व्यक्तियों लोग बूढ़ा बूढ़ी बूढ़े बूढ़ों बुजुर्ग बुजुर्गों नवजात गर्भवती गर्भावस्था मलहम क्रीम जेल खतरनाक खतरा नुकसान नुकसानदेह नुकसानदायक हानिकारक हानि जहर
जहरीली अवैध वैध कानूनन फैसला फैसले मुकदमा मुकदमे केस मामला मामले खुराक खुराकें डोज बेची बेचा बेचे बेचता बेचती बेचते बेचनी बेचूं बेचो बिकेगी बिकेगा खरीदें
खरीदूं खरीदते खरीदनी खाई खायी खाऊं खाएं खाये खाए खाओ खानी खाने खिला खिलाना खिलाई खिलाया खिलाएं खिलाऊं खिलाते पी पिया पीना पीनी पीने पीते पीता पीती पिएं पिला
पिलाना पिलाई पिलाया पिलाएं पिलाऊं पिलाते इलाज इलाजों उपचार स्थगित निलंबित निलंबन रुका रुकी रुके रोकना रोका छोड़ना छोड़ किट डिब्बी पुड़िया गोलियों दाम कीमत
मूल्य रुपये रुपए रुपया महंगी महंगा सस्ती सस्ता असली नकली नया पुरानी एक्सपायर एक्सपायरी तारीखें दिनांक दि ता समय टाइम मिनट घंटा घंटों हफ्ता महीनेभर सालभर बीमार
बीमारियों तबीयत तबियत हालत बुखारी सलाह सुझाव राय मदद सहायता सवाल जवाब प्राइवेट ऑनलाइन ऑफलाइन गोदाम माल सप्लाई सप्लायर थोक खुदरा धाराएं सूचना खबर अखबार समाचार
टीवी इंटरनेट वेबसाइट मोबाइल फोन व्हाट्सएप मैसेज संदेश फोटो लिखकर पढ़ा पढ़ना पढ़कर देखा देखना देखकर देखो समझ समझा समझना समझाओ सोच सोचा शायद जरूर बिल्कुल बिलकुल
वास्तव असल आजकल फिलहाल अभीतक हमेशा कभी अक्सर बारबार अचानक सिर्फ केवल बस खाली पेटदर्द बदनदर्द जोड़ सांस एलर्जिक चक्कर कब्ज अपच घबराहट बेचैनी चिंता डर परेशान
परेशानी दिक्कत समस्या तकलीफ जानवर कृषि किसान किसानों खेत डेयरी दूध अंडे मांस पूरा पूरी पूरे सारा सारी सारे आधा आधी कितना इतना इतनी इतने उतना दूसरा दूसरी दूसरे
अलग अलगअलग वही यही वैसा ऐसा ओर तरफ नीचे ऊपर अंदर बाहर आगे पीछे बीच सामने दौरान खिलाफ विरुद्ध मुताबिक अनुसार अलावा सिवाय बजाय वरना नहीतो चूंकि कि wef dinank`.normalize('NFC').split(/\s+/));
const CLASSES = new Set(['vaccine', 'vaccines', 'antibiotic', 'antibiotics', 'steroid', 'steroids', 'टीका', 'टीके']);
const STEROID = /(?:sone|olone|onide|betasol)$/i, ANTIBIOTIC = /cillin|mycin|micin|floxacin|cycline|penem|^cef|nidazole|phenicol|zolid/i;
const OF_CLASS = new Map([['steroid', STEROID], ['steroids', STEROID], ['antibiotic', ANTIBIOTIC], ['antibiotics', ANTIBIOTIC]]);      // "dexamethasone steroid tablet" says what it is; "paracetamol steroid tablet" names a second medicine
const OTHER_UNITS = new Set(['million', 'billion', 'crore', 'crores', 'lakh', 'lakhs', 'lac', 'miu', 'meq', 'mmol', 'kg', 'cm', 'mm', 'cc', 'litre', 'liter', 'ltr', 'spores', 'cfu']);      // a number in front of these is no number of mg
const RELEASE = new Set(['cr', 'er', 'pr', 'sr', 'xr']);
const SLOW = new Set([...RELEASE, 'sustained', 'extended', 'modified', 'controlled', 'prolonged', 'immediate', 'release']);
const EATEN = new Set([...RELEASE, 'tablet', 'tablets']);                  // words that some printed names end in ("fluconazole tablet"), and that also say what the product is
const JOINS = new Set(['&', '+', ',', '/', ';', 'and', 'aur', 'evam', 'plus', 'tatha', 'with', 'एवं', 'और', 'तथा']);
const MARKS = new Set('+,;/&()[]:|=');
const LESS = new Set('without no not minus excluding bina बिना'.split(' ')), HOLDING = new Set('containing contain contains with any the added having'.split(' ')), LESS_FIRST = /^(?:without|no|not|minus|excluding|bina|बिना)(?![\w\u0900-\u097F])/i;      // "A without B", "A not containing B"
const ASKS = new Set('is are the a in india kya hai hain है हैं क्या'.split(' '));
const PIECES = new Set(['capsules', 'goli', 'goliya', 'goliyan', 'tablets', 'गोलियां', 'गोली']);
const COUNTED = new Set([...PIECES, 'bottles', 'boxes', 'nos', 'packets', 'packs', 'pcs', 'pieces', 'sachets', 'strip', 'vials', 'day', 'days', 'din', 'mahine', 'month', 'months', 'old', 'saal', 'sal', 'strips', 'times', 'year', 'years', 'yr', 'yrs', 'दिन', 'महीने', 'वर्ष', 'साल']);
const USUAL = new Set(['10', '12', '14', '15', '20', '28', '30']);         // tablets in a pack: "metformin 10 tablets" says how many, not how strong
const TABS = new Set([...PIECES, 'tab', 'tabs', 'cap', 'caps', 'box']);
const FORM_WORDS = 'oral\\s+liquids?|tab(?:let)?s?|cap(?:sule)?s?|syrups?|syp|susp(?:ensions?)?|inj(?:ections?)?|drops?|gels?|creams?|ointments?|lotions?|sprays?|goli(?:ya+n?)?|गोली|गोलियां|टैबलेट|कैप्सूल|सिरप|इंजेक्शन|ड्राप्स?|ड्रॉप्स?|मलहम|मरहम|क्रीम|जेल';
const FORM = w(FORM_WORDS), FORM_FIRST = new RegExp(`^(?:${FORM.source})`, 'i'), isForm = x => new RegExp(`^(?:${FORM_WORDS})$`, 'i').test(x);
const NUMBER = /^[<>]?\d{1,7}(?:\.\d{1,4})?$/;
const BOUND = /\b(above|below)\s+(\d{1,7}(?:\.\d{1,4})?)\s*(?=%|mgs?\b|mcg\b|gm?\b|iu\b|(?:sp\s+)?units?\b)/gi;          // limits() in app/amounts.js writes every limit like this
// What stands on a bill beside the product: the number of the batch or the bill, "2000 nos", "IP 2022", "Schedule H1", "45 M" for a man of 45.
const NO_CODE = '(?:on|of|dt|is|was|in|for|exp|mfg|mfd|pkd|and|the|no|not|to|by|at|tab|cap|syp|inj|old|new|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)';
const NO = r`(?:no\.?|number|code|#|नं\.?|नंबर|संख्या)`, CODE = r`\s*[:#.-]*\s*(?=[a-z/-]*[0-9])[a-z0-9/-]+`;
const NOT_AN_AMOUNT = r`(?!\s*(?:%|(?:mgs?|mcg|gm?|ml|iu|units?|एमजी|मिग्रा)(?![a-z])))`;
const BILL = gi([
  r`${B}(?:batch|lot|बैच|b\.?\s?n(?=[o.\s-]))(?:\.?\s?${NO})?o?\.?\s*[:#.-]*\s*(?:(?!${NO_CODE}${E})[a-z]{1,3}\s+)?${CODE}(?:\s+[0-9]{1,2}[/-](?:[0-9]{4}|[0-9]{2})(?![0-9/-]))?${E}`,      // "AB12 05/2026": the month is on the pack too
  r`${B}(?:bill|invoice|challan|receipt|licen[cs]e|lic|gst|serial|sr|s|ref|sales\s+order|बिल|लाइसेंस)\.?\s?${NO}${CODE}${E}`,
  r`${B}hsn(?:\s?code)?${CODE}${E}`,
  r`(?<![\w+./-])(?<!\+ )[a-z]{1,3}-?[0-9]{4,6}[a-z]?(?![\w/-])${NOT_AN_AMOUNT}`,                                                      // "T-4512": the batch in a stock list
  r`${B}sch(?:edule|\.)?\s+[a-z][0-9]?${E}`,
  r`${B}(?:qty|quantity|मात्रा)\s*[:=.-]?\s*[0-9]{1,6}(?![0-9]|[./-][0-9])${NOT_AN_AMOUNT}`,
  r`${B}(?:i\.?p|b\.?p|u\.?s\.?p|e\.?p)\.?[\s,:'(-]*(?:19|20)[0-9]{2}(?![0-9])|${B}(?:(?:i|b|u\.\s?s|e)\.\s?p|q\.\s?s)(?![a-z])\.?`,
  r`(?<![\w.])(?<!in )(?<!of )(?<!since )(?:1[89]|20)[0-9]{2}\s*(?=(?:nos|pcs|pieces|tablets?|tabs?|capsules?|caps?|strips?|boxes|packs|packets|bottles|vials|sachets|goli(?:ya+n?)?|गोली|गोलियां|पत्ते|डिब्बे|स्ट्रिप)${E})`,
  r`(?<![\w./-])(?:[0-9]{1,3}\s?/?\s?[mf]|[mf]\s?/\s?[0-9]{1,3})(?![\w/-])`,
  r`(?<![\w./-])[0-9]{1,3}\s?[ts](?![\w/-])`,                                                                                          // "15 T" and "10S" count tablets
  r`(?<![\w.])[me]\s?[.:]\s?[0-9]{1,2}[/-][0-9]{2,4}(?![\w/-])`,                                                                       // "M.05/25 E.04/27"
  r`(?:(?:below|under|above|exceeding|at)\s+)?(?<![\w.])[0-9]{1,2}\s?(?:[°º]|deg(?:rees?)?\.?)\s?c(?![a-z])|(?:below|under|exceeding)\s+[0-9]{1,2}\s?c(?![a-z])`].join('|'));
/** The text without prices, pack sizes and the numbers of bills and batches. They go before a day is looked for: "2000 nos" and "bill no 2025" name no year. */
export const withoutBill = text => withoutPack(text).replace(BILL, ' ');
export const SOME_AMOUNT = /\d\s*(?:mg|mcg|gm?|ml|iu|%)(?![a-z])/i, BARE = '([0-9]{1,7}(?:\\.[0-9]+)?)';
const NOT_MG = '(?![0-9.,/-]|\\s*(?:mgs?|mcg|gm?|iu|%|sp|units?|strips?|packs?|box(?:es)?|bottles?|pcs|pieces|years?|months?|days?|rs|rupees)(?![a-z]))';
const ABOVE = new RegExp(`(?:${B}(?:above|over|exceeding|(?:more|greater|higher)\\s+than)\\s+|>\\s*)${BARE}${NOT_MG}|(?<![\\w.,/-])${BARE}\\s+(?:(?:से|के|se|ke)\\s+)?(?:ज\\u093c?्यादा|अधिक|ऊपर|zya+da|jya+da|u+par|oopar|adhik)${E}`, 'gi');
const BELOW = new RegExp(`(?:${B}(?:below|under|(?:less|lower)\\s+than)\\s+|<\\s*)${BARE}${NOT_MG}|(?<![\\w.,/-])${BARE}\\s+(?:(?:से|के|se|ke)\\s+)?(?:कम|नीचे|kam|ni+che|neeche)${E}`, 'gi');
// Words in a question -> the word the orders use.
const GLOSS = new Map(`लेबल=label चेतावनी=warning chetavani=warning विज्ञापन=advertisement vigyapan=advertisement आयात=import aayat=import ayat=import निर्यात=export niryat=export
अस्पताल=hospital अस्पतालों=hospital aspatal=hospital समिति=committee बोर्ड=board शराब=alcohol sharab=alcohol टीका=vaccine टीके=vaccine tika=vaccine जोखिम=risk
khatra=risk खतरा=risk सरकारी=public आयुर्वेदिक=ayurvedic निर्माण=manufacture बनाना=manufacture banana=manufacture मानक=standards जांच=test केमिस्ट=retail
खुदरा=retail khudra=retail chemists=retail pharmacies=retail बारकोड=barcodes एंटीबायोटिक=antimicrobial antibiotic=antimicrobial antibiotics=antimicrobial
कैंसर=cancer cancers=cancer`.split(/\s+/).map(p => p.split('=')));

export function tidy(text) {
  const plain = String(text ?? '').normalize('NFC').replace(/[\u200b-\u200f\u2060\ufeff\u00ad]/g, '').replace(/[\p{Cc}\p{Cf}]/gu, ' ');
  return whole(signs(clean(plain)).replace(/[०-९]/g, d => String(d.charCodeAt(0) - 0x966)).replace(/[\uff0b\ufe62]/g, '+'))
    .replace(/(?<![डढ])\u093c/g, '').replaceAll('ँ', 'ं');              // letters people leave out: the dot below, and the moon over a vowel
}
export const language = text => /[\u0900-\u097F]/.test(text) || ROMAN_HINDI.test(text) ? 'hi' : 'en';

/* ---------- the medicine in a question ---------- */
const kept = new WeakMap(), nameKey = names => [...new Set(names.map(x => x.name))].sort(byText).join('+');
/** What we need to know about the names of a registry: worked out once. */
function facts(registry) {
  if (!kept.has(registry)) {
    const units = new Map(), printed = new Map(), twice = new Set(), kits = new Map(), known = new Set([...knownNames(registry)].filter(n => !GROUP_NAMES.has(n) && n !== 'alcohol'));       // for a group the orders are searched
    for (const e of registry.entries) for (const [k, { name, strength }] of e.ingredients.entries()) {
      if (e.ingredients.findIndex(i => i.name === name) < k) twice.add(name);      // one order prints it twice, as two salts
      if (!units.has(name)) { units.set(name, new Set()); printed.set(name, new Set()); }
      for (const s of [strength].flat()) if (s) { units.get(name).add(s.unit); if (s.unit === 'mg') printed.get(name).add(s.value); }
    }
    // the names of a kit: the kinds of form its order prints for each, and the packs it counts
    for (const e of registry.entries) if (e.form === 'kit' && e.match === 'exact') {
      const forms = e.text.match(gi(FORM.source)) ?? [];
      kits.set(nameKey(e.ingredients), { forms: new Set(forms.length >= e.ingredients.length ? forms.map(kindSaid) : []), packs: packsOf(e.text) });
    }
    kept.set(registry, { known, units, printed, twice, kits, sorted: [...known].sort(byText) });
  }
  return kept.get(registry);
}

/** Names written in Indian letters. One that sounds exactly like a name is taken; anything less is only offered. */
function spoken(text, registry) {
  const offers = new Map();
  if ((text.match(/[\u0900-\u0D7F]+/g) ?? []).some(x => !STOP.has(x) && !ORDINARY.has(x))) {
    const groups = new Map();
    for (const hit of findNames(text, facts(registry).sorted, registry.aliases)) groups.set(hit.heard, [...groups.get(hit.heard) ?? [], hit]);
    for (const [heard, hits] of groups) {
      if (!/[\u0900-\u0D7F]/.test(heard) || split(heard.toLowerCase()).every(x => STOP.has(x) || ORDINARY.has(x))) continue;
      if (hits[0].score === 1) text = text.replaceAll(heard, () => ` ${hits[0].name} `);
      else offers.set(heard, hits.map(h => h.name).slice(0, 3));
    }
  }
  return [text, offers];
}

/** "Paracetamol-alprazolam" are two names when both sides are names we know. "Co-trimoxazole" stays one. */
function splitNames(text, known, aliases) {
  if (!text.includes('-')) return text;
  const words = s => s.toLowerCase().match(/[a-z0-9]+/g) ?? [], named = ways => ways.some(x => x.length && known.has(canonical(x.join(' '), aliases)));
  return text.replace(/(?<=[a-z0-9])\s?-\s?(?=[a-z]{3})/gi, (hit, k, line) => {
    const left = words(line.slice(0, k)), right = words(line.slice(k + hit.length));
    return named([1, 2, 3].map(n => left.slice(-n))) && named([1, 2, 3].map(n => right.slice(0, n))) ? ' + ' : hit;
  });
}

const kindSaid = word => /^(?:tab|goli|गोल|टै)/i.test(word) ? 'tablet' : /^(?:cap|कै)/i.test(word) ? 'capsule' : word.toLowerCase();
/** readWords() for a line without the words that an order prints around its drugs. In a line that names no drug they are the question itself: "which parenterals are banned". */
export function read(line, registry) {
  const plain = orderWords(line), found = readWords(plain, registry, line);
  return found.names.length || plain === line ? found : readWords(line, registry, line);
}
/** What a line says about one product. `unknown` is every word we have no meaning for: strange() takes the ordinary ones out, and what is left is said back.
 *  `joined` are those that stand next to a plus sign, a comma or an amount, so they belong to the product, and `pressed` those next to a plus sign.
 *  `alone` are ordinary words that stand where only a name can stand: "nice 100 mg tablet". `apart`: a bar stands between two of the names.
 *  A number without a unit is read as mg, and only when the orders give the strength of that medicine in mg. Two amounts for one name ("100/200 mg",
 *  "100 mg or 200 mg") are both kept, and an amount that finds no name takes the others out: the strength stays open. `kit`: the names are the kit of one order, and the line
 *  calls them a kit, counts the packs like the order or writes only a form of that order behind each. `typed` is the line as it was written. */
function readWords(line, registry, typed) {
  const { known, units, printed, twice, kits } = facts(registry), { aliases } = registry, [ageless, age, ages] = readAge(patients(withoutBill(line)));
  const [heard, offers] = spoken(plainUnits(ageless), registry);
  let t = limits(splitNames(heard, known, aliases).replace(/(?<![\w/])w\/(?=\s)/gi, 'with')
    .replace(/\d+(?:\.\d+)?\s*(?:mg|mcg|g)\s*(?:\/|per)\s*(?!5\s*ml)(?:\d+(?:\.\d+)?\s*)?ml\b|(?:\/|\bper)\s*5\s*ml\b/gi, ' '))      // a strength per ml cannot be compared
    .replace(BOUND, (_, side, n) => ` ${side.toLowerCase() === 'above' ? '>' : '<'}${n} `);
  const said = SOME_AMOUNT.test(t);                                       // "above 100", "100 se upar". It may be an age when it is small, or when the amount was said: then it stays open
  for (const [rx, sign] of [[ABOVE, '>'], [BELOW, '<']]) t = t.replace(rx, (_, a, b) => !said && Number(a ?? b) >= 19 ? ` ${sign}${a ?? b} ` : ' ');
  t = t.replace(/(?<!\d)\.|\.(?!\d)|(?<=[a-z0-9])'s(?![a-z])|[?!।"“”'*#{}\\_~^@$–—•·∙●…]|[<>](?!\d)|(?<![\w\u0900-\u0D7F])-+|-+(?![\w\u0900-\u0D7F])/gi, ' ')
    .replace(/(\d)\s*%\s*(?:w\s*\/\s*([wv])|\(\s*w\s*\/\s*([wv])\s*\))(?![a-z])/gi, (_, d, x, y) => `${d} %w${(x ?? y).toLowerCase()} `)      // 2% w/w, 2% (w/w)
    .replace(/([+,;/&()[\]:|=])/g, ' $1 ')
    .replace(/(\d)\s*-?\s*(mg|mcg|gm|g|ml|iu|%)(?![a-z])/gi, '$1 $2 ')
    .replace(/(\d)\s*(sp\s+)?units?(?![a-z])/gi, (_, d, sp) => `${d} ${sp ? 'sp' : ''}units `).replace(/(?<=[a-z]{4})-?(?=\d)(?!\d-[a-z]{4})/gi, ' ')
    .replace(/(?<![a-z\d-])([a-z]{2,3}|vit(?:amin)?\s+(?:[ace]|[bdk]\d{1,2}(?=-)|(?:b12|b[1-79]|d[23]|k[12])(?!0)|k))-?(?=\d+(?:\.\d+)? (?:mg|mcg|gm|g|iu|%)(?![a-z]))/gi, '$1 ');      // CPM4mg, PCM325mg, vitamin C500mg, vitamin K110mg
  const tokens = split(t), low = tokens.map(x => x.toLowerCase()), at = k => low[k] ?? '', isUnit = x => Object.hasOwn(UNITS, x), bareAmount = s => s.replace(/^[<>]+/, ''), isNumber = k => NUMBER.test(at(k));
  const isCount = k => (COUNTED.has(at(k + 1)) && !(Number(bareAmount(low[k])) >= 10 && PIECES.has(at(k + 1)))) || (USUAL.has(low[k]) && TABS.has(at(k + 1)));
  let names = [], lastLess = false;
  const rest = [], spare = [], closes = new Set(), less = new Set();
  const vitamins = namesVitamin(t);
  let unsaid = false, apart = false, first = null, end = 0;
  for (let i = 0; i < tokens.length;) {
    let hit = null;
    for (let n = Math.min(6, tokens.length - i); n > 0 && !hit; n--) {
      const part = low.slice(i, i + n);
      if (part.some(x => MARKS.has(x)) || (n === 1 && ((/^\d/.test(part[0]) && !/^\d-[a-z]{4}/.test(part[0])) || STOP.has(part[0])))) continue;
      const phrase = part.join(' '), beside = JOINS.has(at(i - 1)) || JOINS.has(at(i + n));
      let name = canonical(phrase, aliases);
      if (!known.has(name) && ((n === 1 && beside) || (n > 1 && phrase.includes('sul')))) name = respelt(name, aliases, known, vitamins && JOINS.has(at(i - 1)));      // "vitamin C + E", but not "diclofenac K + vitamin C"
      if (!known.has(name) && [at(i - 1), at(i + n)].some(s => ['+', '&', 'with', 'plus'].includes(s))) name = GROUP_WORDS.find(([, rx]) => rx.test(phrase))?.[0] ?? name;      // "pain killer + diazepam" names a group; "which pain killer is banned" does not
      // "nac" and "cpm" are names beside another one or an amount
      if ((n > 1 && GROUP_NAMES.has(name)) || (known.has(name) && (phrase.length > 3 || (tokens[i] === tokens[i].toUpperCase() && tokens[i] !== low[i]) || beside || isNumber(i + n)))) hit = { n, name, phrase };
    }
    if (!hit) {
      if (isNumber(i) && isUnit(at(i + 1))) { spare.push(`${tokens[i]} ${UNITS[low[i + 1]]}`); i += 2; } else rest.push(i++);
      continue;
    }
    const start = i, { name, phrase } = hit, last = phrase.split(' ').at(-1), added = JOINS.has(at(i - 1));
    first ??= i;
    apart ||= names.length > 0 && low.slice(end, i).includes('|');
    i += hit.n;
    while (SALTS.has(at(i)) || BEHIND.has(at(i))) i++;
    let k = i;
    while ([SLOW, SALTS, BEHIND].some(s => s.has(at(k))) || ['(', ')'].includes(at(k))) k++;      // "metformin (SR) 850 mg"
    if (k > i && isNumber(k) && isUnit(at(k + 1))) { for (; i < k; i++) if (SLOW.has(low[i])) rest.push(i); }
    let j = i;
    while (['(', ':', '='].includes(at(j))) j++;
    const found = [];                                                     // [[amount, unit or null], ...]
    while (isNumber(j)) {
      const after = at(j + 1), unit = isUnit(after) ? UNITS[after] : null;
      if (OTHER_UNITS.has(after) || (!unit && isCount(j))) break;
      found.push([low[j], unit]);
      i = j += unit ? 2 : 1;
      const again = (at(j) === '/' && !COUNTED.has(at(j + 2)))
        || (unit && [',', ';', '&', '+', 'and', 'or'].includes(at(j)) && isUnit(at(j + 2)) && (j + 3 >= low.length || MARKS.has(low[j + 3]) || STOP.has(low[j + 3])));
      if (!again || !isNumber(j + 1)) break;
      j++;
    }
    unsaid ||= found.length > 0 && !found.some(([, u]) => u);
    const lastUnit = found.findLast(([, u]) => u)?.[1] ?? (units.get(name)?.has('mg') ? 'mg' : null);
    const strength = lastUnit && found.length ? found.map(([n, u]) => `${found.length > 1 ? bareAmount(n) : n} ${u ?? lastUnit}`).join('/') : null;
    const same = names.find(x => x.name === name);
    if (!same || (added && twice.has(name))) names.push({ name, typed: phrase, strength });      // "metoprolol tartrate + metoprolol succinate"
    else if (strength && strength !== same.strength) same.strength = [same.strength, strength].filter(Boolean).map(bareAmount).join('/');      // "nimesulide 100 mg or nimesulide 200 mg"
    end = i;
    closes.add(i - 1);
    if (EATEN.has(last)) rest.push(last);
    let b = start - 1;
    while (HOLDING.has(at(b))) b--;
    lastLess = (LESS.has(at(b)) && at(b - 1) !== 'or') || (at(start - 1) !== '+' && ((['ke', 'के'].includes(at(i)) && ['bina', 'बिना'].includes(at(i + 1))) || at(i) === 'free'))
      || (lastLess && ['or', 'nor', '/', 'and', '&', 'ya', 'या', 'aur', 'और'].includes(at(start - 1)));
    if (lastLess) less.add(name);
  }
  let without = names.filter(x => less.has(x.name)).map(x => `without ${x.typed}`);                // "A without B" is not A + B: B is said back, and only A is looked up
  if (without.length < names.length) names = names.filter(x => !less.has(x.name)); else without = [];
  const words = rest.map(x => typeof x === 'string' ? x : tokens[x]), bare = words.filter(x => NUMBER.test(x));
  const packs = [...new Set(spare)].filter(s => !s.endsWith(' ml') && !(s.endsWith(' g') && Number(bareAmount(s.slice(0, -2))) >= 5));       // "60 ml" and "15 g" are the size of a bottle and a tube
  let placed = false;
  if (names.length === 1 && packs.length) {
    const all = [names[0].strength, ...packs].filter(Boolean);
    names[0].strength = [...new Set(all.map(s => all.length > 1 ? bareAmount(s) : s))].join('/');
  } else if (names.length > 1) {
    const tail = names.at(-1).strength ?? '', unitOf = s => s.slice(s.indexOf(' ') + 1), has = (x, s) => s.endsWith(' mg') && Boolean(printed.get(x.name)?.has(Number(s.slice(0, -3))));
    let series = [];
    if (/\/[0-9]/.test(tail) && !names.slice(0, -1).some(x => x.strength)) series = tail.split(/\/(?=[0-9])/);      // "glimepiride + metformin 1 mg/500 mg"
    else if (!names.some(x => x.strength) && bare.length + spare.length === names.length && words.includes('/')) {      // "2/15/850 mg"
      series = /\d[\d./\s]*/.exec(t)[0].match(/\d+(?:\.\d+)?/g).map(v => `${v} mg`);
    }
    // One amount for each name, in their order, unless all of them may be strengths of the last one.
    placed = series.length === names.length && (names.every((x, k) => has(x, series[k])) || !series.every(s => has(names.at(-1), s)));
    if (placed) names.forEach((x, k) => { x.strength = units.get(x.name)?.has(unitOf(series[k])) ? series[k] : null; });
  }
  const loose = rest.filter(k => typeof k === 'number' && names.length && k > first && isNumber(k) && !COUNTED.has(at(k + 1)) && !isCount(k)).map(k => Number(bareAmount(low[k])));
  // An amount that belongs to nobody: none of the others is sure. "200 mg 10" is a count.
  if (!placed && ((names.length > 1 && packs.length) || loose.some(n => n >= 19 || unsaid))) for (const x of names) x.strength = null;
  const q = parseQuery({ text: PLAIN.reduce((s, [rx, plain]) => s.replace(new RegExp(rx, 'gi'), plain), words.join(' ')), age, ages, plain: true }, {});
  const core = x => x.replace(/^[-.%]+|[-.%]+$/g, ''), left = new Set(q.ingredients.flatMap(x => split(x.typed)).map(x => core(x.toLowerCase())));
  const spread = low[rest.find(k => names.length && typeof k === 'number' && k >= end && ['gel', 'soap'].includes(low[k]) && !JOINS.has(at(k + 1)))] ?? null;      // "vitamin E soap for back pain": not at the end, where check() takes it for the form
  let unknown = [];
  const joined = [], pressed = [], alone = [];
  const only = !names.length && rest.filter(k => /\p{L}/u.test(low[k]) && !isUnit(low[k]) && !isForm(low[k])).length === 1;      // nothing else in the line can be the name
  for (const k of rest) {
    const x = low[k];
    if (typeof k === 'string' || unknown.includes(x) || !/\p{L}/u.test(x) || [STOP, BEHIND, SLOW, OTHER_UNITS].some(s => s.has(x)) || isUnit(x) || !left.has(core(x))) continue;
    const n = k + (isNumber(k + 1) ? 2 : 1), amount = n > k + 1 && isUnit(at(n));      // "oflox 200 + ..." and "oflox 200 mg + ..."
    const sides = names.length ? [k > 1 ? at(k - 1) : '', at(amount ? n + 1 : n)] : [];
    if (((SALTS.has(x) || (names.length && isForm(x))) && !sides.includes('+')) || ([...x].length === 1 && !names.length)) continue;      // "... + magnesium" is an ingredient, "(as sodium)" is not, and a second form ("ointment drops") is no name
    unknown.push(x);
    if (amount || sides.some(s => JOINS.has(s))) joined.push(x);
    if (sides.includes('+')) pressed.push(x);
    if (!ORDINARY.has(x)) continue;
    const next = at(amount ? n + 1 : n), before = at(k - 1), form = isForm(next), last = !next || form;
    if (only || (amount && (!names.length || JOINS.has(before))) || (last && closes.has(k - 2) && ['and', '&', 'plus', 'aur', 'और', ','].includes(before)) || (form && JOINS.has(before))
      || (OF_CLASS.has(x) && last && closes.has(k - 1) && !OF_CLASS.get(x).test(names.at(-1).name))) alone.push(x);
  }
  for (const heard of offers.keys()) {                                    // what sounds nearly like a name counts as one word
    unknown = [...unknown.filter(x => !split(heard.toLowerCase()).includes(x)), heard];
    joined.push(heard);
  }
  unknown.push(...without);
  joined.push(...without);
  const order = kits.get(nameKey(names)), forms = low.filter(isForm).map(kindSaid), saidKit = q.kit || Boolean(order?.packs && packsOf(typed) === order.packs);
  const each = order && !names.some(x => x.strength) && !saysNoKit(typed) && forms.length >= names.length && forms.every(f => order.forms.size ? order.forms.has(f) : ['tablet', 'capsule'].includes(f))      // a number of strips, a strength or a dose beside a name: these are packs of their own
    && rest.every(k => typeof k === 'string' || [MARKS, JOINS, ASKS].some(s => s.has(low[k])) || isForm(low[k]) || BANNED.exec(low[k])?.[0] === low[k]);
  const kit = Boolean(order && (saidKit || each));
  let form = kit && (saidKit || order.forms.size) ? 'kit' : q.form ?? spread;
  if ([null, 'kit'].includes(form) && !kit && byAnyRoute(typed) && byMouth(names.map(x => x.name), registry.entries)) form = 'oral';
  return { names, unknown, joined, pressed, alone, apart, offers, kit, form, release: q.release, coat: q.coat, age: q.age, ages: q.ages, species: q.species, animal: q.animal, child: q.child };
}

/** Up to three names we know that are close to this word. */
function near(word, registry) {
  if ([...word].length < 5) return [];
  const pool = new Map([...facts(registry).known].map(n => [n, n])), limit = word.length < 7 ? 1 : 2, found = [];
  for (const [k, n] of Object.entries(registry.aliases)) pool.set(k, n);
  for (const [k, n] of pool) { const d = distance(word, k); if (d <= limit) found.push([d, n]); }
  return [...new Set(found.sort((a, b) => a[0] - b[0] || byText(a[1], b[1])).map(x => x[1]))].slice(0, 3);
}

/** Words beside the medicine that we do not understand and that are on no list of ordinary words. They may be part of the product, so they are never dropped: they are said back. */
export function strange({ unknown, joined, pressed, alone }) {
  const ofAClass = x => CLASSES.has(x) || parseQuery(x, {}).ingredients.some(i => GROUP_NAMES.has(i.name));      // "gel" and "kit" are no ingredient at all
  return unknown.filter(x => !ORDINARY.has(x) || pressed.includes(x) || alone.includes(x) || (joined.includes(x) && ofAClass(x)));
}
/** Strange words that are probably names: joined to the product, close to a name we know, or next to a name in a short line. */
function doubtful(product, line, registry) {
  const brief = product.names.length && split(line).length <= 5;
  return strange(product).filter(x => brief || product.joined.includes(x) || near(x, registry).length);
}

/** check() for what read() found. `extra` are the words that may be names we do not know. */
export function lookUp(product, extra, registry, on = null) {
  const ingredients = [...product.names.map(({ typed: name, strength }) => ({ name, strength })), ...extra.map(name => ({ name, strength: null }))];
  for (const n of ingredients) n.strength = n.strength?.replace(/^>/, 'above ').replace(/^</, 'below ') ?? null;      // ">100 mg" is "above 100 mg" for the lookup
  const { form, release, coat, age, ages, species, animal } = product;
  const a = check({ ingredients, odd: extra, form, release, coat, age, ages, species, animal }, registry, on);
  for (const [word, offered] of product.offers) if (Object.hasOwn(a.suggestions, word)) a.suggestions[word] = offered;
  return a;
}

/** Is it only said what the product is for? "Tablet for fever" beside a name is no question about a dose. */
export const forUse = text => !ADVICE.test(withoutDosePack(text)) && !BODY.test(text.replace(new RegExp(FOR_USE, 'gi'), ' '));

/** check() for the names we know in a line that also holds one we do not, when an order stops them. The word we do not know must never hide a ban. */
export function knownPart(product, registry, on = null) {
  const a = product.names.length ? lookUp({ ...product, offers: new Map() }, [], registry, on) : null;
  return a?.result === 'MATCH' && ACTIVE.slice(0, 2).includes(a.status) ? a : null;
}

/** The line without the words about dose and side effects. A bar stands for them: "nimesulide instead of paracetamol" does not join the two. */
export const askedAbout = text => [ADVICE, BODY].reduce((s, rx) => s.replace(gi(rx), ' | '), text);

/** check() for the product in a question about a dose or side effects, when an order stops it. null: only the advice is given.
 *  "Oxytetracycline syrup for cough" asks nothing about a dose: there an open question and a name we do not know are said too. */
export function stoppedAnyway(text, registry, on = null) {
  const use = forUse(text), found = read(use ? text : askedAbout(text), registry), odd = strange(found);
  if (!found.names.length || (found.apart && !use)) return null;
  const a = lookUp(found, odd, registry, on), stops = a.result === 'MATCH' && ACTIVE.slice(0, 2).includes(a.status);
  if (odd.length && !use && a.result !== 'MATCH' && !knownPart(found, registry, on)) return null;
  return stops || (odd.length && !use) || (use && a.result !== 'NOT_FOUND' && (a.ask.length || a.result !== 'CONDITIONAL')) ? a : null;
}

/* ---------- dates in a question ---------- */
const MONTHS = new Map(['january jan जनवरी janvari', 'february feb फरवरी farvari', 'march mar मार्च', 'april apr अप्रैल',
  'may मई', 'june jun जून joon', 'july jul जुलाई julai', 'august aug अगस्त agast',
  'september sep sept सितंबर सितम्बर sitambar', 'october oct अक्टूबर अक्तूबर aktubar', 'november nov नवंबर नवम्बर navambar', 'december dec दिसंबर दिसम्बर disambar'].flatMap((names, i) => names.split(' ').map(m => [m, i + 1])));
const MON = `(?:${[...MONTHS.keys()].sort((a, b) => b.length - a.length).join('|')})${E}`;
const NO_UNIT = r`\s*(?:%|(?:mgs?|mcg|ug|µg|g|gms?|ml|iu|i\.u|sp|units?|million)(?![a-z]))`, N = r`[^\w\u0900-\u097F]*`;
// What writtenDays() leaves: a day as 2024-06-15, a month as "june 2024", and a year alone.
const DATE = gi(r`(?<![\w./-])(\d{4})-(\d\d)-(\d\d)(?![\w-])|${B}(${MON})\s+(\d{4})(?!\d)|(?<![\w.])((?:1[89]|20)\d\d)(?!\w|\.\d|${NO_UNIT})`);
// A day that belongs to the pack ("Mfg. 05/2025", "expired in May 2026", "made in India 2025") says nothing about the day that is asked for.
const PACK_DAY = new RegExp(r`${B}(?:(?:mfg|mfd|mfr|mkd|pkd|manufactur(?:e|ed|ing)|pack(?:ed|ing)|produc(?:ed|tion)|exp(?:iry|ires?|ired|iring)?|best before|use (?:before|by)|एक्सपायरी|समाप्ति|निर्माण|(made|printed))${E}${N}`
  + r`(?:(?:date|dt|day|month|year|on|by|no|is|was|in|of|the|before|till|until|up ?to|india)${E}${N})*|(?:valid(?:ity)?|batch|lot|b\.?\s?no)${E}${N}`
  + r`(?:(?:date|dt|on|by|no|is|till|until|up ?to)${E}${N})*)(?:\d{1,2}[./-])?$`, 'i');
const RULES = w('orders?|notifications?|rules?|bans?|changes?|lists?|आदेश|आदेशों');
// Words that only say that a day follows. They go with the day: "दिनांक" is on every Hindi bill and is no name of a medicine.
const DAY_LABEL = new RegExp(r`${B}(?:as\s+(?:of|on)|दिनांक|दि\.?|ता\.?|तारीख|सन्?|w\.?\s?e\.?\s?f\.?|dated?|dt\.?)[\s.:-]*$`, 'i');
const SPANS = '(days?|weeks?|months?|years?|yrs?|din|hafte|hafta|mahi?n[ea]|sa+l|दिनों|दिन|हफ्ते|हफ्ता|हफ्तों|सप्ताह|महीनों|महीने|महीना|सालों|साल|वर्षों|वर्ष)', WAS = `\\s+(?:ago|back|pe?hle|pahle|पहले|पूर्व)${E}`;
const NUMBERS = 'an?|one|two|three|four|five|six|ten|ek|do|teen|cha+r|pa+nch|एक|दो|तीन|चार|पाँच|पांच|छह|छः|दस';
const LONG_AGO = r`(?<![\w\u0900-\u097F./-])(?:(\d{1,3})\s*|(${NUMBERS})\s+)${SPANS}${WAS}`;
const AGO = new RegExp(`${B}(?:last|past|previous|pich?h?l[aei]|पिछले|पिछली|पिछला|बीते)\\s+(?:(\\d{1,3}|one|two|three|six|ek|do|teen|एक|दो|तीन|छह|छः)\\s+)?${SPANS}${E}`, 'i');
const THIS = /(?<![\w\u0900-\u097F])(?:this|is|इस)\s+(year|month|week|sa+l|mahi?ne|hafte|साल|वर्ष|महीने|हफ्ते|सप्ताह)(?![\w\u0900-\u097F])/i;
const FROM_BEFORE = /(?:since|from|after|post|between)[^\w\u0900-\u097F]*(?:the\s+)?$/i;
const FROM_AFTER = /^[^\w\u0900-\u097F]*(?:ke|के)?\s*(?:se|से|ba+d|बाद|onwards?|and later)(?![\w\u0900-\u097F])/i;
const TO_BEFORE = /(?:before|until|till|up\s?to|by)[^\w\u0900-\u097F]*(?:the\s+)?$/i;
const TO_AFTER = /^[^\w\u0900-\u097F]*(?:tak|तक|se\s+pe?hle|से\s+पहले)(?![\w\u0900-\u097F])/i;
/** The word lists, for the test that compares them with those of rokpatra/search.py (tests/app/ways.test.mjs). */
export const WORDS_OF = { STOP, ORDINARY, SALTS, PRINTED: BEHIND, OTHER_UNITS, CLASSES, SLOW, EATEN, JOINS, MARKS, PIECES, COUNTED, _MONTHS: MONTHS.keys() };
const COUNT = new Map(Object.entries({ one: 1, two: 2, three: 3, six: 6, ek: 1, do: 2, teen: 3, 'एक': 1, 'दो': 2, 'तीन': 3, 'छह': 6, 'छः': 6,
  a: 1, an: 1, four: 4, five: 5, ten: 10, char: 4, chaar: 4, panch: 5, paanch: 5, 'चार': 4, 'पाँच': 5, 'पांच': 5, 'दस': 10 }));

const at = iso => new Date(`${iso}T00:00:00Z`), iso = date => date.toISOString().slice(0, 10);
const shift = (day, n) => { const d = at(day); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const pad = n => String(n).padStart(2, '0');
const monthEnd = (y, m) => shift(`${m === 12 ? y + 1 : y}-${pad(m % 12 + 1)}-01`, -1);
/** A real day as 2026-06-01, or null for 31 February. */
const real = (y, m, d) => { const s = `${y}-${pad(m)}-${pad(d)}`, t = at(s); return Number(y) > 0 && !Number.isNaN(t.getTime()) && iso(t) === s ? s : null; };

/** The day n units before. */
function back(day, n, unit) {
  const u = unit.toLowerCase();
  if ('dद'.includes(u[0])) return shift(day, -n);
  if ('whहस'.includes(u[0]) && !starts(u, ['sa', 'सा'])) return shift(day, -7 * n);
  const [y, m, d] = day.split('-').map(Number), months = y * 12 + m - 1 - ('ysसव'.includes(u[0]) ? n * 12 : n), year = Math.floor(months / 12), month = months - year * 12 + 1;
  return `${year}-${pad(month)}-${pad(Math.min(d, Number(monthEnd(year, month).slice(8))))}`;
}

/** Does the text in front of a day say that it is a day of the pack? "Orders made in 2018" speaks of orders. */
function ofThePack(before) {
  const m = PACK_DAY.exec(before);
  return Boolean(m) && !(m[1] && RULES.test(before));
}

/** [{ from, to, open, asked }, the text without the dates], or [null, text]. `open`: it said since or after. `asked`: a word such as "on" or "in" makes it the day of the question. */
export function period(text, base) {
  const cut = m => `${text.slice(0, m.index)} ${text.slice(m.index + m[0].length)}`;
  let m = new RegExp(LONG_AGO, 'i').exec(text);
  if (m) {                                                                // "2 years ago" is one day; "the last 2 years" are all the days since
    const then = back(base, m[1] ? Number(m[1]) : COUNT.get(m[2].toLowerCase()), m[3]);
    return [{ from: then, to: then, open: false, asked: true }, cut(m)];
  }
  m = AGO.exec(text);
  if (m) return [{ from: back(base, COUNT.get((m[1] ?? '').toLowerCase()) || Number(m[1] || 1), m[2]), to: null, open: true, asked: true }, cut(m)];
  m = THIS.exec(text);
  if (m) {
    const [first] = m[1].toLowerCase();
    return [{ from: 'ysसव'.includes(first) && m[1] !== 'सप्ताह' ? `${base.slice(0, 4)}-01-01` : 'mम'.includes(first) ? `${base.slice(0, 8)}01` : back(base, 1, 'week'), to: null, open: true, asked: true }, cut(m)];
  }
  const found = [], spans = [];
  for (m of text.matchAll(DATE)) {
    const [, y, mo, d, name, year, alone] = m;
    let a, b;
    if (name) { const n = MONTHS.get(name.toLowerCase()); a = `${year}-${pad(n)}-01`; b = monthEnd(Number(year), n); } else if (alone) { a = `${alone}-01-01`; b = `${alone}-12-31`; } else a = b = real(y, mo, d);
    if (!a || Number(a.slice(0, 4)) <= 0) continue;
    const end = m.index + m[0].length, before = text.slice(0, m.index), after = text.slice(end);
    spans.push([DAY_LABEL.exec(before)?.index ?? m.index, end]);
    const count = alone && !(DAY_BEFORE.test(before) || DAY_AFTER.test(after)) && (alone === '2000' || FORM_FIRST.test(after.trim()));      // "2000 injection" is no year
    if (!count && !ofThePack(before)) found.push([m.index, end, a, b]);
  }
  const rest = spans.length ? [0, ...spans.map(s => s[1])].map((from, i) => `${text.slice(from, spans[i]?.[0] ?? text.length)} `).join('') : text;
  if (!found.length) return [null, rest];
  const [[start, end, a, b]] = found, before = text.slice(0, start), after = text.slice(end);
  if (found.length > 1) return [{ from: a, to: found[1][3], open: false, asked: true }, rest];
  const lead = FROM_BEFORE.exec(before), since = FROM_AFTER.exec(after), trail = TO_BEFORE.exec(before), until = TO_AFTER.exec(after);
  if (lead || (since && !until)) {
    const later = lead ? /^(?:after|post)/i.test(lead[0]) : /ba+d|बाद|later/i.test(since[0]);
    return [{ from: later ? shift(b, 1) : a, to: null, open: true, asked: true }, rest];
  }
  if (trail || until) {
    const earlier = trail ? /^before/i.test(trail[0]) : /pe?hle|पहले/.test(until[0]);
    return [{ from: null, to: earlier ? shift(a, -1) : b, open: false, asked: true }, rest];
  }
  return [{ from: a, to: b, open: false, asked: DAY_BEFORE.test(before) || DAY_AFTER.test(after) }, rest];
}

/* a day as people write it, in the one spelling that period() reads */
const LETTERS = r`(?![A-Za-z\u0900-\u097F])`, longest = list => list.sort((a, b) => b.length - a.length).join('|');
const MON_ANY = `(${longest([...MONTHS.keys()])})${LETTERS}`, MON_SURE = `(?:${longest([...MONTHS.keys()].filter(m => m !== 'may'))})${LETTERS}`;      // "may" is a verb too
const ST = r`(?:\s?(?:st|nd|rd|th))?`, AFTER_DAY = r`(?![\d/-]|\.\d|${NO_UNIT})`, A_YEAR = r`((?:19|20)\d\d)`, ALONE = r`(?<![\w./-])`, NEW_WORD = r`(?<![\w\u0900-\u097F])`;
const YMD = gi(r`${ALONE}(\d{4})([./-])(\d{1,2})\2(\d{1,2})${AFTER_DAY}`);
const YYYYMMDD = gi(r`(?<![\w.,/-])${A_YEAR}(0[1-9]|1[0-2])([0-3]\d)${AFTER_DAY}`);
const DMY = gi(r`${ALONE}(\d{1,2})\s?([./-])\s?(\d{1,2})\s?\2\s?((?:19|20)\d\d|\d\d)${AFTER_DAY}`);      // the same sign twice: "7.5/1000 mg" are two strengths
const D_MON_Y = gi(r`${ALONE}(\d{1,2})${ST}[\s.,/-]*(?:of\s+)?${MON_ANY}[\s.,'/-]*(\d{4}|\d\d)${AFTER_DAY}`);
const MON_D_Y = gi(r`${B}${MON_ANY}[\s.]*(\d{1,2})${ST}[\s,]+(\d{4}|'\d\d)${AFTER_DAY}`);
const Y_MON_D = gi(r`${ALONE}${A_YEAR}[\s,./-]+${MON_ANY}[\s.-]*(\d{1,2})${ST}${AFTER_DAY}`);
const Y_MON = gi(r`${ALONE}${A_YEAR}[\s,./-]+(?:(${MON_SURE})(?!\s*\d)|(may|मई)(?=\s*(?:[?.,;।]|$|(?:में|को|me|mein|ko)${E})))`);
const DDMMYYYY = gi(r`(?<![\w.,/-])(\d\d)(\d\d)${A_YEAR}${AFTER_DAY}`);
const D_M_Y = gi(r`${ALONE}(\d{1,2})\s+(\d{1,2})\s+${A_YEAR}${AFTER_DAY}`);
const FY = gi(r`(?:${NEW_WORD}(f\.?\s?y\.?|(?:financial|fiscal)\s+year|वित्त(?:ीय)?\s+वर्ष)[\s.:-]*)?${ALONE}(?:${A_YEAR}|(\d\d))(?:\s?[–/-]\s?((?:19|20)\d\d|\d{1,2}))?${AFTER_DAY}`);
const M_Y = gi(r`${ALONE}(\d{1,2})\s?[/-]\s?${A_YEAR}${AFTER_DAY}|${ALONE}(\d\d)\.${A_YEAR}${AFTER_DAY}`);
const MM_YY = gi(r`${ALONE}(0[1-9])\s?[/-]\s?(\d\d)${AFTER_DAY}`);         // "05/27" on a pack: with the zero it is no strength
const MON_Y = gi(r`${B}${MON_ANY}\s?[-'.,/]\s?'?((?:19|20)\d\d|\d\d)${AFTER_DAY}`);
const IN_MON_Y = gi(r`${NEW_WORD}((?:in|during|year)\s+)${MON_ANY}\s+'?(\d\d)${AFTER_DAY}`);
const SHORT_YEAR = gi(r`${NEW_WORD}((?:in|of|since|from|before|after|until|till|year)\s+)['’](\d\d)${AFTER_DAY}`);
const PART_OF_YEAR = gi(r`${NEW_WORD}(?:early|mid|middle\s+of|late|(?:beginning|start)\s+of)[\s-]+(?:the\s+year\s+)?(?:${MON_ANY}[\s,.-]*)?${A_YEAR}(?!\d)|(?<!\d)${A_YEAR}\s+(?:की|के|ke|ki)\s+(?:शुरुआत|शुरू|शुरु|बीच|मध्य|shuru\w*|beech)${E}`);
const BESIDE_YEAR = gi(r`${ALONE}\d{1,2}[\s,./-]+${A_YEAR}${AFTER_DAY}`);
const LONE_M_Y = gi(r`${ALONE}(?:0?[1-9]|1[0-2])-[12]\d(?=\s*[?.।]*\s*$)`);
const JOINED = gi(r`[+,;&]|${B}(?:and|with|plus|aur|और|एवं|तथा)${E}`);      // what stands between two names
const SPAN_OF_AGES = w('ages?|aged|years?|yrs?|old|child(?:ren)?|kids?|umar|umra?|sa+l|उम्र|साल|वर्ष|बच्च[ाेोीं]*');
const BILLED = '(?:bill(?:ed)?|invoice|receipt|sold|bought|purchased?|बिल)';
const NO_YEAR = gi(r`${ALONE}\d{1,2}${ST}[\s-]*(?:of\s+)?${MON_SURE}|${B}${MON_SURE}\s*\d{1,2}${ST}${AFTER_DAY}|`
  + r`${B}on\s+(?:\d{1,2}${ST}\s*(?:of\s+)?may|may\s+\d{1,2})${E}|${ALONE}\d{1,2}(?:st|nd|rd|th)\s+(?:of\s+)?may${E}|`
  + r`${B}(?:(?:since|after|before|until|till|by|from)\s+may\s+\d{1,2}${E}|may\s+\d{1,2}(?=\s*[?.।]*\s*$))|`
  + r`${B}(?:in|since|after|before|until|till|during)\s+${MON_ANY}(?!\s*\d)|${B}${MON_SURE}\s+(?:में|से|तक|को|me|mein|se|tak|ko)${E}|`
  + r`${B}(?:on|dated?|dt|दिनांक|${BILLED}(?:\s+(?:of|on|dated?|dt|का|की|दिनांक))?)${E}[\s.:]*\d{1,2}[./-]\d{1,2}${AFTER_DAY}|${ALONE}\d{1,2}[./-]\d{1,2}(?=\s*(?:ko|को)${E})`);
const SOME_AGO = gi(r`(?:${NEW_WORD}(?:some|(?:a\s+)?few|many|several|(?:a\s+)?couple\s+of|kuch|kai|कुछ|कई|${NUMBERS}|\d+(?:\s*(?:-|to|से)\s*\d+)?)\s+)?${NEW_WORD}${SPANS}${WAS}`);
const HALF_AGO = gi(r`(?<![\w\u0900-\u097F./-])(?:(\d{1,2}|${NUMBERS})\s+(?:(years?|yrs?|months?)\s+and\s+a\s+half|(?:and\s+a\s+half|1/2)\s+(years?|yrs?|months?))|(\d{1,2})\.5\s*${SPANS}|`
  + r`(d[ae]dh|derh|a?dha+i|डेढ\u093c?|ढाई)\s+${SPANS}|(?:sa+d(?:h)?e|साढ\u093c?े)\s+(\d{1,2}|${NUMBERS})\s+${SPANS}|half\s+an?\s+(year|month))(${WAS})`);
const ODD_MONTH = gi(r`(?:${ALONE}(\d{1,2})${ST}[\s.,-]*(?:of\s+)?)?(?<![A-Za-z\u0900-\u097F])([A-Za-z\u0900-\u097F]{3,11})[\s.,'-]*(?:19|20)\d\d${AFTER_DAY}`);
const TWO_MONTHS = gi(r`${NEW_WORD}${MON}\s+\d{4}\s+${MON}\s+\d{4}(?!\w)`);
const GLUED = /(?<![a-z])(exp|mfg|mfd|pkd|mkd|dt|dtd|on)\.?(?=\d)/gi;
const MAY27 = /(?<![a-z-])(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?=\d\d(?![\w.]))/gi;
const ORDINALS = 'first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth'.split(' ');
const ORDINAL = r`(?:(twenty|thirty)[\s-]+)?(${ORDINALS.join('|')}|thirtieth|पहली|pe?hli)`;
const ORDINAL_DAY = gi(r`${B}${ORDINAL}\s+(?:of\s+)?(?=${MON_SURE}|(?:may|मई)[\s,.]*\d)|${B}${MON_ANY}\s+(?:the\s+)?${ORDINAL}(?=[\s,]+(?:19|20)\d\d)`);
const DAY_BEFORE = new RegExp(r`${B}(?:on|in|at|dated?|dt|of|since|from|after|before|until|till|up ?to|by|between|as|year|during|दिनांक|दि|ता|तारीख|सन्?|साल|w\.?\s?e\.?\s?f|${BILLED})${N}$`, 'i');
const DAY_AFTER = new RegExp(r`^${N}(?:को|से|तक|में|का|की|के|ko|se|tak|me|mein|ka|ki|ke)${E}`, 'i');

/** "Agust", "Setember", "अगसत": a month with a letter or two wrong. Read as no month at all, "5 Agust 2018" would be the whole of 2018. */
function nearlyAMonth(word, dayBefore) {
  const w = word.toLowerCase();
  return !STOP.has(w) && !ORDINARY.has(w) && !MONTHS.has(w) && [...MONTHS.keys()].some(m => m[0] === w[0] && distance(w, m) <= (m.length > 4 ? 2 : dayBefore ? 1 : 0));
}

/** "A year and a half ago" and "डेढ़ साल पहले" are 18 months ago. */
function halfAgo(hit, n, u1, u2, n2, u3, half, u4, n3, u5, u6, was) {
  const many = n ?? n2 ?? n3, count = many ? COUNT.get(many.toLowerCase()) ?? Number(many) : u6 ? 0 : ['de', 'da', 'डे'].includes(half.slice(0, 2).toLowerCase()) ? 1 : 2, unit = (u1 ?? u2 ?? u3 ?? u4 ?? u5 ?? u6).toLowerCase();
  return 'ysसव'.includes(unit[0]) && unit !== 'सप्ताह' ? `${count * 12 + 6} months${was}` : 'mम'.includes(unit[0]) ? `${count * 30 + 15} days${was}` : hit;
}
function ordinalDay(hit, tens, word, month, tens2, word2) {
  const x = (word ?? word2).toLowerCase(), n = (ORDINALS.includes(x) ? ORDINALS.indexOf(x) + 1 : x === 'thirtieth' ? 30 : 1) + ({ twenty: 20, thirty: 30 }[(tens ?? tens2 ?? '').toLowerCase()] ?? 0);
  return month ? `${month} ${n}` : `${n} `;
}

/** [the text with every day as 2024-06-15 and every month as "june 2024", the first day that cannot be read or null]. A day of the pack, after
 *  "exp" or "mfg", is taken out. A day that does not exist, or one without a year, is never dropped without a word: the answer would be for
 *  today and look like the answer for that day. */
export function writtenDays(text) {
  const odd = [], day = (y, m, d) => Number(y) >= 1900 && Number(y) <= 2099 ? real(y, m, d) : null;
  const full = y => { const s = y.replace(/^'+/, ''); return s.length === 4 ? s : `${Number(s) < 70 ? '20' : '19'}${s}`; };      // "24" is 2024 and "94" is 1994
  const turn = (rx, make) => {                                            // make: "" for a day that cannot be, null for no day at all ("40/5/12")
    text = text.replace(rx, (...m) => {
      const index = m.findIndex(x => typeof x === 'number'), line = m[index + 1], before = line.slice(0, m[index]);
      if (ofThePack(before)) return ' ';
      const made = make(m, before, line.slice(m[index] + m[0].length), line);
      if (made === null) return m[0];
      if (!made) odd.push(m[0].replace(/^[ .,]+|[ .,]+$/g, ''));
      return ` ${made} `;
    });
  };
  const month = (n, y) => `${[...MONTHS.keys()].find(k => MONTHS.get(k) === n)} ${full(y)}`, named = x => MONTHS.get(x.toLowerCase()), isMonth = n => Number(n) >= 1 && Number(n) <= 12;
  text = text.replace(MAY27, '$1/').replace(GLUED, '$1 ').replace(HALF_AGO, halfAgo).replace(ORDINAL_DAY, ordinalDay);
  turn(PART_OF_YEAR, () => '');                                           // "early 2016" is no day, and the last day of that year may have another answer
  turn(YMD, m => /^(?:19|20)/.test(m[1]) ? day(m[1], m[3], m[4]) ?? '' : null);
  turn(FY, ([, said, year, short, end]) => {                              // "2018-19" is the year from April to March, "2016-05" is May 2016
    if (!said && (short || !end)) return null;
    const y = Number(year ?? full(short));
    if (end?.length > 1 && Number(full(end)) === y + 1) return `${y}-04-01 ${y + 1}-03-31`;
    return end?.length === 4 && !said ? null : end && !said && isMonth(end) ? month(Number(end), String(y)) : '';
  });
  turn(YYYYMMDD, m => day(m[1], m[2], m[3]));
  turn(DMY, (m, before, after, line) => {                                 // two figures for the year are no day when they cannot be one, or when they may be the strengths of three names
    if (m[4].length === 2 && !DAY_BEFORE.test(before)
      && (Number(m[1]) > 31 || Number(m[3]) > 12 || (!(DAY_AFTER.test(after) || SOME_AMOUNT.test(line)) && before.match(JOINED)?.length === 2))) return null;
    return day(full(m[4]), m[3], m[1]) ?? '';
  });
  turn(D_MON_Y, m => day(full(m[3]), named(m[2]), m[1]) ?? '');
  turn(MON_D_Y, m => day(full(m[3]), named(m[1]), m[2]) ?? '');
  turn(Y_MON_D, m => day(m[1], named(m[2]), m[3]) ?? '');
  turn(Y_MON, m => month(named(m[2] ?? m[3]), m[1]));
  turn(DDMMYYYY, m => day(m[3], m[2], m[1]));
  turn(D_M_Y, m => day(m[3], m[2], m[1]) ?? '');
  turn(M_Y, (m, before) => isMonth(m[1] ?? m[3]) ? month(Number(m[1] ?? m[3]), m[2] ?? m[4]) : DAY_BEFORE.test(before) ? '' : null);
  turn(MM_YY, m => month(Number(m[1]), m[2]));
  turn(MON_Y, m => month(named(m[1]), m[2]));
  turn(IN_MON_Y, m => m[1] + month(named(m[2]), m[3]));
  turn(SHORT_YEAR, m => m[1] + full(m[2]));
  turn(ODD_MONTH, m => nearlyAMonth(m[2], m[1]) ? '' : null);
  turn(NO_YEAR, () => '');
  turn(BESIDE_YEAR, () => '');                                            // "15 2016": something beside the year was meant to be a part of the day
  turn(LONE_M_Y, (m, before, after, line) => before.match(JOINED) || SPAN_OF_AGES.test(line) ? null : '');
  turn(gi(`${B}${MON_ANY}`), () => null);                                 // "EXP DEC": the month of the pack, not diethylcarbamazine
  turn(SOME_AGO, m => new RegExp(`^${LONG_AGO}`, 'i').test(m[0]) ? null : '');
  turn(TWO_MONTHS, (m, before) => DAY_BEFORE.test(before) ? null : ' ');  // "05/25 04/27": made and expires
  return [text, odd[0] ?? null];
}

const A_DAY = r`(\d{4}-\d\d-\d\d|${MON}\s+\d{4}|(?:19|20)\d\d)(?![\w-]|\.\d)`;
const OWN_DAY = [[new RegExp(r`§[\s,.;:()\[\]-]*(?:(of|dated?|dt|दिनांक|year|साल)${E})?[\s,.:(-]*${A_DAY}(?!\s*(?:को|में|से|तक|ko|me|mein|se|tak)${E})`, 'i'), 2, 1],
  [new RegExp(r`(?<![\w.-])${A_DAY}\s*(का|के|की|ka|ke|ki)\s*§`, 'i'), 1, 2]];

/** [the line without bill text and with every day written out, the first day that nobody can read, the order number it names or null].
 *  A day right behind the number, or after "of" and "dated", is the day of the order: { number, year, more }. Any other day is the day of the question and stays in the line. */
export function opened(text, registry) {
  const all = new RegExp(ORDER_NO.source, 'giu'), found = [...text.matchAll(all)];
  if (!found.length) return [...writtenDays(withoutBill(text)), null];
  const numbers = [...new Set(found.map(m => `${m[1] ? 'GSR' : 'SO'} ${Number(m[2])}`))].map(x => x.split(' ')).map(([series, n]) => [series, Number(n)]);
  const order = { number: numbers[0], year: null, more: numbers.length > 1 };
  let [line, odd] = writtenDays(withoutBill(text.replace(all, ' § ')));
  for (const [rx, d, mark] of OWN_DAY) {
    const m = rx.exec(line), year = m && /(?:19|20)\d\d/.exec(m[d])[0];
    if (m && (m[mark] || orderDaysOf(registry, order.number, m[d][4] === '-' ? m[d] : year).length)) {
      order.year = year;
      line = `${line.slice(0, m.index)} ${line.slice(m.index + m[0].length)}`;
      break;
    }
  }
  return [line.replaceAll('§', ' '), odd, order];
}

/** The days on which orders with this number came out. */
const orderDaysOf = (registry, number, year = null) => [...new Set(registry.entries.flatMap(e => { const via = numberedIn(e, number, year); return via ? [via.date ? madeOn(via) : e.date] : []; }))].sort();
const printedNo = ({ number: [series, n] }) => `${[...series].join('.')}. ${n}(E)`;

/** check() for the order number in a line, or null when the line is about a medicine and the number only stands beside it: "SO No. 4512" on a bill is a sales order. */
export function byNumber(order, product, registry, on = null) {
  const names = [...new Set(product.names.map(x => x.name))];
  let { entries } = registry;
  if (names.length) {
    entries = entries.filter(e => numberedIn(e, order.number, order.year) && names.every(n => e.ingredients.some(i => i.name === n)));
    if (!entries.length || product.form || product.names.some(x => x.strength)) return null;
  }
  return check(`${printedNo(order)} ${order.year ?? ''}`, { ...registry, entries }, on);
}

/** What is said about the number when the answer is about the medicine. */
export function besideNumber(order, a, registry, lang) {
  const held = registry.entries.filter(e => numberedIn(e, order.number)).map(e => e.id);
  return a.matches.some(m => held.includes(m.id)) ? '' : fill(SAY[held.length ? 'other_order' : 'not_read'], lang, { no: printedNo(order) });
}

const ONE_PRODUCT = w('contain(?:s|ing)?|composition|each|kits?|combi(?:pack|kit|nations?|ned)?|mixtures?|fdcs?|किट');
const PARENTERAL = gi(w('parenterals?').source), LIQUID_ORAL = gi(w('liquid\\s+orals?').source);
const ITEM = /(?<!\S)\d{1,2}[.)]\s*(?=[a-z\u0900-\u097F])/gi, SECOND = /\S\s+[2-9][.)]\s*[a-z\u0900-\u097F]/i;
// or only a form word: "A tablet B tablet"
const BETWEEN = gi(r`[,&|]|/(?!\s*(?:[wv]|tab(?:let)?|cap(?:sule)?)(?![a-z]))|${B}(?:and|aur|और|एवं|तथा)${E}|${FORM.source}\s+(?=[^\W\d]{3})`);

/** The products of a line that names several, each with its own form word or on its own line: "A tablet, B syrup", "A tab; B tab", "1. A 2. B". [] for one product.
 *  Read as one, two ordinary medicines look like a banned combination, and a banned product is not found. */
export function products(line, registry) {
  line = withoutNoKit(line).replace(LIQUID_ORAL, 'oral liquid').replace(PARENTERAL, 'injection');
  const onePack = withoutKit(line);
  if (onePack !== line && !ONE_PRODUCT.test(onePack)) {                              // "kit of A + B and C + D", unless one order names all of them together
    const found = read(line, registry);
    return found.kit || knownPart(found, registry) ? [] : packsInKit(line, s => read(s, registry).names);
  }
  const listed = (line.match(ITEM)?.length ?? 0) > 1 || (SECOND.test(line) && FORM.test(line));
  if (ONE_PRODUCT.test(line) || (!listed && !/[¶;]/.test(line) && !(FORM.test(line) && line.match(BETWEEN)))) return [];
  line = (listed ? line.replace(ITEM, ' ¶ ') : line).replace(/\s*¶\s*(?=[+&,/(])|(?<=[+&,/])\s*¶\s*/g, ' ');
  const behind = s => [...s.trim().matchAll(gi(FORM.source))].some(m => m.index);      // "tab. A, B tablet" is one product
  const named = s => { const found = read(s, registry); return found.names.length > 0 || found.unknown.some(x => !ORDINARY.has(x)); };
  let parts = line.split(/[¶;]/).map(s => s.trim()).filter(Boolean);
  parts = parts.length > 1 ? parts.filter(named) : [];
  if (parts.length > 1 && (listed || parts.slice(0, -1).some(s => FORM.test(s)) || parts.some(s => s.includes('+')))) return parts;      // "A 325 mg; B 0.25 mg tablet" may be one product
  let out = [], part = '', k = 0;
  for (const m of [...line.matchAll(BETWEEN), null]) {
    const word = Boolean(m) && FORM_FIRST.test(m[0]);
    if (word && !line.slice(k, m.index).replace(/^[ ,]+/, '')) continue;    // "tab A": the word stands before its name
    const end = !m ? line.length : word ? m.index + m[0].length : m.index, piece = line.slice(k, end), rest = line.slice(end);
    if (part && FORM_FIRST.test(piece.trim()) && named(part) && named(piece)) { out.push(part); part = ''; }      // "tab A, cap B"
    part += piece;
    if (behind(part) && read(part, registry).names.length && (!word || ((behind(rest) || rest.includes('+')) && named(rest)))) { out.push(part); part = ''; }
    else if (m && !word && part.trim()) part += m[0];
    if (m) k = m.index + m[0].length;
  }
  if (part.trim() && out.length) out = named(part) ? [...out, part] : [...out.slice(0, -1), `${out.at(-1)} , ${part}`];
  const bare = s => s.replace(/^[ ,]+|[ ,]+$/g, '');
  for (let k = out.length - 1; k > 0; k--) if (LESS_FIRST.test(bare(out[k]))) out.splice(k - 1, 2, `${out[k - 1]} , ${bare(out[k])}`);             // "A tablet, no B": B is no product of the line
  if (out.length > 1) { const found = read(line, registry); if (found.kit && !strange(found).length) return []; }             // "A tablet, B tablet and C tablet" are together the kit that one order names
  return out.length > 1 ? out.map(s => s.trim()) : [];
}

/** The day of a question when it is still to come, or null. The one day more is for people whose clock is ahead of ours. */
export function ahead(when, registry) {
  const now = new Date(), next = shift(iso(new Date(now.getTime() - now.getTimezoneOffset() * 60000)), 1);
  return when?.from && when.from > (registry.built_on > next ? registry.built_on : next) ? when.from : null;
}

/** The past day a question about one medicine is for: the day it names, or the last day of its month or year. null: where it stands today. */
export const askedDay = (when, registry) => when?.to && when.to < registry.covers_until ? when.to : null;

/* ---------- what we say ---------- */
const SHORT = { en: 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '),
  hi: 'जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर'.split(' ') };
export const STATUS = {
  prohibited: ['prohibited', 'प्रतिबंधित'],
  suspended: ['suspended', 'निलंबित'],
  restricted: ['restricted', 'शर्त लागू'],
  allowed_again: ['order lifted', 'रोक हटी'],
  stayed: ['order on hold', 'आदेश स्थगित'],
  unknown: ['not settled', 'तय नहीं'],
};
const CHECK = {
  order: ['{no} of {date}: {text}. Where it stands: {status}, since {since}.', '{date} का {no}: {text}। स्थिति: {status}, {since} से।'],
  numbered: ['{no} of {date}: {did}.{then} Where it stands: {text}: {status}, since {since}.', '{date} का {no}: {did}।{then} स्थिति: {text}: {status}, {since} से।'],
  then: [' After that: {steps}.', ' इसके बाद: {steps}।'],
  not_yet: ['{no} of {date} had not been made on that day.', 'उस दिन तक {date} का {no} नहीं आया था।'],
  not_started: ['{no} of {date} had not started on that day.', 'उस दिन तक {date} का {no} लागू नहीं हुआ था।'],
  before: [' Before it came {no} of {date}: {text}. On that day: {status}, since {since}.', ' उससे पहले {date} का {no} था: {text}। उस दिन: {status}, {since} से।'],
  left_out: ['{no} of {date} stopped this group of medicines, but its words leave out {drug}. Where it stands is not settled.',
    '{date} के {no} ने इस वर्ग की दवाओं पर रोक लगाई, पर उसके शब्द {drug} को बाहर रखते हैं। स्थिति तय नहीं है।'],
  sale: [' On that day only making was stopped; sale and distribution stopped on {day}.', ' उस दिन सिर्फ़ बनाना बंद था; बिक्री और वितरण {day} से बंद हुए।'],
  prohibited: ['{drug} matches {no} of {date}: prohibited.', '{drug} {date} के {no} से मेल खाती है: प्रतिबंधित।'],
  suspended: ['{drug} matches {no} of {date}: suspended.', '{drug} {date} के {no} से मेल खाती है: निलंबित।'],
  restricted: ['{no} of {date} puts a condition on {drug}.{misses} {condition}', '{date} का {no} {drug} पर एक शर्त लगाता है।{misses} {condition}'],
  allowed_again: ['{no} of {date} was an order against {drug}. It was withdrawn or set aside on {since}. This does not clear the medicine.',
    '{date} का {no} {drug} के ख़िलाफ़ आदेश था। वह {since} को वापस लिया गया या रद्द हुआ। इससे दवा को हरी झंडी नहीं मिलती।'],
  stayed: ['{no} of {date} stopped {drug}, and a court has put that order on hold.',
    '{date} के {no} ने {drug} पर रोक लगाई थी, पर अदालत ने उस आदेश को फ़िलहाल स्थगित किया है।'],
  unknown: ['{no} of {date} is an order against {drug}. Where it stands is not settled.',
    '{date} का {no} {drug} के ख़िलाफ़ आदेश है। उसकी स्थिति तय नहीं है।'],
  import: ['This order is about import only.', 'यह आदेश सिर्फ़ आयात के बारे में है।'],
  depends: ['There are orders that may cover {drug}. That depends on {ask}.',
    '{drug} पर लागू हो सकने वाले आदेश मिले। यह इन बातों पर निर्भर है: {ask}।'],
  outside: ['Orders name {drug}, but for {other}. What you wrote is not named there, which is not a statement about the medicine. This does not clear it.',
    '{drug} पर आदेश हैं, पर उनमें {other} की बात है। आपने जो लिखा उसका नाम वहाँ नहीं है, और यह दवा के बारे में कोई राय नहीं है। इससे दवा को हरी झंडी नहीं मिलती।'],
  similar: ['No order matches exactly {drug}. An order in force covers a product that is almost the same. Show both to a pharmacist.',
    'ठीक {drug} पर कोई आदेश नहीं मिला। पर लगभग ऐसी ही एक दवा पर आदेश लागू है। दोनों फ़ार्मासिस्ट को दिखाएँ।'],
  person: ['{no} of {date} covers a whole class of medicines. A pharmacist or drug inspector has to decide if {drug} belongs to it.',
    '{date} का {no} दवाओं के पूरे वर्ग पर है। {drug} उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।'],
  import_only: ['{no} of {date} stops import only: {text}. A pharmacist or drug inspector has to decide if {drug} is covered.',
    '{date} का {no} सिर्फ़ आयात पर रोक लगाता है: {text}। {drug} उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।'],
  use: ['{no} of {date} covers {drug} for some uses only, or leaves some uses out. A pharmacist or drug inspector has to decide if it covers yours.',
    '{date} का {no} {drug} के कुछ ही इस्तेमाल पर है, या कुछ इस्तेमाल छोड़ देता है। आपकी दवा उसमें आती है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।'],
  one_form: ['{no} of {date} covers {drug} in one kind of form only: {form}. A pharmacist or drug inspector has to decide if yours is of that kind.',
    '{date} का {no} {drug} के एक ही रूप पर है: {form}। आपकी दवा उस रूप की है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।'],
  one_test: ['{no} of {date} covers one kind of this test only: {text}. A pharmacist or drug inspector has to decide if yours is of that kind.',
    '{date} का {no} इस टेस्ट की एक ही क़िस्म पर है: {text}। आपका टेस्ट उस क़िस्म का है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।'],
  group: ['{names}: the name of a group, not of a medicine. {no} of {date} covers whole groups: {text}. Type every name printed on the pack.',
    '{names}: यह वर्ग का नाम है, दवा का नहीं। {date} का {no} पूरे वर्गों पर है: {text}। पैक पर छपे सभी नाम लिखें।'],
  only_group: ['{names}: the name of a group, not of a medicine. Type every name printed on the pack.', '{names}: यह वर्ग का नाम है, दवा का नहीं। पैक पर छपे सभी नाम लिखें।'],
  not_found: ['{drug}: not found in the {orders} orders we have read, up to {until}. This does not clear the medicine.',
    '{drug}: {until} तक हमारे पढ़े {orders} आदेशों में नहीं मिला। इससे दवा को हरी झंडी नहीं मिलती।'],
  not_then: ['{drug}: no order in force on that day found in the {orders} orders we have read. This does not clear the medicine.',
    '{drug}: उस दिन लागू कोई आदेश हमारे पढ़े {orders} आदेशों में नहीं मिला। इससे दवा को हरी झंडी नहीं मिलती।'],
  came_later: [' An order that came later may cover it: {no} of {date}.', ' बाद में आया एक आदेश इस पर लागू हो सकता है: {date} का {no}।'],
  starts_later: [' An order that started later may cover it: {no} of {date}, in force from {starts}.', ' एक आदेश इस पर लागू हो सकता है, पर वह {starts} से लागू हुआ: {date} का {no}।'],
  part: [' Stopped combinations that include it: {n}. Add every ingredient on the pack.',
    ' यह {n} प्रतिबंधित संयोजनों का हिस्सा है: पैक के सभी घटक लिखें।'],
  unread: ['We do not know the name {drug}. Compare the spelling with the pack, and type the ingredients, not the brand name.',
    '{drug} नाम हमारी सूची में नहीं है। वर्तनी पैक से मिलाएँ, और ब्रांड का नाम नहीं, घटकों के नाम लिखें।'],
  offer: [' Did you mean {names}?', ' क्या आपका मतलब {names} है?'],
  twice: ['{no} was used {n} times, on {days}. They are different orders.', '{no} संख्या {n} बार इस्तेमाल हुई है: {days}। ये अलग-अलग आदेश हैं।'],
  many: ['{no} of {date} covers {n} entries.', '{date} के {no} में {n} प्रविष्टियाँ हैं।'],
  no_number: ['{no} is not among the {orders} orders we have read, up to {until}.', '{until} तक हमारे पढ़े {orders} आदेशों में {no} नहीं है।'],
  other_days: [' An order with this number is of {days}.', ' इस संख्या का आदेश {days} का है।'],
};
const ASK = {
  strength: ['the strength', 'मात्रा'],
  form: ['the form', 'रूप (गोली, सिरप, इंजेक्शन)'],
  age: ['the age of the patient', 'मरीज़ की उम्र'],
  species: ['whether it is for a person or an animal', 'दवा इंसान के लिए है या पशु के लिए'],
};
const ASK_KIND = {
  form: ['the form (the order names: {form})', 'रूप (आदेश में लिखा है: {form})'],
  forms: ['the form (the orders name: {form})', 'रूप (आदेशों में लिखा है: {form})'],
  species: ['the animal: one that gives food, such as milk, eggs or meat, or another one', 'पशु कौन सा है: खाद्य उत्पादक (दूध, अंडे या मांस देने वाला) या कोई और'],
};
const OTHER = {
  strength: ['another strength', 'दूसरी मात्रा'], form: ['another form', 'दूसरे रूप'], age: ['another age', 'दूसरी उम्र'],
  species: ['another kind of patient', 'दूसरे मरीज़ (इंसान या पशु)'],
};
/** Before a condition that has no Hindi of ours: a legal text stays as printed. */
const CONDITION_AS_PRINTED = 'आदेश में शर्त, जैसी छपी है (अंग्रेज़ी): ';
const MISSES = {
  strength: [' The conditions name only certain strengths, and the one you wrote is not among them.', ' शर्तों में कुछ ही मात्राओं का नाम है, और आपकी लिखी मात्रा उनमें नहीं है।'],
  form: [' The conditions name another form.', ' शर्तों में दूसरे रूप का नाम है।'],
  age: [' The conditions name adults only.', ' शर्तों में सिर्फ़ वयस्कों का नाम है।'],
};
const FORM_HI = {
  tablet: 'गोली', 'dispersible tablet': 'पानी में घुलने वाली गोली (dispersible)', capsule: 'कैप्सूल', syrup: 'सिरप', suspension: 'सस्पेंशन', 'oral liquid': 'पीने की दवा', oral: 'मुँह से ली जाने वाली दवा', tonic: 'टॉनिक',
  injection: 'इंजेक्शन', ointment: 'मरहम', 'eye ointment': 'आँख का मरहम', 'ear drops': 'कान की ड्रॉप्स', 'topical spray': 'त्वचा का स्प्रे', soap: 'साबुन', kit: 'किट', 'sustained release': 'SR (sustained release)',
  'immediate release': 'साधारण गोली (immediate release)', 'one drug as an enteric coated tablet': 'एक दवा enteric coated गोली में', 'one drug as enteric coated granules': 'एक दवा enteric coated दानों में',
};
const SAY = {
  on_day: ['On {day}: ', '{day} को: '],
  now: ['Where it stands today: ', 'आज की स्थिति: '],
  empty: ['Type a question.', 'सवाल लिखें।'],
  long: ['Ask one short question, up to 300 letters.', 'एक छोटा सवाल पूछें, 300 अक्षरों तक।'],
  advice: ['Please ask a doctor or pharmacist about dose, side effects or what to take instead; this page only reads the orders.',
    'खुराक, साइड इफ़ेक्ट या बदले की दवा के बारे में कृपया डॉक्टर या फ़ार्मासिस्ट से पूछें; यह पेज सिर्फ़ आदेश पढ़ता है।'],
  illness: ['The orders name ingredients, not what a medicine is for. Type the ingredients printed on the pack, like Nimesulide 200 mg tablet.',
    'आदेशों में दवा के घटक लिखे होते हैं, यह नहीं कि दवा किस बीमारी की है। पैक पर छपे घटक लिखें, जैसे Nimesulide 200 mg tablet।'],
  nothing: ['The orders we have read, up to {until}, do not answer this.', '{until} तक हमारे पढ़े आदेशों में इसका जवाब नहीं है।'],
  odd_day: ['We cannot read {day} as a day. Write it like 15 June 2020, with the year.', '{day}: यह तारीख़ समझ नहीं आई। साल के साथ ऐसे लिखें: 15 जून 2020।'],
  future: ['{day} is still to come, so no order can be checked for it. Ask for today or for a day that has passed.',
    '{day} अभी आया नहीं है, इसलिए उस दिन का जवाब नहीं दे सकते। आज का या किसी बीते दिन का सवाल पूछें।'],
  urgent: ['If someone has swallowed too much or the wrong medicine, go to a hospital or call a doctor now. This page only reads the orders.', 'अगर किसी ने गलत दवा या बहुत ज़्यादा दवा निगल ली है, तो अभी अस्पताल जाएँ या डॉक्टर को बुलाएँ। यह पेज सिर्फ़ आदेश पढ़ता है।'],
  without: [' Without that word: {text}', ' उस शब्द के बिना: {text}'],
  price: [' The orders say nothing about prices.', ' आदेशों में क़ीमत की बात नहीं है।'],
  several: ['This line names {n} products: {names}. Ask about one at a time. If it is one product, join its ingredients with +.',
    'इस पंक्ति में {n} दवाएँ लगती हैं: {names}। एक-एक करके पूछें। अगर यह एक ही दवा है, तो उसके घटकों को + से जोड़ें।'],
  one_of: ['This line names {n} products. ', 'इस पंक्ति में {n} दवाएँ लगती हैं। '],
  others: [' Ask about the others one at a time.', ' बाकी के बारे में एक-एक करके पूछें।'],
  more_orders: [' The line names more than one order, and this is the first. Ask about the others one at a time.', ' पंक्ति में एक से ज़्यादा आदेश हैं, यह पहला है। बाकी के बारे में एक-एक करके पूछें।'],
  other_order: [' {no} is an order about another medicine.', ' {no} किसी दूसरी दवा का आदेश है।'],
  not_read: [' {no} is not among the orders we have read.', ' {no} हमारे पढ़े आदेशों में नहीं है।'],
  read_to: ['The orders we have read run up to {until}. On that day: ', 'हमारे पढ़े आदेश {until} तक के हैं। उस दिन: '],
  stopped_only: ['This page cannot say which medicines may be used. These are the ones that orders stop or limit. ', 'कौन सी दवा ले सकते हैं, यह पेज नहीं बता सकता। ये वे दवाएँ हैं जिन पर आदेश रोक या शर्त लगाते हैं। '],
  no_rows: ['Nothing in the orders we have read, up to {until}, fits this. This does not clear any medicine.',
    '{until} तक हमारे पढ़े आदेशों में ऐसा कुछ नहीं मिला। इससे किसी दवा को हरी झंडी नहीं मिलती।'],
  no_rows_then: ['Nothing {span} in the orders we have read, up to {until}, fits this. This does not clear any medicine.',
    '{until} तक हमारे पढ़े आदेशों में {span} ऐसा कुछ नहीं मिला। इससे किसी दवा को हरी झंडी नहीं मिलती।'],
  quote: ['Quoted from {no} of {date}, page {page}.', '{date} के {no} से, पन्ना {page}, जैसा छपा है।'],
  draft: [' It is only a draft, open for objections.', ' यह सिर्फ़ मसौदा है, जिस पर आपत्तियाँ माँगी गई हैं।'],
  later: [' The order has changed since: see where it stands today.', ' इसके बाद आदेश की स्थिति बदली है: आज की स्थिति नीचे देखें।'],
  alone: [' We have not followed what happened to it later.', ' बाद में इसका क्या हुआ, यह हमने नहीं देखा है।'],
  why: ['The reason printed in {no} of {date}, page {page}.', '{date} के {no} में छपा कारण, पन्ना {page}।'],
  no_why: ['{no} of {date} prints no reason that we could read. This is what it says.',
    '{date} के {no} में हमें कोई कारण छपा नहीं मिला। उसमें यह लिखा है।'],
  no_text: ['We hold {no} of {date} only as a picture or a list row, so we cannot quote it. Open the order to read the page.',
    '{date} का {no} हमारे पास सिर्फ़ चित्र या सूची की पंक्ति के रूप में है, इसलिए उसके शब्द नहीं दे सकते। पन्ना पढ़ने के लिए आदेश खोलें।'],
  court: [' {n} of them are in force again today under a new order or a later judgment.',
    ' इनमें से {n} पर आज नए आदेश या बाद के फ़ैसले से रोक या शर्त लागू है।'],
  both: [' {n} more cover people and animals alike.', ' {n} और प्रविष्टियाँ इंसान और पशु दोनों पर हैं।'],
  ages: [' Orders that cover everyone also cover children.', ' जो आदेश सब पर हैं, वे बच्चों पर भी लागू हैं।'],
  stands: [' Where it stands: {status}, {no} of {date}.', ' स्थिति: {status}, {date} का {no}।'],
  kinds: [' By kind: {kinds}.', ' किस तरह के: {kinds}।'],
  newest: [' The newest {n} are shown.', ' सबसे नई {n} दिखाई गई हैं।'],
  oldest: [' The oldest {n} are shown.', ' सबसे पुरानी {n} दिखाई गई हैं।'],
};
// What a word means: our own fixed lines. [pattern, name, English, Hindi, words that find it in an order, may be asked as "what is ..."]
const WORDS = [
  [w('stay(?:ed)?(?: orders?)?|on hold|स्टे|स्थगित|sthagit'), 'stayed', 'Stayed: a court has put the order on hold until it decides. The order is not cancelled.',
    'स्थगित (stayed): अदालत ने फ़ैसला आने तक आदेश को रोक रखा है। आदेश रद्द नहीं हुआ है।', /\bstayed\b/i, true],
  [w('quash(?:ed)?|set aside|struck down|रद्द|radd'), 'quashed', 'Quashed: a court has cancelled the order.',
    'रद्द (quashed): अदालत ने आदेश को ख़त्म कर दिया है।', /\bquashed\b/i, true],
  [w('restrict(?:ed|ion)?|शर्त के साथ|शर्त लागू|शर्त'), 'restricted', 'Restricted: it may be sold only on the conditions printed in the order.',
    'शर्त लागू (restricted): इसे सिर्फ़ आदेश में छपी शर्तों पर बेचा जा सकता है।', /hereby\W+restricts/i, false],
  [w('suspend(?:ed)?|suspension|निलंबित|निलंबन'), 'suspended', 'Suspended: making and selling are stopped for now, until the government lifts the order or makes a new one.',
    'निलंबित (suspended): फ़िलहाल बनाना और बेचना रुका है, जब तक सरकार आदेश न हटाए या नया आदेश न दे।', /hereby\W+suspends/i, false],
  [w('prohibit(?:ed|ion)?|ban(?:ned)?|प्रतिबंधित|प्रतिबंध'), 'prohibited', 'Prohibited: an order of the central government stops what it names, such as making, selling or importing the medicine.',
    'प्रतिबंधित (prohibited): केंद्र सरकार का आदेश दवा को बनाने, बेचने या आयात करने जैसे काम पर रोक लगाता है।', /hereby\W+prohibits/i, false],
  [w('revoke[d]?|rescind(?:ed)?|withdrawn|lifted|वापस|हटी'), 'withdrawn', 'Withdrawn, revoked or rescinded: the government has taken back its own order.',
    'वापस लिया (rescinded, revoked): सरकार ने अपना ही आदेश वापस लिया है।', /hereby\W+(?:rescinds|revokes)/i, false],
  [w('fdcs?|fixed[\\s-]dose(?: combinations?)?|नियत खुराक(?: संयोजन)?'), 'fdc', 'Fixed dose combination (FDC): two or more medicines in fixed amounts in one product.',
    'फ़िक्स्ड डोज़ कॉम्बिनेशन (FDC): एक ही दवा में तय मात्रा में दो या ज़्यादा दवाएँ।', /\(hereinafter to be referred as FDC/i, true],
  [w('(?:section\\s*|धारा\\s*|dhara\\s*)?26\\s*-?\\s*a|धारा 26क'), '26A', 'Section 26A of the Drugs and Cosmetics Act, 1940: the central government may prohibit, restrict or regulate a medicine in the public interest.',
    'औषधि और प्रसाधन सामग्री अधिनियम, 1940 की धारा 26A: केंद्र सरकार जनहित में किसी दवा पर रोक या शर्त लगा सकती है।', /section 26 ?-?A\b/i, true],
  [w('(?:section\\s*|धारा\\s*|dhara\\s*)?10\\s*-?\\s*a|धारा 10क'), '10A', 'Section 10A of the Drugs and Cosmetics Act, 1940: the central government may stop the import of a medicine.',
    'औषधि और प्रसाधन सामग्री अधिनियम, 1940 की धारा 10A: केंद्र सरकार किसी दवा का आयात रोक सकती है।', /section 10 ?-?A\b/i, true],
  [w('dtab|drugs technical advisory board'), 'DTAB', 'Drugs Technical Advisory Board (DTAB): the board under section 5 of the Drugs and Cosmetics Act that advises the government on medicines.',
    'ड्रग्स टेक्निकल एडवाइज़री बोर्ड (DTAB): अधिनियम की धारा 5 के तहत बना बोर्ड, जो दवाओं पर सरकार को सलाह देता है।', /Board constituted under section 5\b/i, true],
  [w('(?:no )?therapeutic justification|irrational'), 'irrational', 'No therapeutic justification, or irrational: the experts found no medical reason for the product.',
    'No therapeutic justification, irrational: विशेषज्ञों को इस दवा का कोई चिकित्सकीय औचित्य नहीं मिला।', /no therapeutic justification/i, true],
  [w('immediate release'), 'immediate release', 'Immediate release: an ordinary tablet that gives out its medicine at once. The slow kind says SR, ER, XR or CR on the pack.',
    'Immediate release: साधारण गोली, जो दवा एक साथ छोड़ती है। धीमी गोली के पैक पर SR, ER, XR या CR लिखा होता है।', /immediate release/i, true],
  [w('schedule h ?1|शेड्यूल एच ?1'), 'Schedule H1', 'Schedule H1: medicines sold only on a prescription, with a record kept by the shop.',
    'शेड्यूल H1: वे दवाएँ जो सिर्फ़ पर्चे पर बिकती हैं और जिनका रिकॉर्ड दुकान रखती है।', /Schedule H1/i, true],
  [w('draft(?: notification| order)?|मसौदा'), 'draft', 'Draft: a proposal. The government asks for objections before it makes the order.',
    'मसौदा (draft): प्रस्ताव। आदेश से पहले सरकार आपत्तियाँ माँगती है।', /draft notification is hereby published/i, true],
  [w('g\\.?\\s?s\\.?\\s?r\\.?|s\\.?\\s?o\\.?'), 'S.O., G.S.R.', 'S.O. (Statutory Order) and G.S.R. (General Statutory Rules) are the two series of numbers on gazette orders. (E) means an extraordinary issue.',
    'S.O. (Statutory Order) और G.S.R. (General Statutory Rules) राजपत्र के आदेशों की संख्या की दो शृंखलाएँ हैं। (E) यानी असाधारण अंक।', null, true],
  [w('(?:the )?gazette(?: of india)?|राजपत्र|rajpatra'), 'gazette', 'Gazette of India: the paper in which the central government prints its orders.',
    'भारत का राजपत्र: वह प्रकाशन जिसमें केंद्र सरकार अपने आदेश छापती है।', null, true],
  [w('not settled|तय नहीं'), 'not settled', 'Not settled: the orders and the reports of court decisions we have read do not say clearly where the order stands today.',
    'तय नहीं (not settled): हमारे पढ़े आदेश और अदालती फ़ैसलों के ब्योरे साफ़ नहीं बताते कि आदेश आज किस स्थिति में है।', null, true],
];

export function day(date, lang = 'en') {
  const [y, m, d] = date.split('-').map(Number);
  return `${d} ${SHORT[lang][m - 1]} ${y}`;
}
export const cap = name => name.slice(0, 1).toUpperCase() + name.slice(1);
/** What was looked up, with the amounts: "Nimesulide 200 mg + Paracetamol". */
export function drug(ingredients, lang = 'en') {
  const limit = { '>': ['above #', '# से ज़्यादा'], '<': ['below #', '# से कम'], '=': ['#', '#'] };
  return ingredients.map(({ name, strength }) => {
    const amounts = [strength].flat().filter(Boolean).map(s => limit[s.op][lang === 'hi' ? 1 : 0].replace('#', () => `${s.value} ${unitName(s.unit)}`)).join('/');
    return cap(name) + (amounts ? ` ${amounts}` : '');
  }).join(' + ');
}
export function fill(pair, lang, values = {}) {
  let text = pair[lang === 'hi' ? 1 : 0];
  for (const [k, v] of Object.entries(values)) text = text.replaceAll(`{${k}}`, () => v);
  return pair[0].startsWith(' ') ? text.trimEnd() : text.trim();
}
export const and = (words, lang) => words.length > 1 ? words.slice(0, -1).join(', ') + (lang === 'hi' ? ' और ' : ' and ') + words.at(-1) : words.join('');
/** [number, date] of an entry id. */
export function head(id, lang = 'en') {
  const [no, rest] = id.split('|');
  return [no, day(rest.split('#')[0], lang)];
}
/** The number that was asked for and is not in the registry: "S.O. 850(E) of 2018". */
export const askedNumber = (message, lang = 'en') => { const [no] = message.split(' is not among'); return lang === 'hi' ? no.replace(/^(.+) of (\d{4})$/, '$2 का $1') : no; };
/** [number, date] of an order that had been made by the day of an answer of check(), and whose first day was still to come. null otherwise. */
export const notStarted = a => /(\S+ \S+) of ([0-9-]{10}) had not started yet on /.exec(a.message)?.slice(1) ?? null;
/** The days on which orders with this number came out, oldest first. */
export const orderDays = matches => [...new Set(matches.map(m => m.via ? madeOn(m.via) : m.id.split('|')[1].split('#')[0]))].sort();
/** The form an order names, in words. */
export const formWords = (want, lang = 'en') => formsSaid(want).split(', ').map(p => lang === 'hi' ? FORM_HI[p] ?? p : p).join(', ');
const LIMIT_HI = [[/^for food producing animals$/, 'खाद्य उत्पादक पशुओं के लिए'], [/^for animals$/, 'पशुओं के लिए'], [/^for children below (\d+) years$/, '$1 साल से छोटे बच्चों के लिए'], [/^import only$/, 'सिर्फ़ आयात']];
/** What an order leaves out of its drug name, to stand right after that name: ", for food producing animals". "" when nothing is left out. */
export function limitWords(m, lang = 'en') {
  let parts = (limitsOf(m) ?? '').split(', ');
  if (lang === 'hi') parts = parts.map(p => { const known = LIMIT_HI.find(([rx]) => rx.test(p)); return known ? p.replace(known[0], known[1]) : FORM_HI[p] ?? p; });
  return parts.filter(Boolean).map(p => `, ${p}`).join('');
}
export const importOnly = entry => entry.chain.filter(s => s.what.startsWith('Prohibited')).every(s => s.what.includes('import only'));

const WORDING = /\b(?:all|any|containing|contains?|formulations?|preparations?|drugs?|medicines?|for|with|other|than|except|used?|not|in|of|the|per)\b/i;
/** The wording of an order in a Hindi answer: more than names of medicines is marked as English from the order. */
const asPrinted = (text, lang) => lang === 'hi' && WORDING.test(text) ? `"${text}" (आदेश में अंग्रेज़ी में छपा है)` : text;

/** [key, sentence] for an answer of check() for the day `on`. */
function sayCheck(a, registry, lang, on) {
  const until = day(a.covers_until, lang), orders = a.orders_read, { matches } = a, name = drug(a.ingredients, lang), hi = lang === 'hi' ? 1 : 0;
  const groups = a.ingredients.filter(i => GROUP_NAMES.has(i.name));
  if (groups.length) {                                                    // "antihistamine" is the name of a group
    const names = groups.map(i => cap(i.name)).join(', ');
    if (!matches.length) return ['unread', fill(CHECK.only_group, lang, { names })];
    const [no, made] = orderThen(registry.entries.find(e => e.id === matches[0].id), on);
    return ['person', fill(CHECK.group, lang, { names, no, date: day(made, lang), text: asPrinted(matches[0].text.replace(/\.+$/, ''), lang) })];
  }
  if (a.result === 'NEED_MORE' && a.ask.includes('name')) {
    if (!a.unknown_names.length) return ['nothing', fill(SAY.nothing, lang, { until })];
    const offered = [...new Set(Object.values(a.suggestions).flat().map(cap))];
    return ['unread', fill(CHECK.unread, lang, { drug: a.unknown_names.join(', ') }) + (offered.length ? fill(CHECK.offer, lang, { names: offered.join(hi ? ' या ' : ' or ') }) : '')];
  }
  if (!a.ingredients.length) {                                            // an order number
    if (!matches.length) {
      const other = (a.message.split('There is another order')[1]?.match(/\d{4}-\d\d-\d\d/g) ?? []).map(d => day(d, lang));
      return ['no_number', fill(CHECK.no_number, lang, { no: askedNumber(a.message, lang), orders, until }) + (other.length ? fill(CHECK.other_days, lang, { days: and(other, lang) }) : '')];
    }
    const [{ via, later }] = matches, [no, date] = via ? [via.no, day(madeOn(via), lang)] : head(matches[0].id, lang), used = orderDays(matches);
    if (used.length > 1) return ['twice', fill(CHECK.twice, lang, { no, n: used.length, days: and(used.map(d => day(d, lang)), lang) })];
    const { status, since } = matches[0], text = asPrinted(matches[0].text.replace(/\.+$/, ''), lang) + limitWords(matches[0], lang), waits = notStarted(a);
    const [old, made] = matches.length === 1 && status ? orderThen(registry.entries.find(e => e.id === matches[0].id), on) : [];      // an older order may have stood on that day
    const before = old ? fill(CHECK.before, lang, { no: old, date: day(made, lang), text, status: STATUS[status][hi], since: day(since, lang) }) : '';
    if (a.message.includes(' had not been made yet on ')) return ['not_yet', fill(CHECK.not_yet, lang, { no, date }) + before];
    if (waits) return ['not_yet', fill(CHECK.not_started, lang, { no: waits[0], date: day(waits[1], lang) }) + before];
    if (matches.length > 1) return ['many', fill(CHECK.many, lang, { no, date, n: matches.length })];
    if (via) {
      const steps = later.map(s => [s.date, did(s.what, lang)]).filter(([, words]) => words).map(([d, words]) => `${day(d, lang)}: ${words}`);
      const first = (did(via.what, lang) ?? via.what).replaceAll(` by ${no}`, '').replaceAll(`${no} से `, '');              // the number is already said
      return ['order', fill(CHECK.numbered, lang, { no, date, did: first, then: steps.length ? fill(CHECK.then, lang, { steps: steps.join('; ') }) : '', text, status: STATUS[status][hi], since: day(since, lang) })];
    }
    return ['order', fill(CHECK.order, lang, { no, date, text, status: STATUS[status][hi], since: day(since, lang) })];
  }
  const later = a.came_later, after = later ? fill(CHECK[later.starts ? 'starts_later' : 'came_later'], lang, { no: later.no, date: day(later.date, lang), starts: day(later.starts ?? later.date, lang) }) : '';
  if (a.result === 'NOT_FOUND') return ['not_found', fill(after ? CHECK.not_then : CHECK.not_found, lang, { drug: name, orders, until }) + (a.mentions ? fill(CHECK.part, lang, { n: a.mentions }) : '') + after];
  if (a.result === 'SIMILAR') return ['similar', fill(CHECK.similar, lang, { drug: name }) + after];
  const [top] = matches, entry = registry.entries.find(e => e.id === top.id), order = standing(entry, on), { no } = order, date = day(order.date, lang);
  if (top.applies === 'class') {
    const said = fill(CHECK[{ use: 'use', form: 'one_form', kind: 'one_test' }[top.decide] ?? (top.import_only ? 'import_only' : 'person')], lang, { no, date, drug: name, text: asPrinted(top.text.replace(/\.+$/, ''), lang), form: formWords(top.form ?? '', lang) });
    return ['person', (top.import_only && top.decide !== 'group' ? `${said} ${fill(CHECK.import, lang)}` : said) + after];
  }
  if (a.result === 'CONDITIONAL') {
    if (!a.ask.length) {
      const live = matches.filter(m => ACTIVE.includes(m.status)), others = live.length ? live : matches;
      return ['outside', fill(CHECK.outside, lang, { drug: name, other: and(Object.keys(OTHER).filter(k => others.some(m => m.why_not.includes(k))).map(k => OTHER[k][hi]), lang) }) + after];
    }
    const which = a.questions.join(' ').includes('Is it an animal that gives food'), asked = a.ask.map(k => {
      const forms = k === 'form' ? [...new Set(matches.filter(m => m.applies === 'depends' && m.ask.includes(k) && m.form).map(m => formWords(m.form, lang)))] : [];
      return forms.length || (k === 'species' && which) ? fill(ASK_KIND[forms.length > 1 ? 'forms' : k], lang, { form: forms.join(', ') }) : ASK[k][hi];
    });
    return ['depends', fill(CHECK.depends, lang, { drug: name, ask: and(asked, lang) }) + after];
  }
  const key = top.status ?? 'unknown';
  const legal = top.condition_text ?? '', condition = legal && hi ? PRINTED.hi[legal] ?? CONDITION_AS_PRINTED + legal : legal;
  const text = fill(CHECK[top.left_out ? 'left_out' : key], lang, { drug: name, no, date, since: day(top.since ?? a.covers_until, lang), condition, misses: top.misses.map(k => MISSES[k][hi]).join('') });
  const only = key === 'prohibited' && importOnly(entry), sale = top.sale_from ? fill(CHECK.sale, lang, { day: day(top.sale_from, lang) }) : '';
  return [key, (only ? `${text} ${fill(CHECK.import, lang)}` : text) + sale + after];
}

/* ---------- the words of the orders ---------- */
/** The exact words of a passage as one order prints them. `place` is one item of passage.at. */
export function passageText(passage, place) {
  let n = 2;
  return place.length > 2 ? passage.t.replace(/\{\}/g, () => place[n++]) : passage.t;
}
const WORD = /[a-z0-9\u0900-\u097F]+(?:['’][a-z0-9]+)?/g;
/** The words that carry the meaning of a line, cut to their stems. */
export function terms(text) {
  return (text.toLowerCase().match(WORD) ?? []).map(x => GLOSS.get(x) ?? x).filter(x => !STOP.has(x) && x.length > 1)
    .map(x => x.replace(/(?<=\w{4})(?:ations?|ings?|ments?|ers?|ed|es|s|e|al)$/, ''));
}

const indexes = new WeakMap();
/** Word counts of every passage, made once for each set of passages. */
function indexOf(passages) {
  if (!indexes.has(passages)) {
    const where = new Map(), lengths = passages.passages.map((p, n) => {
      const found = terms(p.t);
      for (const x of found) {
        if (!where.has(x)) where.set(x, new Map());
        where.get(x).set(n, (where.get(x).get(n) ?? 0) + 1);
      }
      return found.length;
    });
    indexes.set(passages, { where, lengths, mean: lengths.reduce((a, b) => a + b, 0) / Math.max(1, lengths.length) });
  }
  return indexes.get(passages);
}

/** Passage numbers, best first, for a strong match only: most of the question's weight, and every word of `must`, has to be there. */
function find(words, passages, must = []) {
  const { where, lengths, mean } = indexOf(passages), none = new Map(), score = new Map(), held = new Map(), asked = [...new Set(words)];
  let total = 0;
  for (const x of asked) {
    const hits = where.get(x) ?? none, weight = Math.log(1 + (lengths.length - hits.size + 0.5) / (hits.size + 0.5));
    total += weight;
    for (const [n, times] of hits) {
      score.set(n, (score.get(n) ?? 0) + weight * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * lengths[n] / mean)));
      held.set(n, (held.get(n) ?? 0) + weight);
    }
  }
  if (asked.length < 2 && !(asked.length && (where.get(asked[0]) ?? none).size <= 12)) return [];
  const place = n => Math.floor(score.get(n) * 1e6 + 0.5);
  return [...score.keys()].filter(n => held.get(n) >= STRONG * total - 1e-9 && must.every(x => where.get(x)?.has(n))).sort((a, b) => place(b) - place(a) || a - b);
}

function quoteOf(passages, n, place) {
  const p = passages.passages[n], [no, date, file, draft] = passages.orders[place[0]], { title, url } = passages.files[file];
  return { no, date, page: place[1], title, url, text: passageText(p, place), also: p.at.length - 1, draft: Boolean(draft) };
}
/** [[passage number, place]] of one order, as printed. */
function ofOrder(passages, no, date) {
  const k = passages.orders.findIndex(o => o[0] === no && o[1] === date);
  return k < 0 ? [] : passages.passages.flatMap((p, n) => p.at.filter(place => place[0] === k).map(place => [n, place])).sort((a, b) => a[1][1] - b[1][1] || a[0] - b[0]);
}
/** The best passage and up to two more, each from another order; the newest order that prints it comes first in `at`. */
function places(passages, found) {
  const out = new Map();
  for (const n of found) {
    const [place] = passages.passages[n].at;
    if (out.size < QUOTES && !out.has(place[0])) out.set(place[0], [n, place]);
  }
  return [...out.values()];
}

/* ---------- rows ---------- */
function rowOf(e, on, step = null) {
  const { status, since, no, date } = standing(e, on), { id, text } = e;
  return { id, no, date, text, status, since, ...(step ? { when: step.date, what: step.what } : {}) };
}
const newest = rows => rows.sort((a, b) => byText(b.when ?? b.date, a.when ?? a.date) || byText(a.id, b.id));
/** Entries whose chain holds this order. */
const holding = (registry, no, date) => registry.entries.filter(e => (e.no === no && e.date === date) || e.chain.some(s => s.no === no && madeOn(s) === date));

/** Is this passage from an order on exactly these ingredients, no more and no fewer? */
function isAbout(registry, passages, n, names) {
  const [no, date] = passages.orders[passages.passages[n].at[0][0]], same = new Set(names);
  return holding(registry, no, date).some(e => new Set(e.ingredients.map(i => i.name)).size === same.size && e.ingredients.every(i => same.has(i.name)));
}

/* ---------- the answer ---------- */
const REASON = /risk|therapeutic|justif|irrational|misuse|rational|harm|not to be used|safer alternative/i;

const ILL_ONLY = new RegExp(`^(?:${ILL.source})$`, 'i');
const LIST_WORDS = [COURT, STAYED, UPHELD, LIFTED, SUSPENDED, RESTRICTED, CHANGED, LISTS].map(rx => new RegExp(`^(?:${rx.source})$`, 'i'));

export function ask(question, registry, passages, on = null, lang = null) {
  let text = tidy(String(question ?? '').trim().replace(/\s*[\r\n]+\s*/g, ' ¶ '));      // a new line may stand between two products
  const flat = text.replaceAll(' ¶ ', ' ');
  lang ??= language(text);
  let names = [], when = null, then = null, start = null, odd = null, order = null, bare;      // then: the past day that the question itself names
  const until = day(registry.covers_until, lang), { covers_until } = registry, hi = lang === 'hi' ? 1 : 0;
  const answer = (kind, key, words, { rows = [], quotes = [], total = rows.length, looked = null } = {}) =>
    ({ kind, text: words, rows: rows.slice(0, LIMIT), quotes, covers_until, total, key, check: looked, on: then });
  const say = (key, values = {}) => fill(SAY[key], lang, { until, ...values });
  const plain = key => answer('none', key, say(key));
  const withDay = (key, words) => {
    if (key === 'unread') return words;
    if (then) return SAY.on_day[hi].replace('{day}', day(then, lang)) + words;
    return !on && (start || (when && !when.to)) ? SAY.now[hi] + words : words;      // "last month" is no single day, and "05-2027" on a pack is its last day: the answer is for today and says so
  };
  const rowsOf = matches => { const byId = new Map(registry.entries.map(e => [e.id, e])); return matches.map(m => rowOf(byId.get(m.id), on)); };
  const lookedUp = (a, product = null, end = '') => {
    const [key, words] = sayCheck(a, registry, lang, on);
    if (['no_number', 'nothing'].includes(key)) return answer('none', key, words + end);
    const known = product && key === 'unread' ? knownPart(product, registry, on) : null;
    const shown = a.matches.length ? a.matches : a.similar?.length ? a.similar : known?.matches ?? [], fits = shown.filter(m => m.applies !== 'no');
    return answer('check', key, withDay(key, words) + (known ? fill(SAY.without, lang, { text: withDay(...sayCheck(known, registry, lang, on)) }) : '') + end, { rows: rowsOf(fits.length ? fits : shown), looked: a });
  };
  const advised = line => {                                               // the advice, after the order when one stops this very product
    const a = stoppedAnyway(line, registry, on);
    if (a && odd) return answer('none', 'odd_day', say('odd_day', { day: odd }));
    return a ? lookedUp(a, read(forUse(line) ? line : askedAbout(line), registry), ` ${say('advice')}`) : plain('advice');
  };

  if (!/[\p{L}\p{N}]/u.test(text)) return plain('empty');
  if ([...flat].length > LONGEST) return plain('long');
  if (SWALLOWED.test(flat)) return answer('none', 'advice', say('urgent'));
  [text, odd, order] = opened(text, registry);
  [when, bare] = period(text, on ?? registry.built_on);
  start = ahead(when, registry);
  const parts = order ? [] : products(bare, registry);
  text = text.replaceAll('¶', ' ');
  bare = bare.replaceAll('¶', ' ');
  const product = read(bare, registry), { unknown } = product;
  names = product.names.map(x => x.name);
  if (start && (names.length || product.form || SOME_AMOUNT.test(bare)) && !when.asked) when = null;      // "05-2027" beside a product is a day on its pack
  const past = askedDay(when, registry), ofThatDay = () => { on = past ?? on; then = past; };
  const [low, high] = product.age !== null ? [product.age, product.age] : product.ages ?? [0, null];
  const child = product.child || (product.age !== null && high < 18) || (product.ages && high !== null && high <= 18) ? 'named' : /age limit|उम्र|umar|umr/i.test(text) ? 'limit' : null;
  const family = child === 'named' && !names.length && !odd && product.species !== 'animal' && ILL.test(text) && unknown.every(x => ORDINARY.has(x));      // "cough syrup for a 3 year old"
  const advisedChild = () => {                                            // no medicine is named: the orders about children stand beside the advice
    const found = family && listing(registry, { names: [], species: null, age: low || null, child, when: null, changed: false, on, lang, text });
    return found ? answer(found.kind, found.kind, `${say('advice')} ${found.words}`, { rows: found.rows }) : null;
  };
  if (ADVICE.test(withoutDosePack(text))) {                               // "multi dose vial" is no question about a dose
    ofThatDay();
    return advisedChild() ?? advised(bare);
  }

  const quoted = (found, key = 'quote') => {                              // an answer made of passages: [[passage number, place]]
    const quotes = found.map(([n, place]) => quoteOf(passages, n, place)), [q] = quotes, held = holding(registry, q.no, q.date);
    const named = held.filter(e => e.ingredients.some(i => names.includes(i.name)));
    const rows = (named.length ? named : held).map(e => rowOf(e, on)).filter(r => r.status);
    let words = say(key, { no: q.no, date: day(q.date, lang), page: q.page });
    if (q.draft) words += say('draft');
    else if (!held.length) words += say('alone');
    else if (rows.length && rows.every(r => !ACTIVE.includes(r.status) || r.no !== q.no || r.date !== q.date)) words += say('later');
    return answer('quote', key, words, { rows: rows.slice(0, 5), quotes, total: rows.length });
  };
  const reason = (no, date) => {                                          // the reason one order prints, or what it says when it prints none
    const here = ofOrder(passages, no, date), isWhy = ([n]) => passages.passages[n].k === 'why';
    const reasons = here.filter(x => isWhy(x) && REASON.test(passages.passages[x[0]].t));
    if (reasons.length) return quoted(reasons.slice(0, 2), 'why');
    const other = here.filter(x => !isWhy(x));
    return quoted((other.length ? other : here).slice(0, 1), 'no_why');
  };

  if (odd) return answer('none', 'odd_day', say('odd_day', { day: odd }));
  if (start && when) return answer('none', 'future', say('future', { day: start.endsWith('-01-01') && when.to === `${start.slice(0, 4)}-12-31` ? start.slice(0, 4) : day(start, lang) }));
  const wantsWhy = WHY.test(text);
  let end = '';
  if (order) {
    const a = byNumber(order, product, registry, past ?? on);
    if (a) {
      ofThatDay();
      const no = printedNo(order), used = orderDays(a.matches), listed = passages ? passages.orders.filter(o => o[0] === no && (!order.year || o[1].startsWith(order.year))) : [], words = wantsWhy || SAYS.test(text);
      if (used.length < 2 && (words || !a.matches.length) && listed.length === 1) {
        if (wantsWhy) return reason(no, listed[0][1]);
        const here = ofOrder(passages, no, listed[0][1]), body = here.filter(([n]) => passages.passages[n].k !== 'why').slice(0, QUOTES);
        return quoted(body.length ? body : here.slice(0, 1));
      }
      if (passages && used.length === 1 && words) return answer('none', 'no_text', say('no_text', { no, date: day(used[0], lang) }), { rows: lookedUp(a).rows });
      return lookedUp(a, null, order.more ? say('more_orders') : '');
    }
    end = besideNumber(order, lookUp(product, [], registry, past ?? on), registry, lang);
  }
  if (parts.length) {                                                     // each product alone: joined, they would be another product
    ofThatDay();
    const found = parts.map(s => read(s, registry)), looked = found.map(x => lookUp(x, strange(x), registry, on)), stopped = looked.filter(a => a.result === 'MATCH' && ACTIVE.slice(0, 2).includes(a.status));
    if (stopped.length) {
      const said = stopped.map(a => sayCheck(a, registry, lang, on)), [[key]] = said, matches = stopped.flatMap(a => a.matches).filter(m => m.applies !== 'no');
      return answer('check', key, `${say('one_of', { n: parts.length })} ${withDay(key, said.map(x => x[1]).join(' '))}${stopped.length < parts.length ? say('others') : ''}`,
        { rows: rowsOf(matches.filter((m, k) => matches.findIndex(x => x.id === m.id) === k)), looked: stopped[0] });
    }
    return answer('none', 'several', say('several', { n: parts.length, names: looked.map((a, k) => [drug(a.ingredients, lang), found[k].form && formWords(found[k].form, lang)].filter(Boolean).join(' ')).join('; ') }));
  }
  const means = MEANS.test(text), short = IS_WHAT.exec(text);
  if (means || short) {
    const inner = means ? text : short[1] ?? short[2];
    for (const [rx, , en, hi, inOrders, mayAsk] of WORDS) {
      const hit = rx.exec(inner);
      if (!hit || !(means || (mayAsk && hit[0].length >= inner.trim().length - 2))) continue;
      let example = -1;
      if (inOrders && passages) passages.passages.forEach((p, n) => { if (inOrders.test(p.t) && (example < 0 || [...p.t].length < [...passages.passages[example].t].length)) example = n; });
      return answer('quote', 'word', lang === 'hi' ? hi : en, { quotes: example < 0 ? [] : [quoteOf(passages, example, passages.passages[example].at[0])] });
    }
  }

  const suspicious = doubtful(product, bare, registry), oddWords = strange(product);
  const banned = BANNED.test(text), lists = LISTS.test(text);
  if (PRICE.test(text)) {                                                 // "price 45" on the pack is gone by now
    const a = names.length ? lookUp(product, oddWords, registry, past ?? on) : null;
    if (!a?.matches.length) return plain('nothing');
    ofThatDay();
    return lookedUp(a, null, say('price'));
  }
  if (BODY.test(text) && !(banned && (names.length || lists))) {
    ofThatDay();
    return advisedChild() ?? advised(bare);
  }

  if (wantsWhy && (names.length || suspicious.length)) {
    const a = lookUp(product, names.length ? oddWords : suspicious, registry, past ?? on), top = a.matches[0] ?? a.similar[0];
    if (!passages || !top) {
      ofThatDay();
      return lookedUp(a, product, end);
    }
    const entry = registry.entries.find(e => e.id === top.id);
    const step = LIFTED.test(text) && entry.chain.findLast(s => s.what.startsWith('Withdrawn')), { no, date } = step ? { no: step.no, date: madeOn(step) } : standing(entry, past ?? on);
    if (!ofOrder(passages, no, date).length) return answer('none', 'no_text', say('no_text', { no, date: day(date, lang) }), { rows: lookedUp(a).rows });
    return reason(no, date);
  }

  /* lists and changes */
  const species = product.species === 'animal' ? 'animal' : new RegExp(`${B}(?:humans?|people|इंसान|insan)${E}`, 'i').test(text) ? product.species : null;
  const [court, stayed, upheld, lifted, suspended, restricted, changed] = [COURT, STAYED, UPHELD, LIFTED, SUSPENDED, RESTRICTED, CHANGED].map(rx => rx.test(text));
  const state = court || stayed || upheld || lifted || suspended || restricted, exact = product.names.some(x => x.strength) || product.form;
  const wants = names.length ? (LISTS_NAME.test(names.length > 1 ? text.replace(ONE_MIX, ' ') : text) && !exact) || court || lifted || (when && !(exact && past)) : changed || when || (lists && (species || child || state || banned || ORDERS.test(text)));
  const kids = family || (child === 'named' && !names.length && (banned || NOT_OK.test(text)) && unknown.every(x => ORDINARY.has(x)));      // "which cold medicine is banned for children"
  const meant = x => LIST_WORDS.some(rx => rx.test(x));                    // words that the list has used
  if ((wants || kids) && !suspicious.length && !product.alone.length && (names.length || kids || unknown.every(meant))) {
    const fits = { names, species, age: low || null, child, changed, lang, text, court, stayed, upheld, lifted, suspended, restricted };
    let found = listing(registry, { ...fits, when, on }), first = '';
    if (!found && when?.to && !names.length && !changed) {                 // no order came on that day: the question is what stood then
      if (past) on = then = past;
      else first = `${say('read_to')} `;                                  // we have not read so far: the position on the last day we have
      found = listing(registry, { ...fits, when: null, on: past ? on : covers_until });
    }
    if (found) return answer(found.kind, found.kind, (!names.length && NOT_STOPPED.test(text) ? SAY.stopped_only[hi] : '') + first + found.words, { rows: found.rows });      // "which medicines are safe": the list is of the others
    if (!names.length) return when ? answer('none', 'no_rows', say('no_rows_then', { span: spanOf(when, lang) })) : plain('no_rows');
  }

  // "which painkillers are banned": a passage that holds the word is no answer
  if (!names.length && [...suspicious, ...product.alone].every(x => ILL_ONLY.test(x)) && ILL.test(text) && !SAYS.test(text) && !SOME_AMOUNT.test(bare) && unknown.every(x => ORDINARY.has(x) || ILL_ONLY.test(x))) return plain('illness');

  /* the words of the orders, then one medicine. A day in the question is never dropped: the answer is for that day and says so */
  ofThatDay();
  const topic = [...new Set(terms(unknown.join(' ') + (/warning|चेतावनी/i.test(text) ? ' warning' : '') + (species === 'animal' && unknown.length ? ' animal' : '')))];
  const known = passages ? topic.filter(x => indexOf(passages).where.has(x)) : [];
  if (names.length) {
    const a = lookUp(product, [], registry, on), stopped = a.result === 'MATCH' && ACTIVE.slice(0, 2).includes(a.status);      // a ban is said first, whatever else the line says
    // with every strength given it is a medicine to look up
    if (known.length && (oddWords.length || PRINTS.test(text)) && !stopped && !suspicious.length && !product.alone.length && (PRINTS.test(text) || (!product.form && !SOME_AMOUNT.test(bare))) && terms(oddWords.join(' ')).every(x => known.includes(x)) && !banned && !product.names.every(x => x.strength)) {
      const must = names.flatMap(x => terms(x).slice(0, 1)), found = find([...known, ...must], passages, must).filter(n => isAbout(registry, passages, n, names));
      if (found.length) return quoted(places(passages, found));
    }
    return lookedUp(oddWords.length ? lookUp(product, oddWords, registry, on) : a, product, end);
  }
  const sold = oddWords.length && (product.form || product.alone.length || SOME_AMOUNT.test(bare));      // "Nise tablet 200 mg": a product, even when no word of it is known
  const pack = suspicious.length || sold || banned || MAY.test(text) || NOT_STOPPED.test(text) || split(bare).length <= 3;
  if (passages && topic.length && (known.length === topic.length || !pack) && !suspicious.length && !sold) {
    const found = find(topic, passages);
    if (found.length) return quoted(places(passages, found));
  }
  if (oddWords.length && pack && (suspicious.length || oddWords.length <= 4)) return lookedUp(lookUp(product, oddWords, registry, on), null, end);
  return plain('nothing');
}

/* ---------- lists ---------- */
function spanOf({ from: a, to: b }, lang) {
  const hi = lang === 'hi', d = x => day(x, lang);
  if (a && b && a.slice(0, 4) === b.slice(0, 4) && a.endsWith('-01-01') && b.endsWith('-12-31')) return hi ? `${a.slice(0, 4)} में` : `in ${a.slice(0, 4)}`;
  if (a && a === b) return hi ? `${d(a)} को` : `on ${d(a)}`;
  if (a && b) return hi ? `${d(a)} से ${d(b)} तक` : `from ${d(a)} to ${d(b)}`;
  if (a) return hi ? `${d(a)} से अब तक` : `since ${d(a)}`;
  return hi ? `${d(b)} तक` : `up to ${d(b)}`;
}
const CHANGE = {
  'Stayed': ['put on hold by a court', 'अदालत से स्थगित'],
  'Ban restored': ['where a court brought the ban back', 'जिन पर अदालत ने रोक फिर लागू की'],
  'Withdrawn': ['withdrawn by the government', 'सरकार ने वापस लीं'],
  'Suspended': ['suspended at some time', 'कभी निलंबित हुईं'],
  'Quashed': ['set aside by a court', 'अदालत से रद्द हुईं'],
};
const ORDER_KINDS = { Prohibited: ['prohibited', 'प्रतिबंध'], Suspended: ['suspended', 'निलंबन'], Restricted: ['restricted', 'शर्त'], Withdrawn: ['order withdrawn', 'आदेश वापस'], 'Changed by': ['order changed', 'आदेश में बदलाव'] };
const ISSUED = Object.keys(ORDER_KINDS);                                  // what an order does; the rest is done by a court or is a note

/** { kind, words, rows } or null when nothing fits. `child`: 'named' for orders that speak of children, 'limit' when only the age limit was asked for. */
function listing(registry, { names, species, age, child, when, changed, on, lang, text, court, stayed, upheld, lifted, suspended, restricted }) {
  const hi = lang === 'hi', active = r => ACTIVE.includes(r.status);
  let found = registry.entries.filter(e => entryStatus(e, on)[0] && names.every(n => e.ingredients.some(i => i.name === n)));
  const both = found.filter(e => e.species === 'both' && ACTIVE.includes(entryStatus(e, on)[0]));
  if (species) found = found.filter(e => (e.species === 'animal') === (species === 'animal'));
  if (child) found = found.filter(e => forChildren(e, age) && (child === 'named' || e.age_below !== null));
  const bench = court && (BENCHES.find(([, rx]) => rx.test(text))?.[0] ?? 'Court');
  let want = [['Stayed', stayed], ['Ban restored', upheld], ['Withdrawn', lifted && !court], ['Suspended', suspended]].filter(x => x[1]).map(x => x[0]);
  if (court && !want.length) want = ['Quashed', ...(/quash|set\w* aside|struck|रद्द|radd/i.test(text) ? [] : ['Stayed', 'Ban restored', 'Not settled'])];
  const kind = changed || when?.open ? 'changes' : 'list', inTime = d => d <= (on ?? '9999') && (!when?.from || d >= when.from) && (!when?.to || d <= when.to);
  let rows;
  if (want.length || when || changed) {
    rows = newest(found.flatMap(e => e.chain.filter(({ what, date }) => !what.startsWith('Noted') && inTime(date) && (!want.length || starts(what, want))
      && (!court || upheld || (what.includes('Court') && what.includes(bench)))
      && (kind !== 'list' || want.length || starts(what, ISSUED)) && (!restricted || want.length || what.startsWith('Restricted'))).map(s => rowOf(e, on, s))));
    if (changed && !when && !want.length && rows.length) {                 // "what is new": the three newest days
      const from = [...new Set(rows.map(r => r.when))].slice(0, 3).at(-1);
      rows = rows.filter(r => r.when >= from);
      when = { from, to: null };
    }
  } else {
    rows = newest(found.map(e => rowOf(e, on)).filter(r => restricted ? r.status === 'restricted' : names.length || active(r)));
  }
  let whom = species;
  if (!rows.length && species === 'animal' && !(want.length || when || changed || names.length)) {      // only orders for people and animals alike: they are the answer
    rows = newest(both.map(e => rowOf(e, on)).filter(r => !restricted || r.status === 'restricted'));
    whom = 'both';
  }
  if (!rows.length) return null;
  const oldest = OLDEST.test(text), single = new Set(rows.map(r => r.id)).size === rows.length;
  if (oldest) rows.reverse();
  let what = want.length === 1 ? CHANGE[want[0]] : court ? ['decided by a court', 'जिन पर अदालत का फ़ैसला आया'] : restricted ? ['restricted by a condition', 'शर्त वाली'] : null;
  if (what && court && bench !== 'Court' && rows.every(r => r.what.includes(bench))) what = [what[0].replace('a court', `the ${bench}`), what[1].replace('अदालत', bench)];
  const label = names.map(cap).join(' + '), today = !(want.length || when || changed || names.length || restricted), dated = !when && on, past = dated && on < registry.covers_until ? on : null, one = rows.length === 1;
  const who = { animal: ['for animals', 'पशुओं के लिए'], human: ['for people', 'इंसानों के लिए'], both: ['for people and animals alike', 'इंसान और पशु दोनों के लिए'] }[whom] ?? ['', ''], span = when ? spanOf(when, lang) : '';
  let words;
  if (hi) {
    const noun = kind === 'changes' || !single ? 'बदलाव' : one ? 'प्रविष्टि' : 'प्रविष्टियाँ';
    words = `${[span, label && `${label} वाली`, today && !dated && 'आज', who[1], { named: 'बच्चों के बारे में', limit: 'उम्र की सीमा वाली' }[child], what?.[1]].filter(Boolean).join(' ')}${today ? ` ${rows.length} ${noun} लागू ${one ? 'है' : 'हैं'}` : `: ${rows.length} ${noun}`}।`.trim();
  } else {
    const noun = kind === 'changes' || !single ? (one ? 'change' : 'changes') : one ? 'entry' : 'entries';
    words = `${[`${rows.length} ${noun}`, today && (dated ? 'in force' : 'in force today'), label && `that name${one ? 's' : ''} ${label}${what ? ',' : ''}`, who[0], { named: 'about children', limit: 'with an age limit' }[child], what?.[0], span].filter(Boolean).join(' ')}.`;
  }
  const again = new Set(rows.filter(active).map(r => r.id)).size;
  if (past) words = SAY.on_day[hi ? 1 : 0].replace('{day}', day(past, lang)) + words;
  if (want.includes('Quashed') && again && !past) words += fill(SAY.court, lang, { n: again });
  if (kind === 'list' && when && !want.length && BANNED.test(text)) {      // "banned in 2017": an order that lifts a ban is no ban
    const kinds = ISSUED.map(k => [k, rows.filter(r => r.what.startsWith(k)).length]).filter(x => x[1]);
    if (kinds.some(([k]) => !['Prohibited', 'Suspended'].includes(k))) words += fill(SAY.kinds, lang, { kinds: kinds.map(([k, n]) => `${ORDER_KINDS[k][hi ? 1 : 0]}: ${n}`).join(', ') });
  }
  if (one && rows[0].status) words += fill(SAY.stands, lang, { status: STATUS[rows[0].status][hi ? 1 : 0], no: rows[0].no, date: day(rows[0].date, lang) });
  if (whom === 'animal' && both.length && !want.length && !when && !names.length) words += fill(SAY.both, lang, { n: both.length });
  if (child) words += fill(SAY.ages, lang);
  if (rows.length > LIMIT) words += fill(oldest ? SAY.oldest : SAY.newest, lang, { n: LIMIT });
  return { kind, words, rows };
}
