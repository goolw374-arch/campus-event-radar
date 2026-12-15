#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""redline_audit.py — 只查官方表17 里「缺失=初审不通过」的硬项

1 ZIP(结构/name/无符号链接/≤512MB) 2 SKILL.md 3 README 4 SETUP 5 LICENSE
6 设计说明≤1页 7 对话记录 8 视频≤3min 9 参赛信息表 10 tests(加分)
"""
from __future__ import annotations

import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUB = ROOT / "提交材料"
FFPROBE = r"C:\Tools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin\ffprobe.exe"
SKILLS = ["event-ingest", "event-match", "event-verify", "event-ocr"]
rows: list[tuple[str, str, str]] = []


def rec(ok: bool, item: str, detail: str = "", hard: bool = True) -> None:
    rows.append(("PASS" if ok else ("FAIL" if hard else "WARN"), item, detail))


def main() -> int:
    # ---------- 1. ZIP ----------
    zips = sorted((SUB / "skills").glob("*.zip"))
    rec(len(zips) == 4, "① ZIP 数量=4", f"{len(zips)} 个")
    for z in zips:
        name = z.stem
        size_mb = z.stat().st_size / 2**20
        with zipfile.ZipFile(z) as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
        tops = {n.split("/")[0] for n in names}
        symlinks = [i.filename for i in infos if (i.external_attr >> 16) & 0xA000 == 0xA000]
        fm = ""
        _key = f"{name}/SKILL.md" if f"{name}/SKILL.md" in names else "SKILL.md"
        if _key in names:
            with zipfile.ZipFile(z) as zf:
                fm = zf.read(_key).decode("utf-8", "ignore")
            m = re.search(r"name:\s*(\S+)", fm)
            fm_name = m.group(1).strip() if m else ""
        else:
            fm_name = ""
        # 两种合规布局都可以：SKILL.md 在包根（7.5 口径），或唯一一层同名目录（5.4 口径）
        root_layout = "SKILL.md" in names
        nested_layout = f"{name}/SKILL.md" in names
        only_one_dir = all(n.split("/")[0] == name for n in names)
        layout_ok = (root_layout and not only_one_dir) or (nested_layout and tops == {name})
        has_support = all(d in names for d in ("scripts/", "references/")) or any(
            n.startswith("scripts/") for n in names) and any(n.startswith("references/") for n in names)
        bad_dirs = sorted({n.split("/")[0] for n in names
                           if n.count("/") >= 1 and n.split("/")[0] not in
                           {"scripts", "references", "assets", "templates", "tests",
                            "CHANGELOG.md", "LICENSE", "README.md", "SETUP.md", "SKILL.md", name}
                           and "/" in n}
                          )
        ok = (layout_ok and has_support and not bad_dirs
              and not symlinks and size_mb <= 512 and fm_name == name)
        rec(ok, f"① {z.name}",
            f"{'根布局' if root_layout else '嵌套布局'}｜name={fm_name}｜软链={len(symlinks)}"
            f"｜越界目录={bad_dirs or '无'}｜{size_mb:.2f}MB")

    for s in SKILLS:
        # ---------- 2. SKILL.md ----------
        p = ROOT / "skills" / s / "SKILL.md"
        t = p.read_text(encoding="utf-8")
        m = re.search(r"description:\s*(.+)", t)
        blen = len(m.group(1).strip().encode()) if m else 0
        secs = {k: (k in t) for k in ("边界", "执行步骤", "成功证据", "失败处理")}
        rec(blen > 0 and blen <= 512 and all(secs.values()),
            f"② {s}/SKILL.md",
            f"desc {blen}B｜{ '边界/步骤/成功证据/失败处理=' + str(sum(secs.values())) + '/4'}")

        # ---------- 3. README ----------
        r = (ROOT / "skills" / s / "README.md").read_text(encoding="utf-8")
        ok3 = all(k in r for k in ("适用场景", "不适用场景", "已知限制"))
        rec(ok3, f"③ {s}/README.md", "三节齐全" if ok3 else "缺章节")

        # ---------- 4. SETUP ----------
        st = (ROOT / "skills" / s / "SETUP.md")
        stt = st.read_text(encoding="utf-8") if st.exists() else ""
        ok4 = bool(stt) and "pip install" not in stt and all(
            k in stt for k in ("依赖", "环境", "安装"))
        rec(ok4, f"④ {s}/SETUP.md",
            f"{len(stt)} 字｜含依赖/环境/安装={all(k in stt for k in ('依赖','环境','安装'))}"
            f"｜pip install={'有' if 'pip install' in stt else '无'}")

        # ---------- 5. LICENSE ----------
        lf = ROOT / "skills" / s / "LICENSE"
        lt = lf.read_text(encoding="utf-8", errors="ignore") if lf.exists() else ""
        rec(bool(lt) and "MIT" in lt, f"⑤ {s}/LICENSE", f"{len(lt)} 字｜MIT={'有' if 'MIT' in lt else '无'}")

        # ---------- 6. 设计说明 ≤1 页 ----------
        dn = (ROOT / "skills" / s / "docs" / "design-note.md")
        dnt = dn.read_text(encoding="utf-8") if dn.exists() else ""
        rec(0 < len(dnt) <= 1100 and "本来不会" in dnt,
            f"⑥ {s}/design-note", f"{len(dnt)} 字｜含「本来不会」={'是' if '本来不会' in dnt else '否'}")

        # ---------- 7. 对话记录 ----------
        tr = (ROOT / "skills" / s / "docs" / "transcripts.md")
        trt = tr.read_text(encoding="utf-8") if tr.exists() else ""
        n = len(re.findall(r"## 对话", trt))
        ok7 = 3 <= n <= 5 and "是否触发" in trt and "失败" in trt and "用户输入" in trt
        rec(ok7, f"⑦ {s}/transcripts", f"{n} 条｜是否触发={'是' if '是否触发' in trt else '否'}"
            f"｜失败案例={'是' if '失败' in trt else '否'}")

        # ---------- 10. tests ----------
        tst = (ROOT / "skills" / s / "tests" / "run_tests.py")
        tt = tst.read_text(encoding="utf-8") if tst.exists() else ""
        cnt = len(re.findall(r'check\("', tt))
        rec(cnt >= 10, f"⑩ {s}/tests", f"{cnt} 条（≥10）", hard=False)

    # ---------- 8. 视频 ----------
    v = SUB / "bot-demo.mp4"
    if v.exists():
        d = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(v)], capture_output=True, text=True)
        dur = float((d.stdout or "0").strip() or 0)
        rec(0 < dur <= 180, "⑧ 视频 ≤3 分钟", f"{dur:.1f} 秒")
    else:
        rec(False, "⑧ 视频存在", "缺 bot-demo.mp4")

    # ---------- 9. 参赛信息表 ----------
    from docx import Document
    form = SUB / "evidence" / "参赛信息表.docx"
    if form.exists():
        doc = Document(str(form))
        txt = "\n".join(c.text for tab in doc.tables for r in tab.rows for c in r.cells)
        txt += "\n".join(p.text for p in doc.paragraphs)
        has_name = "活动雷达" in txt
        has_track = "AI研发赛道" in txt or "AI 研发赛道" in txt
        tracks = len(re.findall(r"□\s*(?:AI研发|AI 研发|Bot|Skill)", txt))
        team_ok = "无（本作品团队共" in txt or "团队" in txt
        contact = bool(re.search(r"1[3-9]\d{9}", txt)) or bool(re.search(r"[A-Z]\d{8}", txt))
        rec(has_name and has_track and team_ok and contact,
            "⑨ 参赛信息表",
            f"作品名={has_name}｜赛道={has_track}｜团队={team_ok}｜联系方式={contact}")
    else:
        rec(False, "⑨ 参赛信息表", "缺 docx")

    fails = [r for r in rows if r[0] == "FAIL"]
    warns = [r for r in rows if r[0] == "WARN"]
    md = ["# 初审红线检查（表17 硬项）", "", "| 级别 | 项目 | 详情 |", "|---|---|---|"]
    md += [f"| {lv} | {it} | {de} |" for lv, it, de in rows]
    md += ["", f"**{len(rows)} 项：FAIL {len(fails)}，WARN {len(warns)}**"]
    (ROOT / "evidence" / "redline-audit.md").write_text("\n".join(md), encoding="utf-8")
    for lv, it, de in rows:
        print(f"{lv:5} {it:24} {de}")
    print(f"\n合计 {len(rows)}｜FAIL {len(fails)}｜WARN {len(warns)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
