# Logo 提示词（卡通·亲民·可缩小）

> 目标：一个能在 32px 头像和 A4 封面都不糊的吉祥物型 Logo。
> 关键约束：**扁平矢量、两三种颜色、无文字、透明底**。

## 为什么不能直接"生成一张好看的图"

| 常见翻车 | 后果 |
|---|---|
| 渐变、阴影、3D | 缩小后糊成一团 |
| 元素太多（日历＋铃铛＋书本＋星星） | 32px 头像看不清 |
| 带中文 | 字形必错 |
| 白底 | 放到深色背景上出现白框 |

所以下面所有提示词都强制：`flat vector, 2-3 colors, no gradient, no text, plain white/transparent background, centered, generous margin`。

---

## 1. 主 Logo（吉祥物头像）

**中文**
```
扁平矢量 Logo，主体是一个圆滚滚的红色小机器人头像，正圆形轮廓；
头顶一根短短的天线，顶端一个小圆点（像雷达）；两只圆眼睛，一只微微眯起，表情友善有点憨；
白色椭圆身体露出一小截；整体只用一个红（#E2453C）、白色、一个深蓝（#1E2A5A）描边；
纯色块，无渐变、无阴影、无立体感；正中对齐，四周留白充足；
纯白背景，无文字，无字母，无水印，像 App 图标一样简洁。
```

**English**
```
Flat vector logo: a chubby round red robot head, perfect circular silhouette, a short antenna
with a small dot on top (radar-like), two big round eyes with one slightly squinting,
friendly and a bit goofy. A sliver of white oval body underneath. Only two colors plus a navy
outline: red #E2453C, white, navy #1E2A5A. Solid shapes only — no gradient, no shadow, no 3D.
Centered with generous margin, plain white background, no text, no letters, no watermark,
as simple as an app icon.
```

## 2. 徽章版（圆形徽章，适合做头像/贴纸）

```
扁平矢量徽章 Logo，圆形外框（深蓝描边），框内是那个红色小机器人头像，
背景是浅浅的奶油色；机器人头顶天线冒出一条短短的弧线，像在"接收信号"；
只有红、奶油、深蓝三色；纯色块，无渐变，无立体；无文字；四周留白；纯白背景。
```

## 3. 横版组合（Logo + 名称，用于页眉/封面）

```
横版 Logo 组合：左侧是那个红色小机器人头像，右侧是三行等宽占位的横条（代表文字，不要写真实文字），
整体高宽比 1:3；扁平矢量，红＋深蓝＋白三色；无渐变无阴影；纯白背景；无真实文字，无水印。
```
> 说明：横条占位是故意的——真实名称由后期排版加上去，字形才可控。

## 4. 单色版（必做，用于印刷/水印）

```
同一造型的单色版本：只有深蓝色 #1E2A5A 一个颜色，纯色块，无描边细节，
适合小尺寸印刷与单色水印；纯白背景，无文字。
```

## 5. 深色底版本

```
同一造型，深蓝 #1E2A5A 背景上的版本：机器人身体保持红色与白色，天线小圆点用亮黄点缀；
纯色块，无渐变；无文字。
```

---

## 反向提示词（每次都要带）

```
写实，3D，立体，渐变，阴影，高光，玻璃质感，金属反光，复杂背景，文字，字母，中文，
水印，logo 拼贴，多个机器人，多余肢体，畸形手指，噪点，模糊，低分辨率，深色脏底
```

```
photorealistic, 3d, gradient, shadow, glossy, metallic, complex background, text, letters,
watermark, multiple robots, extra limbs, deformed hands, noise, blurry, low resolution
```

## 参数

| 项 | 建议 |
|---|---|
| 比例 | 1:1（头像）、1:3（横版） |
| 尺寸 | 1024×1024 起 |
| 背景 | 先出纯白；再用工具抠成透明 PNG |
| 颜色 | 只用 2–3 色：`#E2453C` 红、`#1E2A5A` 深蓝、白 |
| 迭代 | 一次 4 张，挑轮廓最圆的；只改单点（"眼睛更开心""天线更短"） |

## 出图后的 5 项验收（很关键）

| 检查 | 通过标准 |
|---|---|
| 32px 缩略 | 还能看出是"圆头 + 天线" |
| 去色 | 变黑白后仍能辨认 |
| 深色底 | 放到深蓝背景上不发灰、不出现白框 |
| 描边 | 最细处 ≥ 2px（1024 图下） |
| 元素数 | ≤ 3 个可识别元素（头、天线、眼睛） |

## 落地

1. 选一张 → 抠背景（透明 PNG）
2. 需要矢量：用 Inkscape「位图追踪」或 Illustrator「图像描摹」，再手工修节点
3. 输出三份：`logo-1024.png`（透明）、`logo-512.png`、`logo.svg`
4. 换掉项目里的占位图：`assets/logo-wordmark.svg`
