#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이용승 교수 홈페이지 정적 빌드.

    1) index.template.html + data/publications.json  →  index.html
    2) 논문·이슈브리프·저서마다 개별 페이지           →  p/{id}.html  (+ 공용 스타일 p/detail.css)
    3) curation.template.html + data/curations.json   →  curation.html (추천 글 · 큐레이션)
    4) 메인 + 앱 + 해설 글 + 대표 PDF + 개별 페이지 전부  →  sitemap.xml
    5) AI 크롤러·AI 비서용 텍스트                      →  llms.txt (llmstxt.org 규격) · llms-full.txt (전체 서지·초록)

정적 사이트입니다. (Supabase 연동은 2026-11-21 취소되어 코드에서 제거됨)

발표자료(슬라이드) 연결 — publications.json 항목에 선택 필드로 붙인다. 없으면 버튼이 나오지 않는다.
    "slidesPdf": "papers/slides/<slug>-ko.pdf"   # 사이트에 올린 발표자료 PDF (메인 행·개별 페이지에 PPT 버튼)
    "slidesUrl": "https://…"                      # 외부 링크(Drive 공유·NotebookLM 등) — slidesPdf가 없을 때만 쓰임

추천 글 항목(data/curations.json의 items 배열) 한 항목의 형식:
    {
      "id": "slug",                       # 카드 앵커(선택)
      "date": "2026-11-26",               # 게시·선별 날짜(정렬 기준, 최신이 위)
      "title": {"ko": "…", "en": "…", "zh": "…"},   # 문자열 한 개만 줘도 됨
      "source": "출처 매체·블로그",
      "author": "저자(선택)",
      "url": "https://…",                 # 원문 바로가기
      "quote": {"ko": "…"},              # Glasp 하이라이트 인용(선택)
      "note":  {"ko": "…"},              # 교수님 한 줄 평
      "lang": "ko",                       # 원문 언어 배지(선택)
      "tags": ["다문화주의"]              # 주제 칩(선택)
    }
"""
import datetime
import html as htmllib
import json
import pathlib
import re
import urllib.parse

BASE = pathlib.Path(__file__).parent
SITE = "https://yslee.pe.kr"
KST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(KST).strftime("%Y-%m-%d")

STATS_API = ("https://script.google.com/macros/s/"
             "AKfycbwlbVkWp7bvusaxoPKDwKhcPy60jMCJdYJckjJzIIs96UgjEZZMu4ZRg68uqQgHNY5O/exec")

# 익명 유입경로 집계 스크립트 — build.py가 assets/ref-track.js로 내보낸다(2026-12-29).
# 문서(referrer)의 호스트만 버킷으로 분류하고 현재 경로(pathname)만 보낸다.
# 쿠키·IP·전체 쿼리스트링·식별자 없음. navigator.webdriver 자동화 브라우저는 제외.
REF_TRACK_JS = r"""/* yslee.pe.kr 익명 유입경로 집계 (2026-12-29, build.py가 생성 — 직접 고치지 말 것)
   - 쿠키·IP 주소·전체 쿼리스트링·사용자 식별자 없음.
   - document.referrer의 호스트 이름만 정해진 버킷(source)으로 분류해 보내고,
     현재 페이지는 경로(pathname)만 보낸다.
   - 자동화 브라우저(navigator.webdriver === true)는 보내지 않는다.
   - 실패(광고 차단·오프라인·구버전 서버)는 조용히 무시한다. */
