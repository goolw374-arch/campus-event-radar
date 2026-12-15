#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refresh_demo_dates.py — 把演示数据整体"保鲜"到今天

用途：演示数据是按 2026-11-18 写的固定日期；隔几天再演示，日期就过期了
（甚至被 ingest 的"过期日期顺延一年"规则推到 2027）。
本脚本把**演示记录**的日期整体平移 delta = 今天 − 2026-11-18，真实抓取记录不动。

    python scripts/refresh_demo_dates.py            # 按今天平移
    python scripts/refresh_demo_dates.py --check    # 只看会改什么，不写
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "data" / "events.json"
ANCHOR = dt.date(2026, 11, 18)
DATE_RE = re.compile(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def is_demo(e: dict) -> bool:
    """来源里没有官网/图书馆的，视为演示数据。"""
    srcs = "、".join(e.get("source") or [])
    return "官网" not in srcs


def shift_date_str(s: str, delta: int) -> str:
    def repl(m: re.Match) -> str:
        try:
            d = dt.date(ANCHOR.year, int(m.group(1)), int(m.group(2))) + dt.timedelta(days=delta)
        except ValueError:
            return m.group(0)
        return f"{d.month}月{d.day}日"
    return DATE_RE.sub(repl, s)


def shift_iso(s: str, delta: int) -> str:
    try:
        d = dt.date.fromisoformat(str(s)[:10]) + dt.timedelta(days=delta)
        return d.isoformat() + str(s)[10:]
    except Exception:
        return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只打印，不写回")
    args = ap.parse_args()

    today = dt.date.today()
    delta = (today - ANCHOR).days
    data = json.loads(EV.read_text(encoding="utf-8"))
    n = 0
    for e in data["events"]:
        if not is_demo(e) or delta == 0:
            continue
        if e.get("deadline_iso"):
            e["deadline_iso"] = shift_iso(e["deadline_iso"], delta)
        if e.get("event_time_iso"):
            e["event_time_iso"] = shift_iso(e["event_time_iso"], delta)
        for k in ("deadline", "event_time"):
            if e.get(k):
                e[k] = shift_date_str(e[k], delta)
        n += 1

    print(f"今天 {today}｜锚点 {ANCHOR}｜平移 {delta} 天｜影响 {n} 条演示记录")
    for e in data["events"][:6]:
        tag = "演示" if is_demo(e) else "真实"
        print("  [%s] %-34s 截止=%s" % (tag, (e.get("name") or "")[:32], e.get("deadline_iso")))
    if args.check or n == 0:
        return 0
    EV.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("✅ 已写回", EV)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
