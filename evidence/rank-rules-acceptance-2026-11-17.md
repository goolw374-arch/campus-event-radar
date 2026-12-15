# 两阶段排序（--rank rules）验收记录 · 2026-11-17

> 全部输出为真实运行结果，环境：Windows PowerShell 5.1 / Python 3.12（python 直接运行），工作目录 `campus-event-radar/`。
> 演示数据均为虚构（`examples/`、`*/tests/fixtures/`、`data/` 内 DEMO 来源），不作为真实活动推送。

## 1. 测试套件（每条真跑）

```
python skills/event-match/tests/run_tests.py     -> 共 26 条，全部通过。（P0 后 22 条，P1 后 26 条）
python skills/event-ingest/tests/run_tests.py    -> 共 44 条，全部通过。（未改动）
python skills/event-verify/tests/run_tests.py    -> 共 15 条，全部通过。（未改动）
python tests/qqbot_test.py                       -> 共 13 条，全部通过。
python tests/broadcast_test.py                   -> 共 18 条，全部通过。
python tests/webfetch_test.py                    -> 共 8 条，全部通过。
python examples/run_demo.py                      -> EXIT=0（端到端演示不受影响）
```

新增用例（M14–M21 为 P0，M22–M25 为 P1；原 14 条断言未改动）：

```
PASS | M14 | 默认（无 --rank rules）行为不变：竞赛(11-20)→讲座(无截止)共2条，无精排痕迹 | got=(2, True, True, False, False)
PASS | M15 | 已过期活动被剔除且 dropped 原因=已过期；无截止活动不受影响 | got=('已过期', ['evt-fab2f73222'])
PASS | M16 | 命中 muted_tags 的活动被剔除，原因=命中屏蔽标签 讲座 | got=('命中屏蔽标签 讲座', ['evt-fb3cca4d87'])
PASS | M17 | 超出 7 天窗口的志愿活动被剔除（11-25 距今 13 天） | got=('超出 7 天窗口', [])
PASS | M18 | 权威优先：同兴趣同截止，主办方提交(0.82)排在公众号(0.78)前 | got=(['evt-auth-a', 'evt-auth-b'], 0.82, 0.78)
PASS | M19 | 疲劳降权：push-log 命中的比未命中低 0.15（±0.01），只降权不剔除 | got=(True, -0.15, 'evt-fat-x')
PASS | M20 | 可复算：sum(reasons.delta) == score（误差<0.005），分数为两位小数且在 [0,1] 内 | got=(True, True, True)
PASS | M21 | 幂等：同批次跑两次 --rank rules，顺序与分数完全一致 | got=True
PASS | M22 | 不带 --consent 时不写入任何 identity 字段 | got=(0, False)
PASS | M23 | 授权后同校区活动 score 高 0.05，理由=同校区（用户已授权） | got=(0.05, {'factor': 'identity', 'delta': 0.05, 'note': '同校区（用户已授权）'})
PASS | M24 | --revoke 后 identity 字段消失，输出与从未授权的对照组完全一致 | got=(False, True, True)
PASS | M25 | 未授权（consent_at=null）用户跑 --rank rules，结果与无 identity 字段时完全一致 | got=True
```

## 2. --rank rules 真实输出（含 reasons 与 dropped）

命令：`python skills/event-match/scripts/match.py --now 2026-11-17 --rank rules --user anon-001`

```json
{
  "ok": true,
  "date": "2026-11-17",
  "rank": "rules",
  "pushes": [{ "user_id": "anon-001", "count": 4, "dropped": 1 }]
}
```

摘要（digest）：

