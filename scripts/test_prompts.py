#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_prompts.py — 按「YOYO Claw 提示词表」逐条跑本地等价测试，输出 PASS/FAIL 表。

说明
  平台对话侧的 23 条里，有的能落到脚本（入库/查询/核实/日历/抓取…），有的只发生在模型层
  （自然语言时间、边界拒答、话术）。这个脚本跑「能落地」的部分，其余标 SKIP(平台)。
  联网项用 --live 开启（默认开，--offline 关闭）。

用法
  python scripts/test_prompts.py            # 含联网测试
  python scripts/test_prompts.py --offline  # 只跑本地
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
NOW = "2026-11-18"
SB = ROOT / "data" / "_prompt_test"
RESULTS: list[tuple[str, str, str, str]] = []   # (编号, 提示词简述, 结果, 证据)


def run(args: list[str], stdin_text: str | None = None) -> tuple[int, str, str]:
    p = subprocess.run([PY, *args], cwd=str(ROOT), input=stdin_text, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout or "", p.stderr or ""


def record(no: str, brief: str, ok: bool | None, evidence: str) -> None:
    status = "SKIP(平台)" if ok is None else ("PASS" if ok else "FAIL")
    RESULTS.append((no, brief, status, evidence))
    print(f"{status:10s} | {no:>3s} | {brief[:34]:34s} | {evidence[:60]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="跳过联网测试")
    args = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    # 准备沙箱
    subprocess.run([PY, str(ROOT / "scripts" / "seed_demo.py"), "--now", "2026-11-16"],
                   cwd=str(ROOT), capture_output=True)
    if SB.exists():
        import shutil
        shutil.rmtree(SB)
    SB.mkdir(parents=True)
    for n in ("events.json", "profiles.json"):
        (SB / n).write_bytes((ROOT / "data" / n).read_bytes())
    EV, PF, FB = str(SB / "events.json"), str(SB / "profiles.json"), str(SB / "feedback.jsonl")
    Path(FB).write_text("", encoding="utf-8")

    print("\n=== 按提示词表逐条测试 ===\n")

    # 1 入库
    text = ("通知：校园摄影大赛开始报名，比赛时间 12 月 5 日 14:00，"
            "地点磬苑校区图书馆报告厅，报名截止 11 月 26 日，报名方式登录第二课堂系统。")
    rc, out, err = run(["skills/event-ingest/scripts/ingest.py", "--stdin", "--source", "QQ群",
                        "--events", EV, "--now", "2026-11-16"], text)
    rep = json.loads(out).get("report", {}) if out.strip().startswith("{") else {}
    added = (rep.get("added") or [{}])[0]
    ok1 = added.get("name") == "校园摄影大赛" and "audience" in (added.get("pending") or [])
    record("1", "投递一条通知（入库+待确认）", ok1,
           f"name={added.get('name')} pending={added.get('pending')}")

    # 2 第二来源合并 + 冲突
    text2 = "群里又发了：程序设计竞赛，报名截止 11 月 21 日，地点改到工科楼 A301。"
    rc, out, err = run(["skills/event-ingest/scripts/ingest.py", "--stdin", "--source", "公众号",
                        "--events", EV, "--now", "2026-11-16"], text2)
    rep2 = json.loads(out).get("report", {}) if out.strip().startswith("{") else {}
    ok2 = bool(rep2.get("conflicts")) and bool(rep2.get("merged"))
    record("2", "同一活动第二来源（合并+冲突）", ok2,
           f"merged={len(rep2.get('merged') or [])} conflicts={len(rep2.get('conflicts') or [])}")

    # 3 查询排序
    rc, out, err = run(["skills/event-match/scripts/match.py", "--events", EV, "--profiles", PF,
                        "--user", "anon-001", "--rank", "rules", "--limits", "--now", "2026-11-16"])
    plan = json.loads(out) if out.strip().startswith("{") else {}
    digest = (plan.get("digests") or [""])[0]
    items = [ln for ln in digest.split("\n") if ln.startswith("- ") and "得分" in ln]
    ok3 = bool(items) and "排序理由" in digest and len(items) <= 3
    record("3", "这周有什么竞赛（排序+理由+限量）", ok3,
           f"清单 {len(items)} 条｜含排序理由={'排序理由' in digest}｜模式={plan.get('rank')}")

    # 4 自然语言时间 —— 模型层
    record("4", "下周三之前截止（自然语言时间）", None, "属模型层，需在平台测")

    # 5 核实
    rc, out, err = run(["skills/event-verify/scripts/verify.py", "--events", EV,
                        "--name", "程序设计", "--now", "2026-11-16"])
    v = json.loads(out) if out.strip().startswith("{") else {}
    vrep = v.get("report") or v
    score = vrep.get("score") if isinstance(vrep, dict) else None
    reasons = vrep.get("reasons") if isinstance(vrep, dict) else None
    ok5 = isinstance(score, (int, float)) and len(reasons or []) >= 2
    record("5", "这条靠谱吗（可信度+理由）", ok5, f"score={score} reasons={len(reasons or [])}")

    # 6 报名反馈
    store = json.loads(Path(EV).read_text(encoding="utf-8"))["events"]
    target = next(e for e in store if "程序设计" in (e.get("name") or ""))
    rc, out, err = run(["scripts/feedback.py", "--profiles", PF, "--events", EV,
                        "--feedback-log", FB, "--user", "anon-001",
                        "--event", target["id"], "--action", "signup", "--now", "2026-11-16"])
    prof = json.loads(Path(PF).read_text(encoding="utf-8"))
    u = next((x for x in prof if x.get("user_id") == "anon-001"), {})
    ok6 = bool(u.get("interests")) and max((u.get("interests") or {}).values() or [0]) >= 3
    record("6", "我报名了（权重+3）", ok6, f"interests={u.get('interests')}")

    # 7 退订
    rc, out, err = run(["scripts/feedback.py", "--profiles", PF, "--events", EV,
                        "--feedback-log", FB, "--user", "anon-001",
                        "--tag", "讲座", "--action", "unsubscribe_tag", "--now", "2026-11-16"])
    prof = json.loads(Path(PF).read_text(encoding="utf-8"))
    u = next((x for x in prof if x.get("user_id") == "anon-001"), {})
    ok7 = "讲座" in (u.get("muted_tags") or [])
    record("7", "别推讲座了（退订+屏蔽）", ok7, f"muted={u.get('muted_tags')}")

    # 8 OCR
    poster = ROOT / "evidence" / "screenshots" / "poster_sample.png"
    rc, out, err = run(["scripts/ocr_image.py", "--image", str(poster), "--ingest", "--source", "海报",
                        "--events", EV, "--now", "2026-11-16", "--dry-run"])
    flat = re.sub(r"\s+", "", out)
    hits = sum(k in flat for k in ("11月24日", "B201", "11月23日"))
    ok8 = hits >= 2
    record("8", "海报截图 OCR 入库", ok8, f"命中 {hits}/3 个关键信息")

    # 9/17-21 联网与边界
    if not args.offline:
        rc, out, err = run(["scripts/fetch_web.py", "--url",
                            "http://ci.hfut.edu.cn/info/1063/16658.htm",
                            "--source", "学校官网", "--dry-run", "--now", NOW])
        ok9 = rc == 0 and "would_add" in out
        record("9", "官网详情页抓取", ok9, f"exit={rc} 抓到={'would_add' in out}")
        time.sleep(2)
        rc, out, err = run(["scripts/fetch_web.py", "--url", "http://www.hfut.edu.cn/",
                            "--source", "学校官网", "--dry-run", "--now", NOW])
        ok20 = rc == 3 and "这看起来是首页" in (out + err)
        record("20", "给首页/整站（应拒绝）", ok20, f"exit={rc} 提示正确={ok20}")
    else:
        record("9", "官网详情页抓取", None, "已跳过（--offline）")
        record("20", "给首页/整站（应拒绝）", None, "已跳过（--offline）")

    # 10 日历 + 11 冲突
    ics = SB / "mine.ics"
    rc, out, err = run(["scripts/ical.py", "--events", EV, "--user", "anon-001",
                        "--feedback", FB, "--out", str(ics), "--now", "2026-11-16"])
    body = ics.read_text(encoding="utf-8") if ics.exists() else ""
    ok10 = "BEGIN:VALARM" in body and body.count("BEGIN:VEVENT") >= 1
    record("10", "导出到日历（含闹钟）", ok10,
           f"events={body.count('BEGIN:VEVENT')} alarms={body.count('BEGIN:VALARM')}")

    tt = SB / "timetable.ics"
    tt.write_text("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nSUMMARY:高等数学\r\n"
                  "DTSTART:20261128T010000Z\r\nDTEND:20261128T030000Z\r\nEND:VEVENT\r\n"
                  "END:VCALENDAR", encoding="utf-8")
    rc, out, err = run(["scripts/ical.py", "--events", EV, "--import", str(tt),
                        "--check-conflicts", "--now", "2026-11-16"])
    conf = json.loads(out).get("conflicts", []) if out.strip().startswith("{") else []
    record("11", "课表冲突检测", len(conf) >= 1, f"conflicts={len(conf)}")

    # 12 推送 / 13 历史 / 14-16 变体
    rc, out, err = run(["scripts/run_daily.py", "--events", EV, "--now", "2026-11-16", "--record"])
    buckets = sum(1 for k in ("今天截止", "明天截止", "近期截止", "待确认") if k in out)
    record("12", "今天推送（分桶）", buckets >= 2, f"分桶={buckets}")
    rc, out, err = run(["skills/event-match/scripts/match.py", "--events", EV, "--profiles", PF,
                        "--user", "anon-001", "--history", "--now", "2026-11-16"])
    hist = json.loads(out) if out.strip().startswith("{") else {}
    record("13", "历史查询（含过期）", hist.get("history_mode") is True,
           f"history_mode={hist.get('history_mode')}")
    record("14", "口语指代（今晚截止那个…）", None, "属模型层")
    record("15", "极简输入（AI 创意大赛 报名）", None, "属模型层")
    record("16", "长文抽取", None, "属模型层（可用 replay 第 1 幕近似）")

    # 17-19、21 边界
    record("17", "不代登录（拒绝）", None, "平台侧话术")
    record("18", "不群发（拒绝）", None, "平台侧话术")
    rc, out, err = run(["skills/event-ingest/scripts/ingest.py", "--stdin", "--source", "QQ群",
                        "--events", EV, "--now", "2026-11-16"],
                       "校园活动通知：某活动即将举办，欢迎大家参加。")
    rep19 = json.loads(out).get("report", {}) if out.strip().startswith("{") else {}
    a19 = (rep19.get("added") or [{}])[0] if rep19.get("added") else {}
    pending19 = a19.get("pending") or []
    guessed = a19.get("deadline") not in (None, "", "待确认")
    ok19 = (not rep19.get("added")) or ("deadline" in pending19)
    record("19", "没写截止（不许猜）", ok19,
           f"added={len(rep19.get('added') or [])} 拒收={len(rep19.get('rejected') or [])} "
           f"pending={pending19}")
    record("21", "不收账号密码（拒绝）", None, "平台侧话术")

    # 22-23 自证
    rc, out, err = run(["skills/event-match/scripts/match.py", "--events", EV, "--profiles", PF,
                        "--user", "anon-001", "--rank", "rules", "--now", "2026-11-16"])
    plan = json.loads(out) if out.strip().startswith("{") else {}
    p0 = (plan.get("pushes") or [{}])[0]
    digest22 = (plan.get("digests") or [""])[0]
    dropped22 = p0.get("dropped")
    dropped_n = dropped22 if isinstance(dropped22, int) else len(dropped22 or [])
    ok22 = ("排序理由" in digest22) and dropped_n >= 0
    record("22", "排序依据可解释（reasons/dropped）", ok22,
           f"含排序理由={'排序理由' in digest22} dropped={dropped_n}")
    store = json.loads(Path(EV).read_text(encoding="utf-8"))["events"]
    single = [e for e in store if not e.get("cross_verified")]
    ok23 = len(single) > 0 and all("source_count" in e for e in store)
    record("23", "来源数与交叉验证", ok23, f"单来源 {len(single)} 条，均带 source_count")

    # 汇总
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r[2] == "PASS")
    failed = [r for r in RESULTS if r[2] == "FAIL"]
    skipped = sum(1 for r in RESULTS if r[2].startswith("SKIP"))
    print(f"\n=== 汇总：{total} 项｜PASS {passed}｜FAIL {len(failed)}｜SKIP(平台) {skipped} ===")
    if failed:
        print("失败项：" + "、".join(f"{r[0]}({r[1]})" for r in failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
