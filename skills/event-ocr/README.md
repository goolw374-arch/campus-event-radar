# event-ocr

## 适用场景

- 用户发来**海报 / 聊天截图 / 通知长图**，要求识别或入库；
- 网页正文过短、但含多张图片（疑似图片海报），需要先 OCR 再判断是不是活动；
- 群里转发的图片通知（带 UI 噪音、被压缩过）。

## 不适用场景

- 手写体、艺术字、竖排海报；
- 表格截图（只取文字，不还原表格结构）；
- 需要登录才能看的图片（我们不代登录）；
- 需要绕过验证码或风控的图片。

## 已知限制

1. 引擎依赖：优先 Windows 自带 OCR（零第三方依赖）；若本机装了 Tesseract / PaddleOCR / RapidOCR 会自动优先用它们。
2. 抗噪实测：干净海报 5/5 字段命中；旋转/低对比/椒盐/水印 UI/缩放压缩 5 类噪音平均 2.6/4，低对比与重度压缩最弱。
3. 识别是**多遍取优**，耗时约为单遍的 2–3 倍（可用环境变量 `OCR_VARIANTS_MAX=2` 降速）。
4. 不做字段推断：图里没有的字段一律标「待确认」。
5. 独立打包后只能识别；要入库需同时安装 `event-ingest`。

## 快速开始

```bash
python scripts/ocr.py --image ../screenshots/poster.png          # 只识别并打印
python scripts/ocr.py --image poster.png --ingest --dry-run      # 识别 + 抽字段（不写库）
python scripts/ocr.py --image poster.png --ingest                # 识别 + 入库
python scripts/ocr.py --list-backends                            # 看本机有哪些引擎
```

## 输出

```
== OCR 结果（156 字）==
活动名称：学术讲座：具身智能与机器人
讲座时间：2026年11月24日 14:30
讲座地点：磬苑校区理工楼 B201 报告厅
…
```

`--ingest` 时额外输出 event-ingest 的 `report`（added / merged / pending / rejected）。

## 测试

```bash
python tests/run_tests.py     # 10+ 条断言：引擎、归一、字段抽取、噪音鲁棒性
```

## 许可

个人学习使用许可，保留所有权利（见 LICENSE）。OCR 引擎来自操作系统或用户自行安装，遵守各自许可。
