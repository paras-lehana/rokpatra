// The lines we wrote ourselves about an order: what each step of its history did, and what is still open. The phone app, the orders room,
// the stock check and the search page all say them from here, so a Hindi page never falls back to the English sentence.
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
  rule('Not settled: CDSCO\'s list names a Supreme Court order of this day for (\\d+) combinations said to be older than (\\d{4})', m => `तय नहीं: CDSCO की सूची में इस दिन के सुप्रीम कोर्ट के आदेश का ज़िक्र है, जो ${m[2]} से पुराने बताए गए ${m[1]} मेलों पर है`),
  rule('Not settled: the Supreme Court sends the oxytocin case to a larger bench', () => 'तय नहीं: सुप्रीम कोर्ट ने ऑक्सीटोसिन का मामला बड़ी पीठ को भेजा'),
  rule('Changed by NO: the entry is rewritten', m => `${m[1]} से बदलाव: प्रविष्टि दोबारा लिखी गई`),
  rule('Changed by NO: the clauses on whom the makers may supply and on retail chemists are replaced', m => `${m[1]} से बदलाव: कंपनियाँ किसे दवा दे सकती हैं और दवा दुकानों वाली बात, ये दोनों हिस्से बदले गए`),
  rule(`Changed by NO: the order starts on DAY, not on ${DAY}`, m => `${m[1]} से बदलाव: आदेश ${dayLong(m[2], 'hi')} से शुरू होगा, ${dayLong(m[3], 'hi')} से नहीं`),
  rule('Noted: NO was to start on this day, but the court has stayed it', m => `दर्ज: ${m[1]} इस दिन से शुरू होना था, लेकिन अदालत ने इसे स्थगित कर रखा है`),
  rule('Noted: NO moves (.+) from Schedule (\\w+) to Schedule (\\w+) from DAY', m => `दर्ज: ${m[1]} ने दवा को ${dayLong(m[5], 'hi')} से शेड्यूल ${m[3]} की जगह शेड्यूल ${m[4]} में रखा`),
  rule('Corrected by NO: the English half printed the number (\\d+), read (\\d+)', m => `${m[1]} से सुधार: अंग्रेज़ी हिस्से में नंबर ${m[2]} छप गया था, सही नंबर ${m[3]} है`),
  rule('Corrected by NO: for (.+) read (.+)', m => `${m[1]} से सुधार: ${m[2]} की जगह ${m[3]} पढ़ें`),
  rule('Prohibited by NO, as first printed', m => `${m[1]} से प्रतिबंध लगा, जैसा पहली बार छपा था`),
  rule(`Prohibited by NO as corrected by ${NO}: for (.+) read (.+)`, m => `${m[1]} से प्रतिबंध, ${m[2]} के सुधार के साथ: ${m[3]} की जगह ${m[4]} पढ़ें`),
  rule(`Not settled: NO replaces ${NO}, but prints (.+) where ${NO} has (.+)`, m => `तय नहीं: ${m[1]} ने ${m[2]} की जगह ली, लेकिन जहाँ ${m[4]} में ${m[5]} है, वहाँ इसमें ${m[3]} छपा है`),
  rule(`Not settled: NO says that ${NO} should read (.+), not (.+)`, m => `तय नहीं: ${m[1]} के मुताबिक ${m[2]} में ${m[4]} की जगह ${m[3]} पढ़ा जाए`),
  rule('Changed by NO: reference standards for testing may be imported', m => `${m[1]} से बदलाव: जाँच के लिए मानक नमूने आयात हो सकते हैं`),
  rule('Changed by NO: the raw drug may be imported to make goods for export only', m => `${m[1]} से बदलाव: सिर्फ़ निर्यात का माल बनाने के लिए कच्ची दवा आयात हो सकती है`),
  rule('Changed: the Delhi High Court takes (.+) out of this order', m => `बदलाव: दिल्ली हाई कोर्ट ने ${m[1]} को इस आदेश से बाहर किया`),
  rule('Changed by NO: one combination, (.+), is taken out', m => `${m[1]} से बदलाव: एक मेल, ${m[2]}, बाहर किया गया`),
  rule('Changed by NO: two uses are taken out of the ban, wound healing on the skin and injection for pelvic inflammatory disease', m => `${m[1]} से बदलाव: दो इस्तेमाल प्रतिबंध से बाहर किए गए, घाव भरने के लिए त्वचा पर लगाना और पेल्विक सूजन की बीमारी में इंजेक्शन`),
  rule('Not settled: a second Karnataka High Court order against the (\\d{4}) ban is cited by CDSCO', m => `तय नहीं: CDSCO ने ${m[1]} के प्रतिबंध के ख़िलाफ़ कर्नाटक हाई कोर्ट के दूसरे आदेश का हवाला दिया है`),
];
const QUESTIONS_HI = [
  rule(`NO was printed with (\\w+)\\. ${NO} of DAY corrects it to (\\w+), the drug in the order of (\\d{4}) that it replaces\\. For 7 to 24 September 2018 we show this combination as not settled\\. The correction names the opening line only\\. The sentence that makes the order and the Hindi text still print \\w+\\.`, m => `${m[1]} में ${m[2]} छपा था। ${dayLong(m[4], 'hi')} के ${m[3]} ने इसे ${m[5]} किया, और ${m[6]} के जिस आदेश की जगह यह आया उसमें भी यही दवा है। 7 से 24 सितंबर 2018 तक के लिए हम इस मेल को “तय नहीं” दिखाते हैं। सुधार सिर्फ़ शुरुआती लाइन का है। आदेश के मुख्य वाक्य और हिंदी पाठ में अब भी ${m[2]} छपा है।`),
  rule('NO corrects line 5 of the English text only\\. The sentence that makes the order, the Hindi text and CDSCO\'s list of DAY still print (\\w+)\\. So we cannot say whether the order covers \\w+ today\\.', m => `${m[1]} सिर्फ़ अंग्रेज़ी पाठ की लाइन 5 को सुधारता है। आदेश के मुख्य वाक्य, हिंदी पाठ और CDSCO की ${dayLong(m[2], 'hi')} की सूची में अब भी ${m[3]} छपा है। इसलिए हम नहीं कह सकते कि यह आदेश आज ${m[3]} पर लागू है या नहीं।`),
  rule('This entry also comes up when only a test for tuberculosis is typed\\. The order names serodiagnostic kits only\\. Making and selling those is prohibited by NO\\.', m => `सिर्फ़ “टीबी टेस्ट” लिखने पर भी यह प्रविष्टि आती है। आदेश में सिर्फ़ सीरोडायग्नोस्टिक किट का नाम है। उन्हें बनाने और बेचने पर ${m[1]} से प्रतिबंध है।`),
  rule('This entry also comes up when only a test for malaria is typed\\. The order does not name tests that look for antigens\\. It names tests that look for antibodies, and making and selling those is prohibited by NO\\.', m => `सिर्फ़ “मलेरिया टेस्ट” लिखने पर भी यह प्रविष्टि आती है। आदेश में एंटीजन ढूँढने वाले टेस्ट का नाम नहीं है। उसमें एंटीबॉडी ढूँढने वाले टेस्ट का नाम है, और उन्हें बनाने और बेचने पर ${m[1]} से प्रतिबंध है।`),
  rule('This order changes rule 105 of the Drugs and Cosmetics Rules\\. We read the order, not the text of the rule as it stands today\\.', () => 'यह आदेश औषधि और प्रसाधन सामग्री नियमों के नियम 105 को बदलता है। हमने आदेश पढ़ा है, नियम का आज का पाठ नहीं।'),
  rule('NO of (\\d{4}-\\d\\d-\\d\\d) was read once and waits for a second reading\\.', m => `${dayLong(m[2], 'hi')} का ${m[1]} एक बार पढ़ा गया है। दूसरी बार पढ़ना बाक़ी है।`),
  rule('Petitions against some orders of (\\d{4}) and (\\d{4}) were pending in the Delhi High Court in October (\\d{4})\\. The report does not say which, and we found no decision\\.', m => `${m[1]} और ${m[2]} के कुछ आदेशों के ख़िलाफ़ याचिकाएँ अक्टूबर ${m[3]} में दिल्ली हाई कोर्ट में लंबित थीं। ख़बर में यह नहीं लिखा कि कौन से आदेश, और हमें कोई फ़ैसला नहीं मिला।`),
  rule('The order names only the group\\. That this drug belongs to it is our reading\\.', () => 'आदेश में सिर्फ़ वर्ग का नाम है। यह दवा उसी वर्ग की है, यह हमारी समझ है।'),
  rule('The order names only the group\\. The drug names used to find it were added by us\\.', () => 'आदेश में सिर्फ़ वर्ग का नाम है। खोजने के लिए दवाओं के नाम हमने जोड़े हैं।'),
  rule('CDSCO\'s list gives only the order that rewrote this entry, not the first one\\.', () => 'CDSCO की सूची में सिर्फ़ वह आदेश है जिसने यह प्रविष्टि दोबारा लिखी, पहला आदेश नहीं।'),
  rule(`The English half of NO gives its purpose as stopping import\\. The Hindi half says making, sale and distribution there\\. Both halves act under section 10A and add the drug to the import list\\. Making and selling are prohibited by ${NO} of the same day\\.`, m => `${m[1]} के अंग्रेज़ी पाठ में मक़सद आयात रोकना लिखा है, हिंदी पाठ में उस जगह बनाना, बेचना और बाँटना लिखा है। दोनों पाठ धारा 10A में हैं और दवा को आयात की सूची में जोड़ते हैं। बनाने और बेचने पर उसी दिन के ${m[2]} से प्रतिबंध है।`),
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
  rule('The list names dispersible tablets only, as NO of DAY does\\. It does not name a tablet that is not dispersible\\.', m => `सूची में सिर्फ़ पानी में घुलने वाली (dispersible) गोली का नाम है, जैसा ${dayLong(m[2], 'hi')} के ${m[1]} में भी है। जो गोली ऐसी नहीं है, उसका नाम इसमें नहीं है।`),
  rule('The Hindi text of this order prints (\\w+) where the English text prints (\\w+)\\. This entry follows the English text\\.', m => `इस आदेश के हिंदी पाठ में ${m[1]} छपा है, जबकि अंग्रेज़ी पाठ में ${m[2]} है। यह प्रविष्टि अंग्रेज़ी पाठ के हिसाब से है।`),
  rule('CDSCO\'s list of DAY and its list with the status of (\\d{1,2} [A-Z][a-z]+ \\d{4}) both say that the Madras High Court has stayed this ban\\. We have seen no later order, so ask a pharmacist\\.', m => `CDSCO की ${dayLong(m[1], 'hi')} की सूची और ${dayLong(m[2], 'hi')} की स्थिति वाली सूची, दोनों कहती हैं कि मद्रास हाई कोर्ट ने इस प्रतिबंध को स्थगित किया है। हमें बाद का कोई आदेश नहीं मिला, इसलिए फ़ार्मासिस्ट से पूछें।`),
  rule('CDSCO\'s list with the status of DAY says that a Supreme Court order of (\\d{1,2} [A-Z][a-z]+ \\d{4}) is about this combination and that the matter is still being examined\\. We have not read that court order and we hold no later order, so we cannot say whether the ban stands today\\.', m => `CDSCO की ${dayLong(m[1], 'hi')} की स्थिति वाली सूची कहती है कि सुप्रीम कोर्ट का ${dayLong(m[2], 'hi')} का एक आदेश इस मेल के बारे में है और मामले की जाँच अभी चल रही है। हमने अदालत का वह आदेश नहीं पढ़ा है और हमारे पास बाद का कोई आदेश नहीं है, इसलिए हम नहीं कह सकते कि प्रतिबंध आज लागू है या नहीं।`),
  rule('CDSCO\'s list with the status of DAY says that a Supreme Court order of (\\d{1,2} [A-Z][a-z]+ \\d{4}) is about this combination and that the matter is still being examined\\. We have not read that court order\\. An order of (\\d{1,2} [A-Z][a-z]+ \\d{4}) names this combination again\\.', m => `CDSCO की ${dayLong(m[1], 'hi')} की स्थिति वाली सूची कहती है कि सुप्रीम कोर्ट का ${dayLong(m[2], 'hi')} का एक आदेश इस मेल के बारे में है और मामले की जाँच अभी चल रही है। हमने अदालत का वह आदेश नहीं पढ़ा है। ${dayLong(m[3], 'hi')} के एक आदेश में यह मेल फिर से है।`),
];
const say = (rules, text) => { for (const [rx, f] of rules) { const m = rx.exec(text); if (m) return f(m); } return null; };
/** Our line about a step or an open question: { text, lang }. A line without a Hindi form stays in English and is marked so. */
export function ours(text, lang, kind = 'step') {
  const hindi = lang === 'hi' && say(kind === 'step' ? STEPS_HI : QUESTIONS_HI, text);
  return hindi ? { text: hindi, lang: 'hi' } : { text: isoDays(text, 'en'), lang: 'en' };
}
