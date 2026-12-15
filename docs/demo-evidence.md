# 演示链路与证据（真实运行）

> 生成日期：2026-11-17 ｜ 数据：10 条虚构活动 + 3 位虚构订阅者
> 版本：`VERSION=0.1.0` ｜ 运行方式：`python scripts/…`（零第三方依赖，不需要 uv）
> 工作目录：`campus-event-radar/`；演示数据全部虚构（`examples/demo_sources*.json`、`examples/web/` 自造镜像页），不得当作真实活动推送。
> 红线核对：`data/sources.json` 的 `fetch_policy.auto_login=false、crawl_unauthorized=false` 全程未动；网页采集仅访问 `http://127.0.0.1:8899`（本地镜像）且 `--dry-run` 不写库；未修改任何代码、测试与 Skill 文档。

## 1. 数据复位

```bash
python scripts/seed_demo.py --now 2026-11-16
```

关键输出（EXIT=0）：

```text
① 备份: …\data\_seed-backup-2026-11-16
② 活动库已清空
③ 灌入 demo_sources.json EXIT=0
③b 灌入 demo_sources_extra.json EXIT=0
④ 追加「今天截止」通知 EXIT=0
⑤ 订阅者已写入 3 人: 小舟(竞赛/AI), 阿哲(志愿), 小满(全部)
=== 演示库现状（今天=2026-11-16）===
  · 第十二届校园程序设计竞赛        截止=2026-11-20  状态=active 待确认=audience
  · 竞赛通知｜2026年大学生数学建模竞赛校内选拔 截止=2026-11-10 状态=active 待确认=无
  · 今晚截止｜校园 AI 创意大赛初赛报名  截止=2026-11-16  状态=active 待确认=无
  共 10 条
```

**结论**：活动库复位为 10 条、订阅者 3 人；以种子日 11-16 视角看，有 1 条「今天截止」（AI 创意大赛，11-16 18:00）和 1 条「已过期」（数学建模校内选拔，11-10），后续第 3 节会被精排召回层以「已过期」剔除。

## 2. 反馈调权（含前后对比）

```bash
python scripts/feedback.py --user anon-001 --list
python scripts/feedback.py --user anon-001 --event evt-fb3cca4d87 --action signup --now 2026-11-17
```

关键输出：

```text
--- 初始（--list）---
用户：anon-001（小舟）
兴趣权重： （空）
屏蔽标签： （无）
最近反馈： （无）
--- 记录 signup 后 ---
已记录 signup：anon-001 → evt-fb3cca4d87（标签 竞赛、比赛）
衰减：距上次更新 0 天，系数 1.000
画像更新： 竞赛=3.00、比赛=3.00
已写入 data\profiles.json 与 data\feedback.jsonl
```

**结论**：权重从空 → `竞赛=3.00、比赛=3.00`（signup +3，衰减系数 1.000），留痕写入 `data/profiles.json` 与 `data/feedback.jsonl`（1 行）；权重只改兴趣画像，不动活动记录与用户声明标签。

## 3. 自动推送（含频控、dropped 原因、可复算验证）

```bash
python skills/event-match/scripts/match.py --now 2026-11-17 --rank rules --limits --record-push \
    --out data/digests.md --plan data/push-plan.json
```

关键输出（每人条数 ≤3，频控生效）：

```json
"push_log_recorded": 7,
"pushes": [
  { "user_id": "anon-001", "count": 3, "dropped": 3 },
  { "user_id": "anon-002", "count": 1, "dropped": 1 },
  { "user_id": "anon-003", "count": 3, "dropped": 7 }
]
```

dropped 原因分布（本次共 11 条次，4 种原因）：

```text
已过期 ×4（数学建模 11-10、AI 创意大赛 11-16，anon-001/anon-003 各见一次）
超出 7 天窗口 ×2（车站春运志愿服务 11-25，anon-002/anon-003）
超出每日上限 ×5（anon-001: AI 与脑科学；anon-003: 图书馆志愿/讲座通知/AI 与脑科学/科研助理）
用户反馈信息有误，待确认 ×0（第 4 节纠错后才出现）
```

