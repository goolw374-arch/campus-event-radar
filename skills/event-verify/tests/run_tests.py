#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-verify 评测用例（15 条）。直接运行：

  python skills/event-verify/tests/run_tests.py

断言全部针对 scripts/verify.py 的真实行为，不使用 mock。
只读本 Skill 的 tests/fixtures/，不依赖项目内任何运行时数据目录，
也不 import 另两个 Skill 的脚本（三个 Skill 保持解耦）。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

force = lambda: [s.reconfigure(encoding="utf-8", errors="replace") for s in (sys.stdout, sys.stderr) if hasattr(s, "reconfigure")]
force()

HERE = Path(__file__).resolve().parent
# 两种运行位置都要能跑通：
#   ① 项目内：campus-event-radar/skills/event-verify/tests/  → 脚本在 HERE.parent/scripts
#   ② ZIP 单独解压：event-verify/tests/                      → 同上
SKILL_ROOT = HERE.parent
SCRIPTS = SKILL_ROOT / "scripts"
if not (SCRIPTS / "verify.py").exists():
    SCRIPTS = HERE.parents[2] / "skills" / "event-verify" / "scripts"
FIXTURES = HERE / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import verify  # noqa: E402

NOW = dt.date(2026, 11, 16)
FAILS: list[str] = []
TOTAL = 0


def check(case_id: str, title: str, got, want) -> None:
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(case_id)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def deep(r: dict) -> dict:
    return json.loads(json.dumps(r, ensure_ascii=False))


def reason_line(rep: dict, prefix: str) -> str:
    for line in rep["reasons"]:
        if line.startswith(prefix):
            return line
    return ""


F1 = load("record_complete_official.json")     # 完整 + 主办方提交/公众号 + 链接
F2 = load("record_crosspost.json")             # QQ群 + 公众号 双来源，1 项 pending
F3 = load("record_verbal_incomplete.json")     # 口述单来源 + 3 项 pending
F4 = load("record_conflict.json")              # 1 条冲突
F5 = load("record_demo_marker.json")           # source_url 含 DEMO 标记

# 1 来源类型映射表
check("V01", "来源类型映射：主办方提交25/公众号15/QQ群8/转发8/口述5/未知8/组合渠道取最高",
      [verify.source_type_score(s) for s in
       ("主办方提交", "公众号", "QQ群", "转发", "口述", "抖音", "用户口述/转发")],
      [25, 15, 8, 8, 5, 8, 8])

# 2 完整 + 官方来源 + 有链接 → 高分档
rep1 = verify.score_record(F1, NOW)
check("V02", "完整官方记录：score=100 且 level=高",
      (rep1["score"], rep1["level"]), (100, "高"))

# 3 单来源 + 口述 + pending 3 项 → 低档（低或存疑）
rep3 = verify.score_record(F3, NOW)
check("V03", "口述+3 项 pending：score=27，落在低或存疑档",
      (rep3["score"], rep3["level"] in ("低", "存疑")), (27, True))

# 4 两来源一致 + 无冲突 → 高于同数据单来源（差值 = 来源数量分 + 新来源类型分）
two = verify.score_record(F2, NOW)
single_rec = deep(F2)
single_rec["source"] = ["QQ群"]
single = verify.score_record(single_rec, NOW)
check("V04", "两来源 77 vs 单来源 52：差值 25 = 数量分 +10 + 公众号类型分 +15",
      (two["score"] - single["score"], two["score"] > single["score"]), (25, True))

# 5 有 1 条冲突 → 分数恰好减少 10
no_conflict = deep(F4)
no_conflict.pop("conflicts")
with_conflict = verify.score_record(F4, NOW)
without_conflict = verify.score_record(no_conflict, NOW)
check("V05", "1 条冲突恰好 −10（83 → 73）",
      (with_conflict["score"] - without_conflict["score"], without_conflict["score"]),
      (-10, 83))

# 6 source_url 含 DEMO → −30 且理由出现「演示/占位标记」
rep5 = verify.score_record(F5, NOW)
demo_line = reason_line(rep5, "演示/占位标记")
check("V06", "DEMO 标记触发 −30，理由含「演示/占位标记」，score=35",
      (bool(demo_line), demo_line.endswith("-30"), rep5["score"]), (True, True, 35))

