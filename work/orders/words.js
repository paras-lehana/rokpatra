// Every word of the orders room. Text of an order is never translated; the lines of the dated chain are ours, so they are.
export const WORDS = {
  en: {
    tab: 'Orders by date: RokPatra', h1: 'Orders', upto: 'Data up to {date}', when: 'Status on', today: 'Today', badDay: 'Pick a day from {a} to {b}.',
    find: 'Search by drug, order number or words', findPh: 'Drug, order number or words', filters: 'Filters', filtersN: 'Filters ({n})',
    who: 'For', whoAll: 'For: anyone', human: 'For: people', animal: 'For: animals',
    kind: 'Kind of order', kindAll: 'Kind: any', prohibit: 'Kind: prohibition', suspend: 'Kind: suspension', restrict: 'Kind: restriction',
    read: 'How it was read', readAll: 'Read: any way', 'text-layer': 'Read: PDF text, by code', 'cdsco-list': 'Read: from CDSCO’s list', patram: 'Read: page picture, by Patram 1.5', 'patram-pending': 'Read: page picture, once', 'court-record': 'Read: about a court case',
    wait: 'Waiting for a check', status: 'Status', clear: 'Clear filters',
    years: 'Entries by year', made: 'Made', court: 'Set aside by a court', yearCol: 'Year', otherCol: 'Other changes', yearPick: '{year}: {made} made, {court} set aside by a court', yearOther: ', {n} other changes', yearTable: 'As a table',
    yearNote: 'An entry is one medicine in one order. A medicine stopped, set aside and stopped again counts in each of those years.',
    list: 'List of orders', n1: '1 entry', n: '{n} entries', sum: '{n}, as on {date}.', sumYear: '{n} changed in {year}, as on {date}.', later: '{n} more came after this day.', more: 'Show more', none: 'No entry fits', noneT: 'Not found in the orders we have read, up to {date}.', noneLater: '{n} came after {date}. Go to today to see them.', toToday: 'Go to today',
    loading: 'Loading the orders', fail: 'The orders could not be loaded. Check the connection.', again: 'Try again',
    tick: 'Add {no}, {drug} to the inspection pack', tickAll: 'Tick these {n}', ticked1: '1 ticked', ticked: '{n} ticked', pack: 'Print inspection pack', untick: 'Untick', packFull: 'A pack holds up to {n} orders.', packing: 'Preparing the sheets',
    order: 'Order', back: 'Back to the list', close: 'Close this order', on: 'On {date}', since: 'since {date}', nowIs: 'Today', notYet: 'Not made yet', notYetT: '{no} is dated {date}.', notForce: 'Not in force yet', notForceT: '{no} is dated {date} and took effect on {from}.',
    then: 'On this day the medicine stood under {no} of {date}. {own} came later.', noClear: 'This does not clear the medicine.', fresh: 'Our data runs up to {date}. A newer order may exist.',
    inPack: 'In the inspection pack', copy: 'Copy link', copied: 'Link copied', copyFail: 'The link could not be copied. It is in the address bar.', watchThese: 'Add to watch list', watching: 'On your watch list', allLines: 'All {n} entries of {no}',
    q_order: 'As printed in the order', q_list: 'As printed in CDSCO’s list', q_ours: 'In our words. We do not hold the file.', page: 'page {n}',
    cover: 'What the order covers', cStrength: 'Strength', cForm: 'Form', cUse: 'For', cAge: 'Age', cSet: 'Ingredients', uHuman: 'People', uAnimal: 'Animals', uBoth: 'People and animals', ageUnder: 'Below {n} years', above: 'above {n}', below: 'below {n}', setExact: 'Exactly this set, nothing more or less', setContains: 'Any product that contains it', setWithOther: 'Only when mixed with another medicine', setClass: 'A whole class of medicines. A pharmacist or drug inspector decides what belongs to it.',
    cond: 'Condition', chain: 'What changed', goDay: 'Status on {date}', yourDay: 'The day you chose', review: 'Waiting for a check', openQ: 'Not settled yet',
    picture: 'The gazette page', pictureAlt: 'Picture of {no} of {date}', bigger: 'Open the page picture larger', noPicture: 'We hold no picture of this page yet.', annexAt: 'Page picture: annex {n}', annex: 'Annex {n}: page picture',
    source: 'Where this comes from', file: 'Official file', how: 'How it was read', sha: 'Fingerprint (SHA-256)', law: 'Made under', section: 'Section {n}', lawNone: 'We have not read which section it names.', lawList: 'as the heading of CDSCO’s list says', lawTerm: 'Drugs and Cosmetics Act, 1940', lawSince: 'Words in square brackets are in force since 10 August 2009. Before that the section said “prohibit”.',
    h_text: 'Read by code from the text inside the PDF.', h_list: 'Taken from the regulator’s own list.', h_court: 'What a court did, as this source reports it.', h_patram: 'Read from the page picture by Patram 1.5.', h_pending: 'Read once from the scan. Patram 1.5 has not read it yet.',
    gone: 'No order at this address', goneT: '“{id}” is not found in the orders we have read, up to {date}.', goneNear: 'Orders with this number',
    watch: 'Watch list', watchN: 'Watch list ({n})', watchName: 'Ingredient to watch', watchPh: 'Ingredient name', add: 'Add', drop: 'Stop watching {name}', names1: '1 order names it', names: '{n} orders name it', names0: 'No order names it', last: 'Last change {date}',
    watchEmpty: 'Add an ingredient. The next time you open this room, you see what changed for it.', odd: '“{name}” is not in our name list.', useName: 'Use {name}', keepName: 'Watch “{name}” as typed', have: '{name} is already on the list.', noStore: 'This browser does not let the page keep a list.',
    changed: 'Changed since you last looked', upToDay: 'Seen up to {date}', nothing: 'Nothing changed for your names after {date}.', seen: 'Mark as seen',
    new90: 'New in the last 90 days of data', span: '{a} to {b}', new0: 'Nothing new.', before: 'Before that',
    packTitle: 'Inspection pack', packSub: '{n} orders', packSub1: '1 order', printed: 'Printed {date}', sheet: 'Sheet', sheetOf: 'Sheet {n} of {all}', cNo: 'Order', cDrug: 'Medicine', cStatus: 'Status that day', packNote: 'The official file is the authority. Its link is on every sheet.', scan: 'Open this order', chosenDay: 'chosen day: {date}', words: 'The text of the law', wordsAt: 'text on sheet\u00a0{n}',
  },
  hi: {
    tab: 'तारीख़ के हिसाब से आदेश: RokPatra', h1: 'आदेश', upto: 'डेटा {date} तक का', when: 'इस दिन की स्थिति', today: 'आज', badDay: '{a} से {b} के बीच का दिन चुनें।',
    find: 'दवा, आदेश नंबर या शब्द से खोजें', findPh: 'दवा, आदेश नंबर या शब्द', filters: 'छाँटें', filtersN: 'छाँटें ({n})',
    who: 'किसके लिए', whoAll: 'किसके लिए: सभी', human: 'इंसान के लिए', animal: 'पशु के लिए',
    kind: 'आदेश का प्रकार', kindAll: 'प्रकार: सभी', prohibit: 'प्रकार: प्रतिबंध', suspend: 'प्रकार: निलंबन', restrict: 'प्रकार: शर्त',
    read: 'कैसे पढ़ा गया', readAll: 'पढ़ा गया: हर तरीक़ा', 'text-layer': 'पढ़ा गया: PDF के पाठ से, कोड से', 'cdsco-list': 'पढ़ा गया: CDSCO की सूची से', patram: 'पढ़ा गया: पन्ने के चित्र से, Patram 1.5 से', 'patram-pending': 'पढ़ा गया: पन्ने के चित्र से, एक बार', 'court-record': 'पढ़ा गया: अदालत के मामले की जानकारी से',
    wait: 'जाँच बाक़ी', status: 'स्थिति', clear: 'छँटाई हटाएँ',
    years: 'साल के हिसाब से प्रविष्टियाँ', made: 'जारी', court: 'अदालत ने रद्द की', yearCol: 'साल', otherCol: 'दूसरे बदलाव', yearPick: '{year}: {made} जारी, {court} अदालत ने रद्द की', yearOther: ', {n} दूसरे बदलाव', yearTable: 'तालिका में देखें',
    yearNote: 'एक प्रविष्टि यानी एक आदेश में एक दवा। जो दवा रोकी गई, फिर रोक रद्द हुई और फिर रोकी गई, वह हर उस साल में गिनी गई है।',
    list: 'आदेशों की सूची', n1: '1 प्रविष्टि', n: '{n} प्रविष्टियाँ', sum: '{n}, {date} की स्थिति।', sumYear: '{year} में बदलीं {n}, {date} की स्थिति।', later: '{n} और इस दिन के बाद आईं।', more: 'और दिखाएँ', none: 'कोई प्रविष्टि नहीं मिली', noneT: '{date} तक के जो आदेश हमने पढ़े हैं, उनमें यह नहीं मिला।', noneLater: '{n} प्रविष्टियाँ {date} के बाद आईं। उन्हें देखने के लिए आज पर जाएँ।', toToday: 'आज पर जाएँ',
    loading: 'आदेश खुल रहे हैं', fail: 'आदेश लोड नहीं हो सके। नेटवर्क देखें।', again: 'फिर कोशिश करें',
    tick: '{no}, {drug} को जाँच पैक में जोड़ें', tickAll: 'ये {n} चुनें', ticked1: '1 आदेश चुना', ticked: '{n} आदेश चुने', pack: 'जाँच पैक छापें', untick: 'सब हटाएँ', packFull: 'एक पैक में ज़्यादा से ज़्यादा {n} आदेश आते हैं।', packing: 'पन्ने तैयार हो रहे हैं',
    order: 'आदेश', back: 'सूची पर लौटें', close: 'यह आदेश बंद करें', on: '{date} को', since: '{date} से', nowIs: 'आज', notYet: 'तब तक जारी नहीं हुआ', notYetT: '{no} की तारीख़ {date} है।', notForce: 'तब तक लागू नहीं हुआ', notForceT: '{no} की तारीख़ {date} है और यह {from} से लागू हुआ।',
    then: 'इस दिन दवा पर {date} का {no} लागू था। {own} बाद में आया।', noClear: 'इससे दवा को हरी झंडी नहीं मिलती।', fresh: 'हमारा डेटा {date} तक का है। इसके बाद नया आदेश आया हो सकता है।',
    inPack: 'जाँच पैक में', copy: 'लिंक कॉपी करें', copied: 'लिंक कॉपी हो गया', copyFail: 'लिंक कॉपी नहीं हो सका। वह ऊपर पते वाली पट्टी में है।', watchThese: 'निगरानी सूची में जोड़ें', watching: 'आपकी निगरानी सूची में है', allLines: '{no} की सभी {n} प्रविष्टियाँ',
    q_order: 'आदेश में जैसा छपा है (अंग्रेज़ी)', q_list: 'CDSCO की सूची में जैसा छपा है (अंग्रेज़ी)', q_ours: 'यह हमारे शब्द हैं। मूल फ़ाइल हमारे पास नहीं है।', page: 'पन्ना {n}',
    cover: 'आदेश किस पर लागू है', cStrength: 'मात्रा', cForm: 'रूप', cUse: 'किसके लिए', cAge: 'उम्र', cSet: 'घटक', uHuman: 'इंसान', uAnimal: 'पशु', uBoth: 'इंसान और पशु', ageUnder: '{n} साल से कम', above: '{n} से ज़्यादा', below: '{n} से कम', setExact: 'ठीक यही मेल, न कम न ज़्यादा', setContains: 'हर दवा जिसमें यह हो', setWithOther: 'केवल जब दूसरी दवा के साथ मिली हो', setClass: 'दवाओं का पूरा वर्ग। इसमें क्या आता है, यह फ़ार्मासिस्ट या औषधि निरीक्षक तय करेंगे।',
    cond: 'शर्त', chain: 'क्या-क्या बदला', goDay: '{date} की स्थिति', yourDay: 'आपका चुना हुआ दिन', review: 'जाँच बाक़ी', openQ: 'अभी तय नहीं',
    picture: 'राजपत्र का पन्ना', pictureAlt: '{date} के {no} का चित्र', bigger: 'पन्ने का चित्र बड़ा करें', noPicture: 'इस पन्ने का चित्र अभी हमारे पास नहीं है।', annexAt: 'पन्ने का चित्र: अनुलग्नक {n}', annex: 'अनुलग्नक {n}: पन्ने का चित्र',
    source: 'यह जानकारी कहाँ से है', file: 'आधिकारिक फ़ाइल', how: 'कैसे पढ़ा गया', sha: 'फ़ाइल की पहचान (SHA-256)', law: 'किस धारा में जारी', section: 'धारा {n}', lawNone: 'किस धारा में जारी हुआ, यह हमने नहीं पढ़ा है।', lawList: 'CDSCO की सूची के शीर्षक के अनुसार', lawTerm: 'औषधि और प्रसाधन सामग्री अधिनियम, 1940', lawSince: 'चौकोर कोष्ठक के शब्द 10 अगस्त 2009 से लागू हैं। उससे पहले धारा में सिर्फ़ “prohibit” लिखा था।',
    h_text: 'PDF के अंदर के पाठ से कोड ने पढ़ा।', h_list: 'नियामक की अपनी सूची से लिया।', h_court: 'अदालत ने क्या किया, जैसा इस स्रोत में लिखा है।', h_patram: 'पन्ने के चित्र से Patram 1.5 ने पढ़ा।', h_pending: 'स्कैन से एक बार पढ़ा गया। Patram 1.5 ने इसे अभी नहीं पढ़ा है।',
    gone: 'इस पते पर कोई आदेश नहीं है', goneT: '“{id}” उन आदेशों में नहीं मिला जो हमने {date} तक के पढ़े हैं।', goneNear: 'इस नंबर के आदेश',
    watch: 'निगरानी सूची', watchN: 'निगरानी सूची ({n})', watchName: 'किस घटक पर नज़र रखनी है', watchPh: 'घटक का नाम', add: 'जोड़ें', drop: '{name} को सूची से हटाएँ', names1: '1 आदेश में नाम है', names: '{n} आदेशों में नाम है', names0: 'किसी आदेश में नाम नहीं है', last: 'आख़िरी बदलाव {date}',
    watchEmpty: 'एक घटक जोड़ें। अगली बार यह पन्ना खोलने पर दिखेगा कि उसके लिए क्या बदला।', odd: '“{name}” हमारी नाम-सूची में नहीं है।', useName: '{name} जोड़ें', keepName: '“{name}” ऐसे ही जोड़ें', have: '{name} पहले से सूची में है।', noStore: 'यह ब्राउज़र पेज को सूची रखने नहीं देता।',
    changed: 'पिछली बार देखने के बाद क्या बदला', upToDay: '{date} तक देखा हुआ', nothing: '{date} के बाद आपके नामों के लिए कुछ नहीं बदला।', seen: 'देख लिया',
    new90: 'डेटा के आख़िरी 90 दिनों में नया', span: '{a} से {b}', new0: 'कुछ नया नहीं।', before: 'उससे पहले',
    packTitle: 'जाँच पैक', packSub: '{n} आदेश', packSub1: '1 आदेश', printed: '{date} को छापा', sheet: 'पन्ना', sheetOf: 'पन्ना {n}, कुल {all}', cNo: 'आदेश', cDrug: 'दवा', cStatus: 'उस दिन की स्थिति', packNote: 'आधिकारिक फ़ाइल ही मान्य है। उसका लिंक हर पन्ने पर है।', scan: 'यह आदेश खोलें', chosenDay: 'चुना हुआ दिन: {date}', words: 'क़ानून के शब्द', wordsAt: 'शब्द पन्ना\u00a0{n} पर',
  },
};

