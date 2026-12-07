#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《AI 시대의 빅컨셉》 나침반의 '독립 주소' 판본을 만든다.

sites/leeyongseung/apps/big-concept-compass.html (홈페이지 안 앱) 을 원본으로,
개인 홈페이지(yslee.pe.kr)로 이어지거나 이를 드러내는 요소와, 교수님의 개인
신원·소속(이용승 · 대구대학교 · 자유전공학부)을 모두 걷어낸 뒤
sites/big-concept/index.html 로 쓴다. 학교 보고서에 주소를 넣어도 개인
홈페이지·소속이 드러나지 않는 순수 수업·진로 탐색 도구가 되도록 한다.

걷어내는 것
  · 상단 '← 이용승 교수 연구실 홈으로' 뒤로가기 바 (수업 안내 문구로 대체)
  · 하단 '연구 App · 연락처' 개인 홈페이지 링크
  · canonical(yslee.pe.kr/apps/...) 과 yslee.pe.kr 자산을 가리키는 og:image
  · title·hero·disclaimer·footer·JS IDENT 에 들어 있는 교수님 이름과 소속
  · 그 밖에 남은 금지어(이용승·대구대·자유전공·yslee·pe.kr) — 남아 있으면 빌드를 중단한다.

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
    assert html.count(old) == 1, (html.count(old), old[:70])
    html = html.replace(old, new, 1)


# 1) 문서 제목 — 개인 이름·소속 없이
sub1('<title>AI 시대의 빅컨셉 — 진로·직업 나침반 | 이용승 교수 · 대구대학교 자유전공학부</title>',
     '<title>AI 시대의 빅컨셉 — 진로·직업 나침반 | 고등학생·대학생·일하는 어른의 진로·전공 탐색</title>')

# 2) 상단 바: 홈 링크 → 수업 안내 (링크 없는 정적 문구)
sub1('''    <a class="back" href="../index.html#apps"><span class="a">←</span> 이용승 교수 연구실 홈으로</a>''',
     '''    <span class="back" style="cursor:default"><span class="a">✦</span> 《AI 시대의 빅컨셉》 수업</span>''')

# 3) 인트로 eyebrow — 소속 없이
sub1('<p class="eyebrow">대구대학교 자유전공학부 · 《AI 시대의 빅컨셉》</p>',
     '<p class="eyebrow">《AI 시대의 빅컨셉》 · 진로·전공·새로운 업무 탐색</p>')

# 4) 결과지 고지 문구
sub1('※ 이 페이지는 《AI 시대의 빅컨셉》 수업과 진로 상담을 돕기 위해 이용승 교수가 만든 도구입니다. 입력값은 저장·전송되지 않습니다.',
     '※ 이 페이지는 《AI 시대의 빅컨셉》 수업과 진로 상담, 전공·진로 탐색을 돕는 도구입니다. 입력값은 저장·전송되지 않습니다.')

# 5) 하단: 개인 홈페이지 링크를 지우고, 소속·이름 없는 안내 문구만 남긴다.
sub1('''    <span>《AI 시대의 빅컨셉》 진로·직업 나침반 · 대구대학교 자유전공학부 이용승 교수</span>
    <span><a href="../index.html#apps">연구 App</a> · <a href="../index.html#contact">연락처</a></span>''',
     '''    <span>《AI 시대의 빅컨셉》 진로·직업 나침반 · 진로·전공·새로운 업무 탐색 도구</span>
    <span>수업·진로 상담용 도구</span>''')

# 6) 결과지·공유 문구에 쓰는 이름 상수
sub1("var IDENT = '대구대학교 자유전공학부 · 이용승 교수';",
     "var IDENT = '《AI 시대의 빅컨셉》 진로·직업 나침반';")

# 6-1) 결과 화면의 '연구실 연결 배너'(yslee.pe.kr 링크·이용승 이름) — 독립판에서는 통째로 걷어낸다.
import re
html, _n = re.subn(r'<div class="labmore"[^>]*>.*?</div>\s*</div>\s*', '', html, count=1, flags=re.S)
assert _n == 1, '연구실 연결 배너를 찾지 못했습니다'

# 7) 홈페이지 판 canonical 을 지운다 — 독립 주소는 아래에서 자기 주소로 넣는다.
sub1('<link rel="canonical" href="https://yslee.pe.kr/apps/big-concept-compass.html">\n', '')

# 8) 공유 미리보기 + canonical — 자기 주소만 가리킨다.
sub1('''<meta name="robots" content="index,follow">''',
     '''<meta name="robots" content="index,follow">
<link rel="canonical" href="{site}">
<meta property="og:type" content="website">
<meta property="og:url" content="{site}">
<meta property="og:title" content="AI 시대의 빅컨셉 — 진로·직업 나침반">
<meta property="og:description" content="놀이처럼 자발적으로 하는 것과 붙들고 있는 질문, 내 안의 빅컨셉 10개 → AI 시대의 노동·창의성·행복 9문항 → 나만의 빅컨셉. HEART 핵심역량과 AI 시대 중범위 직업 영역 36개 가운데 나와 가까운 3곳을 이유와 함께 보여 줍니다.">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="AI 시대의 빅컨셉 — 진로·직업 나침반">
<meta name="twitter:description" content="내 안의 빅컨셉 10개 → AI 시대의 노동·창의성·행복 9문항 → 나만의 빅컨셉. 36개 중범위 직업 영역 가운데 나와 가까운 3곳.">'''.format(site=SITE))

# 9) 마지막 방어선: 개인 홈페이지·개인 신원을 드러내는 문자열이 하나도 남지 않았는지 확인
assert html.count('rel="canonical"') == 1, html.count('rel="canonical"')
for bad in ('이용승', '대구대', '자유전공', 'yslee', 'pe.kr', '../index.html', '홈페이지', '블로그', '연구실 홈'):
    assert bad not in html, f'개인 홈페이지·개인 신원 흔적이 남았습니다: {bad!r}'
assert html.count('href="https://big-concept.surge.sh/"') == 1

OUT_DIR.mkdir(parents=True, exist_ok=True)
out = OUT_DIR / 'index.html'
out.write_text(html, encoding='utf-8')
print('written', out, len(html.encode()), 'bytes')
