#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《빅컨셉》 나침반의 '독립 주소' 판본을 만든다.

sites/leeyongseung/apps/big-concept-compass.html (홈페이지 안 앱) 을 원본으로,
개인 홈페이지(yslee.pe.kr)로 이어지거나 이를 드러내는 요소를 모두 걷어낸 뒤
sites/big-concept/index.html 로 쓴다. 학교 보고서에 주소를 넣어도 개인
홈페이지·블로그로 연결되지 않는 순수 수업·연구용 앱이 되도록 한다.

걷어내는 것
  · 상단 '← 이용승 교수 연구실 홈으로' 뒤로가기 바 (수업 안내 문구로 대체)
  · 하단 '연구 App · 연락처' 개인 홈페이지 링크
  · canonical(yslee.pe.kr/apps/...) 과 yslee.pe.kr 자산을 가리키는 og:image
  · 그 밖에 남은 yslee.pe.kr 문자열 — 남아 있으면 빌드를 중단한다.

    python3 sites/leeyongseung/apps/build-standalone.py
"""
import pathlib

BASE = pathlib.Path(__file__).resolve().parents[3]  # /workspace
SRC = BASE / 'sites/leeyongseung/apps/big-concept-compass.html'
OUT_DIR = BASE / 'sites/big-concept'
SITE = 'https://big-concept.surge.sh/'

html = SRC.read_text(encoding='utf-8')


def sub1(old, new):
    global html
    assert html.count(old) == 1, (html.count(old), old[:60])
    html = html.replace(old, new, 1)


# 1) 상단 바: 홈 링크 → 수업 안내 (링크 없는 정적 문구)
sub1('''    <a class="back" href="../index.html#apps"><span class="a">←</span> 이용승 교수 연구실 홈으로</a>''',
     '''    <span class="back" style="cursor:default"><span class="a">✦</span> 《빅컨셉》 수업 · 이용승 교수</span>''')

# 2) 하단: 개인 홈페이지 링크('연구 App · 연락처')를 지운다. 링크 없는 안내 문구만 남긴다.
sub1('''    <span>《빅컨셉》 진로·직업 나침반 · 대구대학교 자유전공학부 이용승 교수</span>
    <span><a href="../index.html#apps">연구 App</a> · <a href="../index.html#contact">연락처</a></span>''',
     '''    <span>《빅컨셉》 진로·직업 나침반 · 대구대학교 자유전공학부 이용승 교수</span>
    <span>수업·진로 상담용 도구</span>''')

# 3) 홈페이지 판 canonical(2026-11-27 추가)을 지운다 — 독립 주소는 아래 4)에서 자기 주소로 넣는다.
sub1('<link rel="canonical" href="https://yslee.pe.kr/apps/big-concept-compass.html">\n', '')

# 4) 공유 미리보기 + canonical — 자기 주소만 가리킨다. og:image 는 개인 홈페이지 자산이라 넣지 않는다.
sub1('''<meta name="robots" content="index,follow">''',
     '''<meta name="robots" content="index,follow">
<link rel="canonical" href="{site}">
<meta property="og:type" content="website">
<meta property="og:url" content="{site}">
<meta property="og:title" content="AI 시대 직업 나침반 — 《빅컨셉》 · 이용승 교수">
<meta property="og:description" content="내 안의 빅컨셉 10개와 짧은 글쓰기 → AI 시대의 빅컨셉 6문항 → 나만의 빅컨셉. 전공 대신 AI 시대에 새로 생기거나 커지는 중범위 직업 영역 36개 가운데 나와 가까운 3곳을 이유와 함께 보여 줍니다.">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="AI 시대 직업 나침반 — 《빅컨셉》 · 이용승 교수">
<meta name="twitter:description" content="내 안의 빅컨셉 10개 → AI 시대의 빅컨셉 6문항 → 나만의 빅컨셉. 36개 중범위 직업 영역 가운데 나와 가까운 3곳.">'''.format(site=SITE))

# 5) 마지막 방어선: 개인 홈페이지로 이어지거나 이를 드러내는 문자열이 하나도 남지 않았는지 확인
assert html.count('rel="canonical"') == 1, html.count('rel="canonical"')
for bad in ('yslee', 'pe.kr', '../index.html', '홈페이지', '블로그', '연구실 홈'):
    assert bad not in html, f'개인 홈페이지 흔적이 남았습니다: {bad!r}'
assert html.count('href="https://big-concept.surge.sh/"') == 1

OUT_DIR.mkdir(parents=True, exist_ok=True)
out = OUT_DIR / 'index.html'
out.write_text(html, encoding='utf-8')
print('written', out, len(html.encode()), 'bytes')
