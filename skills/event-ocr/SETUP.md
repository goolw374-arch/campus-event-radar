# SETUP — event-ocr

## 1. 运行环境

| 项 | 要求 |
|---|---|
| Python | 3.11+（实测 3.12） |
| 依赖 | **零第三方依赖**（仅标准库）；图像预处理用到 Pillow 时自动启用，没有就跳过多遍增强 |
| 系统 | Windows 10/11（使用系统自带 OCR）；Linux/macOS 需自行装 Tesseract |

## 2. 检查 OCR 引擎

```bash
python scripts/ocr.py --list-backends
```

期望输出（Windows 默认）：

```
可用 OCR 引擎（按优先级）：windows
  windows    ✅
  tesseract  —
  paddle     —
  rapid      —
```

若 `windows` 为 `—`：打开「设置 → 时间和语言 → 语言 → 中文 → 可选功能 → OCR」安装语言包。

## 3. 第一次跑通

```bash
python scripts/ocr.py --image <你的海报.png>
```

看到「== OCR 结果（N 字）==」即为成功。

## 4. 与 event-ingest 联动（可选）

```bash
python scripts/ocr.py --image poster.png --ingest --dry-run   # 先看抽取结果
python scripts/ocr.py --image poster.png --ingest             # 确认后入库
```

独立解压本 Skill 时没有 `event-ingest`，`--ingest` 会明确报错提示，不会静默失败。

## 5. 常见问题

| 现象 | 处理 |
|---|---|
| `OCR_ENGINE_UNAVAILABLE` | 装中文 OCR 语言包（见第 2 步） |
| 识别结果乱 | 用原图，不要用二次截图；或把文字直接粘贴过来 |
| 很慢 | 设 `OCR_VARIANTS_MAX=2` 减少识别遍数 |
| 字段抽取为空 | 确认文本里有「时间/地点/截止」这类标签，或在 event-ingest 里看 `report.pending` |

## 6. 跑测试

```bash
python tests/run_tests.py
```

末尾应显示「共 N 条，全部通过。」
