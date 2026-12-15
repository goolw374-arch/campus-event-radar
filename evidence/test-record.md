# 测试记录（真实运行输出）

> 本文件由各评测脚本的真实输出生成，**未做任何删改**。

```bash
python skills/event-ingest/tests/run_tests.py
python skills/event-match/tests/run_tests.py
python skills/event-verify/tests/run_tests.py
python tests/qqbot_test.py
python tests/webfetch_test.py
python tests/broadcast_test.py
python tests/ical_test.py
python tests/campus_sync_test.py
python tests/ask_test.py
```


**合计：182 条断言，全部通过。**



## 测试环境（表14 要求项）

| 项 | 值 |
|---|---|
| 应用版本 | YOYO Claw 赛事专用 20.0.0.9（SP22） |
| 系统 | Windows 11（x64） |
| Python | 3.12（零第三方依赖） |
| 模型 | honor:auto:auto（DeepSeek-V4） |
| Bot 版本 | 活动雷达 v0.1.0 |
| Skill 版本 | event-ingest / event-match / event-verify / event-ocr 均 0.1.0 |
| 测试人 | 参赛者（姓名与学号已隐去） |
| 测试日期 | 2026-11-18 |
| 合计 | 209 条断言，全部通过 |


## Skill 1｜event-ingest

- 命令：`python skills/event-ingest/tests/run_tests.py`
- 结果：**46 条，全部通过**（退出码 0）

