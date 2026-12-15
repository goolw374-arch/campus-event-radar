#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""profile_identity.py：event-match「身份可选开关」——校区/年级两项的授权写入、查询与撤回。

隐私边界（对应 skills/event-match/references/ranking-rules.md 与根 README「个人信息处理说明」）
  1. 只收集 校区 + 入学年份 两项；本脚本没有学号/姓名/手机号/学院的参数，想写也写不进去。
  2. 默认关闭：不带 --consent 时一个字段都不写。
  3. 校区只接受：东校区/西校区/南校区/北校区；年级只接受 2022–2026 整数；其他值一律拒绝并提示可用取值。
  4. --revoke 整体删除 identity 字段；撤回后的用户与从未授权过的用户在排序里完全等价。
  5. 排序侧（rank.py）只做 +0.05 的并列加分，绝不因为身份不匹配排除任何活动。

用法
  python scripts/profile_identity.py --user anon-001 --campus 东校区 --grade 2024 --consent --now 2026-11-17
  python scripts/profile_identity.py --user anon-001 --revoke
  python scripts/profile_identity.py --user anon-001 --show
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

CAMPUS_OPTIONS = ["东校区", "西校区", "南校区", "北校区"]
GRADE_MIN, GRADE_MAX = 2022, 2026


def force_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover
                pass


def load_profiles(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"[FAIL] profiles 文件不存在：{path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("[FAIL] profiles 文件格式应为 JSON 数组")
    return data


def save_profiles(path: Path, profiles: list[dict]) -> None:
    path.write_text(json.dumps(profiles, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdout()
    ap = argparse.ArgumentParser(description="身份可选开关：写入/查询/撤回 校区+年级（默认关闭）")
    ap.add_argument("--user", required=True, help="匿名 user_id（如 anon-001）")
    ap.add_argument("--profiles", default="data/profiles.json", help="用户偏好文件路径")
    ap.add_argument("--campus", choices=CAMPUS_OPTIONS, default=None, help="校区（只接受四选一）")
    ap.add_argument("--grade", type=int, default=None, help="入学年份（只接受 2022–2026 整数）")
    ap.add_argument("--consent", action="store_true", help="明确授权；不带此参数时不写入任何字段")
    ap.add_argument("--revoke", action="store_true", help="撤回授权并删除 identity 字段")
    ap.add_argument("--show", action="store_true", help="只查看当前 identity 状态")
    ap.add_argument("--now", default=None, help="授权日期（YYYY-MM-DD，测试/复现用）")
    args = ap.parse_args(argv)

    path = Path(args.profiles)
    profiles = load_profiles(path)
    rec = next((p for p in profiles if p.get("user_id") == args.user), None)
    if rec is None:
        known = "、".join(sorted(str(p.get("user_id")) for p in profiles))
        print(f"[FAIL] 用户不存在：{args.user}（现有：{known or '无'}）")
        return 2

    if args.revoke:
        if args.campus or args.grade or args.consent:
            print("[FAIL] --revoke 不能与 --campus/--grade/--consent 同时使用")
            return 2
        removed = rec.pop("identity", None)
        save_profiles(path, profiles)
        print(f"[OK] 已撤回：{args.user} 的 identity 字段已整体删除" + ("（此前未设置）" if removed is None else ""))
        return 0

    if args.show or (not args.campus and not args.grade and not args.consent):
        ident = rec.get("identity") or {}
        if ident.get("consent_at"):
            print(f"{args.user} identity = {json.dumps(ident, ensure_ascii=False)}（已授权，可在排序中 +0.05）")
        else:
            print(f"{args.user} identity = 未设置（功能关闭，不影响任何推送；"
                  f"可用取值：校区 {'/'.join(CAMPUS_OPTIONS)}，年级 {GRADE_MIN}–{GRADE_MAX}）")
        return 0

    if args.grade is not None and not (GRADE_MIN <= args.grade <= GRADE_MAX):
        print(f"[FAIL] 年级必须是 {GRADE_MIN}–{GRADE_MAX} 的整数，收到：{args.grade}")
        return 2

    if not args.consent:
        print("[OK] 未带 --consent：未写入任何 identity 字段（校区/年级只在明确授权后保存）。"
              "如确认要保存，请加 --consent 重跑。")
        return 0

    consent_at = (args.now or dt.date.today().isoformat())[:10]
    rec["identity"] = {"campus": args.campus, "grade": args.grade, "consent_at": consent_at}
    save_profiles(path, profiles)
    print(f"[OK] 已授权并写入 {args.user} identity = {json.dumps(rec['identity'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
