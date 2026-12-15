#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令跑通「多源归一 → 去重合并 → 兴趣匹配 → 推送摘要」的演示脚本。

  python examples/run_demo.py            # 结果写到 examples/out/，不动 data/ 正式库
  python examples/run_demo.py --now 2026-11-12T09:00:00

演示数据全部是虚构样例（examples/demo_sources.json），不含任何真实活动或真实学生信息。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "out"


def run(cmd: list[str]) -> str:
    print("$ " + " ".join(Path(c).name if "\\" not in c and "/" not in c else c for c in cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr, file=sys.stderr)
        raise SystemExit(f"命令失败，退出码 {p.returncode}")
    return p.stdout


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default="2026-11-12T09:00:00", help="演示用的『今天』，便于结果可复现")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    events = OUT / "events.json"
    ingest = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
    match = ROOT / "skills" / "event-match" / "scripts" / "match.py"

    if events.exists():
        events.unlink()          # 每次演示都从零开始，保证可复现
    step1 = json.loads(run([sys.executable, str(ingest), "--split", str(HERE / "demo_sources.json"),
                            "--events", str(events), "--table", str(OUT / "events.md"), "--now", args.now]))
    step2 = json.loads(run([sys.executable, str(match), "--events", str(events),
                            "--profiles", str(HERE / "demo_profiles.json"), "--now", args.now[:10],
                            "--out", str(OUT / "digests.md"), "--plan", str(OUT / "push-plan.json")]))

    print("\n=== 第 1 步：多源归一 + 去重 ===")
    print(f"新增 {len(step1['report']['added'])} 条，合并 {len(step1['report']['merged'])} 条，"
          f"字段冲突 {len(step1['report']['conflicts'])} 处（已标待确认）")
    for c in step1["report"]["conflicts"]:
        print(f"  · [{c['name']}] {c['note']}")
    print("\n=== 第 2 步：兴趣匹配 + 推送摘要 ===")
    for x in step2["pushes"]:
        print(f"  · {x['user_id']} → {x['count']} 条")
    print(f"\n产物：{OUT / 'events.md'}｜{OUT / 'digests.md'}｜{OUT / 'push-plan.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