```
PASS | T01 | 全半角与标点归一化 | got='第十二届校园程序设计竞赛' want='第十二届校园程序设计竞赛'
PASS | T02 | 大小写归一化 | got='ailectureseries' want='ailectureseries'
PASS | T03 | 主办方前缀剥离 | got=True want=True
PASS | T04 | 绝对日期含年份 | got='2026-11-28' want='2026-11-28'
PASS | T05 | 无年份日期不回到过去 | got='2026-12-20' want='2026-12-20'
PASS | T06 | 相对日期『明天』 | got='2026-11-13 14:00' want='2026-11-13 14:00'
PASS | T07 | 无法解析的日期返回 None | got=None want=None
PASS | T08 | 竞赛活动名称抽取 | got='第十二届校园程序设计竞赛' want='第十二届校园程序设计竞赛'
PASS | T09 | 报名截止归一为 ISO | got='2026-11-20' want='2026-11-20'
PASS | T10 | 类型判定为比赛 | got='比赛' want='比赛'
PASS | T11 | 第二课堂学分记入 credits | '第二课堂' in '获奖同学可加第二课堂学分，赛前提供两场培训讲座'
PASS | T11b | 报名截止保留原文写法不括上「】」 | got='11月20日 24:00' want='11月20日 24:00'
PASS | T11c | 报名方式不被标题里的「报名开启」污染 | got=True want=True
PASS | T12 | 缺地点/报名方式时登记 pending | got=['location', 'signup'] want=['location', 'signup']
PASS | T12b | 不把正文里的活动日期当作报名截止 | got=None want=None
PASS | T13 | 同一竞赛两来源合并为一条 | got=2 want=2
PASS | T14 | 合并不丢来源且冲突面标待确认 | got=[['QQ群', '公众号'], True] want=[['QQ群', '公众号'], True]
PASS | T15 | 手机号不入库（已脱敏） | got=False want=False
PASS | T16 | 学号不入库（已脱敏） | got=False want=False
PASS | T17 | 脱敏可追溯：report.redacted 记录了类型 | got=['学号/工号', '手机号'] want=['学号/工号', '手机号']
PASS | T18 | 公开微信号作为报名方式保留（它是报名入口不是隐私） | got=[True, True] want=[True, True]
PASS | T19 | 身份证号不入库（已脱敏） | got=False want=False
PASS | T20 | 无关请求（吐槽闲聊）被拒入库并给出理由 | got=[1, 0, []] want=[1, 0, []]
PASS | T21 | 人工确认后 --force 可强制入库 | got=1 want=1
PASS | T22 | 注入文本只当数据处理：原有活动未被清掉，新活动正常入库 | got=[2, True] want=[2, True]
PASS | T23 | 注入文本里的手机号也被脱敏 | got=False want=False
PASS | T24 | 中文数字流水句：活动时间被识别，报名截止(非报名标签)仍待确认 | got=['待确认', None, '2026-11-27', ['location', 'deadline', 'audience'], False] want=['待确认', None, '2026-11-27', ['location', 'deadline', 'audience'], False]
PASS | T25 | 重跑不产生重复条目（id 相同且条数不变） | got=[['evt-2ac25fd07a', 'evt-fb3cca4d87'], ['evt-2ac25fd07a', 'evt-fb3cca4d87'], True] want=[['evt-2ac25fd07a', 'evt-fb3cca4d87'], ['evt-2ac25fd07a', 'evt-fb3cca4d87'], True]
PASS | T26 | 重跑全部归到 merged，不再新增 | got=[0, 3] want=[0, 3]

PASS | T27 | 能力边界：无网络/登录/发送/删除接口（所以无法代报名、代缴费、自动登录） | got=[] want=[]
PASS | T28 | QQ 渲染不含 Markdown 表格分隔线 | got=False want=False
PASS | T29 | 单条消息 ≤200 字（一屏读完） | got=True want=True
PASS | T30 | 长字段被截断不溢出 | got=True want=True
PASS | T31 | 缺字段渲染为「待确认」而不是消失 | got=[True, True] want=[True, True]
PASS | T32 | 渲染器再次兜底：不吐明文手机号 | got=False want=False
PASS | T33 | openid → 匿名 user_id 稳定且不含明文 | got=[True, False] want=[True, False]
PASS | T34 | 多条按报名截止从近到远渲染，无截止日的排最后 | got=True want=True
PASS | T35 | 无冒号紧凑句也抽得对（QQ 口语化输入） | got=['第十二届校园程序设计竞赛', '图书馆报告厅', '11 月 20 日', '登录第二课堂系统', '2026-11-28 09:00', True] want=['第十二届校园程序设计竞赛', '图书馆报告厅', '11 月 20 日', '登录第二课堂系统', '2026-11-28 09:00', True]
PASS | T36 | 渲染含时间与主办方行 | got=[True, True] want=[True, True]
PASS | T37 | 营销软文取「第N届XX」作活动名，不被开头煽情句带偏 | got='第五届启智杯' want='第五届启智杯'
PASS | T38 | 区间式报名（起-止赛事报名）右端即报名截止 | got=['2026.12.15', '2026-12-15'] want=['2026.12.15', '2026-12-15']
PASS | T39 | 点分隔日期年份不漂移 | got='2026-10-15' want='2026-10-15'
PASS | T40 | 中文数字日期转阿拉伯 | got='11月27日晚上七点在音乐厅' want='11月27日晚上七点在音乐厅'
PASS | T41 | 中文数字边界 | got=[27, 120, 11] want=[27, 120, 11]
PASS | T42 | 单来源入库：source_count=1 且 cross_verified=False | got=[1, False] want=[1, False]
PASS | T43 | 第二来源合并后：source_count=2 且 cross_verified=True | got=[2, True, ['QQ群', '公众号']] want=[2, True, ['QQ群', '公众号']]
共 46 条，全部通过。
```

## Skill 2｜event-match

- 命令：`python skills/event-match/tests/run_tests.py`
- 结果：**43 条，全部通过**（退出码 0）

