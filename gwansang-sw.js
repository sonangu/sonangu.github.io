/* 관상 분석실(gwansang.html) 전용 서비스 워커 — 안드로이드 크롬·삼성 인터넷에서
   '앱으로 설치'(WebAPK)가 되도록 하는 파일입니다.
   - 다루는 범위: /gwansang 으로 시작하는 같은 주소의 GET 요청만. 홈페이지 다른 페이지와
     외부 API(Google Gemini·Apps Script) 요청은 respondWith를 하지 않고 그대로 네트워크로 보냅니다.
   - 전략: network-first — 온라인일 때는 늘 최신 파일을 받아 오고, 오프라인일 때만 캐시로 엽니다.
     (gwansang.html은 자주 고치므로 캐시 우선이면 옛 화면이 남습니다.) */
'use strict';

var CACHE = 'gwansang-v1';
var SHELL = [
  '/gwansang.html',
  '/gwansang-manifest.json',
  '/gwansang-icon-32.png',
  '/gwansang-icon-180.png',
  '/gwansang-icon-192.png',
  '/gwansang-icon-512.png'
];

function inAppScope(url) {
  return url.origin === self.location.origin && url.pathname.indexOf('/gwansang') === 0;
}

/* 설치: 앱 껍데기(HTML·manifest·아이콘)를 미리 받아 둔다. 하나가 실패해도 설치는 계속한다. */
self.addEventListener('install', function (e) {
  e.waitUntil(
    caches.open(CACHE).then(function (c) {
      return Promise.all(SHELL.map(function (u) {
        return c.add(new Request(u, { cache: 'reload' })).catch(function () {});
      }));
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

/* 활성화: 예전 버전 캐시만 지우고(다른 앱 캐시는 건드리지 않음) 바로 화면을 장악한다. */
self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        if (k !== CACHE && k.indexOf('gwansang-') === 0) return caches.delete(k);
        return null;
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener('message', function (e) {
  if (e.data && e.data.type === 'SKIP_WAITING') self.skipWaiting();
});

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (!req || req.method !== 'GET') return;
  var url;
  try { url = new URL(req.url); } catch (err) { return; }
  if (!inAppScope(url)) return;              // 관상 앱 밖은 손대지 않는다
  if (url.pathname === '/gwansang-sw.js') return;
  e.respondWith(networkFirst(req));
});

function networkFirst(req) {
  return fetch(req).then(function (res) {
    if (res && res.status === 200 && res.type === 'basic') {
      var copy = res.clone();
      caches.open(CACHE).then(function (c) {
        return c.put(req, copy);
      }).catch(function () {});
    }
    return res;
  }).catch(function () {
    return caches.match(req, { ignoreSearch: true }).then(function (hit) {
      if (hit) return hit;
      if (req.mode === 'navigate') return caches.match('/gwansang.html');
      return new Response('', { status: 504, statusText: 'offline' });
    });
  });
}
