#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deep_audit.py — 提交前深度体检（文件结构 / 内容一致性 / 排版 / 占位符）

输出：evidence/deep-audit.md，逐项 PASS/WARN/FAIL
"""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUB = ROOT / "提交材料"
SKILLS = ["event-ingest", "event-match", "event-verify", "event-ocr"]
rows: list[tuple[str, str, str]] = []


def rec(level: str, item: str, detail: str = "") -> None:
    rows.append((level, item, detail))


def walk_files(p: Path) -> list[Path]:
    return [x for x in p.rglob("*") if x.is_file()]


# ---------- 1. 顶层结构 ----------
want = {"bot-demo.mp4", "bot-skill-map.md", "README.md", "skills", "evidence"}
have = {x.name for x in SUB.iterdir()}
rec("PASS" if want <= have else "FAIL", "顶层结构", f"缺 {sorted(want - have)}")
extra = sorted(have - want)
rec("WARN" if extra else "PASS", "顶层多余文件", ", ".join(extra) if extra else "无")

# ---------- 2. 占位符 / 未完成标记 ----------
bad_words = ["TODO", "待补录", "占位骨架", "此处省略", "待填写", "FIXME"]
hits = []
for f in walk_files(SUB):
    if f.suffix.lower() in {".md", ".txt", ".py", ".json"}:
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for w in ("TODO", "待补录", "占位骨架", "此处省略", "待填写", "FIXME"):
            if w in t:
                hits.append(f"{f.relative_to(SUB)}: {w}")
rec("PASS" if not hits else "FAIL", "占位符检查", "; ".join(hits[:5]) or "无")

# ---------- 3. ZIP 结构 ----------
zips = sorted((SUB / "skills").glob("*.zip"))
rec("PASS" if len(zips) == 4 else "FAIL", "ZIP 数量", f"{len(zips)}/4")
for z in zips:
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
    tops = {n.split("/")[0] for n in names}
    pyc = [n for n in names if "__pycache__" in n or n.endswith(".pyc")]
    must = ["SKILL.md", "README.md", "SETUP.md", "LICENSE",
            "references/design-note.md", "references/transcripts.md", "tests/run_tests.py"]
    missing = [m for m in must if (f"{z.stem}/{m}" not in names and m not in names)]
    ok = (tops == {z.stem} or "SKILL.md" in names) and not pyc and not missing
    rec("PASS" if ok else "FAIL", f"ZIP {z.name}",
        f"缺 {missing}｜pyc {len(pyc)}" if not ok else f"{len(names)} 个文件")

# ---------- 4. description 字节数 ----------
for s in SKILLS:
    t = (ROOT / "skills" / s / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"description:\s*(.+)", t)
    n = len(m.group(1).strip().encode()) if m else 0
    rec("PASS" if 0 < n <= 512 else "FAIL", f"{s} description", f"{n} 字节")

# ---------- 5. 数字一致性 ----------
numbers_docs = list((SUB / "evidence").glob("*.md")) + [SUB / "README.md", SUB / "bot-skill-map.md"]
stale = []
for f in numbers_docs:
    try:
        t = f.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        continue
    for pat, why in ((r"三个 Skill", "旧口径「三个 Skill」"),
                     (r"3 个 Skill", "旧口径「3 个 Skill」"),
                     (r"2 分 23 秒", "旧时长 2:23"),
                     (r"2 分 30 秒", "旧时长 2:30"),
                     (r"142\.6", "旧秒数 142.6"),
                     (r"150\.1", "旧秒数 150.1")):
        if re.search(pat, t):
            stale.append(f"{f.name}: {why}")
rec("PASS" if not stale else "FAIL", "数字/口径一致", "; ".join(stale[:6]) or "无")

# ---------- 6. 文档内互链 ----------
broken = []
for f in walk_files(SUB):
    if f.suffix.lower() != ".md":
        continue
    t = f.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r"`(evidence/[^`\s]+)`", t):
        target = SUB / m.group(1)
        if not target.exists():
            broken.append(f"{f.name} → {m.group(1)}")
rec("PASS" if not broken else "WARN", "文档互链", "; ".join(broken[:5]) or "无断链")

# ---------- 7. 视频 ----------
vid = SUB / "bot-demo.mp4"
rec("PASS" if vid.exists() else "FAIL", "主视频存在", "%.1f MB" % (vid.stat().st_size / 2**20) if vid.exists() else "缺")
ch = SUB / "evidence" / "channels-demo.mp4"
rec("PASS" if ch.exists() else "WARN", "多通道视频", "存在" if ch.exists() else "缺（非官方必交）")

# ---------- 8. 截图与证据数量 ----------
shots = list((SUB / "evidence").glob("*.png"))
rec("PASS" if len(shots) >= 15 else "WARN", "证据截图", f"{len(shots)} 张")

# ---------- 9. 说明书 PDF ----------
pdf = SUB / "evidence" / "参赛信息表.pdf"
docx = SUB / "evidence" / "参赛信息表.docx"
rec("PASS" if pdf.exists() and docx.exists() else "FAIL", "说明书 docx+pdf",
    f"{'%.0f KB' % (pdf.stat().st_size/1024) if pdf.exists() else '缺 pdf'}"
    f" / {'%.0f KB' % (docx.stat().st_size/1024) if docx.exists() else '缺 docx'}")

# ---------- 10. 输出 ----------
fails = [r for r in rows if r[0] == "FAIL"]
warns = [r for r in rows if r[0] == "WARN"]
md = ["# 提交前深度体检", "", "| 级别 | 项目 | 详情 |", "|---|---|---|"]
md += [f"| {lv} | {it} | {de} |" for lv, it, de in rows]
md += ["", f"**{len(rows)} 项：FAIL {len(fails)}，WARN {len(warns)}**", ""]
(ROOT / "evidence" / "deep-audit.md").write_text("\n".join(md), encoding="utf-8")
for lv, it, de in rows:
    print(f"{lv:5} {it:26} {de}")
print(f"\n合计 {len(rows)} 项｜FAIL {len(fails)}｜WARN {len(warns)}")
raise SystemExit(0 if not fails else 1)
