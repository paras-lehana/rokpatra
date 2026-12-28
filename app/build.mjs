// node app/build.mjs   Run after the registry, proof images, audio or any app file changes.
// Copies registry/registry.json and the watch list of the rooms into the app, checks the recorded voice against data/voice_lines.json,
// and lists every file with a content hash, so phones fetch the new version once.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const app = dirname(fileURLToPath(import.meta.url));
const source = join(app, '..', 'registry', 'registry.json');
if (existsSync(source)) writeFileSync(join(app, 'registry.json'), JSON.stringify(JSON.parse(readFileSync(source, 'utf8'))));

// The app and the rooms keep one watch list. The app may be hosted without work/, so it carries its own copy.
const list = join(app, '..', 'work', 'lib', 'watchlist.js');
if (existsSync(list)) writeFileSync(join(app, 'watchlist.js'), '// A copy of work/lib/watchlist.js, made by build.mjs. Change it there.\n' + readFileSync(list, 'utf8').replaceAll('../../app/', './'));

const walk = d => existsSync(d) ? readdirSync(d, { withFileTypes: true }).flatMap(f => f.isDirectory() ? walk(join(d, f.name)) : [join(d, f.name)]) : [];
const rel = f => relative(app, f).replaceAll('\\', '/');

/** Width and height from a WebP header, so the page can hold the space before the picture arrives. */
function webpSize(b) {
  const kind = b.toString('latin1', 12, 16);
  if (kind === 'VP8X') return [1 + b.readUIntLE(24, 3), 1 + b.readUIntLE(27, 3)];
  if (kind === 'VP8 ') return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
  if (kind === 'VP8L') { const n = b.readUInt32LE(21); return [1 + (n & 0x3fff), 1 + ((n >> 14) & 0x3fff)]; }
  return [0, 0];
}
const files = walk(app).map(rel).sort();
const proofs = {};
for (const f of files.filter(f => /^proof\/.*\.webp$/.test(f))) { const b = readFileSync(join(app, f)); proofs[f] = [...webpSize(b), b.length]; }
/** audio/voice_report.json comes with the clips from the voice run: lines: [{ lang, key, text, ok }]. A clip is taken only when it was heard back
 *  rightly (ok) and its text is still the sentence in data/voice_lines.json. Otherwise it could say something else than we mean. */
const linesFile = join(app, '..', 'data', 'voice_lines.json'), reportFile = join(app, 'audio', 'voice_report.json');
const lines = existsSync(linesFile) ? JSON.parse(readFileSync(linesFile, 'utf8')) : {}, report = existsSync(reportFile) ? JSON.parse(readFileSync(reportFile, 'utf8')).lines : [];
// A lost "not" hardly changes the letters, so it is counted by itself: "this does not clear the medicine" must never become its opposite.
const NOT = { en: /\b(?:not|no)\b/gi, hi: /नहीं|(?<!\p{L}|\p{M})न(?!\p{L}|\p{M})/gu }, nots = (s, lang) => (String(s).match(NOT[lang] ?? /$^/) ?? []).length;
const audio = [], left = [];
for (const f of files.filter(f => /^audio\/.*\.mp3$/.test(f))) {
  const [lang, key, more] = f.slice(6, -4).split('/'), line = more === undefined ? lines[lang]?.[key] : undefined, clip = report.find(c => c.lang === lang && c.key === key);
  const why = typeof line !== 'string' ? 'no such sentence' : statSync(join(app, f)).size < 1000 ? 'empty' : !clip ? 'not in audio/voice_report.json' : clip.ok !== true || nots(clip.heard, lang) !== nots(line, lang) ? 'not heard back rightly' : clip.text !== line ? 'the sentence has changed' : null;
  if (why) left.push(`${f}: ${why}`); else audio.push(f);
}
const skip = /^(proof\/|audio\/|sw\.js$|precache\.js$|assets\.json$|build\.mjs$|README|.*\.md$|fonts\/.*\.txt$)/;
const shell = files.filter(f => !skip.test(f));
const hash = list => { const h = createHash('sha256'); for (const f of list) h.update(f).update(readFileSync(join(app, f))); return h.digest('hex').slice(0, 8); };
const media = hash([...Object.keys(proofs), ...audio]);                 // pictures and voice live in their own cache, so a text change does not fetch them again
const version = hash([...shell, ...Object.keys(proofs), ...audio]);
writeFileSync(join(app, 'assets.json'), JSON.stringify({ version, audio, proofs }));
writeFileSync(join(app, 'precache.js'), `// written by build.mjs\nself.ROK=${JSON.stringify({ version, shell: [...shell, 'assets.json'], media, audio, proofs: Object.keys(proofs) })};\n`);
const size = l => (l.reduce((a, f) => a + statSync(join(app, f)).size, 0) / 1024).toFixed(0);
console.log(`version ${version}: ${shell.length} app files (${size(shell)} KB), ${Object.keys(proofs).length} proof pages (${size(Object.keys(proofs))} KB), ${audio.length} audio files`);
if (left.length) console.log(`Left out ${left.length} clips:\n  ${left.join('\n  ')}`);
