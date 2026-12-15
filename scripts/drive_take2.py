#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""drive_take2.py — 按 v2 脚本自动打字（8 段），带 30 秒准备倒计时

用法：python scripts/drive_take2.py --lead 30
准备：倒计时期间点一下 YOYO 的输入框，之后就别再动鼠标键盘，
      唯一需要你做的：约 2:20 时把海报拖进对话框（脚本会停 12 秒等你）。
"""
from __future__ import annotations

import argparse
import ctypes
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "recordings"
FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"

user32 = ctypes.windll.user32
INPUT_KEYBOARD, KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 1, 0x0004, 0x0002
VK_RETURN = 0x0D


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def type_text(text: str) -> None:
    for ch in text:
        for down in (True, False):
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.ki = KEYBDINPUT(0, ord(ch),
                                KEYEVENTF_UNICODE | (0 if down else KEYEVENTF_KEYUP), 0, None)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.012)


def enter() -> None:
    for down in (True, False):
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.ki = KEYBDINPUT(VK_RETURN, 0, 0 if down else KEYEVENTF_KEYUP, 0, None)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.05)


NOTICE = """通知：第十届“灵枢杯”人工智能应用创新大赛开始报名。
比赛时间：2026年12月12日（周六）9:00—17:00
地点：磬苑校区理工楼 A座 305
主办单位：人工智能学院、校团委
面向对象：全校本科生（个人或 3 人团队）
报名截止：2026年12月5日 18:00
报名方式：登录第二课堂系统搜索“灵枢杯”提交报名表"""

# (发送时刻秒, 文本)
SEGMENTS = [
    (6, "请做个自我介绍：你是什么、能帮我做什么、有哪些能力边界。"),
    (48, "你现在启用了哪些技能？每个技能分别负责什么？请按「接收 → 匹配 → 核验 → 识别」讲。"),
    (98, "帮我抓取这个公开页面并入库，不要登录：http://ci.hfut.edu.cn/info/1063/16660.htm"),
    (160, NOTICE),
    (205, "这周有什么竞赛"),
    (240, "这张海报帮我入库"),
    (272, "这条靠谱吗？帮我核实第十二届校园程序设计竞赛"),
    (302, "生成今天的推送"),
]
DURATION = 340


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", type=int, default=30)
    ap.add_argument("--no-record", action="store_true")
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    proc = None
    if not a.no_record:
        mp4 = OUT / f"auto-{time.strftime('%H%M%S')}.ts"
        cmd = [FFMPEG, "-y", "-f", "gdigrab", "-framerate", "15", "-i", "desktop",
               "-t", str(DURATION), "-c:v", "libx264", "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-crf", "22", "-f", "mpegts", str(mp4)]
        print("🎥 录制 →", mp4.name, flush=True)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    for i in range(a.lead, 0, -1):
        if i % 5 == 0 or i <= 5:
            print("  准备 %2ds：点一下 YOYO 输入框，然后别动" % i, flush=True)
        time.sleep(1)

    t0 = time.time()
    for at, text in SEGMENTS:
        wait = t0 + at - time.time()
        if wait > 0:
            time.sleep(wait)
        type_text(text)
        enter()
        print("  ▶ t=%5.1fs 已发：%s" % (time.time() - t0, text.splitlines()[0][:26]), flush=True)
        if "海报" in text:
            print("  ⏸ 现在请把 poster_sample.png 拖进对话框（12 秒）", flush=True)
            time.sleep(12)

    remain = DURATION - (time.time() - t0) - a.lead
    if remain > 0:
        time.sleep(remain)
    if proc:
        proc.wait(timeout=60)
        print("✅ 录制完成:", mp4, "%.1f MB" % (mp4.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
