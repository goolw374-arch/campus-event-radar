# 活动雷达（Campus Event Radar）

把散在公众号、QQ 群、海报、口述里的校园活动通知，归一成一份可排序、可追溯的活动库，再按兴趣标签和报名截止推给可能感兴趣的人。

三条贯穿全流程的硬规则：**缺字段标「待确认」不猜** ｜ **多来源冲突并列呈现不裁决** ｜ **过期或被报错就不推送**。

> **使用声明**
>
> 本仓库是个人学习与技术研究项目，公开只为交流参考，**不是可自由使用的开源项目**。
> 未经作者书面许可，不得商业使用、不得部署为实际运行的服务、不得二次分发或改头换面后作为课程作业 / 毕业设计等署名成果提交。
> 全文见 [`LICENSE`](LICENSE)；确有需要请联系作者：3201344892@qq.com

## 四个 Skill

| Skill | 作用 |
|---|---|
| `event-ingest` | 脱敏、类型判定、字段抽取、日期归一、去重合并 |
| `event-match` | 召回、五因子精排、频控、生命周期归档 |
| `event-verify` | 可信度核验：证据强度评分 + 逐项理由，不判真伪 |
| `event-ocr` | 海报/截图识别，多版本预处理提升鲁棒性 |

每个 Skill 目录都是自足的：`SKILL.md`（触发条件与步骤）、`README.md`、`SETUP.md`、`docs/`、`references/`、`scripts/`、`tests/`。

## 快速开始

Python 3.11+，**零第三方依赖**（`event-ocr` 的增强预处理可选装 Pillow），不联网、不登录。

```bash
# 端到端演示：4 条虚构通知 → 归一 → 合并去重 → 每人一份摘要
python examples/run_demo.py

# 四个 Skill 的评测
python skills/event-ingest/tests/run_tests.py
python skills/event-match/tests/run_tests.py
python skills/event-verify/tests/run_tests.py
python skills/event-ocr/tests/run_tests.py

# 接入层：QQ 机器人 / 网页采集 / 群广播
python tests/qqbot_test.py
python tests/webfetch_test.py
python tests/broadcast_test.py
```

实测 7 个套件 178 条断言全绿。

## 收一条通知

```bash
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号 --dry-run   # 先看
python skills/event-ingest/scripts/ingest.py --input raw.txt --source 公众号            # 再入库
```

看 `report`：`merged` 正常；`conflicts` 转成一句追问；`pending` 里有 `deadline` 先别推；`rejected` 回问用户。

## 采集公开网页

把单条通知的**详情页 URL** 传给 `--url`，先用 `--dry-run` 核对标题和报名截止日期。首页、栏目页不作为单条活动入库。仅当静态列表中直接给出了详情链接时才使用 `--list-url`，详见[采集规范](docs/crawl-howto.md)。

```bash
python scripts/fetch_web.py --url "https://example.edu.cn/info/1026/6504.htm" --dry-run
```

例如，“报名截止时间另行通知，讲座将于 11 月 30 日举行”会把报名截止标为待确认，讲座日期不会用来填补它。

## 目录

```
campus-event-radar/
├── AGENTS.md / SOUL.md / YOYO.md   # 行为准则、语气人格、命令与验收
├── skills/                          # 四个自研 Skill
├── scripts/                         # 采集、递送、日历、打包等工具
├── examples/                        # 虚构演示数据 + run_demo.py
├── data/                            # 运行时数据（活动库、画像、来源）
├── docs/                            # 设计说明、抓取规范、集成文档
├── evidence/                        # 测试记录与开发日志
├── LICENSE                          # 个人学习使用许可（保留所有权利）
└── third-party/                     # 第三方依赖许可清单
```

## 不做什么

- 不代登录教务、第二课堂等账号系统，不代报名、不代缴费；
- 不整站爬取、不爬未授权平台，只处理用户给出的内容或公开详情页；
- 不推断报名截止，抽不到就写「待确认」；
- 不评价活动值不值得去，只给客观条件与匹配度；
- 不物理删除过期活动，改为 `status=expired`，历史仍可查。

## 已知限制

- 抽取靠规则不靠模型：纯海报、纯口语长文命中率会下降，此时人工补字段更靠谱；
- 相对时间只认 今天/明天/后天/周X/下周X，「月底」「考前一周」留待确认；
- 截止时间按天粒度判断，当天截止且时刻已过的活动需要人工确认；
- 单库整文件读写，不支持多人同时投稿。

## 许可

**个人学习使用许可，保留所有权利**（All Rights Reserved）。仅供阅读、学习与个人参考；
商业使用、生产部署、再分发、替换署名均需作者事先书面许可，详见 `LICENSE`。

第三方依赖（如可选安装的 Pillow、系统自带 OCR）各自遵循其原有许可，清单见 `third-party/licenses.md`。

授权咨询与其他事宜：3201344892@qq.com
