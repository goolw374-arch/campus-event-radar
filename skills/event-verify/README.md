# event-verify｜活动信息可信度核验

> 一句话：给活动库里的一条记录算一个**证据强度分**（0–100 + 四档等级 + 逐项加减分理由），
> 回答"这条信息靠谱吗"——只衡量证据够不够，**不判断真假**。

## 适用场景

- **主动触发**：同一活动多来源信息矛盾时（合并侧标 `conflicts`、关键字段不一致、`pending` 偏多），不等用户问，主动核验并给出证据强度分与逐项理由。
- 用户追问「这条靠谱吗 / 可信吗 / 帮我核实 / 有没有别的来源 / 这个信息准不准」。
- 推送或展示前，需要按证据强度对记录排序、或给低分记录加提示语。
- 主办方补充信息、第二来源进来之后，需要重新评估一条记录。
- 想知道"为什么这条分低"——输出里逐项列出加减分理由，每一项都能对回
  `references/credibility-rules.md` 的权重表，可人工复核。

## 不适用场景（与另两个 Skill 的分工）

| 需求 | 应该用 |
|---|---|
| 「帮我入库 / 整理这条通知 / 再收一条」、多来源合并、脱敏 | `event-ingest`（活动信息接收与归一化） |
| 「这周有什么能报的 / 只推竞赛」、按兴趣生成推送清单、过期下架 | `event-match`（兴趣匹配与推送） |
| 「这条靠谱吗 / 帮我核实」 | **本 Skill** |
| 「判断这条信息是真是假」 | 谁都做不到；本 Skill 只给证据强度分，并明确告知这一边界 |

三个 Skill 各管一段：`event-ingest` 负责"信息进来"，`event-match` 负责"信息出去"，
`event-verify` 负责"信息可不可信地出去"。本 Skill 不写库、不改字段，与另两个 Skill
零 import 依赖，单独解压 ZIP 即可运行。

## 已知限制（不隐瞒）

- **这是启发式评分，不是真伪判定**。分数高不等于信息为真，分数低也不等于信息为假，
  只表示当前证据（来源类型/数量、链接、缺失、冲突）强或弱。报告固定携带这一口径。
- 权重表是人工设定的启发式，可调、可复核，**不用于裁决**；调整须同步
  `references/credibility-rules.md` 与测试断言。
- "测试/示例"等字样会被当作演示占位标记扣分（−30）——若某条真实通知正文恰好含这些词，
  会被误扣；缓解：`source_url` 与 `raw` 可人工回看，理由行写明了命中位置。
- 冲突检测依赖 `event-ingest` 的合并口径：显式 `conflicts` 列表优先，否则把
  "字段已填值但仍挂在 `pending`"识别为冲突痕迹；脱离该口径产出的记录需要自带 `conflicts` 字段。
- 时间不自洽只按**天**粒度判断 `deadline_iso`；当天截止但已过时刻的情况不在此扣分。
- 本 Skill 只读本地记录，**不会联网核实**；"找第二来源"是给用户的建议，不是系统能力。

## 目录结构

```
event-verify/
├── SKILL.md                        # 触发条件、执行步骤、输出、硬约束
├── README.md                       # 本文件
├── SETUP.md                        # 环境与依赖（零依赖）
├── LICENSE                         # MIT（与另两个 Skill 同版权行）
├── docs/
│   ├── design-note.md              # 设计说明（≤1 页，含"模型本来不会什么"对照表）
│   └── transcripts.md              # 对话实录（占位骨架，待真实运行后补录）
├── references/
│   └── credibility-rules.md        # 权重表、分档阈值、每条规则的口径
├── scripts/
│   └── verify.py                   # 纯标准库，零依赖，只读
├── assets/
│   └── credibility_report.schema.json
└── tests/
    ├── fixtures/                   # 5 份虚构活动记录样例（完整/双来源/残缺/冲突/DEMO 标记）
    └── run_tests.py                # 15 条用例，独立可跑
```

## 快速开始

```bash
python skills/event-verify/scripts/verify.py --events path/to/events.json --name "活动名"   # 单条
python skills/event-verify/scripts/verify.py --events path/to/events.json --all             # 全部，按分数降序
python skills/event-verify/scripts/verify.py --record tests/fixtures/record_demo_marker.json # 单条记录文件
python skills/event-verify/tests/run_tests.py                                               # 15 条用例
```

环境要求见 `SETUP.md`；评分口径见 `references/credibility-rules.md`。
