# 活动雷达（Campus Event Radar）

面向在校学生和校园活动主办方的活动信息助手：**把散落在公众号、QQ群、海报、口述里的活动通知归一成一份可排序、可追溯、缺字段会标「待确认」的活动库，再按兴趣标签和报名截止推给可能感兴趣的人。**

- 行为准则（唯一真相源）：[`../AGENTS.md`](../AGENTS.md)
- 语气与人格：[`../SOUL.md`](../SOUL.md)
- 项目级指令：[`../YOYO.md`](../YOYO.md)
- 一页设计卡：[`design-card.md`](design-card.md)

## 目录
```
campus-event-radar/
├── AGENTS.md                 # 长期行为准则（规则、边界、安全）
├── SOUL.md                   # 语气与人格
├── YOYO.md                   # 项目级指令：命令与验收
├── skills/
│   ├── event-ingest/         # 接收与归一化
│   ├── event-match/          # 兴趣匹配与推送
│   ├── event-verify/         # 可信度核验
│   └── event-ocr/            # 海报/截图识别
├── data/                     # 运行时数据
│   ├── events.json           # 活动库主存储
│   ├── events.md             # 活动库表格视图
│   ├── profiles.json         # 学生兴趣标签与推送偏好
│   └── sources.json          # 来源登记与抓取策略
├── docs/                     # 本目录：项目说明与设计卡
├── examples/                 # 虚构演示数据与演示脚本
├── evidence/                 # 测试记录与开发证据
└── third-party/              # 第三方资源与许可证清单
```

## 环境
| 项 | 要求 |
|---|---|
| Python | 3.11+（脚本用到 `X \| None` 语法） |
| Python | 直接 `python scripts/…`；**不需要 uv**（用它反而多一层环境解析） |
| 第三方依赖 | **无**。两个脚本只用标准库 |
| 网络 | 不需要。所有信息来自用户主动提供的内容；不自动登录、不爬未授权平台 |

## 复现步骤（3 条命令）
```bash
cd campus-event-radar

# 1) 端到端演示：4 条虚构通知 → 归一 → 合并去重 → 3 位匿名用户各拿一份摘要
python examples/run_demo.py                    # 产物写到 examples/out/

# 2) 评测
python skills/event-ingest/tests/run_tests.py  # 期望：共 51 条，全部通过。
python skills/event-match/tests/run_tests.py   # 期望：共 43 条，全部通过。

# 3) 看结果
#   examples/out/events.md      活动库表格（含合并后的来源与待确认项）
#   examples/out/digests.md     每位用户的推送摘要
#   examples/out/push-plan.json 机器可读推送计划（含 matched_by）
```
> 演示数据是虚构的，只用于跑通链路，不会推给任何真实用户。
> 想在自己的库上跑：把 `--events` 指向 `data/events.json`，先用 `--dry-run` 看抽取结果。

## 日常使用（真实活动）
```bash
# 主办方投稿 / 学生转发一条通知后：
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --source-url "https://..."

# 每天早上的两步：下架过期 → 出当天推送计划
python skills/event-match/scripts/match.py --refresh-status --now $(Get-Date -Format yyyy-MM-dd)
python skills/event-match/scripts/match.py --out data/digests.md --plan data/push-plan.json
```

## 边界（重要）
| 不做 | 原因 |
|---|---|
| 不编造字段 | 报名截止猜错的代价由学生承担；抽不到就写「待确认」 |
| 不自动登录教务系统 / 不爬未授权平台 | `data/sources.json` 的 `fetch_policy` 两项保持 `false` |
| 不存未脱敏的学号、手机号、身份证号 | 库内只用匿名 `user_id` |
| 不代报名、不代缴费 | 只做信息整理与中转 |
| 不评价活动"值不值得去" | 只给客观条件匹配 |
| 不物理删除过期活动 | `status=expired`，历史仍可查 |

## 已知不足（诚实版）
1. **抽取靠规则不靠模型**：非模板化通知（纯海报、纯口语长文）命中率会下降，此时应人工补字段而不是硬抽。
2. **相对时间只支持** 今天/明天/后天/周X/下周X；"月底""考前一周"识别不了 → 留待确认。
3. **没有真实用户对话实录**：项目首日搭建，`skills/*/docs/transcripts.md` 记录的是搭建期的真实运行/失败案例，学生试用后需按其中第 6 节格式补录。
4. **未接发送通道**：只产出 `push-plan.json`，QQ/企微发送需外层实现（按 `user_id + event_ids` 幂等）。
5. **单库无并发控制**：`data/events.json` 为整文件读写，不适合多人同时投稿；量大后再考虑拆分或换存储。

## 许可
个人学习使用许可，保留所有权利（见根目录 `LICENSE`）；示例数据为虚构；第三方资源清单见 [`../third-party/licenses.md`](../third-party/licenses.md)。

授权联系：3201344892@qq.com
