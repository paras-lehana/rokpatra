// The voice box: choose the language, speak, see the whole sentence, then answer for every word that sounded like a medicine.
// Nothing is chosen beforehand and nothing goes on the strip without a tap.
import { understand } from './heard.js';
import { native } from './native.js';
import { canRecord, record } from './record.js';
import { SHRUTAM, hearSound } from './server.js';
import { LANGS } from './strings.js';
import { listen, voiceSupported } from './voice.js';

const WHY = { 'not-allowed': 'vNoMic', 'no-speech': 'vNothing', 'no-language': 'vNoLang', network: 'vNoNet', 'not-available': 'vNoService', 'no-mic': 'vNoDevice', stopped: 'vStopped' };
const FEW = 5;                                       // more names than this open with a tap
const shrutam = server => server?.asr === 'shrutam' && canRecord();
export const canSpeak = server => voiceSupported() || shrutam(server);

const chosen = {};                                   // app language -> language the person speaks, for this visit
export function voiceBox(ui) {
  const { $, esc, t, say, dlg } = ui;
  let speaks = chosen[ui.lang] ?? ui.lang, turn = 0, stop = null, tape = null;
  const quiet = () => { turn++; stop?.(); stop = null; tape?.cancel(); tape = null; };

  ui.openDlg(t('vTitle'), `<label class="full">${say('vLang')}<select id="vlang">${Object.entries(LANGS).map(([k, v]) => `<option value="${k}" lang="${k}"${k === speaks ? ' selected' : ''}>${v.name}</option>`).join('')}</select></label>
    <p>${say('vSay')}</p><p class="heard" id="heard" role="status"></p><div id="vres"></div><p class="small" id="vpriv"></p>
    <div id="vsrv" hidden><p class="small">${say('vSrvNote', { host: ui.server?.host })}</p><button type="button" class="btn gap" id="vsrvgo">${say('vSrv')}</button></div>`);
  dlg.addEventListener('close', quiet, { once: true });
  const line = (html, by = false) => { $('#heard').innerHTML = html; $('#heard').classList.toggle('by', by); };
  const wipe = () => { $('#vres').innerHTML = ''; };
  const drawServer = () => { $('#vsrv').hidden = !shrutam(ui.server) || !SHRUTAM.includes(speaks); $('#vsrvgo').innerHTML = say('vSrv'); };
  const again = () => (voiceSupported() ? start() : drawServer());
  function retry() {
    $('#vres').innerHTML += voiceSupported() ? `<button type="button" class="btn-main" id="vagain">${say('vAgain')}</button>` : '';
    if ($('#vagain')) $('#vagain').onclick = again;
  }
  function lost(why) { line(say(WHY[why] ?? 'vError', { lang: LANGS[speaks].name })); wipe(); retry(); }

  function start() {
    quiet();
    const me = turn, mine = fn => (...v) => { if (me === turn && $('#heard')) fn(...v); };
    line(say('vListening')); wipe(); drawServer();
    $('#vpriv').innerHTML = say(native() ? 'vPhoneNet' : 'vPrivacy');
    stop = listen({
      lang: `${speaks}-IN`,
      ready: mine(onDevice => { if (onDevice !== null) $('#vpriv').innerHTML = say(onDevice ? 'vOnPhone' : 'vPhoneNet'); }),
      partial: mine(s => line(esc(s))), done: mine((s, others) => show(s, others)), fail: mine(lost),
    });
  }

  async function byServer() {
    if (tape) return send();
    quiet();
    const me = turn;
    wipe(); $('#vpriv').innerHTML = '';
    try { const got = await record(send); if (me !== turn) return void got.cancel(); tape = got; } catch (e) { if (me === turn) lost(e?.name === 'NotAllowedError' ? 'not-allowed' : e?.name === 'NotFoundError' ? 'no-mic' : 'error'); return; }
    line(say('vRec')); $('#vsrvgo').innerHTML = say('vSend');
  }
  async function send() {
    const got = tape, me = turn; tape = null;
    $('#vsrv').hidden = true; line(say('vSending'));
    try {
      const { text } = await hearSound(ui.server, await got.finish(), speaks);
      if (me === turn) { drawServer(); show(text, [], ui.server.host); }
    } catch { if (me === turn) { drawServer(); line(say('vSrvFail')); } }
  }

  function show(said, others, host = '') {
    const { text, groups, left } = understand(said, others, ui.names, ui.reg?.aliases ?? {});
    if (!text) return lost('no-speech');
    line(esc(text));
    const by = host ? `<p class="small">${say('vBy', { host })}</p>` : '', missed = left.length ? `<p class="missed">${say('vLeft', { words: left.join(', ') })}</p>` : '';
    if (!groups.length) { $('#vres').innerHTML = `${by}<p><b>${say('vNothing')}</b></p>${missed}`; return retry(); }
    const pick = (g, i) => (n, j) => `<label><input type="radio" name="g${i}" value="${j}"><span><b lang="en">${esc(ui.cap(n))}${g.strength ? ' ' + esc(g.strength) : ''}</b></span></label>`;
    $('#vres').innerHTML = `${by}<form id="vf" novalidate><p><b>${say('vConfirm')}</b></p>${groups.map((g, i) => `<fieldset class="picks"><legend>${say(g.other ? 'vOther' : 'vHeard', { word: g.heard })}</legend>
        ${g.names.slice(0, FEW).map(pick(g, i)).join('')}${g.names.length > FEW ? `<details><summary>${say('vMore', { n: g.names.length - FEW })}</summary><div class="picks">${g.names.slice(FEW).map((n, j) => pick(g, i)(n, j + FEW)).join('')}</div></details>` : ''}
        <label><input type="radio" name="g${i}" value="none"><span>${say('vNone')}</span></label></fieldset>`).join('')}
      ${missed}<p class="err" role="alert" id="verr" hidden></p><button class="btn-main">${say('vUse')}</button><button type="button" class="btn gap" id="vagain">${say('vAgain')}</button></form>`;
    if (voiceSupported()) $('#vagain').onclick = again; else $('#vagain').remove();
    $('#vf').onsubmit = e => {
      e.preventDefault();
      const f = new FormData(e.target), open = groups.findIndex((_, i) => f.get('g' + i) === null);
      if (open >= 0) { ui.setErr('#verr', t('vEach')); return $(`[name=g${open}]`, dlg).focus(); }
      const items = groups.flatMap((g, i) => f.get('g' + i) === 'none' ? [] : [{ name: g.names[+f.get('g' + i)], strength: g.strength }]);
      if (!items.length) return ui.setErr('#verr', t('vPick'));
      ui.addItems(items); dlg.close(); $('#strip').scrollIntoView({ block: 'center' });
    };
  }

  $('#vsrvgo').onclick = byServer;
  $('#vlang').onchange = e => { speaks = chosen[ui.lang] = e.target.value; quiet(); wipe(); line(''); if (voiceSupported()) start(); else drawServer(); };
  if (voiceSupported()) start(); else { drawServer(); line(say('vListening')); $('#heard').textContent = ''; }
}
