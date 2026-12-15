# 排序规则（两阶段）｜event-match

> 适用范围：`match.py --rank rules` 显式开启的两阶段排序。**不加 `--rank rules` 时本文件不生效**，
> 默认路径仍按 `deadline_iso` 升序（见 `matching-rules.md` §3）。
> 本项目是**规则过滤 + 规则加权**：没有向量召回，也没有学习排序——每一步都可复算。

## 1. 两阶段流程

```
阶段 1 召回（match.py --rank rules 进入，rank_events 内执行）
  候选 = status=active 且 标签命中（与默认路径同一套 match_reasons，标签不匹配的活动不会进来）
  依次剔除并把原因写进 dropped：
    ① 已过期            deadline_iso（无则 event_time_iso）< 今天
    ② 命中屏蔽标签 X    muted_tags ∩ (tags ∪ {category}) 非空
    ③ 超出 N 天窗口     有截止日且距截止 > N（N = --days，缺省 7）；无截止日的活动不受窗口限制
阶段 2 精排（scripts/rank.py::rank_events，纯标准库纯函数）
  五因子加权和 → clamp 到 [0,1] → 两位小数 → 按 score 降序输出 ranked（每条带 reasons）
```

## 2. 五因子权重表（代码常量，可被调用方 config["weights"] 覆盖）

| 因子 | 默认权重 | 取值 |
|---|---|---|
| interest | +0.40 | 命中标签的 `interests` 权重和 ÷ 候选集内最大值；无命中 = 0。`interests` 缺失时按 `tags` 各 1.0 初始化（老 profiles 兼容）；`全部` 为通配 → 空权重 |
| urgency | +0.30 | 有截止：`1 − days_left/window_days`（今天截止 = 1.0）；无截止：0.30；已过期：0（召回已剔除） |
| authority | +0.15 | `source` 取最高项：主办方提交 1.0 ／ 公众号 0.75 ／ 公开网页 0.75 ／ QQ群、口述 0.5 ／ 未登记渠道 0.5 |
| novelty | +0.10 | 入库 ≤3 天 1.0；每多 3 天减 0.33；最低 0。无 `created_at` 按新入库计（note 会写明） |
| fatigue | −0.15 | 该 `event_id` 出现在该用户的 `push-log.json` 里 → 1.0（乘 −0.15）。**只降权，不剔除** |
| identity（P1 可选） | +0.05 | 仅当 `identity.consent_at` 非空且 `audience` 文本命中该校区或年级 → +0.05；未授权恒为 0，输出里不出现 identity 因子 |

> 权重是启发式、可调，**不用于判断活动真伪或含金量**（真伪核验走 `event-verify`）。
> `match.py` 的 CLI 不暴露权重参数；权重覆盖只在编程调用 `rank_events(..., config={"weights": ...})` 时生效，保证同一命令可复算。

## 3. 可复算约定（硬约定）

1. 每条 `reasons[].delta` **先按两位小数四舍五入，再求和**；
2. `score = 该和 clamp 到 [0,1] 后保留两位小数`；
3. 因此 `sum(reasons[].delta) == score`（误差 < 0.005）——clamp 触发时会补一条
   `{"factor":"clamp","delta":±…}` 理由，保证等式仍然成立；
4. 每个因子的取值口径写在 `note` 里（命中哪个标签×权重、距截止几天、来源是什么），
   任何一条分数都能脱离代码逐项复算；
5. 平序规则：score 相同 → 有截止日在前（近→远）→ `event_id` 字典序；同批输入重跑结果完全一致（M21）。

## 4. dropped 原因枚举（"为什么这条没推给我"）

| 原因文本 | 触发条件 |
|---|---|
| `已过期` | `deadline_iso`（无则 `event_time_iso`）早于今天 |
| `命中屏蔽标签 X` | `muted_tags` 与（`tags` ∪ `category`）有交集，X 为字典序第一个命中标签 |
| `超出 N 天窗口` | 有截止日且 `距截止天数 > N`（N = `--days`，缺省 7） |

`dropped` 每项固定为 `{"event_id": ..., "reason": ...}`，**必须带原因**；摘要里以
「召回剔除」小节呈现，`push-plan.json` 里逐条保留。

