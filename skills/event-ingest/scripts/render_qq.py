#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把活动记录渲染成 QQ 可直接读的纯文本短格式。

为什么要单独一个脚本：QQ/微信消息不渲染 Markdown，`events.md` / `digests.md`
里的表格直接粘贴过去会变成一排 `|---|` 源码。这里输出一屏能读完的短行式，
并做三件兜底：字段超长截断、明文手机号再遮蔽、报名截止排序。

用法
  python skills/event-ingest/scripts/render_qq.py --events data/events.json
  python skills/event-ingest/scripts/render_qq.py --events data/events.json --user openid-xxx   # 输出里带匿名 user_id
  python skills/event-ingest/scripts/render_qq.py --events data/events.json --now 2026-11-12

设计同 module：纯标准库、无网络、无状态，可直接被通道适配层 import 复用。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

MISSING = "待确认"
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)\d{8}(?!\d)")
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
MAX_TOTAL = 200  # 单条消息目标 ≤200 字：一屏读完


def force_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover
                pass


def anonymize_user_id(openid: str) -> str:
    """QQ openid → 匿名 user_id。稳定（同一 openid 恒同一 id）、不可逆、不含明文。"""
    return "u-" + hashlib.sha256(openid.encode("utf-8")).hexdigest()[:12]


def scrub_phone(text: str) -> str:
    """兜底：即便上游漏了，这里也把 11 位手机号再遮蔽一遍（render 永远不吐明文手机号）。"""
    return PHONE_RE.sub(lambda m: m.group(1) + "********", text or "")


PENDING_CN = {"name": "活动名称", "category": "类型", "event_time": "时间", "location": "地点",
              "deadline": "报名截止", "audience": "面向人群", "signup": "报名方式",
              "organizer": "主办单位", "credits": "加分", "privacy": "隐私信息", "tags": "标签"}


def cn_pending(items) -> str:
    return "、".join(PENDING_CN.get(x, x) for x in (items or []))


def trunc(s, limit=24):
    t = scrub_phone(s or "")
    t = t or MISSING
    return t if len(t) <= limit else t[: limit - 1] + "…"


def iso_of(text: str | None) -> str | None:
    m = DATE_RE.search(text or "")
    return m.group(0) if m else None



def strip_markdown(text: str) -> str:
    """把 Markdown 转成 IM 能显示的纯文本：QQ/企微不渲染 `**粗体**`、`#标题`、反引号。

    实际踩过：Bot 直接回 Markdown，群里显示成「**报名截止**：…」，很难看。
    """
    if not text:
        return ""
    s = text.replace("***", "").replace("**", "")       # 粗体/斜体标记
    s = re.sub(r"(?m)^#{1,6}\s*", "", s)                # 标题井号
    s = re.sub(r"`{1,3}", "", s)                        # 行内代码/代码块
    s = re.sub(r"(?m)^\s*[-*+]\s+", "· ", s)           # 无序列表统一成「·」
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1（\2）", s)   # 链接 [文字](url)
    s = re.sub(r"(?m)^\s*\|?[\s:|-]{5,}\|?\s*$", "", s)               # 表格分隔行
    out = []
    for ln in s.splitlines():                                         # 表格行 → 「· 列1：列2」
        if ln.strip().startswith("|") and ln.count("|") >= 2:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            cells = [c for c in cells if c]
            if len(cells) >= 2:
                out.append("· " + "：".join(cells[:2]))
                continue
        out.append(ln)
    s = "\n".join(out)
    return s.strip()


def _dead_tail(event: dict, today: dt.date | None) -> str:
    d_iso = event.get("deadline_iso")
    if not (d_iso and today):
        return ""
    try:
        delta = (dt.date.fromisoformat(str(d_iso)[:10]) - today).days
    except Exception:
        return ""
    if delta == 0:
        return " · 今天截止"
    if delta == 1:
        return " · 明天截止"
    if delta > 1:
        return f" · 剩 {delta} 天"
    return " · 已过期"


