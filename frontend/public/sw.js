// PULSEROUTE Offline-First Emergency PWA Service Worker (Static Shell ONLY)
// SECURITY & PRIVACY RULES:
// - NEVER caches /api/* requests, /emergency-pass/* tokenized links, auth responses, or private medical records.
// - Caches ONLY same-origin static shell assets so the Emergency screen, instructions & opt-in card open offline.
const CACHE_NAME = 'pulseroute-shell-v2';
const SHELL_URLS = [
  '/',
  '/index.html',
  '/emergency',
  '/emergency-offline',
  '/manifest.webmanifest',
  '/icon.svg',
];

function isBlockedFromCache(request, url) {
  if (request.method !== 'GET') return true;
  if (url.origin !== self.location.origin) return true;
  if (url.pathname.startsWith('/api/')) return true;
  if (url.pathname.startsWith('/emergency-pass/')) return true;
  if (url.searchParams.has('token')) return true;
  if (request.headers && request.headers.get('authorization')) return true;
  return false;
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.all(
        SHELL_URLS.map((u) =>
          cache.add(new Request(u, { cache: 'reload' })).catch(() => {})
        )
      )
    )
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (isBlockedFromCache(event.request, url)) {
    return;
  }

  // Navigation requests: network-first, falling back to cached app shell so
  // /emergency-offline and /emergency load cleanly without internet.
  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put('/index.html', copy)).catch(() => {});
          }
          return res;
        })
        .catch(() =>
          caches.match(event.request).then((hit) => hit || caches.match('/emergency-offline') || caches.match('/index.html'))
        )
    );
    return;
  }

  // Same-origin static assets (JS, CSS, SVG, fonts, manifest): network-first with cache fallback
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res && res.ok) {
          const cc = (res.headers.get('cache-control') || '').toLowerCase();
          if (!cc.includes('no-store') && !cc.includes('private')) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy)).catch(() => {});
          }
        }
        return res;
      })
      .catch(() => caches.match(event.request))
  );
});
