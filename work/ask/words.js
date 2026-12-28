// Every word of the ask room. The sentences of an answer come from work/lib/ask.js; order text is never translated.
export const WORDS = {
  en: {
    h1: 'Ask the orders', upto: '{n} orders read, up to {date}', question: 'Your question', ph: 'A medicine, a date, or why it was banned', go: 'Ask', speak: 'Speak', stop: 'Stop',
    tries: 'Questions to try', empty: 'Type a question.', wait: 'Loading the orders',
    listening: 'Listening. Your browser may send the sound to its own speech service.', heard: 'Check the words, then press Ask.',
    no_speech: 'Nothing was heard.', no_net: 'Speech needs a network here. Please type.', no_mic: 'The microphone is blocked for this page. Please type.',
    from: 'From the orders', quoted: 'Quoted from {no}', word: 'What the word means', no_answer: 'No answer in the orders', person: 'Ask a doctor or pharmacist', used: 'The word in an order',
    order: 'Order', drug: 'Medicine, as printed', status: 'Today', change: 'What happened', since: 'since {date}', page: 'page {n}', pdf: 'Gazette PDF', draft: 'Draft',
    also: 'The same words stand in {n} more orders.', also1: 'The same words stand in 1 more order.', about: 'The order in the registry', about_n: 'Entries under this order', others: 'Other orders that name it',
    more: 'Show {n} more', all: 'All entries in Orders', why: 'The reason printed in {no}', detail: 'Give the details in Check', mean: 'Did you mean', caption: 'Entries that answer the question',
    safety: 'Do not stop or change a medicine on your own. Show this to your doctor or pharmacist.',
    failed: 'The orders did not load.', again: 'Try again',
    by: 'By message', none_yet: 'No phone number is connected yet. This is the reply a phone would get.', message: 'Your message', mph: 'Name and strength', send: 'Send', samples: 'Messages to try',
    you: 'Sent', reply: 'Reply', count: '{n} letters, {p} SMS',
  },
  hi: {
    h1: 'आदेशों से पूछें', upto: '{n} आदेश पढ़े, {date} तक', question: 'आपका सवाल', ph: 'दवा, तारीख़, या रोक का कारण', go: 'पूछें', speak: 'बोलें', stop: 'रोकें',
    tries: 'ये सवाल पूछकर देखें', empty: 'सवाल लिखें।', wait: 'आदेश आ रहे हैं',
    listening: 'सुन रहे हैं। ब्राउज़र आवाज़ अपनी सेवा को भेज सकता है।', heard: 'शब्द देख लें, फिर “पूछें” दबाएँ।',
    no_speech: 'कुछ सुनाई नहीं दिया।', no_net: 'यहाँ बोलकर लिखने के लिए नेटवर्क चाहिए। कृपया लिखें।', no_mic: 'इस पन्ने के लिए माइक बंद है। कृपया लिखें।',
    from: 'आदेशों से', quoted: '{no} से उद्धृत', word: 'शब्द का मतलब', no_answer: 'आदेशों में जवाब नहीं है', person: 'डॉक्टर या फ़ार्मासिस्ट से पूछें', used: 'एक आदेश में यह शब्द',
    order: 'आदेश', drug: 'दवा, जैसी छपी है', status: 'आज', change: 'क्या हुआ', since: '{date} से', page: 'पन्ना {n}', pdf: 'गज़ट PDF', draft: 'मसौदा',
    also: 'यही शब्द {n} और आदेशों में हैं।', also1: 'यही शब्द एक और आदेश में हैं।', about: 'रजिस्टर में यह आदेश', about_n: 'इस आदेश की प्रविष्टियाँ', others: 'इसी दवा पर और आदेश',
    more: '{n} और दिखाएँ', all: 'सभी प्रविष्टियाँ “आदेश” में', why: '{no} में छपा कारण', detail: 'जाँच में बाक़ी जानकारी दें', mean: 'क्या यह नाम है', caption: 'सवाल से मेल खाती प्रविष्टियाँ',
    safety: 'कोई दवा अपने आप बंद न करें और न बदलें। यह अपने डॉक्टर या फ़ार्मासिस्ट को दिखाएँ।',
    failed: 'आदेश लोड नहीं हुए।', again: 'फिर कोशिश करें',
    by: 'मैसेज से', none_yet: 'अभी कोई फ़ोन नंबर जुड़ा नहीं है। फ़ोन पर यही जवाब आएगा।', message: 'आपका मैसेज', mph: 'नाम और मात्रा', send: 'भेजें', samples: 'ये मैसेज भेजकर देखें',
    you: 'भेजा', reply: 'जवाब', count: '{n} अक्षर, {p} SMS',
  },
};
export const QUESTIONS = {
  en: ['Is nimesulide 200 mg tablet banned?', 'What is stopped for animals?', 'What changed since January 2026?', 'Why was nimesulide above 100 mg banned?', 'What does “stayed” mean?'],
  hi: ['क्या निमेसुलाइड 200 mg की गोली बंद है?', 'पशुओं के लिए क्या बंद है?', 'जनवरी 2026 से क्या बदला?', 'निमेसुलाइड 100 mg से ऊपर क्यों बंद हुई?', 'स्थगित का मतलब क्या है?'],
};
export const MESSAGES = {
  en: ['nimesulide 200 mg tablet', 'GLIMEPIRIDE 2 PIOGLITAZONE 15 METFORMIN 850', 'nimesulide syrup', 'S.O. 6091', 'HELP'],
  hi: ['निमेसुलाइड 200 mg गोली', 'GLIMEPIRIDE 2 PIOGLITAZONE 15 METFORMIN 850', 'निमेसुलाइड सिरप', 'S.O. 6091', 'मदद'],
};
