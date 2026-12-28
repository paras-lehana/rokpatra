// A reply for a phone with no app: someone sends the ingredients of a medicine as a text message and gets the order back.
// Mirrors rokpatra/messages.py, where the result is described; both must pass data/message_cases.json. No phone number is connected.
import { ACTIVE, GROUP_NAMES, madeOn, orderThen, sameStrength, unitName, withoutDosePack } from '../../app/engine.js';
import { standing } from '../orders/logic.js';
import { ADVICE, SOME_AMOUNT, SWALLOWED, ahead, and, askedAbout, askedDay, askedNumber, BANNED, besideNumber, BODY, byNumber, cap, day, did, drug, fill, formWords, forUse, head, importOnly, knownPart, language, limitWords, lookUp, notStarted, opened,
  orderDays, period, products, read, stoppedAnyway, strange, tidy } from './ask.js';

const LONGEST = 480, PARTS = 2;
// The plain phone alphabet (GSM 03.38). A letter of the second set takes two places.
const GSM = new Set('@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !"#¤%&\'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà');
const GSM_TWO = new Set('^{}\\[~]|€');

const HELP = /^[^\w\u0900-\u097F]*(?:help|start|info|menu|hi+|hello|hey|namaste|namaskar|ok|okay|thanks|thank you|madad|sahayata|मदद|सहायता|हेल्प|नमस्ते|नमस्कार|धन्यवाद)?[^\w\u0900-\u097F]*$/i;
const HINDI = /(?<![\w\u0900-\u097F])(?:hindi|हिंदी|हिन्दी)(?![\w\u0900-\u097F])/gi, ENGLISH = /(?<![\w\u0900-\u097F])(?:english|angrezi|अंग्रेजी|इंग्लिश)(?![\w\u0900-\u097F])/gi;
const EXAMPLE = 'NIMESULIDE 200 MG TABLET';
// What is missing: in English, in Hindi, and what stands for it in the message to send again.
const ASK = {
  strength: ['strength', 'मात्रा', '.. MG'],
  form: ['tablet or syrup', 'रूप', 'TABLET'],
  kind: ['the exact form', 'रूप', 'SR TABLET'],
  age: ['age', 'उम्र', '.. YEARS'],
  species: ['person or animal', 'इंसान/पशु', 'PERSON'],
  animal: ['the animal', 'पशु कौन सा', 'CATTLE'],
};
// The kinds of a form to choose from: for the message to send again, and the question in Hindi, where the message to send again seldom fits.
const KINDS = {
  'dispersible tablet': ['DISPERSIBLE OR PLAIN TABLET', 'dispersible या नहीं'], 'ear drops': ['EAR OR EYE DROPS', 'कान की या आँख की'], 'eye ointment': ['EYE OR SKIN OINTMENT', 'आँख का या त्वचा का'],
  'topical spray': ['SKIN OR NASAL SPRAY', 'त्वचा का या नाक का'], 'with enteric coated tablet': ['ENTERIC COATED TABLET', 'enteric या नहीं'], 'with enteric coated granules': ['ENTERIC COATED TABLET', 'enteric या नहीं'],
  'syrup, suspension, oral liquid': ['ORAL DROPS OR EYE DROPS', 'पीने की ड्रॉप्स या आँख की'], kit: ['KIT', 'किट या नहीं'], tablet: ['TABLET', 'गोली या नहीं'], capsule: ['CAPSULE', 'कैप्सूल या नहीं'], suspension: ['SUSPENSION', 'सस्पेंशन या नहीं'], injection: ['INJECTION', 'इंजेक्शन या नहीं'],
};
const OTHER_KIND = ['SR TABLET', 'SR या नहीं'];
const STATUS = {
  prohibited: ['PROHIBITED', 'प्रतिबंधित'],
  suspended: ['SUSPENDED', 'निलंबित'],
  restricted: ['RESTRICTED', 'शर्त लागू'],
  allowed_again: ['ORDER LIFTED', 'रोक हटी'],
  stayed: ['ORDER ON HOLD', 'आदेश स्थगित'],
  unknown: ['NOT SETTLED', 'तय नहीं'],
};
const TAILS = [[' Show your doctor or pharmacist. Orders read up to {until}.', ' डॉक्टर या फ़ार्मासिस्ट को दिखाएँ। {until} तक के आदेश।'],
  [' Show your doctor or pharmacist. Read up to {until}.', ' डॉक्टर/फ़ार्मासिस्ट को दिखाएँ। आदेश {until} तक।']];
