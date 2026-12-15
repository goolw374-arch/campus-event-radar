#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-match: 按兴趣标签把活动库里的活动匹配给学生，生成可追溯的推送摘要。

原则
  1. 只推送 status=active 的活动；过期活动先标 expired，不再打扰。
  2. 排序按报名截止时间从近到远，「待确认」的排最后并标注。
  3. 推送只陈述已知条件（时间/地点/截止/报名方式/来源），不判断活动「值不值得去」。
  4. 默认行为永不改变；只有显式加 --rank rules 才走「召回 + 五因子精排」（scripts/rank.py），
     分数可复算（reasons 的 delta 之和 == score），剔除必带原因。

用法
  python skills/event-match/scripts/match.py --refresh-status
  python skills/event-match/scripts/match.py --tag 竞赛 --days 7
  python skills/event-match/scripts/match.py --out data/digests.md --plan data/push-plan.json
  python skills/event-match/scripts/match.py --rank rules --user anon-001   # 召回 + 五因子精排
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rank  # noqa: E402  # 同目录精排纯函数库（仅 --rank rules 时使用）

MISSING = "待确认"
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
FIELDS = ("活动名称", "类型", "时间", "地点", "报名截止", "面向人群", "报名方式", "来源", "备注")



def _proj_path(p):
    """把相对路径解析到「项目根」，避免因 cwd 不同而读写到别处的 data/。"""
    q = Path(p)
    if q.is_absolute():
        return q
    return (Path(__file__).resolve().parents[3] / q)

def force_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover
                pass


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def first_iso(*texts: str | None) -> str | None:
    for t in texts:
        if not t:
            continue
        m = DATE_RE.search(str(t))
        if m:
            try:
                return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            except ValueError:
                continue
    return None


def to_date(value: str | None) -> dt.date | None:
    """容忍 '2026-11-20' 和 '2026-11-20 19:00' 两种写法。"""
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def deadline_iso(event: dict) -> str | None:
    return event.get("deadline_iso") or first_iso(event.get("deadline"))


def event_end_iso(event: dict) -> str | None:
    return event.get("event_time_iso") or first_iso(event.get("event_time"))


def is_expired(event: dict, today: dt.date) -> bool:
    d = to_date(deadline_iso(event) or event_end_iso(event))
    if not d:
        return False
    return d < today


def lifecycle_of(event: dict, today: dt.date) -> str | None:
    """活动生命周期：区分「报名截止了但活动还没办」和「活动已经办完了」。

    - ended：活动时间已过（确实结束了）
    - closed：报名截止已过，但活动时间未到/未填（报名关了，活动可能还没办）
    - None：仍可报名
    两者都不再推送；区别在于「这条还有没有被补录/纠错的价值」和归档时机。
    """
    end = to_date(event_end_iso(event))
    dl = to_date(deadline_iso(event))
    if end is not None and end < today:
        return "ended"
    if dl is not None and dl < today:
        return "closed"
    return None


def refresh_status(events: list[dict], today: dt.date) -> list[str]:
    flipped = []
    for ev in events:
        if ev.get("status") == "active":
            lc = lifecycle_of(ev, today)
            if lc:
                ev["status"] = "expired"
                ev["lifecycle"] = lc
                ev["lifecycle_at"] = today.isoformat()
                ev["updated_at"] = today.isoformat()
                flipped.append(ev.get("id", "?"))
    return flipped


