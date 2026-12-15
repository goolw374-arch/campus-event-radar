#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 skills/ 下每个 Skill 单独打包成 ZIP（赛事提交用）。

  python scripts/package_skills.py            # 输出 dist/skills/event-ingest.zip 等
  python scripts/package_skills.py --check    # 只校验必交文件齐不齐，不打包

规则（对应 AGENTS.md 12.3）：
  - ZIP 根目录就是 Skill 目录，目录名必须与 SKILL.md 里的 name 一致；
  - 排除 __pycache__ 、.venv 、data/ 、*.pyc；
  - 必交文件缺失 → 直接报错退出，不产出半成品 ZIP。
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

REQUIRED = ["SKILL.md", "README.md", "SETUP.md", "LICENSE", "docs/design-note.md", "docs/transcripts.md"]
EXCLUDE_DIRS = {"__pycache__", ".venv", "data", "dist", ".git"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def skill_name(skill_dir: Path) -> str:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"^name:\s*(\S+)\s*$", text, re.M)
    return m.group(1) if m else ""


def version_of(skill_dir: Path) -> str:
    m = re.search(r"^version:\s*(\S+)\s*$", (skill_dir / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "(未声明)"


def check_skill(skill_dir: Path) -> list[str]:
    problems = []
    name = skill_name(skill_dir)
    if not name:
        problems.append("SKILL.md 缺少 name: 字段")
    elif name != skill_dir.name:
        problems.append(f"SKILL.md 的 name={name} 与目录名 {skill_dir.name} 不一致（ZIP 根目录必须等于 name）")
    for rel in REQUIRED:
        f = skill_dir / rel
        if not f.exists():
            problems.append(f"必交文件缺失：{rel}")
        elif f.suffix == ".md" and len(f.read_text(encoding="utf-8").strip()) < 80:
            problems.append(f"内容过短，疑似占位：{rel}")
    setup = (skill_dir / "SETUP.md").read_text(encoding="utf-8").lower()
    if re.search(r"pip install|requirements\.txt", setup):
        problems.append("SETUP.md 里出现 pip install / requirements.txt（赛事不允许运行时安装依赖）")
    tests = skill_dir / "tests"
    if tests.exists():
        n = len(list(tests.rglob("*.py")))
        cases = 0
        for py in tests.rglob("*.py"):
            cases += len(re.findall(r'(?:check|contains)\(\s*["\']([A-Z]\d+[a-z]?)["\']', py.read_text(encoding="utf-8")))
        if cases and cases < 10:
            problems.append(f"tests/ 只有 {cases} 条带编号用例，加分项要求 ≥10")
    return problems


def pack(skill_dir: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{skill_dir.name}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(skill_dir.rglob("*")):
            if any(part in EXCLUDE_DIRS for part in p.relative_to(skill_dir).parts):
                continue
            if p.is_dir() or p.suffix in EXCLUDE_SUFFIX:
                continue
            zf.write(p, arcname=str(Path(skill_dir.name) / p.relative_to(skill_dir)))
    return zip_path


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验，不打包")
    ap.add_argument("--out", default=str(root / "dist" / "skills"))
    args = ap.parse_args(argv)

    bad = 0
    for skill_dir in sorted((root / "skills").iterdir()):
        if not (skill_dir.is_dir() and (skill_dir / "SKILL.md").exists()):
            continue
        problems = check_skill(skill_dir)
        for pr in problems:
            print(f"[FAIL] {skill_dir.name}: {pr}")
            bad += 1
        if not args.check and not problems:
            zp = pack(skill_dir, Path(args.out))
            print(f"[OK] {skill_dir.name} v{version_of(skill_dir)} → {zp.relative_to(root)} "
                  f"（{len(zipfile.ZipFile(zp).namelist())} 个文件，{zp.stat().st_size/1024:.1f} KB）")
        elif not problems:
            print(f"[OK] {skill_dir.name} 必交文件齐备（version {version_of(skill_dir)}）")
    print("\n校验未通过项：" + str(bad) if bad else "\n全部 Skill 校验通过。")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
