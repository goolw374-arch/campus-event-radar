# -*- coding: utf-8 -*-
"""ics 测试：结构、闹钟、个人过滤、转义、折行、冲突检测"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ical as ic  # noqa: E402

TOTAL = 0
FAILS = []


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


NOW = dt.datetime(2026, 11, 16, 9, 0)

EV = {
    "id": "evt-1", "name": "校园 AI 创意大赛", "category": "比赛",
    "event_time_iso": "2026-11-20T19:00:00", "deadline_iso": "2026-11-18T18:00:00",
    "deadline": "11月18日 18:00", "location": "活动中心, 报告厅",
    "signup": "第二课堂系统; 扫码", "audience": "全校本科生",
    "source": ["公众号", "QQ群"], "cross_verified": True,
    "source_url": ["https://example.edu.cn/a"], "status": "active",
}

cal = ic.build_calendar([EV], NOW, personal=False, cal_name="测试")
lines = cal.split("\r\n")

check("I01", "生成合法 VCALENDAR（首尾标记成对）",
      [lines[0], "END:VCALENDAR" in cal, "VERSION:2.0" in cal], ["BEGIN:VCALENDAR", True, True])
check("I02", "VEVENT 含 UID / DTSTAMP / SUMMARY",
      ["UID:evt-1@campus-event-radar" in cal, "DTSTAMP:" in cal, "SUMMARY:" in cal], [True, True, True])
check("I03", "活动前 1 小时 + 截止前 1 天的两条闹钟",
      [cal.count("BEGIN:VALARM"), "TRIGGER:-PT60M" in cal, "TRIGGER:-P1D" in cal], [2, True, True])
check("I04", "逗号/分号被转义（RFC 5545）",
      ["活动中心\\, 报告厅" in cal, "第二课堂系统\\; 扫码" in cal], [True, True])
check("I05", "折行：每行 ≤75 字节，且存在续行（行首空格）",
      [max(len(b) for b in cal.encode("utf-8").split(b"\r\n")) <= 75,
       any(ln.startswith(" ") for ln in cal.split("\r\n"))], [True, True])

# 个人日程：只有 signup/save
with tempfile.TemporaryDirectory() as td:
    fb = Path(td) / "feedback.jsonl"
    fb.write_text("\n".join([
        json.dumps({"user_id": "u1", "event_id": "evt-1", "action": "signup"}),
        json.dumps({"user_id": "u1", "event_id": "evt-2", "action": "ignore"}),
        json.dumps({"user_id": "u2", "event_id": "evt-2", "action": "signup"}),
    ]), encoding="utf-8")
    ev2 = dict(EV, id="evt-2", name="不该出现的活动")
    picked = ic.personal_events([EV, ev2], "u1", fb)
    check("I06", "我的日程只含本人 signup/save（忽略 ignore 与他人的）",
          [e["id"] for e in picked], ["evt-1"])

    # 冲突检测：导入一份与活动重叠的课表
    busy = Path(td) / "timetable.ics"
    busy.write_text("\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "BEGIN:VEVENT", "SUMMARY:高等数学", "DTSTART:20261120T103000Z",
        "DTEND:20261120T123000Z", "END:VEVENT", "END:VCALENDAR",
    ]), encoding="utf-8")
    hits = ic.find_conflicts([EV], ic.parse_ics_events(busy.read_text(encoding="utf-8")))
    check("I07", "能识别与导入日历（课表）的时间冲突",
          [len(hits), hits[0]["conflict_with"] if hits else None], [1, "高等数学"])
    check("I08", "不冲突的日历不误报",
          ic.find_conflicts([EV], ic.parse_ics_events(
              "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:早课\r\n"
              "DTSTART:20261120T000000Z\r\nDTEND:20261120T010000Z\r\nEND:VEVENT\r\nEND:VCALENDAR")),
          [])

print()
print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)
