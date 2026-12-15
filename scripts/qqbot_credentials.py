#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QQ 机器人凭证读取（纯标准库，无网络）。

设计硬约束（对应 AGENTS.md 14 / 硬底线 7）：
  - 只从环境变量或本地未提交的 .env.local 读，**绝不硬编码**；
  - 任何路径下都**不打印、不落盘** AppSecret 的值——包括错误信息；
  - 测试只断言"存在性/完整性"和"不泄露明文"，不对值做任何断言。

用法
  python scripts/qqbot_credentials.py --check   # 只报字段齐不齐、缺哪项；退出码 0=齐 1=缺
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

APP_ID_KEY = "QQBOT_APP_ID"
APP_SECRET_KEY = "QQBOT_APP_SECRET"


def _env_file_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".env.local"


def _parse_env_file(path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.exists():
        return vals
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        vals[k.strip()] = v.strip()
    return vals


def _is_placeholder(v: str | None) -> bool:
    """把「你的AppID」「你的AppSecret」这类未填的占位符视为未配置。"""
    s = (v or "").strip()
    return (not s) or s.startswith("你的") or s.lower() in ("todo", "changeme", "xxx", "xxxx", "placeholder", "example")


def load_credentials() -> dict[str, str | None]:
    """返回 {app_id, app_secret, source}。缺项时对应值为 None。

    source 只说明从哪读的（'env' / '.env.local' / 缺失），不携带值本身。
    """
    import os

    def ok(v):
        return bool(v) and not _is_placeholder(v)

    env_id = os.environ.get(APP_ID_KEY)
    env_secret = os.environ.get(APP_SECRET_KEY)
    if ok(env_id) and ok(env_secret):
        return {"app_id": env_id, "app_secret": env_secret, "source": "env"}

    file_vals = _parse_env_file(_env_file_path())
    fid, fsec = file_vals.get(APP_ID_KEY), file_vals.get(APP_SECRET_KEY)
    if ok(fid) and ok(fsec):
        return {"app_id": fid, "app_secret": fsec, "source": ".env.local"}

    # 只收集"哪个缺失"，不打印任何一方已存在的值
    return {"app_id": env_id if ok(env_id) else (fid if ok(fid) else None),
            "app_secret": env_secret if ok(env_secret) else (fsec if ok(fsec) else None),
            "source": "缺失"}


def missing_keys() -> list[str]:
    cred = load_credentials()
    out = []
    if not cred.get("app_id"):
        out.append(APP_ID_KEY)
    if not cred.get("app_secret"):
        out.append(APP_SECRET_KEY)
    return out


def main(argv: list[str] | None = None) -> int:
    import sys as _sys
    for s in (_sys.stdout, _sys.stderr):
        if hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="检查 QQ 机器人凭证是否就位（不显示值）")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if not args.check:
        ap.print_help()
        return 0

    miss = missing_keys()
    cred = load_credentials()
    present = [k for k in (APP_ID_KEY, APP_SECRET_KEY) if k not in miss]
    print(f"来源：{cred.get('source')}")
    print(f"就绪：{'、'.join(present) if present else '无'}")
    print(f"缺失：{'、'.join(miss) if miss else '无'}")
    # 注意：这里绝不输出 QQBOT_APP_SECRET 的值本身。
    return 0 if not miss else 1


if __name__ == "__main__":
    raise SystemExit(main())