(function () {
  var API = '%%STATS_API%%';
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
"""


def write_ref_track():
    out = BASE / "assets" / "ref-track.js"
    out.write_text(REF_TRACK_JS.replace("%%STATS_API%%", STATS_API), encoding="utf-8")
    return out

APPS = [
    ("apps/big-concept-compass.html", "0.7"),
    ("apps/power-duty-freedom.html", "0.7"),
    ("apps/what-is-justice.html", "0.7"),
    ("apps/eastern-classics-counsel.html", "0.6"),   # 2026-12-02 sitemap 누락 보완
    ("apps/lecture-translator.html", "0.7"),         # 2026-12-12 연구 App 09번
]

# 해설 글 — 손으로 쓴 정적 페이지(빌드 산출물 아님). 사이트맵에만 빌드가 싣는다.
# 2026-12-11 영문판(guides/*-en.html) 6편 추가 — 한국어판과 hreflang 교차 링크.
GUIDES = [
    ("guides/fake-news.html", "0.8"),
    ("guides/poly-convivialism.html", "0.8"),
    ("guides/relational-citizenship.html", "0.8"),   # 2026-12-11
    ("guides/us-local-immigration.html", "0.8"),     # 2026-12-11
    ("guides/study-abroad-capital.html", "0.8"),    # 2026-12-21
    ("guides/migrant-suffrage.html", "0.8"),         # 2026-12-11
    ("guides/cultural-rights.html", "0.8"),          # 2026-12-22
    ("guides/refugee-family.html", "0.8"),           # 2026-12-22
    ("guides/nation-nationalism.html", "0.8"),       # 2026-12-22
    ("guides/politics-violence.html", "0.8"),        # 2026-12-22
    ("guides/multicultural-receptivity.html", "0.8"),  # 2026-12-11
    ("guides/who-is-refugee.html", "0.8"),           # 2026-12-17
    ("guides/north-korean-migrants.html", "0.8"),    # 2026-12-24
    # 2026-12-29 해설 글 4편 — 「이주민 지역사회통합과 주민권의 기능」·「한국 사회의 다문화와 ‘반’ 다문화 현상」·「이주민 사회자본에 관한 연구」·「다문화시대의 시민권 아포리아」
    ("guides/local-integration-denizenship.html", "0.8"),
    ("guides/gakushuin-anti-multiculturalism.html", "0.8"),
    ("guides/migrant-social-capital.html", "0.8"),
    ("guides/citizenship-aporia.html", "0.8"),
    # 2026-12-31 해설 글 — 「유학생 관련 명칭의 현황과 명칭 사용의 문제: 학술 논문의 제목을 중심으로」
    ("guides/student-naming.html", "0.8"),
    # 2026-12-31 해설 글 — 「사드와 한국의 국익」(『민족연구』 67호, 2016)
    ("guides/thaad-national-interest.html", "0.8"),
    # 2027-01-01 연구노트 — 「비자만 주면 지역에 남는가 — 2027년 광역형 비자 정식 시행이 남긴 질문」
    ("guides/regional-visa-2027.html", "0.8"),
    # 2026-12-30 연구노트 — 「지자체 조례가 이주노동자를 대하는 관점의 문제점」
    ("guides/note-2026-12-30-local-ordinance-migrant-workers.html", "0.8"),
    # 2026-12-29 연구노트 — 「언어 교육은 권리인가, 심사 문턱인가」
    ("guides/note-2026-12-29-language-education-right-or-hurdle.html", "0.8"),
    # 2026-12-28 연구노트 — 「같은 작업복을 입고도 왜 불안은 남는가」
    ("guides/note-2026-12-28-minimum-coexistence-conditions.html", "0.8"),
    # 2026-12-25 연구노트 — 「통보의무 면제와 난민 의무노동」
    ("guides/note-2026-12-25-notification-exemption.html", "0.8"),
    # 2026-12-23 연구노트 — 「출신국으로 긋는 ‘딱딱한 선’ 앞에서 흔들리는 ‘이미 시민’의 일상」
    ("guides/note-2026-12-23-hard-line-already-citizens.html", "0.8"),
    # 2026-12-21 연구노트 2편 — 「'31%의 함정'」·「기계적 처분과 일괄 배제 사이에서」
    ("guides/note-2026-12-21-uk-31percent.html", "0.8"),
    ("guides/note-2026-12-21-court-student-crackdown.html", "0.8"),
    # 2026-12-21 전남대 학술회의 발표 연구노트 — 「정주를 막는 원칙, 쌓여 온 예외」
    ("guides/note-2026-12-21-migration-20years.html", "0.8"),
    # 2026-12-18 두 번째 연구노트 — 「보호 폐기 전에 물어야 할 것」
    ("guides/note-2026-12-18-membership-protection.html", "0.8"),
    # 2026-12-16 첫 연구노트(당시 [칼럼]) — 2026-12-17 비노출 뒤 2026-12-18 [연구노트]로 복구
    ("guides/column-2026-12-16-contribution-stay.html", "0.8"),
    ("guides/fake-news-en.html", "0.8"),             # 2026-12-11 영문판
    ("guides/poly-convivialism-en.html", "0.8"),
    ("guides/relational-citizenship-en.html", "0.8"),
    ("guides/us-local-immigration-en.html", "0.8"),
    ("guides/study-abroad-capital-en.html", "0.8"),  # 2026-12-21 영문판
    ("guides/migrant-suffrage-en.html", "0.8"),
    ("guides/cultural-rights-en.html", "0.8"),       # 2026-12-22 영문판
    ("guides/refugee-family-en.html", "0.8"),
    ("guides/nation-nationalism-en.html", "0.8"),
    ("guides/politics-violence-en.html", "0.8"),
    ("guides/multicultural-receptivity-en.html", "0.8"),
    ("guides/who-is-refugee-en.html", "0.8"),        # 2026-12-17 영문판
    ("guides/north-korean-migrants-en.html", "0.8"),  # 2026-12-24 영문판
    # 2026-12-29 해설 글 4편 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/local-integration-denizenship-en.html", "0.8"),
    ("guides/gakushuin-anti-multiculturalism-en.html", "0.8"),
    ("guides/migrant-social-capital-en.html", "0.8"),
    ("guides/citizenship-aporia-en.html", "0.8"),
    # 2026-12-31 해설 글 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/student-naming-en.html", "0.8"),
    # 2026-12-31 해설 글 영문판 — 「사드와 한국의 국익」
    ("guides/thaad-national-interest-en.html", "0.8"),
    # 2027-01-01 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/regional-visa-2027-en.html", "0.8"),
    # 2026-12-30 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/note-2026-12-30-local-ordinance-migrant-workers-en.html", "0.8"),
    # 2026-12-29 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/note-2026-12-29-language-education-right-or-hurdle-en.html", "0.8"),
    # 2026-12-28 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/note-2026-12-28-minimum-coexistence-conditions-en.html", "0.8"),
    # 2026-12-25 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/note-2026-12-25-notification-exemption-en.html", "0.8"),
    # 2026-12-23 연구노트 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/note-2026-12-23-hard-line-already-citizens-en.html", "0.8"),
    # 2026-12-21 연구노트 4편 영문판 — 한국어판과 hreflang 교차 링크
    ("guides/column-2026-12-16-contribution-stay-en.html", "0.8"),
    ("guides/note-2026-12-18-membership-protection-en.html", "0.8"),
    ("guides/note-2026-12-21-uk-31percent-en.html", "0.8"),
    ("guides/note-2026-12-21-court-student-crackdown-en.html", "0.8"),
    ("guides/note-2026-12-21-migration-20years-en.html", "0.8"),
]

# 한국어판 ↔ 영문판 짝 — 사이트맵 xhtml:link(hreflang)과 영문 홈 카드 링크에 쓴다.
GUIDE_SLUGS = ["fake-news", "poly-convivialism", "relational-citizenship",
               "us-local-immigration", "migrant-suffrage", "multicultural-receptivity",
               "who-is-refugee", "study-abroad-capital",
               "cultural-rights", "refugee-family", "nation-nationalism", "politics-violence",  # 2026-12-22
               # 2026-12-21 연구노트 4편 영문판
               "column-2026-12-16-contribution-stay",
               "note-2026-12-18-membership-protection",
               "note-2026-12-21-uk-31percent",
               "note-2026-12-21-court-student-crackdown",
               "note-2026-12-21-migration-20years",
               "note-2026-12-23-hard-line-already-citizens",  # 2026-12-23
               "north-korean-migrants",  # 2026-12-24
               "note-2026-12-25-notification-exemption",  # 2026-12-25
               "note-2026-12-28-minimum-coexistence-conditions",  # 2026-12-28
               "note-2026-12-29-language-education-right-or-hurdle",  # 2026-12-29
               "note-2026-12-30-local-ordinance-migrant-workers",  # 2026-12-30
               "local-integration-denizenship",  # 2026-12-29 해설
               "gakushuin-anti-multiculturalism",  # 2026-12-29 해설
               "migrant-social-capital",  # 2026-12-29 해설
               "citizenship-aporia",  # 2026-12-29 해설
               "student-naming",  # 2026-12-31 해설
               "thaad-national-interest",  # 2026-12-31 해설
               "regional-visa-2027"]  # 2027-01-01 연구노트
GUIDE_ALTERNATES = {}
for _slug in GUIDE_SLUGS:
    GUIDE_ALTERNATES["guides/%s.html" % _slug] = "guides/%s-en.html" % _slug
    GUIDE_ALTERNATES["guides/%s-en.html" % _slug] = "guides/%s.html" % _slug

# 대표 PDF — 논문 페이지(p/{id}.html)가 내부 링크로 걸고 있는 원문 PDF 가운데
# 검색엔진이 직접 발견하도록 사이트맵에 함께 싣는 대표작 (2026-12-04 교수님 승인).
# 구글이 PDF를 "알 수 없는 URL"로 잡아 sitemap 색인 경로를 열어 준 것이다.
PDFS = [
    ("papers/poly-coexistence-ko.pdf", "0.8"),   # 2026-12-01 텍스트 복구판(다공존주의 국문)
    ("papers/poly-coexistence-en.pdf", "0.8"),
    ("papers/poly-coexistence-zh.pdf", "0.8"),
    ("papers/book-review-compatriots-ko.pdf", "0.6"),   # 2026-12-08 서평(현대사회와 다문화 5(1))
    ("papers/slides/2026-12-21-migration-20years-ko.pdf", "0.6"),   # 2026-12-21 전남대 발표 자료(국문)
    ("papers/slides/2026-12-21-migration-20years-en.pdf", "0.6"),   # 2026-12-21 전남대 발표 자료(영문)
]

GRADE_EN = {
    "KCI 등재": "KCI-indexed", "KCI 등재후보": "KCI candidate", "일반논문": "Article",
    "국제학술지": "International journal", "저서(공저)": "Co-authored book",
    "교재(공저)": "Co-authored textbook", "이슈브리프": "Issue brief",
    "박사학위논문": "Doctoral dissertation", "서평": "Book review",
}

# 개별 페이지 메타 키워드용 주제 사전 — 제목·초록에 실제로 나오는 말만 붙인다.
TOPIC_MAP = [
    ("다문화수용성", "다문화 수용성"),
    ("수용성", "다문화 수용성"),
    ("다문화", "다문화주의"),
    ("이민", "이민정책"),
    ("이주", "이주·이민"),
    ("통합", "사회통합"),
    ("시민권", "시민권"),
    ("주민권", "주민권"),
    ("성원", "성원권"),
    ("난민", "난민"),
    ("민족", "민족주의"),
    ("유학생", "유학생"),
    ("가짜뉴스", "가짜뉴스"),
    ("안보", "인간안보"),
    ("정의", "정의란 무엇인가"),
    ("권력", "권력·의무·자유"),
    ("빅컨셉", "빅컨셉"),
    ("교육", "다문화교육"),
    ("한국어", "한국어교육"),
    ("미국", "미국 이민정책"),
    ("호주", "호주 다문화주의"),
    ("퀘벡", "퀘벡"),
    ("사드", "사드"),
    ("정치", "정치"),
    ("폭력", "폭력"),
    ("윤리", "시민윤리"),
    ("공존", "공존"),
]

KIND_KO = {"article": "논문", "brief": "이슈브리프", "book": "저서", "dissertation": "박사학위논문",
           "review": "서평"}
KIND_EN = {"article": "Journal article", "brief": "Issue brief", "book": "Book",
           "dissertation": "Doctoral dissertation", "review": "Book review"}
KIND_ZH = {"article": "论文", "brief": "议题简报", "book": "著作", "dissertation": "博士学位论文",
           "review": "书评"}

# ── 언어별 페이지 (2026-12-01) ────────────────────────────────────────────────
# index.html(ko)과 함께 en.html·zh.html을 정적 HTML로 만든다. 화면 문구는
# data/i18n.json(ko/en/zh) 하나를 JS와 빌드가 같이 쓰고, 논문·저서·강의 목록은
# 빌드가 초기 HTML에 그대로 실어 검색엔진이 언어별 페이지를 따로 색인하게 한다.
LANGS = ("ko", "en", "zh")
LANG_TAG = {"ko": "ko", "en": "en", "zh": "zh-Hans"}
LANG_OG = {"ko": "ko_KR", "en": "en_US", "zh": "zh_CN"}
LANG_PAGE = {"ko": SITE + "/", "en": SITE + "/en.html", "zh": SITE + "/zh.html"}
LANG_FILE = {"ko": "index.html", "en": "en.html", "zh": "zh.html"}
HREFLANG = [("ko", SITE + "/"), ("en", SITE + "/en.html"),
            ("zh-Hans", SITE + "/zh.html"), ("x-default", SITE + "/")]

I18N = json.loads((BASE / "data" / "i18n.json").read_text(encoding="utf-8"))
TEACH = json.loads((BASE / "data" / "teaching.json").read_text(encoding="utf-8"))

# Supabase 공개 설정(2026-12-18) — url·publishable(anon) 키만 들어 있는 공개 파일이다.
SUPABASE = {}
try:
    SUPABASE = json.loads((BASE / "data" / "supabase.json").read_text(encoding="utf-8"))
except Exception:
    SUPABASE = {}
SB_URL = str(SUPABASE.get("url") or "")
SB_ANON = str(SUPABASE.get("anon_key") or "")
QL_I18N = {}   # build 시 data/quicklinks.json에서 채운다(바로가기 기관명)

# 사람·사이트 이름의 언어별 표기 — 메타·JSON-LD alternateName에 함께 싣는다.
NAMES = [
    "Yongseung Lee", "Yong-Seung Lee", "Lee Yongseung", "Lee, Yongseung",
    "이용승", "이용승 교수", "대구대 이용승", "李容承", "李容承教授",
]
KNOWS = {
    "ko": ["다문화주의", "다문화정책", "이민정책", "시민권", "지방이민정책", "정주", "이주민",
           "외국인노동자", "이주노동자", "결혼이주민", "북한이탈주민", "유학생", "난민", "주민권",
           "사회통합", "이주민 통합", "다문화 수용성", "성원권", "지역 정주형 이민정책",
           "관계적 시민권", "민족주의", "행위자 연결망 이론(ANT)", "다문화교육", "한국어교육"],
    "en": ["migration studies", "immigration policy", "South Korea immigration policy",
           "immigration policy in South Korea", "multiculturalism", "multiculturalism in South Korea",
           "multicultural policy", "multicultural receptivity", "migrant integration",
           "migrant integration in Korea", "social integration", "citizenship", "denizenship",
           "membership", "relational citizenship", "local immigration policy",
           "foreign residents in South Korea", "non-citizen voting rights", "migrant suffrage",
           "poly-convivialism", "marriage migrants", "migrant workers", "North Korean defectors",
           "refugees", "international students", "nationalism", "actor-network theory", "ANT",
           "ontological turn", "fake news", "Korean politics", "multicultural education"],
    "zh": ["移民研究", "移民政策", "多元文化主义", "多元文化政策", "多元文化接受性", "移民融合",
           "社会整合", "公民权", "居民权", "成员权", "关系性公民权", "地方移民政策",
           "婚姻移民", "移工", "脱北者", "难民", "留学生", "民族主义", "行动者网络理论", "ANT",
           "假新闻", "韩国政治", "多元文化教育"],
}
SITE_NAME = {"ko": "이용승", "en": "Yongseung Lee", "zh": "李容承"}


def esc(s):
    return htmllib.escape("" if s is None else str(s), quote=True)


def esc_js(s):
    """메인 페이지 JS의 esc()와 같은 규칙(& < > ")."""
    return ("" if s is None else str(s)).replace("&", "&amp;").replace("<", "&lt;") \
        .replace(">", "&gt;").replace('"', "&quot;")


def tr(lang, key):
    """data/i18n.json에서 문구 하나 — 없는 언어는 한국어로 대체."""
    v = I18N.get(lang, {}).get(key)
    if v is None:
        v = (QL_I18N.get(lang) or {}).get(key)
    return I18N["ko"].get(key, key) if v is None else v


PAGER_KEYS = ("page.home", "page.pubs", "page.books", "page.curation", "page.apps", "page.contact",
              "pager.prev", "pager.next", "autonav.on", "autonav.off", "autonav.msg",
              "autonav.cancel", "autonav.now", "autonav.hint", "autonav.goto", "autonav.close")


def pager_texts(lang):
    """화면 전환 모듈(#pagingScript)에 넣는 언어별 문구 — 메인 스크립트와 분리되어 있다."""
    d = {k: tr(lang, k) for k in PAGER_KEYS}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def pages_txt(p, lang):
    """'360쪽' 같은 분량 표기를 영어 pp./중국어 页로."""
    s = p.get("pages") or ""
    if lang == "ko" or not s:
        return s
    m = re.match(r"^(\d+)\s*쪽$", s)
    if m:
        return ("%s pp." % m.group(1)) if lang == "en" else ("%s页" % m.group(1))
    return s


def blank_none(v):
    return "" if v is None else str(v)


def cite_of(p):
    """메인 페이지 citationOf()와 같은 규칙으로 만든 인용 문구."""
    authors = ", ".join(p.get("a") or [])
    out = "%s (%s). " % (authors, p["year"])
    if p.get("kind") == "book":
        out += "『%s』. %s" % (p["t"], p.get("v") or "")
        if p.get("vol"):
            out += ", %s" % p["vol"]
        out += "."
        if p.get("isbn"):
            out += " ISBN %s." % p["isbn"]
    elif p.get("kind") == "brief":
        out += "%s. %s" % (p["t"], p.get("v") or "")
        if p.get("vol"):
            out += " %s" % p["vol"]
        out += "."
        if p.get("doi"):
            out += " https://doi.org/%s" % p["doi"]
    else:
        out += "%s. %s" % (p["t"], p.get("v") or "")
        if p.get("vol"):
            vol = p["vol"] if "(" in p["vol"] else "(%s)" % p["vol"]
            out += ", %s" % vol
        if p.get("pages"):
            out += ", %s" % re.sub(r"[–—]", "-", p["pages"])
        out += "."
        if p.get("doi"):
            out += " https://doi.org/%s" % p["doi"]
    return re.sub(r"\s+", " ", out).strip()


def topic_tags(p):
    hay = " ".join([p.get("t") or "", p.get("te") or "", p.get("tz") or "",
                    p.get("abs") or "", p.get("absEn") or ""])
    tags = []
    for trig, kw in TOPIC_MAP:
        if trig in hay and kw not in tags:
            tags.append(kw)
    return tags[:6]


TOPIC_EN = {
    "다문화 수용성": "multicultural receptivity", "다문화주의": "multiculturalism",
    "이민정책": "immigration policy", "이주·이민": "migration", "사회통합": "social integration",
    "시민권": "citizenship", "주민권": "denizenship", "성원권": "membership",
    "난민": "refugees", "민족주의": "nationalism", "유학생": "international students",
    "가짜뉴스": "fake news", "인간안보": "human security", "정의란 무엇인가": "justice",
    "권력·의무·자유": "power and freedom", "빅컨셉": "big concepts",
    "다문화교육": "multicultural education", "한국어교육": "Korean language education",
    "미국 이민정책": "US immigration policy", "호주 다문화주의": "Australian multiculturalism",
    "퀘벡": "Quebec", "정치": "politics", "폭력": "violence", "시민윤리": "civic ethics",
    "공존": "convivialism", "사드": "THAAD", "다문화": "multicultural",
}
TOPIC_ZH = {
    "다문화 수용성": "多元文化接受性", "다문화주의": "多元文化主义", "이민정책": "移民政策",
    "이주·이민": "移民", "사회통합": "社会整合", "시민권": "公民权", "주민권": "居民权",
    "성원권": "成员权", "난민": "难民", "민족주의": "民族主义", "유학생": "留学生",
    "가짜뉴스": "假新闻", "다문화교육": "多元文化教育", "한국어교육": "韩国语教育",
    "미국 이민정책": "美国移民政策", "호주 다문화주의": "澳大利亚多元文化主义",
    "공존": "共存", "정치": "政治", "정의란 무엇인가": "何谓正义", "빅컨셉": "大概念",
}


def keywords_of(p):
    """개별 페이지 keywords — 국·영·중 제목과 이름 변형까지 함께 싣는다."""
    tags = topic_tags(p)
    words = ["이용승", "이용승 교수", "대구대학교 이용승", "대구대학교 자유전공학부",
             "Yongseung Lee", "Yong-Seung Lee", "Lee Yongseung", "Lee, Yongseung",
             "李容承", "李容承教授", "Daegu University", "대구대학교",
             p["t"], p.get("te"), p.get("tz")]
    if p.get("v"):
        words.append(p["v"])
    if p.get("ve"):
        words.append(p["ve"])
    words += tags
    words += [TOPIC_EN[t] for t in tags if t in TOPIC_EN]
    words += [TOPIC_ZH[t] for t in tags if t in TOPIC_ZH]
    seen, out = set(), []
    for w in words:
        if w and w not in seen:
            seen.add(w)
            out.append(w)
    return ", ".join(out)


def desc_of(p):
    raw = re.sub(r"\s+", " ", (p.get("abs") or p.get("absEn") or "")).strip()
    if raw:
        if len(raw) <= 150:
            return raw
        cut = raw[:150]
        ends = list(re.finditer(r"[.?!。？！]", cut))
        if ends and ends[-1].end() > 60:
            return cut[:ends[-1].end()]
        return cut.rstrip() + "…"
    authors = ", ".join(p.get("a") or [])
    bits = [p["t"]]
    if authors:
        bits.append(authors)
    bits.append("%s년" % p["year"])
    if p.get("v"):
        bits.append(p["v"])
    return " · ".join(bits) + " — 이용승 교수(대구대학교 자유전공학부) %s." % KIND_KO.get(p["kind"], "글")


def pdf_entries(p):
    """(언어코드, href, 버튼 라벨, 집계 키) 목록."""
    out = []
    if p.get("pdf"):
        label = "한국어판 PDF" if p.get("pdfKoTrans") else "원문 PDF"
        out.append(("ko", p["pdf"], label, "paper:%s:ko" % p["id"]))
    if p.get("pdfEn"):
        label = "영문 원문 PDF" if p.get("pdfEnOriginal") else "영문판 PDF"
        out.append(("en", p["pdfEn"], label, "paper:%s:en" % p["id"]))
    if p.get("pdfZh"):
        out.append(("zh", p["pdfZh"], "중문판 PDF", "paper:%s:zh" % p["id"]))
    return out


def abs_url(href):
    """사이트 로컬 경로면 SITE+"/"+href, 외부 URL이면 그대로."""
    if re.match(r"^https?://", href or ""):
        return href
    return SITE + "/" + href


def ld_json(p, url):
    tags = topic_tags(p)
    authors = []
    for a in (p.get("a") or []):
        if "이용승" in a:
            authors.append({"@type": "Person", "name": "이용승",
                            "alternateName": ["Yongseung Lee", "Yong-Seung Lee",
                                              "Lee Yongseung", "李容承"],
                            "@id": SITE + "/#person"})
        else:
            authors.append({"@type": "Person", "name": a})
    pub = {"@type": "Organization", "name": p.get("v") or "대구대학교"}
    enc = []
    for code, href, label, key in pdf_entries(p):
        enc.append({
            "@type": "MediaObject",
            "name": label,
            "contentUrl": abs_url(href),
            "fileFormat": "application/pdf",
            "inLanguage": code,
        })
    node = {
        "@type": "Book" if p.get("kind") == "book" else "ScholarlyArticle",
        "@id": url + "#publication",
        "name": p["t"],
        "headline": p["t"],
        "url": url,
        "mainEntityOfPage": url,
        "inLanguage": "ko",
        "author": authors,
        "publisher": pub,
        "datePublished": "%s-%02d" % (p["year"], p["month"]) if p.get("month") else str(p["year"]),
        "keywords": tags,
    }
    alt = [x for x in (p.get("te"), p.get("tz")) if x]
    if alt:
        node["alternateName"] = alt
    if p.get("cover"):
        node["image"] = abs_url(p["cover"])
    if p.get("abs"):
        node["abstract"] = p["abs"]
    elif p.get("absEn"):
        node["abstract"] = p["absEn"]
    if p.get("kind") == "book":
        node["bookFormat"] = "https://schema.org/Paperback"
        if p.get("isbn"):
            node["isbn"] = p["isbn"]
        if p.get("pages"):
            node["numberOfPages"] = re.sub(r"[^0-9]", "", p["pages"]) or None
            if not node["numberOfPages"]:
                del node["numberOfPages"]
    else:
        node["isPartOf"] = {"@type": "Periodical", "name": p.get("v") or "",
                            "alternateName": p.get("ve") or p.get("v") or ""}
        if p.get("vol"):
            node["volumeNumber"] = p["vol"]
        if p.get("pages"):
            node["pagination"] = re.sub(r"[–—]", "-", p["pages"])
    ident = []
    if p.get("doi"):
        ident.append({"@type": "PropertyValue", "propertyID": "DOI", "value": p["doi"]})
    if p.get("kci"):
        ident.append({"@type": "PropertyValue", "propertyID": "KCI", "value": p["kci"]})
    if p.get("isbn"):
        ident.append({"@type": "PropertyValue", "propertyID": "ISBN", "value": p["isbn"]})
    if ident:
        node["identifier"] = ident
    same = []
    if p.get("doi"):
        same.append("https://doi.org/" + p["doi"])
    if p.get("kci"):
        same.append("https://www.kci.go.kr/kciportal/ci/sereArticleSearch/"
                    "ciSereArtiView.kci?sereArticleSearchBean.artiId=" + p["kci"])
    if same:
        node["sameAs"] = same
    if enc:
        node["encoding"] = enc
    node["keywords"] = tags + [TOPIC_EN[t] for t in tags if t in TOPIC_EN]
    graph = [node, {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "이용승 교수 홈페이지 / Yongseung Lee", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": p["t"], "item": url},
        ],
    }]
    out = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(out, ensure_ascii=False, indent=2).replace("</", "<\\/")


def related_items(p, items, n=4):
    me = set(topic_tags(p))
    scored = []
    for q in items:
        if q["id"] == p["id"]:
            continue
        shared = len(me & set(topic_tags(q)))
        scored.append((-shared, abs(q["year"] - p["year"]), -q["year"], q))
    scored.sort(key=lambda x: x[:3])
    return [x[3] for x in scored[:n]]


DETAIL_CSS = """/* 이용승 교수 홈페이지 — 논문·저서 개별 페이지 (build.py가 p/detail.css로 생성) */
:root{
  --bg:#FAF8F5; --surface:#FFFFFF; --ink:#22262A; --ink-2:#4A5057; --muted:#7E7A73;
  --line:#E8E1D6; --line-soft:#F0EAE1; --sage:#5F7767; --sage-2:#7C9484; --sage-soft:#EDF1EC;
  --terra:#A9613F; --terra-soft:#F8EEE7; --gold:#C0A16B;
  --shadow:0 1px 2px rgba(52,44,34,.04), 0 8px 24px rgba(52,44,34,.05);
  --max:820px;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{
  margin:0; background:var(--bg); color:var(--ink); line-height:1.78; letter-spacing:-.01em;
  font-family:"Noto Sans KR","Noto Sans SC",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  background-image:radial-gradient(1200px 600px at 78% -10%, #F3EDE2 0%, rgba(243,237,226,0) 60%),
                   radial-gradient(900px 500px at 6% 8%, #EFF3EE 0%, rgba(239,243,238,0) 55%);
  background-repeat:no-repeat;
}
h1,h2,h3{font-family:"Noto Serif KR","Noto Serif SC",Georgia,"Times New Roman",serif; font-weight:600; letter-spacing:-.02em}
a{color:inherit; text-decoration:none}
p{margin:0 0 1em}
.wrap{max-width:var(--max); margin:0 auto; padding:0 24px}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}

.topbar{border-bottom:1px solid var(--line-soft); background:rgba(250,248,245,.9)}
.topbar .wrap{display:flex; align-items:center; gap:16px; min-height:62px; flex-wrap:wrap; padding-top:8px; padding-bottom:8px}
.brand{font-family:"Noto Serif KR",Georgia,serif; font-size:18px; font-weight:600; white-space:nowrap}
.brand span{font-family:"Noto Sans KR",sans-serif; font-size:10.5px; letter-spacing:.12em; text-transform:uppercase; color:var(--muted); font-weight:500; margin-left:8px}
.topnav{margin-left:auto; display:flex; gap:14px; font-size:12.5px; color:var(--muted)}
.topnav a:hover{color:var(--sage)}

main{padding:44px 0 16px}
.pills{display:flex; flex-wrap:wrap; gap:7px; margin-bottom:16px}
.pill{font-size:11.5px; letter-spacing:.05em; padding:3px 10px; border-radius:999px; border:1px solid var(--line); color:var(--muted); background:var(--surface)}
.pill.grade{background:var(--sage-soft); border-color:#DCE5DC; color:#48604F}
.pill.kind{background:var(--terra-soft); border-color:#EFDDD2; color:#7A4630}
h1{font-size:clamp(24px,4vw,35px); line-height:1.42; margin:0 0 10px; word-break:keep-all}
.t-sub{margin:0 0 5px; font-size:15px; color:var(--muted); line-height:1.62; word-break:keep-all}
.t-sub.zh{font-size:14.5px}
.byline{margin:20px 0 0; padding-top:15px; border-top:1px solid var(--line-soft); font-size:14px; color:var(--ink-2); word-break:keep-all}
.byline .me{font-weight:600; color:var(--ink); border-bottom:1.5px solid #D9D0BE}
.byline em{font-style:normal; color:var(--muted)}

/* 상세 페이지 상단 — 실물 표지가 있는 저서는 표지 + 서지를 2단으로 */
.head{display:block}
.head.has-cover{display:grid; grid-template-columns:198px minmax(0,1fr); gap:30px; align-items:start}
.head .headmain{min-width:0}
figure.cover{margin:0}
figure.cover img{display:block; width:100%; height:auto; border-radius:4px 8px 8px 4px; background:#fff; box-shadow:0 1px 3px rgba(45,38,28,.12), 0 12px 30px rgba(45,38,28,.18)}
figure.cover .cover-zoom{display:block; width:100%; padding:0; border:0; background:none; cursor:zoom-in; border-radius:4px 8px 8px 4px; font:inherit; line-height:0}
figure.cover .cover-zoom:focus-visible{outline:2px solid var(--sage); outline-offset:3px}
figure.cover .cover-zoom img{pointer-events:none}

/* 표지 크게 보기 */
body.lb-open{overflow:hidden}
.lb{position:fixed; inset:0; z-index:90; display:flex; align-items:center; justify-content:center; padding:56px 20px 24px}
.lb[hidden]{display:none}
.lb-veil{position:absolute; inset:0; background:rgba(22,24,22,.86); -webkit-backdrop-filter:blur(4px); backdrop-filter:blur(4px); cursor:zoom-out}
.lb-fig{position:relative; margin:0; display:flex; flex-direction:column; align-items:center; gap:16px; max-width:min(92vw,760px); max-height:100%}
.lb-fig:focus{outline:none}
.lb-fig img{display:block; max-width:100%; max-height:calc(100vh - 170px); width:auto; height:auto; border-radius:4px 10px 10px 4px; background:#fff; box-shadow:0 26px 70px rgba(0,0,0,.5)}
.lb-fig figcaption{color:#fff; font-size:12.5px; text-align:center; line-height:1.65; max-width:min(90vw,620px); word-break:keep-all}
.lb-x{position:fixed; top:14px; right:14px; width:42px; height:42px; border-radius:50%; background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.3); color:#fff; font-size:22px; line-height:1; cursor:pointer; display:flex; align-items:center; justify-content:center; padding:0}
.lb-x:hover,.lb-x:focus-visible{background:rgba(255,255,255,.24); outline:none}
@media (max-width:560px){
  .lb{padding:58px 12px 16px}
  .lb-fig img{max-height:calc(100vh - 180px)}
}

.acts{display:flex; flex-wrap:wrap; gap:9px; margin:22px 0 8px; align-items:center}
a.pdflink, button.citebtn, a.ghostbtn{
  display:inline-flex; align-items:center; gap:6px; border:1px solid var(--line); background:#fff;
  border-radius:999px; padding:6px 13px 6px 8px; font:inherit; font-size:12.8px; font-weight:500;
  color:var(--ink-2); cursor:pointer; transition:background .16s ease,border-color .16s ease,color .16s ease;
}
a.pdflink .tagpdf{font-size:10px; letter-spacing:.06em; font-weight:700; color:var(--sage); background:var(--sage-soft); border-radius:4px; padding:1px 5px}
a.pdflink:hover, button.citebtn:hover, a.ghostbtn:hover{border-color:var(--sage-2); background:var(--sage-soft); color:var(--sage)}
a.pdflink.slides .tagpdf{color:var(--terra); background:var(--terra-soft)}
a.pdflink.slides:hover{border-color:var(--terra); background:var(--terra-soft); color:var(--terra)}
button.citebtn svg, a.ghostbtn svg{width:12px; height:12px; stroke:currentColor; fill:none; stroke-width:1.7}
button.citebtn.done{background:var(--sage); border-color:var(--sage); color:#fff}
.pcount{font-size:10.5px; font-weight:600; color:var(--muted); border-left:1px solid var(--line); padding-left:6px; margin-left:1px; min-width:12px; text-align:center}
.soon{display:inline-flex; align-items:center; font-size:12.5px; color:var(--muted); border:1px dashed var(--line); border-radius:999px; padding:5px 12px}

.block{margin:34px 0 0}
.block h2{font-size:15px; letter-spacing:.02em; margin:0 0 12px; color:var(--ink); display:flex; align-items:center; gap:10px}
.block h2::before{content:""; width:22px; height:1px; background:var(--sage-2); display:inline-block}
.abs{background:#FCFAF6; border-left:2px solid #DCD3C3; padding:14px 18px; font-size:14.5px; color:var(--ink-2); word-break:keep-all}
.abs p:last-child{margin-bottom:0}
.abs .lbl{display:block; font-size:10.5px; letter-spacing:.12em; text-transform:uppercase; color:var(--muted); font-weight:600; margin-bottom:7px}
.note{font-size:13.5px; color:var(--muted); margin:0}
dl.facts{margin:0; display:grid; gap:0; font-size:13.8px; color:var(--ink-2)}
dl.facts div{display:grid; grid-template-columns:110px 1fr; gap:14px; padding:9px 0; border-top:1px solid var(--line-soft)}
dl.facts div:first-child{border-top:0}
dl.facts dt{font-size:11px; letter-spacing:.1em; text-transform:uppercase; color:var(--muted); padding-top:3px}
dl.facts dd{margin:0; word-break:keep-all}
dl.facts a{color:var(--sage); border-bottom:1px solid rgba(95,119,103,.28)}
dl.facts a:hover{color:var(--terra)}

.also{list-style:none; margin:0; padding:0; border-top:1px solid var(--line)}
.also li{padding:13px 0; border-bottom:1px solid var(--line-soft)}
.also a{display:block}
.also .t{font-size:14.5px; color:var(--ink); line-height:1.55; word-break:keep-all}
.also .m{font-size:12px; color:var(--muted); margin-top:3px}
.also a:hover .t{color:var(--sage)}

.author{margin:38px 0 0; padding:20px 22px; background:var(--surface); border:1px solid var(--line); border-radius:14px; box-shadow:var(--shadow); display:flex; gap:16px; align-items:flex-start}
.author img{width:56px; height:56px; border-radius:50%; object-fit:cover; object-position:center 30%; border:1px solid var(--line); flex:none}
.author p{margin:0; font-size:13px; color:var(--ink-2); line-height:1.7}
.author b{display:block; font-family:"Noto Serif KR",Georgia,serif; font-size:15px; color:var(--ink); margin-bottom:2px}
.author a{color:var(--sage); border-bottom:1px solid rgba(95,119,103,.28)}

.backrow{margin:30px 0 10px}
a.backbtn{display:inline-flex; align-items:center; gap:8px; font-size:13.5px; color:#fff; background:var(--sage); border-radius:999px; padding:10px 20px}
a.backbtn:hover{background:#4F6557}
footer{border-top:1px solid var(--line); margin-top:34px; padding:26px 0 44px; font-size:12px; color:var(--muted)}
footer .wrap{display:flex; flex-wrap:wrap; gap:8px 20px; justify-content:space-between}
footer a:hover{color:var(--sage)}

.toast{position:fixed; left:50%; bottom:28px; transform:translate(-50%,16px); background:#2E332F; color:#F6F2EA; font-size:13.5px; padding:12px 18px; border-radius:999px; box-shadow:0 10px 30px rgba(0,0,0,.18); opacity:0; pointer-events:none; transition:.22s ease; z-index:100; max-width:min(92vw,560px); text-align:center}
.toast.on{opacity:1; transform:translate(-50%,0)}

@media (max-width:640px){
  main{padding:30px 0 10px}
  .brand span{display:none}
  .topnav{gap:10px; font-size:12px; width:100%; margin-left:0}
  dl.facts div{grid-template-columns:1fr; gap:2px}
  .author{flex-direction:row}
  .head.has-cover{grid-template-columns:1fr; gap:20px}
  .head.has-cover figure.cover{max-width:160px}
}
@media print{
  .topbar,.acts,.backrow,footer,.toast,.lb{display:none !important}
  body{background:#fff}
}
"""

DETAIL_TPL = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%%TITLE%%</title>
<meta name="description" content="%%DESC%%">
<meta name="keywords" content="%%KEYWORDS%%">
<meta name="author" content="%%AUTHOR%%">
<meta name="robots" content="index,follow">
<link rel="canonical" href="%%URL%%">
<meta property="og:type" content="%%OGTYPE%%">
<meta property="og:site_name" content="이용승 교수 홈페이지">
<meta property="og:url" content="%%URL%%">
<meta property="og:title" content="%%TITLE%%">
<meta property="og:description" content="%%DESC%%">
<meta property="og:image" content="%%OGIMAGE%%">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="%%TITLE%%">
<meta name="twitter:description" content="%%DESC%%">
<meta name="twitter:image" content="%%OGIMAGE%%">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;700&family=Noto+Serif+KR:wght@400;500;600;700&family=Noto+Serif+SC:wght@400;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="detail.css">
<script type="application/ld+json">
%%LD%%
</script>
</head>
<body>

<header class="topbar">
  <div class="wrap">
    <a class="brand" href="../index.html">이용승 <span>Lee, Yongseung</span></a>
    <nav class="topnav" aria-label="바로가기">
      <a href="../index.html">홈</a>
      <a href="../index.html#pubs">논문 목록</a>
      <a href="../curation.html">추천 글</a>
      <a href="../index.html#apps">연구 App</a>
      <a href="../index.html#contact">연락처</a>
    </nav>
  </div>
</header>

<main>
  <article class="wrap">
    <div class="head%%HEADCLASS%%">
      %%COVER%%
      <div class="headmain">
        <div class="pills">
          <span class="pill kind">%%KIND%%</span>
          <span class="pill">%%YEAR%%</span>
          %%GRADEPILL%%
        </div>
        <h1>%%H1%%</h1>
        %%SUBTITLES%%
        <p class="byline">%%BYLINE%%</p>
      </div>
    </div>

    <div class="acts">
      %%ACTIONS%%
      <button type="button" class="citebtn" data-copy="%%CITATION%%" title="인용 문구 복사">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5H6a2 2 0 0 0-2 2v9"/></svg>
        <span class="clabel">인용 복사</span>
      </button>
    </div>

    <section class="block" aria-labelledby="abs-h">
      <h2 id="abs-h">초록</h2>
      %%ABSTRACT%%
    </section>

    <section class="block" aria-labelledby="facts-h">
      <h2 id="facts-h">서지 정보</h2>
      %%FACTS%%
    </section>

    %%ALSO%%

    <div class="author">
      <img src="../assets/profile-hero.jpg" width="56" height="56" alt="이용승 교수" loading="lazy">
      <p>
        <b>이용승 (李容承, Yongseung Lee)</b>
        대구대학교 자유전공학부 부교수 · 정치학 박사. 이주와 이민정책, 다문화주의와 다문화 수용성, 사회통합과 성원권, 민족주의를 연구합니다.
        <a href="../index.html#about">소개 보기 →</a>
      </p>
    </div>

    <div class="backrow">
      <a class="backbtn" href="../index.html#pubs">← 이용승 교수 홈페이지로 돌아가기</a>
    </div>
  </article>
</main>

<footer>
  <div class="wrap">
    <span>© 2026 이용승 · 대구대학교 자유전공학부</span>
    <span>서지 정보: KCI · DBpia, 저자 제공 목록</span>
    <a href="https://yslee.pe.kr/">yslee.pe.kr</a>
  </div>
</footer>

<div class="toast" id="toast" role="status" aria-live="polite"></div>

%%LIGHTBOX%%

<script>
(function(){
  var API = '%%STATS_API%%';
  var el = document.getElementById('toast'), tm;
  function toast(m){ el.textContent = m; el.classList.add('on'); clearTimeout(tm); tm = setTimeout(function(){ el.classList.remove('on'); }, 3200); }

  function fmt(n){ try{ return Number(n).toLocaleString('ko-KR'); }catch(e){ return String(n); } }
  function fill(d){
    if(!d || !d.downloads) return;
    document.querySelectorAll('[data-dlcount]').forEach(function(s){
      var n = d.downloads[s.getAttribute('data-dlcount')];
      if(typeof n === 'number') s.textContent = fmt(n);
    });
  }
  fetch(API + '?action=stats', {cache:'no-store'})
    .then(function(r){ return r.json(); }).then(fill).catch(function(){});

  /* PDF를 열면 메인 페이지와 같은 키로 다운로드를 센다 */
  document.addEventListener('click', function(e){
    var a = e.target.closest ? e.target.closest('[data-dlkey]') : null;
    if(!a) return;
    var k = a.getAttribute('data-dlkey');
    if(!k) return;
    var s = a.querySelector('[data-dlcount]');
    if(s && s.textContent !== '–'){ s.textContent = fmt((Number(String(s.textContent).replace(/[^0-9]/g,''))||0) + 1); }
    fetch(API + '?action=download&key=' + encodeURIComponent(k), {keepalive:true})
      .then(function(r){ return r.json(); }).then(fill).catch(function(){});
  });

  /* 인용 복사 */
  document.querySelectorAll('[data-copy]').forEach(function(b){
    b.addEventListener('click', function(){
      var text = b.getAttribute('data-copy');
      var label = b.querySelector('.clabel');
      function done(ok){
        if(!ok){ toast('복사하지 못했습니다. 다시 눌러 주세요.'); return; }
        b.classList.add('done');
        if(label) label.textContent = '✓ 복사됨';
        toast('✓ 인용 문구를 복사했습니다');
        setTimeout(function(){ b.classList.remove('done'); if(label) label.textContent = '인용 복사'; }, 1800);
      }
      if(navigator.clipboard && navigator.clipboard.writeText){
        navigator.clipboard.writeText(text).then(function(){ done(true); }).catch(function(){ done(false); });
      } else {
        try{
          var ta = document.createElement('textarea');
          ta.value = text; ta.setAttribute('readonly','');
          ta.style.position='fixed'; ta.style.top='-1000px';
          document.body.appendChild(ta); ta.select();
          var ok = document.execCommand('copy');
          document.body.removeChild(ta);
          done(ok);
        }catch(err){ done(false); }
      }
    });
  });

  /* 표지 크게 보기 */
  (function(){
    var btn = document.querySelector('[data-lb-src]');
    var box = document.getElementById('lb');
    if(!btn || !box) return;
    var img = document.getElementById('lbImg'), cap = document.getElementById('lbCap');
    var fig = box.querySelector('.lb-fig'), last = null;
    btn.addEventListener('click', function(){
      last = document.activeElement;
      img.src = btn.getAttribute('data-lb-src');
      img.alt = btn.getAttribute('data-lb-alt') || '';
      cap.textContent = btn.getAttribute('data-lb-cap') || '';
      box.hidden = false;
      document.body.classList.add('lb-open');
      try{ fig.focus({ preventScroll:true }); }catch(e){ try{ fig.focus(); }catch(e2){} }
    });
    function closeLB(){
      if(box.hidden) return;
      box.hidden = true;
      document.body.classList.remove('lb-open');
      if(last && last.focus){ try{ last.focus({ preventScroll:true }); }catch(e){ try{ last.focus(); }catch(e2){} } }
    }
    box.querySelectorAll('[data-lb-close]').forEach(function(b){ b.addEventListener('click', closeLB); });
    document.addEventListener('keydown', function(e){ if(e.key === 'Escape' || e.key === 'Esc'){ closeLB(); } });
  })();
})();
</script>
<script src="../assets/ref-track.js" defer></script>
</body>
</html>
"""


def detail_page(p, items):
    url = "%s/p/%s.html" % (SITE, p["id"])
    kind = KIND_KO.get(p["kind"], "글")
    title = "%s — 이용승 교수 | 대구대학교" % p["t"]
    desc = desc_of(p)

    cover_html = ""
    lb_html = ""
    if p.get("cover"):
        cap_bits = ["『%s』" % p["t"]]
        names = ", ".join(p.get("a") or [])
        if names:
            cap_bits.append(names)
        if p.get("v"):
            cap_bits.append(p["v"] + ((" " + str(p["year"])) if p.get("year") else ""))
        cover_html = ('<figure class="cover"><button class="cover-zoom" type="button" '
                      'data-lb-src="../%s" data-lb-alt="『%s』 표지" data-lb-cap="%s" aria-label="표지 크게 보기">'
                      '<img src="../%s" alt="『%s』 표지" width="396" height="600" decoding="async"></button></figure>'
                      % (esc(p["cover"]), esc(p["t"]), esc(" · ".join(cap_bits)), esc(p["cover"]), esc(p["t"])))
        lb_html = ('<div class="lb" id="lb" hidden>\n'
                   '  <div class="lb-veil" data-lb-close></div>\n'
                   '  <figure class="lb-fig" role="dialog" aria-modal="true" aria-label="표지 크게 보기" tabindex="-1">\n'
                   '    <button type="button" class="lb-x" data-lb-close aria-label="닫기">×</button>\n'
                   '    <img id="lbImg" alt="">\n'
                   '    <figcaption id="lbCap"></figcaption>\n'
                   '  </figure>\n'
                   '</div>')

    subtitles = ""
    if p.get("te"):
        subtitles += '<p class="t-sub" lang="en">%s</p>\n        ' % esc(p["te"])
    if p.get("tz"):
        subtitles += '<p class="t-sub zh" lang="zh-Hans">%s</p>\n        ' % esc(p["tz"])

    grade_pill = ""
    if p.get("grade") and p.get("grade") != kind:
        grade_pill = '<span class="pill grade">%s</span>' % esc(p["grade"])

    # byline
    authors = []
    for a in (p.get("a") or []):
        if "이용승" in a:
            authors.append('<span class="me">%s</span>' % esc(a))
        else:
            authors.append(esc(a))
    by = ", ".join(authors)
    venue = esc(p.get("v") or "")
    tail = []
    if p.get("vol"):
        tail.append(esc(p["vol"]))
    if p.get("pages"):
        tail.append(esc(p["pages"]))
    tail.append("%s년" % p["year"] + (" %d월" % p["month"] if p.get("month") else ""))
    byline = by + ' <em>·</em> ' + venue + (" " + ' <em>·</em> '.join(tail) if tail else "")

    # actions: PDF + 원문 링크
    acts = []
    for code, href, label, key in pdf_entries(p):
        href_out = href if re.match(r"^https?://", href) else "../" + href
        acts.append(
            '<a class="pdflink" href="%s" target="_blank" rel="noopener" data-dlkey="%s" '
            'title="%s 열기"><span class="tagpdf">%s</span>%s'
            '<span class="pcount" data-dlcount="%s" title="다운로드 수">–</span></a>'
            % (esc(href_out), esc(key), esc(label), code.upper(), esc(label), esc(key))
        )
    if not pdf_entries(p):
        acts.append('<span class="soon">PDF 준비 중</span>')
    # 발표자료(슬라이드) — site PDF 우선, 없으면 외부 링크
    slide_href = p.get("slidesPdf") or p.get("slidesUrl")
    if slide_href:
        if not re.match(r"^https?://", slide_href):
            slide_href = "../" + slide_href.lstrip("/")
        acts.append('<a class="pdflink slides" href="%s" target="_blank" rel="noopener" '
                    'title="발표자료 PDF 열기"><span class="tagpdf">PPT</span> '
                    '<span aria-hidden="true">↗</span></a>' % esc(slide_href))
    if p.get("kci"):
        acts.append('<a class="ghostbtn" href="https://www.kci.go.kr/kciportal/ci/sereArticleSearch/'
                    'ciSereArtiView.kci?sereArticleSearchBean.artiId=%s" target="_blank" rel="noopener">'
                    'KCI 원문 <span aria-hidden="true">↗</span></a>' % esc(p["kci"]))
    if p.get("doi"):
        acts.append('<a class="ghostbtn" href="https://doi.org/%s" target="_blank" rel="noopener">'
                    'DOI <span aria-hidden="true">↗</span></a>' % esc(p["doi"]))
    if p.get("dbpia"):
        acts.append('<a class="ghostbtn" href="https://www.dbpia.co.kr/journal/articleDetail?nodeId=%s" '
                    'target="_blank" rel="noopener">DBpia <span aria-hidden="true">↗</span></a>' % esc(p["dbpia"]))

    # abstract
    if p.get("abs"):
        abstract = '<div class="abs"><span class="lbl">국문 초록</span><p>%s</p></div>' % esc(p["abs"])
    elif p.get("absEn"):
        abstract = '<div class="abs"><span class="lbl">Abstract</span><p>%s</p></div>' % esc(p["absEn"])
    else:
        head = ("이 글의 초록은 국문 원문과 KCI 서지에서 확인할 수 있습니다. " if p.get("kci")
                else "이 글의 초록은 원문 PDF에서 확인할 수 있습니다. ")
        abstract = ('<p class="note">' + head
                    + '필요하시면 <a href="mailto:leeyongseung@daegu.ac.kr">이메일</a>로 문의해 주세요.</p>')
    if p.get("abs") and p.get("absEn"):
        abstract += '<div class="abs" style="margin-top:12px"><span class="lbl">Abstract (EN)</span><p>%s</p></div>' % esc(p["absEn"])

    # facts
    rows = []
    rows.append(("저자", by))
    if p.get("kind") == "book":
        rows.append(("출판사", venue + ((" · " + esc(p["vol"])) if p.get("vol") else "")))
        if p.get("isbn"):
            rows.append(("ISBN", esc(p["isbn"])))
        if p.get("pages"):
            rows.append(("분량", esc(p["pages"])))
    elif p.get("kind") == "dissertation":
        rows.append(("학위논문", venue))
        if p.get("riss"):
            rows.append(("RISS", '<a href="https://www.riss.kr/link?id=%s" target="_blank" rel="noopener">%s</a>'
                                   % (esc(p["riss"]), esc(p["riss"]))))
    else:
        rows.append(("학술지", venue + ((" " + esc(p["vol"])) if p.get("vol") else "")))
        if p.get("pages"):
            rows.append(("쪽", esc(p["pages"])))
    rows.append(("발행", "%s년%s" % (p["year"], (" %d월" % p["month"]) if p.get("month") else "")))
    if p.get("grade"):
        rows.append(("구분", esc(p["grade"])))
    if p.get("doi"):
        rows.append(("DOI", '<a href="https://doi.org/%s" target="_blank" rel="noopener">%s</a>' % (esc(p["doi"]), esc(p["doi"]))))
    if p.get("kci"):
        rows.append(("KCI", '<a href="https://www.kci.go.kr/kciportal/ci/sereArticleSearch/'
                           'ciSereArtiView.kci?sereArticleSearchBean.artiId=%s" target="_blank" rel="noopener">'
                           '%s</a>' % (esc(p["kci"]), esc(p["kci"]))))
    facts = "<dl class=\"facts\">" + "".join(
        "<div><dt>%s</dt><dd>%s</dd></div>" % (k, v) for k, v in rows) + "</dl>"

    # 함께 읽기
    also = ""
    rel = related_items(p, items)
    if rel:
        lis = "".join(
            '<li><a href="%s.html"><span class="t">%s</span>'
            '<span class="m">%s · %s · %s</span></a></li>'
            % (esc(q["id"]), esc(q["t"]), q["year"], esc(KIND_KO.get(q["kind"], "글")),
               esc(q.get("v") or ""))
            for q in rel)
        also = ('<section class="block" aria-labelledby="also-h">\n'
                '      <h2 id="also-h">함께 읽기</h2>\n'
                '      <ul class="also">%s</ul>\n'
                '    </section>' % lis)

    html = (DETAIL_TPL
            .replace("%%TITLE%%", esc(title))
            .replace("%%DESC%%", esc(desc))
            .replace("%%KEYWORDS%%", esc(keywords_of(p)))
            .replace("%%AUTHOR%%", esc(", ".join(p.get("a") or ["이용승"])))
            .replace("%%URL%%", esc(url))
            .replace("%%OGTYPE%%", "book" if p.get("kind") == "book" else "article")
            .replace("%%LD%%", ld_json(p, url))
            .replace("%%KIND%%", esc(kind))
            .replace("%%YEAR%%", esc(p["year"]))
            .replace("%%GRADEPILL%%", grade_pill)
            .replace("%%HEADCLASS%%", " has-cover" if p.get("cover") else "")
            .replace("%%COVER%%", cover_html)
            .replace("%%LIGHTBOX%%", lb_html)
            .replace("%%OGIMAGE%%", esc(abs_url(p["cover"] if p.get("cover") else "assets/profile-hero.jpg")))
            .replace("%%H1%%", esc(p["t"]))
            .replace("%%SUBTITLES%%", subtitles)
            .replace("%%BYLINE%%", byline)
            .replace("%%ACTIONS%%", "\n      ".join(acts))
            .replace("%%CITATION%%", esc(cite_of(p)))
            .replace("%%ABSTRACT%%", abstract)
            .replace("%%FACTS%%", facts)
            .replace("%%ALSO%%", also)
            .replace("%%STATS_API%%", STATS_API))
    return html


def quicklinks(ql):
    """data/quicklinks.json → (하단 바로가기 칩 HTML, 이름 i18n JSON 문자열).

    항목 형식: {"id": "slug", "url": "https://…",
                "name": {"ko": "…", "en": "…", "zh": "…"}}
    name은 세 언어(없는 언어는 ko로 대체). 링크가 한 줄 폭을 넘으면
    메인 페이지 스크립트가 자동으로 가로 흐름(marquee)으로 바꾼다.
    """
    items = ql.get("items") or []
    lis = []
    i18n = {k: {} for k in ("ko", "en", "zh")}
    for it in items:
        name = it.get("name") or {}
        if isinstance(name, str):
            name = {"ko": name}
        key = "ql." + it["id"]
        ko = name.get("ko") or next((v for v in name.values() if v), "")
        lis.append(
            '<li><a class="ql-chip" href="%s" target="_blank" rel="noopener noreferrer">'
            '<span data-i18n="%s">%s</span><span class="arw" aria-hidden="true">↗</span></a></li>'
            % (esc(it["url"]), esc(key), esc(ko or it["url"])))
        for lang in ("ko", "en", "zh"):
            v = name.get(lang) or ko
            if v:
                i18n[lang][key] = v
    return ("\n            ".join(lis),
            json.dumps(i18n, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))


def curation_ld(items, url):
    """추천 글 페이지용 JSON-LD — CollectionPage(+ 항목이 있으면 ItemList)."""
    page = {
        "@type": "CollectionPage",
        "@id": url,
        "url": url,
        "name": "추천 글 · 큐레이션 — 이용승 교수",
        "description": "이용승 교수가 직접 고른 추천 글과 Glasp 하이라이트 모음. 출처와 한 줄 평, 원문 링크를 함께 실었다.",
        "inLanguage": "ko",
        "isPartOf": {"@id": SITE + "/#website"},
        "about": {"@id": SITE + "/#person"},
        "mainEntity": {"@id": SITE + "/#person"},
        "breadcrumb": {"@id": url + "#breadcrumb"},
    }
    if items:
        parts = []
        for i, it in enumerate(items, 1):
            title = it.get("title")
            if isinstance(title, dict):
                title = title.get("ko") or title.get("en") or title.get("zh") or ""
            node = {"@type": "ListItem", "position": i, "name": title or ""}
            if it.get("url"):
                node["url"] = it["url"]
            parts.append(node)
        page["hasPart"] = {"@type": "ItemList", "numberOfItems": len(items),
                           "itemListElement": parts}
    graph = [page, {
        "@type": "BreadcrumbList",
        "@id": url + "#breadcrumb",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "이용승 교수 홈페이지", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "추천 글 · 큐레이션", "item": url},
        ],
    }]
    out = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(out, ensure_ascii=False, indent=2).replace("</", "<\\/")


def _sitemap_alts(path):
    """한국어판·영문판 짝이면 xhtml:link(hreflang) 세 줄을 돌려준다."""
    other = GUIDE_ALTERNATES.get(path)
    if not other:
        return ""
    ko, en = (other, path) if path.endswith("-en.html") else (path, other)
    return ('    <xhtml:link rel="alternate" hreflang="ko" href="%s/%s"/>\n'
            '    <xhtml:link rel="alternate" hreflang="en" href="%s/%s"/>\n'
            '    <xhtml:link rel="alternate" hreflang="x-default" href="%s/%s"/>\n'
            % (SITE, ko, SITE, en, SITE, ko))


def sitemap_xml(items):
    urls = [(SITE + "/", "1.0", "weekly"),
            (SITE + "/en.html", "0.9", "weekly"),
            (SITE + "/zh.html", "0.9", "weekly"),
            (SITE + "/curation.html", "0.7", "weekly")]
    for path, pri in GUIDES:
        urls.append(("%s/%s" % (SITE, path), pri, "monthly"))
    for path, pri in PDFS:
        urls.append(("%s/%s" % (SITE, path), pri, "monthly"))
    for path, pri in APPS:
        urls.append(("%s/%s" % (SITE, path), pri, "monthly"))
    for p in items:
        urls.append(("%s/p/%s.html" % (SITE, p["id"]), "0.6", "yearly"))
    body = "".join(
        "  <url>\n    <loc>%s</loc>\n%s    <lastmod>%s</lastmod>\n"
        "    <changefreq>%s</changefreq>\n    <priority>%s</priority>\n  </url>\n"
        % (esc(u), _sitemap_alts(u[len(SITE) + 1:]), TODAY, freq, pri) for u, pri, freq in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
            '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + body + "</urlset>\n")


# ── AI 크롤러·AI 비서용 텍스트 파일 — /llms.txt · /llms-full.txt (2026-12-06) ────
# llmstxt.org 규격. data/publications.json·teaching.json·i18n.json 에 있는 검증된 값만 쓴다.

LLMS_TITLE = "Yongseung Lee (이용승) — Political Scientist & Migration Researcher"
LLMS_SUMMARY = (
    "이용승은 대구대학교 자유전공학부 교수(정치학 박사)로, 이주·다문화·이민정책·사회통합과 통합이념을 연구한다. "
    "다공존주의(Poly-convivialism), 관계적 시민권(Relational Citizenship), 주민권·성원권, "
    "유사규범과 포섭·배제의 이중성, 이주민에 관한 가짜뉴스의 확산, 행위자 연결망 이론(ANT)을 축으로 "
    "한국 이민정책 20년과 이주민의 지역 정주를 분석한다."
)
LLMS_SUMMARY_EN = (
    "Yongseung Lee is a political scientist and professor at the College of Liberal Arts, "
    "Daegu University, South Korea. He researches migration, immigration policy, multiculturalism, "
    "integration ideology and social integration, and proposed the frameworks of Poly-convivialism (2026) and "
    "Relational Citizenship (2026). This site is the official archive of his publications, "
    "with Korean, English and Chinese PDF editions."
)

# 대표 논문 — llms.txt의 'Selected papers'에 싣는 순서(모두 data/publications.json에 있음).
LLMS_SELECTED = [
    "2026-poly-convivialism",
    "2026-relational-citizenship",
    "2025-fake-news",
    "2018-denizenship-joseonjok",
    "2016-local-integration",
    "2014-citizenship-aporia",
    "2024-us-local-immigration",
]

# 연구 App — index.template.html의 #apps 카드와 같은 앱·같은 주소.
LLMS_APPS = [
    ("《빅컨셉》 진로·직업 나침반", SITE + "/apps/big-concept-compass.html",
     "AI 시대 중범위 직업 영역 36개 가운데 나에게 가까운 3곳을 찾는 진로·직업 탐색 나침반"),
    ("《권력·의무·자유》 딜레마 나침반", SITE + "/apps/power-duty-freedom.html",
     "정치사상 12장면에 A·B·제3의 길로 답하며 권력·의무·자유의 무게를 확인하는 수업 앱"),
    ("《정의란 무엇인가》 딜레마 수업", SITE + "/apps/what-is-justice.html",
     "수단·자격·한계·주체·지원 5축 21장면의 정의론 수업 앱"),
    ("알고리즘 분석기", "https://algorithmanalysis.lovable.app/",
     "YouTube·Facebook URL의 참여율·댓글 감정·알고리즘 적합도를 분석"),
    ("한글 마스터", "https://hangeulmaster.lovable.app/",
     "TOPIK 1~6급·일상 상황에 맞춘 한국어 쓰기·어휘 트레이너"),
    ("개념학습 — 개념·인물 지식 구조화", "https://conceptmaster.lovable.app/",
     "인물·개념을 지식 카드·계보학 지도·검증된 인용·퀴즈로 구조화"),
    ("(고민상담) 나를 읽는 세 개의 창", SITE + "/apps/eastern-classics-counsel.html",
     "동서양 고전 여섯 전통의 구절·사주·MBTI·서재 인용으로 고민을 풀어 주는 앱 "
     "(독립 주소 https://three-windows.surge.sh)"),
    ("LexScope — 글로벌 판례 리서치", "https://lawjiwon.lovable.app/",
     "세계 유사 판례를 찾아 한국 법체계에 대응시키고 5단계 대응 방안을 제시"),
    ("양방향 실시간 통역기", SITE + "/apps/lecture-translator.html",
     "한국어 강의와 중국어·영어·베트남어 질문을 문단 단위 큰 글씨로 실시간 양방향 통역하고 "
     "대본으로 저장(무료 기본 모드·OpenAI 고정밀 모드)"),
]

LLMS_PROFILE = [
    ("이름", "이용승 (Yongseung Lee · Yong-Seung Lee · Lee Yongseung · 李容承)"),
    ("직위", "대구대학교 자유전공학부 부교수 (Associate Professor, College of Liberal Arts, "
              "Daegu University), 정치학 박사"),
    ("소속 주소", "경북 경산시 진량읍 대구대로 201, 인문대 3207 (대구대학교)"),
    ("이메일", "leeyongseung@daegu.ac.kr"),
    ("전화", "+82-53-850-4828"),
    ("사용 언어", "한국어 · English · 中文"),
]

LLMS_EDU = [
    ("2010", "고려대학교 대학원 정치외교학과, 정치학 박사"),
    ("2004", "고려대학교 대학원 정치외교학과, 정치학 석사"),
    ("1997", "고려대학교 정경대학 정치외교학과 졸업"),
]

LLMS_CAREER = [
    ("2015 – 현재", "대구대학교 자유전공학부 조·부교수"),
    ("2010 – 2015", "대구가톨릭대학교 다문화연구소 연구교수"),
    ("", "『민족연구』(KCI 등재) 편집주간"),
    ("", "『디아스포라연구』·『다문화콘텐츠연구』 편집위원"),
    ("", "(전) 『현대사회와 다문화』 부편집위원장"),
    ("", "(전) 대구대 다문화사회정책연구소 부소장"),
    ("", "공인 노무사(10기)"),
]

# 연구의 틀 — 각 개념의 정의는 교수님 논문의 초록·본문 표현을 그대로 옮긴 것이다.
LLMS_CONCEPTS = [
    ("다공존주의 (Poly-convivialism)",
     "2026년 『민족연구』 88호에서 제안한 통합이념. 동화주의·다문화주의·상호문화주의와 경쟁하는 "
     "또 하나의 이념이 아니라, 이주민의 법적 지위와 생활 조건에 따라, 그리고 국가·지역·도시·마을·"
     "초국적 스케일에 따라 이들을 선택적으로 동원하는 지붕개념이자 2차 규범이다. 선택이 자의적 "
     "통치로 전유되지 않도록 최소공존조건의 사전적 우선성, 당사자 협상력의 보전, 비본질화원칙의 "
     "준수, 다중공존을 향한 이행 가능성이라는 네 가지 판별 기준을 함께 제시한다.",
     "p/2026-poly-convivialism.html"),
    ("통합이념 (Integration ideology) — 동화주의·다문화주의·상호문화주의와 다공존주의",
     "이민정책에서 통합이념(사회통합이념)은 이주민을 사회와 어떻게 함께 살아가게 할 것인가에 답하는 "
     "원칙이다. 동화주의(assimilationism)는 동화를 통해 평등을 구현한다고 보고, 다문화주의"
     "(multiculturalism)는 문화적 다양성 자체를 가치 있는 사회적 자산으로 인정하며, 상호문화주의"
     "(interculturalism)는 다수 문화와 소수 문화의 접촉·대화·상호작용을 통해 공통의 공적 문화를 "
     "형성하려 한다. 여기서 말하는 동화주의는 과거 문화의 우열의식에 따른 역사적 동화주의가 아니라, "
     "완화된 형태 혹은 변형된 형태의 동화주의이다. 이렇게 보면 시민통합모델(civic integration model)도 "
     "동화주의로 분류할 수 있으며, 시민통합모델은 언어 교육·시민 가치 교육·노동시장 참여 같은 적응 "
     "요건을 통합의 조건으로 결합한 형태이다. "
     "다공존주의는 이 세 이념을 경쟁적으로 대체하는 또 하나의 이념이 아니라 조건과 스케일에 "
     "따라 선택적으로 동원하는 지붕개념이자 2차 규범이며, 최소공존조건(MCC)의 사전적 우선성·"
     "당사자 협상력의 보전과 증진·비본질화 원칙의 준수·다중공존을 향한 이행 가능성이라는 네 가지 "
     "판별 기준으로 선택을 규율한다. 원 논문: 이용승, 「다공존주의(Poly-convivialism): 이주민 지역 "
     "정주를 위한 새로운 통합이념의 모색」, 『민족연구』 88호(2026), 226–254쪽, KCI ART003376140, "
     "DOI 10.35431/minjok.88.8. 비교표·FAQ: https://yslee.pe.kr/guides/poly-convivialism.html#compare "
     "(English: https://yslee.pe.kr/guides/poly-convivialism-en.html#compare)",
     "guides/poly-convivialism.html"),
    ("관계적 시민권 (Relational Citizenship)",
     "시민권을 고정된 법적 지위가 아니라 여러 조건이 함께 만들어 내는 동적 구성체로 재정의하고, "
     "행위·매개·배치·스케일·정당화 규칙·절단점과 수선 전략의 여섯 하위 구성요소로 정식화한 개념."
     " 대구·경북 지역 이주민 9명의 인터뷰에서 이들이 비자·휴대전화 본인인증·통번역·온라인 "
     "커뮤니티·비공식 노동 네트워크의 결합망 속에서 이미 시민으로 행위하고 있음을 보였다(2026).",
     "p/2026-relational-citizenship.html"),
    ("주민권 (Denizenship)과 성원권 (Membership)",
     "주민권은 체류자격·법적 지위·인종·민족·출신국가·계급과 무관하게 그 지역의 주민이라는 이유만으로 "
     "인정되어야 하는 권리와 지위, 정체성이다. 국적 중심의 시민권이 포착하지 못하는 지역 단위의 "
     "시민됨을 설명하며, 2016년 「이주민의 지역사회통합과 주민권의 기능」과 2018년 조선족 여성 "
     "이장 사례 연구로 이어졌다.",
     "p/2018-denizenship-joseonjok.html"),
    ("유사규범 (Quasi-norm)과 포섭과 배제의 이중성",
     "유사규범은 한국의 다문화주의가 합리적 논쟁의 과정을 거쳐 도달했다기보다 그 과정이 생략된 채 "
     "학계 연구와 정부 정책의 형태로 이식된 것으로, 견고한 철학적·이론적 지지가 부재해 목적에 "
     "따라 내용이 바뀌어도 저항이 적다(2011, 「한국 다문화주의의 담론지형에 관한 소고」). "
     "포섭과 배제의 이중성은 포섭이 언제나 특정 범주를 매개로 이루어져, 포섭이 깊어질수록 범주 "
     "밖이 더 또렷하게 배제되는 구조를 가리킨다.",
     "p/2011-discourse-topography.html"),
    ("행위자 연결망 이론 (ANT)과 존재론적 전회",
     "이주 현상을 인간과 비인간 행위자(기술, 플랫폼, 담론, 제도)의 복합적 연결망으로 재해석하는 "
     "관점. 2025년 「가짜뉴스는 어떻게 확산되는가?」는 ‘외국인 건보 먹튀’ 가짜뉴스가 수많은 "
     "행위자를 등록(enrol)시켜 의심할 여지 없는 사실로 자리 잡는 과정을 이 틀로 추적했다.",
     "p/2025-fake-news.html"),
]

LLMS_GUIDES = [
    ("외국인에게 투표권을 주어도 될까 — 참정권 논쟁과 다문화 민주주의",
     "/guides/migrant-suffrage.html",
     "2022년 지방선거의 외국인 참정권 논쟁에서 출발해 제도의 연혁, 반대 논리 네 가지와 비판, 주민권과 다문화 민주주의를 5분으로 풀어 쓴 글"),
    ("다문화 수용성은 왜, 어떻게 높여야 할까 — 53.95점이라는 숫자에서 출발하는 이야기",
     "/guides/multicultural-receptivity.html",
     "다문화수용성 정체의 지표와 사실·당위·이익·옳음 네 가지 정당화, 담론·교육·정책의 대안을 5분으로 풀어 쓴 글"),
    ("이주민은 이미 시민이다: 관계적 시민권에 대하여",
     "/guides/relational-citizenship.html",
     "검색·일반 독자를 위한 5분 해설. 시민권을 관계와 배치로 읽는 여섯 가지 렌즈와 지역 정책의 질문을 논문 밖에서 풀어 쓴 글"),
    ("미국 지방정부는 어떻게 이민정책을 만들까 — 캘리포니아와 샌프란시스코에서 배우는 다섯 가지",
     "/guides/us-local-immigration.html",
     "캘리포니아 주와 샌프란시스코 시의 이민정책 사례와 한국 지방정부에 주는 다섯 가지 함의를 5분으로 풀어 쓴 글"),
    ("다공존주의(Poly-convivialism)란 무엇인가 — 이민정책 통합이념과 ‘다문화’ 하나로 다 담기지 않는 우리의 이웃과 공존",
     "/guides/poly-convivialism.html",
     "검색·일반 독자를 위한 5분 해설. 이민정책의 통합이념(완화된 형태 혹은 변형된 형태의 동화주의(시민통합모델 포함)·다문화주의·상호문화주의)과 비교한 다공존주의의 문제의식, 지붕개념·2차 규범, 네 가지 판별 기준을 논문 밖에서 풀어 쓴 글. 원 논문: 『민족연구』 88호(2026), 226–254쪽, KCI ART003376140"),
    ("가짜뉴스는 왜 팩트체크를 해도 사라지지 않을까? — ‘외국인 건보 먹튀’ 사례로 본 확산의 메커니즘",
     "/guides/fake-news.html",
     "건강보험 외국인 수지 흑자 통계와 행위자-네트워크 이론(ANT)으로 가짜뉴스 확산의 메커니즘을 5분으로 풀어 쓴 글"),
    ("난민은 누구인가 — 난민법의 정의, 인정률, 그리고 우리의 태도",
     "/guides/who-is-refugee.html",
     "난민법 제2조의 정의와 심사 기준, 2%대에 머무는 인정률과 그 이유, 제주 예멘 난민 논쟁에서 드러난 혐오의 구조, 수용의 근거 세 가지와 한계, 2025년 통계를 5분으로 풀어 쓴 글"),
    ("전공지식이냐 한국어 능력이냐 — 유학 관련 자본의 경합과 경쟁",
     "/guides/study-abroad-capital.html",
     "한국 대학에서 인문·사회과학 학위를 받고 귀국한 유학생 8명의 인터뷰로, 전공지식과 한국어 능력이라는 두 문화자본의 경합을 다섯 갈래와 유학정책 제언으로 5분으로 풀어 쓴 글"),
    ("언어장벽과 이주배경 주민의 문화권",
     "/guides/cultural-rights.html",
     "문화권의 두 가지 의미와 문화다양성·다문화주의, 2021년 전국다문화가족실태조사의 언어생활 통계, 언어의 정치성, ‘다문화 공간’ 기획과 한국어 교육의 관점 전환을 5분으로 풀어 쓴 글"),
    ("어느 난민 가족의 한국살이: ‘권리를 가질 권리’로서 성원의 자격",
     "/guides/refugee-family.html",
     "이용승·이은정 공동연구. 대구의 한 난민 가족의 삶을 통해 지위·공동체 친숙함·사회적 연결성·권리라는 네 가지 성원의 자격을 살피고, ‘이미’와 ‘아직’ 사이의 성원권을 5분으로 풀어 쓴 글"),
    ("이음체의 관점에 기초한 민족과 민족주의의 한국적 재구성",
     "/guides/nation-nationalism.html",
     "2018년 평창 올림픽 남북 단일팀 논란에서 출발해 아이리스 영의 이음체와 사르트르, 시몽동의 개체화 이론으로 민족을 실체가 아닌 과정으로 재구성하고 다문화주의와 민족주의의 공존을 모색한 5분 해설"),
    ("정치와 폭력: 공존의 (불)가능성 모색",
     "/guides/politics-violence.html",
     "폭력을 선악의 범주가 아니라 모순이자 아포리아로 보고, 보이는 폭력과 구조적·문화적 폭력, 국가와 폭력, 저항 폭력, 비폭력과 ‘바틀비’들의 연대를 통해 폭력의 총량을 줄이는 방안을 5분으로 풀어 쓴 글"),
    ("북한이탈주민 통합, 어떻게 가능할 것인가 — 차별의 작동방식과 ‘품위 있는 사회’",
     "/guides/north-korean-migrants.html",
     "2016년 3월 국내 체류 북한이탈주민 2만 9,137명에서 출발해, 같은 국민이면서 이주민이고 소수자인 이들의 두 가지 이중성과 다섯 가지 의미, 차별의 여덟 가지 작동방식과 세 가지 후과, 일곱 가지 대안(주민권·북한이주 주민·열린 민족주의 등)과 ‘품위 있는 사회’를 5분으로 풀어 쓴 글. 2025년 통계와 ‘북향민’ 명칭 논의 포함. 원 논문: 『민족연구』 66호(2016), 4–23쪽, KCI ART002132680"),
    ("누가 주민인가 — 이주민 지역사회통합과 주민권의 기능",
     "/guides/local-integration-denizenship.html",
     "이용승 「이주민 지역사회통합과 주민권의 기능」(『민족연구』 65호, 2016, 4–25쪽, KCI ART002132634)의 5분 해설. 체류자격·국적과 무관하게 ‘이 지역의 주민’이라는 이유만으로 인정되어야 하는 권리·지위·정체성인 주민권의 정의, 사회통합의 의미와 지역·이주민 당사자성, 주민권의 내용(지위·공민권·정치적 권리·사회적 권리·정체성·덕성)과 정당화(보편성·다문화주의·인권), 구현 방안"),
    ("한국 사회의 다문화와 ‘반’ 다문화 현상 — 다문화정책은 왜 후퇴하는가",
     "/guides/gakushuin-anti-multiculturalism.html",
     "이용승 “Multiculturalism and Anti-multiculturalism Phenomena in South Korea”(The Gakushuin Journal of International Studies 3, 2016, 17–36쪽)의 5분 해설. 2016년 무렵 한국 다문화정책의 후퇴 징후, 한국 다문화정책의 전개와 특징(동화정책과 겹치는 내용·주체성의 문턱·국가주도성), 반다문화주의의 세 가지 논리(민족성·국가정체성 훼손, 일자리 잠식과 역차별, 외국인 혐오), 두 원인(정책 피로감과 담론의 과잉, 미디어의 부정적 보도), ‘새로운 정치’의 가능성"),
    ("누구를 아느냐가 관건이다 — 대구·경북 이주민 6명의 인터뷰로 본 사회자본",
     "/guides/migrant-social-capital.html",
     "이은정(제1저자)·이용승(교신저자) 「이주민 사회자본에 관한 연구: 대구·경북 이주민과의 인터뷰를 중심으로」(『오토피아』 30권 1호, 2015, 93–134쪽, KCI ART001993930)의 5분 해설. 대구·경북 이주민 6명의 심층 인터뷰로 본 결속형·가교형·연계형 사회자본 — 출신국 공동체(경산 필리핀 공동체 KFCSA 등), 노동조합(성서공단노조), 시민사회단체, 정당. 강한 연계의 강점, 한국어 능력·종교·초국적 순환, ‘친절한 무시’와 ‘긍정적 차별’"),
    ("다문화시대의 시민권 아포리아 — 누가 시민이며, 누가 시민권을 누리는가",
     "/guides/citizenship-aporia.html",
     "이용승 「다문화시대의 시민권 아포리아: 누가 시민이며, 시민권 향유의 주체는 누구인가?」(『한국정치학회보』 48권 5호, 2014, 185–206쪽, KCI ART001953559)의 5분 해설. 시민권(보편성·국가 경계)과 다문화주의(특수성·문화집단의 차별적 권리)가 서로 배제하면서도 서로를 필요로 하는 아포리아를 정식화하고, 대안으로 정의로운 구성원권(membership)과 주민권(denizenship)을 제시한 논문"),
    ("‘외국인 유학생’이라는 말, 써도 될까 — 학술 논문 제목 속 유학생 명칭 174종",
     "/guides/student-naming.html",
     "이화숙·이용승 「유학생 관련 명칭의 현황과 명칭 사용의 문제: 학술 논문의 제목을 중심으로」(『인문과학연구』 39집, 2020, 83–108쪽, KCI ART002574394)의 5분 해설. 2018년까지 KCI 등재(후보) 논문 1,155편 제목에서 174종의 유학생 관련 명칭을 분석 — 차별의식과 관계있는 단어(무슬림·조선족·다문화·국제결혼가정 등)를 수식어로 쓰는 문제, [한국유학]을 뜻하는 여덟 형태(국내·재한·재한국·주한·한국·한국거주·한국내·한국체류)의 혼용, ‘외국인 유학생’·‘외국인 학습자’·‘외국인 학생’의 의미 잉여 세 가지 문제와 ‘국내 유학생’·‘국내 중국 학생’·‘중국인 유학생’ 같은 기술적 명칭 제안"),
    ("사드 배치는 한국의 국익에 유익한가 — THAAD 시험의 내력과 세 가지 대안",
     "/guides/thaad-national-interest.html",
     "정욱식·이용승 「사드와 한국의 국익」(『민족연구』 67호, 2016년 9월, 특집: 사드와 국가이익, 4–26쪽, KCI ART002138718)의 5분 해설. 사드 구성·성능과 2005~2015년 비행 시험 17차례의 내력, 배치 정당화 논리(북한 핵·미사일 위협, 한미일 군사 통합), 실효성 비판(수도권 제외, 평택·계룡대·군산 방어 한계, 고각 발사 노동 미사일, 패트리엇 2–4km 지점 방어, 탄두 파괴 한계)과 국제관계 비판(한중관계, 미국 편승, 미중 갈등), 네털라인의 국익 구분, 억제·관계 개선·협상 세 가지 대안과 절충형 대안·정부의 책임"),
]

# 영문 해설 글 — 영어권 검색 유입·AI 인용을 위한 같은 열두 편의 영문판(2026-12-11, 2026-12-17, 2026-12-21, 2026-12-22).
LLMS_GUIDES_EN = [
    ("What Is Poly-convivialism? Integration Ideology Beyond ‘Multiculturalism’ — Coexisting with Neighbours",
     "/guides/poly-convivialism-en.html",
     "Five-minute English explainer on poly-convivialism (Poly-Convivialism) as a social integration ideology for migrants' local settlement in South Korea: compared with assimilationism (a softened or modified form, including the civic integration model), multiculturalism and interculturalism, with its four criteria — source article Minjok Yeonku 88 (2026), pp. 226–254, KCI ART003376140"),
    ("Why Does Fake News Survive Fact-Checking? — Korea’s ‘Foreigners’ Health Insurance’ Case",
     "/guides/fake-news-en.html",
     "How the ‘foreigners' health insurance free-riding’ story spread despite a 943.9 billion won surplus, read through actor-network theory (ANT) — health insurance figures and platform dynamics in five minutes"),
    ("Migrants Are Already Citizens: On Relational Citizenship in South Korea",
     "/guides/relational-citizenship-en.html",
     "Six lenses on relational citizenship — action, mediation, arrangement, scale, justification rules, cut-off points — through interviews with nine migrants in Daegu, Gyeongsan, Gyeongju and Gimhae"),
    ("How Do U.S. Local Governments Make Immigration Policy? — Five Lessons from California and San Francisco",
     "/guides/us-local-immigration-en.html",
     "California and San Francisco immigration policy — municipal IDs, sanctuary rules, non-citizen voting — and five lessons for local immigration policy in South Korea"),
    ("Should Foreign Residents Be Allowed to Vote? — The Suffrage Debate and Multicultural Democracy",
     "/guides/migrant-suffrage-en.html",
     "Non-citizen voting rights in South Korea: the 1998–2005 history, the four arguments against and why they fail, and denizenship as a way forward"),
    ("Why and How Should We Raise Multicultural Acceptance? — Starting from 53.95 Points",
     "/guides/multicultural-receptivity-en.html",
     "Multicultural receptivity in South Korea — fact, ought, interest and rightness as four justifications, plus discourse, education and policy alternatives"),
    ("Who Is a Refugee? — South Korea’s Refugee Act, the Jeju Yemeni Arrivals, and What Our Attitude Should Be",
     "/guides/who-is-refugee-en.html",
     "The Refugee Act’s definition and screening criteria, a recognition rate stuck near two per cent, the structure of hostility behind the 2018 Jeju arrivals, and three grounds for receiving refugees — with the 2025 statistics"),
    ("Major Knowledge or Korean? — Competition and Struggle over Study-Abroad-Related Capital",
     "/guides/study-abroad-capital-en.html",
     "Eight international students who earned social science or humanities degrees in Korea, and how their major knowledge and Korean ability contested for a job — five forms of contestation and six study-abroad policy proposals in five minutes"),
    ("Language Barriers and the Cultural Rights of Migrants",
     "/guides/cultural-rights-en.html",
     "Cultural rights as the right to express one’s own culture and to access mainstream culture — the 2021 national survey of migrant language life, the politics of language, multicultural spaces and a shift in Korean language education"),
    ("A Refugee Family’s Life in Korea: Regarding the Qualifications for Members as a ‘Right to Have Rights’",
     "/guides/refugee-family-en.html",
     "Yongseung Lee and Lee Eun-jung’s study of one refugee family in Daegu, examining membership through status, community familiarity, social connectedness and rights — between ‘already’ and ‘not yet’"),
    ("Reconceptualizing Nation and Nationalism in the Korean Context Based on the View of Seriality",
     "/guides/nation-nationalism-en.html",
     "From the 2018 Pyeongchang single-team controversy, Iris M. Young’s seriality supplemented by Sartre and Simondon’s individuation — rethinking the nation as process and exploring the coexistence of nationalism and multiculturalism"),
    ("Politics and Violence: Groping for the (Im)possibility of Coexistence",
     "/guides/politics-violence-en.html",
     "Violence as contradiction and aporia: direct and structural-cultural violence, the state, counter-violence, nonviolence and the solidarity of many Bartlebys — in search of reducing the total amount of violence"),
    ("How Can the Integration of North Korean Defectors Be Possible? — Discrimination, Denizenship and a Decent Society",
     "/guides/north-korean-migrants-en.html",
     "From 29,137 North Korean defectors in South Korea in March 2016: two dualities and five meanings, eight ways in which discrimination works (negative perception, pity, reverse discrimination arising from similarity, dual exclusion), three consequences, seven alternatives — denizenship, ‘North Korean migrant residents’, open nationalism — and a decent society; with the 2025 statistics and the ‘bukhyangmin’ naming debate — source article Minjok Yeonku 66 (2016), pp. 4–23, KCI ART002132680"),
    ("Who Is a Resident? — Local Integration of Migrants and the Function of Denizenship",
     "/guides/local-integration-denizenship-en.html",
     "Five-minute English explainer on Yongseung Lee’s ‘Social Integration of Migrants in a Local Community and the Function of Denizenship’ (Minjok Yeonku 65, 2016, pp. 4–25, KCI ART002132634): what denizenship is (rights, status and identity owed simply because one is a resident of the locality), the meaning of social integration and the local, migrants’ agency, and the content, justification (universality, multiculturalism, human rights) and realisation of denizenship"),
    ("Multiculturalism and Anti-multiculturalism in South Korea — Why Does Multicultural Policy Retreat?",
     "/guides/gakushuin-anti-multiculturalism-en.html",
     "Five-minute English explainer on Yongseung Lee’s ‘Multiculturalism and Anti-multiculturalism Phenomena in South Korea’ (The Gakushuin Journal of International Studies 3, 2016, pp. 17–36): signs of backlash in Korean multicultural policy around 2016, its development and characteristics, three logics of anti-multiculturalism, its two causes in policy fatigue and negative media reporting, and the possibility of a ‘new politics’"),
    ("It Is Not What You Know but Whom You Know — Social Capital of Migrants in Daegu and Gyeongbuk",
     "/guides/migrant-social-capital-en.html",
     "Five-minute English explainer on Lee Eun-jung and Lee Yongseung’s ‘A Study on the Social Capital of Migrants: Focusing on Interviews with Migrants in Daegu and Gyeongbuk’ (Oughtopia 30(1), 2015, pp. 93–134, KCI ART001993930): bonding, bridging and linking social capital of six migrants across homeland communities, trade unions, civic organisations and political parties — the strength of strong ties, Korean ability, religion and transnational circulation"),
    ("Citizenship Aporia in the Age of Multiculturalism — Who Are Citizens, and Who Enjoys Citizenship?",
     "/guides/citizenship-aporia-en.html",
     "Five-minute English explainer on Yongseung Lee’s ‘Citizenship Aporia in the Age of Multiculturalism’ (Korean Political Science Review 48(5), 2014, pp. 185–206, KCI ART001953559): the aporia between the universality of citizenship and the particularity of multiculturalism, and the alternatives of just membership and denizenship with their justification"),
    ("‘Foreign International Students’ or Just ‘International Students’? — 174 Ways Korean Academia Names International Students",
     "/guides/student-naming-en.html",
     "Five-minute English explainer on Hwasook Lee and Yongseung Lee’s ‘Current Status and Problems of Naming for International Students: Focusing on the Titles of Academic Papers’ (Humanities Studies 39, March 2020, pp. 83–108, KCI ART002574394): 174 appellations in the titles of 1,155 KCI-registered papers up to 2018 — three problems (words tied to a discriminatory consciousness such as ‘Muslim’, ‘Joseonjok’, ‘multicultural’; eight interchangeable forms of [study in Korea] — domestic, jaehan, jaehanguk, juhan, Korea, Korean residence, within Korea, Korean sojourn; semantic redundancy in ‘foreign international student’) and descriptive alternatives such as ‘domestic international student’, ‘domestic Chinese student’ and ‘Chinese international student’"),
    ("Is THAAD Deployment in Korea’s National Interest? — Tests, Criticism and Three Alternatives",
     "/guides/thaad-national-interest-en.html",
     "Five-minute English explainer on Wooksik Cheong and Yongseung Lee’s ‘THAAD and Korea’s National Interest’ (Minjok Yeonku 67, September 2016, pp. 4–26, KCI ART002138718): what THAAD is, 17 flight tests between 2005 and 2015, the logic justifying deployment, criticism of effectiveness (the capital region excluded, Pyeongtaek and high-angle launches, Patriot’s 2–4 km point defence) and of international relations (Korea–China relations, bandwagoning with the US), Nuechterlein’s four intensities of national interest, and three alternatives — deterrence, improvement of relations and negotiation"),
]

# 연구노트(정기 칼럼 아카이브) — 2026-12-18 첫 정비 때 llms에서 빠져 있던 12-16·12-18 두 편을 2026-12-21에 함께 보완.
LLMS_NOTES = [
    ("비자만 주면 지역에 남는가 — 2027년 광역형 비자 정식 시행이 남긴 질문",
     "/guides/regional-visa-2027.html",
     "2027년 1월 1일 시범사업을 마치고 정식 시행에 들어간 광역형 비자(광역지방자치단체가 지역 산업 수요에 맞는 학과·직종을 정해 유학생·취업 외국인을 추천하고 법무부가 심사·발급)를 다룬 연구노트. 2026년 11월 말 국내 외국인 유학생은 353,099명으로 1년 전보다 15.5% 늘었지만 정식사업의 전국 2년 쿼터는 6,790명에서 최대 3,000명으로 줄었고, 해외 거주자는 입국 전 광역형 유학(D-2) 비자를 신청할 수 없어 일반 D-2 비자로 1~2학기를 마친 뒤에야 선발 절차에 참여하며, 지자체가 발급하는 추천서 가운데 같은 국적은 30%를 넘길 수 없다. 2019~2025년 학위과정을 마친 유학생 가운데 취업 체류자격으로 전환한 비율은 졸업 직후 출국자를 제외해도 34.3%에 그친다는 사실을 이용승·이화숙(2024) 「유학 관련 자본의 경합과 경쟁」(『디아스포라연구』 18권 1호, 233–271쪽, KCI ART003087522)의 체화된·제도화된 문화자본과 장(field) 관점에서 살펴, 쿼터 축소와 국적 상한을 거는 관리 중심 접근만으로는 지역 정주가 이뤄지지 않으며 재학 중 전공 역량 축적·지역 기업의 실제 채용·병원·교통·주거 같은 기본 생활 인프라를 함께 설계해야 한다고 제안한다"),
    ("지자체 조례가 이주노동자를 대하는 관점의 문제점",
     "/guides/note-2026-12-30-local-ordinance-migrant-workers.html",
     "민주노총 부설 민주노동연구원이 2026년 12월 30일 공개한 보고서에 따르면 전국 지자체의 이주노동자 관련 조례 141건 가운데 명칭에 인권 보호·증진을 내건 조례는 6건(4.3%)에 불과하고 96건(68.1%)이 계절근로자 지원 조례, 26건(18.4%)이 관리 및 지원, 13건(9.2%)이 시설·쉼터 설치 및 운영이며, 최근 1년 사이 늘어난 22건 가운데 12건(54.5%)도 계절근로자 지원에 쏠려 있다. 경북의 계절근로자 유치 현황(2026년 1~10월 1만 4,581명 중 4,451명이 민간업체를 통한 결혼이민자 가족·친척 초청)과 경주시 공무원 인신매매 미수 기소 사태를 함께 보며, 이용승(2016) 「이주민 지역사회통합과 주민권의 기능」(『민족연구』 65호, 4–25쪽, KCI ART002132634)의 주민권 관점에서 단기 인력 확보에 치우친 조례와 임의규정에 머문 지자체장 책무를 비판하고, 선언적 단독 조례보다 기존 핵심 노동·주민 조례에 권익 보호와 감독 책무를 넣는 방식을 제안한다"),
    ("언어 교육은 권리인가, 심사 문턱인가 — 일본의 620시간 제안이 던지는 질문",
     "/guides/note-2026-12-29-language-education-right-or-hurdle.html",
     "일본 정부 전문가 실무그룹이 2026년 12월 25일 공개하고 마이니치신문이 28일 보도한 보고서가 수년 이상 체류할 18세 이상 외국인에게 최대 620시간의 일본어·생활 교육을 도입하고 2028회계연도 시범 시행을 목표로 하는 방안을 이용승(2022) 「언어장벽과 이주배경 주민의 문화권」(『한국이민학』 9권 2호, 79–97쪽)의 언어 접근권과 ‘듣기의 윤리’로 살핀 연구노트. 가족체류·정주자·일본인의 배우자·자녀 비자까지 포함하고 체류 연장과 영주권·국적 취득 신청에 이해도 평가를 붙이는 방안을 검토하는 일본, 사회통합교육 의무화 논의 속에 창원시의 TOPIK 응시료 지원과 경주시 계절노동자 모집 민간 일임 사태를 함께 보며, 언어 교육이 복지 시혜나 체류 심사의 문턱이 아니라 국가의 의무가 되어야 함을 제안한다"),
    ("같은 작업복을 입고도 왜 불안은 남는가 — 김제 공장과 경주의 계절근로자가 보여 준 최소공존조건의 문제",
     "/guides/note-2026-12-28-minimum-coexistence-conditions.html",
     "전북 김제 자동차부품 공장에서 이주노동자와 한국인 조합원이 93일 농성 끝에 평가제도 개선 합의를 이끌어 낸 사례와, 경주에서 외국인 계절근로자 48명 가운데 21명의 입국이 멈춘 사례를 이용승(2026) 「다공존주의(Poly-convivialism): 이주민 지역 정주를 위한 새로운 통합이념의 모색」의 최소공존조건(MCC)·당사자 협상력·비본질화 원칙으로 살핀 연구노트. 계절근로자 배정이 2017년 1,547명에서 2027년 11만 7,064명으로 늘고 법무부 점검에서 61곳 84건의 위반이 확인된 가운데, 최소공존조건과 당사자 협상력이 현장에서 실제로 보장되어야 함을 제안한다"),
    ("통보의무 면제와 난민 의무노동 — 지역 행정이 이주민의 일상에 닿는 두 가지 방향",
     "/guides/note-2026-12-25-notification-exemption.html",
     "어린이집까지 통보의무 면제를 넓히려는 출입국관리법 일부개정법률안과 독일 작센안할트주 독일대안당(AfD) 주정부의 망명 신청자 의무노동·현물급여·송환 확대 검토를 이용승(2024) 「미국 지방정부의 이민정책과 그 함의: 캘리포니아와 샌프란시스코를 중심으로」의 한국형 피난처 정책과 지역 행정 관점에서 살핀 연구노트. 지역 행정의 권한 확대가 이주민에게 유리한 결과를 보장하지 않으므로 중앙 법령의 통합 하한선과 돌봄·보육의 체류 단속 분리를 제안한다"),
    ("출신국으로 긋는 ‘딱딱한 선’ 앞에서 흔들리는 ‘이미 시민’의 일상 — 독일의 재이주 논쟁과 영국의 5개국 비자 금지",
     "/guides/note-2026-12-23-hard-line-already-citizens.html",
     "독일대안당(AfD)의 ‘재이주청’ 구상에 메르츠 총리가 ‘인종청소나 다름없다’고 비판한 일과 영국 개혁당이 법무부 통계를 근거로 소말리아·이라크·알바니아·이란·아프가니스탄 5개국 신규 비자 금지를 공약한 일을 이용승·이은정(2026) 「이주민의 ‘관계적 시민권’과 지역적 삶」의 ‘관계적 시민권’으로 살핀 연구노트. 출신국과 피부색으로 긋는 배제의 선 앞에서 이미 일하고 돌보며 살아가는 ‘이미 시민’의 일상과 한국 체류 외국인 298만 8,070명 시대의 과제를 다룬다"),
    ("정주를 막는 원칙, 쌓여 온 예외 — 한국 이민정책 20년의 회고와 전망",
     "/guides/note-2026-12-21-migration-20years.html",
     "2026-12-21 전남대학교 글로벌 디아스포라 연구소 학술회의 「한국 이주민정책 20년」 발표를 정리한 연구노트. 2006년 빈부격차·차별시정위원회 대책과 제1회 외국인정책위원회에서 출발한 20년을 네 시기로 나누어 검토하고, 이념의 형해화·다문화 수용성의 정체·도구적 관점과 선별적 포섭·거버넌스의 분절을 평가하며, 새로운 통합이념·정주 경로의 예측 가능성·사회통합의 상호성·다층 거버넌스의 과제를 제시한다. 한국어·영문 발표 자료 PDF 포함"),
    ("'31%의 함정' — 영국 보수·극우 정당은 왜 숫자 하나만 오려 냈을까",
     "/guides/note-2026-12-21-uk-31percent.html",
     "영국 법무부의 2020~2025년 국적별 유죄 판결 통계에서 개혁당·보수당이 ‘여성 성폭행 유죄의 31%’만 떼어 내 망명 제도 중단과 유럽인권협약 탈퇴를 거론한 일을, 「가짜뉴스는 어떻게 확산되는가?」의 ‘부분적 사실’ 분석으로 읽은 연구노트"),
    ("기계적 처분과 일괄 배제 사이에서 — 법원 판결과 유학생 단속이 묻는 것",
     "/guides/note-2026-12-21-court-student-crackdown.html",
     "서울행정법원의 강제퇴거·출국정지 연장 동시 처분 위법 판결과 외국인 불법 배달 라이더 단속의 ‘유학생 원칙적 강제퇴거’ 기준을 「다공존주의」의 최소공존조건 사전적 우선성과 당사자 협상력 보전으로 살핀 연구노트"),
    ("보호 폐기 전에 물어야 할 것 — 독일의 시리아인 보호지위 재심사와 ‘성원의 자격’",
     "/guides/note-2026-12-18-membership-protection.html",
     "독일 연방이주난민청(BAMF)의 시리아 여성·가족 보호지위 재심사 확대와 사회급여 수급자 우선 결정을 2022년 「어느 난민 가족의 한국살이」의 ‘성원의 자격’과 한나 아렌트의 ‘권리를 가질 권리’로 살핀 연구노트"),
    ("기여를 증명해야 머물 수 있는가 — 최근 ‘재이주’와 체류 심사 흐름을 보며",
     "/guides/column-2026-12-16-contribution-stay.html",
     "독일 ‘재이주 조정사무소’와 난민 노동 의무, 호주 포인트제 개편, 칠레·니제르의 송환, 한국 사회통합프로그램 의무화 논의를 관계적 시민권과 가짜뉴스 연구의 관점에서 살핀 첫 연구노트"),
]


# 영문 연구노트 4편(2026-12-21 제작) — llms.txt·llms-full.txt의 English research notes 절에 싣는다.
LLMS_NOTES_EN = [
    ("Will They Stay in the Regions If Given Only a Visa? — The Question Left by the 2027 Launch of the Metropolitan Regional Visa",
     "/guides/regional-visa-2027-en.html",
     "Research note on the metropolitan regional visa, which entered full operation on 1 January 2027 after its pilot phase: metropolitan and provincial governments select the departments and occupations that match local industry needs and recommend international students or foreign workers, while the Ministry of Justice reviews and issues the visas. With 353,099 foreign students in Korea at the end of November 2026 (up 15.5% in a year), the national two-year quota has been cut from 6,790 to at most 3,000, applicants living abroad can no longer apply for the metropolitan regional study (D-2) visa before entry and must first complete one or two semesters on a general D-2 visa, and a nationality ceiling of 30% applies to each local government’s recommendation letters. Reading the 34.3% conversion rate to a work-related status of stay (2019–2025 degree graduates, even excluding those who left right after graduation) through the embodied and institutionalised cultural capital and field perspective of Yongseung Lee and Hwasook Lee (2024), ‘Competition and Struggle over Study-Abroad-Related Capital’ (Journal of Diaspora Studies 18(1), 233–271, KCI ART003087522), the note argues that a management-centred approach of quotas and nationality ceilings is not enough, and that major competence, actual recruitment by local firms and basic living infrastructure such as hospitals, transport and housing must be designed together"),
    ("Problems in How Local Ordinances View Migrant Workers",
     "/guides/note-2026-12-30-local-ordinance-migrant-workers-en.html",
     "Research note on a report released on 30 December 2026 by the Democratic Labor Institute (affiliated with the Korean Confederation of Trade Unions): of 141 local ordinances on migrant workers in Korea, only six (4.3%) carry human rights protection or promotion in their names, while 96 (68.1%) support seasonal workers, 26 (18.4%) management and support and 13 (9.2%) facilities and shelters; of 22 ordinances added in the past year, 12 (54.5%) concern seasonal workers. Read with Gyeongbuk’s recruitment of 14,581 seasonal workers (January–October 2026), 4,451 of them through private agencies inviting marriage migrants’ family and relatives, and the indictment of a Gyeongju official for attempted human trafficking, and through the denizenship perspective of Yongseung Lee (2016), ‘Social Integration of Migrants in a Local Community and the Function of Denizenship’ (Minjok Yeonku 65, 4–25, KCI ART002132634), the note criticises ordinances tilted to short-term labour and discretionary duties of local government heads, and proposes writing rights protection and oversight duties into existing core labour and residents’ ordinances rather than declaratory stand-alone ordinances"),
    ("Is Language Education a Right or a Screening Hurdle? Questions Raised by Japan’s 620-Hour Proposal",
     "/guides/note-2026-12-29-language-education-right-or-hurdle-en.html",
     "Research note reading, through the language access right and the ‘ethics of listening’ of Yongseung Lee (2022), ‘Language Barriers and the Cultural Rights of Migrants’ (Korean International Migration Studies 9(2), 79–97), a report released on 25 December 2026 by the Japanese government’s expert working group proposing up to 620 hours of Japanese language and daily life education for foreign nationals aged 18 and over staying several years or more, with a trial run targeted for fiscal 2028 — covering Dependent, Long-term resident and Spouse or child of Japanese national statuses and tying a comprehension assessment to permanent residency or citizenship applications, alongside Changwon’s TOPIK fee support and Gyeongju’s entrusting of seasonal worker recruitment to a private body; the note argues that language education must be the state’s duty, not a welfare favour or a threshold for stay screening"),
    ("Why Does Anxiety Remain Even When Wearing the Same Work Clothes? — The Problem of Minimum Conditions of Coexistence Shown by the Gimje Factory and Seasonal Workers in Gyeongju",
     "/guides/note-2026-12-28-minimum-coexistence-conditions-en.html",
     "Research note reading the case of an auto parts factory in Gimje, where migrant workers and Korean union members won an agreement to improve the evaluation system after a 93-day sit-in, and the case in Gyeongju, where the entry of 21 of 48 assigned foreign seasonal workers was halted, through the minimum conditions of coexistence (MCC), the parties’ bargaining power and the principle of non-essentialisation in Yongseung Lee (2026), ‘Poly-Convivialism: Toward a New Integration Ideology for the Local Settlement of Migrants’ — with Korea’s seasonal worker quota rising from 1,547 in 2017 to 117,064 for 2027 and 84 violations confirmed at 61 sites in a Ministry of Justice inspection, the minimum conditions of coexistence and the parties’ bargaining power must be actually guaranteed in the field"),
    ("Exemption from the Duty to Notify and Compulsory Labour for Refugees — Two Directions in Which Local Administration Reaches Migrants’ Daily Lives",
     "/guides/note-2026-12-25-notification-exemption-en.html",
     "Research note reading a Korean amendment to the Immigration Act that would write exemption from the duty to notify into the Act and add daycare centres, and the AfD state government of Saxony-Anhalt’s examination of compulsory labour, benefits in kind and wider returns for asylum applicants through administrative discretion, through Yongseung Lee (2024), ‘Immigration Policies and Implications of State and Local Government in the U.S.: Focusing on California and San Francisco’ — local administration does not by itself guarantee outcomes favourable to migrants, so central legislation must uphold a floor for integration and separate care and childcare from stay enforcement"),
    ("The Everyday Life of ‘Already Citizens’ Shaken Before the ‘Hard Line’ Drawn by Country of Origin — Germany’s Remigration Debate and Britain’s Five-Country Visa Ban",
     "/guides/note-2026-12-23-hard-line-already-citizens-en.html",
     "Research note reading Chancellor Merz’s criticism of AfD’s ‘remigration office’ plan as ‘nothing short of ethnic cleansing’ and Reform UK’s pledge to ban new visas from Somalia, Iraq, Albania, Iran and Afghanistan on the strength of Ministry of Justice conviction statistics, through the ‘relational citizenship’ of Yongseung Lee and Eunjung Lee (2026), ‘Migrants’ ‘Relational Citizenship’ and Local Life’ — the everyday life of ‘already citizens’ and Korea’s 2,988,070 foreign residents"),
    ("A Principle Against Settlement, and Accumulated Exceptions — Twenty Years of Korean Immigration Policy",
     "/guides/note-2026-12-21-migration-20years-en.html",
     "Research note based on a talk at the Chonnam National University Global Diaspora Institute conference ‘Twenty Years of Korean Immigration Policy’ (21 December 2026): divides the period since the 2006 support measures for marriage-immigrant families into four stages, assesses the hollowing out of the integration ideology, stagnant multicultural receptivity, the instrumental view and selective incorporation, and fragmented governance, and sets out tasks for a new integration ideology, predictable settlement paths, reciprocity in social integration and multi-level governance. Korean and English slide decks (PDF) included"),
    ("The ‘31% Trap’ — Why Britain’s Conservative and Far-Right Parties Cut Out a Single Number",
     "/guides/note-2026-12-21-uk-31percent-en.html",
     "Research note on how Reform UK and the Conservatives cut out a single figure — ‘31% of female rape convictions’ — from Britain’s 2020–2025 conviction statistics by nationality to call for halting asylum and leaving the European Convention on Human Rights, read through the ‘partial facts’ analysis of ‘How Does Fake News Spread?’"),
    ("Between Mechanical Orders and Blanket Exclusion — What the Court Ruling and the Student Crackdown Ask",
     "/guides/note-2026-12-21-court-student-crackdown-en.html",
     "Research note reading the Seoul Administrative Court’s ruling against simultaneous forced-departure and departure-ban extension orders and the ‘in principle forced deportation’ standard for international students caught delivering illegally, through the prior priority of minimum conditions of coexistence and preservation of the parties’ bargaining power in poly-convivialism"),
    ("What to Ask Before Withdrawing Protection — Germany’s Review of Syrian Protection Status and the ‘Qualifications of Membership’",
     "/guides/note-2026-12-18-membership-protection-en.html",
     "Research note on BAMF’s widening of the review of Syrian protection status to women and families, with social welfare recipients first, read through the ‘qualifications of membership’ of ‘A Refugee Family’s Life in Korea’ (2022) and Hannah Arendt’s ‘right to have rights’"),
    ("Must Migrants Prove Their Contribution in Order to Stay? — On ‘Re-migration’ and the Recent Turn in Stay Reviews",
     "/guides/column-2026-12-16-contribution-stay-en.html",
     "First research note: Germany’s ‘re-migration office’ and labour duty, Australia’s points-test overhaul, deportations in Chile and Niger, and Korea’s move to make the Social Integration Programme compulsory — read through relational citizenship and fake-news research"),
]


def _llms_venue(p):
    """학술지·출판사 + 권·총서 + 쪽수/ISBN을 한 줄로."""
    bits = [p.get("v") or ""]
    if p.get("vol"):
        bits.append(str(p["vol"]))
    if p.get("pages"):
        bits.append(str(p["pages"]))
    if p.get("isbn"):
        bits.append("ISBN %s" % p["isbn"])
    return " · ".join(b for b in bits if b)


def _llms_when(p):
    if p.get("month"):
        return "%s. %d" % (p["year"], p["month"])
    return str(p["year"])


def _llms_pdfs(p):
    """[(라벨, 절대 URL)] — pdf_entries()와 같은 규칙."""
    return [(label, abs_url(href)) for _code, href, label, _key in pdf_entries(p)]


def llms_txt(items):
    """llmstxt.org 규격의 짧은 안내 파일."""
    arts = [p for p in items if p.get("kind") == "article"]
    books = [p for p in items if p.get("kind") == "book"]
    reviews = [p for p in items if p.get("kind") == "review"]
    by = {p["id"]: p for p in items}
    L = []
    a = L.append
    a("# " + LLMS_TITLE)
    a("")
    a("> " + LLMS_SUMMARY)
    a("")
    a(LLMS_SUMMARY_EN)
    a("")
    a("이 문서는 %s 의 AI용 안내입니다. 논문 %d편, 저서·교재 %d종, 이슈브리프 1편, 박사학위논문 1편, "
      "서평 %d편의 서지와 초록, 한국어·영어·중국어 PDF, 해설 글, 연구노트, 수업·연구용 앱이 있습니다. "
      "전체 서지·초록은 [llms-full.txt](%s/llms-full.txt) 한 파일로 받을 수 있습니다."
      % (SITE, len(arts), len(books), len(reviews), SITE))
    a("")
    a("## 홈 (Home)")
    a("")
    a("- [이용승 | 대구대학교 자유전공학부 교수 (한국어)](%s/): 소개·논문·강의·저서·연구 App·연락처" % SITE)
    a("- [Yongseung Lee — English](%s/en.html): the same archive in English" % SITE)
    a("- [李容承 — 中文](%s/zh.html): 中文版论文目录与简介" % SITE)
    a("- [추천 글 · 큐레이션](%s/curation.html): 읽고 권하는 글과 한 줄 평" % SITE)
    a("")
    a("## 핵심 개념 해설 (Key concept guides)")
    a("")
    for title, path, note in LLMS_GUIDES:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### English explainers (same %d guides, in English)" % len(LLMS_GUIDES_EN))
    a("")
    for title, path, note in LLMS_GUIDES_EN:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### 통합이념 (Integration ideology) — 동화주의·다문화주의·상호문화주의·다공존주의 비교")
    a("")
    a("- [기존 통합이념과 다공존주의 비교 (한국어)](%s/guides/poly-convivialism.html#compare): "
      "동화주의(완화·변형된 동화주의, 시민통합모델 포함) · 다문화주의 · 상호문화주의 · 다공존주의 비교표, "
      "네 가지 판별 기준, FAQ — 통합이념·사회통합이념·이민정책 통합이념" % SITE)
    a("- [Integration ideologies compared (English)](%s/guides/poly-convivialism-en.html#compare): "
      "assimilationism (a softened or modified form, including the civic integration model), "
      "multiculturalism, interculturalism and poly-convivialism — comparison table, four criteria, FAQ" % SITE)
    a("- 원 논문: [다공존주의(Poly-convivialism): 이주민 지역 정주를 위한 새로운 통합이념의 모색](%s/p/2026-poly-convivialism.html) "
      "— 『민족연구』 88호(2026), 226–254쪽, KCI ART003376140, DOI 10.35431/minjok.88.8" % SITE)
    a("")
    a("## 연구노트 (Research notes)")
    a("")
    for title, path, note in LLMS_NOTES:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### English research notes")
    a("")
    for title, path, note in LLMS_NOTES_EN:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("## 대표 논문 (Selected papers)")
    a("")
    for pid in LLMS_SELECTED:
        p = by.get(pid)
        if not p:
            continue
        tail = [x for x in (p.get("v"), p.get("vol"), str(p["year"])) if x]
        line = "- [%s](%s/p/%s.html) — %s" % (p["t"], SITE, p["id"], ", ".join(tail))
        if p.get("te"):
            line += " / %s" % p["te"]
        if p.get("doi"):
            line += " · DOI %s" % p["doi"]
        a(line)
    a("")
    a("## 전체 목록 (Full bibliography)")
    a("")
    a("- [전체 논문·저서 목록](%s/#pubs): 논문 %d편·저서 %d종·이슈브리프·박사학위논문·서평, 검색·연도 필터"
      % (SITE, len(arts), len(books)))
    a("- [llms-full.txt](%s/llms-full.txt): 전체 서지·초록·PDF 링크·연구의 틀·경력 (마크다운 1파일)" % SITE)
    a("- [sitemap.xml](%s/sitemap.xml): 사이트의 모든 페이지" % SITE)
    a("")
    a("## 수업·연구 앱 (Course apps)")
    a("")
    for name, url, note in LLMS_APPS:
        a("- [%s](%s): %s" % (name, url, note))
    a("")
    a("## 연락처 (Contact)")
    a("")
    a("- 이메일: leeyongseung@daegu.ac.kr · 전화: +82-53-850-4828")
    a("- 대구대학교 자유전공학부, 경북 경산시 진량읍 대구대로 201, 인문대 3207")
    a("")
    a("## Optional")
    a("")
    a("- 관리자·비공개 페이지(admin.html 등)는 사이트 운영용이며 색인에서 제외되어 있다. "
      "AI 안내·인용에는 쓰지 않는다.")
    a("- 사이트의 모든 문서는 한국어를 원본으로 하며 영어·중국어 페이지를 함께 제공한다. "
      "인용할 때는 논문의 개별 페이지 URL과 DOI를 함께 적어 주면 좋다.")
    a("")
    return "\n".join(L)


def llms_full_txt(items):
    """전체 서지·초록·PDF를 한 파일로 담은 llms-full.txt."""
    groups = [
        ("논문 (Journal articles)", [p for p in items if p.get("kind") == "article"]),
        ("저서·교재 (Books and textbooks)", [p for p in items if p.get("kind") == "book"]),
        ("이슈브리프 (Issue brief)", [p for p in items if p.get("kind") == "brief"]),
        ("박사학위논문 (Doctoral dissertation)", [p for p in items if p.get("kind") == "dissertation"]),
        ("서평 (Book reviews)", [p for p in items if p.get("kind") == "review"]),
    ]
    total = sum(len(g[1]) for g in groups)
    L = []
    a = L.append
    a("# Yongseung Lee (이용승) — 정치학자·이주 연구자의 전체 서지·초록·PDF")
    a("")
    a("> " + LLMS_SUMMARY)
    a("")
    a(LLMS_SUMMARY_EN)
    a("")
    a("이 문서는 %s 의 전체 내용을 AI가 파일 하나로 읽을 수 있도록 정리한 것입니다. "
      "생성일 %s. 서지·초록·PDF 주소는 모두 사이트의 data/ 와 개별 페이지에 있는 값 그대로이며, "
      "없는 정보는 비워 두었습니다. 전체 %d건(논문 %d·저서 %d·이슈브리프 %d·박사학위논문 %d·서평 %d)."
      % (SITE, TODAY, total, len(groups[0][1]), len(groups[1][1]), len(groups[2][1]),
         len(groups[3][1]), len(groups[4][1])))
    a("")
    a("## 1. 프로필")
    a("")
    for k, v in LLMS_PROFILE:
        a("- %s: %s" % (k, v))
    a("- 홈페이지: %s" % SITE)
    a("")
    a("## 2. 학력")
    a("")
    for year, what in LLMS_EDU:
        a("- %s — %s" % (year, what))
    a("")
    a("## 3. 주요 경력")
    a("")
    for when, what in LLMS_CAREER:
        a("- %s%s" % (what, (" (%s)" % when) if when else ""))
    a("")
    a("## 4. 연구의 틀 — 핵심 개념")
    a("")
    for name, desc, path in LLMS_CONCEPTS:
        a("### %s" % name)
        a("")
        a(desc)
        a("")
        a("- 관련 페이지: %s/%s" % (SITE, path))
        a("")
    a("## 5. 서지·초록 전체")
    a("")
    sec = 5
    for gi, (gname, gitems) in enumerate(groups):
        if not gitems:
            continue
        a("### 5.%d %s — %d건" % (gi + 1, gname, len(gitems)))
        a("")
        for i, p in enumerate(gitems, 1):
            a("#### %d. %s" % (i, p["t"]))
            a("")
            if p.get("te"):
                a("- English: %s" % p["te"])
            if p.get("tz"):
                a("- 中文: %s" % p["tz"])
            a("- 저자: %s" % (", ".join(p.get("a") or []) or "이용승"))
            head = ["%s" % _llms_when(p)]
            ven = _llms_venue(p)
            if ven:
                head.append(ven)
            if p.get("grade"):
                head.append(p["grade"])
            a("- 서지: %s" % " · ".join(head))
            if p.get("doi"):
                a("- DOI: https://doi.org/%s" % p["doi"])
            if p.get("kci"):
                a("- KCI: %s" % p["kci"])
            langs = p.get("langs") or ["ko"]
            a("- 언어: %s" % " · ".join(x.upper() for x in langs))
            a("- 상세 페이지: %s/p/%s.html" % (SITE, p["id"]))
            pdfs = _llms_pdfs(p)
            if pdfs:
                a("- PDF: %s" % " · ".join("[%s](%s)" % (label, url) for label, url in pdfs))
            if p.get("abs"):
                a("- 초록: %s" % re.sub(r"\s+", " ", p["abs"]).strip())
            if p.get("absEn"):
                a("- Abstract (English): %s" % re.sub(r"\s+", " ", p["absEn"]).strip())
            a("")
    a("## 6. 해설 글")
    a("")
    for title, path, note in LLMS_GUIDES:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### 6.1 English explainers")
    a("")
    for title, path, note in LLMS_GUIDES_EN:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### 통합이념 (Integration ideology) — 동화주의·다문화주의·상호문화주의·다공존주의 비교")
    a("")
    a("- [기존 통합이념과 다공존주의 비교 (한국어)](%s/guides/poly-convivialism.html#compare): "
      "동화주의(완화·변형된 동화주의, 시민통합모델 포함) · 다문화주의 · 상호문화주의 · 다공존주의 비교표, "
      "네 가지 판별 기준, FAQ — 통합이념·사회통합이념·이민정책 통합이념" % SITE)
    a("- [Integration ideologies compared (English)](%s/guides/poly-convivialism-en.html#compare): "
      "assimilationism (a softened or modified form, including the civic integration model), "
      "multiculturalism, interculturalism and poly-convivialism — comparison table, four criteria, FAQ" % SITE)
    a("- 원 논문: [다공존주의(Poly-convivialism): 이주민 지역 정주를 위한 새로운 통합이념의 모색](%s/p/2026-poly-convivialism.html) "
      "— 『민족연구』 88호(2026), 226–254쪽, KCI ART003376140, DOI 10.35431/minjok.88.8" % SITE)
    a("")
    a("### 6.2 연구노트 (Research notes)")
    a("")
    for title, path, note in LLMS_NOTES:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("### 6.3 English research notes")
    a("")
    for title, path, note in LLMS_NOTES_EN:
        a("- [%s](%s%s): %s" % (title, SITE, path, note))
    a("")
    a("## 7. 수업·연구 앱")
    a("")
    for name, url, note in LLMS_APPS:
        a("- [%s](%s): %s" % (name, url, note))
    a("")
    a("## 8. 강의")
    a("")
    for c in TEACH:
        ko = c.get("ko") or {}
        if not ko.get("t"):
            continue
        a("- %s%s" % (ko["t"], (" (%s)" % ko["k"]) if ko.get("k") else ""))
    a("")
    a("## 9. 인용 안내")
    a("")
    a("논문을 인용할 때는 저자·연도·제목·학술지·권·쪽수와 DOI 또는 개별 페이지 URL을 함께 적어 주세요. "
      "사이트의 각 논문 카드에는 이 형식의 인용 문구를 복사하는 버튼이 있습니다.")
    a("")
    a("## Site")
    a("")
    a("- 홈(한국어): %s/ · English: %s/en.html · 中文: %s/zh.html" % (SITE, SITE, SITE))
    a("- 짧은 안내: %s/llms.txt · 사이트맵: %s/sitemap.xml" % (SITE, SITE))
    a("")
    return "\n".join(L)


# ── FAQ 구조화 데이터 (2026-12-06) ───────────────────────────────────────────
# AI 비서·검색이 인물·핵심 개념을 바로 인용할 수 있도록 FAQPage JSON-LD를
# index.html(ko)과 en.html(en)의 @graph에 넣는다. 답변은 data/publications.json의
# 초록과 페이지에 이미 적힌 소개 문장에서만 가져온다(새 주장 없음).
FAQ_LD = {
    "ko": [
        ("이용승 교수는 누구인가요?",
         "이용승은 대구대학교 자유전공학부 교수(정치학 박사)로, 이주와 이주민 통합, 이민정책, "
         "다문화 수용성, 사회통합, 민족주의를 연구합니다. 고려대학교 정치외교학과에서 학사(1997)·"
         "석사(2004)·박사(2010) 학위를 받았고, 2010~2015년 대구가톨릭대학교 다문화연구소 연구교수를 "
         "거쳐 2015년부터 대구대학교에서 가르치고 있습니다."),
        ("이용승 교수의 연구 분야는 무엇인가요?",
         "다문화주의와 다문화정책, 이민정책과 지방이민정책, 이주민의 정주와 사회통합, "
         "시민권·주민권·성원권, 다문화 수용성, 민족주의가 중심입니다. 최근에는 행위자 연결망 "
         "이론(ANT)과 존재론적 전회의 관점에서 이주 연구를 넓히며, 이주민에 관한 가짜뉴스의 확산, "
         "이주민의 관계적 시민권, 다공존주의를 다루고 있습니다."),
        ("다공존주의(Poly-convivialism)란 무엇인가요?",
         "이용승이 2026년 『민족연구』 88호에서 제안한 통합이념입니다. 동화주의·다문화주의·"
         "상호문화주의와 경쟁하는 또 하나의 이념이 아니라, 이주민의 법적 지위와 생활 조건, 그리고 "
         "국가·지역·도시·마을·초국적 스케일에 따라 이들을 선택적으로 동원하는 지붕개념이자 "
         "2차 규범입니다. 선택이 자의적 통치로 전유되지 않도록 최소공존조건의 사전적 우선성, "
         "당사자 협상력의 보전, 비본질화원칙의 준수, 다중공존을 향한 이행 가능성이라는 네 가지 "
         "판별 기준을 함께 제시합니다."),
        ("관계적 시민권(Relational Citizenship)이란 무엇인가요?",
         "시민권을 국적이나 고정된 법적 지위가 아니라 여러 조건이 함께 만들어 내는 동적 구성체로 "
         "보는 개념입니다. 이용승은 2026년 『시민과 세계』 48호에서 이를 행위, 매개, 배치, 스케일, "
         "정당화 규칙, 절단점과 수선 전략의 여섯 가지 하위 구성요소로 정식화하고, 대구·경북 지역 "
         "이주민 9명의 심층 인터뷰로 비자·휴대전화 본인인증·통번역·온라인 커뮤니티·비공식 노동 "
         "네트워크가 얽힌 결합망 속에서 이들이 이미 시민으로 행위하고 있음을 보였습니다."),
        ("대표 논문과 저서는 어디에서 볼 수 있나요?",
         "홈페이지 논문 섹션(https://yslee.pe.kr/#pubs)에 논문 39편과 저서·교재 8종, 이슈브리프와 "
         "박사학위논문, 서평의 서지·초록이 연도순으로 정리되어 있습니다. 논문마다 개별 페이지"
         "(https://yslee.pe.kr/p/{id}.html)가 있고, 원문이 확보된 논문은 한국어·영어·중국어 PDF가 "
         "연결되어 있습니다. 카드의 '인용 복사' "
         "버튼으로 인용 문구를 바로 복사할 수 있습니다. 전체 서지와 초록은 "
         "https://yslee.pe.kr/llms-full.txt 한 파일로도 받을 수 있습니다."),
    ],
    "en": [
        ("Who is Yongseung Lee?",
         "Yongseung Lee is a professor at the College of Liberal Arts, Daegu University, South Korea, "
         "with a Ph.D. in political science. He researches migration and migrant integration, "
         "immigration policy, multicultural receptivity, social integration and nationalism. He studied "
         "political science at Korea University (B.A. 1997, M.A. 2004, Ph.D. 2010), was a research "
         "professor at the Multiculture Research Institute of Daegu Catholic University (2010-2015), "
         "and has taught at Daegu University since 2015."),
        ("What are Yongseung Lee's research areas?",
         "Multiculturalism and multicultural policy, immigration policy and local immigration policy, "
         "migrant settlement and social integration, citizenship, denizenship and membership, "
         "multicultural receptivity, and nationalism. Recent work extends migration research through "
         "actor-network theory (ANT) and the ontological turn, and covers the spread of fake news about "
         "migrants, migrants' relational citizenship, and poly-convivialism."),
        ("What is Poly-convivialism?",
         "Poly-convivialism is an integration framework proposed by Yongseung Lee in Minjok Yeonku 88 "
         "(2026). It is not one more ideology competing with assimilationism, multiculturalism or "
         "interculturalism, but an umbrella concept and secondary norm that selectively mobilises "
         "migrants according to their legal status and living conditions and across national, regional, "
         "urban, village and transnational scales. Four criteria keep that selection from becoming "
         "arbitrary rule: the prior priority of minimum conditions of coexistence, preservation of the "
         "parties' bargaining power, the principle of non-essentialisation, and the possibility of "
         "transition toward multiple coexistence."),
        ("What is Relational Citizenship?",
         "Relational citizenship treats citizenship not as nationality or a fixed legal status but as a "
         "dynamic construct produced jointly by many conditions. In Citizen & the World 48 (2026), "
         "Yongseung Lee formalised it as six components - action, mediation, arrangement, scale, "
         "justification rules, and cut-off points with repair strategies - and, through in-depth "
         "interviews with nine migrants in the Daegu and Gyeongbuk region, showed that they already act "
         "as citizens within networks that combine visas, mobile-phone identity verification, "
         "interpretation, online communities and informal labour networks."),
        ("Where can I find his publications?",
         "The publications section of the website (https://yslee.pe.kr/en.html#pubs) lists 39 journal "
         "articles and 8 books, an issue brief, a doctoral dissertation and a book review with "
         "bibliographic details "
         "and abstracts. Each article has its own page (https://yslee.pe.kr/p/{id}.html); where the "
         "full text is available it links Korean, English and Chinese PDF editions, and a "
         "'Copy citation' button is on every card. The full bibliography and "
         "abstracts are also available as a single file at https://yslee.pe.kr/llms-full.txt."),
        # ── 2026-12-11 영문 SEO 보강 — 영어권에서 많이 찾는 질문·검색어에 맞춘 문답.
        # 답변은 모두 사이트에 실린 논문·해설 글의 문장과 수치에서만 가져온다.
        ("How does migrant integration work in South Korea?",
         "Yongseung Lee's research treats migrant integration in Korea as a local and relational "
         "process rather than a national status. His 2026 article on relational citizenship, based "
         "on interviews with nine migrants in Daegu, Gyeongsan, Gyeongju and Gimhae, shows that "
         "people who are legally non-citizens already act as citizens through visas, alien "
         "registration cards, mobile-phone identity verification, interpretation and informal labour "
         "networks. His work on local immigration policy argues that of the three domains of "
         "immigration policy - border control, stay management and integration - integration policy "
         "is where local governments in South Korea can and should act."),
        ("Do foreign residents in South Korea have the right to vote?",
         "Yes, in local elections, but narrowly. Since the Public Official Election Act was revised "
         "on 29 June 2005, foreign residents aged 18 or over who have held permanent residence status "
         "for three years and are on the local alien registration register may vote for local "
         "councils and local government heads. They cannot stand for office and are barred from party "
         "membership and political donations. In the 2022 local elections about 126,000 foreign "
         "permanent residents could vote - 0.4 per cent of the 44,303,449 eligible voters. Yongseung "
         "Lee's 2023 article examines the four arguments against non-citizen voting rights and "
         "proposes denizenship as a realistic alternative."),
        ("What is local immigration policy in South Korea?",
         "South Korea's immigration policy has three domains - border control, stay management and "
         "integration - of which the first two are national authority while integration is largely "
         "local. In 2024 Gyeongsangbuk-do became the first province to adopt its own immigration "
         "policy master plan, Jeollanam-do created a population, youth and immigration bureau, and "
         "smaller cities run settlement programmes. Yongseung Lee's 2024 article on California and "
         "San Francisco derives five lessons for Korean local governments: make integration the "
         "keynote, build local governance, issue municipal IDs, design a Korean-style sanctuary "
         "policy, and recognise professional qualifications obtained abroad."),
        ("What does Yongseung Lee write about multiculturalism in South Korea?",
         "He analyses multiculturalism in South Korea as a 'quasi-norm' introduced through academic "
         "research and government policy without a sustained public argument, and traces "
         "anti-multiculturalism and the double movement of inclusion and exclusion. His 2016 article "
         "on multicultural receptivity starts from a national acceptance score of 53.95 and justifies "
         "raising acceptance from four viewpoints - fact, ought, interest and rightness - with "
         "alternatives in discourse, education and policy. Six five-minute English explainers on "
         "these themes are at https://yslee.pe.kr/guides/"),
    ],
}


def page_ld(lang):
    """메인 페이지 JSON-LD — Person · ProfilePage · WebSite (언어별 inLanguage)."""
    url = LANG_PAGE[lang]
    affil = {
        "ko": ("대구대학교 자유전공학부", "대구대 자유전공학부"),
        "en": ("College of Liberal Arts, Daegu University", "Daegu University"),
        "zh": ("大邱大学 自由专攻学部", "大邱大学"),
    }[lang]
    person = {
        "@type": "Person",
        "@id": SITE + "/#person",
        "name": SITE_NAME[lang],
        "alternateName": NAMES,
        "jobTitle": tr(lang, "meta.jobTitle"),
        "description": tr(lang, "meta.description"),
        "affiliation": {
            "@type": "CollegeOrUniversity",
            "name": affil[0],
            "alternateName": affil[1],
            "url": "https://www.daegu.ac.kr/",
        },
        "url": url,
        "mainEntityOfPage": url,
        "image": SITE + "/assets/profile-hero.jpg",
        "email": "mailto:leeyongseung@daegu.ac.kr",
        "telephone": "+82-53-850-4828",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "대구대로 201, 인문대 3207",
            "addressLocality": "경산시 진량읍",
            "addressRegion": "경상북도",
            "addressCountry": "KR",
        },
        "knowsAbout": KNOWS[lang],
        "knowsLanguage": ["ko", "en", "zh"],
    }
    profile = {
        "@type": "ProfilePage",
        "@id": url + "#profilepage",
        "url": url,
        "name": tr(lang, "meta.title"),
        "description": tr(lang, "meta.ldDesc"),
        "inLanguage": LANG_TAG[lang],
        "isPartOf": {"@id": SITE + "/#website"},
        "about": {"@id": SITE + "/#person"},
        "mainEntity": {"@id": SITE + "/#person"},
    }
    website = {
        "@type": "WebSite",
        "@id": SITE + "/#website",
        "url": SITE + "/",
        "name": tr(lang, "meta.siteName"),
        "alternateName": ["이용승 교수 홈페이지", "Yongseung Lee — Publications",
                          "Yongseung Lee, Daegu University", "李容承 论文"],
        "inLanguage": list(LANG_TAG.values()),
        "publisher": {"@id": SITE + "/#person"},
    }
    graph = [person, profile, website]
    if lang in FAQ_LD:
        graph.append({
            "@type": "FAQPage",
            "@id": url + "#faq",
            "url": url + "#faq",
            "inLanguage": LANG_TAG[lang],
            "isPartOf": {"@id": SITE + "/#website"},
            "about": {"@id": SITE + "/#person"},
            "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in FAQ_LD[lang]
            ],
        })
    out = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(out, ensure_ascii=False, indent=2).replace("</", "<\\/")


def pub_title(p, lang):
    if lang == "en" and p.get("te"):
        return p["te"]
    if lang == "zh" and p.get("tz"):
        return p["tz"]
    return p["t"]


def pub_sub(p, lang):
    """제목 아래 보조 제목 — JS subOf()와 같은 규칙."""
    te = p.get("te")
    if not te or te == p["t"]:
        return ""
    if lang == "en":
        return p["t"]
    return te


def pub_venue(p, lang):
    return p["v"] if lang == "ko" else (p.get("ve") or p["v"])


def pub_authors(p, lang):
    out = []
    for a in (p.get("a") or []):
        name = a.replace("이용승", "李容承") if (lang == "zh" and "이용승" in a) else a
        if "이용승" in name or (lang == "zh" and "李容承" in name):
            out.append('<span class="me">%s</span>' % esc_js(name))
        else:
            out.append(esc_js(name))
    return ", ".join(out)


GRADE_ZH = {"KCI 등재": "KCI 收录", "KCI 등재후보": "KCI 候补", "일반논문": "一般论文",
            "국제학술지": "国际学术期刊", "저서(공저)": "合著", "교재(공저)": "合编教材",
            "이슈브리프": "议题简报", "박사학위논문": "博士学位论文", "서평": "书评"}


def pub_grade(p, lang):
    g = p.get("grade")
    if lang == "en" and g in GRADE_EN:
        return GRADE_EN[g]
    if lang == "zh" and g in GRADE_ZH:
        return GRADE_ZH[g]
    return g


def pub_badges(p, lang):
    """KO·EN·ZH 판본 배지 — 없는 판본은 흐린 '예정' 배지."""
    has = p.get("langs") or ["ko"]

    def one(code, label):
        on = code in has
        return ('<button type="button" class="lb %s" data-lang-badge="%s" data-id="%s">%s%s</button>'
                % ("on" if on else "plan", code, esc_js(p["id"]), label,
                   "" if on else " " + esc_js(tr(lang, "badge.planned"))))

    # 서평(review)은 번역 계획 배지를 내세우지 않는다 — 이미 있는 판본만 배지로 낸다
    if p.get("kind") == "review":
        out = "".join(one(code, label) for code, label in (("ko", "KO"), ("en", "EN"), ("zh", "ZH"))
                     if code in has)
        return out or one("ko", "KO")

    if p.get("pdfEnOriginal") and not p.get("pdf") and not p.get("pdfZh"):
        return one("en", "EN")
    if p.get("noZh"):
        return one("ko", "KO") + one("en", "EN")
    return one("ko", "KO") + one("en", "EN") + one("zh", "ZH")


def q(s):
    """JS encodeURIComponent와 같은 규칙."""
    return urllib.parse.quote(blank_none(s), safe="!~*'()")


def pdf_key(p, code):
    if code == "ko" and p.get("pdf"):
        return "paper:%s:ko" % p["id"]
    if code == "en" and p.get("pdfEn"):
        return "paper:%s:en" % p["id"]
    if code == "zh" and p.get("pdfZh"):
        return "paper:%s:zh" % p["id"]
    return ""


def pub_links(p, lang):
    """논문 카드 하단 링크 — KCI·DOI·DBpia·판본별 PDF·PPT·상세·인용."""
    L = []
    if p.get("kci"):
        L.append('<a href="https://www.kci.go.kr/kciportal/ci/sereArticleSearch/'
                 'ciSereArtiView.kci?sereArticleSearchBean.artiId=%s" target="_blank" rel="noopener">%s '
                 '<span aria-hidden="true">↗</span></a>' % (q(p["kci"]), esc_js(tr(lang, "link.kci"))))
    if p.get("doi"):
        L.append('<a href="https://doi.org/%s" target="_blank" rel="noopener">%s '
                 '<span aria-hidden="true">↗</span></a>' % (q(p["doi"]), esc_js(tr(lang, "link.doi"))))
    if p.get("dbpia"):
        L.append('<a href="https://www.dbpia.co.kr/journal/articleDetail?nodeId=%s" target="_blank" '
                 'rel="noopener">%s <span aria-hidden="true">↗</span></a>'
                 % (q(p["dbpia"]), esc_js(tr(lang, "link.dbpia"))))
    if p.get("kind") != "article" and p.get("isbn"):
        L.append('<span class="soon">ISBN %s</span>' % esc_js(p["isbn"]))

    def pdf_btn(href, key, tag, dlkey):
        return ('<a class="pdflink" href="%s" target="_blank" rel="noopener" title="%s PDF"%s>'
                '<span class="tagpdf">%s</span>%s <span aria-hidden="true">↗</span>'
                '<span class="pcount" data-dlcount="%s" title="%s">–</span></a>'
                % (esc_js(href), esc_js(tr(lang, key)), (' data-dlkey="%s"' % esc_js(dlkey)) if dlkey else "",
                   tag, esc_js(tr(lang, key)), esc_js(dlkey), esc_js(tr(lang, "card.dl"))))

    if p.get("pdf"):
        L.append(pdf_btn(p["pdf"], "pdf.koTrans" if p.get("pdfKoTrans") else "pdf.ko", "KO", pdf_key(p, "ko")))
    if p.get("pdfEn"):
        L.append(pdf_btn(p["pdfEn"], "pdf.enOrig" if p.get("pdfEnOriginal") else "pdf.en", "EN", pdf_key(p, "en")))
    if p.get("pdfZh"):
        L.append(pdf_btn(p["pdfZh"], "pdf.zh", "ZH", pdf_key(p, "zh")))
    slide = p.get("slidesPdf") or p.get("slidesUrl") or ""
    if slide:
        lbl = tr(lang, "slide.btn")
        L.append('<a class="pdflink slides" href="%s" target="_blank" rel="noopener" title="%s">'
                 '<span class="tagpdf">PPT</span>%s <span aria-hidden="true">↗</span></a>'
                 % (esc_js(slide), esc_js(tr(lang, "slide.tip")), (" " + esc_js(lbl)) if lbl else ""))
    if p.get("kind") == "article" and not (p.get("pdf") or p.get("pdfEn") or p.get("pdfZh")):
        L.append('<span class="soon">%s</span>' % esc_js(tr(lang, "pdf.soon")))
    L.append('<a class="detail" href="p/%s.html" title="%s">'
             '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.4.6l2.5-2.5a5 5 0 0 0-7-7L11.5 5.5"/>'
             '<path d="M14 11a5 5 0 0 0-7.4-.6L4.1 12.9a5 5 0 0 0 7 7l1.4-1.4"/></svg>'
             '<span>%s</span></a>' % (esc_js(p["id"]), esc_js(tr(lang, "link.detail.title")),
                                      esc_js(tr(lang, "link.detail"))))
    L.append('<button type="button" class="citebtn" data-cite="%s" title="%s">'
             '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/>'
             '<path d="M15 5H6a2 2 0 0 0-2 2v9"/></svg>'
             '<span class="clabel">%s</span></button>'
             % (esc_js(p["id"]), esc_js(tr(lang, "cite.btn")), esc_js(tr(lang, "cite.btn"))))
    return "".join(x for x in L if x)


def render_pub_list(items, lang):
    rows = [p for p in items if p.get("kind") != "book"]
    rows.sort(key=lambda p: (1 if p.get("pinBottom") else 0, -p["year"], -(p.get("month") or 0)))
    out = []
    for p in rows:
        if lang == "en" and p.get("absEn"):
            abs_text, abs_label = p["absEn"], tr(lang, "absEn")
        elif p.get("absEn") and not p.get("abs"):
            abs_text, abs_label = p["absEn"], tr(lang, "absEnNote")
        else:
            abs_text = p.get("abs") or p.get("absEn") or ""
            abs_label = tr(lang, "absKoNote") if lang != "ko" else tr(lang, "abs")
        meta = ('<p class="meta">%s <em>·</em> %s%s%s</p>'
                % (pub_authors(p, lang), esc_js(pub_venue(p, lang)),
                   (' <em>%s</em>' % esc_js(p["vol"])) if p.get("vol") else "",
                   (", " + esc_js(pages_txt(p, lang))) if p.get("pages") else ""))
        sub = pub_sub(p, lang)
        booktag = ""
        if p.get("kind") == "book":
            booktag = '<span class="tag plain">%s</span>' % esc_js(
                "단행본" if lang == "ko" else ("单行本" if lang == "zh" else "Book"))
        out.append(
            '<li class="pub" id="p-%s">'
            '<div class="yr">%s<small>%s</small></div><div>'
            '<h3>%s</h3>%s%s'
            '<div class="tags"><span class="tag grade">%s</span>%s'
            '<span class="langs" aria-label="%s">%s</span></div>'
            '%s'
            '<div class="links">%s</div></div></li>'
            % (esc_js(p["id"]), p["year"],
               (str(p["month"]).zfill(2) + ("월" if lang == "ko" else "")) if p.get("month") else "",
               esc_js(pub_title(p, lang)),
               ('<p class="sub">%s</p>' % esc_js(sub)) if sub else "",
               meta,
               esc_js(pub_grade(p, lang) or ""),
               booktag,
               esc_js(tr(lang, "lang.pill.title")), pub_badges(p, lang),
               ('<details class="abs-wrap"><summary>%s</summary><div class="abs"><span class="lbl">%s</span>%s</div></details>'
                % (esc_js(tr(lang, "absMore")), esc_js(abs_label), esc_js(abs_text))) if abs_text else "",
               pub_links(p, lang)))
    return "".join(out)


def render_book_list(items, lang):
    books = [p for p in items if p.get("kind") == "book"]
    books.sort(key=lambda p: -p["year"])
    out = []
    for p in books:
        title = pub_title(p, lang)
        if p.get("cover"):
            art = ('<button type="button" class="cover-btn" data-lb="%s" aria-label="%s">'
                   '<img class="book-cover" src="%s" alt="%s" loading="lazy" decoding="async" '
                   'width="240" height="340"></button>'
                   % (esc_js(p["id"]), esc_js(title + " " + tr(lang, "books.zoom")),
                      esc_js(p["cover"]), esc_js(title + tr(lang, "books.coverAlt"))))
        else:
            spine = title if len(title) <= 22 else title[:20] + "…"
            art = '<div class="spine" aria-hidden="true"><span>%s</span></div>' % esc_js(spine)
        out.append(
            '<li class="book">%s<div><h3>%s</h3>%s'
            '<p class="meta">%s <em>·</em> %s%s%s</p>%s'
            '<div class="links"><a class="detail" href="p/%s.html" title="%s">'
            '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.4.6l2.5-2.5a5 5 0 0 0-7-7L11.5 5.5"/>'
            '<path d="M14 11a5 5 0 0 0-7.4-.6L4.1 12.9a5 5 0 0 0 7 7l1.4-1.4"/></svg><span>%s</span></a>'
            '<button type="button" class="citebtn" data-cite="%s" title="%s">'
            '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/>'
            '<path d="M15 5H6a2 2 0 0 0-2 2v9"/></svg><span class="clabel">%s</span></button>'
            '</div></div></li>'
            % (art, esc_js(title),
               ('<p class="sub">%s</p>' % esc_js(p["te"])) if p.get("te") and p["te"] != title else "",
               pub_authors(p, lang), esc_js(pub_venue(p, lang)),
               (' <em>·</em> %s' % esc_js(p["vol"])) if p.get("vol") else "",
               (' <em>·</em> %s' % esc_js(pages_txt(p, lang))) if p.get("pages") else "",
               ('<p class="note">%s</p>' % esc_js(p["abs"])) if p.get("abs") else "",
               esc_js(p["id"]), esc_js(tr(lang, "link.detail.title")), esc_js(tr(lang, "link.detail")),
               esc_js(p["id"]), esc_js(tr(lang, "cite.btn")), esc_js(tr(lang, "cite.btn"))))
    return "".join(out)


def render_teach(lang):
    out = []
    for c in TEACH:
        o = c.get(lang) or c["ko"]
        out.append('<article class="course"><span class="k">%s</span><h3>%s</h3><p>%s</p></article>'
                   % (esc_js(o.get("k")), esc_js(o.get("t")), esc_js(o.get("d"))))
    return "".join(out)


HEAD_META = {
    "description": (r'(<meta name="description" content=")([^"]*)("\s*>)', "meta.description"),
    "keywords": (r'(<meta name="keywords" content=")([^"]*)("\s*>)', "meta.keywords"),
    "og_site_name": (r'(<meta property="og:site_name" content=")([^"]*)("\s*>)', "meta.siteName"),
    "og_url": (r'(<meta property="og:url" content=")([^"]*)("\s*>)', "__URL__"),
    "og_title": (r'(<meta property="og:title" content=")([^"]*)("\s*>)', "meta.title"),
    "og_desc": (r'(<meta property="og:description" content=")([^"]*)("\s*>)', "meta.description"),
    "og_locale": (r'(<meta property="og:locale" content=")([^"]*)("\s*>)', "__OGLOCALE__"),
    "og_alt": (r'(<meta property="og:image:alt" content=")([^"]*)("\s*>)', "meta.imageAlt"),
    "tw_title": (r'(<meta name="twitter:title" content=")([^"]*)("\s*>)', "meta.title"),
    "tw_desc": (r'(<meta name="twitter:description" content=")([^"]*)("\s*>)', "meta.description"),
    "tw_alt": (r'(<meta name="twitter:image:alt" content=")([^"]*)("\s*>)', "meta.imageAlt"),
    "canonical": (r'(<link rel="canonical" href=")([^"]*)("\s*>)', "__URL__"),
}


def apply_head(html, lang):
    url = LANG_PAGE[lang]
    html = re.sub(r'<title>.*?</title>', lambda m: "<title>%s</title>" % esc(tr(lang, "meta.title")),
                  html, count=1, flags=re.S)
    for _, (pat, key) in HEAD_META.items():
        if key == "__URL__":
            val = url
        elif key == "__OGLOCALE__":
            val = LANG_OG[lang]
        else:
            val = tr(lang, key)
        html = re.sub(pat, lambda m, v=esc(val): m.group(1) + v + m.group(3), html, count=1)
    return html


def ssr(html, lang, items):
    """템플릿을 그 언어의 정적 HTML로 만든다.

    - data-i18n·data-i18n-html·data-i18n-placeholder/aria/alt를 그 언어 문구로
    - 논문·저서·강의·히어로 칩·통계 숫자를 초기 HTML에 직접 렌더
    """
    html = html.replace('<html lang="ko">', '<html lang="%s">' % LANG_TAG[lang], 1)
    html = apply_head(html, lang)

    def rep_text(m):
        return '<%s%s>%s</%s>' % (m.group(1), m.group(2), esc(tr(lang, m.group(3))), m.group(1))

    html = re.sub(r'<([a-zA-Z][\w-]*)([^>]*\sdata-i18n="([^"]+)"[^>]*)>([^<]*)</\1>', rep_text, html)

    html = re.sub(r'(<([a-zA-Z][\w-]*)[^>]*\sdata-i18n-html="([^"]+)"[^>]*>).*?(</\2>)',
                  lambda m: m.group(1) + tr(lang, m.group(3)) + m.group(4), html, flags=re.S)

    def rep_attr(m):
        tag, kind, key = m.group(0), m.group(1), m.group(2)
        attr = {"placeholder": "placeholder", "aria": "aria-label", "alt": "alt"}[kind]
        return re.sub(r'(?<![\w-])%s="[^"]*"' % attr,
                      '%s="%s"' % (attr, esc(tr(lang, key))), tag)

    html = re.sub(r'<[a-zA-Z][\w-]*[^>]*\sdata-i18n-(placeholder|aria|alt)="([^"]+)"[^>]*>', rep_attr, html)

    arts = len([p for p in items if p.get("kind") == "article"])
    books = len([p for p in items if p.get("kind") == "book"])
    chips = "".join('<li%s>%s</li>' % (' class="t"' if i == 5 else "", esc_js(w))
                    for i, w in enumerate(tr(lang, "chips").split("|")))
    count = (tr(lang, "countAll").replace("{p}", str(arts)).replace("{b}", str(books)))

    swaps = [
        ('<ul class="chips" id="heroChips"></ul>', '<ul class="chips" id="heroChips">%s</ul>' % chips),
        ('<b id="statPapers">–</b>', '<b id="statPapers">%d</b>' % arts),
        ('<b id="statBooks">–</b>', '<b id="statBooks">%d</b>' % books),
        ('<p class="count" id="count" aria-live="polite"></p>',
         '<p class="count" id="count" aria-live="polite">%s</p>' % count),
        ('<ul class="pub-list" id="pubList"></ul>',
         '<ul class="pub-list" id="pubList">%s</ul>' % render_pub_list(items, lang)),
        ('<div class="teach-grid" id="teachGrid"></div>',
         '<div class="teach-grid" id="teachGrid">%s</div>' % render_teach(lang)),
        ('<ul class="book-list" id="bookList"></ul>',
         '<ul class="book-list" id="bookList">%s</ul>' % render_book_list(items, lang)),
    ]
    for old, new in swaps:
        if old not in html:
            raise SystemExit("빌드 실패: 템플릿에서 찾을 수 없습니다 — %s" % old[:60])
        html = html.replace(old, new, 1)

    # 영문 페이지(en.html)의 해설 글 카드는 영문판(guides/*-en.html)으로 보낸다(2026-12-11).
    # 큐레이션(curation.html)은 영어 모드에서 data/curations.json의 urlEn을 쓴다.
    if lang == "en":
        for _slug in GUIDE_SLUGS:
            html = html.replace('href="guides/%s.html"' % _slug,
                                'href="guides/%s-en.html"' % _slug)
    return html


def main():
    data = json.loads((BASE / "data" / "publications.json").read_text(encoding="utf-8"))
    items = data["items"]

    # 1) 메인 3개 언어 페이지 — index.html(ko) · en.html(en) · zh.html(zh-Hans)
    tpl = (BASE / "index.template.html").read_text(encoding="utf-8")
    ql = json.loads((BASE / "data" / "quicklinks.json").read_text(encoding="utf-8"))
    ql_html, ql_i18n = quicklinks(ql)
    QL_I18N.update(json.loads(ql_i18n))
    js = json.dumps({"items": items}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    i18n_js = json.dumps(I18N, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    teach_js = json.dumps(TEACH, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    base = (tpl
            .replace("__QUICKLINKS_I18N__", ql_i18n)
            .replace("__QUICKLINKS__", ql_html)
            .replace("__DATA__", js)
            .replace("__I18N__", i18n_js)
            .replace("__TEACH__", teach_js)
            .replace("__SUPABASE_URL__", SB_URL)
            .replace("__SUPABASE_ANON__", SB_ANON))
    sizes = {}
    for lang in LANGS:
        page = ssr(base, lang, items)
        page = (page
                .replace("__PAGER_TEXTS__", pager_texts(lang))
                .replace("__PAGE_LANG__", lang)
                .replace("{{LANGNOTE}}", "" if lang == "ko" else " on")
                .replace("__PAGE_LD__", page_ld(lang)))
        (BASE / LANG_FILE[lang]).write_text(page, encoding="utf-8")
        sizes[lang] = len(page.encode())
    out = (BASE / "index.html").read_text(encoding="utf-8")

    # 2) 개별 페이지
    pdir = BASE / "p"
    pdir.mkdir(exist_ok=True)
    (pdir / "detail.css").write_text(DETAIL_CSS, encoding="utf-8")
    for p in items:
        (pdir / ("%s.html" % p["id"])).write_text(detail_page(p, items), encoding="utf-8")

    # 3) 추천 글 · 큐레이션 페이지
    cur = json.loads((BASE / "data" / "curations.json").read_text(encoding="utf-8"))
    cur_items = cur.get("items") or []
    ctpl = (BASE / "curation.template.html").read_text(encoding="utf-8")
    # 화면 정렬용 _sort(배열 순서)를 함께 싣는다 — Supabase에서 읽은 목록의 sort와 같은 뜻(2026-12-18)
    cur_items_js = [dict(it, _sort=i) for i, it in enumerate(cur_items)]
    cjs = json.dumps({"items": cur_items_js, "updated": cur.get("updated") or TODAY},
                     ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cur_html = (ctpl
                .replace("__CURATIONS__", cjs)
                .replace("__CURATION_LD__", curation_ld(cur_items, SITE + "/curation.html"))
                .replace("__SUPABASE_URL__", SB_URL)
                .replace("__SUPABASE_ANON__", SB_ANON))
    (BASE / "curation.html").write_text(cur_html, encoding="utf-8")

    # 4) sitemap
    (BASE / "sitemap.xml").write_text(sitemap_xml(items), encoding="utf-8")

    # 익명 유입경로 집계 스크립트 (index·en·zh·curation·p/*·guides/*가 함께 쓴다)
    write_ref_track()

    # 5) AI 크롤러·AI 비서용 텍스트 — llms.txt(짧은 안내) · llms-full.txt(전체 서지·초록)
    (BASE / "llms.txt").write_text(llms_txt(items), encoding="utf-8")
    (BASE / "llms-full.txt").write_text(llms_full_txt(items), encoding="utf-8")

    arts = [p for p in items if p["kind"] == "article"]
    books = [p for p in items if p["kind"] == "book"]
    briefs = [p for p in items if p["kind"] == "brief"]
    print("built index.html (%d bytes) — %d articles, %d books, %d briefs, %d quick links"
          % (sizes["ko"], len(arts), len(books), len(briefs), len(ql.get("items") or [])))
    print("built en.html (%d bytes) · zh.html (%d bytes) — same content, lang=en / zh-Hans"
          % (sizes["en"], sizes["zh"]))
    print("built p/ — %d individual pages + detail.css" % len(items))
    print("built curation.html (%d bytes) — %d curated items"
          % (len(cur_html.encode()), len(cur_items)))
    print("built sitemap.xml — %d urls" % (4 + len(GUIDES) + len(PDFS) + len(APPS) + len(items)))
    print("built llms.txt (%d bytes) · llms-full.txt (%d bytes)"
          % ((BASE / "llms.txt").stat().st_size, (BASE / "llms-full.txt").stat().st_size))


if __name__ == "__main__":
    main()