# 7 pending 5 项 → 缺失扣分封顶 −24（不是 −30）
five_pending = deep(F3)
five_pending["pending"] = ["deadline", "location", "signup", "audience", "organizer"]
for f in ("audience", "organizer"):
    five_pending[f] = "待确认"
rep_cap_missing = verify.score_record(five_pending, NOW)
miss_line = reason_line(rep_cap_missing, "缺失字段")
check("V07", "pending 5 项封顶 −24：理由含 -24 不含 -30，score=21",
      (miss_line.endswith("-24"), "-30" in miss_line, rep_cap_missing["score"]),
      (True, False, 21))

# 8 conflicts 3 条 → 冲突扣分封顶 −20
three_conflicts = deep(F4)
three_conflicts["conflicts"] = ["a 冲突：x", "b 冲突：y", "c 冲突：z"]
rep_cap_conflict = verify.score_record(three_conflicts, NOW)
conf_line = reason_line(rep_cap_conflict, "冲突：")
check("V08", "3 条冲突封顶 −20：理由含 -20 不含 -30，score=63",
      (conf_line.endswith("-20"), "-30" in conf_line, rep_cap_conflict["score"]),
      (True, False, 63))

# 9 极端残缺记录 → score 截断为 0，不出现负数
extreme = deep(F3)
extreme["pending"] = ["deadline", "location", "signup", "audience", "organizer"]
for f in ("audience", "organizer"):
    extreme[f] = "待确认"
extreme["conflicts"] = ["deadline 冲突：a", "location 冲突：b"]
extreme["raw"] = extreme["raw"] + "\n（本条为演示数据，仅用于测试流程。）"
rep_extreme = verify.score_record(extreme, NOW)
check("V09", "极端残缺：原始分 −29 截断为 0，不出现负数",
      (rep_extreme["score"], rep_extreme["score"] >= 0), (0, True))

# 10 reasons 各项加减分之和 == score − 40（可核对，保证不瞎给分）
sums_ok = []
for f in (F1, F2, F3, F4):
    rep = verify.score_record(f, NOW)
    deltas = [int(m.group(1)) for line in rep["reasons"]
              for m in [re.search(r"([+-]\d+)\s*$", line)] if m]
    sums_ok.append(sum(deltas) == rep["score"] - 40)
check("V10", "4 条样例的 reasons 加减分之和均 == score − 40", sums_ok, [True, True, True, True])

# 11 幂等：同一条记录连续算两次，结果完全一致（函数级 + CLI 级）
again = verify.score_record(F1, NOW)
run = lambda: subprocess.run(
    [sys.executable, str(SCRIPTS / "verify.py"), "--record", str(FIXTURES / "record_demo_marker.json")],
    capture_output=True, text=True, encoding="utf-8")
cli_a, cli_b = run(), run()
check("V11", "幂等：函数级两次一致 + CLI 两次输出一致",
      (json.dumps(rep1, sort_keys=True, ensure_ascii=False) == json.dumps(again, sort_keys=True, ensure_ascii=False),
       cli_a.returncode, cli_a.stdout == cli_b.stdout),
      (True, 0, True))

# 12 独立运行：不依赖另两个 Skill、不依赖项目内运行时数据目录；临时目录内可跑通
verify_src = (SCRIPTS / "verify.py").read_text(encoding="utf-8")
tests_src = Path(__file__).read_text(encoding="utf-8")
no_cross_import = not re.search(r"^\s*(import|from)\s+(ingest|match|render_qq)\b", verify_src, re.M)
RUNTIME_DIR_HINT = "data" + "/"  # 拼出来避免本文件自身被字面量命中
no_runtime_data = (RUNTIME_DIR_HINT not in verify_src) and (RUNTIME_DIR_HINT not in tests_src)
read_only = ("write_text" not in verify_src and "open(" not in verify_src
             and not re.search(r"\b(os\.remove|unlink|rmtree)\b", verify_src))
if os.environ.get("EVENT_VERIFY_TEST_NESTED"):
    isolated_ok = True
else:
    with tempfile.TemporaryDirectory() as tmp:
        copied = Path(tmp) / "event-verify"
        shutil.copytree(SKILL_ROOT, copied, ignore=shutil.ignore_patterns("__pycache__"))
        env = dict(os.environ, EVENT_VERIFY_TEST_NESTED="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, str(copied / "tests" / "run_tests.py")],
                              capture_output=True, text=True, encoding="utf-8", cwd=tmp, env=env)
        isolated_ok = proc.returncode == 0 and "全部通过" in (proc.stdout or "")
