# -*- coding: utf-8 -*-
"""自动录屏：ffmpeg 抓屏 + 键盘粘贴（无需手动点录制）

前提：YOYO Claw 已打开、窗口最大化、鼠标已点进对话输入框。
用法：
    python record_demo.py --seconds 180      # 录 3 分钟，按脚本自动发 4 段
    python record_demo.py --dry-run          # 只发一句「你好」验证焦点
"""
from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys
import time
from pathlib import Path



ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "evidence" / "recordings"
FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"

SEGMENTS = [
    ("你好", 12),
    ("这周有什么竞赛", 22),
    ("这条靠谱吗？帮我核实第十二届校园程序设计竞赛", 25),
    ("生成今天的推送", 22),
]


def focus_window(title_part: str = "YOYO") -> bool:
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, None)
    found = []

    def cb(h, _):
        n = user32.GetWindowTextLengthW(h)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, buf, n + 1)
            if title_part.lower() in buf.value.lower():
                found.append(h)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    if not found:
        return False
    user32.SetForegroundWindow(found[0])
    return True


def paste(text: str) -> None:
    """用 PowerShell 写剪贴板（零第三方依赖），再 Ctrl+V + Enter。"""
    tmp = OUTDIR / "_clip.txt"
    OUTDIR.mkdir(parents=True, exist_ok=True)
    tmp.write_text(text, encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 '{tmp}')"], check=False)
    time.sleep(0.4)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "[System.Windows.Forms.SendKeys]::SendWait('^v')"], check=False)
    time.sleep(0.6)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "[System.Windows.Forms.SendKeys]::SendWait('{ENTER}')"], check=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=180)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--title", default="YOYO")
    args = ap.parse_args()

    if not focus_window(args.title):
        print("❌ 没找到标题含 %r 的窗口——请先把 YOYO Claw 打开并最大化" % args.title)
        return 2
    time.sleep(1.0)
    print("✅ 已聚焦窗口")

    if args.dry_run:
        paste("你好")
        print("✅ dry-run 已发送「你好」，去看看有没有回复")
        return 0

    OUTDIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    mp4 = OUTDIR / f"raw-{ts}.mp4"
    cmd = [FFMPEG, "-y", "-f", "gdigrab", "-framerate", "15", "-i", "desktop",
           "-t", str(args.seconds), "-c:v", "libx264", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-crf", "22", str(mp4)]
    print("🎥 开始录屏 →", mp4.name)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t0 = time.time()
    for text, wait in SEGMENTS:
        paste(text)
        print("  ▶ 已发送：%s（等 %ds）" % (text[:18], wait))
        time.sleep(wait)
        if time.time() - t0 > args.seconds - 5:
            break
    # 补齐到设定时长
    remain = args.seconds - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    proc.wait(timeout=30)
    print("✅ 录制完成:", mp4, "%.1f MB" % (mp4.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
