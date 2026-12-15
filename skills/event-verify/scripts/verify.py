#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-verify｜活动记录可信度核验：证据强度评分（不是真伪判定）。

  python scripts/verify.py --events path/to/events.json --name "第十二届校园程序设计竞赛"
  python scripts/verify.py --events path/to/events.json --all
  python scripts/verify.py --record tests/fixtures/record_demo_marker.json
  python scripts/verify.py --record <record.json> --now 2026-11-16

红线（全文见 references/credibility-rules.md）：
  1. 只读：不修改任何字段值、不删除记录、不写任何文件；
  2. 只输出证据强度（0–100 + 等级 + 逐项理由），不判断信息真伪；
  3. 分数低不构成拒绝展示、隐藏或改写记录的理由；
  4. 零第三方依赖、无网络、无登录、无发送接口；
  5. 不 import 另两个 Skill 的脚本，三个 Skill 保持解耦，单独解压即可运行。

权重口径：基础分 40，按 8 项特征加减，总分截断到 0–100；
分档：≥80 高 / 60–79 中 / 40–59 低 / <40 存疑。权重是启发式、可调、不用于裁决。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

BASE_SCORE = 40
SCORE_MIN, SCORE_MAX = 0, 100

# 来源类型 → 加分（启发式固定映射表；对不上的一律按默认 +8，空来源不计分）
SOURCE_TYPE_SCORES: tuple[tuple[str, int], ...] = (
    ("主办方提交", 25),
    ("公众号", 15),
    ("QQ群", 8),
    ("转发", 8),
    ("口述", 5),
)
DEFAULT_SOURCE_SCORE = 8

EXTRA_SOURCE_STEP = 10   # 来源数量：(来源数 − 1) × 10
EXTRA_SOURCE_CAP = 20
LINK_BONUS = 10          # 有以 http 开头的 source_url
MISSING_PER_ITEM = 6     # 缺失字段：每个 pending 项
MISSING_CAP = 24
CONFLICT_PER_ITEM = 10   # 冲突：每条
CONFLICT_CAP = 20
DEMO_PENALTY = 30        # 演示/占位标记
INFER_PENALTY = 5        # 推断字段
STALE_PENALTY = 15       # 时间不自洽

DEMO_WORDS: tuple[str, ...] = ("DEMO", "示例", "测试")
INFER_MARK = "推断自正文"
MISSING_VALUE = "待确认"
# ingest 的合并规则：真冲突时字段保留先入库值、字段名挂进 pending。
# 因此「标量字段已填值、但仍挂在 pending」就是冲突痕迹，归冲突计分，不算缺失。
SCALAR_FIELDS: tuple[str, ...] = (
    "category", "event_time", "location", "deadline", "audience", "signup", "organizer", "credits",
)
NOTE = "这是证据强度评分，不是真伪判定；分数低不代表信息是假的，只代表证据不足。"


def force_utf8_stdout() -> None:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


def source_type_score(source: str) -> int:
    """来源类型加分：包含映射关键词取最高档；对不上按默认；空来源不计分。"""
    s = (source or "").strip()
    if not s:
        return 0
    best = 0
    for key, pts in SOURCE_TYPE_SCORES:
        if key in s:
            best = max(best, pts)
    return best or DEFAULT_SOURCE_SCORE


def level_of(score: int) -> str:
    if score >= 80:
        return "高"
    if score >= 60:
        return "中"
    if score >= 40:
        return "低"
    return "存疑"


def _filled(value) -> bool:
    return isinstance(value, str) and value.strip() != "" and value.strip() != MISSING_VALUE


def _contains_any(haystack: str, words: tuple[str, ...]) -> bool:
    hay = (haystack or "").lower()
    return any(w.lower() in hay for w in words)


