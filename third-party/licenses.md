# 第三方资源与许可证清单

本项目**没有引入任何第三方代码库、模型或图片字体**；本清单说明"依赖了什么、数据的授权边界在哪、还缺什么"。

## 1. 运行时依赖
| 资源 | 用途 | 来源 | 许可证 | 是否随包分发 |
|---|---|---|---|---|
| Python 标准库（`re` `json` `argparse` `datetime` `difflib` `hashlib` `pathlib` `unicodedata` `subprocess` `tempfile` `shutil` `sys`） | 字段抽取、日期归一、相似度判重、CLI、测试 | CPython | PSF License 2.0 | 否（运行环境自带） |
| `uv`（可选） | 运行脚本、隔离环境 | Astral | MIT / Apache-2.0 | 否（开发工具） |

- 没有 pip 依赖，因此**没有 `requirements.txt` / `vendor/` / 子模块**，ZIP 里不含第三方源码。
- 没有引入 LLM / NLP 库 / 爬虫框架 / OCR SDK：抽取全部走规则（可解释、离线可跑、不把学生转发的内容发给任何第三方）。

### 1.1 借鉴思路、零代码引进
| 借鉴对象 | 吸取了什么 | 落到哪里 | 是否引入依赖 |
|---|---|---|---|
| [dateparser](https://github.com/scrapinghub/dateparser)（MIT） | 中文日期解析的“词表映射 + 规则分治”思路 | `ingest.py` 的 `cn2num` / `cn_date_preprocess`（中文数字→阿拉伯） | 否，纯标准库重写 |
| [GeneralNewsExtractor](https://github.com/GeneralNewsExtractor/GeneralNewsExtractor) | 网页正文“文本/符号密度”定位思路 | `fetch_web.py` 的 `extract_main_text`（坐标点高→正文，链接多→导航） | 否，纯标准库重写 |

原则：只借鉴公开论文/开源仓库的**思路**，不复制代码；一旦将来复制了代码，必须遵其许可证并在本清单登记。

### 1.2 系统能力（非第三方依赖）

| 能力 | 来源 | 说明 |
|---|---|---|
| OCR | 使用**操作系统内置** OCR（Windows.Media.Ocr，系统自带） | 非第三方库/云服务；不引入依赖、不上传图片到外部；其他平台可用 tesseract（可选，不随本项目分发） |

## 2. 本项目自产内容的许可
| 内容 | 位置 | 许可 |
|---|---|---|
| `ingest.py` 及其文档 | `skills/event-ingest/` | 个人学习使用许可（`skills/event-ingest/LICENSE`） |
| `match.py` 及其文档 | `skills/event-match/` | 个人学习使用许可（`skills/event-match/LICENSE`） |
| `verify.py` 及其文档 | `skills/event-verify/` | 个人学习使用许可（`skills/event-verify/LICENSE`） |
| `ocr.py` 及其文档 | `skills/event-ocr/` | 个人学习使用许可（`skills/event-ocr/LICENSE`） |
| 文档、模板、测试用例 | `docs/`、`examples/`、`*/tests/`、`*/assets/` | 随仓库许可 |
| Logo（`logo-*.svg`） | `assets/` | 本项目自绘，随本项目按个人学习使用许可，无第三方素材 |

> 版权行现行写法：`活动雷达项目组（Campus Event Radar）`。共五份 LICENSE（根目录 1 份 + 四个 Skill 各 1 份），
> 内容均为「个人学习使用许可，保留所有权利」：仅供学习参考，商业使用 / 生产部署 / 再分发需作者书面许可。
> 如需具名到个人或学校组织，只改这四份 LICENSE 的版权行即可，不影响其他文件。

## 3. 数据授权边界（最容易出事的部分）
| 数据 | 位置 | 权属 | 使用方式与限制 |
|---|---|---|---|
| 虚构演示数据（4 条通知、3 位匿名用户） | `examples/`、`skills/*/tests/fixtures/` | 本项目原创 | 仅用于演示与测试；**禁止当真实活动推送** |
| 真实活动通知（用户转发 / 主办方投稿） | 运行后写入 `data/events.json` | 原通知的著作权属于撰写方与主办方 | ① 只抽取事实字段，不整篇转载；② `source / source_url` 保留出处以便回源核对；③ 主办方要求撤回时改 `status=cancelled`，不物理删除 |
| 学生兴趣偏好 | `data/profiles.json` | 学生本人 | 只存匿名 `user_id` + 标签；不存手机号、学号、姓名；学生可随时要求清除 |
| 公开公众号 / 抖音链接 | `data/sources.json` 的 `subscribed_official_accounts` | 各账号运营方 | **只读用户主动提供的公开页面**；`fetch_policy.auto_login=false`、`crawl_unauthorized=false` 为硬约束，不绕过登录、不撞风控 |

## 4. 未使用（明确列出，避免误解）
- 未使用任何字体、图标、图片素材；推送文案里的 ⏱📍 等符号是 Unicode 文本字符，不引入图片字体。
- 未使用第三方模板；文档结构参照评审要求自建。
- 未收集埋点或行为数据；`push-plan.json` 只记录"该发给谁、发什么、为什么发"，发送状态由外层通道自己维护。

## 5. 若以后引入外部能力，请回来补这张表
需要登记的字段：名称 / 版本 / 用途 / 许可证 / 是否随 ZIP 分发 / 许可证全文放置位置（建议 `third-party/notices/`）。
触发场景举例：海报 OCR SDK、公众号 RSS 抓取库、QQ 或企业微信发送 SDK、向量检索做相似度合并。

## 6. 结构与写法参考（交付形式对齐）
本次文档结构对齐（SKILL.md 四段式、README 三段式、A 维对照表、对话实录字段）借鉴了通用写法，只借结构与写法：

| 参考对象 | 借鉴了什么 | 没有做什么 |
|---|---|---|
| 通用 Agent Skill 规范（SKILL.md 四段式） | 「边界 / 步骤 / 成功证据 / 失败处理」的文档框架 | 未复制任何文本或代码，未引入依赖，未改动能力 |
| 通用 Skill 目录组织惯例 | `references/ scripts/ assets/ tests/` 分层命名 | 同上 |
| dateparser（§1.1 已登记） | 中文数字日期解析的思路 | 纯标准库重写，零依赖、零代码复制 |
| GeneralNewsExtractor（§1.1 已登记） | 网页正文“文本/符号密度”定位思路 | 纯标准库重写，零依赖、零代码复制 |
| record-linkage / Great Expectations（思路参考） | record-linkage 的多来源一致性加权打分思路、Great Expectations 的"逐项断言 + 阈值分档"呈现思路；落到 `skills/event-verify/scripts/verify.py` 的 8 项特征加权评分与逐项 reasons | 零依赖、零代码复制，纯标准库重写 |
