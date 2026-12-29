/* yslee.pe.kr 익명 유입경로 집계 (2026-12-29, build.py가 생성 — 직접 고치지 말 것)
   - 쿠키·IP 주소·전체 쿼리스트링·사용자 식별자 없음.
   - document.referrer의 호스트 이름만 정해진 버킷(source)으로 분류해 보내고,
     현재 페이지는 경로(pathname)만 보낸다.
   - 자동화 브라우저(navigator.webdriver === true)는 보내지 않는다.
   - 실패(광고 차단·오프라인·구버전 서버)는 조용히 무시한다. */
(function () {
  var API = 'https://script.google.com/macros/s/AKfycbwlbVkWp7bvusaxoPKDwKhcPy60jMCJdYJckjJzIIs96UgjEZZMu4ZRg68uqQgHNY5O/exec';
  if (navigator && navigator.webdriver === true) return;
  if (!window.fetch) return;

  function hostOf(u) {
    try { return new URL(u, location.href).hostname.toLowerCase().replace(/^www\./, ''); }
    catch (e) {
      var m = /^https?:\/\/([^\/?#:]+)/i.exec(u || '');
      return m ? m[1].toLowerCase().replace(/^www\./, '') : '';
    }
  }
  function endsWith(h, d) { return h === d || (h.length > d.length && h.slice(-(d.length + 1)) === '.' + d); }
  function classify(u) {
    var h = hostOf(u);
    if (!h) return 'direct';
    if (endsWith(h, 'yslee.pe.kr')) return 'internal';
    if (/^scholar\.google\./.test(h)) return 'scholar';
    if (/(^|\.)google\.[a-z]{2,3}(\.[a-z]{2})?$/.test(h)) return 'google';
    if (endsWith(h, 'naver.com') || endsWith(h, 'naver.me')) return 'naver';
    if (endsWith(h, 'daum.net')) return 'daum';
    if (endsWith(h, 'bing.com')) return 'bing';
    if (/(^|\.)yahoo\./.test(h)) return 'yahoo';
    if (endsWith(h, 'duckduckgo.com')) return 'duckduckgo';
    if (endsWith(h, 'kci.go.kr')) return 'kci';
    if (endsWith(h, 'riss.kr')) return 'riss';
    if (endsWith(h, 'orcid.org')) return 'orcid';
    if (endsWith(h, 'linkedin.com') || h === 'lnkd.in') return 'linkedin';
    if (endsWith(h, 'youtube.com') || h === 'youtu.be') return 'youtube';
    if (endsWith(h, 'facebook.com') || endsWith(h, 'fb.com') || h === 'fb.me') return 'facebook';
    if (endsWith(h, 'x.com') || endsWith(h, 'twitter.com') || h === 't.co') return 'x';
    if (endsWith(h, 'instagram.com')) return 'instagram';
    if (endsWith(h, 'threads.net') || endsWith(h, 'threads.com')) return 'threads';
    if (endsWith(h, 'kakao.com') || endsWith(h, 'kakaotalk.com') || h === 'kakao.link' || h === 'kko.to') return 'kakaotalk';
    var safe = h.replace(/[^a-z0-9.\-]/g, '').replace(/^\.+|\.+$/g, '').slice(0, 60);
    return (safe && safe.indexOf('.') > 0) ? 'other:' + safe : 'direct';
  }

  var ref = 'direct';
  try { if (document.referrer) ref = classify(document.referrer); } catch (e) {}

  var path = String(location.pathname || '/').replace(/\/{2,}/g, '/');
  if (path.charAt(0) !== '/') path = '/' + path;
  if (path.length > 120) path = path.slice(0, 120);

  /* 메인 페이지(index·en·zh)에는 #statVisits가 있다. site_visits는 예전처럼
     브라우저 세션당 1회만 올리고(첫 방문은 action=visit), 그 밖의 페이지 열람은
     RefLog에만 남긴다(action=ref). */
  var main = !!document.getElementById('statVisits');
  var doVisit = false;
  if (main) {
    var seen = false;
    try { if (sessionStorage.getItem('ys-visit-counted')) seen = true; } catch (e) {}
    if (!seen) {
      try { sessionStorage.setItem('ys-visit-counted', '1'); } catch (e) {}
      doVisit = true;
    }
  }
  var q = (doVisit ? '?action=visit' : '?action=ref')
        + '&ref=' + encodeURIComponent(ref)
        + '&path=' + encodeURIComponent(path);
  fetch(API + q, { keepalive: true })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (!d || !d.ok) return;
      if (main && typeof d.visits === 'number') {
        var v = document.getElementById('statVisits');
        if (v) {
          try { v.textContent = Number(d.visits).toLocaleString(document.documentElement.lang === 'ko' ? 'ko-KR' : document.documentElement.lang); }
          catch (e) { v.textContent = String(d.visits); }
        }
      }
    })
    .catch(function () {});
})();
