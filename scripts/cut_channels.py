#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cut_channels.py — 多通道补充视频（新字幕样式 + 联系人区模糊）"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import video_style as vs  # noqa: E402

FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"
TMP = ROOT / "evidence" / "recordings" / "_ch"
OUT = ROOT / "evidence" / "channels-demo.mp4"
SHOTS = ROOT / "evidence" / "screenshots"


def run(args: list[str]) -> None:
    r = subprocess.run([FFMPEG, "-y", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("ffmpeg 失败：\n" + (r.stderr or "")[-900:])


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)

    t0 = TMP / "t0.png"
    vs.tail_image("同一份能力，三个入口", "企业微信 · QQ · YOYO Claw 客户端", t0)
    t1 = TMP / "t1.png"
    vs.tail_image("同一活动库 / 推送计划 / 日历", "跨端一致", t1)
    c1 = TMP / "c1.png"
    vs.render_card("企业微信群机器人：到点自动推送截止提醒", c1, 32)
    c2 = TMP / "c2.png"
    vs.render_card("QQ 私聊：发一句话，Bot 直接回（1.4× 加速）", c2, 32)

    wecom = TMP / "wecom.jpg"
    ch2 = sorted((ROOT / "evidence" / "recordings").glob("ch2-*.ts"))
    if not ch2:
        raise SystemExit("缺少 QQ 录屏 ch2-*.ts")

    # 输入：0 标题 1 企微图 2 QQ录像 3 尾卡 4 企微字幕 5 QQ字幕
    inputs = ["-loop", "1", "-t", "3", "-i", str(t0),
              "-loop", "1", "-t", "7", "-i", str(wecom),
              "-i", str(ch2[-1]),
              "-loop", "1", "-t", "3", "-i", str(t1),
              "-loop", "1", "-t", "7", "-i", str(c1),
              "-loop", "1", "-t", "20", "-i", str(c2)]

    g = [
        "[0:v]scale=1728:1080,setsar=1,format=yuv420p[p0]",
        "[1:v]scale=1728:1080,setsar=1,format=yuv420p[p1]",
        # QQ 段：1.4x + 左右隐私区模糊
        "[2:v]trim=start=6:end=34,setpts=(PTS-STARTPTS)/1.4,fps=15,scale=1728:1080,"
        "setsar=1,split=3[q0][qb1][qb2];"
        "[qb1]crop=330:1040:0:0,boxblur=28:2[qbl];"
        "[qb2]crop=120:1080:1608:0,boxblur=28:2[qbr];"
        "[q0][qbl]overlay=0:0[qs1];[qs1][qbr]overlay=1608:0,format=yuv420p[p2]",
        "[3:v]scale=1728:1080,setsar=1,format=yuv420p[p3]",
        "[4:v]format=rgba[sub1]",
        "[5:v]format=rgba[sub2]",
        "[p1][sub1]overlay=x=(W-w)/2:y=H-h-46:enable='between(t,0.4,7)'[p1s]",
        "[p2][sub2]overlay=x=(W-w)/2:y=H-h-46:enable='between(t,0.6,20)'[p2s]",
        "[p0][p1s][p2s][p3]concat=n=4:v=1:a=0[vout]",
    ]
    run([*inputs, "-filter_complex", ";".join(g), "-map", "[vout]", "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(OUT)])
    print("✅", OUT, "%.1f MB" % (OUT.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
