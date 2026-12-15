#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""import_local.py — 把「你自己导出的文件」变成库里的活动（全程不碰任何账号凭证）。

适用：你在浏览器里正常登录智慧安大/教务/第二课堂，把通知页面
  · 另存为 HTML（Ctrl+S）
  · 或打印成 PDF（Ctrl+P → 另存为 PDF）
  · 或直接截图
然后把文件丢进 data/inbox/，跑这一条命令即可入库。

为什么这样最稳：文件在你本机，凭证没离开浏览器；作品也不需要伪造登录。

用法
  python scripts/import_local.py --file data/inbox/智慧安大通知.html --source 智慧安大
  python scripts/import_local.py --file data/inbox/通知.pdf --source 智慧安大 --dry-run
  python scripts/import_local.py --file data/inbox/海报.png --source 智慧安大
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
FETCH = ROOT / "scripts" / "fetch_web.py"
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
OCR = ROOT / "scripts" / "ocr_image.py"

HTML_EXT = {".html", ".htm"}
PDF_EXT = {".pdf"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
TEXT_EXT = {".txt", ".md", ".json"}


def run(cmd: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(ROOT), input=stdin_text, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def pdf_to_text(pdf: Path) -> tuple[bool, str]:
    exe = shutil.which("pdftotext")
    if not exe:
        return False, "未找到 pdftotext（可装 poppler，或直接把正文复制成 .txt）"
    out = Path(tempfile.mkdtemp()) / "notice.txt"
    p = subprocess.run([exe, "-enc", "UTF-8", str(pdf), str(out)], capture_output=True)
    if p.returncode != 0 or not out.exists():
        return False, "pdftotext 转换失败"
    text = out.read_text(encoding="utf-8", errors="replace").strip()
    return (True, text) if text else (False, "PDF 里没抓到文字（可能是图片型 PDF，改用截图 + OCR）")


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="导入你自己导出的文件（HTML / PDF / 图片 / 文本）")
    ap.add_argument("--file", required=True, help="本机文件路径")
    ap.add_argument("--source", default="人工导出", help="来源标签，如 智慧安大 / 教务处 / 第二课堂")
    ap.add_argument("--now", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--events", default="data/events.json")
    args = ap.parse_args(argv)

    path = Path(args.file).expanduser()
    if not path.is_absolute():
        path = (ROOT / path).resolve()      # 相对路径转绝对，file:// 才能用
    if not path.exists():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2
    ext = path.suffix.lower()
    common = ["--source", args.source]
    if args.now:
        common += ["--now", args.now]
    if args.dry_run:
        common += ["--dry-run"]

    if ext in HTML_EXT:
        print(f"== 识别为网页存档：{path.name}（本地解析，无需登录）==")
        r = run([PY, str(FETCH), "--url", path.as_uri(), *common, "--events", args.events])
    elif ext in PDF_EXT:
        print(f"== 识别为 PDF：{path.name}（先转文本）==")
        ok, text = pdf_to_text(path)
        if not ok:
            print(f"⚠️ {text}", file=sys.stderr)
            return 3
        # PDF 里常带导航/页眉（"首页""通知公告"），先按网页同一套规则洗一遍
        sys.path.insert(0, str(ROOT / "scripts"))
        import fetch_web as fw
        text = fw.strip_nav_lines(text)
        r = run([PY, str(INGEST), "--stdin", *common, "--events", args.events], stdin_text=text)
    elif ext in IMG_EXT:
        print(f"== 识别为图片：{path.name}（走系统 OCR）==")
        r = run([PY, str(OCR), "--image", str(path), "--ingest", *common])
    elif ext in TEXT_EXT:
        print(f"== 识别为文本：{path.name} ==")
        r = run([PY, str(INGEST), "--input", str(path), *common, "--events", args.events])
    else:
        print(f"不支持的类型：{ext}（支持 html/pdf/png/jpg/txt/md）", file=sys.stderr)
        return 2

    out = (r.stdout or "").strip()
    print(out if out else "（无输出）")
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
