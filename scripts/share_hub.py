#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""share_hub.py — 一个 Bot 发布、其他 Bot 订阅的最小「共享活动库」。

解决什么问题
  现在 data/events.json 是本机的，A 入库后 B 看不到。这里用标准库起一个只读为主的小服务：
    GET  /health          → {"ok":true,"events":N}
    GET  /events          → {"code":0,"data":{"items":[...]}}（供 pull_hub.py / campus_sync 消费）
    GET  /events.ics      → 日历订阅源
    POST /ingest          → 需要 X-Hub-Token；把一条通知入库（发布者用）
  零依赖、只读为主、默认只监听本机；跨机部署时自己换成 https 并加鉴权。

用法
  python scripts/share_hub.py --port 8790 --token demo-token
  # 发布（另一个终端）
  curl -s -X POST http://127.0.0.1:8790/ingest -H "X-Hub-Token: demo-token" \
       -H "Content-Type: application/json" -d "{\"text\":\"通知：...\",\"source\":\"QQ群\"}"
  # 订阅（另一个 Bot）
  python scripts/pull_hub.py --url http://127.0.0.1:8790/events
"""
from __future__ import annotations

import argparse
import http.server
import json
import socketserver
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
ICAL = ROOT / "scripts" / "ical.py"
PY = sys.executable
TOKEN = ""

# 平台字段 → 对外字段（保持与 campus_sync 的 field_map 对齐）
def to_item(ev: dict) -> dict:
    return {
        "noticeId": ev.get("id"),
        "title": ev.get("name"),
        "dept": ev.get("organizer") if ev.get("organizer") not in (None, "待确认") else "",
        "publishTime": ev.get("created_at") or ev.get("updated_at") or "",
        "url": (ev.get("source_url") or [""])[0],
        "content": "\n".join([
            f"报名截止：{ev.get('deadline')}" if ev.get("deadline") not in (None, "待确认") else "",
            f"活动时间：{ev.get('event_time')}" if ev.get("event_time") not in (None, "待确认") else "",
            f"地点：{ev.get('location')}" if ev.get("location") not in (None, "待确认") else "",
            f"报名方式：{ev.get('signup')}" if ev.get("signup") not in (None, "待确认") else "",
            f"来源：{'、'.join(ev.get('source') or [])}",
        ]).strip(),
    }


class Handler(http.server.BaseHTTPRequestHandler):
    events_path: Path = ROOT / "data" / "events.json"

    def log_message(self, *a):        # 静音
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _events(self) -> list[dict]:
        try:
            return json.loads(self.events_path.read_text(encoding="utf-8")).get("events") or []
        except Exception:
            return []

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, json.dumps({"ok": True, "events": len(self._events())}).encode())
            return
        if self.path.startswith("/events.ics"):
            out = Path(tempfile.mkdtemp()) / "hub.ics"
            subprocess.run([PY, str(ICAL), "--events", str(self.events_path), "--out", str(out)],
                           cwd=str(ROOT), capture_output=True)
            body = out.read_bytes() if out.exists() else b""
            self._send(200, body, "text/calendar; charset=utf-8")
            return
        if self.path.startswith("/events"):
            items = [to_item(e) for e in self._events()
                     if e.get("status", "active") == "active"]
            payload = {"code": 0, "message": "ok", "data": {"total": len(items), "items": items}}
            self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            return
        self._send(404, b'{"code":404,"message":"not found"}')

    def do_POST(self):
        if not self.path.startswith("/ingest"):
            self._send(404, b'{"code":404}')
            return
        if TOKEN and self.headers.get("X-Hub-Token") != TOKEN:
            self._send(401, b'{"code":401,"message":"bad token"}')
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            self._send(400, b'{"code":400,"message":"bad json"}')
            return
        text = (body.get("text") or "").strip()
        if not text:
            self._send(400, b'{"code":400,"message":"empty text"}')
            return
        tmp = Path(tempfile.mkdtemp()) / "item.json"
        tmp.write_text(json.dumps([{"text": text, "source": body.get("source") or "共享投稿"}],
                                  ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([PY, str(INGEST), "--split", str(tmp),
                            "--events", str(self.events_path)], cwd=str(ROOT),
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self._send(200 if r.returncode == 0 else 500, (r.stdout or "{}").encode("utf-8"))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def main(argv=None) -> int:
    global TOKEN
    ap = argparse.ArgumentParser(description="共享活动库（一个 Bot 发布、其他 Bot 订阅）")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--events", default=str(ROOT / "data" / "events.json"))
    ap.add_argument("--token", default="", help="POST /ingest 需要的 X-Hub-Token；留空则不校验（仅本机演示）")
    ap.add_argument("--host", default="127.0.0.1", help="默认只监听本机；跨机演示改 0.0.0.0")
    args = ap.parse_args(argv)

    TOKEN = args.token
    Handler.events_path = Path(args.events)
    with Server((args.host, args.port), Handler) as httpd:
        print("== 共享活动库已启动（零依赖）==")
        print(f"   健康检查：http://{args.host}:{args.port}/health")
        print(f"   活动列表：http://{args.host}:{args.port}/events")
        print(f"   日历订阅：http://{args.host}:{args.port}/events.ics")
        print(f"   发布入库：POST /ingest" + ("（需要 X-Hub-Token）" if TOKEN else "（未设 token）"))
        print("   订阅方：python scripts/pull_hub.py --url http://%s:%d/events" % (args.host, args.port))
        print("   Ctrl+C 停止")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
