// A reply for a phone with no app: someone sends the ingredients of a medicine as a text message and gets the order back.
// Mirrors rokpatra/messages.py, where the result is described; both must pass data/message_cases.json. No phone number is connected.
import { check, parseQuery } from '../../app/engine.js';
import { standing } from '../orders/logic.js';
import { ADVICE, and, BANNED, BODY, cap, day, doubtful, drug, fill, head, ORDINARY, importOnly, language, lookUp, orderDays, read, tidy } from './ask.js';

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
  age: ['age', 'उम्र', '40 YEARS'],
  species: ['person or animal', 'इंसान/पशु', 'PERSON'],
};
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
const SAY = {
  stopped: ['{drug}: {status} by {no} of {date}.{text}', '{drug}: {status}, {no}, {date}।{text}'],
  allowed_again: ['{drug}: ORDER LIFTED. {no} of {date} was withdrawn or set aside on {since}. This does not clear the medicine.{text}',
    '{drug}: रोक हटी, {since}। {no}, {date}।{text} पर हरी झंडी नहीं।'],
  stayed: ['{drug}: ORDER ON HOLD. {no} of {date} stopped it, and a court has put that order on hold.{text}',
    '{drug}: {no}, {date} की रोक अदालत ने स्थगित की है।{text}'],
  unknown: ['{drug}: NOT SETTLED. {no} of {date} is an order against it. Where it stands today is not clear.{text}',
    '{drug}: {no}, {date} का आदेश, स्थिति तय नहीं।{text}'],
  import: [' Import only.', ' सिर्फ़ आयात।'],
  conditions: [' Read the conditions in the order.', ' शर्तें भी हैं।'],
  below: [' Not for children below {age}, says the order.', ' आदेश: {age} साल से छोटे बच्चों को नहीं।'],
  depends: ['{drug}: {no} of {date} may cover it.{text}', '{drug}: {no}, {date} लागू हो सकता है।{text}'],
  again: [' Send again with {ask}: {example}.', ' ऐसे भेजें: {example}।'],
  also: [' Send also {ask}.', ' लिखें: {ask}।'],
  outside: ['{drug}: orders name it, such as {no} of {date}, but not for what you sent. This does not clear the medicine.',
    '{drug}: {no}, {date} इस पर लागू नहीं, पर हरी झंडी भी नहीं।'],
  similar: ['{drug}: no exact match. Almost the same product is {status} by {no} of {date}: {text}.',
    '{drug}: यही नहीं, पर लगभग ऐसी दवा {status}: {no}, {date}।'],
  person: ['{drug}: {no} of {date} covers a whole class of medicines. A pharmacist has to decide if this one belongs to it.',
    '{drug}: {no}, {date} दवाओं के पूरे वर्ग पर है।'],
  not_found: ['{drug}: not found in the orders we have read. This does not clear the medicine.{text}',
    '{drug}: हमारे पढ़े आदेशों में नहीं मिला। यह हरी झंडी नहीं है।{text}'],
  part: [' Stopped combinations contain it: send every ingredient on the pack.', ' सभी घटक भेजें।'],
  offer: ['We do not know the name {drug}. Did you mean {offer}? Send the right name with the strength.',
    '{drug} नाम नहीं मिला। क्या यह {offer} है? सही नाम और मात्रा भेजें।'],
  unread: ['We do not know the name {drug}. Send the ingredients printed on the pack, not the brand name, like: {example}.',
    '{drug} नाम नहीं मिला। ब्रांड नहीं, घटक लिखें, जैसे: {example}।'],
  order: ['{no} of {date}: {text}. {status} since {since}.', '{no}, {date}: {text}। {status}, {since} से।'],
  many: ['{no} of {date} covers {n} entries. Send the name of the medicine.', '{no}, {date} में {n} प्रविष्टियाँ हैं। दवा का नाम भेजें।'],
  twice: ['{no} was used on {days}. Send the year too, like: {example}.', '{no}: {days}। साल भी लिखें, जैसे: {example}।'],
  no_number: ['{no} is not among the orders we have read.', '{no} हमारे पढ़े आदेशों में नहीं है।'],
  help: ['RokPatra tells you if a government order stops a medicine. Send the ingredients printed on the pack, one medicine at a time, like: {example}. For Hindi, send HINDI.',
    'RokPatra: पैक पर छपे घटक भेजें, एक बार में एक दवा, जैसे: {example}। For English, send ENGLISH.'],
  advice: ['Please ask your doctor or pharmacist about dose, side effects or another medicine. We only read the orders. To check a medicine, send: {example}.',
    'खुराक, साइड इफ़ेक्ट या दूसरी दवा के बारे में डॉक्टर या फ़ार्मासिस्ट से पूछें। हम सिर्फ़ आदेश पढ़ते हैं।'],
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
  return [drug(ingredients, lang), names.join(' + '), ...(names.length > 1 ? [names[0] + more, cut(names[0], 12) + more] : [cut(names[0], 24)])].map(plain);
}
/** Unknown words that are fit to send back: letters only, and short. */
const echo = names => names.map(n => n.replace(/[^A-Za-z\u0900-\u0D7F -]/g, '').slice(0, 20).replace(/^[ -]+|[ -]+$/g, '')).filter(Boolean).slice(0, 3).join(', ');
/** The message to send next time, with a gap or a sample for what is missing. */
function again(ingredients, want, form) {
  const names = ingredients.map(i => drug([i]).toUpperCase() + (want.includes('strength') && !i.strength ? ` ${ASK.strength[2]}` : '')).join(' + ');
  return [plain(names), ...(form && !want.includes('kind') ? [form.toUpperCase()] : []), ...want.filter(k => k !== 'strength').map(k => ASK[k][2])].join(' ');
}
const has = (rx, text) => text.search(rx) >= 0;

