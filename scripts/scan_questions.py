#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_questions.py — 每 15 秒截一帧，OCR 右侧用户气泡区域，定位每个提问的时间点

用途：给剪辑找准「提问 → 回答」边界，避免字幕与画面错位。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ocr_backends as ob  # noqa: E402

FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"
SRC = ROOT / "evidence" / "recordings" / "take-195529.ts"
TMP = ROOT / "evidence" / "recordings" / "_scan"
STEP = 15


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    dur = 727
    for t in range(0, dur, STEP):
        frame = TMP / f"f{t:04d}.png"
        if not frame.exists():
            subprocess.run([FFMPEG, "-y", "-ss", str(t), "-i", str(SRC),
                            "-frames:v", "1", "-vf", "crop=iw*0.62:ih*0.55:iw*0.30:ih*0.10",
                            str(frame)], capture_output=True)
        try:
            txt, _eng = ob.recognize(frame, prefer="auto")
        except Exception as e:
            txt = f"<err {e}>"
        clean = " ".join(txt.split())[:70]
        print(f"{t:4d}s | {clean}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
