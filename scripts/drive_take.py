#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""drive_take.py — 录屏 + 自动打字（不点鼠标，避免误点）

前提：YOYO Claw 已在前台，「活动雷达」对话已打开，输入框里有光标。

    python scripts/drive_take.py --take 1     # 你好 → 入库通知 → 查询（约 110 秒）
    python scripts/drive_take.py --take 2     # 海报入库 → 核验 → 偏好 → 推送（约 115 秒）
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
        time.sleep(0.01)


def press_enter() -> None:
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

TAKES = {
    1: [(4, "你好"), (30, NOTICE), (42, "这周有什么竞赛")],
    2: [(4, "这张海报帮我入库"), (36, "这条靠谱吗？帮我核实第十二届校园程序设计竞赛"),
        (40, "别推讲座了，以后只推竞赛"), (12, "生成今天的推送")],
}
DURATION = {1: 112, 2: 120}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--take", type=int, choices=[1, 2], required=True)
    ap.add_argument("--lead", type=int, default=0, help="开录前等待秒数（给你摆窗口留时间）")
    a = ap.parse_args()

    if a.lead:
        for i in range(a.lead, 0, -1):
            print("  倒计时 %2ds（点好 YOYO 输入框，别切窗口）" % i, flush=True)
            time.sleep(1)
    OUT.mkdir(parents=True, exist_ok=True)
    mp4 = OUT / f"take{a.take}-{time.strftime('%Y%m%d%H%M%S')}.mp4"
    cmd = [FFMPEG, "-y", "-f", "gdigrab", "-framerate", "15", "-i", "desktop",
           "-t", str(DURATION[a.take]), "-c:v", "libx264", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-crf", "22", str(mp4)]
    print("🎥 录制中 →", mp4.name)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t0 = time.time()
    for delay, text in TAKES[a.take]:
        target = t0 + delay
        wait = target - time.time()
        if wait > 0:
            time.sleep(wait)
        type_text(text)
        press_enter()
        print("  ▶ t=%4.1fs 已发送：%s" % (time.time() - t0, text.splitlines()[0][:24]))

    remain = DURATION[a.take] - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    proc.wait(timeout=60)
    print("✅ 完成:", mp4, "%.1f MB" % (mp4.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
