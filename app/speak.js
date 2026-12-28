// Read aloud. Order: a recorded clip app/audio/<lang>/<key>.mp3, the phone's own voice (Android bridge), the browser's voice.
// A message is said whole or not at all. Names, numbers and dates have no clips, so without a voice only a message whose fixed
// sentences are true and complete by themselves is said (`whole`). Clips are found through assets.json: run node app/build.mjs after adding any.
import { call, native } from './native.js';

export const clipOf = (key, lang) => `audio/${lang}/${key}.mp3`;
/**
 * What is said, in order: [{ clip }] or [{ text }], or null when the message cannot be said truthfully.
 * parts: [{ key, text }] for a fixed sentence, [{ text }] for one with a name or a number. voice: true, false, or null when only trying can tell.
 */
export function plan(parts, lang, files, voice, whole) {
  const clip = p => p.key && files.includes(clipOf(p.key, lang)) ? { clip: clipOf(p.key, lang), text: p.text } : null;
  const fixed = parts.filter(p => p.key), alone = whole && fixed.length > 0 && fixed.every(clip);
  if (voice === true) return parts.map(p => clip(p) ?? { text: p.text });
  if (voice === false) return alone ? fixed.map(clip) : null;
  return parts.map(p => (alone && clip(p)) || { text: p.text });      // not known: no clip may start a message that could then end half said
}

let run = 0, audio = null, finish = null, drop = null, spare = null;
const heardVoice = {};                       // Android: true once the phone has read this language, false once it said that it has no voice

export function stopReading() {
  run++;
  audio?.pause(); audio = null;
  drop?.(); drop = null; clearTimeout(spare);
  if (native()) native().stopSpeaking(); else globalThis.speechSynthesis?.cancel();
  const f = finish; finish = null; f?.('stopped');
}
const voices = () => new Promise(res => {
  const s = globalThis.speechSynthesis; if (!s) return res([]);
  const v = s.getVoices(); if (v.length) return res(v);
  const go = () => { clearTimeout(id); res(s.getVoices()); };
  const id = setTimeout(go, 800);
  s.addEventListener('voiceschanged', go, { once: true });
});
/** A voice on this device comes first. One that works over the network sends the text away, so the person is asked before. */
async function browserVoice(lang) {
  const mine = (await voices()).filter(v => v.lang.toLowerCase().replace('_', '-').split('-')[0] === lang), best = l => l.find(v => /IN$/i.test(v.lang)) ?? l[0] ?? null;
  const here = best(mine.filter(v => v.localService !== false));
  if (here) return { voice: here, away: false };
  const far = navigator.onLine === false ? null : best(mine);
  return { voice: far, away: !!far };
}
const playClip = src => new Promise((ok, no) => { audio = new Audio(src); audio.onended = ok; audio.onerror = () => no('error'); audio.play().catch(() => no('error')); });
const sayNative = (text, lang) => new Promise((ok, no) => {
  drop = call('speak', [text, lang], e => {
    if (e.state === 'done') { heardVoice[lang] = true; ok(); }
    if (e.state === 'fail') { if (e.reason === 'no-voice') heardVoice[lang] = false; no(e.reason); }
  });
});
const sayBrowser = (text, lang, voice) => new Promise((ok, no) => {
  const u = new SpeechSynthesisUtterance(text), end = (fn, why) => () => { clearTimeout(spare); fn(why); };
  u.lang = voice.lang || `${lang}-IN`; u.voice = voice; u.rate = 0.92;
  spare = setTimeout(() => no('error'), 6000);                          // some engines never start and never say so
  u.onstart = () => clearTimeout(spare);
  u.onend = end(ok); u.onerror = end(no, 'error');
  globalThis.speechSynthesis.speak(u);
});

/**
 * onend(how): "done"; "clips" (recorded sentences only, without the names and numbers); "no-voice" (nothing was said); "away" (there is only a
 * voice over the network: ask, then call again with away = true); "broken" (it stopped part-way); "stopped" (the person stopped it).
 */
export async function readAloud(parts, lang, files, { whole = false, away = false, onend }) {
  stopReading();
  const me = ++run, now = () => me === run; finish = onend;
  const over = how => { if (now()) { finish = null; onend(how); } };
  let voice = null, can = heardVoice[lang] ?? null;
  if (!native()) {
    const found = await browserVoice(lang);
    if (!now()) return;
    voice = found.voice; can = !!voice;
    if (found.away && !away) {
      if (!plan(parts, lang, files, false, whole)) return over('away');
      can = false;                                                       // the clips are enough, and nothing has to be sent
    }
  }
  // every clip is fetched before the first word, so a missing file cannot cut the message in half
  const have = {};
  await Promise.all(parts.filter(p => p.key && files.includes(clipOf(p.key, lang))).map(async p => {
    const src = clipOf(p.key, lang);
    try { const r = await fetch(src); if (r.ok) have[src] = URL.createObjectURL(await r.blob()); } catch { /* not saved on this phone yet */ }
  }));
  const free = () => Object.values(have).forEach(u => URL.revokeObjectURL(u));
  if (!now()) return free();
  const todo = plan(parts, lang, Object.keys(have), can, whole);
  if (!todo) { free(); return over('no-voice'); }
  let said = 0, short = todo.length < parts.length;
  try {
    for (const p of todo) {
      if (!now()) return;
      try {
        if (p.clip) await playClip(have[p.clip]); else if (native()) await sayNative(p.text, lang); else await sayBrowser(p.text, lang, voice);
        said++;
      } catch (why) {
        if (p.clip || why !== 'no-voice' || !todo.some(x => x.clip)) throw why;
        short = true;                                                    // the phone has no voice after all; the clips are a whole message by themselves
      }
    }
    over(short ? 'clips' : 'done');
  } catch (why) { over(why === 'no-voice' && !said ? 'no-voice' : 'broken'); } finally { free(); }
}
