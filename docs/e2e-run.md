# 完整链路运行记录（端到端）

> 日期：2026-11-17 ｜ 环境：本地 Windows + Python 3.12（零第三方依赖）
> 数据：10 条虚构活动 + 3 位虚构订阅者 + 3 页本地镜像网页
> 说明：采集用本地镜像站（`examples/web`），全程只读公开页、不登录、不改 UA；结束后已复位演示数据。

## 1. 数据复位（10 条虚构活动 + 3 位订阅者）

```bash
python scripts/seed_demo.py --now 2026-11-16
```

关键输出：

```text
⑤ 订阅者已写入 3 人: 小舟(竞赛/AI), 阿哲(志愿), 小满(全部)
  共 10 条
```

**结论**：活动库 10 条；订阅者 3 人

## 2. 公开网页采集（渠道配置 + dry-run 不写库）

```bash
python scripts/fetch_web.py --channel src-local-mirror --dry-run --now 2026-11-17
```

关键输出：

```text
== 使用渠道 src-local-mirror：本地镜像演示页（list_url）==
== 列表页提取到 3 个详情链接（取前 3 个）==
[1/3] http://127.0.0.1:8899/notice_1.html（正文 337 字，图 0 张）
[2/3] http://127.0.0.1:8899/notice_2.html（正文 173 字，图 0 张）
[3/3] http://127.0.0.1:8899/notice_3.html（正文 255 字，图 0 张）
        "would_add": "关于举办第七届校园人工智能应用创新大赛",
        "would_add": "\"人工智能与未来教育\"专题讲座",
        "would_add": "2026 年寒假返乡社会实践志愿者招募",
```

**结论**：使用渠道 src-local-mirror；dry-run 不写库

## 3. 采集结果真正入库（ingest 归一化）

```bash
python scripts/fetch_web.py --channel src-local-mirror --now 2026-11-17
```

关键输出：

```text
    "added": [
        "id": "evt-3ec7778732",
        "pending": [
        "id": "evt-add035d159",
        "pending": [
        "id": "evt-b938c59caf",
        "pending": [
```

**结论**：活动库 10 → 13 条

## 4. 同一来源再抓一次（去重/合并，不重复入库）

```bash
python scripts/fetch_web.py --channel src-local-mirror --now 2026-11-17
```

关键输出：

```text
    "added": [],
    "merged": [
    "unchanged": [],
```

**结论**：活动库 13 → 13 条（应不变）

## 5. 两阶段排序 + 频控 + 推送留痕

```bash
python skills/event-match/scripts/match.py --rank rules --limits --record-push
```

关键输出：

```text
  "push_log_recorded": 7,
      "user_id": "anon-001",
      "count": 3,
      "dropped": 5
      "user_id": "anon-002",
      "count": 1,
      "dropped": 2
      "user_id": "anon-003",
      "count": 3,
      "dropped": 10
```

**结论**：每用户条数 {'anon-001': 3, 'anon-002': 1, 'anon-003': 3}；dropped 原因 ['已过期', '超出 7 天窗口', '超出每日上限']；push-log 7 条

## 6. 反馈写入画像（signup +3，含衰减与 clamp）

```bash
python scripts/feedback.py --user anon-003 --event evt-fb3cca4d87 --action signup
```

关键输出：

```text
已记录 signup：anon-003 → evt-fb3cca4d87（标签 竞赛、比赛）
衰减：距上次更新 0 天，系数 1.000
画像更新： 竞赛=3.00、比赛=3.00
```

**结论**：anon-003 interests = {'竞赛': 3.0, '比赛': 3.0}

## 7. 反馈后排序变化（兴趣分从 0 起跳 → 分数上升）

```bash
python skills/event-match/scripts/match.py --rank rules --limits（反馈后）
```

关键输出：

