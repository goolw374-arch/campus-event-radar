#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ical.py — 把活动库变成日历（订阅源 / 我的日程 / 与外部日历查冲突）。零第三方依赖。

三个能力
  1) 订阅源：生成全量 feed.ics，手机日历「订阅」后自动更新（配合 scripts/serve_feed.py 提供 URL）
  2) 我的日程：只导出用户点过「报名/收藏」的活动，并写入闹钟（活动前 1 小时 + 截止前 1 天）
  3) 冲突检测：导入课表/校历 .ics，检查活动时间是否与已有安排重叠

为什么零依赖还能做：iCalendar（RFC 5545）是纯文本格式，用标准库就能读写。

用法
  python scripts/ical.py --events data/events.json --out data/feed.ics
  python scripts/ical.py --events data/events.json --user anon-003 \
      --feedback data/feedback.jsonl --out data/my-events.ics
  python scripts/ical.py --events data/events.json --import data/timetable.ics --check-conflicts
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODID = "-//Campus Event Radar//iCal 1.0//CN"
TZ_OFFSET = dt.timedelta(hours=8)          # Asia/Shanghai，避免引入时区库
ALARM_BEFORE_EVENT = dt.timedelta(hours=1)
ALARM_BEFORE_DEADLINE = dt.timedelta(days=1)


# ---------- 基础工具 ----------
def esc(text) -> str:
    """RFC 5545 转义：反斜杠、分号、逗号、换行。"""
    s = str(text if text is not None else "")
    s = s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return s.replace("\r\n", "\\n").replace("\n", "\\n")


def fold(line: str) -> str:
    """按 75 字节折行（中文按 UTF-8 字节算），续行以空格开头。"""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur, size = [], [], 0
    for ch in line:
        b = len(ch.encode("utf-8"))
        limit = 75 if not out else 74
        if size + b > limit:
            out.append("".join(cur))
            cur, size = [ch], b
        else:
            cur.append(ch)
            size += b
    if cur:
        out.append("".join(cur))
    return ("\r\n ").join(out)


def utc_stamp(d: dt.datetime) -> str:
    return (d - TZ_OFFSET).strftime("%Y%m%dT%H%M%SZ")


def parse_dt(value: str) -> dt.datetime | None:
    """解析 20261116T190000Z / 20261116T190000 / 2026-11-16T19:00:00 / 2026-11-21 15:00。"""
    if not value:
        return None
    v = str(value).strip().replace(" ", "T")      # 库里是「2026-11-21 15:00」
    v = v.replace("-", "").replace(":", "")
    if "+" in v:                                   # 去掉 +0800 这类时区尾巴
        v = v.split("+")[0]
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%dT%H%M", "%Y%m%dT%H", "%Y%m%d"):
        try:
            d = dt.datetime.strptime(v, fmt)
            if fmt.endswith("Z"):
                d = d + TZ_OFFSET       # 转回本地时间
            return d
        except ValueError:
            continue
    return None


# ---------- 生成 ----------
def event_lines(ev: dict, now: dt.datetime, personal: bool) -> list[str]:
    start = parse_dt(ev.get("event_time_iso") or "")
    deadline = parse_dt(ev.get("deadline_iso") or "")
    all_day = start is None
    if start is None:
        start = deadline or now
        end = start + dt.timedelta(hours=2)
    else:
        end = start + dt.timedelta(hours=2)     # 没有结束时间时给 2 小时

    summary = esc(ev.get("name") or "未命名活动")
    if ev.get("category") and ev["category"] != "待确认":
        summary = esc(f"{ev.get('name')}（{ev.get('category')}）")

    desc = []
    if ev.get("deadline") and ev["deadline"] != "待确认":
        desc.append(f"报名截止：{ev['deadline']}")
    if ev.get("location") and ev["location"] != "待确认":
        desc.append(f"地点：{ev['location']}")
    if ev.get("signup") and ev["signup"] != "待确认":
        desc.append(f"报名方式：{ev['signup']}")
    if ev.get("audience") and ev["audience"] != "待确认":
        desc.append(f"面向人群：{ev['audience']}")
    desc.append("来源：" + "、".join(ev.get("source") or ["待确认"]))
    desc.append("来源可信度：" + ("已交叉验证" if ev.get("cross_verified") else "单来源 · 未交叉验证"))
    if personal:
        desc.append("（这是你点过「报名/收藏」的活动，已加入你的日程）")

    lines = [
        "BEGIN:VEVENT",
        f"UID:{ev.get('id', 'evt')}@campus-event-radar",
        f"DTSTAMP:{utc_stamp(now)}",
        (f"DTSTART;VALUE=DATE:{start:%Y%m%d}" if all_day
         else f"DTSTART:{utc_stamp(start)}"),
        (f"DTEND;VALUE=DATE:{end:%Y%m%d}" if all_day else f"DTEND:{utc_stamp(end)}"),
        f"SUMMARY:{summary}",
        f"DESCRIPTION:{esc(chr(10).join(desc))}",
    ]
    if ev.get("location") and ev["location"] != "待确认":
        lines.append(f"LOCATION:{esc(ev['location'])}")
    if ev.get("source_url"):
        lines.append(f"URL:{esc(ev['source_url'][0])}")
    lines.append("STATUS:CONFIRMED")

    # 闹钟：活动前 1 小时（有时间时）；截止前 1 天
    if not all_day:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:活动 1 小时后开始",
                  f"TRIGGER:-PT{int(ALARM_BEFORE_EVENT.total_seconds() // 60)}M", "END:VALARM"]
    if deadline and deadline > now:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:报名明天截止",
                  f"TRIGGER:-P{ALARM_BEFORE_DEADLINE.days}D", "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def build_calendar(events: list[dict], now: dt.datetime, personal: bool, cal_name: str) -> str:
    head = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{esc(cal_name)}",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]
    body: list[str] = []
    for ev in events:
        body += event_lines(ev, now, personal)
    lines = head + body + ["END:VCALENDAR"]
    return "\r\n".join(fold(ln) for ln in lines) + "\r\n"


