// Shows the saved copy at once, then fetches a fresh one for the next visit.
const CACHE = 'owl-v3';
const HOSTS = ['fonts.googleapis.com', 'fonts.gstatic.com', 'cdnjs.cloudflare.com', 'cdn.tailwindcss.com'];

self.addEventListener('install', (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.add('./')).catch(() => {}));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith('owl-') && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (url.origin === location.origin && (url.pathname.startsWith('/downloads/') || /\.apk$/i.test(url.pathname))) return;
  const page = req.mode === 'navigate' && url.origin === location.origin;
  if (req.method !== 'GET' || !(page || HOSTS.includes(url.hostname))) return;
  const key = page ? url.origin + url.pathname : req;
  const cache = caches.open(CACHE);
  const fresh = fetch(req).then(async (res) => {
    if (res.ok || res.type === 'opaque') await (await cache).put(key, res.clone());
    return res;
  });
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(cache.then((c) => c.match(key)).then((hit) => hit || fresh));
});
