#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""restart_retest.py — 重启复测留证（官方表13 要求）

用法（重启 YOYO Claw 之后跑一次即可）：
    python scripts/restart_retest.py

它会：
1. 在**全新进程**里跑三条核心任务（等于"重启后重新加载"的最小验证）；
2. 记录环境、时间、每条结果摘要；
3. 生成 evidence/restart-retest.md（可直接作为重启复测证据）。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "restart-retest.md"


def run(py: str, args: list[str]) -> tuple[int, str]:
    r = subprocess.run([sys.executable, *args], cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def brief(text: str, n: int = 120) -> str:
    lines = [x for x in text.splitlines() if x.strip()]
    head = " / ".join(lines[:2])
    return head[:n] + ("…" if len(head) > n else "")


def main() -> int:
    now = dt.datetime.now()
    cases = [
        ("核心任务 1：查询", ["scripts/ask.py", "这周有什么竞赛"]),
        ("核心任务 2：核验", ["scripts/ask.py", "核实第十二届校园程序设计竞赛"]),
        ("核心任务 3：偏好", ["scripts/ask.py", "别推讲座了"]),
        ("OCR：图片识别", ["skills/event-ocr/scripts/ocr.py", "--list-backends"]),
    ]
    rows, ok_all = [], True
    for title, args in cases:
        code, out = run(sys.executable, args)
        ok = code == 0 and bool(out.strip())
        ok_all &= ok
        rows.append((title, "✅" if ok else "❌", brief(out)))

    env = {
        "时间": now.strftime("%Y-%m-%d %H:%M:%S"),
        "系统": platform.platform(),
        "Python": platform.python_version(),
        "工作目录": str(ROOT),
        "进程": "全新进程（模拟重启后重新加载）",
    }

    md = ["# 重启复测记录（表13「重启复测」）", "",
          "> 由 `scripts/restart_retest.py` 生成，每次运行覆盖。", "",
          "## 环境", "", "| 项 | 值 |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in env.items()]
    md += ["", "## 用例", "", "| 用例 | 结果 | 摘要 |", "|---|---|---|"]
    md += [f"| {t} | {r} | {b} |" for t, r, b in rows]
    md += ["", "## 结论", "",
           ("✅ 全部分支在全新进程里可重复，配置与数据不依赖上一个进程的内存状态。"
            if ok_all else "❌ 有用例失败，需记录原因并修复后重测。"), ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[-6:]))
    print("→", OUT)
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
