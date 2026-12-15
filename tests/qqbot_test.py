#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QQ 接入层纯逻辑评测。直接运行：

  python tests/qqbot_test.py

只测不依赖真实平台与真实凭证的部分：意图路由、5 秒快速答复、匿名映射、
凭证读取"不打印明文"、发送队列幂等与频控。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    if hasattr(s, "reconfigure"):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import qqbot_adapter as adapter  # noqa: E402
import qqbot_credentials as cred  # noqa: E402
import qqbot_queue as queue  # noqa: E402

FAILS: list[str] = []
TOTAL = 0


def check(case_id: str, title: str, got, want) -> None:
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(case_id)


# Q01–Q06 意图路由
check("Q01", "投稿文本 → ingest",
      adapter.route_intent("计算机学院通知：第十二届程序设计竞赛，11月28日，报名截止11月20日"), "ingest")
check("Q02", "查询文本 → query",
      adapter.route_intent("这周有什么竞赛可以参加"), "query")
check("Q03", "只关心竞赛 → set_tag",
      adapter.route_intent("只关心竞赛"), "set_tag")
check("Q04", "退订 → unsubscribe",
      adapter.route_intent("别推了，退订"), "unsubscribe")
check("Q05", "短确认 → confirm",
      adapter.route_intent("确认"), "confirm")
check("Q06", "无关闲聊 → unknown",
      adapter.route_intent("在吗？我高数作业还没写完"), "unknown")

# Q07 5 秒快速答复：低成本、不含结构化解析结果，也不触发 ingest
ack = adapter.build_ack("ingest")
check("Q07", "post 前快速答复不含结构化字段（解析在异步路径）",
      [any(h in ack for h in ("截止", "📍", "地点：")), "收到" in ack], [False, True])

# Q08 匿名映射：复用 render_qq，稳定且不含明文
check("Q08", "openid → 匿名 user_id 稳定、不含明文",
      [adapter.anonymize_user_id("openid-X") == adapter.anonymize_user_id("openid-X"),
       "openid-X" in adapter.anonymize_user_id("openid-X"),
       adapter.anonymize_user_id("openid-X") == "u-" + __import__("hashlib").sha256(b"openid-X").hexdigest()[:12]],
      [True, False, True])

# Q09 凭证读取：--check 绝不打印 secret 值（用假 secret 验证）
FAKE = "FAKE_SECRET_FOR_TEST_ONLY"
env = dict(os.environ)
env["QQBOT_APP_ID"] = "FAKE_APP_ID"
env["QQBOT_APP_SECRET"] = FAKE
p = subprocess.run([sys.executable, str(SCRIPTS / "qqbot_credentials.py"), "--check"],
                   capture_output=True, text=True, encoding="utf-8", env=env)
check("Q09", "凭证 --check 不打印 secret 明文", [FAKE in (p.stdout + p.stderr), p.returncode], [False, 0])

# Q10 凭证缺项探测（纯逻辑：隔离掉 .env.local 与环境变量，模拟"什么都没配"）
_orig_parse = cred._parse_env_file
_orig_id = os.environ.pop("QQBOT_APP_ID", None)
_orig_sec = os.environ.pop("QQBOT_APP_SECRET", None)
cred._parse_env_file = lambda p: {}
miss = cred.missing_keys()
cred._parse_env_file = _orig_parse
if _orig_id is not None:
    os.environ["QQBOT_APP_ID"] = _orig_id
if _orig_sec is not None:
    os.environ["QQBOT_APP_SECRET"] = _orig_sec
check("Q10", "无凭证时报告两个字段都缺失", miss, ["QQBOT_APP_ID", "QQBOT_APP_SECRET"])

# Q11 发送队列：幂等 + 频控（纯逻辑）
sent: set[str] = set()
k1 = queue.dedupe_key("u1", ["a", "b"])
sent.add(k1)
check("Q11", "幂等：同一人同一批活动不重复发",
      [queue.should_send("u1", ["b", "a"], sent), queue.dedupe_key("u1", ["b", "a"]) == k1],
      [False, True])

# Q12 频控：同一天超额度被拦
import datetime as dt
now = dt.datetime(2026, 11, 12, 9, 0).timestamp()
day = "day:2026-11-12:u9"
check("Q12", "频控：当天已达上限则拦截",
      [queue.throttle("u9", {day}, now=now, max_per_day=1),
       queue.throttle("u9", set(), now=now, max_per_day=1)], [False, True])

# Q13 占位符识别（真实踩坑：.env.local 里「你的AppSecret」被误判为已配置）
check("Q13", "占位符被判为未配置，真实值不被误判",
      [cred._is_placeholder("你的AppSecret"), cred._is_placeholder("real_secret_123"), cred._is_placeholder("")],
      [True, False, True])

print()
print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)