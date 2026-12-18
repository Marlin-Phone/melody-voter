# melody-voter · 网易云音乐合伙人自动化助手

自动完成网易云音乐「音乐合伙人」每日基础评分 + 额外评分任务，并跟踪结算期达标进度（平台实际积分实时查询 + 本地账本）。

当前版本（2026-12）：**本机 cron 定时运行**（GitHub Actions 已停用）、**Cookie 从网页端 DevTools 复制**（不提供扫码登录）、**每日配额按结算期剩余天数/积分自动计算**（`quota_mode=deadline`）。

## 功能特性

| 能力 | 说明 |
|------|------|
| 🎯 评分策略引擎 | 适配 2026-09 新评分映射规则；星级权重可配（默认对称正态 `{1:5,2:15,3:60,4:15,5:5}`），5% 抖动防呆 |
| 📅 deadline 每日配额 | 按「还差多少分 ÷ 结算期还剩几天（含今天）」反推今日评几首，保证期末摸到达标线；封顶 20 首、±1 抖动；可切回 `random` 随机 |
| 🎧 拟人化节奏（humanize） | 两首之间对数正态间隔（中位 150s / σ0.75）、长停顿、出勤抽样、真实播放等待（≈歌曲时长的 60%~95%） |
| 💬 乐评预检 + 自动评论 | 每首评分前评论先过平台内容预检（antispam，对齐 Web 端流程）再提交，确保「打分歌曲留言 +1/首」被记入任务（缺预检则评论只贴出、不记分）；默认 `comment_prob=0.4` 概率留评 |
| 🎲 乐评当日去重 | 评论池当日不重复选取（重复模板是官方「恶意刷分」条款 #2 的目标特征；池 32 条内置，耗尽兜底随机） |
| 🎖️ 平台实际积分实时查询 | `user/info/get` + `home/get` 查当前期积分/等级/状态，TG 每日报告首行直显 |
| 🔁 同日去重 / 快速失败 | 运行前先探测账本：今天已有完成记录 → 直接跳过、零平台调用（防同日重复评分被平台批量拒，制造风控信号） |
| 🛑 达标自动停止 | 本期积分 ≥ 达标线（默认 320，`target_points` 可调）后自动停刷，防超额触发风控；新结算期平台清零后**自动恢复**（`stop_at_target` 可关） |
| 👥 多账号支持 | `accounts` 数组，账号间随机间隔防关联 |
| 📊 积分账本 + 达标提醒 | 按官方评分表估算距达标线还差几首几分（满日 43 分 = 基础 8 + 额外 15 + 乐评 20，2026-11-14 逐首实测确认）；`--report` 查看 |
| 🍪 网页端获取 Cookie | 登录 music.163.com 后从 DevTools 复制 `MUSIC_U` / `__csrf` 写入配置（不提供扫码登录：网易对扫码接口做了风控 8821/-462） |
| 🔔 TG Bot 通知 | 每日报告（含平台实际积分、本次获得分）/ Cookie 失效 / 运行异常；`tg_bot_token`/`tg_chat_id` 走配置或环境变量，邮件通道可选保留 |

## 目录结构

```
melody-voter/
├── main.py               # 入口（执行 / --report 报告 / --account 指定账号）
├── requirements.txt      # requests + pycryptodome
├── tools/
│   └── simulate_pacing.py # 离线模拟 23 天日志（喂 human-or-bot 检测器评分）
├── config/
│   └── setting.example.json
├── src/
│   ├── signer.py         # weapi 加密 + ScoreEngine 评分引擎 + 乐评预检
│   ├── tasks.py          # 基础/额外任务执行（播放上报 / 间隔节奏）
│   ├── pacing.py         # 拟人化节奏引擎（间隔 / 配额 / 出勤 / 播放时长）
│   ├── ledger.py         # 结算期账本与达标估算（官方评分表）
│   ├── points.py         # 平台实际积分实时查询（当前期/等级/状态）
│   └── utils.py          # 配置/日志/Cookie校验/通知
├── tests/                # pytest 单测（24 个）
└── data/                 # 运行时生成（日志/账本，已 gitignore）
```

## 快速开始

1. 安装依赖（Python 3.9+，已在 3.11 / 3.14 运行）：
   ```bash
   pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
   ```
2. 复制并编辑配置：
   ```bash
   cp config/setting.example.json config/setting.json
   ```
