# YOYO.md — 项目级指令（怎么跑、跑什么）

> 面向"要把这个项目跑起来/改起来"的执行者（含助手自己）。规则与边界看 `AGENTS.md`，语气看 `SOUL.md`，这里只写**命令和验收标准**。

## 0. 环境前提
- Python 3.11+，推荐 `uv`（脚本零第三方依赖）。
- 所有命令**必须在 `campus-event-radar/` 目录下执行**（脚本里的默认路径是相对路径）。
- Windows PowerShell 读文件记得 `-Encoding UTF8`，否则中文会变乱码（这不是数据坏了）。

## 1. 冒烟：一条命令验证全链路
```bash
python examples/run_demo.py            # 产物写到 examples/out/，不动 data/ 正式库
```
验收：末行输出 `产物：…events.md｜…digests.md｜…push-plan.json`，且
`新增 3 条，合并 1 条，字段冲突 1 处（已标待确认）`。

## 2. 评测：改任何东西之后必须跑
```bash
python skills/event-ingest/tests/run_tests.py   # 期望：共 44 条，全部通过。EXIT=0
python skills/event-match/tests/run_tests.py    # 期望：共 14 条，全部通过。EXIT=0
python tests/qqbot_test.py          # 13 条（意图路由 / 匿名 / 凭证）
python tests/broadcast_test.py      # 18 条（分桶 / 企微发送 / 凭证）
python tests/webfetch_test.py       # 8 条（公开网页采集）
```
任一 FAIL 就先修，别急着往下走；event-ingest 与 event-match 两个 Skill 互相有契约（`tags` / `deadline_iso`），
ingest 侧改标签规则会直接把 match 侧的命中数打偏。

## 3. 接收一条新活动（主办方投稿 / 学生转发）
```bash
# 1) 原文落盘，不改写
Set-Content -LiteralPath raw.txt -Encoding UTF8 -Value $noticeText

# 2) 先看抽取结果，不写库
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --dry-run

# 3) 确认后入库（会同步刷新 data/events.md）
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --source-url "https://..."
```
看返回的 `report`：
- `merged` 非空 → 是同一活动的第二个来源，正常；
- `conflicts` 非空 → **把冲突转成一句话去问主办方**，不要自己选值；
- `pending` 含 `deadline` → 补齐前不要进推送队列。
- `rejected` 非空 → 这段文本不像活动通知，**没入库**；先回问用户是要入库还是另有别的事。
- `redacted` 非空 → 手机号/身份证/学号已在入库前遮蔽，回复时提醒一句，别把原文贴回群里。

## 4. 每日推送（两步，顺序不能反）
```bash
$today = Get-Date -Format yyyy-MM-dd
python skills/event-match/scripts/match.py --now $today --refresh-status      # 先下架过期
python skills/event-match/scripts/match.py --now $today `
  --out data/digests.md --plan data/push-plan.json                             # 再生成摘要与计划
```
- 单人临时查询：`--user anon-001`；临时只看竞赛：`--tag 竞赛 --days 14`（临时过滤，不改用户长期偏好）。
- `push-plan.json` 是幂等发送依据（`user_id + event_ids`），发送通道自己维护"已发送"状态。

## 5. 修改规则的正确姿势
| 想改什么 | 改哪里 | 同步改哪里 |
|---|---|---|
| 字段标签写法（新增"活动周期："等） | `skills/event-ingest/scripts/ingest.py` 的 `LABEL_PATTERNS` | `references/field-rules.md` + `AGENTS.md` 第 5 节 |
| 日期解析 | 同脚本 `parse_date()` / `DATE_PATTERNS` | 同上，并在 `tests/run_tests.py` 加断言 |
| 去重阈值 | `find_duplicate()`（0.85） | `AGENTS.md` 第 9 节 |
| 兴趣标签词表 | `TAG_KEYWORDS` | `skills/event-match/references/matching-rules.md` |
| 推送文案 | `match.py` 的 `render_event_block()` | `skills/event-match/assets/push-template.md` |
| 语气措辞 | `SOUL.md` | — |

## 6. 目录与数据规矩
- 运行时数据只写 `data/`；**不要把 `data/`、`evidence/` 塞进 Skill ZIP**（Skill 目录要能独立打包自测）。
- `examples/` 与 `*/tests/fixtures/` 是虚构样例，任何时候都不能当真实活动推出去。
- **原文落盘统一放 `data/raw/`，不要写在项目根目录**（根目录只留作品文件）。
- 新证据进 `evidence/`：文本记录写 `evidence/*.md`，截图 `evidence/screenshots/NN-说明.png`，录屏 `evidence/recordings/NN-说明.mp4`，并在 `test-record.md` 里登记编号。
- 用户发来的手机号/学号先脱敏（`138****0000`）再入库；库里只存匿名 `user_id`。

## 7. 明确不做（脚本与助手都不做）
不自动登录教务系统 · 不爬未授权平台 · 不读未主动提供的私密群记录 · 不代报名/代缴费 ·
不推断报名截止 · 不评价活动好坏 · 不物理删除历史活动 · 不把演示数据当真数据推。