def archive_expired(events: list[dict], today: dt.date, days: int, archive_dir: Path) -> dict:
    """把「过期超过 N 天」的活动移出主库，按月份归档到 data/archive/events-YYYY-MM.json。

    为什么归档而不是删除：历史要可查（学生问"去年那个比赛"），主库要保持小（匹配/查询不被历史淹没）。
    归档文件按自然月分片，便于回滚与人工核查。
    """
    keep, moved = [], []
    for ev in events:
        ref = to_date(event_end_iso(ev)) or to_date(deadline_iso(ev))
        if ev.get("status") == "expired" and ref is not None and (today - ref).days >= days:
            moved.append(ev)
        else:
            keep.append(ev)
    if not moved:
        return {"moved": 0, "file": None, "ids": []}

    archive_dir.mkdir(parents=True, exist_ok=True)
    by_month: dict[str, list[dict]] = {}
    for ev in moved:
        ref = to_date(event_end_iso(ev)) or to_date(deadline_iso(ev)) or today
        by_month.setdefault(ref.strftime("%Y-%m"), []).append(ev)

    files = []
    for month, items in by_month.items():
        path = archive_dir / ("events-%s.json" % month)
        store = {"version": 1, "archived_at": today.isoformat(), "events": []}
        if path.exists():
            try:
                store = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        have = {e.get("id") for e in store.get("events", [])}
        store.setdefault("events", []).extend(e for e in items if e.get("id") not in have)
        store["archived_at"] = today.isoformat()
        path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files.append(str(path))
    events[:] = keep
    return {"moved": len(moved), "file": files[0] if files else None,
            "files": files, "ids": [e.get("id") for e in moved]}


def load_archived(archive_dir: Path) -> list[dict]:
    """读全部归档分片（用于 --history 查询）。"""
    out: list[dict] = []
    if not archive_dir.exists():
        return out
    for path in sorted(archive_dir.glob("events-*.json")):
        try:
            store = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.extend(store.get("events") or [])
    return out



def event_keys(event: dict) -> set[str]:
    keys = set(event.get("tags") or [])
    cat = event.get("category")
    if cat and cat != MISSING:
        keys.add(cat)
    return keys


def match_reasons(profile: dict, event: dict) -> list[str] | None:
    """返回命中的标签；None 表示不匹配。'全部'/'all' 为通配。"""
    wanted = {t.strip() for t in (profile.get("tags") or []) if t and t.strip()}
    if not wanted:
        return []
    if wanted & {"全部", "all", "ALL"}:
        return ["全部"]
    hit = sorted(wanted & event_keys(event))
    return hit or None


def sort_key(event: dict):
    d = (deadline_iso(event) or "")[:10]
    return (not d, d or "9999-12-31", event.get("name") or "")


def days_left(event: dict, today: dt.date) -> int | None:
    d = to_date(deadline_iso(event))
    if not d:
        return None
    return (d - today).days


def render_event_block(event: dict, today: dt.date) -> str:
    note_bits = []
    if event.get("credits") and event["credits"] != MISSING:
        note_bits.append(event["credits"])
    left = days_left(event, today)
    if left is not None:
        note_bits.append("今天截止" if left == 0 else f"距截止 {left} 天" if left > 0 else "已过期")
    if event.get("pending"):
        _CN = {"name":"活动名称","event_time":"活动时间","location":"地点","organizer":"主办方","deadline":"报名截止","signup":"报名方式","audience":"面向人群","credits":"学分/奖励","privacy":"隐私字段","source_url":"来源链接"}
        note_bits.append("待确认：" + "、".join(_CN.get(x, x) for x in event["pending"]))
    lines = [
        f"- {event['name']}（{event.get('category', MISSING)}）",
        f"  · 时间：{event.get('event_time', MISSING)}",
        f"  · 地点：{event.get('location', MISSING)}",
        f"  · 报名截止：{event.get('deadline', MISSING)}",
        f"  · 面向人群：{event.get('audience', MISSING)}",
        f"  · 报名方式：{event.get('signup', MISSING)}",
        f"  · 来源：{'、'.join(event.get('source') or [MISSING])}",
        ("  · 来源可信度：单来源 · 未经交叉验证"
         if not event.get("cross_verified") else
         f"  · 来源可信度：{event.get('source_count') or len(event.get('source') or [])} 个来源 · 已交叉验证"),
        f"  · 备注：{'；'.join(note_bits) if note_bits else '—'}",
    ]
    return "\n".join(lines)


def render_digest(name: str, tags: list[str], events: list[dict], today: dt.date) -> str:
    head = f"# {name} 的活动推送（{today.isoformat()}）\n\n> 兴趣标签：{'、'.join(tags) or '未设置'}｜共 {len(events)} 条，按报名截止从近到远\n"
    if not events:
        return head + "\n_本期没有匹配到新活动。_\n"
    return head + "\n" + "\n".join(render_event_block(e, today) for e in events) + "\n"


