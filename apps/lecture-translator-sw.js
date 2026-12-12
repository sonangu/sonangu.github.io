/* 강의실 양방향 실시간 통역기 — 서비스 워커 (앱 셸 캐시)
 *
 *  - 앱 셸(HTML·manifest·아이콘)만 캐시한다. AI 제공자 API(api.openai.com·
 *    generativelanguage.googleapis.com) 등 외부 API 요청은 가로채지 않고
 *    그대로 네트워크로 통과시킨다.
 *  - HTML은 network-first(새 배포가 바로 반영), 아이콘·manifest는
 *    cache-first + 백그라운드 갱신.
 *  - 버전을 올리면(CACHE) 예전 캐시는 activate에서 지운다.
 */
'use strict';

var CACHE = 'lt-shell-v10';
var SHELL = [
  '/apps/lecture-translator.html',
  '/apps/lecture-translator-manifest.webmanifest',
  '/apps/icons/icon-192.png',
  '/apps/icons/icon-512.png',
  '/apps/icons/maskable-192.png',
  '/apps/icons/maskable-512.png',
  '/apps/icons/apple-touch-icon-180.png'
];
var FONT_HOSTS = ['fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      // 하나가 실패해도 설치는 계속한다.
      return Promise.all(SHELL.map(function (url) {
        return cache.add(new Request(url, { cache: 'reload' })).catch(function () {});
      }));
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        return k !== CACHE ? caches.delete(k) : null;
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

function isShell(url) {
  return url.pathname === '/apps/lecture-translator.html' ||
         url.pathname === '/apps/' ||
         url.pathname === '/apps/lecture-translator-manifest.webmanifest' ||
         url.pathname.indexOf('/apps/icons/') === 0;
}

function putCache(request, response) {
  // 불투명(opaque) 응답(외부 웹폰트)도 저장해 오프라인에서 글꼴이 유지되게 한다.
  if (!response || (response.status !== 200 && response.type !== 'opaque')) return response;
  var copy = response.clone();
  caches.open(CACHE).then(function (cache) { cache.put(request, copy); }).catch(function () {});
  return response;
}

/* 네트워크 먼저, 실패하면(오프라인) 캐시 */
function networkFirst(request) {
  return fetch(request).then(function (res) {
    return putCache(request, res);
  }).catch(function () {
    return caches.match(request).then(function (hit) {
      return hit || caches.match('/apps/lecture-translator.html');
    });
  });
}

/* 캐시 먼저, 뒤에서 갱신(stale-while-revalidate) */
function cacheFirst(request) {
  return caches.match(request).then(function (hit) {
    var net = fetch(request).then(function (res) { return putCache(request, res); }).catch(function () { return null; });
    return hit || net.then(function (r) { return r || Response.error(); });
  });
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;               // API의 POST는 손대지 않는다(Gemini·OpenAI 호출 모두 통과)

  var url = new URL(req.url);

  if (url.origin !== self.location.origin) {
    // 웹폰트만 캐시하고, 그 밖의 외부 요청(api.openai.com·generativelanguage.googleapis.com 등)은 그대로 통과
    if (FONT_HOSTS.indexOf(url.hostname) !== -1) {
      event.respondWith(cacheFirst(req));
    }
    return;
  }

  if (req.mode === 'navigate') {
    // 우리 앱 페이지만 다룬다(다른 /apps/ 페이지는 건드리지 않음)
    if (isShell(url)) event.respondWith(networkFirst(req));
    return;
  }

  if (isShell(url)) {
    event.respondWith(cacheFirst(req));
  }
});