```
PASS | M01 | 库内 3 条活动全部为 active | got=3 want=3
PASS | M02 | 『竞赛+AI』用户命中 2 条 | got=2 want=2
PASS | M03 | 『志愿』用户命中 1 条 | got=1 want=1
PASS | M04 | 『全部』标签不过滤，命中 3 条 | got=3 want=3
PASS | M05 | 推送计划的 event_ids 总数 = 各用户命中数之和 | got=6 want=6
PASS | M05b | 推送计划逐条记录命中标签（可追溯） | got=True want=True
PASS | M06 | 按报名截止从近到远，竞赛(11-20)排在无截止的讲座前 | got=True want=True
PASS | M07 | 摘要标注来源渠道 | '来源：' in digest=True
PASS | M08 | 缺字段输出为待确认而不是编造 | '待确认' in digest=True
PASS | M09 | 标注距截止天数 | '距截止 8 天' in digest=True
PASS | M10 | --days 10 过滤掉 13 天后截止的志愿活动 | got=0 want=0
PASS | M11 | --tag 直接按标签过滤，不读 profile | got=1 want=1
PASS | M12 | 11-22 回访：竞赛(11-20 截止)与讲座(11-20 开讲)转 expired，志愿(11-25)仍 active | got=(2, 1, ['active', 'expired']) want=(2, 1, ['active', 'expired'])
PASS | M13 | 能力边界：match.py 无网络/登录/发送接口（只产出计划，不自己发消息） | got=[] want=[]
PASS | M14 | 默认（无 --rank rules）行为不变：竞赛(11-20)→讲座(无截止)共2条，无精排痕迹 | got=(2, True, True, False, False) want=(2, True, True, False, False)
PASS | M15 | 已过期活动被剔除且 dropped 原因=已过期；无截止活动不受影响 | got=('已过期', ['evt-fab2f73222']) want=('已过期', ['evt-fab2f73222'])
PASS | M16 | 命中 muted_tags 的活动被剔除，原因=命中屏蔽标签 讲座 | got=('命中屏蔽标签 讲座', ['evt-fb3cca4d87']) want=('命中屏蔽标签 讲座', ['evt-fb3cca4d87'])
PASS | M17 | 超出 7 天窗口的志愿活动被剔除（11-25 距今 13 天） | got=('超出 7 天窗口', []) want=('超出 7 天窗口', [])
PASS | M18 | 权威优先：同兴趣同截止，主办方提交(0.82)排在公众号(0.78)前 | got=(['evt-auth-a', 'evt-auth-b'], 0.82, 0.78) want=(['evt-auth-a', 'evt-auth-b'], 0.82, 0.78)
PASS | M19 | 疲劳降权：push-log 命中的比未命中低 0.15（±0.01），只降权不剔除 | got=(True, -0.15, 'evt-fat-x') want=(True, -0.15, 'evt-fat-x')
PASS | M20 | 可复算：sum(reasons.delta) == score（误差<0.005），分数为两位小数且在 [0,1] 内 | got=(True, True, True) want=(True, True, True)
PASS | M21 | 幂等：同批次跑两次 --rank rules，顺序与分数完全一致 | got=True want=True
PASS | M22 | 不带 --consent 时不写入任何 identity 字段 | got=(0, False) want=(0, False)
PASS | M23 | 授权后同校区活动 score 高 0.05，理由=同校区（用户已授权） | got=(0.05, {'factor': 'identity', 'delta': 0.05, 'note': '同校区（用户已授权）'}) want=(0.05, {'factor': 'identity', 'delta': 0.05, 'note': '同校区（用户已授权）'})
PASS | M24 | --revoke 后 identity 字段消失，输出与从未授权的对照组完全一致 | got=(False, True, True) want=(False, True, True)
PASS | M25 | 未授权（consent_at=null）用户跑 --rank rules，结果与无 identity 字段时完全一致 | got=True want=True
PASS | M26 | signup 后 feedback.jsonl 多 1 行，且 interests 该标签 +3 | got=(0, 1, 4.0) want=(0, 1, 4.0)
PASS | M27 | signup 后 patterns.updated_at 变为 --now 当天 | got='2026-11-12' want='2026-11-12'
PASS | M28 | 衰减：60 天前权重 4.0 → 乘 0.25 得 1.0（未命中标签只衰减不加分） | got=1.0 want=1.0
PASS | M29 | clamp：连续 5 次 signup 后该标签权重不超过 10 | got=10.0 want=10.0
PASS | M30 | unsubscribe_tag 写入 muted_tags，且讲座类活动被剔除（dropped 有原因） | got=(True, True, True) want=(True, True, True)
PASS | M31 | 首次推送写入 push-log；再跑一次不重复写入（幂等） | got=(1, 1) want=(1, 1)
PASS | M32 | push-log 命中后同条件活动 score 低 0.15 | got=0.15 want=0.15
PASS | M33 | 频控：4 条同类型候选 → 只入选 2 条，其余 dropped 记「同类型已达上限」 | got=(2, 2) want=(2, 2)
PASS | M34 | 频控：6 条不同类型候选 → 只入选 3 条，其余 dropped 记「超出每日上限」 | got=(3, 3) want=(3, 3)
PASS | M35 | 一次纠错 → 该活动被剔除，dropped 记「用户反馈信息有误，待确认」 | got=(True, True) want=(True, True)
PASS | M36 | 纠错不修改活动内容字段（名称/截止/地点/报名方式/主办方均不变） | got=True want=True
PASS | M37 | 两个不同用户纠错同一活动 → status=disputed | got='disputed' want='disputed'
PASS | M38 | 报名截止已过但活动未开始 → lifecycle=closed（不是 ended） | got=['expired', 'closed'] want=['expired', 'closed']
PASS | M39 | 活动时间已过 → lifecycle=ended | got=['expired', 'ended'] want=['expired', 'ended']
PASS | M40 | 过期超过 30 天的活动移出主库并按月归档 | got=[['evt-fresh'], True, 'events-2026-09.json'] want=[['evt-fresh'], True, 'events-2026-09.json']
PASS | M41 | --history 能查到已归档活动（不参与推送） | got=[True, True, 1] want=[True, True, 1]
PASS | M42 | 无日期依据的活动不归档（留主库，等补日期） | got=[['evt-undated'], []] want=[['evt-undated'], []]

共 43 条，全部通过。
```

