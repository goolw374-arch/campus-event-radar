#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-match 评测用例（14 条）。直接运行：

  python skills/event-match/tests/run_tests.py

只依赖本 Skill 自带的 fixtures（tests/fixtures/），不依赖 event-ingest，
这样单个 Skill 目录打包成 ZIP 后也能独立跑测。
fixtures/events_store.json 是 3 条示例活动：竞赛（截止 11-20）、志愿（截止 11-25）、AI 讲座（无截止）。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    if hasattr(s, "reconfigure"):
        s.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "match.py"
FIXTURES = HERE / "fixtures"
NOW = "2026-11-12"
FAILS: list[str] = []
TOTAL = 0
SKIPPED: list[str] = []

# 依赖「工作区 scripts/」的用例：单独解压 ZIP 时这些脚本不在包内，
# 按 SKIP 处理（不算失败），保证「组委会单独解压也能复跑本 Skill 的其余用例」。
PROJECT = HERE.parents[2]
_NEED = ("profile_identity.py", "feedback.py", "corrections.py")
EXTERNAL_OK = any(all((d / n).exists() for n in _NEED)
                  for d in (HERE.parent / "scripts", PROJECT / "scripts"))
EXTERNAL_CASES = {"M22", "M23", "M24", "M25", "M26", "M27", "M28", "M29", "M30",
                  "M35", "M36", "M37"}


def _ext(name: str) -> Path:
    """包内 scripts/ 优先；独立解压 ZIP 时也能找到。"""
    for d in (HERE.parent / "scripts", PROJECT / "scripts"):
        p = d / name
        if p.exists():
            return p
    return PROJECT / "scripts" / name


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT)] + args, capture_output=True, text=True, encoding="utf-8")


def check(case_id: str, title: str, got, want) -> None:
    global TOTAL
    if not EXTERNAL_OK and case_id in EXTERNAL_CASES:
        SKIPPED.append(case_id)
        print(f"SKIP | {case_id} | {title} | 需要工作区 scripts/（单独解压 ZIP 时不适用）")
        return
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(case_id)


def contains(case_id: str, title: str, haystack: str, needle: str) -> None:
    global TOTAL
    if not EXTERNAL_OK and case_id in EXTERNAL_CASES:
        SKIPPED.append(case_id)
        print(f"SKIP | {case_id} | {title} | 需要工作区 scripts/（单独解压 ZIP 时不适用）")
        return
    TOTAL += 1
    ok = needle in haystack
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | {needle!r} in digest={ok}")
    if not ok:
        FAILS.append(case_id)


with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    shutil.copy(FIXTURES / "profiles.json", pf)

    base = ["--events", str(ev), "--profiles", str(pf), "--now", NOW]
    p = run(base + ["--out", str(T / "digests.md"), "--plan", str(T / "plan.json"), "--all-users"])
    res = json.loads(p.stdout)
    by_user = {x["user_id"]: x["count"] for x in res["pushes"]}

    check("M01", "库内 3 条活动全部为 active", res["active_events"], 3)
    check("M02", "『竞赛+AI』用户命中 2 条", by_user.get("anon-001"), 2)
    check("M03", "『志愿』用户命中 1 条", by_user.get("anon-002"), 1)
    check("M04", "『全部』标签不过滤，命中 3 条", by_user.get("anon-003"), 3)

    plan = json.loads((T / "plan.json").read_text(encoding="utf-8"))
    check("M05", "推送计划的 event_ids 总数 = 各用户命中数之和",
          sum(len(x["event_ids"]) for x in plan["pushes"]), sum(by_user.values()))
    check("M05b", "推送计划逐条记录命中标签（可追溯）",
          all(v for v in plan["pushes"][0]["matched_by"].values()), True)

    digest = (T / "digests.md").read_text(encoding="utf-8")
    first_user = digest.split("\n\n---\n\n")[0]
    items = [ln for ln in first_user.splitlines() if ln.startswith("- ")]
    check("M06", "按报名截止从近到远，竞赛(11-20)排在无截止的讲座前",
          "程序设计竞赛" in items[0], True)
    contains("M07", "摘要标注来源渠道", digest, "来源：")
    contains("M08", "缺字段输出为待确认而不是编造", digest, "待确认")
    contains("M09", "标注距截止天数", digest, "距截止 8 天")

    p = run(base + ["--days", "10", "--all-users"])
    counts10 = {x["user_id"]: x["count"] for x in json.loads(p.stdout)["pushes"]}
    check("M10", "--days 10 过滤掉 13 天后截止的志愿活动", counts10.get("anon-002"), 0)

    p = run(["--events", str(ev), "--now", NOW, "--tag", "志愿"])
    check("M11", "--tag 直接按标签过滤，不读 profile", json.loads(p.stdout)["pushes"][0]["count"], 1)

    p = run(base + ["--now", "2026-11-22", "--refresh-status"])
    res22 = json.loads(p.stdout)
    store22 = json.loads(ev.read_text(encoding="utf-8"))["events"]
    check("M12", "11-22 回访：竞赛(11-20 截止)与讲座(11-20 开讲)转 expired，志愿(11-25)仍 active",
          (len(res22["status_flipped_to_expired"]), res22["active_events"],
           sorted({e["status"] for e in store22})),
          (2, 1, ["active", "expired"]))

