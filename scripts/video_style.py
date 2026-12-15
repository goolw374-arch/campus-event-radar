#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""video_style.py — 统一的「机器人风格」字幕卡与片尾卡

风格：奶油白圆角卡片 + 深蓝描边 + 左侧红色小机器人（与头像同一套视觉）。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
REG = r"C:\Windows\Fonts\msyh.ttc"
CREAM = (255, 250, 243, 238)
NAVY = (30, 42, 90, 255)
RED = (226, 69, 60, 255)
SHADOW = (30, 42, 90, 55)
NAVY_BG = (30, 42, 90)


def _mascot(d: ImageDraw.ImageDraw, cx: int, cy: int, scale: float = 1.0) -> None:
    s = scale
    d.line([cx, cy - 22 * s, cx, cy - 13 * s], fill=NAVY, width=max(2, int(3 * s)))
    d.ellipse([cx - 5 * s, cy - 30 * s, cx + 5 * s, cy - 20 * s], fill=RED, outline=NAVY, width=2)
    d.ellipse([cx - 15 * s, cy - 14 * s, cx + 15 * s, cy + 14 * s], fill=RED, outline=NAVY, width=3)
    d.ellipse([cx - 8 * s, cy - 4 * s, cx - 3 * s, cy + 1 * s], fill=NAVY)
    d.ellipse([cx + 3 * s, cy - 4 * s, cx + 8 * s, cy + 1 * s], fill=NAVY)


def render_card(text: str, out: Path, font_size: int = 34) -> tuple[int, int]:
    font = ImageFont.truetype(BOLD, font_size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    tw = int(tmp.textlength(text, font=font))
    th = font_size + 6
    pad_x, pad_y = 30, 18
    w = tw + pad_x * 2 + 46
    h = th + pad_y * 2
    img = Image.new("RGBA", (w + 10, h + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = h // 2
    d.rounded_rectangle([7, 7, w + 3, h + 3], radius=r, fill=SHADOW)
    d.rounded_rectangle([3, 3, w - 3, h - 3], radius=r, fill=CREAM, outline=NAVY, width=3)
    _mascot(d, pad_x + 8, h // 2, 1.0)
    d.text((pad_x + 42, (h - th) // 2 + 3), text, font=font, fill=NAVY)
    img.save(out)
    return img.size


def tail_image(title: str, sub: str, out: Path) -> tuple[int, int]:
    W, H = 1728, 1080
    img = Image.new("RGBA", (W, H), NAVY_BG + (255,))
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(BOLD, 52)
    f2 = ImageFont.truetype(REG, 30)

    def tw(text: str, font) -> int:
        return int(d.textlength(text, font=font))

    # 大卡片
    pad_x, pad_y = 60, 46
    line1, line2 = title, sub
    cw = max(tw(line1, f1), tw(line2, f2)) + pad_x * 2 + 90
    ch = 60 + 46 * 2 + 30
    x0, y0 = (W - cw) // 2, (H - ch) // 2
    d.rounded_rectangle([x0 + 6, y0 + 8, x0 + cw + 6, y0 + ch + 8],
                        radius=32, fill=(0, 0, 0, 90))
    d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=32,
                        fill=(255, 255, 255, 246), outline=CREAM, width=4)
    _mascot(d, x0 + pad_x, y0 + ch // 2, 2.2)
    d.text((x0 + pad_x + 90, y0 + 48), line1, font=f1, fill=NAVY)
    d.text((x0 + pad_x + 90, y0 + 48 + 66), line2, font=f2, fill=(110, 120, 145))
    img.convert("RGB").save(out, quality=95)
    return (W, H)
