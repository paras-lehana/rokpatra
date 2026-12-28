// Words for the poster room. SCREEN is for the page around the sheet, PAPER for the sheet itself. The ten draft languages of the phone app
// lend a line to the paper where app/strings-drafts.js already has one (FROM_APP); every other line stays in English there.
export const SCREEN = {
  en: { h1: 'Poster for the shop wall', what: 'What goes on it', latest: 'Newest orders', animals: 'For animals', children: 'For children', watch: 'My watch list', most: 'Orders on it', paper: 'Language on paper',
    print: 'Print', loading: 'Loading the orders.', fail: 'The orders could not be loaded. Check the connection and try again.', retry: 'Try again', sheet: 'The sheet as it prints',
    draft: 'Machine draft', draftNote: 'No speaker of this language has checked the lines. Lines without a draft are in English.', fits: 'At a readable size, {n} orders fit on one sheet.',
    noneFor: 'No order in force found up to {date}, in the orders we have read: {names}', empty: 'No order in force names a medicine on this list, in the orders we have read, up to {date}.', title: 'RokPatra poster, data up to {date}' },
  hi: { h1: 'दुकान की दीवार के लिए पोस्टर', what: 'इसमें क्या रहे', latest: 'सबसे नए आदेश', animals: 'पशुओं के लिए', children: 'बच्चों के लिए', watch: 'मेरी निगरानी सूची', most: 'कितने आदेश', paper: 'काग़ज़ पर भाषा',
    print: 'छापें', loading: 'आदेश लोड हो रहे हैं।', fail: 'आदेश लोड नहीं हो सके। कनेक्शन देखकर फिर कोशिश करें।', retry: 'फिर कोशिश करें', sheet: 'पन्ना, जैसा छपेगा',
    draft: 'मशीनी मसौदा', draftNote: 'यह भाषा जानने वाले किसी व्यक्ति ने ये पंक्तियाँ नहीं जाँची हैं। जिन पंक्तियों का मसौदा नहीं है, वे अंग्रेज़ी में हैं।', fits: 'पढ़ने लायक आकार में एक पन्ने पर {n} आदेश आते हैं।',
    noneFor: '{date} तक हमारे पढ़े आदेशों में इन पर कोई लागू आदेश नहीं मिला: {names}', empty: '{date} तक हमारे पढ़े आदेशों में इस सूची की किसी दवा पर लागू आदेश नहीं मिला।', title: 'RokPatra पोस्टर, डेटा {date} तक' },
};
export const PAPER = {
  en: { head: 'Check before you sell', latest: 'Newest drug orders in force', animals: 'Orders on medicines for animals', children: 'Orders on medicines for children', watch: 'Orders on the medicines we watch', upto: 'Up to {date}',
    stop: 'Do not sell. Keep aside and return to the stockist.', stopAge: 'Do not sell for children below {n} years.', stopLimit: 'What the order covers: {cond}',
    hold: 'Sale is suspended. Keep aside and ask the drug inspector.', cond: 'Condition: {cond}', condLong: 'Sell only on the conditions printed in this order. Read the order first.',
    age: 'Children below {n}\u00a0years', child: 'Children', many: '{n} names in this order', again: 'Ban restored {date}', shows: 'This sheet shows {n} of {m} such orders.' },
  hi: { head: 'बेचने से पहले जाँचें', latest: 'दवाओं पर लागू सबसे नए आदेश', animals: 'पशुओं की दवाओं पर आदेश', children: 'बच्चों की दवाओं पर आदेश', watch: 'हमारी निगरानी सूची की दवाओं पर आदेश', upto: '{date} तक',
    stop: 'न बेचें। अलग रखें और स्टॉकिस्ट को लौटाएँ।', stopAge: '{n} साल से छोटे बच्चों के लिए न बेचें।', stopLimit: 'आदेश किस पर लागू है: {cond}',
    hold: 'बिक्री निलंबित है। अलग रखें और औषधि निरीक्षक से पूछें।', cond: 'शर्त: {cond}', condLong: 'केवल इस आदेश में छपी शर्तों पर बेचें। पहले आदेश पढ़ें।',
    age: '{n}\u00a0साल से छोटे बच्चे', child: 'बच्चे', many: 'इस आदेश में {n} नाम', again: 'रोक फिर लागू: {date}', shows: 'ऐसे {m} आदेशों में से {n} इस पन्ने पर हैं।' },
};
/** Our line -> the line of the phone app that says the same. `cond` and `stopLimit` are only labels there, so the condition is added after them. */
export const FROM_APP = { head: 'h1', latest: 'chSub', stopLimit: 'cond', upto: 'dataUpTo', animals: 'uAnimal', children: 'child', age: 'ageUnder', child: 'child', cond: 'cCond' };