def conflict_entries(record: dict) -> list:
    """冲突信息：显式 conflicts 列表优先；否则从 pending 推断冲突痕迹。"""
    explicit = record.get("conflicts")
    if isinstance(explicit, list):
        return list(explicit)
    marks = []
    for p in record.get("pending") or []:
        if isinstance(p, str) and p in SCALAR_FIELDS and _filled(record.get(p)):
            marks.append(p)
    return marks


def missing_items(record: dict) -> list[str]:
    """缺失字段：pending 里去掉冲突痕迹（字段已填值却仍挂起的项）后的条目。"""
    out = []
    for p in record.get("pending") or []:
        if isinstance(p, str) and p in SCALAR_FIELDS and _filled(record.get(p)):
            continue
        out.append(p)
    return out


def score_record(record: dict, today: dt.date) -> dict:
    """给一条活动记录打证据强度分。纯函数：同一 (record, today) 结果恒一致。"""
    items: list[tuple[str, int]] = []
    raw_text = record.get("raw") if isinstance(record.get("raw"), str) else ""
    sources = [s for s in (record.get("source") or []) if isinstance(s, str) and s.strip()]
    urls = [u for u in (record.get("source_url") or []) if isinstance(u, str) and u.strip()]

    # 1 来源类型（逐个来源累加；映射见 references/credibility-rules.md）
    for s in sources:
        pts = source_type_score(s)
        if pts:
            items.append((f"来源类型：{s} +{pts}", pts))

    # 2 来源数量：(来源数 − 1) × 10，上限 +20
    if len(sources) >= 2:
        gain = (len(sources) - 1) * EXTRA_SOURCE_STEP
        capped = gain > EXTRA_SOURCE_CAP
        items.append((f"来源数量：{len(sources)} 个来源{'（已达封顶）' if capped else ''} "
                      f"+{min(gain, EXTRA_SOURCE_CAP)}", min(gain, EXTRA_SOURCE_CAP)))

    # 3 可回源链接：有 source_url 且以 http 开头 +10（多条不叠加）
    http_urls = [u for u in urls if u.strip().lower().startswith("http")]
    if http_urls:
        items.append((f"可回源链接：有（{len(http_urls)} 条 http 链接） +{LINK_BONUS}", LINK_BONUS))

    # 4 缺失字段：每个 pending 项 −6，上限 −24（冲突痕迹不算缺失，见 missing_items）
    missing = missing_items(record)
    if missing:
        loss = MISSING_PER_ITEM * len(missing)
        capped = loss > MISSING_CAP
        items.append((f"缺失字段：pending {len(missing)} 项（{'/'.join(missing)}"
                      f"{'，已达封顶' if capped else ''}） -{min(loss, MISSING_CAP)}",
                      -min(loss, MISSING_CAP)))

    # 5 冲突：每条 −10，上限 −20
    conflicts = conflict_entries(record)
    if conflicts:
        loss = CONFLICT_PER_ITEM * len(conflicts)
        capped = loss > CONFLICT_CAP
        items.append((f"冲突：{len(conflicts)} 条{'（已达封顶）' if capped else ''} "
                      f"-{min(loss, CONFLICT_CAP)}", -min(loss, CONFLICT_CAP)))

    # 6 演示/占位标记：source_url 或 raw 含 DEMO/示例/测试 字样 −30（记一次）
    url_hit = any(_contains_any(u, DEMO_WORDS) for u in urls)
    raw_hit = _contains_any(raw_text, DEMO_WORDS)
    if url_hit or raw_hit:
        where = "来源链接与原文" if (url_hit and raw_hit) else ("来源链接" if url_hit else "原文")
        items.append((f"演示/占位标记：{where}含 {'/'.join(DEMO_WORDS)} 字样 -{DEMO_PENALTY}",
                      -DEMO_PENALTY))

    # 7 推断字段：raw 或字段值含「推断自正文」−5（记一次）
    infer_hit = _contains_any(raw_text, (INFER_MARK,)) or any(
        isinstance(record.get(f), str) and INFER_MARK in record[f] for f in SCALAR_FIELDS)
    if infer_hit:
        items.append((f"推断字段：字段值或原文含「{INFER_MARK}」 -{INFER_PENALTY}", -INFER_PENALTY))

    # 8 时间不自洽：deadline_iso 早于今天但 status=active −15
    deadline_iso = record.get("deadline_iso")
    if record.get("status") == "active" and isinstance(deadline_iso, str) and deadline_iso.strip():
        try:
            dday = dt.date.fromisoformat(deadline_iso.strip()[:10])
        except ValueError:
            dday = None
        if dday is not None and dday < today:
            items.append((f"时间不自洽：报名截止 {dday.isoformat()} 早于今天（{today.isoformat()}）"
                          f"但状态仍为 active -{STALE_PENALTY}", -STALE_PENALTY))

    raw_score = BASE_SCORE + sum(d for _, d in items)
    score = max(SCORE_MIN, min(SCORE_MAX, raw_score))
    reasons = [text for text, _ in items]
    if score != raw_score:
        reasons.append(f"截断：原始分 {raw_score}，超出 0–100 区间，已截断为 {score} +0")
    return {
        "name": record.get("name") if isinstance(record.get("name"), str) and record.get("name") else "(未命名记录)",
        "score": score,
        "level": level_of(score),
        "reasons": reasons,
        "note": NOTE,
    }


