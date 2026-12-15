#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主动递送·广播文案生成（纯逻辑，无网络）。

读 data/events.json，把 active 活动按报名截止分桶，生成适合直接发到 QQ 群 / 企微群
的纯文本广播。**只生成文案，不发送**——发送交给 send_channel.py 或外层调度。
（三阶段里这是“脑”；“手”按通道切换。）

用法
  python scripts/broadcast.py --now 2026-11-15
  python scripts/broadcast.py --now 2026-11-15 --window 3      # 只提醒 3 天内截止
  python scripts/broadcast.py --now 2026-11-15 --json          # 机器可读，供 send_channel 消费
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_INGEST = ROOT / "skills" / "event-ingest" / "scripts"
if str(_INGEST) not in sys.path:
    sys.path.insert(0, str(_INGEST))
from render_qq import MISSING, scrub_phone, trunc  # noqa: E402


def isodate(text: str | None) -> dt.date | None:
    if not text:
        return None
    for probe in (text, text[:10]):
        try:
            return dt.date.fromisoformat(probe)
        except ValueError:
            pass
    return None


def days_left(event: dict, today: dt.date) -> int | None:
    d = isodate(event.get("deadline_iso") or event.get("deadline"))
    return (d - today).days if d else None


CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"
SEP = "━" * 16
WEEK_CN = "一二三四五六日"
MAX_BYTES = 1900          # 企微 text 上限 2048 字节，留出余量
URGENT_ICON = {0: "🚨", 1: "⏰"}          # 今天 / 明天
SOURCE_ICON = {
    "公众号": "📢", "QQ群": "💬", "QQ 群": "💬", "qq群": "💬",
    "主办方提交": "🏫", "学校官网": "🏫", "公开网页": "🌐",
    "口述": "👤", "用户口述": "👤", "学生转发": "👤",
}
PENDING_CN = {
    "name": "活动名称", "category": "类型", "event_time": "时间", "location": "地点",
    "deadline": "报名截止", "audience": "面向人群", "signup": "报名方式",
    "organizer": "主办方", "credits": "加分", "privacy": "隐私信息", "tags": "标签",
}


def _cut(value, limit: int) -> str:
    """推送里每个字段只留一行，超长截断并加省略号。"""
    v = scrub_phone(str(value or "")).strip()
    if not v or v == MISSING:
        return ""
    v = re.sub(r"\s+", " ", v)
    return (v[:limit] + "…") if len(v) > limit else v


def _relative(day: int | None) -> str:
    if day is None:
        return ""
    if day == 0:
        return "（今天）"
    if day == 1:
        return "（明天）"
    if day > 1:
        return f"（还剩 {day} 天）"
    return "（已过期）"


def day_of(value) -> dt.date | None:
    """把 created_at（可能是 ISO 字符串）解析成日期，失败返回 None。"""
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def bullet(event: dict, idx: int | None = None, today: dt.date | None = None,
           show_new: bool = True) -> str:
    """一条活动 → 多行版式（序号+名称 / 截止 / 时间 / 地点 / 报名 / 主办 / 待确认）。

    设计：手机上每行都短、字段各占一行，纵向扫读比一行长串更快。
    """
    name = _cut(event.get("name") or MISSING, 30)
    mark = CIRCLED[idx] if isinstance(idx, int) and idx < len(CIRCLED) else "·"
    cat = event.get("category")
    cat_s = f" · {cat}" if cat and cat != MISSING else ""
    left = days_left(event, today) if today else None
    raw_dl = event.get("deadline") or event.get("deadline_iso")
    dl = _cut(raw_dl, 20) if raw_dl else "待确认"

    urgent = URGENT_ICON.get(left, "")
    head = f"{mark} {urgent} {name}".replace("  ", " ")
    # 新入库（3 天内）给一个 🆕，便于"这周新增了什么"一眼看到
    created = day_of(event.get("created_at"))
    if show_new and created and today and 0 <= (today - created).days <= 3:
        head += " 🆕"
    lines = [head, f"   ⏳ 截止 {dl}{_relative(left)}{cat_s}"]
    for label, icon, key, limit in (
        ("时间", "🕘", "event_time", 24),
        ("地点", "📍", "location", 22),
        ("报名", "📝", "signup", 26),
        ("主办", "🏛", "organizer", 18),
    ):
        v = _cut(event.get(key), limit)
        if v:
            lines.append(f"   {icon} {label} {v}")
    sources = [s for s in (event.get("source") or []) if s]
    if sources:
        icons = "".join(SOURCE_ICON.get(str(s), "📮") for s in sources[:3])
        lines.append(f"   {icons} 来源 {'、'.join(str(s) for s in sources[:3])}")
    pending = [PENDING_CN.get(p, p) for p in (event.get("pending") or []) if p]
    if pending:
        badge = "❗" if len(pending) >= 3 else "⚠️"
        tail = "" if len(pending) <= 3 else " 等"
        lines.append(f"   {badge} 待确认 {len(pending)} 项：{'、'.join(pending[:3])}{tail}")
    return "\n".join(lines)


