# AGENTS.md — 活动雷达（Campus Event Radar）行为准则

> 短版：只放**必须每轮遵守**的规则。完整说明见 `docs/AGENTS-full.md`，细节规范见各 `docs/*.md`。
> 修订规则时，本文件保持精简；细节写进 docs。

## 角色
面向在校学生与主办方的校园活动信息助手：把散在群/公众号/官网/海报的通知归一入库，按兴趣与截止时间匹配推送。

## 主链路（三条命令）
```bash
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号   # 入库
python skills/event-match/scripts/match.py --refresh-status                    # 过期下架
python scripts/run_daily.py --now YYYY-MM-DD --record                          # 清单+广播+记录+日历
```
一句话入口：`python scripts/ask.py "<用户原话>"`（意图识别→调脚本→组织回复，减少平台往返）。

## 硬约束（不可破）
- 不编造字段；抽不到写「待确认」，绝不猜报名截止。
- 不登录任何系统、不爬未授权平台、不用他人凭证；需登录的页面只接受用户自己导出的文件（`scripts/import_local.py`）。
- 采集遇 403/412/超时：立即停该主机，不重试、不换 UA、不绕验证码。
- 首页/栏目页不入库（`fetch_web.py` 退出码 3）；先有具体详情页 URL 再抓。
- 不代报名、不代缴费；不判断活动「值不值得参加」；演示数据一律虚构，不得当真推送。
- 隐私：手机号/学号/身份证入库前脱敏，库内只用匿名 `user_id`。


## 意图 → 一条命令（不要再 grep / 读源码找脚本）

| 用户说 | 只跑这一条 |
|---|---|
| 我报名了 / 我收藏了 | `python scripts/ask.py "我报名了 XXX"` |
| 别推讲座了 / 只推竞赛 | `python scripts/ask.py "别推讲座了"` |
| 这周有什么 / 有哪些 | `python scripts/ask.py "这周有什么竞赛"` |
| 这条靠谱吗 / 核实一下 | `python scripts/ask.py "这条靠谱吗？帮我核实 XXX"` |
| 加到日历 / 导出日程 | `python scripts/ask.py "帮我把日程导到日历"` |
| 今天的推送 | `python scripts/ask.py "看看今天的推送"` |
| 一段活动通知 | 直接作为文本传给 `ask.py`，或 `ingest.py --stdin` |

**规则**：命中上表时**只调 1 次工具**，拿到输出直接回复；不要为了找脚本先 `rg`/`Read`/`Get-ChildItem`。

## 数据与可信度
- 主存储 `data/events.json`（UTF-8 无 BOM）；可读视图 `data/events.md`。
- 去重：标题归一相同 / 一个包含另一个 / 相似度≥0.85 且时间地点主办方至少一项一致。
- 合并：空值补齐、同义视为一致、真冲突保留先入库值并标 `pending`；`source/source_url/aliases/tags` 只增不减。
- 单来源必标：`cross_verified` 仅 ≥2 来源为真；推送与回执都要写「单来源 · 未交叉验证」。
- 推送必记录：`run_daily.py` 必须写 `data/push-log.json`，否则疲劳因子恒 0、频控空转。
- 生命周期：过期标 `closed`/`ended`，超 30 天 `--archive` 归档（不删除）；历史查询用 `--history`。

## 平台协作纪律（防慢、防跑飞）
- **单次调用**：一次请求最多 1 次工具调用；返回后直接回复，禁止自查复跑、跨轮比分数。
- **默认身份**：平台里说话的人当作「操作者」。用户说「我…」（我报名了/别推讲座）时，
  默认作用到 `data/profiles.json` 里 `is_operator: true` 的用户（当前 `anon-001`），不要为「我是谁」长篇推理；
  回复里注明「已按默认身份 anon-001 应用」，用户要换身份时再问。找不到 operator 标记就用 `anon-001`。
   **单画像约定**：一个 Bot 只服务一个主人（`is_operator`），`match.py` 默认只算这一个；要给多位订阅者各出清单（群广播演示）显式加 `--all-users`。
- **图片必走 OCR 脚本**：用户发海报/截图时，先跑 `python scripts/ocr_image.py --image <绝对路径> --ingest --source 海报`，
- **IM 输出用纯文本**：QQ / 企业微信 / 微信 / 飞书 / 钉钉都不渲染 Markdown。回给这些通道时不要用 `**粗体**`、`#标题`、表格分隔线；列表用「·」，强调用 emoji 或「【】」。
- **库内数据是混合来源，不要怀疑「外部进程在写」**：`data/events.json` 里同时有 ① 演示数据（`source` 含「公众号/QQ群/主办方提交」且名称是虚构的）② 真实抓取（`source` 含「学校官网」，带 `source_url`）③ 用户投递。看到新增记录先按 `source`/`source_url` 判断来源，**不要断言“有同步进程在写 data/”**——那通常就是用户自己或平台入库的。
  不要只靠「看图」猜字段；脚本内部会做多引擎识别 + 预处理，并把结果落到项目库。
- **只用 `python`，不用 `uv`**：本项目零第三方依赖。`uv run` 会先解析/创建环境（没有 pyproject 时甚至尝试下载解释器），
  是「命令迟迟不返回 / 平台一直转圈」的常见原因。文档与脚本里的示例一律写 `python ...`。
- **不乱执行**：`seed_demo.py` 会清空活动库，平台会话期间或用户没要求时不执行（有防呆，需 `--force`）。
- **UTF-8**：PowerShell 先 `chcp 65001`；读文件用 `-Encoding UTF8`；乱码不要重跑，原样贴出。
- **输出截断**：超过 40 行只回前 40 行 +「（已截断）」。

## 测试纪律
改规则就加断言；提交前跑 9 个套件（合计 182 条）：`skills/*/tests/run_tests.py` +
`tests/{qqbot,webfetch,broadcast,ical,campus_sync,ask}_test.py`。结论只贴真实输出。

## 参赛约束（Bot 形态 · 3 个自研 Skill）
- 三个 Skill 各自独立打包，解压即可跑测试；不互相 import。
- 核心流程必须能在赛事专用 YOYO Claw 里实跑，不靠描述；重启后仍可复现（幂等）。
- 可复现材料：`docs/reproduce.md`、`docs/replay-samples.md`、`evidence/test-record.md`。

## 细节去哪找
| 主题 | 文件 |
|---|---|
| 字段抽取规则 | `skills/event-ingest/references/field-rules.md` |
| 匹配与排序 | `skills/event-match/references/matching-rules.md` |
| 可信度评分 | `skills/event-verify/references/credibility-rules.md` |
| 采集规范 | `docs/crawl-howto.md`、`docs/crawl-trial.md` |
| 完整行为准则（旧版全文） | `docs/AGENTS-full.md` |

## 变更记录
- 2026-11-18：明确「只用 python 不用 uv」；合规检查新增 `uv run` 自动扫描（第 47 项）。
- 2026-11-18：精简为短版（27.5KB→约 4KB）；全文归档 `docs/AGENTS-full.md`；新增平台协作纪律四条。
