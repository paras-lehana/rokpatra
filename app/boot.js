// Runs before the first paint, so a saved language never flashes English first.
(function () {
  var l = 'en';
  try { l = localStorage.getItem('rp-lang') || 'en'; } catch (e) { /* storage may be blocked */ }
  var r = document.documentElement;
  r.lang = l;
  if (/^#\/(answer|order|changes|how|watch|read)/.test(location.hash)) r.classList.add('deep');   // a link to an answer must not show the search page first
  if (l === 'hi' || l === 'mr') {
    var f = document.createElement('link');
    f.rel = 'preload'; f.as = 'font'; f.type = 'font/woff2'; f.crossOrigin = ''; f.href = 'fonts/eczar-devanagari.woff2';
    document.head.appendChild(f);
  }
  if (l !== 'en') { r.classList.add('wait'); setTimeout(function () { r.classList.remove('wait'); }, 2500); }
})();
