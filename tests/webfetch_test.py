#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开网页采集适配器评测（不依赖外网，全部用本地 fixture）。

  python tests/webfetch_test.py
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    if hasattr(s, "reconfigure"):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "event-ingest" / "scripts"))

import fetch_web as fw  # noqa: E402
import ingest  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
FAILS: list[str] = []
TOTAL = 0
NOW = dt.datetime(2026, 11, 15, 9, 0, 0)


def check(cid, title, got, want):
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {cid} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(cid)


# W01 文本提取：含正文，不含 script/style 里的敏感干扰
article_html = (FIX / "web_article.html").read_text(encoding="utf-8")
text1 = fw.html_to_text(article_html)
check("W01", "html_to_text 提取正文且不含 script/style 内容",
      ["关于举办第六届校园摄影大赛的通知" in text1,
       "报名截止：2026年11月30日" in text1,
       "13812345678" not in text1, "20230101234" not in text1],
      [True, True, True, True])

# W02 链接提取：绝对化 + 过滤导航/附件
links = fw.extract_article_links((FIX / "web_list.html").read_text(encoding="utf-8"),
                                 "https://example.edu.cn/xshd/")
check("W02", "extract_article_links 只留文章详情、绝对化、过滤导航/附件",
      links,
      ["https://example.edu.cn/xshd/info/1003/12345.htm",
       "https://example.edu.cn/xshd/info/1003/23456.htm"])

# W03 编码：GBK 字节 + meta charset 正确解码
chinese = "活动地点：大学生活动中心"
gbk_bytes = chinese.encode("gbk")
decoded = fw._decode(gbk_bytes, "gbk")
check("W03", "GBK 字节按 charset 正确解码，meta charset 被识别",
      [decoded, fw._charset_from_meta('<head><meta charset="gbk"></head>')],
      [chinese, "gbk"])

# W04 端到端：file:// 抓本地页面 → 文本 → ingest 抽取字段
text4, final4 = fw.fetch_html(FIX.joinpath("web_article.html").resolve().as_uri())
rec = ingest.extract(fw.html_to_text(text4), NOW)
check("W04", "端到端：网页 → 抽取名称/截止/地点/主办方",
      [rec["name"], rec["deadline_iso"], rec["location"], rec["organizer"]],
      ["第六届校园摄影大赛", "2026-11-30", "大学生活动中心一楼大厅", "校团委"])

# W05–W08 借鉴 GNE 的正文密度提取 + 海报识别（本次真实爬取暴露）
complex_html = (FIX / "web_article_complex.html").read_text(encoding="utf-8")
main = fw.extract_main_text(complex_html)
check("W05", "extract_main_text 定位正文主体（不混导航/页脚链接）",
      ["校园歌手大赛" in main, "报名截止：2026年12月5日" in main,
       "联系我们" not in main, "网站地图" not in main],
      [True, True, True, True])

poster_html = (FIX / "web_poster.html").read_text(encoding="utf-8")
imgs = fw.extract_images(poster_html, "https://example.edu.cn/")
check("W06", "extract_images 提取海报图并绝对化", imgs, ["https://example.edu.cn/2026/1116/hd189.png"])
check("W07", "detect_image_poster 识别图片海报（有图且正文短）",
      [fw.detect_image_poster(fw.extract_main_text(poster_html), imgs, fw.extract_title(poster_html)),
       fw.detect_image_poster(main, [], fw.extract_title(complex_html))],
      [True, False])
check("W08", "extract_title 提取 h1", fw.extract_title(poster_html), "文典大讲堂第一百八十九讲")

# W09–W11 渠道配置化（--channel）：换学校/换栏目只改 sources.json
CHANNELS = [
    {"id": "src-ok", "type": "公开网页", "name": "某校通知公告", "mode": "list_url",
     "list_url": "https://example.edu.cn/tzgg/", "max": 3, "enabled": True},
    {"id": "src-off", "type": "公开网页", "name": "已停用渠道", "mode": "url",
     "url": "https://example.edu.cn/", "enabled": False},
    {"id": "src-empty", "type": "公开网页", "name": "没填 URL", "mode": "url", "enabled": True},
]
ch_ok, err_ok = fw.resolve_channel(CHANNELS, "src-ok")
check("W09", "--channel 命中渠道：返回 url/name/max，无错误",
      [ch_ok.get("id") if ch_ok else None, ch_ok.get("name") if ch_ok else None,
       ch_ok.get("max") if ch_ok else None, err_ok],
      ["src-ok", "某校通知公告", 3, ""])

