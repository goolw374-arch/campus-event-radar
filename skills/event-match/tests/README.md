# tests｜event-match

## 跑法
```bash
cd campus-event-radar
python skills/event-match/tests/run_tests.py       # 期望最后：共 26 条，全部通过。
```
**不依赖 event-ingest**：活动库用固化的 `fixtures/events_store.json`，所以本 Skill 目录单独打包成 ZIP 也能跑测。

## fixtures 里有什么
`events_store.json` = 3 条虚构活动（由 `event-ingest` 从 `examples/demo_sources.json` 生成后固化）：

| 活动 | 类型 | tags | 报名截止 | 说明 |
|---|---|---|---|---|
| 第十二届校园程序设计竞赛 | 比赛 | 竞赛 | 11-20 | 两来源合并过，`pending=["audience"]` |
| 志愿招募｜车站春运志愿服务 | 志愿 | 志愿 | 11-25 | 距 11-12 有 13 天，用来测 `--days` |
| 讲座预告｜AI 与脑科学 | 讲座 | AI, 讲座 | 待确认 | 无截止日 → 排最后、不会被判过期 |

`profiles.json` = 3 位匿名示例用户：`anon-001`（竞赛+AI）、`anon-002`（志愿）、`anon-003`（全部）。
均含 `interests`（按 tags 初始化 1.0，`全部` 为空）、`muted_tags`（空）与 `identity`
（campus/grade/consent_at 全 null = 身份功能关闭；仅测试中用 `scripts/profile_identity.py` 临时授权）。

## 用例分组
| 编号 | 覆盖 |
|---|---|
| M01–M04 | 标签命中数：三档偏好分别是 2 / 1 / 3 条，`全部` 为通配 |
| M05–M05b | 摘要与 `push-plan.json` 口径一致；`matched_by` 逐条可追溯 |
| M06–M09 | 排序按截止从近到远；来源标注；缺字段显示"待确认"；"距截止 N 天" |
| M10–M11 | `--days` 窗口只作用于有截止日的活动；`--tag` 临时过滤不读 profile |
| M12 | `--refresh-status`：过期条目转 `expired`（无截止日的活动靠活动日期兜底），且**不物理删除** |
| M13 | 能力边界（静态检查）：`match.py` 无网络/发送接口 → 只产出计划，不会自己发消息 |
| M14–M21 | 两阶段排序（P0）：默认行为不变 / 已过期剔除 / `muted_tags` 屏蔽 / 窗口剔除 / 权威优先 / 疲劳降权 / `sum(delta)==score` 可复算 / 幂等 |
| M22–M25 | 身份可选开关（P1）：不带 `--consent` 不写入 / 授权后同校区 +0.05 / `--revoke` 后与从未授权完全一致 / `consent_at=null` 不生效 |

## 注意
- M12 会写临时副本（脚本先 `shutil.copy` 到 temp 目录），不会污染 `fixtures/` 与 `data/`。
- 新增匹配规则时，同步更新 `references/matching-rules.md` 和 `assets/push-template.md`，
  并把真实输出补进 `../../evidence/test-record.md`。
