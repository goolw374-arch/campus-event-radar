#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开网页活动采集适配器（零第三方依赖，只用标准库）。

只抓**公开网页**（学校官网「通知公告 / 校园活动」这类不需要登录的页面），
抓取后转成纯文本，交给 event-ingest 抽取、去重、入库。每条记录带 `source_url`，
可回源人工核对——这就是「可验证」。

合规边界（与 AGENTS.md 硬底线一致）：
- 只抓公开页面：不登录、不绕过验证码/风控、不撞反爬；
- 遵守 robots.txt（尽力而为，失败不阻断但会打印提示）；
- 限频：批量抓列表详情时每次间隔 1 秒；
- 只抽取事实字段，不整篇转载；原始链接保留在 source_url。

用法
  # ① 单页：抓一个活动详情页，先 dry-run 看抽到啥（不写库）
  python scripts/fetch_web.py --url "https://example.edu.cn/xshd/123.htm" \
      --source "学校官网" --dry-run
  # ② 确认无误后真正入库
  python scripts/fetch_web.py --url "https://example.edu.cn/xshd/123.htm" \
      --source "学校官网" --events data/events.json --now 2026-11-15
  # ③ 列表页：抓栏目页 → 提取详情链接 → 逐个抓取（最多 --max 条）
  python scripts/fetch_web.py --list-url "https://example.edu.cn/xshd/" \
      --source "学校官网" --max 5 --events data/events.json --now 2026-11-15