def bucket(events: list[dict], today: dt.date, window: int) -> dict:
    today_bucket, tomorrow_bucket, soon_bucket, no_ddl_bucket = [], [], [], []
    tomorrow = today + dt.timedelta(days=1)
    for e in events:
        if e.get("status") == "cancelled":
            continue
        d = days_left(e, today)
        if d is None:
            no_ddl_bucket.append(e)
        elif d < 0:
            continue  # 已过期不在广播里出现（由 event-match 下架）
        elif d == 0:
            today_bucket.append(e)
        elif d == 1:
            tomorrow_bucket.append(e)
        elif 1 < d <= window:
            soon_bucket.append(e)
    for b in (today_bucket, tomorrow_bucket, soon_bucket, no_ddl_bucket):
        b.sort(key=lambda e: (e.get("deadline_iso") or "9999-12-31", e.get("name") or ""))
    return {
        "today": today_bucket,
        "tomorrow": tomorrow_bucket,
        "soon": soon_bucket,
        "no_deadline": no_ddl_bucket,
    }


def _assemble(buckets: dict, today: dt.date, skip_no_deadline: bool = False) -> str:
    total = sum(len(buckets[k]) for k in ("today", "tomorrow", "soon", "no_deadline"))
    week = WEEK_CN[today.weekday()]
    lines = [
        SEP,
        "🔔 活动雷达 · 截止提醒",
        f"{today.isoformat()}（周{week}） · 共 {total} 条",
        SEP,
    ]
    heads = [
        ("today", "🔥🔥 今天截止 · 别拖了"),
        ("tomorrow", "⏰ 明天截止"),
        ("soon", "📌 近期截止"),
        ("no_deadline", "❓ 截止待确认 · 记得问主办方"),
    ]
    for key, head in heads:
        if key == "no_deadline" and skip_no_deadline:
            continue
        items = buckets[key]
        if not items:
            continue
        lines.append("")
        lines.append(f"{head}（{len(items)} 条）")
        new_cnt = sum(1 for e in items
                      if (d := day_of(e.get("created_at"))) and 0 <= (today - d).days <= 3)
        show_new = 0 < new_cnt <= max(1, len(items) // 3)
        for i, e in enumerate(items):
            lines.append(bullet(e, i, today, show_new=show_new))
    if skip_no_deadline and buckets["no_deadline"]:
        lines.append("")
        lines.append(f"（另有 {len(buckets['no_deadline'])} 条截止日期待确认，回复「更多」查看）")
    if total == 0:
        lines += ["", "（今天没有要截止的活动）"]
    lines += [
        "",
        SEP,
        "💡 只陈述原文信息，不判断活动值不值得参加",
        "👉 回复「只推竞赛」看更准的清单 · 🔕 回复「别推讲座」退订该类",
        SEP,
    ]
    return "\n".join(lines)


def render(buckets: dict, today: dt.date) -> str:
    """渲染推送文案。超长（>MAX_BYTES）时先折叠「截止待确认」桶，保证一条消息发得出去。"""
    text = _assemble(buckets, today)
    if len(text.encode("utf-8")) <= MAX_BYTES:
        return text
    shrunk = _assemble(buckets, today, skip_no_deadline=True)
    return shrunk if len(shrunk.encode("utf-8")) <= MAX_BYTES else shrunk[:600] + "\n…（内容过长已截断）"



def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="生成主动递送广播文案")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--now", default=None, help="覆盖今天 YYYY-MM-DD")
    ap.add_argument("--window", type=int, default=3, help="近期截止窗口天数")
    ap.add_argument("--active-only", action="store_true", default=True, help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON 而非文案")
    args = ap.parse_args(argv)

    today = dt.date.fromisoformat(args.now) if args.now else dt.date.today()
    data = json.loads(Path(args.events).read_text(encoding="utf-8")) if Path(args.events).exists() else {"events": []}
    events = [e for e in data.get("events", []) if e.get("status", "active") != "cancelled"]
    buckets = bucket(events, today, args.window)

    if args.json:
        out = {
            "now": today.isoformat(),
            "window": args.window,
            "counts": {k: len(v) for k, v in buckets.items()},
            "events": {k: [e.get("id") for e in v] for k, v in buckets.items()},
            "text": render(buckets, today),
        }
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(render(buckets, today))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())