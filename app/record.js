// Records the microphone and gives a WAV file the way the server wants it: one channel, 16 bits, 16,000 samples a second, at most 20 seconds.
const RATE = 16000, MOST = 19.5;
export const canRecord = () => !!(globalThis.MediaRecorder && globalThis.OfflineAudioContext && globalThis.navigator?.mediaDevices?.getUserMedia);

export function wavFile(samples) {
  const b = new DataView(new ArrayBuffer(44 + samples.length * 2)), word = (at, s) => [...s].forEach((c, i) => b.setUint8(at + i, c.charCodeAt(0)));
  word(0, 'RIFF'); b.setUint32(4, 36 + samples.length * 2, true); word(8, 'WAVEfmt '); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
  b.setUint32(24, RATE, true); b.setUint32(28, RATE * 2, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); word(36, 'data'); b.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => b.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, s)) * 32767), true));
  return new Blob([b.buffer], { type: 'audio/wav' });
}
/** Starts at once. finish() gives the WAV, cancel() throws the sound away, onfull is called when the time is up. Fails with the browser's own error. */
export async function record(onfull) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } }), pieces = [], r = new MediaRecorder(stream);
  const ended = new Promise(ok => { r.onstop = ok; });
  r.ondataavailable = e => pieces.push(e.data);
  r.start();
  const clock = setTimeout(onfull, MOST * 1000);
  const cancel = async () => { clearTimeout(clock); if (r.state !== 'inactive') r.stop(); await ended; stream.getTracks().forEach(t => t.stop()); };
  return {
    cancel,
    async finish() {
      await cancel();
      const sound = await new OfflineAudioContext(1, RATE, RATE).decodeAudioData(await new Blob(pieces, { type: r.mimeType }).arrayBuffer());
      const out = new OfflineAudioContext(1, Math.max(1, Math.min(Math.ceil(sound.duration * RATE), 20 * RATE)), RATE), src = out.createBufferSource();
      src.buffer = sound; src.connect(out.destination); src.start();
      return wavFile((await out.startRendering()).getChannelData(0));
    },
  };
}
