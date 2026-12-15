# evidence/ — 测试记录与开发日志

| 文件 | 内容 |
|---|---|
| `test-record.md` | 各套件用例的编号、输入、预期、实际、通过状态 |
| `run-2026-11-12-raw-output.txt` | 首次全量跑测的原始控制台输出，未经修改 |
| `dev-log.md` | 开发期「失败 → 修复」闭环（正则崩溃、类型误判、隐私漏、文档数字不一致） |
| `rank-rules-acceptance-2026-11-17.md` | 两阶段排序（`--rank rules`）的真跑验收记录 |
| `audit-2026-11-18.md` | 代码 / 数据 / 文档 / 一致性全面排查，PASS 17 / INFO 3 / FAIL 0 |
| `restart-retest.md` | 冷启动后复测核心任务的记录 |

## 复跑

```bash
python skills/event-ingest/tests/run_tests.py
python skills/event-match/tests/run_tests.py
python skills/event-verify/tests/run_tests.py
python skills/event-ocr/tests/run_tests.py
python examples/run_demo.py
```

## 记证据的规矩

1. 只贴真实输出，不写「应该会通过」；
2. 涉及真实学生的内容先打码：昵称、头像、QQ 号、手机号、学号；
3. 不截需要登录才可见的页面（教务系统、未授权群聊）；
4. 失败案例优先留证 —— 本项目多数缺陷都是这样被发现的。