# ---------- 我的日程：只保留本人报名/收藏 ----------
def personal_events(events: list[dict], user_id: str, feedback_log: Path) -> list[dict]:
    if not feedback_log.exists():
        return []
    keep = set()
    for line in feedback_log.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get("user_id") == user_id and row.get("action") in ("signup", "save"):
            keep.add(row.get("event_id"))
    return [e for e in events if e.get("id") in keep and e.get("status") != "cancelled"]


# ---------- 外部日历：解析 + 冲突 ----------
def parse_ics_events(text: str) -> list[dict]:
    out, cur = [], None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("BEGIN:VEVENT"):
            cur = {}
        elif line.startswith("END:VEVENT"):
            if cur is not None:
                out.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, _, val = line.partition(":")
            key = key.split(";")[0].upper()
            if key in ("DTSTART", "DTEND", "SUMMARY"):
                cur[key] = val
    for e in out:
        e["start"] = parse_dt(e.get("DTSTART", ""))
        e["end"] = parse_dt(e.get("DTEND", "")) or (
            e["start"] + dt.timedelta(hours=2) if e.get("start") else None)
    return [e for e in out if e.get("start")]


def find_conflicts(events: list[dict], busy: list[dict]) -> list[dict]:
    hits = []
    for ev in events:
        s = parse_dt(ev.get("event_time_iso") or "")
        if not s:
            continue
        e = s + dt.timedelta(hours=2)
        for b in busy:
            if b["start"] < e and s < b["end"]:
                hits.append({"event_id": ev.get("id"), "event": ev.get("name"),
                             "conflict_with": b.get("SUMMARY", "已有安排"),
                             "when": s.strftime("%Y-%m-%d %H:%M")})
    return hits


def main(argv: list[str] | None = None) -> int:
    for s_ in (sys.stdout, sys.stderr):
        if hasattr(s_, "reconfigure"):
            try:
                s_.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="活动库 → 日历（订阅源 / 我的日程 / 冲突检测）")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--out", default="data/feed.ics", help="输出的 .ics 路径")
    ap.add_argument("--user", default=None, help="只导出该用户报名/收藏的活动（我的日程）")
    ap.add_argument("--feedback", default="data/feedback.jsonl")
    ap.add_argument("--import", dest="import_path", default=None, help="外部日历 .ics（课表/校历）")
    ap.add_argument("--check-conflicts", action="store_true", help="与 --import 的日历查时间冲突")
    ap.add_argument("--now", default=None)
    args = ap.parse_args(argv)

    now = dt.datetime.fromisoformat(args.now) if args.now and "T" in args.now else (
        dt.datetime.combine(dt.date.fromisoformat(args.now), dt.time(9, 0))
        if args.now else dt.datetime.now())
    store = json.loads(Path(args.events).read_text(encoding="utf-8"))
    events = [e for e in store.get("events", []) if e.get("status") != "cancelled"]

    if args.import_path:
        busy = parse_ics_events(Path(args.import_path).read_text(encoding="utf-8"))
        if args.check_conflicts:
            hits = find_conflicts(events, busy)
            print(json.dumps({"imported": len(busy), "conflicts": hits,
                              "count": len(hits)}, ensure_ascii=False, indent=2))
            return 0

    personal = bool(args.user)
    if personal:
        events = personal_events(events, args.user, Path(args.feedback))
        cal_name = "我的活动日程（活动雷达）"
    else:
        events = [e for e in events if e.get("status", "active") == "active"]
        cal_name = "活动雷达 · 校园活动订阅"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_calendar(events, now, personal, cal_name), encoding="utf-8", newline="")
    print(f"== 已生成 {out}：{len(events)} 个日程"
          f"{'（仅本人报名/收藏）' if personal else '（全量订阅源）'} ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