"""
from __future__ import annotations

import argparse
import codecs
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
# HTTP 头只接受 latin-1：UA 必须是纯 ASCII（中文说明放在注释里，不进请求头）
UA = "campus-event-radar-fetcher/0.1 (public-pages-only; complies-with-robots)"

_BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6",
          "tr", "section", "article", "header", "footer", "ul", "ol", "table"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


class _LinkExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href:
                self.links.append(href)


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    p.feed(html or "")
    t = "".join(p.parts)
    t = re.sub(r"[ \t\r]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.strip()


# 文章详情页 URL 的典型形状（用于把栏目页/首页/搜索页的链接筛掉）
ARTICLE_HINT = re.compile(
    r"(/info/|/content/|/news/|/article|/_t\d+/|/\d{4}/\d{2,4}/|c\d+a\d+|/detail)", re.I)
NAV_HINT = re.compile(
    r"(list\.|/index|/search|/login|visitcount|_upload/tpl|/nav|/column|/category|javascript:|#)", re.I)


def looks_like_article(path: str) -> bool:
    """判断路径像不像「文章详情页」：非首页、非栏目、非搜索，且带详情特征。"""
    if not path or path in ("/", ""):
        return False
    if NAV_HINT.search(path):
        return False
    if not path.endswith((".htm", ".html", ".shtml", ".jsp", ".php", ".asp", ".aspx")) \
            and not ARTICLE_HINT.search(path):
        return False
    return bool(ARTICLE_HINT.search(path)) or bool(re.search(r"\d{3,}", path))


def extract_article_links(html: str, base_url: str) -> list[str]:
    p = _LinkExtractor()
    p.feed(html or "")
    out, seen = [], set()
    for href in p.links:
        h = href.strip()
        if not h or h.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urllib.parse.urljoin(base_url, h)
        if not abs_url.lower().startswith(("http://", "https://")):
            continue
        parsed = urllib.parse.urlparse(abs_url)
        path = parsed.path.lower()
        if path.endswith((".pdf", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".doc", ".docx", ".xls", ".xlsx")):
            continue  # 附件不是文章
        if not looks_like_article(path):
            continue  # 首页/栏目页/搜索结果/计数脚本，不是单条通知
        key = f"{parsed.netloc}{parsed.path}"
        if key not in seen:
            seen.add(key)
            out.append(abs_url)
    return out


# ---------- 借鉴 GeneralNewsExtractor（GNE）的"文本/符号密度"思路，零依赖落地 ----------
# 官方仓库：https://github.com/GeneralNewsExtractor/GeneralNewsExtractor
# 只借鉴"正文=文本长且符号多、导航=链接多"的启发，不复制代码、不引入依赖。
_CONTAINER_TAGS = ("div", "article", "section", "main")
_PUNCT = "，。；：！？、,.;:!?"


class _Stat:
    def __init__(self, tag):
        self.tag = tag
        self.text_len = 0
        self.punct = 0
        self.links = 0
        self.parts: list[str] = []


class _DensityParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[_Stat] = []
        self.all: list[_Stat] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
            return
        if tag == "a":
            for s in self.stack:
                s.links += 1
        if tag in _CONTAINER_TAGS:
            st = _Stat(tag)
            self.stack.append(st)
            self.all.append(st)
        elif tag in _BLOCK:
            for s in self.stack:
                if s.parts and not s.parts[-1].endswith("\n"):
                    s.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
            return
        if tag in _CONTAINER_TAGS:
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i].tag == tag:
                    del self.stack[i:]
                    break
        elif tag in _BLOCK:
            for s in self.stack:
                if s.parts and not s.parts[-1].endswith("\n"):
                    s.parts.append("\n")

    def handle_data(self, data):
        if self.skip or not self.stack:
            return
        for s in self.stack:
            s.parts.append(data)
            s.text_len += len(data)
            s.punct += sum(1 for ch in data if ch in _PUNCT)


def extract_main_text(html: str) -> str:
    """定位正文主节点（文本多 + 标点密 + 链接少），而不是无脑抓全页。
    找不到明显正文时回退到全文提取，保证不丢内容。"""
    p = _DensityParser()
    p.feed(html or "")
    if not p.all:
        return html_to_text(html)
    best = max(p.all, key=lambda s: s.text_len + s.punct * 20 - s.links * 10)
    text = "".join(best.parts)
    text = re.sub(r"[ \t\r]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if len(re.sub(r"[\s\n]", "", text)) < 40:
        return html_to_text(html)  # 定位到的是空壳/导航，回退全文
    return text


def extract_title(html: str) -> str | None:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    if not m:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if m:
        return unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
    return None


class _ImgParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.imgs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            d = dict(attrs)
            src = d.get("src") or d.get("data-src") or ""
            if src:
                self.imgs.append(src)


_BAD_IMG = ("logo", "icon", "banner", "qrcode", "ewm", "二维码", "btn", "arrow", "line",
            "avatar", "head", "footer", "share", "weixin", "weibo", "close", "sprite",
            "blank", "loading", "bg_", "_bg", "code_")


def extract_images(html: str, base_url: str) -> list[str]:
    """提取正文候选图（过滤 logo/二维码/箭头等装饰），用于识别"海报正文"并供后续 OCR。"""
    p = _ImgParser()
    p.feed(html or "")
    out, seen = [], set()
    for src in p.imgs:
        if not src or src.startswith("data:"):
            continue
        low = src.lower()
        if any(b in low for b in _BAD_IMG):
            continue
        abs_url = urllib.parse.urljoin(base_url, src)
        if abs_url not in seen:
            seen.add(abs_url)
            out.append(abs_url)
    return out


def detect_image_poster(main_text: str, images: list[str], title: str | None = None) -> bool:
    """正文文字几乎抽空、却有图片 → 大概率是"海报正文"，需要 OCR 或人工看海报。"""
    body = main_text
    if title and title in body:
        body = body.replace(title, "", 1)
    body = re.sub(r"[\s\n]", "", body)
    return bool(images) and len(body) < 80


def _charset_from_header(content_type: str) -> str | None:
    m = re.search(r"charset\s*=\s*([\w-]+)", content_type, re.I)
    return m.group(1) if m else None


def _charset_from_meta(head: str) -> str | None:
    m = re.search(r'<meta[^>]+charset\s*=\s*["\']?\s*([\w-]+)', head, re.I)
    if m:
        return m.group(1)
    m = re.search(r'<meta[^>]+content\s*=\s*["\'][^"\']*charset\s*=\s*([\w-]+)', head, re.I)
    return m.group(1) if m else None


def _decode(data: bytes, charset: str | None) -> str:
    for enc in filter(None, [charset, "utf-8", "gb18030", "gbk", "latin-1"]):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def fetch_html(url: str, timeout: int = 10) -> tuple[str, str]:
    """抓取公开网页，返回 (纯文本, 最终URL)。"""
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html,application/xhtml+xml,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        final_url = resp.geturl()
        ctype = resp.headers.get("Content-Type", "") if hasattr(resp, "headers") else ""
    charset = _charset_from_header(ctype) or _charset_from_meta(data[:4000].decode("latin-1", errors="ignore"))
    text = _decode(data, charset)
    return text, final_url


def robots_allowed(url: str) -> bool:
    """尽力而为地检查 robots.txt；拿不到就当允许（只打印提示，不阻断）。"""
    try:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(urllib.parse.urljoin(url, "/robots.txt"))
        rp.read()
        return rp.can_fetch(UA, url)
    except Exception:
        return True


def _run_ingest(items: list[dict], events: str, now: str | None, dry_run: bool, force: bool) -> int:
    tmp = ROOT / "data" / ".fetch_batch.tmp.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(INGEST), "--split", str(tmp), "--events", events, "--table", "-"]
    if now:
        cmd += ["--now", now]
    if dry_run:
        cmd += ["--dry-run"]
    if force:
        cmd += ["--force"]
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    tmp.unlink(missing_ok=True)
    sys.stdout.write(p.stdout)
    if p.stderr:
        sys.stderr.write(p.stderr)
    return p.returncode


SOURCES_DEFAULT = ROOT / "data" / "sources.json"

# ---- 网页正文适配：真实站点抓下来的是「导航 + 面包屑 + 正文」，ingest 擅长的是干净通知 ----
NAV_LINE = re.compile(
    r"^(首页|主页|返回|正文|上一篇|下一篇|分享|打印|关闭|更多|查看更多|通知公告|新闻动态|"
    r"您的位置|当前位置|引导页|网站首页|校内链接|友情链接|版权所有|联系我们|"
    r"学生|教职工|校友|访客|图书馆|English)$")
BREADCRUMB = re.compile(
    r"^(?:(?:您的位置|当前位置)\s*[:：]?\s*)?"
    r"(?:(?:网站首页|首页|主页|通知公告|新闻动态|正文)\s*[>＞›»/|｜-]\s*)+"
)
OFFICE_TAIL = re.compile(r"(处|办公室|学院|学校|大学|门户|网站|新闻网|宣传部|团委|科研院|教务处)$")
# 标题像"站点/栏目名"时提示用户给具体详情页（而不是把首页当一条活动）
SITE_NAME_TAIL = re.compile(r"(大学|学院|图书馆|通知公告|新闻动态|首页|主页|门户|新闻网|频道)$")


def clean_page_title(raw: str) -> str:
    """清洗网页标题：去掉「- 部门/站点」尾巴与面包屑，保留活动本名。

    超长标题（有的站点把整句摘要塞进 <title>）不丢弃，而是截到第一个分隔点，
    否则会退化成用正文首行当名字。
    """
    t = re.sub(r"\s+", " ", (raw or "").strip())
    t = BREADCRUMB.sub("", t)
    # 从末尾识别站点，避免在学年（2026-2027）或活动名内部的连字符处截断。
    suffix = re.search(r"(?:\s+-\s+|[_｜|—]|-)([^_｜|—-]+)$", t)
    if suffix and suffix.start() >= 4:
        tail = re.sub(r"[（(].*?[）)]$", "", suffix.group(1).strip())
        if OFFICE_TAIL.search(tail) or SITE_NAME_TAIL.search(tail) or NAV_LINE.fullmatch(tail):
            t = t[:suffix.start()]
    t = t.strip(" -·—_《》[]【】")
    if len(t) > 80:
        cut = re.split(r"[，,。；;（(]", t)[0].strip()
        t = cut if len(cut) >= 8 else t[:80]
    return t if 4 <= len(t) <= 120 else ""


def strip_nav_lines(text: str) -> str:
    """剥掉正文前的导航/面包屑行（只处理前置行，不动正文中间的段落）。"""
    lines = (ln.strip() for ln in (text or "").splitlines())
    for line in lines:
        first = BREADCRUMB.sub("", line)
        if not first or NAV_LINE.fullmatch(first):
            continue
        return "\n".join([first, *lines]).strip()
    return ""


def page_to_ingest_text(title: str, body: str) -> str:
    """把网页标题+正文拼成 ingest 友好的文本：首行给出「活动名称：」，再给正文。

    ingest 的 LABEL_PATTERNS 认得「活动名称：xxx」，所以这里补一个结构化头，
    避免它把面包屑/导航当成活动名。正文里原有的「报名截止：」等标签保持不变。
    """
    parts = []
    if title:
        parts.append("活动名称：%s" % title)
    body = strip_nav_lines(body)
    if title:
        lines = body.splitlines()
        start = 0
        while start < len(lines) and (not lines[start] or lines[start] == title):
            start += 1
        body = "\n".join(lines[start:])
    if body:
        parts.append(body)
    return "\n".join(parts)


def ocr_poster_images(title: str, images: list[str], max_images: int = 2) -> str:
    """对图片海报做 OCR，返回清洗后的文本；失败返回空串（不阻断入库流程）。

    为什么需要：不少学院的通知正文是一张海报（页面可见文本只有一两百字），
    只抓文字等于什么都没抓到。用系统自带 OCR（Windows.Media.Ocr）把图变成文本，
    不引入任何第三方依赖。
    """
    if not images:
        return ""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import ocr_image  # 同目录：scripts/ocr_image.py
    except Exception:
        return ""
    texts = []
    for url in images[:max_images]:
        try:
            img = ocr_image.download(url)
        except Exception:
            continue
        ok, txt = ocr_image.ocr_image(img)
        if ok and txt.strip():
            texts.append(ocr_image.structure_text(txt, override_title=title))
    return "\n".join(texts)


def load_sources(path) -> list:
    """读 sources.json 的 channels 列表；文件缺失或损坏时返回空列表（不报错）。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return []
    channels = data.get("channels") if isinstance(data, dict) else None
    return channels if isinstance(channels, list) else []