def render_event(event: dict, today: dt.date | None = None, index: int | None = None,
                 compact: bool = True) -> str:
    """单个活动：最多 7 行，图标固定分工，缺字段写「待确认」不消失。"""
    name = trunc(event.get("name") or "（未命名）", 26 if compact else 34)
    lines = [f"{index}. {name}" if index else name]

    # ① 截止（⏰）
    deadline = event.get("deadline")
    if deadline and deadline not in ("待确认", None):
        lines.append("⏰ 截止 " + trunc(deadline, 16 if compact else 22) + _dead_tail(event, today))
    elif compact:
        lines.append("⏰ 截止 待确认")

    # ② 时间（🗓）+ 地点（📍）同一行
    row = []
    ev_time = event.get("event_time")
    if ev_time:
        row.append("🗓 " + trunc(ev_time, 18 if compact else 26))
    loc = event.get("location")
    if loc:
        row.append("📍 " + ("待确认" if loc == "待确认" else trunc(loc, 16 if compact else 22)))
    elif compact:
        row.append("📍 待确认")
    if row:
        lines.append(" ｜ ".join(row))

    # ③ 面向（🙋）+ 主办（🏛）同一行
    row = []
    who = event.get("audience")
    if who:
        row.append("🙋 " + ("待确认" if who == "待确认" else trunc(who, 14 if compact else 20)))
    org = event.get("organizer")
    if org:
        row.append("🏛 " + trunc(org, 12 if compact else 18))
    if row:
        lines.append(" ｜ ".join(row))

    # ④ 报名（📝）
    sign = event.get("signup")
    if sign and sign != "待确认":
        lines.append("📝 报名 " + trunc(sign, 24 if compact else 32))
    elif compact:
        lines.append("📝 报名 待确认")

    # ⑤ 来源与可信度（ℹ️）
    src = "、".join(event.get("source") or []) or "未标注"
    flag = "已交叉验证" if event.get("cross_verified") else "单来源"
    lines.append(f"ℹ️ {trunc(src, 12 if compact else 18)} · {flag}")

    # ⑥ 待确认清单（⚠️）
    pending = cn_pending(event.get("pending"))
    if pending:
        lines.append(f"⚠️ 待确认：{trunc(pending, 18 if compact else 30)}")

    extra = event.get("credits") or event.get("note")
    if extra and extra != "待确认":
        lines.append("· " + trunc(extra, 24 if compact else 34))
    return strip_markdown("\n".join(lines))


def render_events(events: list[dict], today: dt.date | None = None) -> str:
    ordered = sorted(
        events,
        key=lambda e: (not e.get("deadline_iso"), e.get("deadline_iso") or "9999-12-31", e.get("name") or ""),
    )
    if not ordered:
        return "（当前没有可展示的活动）"
    if len(ordered) == 1:
        return render_event(ordered[0], today, compact=False)
    parts = [render_event(e, today, index=i + 1, compact=False) for i, e in enumerate(ordered)]
    sep = "\n\n"
    return sep.join(parts)


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdout()
    ap = argparse.ArgumentParser(description="活动记录 → QQ 纯文本短格式")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--user", default=None, help="QQ openid，输出里附带其匿名 user_id")
    ap.add_argument("--now", default=None, help="覆盖今天（YYYY-MM-DD），测试用")
    ap.add_argument("--limit", type=int, default=None, help="只渲染最近 N 条（按报名截止）")
    args = ap.parse_args(argv)

    today = dt.date.fromisoformat(args.now) if args.now else dt.date.today()
    data = json.loads(Path(args.events).read_text(encoding="utf-8")) if Path(args.events).exists() else {"events": []}
    events = [e for e in data.get("events", []) if e.get("status", "active") != "cancelled"]
    if args.limit:
        events = sorted(events, key=lambda e: (not e.get("deadline_iso"), e.get("deadline_iso") or "9999-12-31"))[: args.limit]

    if args.user:
        print(f"👤 user_id：{anonymize_user_id(args.user)}")
    print(render_events(events, today))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())