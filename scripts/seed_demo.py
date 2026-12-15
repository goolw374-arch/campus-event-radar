#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""录屏演示数据准备：把 data/ 重置成一场"有戏"的演示状态。

做的事：
  ① 备份现有 data/events.json + data/profiles.json（带时间戳，可回滚）
  ② 清空活动库，用 examples/demo_sources.json 的 4 条虚构通知灌库
  ③ 再补 1 条"今天 18:00 截止"的虚构通知（让广播有"今天截止"这一桶）
  ④ 把 examples/demo_profiles.json 复制成 data/profiles.json（3 位虚构订阅者）

用法：
    python scripts/seed_demo.py                   # 按今天日期准备
    python scripts/seed_demo.py --now 2026-11-16  # 指定"今天"，便于可复现

注意：演示数据全部虚构；录屏时请在画面上说明"演示数据"。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EXAMPLES = ROOT / "examples"
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"


def force_utf8():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def backup(now: str) -> Path | None:
    bdir = DATA / ("_seed-backup-" + now)
    if not DATA.exists():
        return None
    existed = False
    bdir.mkdir(parents=True, exist_ok=True)
    for name in ("events.json", "profiles.json", "feedback.jsonl", "corrections.jsonl",
                 "push-log.json", "push-plan.json"):
        src = DATA / name
        if src.exists():
            shutil.copy2(src, bdir / name)
            existed = True
    return bdir if existed else None


def reset_runtime_logs() -> list[str]:
    """清掉上一次运行留下的运行时状态，保证演示可复现。

    为什么必须清：push-log 里如果留着旧 event_id，疲劳因子会在下次推送时降分；
    feedback / corrections 残留会让画像与争议状态带上上一轮痕迹。
    """
    removed = []
    for name in ("feedback.jsonl", "corrections.jsonl", "push-log.json",
                 "push-plan.json", "digests.md"):
        f = DATA / name
        if f.exists():
            f.unlink()
            removed.append(name)
    for f in DATA.glob("push-plan*.json"):
        f.unlink()
        if f.name not in removed:
            removed.append(f.name)
    return removed