src = SCRIPT.read_text(encoding="utf-8")
imported = set(re.findall(r"^import\s+([a-z_.]+)", src, re.M)) | set(re.findall(r"^from\s+([a-z_.]+)\s+import", src, re.M))
check("M13", "能力边界：match.py 无网络/登录/发送接口（只产出计划，不自己发消息）",
      sorted(i for i in imported if i in {"socket", "urllib", "http", "requests", "smtplib", "subprocess", "os"}), [])

# ---- P0：两阶段排序（--rank rules）用例 M14–M21 ----（rank.py：召回剔除 + 五因子精排，见 references/ranking-rules.md）


def dump_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def event_base(**kw) -> dict:
    """构造一条最小可用活动（字段可覆盖）。"""
    ev = {
        "id": "evt-x", "name": "测试活动", "category": "比赛", "tags": ["竞赛"],
        "deadline_iso": "2026-11-15", "event_time_iso": None, "source": ["公众号"],
        "created_at": "2026-11-11T09:00:00", "status": "active",
    }
    ev.update(kw)
    return ev


def drops_of(push: dict) -> dict:
    return {d["event_id"]: d["reason"] for d in push["dropped"]}


with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    shutil.copy(FIXTURES / "profiles.json", pf)
    base = ["--events", str(ev), "--profiles", str(pf), "--now", NOW]

    p = run(base + ["--user", "anon-001"])
    res = json.loads(p.stdout)
    items = [ln for ln in res["digests"][0].splitlines() if ln.startswith("- ")]
    got = (len(items), items[0].startswith("- 第十二届校园程序设计竞赛"), items[1].startswith("- 讲座预告｜AI 与脑科学"),
           "排序理由" in res["digests"][0], "rank" in res["pushes"][0])
    check("M14", "默认（无 --rank rules）行为不变：竞赛(11-20)→讲座(无截止)共2条，无精排痕迹",
          got, (2, True, True, False, False))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    store = json.loads((FIXTURES / "events_store.json").read_text(encoding="utf-8"))
    expired = dict(store["events"][0])
    expired.update({"id": "evt-test-expired", "name": "测试｜已过期的竞赛", "deadline_iso": "2026-11-10"})
    store["events"] = [expired, dict(store["events"][2])]
    dump_json(ev, store)
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛", "AI"]}])
    p = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    check("M15", "已过期活动被剔除且 dropped 原因=已过期；无截止活动不受影响",
          (drops_of(push).get("evt-test-expired"), push["event_ids"]), ("已过期", ["evt-fab2f73222"]))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛", "AI"], "muted_tags": ["讲座"]}])
    p = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--days", "10", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    check("M16", "命中 muted_tags 的活动被剔除，原因=命中屏蔽标签 讲座",
          (drops_of(push).get("evt-fab2f73222"), push["event_ids"]), ("命中屏蔽标签 讲座", ["evt-fb3cca4d87"]))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    shutil.copy(FIXTURES / "profiles.json", pf)
    p = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--user", "anon-002", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    check("M17", "超出 7 天窗口的志愿活动被剔除（11-25 距今 13 天）",
          (drops_of(push).get("evt-2ac25fd07a"), push["event_ids"]), ("超出 7 天窗口", []))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    common = dict(tags=["竞赛"], category="比赛", deadline_iso="2026-11-15",
                  created_at="2026-11-11T09:00:00", event_time_iso=None)
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-auth-a", name="竞赛A（主办方提交）", source=["主办方提交"], **common),
        event_base(id="evt-auth-b", name="竞赛B（公众号）", source=["公众号"], **common),
    ]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    p = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    scores = {r["event_id"]: r["score"] for r in push["rank"]}
    check("M18", "权威优先：同兴趣同截止，主办方提交(0.82)排在公众号(0.78)前",
          (push["event_ids"], scores["evt-auth-a"], scores["evt-auth-b"]),
          (["evt-auth-a", "evt-auth-b"], 0.82, 0.78))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, log = T / "events.json", T / "profiles.json", T / "push-log.json"
    common = dict(tags=["竞赛"], category="比赛", deadline_iso="2026-11-15",
                  created_at="2026-11-11T09:00:00", event_time_iso=None)
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-fat-x", name="竞赛X（已推送过）", **common),
        event_base(id="evt-fat-y", name="竞赛Y（未推送过）", **common),
    ]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    dump_json(log, {"version": 1, "sent": [
        {"user_id": "anon-001", "event_id": "evt-fat-x", "sent_at": "2026-11-12T08:00:00"},
    ]})
    p = run(["--events", str(ev), "--profiles", str(pf), "--push-log", str(log), "--now", NOW, "--rank", "rules", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    items = {r["event_id"]: r for r in push["rank"]}
    diff = round(items["evt-fat-y"]["score"] - items["evt-fat-x"]["score"], 2)
    fr = [r for r in items["evt-fat-x"]["reasons"] if r["factor"] == "fatigue"][0]
    check("M19", "疲劳降权：push-log 命中的比未命中低 0.15（±0.01），只降权不剔除",
          (0.14 <= diff <= 0.16, fr["delta"], push["event_ids"][-1]), (True, -0.15, "evt-fat-x"))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    shutil.copy(FIXTURES / "profiles.json", pf)
    p = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--plan", str(T / "plan.json")])
    items = [r for push in json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"] for r in push["rank"]]
    recompute_ok = all(abs(sum(x["delta"] for x in r["reasons"]) - r["score"]) < 0.005 for r in items)
    two_dp_ok = all(r["score"] == round(r["score"], 2) and 0.0 <= r["score"] <= 1.0 for r in items)
    check("M20", "可复算：sum(reasons.delta) == score（误差<0.005），分数为两位小数且在 [0,1] 内",
          (recompute_ok, two_dp_ok, len(items) > 0), (True, True, True))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    shutil.copy(FIXTURES / "events_store.json", ev)
    shutil.copy(FIXTURES / "profiles.json", pf)
    args = ["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules"]
    run(args + ["--plan", str(T / "plan_a.json")])
    run(args + ["--plan", str(T / "plan_b.json")])
    a = json.dumps(json.loads((T / "plan_a.json").read_text(encoding="utf-8"))["pushes"], ensure_ascii=False, sort_keys=True)
    b = json.dumps(json.loads((T / "plan_b.json").read_text(encoding="utf-8"))["pushes"], ensure_ascii=False, sort_keys=True)
    check("M21", "幂等：同批次跑两次 --rank rules，顺序与分数完全一致", a == b, True)

# ---- P1：身份可选开关用例 M22–M25 ----（scripts/profile_identity.py + rank.py identity 因子）

PROJECT = HERE.parents[2]
IDENT = _ext("profile_identity.py")


def run_py(script: Path, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)] + args, capture_output=True, text=True, encoding="utf-8")


with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    pf = T / "profiles.json"
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    p = run_py(IDENT, ["--profiles", str(pf), "--user", "anon-001", "--campus", "东校区", "--grade", "2024", "--now", "2026-11-17"])
    rec = json.loads(pf.read_text(encoding="utf-8"))[0]
    check("M22", "不带 --consent 时不写入任何 identity 字段",
          (p.returncode, "identity" in rec), (0, False))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    common = dict(tags=["竞赛"], category="比赛", deadline_iso="2026-11-15",
                  created_at="2026-11-11T09:00:00", event_time_iso=None)
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-ident-a", name="竞赛（东校区场）", audience="东校区本科生专场", **common),
        event_base(id="evt-ident-b", name="竞赛（全校场）", audience="全校本科生", **common),
    ]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    run_py(IDENT, ["--profiles", str(pf), "--user", "anon-001", "--campus", "东校区", "--grade", "2024",
                   "--consent", "--now", "2026-11-17"])
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules", "--plan", str(T / "plan.json")])
    push = json.loads((T / "plan.json").read_text(encoding="utf-8"))["pushes"][0]
    items = {r["event_id"]: r for r in push["rank"]}
    diff = round(items["evt-ident-a"]["score"] - items["evt-ident-b"]["score"], 2)
    ident = [r for r in items["evt-ident-a"]["reasons"] if r["factor"] == "identity"]
    check("M23", "授权后同校区活动 score 高 0.05，理由=同校区（用户已授权）",
          (diff, ident[0] if ident else None),
          (0.05, {"factor": "identity", "delta": 0.05, "note": "同校区（用户已授权）"}))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    common = dict(tags=["竞赛"], category="比赛", deadline_iso="2026-11-15",
                  created_at="2026-11-11T09:00:00", event_time_iso=None)
    dump_json(ev, {"version": 1, "events": [event_base(id="evt-ident-a", audience="东校区本科生专场", **common)]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    run_py(IDENT, ["--profiles", str(pf), "--user", "anon-001", "--campus", "东校区", "--consent", "--now", "2026-11-17"])
    match_args = ["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules"]
    run(match_args + ["--plan", str(T / "plan_consent.json")])
    with_consent = (T / "plan_consent.json").read_text(encoding="utf-8")
    run_py(IDENT, ["--profiles", str(pf), "--user", "anon-001", "--revoke"])
    rec = json.loads(pf.read_text(encoding="utf-8"))[0]
    run(match_args + ["--plan", str(T / "plan_revoked.json")])
    after_revoke = (T / "plan_revoked.json").read_text(encoding="utf-8")
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    run(match_args + ["--plan", str(T / "plan_control.json")])
    control = (T / "plan_control.json").read_text(encoding="utf-8")
    check("M24", "--revoke 后 identity 字段消失，输出与从未授权的对照组完全一致",
          ("identity" in rec, after_revoke == control, with_consent != control),
          (False, True, True))

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev = T / "events.json"
    common = dict(tags=["竞赛"], category="比赛", deadline_iso="2026-11-15",
                  created_at="2026-11-11T09:00:00", event_time_iso=None)
    dump_json(ev, {"version": 1, "events": [event_base(id="evt-ident-a", audience="东校区本科生专场", **common)]})
    with_ident, without_ident = T / "profiles_with.json", T / "profiles_without.json"
    dump_json(with_ident, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                            "identity": {"campus": "东校区", "grade": 2024, "consent_at": None}}])
    dump_json(without_ident, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    args = ["--events", str(ev), "--now", NOW, "--rank", "rules"]
    run(args + ["--profiles", str(with_ident), "--plan", str(T / "plan_a.json")])
    run(args + ["--profiles", str(without_ident), "--plan", str(T / "plan_b.json")])
    a = (T / "plan_a.json").read_text(encoding="utf-8")
    b = (T / "plan_b.json").read_text(encoding="utf-8")
    check("M25", "未授权（consent_at=null）用户跑 --rank rules，结果与无 identity 字段时完全一致", a == b, True)

# ---- P2：反馈写入画像 / push-log / 频控 / 纠错闭环 用例 M26–M37 ----

FEEDBACK = _ext("feedback.py")
CORRECT = _ext("corrections.py")


# M26–M27：feedback.py 写入画像
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-fb", name="竞赛A", tags=["竞赛"], category="比赛")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": "2026-11-16"}])
    r = run_py(FEEDBACK, ["--profiles", str(pf), "--events", str(ev), "--feedback-log", str(fb),
                          "--user", "anon-001", "--event", "evt-fb", "--action", "signup",
                          "--now", NOW])
    lines = fb.read_text(encoding="utf-8").splitlines() if fb.exists() else []
    prof = json.loads(pf.read_text(encoding="utf-8"))[0]
    check("M26", "signup 后 feedback.jsonl 多 1 行，且 interests 该标签 +3",
          (r.returncode, len(lines), round(prof["interests"]["竞赛"], 2)), (0, 1, 4.0))
    check("M27", "signup 后 patterns.updated_at 变为 --now 当天",
          prof.get("updated_at"), NOW)

