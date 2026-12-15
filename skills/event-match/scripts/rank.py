#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rank.py：event-match 阶段 2「精排」——对召回后的候选逐条加权打分，输出带理由的排序列表。

设计约束（规则详见 references/ranking-rules.md）
  1. 纯标准库、纯函数：不读文件、不联网、不发消息；由 match.py --rank rules 调用。
  2. 分数可复算：每条 reasons 的 delta 之和 == score（误差 < 0.005）；
     约定是 delta 先按两位小数四舍五入再求和，score = 该和 clamp 到 [0,1] 后保留两位小数。
  3. dropped 必须带原因（已过期 / 命中屏蔽标签 X / 超出 N 天窗口），用于回答"为什么这条没推给我"。
  4. 权重是启发式、可调（config["weights"] 覆盖），不用于判断活动真伪或含金量。
  5. 本文件是规则过滤 + 规则加权：没有向量召回，也没有学习排序。

五因子（默认权重，可被 config["weights"] 覆盖）
  interest  +0.40  命中标签的 interests 权重和 / 候选集内最大值；无命中 = 0
  urgency   +0.30  有截止 (1 − days_left/window_days)；无截止 0.30；已过期 0（召回已剔除）
  authority +0.15  source 取最高项：主办方提交 1.0 / 公众号 0.75 / QQ群·口述 0.5 / 未登记 0.5
  novelty   +0.10  入库 ≤3 天 1.0；每多 3 天减 0.33；最低 0
  fatigue   −0.15  该 event_id 出现在该用户的 push-log 里则 1.0（乘 −0.15）