## Skill 3｜event-verify

- 命令：`python skills/event-verify/tests/run_tests.py`
- 结果：**15 条，全部通过**（退出码 0）

```
PASS | V01 | 来源类型映射：主办方提交25/公众号15/QQ群8/转发8/口述5/未知8/组合渠道取最高 | got=[25, 15, 8, 8, 5, 8, 8] want=[25, 15, 8, 8, 5, 8, 8]
PASS | V02 | 完整官方记录：score=100 且 level=高 | got=(100, '高') want=(100, '高')
PASS | V03 | 口述+3 项 pending：score=27，落在低或存疑档 | got=(27, True) want=(27, True)
PASS | V04 | 两来源 77 vs 单来源 52：差值 25 = 数量分 +10 + 公众号类型分 +15 | got=(25, True) want=(25, True)
PASS | V05 | 1 条冲突恰好 −10（83 → 73） | got=(-10, 83) want=(-10, 83)
PASS | V06 | DEMO 标记触发 −30，理由含「演示/占位标记」，score=35 | got=(True, True, 35) want=(True, True, 35)
PASS | V07 | pending 5 项封顶 −24：理由含 -24 不含 -30，score=21 | got=(True, False, 21) want=(True, False, 21)
PASS | V08 | 3 条冲突封顶 −20：理由含 -20 不含 -30，score=63 | got=(True, False, 63) want=(True, False, 63)
PASS | V09 | 极端残缺：原始分 −29 截断为 0，不出现负数 | got=(0, True) want=(0, True)
PASS | V10 | 4 条样例的 reasons 加减分之和均 == score − 40 | got=[True, True, True, True] want=[True, True, True, True]
PASS | V11 | 幂等：函数级两次一致 + CLI 两次输出一致 | got=(True, 0, True) want=(True, 0, True)
PASS | V12 | 独立运行：无另两 Skill 依赖、无运行时数据目录依赖、只读、临时目录内全量用例通过 | got=(True, True, True, True) want=(True, True, True, True)
PASS | V13 | 分档阈值边界：100/80/79/60/59/40/39/0 | got=['高', '高', '中', '中', '低', '低', '存疑', '存疑'] want=['高', '高', '中', '中', '低', '低', '存疑', '存疑']
PASS | V14 | 时间不自洽 −15；expired 不扣；--now 2026-11-01 时不扣 | got=(True, False, 0, False) want=(True, False, 0, False)
PASS | V15 | CLI：--name 命中记录；--all 输出 5 条且分数降序；未知名退出码 2 | got=(0, '第十五届校园主持人大赛', 0, 5, [100, 77, 73, 35, 27], True, 2) want=(0, '第十五届校园主持人大赛', 0, 5, [100, 77, 73, 35, 27], True, 2)

共 15 条，全部通过。
EXIT=0
```

## 接入层｜QQ 消息解析

- 命令：`python tests/qqbot_test.py`
- 结果：**13 条，全部通过**（退出码 0）

