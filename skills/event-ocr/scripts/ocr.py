#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ocr_image.py：对图片海报做 OCR，转成可入库的文本（零第三方 Python 依赖）。

为什么需要它
  很多学院的活动通知不是文字，而是一张海报图（例：安徽财经大学法学院讲座通知，
  页面可见文本只有 238 字，正文全在 jpg 里）。抓取能拿到图片，但拿不到文字。

怎么实现（不装任何东西）
  1. 优先用 Windows 内置 OCR（Windows.Media.Ocr，系统自带，支持中文）——见 scripts/ocr_winrt.ps1
  2. 若有 tesseract 可执行文件，也可作为备选
  3. 都没有时，明确报错并提示改用「让 Agent 读图」或人工粘贴，不静默失败

用法
  python scripts/ocr_image.py --image poster.jpg
  python scripts/ocr_image.py --url "https://.../poster.jpg" --source "学校官网" --ingest --now 2026-11-17

输出
  默认打印清洗后的文本；--ingest 时把文本交给 event-ingest 入库（默认 --dry-run 可加）。
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

def _find_project_root() -> Path:
    """项目内：skills/event-ocr/scripts/ → 上溯找含 skills/ 的目录；
    独立解压：event-ocr/scripts/ → 找不到就返回自身父目录（此时只能识别，不入库）。"""
    here = Path(__file__).resolve()
    for up in here.parents:
        if (up / "skills").is_dir():
            return up
    return here.parents[1]


ROOT = _find_project_root()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ocr_backends  # noqa: E402
OCR_PS1 = Path(__file__).resolve().parent / "ocr_winrt.ps1"
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
if not INGEST.exists():
    INGEST = None   # 独立解压时没有 event-ingest，只能识别不入库
UA = "campus-event-radar-fetcher/0.1 (public-pages-only; complies-with-robots)"

CJK = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
SPACE_BETWEEN_CJK = re.compile(r"(?<=[%s])\s+(?=[%s])" % (CJK, CJK))



def denoise_lines(text: str) -> str:
    """清洗截图噪音：**不整行丢弃**，而是砍掉第一个字段标签之前的 UI 垃圾。

    典型噪音：状态栏「2384G 5G 14:30」、导航「一讲座来一首页二」、按钮「分享/收藏」。
    这些常与真实内容粘在同一行（如「…一首页二亻题目：历史的四重奏…」），
    整行删会把题目一起删掉，所以只保留标签及其后的内容。
    """
    LABELS = ("题目", "主题", "讲座题目", "讲座时间", "活动时间", "报告时间", "举办时间",
              "时间", "地点", "主讲人", "报告人", "主办单位", "承办单位", "主办", "承办",
              "报名截止", "报名方式", "面向对象", "面向人群", "主讲内容", "讲座简介")
    label_re = re.compile("|".join(LABELS))
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        m = label_re.search(s)
        if m and m.start() > 0:
            prefix = s[:m.start()].strip()
            # 前缀若是标题（含活动关键词、且没有 UI 噪音），保留并断开；否则当垃圾丢掉
            is_title = (len(re.findall(r"[\u4e00-\u9fa5]", prefix)) >= 4
                        and any(k in prefix for k in ("讲座", "论坛", "大赛", "竞赛", "沙龙",
                                                      "招募", "招新", "活动", "培训", "音乐会", "比赛"))
                        and not re.search(r"(首页|返回|分享|收藏|举报|阅读原文|扫码|长按|[0-9]{2}%|4G|5G)", prefix))
            s = (prefix + "\n" + s[m.start():]) if is_title else s[m.start():]
        elif m:
            s = s[m.start():]
        else:
            # 没有标签：纯噪音行（状态栏 / 按钮 / 极短符号）直接丢
            if re.match(r"^[\d\s:：.·%]+$", s):
                continue
            if len(s) <= 4 and not re.search(r"[\u4e00-\u9fa5]{2,}", s):
                continue
        # 行尾残留的图标字（单个字母/符号）
        s = re.sub(r"[\s　]*[A-Za-z]?\d{0,3}$", "", s) if len(s) < 12 else s
        if s:
            out.append(s)
    text = "\n".join(out)
    # 「14：30 ． 16：00」→「14:30-16:00」
    text = re.sub(r"(\d{1,2})\s*[:：]\s*(\d{2})\s*[．.·、~～—–-]+\s*(\d{1,2})\s*[:：]\s*(\d{2})",
                  r"\1:\2-\3:\4", text)
    return text