def run_ingest(args: list[str]) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(INGEST), *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main(argv: list[str] | None = None) -> int:
    force_utf8()
    ap = argparse.ArgumentParser(description="准备录屏演示数据（全部虚构）")
    ap.add_argument("--now", default=None, help="覆盖今天 YYYY-MM-DD")
    ap.add_argument("--reset-profiles", action="store_true",
                    help="连画像一起重置（默认保留现有 profiles.json：兴趣/屏蔽属于用户数据）")
    ap.add_argument("--multi", action="store_true",
                    help="同时加载 3 个虚构画像（用于「不同兴趣收到不同清单」的群广播演示）")
    ap.add_argument("--force", action="store_true",
                    help="库里已有非演示数据时，仍强制清空（会先备份）")
    args = ap.parse_args(argv)
    today = args.now or dt.date.today().isoformat()

    DATA.mkdir(parents=True, exist_ok=True)
    bd = backup(today)
    # 防呆：对比「上次灌种子的清单」，清单之外的事件视为用户数据，需要 --force
    ev_path = DATA / "events.json"
    manifest_path = DATA / ".seed-manifest.json"
    extras = []
    if ev_path.exists() and not getattr(args, "force", False) and manifest_path.exists():
        try:
            cur = json.loads(ev_path.read_text(encoding="utf-8")).get("events") or []
            known = set(json.loads(manifest_path.read_text(encoding="utf-8")).get("ids") or [])
            extras = [e for e in cur if e.get("id") not in known]
        except Exception:
            extras = []
        if extras:
            print("⛔ 拒绝清空：库里已有 %d 条非种子数据（例：%s）"
                  % (len(extras), "、".join((e.get("name") or "")[:12] for e in extras[:3])))
            print("   要重置演示数据请加 --force（会先备份到 data/_seed-backup-*）。")
            return 3

    print("① 备份:", bd if bd else "（原无 data/ 文件，跳过）")
    removed = reset_runtime_logs()
    print("①b 运行时状态已清空:", "、".join(removed) if removed else "（无需清理）")

    # ② 清空活动库
    (DATA / "events.json").write_text(
        json.dumps({"version": 1, "updated_at": None, "events": []}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("② 活动库已清空")

    # ③ 灌入 examples 的 4 条虚构通知
    src = EXAMPLES / "demo_sources.json"
    code, out = run_ingest(["--split", str(src), "--now", today, "--table", str(DATA / "events.md")])
    print("③ 灌入 demo_sources.json EXIT=%d" % code)
    try:
        seeded = json.loads((DATA / "events.json").read_text(encoding="utf-8")).get("events") or []
        (DATA / ".seed-manifest.json").write_text(
            json.dumps({"seeded_at": today, "ids": [e.get("id") for e in seeded]},
                       ensure_ascii=False, indent=1), encoding="utf-8")
        print("③b 已写种子清单：%d 条（下次清空前会据此保护用户数据）" % len(seeded))
    except Exception as e:
        print("③b 种子清单写入失败:", e)
    if code != 0:
        print(out[-800:])
        return 1

    # ③b 再灌入 6 条补充活动（含 1 条已过期、1 条残缺、1 条社团招新）
    extra = EXAMPLES / "demo_sources_extra.json"
    if extra.exists():
        code3, out3 = run_ingest(["--split", str(extra), "--source", "公众号",
                                  "--now", today, "--table", str(DATA / "events.md")])
        print("③b 灌入 demo_sources_extra.json EXIT=%d" % code3)
    # ④ 补一条"今天截止"的虚构通知，让广播有今日桶
    hhmm = (dt.date.fromisoformat(today)).strftime("%m月%d日")
    extra = (
        "【今晚截止】校园 AI 创意大赛初赛报名\n"
        "比赛时间：%s 19:00\n"
        "比赛地点：大学生活动中心 报告厅\n"
        "面向对象：全校本科生\n"
        "报名截止：%s 18:00\n"
        "报名方式：第二课堂系统提交\n"
        "主办单位：校团委\n"
    ) % (hhmm, hhmm)
    tmp = DATA / "_tmp_extra_notice.txt"
    tmp.write_text(extra, encoding="utf-8")
    code2, out2 = run_ingest(["--input", str(tmp), "--source", "公众号",
                              "--now", today, "--table", str(DATA / "events.md")])
    tmp.unlink(missing_ok=True)
    print("④ 追加「今天截止」通知 EXIT=%d" % code2)

    # ⑤ 订阅者
    _existing = DATA / "profiles.json"
    if _existing.exists() and not getattr(args, "reset_profiles", False):
        print("⑤ 画像：保留现有 profiles.json（兴趣/屏蔽是用户数据；要重置加 --reset-profiles）")
        prof = json.loads(_existing.read_text(encoding="utf-8"))
    else:
        prof = json.loads((EXAMPLES / "demo_profiles.json").read_text(encoding="utf-8"))
    # 单画像约定：仅在重置画像时裁剪；保留现有画像时原样不动
    if getattr(args, "reset_profiles", False) and not getattr(args, "multi", False):
        owner = next((u for u in prof if u.get("is_operator")), prof[0] if prof else None)
        prof = [owner] if owner else []
        print("⑤ 画像：1 个主人画像（%s）；要 3 个演示画像加 --multi"
              % (owner.get("user_id") if owner else "无"))
    else:
        print("⑤ 画像：3 个虚构订阅者（--multi，群广播演示）")

    (DATA / "profiles.json").write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    print("⑤ 订阅者已写入 %d 人: %s" % (len(prof), ", ".join(
        "%s(%s)" % (p.get("nickname", p.get("user_id")), "/".join(p.get("tags", []))) for p in prof)))

    # 汇总
    store = json.loads((DATA / "events.json").read_text(encoding="utf-8"))
    evs = store.get("events", [])
    print("\n=== 演示库现状（今天=%s）===" % today)
    for e in evs:
        print("  · %-22s 截止=%-12s 状态=%s 待确认=%s" % (
            e.get("name", "")[:22], e.get("deadline_iso") or "无",
            e.get("status"), ",".join(e.get("pending") or []) or "无"))
    print("  共 %d 条" % len(evs))
    # 全部灌完后重写种子清单（之前只写了第一批，导致后续条目被误判为用户数据）
    try:
        _all = json.loads((DATA / "events.json").read_text(encoding="utf-8")).get("events") or []
        (DATA / ".seed-manifest.json").write_text(
            json.dumps({"seeded_at": today, "ids": [e.get("id") for e in _all]},
                       ensure_ascii=False, indent=1), encoding="utf-8")
        print("⑥ 种子清单已刷新：%d 条" % len(_all))
    except Exception as _e:
        print("⑥ 种子清单刷新失败:", _e)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
