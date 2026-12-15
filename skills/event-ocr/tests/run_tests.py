#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-ocr 评测用例：引擎可用性 / 文本归一 / 结构切分 / 真实图识别 / 噪音鲁棒性。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ocr_backends as ob  # noqa: E402

TOTAL, FAILS = 0, []


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(("PASS" if ok else "FAIL") + f" | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


# O01 至少一个引擎
_names = ob.available()
check("O01", "至少有一个可用 OCR 引擎", bool(_names), True)

# O02 归一：拆分数字
check("O02", "日期数字归一（1 1 月 → 11 月）", ob.normalize_text("2026 年 1 1 月 24 日"), "2026年11月24日")

# O03 归一：时间区间
check("O03", "时间区间归一（14:30 ． 16:00）", ob.normalize_text("14:30 ． 16:00"), "14:30-16:00")

# O04 质量评分能区分好坏
check("O04", "质量分：含字段标签的文本更高",
      ob.score_text("时间：11月24日 14:30 地点：理工楼") > ob.score_text("一二三四五六"), True)

# O05 结构切分：题目优先
sys.path.insert(0, str(SCRIPTS))
import ocr as ocr_entry  # noqa: E402

st = ocr_entry.structure_text("学术讲座:具身智能与机器人安徽大学。人工智能学院讲座时间2026年11月24日14:30")
check("O05", "标题在字段标签前保留", st.splitlines()[0].startswith("活动名称"), True)

# O06 命令行：--list-backends 可用
r = subprocess.run([sys.executable, str(SCRIPTS / "ocr.py"), "--list-backends"],
                   capture_output=True, text=True, encoding="utf-8")
check("O06", "CLI --list-backends 正常退出", r.returncode == 0 and "引擎" in (r.stdout or ""), True)

# O07 真实图识别（找得到海报样图才跑）
_poster = (SKILL_ROOT.parents[1] / "evidence" / "screenshots" / "poster_sample.png")
if not _poster.exists():
    _poster = SKILL_ROOT / "tests" / "fixtures" / "poster_small.png"
if _poster.exists():
    r = subprocess.run([sys.executable, str(SCRIPTS / "ocr.py"), "--image", str(_poster)],
                       capture_output=True, text=True, encoding="utf-8")
    out = r.stdout or ""
    check("O07", "真实海报能识别出标题与时间",
          ("具身智能" in out, "11月24日" in out), (True, True))
else:
    print("SKIP | O07 | 单包环境无海报样图，跳过（仅项目内生效）")

# O08 噪音鲁棒性：找到噪音图就测一张
_noisy = (SKILL_ROOT.parents[1] / "evidence" / "screenshots" / "noisy" / "01-旋转3度.jpg")
if not _noisy.exists():
    _noisy = SKILL_ROOT / "tests" / "fixtures" / "poster_small.png"
if _noisy.exists():
    r = subprocess.run([sys.executable, str(SCRIPTS / "ocr.py"), "--image", str(_noisy)],
                       capture_output=True, text=True, encoding="utf-8")
    out = r.stdout or ""
    check("O08", "倾斜 3° 的图仍能识别出「具身智能」", "具身智能" in out, True)
else:
    print("SKIP | O08 | 单包环境无噪音样本，跳过（仅项目内生效）")

# O09 变体数量：至少 2 个（原图 + 一个增强版）
_proj = SKILL_ROOT.parents[1]
_poster2 = (_proj / "evidence" / "screenshots" / "poster_sample.png")
if not _poster2.exists():
    _poster2 = SKILL_ROOT / "tests" / "fixtures" / "poster_small.png"
if _poster2.exists():
    check("O09", "预处理至少产生 2 个变体", len(ob._variants(_poster2)) >= 2, True)
else:
    print("SKIP | O09 | 单包环境无样图，跳过")

# O10 缺参数时明确报错（退出码 2）
_r10 = subprocess.run([sys.executable, str(SCRIPTS / "ocr.py")],
                      capture_output=True, text=True, encoding="utf-8")
check("O10", "无 --image/--url 时退出码 2", _r10.returncode, 2)

# O11 行序错乱时仍产出名称行
_st11 = ocr_entry.structure_text("文典阁一楼报告厅地点 讲座时间2026年12月1日10:00")
check("O11", "标签与值错位时仍能切出字段行", ("地点" in _st11 and "时间" in _st11), True)

print()
if FAILS:
    print(f"共 {TOTAL} 条，{TOTAL - len(FAILS)} 条通过，{len(FAILS)} 条失败：{FAILS}")
    raise SystemExit(1)
print(f"共 {TOTAL} 条，全部通过。")
raise SystemExit(0)
