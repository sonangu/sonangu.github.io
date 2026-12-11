#!/usr/bin/env python3
"""강의실 한·중 실시간 통역기 앱 아이콘 생성.

산출물 (apps/icons/):
  icon-192.png / icon-512.png ................ 일반(둥근 모서리) 아이콘
  maskable-192.png / maskable-512.png ........ 안드로이드 적응형(maskable) 아이콘 — 중앙 안전영역
  apple-touch-icon-180.png .................. iOS 홈 화면 아이콘(꽉 찬 정사각)

실행: python3 build_icons.py   (Pillow + Noto Sans CJK KR)
주의: 글자는 반드시 정수 좌표(anchor='mm')로 그린다. 소수 좌표로 그리면 큰 크기에서 획이 일부 빠진다.
"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"

NAVY_TOP = (11, 19, 36)      # #0B1324
NAVY_BOT = (7, 12, 24)       # #070C18
GLOW_DEEP = (32, 126, 108)
WHITE = (244, 247, 253)
YELLOW = (255, 215, 94)      # #FFD75E
INK = (7, 12, 24)

S = 1024  # 작업 해상도 (마지막에 축소)


def vgrad(size, top, bot):
    img = Image.new("RGB", (1, size), top)
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        d.point((0, y), fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return img.resize((size, size))


def glow_layer(size):
    layer = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(layer)
    cx, cy = size // 2, int(size * 0.26)
    for r, a in ((int(size * 0.50), 60), (int(size * 0.34), 70), (int(size * 0.20), 60)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=a)
    return layer.filter(ImageFilter.GaussianBlur(int(size * 0.09)))


def bubble(d, cx, cy, w, h, fill):
    """둥근 말풍선 + 오른쪽 아래 꼬리."""
    cx, cy, w, h = int(cx), int(cy), int(w), int(h)
    x0, y0, x1, y1 = cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(h * 0.30), fill=fill)
    d.polygon([(x1 - int(w * 0.34), y1 - int(h * 0.09)),
               (x1 - int(w * 0.07), y1 - int(h * 0.09)),
               (x1 - int(w * 0.17), y1 + int(h * 0.22))], fill=fill)


def glyph(d, cx, cy, px, ch, fill):
    """정수 좌표 중앙 정렬 글자(획을 살짝 굵게)."""
    f = ImageFont.truetype(FONT, int(px))
    d.text((int(cx), int(cy)), ch, font=f, fill=fill, anchor="mm",
           stroke_width=max(1, int(px * 0.030)), stroke_fill=fill)


def content_layer():
    """한·중 말풍선 묶음(투명 배경) — 나중에 bbox 기준으로 가운데 정렬한다."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = S / 2
    bw, bh, gs = S * 0.43, S * 0.31, S * 0.225
    dx = dy = S * 0.175

    # 뒤: 노란 말풍선 中
    ycx, ycy = c + dx, c - dy
    bubble(d, ycx, ycy, bw, bh, YELLOW)
    glyph(d, ycx, ycy - bh * 0.03, gs, "中", INK)

    # 앞: 흰 말풍선 한 (어두운 테두리로 두 풍선을 분리)
    kx, ky = c - dx, c + dy
    pad = S * 0.014
    d.rounded_rectangle([int(kx - bw / 2 - pad), int(ky - bh / 2 - pad),
                         int(kx + bw / 2 + pad), int(ky + bh / 2 + pad)],
                        radius=int(bh * 0.30 + pad), fill=NAVY_BOT)
    bubble(d, kx, ky, bw, bh, WHITE)
    glyph(d, kx, ky - bh * 0.03, gs, "한", INK)
    return layer


def make(size, rounded=True, fill_ratio=0.74):
    bg = vgrad(S, NAVY_TOP, NAVY_BOT).convert("RGBA")
    glow = Image.new("RGBA", (S, S), GLOW_DEEP + (0,))
    glow.putalpha(glow_layer(S))
    bg = Image.alpha_composite(bg, glow)

    layer = content_layer()
    x0, y0, x1, y1 = layer.getbbox()
    cw, ch = x1 - x0, y1 - y0
    k = (S * fill_ratio) / max(cw, ch)
    layer = layer.crop((x0, y0, x1, y1)).resize(
        (max(1, int(cw * k)), max(1, int(ch * k))), Image.LANCZOS)
    bg.alpha_composite(layer, ((S - layer.width) // 2, (S - layer.height) // 2))

    if rounded:
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=S * 0.225, fill=255)
        out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        out.paste(bg, (0, 0), mask)
        bg = out

    return bg.resize((size, size), Image.LANCZOS)


def main():
    make(512, fill_ratio=0.76).save(os.path.join(HERE, "icon-512.png"), optimize=True)
    make(192, fill_ratio=0.76).save(os.path.join(HERE, "icon-192.png"), optimize=True)
    # maskable: 중앙 80% 원 안에 주요 내용 — 대각선 배치라 최대 변 0.58로 보수적으로
    make(512, rounded=False, fill_ratio=0.58).save(os.path.join(HERE, "maskable-512.png"), optimize=True)
    make(192, rounded=False, fill_ratio=0.58).save(os.path.join(HERE, "maskable-192.png"), optimize=True)
    # iOS: 시스템이 모서리를 깎으므로 꽉 찬 정사각 + 여백
    make(180, rounded=False, fill_ratio=0.72).save(os.path.join(HERE, "apple-touch-icon-180.png"), optimize=True)
    print("done")


if __name__ == "__main__":
    main()
