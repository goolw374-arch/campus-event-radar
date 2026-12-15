#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QQ 机器人消息适配层（意图路由 + 5 秒快速路径）。

只做不依赖真实平台、可单元测试的纯逻辑：
  - route_intent()：把一条用户消息归类为 投稿/查询/设标签/退订/确认/无关；
  - build_ack()：5 秒超时前能立刻返回的低成本兜底答复（不含解析结果，
    真正入库在异步路径里做，见 docs/integration-qq.md 时序）；
  - anonymize_user_id()：复用 event-ingest 的 render_qq，openid → 匿名 user_id。

未实现（依赖平台事实，等真凭证 + 官方文档核对后补，不臆测）：
  - QQ 消息事件签名校验（verify_signature）：字段名与 HMAC 算法以 open.qq.com 为准；
  - 真实 HTTPS 回调入口与 postMessage：由发送通道/部署层提供，这里只留纯逻辑。
"""
from __future__ import annotations

import sys
from pathlib import Path

# 复用 event-ingest 的匿名 id（保证同一 openid 在两个模块里映射一致）
_INGEST_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "event-ingest" / "scripts"
if str(_INGEST_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_INGEST_SCRIPTS))
from render_qq import anonymize_user_id  # noqa: E402,F401

INGEST = "ingest"          # 主办方投稿 / 学生转发通知
QUERY = "query"            # "这周有什么比赛"
SET_TAG = "set_tag"        # "只关心竞赛"
UNSUBSCRIBE = "unsubscribe"  # "退订""别推了"
CONFIRM = "confirm"        # "是""对""确认"
UNKNOWN = "unknown"

INGEST_HINTS = ("报名", "举办", "时间", "地点", "主办", "活动", "通知", "竞赛", "讲座", "招募", "招新", "志愿")
QUERY_HINTS = ("有什么", "最近", "这周", "本月", "活动清单", "推", "提醒")
QUIT_HINTS = ("退订", "别推", "别发了", "取消订阅", "不再提醒")
CONFIRM_HINTS = ("确认", "是", "对", "好的", "ok", "可以", "投稿")


def route_intent(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return UNKNOWN
    if any(h in t for h in QUIT_HINTS):
        return UNSUBSCRIBE
    if any(h in t for h in QUERY_HINTS):
        return QUERY
    if t.startswith("只关心") or t.startswith("只推") or ("标签" in t and "设" in t):
        return SET_TAG
    if len(t) <= 4 and any(h in t for h in CONFIRM_HINTS):
        return CONFIRM
    if any(h in t for h in INGEST_HINTS):
        return INGEST
    return UNKNOWN


def build_ack(intent: str) -> str:
    """5 秒超时内返回的低成本答复。注意：不为任何意图执行解析。"""
    if intent == UNKNOWN:
        return ("没太看懂你想做什么。可以：① 直接发活动通知（含时间/地点/报名方式）；"
                "② 问一句“这周有什么竞赛”；③ 说“只关心志愿”设兴趣；④ 说“退订”不再接收。")
    if intent == INGEST:
        return "收到活动信息，正在整理入库，稍后回你结构化清单（这条是即时确认，不代表已入库）。"
    return "收到，正在处理。"


def main(argv: list[str] | None = None) -> int:
    import argparse
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="*", help="要判意图的文本")
    args = ap.parse_args(argv)
    text = " ".join(args.text)
    intent = route_intent(text)
    print(f"意图：{intent}")
    print(f"快速答复：{build_ack(intent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())