def to_candidate(event: dict) -> dict:
    """把活动记录裁成精排输入（rank.py 只依赖这些字段）。"""
    return {
        "event_id": event.get("id"),
        "name": event.get("name") or MISSING,
        "tags": event.get("tags") or [],
        "category": event.get("category"),
        "deadline_iso": deadline_iso(event),
        "event_time_iso": event_end_iso(event),
        "source": event.get("source") or [],
        "created_at": event.get("created_at"),
        "audience": event.get("audience"),
        "disputed": (event.get("status") == "disputed"
                     or int(event.get("corrections_count") or 0) > 0),
    }


def record_pushes(path: Path, pushes: list[dict], today: dt.date, now_iso: str) -> int:
    """把本次实际推送写入 push-log.json（供疲劳因子读取）。

    幂等：同一 (user_id, event_id, 日期) 不重复写入。
    格式：{"version": 1, "sent": [{"user_id","event_id","sent_at"}]}
    """
    data = load_json(path, {"version": 1, "sent": []})
    sent = data.setdefault("sent", [])
    have = {(x.get("user_id"), x.get("event_id"), x.get("date") or str(x.get("sent_at") or "")[:10])
            for x in sent}
    added = 0
    for p in pushes:
        uid = p.get("user_id")
        for eid in p.get("event_ids") or []:
            key = (uid, eid, today.isoformat())
            if key in have:
                continue
            sent.append({"user_id": uid, "event_id": eid, "date": today.isoformat(), "sent_at": now_iso})
            have.add(key)
            added += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return added


def load_pushed(path: Path, user_id) -> set:
    """读 push-log.json（{"sent":[{"user_id","event_id","sent_at"}]}），
    取该用户已推送过的 event_id 集合；文件缺失视为空（疲劳因子不起作用）。"""
    if user_id is None:
        return set()
    data = load_json(path, {"sent": []})
    sent = data.get("sent") or []
    return {x.get("event_id") for x in sent if x.get("user_id") == user_id and x.get("event_id")}


def reasons_line(reasons: list[dict]) -> str:
    return "；".join(f"{r['factor']} {r['delta']:+.2f}（{r['note']}）" for r in reasons)


