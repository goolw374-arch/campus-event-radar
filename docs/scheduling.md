# 定时调度说明（主动递送）

主动递送由**外层定时**触发，核心能力本身不依赖平台、不依赖登录态。入口就一条：

```bash
cd campus-event-radar
python scripts/run_daily.py --send        # 下架过期 → 生成广播 → 投递
```

`--send` 会调用 `send_channel.py` 把文案 POST 到企微群机器人 webhook（需先在 `.env.local` 配好
`WECOM_WEBHOOK_URL` 或 `WECOM_WEBHOOK_KEY`，见 `.env.local.example`）。不想真发就省略 `--send`。

## 一、Windows 计划任务（本机/服务器）

PowerShell 注册一个每天 19:00 的任务：

```powershell
$action = New-ScheduledTaskAction -Execute "uv" `
  -Argument "run scripts/run_daily.py --send" `
  -WorkingDirectory "C:\path\to\campus-event-radar"
$trigger = New-ScheduledTaskTrigger -Daily -At 19:00
Register-ScheduledTask -TaskName "CampusRadarDaily" -Action $action -Trigger $trigger
```

## 二、Linux/macOS cron

```cron
0 19 * * *  cd /path/to/campus-event-radar && python scripts/run_daily.py --send >> data/cron.log 2>&1
```

## 三、YOYO Claw 定时能力（如支持）

若 YOYO Claw 提供定时/计划任务，新建任务执行同一命令即可；若没有，落在服务器 cron / 计划任务上最稳。

## 四、守则

- 定时任务的触发时间靠**调度层**，Skill 内不做定时——保持 Skill 可复现、可单测。
- 主动递送必须用户先"订阅/授权"（进群 = 接受群广播；私聊推送需资质）。`qqbot_queue` 频控 +「退订」识别是兜底。
- 凭证只读环境变量；日志里不要出现 webhook key 明文。
- 建议先用 `--now YYYY-MM-DD` 跑一次干演练（不加 `--send`），确认文案与分桶对了再上真发送。