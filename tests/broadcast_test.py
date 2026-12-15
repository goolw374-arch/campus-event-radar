#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主动递送纯逻辑评测。直接运行：

  python tests/broadcast_test.py
"""
from __future__ import annotations

import json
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
sys.path.insert(0, str(ROOT / "scripts"))
import broadcast as bc  # noqa: E402
import send_channel as sc  # noqa: E402

FAILS: list[str] = []
TOTAL = 0


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


def mk_event(name, ddl_iso):
    return {"id": "evt-test", "name": name, "category": "比赛", "status": "active",
            "deadline": ddl_iso, "deadline_iso": ddl_iso, "location": "报告厅", "organizer": "某学院",
            "event_time": None, "audience": None, "signup": None, "source": ["QQ群"], "pending": []}


import datetime as dt
TODAY = dt.date(2026, 11, 15)
events = [
    mk_event("今天截止的", "2026-11-15"),
    mk_event("明天截止的", "2026-11-16"),
    mk_event("三天内截止的", "2026-11-18"),
    mk_event("五天后截止的", "2026-11-20"),
    mk_event("已过期的", "2026-11-14"),
    {**mk_event("无截止日的", None), "deadline": None, "deadline_iso": None},
]
b = bc.bucket(events, TODAY, window=3)

check("B01", "今天截止进 today 桶", [e["name"] for e in b["today"]], ["今天截止的"])
check("B02", "明天截止进 tomorrow 桶", [e["name"] for e in b["tomorrow"]], ["明天截止的"])
check("B03", "3 天内进 soon 桶", [e["name"] for e in b["soon"]], ["三天内截止的"])
check("B04", "过期活动不广播", "已过期的" in [e["name"] for x in b.values() for e in x], False)
check("B05", "无截止日的归待确认桶", [e["name"] for e in b["no_deadline"]], ["无截止日的"])
check("B06", "超过窗口的到期活动也不广播", "五天后截止的" in [e["name"] for x in b.values() for e in x], False)

# 空库
empty_b = bc.bucket([], TODAY, window=3)
check("B07", "空库不崩", sum(len(v) for v in empty_b.values()), 0)
txt_empty = bc.render(bc.bucket([], TODAY, 3), TODAY)
check("B08", "空库文案有兜底句", "没有要截止" in txt_empty, True)

# 脱敏与纯文本
bkw = bc.render(bc.bucket(events, TODAY, 3), TODAY)
check("B09", "广播文案不含 Markdown 表格符", ("|" in bkw) or ("---" in bkw), False)
check("B10", "广播文案含今日/明日两个分段标题",
      ["今天截止" in bkw, "明天截止" in bkw], [True, True])

# 手机号兜底遮蔽
phone_ev = mk_event("招新", "2026-11-15")
phone_ev["signup"] = "加 13812345678 报名"
line = bc.bullet(phone_ev)
check("B11", "广播单行不吐明文手机号", "13812345678" in bc.render({"today": [phone_ev], "tomorrow": [], "soon": [], "no_deadline": []}, TODAY), False)

# send_channel：extract_text + redact_url
check("B12", "send_channel 从 JSON 取 text 字段",
      sc.extract_text('{"text": "hi", "counts": {}}'), "hi")
check("B13", "redact_url 隐藏 key",
      sc.redact_url("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=SECRET123").endswith("key=***"), True and "SECRET123" not in sc.redact_url("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=SECRET123"))

# dry-run 不打印 key（用假 key 验证）
with tempfile.TemporaryDirectory() as td:
    src = Path(td) / "b.json"
    src.write_text(json.dumps({"text": "广播内容", "counts": {}}, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ)
    env["WECOM_WEBHOOK_KEY"] = "FAKE_KEY_12345"
    p = subprocess.run([sys.executable, str(ROOT / "scripts/send_channel.py"), "--dry-run", "--source-file", str(src)],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    check("B14", "dry-run 不打印 webhook key 明文", "FAKE_KEY_12345" in (p.stdout + p.stderr), False)

# B15–B17 企微应用消息 / 长度上限
long_text = "活" * 3000   # 3000 汉字 = 9000 字节 > 2048
check("B15", "企微 text 超长截断到 2048 字节内", len(sc._fit_utf8(long_text).encode("utf-8")) <= 2048, True)

for k in ("WECOM_CORPID", "WECOM_APP_SECRET", "WECOM_AGENTID"):
    os.environ.pop(k, None)
raised = False
try:
    sc.send_wecom_app("hi")
except RuntimeError:
    raised = True
check("B16", "缺企微应用配置时明确报错（不真发）", raised, True)

env2 = dict(os.environ)
env2["WECOM_CORPID"] = "ww123"
env2["WECOM_APP_SECRET"] = "APP_SECRET_FAKE"
env2["WECOM_AGENTID"] = "1000002"
p2 = subprocess.run([sys.executable, str(ROOT / "scripts/send_channel.py"), "--mode", "app", "--dry-run", "--source-file", str(src)],
                    capture_output=True, text=True, encoding="utf-8", env=env2)
check("B17", "app 模式 dry-run 不打印 appsecret 明文", "APP_SECRET_FAKE" in (p2.stdout + p2.stderr), False)

# B18：真实踩坑——用户把整个 URL 填进 key 字段，脚本要能自动提取纯 key（否则企微报 93000）
os.environ["WECOM_WEBHOOK_KEY"] = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc123def456abc123def456abc123de"
url18 = sc.wecom_webhook_url()
check("B18", "key 字段误填完整 URL 也能提取出纯 key",
      url18.endswith("key=abc123def456abc123def456abc123de"), True)


# B19–B20 推送排版（2026-11-17 优化）
pend_ev = mk_event("缺字段活动", "2026-11-16")
pend_ev["pending"] = ["audience", "deadline", "signup"]
txt_pend = bc.render({"today": [], "tomorrow": [], "soon": [pend_ev], "no_deadline": []}, TODAY)
check("B19", "待确认字段显示中文（不吐英文 key）",
      [("面向人群" in txt_pend), ("audience" in txt_pend), ("报名截止" in txt_pend)],
      [True, False, True])

many = [mk_event("活动%d" % i, "2026-11-16") for i in range(30)]
txt_many = bc.render({"today": many, "tomorrow": [], "soon": [], "no_deadline": []}, TODAY)
check("B20", "超长文案自动折叠且不超过企微上限",
      [len(txt_many.encode("utf-8")) <= 2100, ("另有" in txt_many) or ("今天截止" in txt_many)],
      [True, True])

print()
print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)