// What one step of an order's chain did, in a few words: the app, the site and the search page all say it with these.
// The same list as DID in rokpatra/search.py. A step that only notes something has no words here.
const COURT_HI = { Delhi: 'दिल्ली', Karnataka: 'कर्नाटक', Madras: 'मद्रास' };
const DID = [
  [/^Quashed by the (Delhi|Karnataka|Madras) High Court/, 'set aside by the {a} High Court', '{b} हाई कोर्ट ने रद्द किया'],
  [/^Quashed: the Supreme Court/, 'set aside by the Supreme Court', 'सुप्रीम कोर्ट ने रद्द किया'],
  [/^(?:Noted|Not settled): the Supreme Court sends .* Drugs Technical Advisory Board/, 'sent by the Supreme Court for a fresh review by the Drugs Technical Advisory Board',
    'सुप्रीम कोर्ट ने दोबारा जाँच के लिए औषधि तकनीकी सलाहकार बोर्ड को भेजा'],
  [/^Stayed by the (Delhi|Karnataka|Madras) High Court/, 'put on hold by the {a} High Court', '{b} हाई कोर्ट ने स्थगित किया'],
  [/^Ban restored by the (Delhi) High Court/, 'ban restored by the {a} High Court', '{b} हाई कोर्ट ने प्रतिबंध फिर लागू किया'],
  [/^Prohibited by (\S+ \d+\(E\))/, 'prohibited by {a}', '{a} से प्रतिबंध'],
  [/^Restricted by (\S+ \d+\(E\))/, 'restricted by {a}', '{a} से शर्त'],
  [/^Suspended by (\S+ \d+\(E\))/, 'suspended by {a}', '{a} से निलंबन'],
  [/^Withdrawn by (\S+ \d+\(E\))/, 'withdrawn by {a}', '{a} से वापस'],
  [/^Changed by (\S+ \d+\(E\))/, 'changed by {a}', '{a} से बदलाव'],
  [/^Corrected by (\S+ \d+\(E\))/, 'corrected by {a}', '{a} से सुधार'],
  [/^Draft: (\S+ \d+\(E\))/, '{a} was a draft', '{a} मसौदा था'],
  [/^Not settled/, 'not settled', 'तय नहीं'],
];

/** The words for one step, or null for a step that only notes something. */
export function did(what, lang = 'en') {
  for (const [rx, en, hi] of DID) {
    const m = rx.exec(what);
    if (m) return (lang === 'hi' ? hi : en).replaceAll('{a}', () => m[1] ?? '').replaceAll('{b}', () => COURT_HI[m[1]] ?? m[1] ?? '');
  }
  return null;
}
