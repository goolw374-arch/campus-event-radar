#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-ingest: 把杂乱的活动通知文本抽成结构化活动记录，并合并到本地活动库。

设计原则
  1. 只抽取原文里真实出现的信息，抽不到就写「待确认」并登记到 pending，绝不编造。
  2. 同一活动的多来源表述要合并（名称归一化相同，或高度相似 + 时间/地点/主办方一致）。
  3. 不删除任何来源：source / source_url 用列表累积，保证可追溯。

用法
  python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号
  python skills/event-ingest/scripts/ingest.py --stdin --source QQ群 < raw.txt
  python skills/event-ingest/scripts/ingest.py --input raw.txt --dry-run
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

MISSING = "待确认"
WEEKDAY_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
RELATIVE_DAYS = {"今天": 0, "明天": 1, "大后天": 3, "后天": 2}

# (关键词, 权重)：按加权计分判类型，避免「图书馆报告厅」里的「报告」误判为讲座。
CATEGORY_RULES = [
    ("比赛", [("竞赛", 3), ("大赛", 3), ("比赛", 2), ("挑战杯", 3), ("建模", 2), ("编程", 1),
              ("路演", 1), ("决赛", 1), ("选拔", 1), ("hackathon", 2)]),
    ("讲座", [("讲座", 2), ("论坛", 2), ("报告会", 2), ("报告", 1), ("讲堂", 2), ("公开课", 2),
              ("分享会", 1), ("宣讲会", 1), ("大师课", 2)]),
    ("志愿", [("志愿", 3), ("公益", 2), ("服务时长", 2), ("献血", 2), ("支教", 2), ("募捐", 2)]),
    ("社团", [("招新", 3), ("纳新", 3), ("百团大战", 3), ("社团", 2), ("例会", 1), ("破冰", 1)]),
    ("文体", [("运动会", 3), ("晚会", 2), ("歌手", 2), ("文艺", 2), ("篮球", 2), ("足球", 2),
              ("羽毛球", 2), ("舞蹈", 2), ("摄影", 1), ("电竞", 2), ("趣味", 1)]),
]
# 讲座类词在这些上下文里不计分（如「图书馆报告厅」）。
CATEGORY_BLOCK = {"讲座": [r"报告厅", r"报\s*告\s*厅"]}
TAG_KEYWORDS = [
    ("AI", ["ai", "人工智能", "大模型", "机器学习", "深度学习", "算法", "llm"]),
    ("竞赛", ["比赛", "竞赛", "大赛", "挑战杯", "建模"]),
    ("志愿", ["志愿", "公益", "服务时长"]),
    ("社团招新", ["招新", "纳新", "百团大战"]),
    ("讲座", ["讲座", "论坛", "报告", "宣讲"]),
    ("文体", ["运动会", "晚会", "篮球", "足球", "羽毛球", "跑", "舞蹈", "歌手"]),
    ("求职", ["招聘", "实习", "双选会", "宣讲会", "就业"]),
    ("创新创业", ["创新创业", "双创", "互联网+", "创业", "挑战杯"]),
]

LABEL_PATTERNS = {
    "name": [r"活动名称\s*[:：]\s*([^\n]+)", r"活\s*动\s*名\s*称\s*[:：]\s*([^\n]+)",
             r"(?:讲座)?题\s*目\s*[:：]\s*([^\n]+)", r"主\s*题\s*[:：]\s*([^\n]+)",
             r"^[【\[]([^\]】]{4,60})[】\]]"],
    "event_time": [r"(?:活动时间|举办时间|比赛时间|演出时间|开课时间|举行时间|服务时间|上岗时间|集合时间|放映时间|讲座时间|报告时间|论坛时间)\s*[:：]\s*([^\n；;]+)",
                   r"(?:^|\n)\s*(?:\d{4}\s*年)?\s*时间\s*[:：]\s*([^\n；;]+)",
                   r"日期\s*[:：]\s*([^\n；;]+)"],
    "deadline": [r"(?:报名截止(?:时间)?|截止时间|截止日期|报名结束(?:时间)?|closed?\s*on)\s*[:：]?\s*([^\n；;]+)",
                 # 「请于11月30日前提交」「12月5日之前报送」这类中文公文表述
                 r"((?:\d{4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*日)\s*(?:前|之前|以前)"
                 r"(?=[^，,。！？；;\n]{0,20}(?:提交|报送|报名|上交|发送|完成))",
                 r"(?:^|\n)\s*(?:截止日|截止|DDL|ddl)\s*[:：]?\s*([^\n；;]+)"],
    "location": [r"(?:活动地点|活动场地|地点|地址|会场|演出地点)\s*[:：]\s*([^\n；;]+)"],
    "organizer": [r"(?:主办单位|主办方|承办单位|承办|组织单位|发起方|出题单位|主办)\s*[:：]\s*([^\n；;]+)",
                  r"(?:主讲人|报告人|讲者|null)\s*[:：]\s*([^\n；;]+)"],
    "signup": [r"(?:报名方式|报名途径|参与方式|报名入口|报名链接|报名咨询|扫码报名)\s*[:：]?\s*([^\n；;]+)",
               r"报名\s*[:：]\s*([^\n；;]+)"],
    "audience": [r"(?:面向对象|面向人群|参加对象|适用人群|报名对象|参赛对象|受众)\s*[:：]?\s*([^\n；;]+)"],
}

