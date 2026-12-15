#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pull_hub.py — 从共享活动库拉取活动，合并进本地库（幂等）。

场景：A 用自己的 Bot 发布活动 → 共享库 → B 的 Bot 定时拉取，双方看到同一份活动。
零依赖（urllib）；失败即停，不重试风暴。

用法
  python scripts/pull_hub.py --url http://127.0.0.1:8790/events
  python scripts/pull_hub.py --url http://127.0.0.1:8790/events --dry-run --now 2026-11-16
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
UA = "campus-event-radar-puller/0.1 (hub-subscribe)"


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"❌ 共享库返回 HTTP {e.code}，按规则停止（不重试）")
    except Exception as e:
        raise SystemExit(f"❌ 拉取失败：{e}")


def to_ingest_item(raw: dict) -> dict:
    title = (raw.get("title") or "").strip()
    content = (raw.get("content") or "").strip()
    lines = [f"活动名称：{title}" if title else "活动名称：待确认"]
    if raw.get("dept"):
        lines.append(f"主办单位：{raw['dept']}")
    if content:
        lines.append(content)
    if raw.get("noticeId"):
        lines.append(f"接口记录号：{raw['noticeId']}")
    return {"text": "\n".join(lines),
            "source": "共享库",
            "source_url": raw.get("url") or None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从共享活动库拉取并合并")
    ap.add_argument("--url", required=True)
    ap.add_argument("--events", default="data/events.json")
    ap.add_argument("--now", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    payload = fetch(args.url)
    if payload.get("code") not in (0, None):
        raise SystemExit(f"❌ 共享库业务码 {payload.get('code')}：{payload.get('message')}")
    items = ((payload.get("data") or {}).get("items")) or payload.get("items") or []
    if not items:
        print("共享库暂无活动。")
        return 0

    mapped = [to_ingest_item(x) for x in items]
    tmp = Path(tempfile.mkdtemp()) / "hub_items.json"
    tmp.write_text(json.dumps(mapped, ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(INGEST), "--split", str(tmp),
           "--events", args.events, "--source", "共享库"]
    if args.now:
        cmd += ["--now", args.now]
    if args.dry_run:
        cmd += ["--dry-run"]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(f"== 从共享库拉到 {len(mapped)} 条 ==")
    print(r.stdout.strip() or "（无输出）")
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