const SHORT_TAIL = [[' Read up to {until}.', ' आदेश {until} तक।']];
const LAST_TAIL = [[' Show your doctor. Read up to {until}.', ' डॉक्टर को दिखाएँ। आदेश {until} तक।']];              // only when nothing fits with the others
const SAY = {
  on_day: ['On {day}, ', '{day} को '],
  now: ['Today: ', 'आज: '],
  stopped: ['{drug}: {status} by {no} of {date}.{text}', '{drug}: {status}, {no}, {date}।{text}'],
  allowed_again: ['{drug}: ORDER LIFTED. {no} of {date} was withdrawn or set aside on {since}. This does not clear the medicine.{text}{after}',
    '{drug}: रोक हटी, {since}। {no}, {date}।{text}{after} पर हरी झंडी नहीं।'],
  stayed: ['{drug}: ORDER ON HOLD. {no} of {date} stopped it, and a court has put that order on hold.{text}{after}',
    '{drug}: {no}, {date} की रोक अदालत ने स्थगित की है।{text}{after}'],
  unknown: ['{drug}: NOT SETTLED. {no} of {date} is an order against it. Where it stands is not clear.{text}{after}',
    '{drug}: {no}, {date} का आदेश, स्थिति तय नहीं।{text}{after}'],
  left_out: ['{drug}: NOT SETTLED. {no} of {date} leaves it out by its own words.{text}{after}', '{drug}: स्थिति तय नहीं। {no}, {date} के शब्द इसे बाहर रखते हैं।{text}{after}'],
  sale: [' On that day only its making was stopped; its sale was stopped from {day}.', ' तब सिर्फ़ बनाना बंद था; बिक्री {day} से बंद।'],
  import: [' Import only.', ' सिर्फ़ आयात।'],
  conditions: [' Read the conditions in the order.', ' शर्तें भी हैं।'],
  misses: {
    strength: [' The strength you sent is not in its conditions.', ' यह मात्रा शर्त से बाहर।'],
    form: [' The form you sent is not in its conditions.', ' यह रूप शर्त से बाहर।'],
    age: [' Its conditions name adults only.', ' शर्त: सिर्फ़ वयस्क।'],
  },
  below: [' The label must warn: not for children below {age}.', ' लेबल: {age} साल से छोटे को नहीं।'],
  depends: ['{drug}: {no} of {date} may cover it.{after}{text}', '{drug}: {no}, {date} लागू हो सकता है।{after}{text}'],
  depends_short: ['{drug}: {no} of {date} may cover it.{after}{text}', '{drug}: {no}, {date} शायद लागू।{after}{text}'],
  again: [' Send again with {ask}: {example}.', ' ऐसे भेजें: {example}।'],
  also: [' Send also {ask}.', ' लिखें: {ask}।'],
  outside: ['{drug}: orders name it, such as {no} of {date}, but not for what you sent.{after} This does not clear the medicine.',
    '{drug}: {no}, {date} में आपकी बात नहीं है।{after} यह हरी झंडी नहीं।'],
  outside_later: ['{drug}: orders name it, but not for what you sent.{after} This does not clear the medicine.', '{drug}: आदेश हैं, इस पर नहीं।{after} हरी झंडी नहीं।'],
  similar: ['{drug}: no exact match. Almost the same product is {status} by {no} of {date}: {text}.{after}',
    '{drug}: यही नहीं, पर लगभग ऐसी दवा {status}: {no}, {date}।{after}'],
  import_only: ['{drug}: {no} of {date} stops import only: {text}. A pharmacist has to decide if yours is covered.{after}',
    '{drug}: {no}, {date} सिर्फ़ आयात पर रोक लगाता है।{after}'],
  person: ['{drug}: {no} of {date} covers a whole class of medicines. A pharmacist has to decide if this one belongs to it.{text}{after}',
    '{drug}: {no}, {date} दवाओं के पूरे वर्ग पर है।{text}{after}'],
  use: ['{drug}: {no} of {date} covers some uses only. A pharmacist has to decide if it covers yours.{after}', '{drug}: {no}, {date} कुछ ही इस्तेमाल पर है।{after}'],
  one_form: ['{drug}: {no} of {date} covers one kind of form only: {form}. A pharmacist has to decide if yours is of that kind.{after}', '{drug}: {no}, {date} एक ही रूप पर है: {form}।{after}'],
  one_test: ['{drug}: {no} of {date} covers one kind of this test only. A pharmacist has to decide if yours is of that kind.{after}', '{drug}: {no}, {date} एक ही क़िस्म के टेस्ट पर है।{after}'],
  group: ['{drug}: the name of a group, not of a medicine.{text} Send every name printed on the pack, like: {example}.', '{drug}: वर्ग का नाम है, दवा का नहीं।{text} पैक पर छपे सभी नाम भेजें।'],
  whole: [' Orders cover whole groups, such as {no} of {date}.', ' वर्गों पर भी आदेश हैं, जैसे {no}, {date}।'],
  came_later: [' {no} of {date} came later and may cover it.', ' बाद में {no}, {date}।'],
  starts_later: [' {no} of {date} may cover it, but only from {starts}.', ' {no}, {date}, पर {starts} से लागू।'],
  not_then: ['{drug}: no order in force on that day found.{after}{text}',
    '{drug}: उस दिन लागू आदेश नहीं मिला।{after}{text}'],
  on_day_not_then: ['{drug}: no order in force found.{after}{text}',      // the day itself was already said
    '{drug}: लागू आदेश नहीं मिला।{after}{text}'],
  not_found: ['{drug}: not found in the orders we have read. This does not clear the medicine.{text}',
    '{drug}: हमारे पढ़े आदेशों में नहीं मिला। यह हरी झंडी नहीं है।{text}'],
  part: [' Stopped combinations contain it: send every ingredient on the pack.', ' सभी घटक भेजें।'],
  offer: ['We do not know the name {drug}. Did you mean {offer}? Send the right name with the strength.',
    '{drug} नाम नहीं मिला। क्या यह {offer} है? सही नाम और मात्रा भेजें।'],
  unread: ['We do not know the name {drug}. Send the ingredients printed on the pack, not the brand name, like: {example}.',
    '{drug} नाम नहीं मिला। ब्रांड नहीं, घटक लिखें, जैसे: {example}।'],
  unread_stopped: ['We do not know the name {drug}. Without it: {text}: {status} by {no} of {date}.', '{drug} नाम नहीं मिला। बाकी {text}: {status}, {no}, {date}।'],
  several: ['You sent {n} products. Send them one at a time, like: {example}. If it is one product, join its ingredients with +.', 'आपने {n} दवाएँ भेजीं। एक-एक करके भेजें। अगर एक ही दवा है, तो घटक + से जोड़ें।'],
  one_of: ['You sent {n} products. At least {stopped} of them stopped: ', '{n} में से कम से कम {stopped} पर रोक: '],
  order: ['{no} of {date}: {text}. {status} since {since}.', '{no}, {date}: {text}। {status}, {since} से।'],
  order_same: ['{no}, {status} since {date}: {text}.', '{no}, {date} से {status}: {text}।'],                      // the same day said once, for a long name
  new: ['New order {no}', 'अब {no}'],
  not_yet: ['{no} of {date} had not been made on that day.{text}', 'उस दिन तक {no}, {date} नहीं आया था।{text}'],
  not_started: ['{no} of {date} had not started on that day.{text}', 'उस दिन तक {no}, {date} लागू नहीं हुआ था।{text}'],
  before: [' Before it: {no} of {date}, {text}. {status} since {since}.', ' पहले {no}, {date}: {status}।'],
  many: ['{no} of {date} covers {n} entries. Send the name of the medicine.', '{no}, {date} में {n} प्रविष्टियाँ हैं। दवा का नाम भेजें।'],
  twice: ['{no} was used on {days}. Send the year too, like: {example}.', '{no}: {days}। साल भी लिखें, जैसे: {example}।'],
  more_orders: [' Send each order on its own.', ' हर आदेश अलग भेजें।'],
  no_number: ['{no} is not among the orders we have read.', '{no} हमारे पढ़े आदेशों में नहीं है।'],
  help: ['RokPatra tells you if a government order stops a medicine. Send the ingredients printed on the pack, one medicine at a time, like: {example}. For Hindi, send HINDI.',
    'RokPatra: पैक पर छपे घटक भेजें, एक बार में एक दवा, जैसे: {example}। For English, send ENGLISH.'],
  advice: ['Please ask your doctor or pharmacist about dose, side effects or another medicine. We only read the orders. To check a medicine, send: {example}.',
    'खुराक, साइड इफ़ेक्ट या दूसरी दवा के बारे में डॉक्टर या फ़ार्मासिस्ट से पूछें। हम सिर्फ़ आदेश पढ़ते हैं।'],
  urgent: ['If someone has swallowed too much or the wrong medicine, go to a hospital or call a doctor now. We only read the orders.', 'गलत या ज़्यादा दवा निगल ली हो तो अभी अस्पताल जाएँ या डॉक्टर को बुलाएँ। हम सिर्फ़ आदेश पढ़ते हैं।'],
  odd_day: ['We cannot read {day} as a day. Write it like 15 June 2020, with the year.', '{day}: यह तारीख़ समझ नहीं आई। साल के साथ ऐसे लिखें: 15 जून 2020।'],
  future: ['{day} is still to come, so no order can be checked for it. Ask for today or for a day that has passed.',
    '{day} अभी आया नहीं है, इसलिए उस दिन का जवाब नहीं दे सकते। आज का या किसी बीते दिन का सवाल भेजें।'],
  long: ['That message is too long. Send one medicine at a time, like: {example}.',
    'संदेश बहुत लंबा है। एक बार में एक दवा भेजें, जैसे: {example}।'],
};