ch_none, err_none = fw.resolve_channel(CHANNELS, "src-nope")
check("W10", "--channel 未登记：返回 None 且提示可用渠道",
      [ch_none, "未登记" in err_none, "src-ok" in err_none],
      [None, True, True])

ch_off, err_off = fw.resolve_channel(CHANNELS, "src-off")
_, err_empty = fw.resolve_channel(CHANNELS, "src-empty")
check("W11", "--channel 已禁用 / 未配 URL 都拒绝，并给出原因",
      [ch_off, "禁用" in err_off, "未配置" in err_empty],
      [None, True, True])

# W12–W15 网页正文适配：真实站点抓下来是「导航 + 面包屑 + 正文」，需要清洗后再交给 ingest
check("W12", "clean_page_title 去掉「- 部门/站点」尾巴",
      [fw.clean_page_title("关于国家留学基金委2027年瑞士互换奖学金项目的申报通知-国际交流与合作处（港澳台办公室）"),
       fw.clean_page_title("关于2026全国颠覆性技术创新大赛智能网联新能源汽车锦标赛报名的通知")],
      ["关于国家留学基金委2027年瑞士互换奖学金项目的申报通知",
       "关于2026全国颠覆性技术创新大赛智能网联新能源汽车锦标赛报名的通知"])

nav_body = "首页\n通知公告\n您的位置：首页 > 通知公告\n正文\n关于举办第七届人工智能应用创新大赛的通知\n各学院、各位同学：\n报名截止：2026 年 11 月 28 日 24:00。"
check("W13", "strip_nav_lines 剥掉前置导航/面包屑，保留标题与正文",
      fw.strip_nav_lines(nav_body),
      "关于举办第七届人工智能应用创新大赛的通知\n各学院、各位同学：\n报名截止：2026 年 11 月 28 日 24:00。")

text = fw.page_to_ingest_text("关于举办第七届人工智能应用创新大赛的通知", nav_body)
check("W14", "page_to_ingest_text 首行给出「活动名称：」，ingest 能据此抽名",
      [text.split("\n")[0], "活动名称：关于举办第七届人工智能应用创新大赛的通知" in text],
      ["活动名称：关于举办第七届人工智能应用创新大赛的通知", True])
rec = ingest.extract(text, NOW)
check("W15", "适配后的文本交给 ingest：活动名正确（CTA 尾巴「的通知」按设计清洗）、报名截止抽出",
      [rec.get("name"), bool(rec.get("deadline"))],
      ["关于举办第七届人工智能应用创新大赛", True])

# W16–W18 OCR 文本处理（图片海报：安徽财经大学法学院通知正文是图）
import ocr_image as ocr  # noqa: E402

check("W16", "despace_cjk 去掉 OCR 在汉字之间插入的空格（数字与年月日之间也清）",
      ocr.despace_cjk("讲 座 时 间 ： 2026 年 11 月 13 日"),
      "讲座时间：2026年 11月 13日")

ocr_raw = "安财学大讲堂第68期《金融法中的公法与私法讲座时间：2026 年 11 月 13 日（周五）15：00\n地点：西校图书馆三楼学术报告厅汀巾且\n主办单位：安徽财经大学法学院汀巾且"
structured = ocr.structure_text(ocr_raw, override_title="安财法学大讲堂（68）宋晓燕教授讲座预告")
check("W17", "structure_text：页面标题覆盖 OCR 首行；地点/主办剪掉尾部噪声",
      [structured.split("\n")[0],
       "地点：西校图书馆三楼学术报告厅" in structured,
       "主办单位：安徽财经大学法学院" in structured,
       "汀巾且" in structured],
      ["活动名称：安财法学大讲堂（68）宋晓燕教授讲座预告", True, True, False])

check("W18", "structure_text：无字段标签时也补「活动名称：」首行，且不丢失原文",
      ocr.structure_text("一 段 没 有 任 何 字 段 标 签 的 话"),
      "活动名称：一段没有任何字段标签的话")


# W19–W20：链接收紧 + 首页硬拒（真实抓取暴露的两个缺陷）
home_html = (FIX / "web_home.html").read_text(encoding="utf-8")
check("W19", "首页/栏目/搜索/计数类链接全被过滤（只留文章详情）",
      fw.extract_article_links(home_html, "https://www.example.edu.cn/"), [])

