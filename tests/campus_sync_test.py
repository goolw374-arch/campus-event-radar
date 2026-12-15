# -*- coding: utf-8 -*-
"""campus_sync 适配层测试：映射、缺字段不编造、业务码、故障即停、增量、幂等"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import campus_sync as cs  # noqa: E402

TOTAL, FAILS = 0, []


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


MOCK = ROOT / "data" / "mock" / "campus_api_notices.json"
payload = json.loads(MOCK.read_text(encoding="utf-8"))
items = cs.items_of(payload)
check("C01", "解析 mock：返回 3 条通知", len(items), 3)

mapped = cs.to_ingest_item(items[0], {"id": "noticeId", "title": "title", "body": "content",
                                      "published": "publishTime", "url": "url", "dept": "dept"},
                           "智慧安大")
check("C02", "字段映射：标题/主办/正文/接口记录号都进原文",
      [mapped["text"].startswith("活动名称：关于举办"),
       "主办单位：教务处、人工智能学院" in mapped["text"],
       "报名截止" in mapped["text"],
       "接口记录号：AHU-2026-1118-001" in mapped["text"],
       mapped["source"], mapped["source_url"]],
      [True, True, True, True, "智慧安大（接口）", "https://www.ahu.edu.cn/info/1001/9001.htm"])

empty = cs.to_ingest_item({}, {}, "某校")
check("C03", "缺字段不编造：标题缺失标「待确认」", empty["text"].split("\n")[0], "活动名称：待确认")

try:
    cs.items_of({"code": 500, "message": "server error"})
    got = "没报错"
except cs.ApiError as e:
    got = "ApiError"
check("C04", "业务码非 0 时停止并报错", got, "ApiError")

try:
    cs.fetch_payload("http://127.0.0.1:1/not-exist")
    got = "没报错"
except cs.ApiError:
    got = "ApiError"
check("C05", "接口不可达时停止（不重试、不换 UA）", got, "ApiError")

# C06：--since 增量（走真实 CLI，确保端到端）
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev = T / "events.json"
    ev.write_text(json.dumps({"version": 1, "events": []}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "campus_sync.py"),
                        "--source", "src-campus-api", "--since", "2026-11-18T10:30:00",
                        "--now", "2026-11-18", "--events", str(ev)],
                       cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    added = json.loads(ev.read_text(encoding="utf-8"))["events"]
    check("C06", "--since 只同步该时刻之后的条目（2 条）",
          [len(added), all("软件工程" in e["name"] or "图书馆" in e["name"] for e in added)],
          [2, True])
    # C07：同一条重复同步不重复入库
    subprocess.run([sys.executable, str(ROOT / "scripts" / "campus_sync.py"),
                    "--source", "src-campus-api", "--now", "2026-11-18", "--events", str(ev)],
                   cwd=str(ROOT), capture_output=True)
    again = json.loads(ev.read_text(encoding="utf-8"))["events"]
    check("C07", "重复同步幂等：总条数不因重复同步增长", len(again), len(added) + 1)

print()
print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)
