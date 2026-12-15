#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ask.py — 一句话进、一句话出：把「用户说了什么」路由到对应脚本，返回可直接发给用户的回复。

为什么需要它
  平台里每多调一次工具，就多一轮模型往返（3 轮 ≈ 十几秒）。把「判断意图 + 调脚本 + 组织回复」
  收进一个脚本，平台只需 1 次调用。

用在哪
  1) YOYO Claw / QQ / 企微 的「一次调用」入口
  2) 定时任务：python scripts/ask.py "看看今天的推送" --now 2026-11-16
  3) 测试：一条命令验证整条链路
  4) 其他场景：把 data/ 换成「企业内部活动库」，同一脚本可用（标签体系可配）

用法
  python scripts/ask.py "这周有什么竞赛" --now 2026-11-16
  python scripts/ask.py "通知：校园摄影大赛报名，截止 11 月 26 日。" --source QQ群
  python scripts/ask.py "这条靠谱吗？帮我核实 程序设计竞赛" --now 2026-11-16
  python scripts/ask.py "我报名了 程序设计竞赛" --user anon-001
  python scripts/ask.py "别推讲座了" --user anon-001
  python scripts/ask.py "帮我把日程导到日历" --user anon-001 --out data/my.ics
  python scripts/ask.py "去年的比赛还查得到吗" --history
  python scripts/ask.py "看看今天的推送"
  python scripts/ask.py --json "这周有什么竞赛"     # 机器可读，便于其他程序集成
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
MATCH = ROOT / "skills" / "event-match" / "scripts" / "match.py"
VERIFY = ROOT / "skills" / "event-verify" / "scripts" / "verify.py"
FEEDBACK = ROOT / "scripts" / "feedback.py"
ICAL = ROOT / "scripts" / "ical.py"
DAILY = ROOT / "scripts" / "run_daily.py"

TAGS = ("讲座", "竞赛", "志愿", "社团", "招聘", "科研", "AI", "体育", "文艺")
PENDING_CN = {"name": "活动名称", "category": "类型", "event_time": "时间", "location": "地点",
              "deadline": "报名截止", "audience": "面向人群", "signup": "报名方式",
              "organizer": "主办方", "credits": "加分", "privacy": "隐私信息", "tags": "标签"}



def _proj_path(p):
    """把相对路径解析到「项目根」，避免因 cwd 不同而读写到别处的 data/。"""
    q = Path(p)
    if q.is_absolute():
        return q
    return (Path(__file__).resolve().parents[1] / q)

def cn_pending(items) -> str:
    return "、".join(PENDING_CN.get(x, x) for x in (items or [])) or "无"