const longDay = Object.fromEntries(['en', 'hi'].map(l => [l, new Intl.DateTimeFormat(`${l}-IN-u-nu-latn`, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })]));
/** 2018-09-07 or "7 September 2018" -> 7 September 2018, in the language of the page. */
export function dayLong(text, lang = 'en') {
  const d = new Date(/^\d{4}-/.test(text) ? text : `${text} UTC`);
  return Number.isNaN(+d) ? String(text) : longDay[lang].format(d);
}
const isoDays = (text, lang) => String(text ?? '').replace(/\b\d{4}-\d\d-\d\d\b/g, d => dayLong(d, lang));

const DAY = '(\\d{1,2} [A-Z][a-z]+ \\d{4})', NO = '((?:S\\.O\\.|G\\.S\\.R\\.) \\d+\\(E\\))';
const rule = (pattern, say) => [new RegExp('^' + pattern.replace('DAY', DAY).replace('NO', NO) + '$'), say];
const STEPS_HI = [
  rule('Prohibited by NO', m => `${m[1]} से प्रतिबंध लगा`), rule('Prohibited by NO: import only', m => `${m[1]} से सिर्फ़ आयात पर प्रतिबंध लगा`),
  rule('Restricted by NO', m => `${m[1]} से शर्त लगी`), rule('Suspended by NO', m => `${m[1]} से निलंबित`),
  rule('Restricted by NO, printed on (\\d{4}-\\d\\d-\\d\\d)', m => `${m[1]} से शर्त लगी, जो ${dayLong(m[2], 'hi')} को छपा था`),
  rule('Withdrawn by NO', m => `${m[1]} से वापस लिया गया`), rule('Withdrawn by NO, with conditions', m => `${m[1]} से वापस लिया गया, शर्तों के साथ`),
  rule('Withdrawn by NO, with conditions for the pack insert', m => `${m[1]} से वापस लिया गया, पैक के पर्चे की शर्तों के साथ`),
  rule('Withdrawn by NO, for cancer pain only and not more than (\\d+) mg a day', m => `${m[1]} से वापस लिया गया, सिर्फ़ कैंसर के दर्द के लिए और दिन में ${m[2]} mg से ज़्यादा नहीं`),
  rule('Quashed by the Delhi High Court with the other orders of DAY', m => `दिल्ली हाई कोर्ट ने ${dayLong(m[1], 'hi')} के बाक़ी आदेशों के साथ रद्द किया`),
  rule('Quashed by the Delhi High Court', () => 'दिल्ली हाई कोर्ट ने रद्द किया'), rule('Stayed by the Delhi High Court', () => 'दिल्ली हाई कोर्ट ने स्थगित किया'),
  rule('Quashed by the Karnataka High Court: the suspension of June (\\d{4})', m => `कर्नाटक हाई कोर्ट ने जून ${m[1]} का निलंबन रद्द किया`),
  rule('Quashed: the Supreme Court sets aside the (\\d{4}) order for (\\d+) drugs said to be older than (\\d{4})', m => `रद्द: सुप्रीम कोर्ट ने उन ${m[2]} दवाओं पर ${m[1]} का आदेश हटाया जिन्हें ${m[3]} से पुराना बताया गया`),
  rule('Stayed by the Madras High Court, as CDSCO\'s list of DAY says', m => `मद्रास हाई कोर्ट ने स्थगित किया, जैसा CDSCO की ${dayLong(m[1], 'hi')} की सूची में लिखा है`),
  rule('Ban restored by the Delhi High Court, (LPA [\\d/]+): the judgment of DAY is set aside', m => `दिल्ली हाई कोर्ट ने ${m[1]} में ${dayLong(m[2], 'hi')} का फ़ैसला हटाया, इसलिए प्रतिबंध फिर लागू हुआ`),
  rule('Draft: NO asks for objections', m => `मसौदा: ${m[1]} में आपत्तियाँ माँगी गईं`),
  rule('Noted: the Supreme Court sends the question to the Drugs Technical Advisory Board and keeps things as they are until then', () => 'दर्ज: सुप्रीम कोर्ट ने सवाल औषधि तकनीकी सलाहकार बोर्ड को भेजा और तब तक स्थिति जैसी थी वैसी रखी'),
  rule('Not settled: the Supreme Court sends these five orders to the Drugs Technical Advisory Board as well', () => 'तय नहीं: सुप्रीम कोर्ट ने ये पाँच आदेश भी औषधि तकनीकी सलाहकार बोर्ड को भेजे'),
  rule('Noted: about (\\d+) petitions against orders of (\\d{4}) and (\\d{4}) are pending in the Delhi High Court', m => `दर्ज: ${m[2]} और ${m[3]} के आदेशों के ख़िलाफ़ क़रीब ${m[1]} याचिकाएँ दिल्ली हाई कोर्ट में लंबित हैं`),
  rule('Noted: the Supreme Court issues notice on a petition against the judgment of DAY; the report mentions no stay', m => `दर्ज: ${dayLong(m[1], 'hi')} के फ़ैसले के ख़िलाफ़ याचिका पर सुप्रीम कोर्ट ने नोटिस जारी किया; ख़बर में किसी स्थगन का ज़िक्र नहीं है`),
  rule('Noted: NO puts the drug in Schedule (\\w+), so a prescription is needed', m => `दर्ज: ${m[1]} ने दवा को शेड्यूल ${m[2]} में रखा, इसलिए डॉक्टर की पर्ची ज़रूरी है`),
  rule('Not settled: CDSCO\'s list says the government\'s appeal is still before the court', () => 'तय नहीं: CDSCO की सूची कहती है कि सरकार की अपील अभी अदालत में है'),
  rule('Not settled: the Supreme Court sends the oxytocin case to a larger bench', () => 'तय नहीं: सुप्रीम कोर्ट ने ऑक्सीटोसिन का मामला बड़ी पीठ को भेजा'),
  rule('Changed by NO: the entry is rewritten', m => `${m[1]} से बदलाव: प्रविष्टि दोबारा लिखी गई`),
  rule('Changed by NO: the clause on whom the makers may supply is replaced', m => `${m[1]} से बदलाव: कंपनियाँ किसे दवा दे सकती हैं, वह हिस्सा बदला गया`),
  rule('Changed by NO: reference standards for testing may be imported', m => `${m[1]} से बदलाव: जाँच के लिए मानक नमूने आयात हो सकते हैं`),
  rule('Changed by NO: the raw drug may be imported to make goods for export only', m => `${m[1]} से बदलाव: सिर्फ़ निर्यात का माल बनाने के लिए कच्ची दवा आयात हो सकती है`),
  rule('Changed: the Delhi High Court takes (.+) out of this order', m => `बदलाव: दिल्ली हाई कोर्ट ने ${m[1]} को इस आदेश से बाहर किया`),
  rule('Changed by NO: one combination, (.+), is taken out', m => `${m[1]} से बदलाव: एक मेल, ${m[2]}, बाहर किया गया`),
  rule('Changed by NO: two uses are taken out of the ban, wound healing on the skin and injection for pelvic inflammatory disease', m => `${m[1]} से बदलाव: दो इस्तेमाल प्रतिबंध से बाहर किए गए, घाव भरने के लिए त्वचा पर लगाना और पेल्विक सूजन की बीमारी में इंजेक्शन`),
  rule('Not settled: a second Karnataka High Court order against the (\\d{4}) ban is cited by CDSCO', m => `तय नहीं: CDSCO ने ${m[1]} के प्रतिबंध के ख़िलाफ़ कर्नाटक हाई कोर्ट के दूसरे आदेश का हवाला दिया है`),
];
const QUESTIONS_HI = [
  rule('NO of (\\d{4}-\\d\\d-\\d\\d) was read once and waits for a second reading\\.', m => `${dayLong(m[2], 'hi')} का ${m[1]} एक बार पढ़ा गया है। दूसरी बार पढ़ना बाक़ी है।`),
  rule('Petitions against some orders of (\\d{4}) and (\\d{4}) were pending in the Delhi High Court in October (\\d{4})\\. The report does not say which, and we found no decision\\.', m => `${m[1]} और ${m[2]} के कुछ आदेशों के ख़िलाफ़ याचिकाएँ अक्टूबर ${m[3]} में दिल्ली हाई कोर्ट में लंबित थीं। ख़बर में यह नहीं लिखा कि कौन से आदेश, और हमें कोई फ़ैसला नहीं मिला।`),
  rule('The order names only the group\\. That this drug belongs to it is our reading\\.', () => 'आदेश में सिर्फ़ वर्ग का नाम है। यह दवा उसी वर्ग की है, यह हमारी समझ है।'),
  rule('The order names only the group\\. The drug names used to find it were added by us\\.', () => 'आदेश में सिर्फ़ वर्ग का नाम है। खोजने के लिए दवाओं के नाम हमने जोड़े हैं।'),
  rule('This order covers groups of drugs, so it cannot be found by the names on a pack\\.', () => 'यह आदेश दवाओं के वर्गों पर है, इसलिए पैक पर लिखे नाम से नहीं मिलता।'),
  rule('CDSCO\'s list gives only the order that rewrote this entry, not the first one\\.', () => 'CDSCO की सूची में सिर्फ़ वह आदेश है जिसने यह प्रविष्टि दोबारा लिखी, पहला आदेश नहीं।'),
  rule('This order was read for our research notes\\. Its file is not in our folder, so the wording here is ours\\.', () => 'यह आदेश हमने खोज के दौरान पढ़ा था। उसकी फ़ाइल हमारे पास नहीं है, इसलिए यहाँ के शब्द हमारे हैं।'),
  rule('The Delhi High Court quashed this order in early (\\d{4}) and the government appealed\\. We found no later decision, so we cannot say whether the ban stands today\\.', m => `दिल्ली हाई कोर्ट ने ${m[1]} की शुरुआत में यह आदेश रद्द किया और सरकार ने अपील की। हमें बाद का कोई फ़ैसला नहीं मिला, इसलिए हम नहीं कह सकते कि आज प्रतिबंध लागू है या नहीं।`),
  rule('A petition is pending in the Supreme Court, (SLP \\(C\\) [\\d/]+)\\. We found no stay and no later order up to DAY\\.', m => `सुप्रीम कोर्ट में याचिका ${m[1]} लंबित है। ${dayLong(m[2], 'hi')} तक हमें कोई स्थगन या नया आदेश नहीं मिला।`),
  rule('The order names only the group\\. The drug names used to find it were added by us\\. CDSCO\'s list gives only the order that rewrote this entry, not the first one\\.', () => 'आदेश में सिर्फ़ वर्ग का नाम है। खोजने के लिए दवाओं के नाम हमने जोड़े हैं। CDSCO की सूची में सिर्फ़ वह आदेश है जिसने यह प्रविष्टि दोबारा लिखी, पहला आदेश नहीं।'),
  rule('The Delhi High Court judgment was seen only as a copy on a law firm\'s site\\.', () => 'दिल्ली हाई कोर्ट का फ़ैसला हमने सिर्फ़ एक लॉ फ़र्म की वेबसाइट पर रखी कॉपी में देखा है।'),
  rule('The Supreme Court sent the oxytocin case to a larger bench on DAY\\. We found no later decision, so we cannot say whether private firms may make it for India today\\.', m => `सुप्रीम कोर्ट ने ${dayLong(m[1], 'hi')} को ऑक्सीटोसिन का मामला बड़ी पीठ को भेजा। हमें बाद का कोई फ़ैसला नहीं मिला, इसलिए हम नहीं कह सकते कि निजी कंपनियाँ आज भारत के लिए इसे बना सकती हैं या नहीं।`),
  rule('A CDSCO notice of DAY cites a second Karnataka High Court order of (\\d{1,2} [A-Z][a-z]+ \\d{4}) against this ban\\. We have not read that order, so we cannot say whether the ban stands today\\.', m => `CDSCO के ${dayLong(m[1], 'hi')} के नोटिस में इस प्रतिबंध के ख़िलाफ़ कर्नाटक हाई कोर्ट के ${dayLong(m[2], 'hi')} के दूसरे आदेश का हवाला है। हमने वह आदेश नहीं पढ़ा, इसलिए हम नहीं कह सकते कि आज प्रतिबंध लागू है या नहीं।`),
  rule('NO itself was not read\\. We know it from the order that withdrew it\\.', m => `${m[1]} हमने ख़ुद नहीं पढ़ा है। उसकी जानकारी उसे वापस लेने वाले आदेश से है।`),
  rule('CDSCO\'s list of (\\d{4}) prints another combination for NO of (\\d{4}), the order this one cites: (.+)\\.', m => `यह आदेश ${m[3]} के जिस ${m[2]} का हवाला देता है, उसके आगे CDSCO की ${m[1]} की सूची में दूसरा मेल छपा है: ${m[4]}।`),
  rule('The operative sentence of NO prints no plus sign between (.+) and (.+)\\. The opening of the order does\\.', m => `${m[1]} के मुख्य वाक्य में ${m[2]} और ${m[3]} के बीच जोड़ का निशान नहीं छपा है। आदेश के शुरुआती हिस्से में छपा है।`),
  rule('The English operative sentence of NO leaves out (\\w+)\\. The opening of the order and CDSCO\'s list print it\\.', m => `${m[1]} के अंग्रेज़ी मुख्य वाक्य में ${m[2]} नहीं है। आदेश के शुरुआती हिस्से और CDSCO की सूची में है।`),
  rule('The English operative sentence of NO prints another combination, (.+)\\. The opening of the order, its Hindi half and CDSCO\'s list print this one\\.', m => `${m[1]} के अंग्रेज़ी मुख्य वाक्य में दूसरा मेल छपा है: ${m[2]}। आदेश के शुरुआती हिस्से, उसके हिंदी हिस्से और CDSCO की सूची में यही मेल है।`),
  rule('The list names dispersible tablets only\\. We show this order for every tablet of nimesulide with paracetamol, so check the pack: it may not cover a tablet that is not dispersible\\.', () => 'सूची में सिर्फ़ पानी में घुलने वाली (dispersible) गोली का नाम है। हम यह आदेश निमेसुलाइड और पैरासिटामोल की हर गोली के लिए दिखाते हैं, इसलिए पैक देखें: जो गोली ऐसी नहीं है, उस पर आदेश शायद लागू न हो।'),
  rule('NO was read for our research notes\\. Its file is not in our folder\\.', m => `${m[1]} हमने खोज के दौरान पढ़ा था। उसकी फ़ाइल हमारे पास नहीं है।`),
  rule('CDSCO\'s list of DAY says the Madras High Court has stayed this ban\\. We have seen no later order, so ask a pharmacist\\.', m => `CDSCO की ${dayLong(m[1], 'hi')} की सूची कहती है कि मद्रास हाई कोर्ट ने इस प्रतिबंध को स्थगित किया है। हमें बाद का कोई आदेश नहीं मिला, इसलिए फ़ार्मासिस्ट से पूछें।`),
];
const say = (rules, text) => { for (const [rx, f] of rules) { const m = rx.exec(text); if (m) return f(m); } return null; };
/** Our line about a step or an open question: { text, lang }. A line without a Hindi form stays in English and is marked so. */
export function ours(text, lang, kind = 'step') {
  const hindi = lang === 'hi' && say(kind === 'step' ? STEPS_HI : QUESTIONS_HI, text);
  return hindi ? { text: hindi, lang: 'hi' } : { text: isoDays(text, 'en'), lang: 'en' };
}
