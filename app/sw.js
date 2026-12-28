/* Offline: the shell and the orders are stored on install, the proof pages in the background.
   Only files of the app itself are answered here. The rooms, the desk, the server's /api/ and /pages/, and everything else go straight to the network. */
importScripts('precache.js');
const { version, shell, proofs, audio, media } = self.ROK;
const SHELL = 'rok-shell-' + version, MEDIA = 'rok-media-' + media, scope = self.registration.scope;
const MINE = new Set(shell), LATER = new Set([...proofs, ...audio]);

self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(shell.map(u => new Request(u, { cache: 'reload' }))))));
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('rok-') && k !== SHELL && k !== MEDIA) await caches.delete(k);
  await self.clients.claim();
})()));

self.addEventListener('fetch', e => {
  const u = new URL(e.request.url), address = u.origin + u.pathname;
  if (e.request.method !== 'GET' || !address.startsWith(scope)) return;
  const file = address.slice(scope.length) || (e.request.mode === 'navigate' ? 'index.html' : '');
  if (MINE.has(file)) e.respondWith(caches.open(SHELL).then(c => c.match(file)).then(hit => hit ?? fetch(e.request)));
  else if (LATER.has(file)) e.respondWith((async () => {
    const c = await caches.open(MEDIA), hit = await c.match(file);
    if (hit) return hit;
    const res = await fetch(e.request);
    if (res.status === 200) e.waitUntil(c.put(file, res.clone()));
    return res;
  })());
});

const saved = new Set();
async function report() {
  const have = (await (await caches.open(MEDIA)).keys()).filter(r => r.url.startsWith(scope + 'proof/')).length;
  for (const c of await self.clients.matchAll()) c.postMessage({ type: 'proofs', have, all: proofs.length });
}
/** Six at a time, so a slow phone still answers taps. */
async function save(job, list) {
  if (saved.has(job)) return;
  saved.add(job);
  const c = await caches.open(MEDIA);
  try {
    for (let i = 0; i < list.length; i += 6) {
      await Promise.all(list.slice(i, i + 6).map(async p => { if (!(await c.match(p))) await c.add(p).catch(() => saved.delete(job)); }));
      if (i % 30 === 0) await report();
    }
  } finally { await report(); }
}
self.addEventListener('message', e => {
  const [what, lang] = String(e.data).split(' ');
  if (what === 'skip') self.skipWaiting();
  if (what === 'proofs') e.waitUntil(save('proofs', proofs));
  if (what === 'audio') e.waitUntil(save('audio ' + lang, audio.filter(a => a.startsWith(`audio/${lang}/`))));
  if (what === 'count') e.waitUntil(report());
});