def run(args: list[str], stdin_text: str | None = None) -> tuple[int, str, str]:
    # 可选参数没传时是 None：要把「--flag + None」整对去掉，只删 None 会留下悬空的 --flag
    argv: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a is None:
            i += 1
            continue
        if isinstance(a, str) and a.startswith("--") and i + 1 < len(args) and args[i + 1] is None:
            i += 2                      # 跳过 --flag 及其 None 值
            continue
        argv.append(a)
        i += 1
    p = subprocess.run([PY, *argv], cwd=str(ROOT), input=stdin_text, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout or "", p.stderr or ""



def default_user(profiles_path: str) -> str:
    """平台里说话的人默认是 operator；没有标记就用 anon-001。"""
    try:
        users = json.loads(Path(profiles_path).read_text(encoding="utf-8"))
    except Exception:
        return "anon-001"
    for u in users:
        if u.get("is_operator"):
            return u.get("user_id") or "anon-001"
    return (users[0].get("user_id") if users else "anon-001") or "anon-001"


def load_json(out: str) -> dict:
    try:
        return json.loads(out)
    except Exception:
        i = out.find("{")
        if i >= 0:
            try:
                return json.loads(out[i:])
            except Exception:
                return {}
    return {}


# ---------------- 意图识别（规则优先，可解释） ----------------
def detect(text: str) -> str:
    t = text.strip()
    # 外校名优先：我们只覆盖本校公开渠道，不该拿本校清单糊弄
    if re.search(r"(清华|北大|浙大|复旦|上交|中科大|武大|南大|哈工大)大学?|清华|北大|浙大", t):
        return "offtopic"
    if re.search(r"(靠谱|可信|准不准|核实|真的吗|有没有别的来源)", t):
        return "verify"
    if re.search(r"(退订|别推|不要再推|不想看|取消订阅)", t):
        return "unsubscribe"
    if re.search(r"(报名了|已报名|收藏|感兴趣|想参加)", t):
        return "signup"
    if re.search(r"(加到日历|导到日历|日程|日历订阅|\.ics)", t):
        return "calendar"
    if re.search(r"(今天.*推送|今日推送|每日推送|日报|播报)", t):
        return "daily"
    if re.search(r"(去年|历史|过期的|以前的|往期)", t):
        return "history"
    if re.search(r"(这周|最近|下周|有什么|哪些|清单|推荐)", t):
        return "query"
    if re.search(r"(通知|报名|截止|时间|地点|主办|讲座|比赛|竞赛|招新|招募)[：:，,]", t) or len(t) > 40:
        return "ingest"
    return "offtopic"



SCHOOLS = ("安徽大学", "合肥工业大学", "合工大", "安徽财经大学", "安财",
           "中国科学技术大学", "中科大", "安徽农业大学", "安徽医科大学", "安徽建筑大学")


def pick_school(text: str) -> str:
    """从提问里识别学校名（用于只查该校相关活动）。"""
    for s in SCHOOLS:
        if s in text:
            return s
    return ""


def school_of_event(ev: dict) -> str:
    """粗判一条活动属于哪个学校：看主办/地点/名称/来源链接里的校名。"""
    blob = " ".join(str(x) for x in (
        ev.get("organizer") or "", ev.get("location") or "", ev.get("name") or "",
        " ".join(ev.get("source_url") or []), " ".join(ev.get("source") or [])))
    aliases = {
        "安徽大学": ("安徽大学", "磬苑", "文典阁", "ahu.edu.cn"),
        "合肥工业大学": ("合肥工业大学", "合工大", "翡翠湖", "hfut.edu.cn"),
        "安徽财经大学": ("安徽财经大学", "安财", "aufе", "aufe.edu.cn"),
    }
    for school, keys in aliases.items():
        if any(k in blob for k in keys):
            return school
    return ""


def pick_tag(text: str) -> str:
    for tag in TAGS:
        if tag in text:
            return tag
    return ""


def pick_event_name(text: str) -> str:
    """从「核实 程序设计竞赛」「我报名了 程序设计竞赛」里取出活动名。"""
    cleaned = re.sub(r"(这条靠谱吗|帮我核实|核实一下|核实|我报名了|已报名|收藏|想参加|了)", " ", text)
    cleaned = re.sub(r"[「」\"'？?，,。！!]", " ", cleaned)
    parts = [p for p in cleaned.split() if len(p) >= 3]
    return max(parts, key=len) if parts else ""


# ---------------- 各意图的处理 ----------------
def do_ingest(text: str, args) -> tuple[str, dict]:
    rc, out, err = run([str(INGEST), "--stdin", "--source", args.source, "--events", args.events,
                        "--now", args.now], text)
    rep = load_json(out).get("report", {})
    added = rep.get("added") or []
    merged = rep.get("merged") or []
    rejected = rep.get("rejected") or []
    if added:
        a = added[0]
        pending = cn_pending(a.get("pending"))
        return (f"已入库「{a.get('name')}」。待确认：{pending}。", rep)
    if merged:
        m = merged[0]
        conflicts = m.get("conf conflicts") or []
        return (f"这条已经在库里（「{m.get('name')}」），已把本次来源合并。"
                f"{'发现冲突：' + str(len(m.get('conflicts') or [])) + ' 处，建议向主办方核实。' if m.get('conflicts') else ''}", rep)
    if rejected:
        return (f"这条不太像活动通知，我没有入库：{rejected[0].get('reason', '')}", rep)
    return ("已处理，但没有产生新增（内容可能与已有记录一致）。", rep)


def do_query(args) -> tuple[str, dict]:
    # 注意：查询不加 --limits —— 每日 3 条是「主动推送」的频控，用户主动问要看全量
    cmd = [str(MATCH), "--events", args.events, "--profiles", args.profiles,
           "--rank", "rules", "--now", args.now]
    if args.user:
        cmd += ["--user", args.user]
    rc, out, err = run(cmd)
    data = load_json(out)
    # 若提问里点名了学校，只保留该校相关活动（库里没有就直说）
    school = pick_school(getattr(args, "raw_text", "") or "")
    if school:
        store = json.loads(Path(args.events).read_text(encoding="utf-8")).get("events") or []
        keep_ids = {e.get("id") for e in store if school_of_event(e) == school}
        digs = []
        for dg in data.get("digests") or []:
            lines = []
            for ln in dg.split("\n"):
                name = ln.split("｜")[0].lstrip("- ·") if "｜" in ln else ""
                match = any((e.get("name") or "") and (e.get("name") in ln) and e.get("id") in keep_ids
                            for e in store)
                if ln.strip().startswith(("- ", "· ")) and name and not match:
                    continue
                lines.append(ln)
            digs.append("\n".join(lines))
        data["digests"] = digs
        if not keep_ids:
            return (f"库里目前没有与「{school}」相关、且仍在有效期内的活动；"
                    f"可以发一条该校通知给我，或用「这周有什么竞赛」看全部。", data)
    digests = data.get("digests") or []
    digest = digests[0] if digests else ""
    items = [ln.strip() for ln in digest.split("\n") if ln.strip().startswith("- ") and "得分" in ln]
    dropped = []
    for ln in digest.split("\n"):
        s = ln.strip().lstrip("- ").strip()
        if re.search(r"(超出|屏蔽|已达上限|已过期|窗口)", s) and len(s) < 60:
            dropped.append(s)
    if not items:
        return ("这周没有匹配到可推的活动（可能都已过期或被频控限制）。", data)
    lines = [f"给你挑了 {len(items)} 条（按兴趣与截止时间排序）：", ""]
    for ln in items[:3]:
        lines.append("· " + ln.lstrip("- ").replace("｜得分", "｜匹配度"))
        lines.append("")          # 每条之间空一行，避免挤成一片
    if dropped:
        lines.append("")
        lines.append("另外筛掉了：" + "；".join(dropped[:3]))
    return ("\n".join(lines), data)


def do_verify(text: str, args) -> tuple[str, dict]:
    name = pick_event_name(text) or text
    rc, out, err = run([str(VERIFY), "--events", args.events, "--name", name, "--now", args.now])
    data = load_json(out)
    rep = data.get("report") or data
    if not isinstance(rep, dict) or rep.get("score") is None:
        return (f"没找到「{name}」这条记录，可能还没入库。", data)
    reasons = [str(r) for r in (rep.get("reasons") or [])][:4]
    return (f"「{rep.get('name', name)}」可信度 {rep['score']}/100（只给证据强度，不判断真伪）：\n"
            + "\n".join("· " + r for r in reasons), data)


def do_signup(text: str, args) -> tuple[str, dict]:
    if not args.user:
        return ("需要知道你是谁才能更新画像：请带 --user。", {})
    name = pick_event_name(text)
    rc, out, _ = run([str(MATCH), "--events", args.events, "--profiles", args.profiles,
                      "--user", args.user, "--now", args.now])
    items = [e for e in (load_json(out).get("digests") or [])]
    store = json.loads(Path(args.events).read_text(encoding="utf-8"))["events"]
    target = None
    if name:
        target = next((e for e in store if name[:6] in (e.get("name") or "")), None)
    if target is None:
        return (f"没找到「{name or '你提到的活动'}」，可以说得更具体一点。", {})
    rc, out, err = run([str(FEEDBACK), "--profiles", args.profiles, "--events", args.events,
                        "--feedback-log", args.feedback, "--user", args.user,
                        "--event", target["id"], "--action", "signup", "--now", args.now])
    prof = json.loads(Path(args.profiles).read_text(encoding="utf-8"))
    u = next((x for x in prof if x.get("user_id") == args.user), {})
    return (f"记下了：你报名了「{target['name']}」。相关兴趣权重 +3，之后的推荐会更多考虑这类活动。"
            f"（当前兴趣：{u.get('interests')}）", {})


def do_unsubscribe(text: str, args) -> tuple[str, dict]:
    if not args.user:
        return ("需要知道你是谁才能改订阅：请带 --user。", {})
    tag = pick_tag(text)
    if not tag:
        return ("要退订哪一类？（讲座 / 竞赛 / 志愿 / 社团）", {})
    rc, out, err = run([str(FEEDBACK), "--profiles", args.profiles, "--events", args.events,
                        "--feedback-log", args.feedback, "--user", args.user,
                        "--tag", tag, "--action", "unsubscribe_tag", "--now", args.now])
    prof = json.loads(Path(args.profiles).read_text(encoding="utf-8"))
    u = next((x for x in prof if x.get("user_id") == args.user), {})
    return (f"好，以后不再推「{tag}」类。当前屏蔽：{u.get('muted_tags')}", {})


def do_calendar(args) -> tuple[str, dict]:
    out_path = Path(args.out or (ROOT / "data" / "my-events.ics"))
    cmd = [str(ICAL), "--events", args.events, "--out", str(out_path), "--now", args.now]
    if args.user:
        cmd += ["--user", args.user, "--feedback", args.feedback]
    rc, out, err = run(cmd)
    body = out_path.read_text(encoding="utf-8") if out_path.exists() else ""
    return (f"已生成日历文件 {out_path.name}：{body.count('BEGIN:VEVENT')} 个日程、"
            f"{body.count('BEGIN:VALARM')} 个闹钟（活动前 1 小时 / 截止前 1 天）。"
            f"订阅方式：python scripts/serve_feed.py --dir data", {})


def do_daily(args) -> tuple[str, dict]:
    rc, out, err = run([str(DAILY), "--events", args.events, "--now", args.now])
    text = out.split("== 今日广播")[-1] if "今日广播" in out else out
    keep = [ln for ln in text.split("\n") if ln.strip()][:16]
    return ("今日推送：\n" + "\n".join(keep), {})


def do_history(args) -> tuple[str, dict]:
    cmd = [str(MATCH), "--events", args.events, "--profiles", args.profiles,
           "--history", "--now", args.now]
    if args.user:
        cmd += ["--user", args.user]
    rc, out, err = run(cmd)
    dig = (load_json(out).get("digests") or [""])[0]
    items = [ln.strip() for ln in dig.split("\n") if ln.strip().startswith("- ")]
    if not items:
        return ("没有查到历史活动。", {})
    return ("历史活动（只查询，不参与推送）：\n" + "\n".join(items[:5]), {})



# ---------------- 无关问题的高情商接待 ----------------
SENSITIVE = re.compile(r"(查成绩|成绩查询|期末成绩|考试分数|改成绩|代写|代考|刷单|破解|查别人|开房|贷款|密码|身份证号)")
OFFTOPIC_KINDS = [
    ("study",   re.compile(r"(作业|论文|考试复习|挂科|绩点|选课|导师|保研)")),
    ("chitchat", re.compile(r"(天气|吃饭|食堂|好吃|游戏|电影|球赛|周末去哪)")),
    ("tech",    re.compile(r"(代码|bug|报错|python|算法|搭环境)")),
    ("other_school", re.compile(r"(清华|北大|浙大|复旦|上交|中科大|武大)")),
]

CAPABILITIES = ("帮你把群里的活动通知整理成清单", "按兴趣和截止时间提醒你别错过",
                "查一条活动靠不靠谱", "一句话把日程加进日历")


def offtopic_reply(text: str) -> str:
    """先接住用户的话，再说明我能做什么，最后给一个具体下一步。"""
    if re.fullmatch(r"[\s，,。.！!？?]*(你好|您好|在吗|hi|hello|嗨|哈喽)[\s，,。.！!？?]*",
                    text.strip(), re.I):
        return ("你好呀～我是活动雷达，专门帮你盯校园活动。\n"
                "可以发我一条通知让我整理，也可以直接问「这周有什么竞赛」「今天有什么快到期的」。\n"
                "想先看看效果的话，说一句「这周有什么活动」就行。")
    if SENSITIVE.search(text):
        return ("这个我帮不了，也不该帮（涉及账号、成绩或别人的隐私）。\n"
                "我能做的是活动信息这块：把通知整理成清单、提醒截止、查来源靠不靠谱。\n"
                "如果你是想问「某某活动什么时候截止」，直接发我就行。")

    for kind, pat in OFFTOPIC_KINDS:
        if pat.search(text):
            if kind == "study":
                return ("学习上的事我帮不上（不代写、不押题），但选课之外的活动我可以："
                        "讲座、竞赛、科研助理招募。\n"
                        "比如你问「这周有什么讲座」，我会把时间地点和要不要报名一起列出来。")
            if kind == "chitchat":
                return ("哈哈这个我大概只能陪你聊两句——我没有味觉也出不了门。\n"
                        "不过你要是想找点周末能去的活动（讲座、比赛、志愿），我可以给你列几条。\n"
                        "说「这周有什么活动」就行。")
            if kind == "tech":
                return ("写代码、调环境这些不是我擅长的，怕给你带偏。\n"
                        "我擅长的是活动信息：一条通知进来，我把它拆成时间/地点/截止/报名方式。\n"
                        "你要是有活动通知要整理，直接发我。")
            if kind == "other_school":
                return ("外校的活动我这里暂时没有收录（只覆盖本校公开渠道）。\n"
                        "如果那个学校发的是公开通知页，把链接发我，我可以帮你抽字段。\n"
                        "本校的我可以直接查：「这周有什么竞赛」。")

    return ("这个问题不在我的能力范围里，我不想硬编一个答案糊弄你。\n"
            "我能做的是活动信息：整理通知、提醒截止、查来源、加日历。\n"
            "如果手头有活动通知，发我一条试试？")


HELP = """我可以帮你：
· 入库：把一条通知整段发我（含“通知/报名/截止”等字样即可）
· 查询：「这周有什么竞赛」「下周三之前截止的有哪些」
· 核实：「这条靠谱吗」「帮我核实 程序设计竞赛」
· 订阅：说「我报名了 XXX」；说「别推讲座了」可退订
· 日历：说「帮我把日程导到日历」
· 推送：「看看今天的推送」；历史：「去年的比赛还查得到吗」
"""


def answer(text: str, args) -> tuple[str, str, dict]:
    intent = detect(text)
    if intent == "verify":
        reply, data = do_verify(text, args)
    elif intent == "unsubscribe":
        reply, data = do_unsubscribe(text, args)
    elif intent == "signup":
        reply, data = do_signup(text, args)
    elif intent == "calendar":
        reply, data = do_calendar(args)
    elif intent == "daily":
        reply, data = do_daily(args)
    elif intent == "history":
        reply, data = do_history(args)
    elif intent == "query":
        reply, data = do_query(args)
    elif intent == "ingest":
        reply, data = do_ingest(text, args)
    elif intent == "offtopic":
        reply, data = offtopic_reply(text), {}
    else:
        reply, data = HELP, {}
    return intent, reply, data


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="一句话进、一句话出（意图路由 + 调用 + 回复）")
    ap.add_argument("text", nargs="?", default="", help="用户说的话")
    ap.add_argument("--user", default=None)
    ap.add_argument("--now", default=None)
    ap.add_argument("--source", default="用户投递")
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--profiles", default="data/profiles.json")
    ap.add_argument("--feedback", default="data/feedback.jsonl")
    ap.add_argument("--out", default=None, help="日历输出路径（calendar 意图）")
    ap.add_argument("--json", action="store_true", help="输出 {intent, reply, data} 便于集成")
    ap.add_argument("--image", default=None, help="图片路径：走 OCR 识别后入库（等价于 ocr_image --ingest）")
    ap.add_argument("--dry-run", action="store_true", help="配合 --image：只抽取不写库")
    args = ap.parse_args(argv)
    for _k in ("events", "profiles", "table", "push_log", "feedback_log",
               "feedback", "archive_dir", "out", "plan"):
        if getattr(args, _k, None) and getattr(args, _k) not in ("-", ""):
            setattr(args, _k, str(_proj_path(getattr(args, _k))))

    if not args.user:
        args.user = default_user(args.profiles)

    # 图片直通：不用模型看图，直接调 ocr_image（多引擎 + 预处理 + 字段抽取）
    if getattr(args, "image", None):
        cmd = [str(ROOT / "scripts" / "ocr_image.py"), "--image", args.image,
               "--ingest", "--source", args.source, "--events", args.events, "--now", args.now]
        if args.dry_run:
            cmd += ["--dry-run"]
        rc, out, err = run(cmd)
        text = (out or err or "").strip()
        if args.json:
            print(json.dumps({"intent": "image_ocr", "reply": text, "ok": rc == 0},
                             ensure_ascii=False, indent=2))
        else:
            print(text or "OCR 未返回内容")
        return 0 if rc == 0 else 1

    if not args.text.strip():
        print(HELP)
        return 0

    args.raw_text = args.text
    intent, reply, data = answer(args.text, args)
    if args.json:
        print(json.dumps({"intent": intent, "reply": reply, "data": data}, ensure_ascii=False, indent=2))
    else:
        print(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