## 5. 身份信息规则（P1：可选、默认关闭、可撤回）

- **字段**：`data/profiles.json` 每位用户 `"identity": {"campus": null, "grade": null, "consent_at": null}`，默认全 null = 功能关闭。
- **写入**：`python scripts/profile_identity.py --user <匿名id> --campus 东校区 --grade 2024 --consent`。
  校区只接受 东校区/西校区/南校区/北校区；年级只接受 2022–2026 整数；其他值一律拒绝并提示可用取值。
  **不带 `--consent` 时一个字段都不写。**
- **生效**：`consent_at` 非空且活动 `audience` 文本含该校区或年级 → `identity +0.05`，
  理由写「同校区（用户已授权）」／「同年级（用户已授权）」。
- **不排除**：绝不因身份不匹配剔除任何活动；未授权或撤回后与从未设置过的用户**完全等价**（M24/M25）。
- **不收集**：学号、姓名、手机号、学院——脚本没有这些参数，想写也写不进去。
- **撤回**：`--revoke` 整体删除 `identity` 字段，立即生效。

## 6. push-log.json（疲劳因子数据源）

```json
{"version": 1, "sent": [{"user_id": "anon-001", "event_id": "evt-...", "sent_at": "2026-11-17T19:00:00"}]}
```

- 由**外层发送通道**在成功发送后登记（幂等键 `user_id + event_id`，与 `matching-rules.md` §7 一致）；
- 文件缺失视为空 → fatigue 恒为 0，不影响任何结果（当前外层通道尚未接入写入，如实登记为已知限制）；
- `match.py --push-log <路径>` 可指定位置，默认 `data/push-log.json`。

## 7. 边界

- 精排只对「标签已命中」的候选重排，不会把标签不匹配的活动排进推送；
- `--days N` 与 `--rank rules` 同用时，N 就是召回窗口与 urgency 归一化分母（单一口径）；
- `rank.py` 纯标准库、纯函数、不联网不发送；默认路径行为永不因本文件改变。

## 反馈、频控与纠错（P2）

### 反馈动作（scripts/feedback.py）
| 动作 | 分值 | 含义 |
|---|---|---|
| `signup` | +3 | 我报名了 |
| `save` | +2 | 收藏 / 想关注 |
| `ignore` | −0.5 | 不感兴趣，别推这类 |
| `unsubscribe_tag` | −5 | 退订这一类（同时写入 `muted_tags`） |

写入位置：`data/feedback.jsonl`（一行一条，留痕审计）。只记录显式动作，不做点击/停留等隐式埋点。

### 权重更新规则
1. 先衰减：`w *= 0.5 ** (距上次更新天数 / 30)`（30 天半衰期）
2. 再按动作加分
3. clamp 到 `[0, 10]`
4. 只改 `interests` 权重，不改用户显式声明的 `tags`，不改活动记录

### 频控（`--limits`，仅作用于自动推送）
| 规则 | 默认值 | 超出时的 dropped 原因 |
|---|---|---|
| 每人每天最多 | 3 条 | 超出每日上限 |
| 同类型（category）每天最多 | 2 条 | 同类型已达上限 |

**用户主动查询不做频控**：查询要完整，只有自动推送才裁剪。

### 推送历史 push-log.json
```json
{"version": 1, "sent": [{"user_id": "anon-001", "event_id": "evt-xxx",
                         "date": "2026-11-17", "sent_at": "2026-11-17T20:05:00"}]}
```
- 由 `match.py --record-push` 写入，按 `(user_id, event_id, date)` 幂等
- 疲劳因子：该 event_id 在该用户近 30 天记录里出现过 → `fatigue = 1.0`（× −0.15）

### 信息纠错（scripts/corrections.py）
- 记录写入 `data/corrections.jsonl`；**绝不修改活动内容字段**
- 一次纠错：该活动暂停自动推送，dropped 原因「用户反馈信息有误，待确认」
- 同一活动被 ≥2 个不同 `user_id` 纠错：`status` 置 `disputed`（仍可查询，用 `--include-disputed`）
- 同一用户重复纠错只计 1 次（防刷）
