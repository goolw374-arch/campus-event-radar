#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ocr_backends.py — OCR 引擎适配层：Windows OCR / Tesseract / PaddleOCR / RapidOCR 自动切换。

为什么要有这一层
  单一引擎在真实海报上会翻车：小字、彩色背景、竖排、艺术字。业界做法是「多引擎 + 预处理」，
  谁在就先用谁（Tesseract/PaddleOCR 是成熟方案），都没有再退回 Windows 自带 OCR（零依赖）。

用法
  from ocr_backends import available, recognize, score_text
  names = available()                      # ['windows'] 或 ['tesseract','windows'] …
  text, used = recognize(image_path, prefer="auto")

命令行自检
  python scripts/ocr_backends.py --list
  python scripts/ocr_backends.py --image poster.png
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PS1 = ROOT / "scripts" / "ocr_winrt.ps1"
PS = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")


# ---------------- 引擎实现 ----------------
def _run_windows(image: Path) -> str:
    image = Path(image).resolve()   # WinRT 只认绝对路径
    if not (PS.exists() and PS1.exists()):
        raise RuntimeError("Windows OCR 不可用")
    r = subprocess.run([str(PS), "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(PS1), "-ImagePath", str(image)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not (r.stdout or "").strip():
        raise RuntimeError((r.stderr or r.stdout or "Windows OCR 失败").strip()[:200])
    return r.stdout.strip()


def _run_tesseract(image: Path) -> str:
    exe = shutil.which("tesseract")
    if not exe:
        raise RuntimeError("未安装 tesseract")
    # chi_sim+eng：中英混排海报最常见
    r = subprocess.run([exe, str(image), "stdout", "-l", "chi_sim+eng", "--psm", "6"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not (r.stdout or "").strip():
        raise RuntimeError((r.stderr or "tesseract 失败").strip()[:200])
    return r.stdout.strip()


def _run_paddle(image: Path) -> str:
    from paddleocr import PaddleOCR  # type: ignore
    ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
    res = ocr.ocr(str(image), cls=True)
    lines = []
    for page in res or []:
        for item in page or []:
            try:
                lines.append(item[1][0])
            except Exception:
                continue
    if not lines:
        raise RuntimeError("PaddleOCR 无结果")
    return "\n".join(lines)


def _run_rapid(image: Path) -> str:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore
    engine = RapidOCR()
    res, _ = engine(str(image))
    lines = [x[1] for x in (res or []) if len(x) > 1]
    if not lines:
        raise RuntimeError("RapidOCR 无结果")
    return "\n".join(lines)


ENGINES = {
    "windows": _run_windows,
    "tesseract": _run_tesseract,
    "paddle": _run_paddle,
    "rapid": _run_rapid,
}
# 质量优先顺序：成熟 OCR 引擎 > 系统 OCR
ORDER = ("paddle", "rapid", "tesseract", "windows")


def _probe(module: str, timeout: int = 25) -> bool:
    """在子进程里试导入：onnxruntime 这类库在部分 CPU 上 import 就崩，不能在本进程试探。"""
    try:
        r = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True,
                           timeout=timeout)
        return r.returncode == 0
    except Exception:
        return False


_CACHE: dict[str, bool] = {}


def available() -> list[str]:
    """返回本机可用的引擎（按质量优先级排序）。"""
    ok = []
    if _CACHE.get("windows") is None:
        _CACHE["windows"] = PS.exists() and PS1.exists()
    if _CACHE["windows"]:
        ok.append("windows")
    if "tesseract" not in _CACHE:
        _CACHE["tesseract"] = bool(shutil.which("tesseract"))
    if _CACHE["tesseract"]:
        ok.append("tesseract")
    for name, mod in (("paddle", "paddleocr"), ("rapid", "rapidocr_onnxruntime")):
        if name not in _CACHE:
            import importlib.util
            _CACHE[name] = importlib.util.find_spec(mod) is not None and _probe(mod)
        if _CACHE[name]:
            ok.append(name)
    order = {n: i for i, n in enumerate(ORDER)}
    return sorted(ok, key=lambda n: order.get(n, 99))


# ---------------- 质量评估 ----------------
LABEL_HINTS = ("活动", "讲座", "比赛", "竞赛", "报名", "截止", "时间", "地点",
               "主办", "主讲", "题目", "主题", "面向", "招募", "时间：")


def prepare(image: Path) -> Path:
    """OCR 前的图像处理：铺白底、放大、灰度 + 增强对比，返回绝对路径。

    WinRT OCR 只认绝对路径；透明底/小尺寸/彩色背景是识别失败的主要原因。
    没有 Pillow 时原样返回，不让预处理成为硬依赖。
    """
    image = Path(image).resolve()
    try:
        from PIL import Image, ImageOps
    except Exception:
        return image
    try:
        im = Image.open(image).convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im).convert("RGB")
        w, h = im.size
        if w < 1600:
            scale = min(2.5, 1600 / max(w, 1))
            im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        gray = ImageOps.autocontrast(ImageOps.grayscale(im), cutoff=1)
        import tempfile
        out = Path(tempfile.mkdtemp(prefix="ocrprep-")) / (image.stem + "-prep.jpg")
        gray.save(out, "JPEG", quality=95)
        return out.resolve()
    except Exception:
        return image



# ---------------- 文本归一（OCR 常见错误） ----------------
_NOISE_CHARS = "亻寸饧乀丿丶丨"


def normalize_text(text: str) -> str:
    """把 OCR 的碎字与拆分数字合回来，去掉明显噪声字。

    典型错误：`2026 年 1 1 月 24 日`、`1 4 ： 3 0`、`学 术 讲 座`、行尾混入 `亻 寸`。
    """
    if not text:
        return ""
    s = text.replace("：", ":").replace("（", "(").replace("）", ")")
    # 单个字符之间被空格切开（中文/数字/标点）→ 合起来
    s = re.sub(r"(?<=[\u4e00-\u9fa5\d:、，。；()])\s+(?=[\u4e00-\u9fa5\d:、，。；()])", "", s)
    # 日期里的数字被拆开：1 1 月 → 11 月、2 4 日 → 24 日
    s = re.sub(r"(?<!\d)(\d)\s+(\d)(?=\s*[月日号])", r"\1\2", s)
    # 时间里的数字被拆开：1 4:3 0 / 1 4 : 3 0
    s = re.sub(r"(?<!\d)(\d)\s+(\d)(?=\s*:)", r"\1\2", s)
    s = re.sub(r":\s*(\d)\s+(\d)(?!\d)", r":\1\2", s)
    # 去掉孤立噪声字（只在行首/行尾且前后是空白或标点）
    s = re.sub(r"(?m)^\s*([" + _NOISE_CHARS + r"\s]{1,4})\s*$", "", s)
    # 时间区间：14:30 ． 16:00 → 14:30-16:00
    s = re.sub(r"(\d{1,2}:\d{2})\s*[．.·、~～—–]+\s*(\d{1,2}:\d{2})", r"\1-\2", s)
    # 压缩连续空白
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


# ---------------- 多遍识别 ----------------
def _variants(image: Path) -> list[Path]:
    """多版本预处理：原图 / 去噪锐化 / 自适应二值 / 倾斜校正。

    真实输入常见噪音：模糊失焦、低对比、椒盐噪点、多手压缩、轻微倾斜、截图 UI。
    变体数由 OCR_VARIANTS_MAX 控制（默认 3，越大越准越慢）。
    """
    import os

    import tempfile
    base = Path(image).resolve()
    outdir = Path(tempfile.mkdtemp(prefix="ocrvar-"))
    limit = max(1, int(os.environ.get("OCR_VARIANTS_MAX", "3")))
    outs = [base]
    try:
        from PIL import Image, ImageFilter, ImageOps
    except Exception:
        return outs
    try:
        im = Image.open(base).convert("RGB")
        w, h = im.size
        scale = max(1.0, min(2.0, 1800 / max(w, 1)))
        big = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS) if scale > 1.05 else im
        gray = ImageOps.autocontrast(ImageOps.grayscale(big), cutoff=1)

        # 裁掉顶部/底部近纯色横条（截图状态栏、UI 顶栏），避免噪字入正文
        try:
            import numpy as np
            arr0 = np.asarray(gray)
            hh = arr0.shape[0]
            def _uniform_rows(a):
                n = 0
                for row in a:
                    if row.std() < 8:      # 方差小 = 纯色条
                        n += 1
                    else:
                        break
                return n
            top = _uniform_rows(arr0)
            bot = _uniform_rows(arr0[::-1])
            if 20 < top < hh * 0.25 or 20 < bot < hh * 0.25:
                gray = gray.crop((0, top, gray.width, max(hh - bot, top + 10)))
        except Exception:
            pass

        # A) 去噪 + 锐化：对付模糊与压缩噪点
        a = gray.filter(ImageFilter.MedianFilter(3))
        a = ImageOps.autocontrast(a, cutoff=2).filter(
            ImageFilter.UnsharpMask(radius=2, percent=160, threshold=2))
        pa = outdir / (base.stem + "-a.jpg")
        a.save(pa, "JPEG", quality=95)
        outs.append(pa)

        # B) 自适应二值化：对付光照不均/低对比（局部均值 + 偏移）
        try:
            import numpy as np
            arr = np.asarray(a, dtype=np.int16)
            mean = np.asarray(a.filter(ImageFilter.BoxBlur(15)), dtype=np.int16)
            bw = np.where(arr > mean - 8, 255, 0).astype("uint8")
            pb = outdir / (base.stem + "-b.jpg")
            Image.fromarray(bw).save(pb, "JPEG", quality=95)
            outs.append(pb)
        except Exception:
            pass

        # C) 倾斜校正：±4° 里挑行投影最锐利的
        try:
            import numpy as np
            best, best_score = None, -1.0
            for ang in (-5, -3, -1.5, 1.5, 3, 5):
                cand = gray.rotate(ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
                profile = np.asarray(cand, dtype=np.float32).mean(axis=1)
                score = float(np.var(np.diff(profile)))
                if score > best_score:
                    best, best_score = cand, score
            if best is not None:
                pc = outdir / (base.stem + "-c.jpg")
                best.save(pc, "JPEG", quality=95)
                outs.append(pc)
        except Exception:
            pass
    except Exception:
        pass

    seen, uniq = set(), []
    for p in outs:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(p)
    return uniq[: max(limit, 2)]


def score_text(text: str) -> int:
    """评估 OCR 质量：字段标签 > 日期/时间 > 中文字数（避免"字多但全是噪音"）。

    权重经验：一个「时间/地点/截止」标签比 30 个杂乱汉字更能说明识别成功。
    """
    if not text:
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fa5]", text))
    labels = sum(1 for k in LABEL_HINTS if k in text)
    dates = len(re.findall(r"\d{1,2}\s*月\s*\d{1,2}\s*日", text))
    times = len(re.findall(r"\d{1,2}\s*[:：]\s*\d{2}", text))
    noise = len(re.findall(r"(\d{1,2}:\d{2}|\b5G\b|%|返回|分享|首页|笔记|评论)", text))
    return int(labels * 60 + dates * 40 + times * 25 + cjk * 0.6 - noise * 8)


def recognize(image: Path, prefer: str = "auto") -> tuple[str, str]:
    """识别并返回 (文本, 使用的引擎)。prefer=auto 时按可用优先级取第一个成功的；
    prefer=引擎名时只用它；prefer=all 时全部跑一遍，取分数最高。"""
    image = Path(image).resolve()
    image = prepare(image)
    names = available()
    if prefer not in ("auto", "all"):
        names = [prefer]
    if not names:
        raise RuntimeError("本机没有可用 OCR 引擎")
    if prefer == "all":
        best, best_name, best_score = "", "", -1
        errors = []
        for name in names:
            try:
                txt = ENGINES[name](image)
            except Exception as e:                     # 单引擎失败不影响其它
                errors.append(f"{name}: {e}")
                continue
            s = score_text(txt)
            if s > best_score:
                best, best_name, best_score = txt, name, s
        if not best:
            raise RuntimeError("全部引擎失败：" + "；".join(errors))
        return normalize_text(best), best_name
    # 多遍识别：同一引擎跑多个预处理版本，取质量分最高的结果
    last = None
    for name in names:
        # 先跑所有变体，剔掉「字数明显偏少」的结果（二值化常把整行吃掉），再按分数+字数选优
        cands = []
        for variant in _variants(image):
            try:
                txt = ENGINES[name](variant)
            except Exception as e:
                last = e
                continue
            txt = normalize_text(txt)
            cjk = len(re.findall(r"[\u4e00-\u9fa5]", txt))
            cands.append((txt, score_text(txt), cjk))
        if cands:
            max_cjk = max(c[2] for c in cands)
            keep = [c for c in cands if c[2] >= max_cjk * 0.75]   # 保留内容完整的版本
            best = max(keep, key=lambda c: (c[2], c[1]))   # 先比内容完整度，再比质量分
            return best[0], name
    raise RuntimeError(f"OCR 失败（{names}）：{last}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="OCR 引擎自检")
    ap.add_argument("--list", action="store_true", help="列出可用引擎")
    ap.add_argument("--image", default=None)
    ap.add_argument("--prefer", default="auto", choices=["auto", "all", *ENGINES.keys()])
    args = ap.parse_args(argv)
    if args.list or not args.image:
        names = available()
        print("可用 OCR 引擎（按优先级）：" + ("、".join(names) if names else "无"))
        for n in ENGINES:
            print(f"  {n:10s} {'✅' if n in names else '—'}")
        return 0
    text, used = recognize(Path(args.image), prefer=args.prefer)
    print(f"== 引擎：{used}｜{len(text)} 字｜质量分 {score_text(text)} ==")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