# M28：30 天半衰期衰减（60 天 → 系数 0.25）
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-fb", name="竞赛A", tags=["竞赛"], category="比赛")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 4.0, "志愿": 4.0}, "muted_tags": [],
                    "updated_at": "2026-09-13"}])   # 距 NOW(2026-11-12) 60 天
    run_py(FEEDBACK, ["--profiles", str(pf), "--events", str(ev), "--feedback-log", str(fb),
                      "--user", "anon-001", "--event", "evt-fb", "--action", "save",
                      "--now", NOW])
    prof = json.loads(pf.read_text(encoding="utf-8"))[0]
    check("M28", "衰减：60 天前权重 4.0 → 乘 0.25 得 1.0（未命中标签只衰减不加分）",
          round(prof["interests"]["志愿"], 2), 1.0)

# M29：clamp 上限 10
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-fb", name="竞赛A", tags=["竞赛"], category="比赛")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 8.0}, "muted_tags": [], "updated_at": NOW}])
    for _ in range(5):
        run_py(FEEDBACK, ["--profiles", str(pf), "--events", str(ev), "--feedback-log", str(fb),
                          "--user", "anon-001", "--event", "evt-fb", "--action", "signup",
                          "--now", NOW])
    prof = json.loads(pf.read_text(encoding="utf-8"))[0]
    check("M29", "clamp：连续 5 次 signup 后该标签权重不超过 10",
          round(prof["interests"]["竞赛"], 2), 10.0)

