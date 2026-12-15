---
name: event-match
version: 0.1.0
description: 按学生兴趣标签把本地活动库筛成个人化推送摘要，并维护过期状态与推送计划。用户问"这周有什么活动/我只关心竞赛"、需要生成推送清单、或需要把到期活动标 expired 时使用；不适用于活动信息尚未入库的接收与归一（那走 event-ingest）。
---

# event-match｜兴趣匹配与推送

## 何时触发（触发条件）
1. 学生问"最近有什么活动""这周有什么比赛""有没有能加志愿时长的"。
2. 新活动入库后，需要按兴趣标签生成推送给可能感兴趣的人（配合 `event-ingest`）。
3. 需要清理活动库：把已过报名截止/已过活动日期的条目标为 `expired`。
4. 需要给外部发送通道（QQ 机器人、企微、邮件）产出一份机器可读的推送计划。

**不触发**：活动信息还没入库（先走 `event-ingest`）；用户想让我们替他报名/缴费（拒绝，见硬约束）。

> 路径约定：`{{skill_root}}` = 本 Skill 目录（导入后即包根目录）。
> 项目内运行时替换为 `skills/<name>`，例如 `python skills/event-ingest/scripts/ingest.py`。

## 执行步骤

### 第 1 步：确认今天日期与目标人群
推送是时间敏感的，先取真实当前日期（不要沿用记忆里的日期）：
```powershell
Get-Date -Format "yyyy-MM-dd"
```

### 第 2 步：刷新过期状态
```bash
python {{skill_root}}/scripts/match.py --events data/events.json --now 2026-11-12 --refresh-status
```
`deadline`（无 `deadline` 时退到 `event_time`）已过的条目 → `status=expired`，之后不再出现在任何推送里；**不物理删除**，历史可查。

### 第 3 步：生成摘要与推送计划
```bash
python {{skill_root}}/scripts/match.py \
  --events data/events.json --profiles data/profiles.json \
  --out data/digests.md --plan data/push-plan.json
```
单人单标签的临时查询（比如学生说"我只关心竞赛"）不用改 profile：
```bash
python {{skill_root}}/scripts/match.py --events data/events.json --tag 竞赛 --days 14
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--profiles` | 用户偏好文件，默认 `data/profiles.json` |
| `--user` | 只算一个 `user_id` |
| `--tag` | 直接按标签查，可重复；不读 profile |
| `--days N` | 只看 N 天内截止的（无截止日的活动仍保留并标待确认） |
| `--now` | 覆盖"今天"（`YYYY-MM-DD`），测试/复现用 |
| `--refresh-status` | 写回活动库，把到期条目标 `expired` |
| `--rank rules` | 两阶段排序：召回剔除（过期/屏蔽标签/窗口）+ 五因子精排；**不加则维持 deadline 升序不变** |
| `--push-log` | 疲劳因子数据源路径（默认 `data/push-log.json`，缺文件视为空） |
| `--out / --plan` | Markdown 摘要 / 机器可读推送计划 |

### 第 4 步：发送前的人工检查
- 摘要里出现 `待确认：deadline` → **不要群发**，先回 `event-ingest` 补字段或向主办方确认。
- 同一活动对多个用户命中 → 只发一次内容，收件人不同即可，不要重复刷屏。
- 每条摘要自带 `来源：公众号、QQ群` 等渠道，删掉它就等于删掉了可追溯性。
- `privacy` 出现在 pending 里 → 说明入库时做过脱敏，推送文案里不要试图还原联系方式。

## 两阶段排序（--rank rules，可选）

默认输出按 `deadline_iso` 升序；只有显式加 `--rank rules` 才进入两阶段排序
（规则全文见 `references/ranking-rules.md`，无向量召回、无学习排序，全部可复算）：

1. **召回**：在「标签已命中、status=active」的候选里剔除已过期、命中 `muted_tags`、
   超出 `--days` 窗口（缺省 7 天）的活动，剔除必带原因（`dropped`）；
2. **精排**：`scripts/rank.py` 按五因子加权打分——interest 0.40 / urgency 0.30 /
   authority 0.15 / novelty 0.10 / fatigue −0.15（另加身份可选因子 identity +0.05，见下），
   `score` 保留两位小数且 `sum(reasons[].delta) == score`，按分数降序输出；
3. **输出**：摘要每条带「得分 + 排序理由」行并附「召回剔除」小节；`push-plan.json`
   每条 push 增加排名 `rank / dropped / rank_meta` 字段，`matched_by` 保留不变。

```bash
python {{skill_root}}/scripts/match.py \
  --events data/events.json --profiles data/profiles.json \
  --now 2026-11-17 --rank rules --user anon-001
```

身份信息（校区/年级）是**可选开关**：默认全 null 关闭；仅在用户显式 `--consent` 后由
`scripts/profile_identity.py` 写入，命中时只 +0.05 并注明「（用户已授权）」，绝不因此排除活动；
`--revoke` 可随时撤回。不收集学号/姓名/手机号/学院。