def load_records(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict) and isinstance(data.get("events"), list):
        return [r for r in data["events"] if isinstance(r, dict)]
    raise ValueError('无法识别的库文件格式：需要 {"events": [...]} 或 JSON 数组')


def pick_record(records: list[dict], name: str) -> dict | None:
    """先精确匹配 name，再唯一子串匹配；找不到返回 None，重名抛 ValueError。"""
    exact = [r for r in records if r.get("name") == name]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise ValueError(f"名称「{name}」命中 {len(exact)} 条记录，请用更准确的名称或先去重")
    key = name.casefold()
    partial = [r for r in records if isinstance(r.get("name"), str) and key in r["name"].casefold()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = "、".join(str(r.get("name")) for r in partial)
        raise ValueError(f"名称「{name}」模糊命中 {len(partial)} 条：{names}")
    return None


def parse_now(value: str | None) -> dt.date:
    if not value:
        return dt.date.today()
    parsed = dt.datetime.fromisoformat(value)
    return parsed.date() if isinstance(parsed, dt.datetime) else parsed


def build_report(records: list[dict], today: dt.date) -> list[dict]:
    reports = [score_record(r, today) for r in records]
    return sorted(reports, key=lambda r: (-r["score"], r["name"]))


def _plain_reason(r: str) -> str:
    """把评分依据翻译成用户能懂的话（内部术语一律换掉）。"""
    pairs = [
        ("来源类型：公众号", "这条来自公众号"),
        ("来源类型：QQ群", "这条来自 QQ 群"),
        ("来源类型：口述", "这条是你转述的"),
        ("来源类型：主办方提交", "这条是主办方自己发的"),
        ("来源类型：学校官网", "这条来自学校官网"),
        ("来源类型：图书馆官网", "这条来自学校图书馆官网"),
        ("来源数量：", "共有 "),
        ("可回源链接：有", "能找到原始链接"),
        ("可回源链接：无", "找不到原始链接"),
        ("演示/占位标记", "原文链接看起来像演示用的"),
        ("冲突：", "有 "),
        ("缺失字段", "有信息没写全"),
        ("时间不自洽", "时间和截止对不上"),
    ]
    import re as _re
    s = r
    # 先处理带数字的内部说法
    m = _re.search(r"冲突：(\d+) 条", s)
    if m:
        s = f"有 {m.group(1)} 处说法对不上（比如截止日期）" + ("" if "-" not in s else "")
    m_pending = _re.search(r"pending\s*(\d+)\s*项", s)
    if m_pending:
        s = f"有 {m_pending.group(1)} 项信息没写全（比如报名截止、隐私字段）"
    if "演示/占位标记" in s:
        s = "原文链接是演示数据，找不到真实通知"
        return s
    for a, b in pairs:
        s = s.replace(a, b)
    s = s.replace("来源类型：", "").replace("来源数量：", "共有 ")
    s = s.replace(" +", "（+").replace(" -", "（-")
    if not s.endswith("）"):
        s += "）"
    return s


def render_text(report: dict) -> str:
    """核验结果的大白话版本：结论 → 为什么 → 建议。不含内部术语。"""
    name = report.get("name") or "这条活动"
    score = report.get("score")
    level = report.get("level") or ""

    if isinstance(score, (int, float)) and score >= 80:
        verdict = "信息比较齐全，可以按它安排"
    elif isinstance(score, (int, float)) and score >= 60:
        verdict = "基本可信，但有一两处需要确认"
    elif isinstance(score, (int, float)) and score >= 40:
        verdict = "信息偏少，建议再问一句主办方"
    else:
        verdict = "证据太少，先别按它报名"

    lines = [f"【{name}】我这边打 {score} 分（满分 100，{level}）",
             f"意思：{verdict}。",
             ""]

    reasons = report.get("reasons") or []
    plus = [r for r in reasons if "+" in r]
    minus = [r for r in reasons if "-" in r]

    if minus:
        lines.append("为什么扣分：")
        for r in minus[:4]:
            lines.append("  · " + _plain_reason(r))
    if plus:
        lines.append("")
        lines.append("加分的地方：")
        for r in plus[:4]:
            lines.append("  · " + _plain_reason(r))

    lines += ["", "说明：这是「信息够不够」的评分，不是判断活动真假；分数低只是证据少。"]
    return strip_markdown("\n".join(lines))


def strip_markdown(text: str) -> str:
    import re
    s = text.replace("**", "").replace("`", "")
    s = re.sub(r"(?m)^#{1,6}\s*", "", s)
    s = re.sub(r"(?m)^\s*[-*+]\s+", "· ", s)
    return s.strip()


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdout()
    ap = argparse.ArgumentParser(description="活动记录可信度核验：证据强度评分（不是真伪判定）")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--events", help="活动库路径（{\"events\":[...]} 或 JSON 数组）")
    src.add_argument("--record", help="单条活动记录 JSON 文件")
    ap.add_argument("--name", help="要核验的活动名称（与 --events 搭配）")
    ap.add_argument("--all", action="store_true", help="核验整库，按分数降序（与 --events 搭配）")
    ap.add_argument("--now", default=None, help="覆盖今天（YYYY-MM-DD），测试用")
    ap.add_argument("--text", action="store_true",
                    help="固定排版的纯文本卡（IM 直接可发，不含 Markdown）")
    args = ap.parse_args(argv)

    try:
        today = parse_now(args.now)
    except ValueError:
        print(f"[ERR] --now 无法解析：{args.now!r}（需要 YYYY-MM-DD）", file=sys.stderr)
        return 2

    try:
        if args.record:
            if args.name or args.all:
                ap.error("--record 不能与 --name / --all 同用")
                return 2
            record = json.loads(Path(args.record).read_text(encoding="utf-8-sig"))
            if not isinstance(record, dict):
                raise ValueError("--record 文件需要是单个 JSON 对象（一条活动记录）")
            res = score_record(record, today)
        else:
            records = load_records(Path(args.events))
            if args.all:
                res = build_report(records, today)
            else:
                if not args.name:
                    ap.error("使用 --events 时需要 --name 或 --all 之一")
                    return 2
                try:
                    record = pick_record(records, args.name)
                except ValueError as exc:
                    print(f"[ERR] {exc}", file=sys.stderr)
                    return 2
                if record is None:
                    print(f"[ERR] 活动库里没有找到「{args.name}」", file=sys.stderr)
                    return 2
                res = score_record(record, today)

        if args.text:
            print(render_text(res if isinstance(res, dict) else {}))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERR] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