# 内联字段标签：处理 QQ 口语化的紧凑句——「地点图书馆报告厅，报名截止11月20日」这种没有冒号、没有换行的写法。
# 只对“标签后不是冒号”的情况生效；公众号推文的「地点：…」会被跳过，于是 extract() 落回原有冒号逻辑。
INLINE_FIELD_LABELS = [
    ("报名截止", "deadline"), ("截止时间", "deadline"), ("截止日期", "deadline"), ("报名结束", "deadline"),
    ("报名方式", "signup"), ("报名途径", "signup"), ("参与方式", "signup"), ("参与途径", "signup"),
    ("面向对象", "audience"), ("面向人群", "audience"), ("参赛对象", "audience"), ("参加对象", "audience"), ("受众", "audience"),
    ("比赛时间", "event_time"), ("活动时间", "event_time"), ("举办时间", "event_time"), ("演出时间", "event_time"),
    ("服务时间", "event_time"), ("集合时间", "event_time"), ("放映时间", "event_time"), ("开课时间", "event_time"),
    ("活动地点", "location"), ("集合地点", "location"), ("活动场地", "location"), ("演出地点", "location"),
    ("地点", "location"), ("场地", "location"), ("地址", "location"), ("会场", "location"),
    ("主办单位", "organizer"), ("主办方", "organizer"), ("承办单位", "organizer"), ("组织单位", "organizer"),
    ("发起方", "organizer"), ("主办", "organizer"), ("承办", "organizer"),
]
INLINE_LABEL_RE = re.compile("|".join(sorted({lab for lab, _ in INLINE_FIELD_LABELS}, key=len, reverse=True)))



def _proj_path(p):
    """把相对路径解析到「项目根」，避免因 cwd 不同而读写到别处的 data/。"""
    q = Path(p)
    if q.is_absolute():
        return q
    return (Path(__file__).resolve().parents[3] / q)

def split_inline_fields(text: str) -> dict:
    """把无冒号紧凑句切成 field→value。值截到下一个字段标签为止；返回空 dict 表示不适用。

    _name_head 是第一个字段标签之前的内容（通常是「XX学院通知：活动名」）。"""
    t = text or ""
    spans = []
    for m in INLINE_LABEL_RE.finditer(t):
        if t[m.end():m.end() + 1] in ":：":
            continue
        spans.append(m)
    if len(spans) < 2:
        return {}
    out: dict = {}
    for i, m in enumerate(spans):
        field = next(f for lab, f in INLINE_FIELD_LABELS if lab == m.group(0))
        end = spans[i + 1].start() if i + 1 < len(spans) else len(t)
        val = t[m.end():end].strip(" \t,，、:：。；;").strip()
        out.setdefault(field, val)
    out["_name_head"] = t[: spans[0].start()].strip(" \t,，、:：。；;") or None
    return out


# 「第N届启智杯」这类行政式活动名：软文标题常在中间，开头是煽情句
EDITION_NAME_RE = re.compile(r"第[一二三四五六七八九十百0-9]{1,3}届[^\s，,。:：；;（）()【】]{1,12}(杯|大赛|竞赛|挑战赛|节|论坛|峰会|赛)")

# 「2026.10.15 - 2026.12.15 赛事报名」区间式报名：止日期即报名截止（显式区间，非推断）
REG_PERIOD_RE = re.compile(
    r"(\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}月\d{1,2}日)"
    r"\s*[-至～~]\s*"
    r"(\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}月\d{1,2}日)"
    r"\s*([^\n，,。；;]{0,10})"
)


DATE_PATTERNS = [
    re.compile(r"(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?"),
    re.compile(r"(?:(\d{4})[-/.])(\d{1,2})[-/.](\d{1,2})"),
    re.compile(r"(?<![\d年])((?:1[0-2]|0?[1-9]))[/.-]((?:3[01]|[12]?\d))(?![\d./-])"),
]
# 中文数字 → 阿拉伯（借鉴 dateparser 的“中文词表 + 规则分治”思路，纯标准库零依赖）
CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

def cn2num(s: str) -> int | None:
    if not s:
        return None
    total = 0
    section = 0
    for ch in s:
        if ch in CN_DIGITS:
            section = CN_DIGITS[ch]
        elif ch == "十":
            section = (section or 1) * 10
            total += section
            section = 0
        elif ch == "百":
            section = (section or 1) * 100
            total += section
            section = 0
        else:
            return None
    return total + section

CN_DATE_RE = re.compile(r"([零一二两三四五六七八九十百]+)\s*月\s*([零一二两三四五六七八九十百]+)\s*[日号]?")

def cn_date_preprocess(text: str) -> str:
    def repl(m):
        mo, dy = cn2num(m.group(1)), cn2num(m.group(2))
        if mo and dy and 1 <= mo <= 12 and 1 <= dy <= 31:
            return f"{mo}月{dy}日"
        return m.group(0)
    return CN_DATE_RE.sub(repl, text)