# M30：unsubscribe_tag 写入 muted_tags，且该类活动不再出现
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, fb = T / "events.json", T / "profiles.json", T / "feedback.jsonl"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-comp", name="竞赛A", tags=["竞赛"], category="比赛"),
        event_base(id="evt-lect", name="讲座A", tags=["讲座"], category="讲座")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛", "讲座"],
                    "interests": {"竞赛": 1.0, "讲座": 1.0}, "muted_tags": [],
                    "updated_at": NOW}])
    run_py(FEEDBACK, ["--profiles", str(pf), "--events", str(ev), "--feedback-log", str(fb),
                      "--user", "anon-001", "--tag", "讲座", "--action", "unsubscribe_tag",
                      "--now", NOW])
    plan = T / "plan.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--plan", str(plan), "--push-log", str(T / "pl.json")])
    push = json.loads(plan.read_text(encoding="utf-8"))["pushes"][0]
    prof = json.loads(pf.read_text(encoding="utf-8"))[0]
    check("M30", "unsubscribe_tag 写入 muted_tags，且讲座类活动被剔除（dropped 有原因）",
          ("讲座" in (prof.get("muted_tags") or []),
           "evt-lect" not in [r["event_id"] for r in push["rank"]],
           "命中屏蔽标签 讲座" in json.dumps(push["dropped"], ensure_ascii=False)),
          (True, True, True))

