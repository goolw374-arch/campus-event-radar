# SETUP｜event-match

## 环境要求
| 项 | 要求 | 校验 |
|---|---|---|
| 系统 | Windows / macOS / Linux | — |
| Python | 3.11+ | `python --version` |
| uv | 推荐 | `uv --version` |
| 第三方依赖 | **无**（标准库：json/argparse/datetime/re/pathlib） | — |

## 安装与准备
1. 解压到工作区 `skills/event-match/`。
2. 准备两个输入文件（相对路径默认值，所以在 `campus-event-radar/` 下执行）：
   - `data/events.json`：活动库，由 `event-ingest` 写入。
   - `data/profiles.json`：用户偏好，数组，最小结构：
     ```json
     [
       {"user_id": "anon-001", "nickname": "小舟", "tags": ["竞赛", "AI"], "channel": "QQ私聊"}
     ]
     ```
     `tags` 填 `["全部"]` 表示不过滤；`channel` 只是给外层发送用的备注，本 Skill 不发送。
3. 冒烟测试（用自带 fixtures，不需要 event-ingest）：
   ```bash
   python skills/event-match/tests/run_tests.py
   ```
   预期最后两行：`共 14 条，全部通过。` / `EXIT=0`

## 日常两条命令
```bash
# 1) 早上先刷一遍过期
python skills/event-match/scripts/match.py --refresh-status --now $(date +%F)

# 2) 生成当天摘要与推送计划
python skills/event-match/scripts/match.py --profiles data/profiles.json \
  --out data/digests.md --plan data/push-plan.json --now $(date +%F)
```
（Windows PowerShell 下把 `$(date +%F)` 换成 `$(Get-Date -Format yyyy-MM-dd)`。）

## 常见问题
| 现象 | 原因 | 解决 |
|---|---|---|
| 某学生一条都没收到 | 标签太窄，或活动全被标 expired | 先跑 `--tag 全部` 看库里有没有 active 条目 |
| 推送里全是"待确认" | 入库时关键字段没补齐 | 回 `event-ingest` 向主办方确认后重跑，别直接群发 |
| `--days` 把想推的活动滤掉了 | 该活动截止日在窗口外 | 放大 `--days`，或去掉该参数（无截止日的活动不受 `--days` 影响） |
| 改了库但摘要没变 | 忘了去掉 `--dry-run` 之类的误用，或看的是旧 `digests.md` | 检查 `--out` 路径与文件时间戳 |
| 中文在 PowerShell 里乱码 | PS 5.1 默认按 ANSI 读 UTF-8 文件 | `Get-Content -Encoding UTF8`；脚本输出已强制 UTF-8 |

## 卸载 / 回滚
本 Skill 只在加 `--refresh-status` 时修改 `data/events.json` 的 `status` 字段，其余只写 `--out/--plan` 指定的文件。
回滚方式：用版本控制恢复 `data/events.json`，或手动把 `status` 改回 `active`。
