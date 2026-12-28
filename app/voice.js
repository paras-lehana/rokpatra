// Speech to text: the phone's own recogniser inside the Android app, else the browser's. The caller shows what was heard and asks before using it.
import { call, native, phone } from './native.js';

const Rec = () => globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
/** The web view inside the Android app has a recogniser of its own that must not be used, so only the phone's answer counts there. */
export const voiceSupported = () => native() ? phone().canListen === true : !!Rec();

const SAME = { 'service-not-allowed': 'not-allowed', 'language-not-supported': 'no-language', 'audio-capture': 'no-mic', aborted: 'stopped' };
const KNOWN = ['not-allowed', 'no-speech', 'no-language', 'network', 'not-available', 'no-mic', 'stopped'];

/**
 * Listens once. `lang` is a full tag such as hi-IN. Ends with exactly one done(text, others) or fail(reason), unless the returned function was called.
 * others: further guesses for the whole sentence. ready(onDevice): true, the sound stays on the phone; false, it may leave it; null, not known.
 * reason: not-allowed, no-speech, no-language, network, not-available, no-mic, stopped, error.
 */
export function listen({ ready = () => {}, partial = () => {}, done, fail, lang = 'en-IN' }) {
  let over = false;
  const end = (fn, ...v) => { if (!over) { over = true; fn(...v); } };
  const lost = why => end(fail, KNOWN.includes(why) ? why : 'error');
  if (native()) {
    let forget;
    const start = tag => {
      forget = call('listen', [tag], e => {
        if (over) return;
        if (e.state === 'ready') ready(e.onDevice === true);
        else if (e.state === 'partial') partial(e.text);
        else if (e.state === 'done') end(done, e.text, e.others ?? []);
        else if (e.reason === 'no-language' && tag === 'en-IN') start('en-US');      // many phones have only this one, and names are confirmed by hand
        else lost(e.reason);
      });
    };
    try { start(lang); } catch { setTimeout(() => lost('error')); }
    return () => { over = true; forget?.(); native().stopListening(); };
  }
  let r, last = '', others = [];
  try {
    r = new (Rec())();
    r.lang = lang; r.interimResults = true; r.continuous = false; r.maxAlternatives = 4;
    r.onstart = () => { if (!over) ready(null); };
    r.onresult = e => {
      const all = [...e.results], end1 = all.at(-1);
      last = all.map(x => x[0].transcript).join(' ').trim();
      others = all.length === 1 ? [...end1].slice(1).map(x => x.transcript.trim()) : [];
      if (end1.isFinal) end(last ? done : lost, last || 'no-speech', others); else if (!over) partial(last);
    };
    r.onerror = e => lost(SAME[e.error] ?? e.error);
    r.onend = () => (last ? end(done, last, others) : lost('no-speech'));
    r.start();
  } catch { setTimeout(() => lost(navigator.onLine === false ? 'network' : 'error')); }
  return () => { over = true; try { r?.abort(); } catch { /* already stopped */ } };
}
