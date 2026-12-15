# YOYO.md — 怎么跑、跑什么

> 规则与边界见 `AGENTS.md`，语气见 `SOUL.md`；本文件只写命令与验收。全文见 `docs/YOYO-full.md`。

## 环境
Python 3.11+（零第三方依赖，**不需要 uv**）。所有命令在项目根目录执行。
PowerShell 读文件用 `-Encoding UTF8`，否则中文乱码（不是数据坏了）。

## 冒烟 & 评测
```bash
python examples/run_demo.py                     # 全链路冒烟，产物写 examples/out/，不动 data/
python skills/event-ingest/tests/run_tests.py    # 46
python skills/event-match/tests/run_tests.py     # 43
python skills/event-verify/tests/run_tests.py    # 15
python tests/qqbot_test.py tests/webfetch_test.py         # 13 + 20
python tests/broadcast_test.py tests/ical_test.py         # 20 + 8
python tests/campus_sync_test.py tests/ask_test.py        # 7 + 10
```
合计 **182 条**，任一 FAIL 先修再往下走。

## 收一条新活动
```bash
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --dry-run   # 先看
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号            # 再入库
```
看 `report`：`merged` 正常；`conflicts` → 转成一句话问主办方；`pending` 含 deadline → 先别推；
`rejected` → 不像通知，回问用户；`redacted` → 已脱敏，回复时提醒一句。

## 每日推送（顺序不能反）
```bash
python scripts/run_daily.py --now YYYY-MM-DD --record     # 下架过期 + 清单 + 广播 + 记录 + 刷新日历
```

## 改规则的同步清单
| 改什么 | 改哪里 | 同步 |
|---|---|---|
| 字段标签 | `ingest.py` 的 `LABEL_PATTERNS` | `field-rules.md` |
| 日期解析 | `parse_date()` / `DATE_PATTERNS` | `field-rules.md` + 加断言 |
| 去重阈值 | `find_duplicate()`（0.85） | `AGENTS.md` |
| 标签词表 | `TAG_KEYWORDS` | `matching-rules.md` |
| 推送文案 | `match.py` 的 `render_event_block()` | `push-template.md` |
| 语气 | `SOUL.md` | — |

## 数据规矩
运行时只写 `data/`；原文落盘放 `data/raw/`；`data/`、`evidence/` 不进 Skill ZIP；
`examples/` 与 fixtures 是虚构样例，永不当真活动推送；证据按 `evidence/*/README.md` 命名登记。

## 明确不做
不登录教务 · 不爬未授权平台 · 不读未提供的群记录 · 不代报名/代缴费 ·
不推断报名截止 · 不评价活动好坏 · 不物理删除历史 · 不把演示数据当真数据推。
