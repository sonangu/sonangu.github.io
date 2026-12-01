#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《(고민상담) 나를 읽는 세 개의 창》 '독립 주소' 판본을 만든다.

sites/leeyongseung/apps/eastern-classics-counsel.html (홈페이지 안 앱) 을 원본으로,
canonical·og 메타를 독립 주소로 바꿔 sites/three-windows/index.html 로 쓴다.
상단 '홈페이지로 돌아가기'·푸터 링크는 원본에서 이미 절대 주소
(https://yslee.pe.kr/#apps, https://yslee.pe.kr/#contact)라 그대로 쓴다.

    python3 sites/leeyongseung/apps/build-standalone-three-windows.py
"""
import pathlib

BASE = pathlib.Path(__file__).resolve().parents[3]  # /workspace
SRC = BASE / 'sites/leeyongseung/apps/eastern-classics-counsel.html'
OUT_DIR = BASE / 'sites/three-windows'
SITE = 'https://three-windows.surge.sh/'

html = SRC.read_text(encoding='utf-8')


def sub1(old, new):
    global html
    assert html.count(old) == 1, (html.count(old), old[:70])
    html = html.replace(old, new, 1)


# 1) canonical — 홈페이지 안 앱 주소에서 독립 주소로
sub1('<link rel="canonical" href="https://yslee.pe.kr/apps/eastern-classics-counsel.html">',
     '<link rel="canonical" href="{site}">'.format(site=SITE))

# 2) 공유 미리보기 og:url
sub1('<meta property="og:url" content="https://yslee.pe.kr/apps/eastern-classics-counsel.html">',
     '<meta property="og:url" content="{site}">'.format(site=SITE))

# 3) 사이트 이름
sub1('<meta property="og:site_name" content="이용승 교수 연구실">',
     '<meta property="og:site_name" content="(고민상담) 나를 읽는 세 개의 창 · 이용승 교수">')

# 4) 트위터 미리보기 제목·설명 (제목은 이미 있으므로 설명만 덧붙인다)
sub1('<meta name="twitter:card" content="summary">',
     '''<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="(고민상담) 나를 읽는 세 개의 창 — 고전 · 사주 · MBTI | 이용승 교수">
<meta name="twitter:description" content="고민을 한 줄 적으면 세 갈래가 답합니다. 동서양 고전 여섯 전통의 원전 구절, 만세력 사주·오행·십성 풀이, MBTI 성향별 조언. 서버도 인공지능도 쓰지 않고 브라우저 안에서만 계산합니다.">''')

# 5) 독립 주소에서도 돌아가기 링크가 살아 있는지 확인
assert html.count('href="https://yslee.pe.kr/#apps"') >= 2, 'back/footer link missing'
assert 'href="https://yslee.pe.kr/"' not in html, 'homepage link still points to the top of the page'

OUT_DIR.mkdir(parents=True, exist_ok=True)
out = OUT_DIR / 'index.html'
out.write_text(html, encoding='utf-8')
print('written', out, len(html.encode()), 'bytes')