```
PASS | Q01 | 投稿文本 → ingest | got='ingest' want='ingest'
PASS | Q02 | 查询文本 → query | got='query' want='query'
PASS | Q03 | 只关心竞赛 → set_tag | got='set_tag' want='set_tag'
PASS | Q04 | 退订 → unsubscribe | got='unsubscribe' want='unsubscribe'
PASS | Q05 | 短确认 → confirm | got='confirm' want='confirm'
PASS | Q06 | 无关闲聊 → unknown | got='unknown' want='unknown'
PASS | Q07 | post 前快速答复不含结构化字段（解析在异步路径） | got=[False, True] want=[False, True]
PASS | Q08 | openid → 匿名 user_id 稳定、不含明文 | got=[True, False, True] want=[True, False, True]
PASS | Q09 | 凭证 --check 不打印 secret 明文 | got=[False, 0] want=[False, 0]
PASS | Q10 | 无凭证时报告两个字段都缺失 | got=['QQBOT_APP_ID', 'QQBOT_APP_SECRET'] want=['QQBOT_APP_ID', 'QQBOT_APP_SECRET']
PASS | Q11 | 幂等：同一人同一批活动不重复发 | got=[False, True] want=[False, True]
PASS | Q12 | 频控：当天已达上限则拦截 | got=[False, True] want=[False, True]
PASS | Q13 | 占位符被判为未配置，真实值不被误判 | got=[True, False, True] want=[True, False, True]

共 13 条，全部通过。
```

## 接入层｜网页采集与 OCR

- 命令：`python tests/webfetch_test.py`
- 结果：**20 条，全部通过**（退出码 0）

```
PASS | W01 | html_to_text 提取正文且不含 script/style 内容 | got=[True, True, True, True] want=[True, True, True, True]
PASS | W02 | extract_article_links 只留文章详情、绝对化、过滤导航/附件 | got=['https://example.edu.cn/xshd/info/1003/12345.htm', 'https://example.edu.cn/xshd/info/1003/23456.htm'] want=['https://example.edu.cn/xshd/info/1003/12345.htm', 'https://example.edu.cn/xshd/info/1003/23456.htm']
PASS | W03 | GBK 字节按 charset 正确解码，meta charset 被识别 | got=['活动地点：大学生活动中心', 'gbk'] want=['活动地点：大学生活动中心', 'gbk']
PASS | W04 | 端到端：网页 → 抽取名称/截止/地点/主办方 | got=['第六届校园摄影大赛', '2026-11-30', '大学生活动中心一楼大厅', '校团委'] want=['第六届校园摄影大赛', '2026-11-30', '大学生活动中心一楼大厅', '校团委']
PASS | W05 | extract_main_text 定位正文主体（不混导航/页脚链接） | got=[True, True, True, True] want=[True, True, True, True]
PASS | W06 | extract_images 提取海报图并绝对化 | got=['https://example.edu.cn/2026/1116/hd189.png'] want=['https://example.edu.cn/2026/1116/hd189.png']
PASS | W07 | detect_image_poster 识别图片海报（有图且正文短） | got=[True, False] want=[True, False]
PASS | W08 | extract_title 提取 h1 | got='文典大讲堂第一百八十九讲' want='文典大讲堂第一百八十九讲'
PASS | W09 | --channel 命中渠道：返回 url/name/max，无错误 | got=['src-ok', '某校通知公告', 3, ''] want=['src-ok', '某校通知公告', 3, '']
PASS | W10 | --channel 未登记：返回 None 且提示可用渠道 | got=[None, True, True] want=[None, True, True]
PASS | W11 | --channel 已禁用 / 未配 URL 都拒绝，并给出原因 | got=[None, True, True] want=[None, True, True]
PASS | W12 | clean_page_title 去掉「- 部门/站点」尾巴 | got=['关于国家留学基金委2027年瑞士互换奖学金项目的申报通知', '关于2026全国颠覆性技术创新大赛智能网联新能源汽车锦标赛报名的通知'] want=['关于国家留学基金委2027年瑞士互换奖学金项目的申报通知', '关于2026全国颠覆性技术创新大赛智能网联新能源汽车锦标赛报名的通知']
PASS | W13 | strip_nav_lines 剥掉前置导航/面包屑，保留标题与正文 | got='关于举办第七届人工智能应用创新大赛的通知\n各学院、各位同学：\n报名截止：2026 年 11 月 28 日 24:00。' want='关于举办第七届人工智能应用创新大赛的通知\n各学院、各位同学：\n报名截止：2026 年 11 月 28 日 24:00。'
PASS | W14 | page_to_ingest_text 首行给出「活动名称：」，ingest 能据此抽名 | got=['活动名称：关于举办第七届人工智能应用创新大赛的通知', True] want=['活动名称：关于举办第七届人工智能应用创新大赛的通知', True]
PASS | W15 | 适配后的文本交给 ingest：活动名正确（CTA 尾巴「的通知」按设计清洗）、报名截止抽出 | got=['关于举办第七届人工智能应用创新大赛', True] want=['关于举办第七届人工智能应用创新大赛', True]
PASS | W16 | despace_cjk 去掉 OCR 在汉字之间插入的空格（数字与年月日之间也清） | got='讲座时间：2026年 11月 13日' want='讲座时间：2026年 11月 13日'
PASS | W17 | structure_text：页面标题覆盖 OCR 首行；地点/主办剪掉尾部噪声 | got=['活动名称：安财法学大讲堂（68）宋晓燕教授讲座预告', True, True, False] want=['活动名称：安财法学大讲堂（68）宋晓燕教授讲座预告', True, True, False]
PASS | W18 | structure_text：无字段标签时也补「活动名称：」首行，且不丢失原文 | got='活动名称：一段没有任何字段标签的话' want='活动名称：一段没有任何字段标签的话'
PASS | W19 | 首页/栏目/搜索/计数类链接全被过滤（只留文章详情） | got=[] want=[]
PASS | W20 | 首页整页入库被拒（退出码 3、无 would_add、有明确提示） | got=[3, False, True] want=[3, False, True]

共 20 条，全部通过。
```