## 边界
- **不触发**：活动信息还没入库（先走 `event-ingest`）；用户要求代报名 / 代缴费（拒绝，见硬约束）。
- **追问上限**：匹配阶段不追问，缺字段只显示“待确认”，回 `event-ingest` 补。
- **明确不做**：本 Skill 只产出内容不做发送；不评价活动“含金量”；不入库学号 / 手机号 / 身份证号。

## 成功证据（本次任务完成的客观判据）
- 各用户命中条数正确（M01–M04）。
- `push-plan.json` 里 `event_ids` 总数 = 各用户命中数之和（M05）。
- 每条推送都有 `matched_by` 记录命中标签，可回答“为什么推我”（M05b）。
- 摘要按 `deadline_iso` 升序，无截止日的排最后并标 `待确认`（M06–M09）。
- `--days` / `--tag` 正确过滤（M10/M11）；`--refresh-status` 把到期条目标 `expired` 且不再推（M12）。
- 脚本无网络 / 发送接口（静态检查 M13），推送动作只能由外层发送通道做。
- `--rank rules` 下每条 `score` 可逐项复算：`sum(reasons[].delta) == score`（误差 < 0.005，M20），
  同批重跑顺序与分数完全一致（M21）。
- `--rank rules` 下每条被剔除的活动在 `dropped` 里都有原因（已过期 / 命中屏蔽标签 X / 超出 N 天窗口，M15–M17）。

## 失败处理
| 情况 | 表现 | 处理 |
|---|---|---|
| 无 deadline | 活动仍在库但不知何时截止 | 仍推，排最后并标 `待确认：deadline`，不自动判过期 |
| 标签错配 | 主办方 tags 与用户标签词表不一致 | 只做客观匹配，不猜真实意图；建议用户重设标签 |
| 时间窗口过猛 | `--days N` 把更远的活动滤光 | 只用于“今天该发什么”的日常收敛，不当天订阅范围 |
| 已过期 | deadline / event_time 已过 | 只写 `status=expired` 不删数据，历史可查（M12） |
| 发送需求 | 要把摘要推出去 | 本 Skill 不发送，只产出 `push-plan.json`，由外层通道幂等发送 |

## 输出
1. `data/digests.md`：每人一段，按报名截止从近到远。
2. `data/push-plan.json`：`user_id / channel / event_ids / matched_by`（记录"为什么推给 TA"）；
   `--rank rules` 时每条 push 另带 `rank`（score + reasons）/ `dropped`（剔除原因）/ `rank_meta`（窗口、权重、候选数）。
3. 活动库中被改成 `expired` 的条目。

摘要长这样（示例数据）：
```
# 小舟 的活动推送（2026-11-12）

> 兴趣标签：竞赛、AI｜共 2 条，按报名截止从近到远

- 第十二届校园程序设计竞赛（比赛）
  · 时间：2026年11月28日 9:00-17:00
  · 地点：图书馆报告厅
  · 报名截止：11月20日 24:00
  · 面向人群：全校本科生（限个人赛）
  · 报名方式：登录第二课堂系统搜索"程序设计竞赛"提交，或扫描海报上的报名二维码
  · 来源：公众号、QQ群
  · 备注：获奖同学可加第二课堂学分；距截止 8 天；待确认：audience
```

## 硬约束
- 只推 `status=active`；过期活动不推、不删。
- 不判断活动"值不值得去""含金量如何"，只陈述已知条件 + 客观匹配理由（命中了哪个标签）。
- 字段缺失就显示"待确认"，不补全、不推测。
- 不替用户报名、不代缴费、不自动加好友；发送动作由人工或既有通道执行，本 Skill 只产出内容。
- 用户画像只用匿名 `user_id` 和兴趣标签，不入库学号、手机号、身份证号。

## 反馈、频控与纠错（补充，P2）

**执行步骤（新增部分）**
1. 用户说「我报名了 / 收藏 / 不感兴趣 / 别推这类」→ 调 `scripts/feedback.py` 更新画像权重
2. 生成自动推送时加 `--limits`：每人每天 ≤3 条、同类型 ≤2 条，超出进 `dropped` 并写原因
3. 推送成功后加 `--record-push`，把本次推送写入 `push-log.json`（疲劳因子下次生效）
4. 用户报「这条信息不对」→ 调 `scripts/corrections.py`：记录但**不改内容字段**，该活动暂停推送

**成功证据**
- 反馈后 `interests` 权重变化可复现：`feedback.py --list` 能打印权重与最近 3 条反馈
- `--limits` 下每用户清单条数 ≤ 每日上限，`dropped` 里写明「超出每日上限 / 同类型已达上限」

**失败处理**
- 找不到活动或用户 → 退出码 2，并列出可选活动/用户，不猜
- `push-log.json` 缺失 → 视为无记录，疲劳因子为 0，**不报错**
- 同一用户重复纠错 → 只计 1 次，提示「已记录过，不重复计数」
