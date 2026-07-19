/* Apex 数学满分引擎 — Service Worker
 * 职责：让应用可「安装为独立 App」并支持离线使用。
 *   - 导航请求：网络优先，失败回退到缓存的 App 外壳 / 离线页
 *   - /static 静态资源：缓存优先，回源后顺手更新缓存
 *   - /api 动态数据：永不缓存，始终走网络
 */

const VERSION = 'apex-pwa-v1';
const SHELL_CACHE = `${VERSION}-shell`;
const STATIC_CACHE = `${VERSION}-static`;

// 首次安装时预缓存的核心外壳资源。
const PRECACHE = [
  '/',
  '/offline.html',
  '/static/css/apex.css',
  '/static/js/app.js',
  '/static/vendor/katex.min.css',
  '/static/vendor/katex.min.js',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  '/manifest.webmanifest',
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    try {
      const cache = await caches.open(SHELL_CACHE);
      await cache.addAll(PRECACHE);
    } catch (_) {
      /* 预缓存任一资源失败都不应阻断安装（例如离线首装） */
    }
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(
      keys
        .filter((k) => !k.startsWith(VERSION))
        .map((k) => caches.delete(k)),
    );
    await self.clients.claim();
  })());
});

// 主线程发来「立即应用新版本」指令时，跳过等待。
self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  // 跨域或非本站资源不处理。
  if (url.origin !== self.location.origin) return;
  // 动态 API 永远走网络，保证数据新鲜。
  if (url.pathname.startsWith('/api/')) return;

  // 导航：网络优先，失败回退缓存外壳，再失败回退离线页。
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      try {
        const fresh = await fetch(req);
        const cache = await caches.open(SHELL_CACHE);
        cache.put('/', fresh.clone()).catch(() => {});
        return fresh;
      } catch (_) {
        const cached = await caches.match('/');
        return cached || caches.match('/offline.html');
      }
    })());
    return;
  }

  // 静态资源：缓存优先，顺便更新。
  if (url.pathname.startsWith('/static/')) {
    event.respondWith((async () => {
      const cached = await caches.match(req);
      if (cached) {
        // 后台悄悄刷新缓存。
        fetch(req)
          .then((fresh) => {
            if (fresh && fresh.ok) {
              caches.open(STATIC_CACHE).then((c) => c.put(req, fresh.clone()));
            }
          })
          .catch(() => {});
        return cached;
      }
      try {
        const fresh = await fetch(req);
        if (fresh && fresh.ok) {
          const cache = await caches.open(STATIC_CACHE);
          cache.put(req, fresh.clone()).catch(() => {});
        }
        return fresh;
      } catch (err) {
        return Response.error();
      }
    })());
  }
});
