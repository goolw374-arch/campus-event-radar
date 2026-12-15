#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_noisy_samples.py — 生成"有噪音"的 OCR 测试图（真实场景模拟）

为什么需要
  之前的评测只用干净的渲染图，而真实输入是：手机拍的屏幕（摩尔纹+反光）、
  聊天截图（UI 文字混入）、低光/模糊、贴纸水印、轻微倾斜。

产出（写到 evidence/screenshots/noisy/）
  01-旋转3度.jpg        倾斜
  02-低对比+模糊.jpg     低光/失焦
  03-椒盐噪声.jpg        压缩噪点
  04-水印+UI 条.jpg      截图类噪音
  05-缩放+JPEG 压缩.jpg  转发多手后的画质
"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

P = Path(__file__).resolve().parents[1]
SRC = P / "evidence" / "screenshots" / "poster_sample.png"
OUT = P / "evidence" / "screenshots" / "noisy"


def main() -> int:
    if not SRC.exists():
        print("缺少源图:", SRC)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    base = Image.open(SRC).convert("RGB")
    w, h = base.size

    # 01 倾斜 3°
    base.rotate(3, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255)) \
        .save(OUT / "01-旋转3度.jpg", quality=88)

    # 02 低对比 + 模糊
    low = ImageEnhance.Contrast(base).enhance(0.45)
    low = ImageEnhance.Brightness(low).enhance(1.12).filter(ImageFilter.GaussianBlur(1.6))
    low.save(OUT / "02-低对比+模糊.jpg", quality=80)

    # 03 椒盐噪声
    noisy = base.copy()
    px = noisy.load()
    random.seed(7)
    for _ in range(int(w * h * 0.004)):
        x, y = random.randrange(w), random.randrange(h)
        px[x, y] = (0, 0, 0) if random.random() < 0.5 else (255, 255, 255)
    noisy.save(OUT / "03-椒盐噪声.jpg", quality=75)

    # 04 水印 + UI 顶栏（模拟聊天截图）
    shot = Image.new("RGB", (w, h + 90), (245, 245, 248))
    shot.paste(base, (0, 90))
    d = ImageDraw.Draw(shot)
    d.rectangle([0, 0, w, 80], fill=(28, 132, 255))
    d.text((24, 30), "14:32   5G   87%", fill=(255, 255, 255))
    d.text((w - 170, 30), "返回   分享", fill=(255, 255, 255))
    for i in range(0, w, 160):
        d.text((i + 10, 52 + (i % 3) * 4), "活动雷达 · 预览", fill=(255, 255, 255))
    shot.save(OUT / "04-水印+UI条.jpg", quality=85)

    # 05 缩小再放大 + 强压缩（多手转发）
    small = base.resize((w // 3, h // 3), Image.BILINEAR).resize((w, h), Image.BICUBIC)
    small.save(OUT / "05-缩放+压缩.jpg", quality=45)

    for f in sorted(OUT.glob("*.jpg")):
        print("  %-22s %5.0f KB" % (f.name, f.stat().st_size / 1024))
    print("输出目录:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