内容因第 2 节反馈而变化（anon-001 摘录）：

```text
- 第十二届校园程序设计竞赛（比赛）｜得分 0.78
  · 排序理由：interest +0.40（命中 比赛×3、竞赛×3）；urgency +0.17（距截止 3 天）；
    authority +0.11（来源 公众号、QQ群，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue +0.00（未推送过）
```

可复算验证：`0.40+0.17+0.11+0.10+0.00 = 0.78` ✅；同理 anon-001 互联网+ `0.40+0.26+0.11+0.10+0.00=0.87` ✅、anon-003 互联网+ `0.00+0.26+0.11+0.10+0.00=0.47` ✅（未反馈者 interest=0）。

**结论**：三人各推 3/1/3 条（≤3 达标），`push-log.json` 新建并新增 7 条留痕（anon-001×3、anon-002×1、anon-003×3）；报名反馈直接抬升了程序设计竞赛的兴趣分（0.00→0.40），每条 reasons 之和等于 score，可复算。

## 4. 信息纠错（暂停推送、字段未改）

```bash
python scripts/corrections.py --event evt-454660afb5 --user anon-001 --field deadline \
    --claimed "11月22日 24:00" --note "学院通知说延期" --now 2026-11-17
```

内容字段前后对比（逐项核对）：

| 字段 | 纠错前 | 纠错后 |
|---|---|---|
| deadline | 2026年11月22日 18:00 | 2026年11月22日 18:00（未变） |
| name / event_time / location / signup / organizer | （原值） | 全部未变 |
| status | active | active（1 人反馈 < 2 人阈值，不标 disputed） |
| 新增元数据位 | — | `corrections_count=1`、`corrections_users=["anon-001"]`、`corrections_last_at=2026-11-17` |

```text
脚本输出：…内容字段校验：未修改 ✅（name/时间/地点/截止/报名方式/主办方 等）
corrections.jsonl 新增 1 行：
{"event_id": "evt-454660afb5", "user_id": "anon-001", "field": "deadline",
 "claimed": "11月22日 24:00", "note": "学院通知说延期", "ts": "2026-11-17T00:00:00"}
```

纠错后复跑（第 6 步，`--rank rules --limits`，不带 `--record-push`）：

```text
anon-002（阿哲）: count 0, dropped 2
### 召回剔除（这条为什么没推）
- 志愿招募｜车站春运志愿服务：超出 7 天窗口
- 志愿招募｜图书馆图书整理志愿服务：用户反馈信息有误，待确认
```

**结论**：纠错只记证不改字段（claimed 值仅入 `corrections.jsonl` 供向主办方核实），该活动在 anon-002、anon-003 的 dropped 中以「用户反馈信息有误，待确认」消失，anon-002 本轮推送降为 0 条；本轮同时看到疲劳因子生效——已推送条目 fatigue −0.15（0.87→0.72、0.78→0.63），未推送的「讲座预告｜AI 与脑科学」0.30 反超挤进 anon-001 第 3 名，本轮 `push_log_recorded=0`。

## 5. 可信度核验（分数+理由）

```bash
python skills/event-verify/scripts/verify.py --events data/events.json --all
```

全库 10 条，按分数降序：

| 活动 | score | 等级 |
|---|---|---|
| 志愿招募｜图书馆图书整理志愿服务 | 65 | 中 |
| 志愿招募｜车站春运志愿服务 | 65 | 中 |
| 招新通知｜校园合唱团秋季招新 | 48 | 低 |
| 第十二届校园程序设计竞赛 | 43 | 低 |
| 今晚截止｜校园 AI 创意大赛初赛报名 | 40 | 低 |
| 第八届"互联网+"创新创业大赛 | 35 | 存疑 |
| 讲座通知｜大模型与科研效率提升 | 29 | 存疑 |
| 竞赛通知｜2026年大学生数学建模竞赛校内选拔 | 20 | 存疑 |
| 科研助理招募｜具身智能实验室 | 19 | 存疑 |
| 讲座预告｜AI 与脑科学 | 11 | 存疑 |

