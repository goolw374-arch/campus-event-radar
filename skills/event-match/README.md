# event-match｜兴趣匹配与推送

> 一句话：把活动库按"谁的哪个兴趣标签"切成一份份推送摘要，同时守住两条线——过期不打扰、缺字段就标待确认。

## 适用场景
`event-ingest` 把信息归一之后，真正难的是两件事：
1. **别把不相干的活动推给学生**（没人想看一屏自己不会去的信息）；
2. **别在学生已经错过之后才推**（过期活动必须自动退出推送队列）。

本 Skill 用兴趣标签 + 报名截止时间做匹配和排序，产出人可读的 Markdown 摘要，
以及给发送通道用的 `push-plan.json`（内含“这条为什么推给 TA”的 `matched_by`）。

- 学生："这周有什么比赛？""有没有能加志愿时长的活动？"
- 新活动入库后需要按标签分发。
- 需要把到期活动批量标 `expired`。
- 需要导出"今天该发什么"的推送计划。

## 不适用场景
- 活动信息还没入库、需要接收与归一 → 先走 `event-ingest`。
- 用户要求代报名 / 代缴费 → 拒绝。
- 需要把摘要真正“发出去”→ 本 Skill 只产出内容，发送由外层通道做。

## 目录结构
```
event-match/
├── SKILL.md                    # 触发条件、步骤、输出、硬约束
├── README.md                   # 本文件
├── SETUP.md                    # 环境与依赖
├── LICENSE                     # 个人学习使用许可（保留所有权利）
├── docs/
│   ├── design-note.md          # 设计说明（≤1 页）
│   └── transcripts.md          # 真实运行记录，含失败案例
├── references/
│   ├── matching-rules.md       # 默认路径匹配与排序规则、推送话术边界
│   └── ranking-rules.md       # 两阶段排序规则：五因子权重表、可复算约定、dropped 枚举、identity 规则
├── scripts/
│   ├── match.py                # 主脚本（纯标准库；--rank rules 时调用 rank.py）
│   └── rank.py                 # 阶段 2 精排（纯标准库纯函数：五因子加权 + 可复算 reasons）
├── assets/
│   └── push-template.md        # 推送文案模板（含来源与待确认标注）
└── tests/
    ├── fixtures/
    │   ├── events_store.json   # 3 条示例活动（由 event-ingest 从 demo 来源生成）
    │   └── profiles.json       # 3 位匿名示例用户（含 interests/muted_tags，identity 默认全 null）
    └── run_tests.py            # 26 条评测用例（不依赖 event-ingest，可单独打包）
```

## 30 秒上手
```bash
cd campus-event-radar
python examples/run_demo.py                                  # 端到端演示，产物在 examples/out/
python skills/event-match/tests/run_tests.py                 # 38 条用例
python skills/event-match/scripts/match.py --events examples/out/events.json \
  --profiles examples/demo_profiles.json --out data/digests.md
python skills/event-match/scripts/match.py --now 2026-11-17 --rank rules --user anon-001   # 两阶段排序
```

## 兴趣标签怎么设
| 标签 | 会被命中的活动特征 |
|---|---|
| `竞赛` | 比赛类、名称/正文含 竞赛/大赛/挑战杯/建模 |
| `志愿` | 志愿类、含 志愿/公益/服务时长 |
| `AI` | 含 AI/人工智能/大模型/机器学习/算法 |
| `社团招新` | 含 招新/纳新/百团大战 |
| `讲座` `文体` `求职` `创新创业` | 见 `skills/event-ingest/references/field-rules.md` 第 4 节 |
| `全部` | 通配，不过滤（给刚加入、还没设标签的新生的默认值） |

## 召回 → 精排（--rank rules，可选）

默认路径按报名截止升序，行为永不改变。加 `--rank rules` 后变成两阶段：

- **阶段 1 召回**：在「标签已命中」的候选里剔除已过期、命中 `muted_tags`、超出 `--days` 窗口的活动，
  每条剔除都带原因，摘要以「召回剔除」小节展示——直接回答"为什么这条没推给我"；
- **阶段 2 精排**：`scripts/rank.py` 按五因子加权：interest +0.40 / urgency +0.30 / authority +0.15 /
  novelty +0.10 / fatigue −0.15；`score` 两位小数，且 `sum(reasons[].delta) == score`（误差 <0.005）
  可逐项复算；平序时按截止日近→远、`event_id` 字典序，同批重跑结果完全一致；
- 权重表、dropped 原因枚举、`push-log.json` 格式见 `references/ranking-rules.md`。

## 身份信息（可选、默认关闭、可撤回）

`profiles.json` 的 `identity` 字段（campus / grade / consent_at）默认全 null = 功能关闭：

- 用户显式 `python scripts/profile_identity.py --user anon-001 --campus 东校区 --grade 2024 --consent` 后才写入；
- 校区只接受 东/西/南/北校区，年级只接受 2022–2026 整数，其他值一律拒绝并提示可用取值；
- 排序时仅当活动 `audience` 文本命中已授权的校区/年级 → `identity +0.05`，注明「（用户已授权）」；
- **只加分、永不排除**：未授权或 `--revoke` 撤回后，与从未设置过的用户排序结果完全一致；
- 不收集学号、姓名、手机号、学院（脚本没有这些参数，想写也写不进去）。

## 已知限制
| 情况 | 现状 |
|---|---|
| 没有任何 `deadline` 的活动 | 仍会推，排在最后并标 `待确认：deadline`；不会被自动判过期 |
| 用户标签打错 | 只做客观匹配，不猜真实意图；建议让用户重新设标签 |
| 发送渠道 | 本 Skill **不发送**，只产出 `push-plan.json`；对接 QQ 机器人/企微由外层完成 |
| 频次控制 | 不在本 Skill 内做去重发送；由调用方按 `push-plan.json` 的 `user_id + event_ids` 幂等发送 |
| 疲劳因子数据源 | `push-log.json` 由外层发送通道登记，当前通道尚未接入写入 → `fatigue` 恒为 0（功能空跑，不影响结果） |
| 身份加分 | `audience` 是自由文本，校区/年级命中靠字符串包含判断，可能漏判或误判；只影响 ±0.05 的并列顺序，不影响是否推送 |

> 文档结构参考：通用 Skill 规范的四段式写法（未复制任何内容）；能力、规则与脚本均为本项目自研，口径见根目录 `third-party/licenses.md`。

## 反馈与频控

| 能力 | 入口 | 说明 |
|---|---|---|
| 记录反馈 | `python scripts/feedback.py --user anon-001 --event evt-xxx --action signup` | 四种动作：signup +3 / save +2 / ignore −0.5 / unsubscribe_tag −5 |
| 查看画像 | `python scripts/feedback.py --user anon-001 --list` | 权重、屏蔽标签、最近 3 条反馈 |
| 频控 | `match.py --rank rules --limits --plan ...` | 每人每天 ≤3 条、同类型 ≤2 条 |
| 推送留痕 | `match.py ... --record-push` | 写 `data/push-log.json`，供疲劳因子使用 |
| 信息纠错 | `python scripts/corrections.py --event evt-xxx --user anon-001 --field deadline --claimed "..."` | 暂停推送，**不改内容字段**；≥2 人标记 `disputed` |

**已知限制**：不做点击/停留等隐式行为采集；未做点击率预估与 A/B 测试（演示环境没有真实流量）。
