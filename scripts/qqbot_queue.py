#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QQ 发送队列（纯逻辑：幂等 + 频控）。真实 postMessage 由部署层接，这里不臆测协议。

数据约定：push-plan.json 里一条推送 = {user_id, event_ids:[...], matched_by:{...}}。
发送记录用一个可持久化的 JSON 文件存"已发出去的幂等足迹"，让重跑不重复打扰。
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def dedupe_key(user_id: str, event_ids: list[str]) -> str:
    """幂等键：user_id + 排序后的 event_ids 组合。同一人同一批活动只发一次。"""
    return f"{user_id}:" + ",".join(sorted(event_ids))


def load_sent_log(path: Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, OSError):
        return set()


def save_sent_log(path: Path, sent: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(sent), ensure_ascii=False), encoding="utf-8")


def should_send(user_id: str, event_ids: list[str], sent: set[str]) -> bool:
    return dedupe_key(user_id, event_ids) not in sent


def throttle(user_id: str, sent: set[str], now: float | None = None, max_per_day: int = 1) -> bool:
    """频控：同一 user_id 一天内发送数不超过 max_per_day。

    足迹格式依赖 save 前的 key 设计；这里用"当天时间戳"前缀判频，
    实际接通道时改为按发送日志里的时间戳记录。此函数只表达策略边界，不对外发送。
    """
    now = now if now is not None else time.time()
    day_prefix = time.strftime("%Y-%m-%d", time.localtime(now))
    today_count = sum(1 for k in sent if k.startswith(f"day:{day_prefix}:{user_id}"))
    return today_count < max_per_day


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="发送队列纯逻辑演示")
    ap.add_argument("--sent", default="data/sent-log.json")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    sent = load_sent_log(Path(args.sent))
    print(f"已发足迹：{len(sent)} 条（文件：{args.sent}）")
    print("此模块只提供幂等/频控纯函数；真实发送动作由部署层接入后实现。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())