export function reply(text, registry, lang = null, on = null) {
  let line = tidy(text);
  lang = has(HINDI, line) ? 'hi' : has(ENGLISH, line) ? 'en' : lang ?? language(line);
  line = line.replace(HINDI, ' ').replace(ENGLISH, ' ').trim();
  const hi = lang === 'hi' ? 1 : 0, date = iso => hi ? iso.split('-').map(Number).reverse().join('.') : day(iso);
  /** The fullest wording that fits in two parts. */
  const send = (key, result, { tail = true, drugs = [''], texts = [''], example = EXAMPLE, ...values } = {}) => {
    let out = '';
    for (const words of texts) for (const name of drugs) for (const end of tail ? TAILS : [['', '']]) {
      out = plain(fill(SAY[key], lang, { example, text: words, drug: name, ...values })) + fill(end, lang, { until: date(registry.covers_until) });
      if (measure(out)[1] <= PARTS) return { text: out, parts: measure(out)[1], result, lang };
    }
    return { text: out, parts: measure(out)[1], result, lang };
  };

  if ([...line].length > LONGEST) return send('long', 'TOO_LONG', { tail: false });
  if (HELP.test(line)) return send('help', 'HELP', { tail: false });
  const { number } = parseQuery(line, {}), found = read(line, registry), unknown = found.unknown.filter(x => !ORDINARY.has(x));
  if (ADVICE.test(line) || (BODY.test(line) && !(BANNED.test(line) && found.names.length))) return send('advice', 'ADVICE', { tail: false });
  let a;
  if (number) a = check(line, registry, on);
  else if (found.names.length) a = lookUp(found, doubtful(found, line, registry), registry, on);
  else if (unknown.length && unknown.length <= 4) a = lookUp(found, unknown, registry, on);
  else return send('help', 'HELP', { tail: false });
  const { result, matches } = a;

  if (a.ask.includes('name')) {
    const names = echo(a.unknown_names), drugs = [names, cut(names, 20)], offered = [...new Set(Object.values(a.suggestions).flat().map(cap))].slice(0, 2);
    if (!names) return send('help', 'HELP', { tail: false });
    if (offered.length) return send('offer', result, { tail: false, drugs, offer: offered.join(hi ? ' या ' : ' or ') });
    return send('unread', result, { tail: false, drugs });
  }

  if (number) {
    if (!matches.length) return send('no_number', result, { no: a.message.split(' is not among')[0] });
    const [no] = head(matches[0].id), days = orderDays(matches);
    if (days.length > 1) return send('twice', result, { tail: false, no, days: and(days.map(date), lang), example: `${no.split('(')[0]} ${days.at(-1).slice(0, 4)}` });
    if (matches.length > 1) return send('many', result, { no, date: date(days[0]), n: matches.length });
    const [m] = matches, words = m.text.replace(/\.+$/, '');
    return send('order', result, { texts: [200, 120, 60, 24].map(n => cut(words, n)), no, date: date(days[0]), status: STATUS[m.status ?? 'unknown'][hi], since: date(m.since ?? days[0]) });
  }

  const drugs = wordings(a.ingredients, lang);
  if (result === 'NOT_FOUND') return send('not_found', result, { drugs, texts: a.mentions ? [fill(SAY.part, lang), ''] : [''] });
  const [top] = result === 'SIMILAR' ? a.similar : matches, entry = registry.entries.find(e => e.id === top.id), order = standing(entry, on), where = { drugs, no: order.no, date: date(order.date) };
  if (result === 'SIMILAR') {
    const words = top.text.replace(/\.+$/, '');
    return send('similar', result, { texts: [120, 60, 30].map(n => cut(words, n)), status: STATUS[top.status][hi], ...where });
  }
  if (top.applies === 'class') return send('person', result, where);
  if (result === 'CONDITIONAL') {
    if (!a.ask.length) return send('outside', result, where);
    const want = a.ask.filter(k => k !== 'species' || !a.ask.includes('age')).map(k => k === 'form' && found.form ? 'kind' : k);     // an age says that it is for a person
    const asks = some => hi ? some.map(k => ASK[k][1]).join(', ') : and(some.map(k => ASK[k][0]), lang);
    const texts = [fill(SAY.again, lang, { ask: asks(want), example: again(a.ingredients, want, found.form) }), ...[want, want.slice(0, 2)].map(some => fill(SAY.also, lang, { ask: asks(some) }))];
    return send('depends', result, { texts, ...where });      // what does not fit is asked after the next message
  }
  const key = top.status ?? 'unknown';
  let texts = [''];
  if (key === 'prohibited' && importOnly(entry)) texts = [fill(SAY.import, lang)];
  else if (top.condition_text) {
    texts = [fill(SAY.conditions, lang)];
    if (key === 'restricted' && top.age_below) texts.unshift(fill(SAY.below, lang, { age: top.age_below }));
    if (!hi) texts.unshift(` ${top.condition_text}`);
    if (['allowed_again', 'unknown'].includes(key)) texts.push('');
  }
  return send(Object.hasOwn(SAY, key) ? key : 'stopped', result, { texts, status: STATUS[key][hi], since: date(top.since), ...where });
}
