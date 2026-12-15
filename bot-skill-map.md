# bot-skill-map｜Bot 与 Skill 对照表

- Bot 名称：**活动雷达（Campus Event Radar）**
- 一句话描述：把散在公众号 / QQ群 / 海报 / 口述里的校园活动通知归一成一份可排序、可追溯的活动库，再按兴趣标签和报名截止推给可能参加的学生。
- 平台：YOYO Claw　赛道：AI 研发赛道（Bot 形态）　**版本：v0.1.0**（见根目录 `VERSION`，与四个 `SKILL.md` 头部一致）
- 提交包内容：`bot-demo.mp4`、`bot-skill-map.md`、`README.md`、`skills/`（下表 ZIP）、`evidence/`

## 一、实际启用的 Skill（与录屏一一对应）

| Skill 名称 | 触发场景 | 录屏时间点 | 对应 ZIP 文件名 | ZIP 内文件数 |
|---|---|---|---|---|
| `event-ingest` | 用户粘贴活动通知 / 主办方投稿 / 同一活动多渠道第二份通知需要合并 / 需要更新本地活动库 | `01:53–02:14`（发通知 → 入库回执） | `skills/event-ingest.zip` | 24 |
| `event-match` | 学生问「这周有什么活动 / 我只关心竞赛」 / 每日推送摘要 / 过期活动下架 | `00:49–01:10`（查询）/ `01:31–01:53`（生成推送） | `skills/event-match.zip` | 19 |
| `event-verify` | 用户问「这条靠谱吗 / 可信吗 / 帮我核实 / 有没有别的来源」 / 推送前需要证据强度 | `00:28–00:49`（技能介绍）+ `01:31–01:53`（推送前自查） | `skills/event-verify.zip` | 16 |
| `event-ocr` | 用户发来海报 / 聊天截图 / 通知长图，要求识别或入库 | `01:10–01:31`（海报 → OCR 抽字段） | `skills/event-ocr.zip` | 13 |


> ZIP 由 `python scripts/package_skills.py` 生成到 `dist/skills/`，提交前复制到提交包根目录的 `skills/` 下。
> **没有其他 Skill**：演示脚本 `examples/run_demo.py`、打包脚本 `scripts/package_skills.py` 属于 Bot 工作区工具，不是 Skill，不进 `skills/`。

## 二、成片对照（bot-demo.mp4，2 分 25 秒）

| 时间 | 画面内容 | 对应官方要求 |
|---|---|---|
| 00:00–00:07 | 片头介绍卡：活动雷达 / 一个帮你盯校园活动的 Bot | Bot 身份 |
| 00:07–00:28 | 自我介绍：它是干什么的、能做什么、边界在哪 | 一句话描述 |
| 00:28–00:49 | 四个自研 Skill 逐个说明；**右侧「我的技能」面板全程可见** | Skill 状态（表16 硬要求） |
| 00:49–01:10 | 问「这周有什么竞赛」→ 只推该看的几条，含匹配度 | 用户输入 + 处理过程 |
| 01:10–01:31 | 发一张海报 → OCR 抽字段（event-ocr） | 多 Skill 触发 |
| 01:31–01:53 | 推送前自查：演示数据不推，只推真实记录（event-match/verify） | 结果可检查 |
| 01:53–02:14 | 发一条通知 → 拆成时间/地点/截止/报名，缺的标「待确认」（event-ingest） | 结果可检查 |
| 02:14–02:25 | 片尾：它能帮你做什么（5 条使用场景逐条出现） | 使用场景总结 |
| 全片 | 画面底部裁掉输入框（不出现打字画面）；静音 + 中文字幕卡 | 隐私要求 |

> 节奏：每段前 6 秒（等「深度思考」）按 **2.6 倍**快放，其余答案按 **1.05 倍**（接近原速，方便评委读完）。

## 7.4 提交前检查：Bot ↔ Skill ↔ ZIP 一一对应

| Bot | 启用的自研 Skill | 对应 ZIP | 录屏时间点 | 是否交付 |
|---|---|---|---|---|
| 活动雷达 | event-ingest | `skills/event-ingest.zip` | 0:30–1:10 | ✅ |
| 活动雷达 | event-match | `skills/event-match.zip` | 1:10–1:35 | ✅ |
| 活动雷达 | event-ocr | `skills/event-ocr.zip` | 1:35–2:00 | ✅ |
| 活动雷达 | event-verify | `skills/event-verify.zip` | 2:00–2:20 | ✅ |

**平台内置能力不交付**：Bot 设置里另有 4 个平台自带 Skill
（`browser` / `douyin` / `local-mineru` / `local-sr`），属于平台提供的通用能力，
不是本作品的自研成果，**不作为提交物**；录屏展示 Skill 列表时以自研 4 个为准。

## 打包结构说明（对照 7.5 与表18）

```
event-ocr.zip
└── event-ocr/               ← 唯一一层、与 SKILL.md 的 name 同名
    ├── SKILL.md             ← 必交（表17 第2项）
    ├── README.md            ← 必交（第3项）
    ├── SETUP.md             ← 必交（第4项）
    ├── LICENSE              ← 必交（第5项）
    ├── docs/
    │   ├── design-note.md   ← 必交（第6项，≤1 页）
    │   └── transcripts.md   ← 必交（第7项，3–5 条含失败）
    ├── references/          ← 说明性资料
    ├── scripts/             ← 实现
    └── tests/               ← 第10项，≥10 条客观判据
```

说明：7.5 允许的支撑目录是 references/scripts/assets/templates/；
本包额外使用 `docs/` 与 `tests/`，因为**表18 明确要求 docs/ 下两条必交件**、
表17 第10项要求 `tests/`。两者冲突时以「必交清单」为准。

## 7.4 其他硬项自查

| 项 | 结果 |
|---|---|
| ZIP 内无缓存/日志/临时文件 | ✅ 已清 `__pycache__`，打包脚本排除 |
| 无符号链接 | ✅ 无 |
| 单包 ≤512 MB | ✅ 最大 54 KB |
| 路径不硬编码绝对路径 | ✅ 全包扫描 0 处 |
| 演示视频不放进 Skill 包 | ✅ 视频单独提交 |
| 作品名与 Skill name 一致 | ✅ 目录名 = frontmatter name |
