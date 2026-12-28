// The bar and the foot of every room: <rp-shell room="stock"></rp-shell>. Links are worked out from this file's own address,
// so the same pages work from the server, from a plain web host and from a sub-folder.
const ROOT = new URL('../', import.meta.url);
const ROOMS = [
  ['app', 'app/', 'Check', 'जाँचें', 'One strip, by name or by voice', 'एक पत्ता, नाम लिखकर या बोलकर'],
  ['stock', 'work/stock/', 'Stock check', 'स्टॉक जाँच', 'A whole shelf, bill or catalogue', 'पूरी शेल्फ़, बिल या सूची'],
  ['orders', 'work/orders/', 'Orders', 'आदेश', 'Every order, on any date', 'हर आदेश, किसी भी तारीख़ पर'],
  ['ask', 'work/ask/', 'Ask', 'पूछें', 'A question, answered from the orders', 'सवाल का जवाब, आदेशों से'],
  ['registry', 'work/registry/', 'Registry', 'रजिस्टर', 'What we hold and what still waits', 'हमारे पास क्या है, क्या बाक़ी है'],
  ['poster', 'work/poster/', 'Poster', 'पोस्टर', 'The latest orders for the shop wall', 'दुकान की दीवार के लिए नए आदेश'],
  ['desk', 'desk/', 'Review desk', 'समीक्षा (अंग्रेज़ी)', 'A person settles what the machine did not. In English only.', 'जो मशीन तय नहीं कर पाई, वह व्यक्ति तय करे। यह पन्ना सिर्फ़ अंग्रेज़ी में है।'],
];
const MARK = '<svg class="mark" viewBox="0 0 48 48" width="36" height="36" aria-hidden="true"><path class="mark-o" d="M15 3h18l12 12v18L33 45H15L3 33V15z"/><path class="mark-p" d="M15 12h13l6 6v18H15z"/><path class="mark-f" d="M28 12v6h6z"/><path class="mark-l" d="M19 23h11M19 28h11M19 33h7"/></svg>';
const WORDS = {
  en: { rooms: 'Menu', close: 'Close', other: 'हिन्दी', skip: 'Skip to the main part', nav: 'Rooms', priv: 'What you type or open stays on this device. No account, no tracking.', who: 'An independent project. Not a government website.' },
  hi: { rooms: 'मेन्यू', close: 'बंद करें', other: 'English', skip: 'मुख्य भाग पर जाएँ', nav: 'पन्ने', priv: 'आप जो लिखते या खोलते हैं, वह इसी डिवाइस में रहता है। न खाता, न निगरानी।', who: 'यह एक स्वतंत्र प्रोजेक्ट है, सरकारी वेबसाइट नहीं।' },
};
/** The rooms speak English and Hindi. A language that a person has chosen wins; the key is shared with the phone app, whose other languages fall
 *  back to English here. Until then the language of the phone decides: Hindi for a Hindi phone, English for any other.
 *  The same rule stands in app/boot.js, app/app.js and site/boot.js; tests/app/language.test.mjs holds the four together. */
export function lang() {
  let chosen = null;
  try { chosen = localStorage.getItem('rp-lang'); } catch { /* storage may be blocked */ }
  return (chosen || (/^hi\b/i.test(globalThis.navigator?.language) ? 'hi' : 'en')) === 'hi' ? 'hi' : 'en';
}
export const url = path => new URL(path, ROOT).href;
/** Fill every [data-t] (text), [data-t-label] (aria-label) and [data-t-ph] (placeholder) from { en: {...}, hi: {...} }. */
export function translate(dict, root = document) {
  const l = lang(), get = k => dict[l]?.[k] ?? dict.en[k] ?? k;
  document.documentElement.lang = l;
  for (const e of root.querySelectorAll('[data-t]')) e.textContent = get(e.dataset.t);
  for (const e of root.querySelectorAll('[data-t-label]')) e.setAttribute('aria-label', get(e.dataset.tLabel));
  for (const e of root.querySelectorAll('[data-t-ph]')) e.placeholder = get(e.dataset.tPh);
  return (k, vars = {}) => get(k).replace(/\{(\w+)\}/g, (_, v) => vars[v] ?? '');
}
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
/** 2026-12-04 -> 4 Dec 2026, in the language of the page. */
// Written out here, because browsers shorten month names differently ('Sept', 'दिस॰') and every answer must show one form.
const MONTH = { en: 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '), hi: 'जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर'.split(' ') };
export const day = iso => /^\d{4}-(0[1-9]|1[0-2])-\d\d$/.test(iso ?? '') ? `${+iso.slice(8)} ${MONTH[lang() === 'hi' ? 'hi' : 'en'][iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` : String(iso ?? '');
let toastTimer;
export function toast(text) {
  let t = document.querySelector('.toast');
  if (!t) { t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); document.body.append(t); }
  t.textContent = text; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 4000);
}
let registry;
/** The registry the phone app uses, loaded once. */
export const loadRegistry = () => registry ??= fetch(url('app/registry.json')).then(r => { if (!r.ok) throw new Error(`registry.json: ${r.status}`); return r.json(); })
  .catch(e => { registry = null; throw e; });  // a second try must be able to work

class Shell extends HTMLElement {
  connectedCallback() {
    const l = lang(), w = WORDS[l], here = this.getAttribute('room'), cur = id => id === here ? ' aria-current="page"' : '';
    document.documentElement.lang = l;
    const name = r => l === 'hi' ? r[3] : r[2], note = r => l === 'hi' ? r[5] : r[4];
    const brand = `<a class="brand" href="${url('')}" aria-label="RokPatra">${MARK}<span>RokPatra</span></a>`;
    this.innerHTML = `<a class="skip" href="#main">${w.skip}</a>
<header class="bar"><div class="bar-in">${brand}
<nav class="rooms" aria-label="${w.nav}">${ROOMS.map(r => `<a href="${url(r[1])}"${cur(r[0])}>${name(r)}</a>`).join('')}</nav>
<button type="button" class="bar-btn" data-lang lang="${l === 'hi' ? 'en' : 'hi'}">${w.other}</button>
<button type="button" class="bar-btn menu-open">${w.rooms}</button></div></header>
<dialog class="menu" aria-label="${w.nav}"><div class="bar-in">${brand}<button type="button" class="bar-btn" data-close>${w.close}</button></div>
<ul>${ROOMS.map(r => `<li><a href="${url(r[1])}"${cur(r[0])}>${name(r)}<small>${note(r)}</small></a></li>`).join('')}</ul></dialog>`;
    const menu = this.querySelector('.menu');
    this.querySelector('.menu-open').onclick = () => menu.showModal();
    this.querySelector('[data-close]').onclick = () => menu.close();
    this.querySelector('[data-lang]').onclick = () => {
      try { localStorage.setItem('rp-lang', l === 'hi' ? 'en' : 'hi'); } catch { /* storage may be blocked */ }
      location.reload();
    };
    if (!document.querySelector('.foot')) {
      const f = document.createElement('footer');
      f.className = 'foot'; f.innerHTML = `<p>${w.priv}</p><p>${w.who}</p>`;
      document.body.append(f);
    }
  }
}
customElements.define('rp-shell', Shell);
