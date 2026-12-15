#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feedback.py：把一次「用户显式反馈」写入兴趣画像并留痕。

设计原则
  1. 只吃显式反馈（报名 / 收藏 / 忽略 / 退订），不做点击、停留等隐式埋点。
  2. 反馈只改「兴趣权重」，不改活动记录、不改用户显式声明的标签。
  3. 权重带 30 天半衰期衰减，clamp 到 [0, 10]，避免「一次报名终身推荐」。
  4. 只写入匿名 user_id 与标签权重，不写学号 / 姓名 / 手机号。

动作与分值
  signup          +3   我报名了
  save            +2   收藏 / 想关注
  ignore          -0.5 不感兴趣，别推这类
  unsubscribe_tag -5   退订这一类（同时写入 muted_tags）

用法
  python scripts/feedback.py --user anon-001 --event evt-xxx --action signup --now 2026-11-17
  python scripts/feedback.py --user anon-001 --tag 讲座 --action unsubscribe_tag --now 2026-11-17
  python scripts/feedback.py --user anon-001 --list
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

ACTIONS = {"signup": 3.0, "save": 2.0, "ignore": -0.5, "unsubscribe_tag": -5.0}
DECAY_HALF_LIFE_DAYS = 30
WEIGHT_MIN, WEIGHT_MAX = 0.0, 10.0
MAX_TAGS = 3



def _proj_path(p):
    """把相对路径解析到「项目根」，避免因 cwd 不同而读写到别处的 data/。"""
    q = Path(p)
    if q.is_absolute():
        return q
    return (Path(__file__).resolve().parents[1] / q)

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


def parse_date(value) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def event_tags(event: dict) -> list[str]:
    """活动标签 = tags ∪ {category}，去重后最多 3 个。"""
    out = []
    for t in (event.get("tags") or []) + [event.get("category")]:
        if t and t != "待确认" and t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def decay(interests: dict, days: int) -> dict:
    if days <= 0:
        return dict(interests)
    factor = 0.5 ** (days / DECAY_HALF_LIFE_DAYS)
    return {k: round(v * factor, 4) for k, v in interests.items()}


def clamp(value: float) -> float:
    return round(max(WEIGHT_MIN, min(WEIGHT_MAX, value)), 4)


def main(argv=None) -> int:
    force_utf8()
    ap = argparse.ArgumentParser(description="把用户显式反馈写入兴趣画像")
    ap.add_argument("--profiles", default="data/profiles.json")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--feedback-log", default="data/feedback.jsonl")
    ap.add_argument("--user", required=True)
    ap.add_argument("--event", default=None, help="活动 id（signup/save/ignore 必填）")
    ap.add_argument("--tag", default=None, help="标签名（unsubscribe_tag 必填）")
    ap.add_argument("--action", choices=sorted(ACTIONS), default=None)
    ap.add_argument("--now", default=None, help="覆盖当前日期 YYYY-MM-DD（测试用）")
    ap.add_argument("--list", action="store_true", help="查看该用户的画像与最近反馈")
    args = ap.parse_args(argv)
    for _k in ("events", "profiles", "table", "push_log", "feedback_log",
               "feedback", "archive_dir", "out", "plan"):
        if getattr(args, _k, None) and getattr(args, _k) not in ("-", ""):
            setattr(args, _k, str(_proj_path(getattr(args, _k))))

    profiles_path = Path(args.profiles)
    profiles = load_json(profiles_path, [])
    user = next((p for p in profiles if p.get("user_id") == args.user), None)
    if user is None:
        print("找不到用户：%s（可用：%s）" % (args.user, [p.get("user_id") for p in profiles]))
        return 2

    if args.list:
        interests = user.get("interests") or {}
        print("用户：%s（%s）" % (user.get("user_id"), user.get("nickname") or "未命名"))
        print("兴趣权重：", "、".join("%s=%.2f" % (k, v) for k, v in
                                   sorted(interests.items(), key=lambda x: -x[1])) or "（空）")
        print("屏蔽标签：", "、".join(user.get("muted_tags") or []) or "（无）")
        log_path = Path(args.feedback_log)
        rows = []
        if log_path.exists():
            for line in log_path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("user_id") == args.user:
                    rows.append(row)
        print("最近反馈：")
        for row in rows[-3:]:
            print("  %s %s %s %s" % (row.get("ts", "?"), row.get("action", "?"),
                                     row.get("event_id") or row.get("tag") or "?", row.get("tags") or []))
        if not rows:
            print("  （无）")
        return 0

    if not args.action:
        print("缺少 --action（可选：%s）" % "、".join(sorted(ACTIONS)))
        return 2

    today = dt.date.fromisoformat(args.now) if args.now else dt.datetime.now().date()
    delta = ACTIONS[args.action]
    interests = dict(user.get("interests") or {})
    muted = list(user.get("muted_tags") or [])
    tags: list[str] = []
    event = None

    if args.action == "unsubscribe_tag":
        if not args.tag:
            print("unsubscribe_tag 需要 --tag <标签名>")
            return 2
        tags = [args.tag]
    else:
        if not args.event:
            print("%s 需要 --event <活动 id>" % args.action)
            return 2
        events = load_json(Path(args.events), {"events": []}).get("events", [])
        event = next((e for e in events if e.get("id") == args.event), None)
        if event is None:
            print("找不到活动：%s" % args.event)
            print("可选活动：", [e.get("name") for e in events][:10])
            return 2
        tags = event_tags(event)
        if not tags:
            print("该活动没有可用标签，无法反馈（活动：%s）" % event.get("name"))
            return 2

    # ① 先衰减（距上次更新的天数）
    last = parse_date(user.get("updated_at"))
    days = max(0, (today - last).days) if last else 0
    interests = decay(interests, days)

    # ② 再按动作加分
    for t in tags:
        interests[t] = clamp(interests.get(t, 0.0) + delta)
    for t in list(interests):
        interests[t] = clamp(interests[t])

    # ③ 退订写进 muted_tags
    if args.action == "unsubscribe_tag":
        for t in tags:
            if t not in muted:
                muted.append(t)

    user["interests"] = interests
    user["muted_tags"] = muted
    user["updated_at"] = today.isoformat()
    save_json(profiles_path, profiles)

    row = {
        "user_id": args.user,
        "event_id": event.get("id") if event else None,
        "action": args.action,
        "tags": tags,
        "delta": delta,
        "ts": (dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S") if not args.now
               else today.isoformat() + "T00:00:00"),
    }
    log_path = Path(args.feedback_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print("已记录 %s：%s → %s（标签 %s）" % (
        args.action, args.user, row["event_id"] or "(标签)", "、".join(tags)))
    print("衰减：距上次更新 %d 天，系数 %.3f" % (days, 0.5 ** (days / DECAY_HALF_LIFE_DAYS)))
    print("画像更新：", "、".join("%s=%.2f" % (t, interests[t]) for t in tags))
    if args.action == "unsubscribe_tag":
        print("屏蔽标签：", "、".join(muted))
    print("已写入 %s 与 %s" % (profiles_path, log_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