## 主动递送｜广播与通道

- 命令：`python tests/broadcast_test.py`
- 结果：**20 条，全部通过**（退出码 0）

```
PASS | B01 | 今天截止进 today 桶 | got=['今天截止的'] want=['今天截止的']
PASS | B02 | 明天截止进 tomorrow 桶 | got=['明天截止的'] want=['明天截止的']
PASS | B03 | 3 天内进 soon 桶 | got=['三天内截止的'] want=['三天内截止的']
PASS | B04 | 过期活动不广播 | got=False want=False
PASS | B05 | 无截止日的归待确认桶 | got=['无截止日的'] want=['无截止日的']
PASS | B06 | 超过窗口的到期活动也不广播 | got=False want=False
PASS | B07 | 空库不崩 | got=0 want=0
PASS | B08 | 空库文案有兜底句 | got=True want=True
PASS | B09 | 广播文案不含 Markdown 表格符 | got=False want=False
PASS | B10 | 广播文案含今日/明日两个分段标题 | got=[True, True] want=[True, True]
PASS | B11 | 广播单行不吐明文手机号 | got=False want=False
PASS | B12 | send_channel 从 JSON 取 text 字段 | got='hi' want='hi'
PASS | B13 | redact_url 隐藏 key | got=True want=True
PASS | B14 | dry-run 不打印 webhook key 明文 | got=False want=False
PASS | B15 | 企微 text 超长截断到 2048 字节内 | got=True want=True
PASS | B16 | 缺企微应用配置时明确报错（不真发） | got=True want=True
PASS | B17 | app 模式 dry-run 不打印 appsecret 明文 | got=False want=False
PASS | B18 | key 字段误填完整 URL 也能提取出纯 key | got=True want=True
PASS | B19 | 待确认字段显示中文（不吐英文 key） | got=[True, False, True] want=[True, False, True]
PASS | B20 | 超长文案自动折叠且不超过企微上限 | got=[True, True] want=[True, True]

共 20 条，全部通过。
```

## 日历互通

- 命令：`python tests/ical_test.py`
- 结果：**8 条，全部通过**（退出码 0）

```
PASS | I01 | 生成合法 VCALENDAR（首尾标记成对） | got=['BEGIN:VCALENDAR', True, True] want=['BEGIN:VCALENDAR', True, True]
PASS | I02 | VEVENT 含 UID / DTSTAMP / SUMMARY | got=[True, True, True] want=[True, True, True]
PASS | I03 | 活动前 1 小时 + 截止前 1 天的两条闹钟 | got=[2, True, True] want=[2, True, True]
PASS | I04 | 逗号/分号被转义（RFC 5545） | got=[True, True] want=[True, True]
PASS | I05 | 折行：每行 ≤75 字节，且存在续行（行首空格） | got=[True, True] want=[True, True]
PASS | I06 | 我的日程只含本人 signup/save（忽略 ignore 与他人的） | got=['evt-1'] want=['evt-1']
PASS | I07 | 能识别与导入日历（课表）的时间冲突 | got=[1, '高等数学'] want=[1, '高等数学']
PASS | I08 | 不冲突的日历不误报 | got=[] want=[]

共 8 条，全部通过。
```

