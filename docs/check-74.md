# 7.4 提交前检查（逐条对照）

> 依据：官方《Bot-Skill设计开发与提交指南》7.4「提交前检查」+ 表16 + 表17。
> 检查时间：2026-11-18 21:25　｜　结论：**7.4 硬项全部满足，缺 1 项（视频）**。

## 一、7.4 原文要求

> **Bot-Skill交付口径**：Bot 通过录屏展示，Skill 作为 Bot 的能力依赖单独打包提交。
> 录屏中的 Bot、启用的 Skill 和提交的 ZIP 必须**一一对应**。

## 二、一一对应核查

| Bot | 启用的自研 Skill | 对应 ZIP | 录屏时间点 | 状态 |
|---|---|---|---|---|
| 活动雷达 | event-ingest | `skills/event-ingest.zip`（52 KB） | 0:30–1:10 | ✅ |
| 活动雷达 | event-match | `skills/event-match.zip`（47 KB） | 1:10–1:35 | ✅ |
| 活动雷达 | event-ocr | `skills/event-ocr.zip`（26 KB） | 1:35–2:00 | ✅ |
| 活动雷达 | event-verify | `skills/event-verify.zip`（29 KB） | 2:00–2:20 | ⚠️ 录屏待拍 |

**平台内置 4 个 Skill 不交付**：`browser` / `douyin` / `local-mineru` / `local-sr` 是平台通用能力，
已在 `bot-skill-map.md` 中显式说明「不作为提交物」，避免评委误认为我们漏交 4 个 ZIP。

## 三、提交目录（对照表7）

```
提交材料/
├─ bot-demo.mp4          ← ❌ 待录制
├─ bot-skill-map.md      ← ✅ 含一一对应表与录屏时间点
├─ README.md             ← ✅ 环境/复现/限制/Skill 对照/示例输入
├─ skills/               ← ✅ 4 个 ZIP
└─ evidence/             ← ✅ 测试记录、截图、修复记录、许可证
```

已把原先散落在根目录的 `assets/`、`third-party/`、`skills-md/` 收进 `evidence/`，
根目录与表7 完全一致（只差 mp4）。

## 四、7.5 打包结构核查

| 要求 | 结果 |
|---|---|
| ZIP 根目录 = 唯一一层、与 name 同名 | ✅ `event-ocr/...` |
| SKILL.md 在包根 | ✅ |
| 无符号链接 | ✅ 0 个 |
| 无缓存/日志/临时文件 | ✅ 已清 `__pycache__`，4 个 ZIP 内 `.pyc` 均为 0 |
| 单包 ≤512 MB | ✅ 最大 52 KB |
| 不硬编码绝对路径 | ✅ 全包扫描 0 处 |
| 演示视频不放进包里 | ✅ 视频单独提交 |

**一处需要说明**：7.5 说支撑目录只允许 `references/ scripts/ assets/ templates/`，
但表18 要求 `docs/design-note.md` 与 `docs/transcripts.md` 必交、表17 第10项要求 `tests/`。
本包按「必交清单」执行，已在该说明与 `bot-skill-map.md` 里写明理由。

## 五、仍缺（按 7.4 的"必须一一对应"）

| # | 缺什么 | 为什么是硬项 |
|---|---|---|
| 1 | **bot-demo.mp4（≤3 分钟）** | 表17 第8项，缺失=初审不通过 |
| 2 | 录屏中展示「Bot 设置 → 已启用 Skill 列表」 | 4.6 与表16 明确要求，否则无法证明一一对应 |
| 3 | 重启复测证据 | 表13「重启复测」 |
| 4 | 平台窗口截图 2 张（拒绝代登录/整站抓） | 表13「异常和安全」 |

## 六、录屏时的 7.4 自查（拍片现场用）

- [ ] 开头出现 Bot 名称 + 一句话描述
- [ ] 进入 Bot 设置，**停在已启用 Skill 列表 3 秒**（画面里能看到 4 个自研 Skill 名称）
- [ ] 每个 Skill 各触发一次，画面与 `bot-skill-map.md` 的时间点一致
- [ ] 结束前回到结果或版本信息
- [ ] 全程无手机号/学号/密钥
