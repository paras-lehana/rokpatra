// The code on the pack: scan it, or paste its text. What it says is only a proposal. The person compares it with the pack, and then the normal check runs.
// A web address in a code is shown as plain text and never opened.
import { parsePackCode, scanFormats, scanPack } from './packcode.js';
import { native } from './native.js';
import { amounts } from './amounts.js';

const WHY = { unavailable: 'pcUnavailable', blocked: 'pcBlocked', 'no-camera': 'pcNoCamera', nothing: 'pcNothing' };
const asPrinted = iso => iso.split('-').reverse().join('/');          // 2027-05 -> 05/2027, the way packs print it

export async function packBox(ui) {
  const { $, esc, t, say, dlg } = ui;
  let camera = null;
  ui.openDlg(t('pcTitle'), `<button type="button" class="btn-main" id="pcgo" hidden>${say('pcScan')}</button>
    <div id="pccam" hidden><video id="pcv" muted playsinline></video><p>${say('pcHold')}</p><button type="button" class="btn gap" id="pcstop">${say('pcStop')}</button></div>
    <p class="missed" id="pcwhy" role="status" hidden></p>
    <form id="pcf" novalidate><label class="full">${say('pcPaste')}<textarea id="pct" rows="3" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="5000"></textarea></label>
      <p class="err" role="alert" id="pcerr" hidden></p><button class="btn gap">${say('pcRead')}</button></form><div id="pcres"></div>`);
  dlg.addEventListener('close', () => camera?.abort(), { once: true });
  const why = key => { $('#pcwhy').hidden = !key; $('#pcwhy').className = key === 'pcUnavailable' ? 'small' : 'missed'; $('#pcwhy').innerHTML = key ? say(key) : ''; };

  $('#pcf').onsubmit = e => {
    e.preventDefault();
    const text = amounts($('#pct').value);
    ui.setErr('#pcerr', text.trim() ? '' : t('pcEmpty'));
    if (text.trim()) show(text, parsePackCode(text, ui.idx)); else $('#pct').focus();
  };
  $('#pcstop').onclick = () => camera?.abort();
  $('#pcgo').onclick = async () => {
    camera = new AbortController(); why(''); $('#pcres').innerHTML = '';
    $('#pcgo').hidden = true; $('#pccam').hidden = false;
    const got = await scanPack($('#pcv'), { idx: ui.idx, signal: camera.signal });
    if (!$('#pcgo')) return;                                            // the box was closed
    $('#pcgo').hidden = false; $('#pccam').hidden = true;
    if (got.ok) show(got.text, parsePackCode(amounts(got.text), ui.idx)); else why(WHY[got.why]);
  };

  function show(text, pack) {
    const raw = `<details><summary>${say('pcRaw')}</summary><p class="heard one raw">${esc(text.slice(0, 1500))}</p></details>`;
    const seen = [['cForm', ui.formText(pack)], ['pcBrand', pack.brand], ['pcBatch', pack.batch], ['pcMade', pack.made && asPrinted(pack.made)], ['pcExpires', pack.expires && asPrinted(pack.expires)], ['pcMaker', pack.maker]].filter(x => x[1]);
    const facts = seen.length ? `<h3>${say('pcAlso')}</h3><dl class="facts">${seen.map(([k, v]) => `<dt>${say(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>` : '';
    if (pack.kind !== 'names') { $('#pcres').innerHTML = `<p class="missed" role="status">${say(pack.kind === 'link' ? 'pcLink' : 'pcUnknown', { host: pack.host })}</p>${facts}${raw}`; return; }
    $('#pcres').innerHTML = `<form id="pcok"><p><b>${say('pcCompare')}</b></p><div class="picks">${pack.names.map((n, i) => `<label><input type="checkbox" name="n" value="${i}" checked><span><b lang="en">${esc(ui.cap(n.name))}</b><small>${n.strength ? esc(n.strength) : say('pcNoStrength')}</small></span></label>`).join('')}</div>
      ${facts}${pack.host ? `<p class="missed">${say('pcHost', { host: pack.host })}</p>` : ''}${raw}<p class="err" role="alert" id="pcnone" hidden></p><button class="btn-main">${say('pcUse')}</button></form>`;
    $('#pcok').onsubmit = e => {
      e.preventDefault();
      const items = new FormData(e.target).getAll('n').map(i => ({ name: pack.names[i].name, strength: pack.names[i].strength ?? null }));
      if (!items.length) return ui.setErr('#pcnone', t('pcKeep'));
      dlg.close();
      Object.assign(ui.state, { items, form: pack.form, release: pack.release, coat: pack.coat, animal: null });
      location.hash = ui.hashFor(ui.state);
    };
    $('#pcok').scrollIntoView({ block: 'nearest' }); $('#pcok input').focus({ preventScroll: true });
  }

  // The Android app does not scan. Its web view's reader is loaded late by Google Play services: it first said "nothing" for a code that it read minutes
  // later, and with a camera it was never tried. "No code was read" has to be true, so there the text is pasted.
  if (native() || !(await scanFormats()).length) why('pcUnavailable'); else if ($('#pcgo')) $('#pcgo').hidden = false;
}
