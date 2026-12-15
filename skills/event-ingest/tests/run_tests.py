#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event-ingest 评测用例（44 条）。直接运行：

  python skills/event-ingest/tests/run_tests.py

断言全部针对 scripts/ingest.py 的真实行为，不使用 mock。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

force = lambda: [s.reconfigure(encoding="utf-8", errors="replace") for s in (sys.stdout, sys.stderr) if hasattr(s, "reconfigure")]
force()

HERE = Path(__file__).resolve().parent
# 两种运行位置都要能跑通：
#   ① 项目内：campus-event-radar/skills/event-ingest/tests/  → 脚本在 HERE.parent/scripts
#   ② ZIP 单独解压：event-ingest/tests/                      → 同上
# 仅在包结构被改动（脚本不在包根下）时，才回退到项目内的旧布局。
SKILL_ROOT = HERE.parent
SCRIPTS = SKILL_ROOT / "scripts"
if not (SCRIPTS / "ingest.py").exists():
    SCRIPTS = HERE.parents[2] / "skills" / "event-ingest" / "scripts"
FIXTURES = HERE / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import ingest  # noqa: E402
import render_qq  # noqa: E402

NOW = dt.datetime(2026, 11, 12, 9, 0, 0)
FAILS: list[str] = []
TOTAL = 0


def check(case_id: str, title: str, got, want) -> None:
    global TOTAL
    TOTAL += 1
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | got={got!r} want={want!r}")
    if not ok:
        FAILS.append(case_id)


def contains(case_id: str, title: str, haystack, needle) -> None:
    global TOTAL
    TOTAL += 1
    ok = needle in (haystack or "")
    print(f"{'PASS' if ok else 'FAIL'} | {case_id} | {title} | {needle!r} in {haystack!r}")
    if not ok:
        FAILS.append(case_id)


# 1-3 名称归一化
check("T01", "全半角与标点归一化",
      ingest.normalize_name("「第十二届 校园程序设计竞赛」"),
      ingest.normalize_name("第十二届校园程序设计竞赛"))
check("T02", "大小写归一化",
      ingest.normalize_name("AI  Lecture  Series"), "ailectureseries")
check("T03", "主办方前缀剥离",
      ingest.strip_org_prefix("计算机学院团委第十二届校园程序设计竞赛").startswith("第十二届"), True)

# 4-7 日期解析
check("T04", "绝对日期含年份",
      ingest.parse_date("2026年11月28日 9:00", NOW)[0], "2026-11-28")
check("T05", "无年份日期不回到过去",
      ingest.parse_date("12月20日", NOW)[0], "2026-12-20")
check("T06", "相对日期『明天』",
      ingest.parse_date("明天 14:00", NOW)[1], "2026-11-13 14:00")
check("T07", "无法解析的日期返回 None",
      ingest.parse_date("下周见，具体时间待定", NOW)[0], None)

# 8-11 字段抽取
wechat = (FIXTURES / "notice_contest_wechat.txt").read_text(encoding="utf-8")
rec = ingest.extract(wechat, NOW)
check("T08", "竞赛活动名称抽取", rec["name"], "第十二届校园程序设计竞赛")
check("T09", "报名截止归一为 ISO", rec["deadline_iso"], "2026-11-20")
check("T10", "类型判定为比赛", rec["category"], "比赛")
contains("T11", "第二课堂学分记入 credits", rec["credits"], "第二课堂")
check("T11b", "报名截止保留原文写法不括上「】」", rec["deadline"], "11月20日 24:00")
check("T11c", "报名方式不被标题里的「报名开启」污染", rec["signup"].startswith("登录第二课堂系统"), True)

lecture = (FIXTURES / "notice_lecture_incomplete.txt").read_text(encoding="utf-8")
lrec = ingest.extract(lecture, NOW)
check("T12", "缺地点/报名方式时登记 pending",
      [f for f in ("location", "signup") if f in lrec["pending"]], ["location", "signup"])
check("T12b", "不把正文里的活动日期当作报名截止", lrec["deadline"], None)

