// One place that turns a status or a lookup result into a word, a shape and a colour. Words match app/strings.js.
const STOP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 1h9L23 7.500v9L16.500 23h-9L1 16.500v-9z"/><path class="k" d="M6 10.300h12v3.400H6z"/></svg>';
const HALF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .8 23.200 12 12 23.200.8 12z"/><path class="k" d="M10.500 6h3v7.500h-3zM10.500 15.200h3v3h-3z"/></svg>';
const NONE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22m0 3.400a7.600 7.600 0 1 1 0 15.200 7.600 7.600 0 0 1 0-15.200"/></svg>';
export const STATUS = {
  prohibited: { en: 'Prohibited', hi: 'प्रतिबंधित', tone: 'red', icon: STOP },
  suspended: { en: 'Suspended', hi: 'निलंबित', tone: 'red', icon: STOP },
  restricted: { en: 'Restricted', hi: 'शर्त लागू', tone: 'amber', icon: HALF },
  depends: { en: 'Depends', hi: 'निर्भर करता है', tone: 'amber', icon: HALF },
  similar: { en: 'Almost a match', hi: 'लगभग मेल', tone: 'amber', icon: HALF },
  person: { en: 'Needs a person', hi: 'जानकार से पूछें', tone: 'amber', icon: HALF },
  allowed_again: { en: 'Order lifted', hi: 'रोक हटी', tone: '', icon: NONE },
  stayed: { en: 'Order on hold', hi: 'आदेश स्थगित', tone: '', icon: NONE },
  unknown: { en: 'Not settled', hi: 'तय नहीं', tone: '', icon: NONE },
  not_found: { en: 'Not found', hi: 'नहीं मिला', tone: '', icon: NONE },
  outside: { en: 'Does not fit the order', hi: 'आदेश की शर्त से बाहर', tone: '', icon: NONE },
  unread: { en: 'Name not known', hi: 'नाम पहचाना नहीं', tone: '', icon: NONE },
  waiting: { en: 'Waiting for a check', hi: 'जाँच बाक़ी', tone: 'wait', icon: HALF },
};
/** The key into STATUS for an answer of app/engine.js check(). */
export function answerKey(a) {
  if (a.result === 'MATCH') return a.status ?? 'unknown';
  if (a.result === 'CONDITIONAL') return 'depends';
  if (a.result === 'SIMILAR') return 'similar';
  if (a.result === 'NEED_MORE') return a.matches?.some(m => m.applies === 'class') ? 'person' : 'unread';
  return 'not_found';
}
export const statusWord = (key, lang = 'en') => (STATUS[key] ?? STATUS.unknown)[lang === 'hi' ? 'hi' : 'en'];
/** Markup for a status mark. Every part is fixed text, so it is safe to place as HTML. */
export function statusHtml(key, lang = 'en') {
  const s = STATUS[key] ?? STATUS.unknown;
  return `<span class="st ${s.tone}">${s.icon}<span>${statusWord(key, lang)}</span></span>`;
}
