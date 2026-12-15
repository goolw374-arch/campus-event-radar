#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""burn_subtitles.py — 给录屏加中文字幕（不需要配音）

官方 4.6 要求「说明结果如何判断」，但没要求必须有人声；
所以：静音录屏 + 字幕说明，同样达标。

用法：
    python scripts/burn_subtitles.py 输入.mp4 -o 输出.mp4
    python scripts/burn_subtitles.py 输入.mp4 -o 输出.mp4 --mute   # 顺带静音环境噪音
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"
FONT = 'C\\:/Windows/Fonts/msyh.ttc'  # ffmpeg 滤镜里冒号要转义、用正斜杠

# 时间轴（与 docs/recording-script-3min.md 对齐）
CUES = [
    (0, 8, "活动雷达｜把散落的活动收成清单"),
    (8, 20, "版本 0.1.0｜YOYO Claw 20.0.0.9"),
    (20, 32, "四个自研 Skill：归一/匹配/核验/OCR"),
    (32, 70, "① 发通知 → 拆成时间·地点·截止·报名"),
    (70, 95, "② 问这周有什么 → 按兴趣与截止排序"),
    (95, 120, "③ 发海报 → OCR 抽字段，读不出标待确认"),
    (120, 140, "④ 问靠谱吗 → 只给证据强度，不判真假"),
    (140, 165, "⑤ 改偏好 / 生成推送 → 过期自动下架"),
    (165, 180, "判断标准：缺字段标待确认、不猜、可追溯"),
]


def esc(text: str) -> str:
    """ffmpeg drawtext 转义。"""
    return (text.replace("\\", "\\\\").replace(":", "\\:")
                .replace("'", "\\'").replace("%", "\\%"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--mute", action="store_true", help="去掉原音轨（环境噪音）")
    ap.add_argument("--fontsize", type=int, default=34)
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp()) / "cues.txt"
    lines = []
    for i, (a, b, text) in enumerate(CUES):
        lines.append(f"file '{esc(text)}'")
        lines.append(f"in {a}")
        lines.append(f"out {b}")
    # 用 drawtext 逐条叠加更稳妥（textfile 方式避免转义地狱）
    filters = []
    for a, b, text in CUES:
        body = text.replace("'", "’").replace(":", "：").replace("%", "％")
        filters.append(
            f"drawtext=fontfile='{FONT}':text='{body}':fontcolor=white:fontsize={args.fontsize}:"
            f"box=1:boxcolor=black@0.55:boxborderw=12:x=(w-text_w)/2:y=h-th-40:"
            f"enable='between(t,{a},{b})'")
    vf = ",".join(filters)

    cmd = [FFMPEG, "-y", "-i", args.src, "-vf", vf]
    if args.mute:
        cmd += ["-an"]
    else:
        cmd += ["-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", args.out]
    print("执行:", " ".join(cmd)[:160], "…")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("❌ 失败，最后 600 字：\n", (r.stderr or "")[-600:])
        return 1
    out = Path(args.out)
    print("✅ 已生成:", out, "%.1f MB" % (out.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