# M31：push-log 写入且幂等
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-p1", name="竞赛A", tags=["竞赛"], category="比赛")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": NOW}])
    plog = T / "push-log.json"
    args = ["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
            "--push-log", str(plog), "--record-push", "--plan", str(T / "plan.json")]
    run(args)
    first = len(json.loads(plog.read_text(encoding="utf-8"))["sent"])
    run(args)
    second = len(json.loads(plog.read_text(encoding="utf-8"))["sent"])
    check("M31", "首次推送写入 push-log；再跑一次不重复写入（幂等）", (first, second), (1, 1))

# M32：疲劳因子（push-log 命中 → score 低 0.15）
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-f1", name="竞赛A", tags=["竞赛"], category="比赛")]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": NOW}])
    plog = T / "push-log.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--push-log", str(plog), "--record-push", "--plan", str(T / "p1.json")])
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--push-log", str(plog), "--plan", str(T / "p2.json")])
    s1 = json.loads((T / "p1.json").read_text(encoding="utf-8"))["pushes"][0]["rank"][0]["score"]
    s2 = json.loads((T / "p2.json").read_text(encoding="utf-8"))["pushes"][0]["rank"][0]["score"]
    check("M32", "push-log 命中后同条件活动 score 低 0.15", round(s1 - s2, 2), 0.15)