import subprocess as _sp
_home = _sp.run([sys.executable, str(ROOT / "scripts" / "fetch_web.py"),
                 "--url", (FIX / "web_home.html").as_uri(), "--source", "学校官网",
                 "--dry-run", "--now", "2026-11-17"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
check("W20", "首页整页入库被拒（退出码 3、无 would_add、有明确提示）",
      [_home.returncode, '"would_add"' in (_home.stdout or ""),
       "这看起来是首页" in ((_home.stdout or "") + (_home.stderr or ""))],
      [3, False, True])

print()
# W21–W23：OCR 引擎适配层（多引擎 + 预处理）
import ocr_backends as ob  # noqa: E402

_names = ob.available()
check("W21", "至少有一个可用 OCR 引擎", bool(_names) and (sys.platform != "win32" or "windows" in _names), True)

_higher = ob.score_text("活动名称：学术讲座 时间：11月24日 14:30 地点：理工楼")
_lower = ob.score_text("讲 座 时 间 1 1 月 2 4 日")
check("W22", "质量分能区分好坏 OCR（好 > 差）", _higher > _lower, True)

_poster = ROOT / "evidence" / "screenshots" / "poster_sample.png"
if _poster.exists():
    _prep = ob.prepare(_poster)
    check("W23", "预处理输出绝对路径且文件存在",
          bool(_prep.is_absolute() and _prep.exists()), True)

# W24–W25：OCR 归一与标题保留
check("W24", "拆分数字归一（1 1 月 → 11 月）",
      ob.normalize_text("2026 年 1 1 月 24 日"), "2026年11月24日")
_st = ocr.structure_text("学术讲座:具身智能与机器人安徽大学。人工智能学院讲座时间2026年11月24日14:30")
check("W25", "标题在字段标签前保留（不被当噪音删）",
      _st.splitlines()[0].startswith("活动名称：学术讲座"), True)

# W26–W39：详情页标题、导航和报名截止的边界
title = "2026-2027学年校园创新大赛"
check("W26", "多级面包屑与站点后缀，保留学年连字符",
      fw.clean_page_title(f"当前位置：首页 / 通知公告 / 正文 / {title} - 科研院"), title)
check("W27", "去掉连续重复标题，保留短正文和含数字的字段",
      fw.page_to_ingest_text(title, f"首页 / 通知公告 / 正文\n{title}\n{title}\n各学院：\n地点：A座"),
      f"活动名称：{title}\n各学院：\n地点：A座")
check("W28", "数学比较符不是导航", fw.strip_nav_lines("要求：成绩 > 80 分"), "要求：成绩 > 80 分")


def deadline_fields(body):
    record = ingest.extract(fw.page_to_ingest_text(title, body), NOW)
    return record["deadline"], record["deadline_iso"], "deadline" in record["pending"]


check("W29", "正式通知中的提交日期不含句尾",
      deadline_fields("请于 2026 年 11 月 30 日前提交申请。"),
      ("2026 年 11 月 30 日", "2026-11-30", False))
check("W30", "标签后只取日期和时间",
      deadline_fields("报名截止时间为2026年11月30日 17:00，请各学院及时报送。"),
      ("2026年11月30日 17:00", "2026-11-30", False))
check("W31", "未知截止不借用后文日期",
      deadline_fields("报名截止时间另行通知，讲座将于11月30日举行。"), (None, None, True))
check("W32", "无效日历日期待确认", deadline_fields("报名截止：2026年2月30日"), (None, None, True))
check("W33", "短句日期不带后文", deadline_fields("截止时间为11月30日请勿迟交"),
      ("11月30日", "2026-11-30", False))
check("W34", "日期选项待确认", deadline_fields("报名截止：11月20日或11月21日"), (None, None, True))
check("W35", "保留相对时间与时刻", deadline_fields("报名截止：明天 17:00。"),
      ("明天 17:00", (NOW + dt.timedelta(days=1)).date().isoformat(), False))
check("W36", "下周五和中文时刻", deadline_fields("报名截止：下周五晚上七点"),
      ("下周五晚上七点", "2026-11-20", False))
check("W37", "大后天不能识别成后天", deadline_fields("截止日：大后天"),
      ("大后天", "2026-11-18", False))
check("W38", "不跨句匹配提交动词",
      deadline_fields("活动于11月28日之前举行。提交方式另行通知。"), (None, None, True))
check("W39", "HTML 转义的面包屑与标题",
      fw.clean_page_title(fw.extract_title("<h1>首页 &gt; 通知公告 &gt; AI &amp; 机器人论坛</h1>")),
      "AI & 机器人论坛")

print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)