"""
from __future__ import annotations

import datetime as dt

DEFAULT_WINDOW_DAYS = 7
DEFAULT_WEIGHTS = {
    "interest": 0.40,
    "urgency": 0.30,
    "authority": 0.15,
    "novelty": 0.10,
    "fatigue": -0.15,
    "identity": 0.05,  # P1 可选：仅 identity.consent_at 非空且 audience 命中时生效
}
MISSING = "待确认"
SOURCE_WEIGHTS = {
    "主办方提交": 1.0,
    "公众号": 0.75,
    "公开网页": 0.75,
    "QQ群": 0.5,
    "QQ 群": 0.5,
    "口述": 0.5,
    "用户口述": 0.5,
}
UNKNOWN_SOURCE_WEIGHT = 0.5
NOVELTY_STEP_DAYS = 3      # 每多 3 天
NOVELTY_STEP_DECAY = 0.33  # 减 0.33
DEFAULT_DAILY_LIMIT = 3    # 每人每天最多推送条数（仅 --limits 时生效）
DEFAULT_CATEGORY_LIMIT = 2  # 同类型每天最多推送条数（仅 --limits 时生效）
WILDCARD_TAGS = {"全部", "all", "ALL"}


def _to_date(value) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _event_keys(cand: dict) -> set:
    keys = {t for t in (cand.get("tags") or []) if t}
    cat = cand.get("category")
    if cat and cat != MISSING:
        keys.add(cat)
    return keys


def normalize_profile(profile: dict) -> tuple[dict, list]:
    """老格式 profiles（无 interests/muted_tags）兼容：按 tags 初始化 1.0，「全部」为通配。"""
    tags = [t for t in ((profile or {}).get("tags") or []) if t and str(t).strip()]
    interests = {
        k: v
        for k, v in ((profile or {}).get("interests") or {}).items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }
    if not interests and tags and not (set(tags) & WILDCARD_TAGS):
        interests = {t: 1.0 for t in tags}
    muted = [t for t in ((profile or {}).get("muted_tags") or []) if t and str(t).strip()]
    return interests, muted


def normalize_config(config: dict | None):
    config = config or {}
    now = _to_date(config.get("now")) or dt.date.today()
    try:
        window = int(config.get("window_days", DEFAULT_WINDOW_DAYS))
    except (TypeError, ValueError):
        window = DEFAULT_WINDOW_DAYS
    window = max(0, window)
    weights = dict(DEFAULT_WEIGHTS)
    extra = config.get("weights") or {}
    weights.update({k: v for k, v in extra.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    pushed = {str(x) for x in (config.get("pushed_event_ids") or [])}
    return now, window, weights, pushed


def _recall_reason(cand: dict, now: dt.date, window: int, muted_set: set) -> str | None:
    """阶段 1 召回剔除，返回原因字符串；None 表示保留。"""
    dl = _to_date(cand.get("deadline_iso"))
    if dl is not None:
        if dl < now:
            return "已过期"
    else:
        et = _to_date(cand.get("event_time_iso"))
        if et is not None and et < now:
            return "已过期"
    if muted_set:
        hit = sorted(muted_set & _event_keys(cand))
        if hit:
            return f"命中屏蔽标签 {hit[0]}"
    if cand.get("disputed"):
        return "用户反馈信息有误，待确认"
    if dl is not None and (dl - now).days > window:
        return f"超出 {window} 天窗口"
    return None


def _r2(x: float) -> float:
    """两位小数四舍五入，并把 -0.0 归一为 0.0（避免输出 -0.00）。"""
    return round(x, 2) + 0.0


def _factor_interest(cand: dict, interests: dict, max_raw: float, weights: dict) -> dict:
    keys = _event_keys(cand)
    hit_tags = [t for t in sorted(keys) if t in interests]
    raw = sum(interests[t] for t in hit_tags)
    if hit_tags and raw > 0 and max_raw > 0:
        factor = min(1.0, max(0.0, raw / max_raw))
        note = "命中 " + "、".join(f"{t}×{interests[t]:g}" for t in hit_tags)
    elif hit_tags:
        factor = 0.0
        note = "命中标签权重和 ≤ 0，按 0 计"
    else:
        factor = 0.0
        note = "无命中（无共同标签或未声明 interests）"
    return {"factor": "interest", "delta": _r2(weights["interest"] * factor), "note": note}


def _factor_urgency(cand: dict, now: dt.date, window: int, weights: dict) -> dict:
    dl = _to_date(cand.get("deadline_iso"))
    if dl is None:
        factor, note = 0.30, "无报名截止，按时效 0.30 计"
    else:
        left = (dl - now).days
        if left < 0:  # 理论上召回已剔除，防御
            factor, note = 0.0, "已过期"
        else:
            factor = max(0.0, min(1.0, 1.0 - left / max(1, window)))
            note = "今天截止" if left == 0 else f"距截止 {left} 天"
    return {"factor": "urgency", "delta": _r2(weights["urgency"] * factor), "note": note}


def _factor_authority(cand: dict, weights: dict) -> dict:
    srcs = cand.get("source") or []
    if isinstance(srcs, str):
        srcs = [srcs]
    srcs = [str(s) for s in srcs if s]
    if not srcs:
        w, note = UNKNOWN_SOURCE_WEIGHT, "无来源信息（按 0.5 计）"
    else:
        w = max(SOURCE_WEIGHTS.get(s, UNKNOWN_SOURCE_WEIGHT) for s in srcs)
        if any(s not in SOURCE_WEIGHTS for s in srcs):
            note = f"来源 {'、'.join(srcs)}，未登记渠道按 {w:g} 计"
        else:
            note = f"来源 {'、'.join(srcs)}，取最高 {w:g}"
    return {"factor": "authority", "delta": _r2(weights["authority"] * w), "note": note}


def _factor_novelty(cand: dict, now: dt.date, weights: dict) -> dict:
    created = _to_date(cand.get("created_at"))
    if created is None:
        factor, note = 1.0, "无 created_at（按新入库计）"
    else:
        age = max(0, (now - created).days)
        steps = max(0, (age - 1) // NOVELTY_STEP_DAYS)
        factor = max(0.0, 1.0 - NOVELTY_STEP_DECAY * steps)
        note = f"入库 {age} 天"
    return {"factor": "novelty", "delta": _r2(weights["novelty"] * factor), "note": note}


def _factor_fatigue(cand: dict, pushed: set, weights: dict) -> dict:
    seen = str(cand.get("event_id")) in pushed
    factor = 1.0 if seen else 0.0
    note = "已推送过（push-log 命中）" if seen else "未推送过"
    return {"factor": "fatigue", "delta": _r2(weights["fatigue"] * factor), "note": note}


def _identity_reason(cand: dict, profile: dict, weights: dict) -> dict | None:
    """身份加分（P1，可选开关）：仅当 identity.consent_at 非空且 audience 文本命中
    校区或年级时 +0.05，只加分、永不排除活动；未授权时恒为 None（输出里不出现 identity 因子）。"""
    ident = (profile or {}).get("identity") or {}
    if not ident.get("consent_at"):
        return None
    audience = str(cand.get("audience") or "")
    hits = []
    if ident.get("campus") and str(ident["campus"]) in audience:
        hits.append("同校区")
    if ident.get("grade") and str(ident["grade"]) in audience:
        hits.append("同年级")
    if not hits:
        return None
    return {
        "factor": "identity",
        "delta": _r2(weights.get("identity", 0.05)),
        "note": "、".join(hits) + "（用户已授权）",
    }


def rank_events(candidates: list[dict], profile: dict, config: dict | None = None) -> dict:
    """阶段 2 精排：输入候选（含 event_id/name/tags/category/deadline_iso/source/created_at）、
    用户画像（user_id/interests/muted_tags）、配置（now/window_days/weights/pushed_event_ids），
    输出 {"ranked": [...], "dropped": [...], "meta": {...}}，全部为可 JSON 序列化的纯数据。"""
    now, window, weights, pushed = normalize_config(config)
    interests, muted = normalize_profile(profile)
    muted_set = set(muted)
    candidates = list(candidates or [])

    kept, dropped = [], []
    for cand in candidates:
        reason = _recall_reason(cand, now, window, muted_set)
        if reason:
            dropped.append({"event_id": cand.get("event_id"), "reason": reason})
        else:
            kept.append(cand)

    # interest 归一化分母：候选集内最大的命中权重和
    max_raw = 0.0
    for cand in kept:
        raw = sum(interests[t] for t in _event_keys(cand) if t in interests)
        max_raw = max(max_raw, raw)

    ranked = []
    for cand in kept:
        reasons = [
            _factor_interest(cand, interests, max_raw, weights),
            _factor_urgency(cand, now, window, weights),
            _factor_authority(cand, weights),
            _factor_novelty(cand, now, weights),
            _factor_fatigue(cand, pushed, weights),
        ]
        ident = _identity_reason(cand, profile, weights)
        if ident:
            reasons.append(ident)
        raw_sum = sum(r["delta"] for r in reasons)
        target = min(1.0, max(0.0, raw_sum))
        if abs(target - raw_sum) > 1e-9:
            reasons.append({
                "factor": "clamp",
                "delta": _r2(target - raw_sum),
                "note": "加权和触出 [0,1]，已截断" if raw_sum > 1 else "加权和为负，下限归零",
            })
        ranked.append({
            "event_id": cand.get("event_id"),
            "score": round(target, 2),
            "reasons": reasons,
            "eligible": True,
        })

    cand_by_id = {c.get("event_id"): c for c in kept}

    def order_key(item: dict):
        dl = _to_date(cand_by_id.get(item["event_id"], {}).get("deadline_iso"))
        return (-item["score"], dl.isoformat() if dl else "9999-12-31", str(item["event_id"]))

    ranked.sort(key=order_key)

    # 阶段 3 频控（可选，默认关闭）：只在自动推送（--plan --limits）时裁剪，
    # 用户主动查询不裁剪，避免"查不到自己知道的活动"。
    limits_meta = {"applied": False}
    if (config or {}).get("apply_limits"):
        daily = max(0, int((config or {}).get("daily_limit", DEFAULT_DAILY_LIMIT)))
        per_cat = max(0, int((config or {}).get("category_limit", DEFAULT_CATEGORY_LIMIT)))
        kept_items, overflow = [], []
        cat_count: dict[str, int] = {}
        for item in ranked:
            cat = (cand_by_id.get(item["event_id"]) or {}).get("category") or "未分类"
            if len(kept_items) >= daily:
                overflow.append((item, "超出每日上限"))
                continue
            if cat_count.get(cat, 0) >= per_cat:
                overflow.append((item, "同类型已达上限"))
                continue
            kept_items.append(item)
            cat_count[cat] = cat_count.get(cat, 0) + 1
        for item, reason in overflow:
            dropped.append({"event_id": item["event_id"], "reason": reason})
        ranked = kept_items
        limits_meta = {"applied": True, "daily_limit": daily, "category_limit": per_cat,
                       "overflow": len(overflow)}

    meta = {
        "now": now.isoformat(),
        "window_days": window,
        "weights": weights,
        "max_interest_sum": round(max_raw, 4),
        "candidates": len(candidates),
        "ranked": len(ranked),
        "dropped": len(dropped),
        "limits": limits_meta,
    }
    return {"ranked": ranked, "dropped": dropped, "meta": meta}