# M33：频控——同类型上限 2
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-c%d" % i, name="竞赛%d" % i, tags=["竞赛"], category="比赛",
                   deadline_iso="2026-11-1%d" % (i + 3)) for i in range(4)]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": NOW}])
    plan = T / "plan.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--limits", "--plan", str(plan), "--push-log", str(T / "pl.json")])
    push = json.loads(plan.read_text(encoding="utf-8"))["pushes"][0]
    reasons = [d["reason"] for d in push["dropped"]]
    check("M33", "频控：4 条同类型候选 → 只入选 2 条，其余 dropped 记「同类型已达上限」",
          (len(push["rank"]), reasons.count("同类型已达上限")), (2, 2))

# M34：频控——每日上限 3
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    cats = ["比赛", "讲座", "志愿", "社团", "其他", "招新"]
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-d%d" % i, name="活动%d" % i, tags=["竞赛"], category=cats[i],
                   deadline_iso="2026-11-1%d" % (i + 3)) for i in range(6)]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": NOW}])
    plan = T / "plan.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--limits", "--plan", str(plan), "--push-log", str(T / "pl.json")])
    push = json.loads(plan.read_text(encoding="utf-8"))["pushes"][0]
    reasons = [d["reason"] for d in push["dropped"]]
    check("M34", "频控：6 条不同类型候选 → 只入选 3 条，其余 dropped 记「超出每日上限」",
          (len(push["rank"]), reasons.count("超出每日上限")), (3, 3))

# M35–M36：纠错闭环——暂停推送且不改内容字段
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, clog = T / "events.json", T / "profiles.json", T / "corrections.jsonl"
    original = event_base(id="evt-corr", name="竞赛B", tags=["竞赛"], category="比赛",
                          deadline_iso="2026-11-15", location="图书馆报告厅",
                          signup="第二课堂系统提交", organizer="计算机学院团委")
    dump_json(ev, {"version": 1, "events": [original]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"],
                    "interests": {"竞赛": 1.0}, "muted_tags": [], "updated_at": NOW}])
    run_py(CORRECT, ["--events", str(ev), "--corrections-log", str(clog),
                     "--event", "evt-corr", "--user", "anon-001", "--field", "deadline",
                     "--claimed", "11月22日 24:00", "--note", "学院通知说延期", "--now", NOW])
    plan = T / "plan.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--rank", "rules",
         "--plan", str(plan), "--push-log", str(T / "pl.json")])
    push = json.loads(plan.read_text(encoding="utf-8"))["pushes"][0]
    after = json.loads(ev.read_text(encoding="utf-8"))["events"][0]
    content_same = all(after.get(k) == original.get(k) for k in
                       ("name", "deadline_iso", "location", "signup", "organizer", "tags", "category"))
    check("M35", "一次纠错 → 该活动被剔除，dropped 记「用户反馈信息有误，待确认」",
          ("evt-corr" not in [r["event_id"] for r in push["rank"]],
           any("用户反馈信息有误" in d["reason"] for d in push["dropped"])),
          (True, True))
    check("M36", "纠错不修改活动内容字段（名称/截止/地点/报名方式/主办方均不变）", content_same, True)

# M37：两个不同用户纠错 → status=disputed
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, clog = T / "events.json", T / "corrections.jsonl"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-corr2", name="竞赛C", tags=["竞赛"], category="比赛")]})
    for uid in ("anon-001", "anon-002"):
        run_py(CORRECT, ["--events", str(ev), "--corrections-log", str(clog),
                         "--event", "evt-corr2", "--user", uid, "--field", "deadline",
                         "--note", "截止日期不对", "--now", NOW])
    after = json.loads(ev.read_text(encoding="utf-8"))["events"][0]
    check("M37", "两个不同用户纠错同一活动 → status=disputed", after.get("status"), "disputed")

