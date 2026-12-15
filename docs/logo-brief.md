# Logo 设计需求（Brief）与提示词

> 用途：交给设计师或图像生成模型时，先说清“这是什么比赛、这个作品是什么”，再给需求与提示词。
> 本文不规定具体造型（不画草图），只给**边界、气质与可用性要求**。

## 一、先讲清楚：参加的是什么比赛、作品是什么

| 项 | 内容 |
|---|---|
| 赛事 | **荣耀 × 英特尔 AI 智造创新赛** |
| 赛道 | **AI 研发赛道**（交付形态为 Bot，能力以自研 Skill 提供） |
| 作品 | **活动雷达（Campus Event Radar）**，团队名「灵枢」 |
| 一句话 | 把散在 QQ 群、公众号、学校官网、海报里的校园活动通知，归一入库后按兴趣与截止时间做**算法推送**，并能在 YOYO Claw、QQ 机器人、企业微信三处使用 |
| 交付物 | 作品说明书（Word/PDF）、3 个 Skill ZIP、演示录屏（≤3 分钟）、测试记录 |
| 作品气质 | 可信、克制、不打扰；强调“结构化”“可追溯”“不猜” |
| Logo 出现的地方 | 说明书封面、录屏片头、PPT、README 顶部、QQ/企微群头像（很小） |

**评审场景决定了 Logo 的需求**：评委先在文档里看到它，再在 3 分钟录屏里看到它，最后可能在小尺寸头像里看到它——
所以必须**小尺寸可辨认、深底浅底都能用、不依赖文字**。

## 二、需求（不是造型，是约束）

### 必须满足
1. **正方形构图**，缩到 32×32 px 仍能认出主体轮廓。
2. **纯图形可用**：不放文字（中文小字在图标里必糊）；需要品牌名时另做「图标 + 文字」横向组合。
3. **深浅底都好用**：提供反白版（深底用白图形）与单色版（纯黑/纯白剪影）。
4. **矢量优先**（SVG），位图至少 1024×1024 透明底。
5. **不出现第三方商标元素**：不得使用 HONOR、Intel 的标识、字体或专属配色做主体，避免让人误以为是官方出品。

### 气质关键词（给设计/模型的方向）
克制、可信、清晰、结构化；校园但不幼稚；技术感但不冰冷；
意象范围（任选其一，不指定具体画法）：**时间 / 提醒 / 雷达扫描 / 信息汇聚 / 通知归档**。

### 明确避免
- 不用 emoji 风格、不用 3D 玻璃拟态、不用彩虹渐变、不用大量发光。
- 不堆元素（一个主体 + 最多一个辅助符号）。
- 不用“日历上写日期数字”这类需要文字才成立的设计。

## 三、提示词（可直接用）

### 中文版（即梦 / 可灵 / 豆包 / 通义万相 / Nano Banana）
```
请为一个校园活动信息助手设计极简 App 图标（仅图形，不要文字）。
作品名：活动雷达（Campus Event Radar）；气质：可信、克制、结构化、不打扰。
意象可选：时间/提醒、雷达扫描波纹、信息汇聚、通知归档——任选其一，不要堆叠。
要求：正方形构图；一个主体符号 + 最多一个辅助元素；几何精确、线条干净；
缩到 32×32 像素仍能辨认；深色底与浅色底都能用（请同时给反白版）；
扁平矢量风，无 3D、无玻璃拟态、无发光、无噪点；
主色限两色以内（一个深色 + 一个中性色），可给一版单色剪影；
不要出现任何文字、数字、品牌标识；不使用 HONOR/Intel 的元素与配色。
输出：1024×1024，纯色或透明底。
```

### English 版（Midjourney / Flux / SDXL）
```
minimal flat app icon for a campus event information assistant, symbol only, no text.
keywords: trustworthy, restrained, structured, non-intrusive.
visual metaphor: choose ONE of — time/reminder, radar sweep arcs, information convergence, notice archiving.
requirements: square 1:1, single primary symbol plus at most one secondary element,
precise geometry, clean strokes, legible at 32px, works on dark and light backgrounds,
flat vector style, no 3D, no glassmorphism, no glow, no noise,
max two colors (one dark + one neutral), also provide a monochrome silhouette,
no text, no numbers, no third-party logos, do not use HONOR or Intel branding.
output 1024x1024, solid or transparent background --ar 1:1 --style raw
```

### 负向提示词
```
文字、数字、字母、emoji、3D、玻璃拟态、发光、彩虹渐变、噪点、复杂细节、
多个图形堆叠、照片质感、写实、二维码、地图定位针、相机镜头、第三方商标
```

## 四、验收清单（拿到图后逐条看）

| # | 检查项 | 通过标准 |
|---|---|---|
| 1 | 32px 可辨认 | 缩到 32×32 仍能看出主体轮廓 |
| 2 | 无文字 | 图标里没有任何字符 |
| 3 | 深底可用 | 深色背景上不糊、不缺边 |
| 4 | 浅底可用 | 白色背景上不消失 |
| 5 | 单色可用 | 转黑白后仍是完整剪影 |
| 6 | 无第三方元素 | 不含 HONOR/Intel 标识或配色 |
| 7 | 矢量交付 | 有 SVG 或 1024 透明 PNG |
| 8 | 与作品定位一致 | 看起来像“整理信息的工具”，不像游戏/营销号 |

## 五、交付格式建议

| 用途 | 格式 |
|---|---|
| 说明书 / PPT | SVG 或 1024×1024 透明 PNG |
| 录屏片头 | 2048×2048 PNG（大屏不发虚） |
| QQ / 企微群头像 | 方图 512×512（圆形裁切后主体居中） |
| 深色界面 | 反白版（白图形 + 透明底） |
| 单色打印 | 纯黑剪影版 |

> 现有 `assets/logo-*.svg` 是早期占位稿，可按本 Brief 的产出替换；替换时同步更新 README 顶部与说明书封面即可。
