// Runs before the first paint, so Hindi never flashes English first. A chosen language wins; until then a Hindi phone gets Hindi (as in ui/shell.js).
(function () {
  var l = null;
  try { l = localStorage.getItem('rp-lang'); } catch (e) { /* storage may be blocked */ }
  l = l || (/^hi\b/i.test(navigator.language) ? 'hi' : 'en');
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