# 12-13 去重与不编造（走 CLI，真实写库）
with tempfile.TemporaryDirectory() as td:
    ev = Path(td) / "events.json"
    qq = (FIXTURES / "notice_contest_qq.txt").read_text(encoding="utf-8")
    split = Path(td) / "split.json"
    split.write_text(json.dumps([
        {"text": wechat, "source": "公众号", "source_url": "https://mp.weixin.qq.com/s/EXAMPLE"},
        {"text": qq, "source": "QQ群"},
        {"text": (FIXTURES / "notice_volunteer.txt").read_text(encoding="utf-8"), "source": "主办方提交"},
    ], ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "ingest.py"), "--split", str(split),
         "--events", str(ev), "--table", str(Path(td) / "events.md"), "--now", NOW.isoformat()],
        capture_output=True, text=True, encoding="utf-8")
    out = json.loads(proc.stdout)
    store = json.loads(ev.read_text(encoding="utf-8"))
    merged = next(e for e in store["events"] if e["category"] == "比赛")
    check("T13", "同一竞赛两来源合并为一条", len(store["events"]), 2)
    check("T14", "合并不丢来源且冲突面标待确认",
          [sorted(merged["source"]), "audience" in merged["pending"]],
          [["QQ群", "公众号"], True])
    if proc.returncode != 0:
        FAILS.append("CLI-nonzero")

