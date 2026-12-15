#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""serve_feed.py — 用标准库起一个只读 HTTP 服务，把 .ics 暴露成「订阅链接」。

为什么要它：手机日历的「订阅日历」需要 http(s) 地址（很多客户端也接受 webcal://）。
本脚本只服务一个目录、只读、不写日志到文件，演示完 Ctrl+C 即可。

用法
  python scripts/serve_feed.py --dir data --port 8765
  # 订阅地址：http://127.0.0.1:8765/feed.ics    （手机与电脑同网时用电脑的局域网 IP）
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socket
import socketserver
import sys
from pathlib import Path


class Handler(http.server.SimpleHTTPRequestHandler):
    # 手机日历只认 text/calendar；不显式声明会被当成二进制附件下载
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".ics": "text/calendar; charset=utf-8",
    }

    def log_message(self, fmt, *args):      # 静音默认日志，避免刷屏
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        if self.path.lower().endswith(".ics"):
            self.send_header("Content-Disposition", "inline; filename=\"feed.ics\"")
        super().end_headers()


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="把 .ics 暴露成订阅链接（只读）")
    ap.add_argument("--dir", default="data")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)

    root = Path(args.dir)
    if not (root / "feed.ics").exists():
        print(f"提示：{root / 'feed.ics'} 不存在，先跑 python scripts/ical.py --events data/events.json --out data/feed.ics",
              file=sys.stderr)
    handler = functools.partial(Handler, directory=str(root))
    with socketserver.TCPServer(("0.0.0.0", args.port), handler) as httpd:
        print("== 订阅服务已启动（只读）==")
        print(f"   本机：http://127.0.0.1:{args.port}/feed.ics")
        print(f"   同一 WiFi 的手机：http://{lan_ip()}:{args.port}/feed.ics")
        print(f"   iOS「日历」也可用：webcal://{lan_ip()}:{args.port}/feed.ics")
        print("   Ctrl+C 停止")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