/** [letters, parts] of a text message. */
export function measure(text) {
  const letters = [...text], isPlain = letters.every(c => GSM.has(c) || GSM_TWO.has(c));
  const count = isPlain ? letters.length + letters.filter(c => GSM_TWO.has(c)).length : text.length, [one, more] = isPlain ? [160, 153] : [70, 67];
  return [count, count <= one ? 1 : Math.ceil(count / more)];
}
/** The orders print long dashes and curved quotes; the plain phone alphabet has neither. */
const plain = text => text.replace(/[–—−]/g, '-').replace(/[’‘]/g, "'").replace(/[“”]/g, '"').replace(/[µμ]/g, 'u').replaceAll('×', 'x');
/** Whole words of a text, with three dots when some are left out. */
function cut(text, most) {
  if (text.length <= most) return text;
  return (text.slice(0, most - 2).replace(/\S*$/, '').replace(/[\s,;:+(]+$/, '') || text.slice(0, most - 3)) + '...';
}
/** The medicine, longest wording first. */
function wordings(ingredients, lang) {
  const names = ingredients.map(i => cap(i.name)), more = ` + ${names.length - 1} ${lang === 'hi' ? 'और' : 'more'}`;
  return [drug(ingredients, lang), names.join(' + '), ...(names.length > 1 ? [names[0] + more, cut(names[0], 12) + more, cut(names[0], 9) + more] : [cut(names[0], 24), cut(names[0], 16)])].map(plain);
}
/** Unknown words that are fit to send back: letters only, and short. */
const echo = names => names.map(n => /^[A-Za-z][0-9]{1,2}$/.test(n) ? n : n.replace(/[^A-Za-z\u0900-\u0D7F -]/g, '').slice(0, 20).replace(/^[ -]+|[ -]+$/g, '')).filter(Boolean).slice(0, 3).join(', ');
/** The message to send next time, with a gap or a sample for what is missing. A day that was asked for stays in it. */
function again(ingredients, want, form, kind, then, printed) {
  const names = ingredients.map(i => {            // asked for again, in the order's unit: two amounts for one name, or one in a unit that cannot be compared
    const rule = printed.get(i.name);
    if (!want.includes('strength') || (i.strength && !Array.isArray(i.strength) && (!rule || sameStrength(rule, i.strength) !== null))) return drug([i]).toUpperCase();
    return `${cap(i.name)} .. ${rule ? unitName(rule.unit) : 'mg'}`.toUpperCase();
  }).join(' + ');
  return [plain(names), ...(form && !want.includes('kind') ? [form.toUpperCase()] : []), ...want.filter(k => k !== 'strength').map(k => k === 'kind' ? kind : ASK[k][2]), ...(then ? [day(then).toUpperCase()] : [])].join(' ');
}
const has = (rx, text) => text.search(rx) >= 0;

/** Who the medicine is for, when the message says so. */
function whom({ age, ages, species, child }) {
  const low = age ?? ages?.[0] ?? null;
  return species === 'animal' ? ', पशु' : low !== null && low >= 18 ? ', वयस्क' : child || age !== null ? ', बच्चा' : '';
}

export function reply(text, registry, lang = null, on = null) {
  let line = tidy(String(text ?? '').trim().replace(/\s*[\r\n]+\s*/g, ' ¶ '));      // a new line may stand between two products
  lang = has(HINDI, line) ? 'hi' : has(ENGLISH, line) ? 'en' : lang ?? language(line);
  line = line.replace(HINDI, ' ').replace(ENGLISH, ' ').trim();
  const flat = line.replaceAll(' ¶ ', ' '), hi = lang === 'hi' ? 1 : 0, date = iso => hi ? iso.split('-').map(Number).reverse().join('.') : day(iso);
  let lead = '', after = '', beside = '', dated = '';
  /** The fullest wording that fits in two parts. */
  const send = (key, result, { tail = [TAILS, LAST_TAIL], drugs = [''], texts = [''], example = EXAMPLE, ...values } = {}) => {
    let out = '';
    for (const number of new Set([beside, ''])) for (const more of new Set([after, ''])) for (const ends of tail || [[['', '']]]) for (const k of [key].flat()) for (const words of texts) for (const name of drugs) for (const end of ends) {      // the next key only when no text fits under the one before it
      out = lead + plain(fill(SAY[k], lang, { example, text: words, drug: name, after: more, ...values })) + number + fill(end, lang, { until: date(registry.covers_until) });
      if (measure(out)[1] <= PARTS) return { text: out, parts: measure(out)[1], result, lang };
    }
    return { text: out, parts: measure(out)[1], result, lang };
  };

  if ([...flat].length > LONGEST) return send('long', 'TOO_LONG', { tail: false });
  if (HELP.test(flat)) return send('help', 'HELP', { tail: false });
  if (SWALLOWED.test(flat)) return send('urgent', 'ADVICE', { tail: false });
  let odd, given, when, bare;                                             // given: the order number in the message
  [line, odd, given] = opened(line, registry);
  [when, bare] = period(line, on ?? registry.built_on);
  const start = ahead(when, registry);
  let parts = given ? [] : products(bare, registry);
  line = line.replaceAll('¶', ' ');
  bare = bare.replaceAll('¶', ' ');
  let found = read(bare, registry);
  if (start && (found.names.length || found.form || SOME_AMOUNT.test(bare)) && !when.asked) {      // "05-2027" beside a product is a day on its pack
    when = null;
    dated = SAY.now[hi];
  }
  const then = askedDay(when, registry);
  on = then ?? on;                                                        // "1 May 2016" in the message: the answer is for that day and says so
  if (ADVICE.test(withoutDosePack(line)) || (BODY.test(line) && !(BANNED.test(line) && found.names.length))) {
    if (given || !stoppedAnyway(bare, registry, on)) return send('advice', 'ADVICE', { tail: false });
    if (!forUse(bare)) { found = read(askedAbout(bare), registry); parts = []; }      // an order stops this very product: that comes first
  }
  if (odd) return send('odd_day', 'BAD_DATE', { tail: false, day: odd });      // never dropped without a word: the answer would be for today
  if (start && when) return send('future', 'BAD_DATE', { tail: false, day: start.endsWith('-01-01') && when.to === `${start.slice(0, 4)}-12-31` ? start.slice(0, 4) : day(start, lang) });
  if (then) dated = SAY.on_day[hi].replace('{day}', date(then));
  else if (when && !when.to && !on) dated = SAY.now[hi];                  // "last month" is no single day: the answer is for today and says so
  if (parts.length) {                                                     // each product alone: joined, they would be another product
    const all = parts.map(s => read(s, registry)), stopped = all.filter(x => { const b = lookUp(x, strange(x), registry, on); return b.result === 'MATCH' && ACTIVE.slice(0, 2).includes(b.status); });
    if (!stopped.length) return send('several', 'NEED_MORE', { tail: false, n: all.length });
    [found] = stopped;
    lead = `${fill(SAY.one_of, lang, { n: all.length, stopped: stopped.length })} `;
  }
  const oddWords = strange(found), number = given ? byNumber(given, found, registry, on) : null;
  let a = number;
  if (a && given.more) beside = SAY.more_orders[hi];
  if (!a) {
    if (!found.names.length && !(oddWords.length && oddWords.length <= 4)) return send('help', 'HELP', { tail: false });
    a = lookUp(found, oddWords, registry, on);                            // a word we do not know is said back, never dropped
    if (given) beside = besideNumber(given, a, registry, lang);
  }
  const { result, matches } = a;

  const groups = a.ingredients.filter(i => GROUP_NAMES.has(i.name)).map(i => cap(i.name));
  if (groups.length) {                                                    // "antihistamine" is the name of a group
    const [no, made] = matches.length ? orderThen(registry.entries.find(e => e.id === matches[0].id), on) : [];
    return send('group', result, { tail: false, drugs: [groups.join(', '), groups[0]], texts: [...no ? [fill(SAY.whole, lang, { no, date: date(made) })] : [], ''] });
  }
  if (a.ask.includes('name')) {
    const names = echo(a.unknown_names), drugs = [names, cut(names, 20)], offered = [...new Set(Object.values(a.suggestions).flat().map(cap))].slice(0, 2);
    if (!names) return send('help', 'HELP', { tail: false });
    const known = knownPart(found, registry, on);
    if (known) {                                                          // the word we do not know must never hide a ban
      const [top] = known.matches, [no, made] = orderThen(registry.entries.find(e => e.id === top.id), on);
      return send('unread_stopped', result, { drugs: [names, cut(names, 20), cut(names, 10)], texts: wordings(known.ingredients, lang).slice(hi && known.ingredients.length > 1 ? 1 : 0).map(w => dated + w), status: STATUS[top.status][hi], no, date: date(made) });
    }
    if (offered.length) return send('offer', result, { tail: false, drugs, offer: offered.join(hi ? ' या ' : ' or ') });
    return send('unread', result, { tail: false, drugs });
  }

  lead += dated;
  if (number) {
    if (!matches.length) return send('no_number', result, { no: askedNumber(a.message, lang) });
    const [m] = matches, no = m.via?.no ?? head(m.id)[0], days = orderDays(matches);
    if (days.length > 1) return send('twice', result, { tail: false, no, days: and(days.map(date), lang), example: `${no.split('(')[0]} ${days.at(-1).slice(0, 4)}` });
    const waits = notStarted(a), [old, made] = matches.length === 1 && m.status ? orderThen(registry.entries.find(e => e.id === m.id), on) : [];      // an older order may have stood on that day
    const before = old ? [120, 60, 24].map(n => fill(SAY.before, lang, { no: old, date: date(made), text: cut(m.text.replace(/\.+$/, ''), n) + limitWords(m, lang), status: STATUS[m.status][hi], since: date(m.since) })) : [''];
    if (a.message.includes(' had not been made yet on ')) return send('not_yet', result, { no, date: date(days[0]), texts: before });
    if (waits) return send('not_started', result, { no: waits[0], date: date(waits[1]), texts: before });
    if (matches.length > 1) return send('many', result, { no, date: date(days[0]), n: matches.length });
    let texts = [200, 120, 60, 24].map(n => cut(m.text.replace(/\.+$/, ''), n) + limitWords(m, lang));          // what the name leaves out is never cut
    if (m.via) {                                                          // what happened since: all of it, or the last step, or only where it stands
      const steps = m.later.filter(s => !s.what.startsWith('Not settled')).map(s => [s.what, did(s.what, lang), date(s.date)]).filter(s => s[1]).map(([what, words, d]) => [what, `${d}: ${words}`]);
      const [fresh, day0] = m.id.split('|'), all = some => some.map(s => s[1]).join('; ');
      const more = [all(steps), all(steps.filter(s => !s[0].startsWith('Noted'))), all(steps.slice(-1)), day0 > madeOn(m.via) && day0 <= (on ?? day0) ? fill(SAY.new, lang, { no: fresh }) : ''].filter(Boolean);
      texts = [...texts.slice(2).flatMap(t => more.map(words => `${t}${hi ? '।' : '.'} ${words}`)), ...texts.slice(2)];
    }
    const keys = m.since === days[0] ? ['order', 'order_same'] : ['order'], alone = limitWords(m, lang).slice(2), facts = { no, date: date(days[0]), status: STATUS[m.status][hi], since: date(m.since) };
    const full = send(keys, result, { texts, ...facts });
    return full.parts <= PARTS || !alone ? full : send(keys, result, { texts: [alone], ...facts });      // when even the shortest name does not fit: "for children below 4 years"
  }

  const drugs = wordings(a.ingredients, lang);
  const later = a.came_later;                                             // the date of an order is the day it was made; the day it starts is said apart
  if (later) after = fill(SAY[later.starts ? 'starts_later' : 'came_later'], lang, { no: later.no, date: date(later.date), starts: date(later.starts ?? later.date) });
  const notThen = then ? 'on_day_not_then' : 'not_then';
  if (result === 'NOT_FOUND') return send(later ? notThen : 'not_found', result, { drugs, texts: a.mentions ? [fill(SAY.part, lang), ''] : [''] });
  const [top] = result === 'SIMILAR' ? a.similar : matches, entry = registry.entries.find(e => e.id === top.id), order = standing(entry, on), where = { drugs, no: order.no, date: date(order.date) };
  if (result === 'SIMILAR') {
    const words = top.text.replace(/\.+$/, '');
    return send('similar', result, { texts: [120, 60, 30].map(n => cut(words, n)), status: STATUS[top.status][hi], ...where });
  }
  if (top.applies === 'class' && top.decide === 'group' && top.import_only) return send('import_only', result, { texts: [120, 60, 30].map(n => cut(top.text.replace(/\.+$/, ''), n)), ...where });
  if (top.applies === 'class') return send({ use: 'use', form: 'one_form', kind: 'one_test' }[top.decide] ?? 'person', result, { texts: [top.import_only ? fill(SAY.import, lang) : ''], form: formWords(top.form ?? '', lang), ...where });
  if (result === 'CONDITIONAL') {
    if (hi && later && !a.ask.length) {                                   // the strength and the patient make the sentence true, so they come before the words about the doctor
      const full = send('outside_later', result, { ...where, tail: [SHORT_TAIL], drugs: [drugs[0] + whom(found), drugs[0]] });
      if (full.parts <= PARTS && full.text.includes(after)) return full;
    }
    if (!a.ask.length) return send(later ? ['outside', 'outside_later'] : 'outside', result, where);      // the order that came later is worth more than the one that does not fit
    const which = a.questions.join(' ').includes('gives food'), named = matches.find(m => m.ask.includes('form') && m.form)?.form, [sample, exact] = KINDS[named] ?? OTHER_KIND;
    const want = a.ask.filter(k => k !== 'species' || !a.ask.includes('age')).map(k => k === 'form' && (found.form || named === 'kit') ? 'kind' : k === 'species' && which ? 'animal' : k);     // an age says that it is for a person
    const open = matches.filter(m => m.ask.includes('form') && m.form), forms = [...new Set(open.map(m => formWords(m.form, lang)))].join(', ');
    const oddForm = want.includes('form') && open.length && !open.some(m => /tablet|capsule|oral|syrup|release|enteric|kit/.test(m.form));      // a soap, a suspension, an injection
    const wordsOf = oddForm ? { ...ASK, form: [`the form on the pack (named in orders: ${forms})`, `रूप (आदेश में: ${forms})`] } : ASK;
    const asks = some => hi ? some.map(k => k === 'kind' ? exact : wordsOf[k][1]).join(', ') : and(some.map(k => wordsOf[k][0]), lang);
    const first = matches.find(m => m.ask.includes('strength'))?.id, printed = new Map((registry.entries.find(e => e.id === first)?.ingredients ?? []).map(i => [i.name, [i.strength].flat()[0]]));
    const texts = [...oddForm ? [] : [fill(SAY.again, lang, { ask: asks(want), example: again(a.ingredients, want, found.form, sample, then, printed) })], ...[want, want.slice(0, 2), want.slice(0, 1)].map(some => fill(SAY.also, lang, { ask: asks(some) })), ...oddForm ? [fill(SAY.also, lang, { ask: hi ? ASK.form[1] : 'the form on the pack' })] : []];
    return send(['depends', 'depends_short'], result, { texts, ...where });      // what does not fit is asked after the next message
  }
  const key = top.status ?? 'unknown';
  let texts = [''];
  if (key === 'prohibited' && importOnly(entry)) texts = [fill(SAY.import, lang)];
  else if (top.condition_text) {
    texts = [fill(SAY.conditions, lang)];
    if (key === 'restricted' && top.age_below) texts.unshift(fill(SAY.below, lang, { age: top.age_below }));
    if (!hi) texts.unshift(` ${top.condition_text.replace(/(?<![.!?"])$/, '.')}`);
    if (top.misses.length) {                                              // said before the conditions themselves, so that it is never cut
      const missed = top.misses.map(k => SAY.misses[k][hi]).join('').replace(' शर्त से बाहर। यह रूप', ' और रूप');      // both: said in one sentence
      texts = [...texts.map(t => missed + t), missed, SAY.misses[top.misses[0]][hi]];
    }
    if (['allowed_again', 'unknown'].includes(key)) texts.push('');
  } else if (top.sale_from) texts = [fill(SAY.sale, lang, { day: date(top.sale_from) })];
  return send(top.left_out ? 'left_out' : Object.hasOwn(SAY, key) ? key : 'stopped', result, { texts, status: STATUS[key][hi], since: date(top.since), ...where });
}
