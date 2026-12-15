# SETUP｜event-verify

## 环境要求
| 项 | 要求 | 校验命令 |
|---|---|---|
| 系统 | Windows 10/11、macOS、Linux 任一 | — |
| Python | 3.11+（脚本用了 `X \| None` 语法） | `python --version` |
| uv | 可选，免装依赖 | `uv --version` |
| 第三方依赖 | **无**（只用标准库：argparse/datetime/json/pathlib/sys） | — |

没有 uv 也能跑：`python skills/event-verify/scripts/verify.py --help`。
本 Skill **不要求任何运行时安装**：ZIP 解压即用，无网络、无登录、无后台进程。

## 安装步骤
1. 解压 `event-verify.zip`，放到工作区 `skills/` 目录下（保持目录名不变）。
2. 确认脚本能跑：
   ```bash
   python skills/event-verify/scripts/verify.py --help
   ```
3. 核验一条记录（活动库由 `event-ingest` 生成；本 Skill 只读，不要求库文件存在）：
   ```bash
   python skills/event-verify/scripts/verify.py --record skills/event-verify/tests/fixtures/record_demo_marker.json
   ```

## 自检
```bash
python skills/event-verify/tests/run_tests.py
```
预期最后两行：
```
共 15 条，全部通过。
EXIT=0
```
用例覆盖：来源类型映射、高分/低分样例、多来源差值、冲突扣分、DEMO 标记、
两类封顶、负分截断、分数可核对（reasons 之和 = score − 40）、幂等、
独立运行（临时目录内全量通过）、分档阈值、时间不自洽、三种 CLI 用法。

## 常见启动问题
| 现象 | 原因 | 解决 |
|---|---|---|
| `can't open file '...verify.py'` | 不在工作区根目录执行 | `cd` 到工作区根目录后重跑 |
| `[ERR] 活动库里没有找到…`（退出码 2） | 活动名不完全一致 | 换准确名称；或先看 `data/events.md` 里的归一化名称 |
| `[ERR] 名称「…」模糊命中 N 条`（退出码 2） | 库里有重名/近名记录 | 先用 `event-ingest` 合并去重，或换更长名称 |
| 中文输出乱码（Windows 控制台） | 控制台是 GBK | 脚本已 `stdout.reconfigure(utf-8)`；仍乱码就 `chcp 65001` 或重定向到文件 |
| 分数和预期差 15 | `deadline_iso` 早于今天但 `status=active`（时间不自洽） | 这是设计行为；先让 `event-match --refresh-status` 下架过期，或用 `--now` 回溯核对 |

## 卸载 / 回滚
本 Skill **只读**：不写任何文件、不改活动库、不删除记录。删除 `event-verify/` 目录即完成卸载，
对 `data/` 与另两个 Skill 零影响。