最低分及理由（AI 与脑科学，11 分）：

```text
"reasons": [
  "来源类型：公众号 +15",
  "可回源链接：有（1 条 http 链接） +10",
  "缺失字段：pending 4 项（audience/deadline/location/signup） -24",
  "演示/占位标记：来源链接含 DEMO/示例/测试 字样 -30"
]
```

**结论**：最低分是「讲座预告｜AI 与脑科学」（11 分）——关键信息 4 项待确认且来源链接是演示占位链接；两场志愿活动（主办方提交、字段齐全）并列最高 65 分。两点说明：①「演示/占位标记 −30」是演示库自带 demo 链接所致，属预期；②数学建模/AI 创意大赛因「截止已过但状态仍 active」被扣 15（时间不自洽），精排召回层已把这两条按「已过期」剔除，如需状态位同步可跑 `--refresh-status`。分数是证据强度，不是真伪判定。

## 6. 公开网页采集（本地镜像页）

```bash
python -m http.server 8899 --directory examples/web        # 本地静态服务
python scripts/fetch_web.py --list-url "http://127.0.0.1:8899/index.html" \
    --source "学校官网" --max 3 --dry-run --now 2026-11-17
```

关键输出：

```text
== 列表页提取到 3 个详情链接（取前 3 个）==
[1/3] http://127.0.0.1:8899/notice_1.html（正文 337 字，图 0 张）
[2/3] http://127.0.0.1:8899/notice_2.html（正文 173 字，图 0 张）
[3/3] http://127.0.0.1:8899/notice_3.html（正文 255 字，图 0 张）
would_add（3 条，pending 按原文标注）：
  第七届校园人工智能应用创新大赛     pending=[organizer]
  "人工智能与未来教育"专题讲座      pending=[audience, deadline, organizer, signup]
  2026 年寒假返乡社会实践志愿者招募  pending=[audience, organizer]
merged=[]  unchanged=[]  conflicts=[]  rejected=[]  redacted=[]
```

**结论**：列表页提取 3 个详情链接、抽取 3 条活动；讲座缺「截止/报名方式/面向人群/主办方」4 项被标「待确认」；`--dry-run` 只报 `would_add` 不写库（采后 `events.json` 仍为 10 条），全程未联网真实站点。

## 7. 复跑方式

```bash
cd campus-event-radar
python scripts/seed_demo.py --now 2026-11-16
python scripts/feedback.py --user anon-001 --list
python scripts/feedback.py --user anon-001 --event evt-fb3cca4d87 --action signup --now 2026-11-17
python skills/event-match/scripts/match.py --now 2026-11-17 --rank rules --limits --record-push \
    --out data/digests.md --plan data/push-plan.json
python scripts/corrections.py --event evt-454660afb5 --user anon-001 --field deadline \
    --claimed "11月22日 24:00" --note "学院通知说延期" --now 2026-11-17
python skills/event-match/scripts/match.py --now 2026-11-17 --rank rules --limits \
    --out data/digests.md --plan data/push-plan.json
python skills/event-verify/scripts/verify.py --events data/events.json --all
python -m http.server 8899 --directory examples/web        # 另开终端
python scripts/fetch_web.py --list-url "http://127.0.0.1:8899/index.html" \
    --source "学校官网" --max 3 --dry-run --now 2026-11-17
```

复跑提示：`--now` 全程固定 2026-11-16/17 保证可复现；`seed_demo.py` 只复位 `events.json` 与 `profiles.json`（自动备份到 `data/_seed-backup-2026-11-16`），`push-log.json / feedback.jsonl / corrections.jsonl` 三个留痕文件不会被清——若要完整复现"首跑"效果，先删除这三个文件再按上述顺序执行。