check("V12", "独立运行：无另两 Skill 依赖、无运行时数据目录依赖、只读、临时目录内全量用例通过",
      (no_cross_import, no_runtime_data, read_only, isolated_ok), (True, True, True, True))

# 13 分档阈值：≥80 高 / 60–79 中 / 40–59 低 / <40 存疑
check("V13", "分档阈值边界：100/80/79/60/59/40/39/0",
      [verify.level_of(s) for s in (100, 80, 79, 60, 59, 40, 39, 0)],
      ["高", "高", "中", "中", "低", "低", "存疑", "存疑"])

# 14 时间不自洽：deadline_iso 早于今天但 status=active −15；expired 或 --now 提前则不扣
stale = deep(F2)
stale["deadline_iso"] = "2026-11-10"
rep_stale = verify.score_record(stale, NOW)
stale_line = reason_line(rep_stale, "时间不自洽")
expired = deep(stale)
expired["status"] = "expired"
rep_expired = verify.score_record(expired, NOW)
with tempfile.TemporaryDirectory() as tmp:
    rec_file = Path(tmp) / "rec.json"
    rec_file.write_text(json.dumps(stale, ensure_ascii=False), encoding="utf-8")
    cli_now = subprocess.run(
        [sys.executable, str(SCRIPTS / "verify.py"), "--record", str(rec_file), "--now", "2026-11-01"],
        capture_output=True, text=True, encoding="utf-8")
check("V14", "时间不自洽 −15；expired 不扣；--now 2026-11-01 时不扣",
      (stale_line.endswith("-15"), "时间不自洽" in json.dumps(rep_expired, ensure_ascii=False),
       cli_now.returncode, "时间不自洽" in cli_now.stdout),
      (True, False, 0, False))

# 15 CLI：--events + --name 命中；--all 按分数降序；找不到名称退出码 2
with tempfile.TemporaryDirectory() as tmp:
    store_file = Path(tmp) / "store.json"
    store_file.write_text(json.dumps({"version": 1, "events": [F1, F2, F3, F4, F5]},
                                     ensure_ascii=False), encoding="utf-8")
    base_cmd = [sys.executable, str(SCRIPTS / "verify.py"), "--events", str(store_file)]
    by_name = subprocess.run(base_cmd + ["--name", "第十五届校园主持人大赛"],
                             capture_output=True, text=True, encoding="utf-8")
    all_reps = subprocess.run(base_cmd + ["--all"], capture_output=True, text=True, encoding="utf-8")
    missing = subprocess.run(base_cmd + ["--name", "不存在的活动"],
                             capture_output=True, text=True, encoding="utf-8")
    try:
        named = json.loads(by_name.stdout)
        ranked = json.loads(all_reps.stdout)
        scores = [r["score"] for r in ranked]
    except json.JSONDecodeError:
        named, scores = {}, []
check("V15", "CLI：--name 命中记录；--all 输出 5 条且分数降序；未知名退出码 2",
      (by_name.returncode, named.get("name"), all_reps.returncode, len(ranked), scores,
       scores == sorted(scores, reverse=True), missing.returncode),
      (0, "第十五届校园主持人大赛", 0, 5, scores, True, 2))
# V16：--text 输出为纯文本卡（自带临时目录，不依赖库）
with tempfile.TemporaryDirectory() as _td_v16:
    _rec_file = Path(_td_v16) / "single_record.json"
    _rec_file.write_text(json.dumps(F1, ensure_ascii=False), encoding="utf-8")
    _r = subprocess.run([sys.executable, str(SCRIPTS / "verify.py"), "--record", str(_rec_file),
                         "--text"], capture_output=True, text=True, encoding="utf-8")
_txt = _r.stdout or ""
check("V16", "--text 为大白话（无 **、有分数与扣分说明）",
      ["**" not in _txt, "分（满分" in _txt, ("为什么扣分" in _txt or "加分的地方" in _txt)],
      [True, True, True])


print()
if FAILS:
    print(f"失败 {len(FAILS)} 条：{'、'.join(FAILS)}")


if FAILS:
    print(f"共 {TOTAL} 条，{TOTAL - len(FAILS)} 条通过，{len(FAILS)} 条失败。")
    raise SystemExit(1)
print(f"共 {TOTAL} 条，全部通过。")
raise SystemExit(0)