3. 获取 Cookie：登录 [music.163.com](https://music.163.com) → F12 打开开发者工具 → Network 面板 → 刷新页面 → 点击任意一个请求（如 `api/nuser/account/get` 或页面首屏接口）→ 在 Request Headers 里找到 `Cookie:` 一长串 → 复制 `MUSIC_U=...` 和 `__csrf=...` 两个字段的值，填入 `config/setting.json` 对应账号。
   ⚠️ 不提供扫码/密码登录：网易对扫码登录接口加了风控（8821 / -462「请切换其他登录方式或升级新版本再试」），网页端登录后复制 Cookie 是目前稳定方式。Cookie 约两周过期，失效后（日志/通知会提示「Cookie 无效」）重取一次即可。
4. 运行：
   ```bash
   python main.py                # 执行今日任务
   python main.py --report       # 只看当前结算期达标进度（账本估算）
   python main.py --account main # 只跑指定账号
   ```
5. 测试：
   ```bash
   pip install pytest && pytest -q
   ```

## 定时运行（本机 cron，推荐）

> 2026-12-18 起 GitHub Actions 已停用（仓库内已移除 `daily.yml`）。改为本机 cron 运行：本机（尤其是住宅宽带出口）的出口 IP 比托管 runner 的数据中心 IP 更接近真实用户，日志与账本也都留在本地。

示例 crontab（每天 09:00 本地时间）：

```cron
0 9 * * * cd /path/to/melody-voter && python3 main.py >> data/logs/cron.log 2>&1
```

- 通知：在 `config/setting.json` 配 `tg_bot_token` / `tg_chat_id`（或环境变量 `TG_BOT_TOKEN` / `TG_CHAT_ID`，环境变量优先；都未配置则静默跳过）。若本机直连 `api.telegram.org` 不通，可用 `HTTPS_PROXY=http://127.0.0.1:7890`，配 `NO_PROXY=music.163.com,interface.music.163.com,mp.music.163.com`——只让 Telegram 走代理，网易云请求保持直连。
- 账本与日志都在本地 `data/`：`data/ledger/<name>.jsonl`、`data/logs/<name>-YYYY-MM-DD.log`。
- 退出状态：日志 / TG 消息会显示「今日目标 N 首」「本次完成 X 首，失败 Y 首」；Cookie 失效或运行异常会收到 TG 告警。

## 配置说明（config/setting.json）

```jsonc
{
  "accounts": [
    {
      "name": "main",                 // 账号标识（账本/日志用）
      "Cookie_MUSIC_U": "...",        // 网页端 F12 复制的 MUSIC_U
      "Cookie___csrf": "...",         // 网页端 F12 复制的 __csrf
      "score_weights": {"1": 5, "2": 15, "3": 60, "4": 15, "5": 5},
                                      // 1~5 星权重（默认对称正态：3 星 60%，两端各 5%）；
                                      // 可按个人听感调整，需保证 5 个档位权重合计 > 0
      "jitter": true,                 // 5% 概率随机星级，防长期分布过于一致
      "target_points": 320,           // 达标线（320 保身份；400 资深 / 480 首席可调高，风险自负）
      "stop_at_target": true,         // 达标本期积分后当日不评分；新期清零自动恢复
      "extra_task_limit": 0,          // 额外任务上限，0=按 deadline 配额自动
      "enable_comment": true,         // 评分附带乐评评论（预检后 +1 分/首，日上限 20）
      "comment_pool": ["…", "…"],      // 评论语料池（当日不重复选取，池越小越易重复）
      "humanize": {                   // 拟人化节奏，可整块省略（默认开启）；详见下文
        "enabled": true,
        "quota_mode": "deadline",
        "interval_median": 150,
        "interval_sigma": 0.75,
        "attend_rate": 0.82,
        "comment_prob": 0.4
      }
      // 旧字段 wait_time_min / wait_time_max 仅在 humanize 关闭或未写 interval_median 时
      // 折算为间隔中位数使用
    }
  ],
  "tg_bot_token": "",                 // 可选：Telegram bot token（或环境变量 TG_BOT_TOKEN）
  "tg_chat_id": "",                   // 可选：接收通知的 chat id（或环境变量 TG_CHAT_ID）
  "notify_email": "",                 // 可选：通知邮箱（SMTP 收件人=发件人，留空不通知）
  "email_password": "",               // 可选：邮箱 SMTP 授权码（非登录密码）
  "smtp_server": "",                  // 可选：SMTP 服务器地址（如 smtp.qq.com）
  "smtp_port": 465,                   // 可选：SMTP 端口（465=SSL）
  "debug": false                      // 调试模式（MELODY_VOTER_DEBUG=1 等效）
}
```

`config/setting.json` 含 Cookie 与通知凭据，**永远不要提交**（`.gitignore` 已忽略）。

## 每日配额：`quota_mode=deadline`（默认）

按结算期进度反推今天要评几首，保证到期末能摸到 `target_points`：

```
还差几分   = target_points - 平台实计积分（查询失败时用账本估算兜底）
剩余天数   = 结算期末 - 今天 + 1（含今天）
每日所需分 = 还差几分 × deadline_buffer(1.05) ÷ 剩余天数
今日首数   = 按积分模型反推 → min(deadline_max=20) → ±deadline_jitter(1) 抖动
```

积分模型（与 `src/ledger.py` 一致）：前 5 首共 8 分（1.6 分/首）；第 6~20 首 1 分/首；乐评按 `comment_prob` 概率 +1 分/首（`enable_comment=false` 时不计入）。

例：还差 308 分 / 剩 16 天 / `comment_prob=0.4` → 今日目标 ~13 首；后期缺口缩小时自动降回 7~9 首。若每日 20 首上限仍不够，日志会打 `WARNING` 提示期末可能难以达标。

切回旧行为：账号 `humanize.quota_mode` 设为 `"random"`（85% 落在 `daily_min`~`daily_max`=5~8，15% 只做 2~4 首）。

## 评分规则与达标估算

- 网易云每 **28 天** 一个结算期（周一 00:00 起，如 11.09 ~ 12.06），达标 **320 积分**（保持合伙人身份），400/480 分别为资深/首席称号；结算后清零
- **结算期与达标线无需配置**：内置锚点（74 期 = 2026-11-09）按 28 天自动滚动（75 期 = 12.07、76 期 = 01.04 …）；达标线内置 320，平台调整时改 `src/ledger.py` 的 `TARGET_POINTS`
- **官方评分表**（来源：官方攻略图 + 接口 `daily/task/get` 的 `dailyTaskScoreLimit` 字段，两者交叉验证）：

  | 渠道 | 项目 | 积分 | 上限 | 发放 |
  |------|------|------|------|------|
  | 歌曲评定·基础 | 每日完成 5 首歌曲评定 | +8 | 23 分/日 | 完成后立即 |
  | 歌曲评定·基础 | 每日 5 首后每多评定 1 首 | +1/首 | （含在 23 分/日内） | 完成后立即 |
  | 歌曲评定·基础 | 每日完成打分歌曲的留言（乐评） | +1/首 | 20 分/日 | 完成后立即 |
  | 歌曲评定·质量 | 1★/5★ 误差≤0.5；0.5<误差≤1；2-4★ 误差≤0.5 | +3 或 +2/首 | 60/40/40 | 每周一发（误差=与大众评分的偏差，需贴近大众分才得） |
  | 歌曲推荐·基础 | 发布 1 条公开笔记 / 乐评 | +2/条 · +1/条 | 6 · 3 | 完成后立即 |
  | 歌曲推荐·质量 | 7 日内有效互动 ≥7（笔记）/ ≥5（乐评） | +2/条 | 无上限 | 第 7 日 10 点前 |
  | 额外奖励 | 每周评定数 >0 且推荐数 >0 | +10/周 | — | 每周一 |

  *「有效互动」指非作者本人其他用户的真实评论/点赞。质量分是浮动大头但难以自动化稳定获取（实测精准率 21%）。*

- 本项目稳定收益 = 基础任务 23 分/日封顶（基础 5 首 8 分 + 额外 15 首×1 分）+ 乐评留言至多 20 分/日（预检流程已内置）；质量分与推荐渠道（公开发布笔记/乐评）未覆盖
- ⚠️ 口径说明：TG 日报**默认只展示平台实计**（首行进度条 + 还差，唯一权威口径）；账本估算（按满日 **43 分/日**，2026-11-14 逐首实测：评论分池 20→0、实际积分 +43）仅 `--report` 自查时展示
- **达标自动停止**：本期积分 ≥ 达标线后每日 run 自动跳过评分（TG 推「已达标，自动跳过」），防超额刷分触发风控；新期平台清零后自动恢复；`stop_at_target: false` 可关
- 每次运行把「完成/失败」记入 `data/ledger/<name>.jsonl`；`--report` 输出账本估算；平台实际积分由 `src/points.py` 实时查询
- ⚠️ 账本估算仅供参考，以平台实际积分为准（App「我的记录」或 TG 报告首行）

### 乐评（评论）记分流程

评分时每首附带一条评论（语料池**当日不重复**选取；池耗尽兜底随机）。平台流程：**评论先过内容预检**（`custom/content/antispam`，带 taskId/workId/评论内容），**再提交评分**（`work/evaluate`）。缺预检时评论文本会贴到歌曲页，但**不记入合伙人任务记录**，+1/首 不发放（2026-11-13 实测确认）。预检在 `src/signer.py` 于每次评分前自动进行；预检失败时优雅降级（仅告警，不影响评分）。

## 拟人化节奏（humanize）

2026-12-03 用自研行为检测器 `Marlin-Phone/human-or-bot` 跑历史日志，得分 **80.9 / 100（高度疑似自动化）**。主因不是 UA，而是节奏：间隔是 `U(15,20)` 的均匀窗口（对数正态 σ 仅 0.086，真人 0.5~0.9）、每天固定 20 首、100% 出勤、播放 0 秒。

`src/pacing.py` 是针对这些项的改造（账号 `humanize` 块，默认开启）：

| 字段 | 默认 | 作用 |
| --- | --- | --- |
| `enabled` | `true` | `false` 时回到旧行为（固定窗口、每日满额 20 首、全勤） |
| `quota_mode` | `deadline` | 每日配额算法：`deadline` 按剩余天数/积分反推（见上节）；`random` 旧的 5~8 随机 |
| `deadline_buffer` | `1.05` | deadline 模式：所需日均分 × 系数（留 5% 余量，略提前达标） |
| `deadline_max` | `20` | deadline 模式每日上限（平台硬上限 20 首 = 基础 5 + 额外 15） |
| `deadline_jitter` | `1` | deadline 结果 ±1 首抖动（0 = 精确值） |
| `daily_min` / `daily_max` | `5` / `8` | 仅 `quota_mode=random` 生效：每日目标首数；另有 15% 概率只做 2~4 首 |
| `interval_median` | `150` | **两首之间**停顿中位数（秒） |
| `interval_sigma` | `0.75` | 对数正态 σ；**检测器最看的数字**，0.5~0.9 是真人区间 |
| `long_pause_prob` | `0.08` | 走神/切后台长停顿概率（额外 +180~900 s） |
| `attend_rate` | `0.82` | 出勤率；按 (账号, 日期) 哈希确定性抽样，同日重跑结论一致 |
| `play_seconds_min/max` | `60` / `150` | 拿不到歌曲时长时的播放等待区间；有 `duration` 时按 60%~95% 计算（上限 320s） |
| `comment_prob` | `0.4` | 每首留评概率（同时计入 deadline 积分估算） |
| `sync_yun_circle_prob` | `0.3` | 同步到云圈的概率 |

播放 / 评分顺序：`等待（≈歌曲时长）→ 上报 PLAY_END → 1~4 秒后评分 → 两首歌之间的间隔 → 下一首`。基础 5 首也会播放等待（此前只有额外任务发一次瞬时 `PLAY_END`）。2026-12-18 实测：`interact/report` 只接受 `PLAY_END`（`PLAY_START` 返回 code 400），因此等待放在上报之前。间隔由 `tasks._pause_between_songs()` 产生，`signer.sign()` 保持零等待；`tests/test_rhythm_order.py` 锁定该顺序。

**实测**（`tools/simulate_pacing.py` 生成 23 天日志喂检测器，5 个随机种子，2026-12-04 复测）：**6.9 ~ 22.4 分（低）**，原实现 80.9。模拟器会写出 `PLAY_START/PLAY_END` 行（`--no-play` 可关），C 组实测 0.0（顺序错误的写法会到 50+）。

⚠️ 检测分低**不等于安全**：`python-requests` 默认 UA（D 组 0.50）、出口 IP（数据中心 / 家宽）、以及已入库的历史行为都不在代码能改的范围内。检测器只读日志时间戳，平台读的是服务端日志 + 账号历史 + IP/ASN。

**代价**：单次运行比禁用 humanize 慢很多（中位 ~42 分钟，p90 59 分钟），deadline 模式按缺口自动上调每日首数——拟人化和刷满积分本质冲突。

## 日志与隐私

- 默认**不打印**昵称、歌名、歌手：作品只显示 `#作品id`，Cookie 只报「有效/无效」。
- 本地排查需要可读性：`MELODY_LOG_TITLES=1 python main.py`（不要在公开环境/公开日志里开启）。
- 仓库是 public 的：历史 Actions 运行日志曾公开（2026-12-04 已删除全部旧日志、2026-12-18 起 Actions 已停用）。`config/setting.json` 与 `data/` 永远不要提交或打包上传；分享前先 `git status` 确认只有代码。

## 风险提示

- 本质是模拟人工操作，网易云风控可能拦截（行为验证码 8821 等），请合理设置频率
- 当前版本 `humanize` 默认开启、配额按 deadline 自动计算（可能接近每日平台上限）；若被识别作弊会回收奖励 / 封号
- 官方「音乐合伙人」规则将「通过自动化工具、脚本或其他非正式的技术手段进行刷分」明确列为恶意刷分行为（可能取消身份/回收奖励）；本项目仅供学习交流，**使用后果自负**
- Cookie 约两周过期，过期后到网页端重新复制 `MUSIC_U` / `__csrf` 更新配置

## 致谢

- `ACAne0320/ncmp` —— 逆向接口参考与社区实践
- `crossgg/netease-cloud-music`（`api/weapi/partner.go`，HAR 抓包生成的完整 partner 接口面）—— 实际积分查询 / 乐评预检端点参考来源
- 官方「音乐合伙人详细攻略」长图（App 内 `home/get` 接口的 `ruleUrl`）—— 评分规则表参考
