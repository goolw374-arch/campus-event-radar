#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_title_cards.py — 生成片头介绍卡 + 片尾「使用场景」逐条出现卡

风格同字幕卡：深蓝底、白色圆角卡、红色小机器人。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
REG = r"C:\Windows\Fonts\msyh.ttc"
NAVY = (30, 42, 90, 255)
RED = (226, 69, 60, 255)
CREAM = (255, 250, 243, 255)
GRAY = (110, 120, 145, 255)
W, H = 1728, 1080

SCENES = [
    "群里刷屏找不着重点 → 转发一条，自动整理成记录",
    "想知道这周能报什么 → 按兴趣和截止时间给清单",
    "海报只有图没有字 → OCR 抽字段，缺的标待确认",
    "拿不准这条靠不靠谱 → 只给证据强度，不判真假",
    "报名了怕忘记 → 到点推送提醒，一键进日历",
]


def mascot(d: ImageDraw.ImageDraw, cx: int, cy: int, s: float) -> None:
    d.line([cx, cy - 22 * s, cx, cy - 13 * s], fill=NAVY, width=max(2, int(3 * s)))
    d.ellipse([cx - 5 * s, cy - 30 * s, cx + 5 * s, cy - 20 * s], fill=RED, outline=NAVY, width=2)
    d.ellipse([cx - 15 * s, cy - 14 * s, cx + 15 * s, cy + 14 * s], fill=RED, outline=NAVY, width=3)
    d.ellipse([cx - 8 * s, cy - 4 * s, cx - 3 * s, cy + 1 * s], fill=NAVY)
    d.ellipse([cx + 3 * s, cy - 4 * s, cx + 8 * s, cy + 1 * s], fill=NAVY)


def canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (W, H), NAVY)
    return img, ImageDraw.Draw(img)


def intro(out: Path) -> Path:
    img, d = canvas()
    f1 = ImageFont.truetype(BOLD, 78)
    f2 = ImageFont.truetype(REG, 38)
    f3 = ImageFont.truetype(REG, 30)
    cw, ch = 1180, 420
    x0, y0 = (W - cw) // 2, (H - ch) // 2
    d.rounded_rectangle([x0 + 8, y0 + 10, x0 + cw + 8, y0 + ch + 10], radius=36, fill=(0, 0, 0, 90))
    d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=36, fill=CREAM)
    mascot(d, x0 + 130, y0 + 120, 2.6)
    d.text((x0 + 230, y0 + 70), "活动雷达", font=f1, fill=NAVY)
    d.text((x0 + 234, y0 + 168), "Campus Event Radar", font=f2, fill=GRAY)
    d.text((x0 + 60, y0 + 262), "一个帮你盯校园活动的 Bot", font=f3, fill=NAVY)
    d.text((x0 + 60, y0 + 312), "多源归一 · 兴趣匹配 · 证据核验 · 图片识别", font=f3, fill=GRAY)
    img.convert("RGB").save(out, quality=96)
    return out


def scene_frame(n: int, out: Path) -> Path:
    """显示前 n 条使用场景（n=1..len(SCENES)）"""
    img, d = canvas()
    fh = ImageFont.truetype(BOLD, 46)
    fl = ImageFont.truetype(REG, 34)
    items = SCENES[:n]
    cw = 1300
    ch = 150 + 92 * len(items)
    x0, y0 = (W - cw) // 2, (H - ch) // 2
    d.rounded_rectangle([x0 + 8, y0 + 10, x0 + cw + 8, y0 + ch + 10], radius=36, fill=(0, 0, 0, 90))
    d.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=36, fill=CREAM)
    mascot(d, x0 + 92, y0 + 92, 1.8)
    d.text((x0 + 150, y0 + 56), "它能帮你做什么", font=fh, fill=NAVY)
    y = y0 + 150
    for it in items:
        d.ellipse([x0 + 66, y + 12, x0 + 86, y + 32], fill=RED)
        d.text((x0 + 110, y), it, font=fl, fill=NAVY)
        y += 92
    img.convert("RGB").save(out, quality=96)
    return out


def main() -> int:
    out = Path(__file__).resolve().parents[1] / "evidence" / "recordings" / "_demo"
    out.mkdir(parents=True, exist_ok=True)
    intro(out / "intro.png")
    for i in range(1, len(SCENES) + 1):
        scene_frame(i, out / f"scene{i}.png")
    print("生成:", sorted(p.name for p in out.glob("intro.png")) + [f"scene{i}.png" for i in range(1, 6)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
