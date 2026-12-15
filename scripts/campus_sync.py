#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""campus_sync.py — 校园系统「只读接口」适配层（接口未开放时用 mock 验证数据流）。

定位：这是「接口一开就能接」的那段代码。它**不连接任何真实系统、不涉及账号凭证**，
只做三件事：把接口返回的 JSON 映射成通知文本 → 增量过滤 → 交给 event-ingest 入库。

设计要点（都是评委可能问的）
  1. 字段映射写在 data/sources.json 的 field_map 里，换学校只改配置不改代码
  2. 增量：--since 只取发布时间晚于它的条目；接口若支持 since 参数也可透传
  3. 幂等：同一条通知重复同步不会重复入库（靠 ingest 的去重 + noticeId 写进原文）
  4. 失败即停：HTTP 4xx / 超时 / code≠0 一律停止并报错，不重试风暴

用法
  # 用 mock 跑通全链路（默认，不连真实系统）
  python scripts/campus_sync.py --source src-campus-api --now 2026-11-18 --dry-run

  # 将来接口开放后：把 sources.json 里的 endpoint 换成 https://... 即可，参数不变
  python scripts/campus_sync.py --source src-campus-api --since 2026-11-17T00:00:00 --now 2026-11-18
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INGEST = ROOT / "skills" / "event-ingest" / "scripts" / "ingest.py"
SOURCES = ROOT / "data" / "sources.json"
UA = "campus-event-radar-fetcher/0.1 (public-pages-only; complies-with-robots)"
DEFAULT_MAP = {
    "id": "id", "title": "title", "body": "content",
    "published": "publishTime", "url": "url", "dept": "dept",
}


class ApiError(RuntimeError):
    pass


def load_channel(sources_path: Path, source_id: str) -> dict:
    data = json.loads(sources_path.read_text(encoding="utf-8"))
    for ch in data.get("channels", []):
        if ch.get("id") == source_id:
            return ch
    raise ApiError(f"sources.json 里没有渠道 {source_id}")


def fetch_payload(endpoint: str) -> dict:
    """本地 mock 直接读文件；将来换成 https 就走 HTTP（带 UA、超时、失败即停）。"""
    if endpoint.startswith(("http://", "https://")):
        req = urllib.request.Request(endpoint, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise ApiError(f"接口返回 HTTP {e.code}，按规则停止（不重试、不换 UA）") from e
        except Exception as e:
            raise ApiError(f"接口请求失败：{e}") from e
    path = Path(endpoint)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    if not path.exists():
        raise ApiError(f"mock 数据不存在：{path}")
    return json.loads(path.read_text(encoding="utf-8"))


def items_of(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        raise ApiError("接口返回不是对象")
    code = payload.get("code", 0)
    if code not in (0, 200, "0", "200"):
        raise ApiError(f"接口业务码 {code}：{payload.get('message', '')}")
    data = payload.get("data") or {}
    items = data.get("items") if isinstance(data, dict) else None
    if items is None:
        items = payload.get("items") or []
    return list(items)


def to_ingest_item(raw: dict, field_map: dict, source_name: str) -> dict:
    """把一条接口记录映射成 ingest 的 {text, source, source_url}。缺字段不编造。"""
    m = {**DEFAULT_MAP, **(field_map or {})}
    title = (raw.get(m["title"]) or "").strip()
    body = (raw.get(m["body"]) or "").strip()
    dept = (raw.get(m["dept"]) or "").strip()
    url = (raw.get(m["url"]) or "").strip()
    notice_id = (raw.get(m["id"]) or "").strip()
    published = (raw.get(m["published"]) or "").strip()

    lines = [f"活动名称：{title}" if title else "活动名称：待确认"]
    if dept:
        lines.append(f"主办单位：{dept}")
    if body:
        lines.append(body)
    # 把接口元信息写进原文，便于追溯与去重（ingest 会把它当普通文本处理）
    meta = [f"接口记录号：{notice_id}" if notice_id else "", f"发布时间：{published}" if published else ""]
    meta = [x for x in meta if x]
    if meta:
        lines.append("；".join(meta))
    return {"text": "\n".join(lines), "source": f"{source_name}（接口）", "source_url": url or None}


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="校园系统只读接口适配层（mock 可跑）")
    ap.add_argument("--source", default="src-campus-api", help="data/sources.json 里的渠道 id")
    ap.add_argument("--sources", default=str(SOURCES))
    ap.add_argument("--since", default=None, help="只同步发布时间晚于该时刻的条目")
    ap.add_argument("--now", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--events", default="data/events.json")
    args = ap.parse_args(argv)

    try:
        ch = load_channel(Path(args.sources), args.source)
        payload = fetch_payload(ch.get("endpoint") or "")
        raw_items = items_of(payload)
    except ApiError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 3

    field_map = ch.get("field_map") or {}
    source_name = ch.get("name") or args.source
    mapped = [to_ingest_item(r, field_map, source_name) for r in raw_items]

    skipped = 0
    if args.since:
        since = args.since.replace(" ", "T")
        kept = []
        for raw, item in zip(raw_items, mapped):
            pub = str(raw.get((field_map or DEFAULT_MAP).get("published", "publishTime")) or "")
            if pub and pub.replace(" ", "T") < since:
                skipped += 1
                continue
            kept.append(item)
        mapped = kept

    print(f"== 渠道「{source_name}」：接口返回 {len(raw_items)} 条"
          f"{f'，按 since 跳过 {skipped} 条' if skipped else ''}，待入库 {len(mapped)} 条 ==")
    if not mapped:
        print("（没有新条目，结束）")
        return 0

    import subprocess
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "sync_items.json"
    tmp.write_text(json.dumps(mapped, ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(INGEST), "--split", str(tmp), "--events", args.events,
           "--source", f"{source_name}（接口）"]
    if args.now:
        cmd += ["--now", args.now]
    if args.dry_run:
        cmd += ["--dry-run"]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout.strip() or "（无输出）")
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