```text
反馈前 reasons：[{"factor": "interest", "delta": 0.0, "note": "无命中（无共同标签或未声明 interests）"}, {"factor": "urgency", "delta": 0.17, "note": "距截止 3 天"}, {"factor": "authority", "delta": 0.11, "note": "来源 公众号、QQ群，取最高 0.75"}, {"factor": "novelty", "delta": 0.1, "note": "入库 1 天"}, {"factor": "fatigue", "delta": 0.0, "note": "未推送过"}]
反馈后 reasons：[{"factor": "interest", "delta": 0.4, "note": "命中 比赛×3、竞赛×3"}, {"factor": "urgency", "delta": 0.17, "note": "距截止 3 天"}, {"factor": "authority", "delta": 0.11, "note": "来源 公众号、QQ群，取最高 0.75"}, {"factor": "novelty", "delta": 0.1, "note": "入库 1 天"}, {"factor": "fatigue", "delta": -0.15, "note": "已推送过（push-log 命中）"}]
```

**结论**：兴趣因子 Δ 0.0 → 0.4；总分 0.38 → 0.63（报名一次后该活动明显上升）

## 8. 退订某类（unsubscribe_tag → muted_tags → 该类被剔除）

```bash
python scripts/feedback.py --user anon-001 --tag 讲座 --action unsubscribe_tag
```

关键输出：

```text
已记录 unsubscribe_tag：anon-001 → (标签)（标签 讲座）
屏蔽标签： 讲座
    "# 小舟 的活动推送（2026-11-17）\n\n> 兴趣标签：竞赛、AI｜--rank rules 精排：入选 2 条、召回剔除 6 条，按匹配得分从高到低\n\n- 第八届“互联网+”创新创业大赛（比赛）｜得分 0.32\n  · 时间：2026年11月30日—12月15日\n  · 地点：创新创业学院 路演厅\n  · 报名截止：2026年11月18日 17:00\n  · 面向人群：全日制在校生，团队 3—5 人\n  · 报名方式：登录教务处竞赛管理系统提交商业计划书\n  · 来源：公众号\n  · 备注：距截止 1 天\n  · 排序理由：interest +0.00（无命中（无共同标签或未声明 interests））；urgency +0.26（距截止 1 天）；authority +0.11（来源 公众号，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue -0.15（已推送过（push-log 命中））\n- 第十二届校园程序设计竞赛（比赛）｜得分 0.23\n  · 时间：2026年11月28日 9:00-17:00\n  · 地点：图书馆报告厅\n  · 报名截止：11月20日 24:00\n  · 面向人群：全校本科生（限个人赛）\n  · 报名方式：登录第二课堂系统搜索“程序设计竞赛”提交，或扫描海报上的报名二维码\n  · 来源：公众号、QQ群\n  · 备注：获奖同学可加第二课堂学分，赛前提供两场培训讲座；距截止 3 天；待确认：audience\n  · 排序理由：interest +0.00（无命中（无共同标签或未声明 interests））；urgency +0.17（距截止 3 天）；authority +0.11（来源 公众号、QQ群，取最高 0.75）；novelty +0.10（入库 1 天）；fatigue -0.15（已推送过（push-log 命中））\n\n### 召回剔除（这条为什么没推）\n- 讲座预告｜AI 与脑科学：命中屏蔽标签 讲座\n- 讲座通知｜大模型与科研效率提升：命中屏蔽标签 讲座\n- 竞赛通知｜2026年大学生数学建模竞赛校内选拔：已过期\n- 今晚截止｜校园 AI 创意大赛初赛报名：已过期\n- 关于举办第七届校园人工智能应用创新大赛：超出 7 天窗口\n- \"人工智能与未来教育\"专题讲座：命中屏蔽标签 讲座\n",
```

**结论**：dropped 中出现「命中屏蔽标签」：True

## 9. 信息纠错（暂停推送，且不改内容字段）

```bash
python scripts/corrections.py --event evt-2ac25fd07a --user anon-001 --field deadline ...
```

关键输出：

```text
已记录纠错：志愿招募｜车站春运志愿服务 ← anon-001（字段 deadline，用户说的值 11月25日 12:00）
不同用户数：1 / 阈值 2
内容字段校验：未修改 ✅（name/时间/地点/截止/报名方式/主办方 等）
```

**结论**：dropped 含「用户反馈信息有误」：True

## 10. 多人纠错 → status=disputed（只改状态位，不改内容）

```bash
python scripts/corrections.py --event evt-2ac25fd07a --user anon-002 ...
```

关键输出：