TIME_RE = re.compile(r"(?<![\d:])([01]?\d|2[0-4])\s*[:：点]\s*(\d{1,2})?(?![:：\d])")
YEAR_RE = re.compile(r"(\d{4})\s*年")
CREDIT_RE = re.compile(r"[^。\n]*?(第二课堂|加分|综合测评|综测|志愿时长|服务时长|学时|PU)[^。\n]*")
CTA_TAIL_RE = re.compile(r"(报名(开启|开始|通道|中|啦)|开始报名|报名通道已开启|预约开启|来啦|来袭|通知|公告|预告)\s*$")
# 主办/栏目前缀必须以机构词或栏目词结尾，否则「历史的四重奏：中国如何重组世界秩序」会被误切
ORG_HEAD_RE = re.compile(
    r"^[\u4e00-\u9fffA-Za-z0-9（）()《》]{2,14}"
    r"(?:大学|学院|学校|系|中心|部|会|社团|团委|研究生院|图书馆|教务处|学生处|办公室|协会|实验室|工作室"
    r"|通知|公告|公示|预告|提醒|速递|招募|招新|回顾|报道)\s*[:：]\s*")

# 脱敏对象：手机号 / 身份证号 / 显式标签后的学号工号
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)[\s-]?\d{4}[\s-]?(\d{4})(?!\d)")
ID_RE = re.compile(r"(?<![\dXx])(\d{6})[\s-]?\d{8}([\s-]?\d{3}[0-9Xx])(?![\dXx])")
STUDENT_ID_RE = re.compile(r"(学号|工号|身份证号|身份证|手机号|手机号码)\s*[:：是为]?\s*([0-9A-Za-z]{5,20}[Xx]?)")

# 判断“这是一条活动通知”的信号：一个都没有就当无关文本处理
EVENT_SIGNALS = [
    r"报名", r"截止", r"活动时?间", r"地点", r"主办", r"面向", r"讲座", r"竞赛", r"比赛",
    r"志愿", r"招新", r"招募", r"协会", r"团委", r"二维码", r"群号", r"加分", r"学时", r"时长",
]
EVENT_SIGNAL_RE = re.compile("|".join(EVENT_SIGNALS))
# 显式字段标签（“时间：”“报名截止：”这类）——说明发件人至少在列字段
FIELD_LABEL_RE = re.compile(r"(活动时间|比赛时间|举办时间|服务时间|时间|地点|场地|报名|截止|面对象|面对|面对人群|主办|承办|方式)\s*[:：]")


def force_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover - 环境差异兜底
                pass


def fullwidth_to_halfwidth(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if code == 0x3000:
            code = 32
        elif 0xFF01 <= code <= 0xFF5E:
            code -= 0xFEE0
        out.append(chr(code))
    return "".join(out)


def normalize_name(text: str) -> str:
    """归一化标题：NFKC + 全半角统一 + 去空白标点 + 去主办方前缀差异。"""
    t = unicodedata.normalize("NFKC", fullwidth_to_halfwidth(text or "")).lower()
    t = re.sub(r"[《》「」『』“”\"'’‘]", "", t)
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "", t)
    return t


def strip_org_prefix(name: str) -> str:
    """去掉「XX大学/XX学院/主办方：」这类前缀，便于跨来源对齐同一活动。"""
    t = re.sub(r"^[\u4e00-\u9fff]{2,10}(大学|学院|学校|团委|学生会|研究生院)\s*[（(]?", "", name)
    t = re.sub(r"^[\u4e00-\u9fffA-Za-z0-9（）()]{2,20}(主办方|主办|承办方|承办|发布)[::]?\s*", "", t)
    return t.strip(" -·—_《》") or name


