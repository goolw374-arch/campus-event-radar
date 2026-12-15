# SETUP｜event-ingest

## 环境要求
| 项 | 要求 | 校验命令 |
|---|---|---|
| 系统 | Windows 10/11、macOS、Linux 任一 | — |
| Python | 3.11+（脚本用了 `X \| None` 语法） | `python --version` |
| uv | 推荐，免装依赖 | `uv --version` |
| 第三方依赖 | **无**（只用标准库：re/json/difflib/hashlib/argparse） | — |

没有 uv 也能跑：`python skills/event-ingest/scripts/ingest.py --help`。

## 安装步骤
1. 解压 `event-ingest.zip`，放到工作区 `skills/` 目录下（保持目录名不变）。
2. 确认能读到活动库（默认相对路径 `data/events.json`，所以**要在工作区根目录执行**）：
   ```bash
   cd campus-event-radar
   python skills/event-ingest/scripts/ingest.py --help
   ```
3. 首次使用如果没有库文件，脚本会自动创建：
   ```bash
   echo '{"version":1,"events":[]}' > data/events.json
   ```
   （跳过也行，`ingest.py` 检测到文件不存在会自己建。）

## 自检
```bash
python skills/event-ingest/tests/run_tests.py
```
预期最后两行：
```
共 44 条，全部通过。
EXIT=0
```
用例覆盖：名称归一化、全半角、主办方前缀剥离、绝对/相对日期、跨年推断、字段抽取、
加分句识别、缺字段登记 pending、双来源合并、冲突标注。

## 常见启动问题
| 现象 | 原因 | 解决 |
|---|---|---|
| `can't open file '...ingest.py'` | 不在工作区根目录执行 | `cd campus-event-radar` 后重跑 |
| `re.PatternError: bad character range` | 手改过正则，字符类里连字符位置不合法 | 把 `-` 移到字符类末尾，如 `[｜\|:：—-]` |
| 中文输出乱码（Windows 控制台） | 控制台是 GBK | 脚本已 `stdout.reconfigure(utf-8)`；仍乱码就 `chcp 65001` 或把输出重定向到文件 |
| PowerShell 里 `Get-Content` 读出来是乱码 | PowerShell 5.1 默认按 ANSI 解码 UTF-8 文件 | 用 `Get-Content -Encoding UTF8`，或直接用编辑器/Read 工具打开 |
| 日期解析成了明年 | 原文只写"12月20日"且已过期 | 这是设计行为（宁可不推也不推过期活动），核对后可用 `--now` 回溯 |

## 卸载 / 回滚
脚本只写 `data/events.json` 和 `data/events.md`，删除这两个文件即等于清空活动库；不碰系统其他位置，不写注册表。