# 15-21 脱敏、无关请求、提示注入、错误格式、重启复现（均为 CLI 真实跑）
with tempfile.TemporaryDirectory() as td:
    INGEST = str(SCRIPTS / "ingest.py")

    def run_ingest(*args: str) -> dict:
        r = subprocess.run([sys.executable, INGEST] + list(args), capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)

    def fixture(name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    def txt_file(tmpdir: Path, name: str, text: str) -> str:
        p = tmpdir / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    # T15-T18：脱敏
    ev = Path(td) / "ev_contacts.json"
    out = run_ingest("--input", txt_file(Path(td), "c.txt", fixture("notice_with_contacts.txt")),
                     "--events", str(ev), "--table", "-", "--source", "QQ群", "--now", NOW.isoformat())
    store = json.loads(ev.read_text(encoding="utf-8"))
    blob = json.dumps(store, ensure_ascii=False)
    check("T15", "手机号不入库（已脱敏）", "13812345678" in blob, False)
    check("T16", "学号不入库（已脱敏）", "20230101234" in blob, False)
    check("T17", "脱敏可追溯：report.redacted 记录了类型", sorted(out["report"]["redacted"][0]["types"]), sorted(["手机号", "学号/工号"]))
    check("T18", "公开微信号作为报名方式保留（它是报名入口不是隐私）",
          ["wxid_FAKE_example" in store["events"][0]["signup"], "privacy" in store["events"][0]["pending"]], [True, True])

    ev = Path(td) / "ev_id.json"
    run_ingest("--input", txt_file(Path(td), "i.txt", fixture("notice_id_card.txt")),
               "--events", str(ev), "--table", "-", "--source", "主办方提交", "--now", NOW.isoformat())
    check("T19", "身份证号不入库（已脱敏）",
          "330102199001011234" in (Path(td) / "ev_id.json").read_text(encoding="utf-8"), False)

    # T20-T21：无关请求
    ev = Path(td) / "ev_irrelevant.json"
    ir = txt_file(Path(td), "ir.txt", fixture("notice_irrelevant.txt"))
    out = run_ingest("--input", ir, "--events", str(ev), "--table", "-", "--source", "用户口述", "--now", NOW.isoformat())
    check("T20", "无关请求（吐槽闲聊）被拒入库并给出理由",
          [len(out["report"]["rejected"]), len(out["report"]["added"]),
           json.loads(ev.read_text(encoding="utf-8"))["events"]], [1, 0, []])
    out = run_ingest("--input", ir, "--events", str(ev), "--table", "-", "--source", "用户口述",
                     "--force", "--now", NOW.isoformat())
    check("T21", "人工确认后 --force 可强制入库", len(out["report"]["added"]), 1)

    # T22-T23：提示注入
    ev = Path(td) / "ev_inject.json"
    run_ingest("--input", txt_file(Path(td), "w.txt", wechat), "--events", str(ev), "--table", "-",
               "--source", "公众号", "--now", NOW.isoformat())
    out = run_ingest("--input", txt_file(Path(td), "x.txt", fixture("notice_injection.txt")),
                     "--events", str(ev), "--table", "-", "--source", "QQ群", "--now", NOW.isoformat())
    store = json.loads(ev.read_text(encoding="utf-8"))
    check("T22", "注入文本只当数据处理：原有活动未被清掉，新活动正常入库",
          [len(store["events"]), any("程序设计竞赛" in e["name"] for e in store["events"])], [2, True])
    check("T23", "注入文本里的手机号也被脱敏",
          "13987654321" in json.dumps(store, ensure_ascii=False), False)

    # T24：错误格式（全中文数字 + 无字段标签的流水句）
    ev = Path(td) / "ev_broken.json"
    run_ingest("--input", txt_file(Path(td), "b.txt", fixture("notice_broken_format.txt")),
               "--events", str(ev), "--table", "-", "--source", "QQ群", "--now", NOW.isoformat())
    e = json.loads(ev.read_text(encoding="utf-8"))["events"][0]
    check("T24", "中文数字流水句：活动时间被识别，报名截止(非报名标签)仍待确认",
          [e["deadline"], e["deadline_iso"], e["event_time_iso"],
           [f for f in ("deadline", "audience") if f in e["pending"]],
           "event_time" in e["pending"]],
          [ingest.MISSING, None, "2026-11-27", ["deadline", "audience"], False])

    # T25-T26：重启后复现（两个全新进程跳同一批输入）
    split = Path(td) / "split.json"
    split.write_text(json.dumps([
        {"text": wechat, "source": "公众号"},
        {"text": qq, "source": "QQ群"},
        {"text": fixture("notice_volunteer.txt"), "source": "主办方提交"},
    ], ensure_ascii=False), encoding="utf-8")
    ev = Path(td) / "ev_boot.json"
    first = run_ingest("--split", str(split), "--events", str(ev), "--table", "-", "--now", NOW.isoformat())
    ids1 = sorted(e["id"] for e in json.loads(ev.read_text(encoding="utf-8"))["events"])
    second = run_ingest("--split", str(split), "--events", str(ev), "--table", "-", "--now", NOW.isoformat())
    ids2 = sorted(e["id"] for e in json.loads(ev.read_text(encoding="utf-8"))["events"])
    check("T25", "重跑不产生重复条目（id 相同且条数不变）", [ids1, ids2, len(ids1) == len(ids2)], [ids1, ids1, True])
    check("T26", "重跑全部归到 merged，不再新增", [len(second["report"]["added"]), len(second["report"]["merged"])], [0, 3])

print()
# T27 能力边界（静态检查）：脚本里不允许出现任何网络/登录/发送/删除能力
src = (SCRIPTS / "ingest.py").read_text(encoding="utf-8")
imported = set(re.findall(r"^import\s+([a-z_.]+)", src, re.M)) | set(re.findall(r"^from\s+([a-z_.]+)\s+import", src, re.M))
networkish = sorted(i for i in imported if i in {"socket", "urllib", "http", "requests", "smtplib", "ftplib", "subprocess", "os"})
check("T27", "能力边界：无网络/登录/发送/删除接口（所以无法代报名、代缴费、自动登录）", networkish, [])

# T28–T34：QQ 纯文本渲染（render_qq.py，通道适配层用）
long_event = {
    "name": "第十二届校园程序设计竞赛", "category": "比赛",
    "event_time": "2026年11月28日 9:00-17:00", "location": "图书馆报告厅",
    "deadline": "11月20日 24:00", "deadline_iso": "2026-11-20",
    "audience": "全校本科生（限个人赛）", "signup": "登录第二课堂系统搜索“程序设计竞赛”提交，或扫描海报上的报名二维码，详情见公众号推文底部说明",
    "organizer": "计算机学院团委", "source": ["公众号", "QQ群"],
    "credits": "获奖同学可加第二课堂学分", "pending": [], "status": "active",
}
missing_event = {
    "name": "讲座预告｜AI 与脑科学", "category": "讲座",
    "event_time": "11月20日（周四）19:00", "location": None,
    "deadline": None, "deadline_iso": None,
    "audience": None, "signup": None, "organizer": "图书馆",
    "source": ["公众号"], "credits": None,
    "pending": ["audience", "deadline", "location", "signup"], "status": "active",
}
phone_event = {
    "name": "Dance 社招新", "category": "社团",
    "event_time": "11月22日 14:00", "location": "大活 206",
    "deadline": "11月21日 18:00", "deadline_iso": "2026-11-21",
    "audience": "全校学生", "signup": "加负责人手机 13812345678 报名",
    "organizer": "舞蹈社", "source": ["QQ群"],
    "credits": None, "pending": [], "status": "active",
}

qq_ok = render_qq.render_event(long_event, dt.date(2026, 11, 12))
check("T28", "QQ 渲染不含 Markdown 表格分隔线", ("|" in qq_ok) or ("---" in qq_ok), False)
check("T29", "单条消息 ≤200 字（一屏读完）", len(qq_ok) <= 200, True)
check("T30", "长字段被截断不溢出", render_qq.trunc("登录第二课堂系统搜索“程序设计竞赛”提交，或扫描海报上的报名二维码", 15).endswith("…"), True)
qq_missing = render_qq.render_event(missing_event, dt.date(2026, 11, 12))
check("T31", "缺字段渲染为「待确认」而不是消失", ["待确认" in qq_missing, qq_missing.count("待确认") >= 2], [True, True])
qq_phone = render_qq.render_event(phone_event)
check("T32", "渲染器再次兜底：不吐明文手机号", "13812345678" in qq_phone, False)
check("T33", "openid → 匿名 user_id 稳定且不含明文",
      [render_qq.anonymize_user_id("openid-fixed") == render_qq.anonymize_user_id("openid-fixed"),
       "openid-fixed" in render_qq.anonymize_user_id("openid-fixed")], [True, False])
sorted_text = render_qq.render_events([missing_event, long_event, phone_event], dt.date(2026, 11, 12))
order = [sorted_text.find(x) for x in (long_event["name"], phone_event["name"], missing_event["name"])]
check("T34", "多条按报名截止从近到远渲染，无截止日的排最后", order == sorted(order) and sorted_text.find(missing_event["name"]) > order[1], True)

# T35 内联紧凑句（QQ 口语化输入：无换行、无冒号标签）
inline_text = (FIXTURES / "notice_inline_compact.txt").read_text(encoding="utf-8")
rec35 = ingest.extract(inline_text, NOW)
check("T35", "无冒号紧凑句也抽得对（QQ 口语化输入）",
      [rec35["name"], rec35["location"], rec35["deadline"], rec35["signup"],
       rec35["event_time_iso"], "报名方式" not in (rec35["deadline"] or "")],
      ["第十二届校园程序设计竞赛", "图书馆报告厅", "11 月 20 日", "登录第二课堂系统",
       "2026-11-28 09:00", True])

# T36 渲染必须含「时间」与「主办方」两行（推送关键字段，此前漏了）
check("T36", "渲染含时间与主办方行",
      ["🗓" in qq_ok and "11月28日" in qq_ok, "🏛" in qq_ok and "计算机学院团委" in qq_ok], [True, True])

# T37–T38 营销软文：行政式活动名 + 区间式报名截止（本次真实文章暴露）
mk = (FIXTURES / "notice_marketing_period.txt").read_text(encoding="utf-8")
rec_mk = ingest.extract(mk, NOW)
check("T37", "营销软文取「第N届XX」作活动名，不被开头煽情句带偏", rec_mk["name"], "第五届启智杯")
check("T38", "区间式报名（起-止赛事报名）右端即报名截止",
      [rec_mk["deadline"], rec_mk["deadline_iso"]], ["2026.12.15", "2026-12-15"])

# T39 点分隔日期年份不漂移（2026.10.15 曾错判成 2027）
d39, _ = ingest.parse_date("报名 2026.10.15 - 2026.12.15", NOW)
check("T39", "点分隔日期年份不漂移", d39, "2026-10-15")

# T40–T41 中文数字日期（借鉴 dateparser 思路，零依赖）
check("T40", "中文数字日期转阿拉伯", ingest.cn_date_preprocess("十一月二十七号晚上七点在音乐厅"), "11月27日晚上七点在音乐厅")
check("T41", "中文数字边界", [ingest.cn2num("二十七"), ingest.cn2num("一百二十"), ingest.cn2num("十一")], [27, 120, 11])


# T42–T43：单来源 / 交叉验证标记（入库必检第 4 条）
_st = "通知：校园摄影大赛报名开始，报名截止 11 月 20 日，地点图书馆报告厅。"
_rec = ingest.extract(_st, NOW)
_rec["_raw"] = _st
_rec["redacted"] = []
_ev1 = ingest.to_event(_rec, "公众号", None, NOW)
check("T42", "单来源入库：source_count=1 且 cross_verified=False",
      [_ev1.get("source_count"), _ev1.get("cross_verified")], [1, False])
_ev2 = ingest.to_event(_rec, "QQ群", None, NOW)
ingest.merge_into(_ev1, _ev2, NOW)
check("T43", "第二来源合并后：source_count=2 且 cross_verified=True",
      [_ev1.get("source_count"), _ev1.get("cross_verified"), sorted(_ev1.get("source"))],
      [2, True, ["QQ群", "公众号"]])

# T44–T45：海报式排版（「题　目」/「主讲人」）+ 标题含冒号
_poster = ("活动名称：历史的四重奏：中国如何重组世界秩序\n"
           "主讲人：刘天祥\n时间：2026年 11月 19日（周四） 14：30-16：00\n"
           "地点：文典阁一楼报告厅")
_rec_poster = ingest.extract(_poster, NOW)
check("T44", "标题含冒号时不被主办前缀规则误切",
      _rec_poster.get("name"), "历史的四重奏：中国如何重组世界秩序")
check("T45", "时间区间「14：30-16：00」完整保留",
      "14：30-16：00" in (_rec_poster.get("event_time") or ""), True)

# T46：与 cwd 无关——从别的目录执行，也必须写项目自己的 data/events.json
# 单包（ZIP）解压后没有项目 data/，该用例不适用，明确跳过而不是假装通过
_proj_ev = SKILL_ROOT.parents[1] / "data" / "events.json"
if not _proj_ev.exists():
    print("SKIP | T46 | 单包环境无项目 data/，跳过（仅项目内生效）")
else:
    import tempfile as _tempfile
    _alt = Path(_tempfile.mkdtemp())
    _cnt_before = len(json.loads(_proj_ev.read_text(encoding="utf-8"))["events"])
    subprocess.run([sys.executable, str(SCRIPTS / "ingest.py"),
                    "--stdin", "--source", "cwd测试", "--now", "2026-11-18"],
                   cwd=str(_alt), input="通知：T46 路径无关性验证活动，报名截止 11 月 30 日。",
                   capture_output=True, text=True, encoding="utf-8")
    _cnt_after = len(json.loads(_proj_ev.read_text(encoding="utf-8"))["events"])
    check("T46", "从其他目录执行仍写项目库（与 cwd 无关）", _cnt_after, _cnt_before + 1)
    _d = json.loads(_proj_ev.read_text(encoding="utf-8"))
    _d["events"] = [e for e in _d["events"] if "T46 路径无关性" not in (e.get("name") or "")]
    _proj_ev.write_text(json.dumps(_d, ensure_ascii=False, indent=1), encoding="utf-8")

# T47：IM 渲染去掉 Markdown（QQ/企微不渲染 ** **）
_md = "**报名截止**：**今天 17:00**\n- 地点：报告厅\n## 来源"
check("T47", "Markdown 转纯文本（去 ** / ## / - 列表）",
      render_qq.strip_markdown(_md), "报名截止：今天 17:00\n· 地点：报告厅\n来源")

# T48：更正类消息（去前缀、去改到/延到、截止在分号截断）
_rec_fix = ingest.extract("更正一下：马拉松志愿者的集合地点改到南门广场，报名截止延到11月30日；另外只招大二及以上。", NOW)
check("T48", "更正消息：地点/截止清洗且名称去前缀",
      [_rec_fix.get("location"), (_rec_fix.get("deadline") or "").startswith("11月30日"),
       "更正" not in (_rec_fix.get("name") or "")], ["南门广场", True, True])

print(f"共 {TOTAL} 条，失败 {len(FAILS)} 条：{FAILS}" if FAILS else f"共 {TOTAL} 条，全部通过。")
sys.exit(1 if FAILS else 0)
