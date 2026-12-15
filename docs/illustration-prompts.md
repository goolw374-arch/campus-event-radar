# 卡通分格插画提示词（亲民版）

> 用途：说明书配图 / 视频封面 / 答辩开场。风格要求：卡通、分格、轻松、不像企业宣传。

## 0. 先定角色（关键一步）

分格图最容易崩的地方是**每个格子里的机器人长得不一样**。所以先生成一张角色设定图，后面每格都引用它。

**中文**
```
角色设定图，2D 扁平卡通风格，主体是一个圆滚滚的红色小机器人吉祥物，
头顶一根短短的天线，天线顶端有个小圆点，像雷达；两只圆眼睛，表情友善、有点憨；
身体是白色椭圆，胸前有一块小小的屏幕；四肢短小。背景纯白，正面、侧面、背面三个角度并排，
线条干净，色块明快（红 #E2453C、白、暗蓝 #1E2A5A），无文字，无阴影，矢量感。
```

**English**
```
Character sheet, flat 2D cartoon style: a chubby round red robot mascot with a short antenna
ending in a small dot (radar-like), two big friendly eyes, slightly goofy smile, white oval body
with a tiny screen on its chest, stubby limbs. Pure white background, front / side / back views
side by side, clean line art, bright flat colors (red #E2453C, white, navy #1E2A5A),
no text, no shadows, vector look.
```

## 1. 主视觉：四格漫画（2×2）

**中文**
```
2×2 四格卡通漫画，扁平插画风格，柔和的校园配色，故事讲"活动信息终于不用刷群了"：
第一格：三个学生低头刷手机，屏幕上全是密密麻麻的群消息，气泡乱飞，表情有点崩溃；
第二格：其中一个学生把一条通知转发给一个圆滚滚的红色小机器人，机器人头顶天线亮起；
第三格：机器人胸前的小屏幕吐出一张整齐的活动清单卡片，卡片上有几行小横线代表文字；
第四格：三个学生笑着看手机，手机上方有一个日历图标和一个小铃铛。
角色统一（同一个红色小机器人贯穿四格），格与格之间用细黑线分隔，每格右下角留白，
画面干净、不拥挤，无文字，无水印。
```

**English**
```
A 2x2 four-panel cartoon comic, flat illustration style, soft campus color palette.
Story: "no more scrolling group chats for event info".
Panel 1: three students hunched over phones, screens full of chaotic group-chat bubbles, mildly
overwhelmed expressions. Panel 2: one student forwards a notice to a chubby round red robot;
the robot's antenna lights up. Panel 3: the robot's chest screen spits out a tidy event list card
with a few small horizontal lines as placeholder text. Panel 4: the three students smile at their
phones, a calendar icon and a small bell above the screen.
Same red robot in all panels, thin black panel borders, generous white space in each panel,
clean uncluttered composition, no text, no watermark.
```

## 2. 六格故事版（更适合讲流程）

**中文**
```
2×3 六格卡通漫画，扁平插画，白色背景，浅蓝与奶油色点缀，讲一个学生用机器人收活动：
① 群里通知刷屏；② 学生标亮一条；③ 转发给红色小机器人；④ 机器人自动整理成卡片；
⑤ 学生收到"今晚截止"的提醒；⑥ 学生在日历上打了个勾。
每格一个小场景，人物为简笔卡通学生（短发、书包），机器人形象与角色设定图一致，
格子边框细线，整体轻松、像校园社团海报，不要商务风，无文字。
```

## 3. 单张封面 / 横幅（视频缩略图用）

**中文**
```
横版 16:9 卡通插画封面，扁平风，左边三分之一是那个红色圆滚小机器人，举着一块空白清单板；
右侧是三个学生剪影/简笔人物，背景是浅色校园（教学楼轮廓、几片叶子、飘着的通知纸片），
整体明亮、俏皮，中间和右下角留出大片空白用于加标题文字，无文字，无水印。
```

## 4. 反向提示词（必须加）

```
写实照片，3D 渲染，恐怖，阴森，商务风，西装，会议室，过度复杂，脏乱，噪点，
多余手指，畸形手，扭曲的脸，模糊，文字乱码，水印，logo，签名，深色背景
```

```
photorealistic, 3d render, scary, corporate, suits, meeting room, cluttered, noisy,
extra fingers, deformed hands, distorted face, blurry, garbled text, watermark, logo,
signature, dark background
```

## 5. 参数与技巧

| 项 | 建议 |
|---|---|
| 画面比例 | 四格/六格用 **1:1** 或 **3:2**；封面用 **16:9** |
| 风格关键词 | `flat illustration`、`vector`、`line art`、`soft colors`、`campus`、`friendly` |
| 文字 | **不要在提示词里要求写中文**，AI 会写错；留白，后期用 PPT/PS 加字 |
| 一致性 | 先出角色设定图；再逐格生成（每格提示词里加"同一个红色小机器人"）；最后拼接 |
| 分格线 | 明确写 `thin black panel borders`，否则容易糊成一张大图 |
| 迭代 | 一次出 4 张，挑一张；不满意就只改"表情/拥挤度"这类单点 |

## 6. 加字方案（后期）

| 位置 | 文字 |
|---|---|
| 第 1 格 | 群里 200 条消息 |
| 第 2 格 | 挑出这一条 |
| 第 3 格 | 发给活动雷达 |
| 第 4 格 | 整理好了，还提醒截止 |

字体建议：思源黑体 / 阿里巴巴普惠体，字号大、颜色深蓝 `#1E2A5A`，不要描边。