# ---- 知识库生命周期与归档 M38–M42 ----

# M38–M39：refresh-status 区分「报名截止」与「活动结束」
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf = T / "events.json", T / "profiles.json"
    dump_json(ev, {"version": 1, "events": [
        event_base(id="evt-closed", name="报名已截止但还没办", deadline_iso="2026-11-10",
                   event_time_iso="2026-11-30"),
        event_base(id="evt-ended", name="活动已经办完", deadline_iso="2026-11-10",
                   event_time_iso="2026-11-11"),
    ]})
    dump_json(pf, [])
    r = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--refresh-status"])
    data = json.loads(ev.read_text(encoding="utf-8"))["events"]
    by_id = {e["id"]: e for e in data}
    check("M38", "报名截止已过但活动未开始 → lifecycle=closed（不是 ended）",
          [by_id["evt-closed"].get("status"), by_id["evt-closed"].get("lifecycle")],
          ["expired", "closed"])
    check("M39", "活动时间已过 → lifecycle=ended",
          [by_id["evt-ended"].get("status"), by_id["evt-ended"].get("lifecycle")],
          ["expired", "ended"])

# M40–M41：归档（移出主库 + 落月分片）与历史查询
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, arch = T / "events.json", T / "profiles.json", T / "archive"
    old = dict(event_base(id="evt-old", name="去年的比赛", deadline_iso="2026-09-01",
                          event_time_iso="2026-09-05"))
    fresh = dict(event_base(id="evt-fresh", name="本月的比赛", deadline_iso="2026-11-10",
                            event_time_iso="2026-11-12"))
    dump_json(ev, {"version": 1, "events": [old, fresh]})
    dump_json(pf, [{"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛"]}])
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--refresh-status",
         "--archive", "--archive-days", "30", "--archive-dir", str(arch)])
    left = [e["id"] for e in json.loads(ev.read_text(encoding="utf-8"))["events"]]
    files = list(arch.glob("events-*.json"))
    archived_ids = [e["id"] for f in files
                    for e in json.loads(f.read_text(encoding="utf-8"))["events"]]
    check("M40", "过期超过 30 天的活动移出主库并按月归档",
          [left, "evt-old" in archived_ids, files[0].name if files else None],
          [["evt-fresh"], True, "events-2026-09.json"])

    plan = T / "plan.json"
    run(["--events", str(ev), "--profiles", str(pf), "--now", NOW, "--history",
         "--user", "anon-001", "--archive-dir", str(arch), "--plan", str(plan)])
    hist = json.loads(plan.read_text(encoding="utf-8"))
    check("M41", "--history 能查到已归档活动（不参与推送）",
          [hist.get("history_mode"), "evt-old" in json.dumps(hist, ensure_ascii=False),
           len(files)],
          [True, True, 1])

# M42：没有日期依据的活动不归档（无法判断过期多久，宁可留在主库）
with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    ev, pf, arch = T / "events.json", T / "profiles.json", T / "archive"
    undated = dict(event_base(id="evt-undated", name="没有时间的活动",
                              deadline_iso=None, event_time_iso=None))
    dump_json(ev, {"version": 1, "events": [undated]})
    dump_json(pf, [])
    r = run(["--events", str(ev), "--profiles", str(pf), "--now", NOW,
             "--archive", "--archive-days", "0", "--archive-dir", str(arch)])
    left = [e["id"] for e in json.loads(ev.read_text(encoding="utf-8"))["events"]]
    check("M42", "无日期依据的活动不归档（留主库，等补日期）",
          [left, list(arch.glob("events-*.json"))], [["evt-undated"], []])

print()
if SKIPPED:
    print(f"共 {TOTAL} 条，全部通过（另有 {len(SKIPPED)} 条依赖工作区 scripts/，单独解压 ZIP 时跳过：{sorted(SKIPPED)}）。"
          if not FAILS else f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}")
else:
    print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)