def render_digest_ranked(name: str, tags: list[str], res: dict, picked: list[dict],
                         names: dict, today: dt.date) -> str:
    """--rank rules 摘要：按得分从高到低，每条带 reasons，剔除条目带原因。"""
    ranked, dropped = res["ranked"], res["dropped"]
    head = (
        f"# {name} 的活动推送（{today.isoformat()}）\n\n"
        f"> 兴趣标签：{'、'.join(tags) or '未设置'}｜--rank rules 精排：入选 {len(ranked)} 条、"
        f"召回剔除 {len(dropped)} 条，按匹配得分从高到低\n"
    )
    if not ranked and not dropped:
        return head + "\n_本期没有匹配到新活动。_\n"
    by_id = {r["event_id"]: r for r in ranked}
    blocks = []
    for e in picked:
        r = by_id.get(e.get("id"))
        if not r:
            continue
        head_line = f"- {e['name']}（{e.get('category', MISSING)}）"
        block = render_event_block(e, today).replace(head_line, f"{head_line}｜得分 {r['score']:.2f}", 1)
        block += f"\n  · 排序理由：{reasons_line(r['reasons'])}"
        blocks.append(block)
    out = head + "\n" + "\n".join(blocks)
    if dropped:
        out += "\n\n### 召回剔除（这条为什么没推）\n" + "\n".join(
            f"- {names.get(d['event_id'], d['event_id'])}：{d['reason']}" for d in dropped
        )
    return out + "\n"


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdout()
    ap = argparse.ArgumentParser(description="活动 × 兴趣标签 → 推送摘要")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--profiles", default="data/profiles.json")
    ap.add_argument("--user", default=None,
                    help="只算某个 user_id（默认取 profiles 里的 is_operator，没有则取第一个）")
    ap.add_argument("--all-users", action="store_true",
                    help="对全部画像各出一份清单（群广播演示用；一个 Bot 服务多人才需要）")
    ap.add_argument("--tag", action="append", default=None, help="临时按标签过滤（可重复），不走 profile")
    ap.add_argument("--days", type=int, default=None, help="只保留 N 天内截止的活动（含今天）")
    ap.add_argument("--now", default=None, help="覆盖当前日期（测试用），YYYY-MM-DD")
    ap.add_argument("--refresh-status", action="store_true", help="把过期活动标 expired 并写回活动库")
    ap.add_argument("--rank", choices=["rules"], default=None,
                    help="排序模式：rules = 召回（过期/屏蔽标签/窗口剔除）+ 五因子精排；不加则维持默认 deadline 升序")
    ap.add_argument("--push-log", default="data/push-log.json",
                    help="推送历史文件（疲劳因子读取）；缺文件视为空，格式见 references/ranking-rules.md")
    ap.add_argument("--record-push", action="store_true",
                    help="把本次推送写入 --push-log（幂等；供疲劳因子使用）")
    ap.add_argument("--limits", action="store_true",
                    help="启用频控（--rank rules 时生效）：每人每天最多 --daily-limit 条、同类型最多 --category-limit 条")
    ap.add_argument("--daily-limit", type=int, default=3, help="每人每天推送上限，默认 3")
    ap.add_argument("--category-limit", type=int, default=2, help="同类型每天推送上限，默认 2")
    ap.add_argument("--include-disputed", action="store_true",
                    help="查询时包含 status=disputed 的活动（默认排除）")
    ap.add_argument("--history", action="store_true",
                    help="历史查询：额外包含已过期与已归档的活动（仅供查过去，不参与推送）")
    ap.add_argument("--archive", action="store_true",
                    help="把过期超过 --archive-days 天的活动归档到 --archive-dir（按月份分片）")
    ap.add_argument("--archive-days", type=int, default=30,
                    help="过期多少天后归档，默认 30")
    ap.add_argument("--archive-dir", default="data/archive", help="归档目录")
    ap.add_argument("--out", default=None, help="把摘要写成 Markdown；多个用户用分隔线串起来")
    ap.add_argument("--plan", default=None, help="输出机器可发的推送计划 JSON")
    args = ap.parse_args(argv)
    for _k in ("events", "profiles", "table", "push_log", "feedback_log",
               "feedback", "archive_dir", "out", "plan"):
        if getattr(args, _k, None) and getattr(args, _k) not in ("-", ""):
            setattr(args, _k, str(_proj_path(getattr(args, _k))))

    today = dt.date.fromisoformat(args.now) if args.now else dt.datetime.now().date()
    store = load_json(Path(args.events), {"version": 1, "events": []})
    events = store.get("events", [])

    flipped = []
    if args.refresh_status:
        flipped = refresh_status(events, today)
        store["updated_at"] = today.isoformat()
        Path(args.events).write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 归档：把过期很久的活动移出主库，按月份存到 data/archive/（历史仍可查）
    archived = {"moved": 0, "file": None, "files": [], "ids": []}
    if args.archive:
        archived = archive_expired(events, today, args.archive_days, Path(args.archive_dir))
        if archived["moved"]:
            store["events"] = events
            store["updated_at"] = today.isoformat()
            Path(args.events).write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")

    statuses = {"active"} if not args.include_disputed else {"active", "disputed"}
    if args.history:
        statuses |= {"expired"}          # 历史查询：已过期/已归档也一并可查
    active = [e for e in events if e.get("status", "active") in statuses]
    if args.history:
        active = active + load_archived(Path(args.archive_dir))
    ranked_mode = args.rank == "rules"
    window_days = args.days if args.days is not None else rank.DEFAULT_WINDOW_DAYS
    if args.days is not None and not ranked_mode:
        # 默认路径保持原样；--rank rules 时的窗口剔除交给 rank.py（dropped 里带原因）
        active = [e for e in active if (days_left(e, today) is None) or (0 <= days_left(e, today) <= args.days)]

    profiles = load_json(Path(args.profiles), [])
    if args.user:
        profiles = [p for p in profiles if p.get("user_id") == args.user]
    elif not getattr(args, "all_users", False):
        # 单画像约定：一个 Bot 只服务一个主人（平台里说话的那个人）
        operator = next((p for p in profiles if p.get("is_operator")), None)
        profiles = [operator] if operator else profiles[:1]

    events_by_id = {e.get("id"): e for e in events if e.get("id")}
    if args.history:                       # 历史查询时，归档记录也要能渲染出来
        events_by_id.update({e.get("id"): e for e in active if e.get("id") not in events_by_id})

    def rank_config(profile: dict) -> dict:
        cfg = {
            "now": today.isoformat(),
            "window_days": window_days,
            "pushed_event_ids": sorted(load_pushed(Path(args.push_log), profile.get("user_id"))),
        }
        if args.limits:
            cfg.update({"apply_limits": True, "daily_limit": args.daily_limit,
                        "category_limit": args.category_limit})
        return cfg

    pushes, digests = [], []
    if args.tag:
        wanted = [e for e in active if set(args.tag) & event_keys(e)]
        if ranked_mode:
            prof = {"user_id": None, "tags": list(args.tag)}
            res = rank.rank_events([to_candidate(e) for e in wanted], prof, rank_config(prof))
            picked = [events_by_id[r["event_id"]] for r in res["ranked"] if r["event_id"] in events_by_id]
            names = {e.get("id"): e.get("name") or e.get("id") for e in wanted}
            digests.append(render_digest_ranked(f"标签 {'/'.join(args.tag)}", args.tag, res, picked, names, today))
            pushes.append({
                "user_id": None,
                "tags": args.tag,
                "event_ids": [e["id"] for e in picked],
                "matched_by": {e["id"]: match_reasons(prof, e) for e in picked},
                "rank": res["ranked"],
                "dropped": res["dropped"],
                "rank_meta": res["meta"],
            })
        else:
            picked = sorted(wanted, key=sort_key)
            digests.append(render_digest(f"标签 {'/'.join(args.tag)}", args.tag, picked, today))
            pushes.append({"user_id": None, "tags": args.tag, "event_ids": [e["id"] for e in picked]})
    else:
        for p in profiles:
            matched = [e for e in active if match_reasons(p, e)]
            if ranked_mode:
                res = rank.rank_events([to_candidate(e) for e in matched], p, rank_config(p))
                picked = [events_by_id[r["event_id"]] for r in res["ranked"] if r["event_id"] in events_by_id]
                names = {e.get("id"): e.get("name") or e.get("id") for e in matched}
                digests.append(render_digest_ranked(
                    p.get("nickname") or p.get("user_id", "用户"), p.get("tags") or [], res, picked, names, today))
                pushes.append({
                    "user_id": p.get("user_id"),
                    "channel": p.get("channel", MISSING),
                    "tags": p.get("tags") or [],
                    "event_ids": [e["id"] for e in picked],
                    "matched_by": {e["id"]: match_reasons(p, e) for e in picked},
                    "rank": res["ranked"],
                    "dropped": res["dropped"],
                    "rank_meta": res["meta"],
                })
            else:
                picked = sorted(matched, key=sort_key)
                reasons = {e["id"]: match_reasons(p, e) for e in picked}
                digests.append(render_digest(p.get("nickname") or p.get("user_id", "用户"), p.get("tags") or [], picked, today))
                pushes.append({
                    "user_id": p.get("user_id"),
                    "channel": p.get("channel", MISSING),
                    "tags": p.get("tags") or [],
                    "event_ids": [e["id"] for e in picked],
                    "matched_by": reasons,
                })

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text("\n\n---\n\n".join(digests), encoding="utf-8")
    if args.plan:
        Path(args.plan).parent.mkdir(parents=True, exist_ok=True)
        Path(args.plan).write_text(
            json.dumps({"generated_at": today.isoformat(), "history_mode": args.history, "pushes": pushes}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    recorded = 0
    if args.record_push and pushes:
        recorded = record_pushes(Path(args.push_log), pushes, today,
                                 dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))

    print(json.dumps({
        "ok": True,
        "date": today.isoformat(),
        "rank": args.rank,
        "status_flipped_to_expired": flipped,
        "archived": archived,
        "history_mode": args.history,
        "active_events": len(active),
        "push_log_recorded": recorded,
        "limits": args.limits,
        "profiles_considered": len(profiles) if not args.tag else 1,
        "pushes": [
            {"user_id": x.get("user_id"), "count": len(x["event_ids"]),
             **({"dropped": len(x["dropped"])} if "dropped" in x else {})}
            for x in pushes
        ],
        "digests": digests,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