```
# 小舟 的活动推送（2026-11-17）

> 兴趣标签：竞赛、AI｜--rank rules 精排：入选 4 条、召回剔除 1 条，按匹配得分从高到低

- 第八届“互联网+”创新创业大赛（比赛）｜得分 0.87
  · 报名截止：2026年11月18日 17:00
  · 排序理由：interest +0.40（命中 竞赛×1）；urgency +0.26（距截止 1 天）；authority +0.11（来源 公众号，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue +0.00（未推送过）
- 第十二届校园程序设计竞赛（比赛）｜得分 0.78
  · 报名截止：11月20日 24:00
  · 排序理由：interest +0.40（命中 竞赛×1）；urgency +0.17（距截止 3 天）；authority +0.11（来源 公众号、QQ群，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue +0.00（未推送过）
- 讲座通知｜大模型与科研效率提升（讲座）｜得分 0.70
  · 报名截止：待确认
  · 排序理由：interest +0.40（命中 AI×1）；urgency +0.09（无报名截止，按时效 0.30 计）；authority +0.11（来源 公众号，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue +0.00（未推送过）
- 讲座预告｜AI 与脑科学（讲座）｜得分 0.70
  · 报名截止：待确认
  · 排序理由：interest +0.40（命中 AI×1）；urgency +0.09（无报名截止，按时效 0.30 计）；authority +0.11（来源 公众号，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue +0.00（未推送过）

### 召回剔除（这条为什么没推）
- 今晚截止｜校园 AI 创意大赛初赛报名：已过期
```

（其余字段——时间/地点/面向人群/报名方式/来源/备注——与默认摘要一致，此处为节省篇幅截取。）

rank_meta（来自 push-plan.json）：

```json
{"now":"2026-11-17","window_days":7,"weights":{"interest":0.4,"urgency":0.3,"authority":0.15,"novelty":0.1,"fatigue":-0.15,"identity":0.05},"max_interest_sum":1.0,"candidates":5,"ranked":4,"dropped":1}
```

## 3. 可复算证据（jq 逐项验和）

`jq -r -f check.jq plan.json`（sum(reasons[].delta) 与 score 逐条对照）：

```
evt-c21cd74d3d  score=0.87  sum(deltas)=0.87  误差=0
evt-fb3cca4d87  score=0.78  sum(deltas)=0.78  误差=0
evt-deedf9a827  score=0.7   sum(deltas)=0.7   误差=0
evt-fab2f73222  score=0.7   sum(deltas)=0.7   误差=0
```

人工复算示例（evt-c21cd74d3d，第八届“互联网+”创新创业大赛）：
interest 0.40（命中 竞赛×1，权重和 1.0 / 候选集最大 1.0）+ urgency 0.26（0.30 × (1 − 1/7)，距截止 1 天）
+ authority 0.11（0.15 × 0.75，公众号）+ novelty 0.10（入库 1 天 ≤ 3 天）+ fatigue 0.00（未推送过）
= **0.87** ✓ 与 score 一致。

## 4. 身份可选开关（P1）：授权前/后对比 + revoke 后状态

在 `data/profiles.json` 的临时副本上演示（未改动运行时数据）：

```
== ① 授权前 --show ==
anon-001 identity = 未设置（功能关闭，不影响任何推送；可用取值：校区 东校区/西校区/南校区/北校区，年级 2022–2026）
== ② 不带 --consent 尝试写入 ==
[OK] 未带 --consent：未写入任何 identity 字段（校区/年级只在明确授权后保存）。如确认要保存，请加 --consent 重跑。
== ③ 带 --consent 授权写入 ==
[OK] 已授权并写入 anon-001 identity = {"campus": "东校区", "grade": 2024, "consent_at": "2026-11-17"}
== ④ 授权后 --show ==
anon-001 identity = {"campus": "东校区", "grade": 2024, "consent_at": "2026-11-17"}（已授权，可在排序中 +0.05）
== ⑤ 非法取值被拒绝 ==
[FAIL] 年级必须是 2022–2026 的整数，收到：2030
exit=2
== ⑥ --revoke 撤回 ==
[OK] 已撤回：anon-001 的 identity 字段已整体删除
== ⑦ 撤回后 --show ==
anon-001 identity = 未设置（功能关闭，不影响任何推送；可用取值：校区 东校区/西校区/南校区/北校区，年级 2022–2026）
```

分数层面的授权前/后对比由用例 M23（同校区事件 0.82 → 0.87，恰好 +0.05，理由带「（用户已授权）」）
与 M24（--revoke 后输出与从未授权的对照组逐字节一致）、M25（consent_at=null 时不生效）覆盖，见第 1 节 PASS 行。
