#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""subtitle_card.py — 生成「机器人风格」字幕卡 PNG（圆角 + 深蓝描边 + 红色小天线）

风格对齐头像：奶油白底、深蓝描边、红色天线点缀，字号大、留白足。
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
CREAM = (255, 250, 243, 236)
NAVY = (30, 42, 90, 255)
RED = (226, 69, 60, 255)
SHADOW = (30, 42, 90, 60)


def render(text: str, out: Path, font_size: int = 34, pad_x: int = 34, pad_y: int = 18) -> Path:
    font = ImageFont.truetype(FONT_BOLD, font_size)
    dummy = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(dummy)
    tw = int(d.textlength(text, font=font))
    th = font_size + 8
    w = tw + pad_x * 2 + 46          # 左侧留给天线图标
    h = th + pad_y * 2
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = h // 2
    # 阴影
    d.rounded_rectangle([6, 6, w + 2, h + 2], radius=radius, fill=SHADOW)
    # 卡片
    d.rounded_rectangle([2, 2, w - 2, h - 2], radius=radius, fill=CREAM,
                        outline=NAVY, width=3)
    # 左侧小机器人图标：红圆头 + 天线
    cx, cy = pad_x + 6, h // 2
    d.line([cx, cy - 22, cx, cy - 12], fill=NAVY, width=3)
    d.ellipse([cx - 5, cy - 30, cx + 5, cy - 20], fill=RED, outline=NAVY, width=2)
    d.ellipse([cx - 15, cy - 14, cx + 15, cy + 14], fill=RED, outline=NAVY, width=3)
    d.ellipse([cx - 8, cy - 4, cx - 3, cy + 1], fill=NAVY)
    d.ellipse([cx + 3, cy - 4, cx + 8, cy + 1], fill=NAVY)
    # 文字
    d.text((pad_x + 40, (h - th) // 2 + 2), text, font=font, fill=NAVY)
    img.save(out)
    return out


if __name__ == "__main__":
    text = sys.argv[1] if len(sys.argv) > 1 else "① 自我介绍：它是什么、能做什么、边界在哪"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("subtitle-demo.png")
    render(text, out)
    print("生成:", out, Image.open(out).size)
