// Runs before the first paint: the language, and whether things may move on this device.
(root => {
  let hi = false;
  try { hi = localStorage.getItem('rp-lang') === 'hi'; } catch { /* storage may be blocked */ }
  if (hi) {
    root.lang = 'hi'; root.classList.add('wait');             // site.css shows the page after 2 s even if the words never arrive
    const font = Object.assign(document.createElement('link'), { rel: 'preload', as: 'font', type: 'font/woff2', crossOrigin: '', href: new URL('app/fonts/eczar-devanagari.woff2', document.currentScript.src).href });
    document.head.append(font);
  }
  if ('IntersectionObserver' in window && matchMedia('(prefers-reduced-motion: no-preference)').matches) root.classList.add('fx');
})(document.documentElement);