def slug(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def clean_title(text: str) -> str:
    """把标题里的「主办前缀 + 分隔符」「尾部营销后缀」洗掉，得到归一化主标题。"""
    t = (text or "").strip().strip("【[]】《》「」")
    if re.search(r"[:：]", t) and len(t) > 8:
        head = ORG_HEAD_RE.match(t)
        if head:
            t = t[head.end():]
    t = CTA_TAIL_RE.sub("", t).strip()
    t = re.sub(r"(?:开始报名|正式启动|报名启动|即将开始|来啦|开始了)$", "", t).strip()
    t = strip_org_prefix(t)
    # CTA 尾巴被去掉后可能留下悬空的「的」「等」：清掉，避免出现「…大赛的」这种残缺名
    t = re.sub(r"[的等之]\s*$", "", t).strip()
    return t.strip(" -·—_《》[]【】") or (text or "").strip()


def dedup_key(text: str) -> str:
    return normalize_name(clean_title(text))


def to_iso(d: dt.date) -> str:
    return d.isoformat()


def parse_date(text: str, now: dt.datetime) -> tuple[str | None, str | None]:
    """从一段中文里抽日期。返回 (iso_date, 'YYYY-MM-DD HH:MM' or None)；抽不到返回 (None, None)。"""
    if not text:
        return None, None
    t = cn_date_preprocess(fullwidth_to_halfwidth(text))
    year_hint = None
    m = YEAR_RE.search(t)
    if m:
        year_hint = int(m.group(1))

    parsed: dt.date | None = None
    for pat in DATE_PATTERNS:
        m = pat.search(t)
        if not m:
            continue
        g = m.groups()
        if len(g) == 2:
            month, day = int(g[0]), int(g[1])
            year = year_hint
        else:
            year = int(g[0]) if g[0] else year_hint
            month, day = int(g[1]), int(g[2])
        try:
            if year is None:
                cand = dt.date(now.year, month, day)
                if cand < now.date() - dt.timedelta(days=1):
                    cand = dt.date(now.year + 1, month, day)
                year = cand.year
            parsed = dt.date(year, month, day)
        except ValueError:
            continue
        break

    if parsed is None:
        for word, delta in RELATIVE_DAYS.items():
            if word in t:
                parsed = (now + dt.timedelta(days=delta)).date()
                break
    if parsed is None:
        m = re.search(r"(?:本周|这周|下周|下下周)?\s*(?:星期|周|礼拜)\s*([一二三四五六日天])", t)
        if m:
            target = WEEKDAY_CN[m.group(1)]
            base = now.date()
            if "下下周" in t:
                base = base + dt.timedelta(days=14)
            elif "下周" in t:
                base = base + dt.timedelta(days=7)
            parsed = base + dt.timedelta(days=target - base.isoweekday())

    if parsed is None:
        return None, None

    tm = TIME_RE.search(t)
    when = None
    if tm:
        hour_i, minute_s = int(tm.group(1)), tm.group(2)
        minute = int(minute_s) if minute_s else 0
        if ("下午" in t or "晚上" in t) and hour_i < 12:
            hour_i += 12
        if hour_i == 24:  # 「24:00」按当日最晚时刻处理
            hour_i, minute = 23, 59
        if 0 <= hour_i <= 23 and 0 <= minute <= 59:
            when = f"{to_iso(parsed)} {hour_i:02d}:{minute:02d}"
    return to_iso(parsed), when


def val_cleanup(v: str | None) -> str | None:
    if not v:
        return None
    v = re.sub(r"^[【\[]|[】\]]$", "", v.strip())
    v = re.sub(r"[】\]\u3011]+$", "", v).strip(" \t:：-·—")
    return v[:160] or None


def first_match(text: str, patterns: list[str]) -> str | None:
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            val = val_cleanup(m.group(1))
            if val:
                return val
    return None


def guess_category(text: str) -> str:
    low = text.lower()
    best, best_score = "其他", 0
    for cat, words in CATEGORY_RULES:
        probe = low
        for block in CATEGORY_BLOCK.get(cat, []):
            probe = re.sub(block, "", probe)
        score = sum(w for word, w in words if word in probe)
        if score > best_score:
            best, best_score = cat, score
    return best


def guess_credits(text: str) -> str | None:
    """抽加分/时长相关的整句。多个候选时，优先含「学分/时长」或带数值的句子，
    避免把「登录第二课堂系统报名」这类报名渠道误判为加分信息。"""
    cands = [m.group(0).strip() for m in CREDIT_RE.finditer(text) if m.group(0).strip()]
    if not cands:
        return None

    def score(s: str) -> int:
        pts = 0
        if re.search(r"(学分|时长|加分)", s):
            pts += 3
        if re.search(r"[0-9]+(?:\.[0-9]+)?\s*(小时|学时|分|个)", s):
            pts += 2
        if re.search(r"(系统|平台|网站|链接|http)", s):
            pts -= 3
        return pts

    best = max(cands, key=score)
    if score(best) <= 0:
        return None
    best = re.sub(r"^(备注|说明|提示|注意|其他|Tips)\s*[:：]\s*", "", best)
    return best[:60]


def guess_tags(text: str, category: str = "") -> list[str]:
    """标签只当兴趣线索，不当事实。
    「讲座/文体」这类近似分类的标签，只在分类一致时才贴，避免「备注里提到培训讲座」的竞赛被推给讲座爱好者。"""
    low = text.lower()
    tags = []
    for tag, words in TAG_KEYWORDS:
        if tag in ("讲座", "文体") and category and category != tag:
            continue
        if any(w in low for w in words):
            tags.append(tag)
    return tags


def title_from_head_line(line: str) -> str | None:
    """从首行取标题：【短栏目名】活动本名 → 合并为「栏目｜本名」，避免只抽到「志愿招募」这种栏目词。"""
    m = re.match(r"^\s*[【\[]([^\]】]{2,60})[】\]]\s*[｜|:：—-]?\s*(.*)$", line or "")
    if not m:
        return None
    tag = m.group(1).strip()
    rest = m.group(2).strip(" ｜|:：-—")
    if len(tag) <= 6 and len(rest) >= 4:
        return f"{tag}｜{rest}"
    return tag


def redact(text: str) -> tuple[str, list[str]]:
    """入库前强制脱敏：手机号 / 身份证号 / 显式标签的学号工号。
    这三类信息对“这是什么活动”毫无用处，只会带来泄露风险，所以脱敏后不保留原文。"""
    hits: list[str] = []
    t = text or ""
    t2 = PHONE_RE.sub(lambda m: f"{m.group(1)}****{m.group(2)}", t)
    if t2 != t:
        hits.append("手机号")
        t = t2
    t2 = ID_RE.sub(lambda m: f"{m.group(1)}{'*' * 8}{m.group(2)}", t)
    if t2 != t:
        hits.append("身份证号")
        t = t2

    def mask_id(m: re.Match) -> str:
        v = m.group(2)
        return f"{m.group(1)}{v[:2]}****{v[-2:]}" if len(v) >= 5 else f"{m.group(1)}****"

    t2 = STUDENT_ID_RE.sub(mask_id, t)
    if t2 != t:
        hits.append("学号/工号")
        t = t2
    return t, hits


DEADLINE_RELATIVE = re.compile(
    r"大后天|后天|明天|今天|(?:(?:本|这|下下?)?周|星期|礼拜)\s*[一二三四五六日天]"
)
DEADLINE_CLOCK = re.compile(
    r"\s*(?:[（(](?:周|星期)[一二三四五六日天][）)]\s*)?"
    r"(?:上午|下午|中午|晚上)?\s*(?:[01]?\d|2[0-3]|[一二三四五六七八九十两]{1,3})(?::[0-5]\d|[点时](?:[0-5]?\d分?|半)?)"
    r"|\s*24:00"
)


def parse_deadline(value: str | None, now: dt.datetime) -> tuple[str | None, str | None]:
    """只接受紧跟截止标签的日期，不在后面的叙述句里搜索其他日期。"""
    if not value:
        return None, None
    text = re.sub(r"^(?:时间|日期)?\s*(?:延到|延期到|延长到|推迟到|改为|为|是|在|于|至)?\s*",
                  "", value.strip())
    original = text
    text = cn_date_preprocess(fullwidth_to_halfwidth(text))
    for pattern in (*DATE_PATTERNS, DEADLINE_RELATIVE):
        date = pattern.match(text)
        if date:
            break
    if not date:
        return None, None
    clock = DEADLINE_CLOCK.match(text, date.end())
    end = clock.end() if clock else date.end()
    if re.match(r"\s*(?:\d|或|至|到|[-~～—、]|暂定|待定|待确认|[（(]暂定)", text[end:]):
        return None, None
    iso, _ = parse_date(date.group(), now)
    if not iso:
        return None, None
    # 数字归一后长度不变时，保留原通知中的标点写法。
    source = original if len(original) == len(text) else text
    return source[:end].strip(), iso


def extract(raw_text: str, now: dt.datetime) -> dict:
    """从一段原始通知文本抽出候选活动记录（未入库）。"""
    text = raw_text.replace("\r\n", "\n").strip()
    inline = split_inline_fields(text)
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    name = first_match(text, LABEL_PATTERNS["name"][:2])
    if not name:
        # 先用整行（通知/公告前缀与营销尾巴会被洗掉），它通常比「第N届XX杯」片段完整
        first = lines[0] if lines else ""
        cleaned = CTA_TAIL_RE.sub("", re.sub(r"^(?:通知|公告|预告|提示)[：:]\s*", "", first)).strip()
        cleaned = re.split(r"\s+[-–—|｜]\s+", cleaned)[0].strip()   # 去掉「 - 校团委」这类站点后缀
        if 6 <= len(cleaned) <= 60 and any(k in cleaned for k in
                                          ("大赛", "竞赛", "讲座", "论坛", "招募", "招新", "活动", "沙龙", "杯")):
            name = cleaned
    if not name:
        m = EDITION_NAME_RE.search(text)
        if m:
            name = m.group(0)
    if not name and inline.get("_name_head"):
        name = inline["_name_head"]
    if not name and lines:
        name = title_from_head_line(lines[0])
    if not name and lines:
        head = lines[0]
        if 4 <= len(head) <= 60:
            name = head
    raw_name = name or ""
    name = clean_title(name) if name else MISSING

    record = {
        "name": name,
        "name_raw": raw_name,
        "category": MISSING,
        "event_time": None,
        "deadline": None,
        "location": None,
        "organizer": None,
        "audience": None,
        "signup": None,
        "credits": None,
        "tags": [],
        "pending": [],
    }

    for field in ("event_time", "deadline", "location", "organizer", "signup", "audience"):
        raw_val = first_match(text, LABEL_PATTERNS[field])
        record[field] = inline.get(field) or raw_val

    # 名称是「第二百二十八场」这类场次号时，改用正文里的题目/主题
    if record.get("name") and re.search(r"^第[一二三四五六七八九十百零〇\d]+(场|讲|期)", record["name"]):
        m_title = re.search(r"(?:讲座)?题\s*目\s*[:：]\s*([^\n]+)|主\s*题\s*[:：]\s*([^\n]+)", text)
        if m_title:
            record["name"] = (m_title.group(1) or m_title.group(2) or "").strip()[:80]

    # 更正类消息：去掉「更正一下：」「补充：」等前缀，去掉结尾 CTA
    if record.get("name"):
        nm = re.sub(r"^(?:更正|更正一下|补充|补充说明|更新|注意|说明)[：:]\s*", "", record["name"])
        nm = re.sub(r"(?:开始报名|正式启动|报名启动|即将开始|来啦|开始了)$", "", nm).strip()
        nm = nm.replace("】", "｜").lstrip("｜").strip()
        record["name"] = nm
    # 地点：去掉「改到/改为/改成」这类变更动词
    if record.get("location"):
        record["location"] = re.sub(r"^(?:改到|改为|改成|变更为|调整为)\s*", "",
                                    record["location"]).strip()

    # 时间被地点污染（OCR 把「时间」和「地点」识成一行）：在场所词处截断
    if record.get("event_time"):
        cut = re.split(r"(?:校区|大学|楼|室|厅|馆|场|中心)", record["event_time"])[0].strip(" ，,、;；")
        if len(cut) >= 8:
            record["event_time"] = cut
    # 地点缺失或抽到了人名/机构：从正文里找带场所词的最短片段
    loc = record.get("location")
    if not loc or loc in ("待确认", None) or not re.search(r"(校区|楼|室|厅|馆|场|中心)", loc):
        # 只在明确的场所词上兜底（校区/报告厅/礼堂/食堂/体育场/音乐厅/会议室），
        # 且候选不能从数字/时间中间开始
        m = re.search(r"((?:[\u4e00-\u9fa5（）()·\-]{2,12})?(?:校区|报告厅|礼堂|食堂|体育场|体育馆|音乐厅|会议室)"
                      r"[^\n，。；、]{0,14})", text)
        if m:
            cand = re.sub(r"^[0-9:：\s\.\-]+", "", m.group(1)).strip()
            if 3 <= len(cand) <= 32 and ":" not in cand and "：" not in cand:
                record["location"] = cand
                record["pending"] = [x for x in (record.get("pending") or []) if x != "location"]

    # 名称尾部粘连的校名（OCR 常见：「…机器人安徽大学」）
    if record.get("name"):
        record["name"] = re.sub(
            r"(?:安徽大学|合肥工业大学|中国科学技术大学|安徽财经大学|安徽农业大学|"
            r"安徽医科大学|安徽建筑大学|合肥大学)[。．·,，、]?$", "", record["name"]).strip(" 。．.,，、")
        record["name"] = re.sub(r"(?:开始报名|正式启动|报名启动|即将开始|来啦|开始了)[。！!]?$", "",
                                record["name"]).strip()

    # 名称里混入「，截止…」「，报名…」这类尾巴时截断（否则名字会带一整天信息）
    if record["name"] and len(record["name"]) > 10:
        cut = re.split(r"[，,](?:报名)?(?:截止|时间|地点|报名方式|面向)", record["name"])[0].strip()
        if len(cut) >= 6:
            record["name"] = cut

    # 地点/主办/报名/面向同样可能被网页正文的长句污染（如"地址为…。论坛日程…"），
    # 超过合理长度就截到第一个句读；短值不受影响。
    for field, limit in (("location", 40), ("organizer", 40), ("audience", 40), ("signup", 60)):
        val = record.get(field)
        if val and len(val) > limit:
            head = re.split(r"[。；;，,]", val)[0].strip()
            head = re.sub(r"^\s*(?:为|是|在|于)\s*", "", head)
            if head:
                record[field] = head

    # 「起 - 止 赛事报名」区间式报名：止日期即报名截止（显式区间）
    if not record["deadline"]:
        for m in REG_PERIOD_RE.finditer(text):
            if "报名" in (m.group(3) or ""):
                record["deadline"] = m.group(2)
                break

    # 抽不到明确的活动时间时，才退化为「全文第一个日期」并标注推断；
    # 绝不把正文里的日期直接当成报名截止（那是最易误伤学生的字段）。
    if record["event_time"] is None:
        d, when = parse_date(text, now)
        if d:
            record["event_time"] = f"{when or d}（推断自正文，待确认）"

    if record["credits"] is None:
        record["credits"] = guess_credits(text)

    cat = guess_category(text)
    if cat != "其他" or record["category"] == MISSING:
        record["category"] = cat

    record["tags"] = guess_tags(text, record["category"])

    record["deadline"], record["deadline_iso"] = parse_deadline(record["deadline"], now)
    if record["name"] == MISSING:
        record["pending"].append("name")
    for field in ("event_time", "location", "deadline", "audience", "signup", "organizer"):
        if not record[field]:
            record["pending"].append(field)

    if record["event_time"]:
        iso, when = parse_date(record["event_time"], now)
        record["event_time_iso"] = when or iso
    else:
        record["event_time_iso"] = None
    return record


def looks_like_event(text: str) -> tuple[bool, int]:
    """文本里有没有“活动通知”该有的信号，用于拒绝把闲聊/其它需求当成活动入库。

    判定：≥2 个关键词信号，或 1 个信号 + 出现显式字段标签。
    单有“社团”“明天”这种弱信号不算——否则会把学生吐槽当成一条招新活动。"""
    t = text or ""
    hits = len(set(m.group(0) for m in EVENT_SIGNAL_RE.finditer(t)))
    labelled = bool(FIELD_LABEL_RE.search(t))
    return (hits >= 2 or (hits >= 1 and labelled)), hits


def make_id(name: str, deadline_iso: str | None) -> str:
    return "evt-" + slug(dedup_key(name) + "|" + (deadline_iso or ""))


def to_event(record: dict, source: str, source_url: str | None, now: dt.datetime) -> dict:
    stamp = now.isoformat(timespec="seconds")
    name = record["name"]
    ev = {
        "id": make_id(name, record.get("deadline_iso")),
        "name": name,
        "aliases": sorted({a for a in [record.get("name_raw")] if a and a != name}),
        "category": record["category"],
        "event_time": record["event_time"] or MISSING,
        "location": record["location"] or MISSING,
        "deadline": record["deadline"] or MISSING,
        "audience": record["audience"] or MISSING,
        "signup": record["signup"] or MISSING,
        "organizer": record["organizer"] or MISSING,
        "source": [source],
        "source_url": [source_url] if source_url else [],
        "source_count": 1,
        "cross_verified": False,   # 只有第二个独立来源进来才置 True（单来源必须明示）
        "credits": record["credits"] or MISSING,
        "deadline_iso": record.get("deadline_iso"),
        "event_time_iso": record.get("event_time_iso"),
        "tags": record["tags"],
        "status": "active",
        "confidence": "确认" if not record["pending"] else "部分待确认",
        "pending": sorted(set(record["pending"])),
        "privacy": record.get("redacted", []),
        "raw": record.get("_raw", ""),
        "created_at": stamp,
        "updated_at": stamp,
    }
    return ev


def equivalent(field: str, cur: str, new: str, target: dict, incoming: dict) -> bool:
    """判断两个来源的同一字段是不是「说法不同但事实相同」，避免把同一个日期报成冲突。"""
    iso_key = {"deadline": "deadline_iso", "event_time": "event_time_iso"}.get(field)
    if iso_key:
        a, b = target.get(iso_key), incoming.get(iso_key)
        if a and b:
            same = a == b or a.startswith(b) or b.startswith(a)
            if same and len(new) > len(cur):
                target[field] = new
            return same
    shorter, longer = sorted([str(cur), str(new)], key=len)
    if len(shorter) >= 2 and shorter in longer:
        if len(longer) > len(cur):
            target[field] = longer
        return True
    return False


def merge_into(target: dict, incoming: dict, now: dt.datetime) -> list[str]:
    """把 incoming 合并进 target（原地修改），返回冲突说明列表。"""
    notes: list[str] = []
    aliases = set(target.get("aliases", []))
    aliases.update(incoming.get("aliases", []))
    if incoming["name"] != target["name"]:
        aliases.add(incoming["name"])
    target["aliases"] = sorted(a for a in aliases if a and a != target["name"])

    for field in ("category", "event_time", "location", "deadline", "audience", "signup", "organizer", "credits"):
        cur, new = target.get(field), incoming.get(field)
        if not new or new == MISSING:
            continue
        if not cur or cur == MISSING:
            target[field] = new
            if field in (target.get("pending") or []):
                target["pending"] = [p for p in target["pending"] if p != field]
        elif cur != new and not equivalent(field, cur, new, target, incoming):
            notes.append(f"{field} 冲突：保留「{cur}」，新来源为「{new}」，需向主办方核实")

    for list_field in ("source", "source_url"):
        merged = list(target.get(list_field) or [])
        for item in incoming.get(list_field) or []:
            if item and item not in merged:
                merged.append(item)
        target[list_field] = merged

    # 交叉验证状态：来源渠道 ≥2 才算「已交叉验证」；单来源必须显式标出来告诉用户
    distinct = {s for s in (target.get("source") or []) if s and s != MISSING}
    target["source_count"] = len(distinct)
    target["cross_verified"] = len(distinct) >= 2

    for iso_field in ("deadline_iso", "event_time_iso"):
        if not target.get(iso_field) and incoming.get(iso_field):
            target[iso_field] = incoming[iso_field]

    tags = set(target.get("tags") or []) | set(incoming.get("tags") or [])
    target["tags"] = sorted(tags)
    pending = set(target.get("pending") or []) - {f for f in ("event_time", "location", "deadline", "audience", "signup", "organizer") if target.get(f) and target[f] != MISSING}
    pending |= set(incoming.get("pending") or [])
    for note in notes:
        pending.add(note.split(" ")[0])
    target["pending"] = sorted(pending)
    target["confidence"] = "确认" if not target["pending"] else "部分待确认"
    target["updated_at"] = now.isoformat(timespec="seconds")
    return notes


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def find_duplicate(events: list[dict], incoming: dict, now: dt.datetime) -> dict | None:
    n_in = dedup_key(incoming["name"])
    if not n_in or incoming["name"] == MISSING:
        return None
    for ev in events:
        if ev.get("status") == "cancelled":
            continue
        n_ex = dedup_key(ev["name"])
        if n_ex and n_ex == n_in:
            return ev
        if n_ex and n_in and (n_ex in n_in or n_in in n_ex):
            return ev
        if n_ex and similar(n_ex, n_in) >= 0.85:
            same_deadline = ev.get("deadline") and ev["deadline"] == incoming.get("deadline")
            same_place = ev.get("location") and ev["location"] == incoming.get("location")
            same_org = ev.get("organizer") and ev["organizer"] == incoming.get("organizer")
            if sum([bool(same_deadline), bool(same_place), bool(same_org)]) >= 1:
                return ev
    return None


def load_store(path: Path) -> dict:
    if not path.exists():
        return {"version": 1, "updated_at": None, "events": []}
    # utf-8-sig：PowerShell / 记事本写出的 JSON 常带 BOM，按 utf-8 读会直接报错
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    data.setdefault("version", 1)
    data.setdefault("events", [])
    return data


def save_store(path: Path, store: dict, now: dt.datetime) -> None:
    store["updated_at"] = now.isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def render_table(events: list[dict]) -> str:
    head = "| 活动名称 | 类型 | 时间 | 地点 | 报名截止 | 面向人群 | 报名方式 | 主办方 | 来源 | 备注/待确认 |\n|---|---|---|---|---|---|---|---|---|---|\n"
    rows = []
    ordered = sorted(events, key=lambda e: e.get("deadline") or "9999")
    for e in ordered:
        note = e.get("credits") or ""
        if e.get("pending"):
            note = (note + "；待确认：" + "/".join(e["pending"])).strip("；")
        rows.append("| {name} | {cat} | {t} | {l} | {d} | {a} | {s} | {o} | {src} | {note} |".format(
            name=e["name"], cat=e["category"], t=e["event_time"], l=e["location"], d=e["deadline"],
            a=e["audience"], s=e["signup"], o=e["organizer"], src="、".join(e.get("source") or []), note=note or "—"))
    return head + ("\n".join(rows) if rows else "| _暂无活动_ | | | | | | | | | | |\n") + "\n"


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdout()
    ap = argparse.ArgumentParser(description="活动通知文本 → 结构化活动记录 → 本地活动库")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--input", help="原始通知文本文件（UTF-8）")
    src.add_argument("--stdin", action="store_true", help="从标准输入读取原始文本")
    ap.add_argument("--events", default="data/events.json", help="活动库路径（默认 data/events.json）")
    ap.add_argument("--table", default="data/events.md", help="人类可读表格输出路径；传 - 跳过")
    ap.add_argument("--source", default=MISSING, help="来源渠道，如 公众号 / QQ群 / 抖音 / 主办方提交")
    ap.add_argument("--source-url", default=None, help="来源链接（如有）")
    ap.add_argument("--dry-run", action="store_true", help="只输出抽取结果，不写库")
    ap.add_argument("--force", action="store_true", help="即使文本不像活动通知也强制入库（人工确认后用）")
    ap.add_argument("--now", default=None, help="覆盖当前时间（测试用），ISO 格式")
    ap.add_argument("--split", default=None, help="多来源批量：JSON 数组，每项 {text, source, source_url}")
    args = ap.parse_args(argv)
    for _k in ("events", "profiles", "table", "push_log", "feedback_log",
               "feedback", "archive_dir", "out", "plan"):
        if getattr(args, _k, None) and getattr(args, _k) not in ("-", ""):
            setattr(args, _k, str(_proj_path(getattr(args, _k))))

    now = dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now()

    if args.split:
        items = json.loads(Path(args.split).read_text(encoding="utf-8-sig"))
    elif args.stdin:
        # 交互终端下 --stdin 会一直等输入（平台里表现为「一直转圈」），提前拦下
        if sys.stdin.isatty():
            ap.error("--stdin 在等输入（当前是交互终端，会挂住）。"
                     "请改用 --input 文件 / --split JSON，或用管道喂入，例如：\n"
                     "  type notice.txt | python skills/event-ingest/scripts/ingest.py --stdin --source QQ群")
        items = [{"text": sys.stdin.read(), "source": args.source, "source_url": args.source_url}]
    elif args.input:
        # utf-8-sig：兼容 Windows 记事本 / PowerShell 写出的带 BOM 文件，避免活动名带上隐藏字符
        items = [{"text": Path(args.input).read_text(encoding="utf-8-sig"),
                  "source": args.source, "source_url": args.source_url}]
    else:
        ap.error("需要 --input / --stdin / --split 之一")
        return 2

    store = load_store(Path(args.events))
    report = {"added": [], "merged": [], "unchanged": [], "conflicts": [], "rejected": [], "redacted": []}

    for item in items:
        raw_text = item.get("text", "")
        masked, redacted = redact(raw_text)
        record = extract(masked, now)
        record["_raw"] = masked
        record["redacted"] = redacted
        if redacted:
            record["pending"] = sorted(set(record["pending"]) | {"privacy"})
        eventish, signals = looks_like_event(masked)
        if not eventish and not args.force:
            report["rejected"].append({
                "reason": f"不像活动通知（关键词信号 {signals} 个）；需要时用 --force 强制入库",
                "first_line": (masked.strip().split("\n") or [""])[0][:60],
            })
            continue
        incoming = to_event(record, item.get("source") or MISSING, item.get("source_url"), now)
        dup = find_duplicate(store["events"], incoming, now)
        if dup is None:
            if args.dry_run:
                report["added"].append({"would_add": incoming["name"], "id": incoming["id"], "pending": incoming["pending"]})
                continue
            store["events"].append(incoming)
            if redacted:
                report["redacted"].append({"name": incoming["name"], "types": redacted})
            report["added"].append({"name": incoming["name"], "id": incoming["id"], "pending": incoming["pending"]})
        else:
            notes = merge_into(dup, incoming, now)
            for n in notes:
                report["conflicts"].append({"id": dup["id"], "name": dup["name"], "note": n})
            report["merged"].append({"name": dup["name"], "id": dup["id"], "from": incoming["name"], "conflicts": notes,
                                     "pending": dup["pending"]})

    # 单来源统计：入库回执里必须说明「这些还没被第二个来源印证」
    single_source = [e for e in store["events"]
                     if e.get("status") != "cancelled" and not e.get("cross_verified")]
    report["single_source"] = {
        "count": len(single_source),
        "note": "以下活动只有单一来源，未经交叉验证" if single_source else "无",
        "ids": [e.get("id") for e in single_source][:10],
    }

    if not args.dry_run:
        save_store(Path(args.events), store, now)
        if args.table and args.table != "-":
            table_path = Path(args.table)
            table_path.parent.mkdir(parents=True, exist_ok=True)
            table_path.write_text(
                "# 活动库视图（按报名截止时间升序）\n\n"
                "> 由 skills/event-ingest/scripts/ingest.py 自动生成；主存储为 data/events.json。\n\n"
                + render_table([e for e in store["events"] if e.get("status") != "cancelled"]),
                encoding="utf-8",
            )
    print(json.dumps({"ok": True, "now": now.isoformat(timespec="seconds"), "report": report}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
