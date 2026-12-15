#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pre_submit_audit.py — 提交前自检（对照官方表17 十项 + 表7 目录 + 7.5 打包）

用法：python scripts/pre_submit_audit.py
输出：证据报告 + 退出码（0=可提交，1=有硬项未过）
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


def rec(level: str, item: str, detail: str) -> None:
    rows.append((level, item, detail))


def main() -> int:
    # 1 ZIP
    zips = sorted(SUB.glob("skills/*.zip"))
    rec("PASS" if len(zips) == 4 else "FAIL", "① Skill ZIP 数量", f"{len(zips)}/4")
    for z in zips:
        size_mb = z.stat().st_size / 1024 / 1024
        with zipfile.ZipFile(z) as zf:
            names = zf.namelist()
        top = {n.split("/")[0] for n in names}
        root_layout = "SKILL.md" in names              # 7.5：SKILL.md 在包根
        nested_layout = top == {z.stem} and f"{z.stem}/SKILL.md" in names
        ok = ((root_layout or nested_layout) and size_mb <= 512
              and not any("__pycache__" in n or n.endswith(".pyc") for n in names))
        rec("PASS" if ok else "FAIL", f"  {z.name}",
            f"{size_mb:.2f} MB｜{'根布局' if root_layout else '嵌套布局'}")

    # 2 SKILL.md
    for s in SKILLS:
        p = ROOT / "skills" / s / "SKILL.md"
        t = p.read_text(encoding="utf-8") if p.exists() else ""
        m = re.search(r"description:\s*(.+)", t)
        blen = len(m.group(1).strip().encode("utf-8")) if m else 0
        need = all(k in t for k in ("边界", "步骤", "成功证据"))
        rec("PASS" if (blen and blen <= 512 and need) else "FAIL",
            f"② {s}/SKILL.md", f"description {blen} 字节｜边界/步骤/成功证据={need}")

    # 3-5 README / SETUP / LICENSE / docs
    for s in SKILLS:
        d = ROOT / "skills" / s
        rd = d / "README.md"
        rt = rd.read_text(encoding="utf-8") if rd.exists() else ""
        ok3 = all(k in rt for k in ("适用场景", "不适用场景", "已知限制"))
        rec("PASS" if ok3 else "FAIL", f"③ {s}/README.md", "三节齐全" if ok3 else "缺章节")
        st = (d / "SETUP.md")
        stt = st.read_text(encoding="utf-8") if st.exists() else ""
        rec("PASS" if (stt and "pip install" not in stt) else "FAIL",
            f"④ {s}/SETUP.md", "存在且未要求 pip install" if stt else "缺失")
        rec("PASS" if (d / "LICENSE").exists() else "FAIL", f"⑤ {s}/LICENSE", "存在")
        dn = d / "docs" / "design-note.md"
        dnt = dn.read_text(encoding="utf-8") if dn.exists() else ""
        rec("PASS" if (dnt and "本来不会" in dnt and len(dnt) <= 1200) else "FAIL",
            f"⑥ {s}/docs/design-note.md", f"{len(dnt)} 字｜含「本来不会」={'本来不会' in dnt}")
        tr = d / "docs" / "transcripts.md"
        trt = tr.read_text(encoding="utf-8") if tr.exists() else ""
        n_dlg = len(re.findall(r"## 对话", trt))
        rec("PASS" if (3 <= n_dlg <= 5 and "是否触发" in trt and "失败" in trt) else "FAIL",
            f"⑦ {s}/docs/transcripts.md", f"{n_dlg} 条｜含是否触发={('是否触发' in trt)}｜含失败={'失败' in trt}")
        tn = len(re.findall(r'check\("', (d / "tests" / "run_tests.py").read_text(encoding="utf-8"))) \
            if (d / "tests" / "run_tests.py").exists() else 0
        rec("PASS" if tn >= 10 else "FAIL", f"⑩ {s}/tests", f"{tn} 条断言（要求 ≥10）")

    # 8 视频
    mp4 = SUB / "bot-demo.mp4"
    rec("PASS" if mp4.exists() else "FAIL", "⑧ bot-demo.mp4", "存在" if mp4.exists() else "未录制（初审不通过项）")

    # 9 参赛信息表
    cands = [Path(r"C:\Users\Administrator\Desktop\AI研发赛道参赛信息及作品说明表-最终提交.docx"),
             Path(r"C:\Users\Administrator\Pictures\AI研发赛道参赛信息及作品说明表-最终提交.docx"),
             SUB / "evidence" / "AI研发赛道参赛信息及作品说明表-最终提交.docx"]
    form = next((c for c in cands if c.exists()), None)
    rec("PASS" if form else "FAIL", "⑨ 参赛信息表",
        (form.parent.name + "/" + form.name) if form else "三处都没找到")

    # 表7 目录
    want = {"bot-skill-map.md", "README.md", "skills", "evidence"}
    have = {p.name for p in SUB.iterdir()}
    rec("PASS" if want <= have else "FAIL", "表7 目录结构",
        f"缺 {sorted(want - have) or '无'}｜多 {sorted(have - want - {'bot-demo.mp4'}) or '无'}")

    fails = [r for r in rows if r[0] == "FAIL"]
    report = ["# 提交前自检报告", "", "| 级别 | 项目 | 详情 |", "|---|---|---|"]
    report += [f"| {lv} | {it} | {de} |" for lv, it, de in rows]
    report += ["", f"**汇总：{len(rows)} 项检查，FAIL {len(fails)} 项。**"]
    out = ROOT / "evidence" / "pre-submit-audit.md"
    out.write_text("\n".join(report) + "\n", encoding="utf-8")

    print("\n".join(f"{lv:4} {it:34} {de}" for lv, it, de in rows))
    print(f"\n汇总：{len(rows)} 项，FAIL {len(fails)} 项 → {out}")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
