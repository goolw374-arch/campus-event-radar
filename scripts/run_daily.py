#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日主动递送·一键编排：过期下架 → 生成广播文案 →（可选）投递。

这是定时任务的入口，由外层调度（cron / Windows 计划任务 / YOYO Claw 定时）触发，
见 docs/scheduling.md。

用法
  python scripts/run_daily.py --now 2026-11-15            # 下架过期 + 打印广播文案（不发送）
  python scripts/run_daily.py --now 2026-11-15 --send     # 再加一步：投递给企微 webhook（需配置好）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATCH = ROOT / "skills" / "event-match" / "scripts" / "match.py"
BROADCAST = ROOT / "scripts" / "broadcast.py"
SEND = ROOT / "scripts" / "send_channel.py"
ICAL = ROOT / "scripts" / "ical.py"



def _proj_path(p):
    """把相对路径解析到「项目根」，避免因 cwd 不同而读写到别处的 data/。"""
    q = Path(p)
    if q.is_absolute():
        return q
    return (Path(__file__).resolve().parents[1] / q)

def run(args: list[str], input_text: str | None = None) -> subprocess.CompletedProcess:
    p = subprocess.run([sys.executable, *args], cwd=str(ROOT),
                       input=input_text, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        sys.stderr.write(p.stderr or "")
        raise SystemExit(p.returncode)
    return p


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="每日主动递送一键编排")
    ap.add_argument("--now", default=None, help="覆盖今天 YYYY-MM-DD")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--window", type=int, default=3)
    ap.add_argument("--send", action="store_true", help="生成后投递（需配置 WECOM_WEBHOOK_URL/KEY）")
    ap.add_argument("--record", action="store_true",
                    help="记录本次推送事件到 push-log（--send 时自动开启），供下次排序的疲劳因子使用")
    ap.add_argument("--limits", action="store_true",
                    help="对个人清单启用频控（每人每天≤3 条、同类型≤2 条）")
    args = ap.parse_args(argv)
    for _k in ("events", "profiles", "table", "push_log", "feedback_log",
               "feedback", "archive_dir", "out", "plan"):
        if getattr(args, _k, None) and getattr(args, _k) not in ("-", ""):
            setattr(args, _k, str(_proj_path(getattr(args, _k))))

    today = args.now or dt.date.today().isoformat()

    # ① 过期下架（event-match）
    run([str(MATCH), "--refresh-status", "--events", args.events, "--now", today])

    # ② 个人清单 + 记录推送（记录后，下次排序的「疲劳因子」才有数据）
    if args.record or args.send:
        plan = f"data/push-plan-{today}.json"
        cmd = [str(MATCH), "--events", args.events, "--now", today,
               "--rank", "rules", "--record-push", "--plan", plan]
        if args.limits:
            cmd += ["--limits"]
        r = run(cmd)
        try:
            meta = json.loads(r.stdout)
            log_path = meta.get("push_log") or "data/push-log.json"
            print(f"== 已生成个人清单并记录推送：{plan}（push-log: {log_path}）==")
        except Exception:
            print(f"== 已生成个人清单并记录推送：{plan} ==")

    # ② 生成广播文案（broadcast）
    p = run([str(BROADCAST), "--events", args.events, "--now", today, "--window", str(args.window), "--json"])
    payload = json.loads(p.stdout)
    text = payload.get("text", "")

    print(f"== 今日广播（{today}）已过期处理：{payload.get('window')} 天窗口 ==")
    print(text)

    # ③ 投递（可选）
    if args.send:
        if not text.strip():
            print("没有可发送内容，跳过投递。")
            return 0
        p2 = run([str(SEND)], input_text=text)
        print("投递结果：" + p2.stdout.strip())

    # ④ 刷新日历订阅源（手机日历「订阅」后自动更新；配合 scripts/serve_feed.py 提供链接）
    try:
        run([str(ICAL), "--events", args.events, "--out", "data/feed.ics", "--now", today])
        print("日历订阅源已刷新：data/feed.ics（订阅：python scripts/serve_feed.py）")
    except SystemExit:
        print("日历订阅源生成失败（不影响今日推送）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())