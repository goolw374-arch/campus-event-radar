# evidence/ — 测试与运行证据索引

| 文件 / 目录 | 内容 | 状态（2026-11-12） |
|---|---|---|
| `test-record.md` | 56 条用例（ingest 44 + match 14）的编号、输入、预期、**实际**、通过状态，外加 10 条缺陷记录 | ✅ 已完成 |
| `run-2026-11-12-raw-output.txt` | 两套测试的原始控制台输出；`test-record.md` 的"实际"列就是从这份文件摘录的 | ✅ 已完成 |
| `../examples/out/` | 端到端演示的真实产物：`events.json`、`events.md`、`digests.md`、`push-plan.json` | ✅ 已完成（重跑 `python examples/run_demo.py` 可复现） |
| `screenshots/` | 运行截图 | ⬜ 待补。搭建当天是纯命令行环境，没有可截图的界面——**不放假图凑数**，命名与要求见 `screenshots/README.md` |
| `recordings/` | 录屏 | ⬜ 待补，同上，见 `recordings/README.md` |

## 复现全部证据
```bash
cd campus-event-radar
python skills/event-ingest/tests/run_tests.py     # 期望：共 44 条，全部通过。
python skills/event-match/tests/run_tests.py      # 期望：共 14 条，全部通过。
python examples/run_demo.py                        # 期望：新增 3 条，合并 1 条，字段冲突 1 处
```

## 补证据时请守这几条
1. 每份新截图/录屏都在 `test-record.md` 登记编号，写明它证明哪条用例。
2. 涉及真实学生的画面先打码：昵称、头像、QQ 号、手机号、学号。
3. 不截需要登录才可见的页面（教务系统、未授权群聊）。
4. **失败案例优先留证**：真实的报错、真实的错误抽取结果，比成功截图更有信息量（本项目 8 条缺陷都是这样被发现的）。

## 现在还缺的证据（不藏着）
- 真实学生试用后的反馈（推送是否过多、是否漏看、是否追问"为什么推我"）。
- 海报截图 → 文字 → 入库的端到端证据（脚本只吃文本，读图环节还没有自动化用例）。
- 接入发送通道后的送达与去重回执。

## 文件索引（每份证据证明什么）

| 文件 | 证明 |
|---|---|
| `test-record.md` | 97 条用例逐条实际输出（Skill 58 + 接入层 39），含版本/日期/测试人栏 |
| `run-2026-11-12-raw-output.txt` | 首次全量跑测的原始控制台输出，未经修改 |
| `dev-log.md` | 开发期失败→修复闭环（正则崩溃、类型误判、隐私漏、文档数字不一致） |
| `screenshots/` | 待补：入库结果、冲突追问、个人摘要、测试通过各一张；**不拿假图凑数** |
| `recordings/` | 待补：`bot-demo.mp4`（≤3 分钟），分镜见 `docs/recording-script.md` |

> 截图命令（跑完直接截对应区域）：
> 1. `python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --dry-run` → 入库结果
> 2. 同一条换成 QQ 群简写版再跑 → `merged` + `conflicts`
> 3. `python skills/event-match/scripts/match.py --now 2026-11-16 --out data/digests.md` → 个人清单
> 4. `python skills/event-ingest/tests/run_tests.py` → `共 44 条，全部通过。`
