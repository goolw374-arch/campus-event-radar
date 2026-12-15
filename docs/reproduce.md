
## 一键自检（最新结果）

`ash
python scripts/test_prompts.py
`

`
=== 汇总：23 项｜PASS 16｜FAIL 0｜SKIP(平台) 7 ===
`

16 项由脚本断言（入库/合并/排序/核实/反馈/OCR/抓取/日历/冲突/推送/历史/来源交叉验证）；
7 项是平台侧话术（不代登录、不群发、不收凭证等），需在 YOYO Claw 里观察。
# 复现手册（评委 / 队友用）

> 目标：**不用装任何东西**，10 分钟内把这个 Bot 的每个功能跑一遍，并知道每张截图该怎么截。

## 0. 环境

| 项 | 要求 |
|---|---|
| Python | 3.11+（实测 3.12） |
| 依赖 | **零第三方依赖**（只用标准库） |
| 系统 | Windows 10/11 最佳（OCR 用系统内置）；macOS/Linux 除 OCR 外全部可用 |
| 时间 | 所有命令都可加 `--now 2026-11-16` 固定日期，结果可重复 |

## 1. 三分钟跑通

```bash
# ① 灌 10 条演示活动（会先备份现有数据）
python scripts/seed_demo.py --now 2026-11-16

# ② 跑一遍每日流程：过期下架 → 个人清单 → 广播 → 记录推送 → 刷新日历订阅
python scripts/run_daily.py --now 2026-11-16 --record

# ③ 跑全部测试（172 条）
python skills/event-ingest/tests/run_tests.py
python skills/event-match/tests/run_tests.py
python skills/event-verify/tests/run_tests.py
python skills/event-ocr/tests/run_tests.py
python tests/qqbot_test.py
python tests/webfetch_test.py
python tests/broadcast_test.py
python tests/ical_test.py
python tests/campus_sync_test.py
```

## 2. 十四个功能，一条命令一个

| # | 功能 | 命令 | 预期看到什么 |
|---|---|---|---|
| 1 | 通知入库 | `python skills/event-ingest/scripts/ingest.py --stdin --source QQ群` 后粘贴通知 | `added` 里出现活动名；缺字段进 `pending` |
| 2 | 多来源合并 | 再投一次同一活动（时间/地点不同） | `merged` + `conflicts` 列出分歧，**不替主办方选值** |
| 3 | 查询排序 | `python skills/event-match/scripts/match.py --user anon-001 --rank rules --limits` | 每条含五因子 `排序理由`，超出频控的进 `dropped` |
| 4 | 可信度核验 | `python skills/event-verify/scripts/verify.py --events data/events.json --name "程序设计竞赛"` | 0–100 分 + 逐项理由（来源类型/数量/链接/缺失） |
| 5 | 报名反馈 | `python scripts/feedback.py --user anon-001 --event <id> --action signup` | `interests` 权重 +3，30 天半衰期 |
| 6 | 退订某类 | `python scripts/feedback.py --user anon-001 --tag 讲座 --action unsubscribe_tag` | `muted_tags` 增加「讲座」 |
| 7 | 海报 OCR | `python scripts/ocr_image.py --image evidence/screenshots/poster_sample.png --ingest` | 识别出时间/地点/主办/截止并入 |
| 8 | 官网详情页 | `python scripts/fetch_web.py --url "<详情页URL>" --source 学校官网` | 抓取成功；**首页/栏目页会退出码 3 被拒** |
| 9 | 导出到日历 | `python scripts/ical.py --events data/events.json --out data/feed.ics` | `.ics` 含 VEVENT + VALARM（活动前 1h、截止前 1d） |
| 10 | 订阅链接 | `python scripts/serve_feed.py --dir data --port 8765` | `http://<IP>:8765/feed.ics` 返回 `text/calendar` |
| 11 | 课表冲突 | `python scripts/ical.py --import <课表.ics> --check-conflicts` | 输出与课表重叠的活动 |
| 12 | 每日推送 | `python scripts/run_daily.py --now 2026-11-16` | 广播文案（分桶/图标/字数控制） |
| 13 | 校园接口（mock） | `python scripts/campus_sync.py --source src-campus-api --dry-run` | 3 条 mock 通知待入库；接口真开后只改 `endpoint` |
| 14 | 生命周期 | `... --archive --archive-days 0` / `... --history` | 归档到 `data/archive/`；历史仍可查 |