```text
不同用户数：2 / 阈值 2 → 已标记 disputed
状态变更：status=disputed（仅状态位，内容字段未改动）
内容字段校验：未修改 ✅（name/时间/地点/截止/报名方式/主办方 等）
```

**结论**：status = disputed；corrections_count = 2

## 11. 可信度核验（分数 + 逐项理由；演示数据扣分）

```bash
python skills/event-verify/scripts/verify.py --events data/events.json --all
```

关键输出：

```text
    "score": 65,
    "level": "中",
    "reasons": [
    "score": 65,
    "level": "中",
    "reasons": [
    "score": 52,
    "level": "低",
    "reasons": [
      "来源类型：本地镜像演示页 +8",
    "score": 48,
    "level": "低",
```

**结论**：含演示/占位标记的记录应被扣 30 分

## 12. 身份信息可选开关（授权 → 加分；撤回 → 复原）

```bash
python scripts/profile_identity.py --user anon-001 --campus 东校区 --grade 2024 --consent
```

关键输出：

```text
[OK] 已授权并写入 anon-001 identity = {"campus": "东校区", "grade": 2024, "consent_at": "2026-11-17"}
```

**结论**：授权后排序输出含 identity 因子：True；已撤回

## 13. 三个 Skill 重新打包与结构校验

```bash
python scripts/package_skills.py
```

关键输出：

```text
[OK] event-ingest v0.1.0 → dist\skills\event-ingest.zip （23 个文件，49.0 KB）
[OK] event-match v0.1.0 → dist\skills\event-match.zip （15 个文件，46.0 KB）
[OK] event-verify v0.1.0 → dist\skills\event-verify.zip （15 个文件，28.9 KB）
全部 Skill 校验通过。
```

**结论**：三个 ZIP 校验通过

## 14. 全量评测（6 个脚本）

```bash
python <各评测脚本>
```

关键输出：

```text
  skills/event-ingest/tests/run_tests.py      44 条 PASS
  skills/event-match/tests/run_tests.py       38 条 PASS
  skills/event-verify/tests/run_tests.py      15 条 PASS
  tests/qqbot_test.py                         13 条 PASS
  tests/webfetch_test.py                      15 条 PASS
  tests/broadcast_test.py                     18 条 PASS
```

**结论**：合计 143 条，全部通过

## 15. 运行结束后复位（录屏用干净数据）

```bash
python scripts/seed_demo.py --now 2026-11-16
```

关键输出：

```text
  共 10 条
```

**结论**：活动库回到 10 条

## 16. 汇总

| 步骤 | 机制 | 结论 |
|---|---|---|
| 1 | 数据复位 | 活动库 10 条；订阅者 3 人 |
| 2 | 公开网页采集 | 使用渠道 src-local-mirror；dry-run 不写库 |
| 3 | 采集结果真正入库 | 活动库 10 → 13 条 |
| 4 | 同一来源再抓一次 | 活动库 13 → 13 条（应不变） |
| 5 | 两阶段排序 + 频控 + 推送留痕 | 每用户条数 {'anon-001': 3, 'anon-002': 1, 'anon-003': 3}；dropped  |
| 6 | 反馈写入画像 | anon-003 interests = {'竞赛': 3.0, '比赛': 3.0} |
| 7 | 反馈后排序变化 | 兴趣因子 Δ 0.0 → 0.4；总分 0.38 → 0.63（报名一次后该活动明显上升） |
| 8 | 退订某类 | dropped 中出现「命中屏蔽标签」：True |
| 9 | 信息纠错 | dropped 含「用户反馈信息有误」：True |
| 10 | 多人纠错 → status=disputed | status = disputed；corrections_count = 2 |
| 11 | 可信度核验 | 含演示/占位标记的记录应被扣 30 分 |
| 12 | 身份信息可选开关 | 授权后排序输出含 identity 因子：True；已撤回 |
| 13 | 三个 Skill 重新打包与结构校验 | 三个 ZIP 校验通过 |
| 14 | 全量评测 | 合计 143 条，全部通过 |
| 15 | 运行结束后复位 | 活动库回到 10 条 |

**结论**：三个 Skill（接收归一 / 匹配排序 / 可信度核验）与本作品全部机制（去重合并、频控、画像反馈、屏蔽、纠错、身份授权、打包、评测）在同一次运行中跑通。
