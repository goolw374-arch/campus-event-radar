# -*- coding: utf-8 -*-
"""ask.py 测试：意图路由 + 回复内容（一句话入口）"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ask  # noqa: E402

TOTAL, FAILS = 0, []


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


# A 意图路由
cases = [
    ("A01", "这周有什么竞赛", "query"),
    ("A02", "通知：校园摄影大赛报名，截止 11 月 26 日。", "ingest"),
    ("A03", "这条靠谱吗？帮我核实 程序设计竞赛", "verify"),
    ("A04", "别推讲座了", "unsubscribe"),
    ("A05", "我报名了 程序设计竞赛", "signup"),
    ("A06", "帮我把日程导到日历", "calendar"),
]
for cid, text, want in cases:
    check(cid, f"意图识别：{text[:12]}", ask.detect(text), want)

# B 标签提取
check("A07", "退订时能识别类别（讲座）", ask.pick_tag("别推讲座了"), "讲座")

# C 端到端：入库回复要含中文待确认
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    ev.write_text(json.dumps({"version": 1, "events": []}), encoding="utf-8")
    pf.write_text(json.dumps([{"user_id": "u1", "nickname": "测试", "tags": ["全部"]}]),
                  encoding="utf-8")
    fb.write_text("", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask.py"),
                        "通知：校园摄影大赛开始报名，报名截止 11 月 26 日。",
                        "--events", str(ev), "--profiles", str(pf), "--feedback", str(fb),
                        "--source", "QQ群", "--now", "2026-11-16"],
                       cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    out = r.stdout
    check("A08", "入库回复用中文说待确认字段", "待确认：" in out and "面向人群" in out, True)

    # D 查询回复要有“匹配度/排序”字样
    r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask.py"), "这周有什么竞赛",
                         "--events", str(ev), "--profiles", str(pf), "--feedback", str(fb),
                         "--user", "u1", "--now", "2026-11-16"],
                        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    check("A09", "查询回复给出排序后的清单", "匹配度" in r2.stdout or "没有匹配到" in r2.stdout, True)

    # E --json 输出结构
    r3 = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask.py"), "--json", "你好",
                         "--events", str(ev), "--profiles", str(pf), "--feedback", str(fb),
                         "--now", "2026-11-16"],
                        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    try:
        payload = json.loads(r3.stdout)
        ok_json = payload.get("intent") in ("help", "offtopic") and "reply" in payload
    except Exception:
        ok_json = False
    check("A10", "--json 输出 {intent, reply, data}", ok_json, True)

# F 不带 --now / --user 时不能崩（曾因 None 传给 subprocess 而 TypeError）
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    ev.write_text(json.dumps({"version": 1, "events": []}), encoding="utf-8")
    pf.write_text(json.dumps([{"user_id": "u1", "nickname": "测试", "is_operator": True}]),
                  encoding="utf-8")
    fb.write_text("", encoding="utf-8")
    r4 = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask.py"), "这周有什么竞赛",
                         "--events", str(ev), "--profiles", str(pf), "--feedback", str(fb)],
                        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    ok4 = r4.returncode == 0 and "Traceback" not in (r4.stderr or "")
    check("A11", "不带 --now 时正常运行（不崩）", ok4, True)

# F 无关问题的高情商接待
check("A12", "闲聊：先回应再引导活动", "活动" in ask.offtopic_reply("今天食堂的麻辣香锅好吃吗"), True)
check("A13", "敏感请求：明确拒绝且给替代",
      "帮不了" in ask.offtopic_reply("帮我查一下期末成绩"), True)
check("A14", "外校问题：说明只覆盖本校", "本校" in ask.offtopic_reply("清华最近有什么活动"), True)
check("A15", "意图识别：外校名判为 offtopic", ask.detect("北大有什么讲座"), "offtopic")

print()
print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)