> 想看「对话形式」的完整输出：`python scripts/replay.py --save docs/replay-samples.md`
> 14 幕一次跑完，输出在 `docs/replay-samples.md`（沙箱 `data/_replay/`，不动演示数据）。

## 3. 截图清单（6 张，够用了）

| 图 | 拍什么 | 怎么造 |
|---|---|---|
| ① 入库回执 | 对话里贴一条通知 → Bot 回「已入库，缺 2 项」 | 功能 1 |
| ② 冲突不裁决 | 贴同一活动的第二个来源 → Bot 回「时间不一致，已保留两种说法」 | 功能 2 |
| ③ 排序理由 | 问「这周有什么竞赛」 → 清单每条带理由 | 功能 3 |
| ④ 可信度 | 问「这条靠谱吗」 → 0–100 分 + 逐项理由 | 功能 4 |
| ⑤ 推送文案 | 企微群/QQ 群里收到的广播（分桶 + 图标 + 截止倒数） | 功能 12 |
| ⑥ 日历与闹钟 | 手机日历里出现活动，点开有两个提醒 | 功能 9/10 |

> 拍图建议：**先 `seed_demo.py --now 2026-11-16`**，再按上表操作，保证每次截图内容一致。

## 4. 常见问题

| 现象 | 处理 |
|---|---|
| OCR 报「不可用」 | 需要 Windows 且已装中文 OCR 语言包；或直接用 `--image` 之外的方式（粘贴文本） |
| 抓取报 412 | 站点 WAF 拒绝；按规则停止，换人工投喂（不换 UA、不绕过） |
| 结果是空 | 检查是否加了 `--now 2026-11-16`；过期活动不会出现在推送里 |
| 平台说「库被回滚了」 | 有人在演示期间跑过 `seed_demo.py`（会清库） | 现已防呆：需 `--force`；从 `data/_seed-backup-*` 恢复 |
| 想从头再来 | `python scripts/seed_demo.py --now 2026-11-16`（会备份并清运行时日志） |
| 数据被我改乱了 | `data/backups/` 有历次备份；或重跑 seed |
## 两条真实消息通道（QQ / 企业微信）

| 通道 | 方向 | 复现方式 | 需要什么 |
|---|---|---|---|
| QQ 机器人 | 双向（用户发、它回） | 在 QQ 里给「活动雷达」发一条通知，或群里 @它 | 平台通道已启用（AppID 1906388597） |
| 企业微信群机器人 | 单向（只能发） | `setx WECOM_WEBHOOK_KEY <key>` 后跑 `python scripts/run_daily.py --now 2026-11-16 --send` | 群里添加机器人拿到 webhook |

验证命令（不经过平台）：

`ash
python scripts/send_channel.py --text "活动雷达通道自检"    # 企微群消息
python scripts/qqbot_adapter.py --selftest                  # QQ 消息解析（纯本地）
`

边界：QQ 只能被动回复（主动私聊需企业资质）；企微群机器人只能发、不能收，频控 20 条/分钟；
「精准到人」的企业应用消息需要 corpid/secret/agentid，属未配置项。
凭证只从环境变量读，任何输出与截图都不出现明文。

## 平台内调用约定（避免「一直在跑」）

平台每多一轮工具调用就多一次模型往返。出现过「一直转圈」的两种真实原因与对策：

| 现象 | 原因 | 对策 |
|---|---|---|
| 命令 200ms 就跑完，但界面一直显示运行中 | Agent 在**自我纠错循环**：发现乱码 → 重跑 → 发现分数不同 → 再查 | 明确规定「一次请求只跑一条命令，拿到结果直接回复，不要自查复跑」 |
| 输出中文乱码 | PowerShell 重定向按 GBK 解码 UTF-8 | 先 `chcp 65001`；或读文件用 `Get-Content -Encoding UTF8`；乱码时**不要重跑** |
| 响应很慢 | 多轮工具往返 + 大上下文（AGENTS.md 体积） | 用 `scripts/ask.py` 一次搞定；必要时精简 AGENTS.md |

推荐给 Bot 的指令（可直接粘）：

```
只做一件事，只跑一条命令，拿到结果直接回复我，不要自查、不要复跑、不要对比历史分数：
python -X utf8 scripts/ask.py "<用户原话>" --now 2026-11-16
如果输出乱码，不要重跑，把乱码原样贴给我。
```