def resolve_channel(channels: list, channel_id: str):
    """按 id 查渠道配置，返回 (channel | None, 错误说明)。

    设计目的：把「换学校 / 换栏目」从"改命令"变成"改配置"——
    登记一次 URL，之后只用 `--channel <id>`，不需要记路径。
    """
    if not channel_id:
        return None, ""
    ids = [c.get("id") for c in channels if isinstance(c, dict) and c.get("id")]
    ch = next((c for c in channels if isinstance(c, dict) and c.get("id") == channel_id), None)
    if ch is None:
        return None, "未登记的渠道 id：%s（可用：%s）" % (channel_id, "、".join(ids) or "无")
    if not ch.get("enabled", True):
        return None, "渠道 %s 已被禁用（enabled=false）" % channel_id
    if not (ch.get("url") or ch.get("list_url")):
        return None, "渠道 %s 未配置 url / list_url" % channel_id
    mode = ch.get("mode") or ("list_url" if ch.get("list_url") else "url")
    if mode == "list_url" and not ch.get("list_url"):
        return None, "渠道 %s 的 mode=list_url 但缺少 list_url" % channel_id
    if mode == "url" and not ch.get("url"):
        return None, "渠道 %s 的 mode=url 但缺少 url" % channel_id
    return ch, ""


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="公开网页活动采集：抓取 → 转文本 → ingest 抽取入库（带 source_url 可回源）")
    g = ap.add_mutually_exclusive_group(required=False)
    g.add_argument("--url", help="单个活动详情页 URL")
    g.add_argument("--list-url", help="栏目/列表页 URL（提取详情链接后逐个抓）")
    ap.add_argument("--channel", default=None,
                    help="从 data/sources.json 里按 id 取 URL 与来源名（换学校/换栏目只需改配置）")
    ap.add_argument("--sources", default=str(SOURCES_DEFAULT), help="渠道登记表路径")
    ap.add_argument("--source", default=None, help="来源渠道（默认取渠道 name，或「学校官网」）")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--now", default=None, help="覆盖今天 YYYY-MM-DD（测试用）")
    ap.add_argument("--max", type=int, default=None, help="列表模式最多抓取详情数（默认取渠道 max，或 10）")
    ap.add_argument("--dry-run", action="store_true", help="只打印抓取文本与抽取结果，不写库")
    ap.add_argument("--ocr", action="store_true",
                    help="正文过短/疑似图片海报时，对图片做 OCR（Windows 内置 OCR，零第三方依赖）")
    ap.add_argument("--force", action="store_true", help="即使文本不像活动通知也强制入库")
    args = ap.parse_args(argv)

    # --channel：把渠道配置填进未显式给出的参数
    if args.channel:
        channel, err = resolve_channel(load_sources(args.sources), args.channel)
        if channel is None:
            print("⚠️ " + err, file=sys.stderr)
            return 2
        mode = channel.get("mode") or ("list_url" if channel.get("list_url") else "url")
        if mode == "list_url":
            args.list_url = args.list_url or channel.get("list_url")
        else:
            args.url = args.url or channel.get("url")
        args.source = args.source or channel.get("name") or "学校官网"
        if args.max is None and isinstance(channel.get("max"), int):
            args.max = channel["max"]
        print(f"== 使用渠道 {channel.get('id')}：{channel.get('name')}（{mode}）==")

    if not args.url and not args.list_url:
        print("⚠️ 需要 --url / --list-url，或用 --channel <id> 从 sources.json 取配置。", file=sys.stderr)
        return 2
    if args.source is None:
        args.source = "学校官网"
    if args.max is None:
        args.max = 10

    if args.url:
        if not robots_allowed(args.url):
            print(f"⚠️ robots.txt 不允许抓取 {args.url}，已跳过。", file=sys.stderr)
            return 2
        html, final = fetch_html(args.url)
        main_text = extract_main_text(html)
        images = extract_images(html, final)
        title = clean_page_title(extract_title(html))
        poster = detect_image_poster(main_text, images, title)
        ocr_text = ""
        if args.ocr and (poster or len(main_text) < 200) and images:
            print(f"== 正文仅 {len(main_text)} 字，尝试对 {min(len(images), 2)} 张图做 OCR ==")
            ocr_text = ocr_poster_images(title, images)
            if ocr_text:
                print(f"== OCR 得到 {len(ocr_text)} 字，已并入待入库文本 ==")
            else:
                print("⚠️ OCR 未取到文本（可能系统缺 OCR 语言包）；建议人工粘贴或让 Agent 读图",
                      file=sys.stderr)
        body_text = (ocr_text + "\n" + main_text) if ocr_text else main_text
        items = [{"text": page_to_ingest_text(title, body_text),
                  "source": args.source, "source_url": final}]
        print(f"== 抓取：{final}（正文 {len(main_text)} 字，图 {len(images)} 张）==")
        if title:
            print(f"== 识别标题：{title} ==")
        # 防误判：首页/栏目页不能当「一条通知」入库（标题就是站点名，或链接一大堆而正文很短）
        links = extract_article_links(html, final)
        looks_list = bool(SITE_NAME_TAIL.search(title)) or len(title) <= 6 \
            or (len(links) >= 25 and len(main_text) < 1200)
        if looks_list and not args.force:
            print(f"❌ 这看起来是首页/栏目页（识别标题「{title or '空'}」，"
                  f"正文 {len(main_text)} 字，页面内详情链接 {len(links)} 个），不是单条通知。\n"
                  f"   请给具体文章详情页 URL；若确实要整页入库，加 --force。", file=sys.stderr)
            return 3
        print(main_text[:500])
        if detect_image_poster(main_text, images, title):
            print(f"⚠️ 疑似图片海报：正文文字很少但有 {len(images)} 张图，可能需 OCR/人工看海报。图片：")
            for u in images[:5]:
                print("  ·", u)
        print()
    else:
        if not robots_allowed(args.list_url):
            print(f"⚠️ robots.txt 不允许抓取 {args.list_url}，已跳过。", file=sys.stderr)
            return 2
        list_html, _ = fetch_html(args.list_url)
        links = extract_article_links(list_html, args.list_url)
        print(f"== 列表页提取到 {len(links)} 个详情链接（取前 {args.max} 个）==")
        items = []
        for i, link in enumerate(links[: args.max]):
            try:
                html, final = fetch_html(link)
            except Exception as e:
                print(f"⚠️ 抓取失败 {link}: {e}", file=sys.stderr)
                continue
            main_text = extract_main_text(html)
            images = extract_images(html, final)
            page_title = clean_page_title(extract_title(html))
            print(f"[{i+1}/{min(len(links), args.max)}] {final}（正文 {len(main_text)} 字，图 {len(images)} 张）"
                  + (" ⚠️疑似海报" if detect_image_poster(main_text, images, page_title) else ""))
            items.append({"text": page_to_ingest_text(page_title, main_text),
                          "source": args.source, "source_url": final})
            time.sleep(1)  # 限频：不在一个网页上高频打
        if not items:
            print("没有可处理的详情页。", file=sys.stderr)
            return 1

    return _run_ingest(items, args.events, args.now, args.dry_run, args.force)


if __name__ == "__main__":
    raise SystemExit(main())