#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""corrections.py：接收「用户反馈某条信息有误」，并据此降低它的传播优先级。

硬约束（重要）
  1. **绝不修改活动的内容字段**（name / event_time / deadline / location / signup / organizer /
     audience / tags 一律不动）。用户给的值只记录在 corrections.jsonl，作为向主办方核实的依据。
  2. 一次反馈 → 该活动暂停自动推送（match.py 的 disputed 过滤）；
     同一活动被 ≥2 个不同 user_id 反馈 → status 标为 disputed（写入 events.json 的状态位，不是内容字段）。
  3. 同一用户对同一活动重复反馈只计 1 次（防刷）。
  4. disputed 的活动仍可被主动查询（match.py --include-disputed），只是不再自动打扰。

用法
  python scripts/corrections.py --event evt-xxx --user anon-001 --field deadline \\
      --claimed "11月22日 24:00" --note "学院通知说延期" --now 2026-11-17
  python scripts/corrections.py --event evt-xxx --list
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

DISPUTE_THRESHOLD = 2  # 不同用户数达到该值 → 标 disputed
CONTENT_FIELDS = ("name", "event_time", "deadline", "location", "signup", "organizer",
                  "audience", "tags", "category", "source")


def force_utf8():
    import sys
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def main(argv=None) -> int:
    force_utf8()
    ap = argparse.ArgumentParser(description="记录「信息有误」反馈，并暂停该活动的自动推送")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--corrections-log", default="data/corrections.jsonl")
    ap.add_argument("--event", required=True)
    ap.add_argument("--user", default=None)
    ap.add_argument("--field", default=None, help="哪个字段有误（deadline/location/时间 等）")
    ap.add_argument("--claimed", default=None, help="用户说的正确值（只记录，不写入活动）")
    ap.add_argument("--note", default=None)
    ap.add_argument("--now", default=None)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)

    log_path = Path(args.corrections_log)
    rows = read_log(log_path)
    mine = [r for r in rows if r.get("event_id") == args.event]

    if args.list:
        print("活动 %s 的纠错记录（%d 条）：" % (args.event, len(mine)))
        for r in mine:
            print("  %s %s 字段=%s 用户说的值=%s 备注=%s" % (
                r.get("ts", "?"), r.get("user_id", "?"), r.get("field", "-"),
                r.get("claimed", "-"), r.get("note", "-")))
        users = {r.get("user_id") for r in mine if r.get("user_id")}
        print("不同用户数：%d（≥%d 即标 disputed）" % (len(users), DISPUTE_THRESHOLD))
        if not mine:
            print("  （无）")
        return 0

    if not args.user:
        print("记录纠错需要 --user <user_id>")
        return 2

    events_path = Path(args.events)
    store = load_json(events_path, {"version": 1, "events": []})
    events = store.get("events", [])
    event = next((e for e in events if e.get("id") == args.event), None)
    if event is None:
        print("找不到活动：%s" % args.event)
        print("可选活动：", [e.get("name") for e in events][:10])
        return 2

    today = dt.date.fromisoformat(args.now) if args.now else dt.datetime.now().date()
    before = {f: event.get(f) for f in CONTENT_FIELDS}

    # 防刷：同一用户对同一活动已有记录则不重复写
    dup = [r for r in mine if r.get("user_id") == args.user]
    if dup:
        print("该用户已反馈过这条活动，不重复计数（防刷）。")
    else:
        row = {
            "event_id": args.event,
            "user_id": args.user,
            "field": args.field,
            "claimed": args.claimed,
            "note": args.note,
            "ts": (dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S") if not args.now
                   else today.isoformat() + "T00:00:00"),
        }
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows.append(row)
        mine.append(row)

    users = {r.get("user_id") for r in mine if r.get("user_id")}
    newly_disputed = False
    # 只写「元数据位」，不碰任何内容字段
    event["corrections_count"] = len(mine)
    event["corrections_users"] = sorted(users)
    event["corrections_last_at"] = today.isoformat()
    if len(users) >= DISPUTE_THRESHOLD and event.get("status") != "disputed":
        event["status"] = "disputed"
        event["disputed_at"] = today.isoformat()
        event["updated_at"] = today.isoformat()
        newly_disputed = True
    save_json(events_path, store)

    # 校验：内容字段一个字节都不许变
    after = {f: event.get(f) for f in CONTENT_FIELDS}
    assert before == after, "内部错误：纠错不得修改活动内容字段"

    print("已记录纠错：%s ← %s（字段 %s，用户说的值 %s）" % (
        event.get("name"), args.user, args.field or "-", args.claimed or "-"))
    print("该活动已暂停自动推送（下次 match 的 dropped 会写「用户反馈信息有误，待确认」）")
    print("不同用户数：%d / 阈值 %d%s" % (
        len(users), DISPUTE_THRESHOLD, " → 已标记 disputed" if event.get("status") == "disputed" else ""))
    if newly_disputed:
        print("状态变更：status=disputed（仅状态位，内容字段未改动）")
    print("内容字段校验：未修改 ✅（name/时间/地点/截止/报名方式/主办方 等）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