def despace_cjk(text: str) -> str:
    """OCR 常把每个汉字识别成独立 token（"讲 座 时 间"），这里把汉字/中文标点之间的空格去掉。"""
    t = text.replace("\u3000", " ")
    prev = None
    while prev != t:          # 反复清理，处理「讲 座 时间」这种混合情况
        prev = t
        t = SPACE_BETWEEN_CJK.sub("", t)
    # 中文标点后面紧跟数字/字母时也会留空格（"时间： 2026"），一并清掉
    t = re.sub(r"(?<=[：:，。、；;！？])\s+(?=[0-9A-Za-z\u4e00-\u9fff])", "", t)
    t = re.sub(r"(?<=\d)\s+(?=\d)", "", t)      # "1 1 月" → "11 月"
    t = re.sub(r"(?<=\d)\s+(?=[年月日时分点])", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    return t.strip()


# OCR 常把整张海报识别成一大段；这些标签前补换行，ingest 才能逐字段抽取
FIELD_LABELS = ("讲座时间", "活动时间", "报告时间", "举办时间", "论坛时间", "题目", "主题",
                "讲座地点", "活动地点", "报告地点", "论坛地点", "地点", "时间",
                "主讲人", "报告人", "主持人",
                "主办单位", "承办单位", "主办", "承办",
                "报名截止", "报名方式", "面向对象", "面向人群", "参加方式")
# 通知正文的常见开头：在它们前面断行，避免标题和正文粘成一句
BODY_STARTERS = ("各学院", "各部门", "各单位", "各班级", "全体同学", "同学们", "全校师生",
                 "为进一步", "为深入", "为推进", "为贯彻", "为落实", "根据", "按照", "现将")
TITLE_HINT = re.compile(r"(大讲堂|讲坛|讲座|论坛|沙龙|竞赛|大赛|招募|招新|活动|会议|研讨会)")
# 地名/机构名常见的收尾词：用于剪掉 OCR 在行尾产生的噪声（如"报告厅汀巾且"）
PLACE_TAIL = re.compile(r"(报告厅|会议室|教室|多功能厅|学术厅|体育馆|图书馆|活动中心|"
                        r"教学楼|实验楼|楼|厅|室|场|馆|中心|校区|门口)")
ORG_TAIL = re.compile(r"(学院|学校|大学|协会|委员会|团委|学生会|中心|处|办公室|部|会)")
KEEP_CHARS = re.compile(r"[^\u4e00-\u9fffA-Za-z0-9（）：:、，。．\-/%％·\s]")


def _trim_to_last(text: str, pattern: re.Pattern) -> str:
    """从行尾往回找最后一个"合理结尾词"，剪掉其后 OCR 噪声。找不到就原样返回。"""
    matches = list(pattern.finditer(text))
    if not matches:
        return text
    end = matches[-1].end()
    return text[:end].strip() if end < len(text) else text


def clean_ocr_line(text: str) -> str:
    """去掉 OCR 噪声符号（@ 《 等）与行首行尾的杂字。"""
    t = KEEP_CHARS.sub("", text)
    t = t.strip(" 《》【】[]()（）-—_·、，。．:：")
    return t


def _clean_title(head: str) -> str:
    """从 OCR 首行里挑出活动名：优先从"大讲堂/讲座/论坛…"这类词附近开始。"""
    h = clean_ocr_line(head)
    m = TITLE_HINT.search(h)
    if m:
        start = max(0, m.start() - 6)
        # 向前回溯时只允许跨过汉字，遇到符号就停
        while start > 0 and not re.match(r"[\u4e00-\u9fff]", h[start]):
            start += 1
        h = h[start:]
    h = re.sub(r"^[0-9A-Za-z@·\-_]+", "", h).strip()
    return h



SCHOOL_TAIL = re.compile(
    r"(?:安徽大学|合肥工业大学|中国科学技术大学|安徽财经大学|安徽农业大学|安徽医科大学|"
    r"安徽建筑大学|合肥大学|安徽师范大学|合肥师范学院)[。．·,，、]?$")


def _strip_school_tail(title: str) -> str:
    """反复去掉标题尾部的「校名 + 标点」，例如「…机器人安徽大学。」→「…机器人」。"""
    t = (title or "").strip()
    for _ in range(3):
        new = SCHOOL_TAIL.sub("", t).strip(" 。．.,，、;；:：")
        if new == t or not new:
            break
        t = new
    return t


def structure_text(text: str, override_title: str | None = None) -> str:
    """把 OCR 的一整段切成「活动名称 + 逐字段」两段式，便于 ingest 抽取。

    override_title：用页面 <title> 覆盖 OCR 首行——OCR 首行常混入装饰字，
    而页面标题通常是干净的活动名。
    只在识别到字段标签时才处理；切不出标题就原样返回，不做推测。
    """
    text = denoise_lines(text)
    t = despace_cjk(text)
    t = re.sub(r"[：:]\s*", "：", t)          # 全角/半角冒号统一，去掉冒号后的空格
    for lab in sorted(FIELD_LABELS, key=len, reverse=True):
        t = re.sub(r"(?<!^)(?<![\n])" + re.escape(lab), "\n" + lab, t)
    # 标题与正文粘连时，在常见正文起手词前断行
    for word in BODY_STARTERS:
        t = re.sub(r"(?<!^)(?<![\n])" + word, "\n" + word, t, count=1)
    lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
    if not lines:
        return text
    # 标签单独占一行（如「讲座时间」/「地点」）时，把下一行的值并回来
    merged: list[str] = []
    i = 0
    while i < len(lines):
        cur = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if cur in FIELD_LABELS and nxt and not any(nxt.startswith(x) for x in FIELD_LABELS):
            merged.append(f"{cur}：{nxt}")
            i += 2
            continue
        if cur in ("讲座", "活动", "会议", "报告") and nxt.startswith(("地点", "时间")):
            merged.append(cur + nxt)
            i += 2
            continue
        merged.append(cur)
        i += 1
    lines = merged
    # 标签后缺冒号时补上（OCR 常把冒号吃掉或放到行尾）
    fixed = []
    for ln in lines:
        m = re.match(r'^(讲座时间|讲座地点|活动时间|活动地点|报名截止|报名方式|'
                     r'主讲人|主办单位|承办单位|面向人群|面向对象|地点|时间)(?!：)(.+)$', ln)
        fixed.append(m.group(1) + '：' + m.group(2).lstrip('：: ') if m else ln)
    lines = fixed
    # 逐行清理：地点剪到场所收尾词、主办/主讲剪到机构收尾词，其余只去杂符
    cleaned = []
    for ln in lines:
        if re.match(r"^(讲座|活动|报告|论坛)?地点", ln):
            ln = re.sub(r"^(地点)：", "地点：", ln)
            head, _, body = ln.partition("：")
            ln = head + "：" + _trim_to_last(clean_ocr_line(body), PLACE_TAIL)
        elif re.match(r"^主讲人：(简介|介绍)", ln):
            continue                              # 「主讲人：简介：…」是简介段，不是主讲人姓名
        elif re.match(r"^(主办单位|承办单位|主办|承办|主讲人|报告人)", ln):
            head, _, body = ln.partition("：")
            ln = (head + "：" + _trim_to_last(clean_ocr_line(body), ORG_TAIL)) if body else clean_ocr_line(ln)
        else:
            ln = clean_ocr_line(ln)
        if ln:
            cleaned.append(ln)
    lines = cleaned
    if not lines:
        return text
    head = lines[0]
    if override_title:
        lines.insert(0, "活动名称：" + override_title)
        head = lines[0]
    # 「题目：」「主题：」比 OCR 首行干净得多（首行常混入导航/装饰字），优先用它当名称
    题目行 = next((ln for ln in lines if ln.startswith(("题目：", "主题：", "讲座题目："))), "")
    if 题目行 and not override_title:
        title = _clean_title(题目行.split("：", 1)[1])
        lines = [ln for ln in lines if ln is not 题目行 and ln != 题目行]
        lines.insert(0, "活动名称：" + title)
        return "\n".join(lines)
    if head.startswith(tuple(FIELD_LABELS)):
        return "\n".join(lines)                  # 没有标题行，别硬造
    title = _clean_title(override_title) if override_title else _clean_title(head)

    # 标题常把主办单位粘在后面（"…机器人安徽大学．人工智能学院"）：在间隔符/机构名处截断
    # 去掉粘在标题末尾的主办单位：先按间隔符切，再去已知校名，最后做短后缀兜底
    title = re.split(r"[．·]", title)[0].strip()
    title = re.sub(
        r"(?:安徽大学|合肥工业大学|中国科学技术大学|安徽财经大学|安徽农业大学|"
        r"安徽医科大学|安徽建筑大学|合肥学院)(?:[．·].*)?$", "", title).strip()
    if len(title) > 14:
        title = re.sub(r"[\u4e00-\u9fff]{2,4}(?:大学|学院)[。．·,，]?$", "", title).strip()
    title = title.rstrip("。．.,，、;；")   # OCR 常在标题末尾多出句号
    if len(title) > 60:
        title = re.split(r"[。；;]", title)[0][:60]
    # 标题兜底：head 若是字段标签（如「讲座时间：…」），改找含活动关键词的行
    if any(title.startswith(lab) for lab in FIELD_LABELS):
        for cand in lines:
            if any(k in cand for k in ("讲座", "论坛", "大赛", "竞赛", "招募", "招新", "沙龙", "活动")) \
                    and not any(cand.startswith(lab) for lab in FIELD_LABELS):
                title = _clean_title(cand)
                break

    title = _strip_school_tail(title)
    lines[0] = "活动名称：" + title
    return "\n".join(lines)


def ocr_with_windows(image: Path) -> tuple[bool, str]:
    """识别图片文字。走多引擎适配层（Windows OCR / Tesseract / PaddleOCR / RapidOCR）。

    返回 (是否成功, 文本或错误信息)。引擎与预处理都在 ocr_backends 里，这里只做兜底。
    """
    try:
        text, used = ocr_backends.recognize(Path(image), prefer="auto")
        if text.strip():
            return True, text
        return False, "OCR 无结果（引擎：%s）" % used
    except Exception as e:
        return False, str(e)[:300]


def ocr_with_tesseract(image: Path) -> tuple[bool, str]:
    exe = shutil.which("tesseract")
    if not exe:
        return False, "未找到 tesseract"
    r = subprocess.run([exe, str(image), "stdout", "-l", "chi_sim+eng"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not (r.stdout or "").strip():
        return False, "tesseract 执行失败：" + (r.stderr or "")[:200]
    return True, r.stdout


def normalize_image(image: Path) -> Path:
    """统一转成「白底 RGB 的 JPEG」再喂给 OCR：WinRT 对 PNG/带透明通道的图不稳定。"""
    try:
        from PIL import Image  # Pillow 只在有它时用；没有就原图直上
    except Exception:
        return image
    try:
        im = Image.open(image)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        tmp = Path(tempfile.mkdtemp()) / (image.stem + "_ocr.jpg")
        im.save(tmp, "JPEG", quality=92)
        return tmp
    except Exception:
        return image


def ocr_image(image: Path, engine: str = "auto") -> tuple[bool, str]:
    """按引擎顺序尝试 OCR，返回 (成功?, 文本或错误)。"""
    image = normalize_image(image)
    engines = {"auto": [("windows", ocr_with_windows), ("tesseract", ocr_with_tesseract)],
               "windows": [("windows", ocr_with_windows)],
               "tesseract": [("tesseract", ocr_with_tesseract)]}[engine]
    errors = []
    for name, fn in engines:
        ok, out = fn(image)
        if ok:
            return True, despace_cjk(out)
        errors.append("%s: %s" % (name, out))
    return False, "；".join(errors)


def download(url: str) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    suffix = ".jpg" if b"\xff\xd8" in data[:8] else ".png"
    tmp = Path(tempfile.mkdtemp()) / ("poster" + suffix)
    tmp.write_bytes(data)
    return tmp


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="图片海报 OCR → 可入库文本（零第三方 Python 依赖）")
    g = ap.add_mutually_exclusive_group(required=False)
    g.add_argument("--image", help="本地图片路径")
    g.add_argument("--url", help="图片 URL（自动下载）")
    ap.add_argument("--list-backends", action="store_true",
                    help="列出本机可用的 OCR 引擎后退出")
    ap.add_argument("--engine", choices=["auto", "windows", "tesseract"], default="auto")
    ap.add_argument("--ingest", action="store_true", help="把 OCR 文本交给 event-ingest 入库")
    ap.add_argument("--dry-run", action="store_true", help="配合 --ingest：只打印抽取结果，不写库")
    ap.add_argument("--source", default="学校官网")
    ap.add_argument("--source-url", default=None)
    ap.add_argument("--title", default=None,
                    help="用页面标题覆盖 OCR 首行作为活动名（页面 <title> 通常比 OCR 干净）")
    ap.add_argument("--now", default=None)
    ap.add_argument("--events", default=None, help="入库到指定活动库（默认 data/events.json）")
    args = ap.parse_args(argv)

    if getattr(args, "list_backends", False):
        names = ocr_backends.available()
        print("可用 OCR 引擎（按优先级）：" + ("、".join(names) if names else "无"))
        for n in ocr_backends.ENGINES:
            print("  %-10s %s" % (n, "✅" if n in names else "—"))
        return 0

    image = download(args.url) if args.url else Path(args.image or "")
    if not args.image and not args.url:
        ap.error("需要 --image 或 --url（或先用 --list-backends 看引擎）")
    if not image.exists():
        print("图片不存在：%s" % image, file=sys.stderr)
        return 2
    ok, out = ocr_image(image, args.engine)
    if not ok:
        print("⚠️ OCR 不可用：" + out, file=sys.stderr)
        print("   替代方案：① 让 Agent（多模态）读这张图转文字；② 人工粘贴正文。", file=sys.stderr)
        return 3

    out = structure_text(out, override_title=args.title)
    print("== OCR 结果（%d 字）==" % len(out))
    print(out)
    if not args.ingest:
        return 0

    items = [{"text": out, "source": args.source, "source_url": args.source_url or args.url}]
    tmp = Path(tempfile.mkdtemp()) / "ocr_items.json"
    import json
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(INGEST), "--split", str(tmp), "--source", args.source]
    if args.source_url or args.url:
        cmd += ["--source-url", args.source_url or args.url]
    if args.now:
        cmd += ["--now", args.now]
    if args.events:
        cmd += ["--events", args.events]
    if args.dry_run:
        cmd += ["--dry-run"]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout)
    if r.stderr.strip():
        print(r.stderr, file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
