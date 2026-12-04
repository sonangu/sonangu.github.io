#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이용승 교수 홈페이지 정적 빌드.

    1) index.template.html + data/publications.json  →  index.html
    2) 논문·이슈브리프·저서마다 개별 페이지           →  p/{id}.html  (+ 공용 스타일 p/detail.css)
    3) curation.template.html + data/curations.json   →  curation.html (추천 글 · 큐레이션)
    4) 메인 + 앱 + 해설 글 + 대표 PDF + 개별 페이지 전부  →  sitemap.xml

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

APPS = [
    ("apps/big-concept-compass.html", "0.7"),
    ("apps/power-duty-freedom.html", "0.7"),
    ("apps/what-is-justice.html", "0.7"),
    ("apps/eastern-classics-counsel.html", "0.6"),   # 2026-12-02 sitemap 누락 보완
]

# 해설 글 — 손으로 쓴 정적 페이지(빌드 산출물 아님). 사이트맵에만 빌드가 싣는다.
GUIDES = [
    ("guides/fake-news.html", "0.8"),
    ("guides/poly-convivialism.html", "0.8"),
]

# 대표 PDF — 논문 페이지(p/{id}.html)가 내부 링크로 걸고 있는 원문 PDF 가운데
# 검색엔진이 직접 발견하도록 사이트맵에 함께 싣는 대표작 (2026-12-04 교수님 승인).
# 구글이 PDF를 "알 수 없는 URL"로 잡아 sitemap 색인 경로를 열어 준 것이다.
PDFS = [
    ("papers/poly-coexistence-ko.pdf", "0.8"),   # 2026-12-01 텍스트 복구판(다공존주의 국문)
    ("papers/poly-coexistence-en.pdf", "0.8"),
    ("papers/poly-coexistence-zh.pdf", "0.8"),
]

GRADE_EN = {
    "KCI 등재": "KCI-indexed", "KCI 등재후보": "KCI candidate", "일반논문": "Article",
    "국제학술지": "International journal", "저서(공저)": "Co-authored book",
    "교재(공저)": "Co-authored textbook", "이슈브리프": "Issue brief",
    "박사학위논문": "Doctoral dissertation",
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

KIND_KO = {"article": "논문", "brief": "이슈브리프", "book": "저서", "dissertation": "박사학위논문"}
KIND_ZH = {"article": "论文", "brief": "议题简报", "book": "著作", "dissertation": "博士学位论文"}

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
    "en": ["migration studies", "immigration policy", "multiculturalism", "multicultural policy",
           "multicultural receptivity", "migrant integration", "social integration", "citizenship",
           "denizenship", "membership", "relational citizenship", "local immigration policy",
           "marriage migrants", "migrant workers", "North Korean defectors", "refugees",
           "international students", "nationalism", "actor-network theory", "ANT",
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
    if p.get("grade"):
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
        "  <url>\n    <loc>%s</loc>\n    <lastmod>%s</lastmod>\n"
        "    <changefreq>%s</changefreq>\n    <priority>%s</priority>\n  </url>\n"
        % (esc(u), TODAY, freq, pri) for u, pri, freq in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")


# ── 언어별 정적 페이지 (index.html · en.html · zh.html) ─────────────────────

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
    out = {"@context": "https://schema.org", "@graph": [person, profile, website]}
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
            "이슈브리프": "议题简报", "박사학위논문": "博士学位论文"}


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
            .replace("__TEACH__", teach_js))
    sizes = {}
    for lang in LANGS:
        page = ssr(base, lang, items)
        page = (page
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
    cjs = json.dumps({"items": cur_items, "updated": cur.get("updated") or TODAY},
                     ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cur_html = (ctpl
                .replace("__CURATIONS__", cjs)
                .replace("__CURATION_LD__", curation_ld(cur_items, SITE + "/curation.html")))
    (BASE / "curation.html").write_text(cur_html, encoding="utf-8")

    # 4) sitemap
    (BASE / "sitemap.xml").write_text(sitemap_xml(items), encoding="utf-8")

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


if __name__ == "__main__":
    main()