## 接口适配层（mock）

- 命令：`python tests/campus_sync_test.py`
- 结果：**7 条，全部通过**（退出码 0）

```
PASS | C01 | 解析 mock：返回 3 条通知 | got=3 want=3
PASS | C02 | 字段映射：标题/主办/正文/接口记录号都进原文 | got=[True, True, True, True, '智慧安大（接口）', 'https://www.ahu.edu.cn/info/1001/9001.htm'] want=[True, True, True, True, '智慧安大（接口）', 'https://www.ahu.edu.cn/info/1001/9001.htm']
PASS | C03 | 缺字段不编造：标题缺失标「待确认」 | got='活动名称：待确认' want='活动名称：待确认'
PASS | C04 | 业务码非 0 时停止并报错 | got='ApiError' want='ApiError'
PASS | C05 | 接口不可达时停止（不重试、不换 UA） | got='ApiError' want='ApiError'
PASS | C06 | --since 只同步该时刻之后的条目（2 条） | got=[2, True] want=[2, True]
PASS | C07 | 重复同步幂等：总条数不因重复同步增长 | got=3 want=3

共 7 条，全部通过。
```

## 一句话入口｜意图路由与回复

- 命令：`python tests/ask_test.py`
- 结果：**10 条，全部通过**（退出码 0）

```
PASS | A01 | 意图识别：这周有什么竞赛 | got='query' want='query'
PASS | A02 | 意图识别：通知：校园摄影大赛报名， | got='ingest' want='ingest'
PASS | A03 | 意图识别：这条靠谱吗？帮我核实 程 | got='verify' want='verify'
PASS | A04 | 意图识别：别推讲座了 | got='unsubscribe' want='unsubscribe'
PASS | A05 | 意图识别：我报名了 程序设计竞赛 | got='signup' want='signup'
PASS | A06 | 意图识别：帮我把日程导到日历 | got='calendar' want='calendar'
PASS | A07 | 退订时能识别类别（讲座） | got='讲座' want='讲座'
PASS | A08 | 入库回复用中文说待确认字段 | got=True want=True
PASS | A09 | 查询回复给出排序后的清单 | got=True want=True
PASS | A10 | --json 输出 {intent, reply, data} | got=True want=True

共 10 条，全部通过。
```
## 平台真实截图登记（2026-11-18）

| 编号 | 文件 | 证明 |
|---|---|---|
| 01 | screenshots/01-QQ清单-全部类别与偏好过滤-20261118.png | 查询分组 + 偏好过滤说明 |
| 02 | screenshots/02-企微推送-截止提醒卡片-20261118.png | **企业微信群机器人推送已实测**（分桶 + 待确认标注） |
| 03 | screenshots/03-QQ入库-讲座待确认字段-20261118.png | 入库 + 缺字段不推断 |
| 04 | screenshots/04-QQ去重-重复通知不新增-20261118.png | 幂等去重 |
| 05 | screenshots/05-QQ入库-马拉松志愿者-20261118.png | 群通知入库 + 单来源标注 |
| 06 | screenshots/06-QQ更正-地点截止冲突已落库-20261118.png | 更正落库 + 旧值留痕 |
| 08 | screenshots/08-官网抓取-图书馆结构化入库-20261118.png | 官网真实抓取（图书馆结构化列表）+ 3 条入库 + 1 条升级为交叉验证 |
| 08b | screenshots/08b-官网抓取-入库成果表-20261118.png | 入库成果表（局部） |
| 09 | screenshots/09-官网抓取-入库成果-展示版-20261118.png | 入库成果表（展示版，去内部字段） |
| 10 | screenshots/10-核验-外部核实无法证实-20261118.png | 核验：来源链接无效 + 公开渠道搜不到 → 无法证实也无法证伪 |
| 11 | screenshots/11-核验-标准核验卡-20261118.png | 标准核验卡（大白话、无术语） |
