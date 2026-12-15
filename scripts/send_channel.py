#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主动递送·投递适配层（有网络，只负责把文案发出去）。

三阶段里这是“手”：
  - 阶段 2（企微群机器人 webhook）：POST 文本到群；
  - 阶段 2.5（企微自建应用消息）：push 到指定成员/标签，精准到人（需 corpid/appsecret/agentid）；
  - 阶段 3（QQ 私聊主动消息 / 微信订阅消息）：留接口，等资质与官方文档再填。

安全硬规则：webhook key / token / appsecret 只从环境变量读，**任何输出都不打印明文**。
用法
  python scripts/broadcast.py --json > /tmp/b.json
  python scripts/send_channel.py --dry-run --source-file /tmp/b.json     # 先看将发什么，不真发
  python scripts/send_channel.py --source-file /tmp/b.json               # 真发（需环境变量）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

WECOM_WEBHOOK_URL = "WECOM_WEBHOOK_URL"      # 完整 URL（含 key），或
WECOM_WEBHOOK_KEY = "WECOM_WEBHOOK_KEY"      # 仅 key，会自动拼前缀
WECOM_APP_CORPID = "WECOM_CORPID"            # 企微企业 ID
WECOM_APP_SECRET = "WECOM_APP_SECRET"        # 自建应用 secret（与 webhook key 不同）
WECOM_APP_AGENTID = "WECOM_AGENTID"          # 自建应用 agentid
WECOM_APP_TOUSER = "WECOM_TOUSER"            # "@all" 或 "userid1|userid2"
QQ_APP_SECRET = "QQBOT_APP_SECRET"


def read_text_file_or_stdin(src: str | None) -> str:
    if src and src != "-":
        return Path(src).read_text(encoding="utf-8")
    return sys.stdin.read()


def extract_text(payload: str) -> str:
    """接受纯文本，或 broadcast.py --json 输出的 JSON（取 text 字段）。"""
    s = payload.strip()
    if s.startswith("{"):
        try:
            return json.loads(s).get("text", "") or ""
        except ValueError:
            return s
    return s


def _load_env_file() -> None:
    """从 campus-event-radar/.env.local 读 KEY=VALUE 注入环境变量（不覆盖已存在的 env）。"""
    env_file = Path(__file__).resolve().parents[1] / ".env.local"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip(), v.strip()
        if k and k not in os.environ and v and not v.startswith("你的"):
            os.environ[k] = v


def wecom_webhook_url() -> str:
    url = os.environ.get(WECOM_WEBHOOK_URL)
    if url:
        return url
    key = os.environ.get(WECOM_WEBHOOK_KEY)
    if key:
        key = key.strip()
        if "key=" in key:  # 容错：用户可能误把整个 URL 填进 key 字段
            key = key.split("key=", 1)[1].strip()
        return "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=" + key
    return ""


def redact_url(url: str) -> str:
    if "key=" in url:
        return url.split("key=")[0] + "key=***"
    return url


def _fit_utf8(text: str, max_bytes: int = 2048) -> str:
    """企微 text content 上限 2048 字节（UTF-8），超长则截断，不切断中文。"""
    b = text.encode("utf-8")
    if len(b) <= max_bytes:
        return text
    return b[:max_bytes].decode("utf-8", errors="ignore")


def send_wecom(text: str) -> dict:
    """把文本 POST 到企微群机器人 webhook。返回其 JSON 响应。"""
    url = wecom_webhook_url()
    if not url:
        raise RuntimeError("缺少企微 webhook：请设置环境变量 " + WECOM_WEBHOOK_URL + " 或 " + WECOM_WEBHOOK_KEY)
    import urllib.request

    payload = json.dumps({"msgtype": "text", "text": {"content": _fit_utf8(text)}}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body)


def send_wecom_app(text: str, touser: str | None = None) -> dict:
    """企微自建应用消息：gettoken → message/send，精准推给成员/标签。

    凭证只读环境变量，不回显 token / secret。频率：同成员 ≤30 条/分钟（企微官方）。"""
    corpid = os.environ.get(WECOM_APP_CORPID)
    secret = os.environ.get(WECOM_APP_SECRET)
    agentid = os.environ.get(WECOM_APP_AGENTID)
    if not (corpid and secret and agentid):
        raise RuntimeError("缺企微应用消息配置：WECOM_CORPID / WECOM_APP_SECRET / WECOM_AGENTID")
    import urllib.parse
    import urllib.request

    token_url = "https://qyapi.weixin.qq.com/cgi-bin/gettoken?" + urllib.parse.urlencode(
        {"corpid": corpid, "corpsecret": secret})
    with urllib.request.urlopen(token_url, timeout=10) as resp:
        tk = json.loads(resp.read().decode("utf-8"))
    if tk.get("errcode") != 0:
        return tk

    touser = touser or os.environ.get(WECOM_APP_TOUSER, "@all")
    body = {"touser": touser, "msgtype": "text", "agentid": int(agentid),
            "text": {"content": _fit_utf8(text)}}
    send_url = "https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token=" + tk["access_token"]
    req = urllib.request.Request(send_url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_qq_group(text: str, group_openid: str) -> dict:
    """QQ 官方机器人主动发群消息（阶段 3）。依赖企业主体 + 主动消息权限，
    字段名与验签以 open.qq.com 官方文档为准，这里留清晰接口，不臆测协议。"""
    raise NotImplementedError(
        "QQ 主动消息需企业主体 + 权限申请，接入时按官方文档实现；"
        "现阶段请使用企微 webhook（阶段 2）或群内被动回复。")


def main(argv: list[str] | None = None) -> int:
    _load_env_file()
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="把广播文案投递（企微 webhook 或企微应用消息）")
    ap.add_argument("--source-file", default=None, help="broadcast.py --json 输出，或纯文本文件；不带则读 stdin")
    ap.add_argument("--mode", choices=("webhook", "app"), default="webhook",
                    help="webhook=群机器人；app=自建应用精准推送到人")
    ap.add_argument("--touser", default=None, help="(mode=app) 接收者，如 @all 或 userid1|userid2")
    ap.add_argument("--dry-run", action="store_true", help="只打印将发什么与目标，不真发")
    args = ap.parse_args(argv)

    text = extract_text(read_text_file_or_stdin(args.source_file))

    if args.dry_run:
        target = redact_url(url) if (url := wecom_webhook_url()) else "（未配置 webhook）"
        if args.mode == "app":
            cid = os.environ.get(WECOM_APP_CORPID)
            target = f"企微应用消息 → corpid={cid or '未配置'} → {args.touser or os.environ.get(WECOM_APP_TOUSER, '@all')}"
        print(f"→ 模式：{args.mode}  目标：{target}")
        print(f"→ 将发送 {len(text)} 字：")
        print(text)
        return 0

    if not text.strip():
        print("没有可发送的内容。", file=sys.stderr)
        return 1

    resp = send_wecom_app(text, args.touser) if args.mode == "app" else send_wecom(text)
    print(json.dumps({"errcode": resp.get("errcode"), "errmsg": resp.get("errmsg")}, ensure_ascii=False))
    return 0 if resp.get("errcode") == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())