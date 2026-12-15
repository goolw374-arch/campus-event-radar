#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cut_demo.py — 主演示视频（裁掉输入框、思考加速、答案放慢）

结构：片头 7s → 6 段（思考 2.6× + 答案 1.05×）→ 片尾使用场景 11s
要点：
- 画面下方 14% 裁掉（那里是输入框，避免出现用户正在打字的画面）
- 裁掉后底部用深蓝带承接字幕卡
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import video_style as vs  # noqa: E402

SRC = ROOT / "evidence" / "recordings" / "take-195529.ts"
OUT = ROOT / "提交材料" / "bot-demo.mp4"
TMP = ROOT / "evidence" / "recordings" / "_demo"
FFMPEG = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe"

INTRO_SECS = 7.0
SCENE_SECS = 2.2
THINK_SECS = 8.0        # 每段开头当作"思考"，快放
THINK_SPEED = 2.6
ANSWER_SPEED = 1.05
CROP_KEEP = 0.74        # 只保留画面上方 74%，彻底裁掉输入框（约 y>1180 区域）

SEGMENTS = [
    (26, 53, '① 自我介绍：它是什么、能做什么、边界在哪'),
    (60, 87, '② 四个自研 Skill：归一·匹配·核验·OCR'),
    (194, 221, '③ 问「这周有什么竞赛」→ 只推该看的几条'),
    (256, 283, '④ 发一张海报 → OCR 抽字段，读不出不入库'),
    (346, 373, '⑤ 推送前先自查：演示数据不推，只推真实记录'),
    (646, 673, '⑥ 发一条通知 → 拆字段，缺的标待确认'),
]


def run(args: list[str]) -> None:
    r = subprocess.run([FFMPEG, "-y", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("ffmpeg 失败：\n" + (r.stderr or "")[-1200:])


def still(png: Path, secs: float, out: Path) -> Path:
    run(["-loop", "1", "-t", str(secs), "-i", str(png),
         "-vf", "1728:1080,setsar=1,format=yuv420p,fps=15".replace("1728:1080",
             "scale=1728:1080"), "-an", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "21", str(out)])
    return out


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    cues = []
    for i, (_, _, text) in enumerate(SEGMENTS):
        p = TMP / f"cue{i}.png"
        vs.render_card(text, p, font_size=34)
        cues.append(p)

    intro_png = TMP / "intro.png"
    intro = still(intro_png, INTRO_SECS, TMP / "p_intro.mp4")

    # 每段拆成「思考（快）+ 答案（慢）」两小段
    pieces = []          # (mp4 路径)
    sub_times = []       # 字幕在成片中的起止
    t_cur = 0.0   # 字幕打在 body 上，时间从 0 起算
    for i, (a, b, _) in enumerate(SEGMENTS):
        mid = a + THINK_SECS
        for k, (s, e, sp) in enumerate(((a, mid, THINK_SPEED), (mid, b, ANSWER_SPEED))):
            out = TMP / f"seg{i}_{k}.mp4"
            vf = (f"trim=start={s}:end={e},setpts=(PTS-STARTPTS)/{sp},fps=15,"
                  f"crop=iw:ih*{CROP_KEEP}:0:0,scale=1728:-2,setsar=1,"
                  f"pad=1728:1080:0:0:color=0x1E2A5A,format=yuv420p")
            run(["-i", str(SRC), "-vf", vf, "-an", "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "21", str(out)])
            pieces.append(out)
        dur = THINK_SECS / THINK_SPEED + (b - a - THINK_SECS) / ANSWER_SPEED
        sub_times.append((t_cur, t_cur + dur))
        t_cur += dur

    # 先把 12 个小段拼起来，再叠字幕、再接片尾
    body_list = TMP / "body_list.txt"
    body_list.write_text("".join(f"file '{p.as_posix()}'\n" for p in pieces), encoding="utf-8")
    body_mp4 = TMP / "body.mp4"
    run(["-f", "concat", "-safe", "0", "-i", str(body_list), "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", str(body_mp4)])

    inputs = ["-i", str(body_mp4)]
    dur0 = (SEGMENTS[0][1] - SEGMENTS[0][0] - THINK_SECS) / ANSWER_SPEED + THINK_SECS / THINK_SPEED
    for c in cues:
        inputs += ["-loop", "1", "-t", f"{dur0:.1f}", "-i", str(c)]
    g, base = [], "0:v"
    for i, (st, en) in enumerate(sub_times):
        g.append(f"[{i + 1}:v]format=rgba[c{i}]")
        g.append(f"[{base}][c{i}]overlay=x=(W-w)/2:y=H-h-40:"
                 f"enable='between(t,{st + 0.3:.2f},{en:.2f})'[v{i}]")
        base = f"v{i}"
    subbed = TMP / "body_sub.mp4"
    run([*inputs, "-filter_complex", ";".join(g), "-map", f"[{base}]", "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", str(subbed)])

    scenes = []
    for i in range(1, 6):
        png = TMP / f"scene{i}.png"
        if png.exists():
            scenes.append(still(png, SCENE_SECS, TMP / f"p_scene{i}.mp4"))

    final_list = TMP / "final_list.txt"
    final_list.write_text("".join(f"file '{p.as_posix()}'\n" for p in [intro, subbed, *scenes]),
                          encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", str(final_list), "-c:v", "libx264",
         "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(OUT)])
    total = INTRO_SECS + t_cur + SCENE_SECS * len(scenes)
    print("✅", OUT, "%.1f MB｜预计 %.1f 秒" % (OUT.stat().st_size / 1024 / 1024, total))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
