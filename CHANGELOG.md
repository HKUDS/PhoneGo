# Changelog

The PhoneGo Android app, one section per release. Newest first. Each release is a
`phonego-vX.Y.Z` tag with an APK on the [releases page](https://github.com/HKUDS/PhoneGo/releases);
every build is signed with the same key, so a newer one installs over an older one.

PhoneGo App 的版本变更记录，最新在前。每个版本对应 `phonego-vX.Y.Z` 标签与一个 APK
（见 [releases 页面](https://github.com/HKUDS/PhoneGo/releases)）；所有版本同一把签名，
新版本可直接覆盖安装。

The format follows [Keep a Changelog](https://keepachangelog.com/), and the
versions are the app's own — the CLI in this repository has its own history.

---

## 0.4.11 — 2026-12-30

`PhoneGo-0.4.11-arm64.apk` · SHA-256 `05eb1cbc241a8acf0a2b94fe818d97387f51b4dacb9cde89bf8eaddfedb3bc80`

**English**

- **New — learned skills**: a successful single-app task with a complete,
  replayable trace can be reviewed and saved as a skill. Its actions become
  fixed steps with typed inputs, map operations and page checks; the Skills
  page runs it without model calls and falls back to the normal agent when a
  page, input or safety guard does not match. Query tasks, passwords,
  verification codes, shell/web steps and cross-app runs are not learned.
  Draft review can change the skill name, input labels/defaults/required
  state and delete action steps; a successful task that cannot be learned now
  says why. Trial skills disable after 2 consecutive failures and activate
  after 3 consecutive successes, with manual enable/disable/delete.
- **New — TrustedRouter provider**: a provider row with its base URL and
  `qwen/qwen3-vl-32b-instruct`, `sk-tr-v1-` key detection, the `X-Title:
  PhoneGo` request header only for `api.trustedrouter.com`, and usage named
  TrustedRouter (PR #20, @jperla). `/test-llm` now reuses a saved key only for
  its saved endpoint.
- **Improved**: skills use app display names, common server errors are
  localized, the Skills page reflects trial/active counts and consecutive
  streaks, required fields show errors, saved/discarded candidates do not return after an
  Activity restart, and the header fits English and large font settings.
- **Evaluation**: simple literal `| grep` adb queries in the Docker evaluation
  harness are filtered on the host side while the helper's command safety
  checks stay intact (PR #19, @bunnyloop7).

**中文**

- **新增——可复用技能**：成功、轨迹完整的单 App 任务可以审查并保存为技能；
  动作会变成带输入项、地图操作和页面检查的固定步骤。技能页运行时不再调用
  模型，页面、输入或安全保护对不上时会回退到正常 Agent。查询型任务、密码、
  验证码、shell/网页步骤和跨 App 任务不会被学习。草稿可以改技能名、输入项
  名称/默认值/必填状态并删除动作步骤；不能学习时也会说明原因。试用技能连续
  失败 2 次自动停用、连续成功 3 次自动启用，也可手动启用/停用/删除。
- **新增——TrustedRouter 提供商**：新增提供商行、其 Base URL 和
  `qwen/qwen3-vl-32b-instruct` 模型，识别 `sk-tr-v1-` Key，只对
  `api.trustedrouter.com` 发送 `X-Title: PhoneGo`，用量显示为 TrustedRouter
  （PR #20，@jperla）。`/test-llm` 现在只有地址与已保存地址一致时才复用
  已保存的 Key。
- **改进**：技能界面显示 App 名称，常见服务端错误改为中文，技能页显示试用/
  已启用状态和连续计数，必填项有校验错误，保存/丢弃的候选在 Activity
  重启后不会回来，顶部栏适配英文和大字体。
- **评测**：Docker 评测模式下，简单的字面量 `| grep` adb 查询由宿主机侧过滤，
  helper 的命令安全检查不变（PR #19，@bunnyloop7）。

---

## 0.4.10 — 2026-12-25

`PhoneGo-0.4.10-arm64.apk` · SHA-256 `1a4f827772c584d44129d10c4fa74cbc8f961863df57caae0b85c0674f5ebfac`

**English**

- **New — self-check and repair**: Settings → Diagnostics (or long-press
  Settings → Environment check) shows the local agent, heartbeat,
  accessibility, wireless debugging, pairing, model key, speech service,
  display health and the latest round timings. **Fix now** restores
  accessibility, rebuilds the virtual display while no task is running, or
  restarts an agent whose heartbeat is stale; **Export diagnostics** writes a
  JSON file to Download without task text or keys. A new `GET /health` backs
  it and does not touch adb while a task, crawl or benchmark owns the display.
- **New — talk while it works**: `POST /task/<id>/steer` adds a message to a
  task that is already running. The App keeps Send available during a task and
  the agent reads the message before its next VLM round (also inside
  subtasks). It does not start a new task; messages that arrive too late are
  reported when the task ends.
- **New — per-round timing**: each VLM round records observe/model/action/total
  milliseconds in the task record. `/task/<id>`, `/tasks` and `/health` expose
  them; Diagnostics shows the last task's averages.
- **Improved**: loop and stale-screen guards ask the user before giving up
  (reply 「停止」 to end); a task-start display check rebuilds a dead virtual
  display instead of launching the app on the user's own screen; a task that
  ends while a question is open no longer leaves the next message addressed to
  a finished task.
- **Repo**: CI for Python and Android unit tests, `SECURITY.md`, pinned App
  Python dependencies and pinned test requirements; private vulnerability
  reporting is enabled.

**中文**

- **新增——自检与修复**：设置 → 诊断（或长按设置 → 环境自检）显示本地
  agent、心跳、无障碍、无线调试、配对、模型密钥、语音服务、虚拟屏状态和最近
  任务的耗时。**一键修复** 会恢复无障碍、在空闲时重建虚拟屏，或重启心跳停滞的
  agent；**导出诊断** 把不含任务内容和密钥的 JSON 存到「下载」。新增
  `GET /health`，任务/爬取/评测占用 adb 时不触碰设备。
- **新增——任务中补充**：`POST /task/<id>/steer` 把消息加进正在跑的任务。
  App 在任务期间保持发送可用；agent 在下一轮 VLM（含子任务）前读取。不会新建
  任务；来不及处理会在任务结束时说明。
- **新增——每轮耗时**：每个 VLM 轮记录观察/模型/动作/总计毫秒，进入任务记录；
  `/task/<id>`、`/tasks`、`/health` 可见，诊断面板显示最近任务均值。
- **改进**：循环/页面停滞会先问用户再结束（回复「停止」结束任务）；任务开始前
  会重建已经死掉的虚拟屏，而不是把 App 落到用户自己的屏幕上；任务在等待提问
  时结束，下一条消息不再发给已结束的任务。
- **仓库**：Python 与 Android 单测 CI、`SECURITY.md`、App Python 依赖与测试
  依赖锁版本；已开启私有漏洞报告。

---

## 0.4.9 — 2026-12-22

`PhoneGo-0.4.9-arm64.apk` · SHA-256 `f4ee9b026e96b579183b4206b6e958a0d68a0a10bc70e57e95500c89a9fdd1c9`

**English**

- **Fixed**: the per-app risk and crawl-pacing stores no longer lose records
  when the configured path has no directory part (`risks.json`, `pacing.json`).
  `os.makedirs("")` was raising, the error was caught and printed, and nothing
  was written — a captcha record or a manual replay-avoidance mark was gone when
  it was reloaded. (PR #12, @pengpengyi92)
- **Docs**: a Japanese README (`README_JA.md`), linked from the English and
  Chinese READMEs. (PR #9, @eltociear)

**中文**

- **修复**：当配置的路径没有目录部分时（`risks.json`、`pacing.json`），per-app
  的风险与爬取节奏记录不再丢失。原先 `os.makedirs("")` 抛出的错误被吞掉，记录
  根本没有写盘——验证码记录或手动「别重放」标记重启后就没了。（PR #12，@pengpengyi92）
- **文档**：新增日语 README（`README_JA.md`），并在中英文 README 里加了链接。
  （PR #9，@eltociear）

---

## 0.4.8 — 2026-12-18

`PhoneGo-0.4.8-arm64.apk` · SHA-256 `4e11c9a12046416d3245a4f5888f1c92f6d9161c8e4ecb90a2eac92be5a95d5b`

**English**

- **Added**: hold-to-talk in the chat box. Hold the microphone beside the send
  arrow and speak, then let go: the words go into the input, where you can edit
  them before sending. While holding, slide up to send at once and slide further
  up to cancel. A tap under half a second is ignored, and a take ends by itself
  after 60 seconds. The phone's own speech recognition does the transcribing, so
  no API key is needed.
- **Added**: tap-to-talk for accessibility. A click starts a hands-free take and
  a click again ends it (TalkBack's double tap arrives as a click).
- **Added**: Settings (long-press 设置) → 语音输入 / Voice input: shows the speech
  recognition service in use, turns on 「说完自动发送 / Send automatically when
  done」 (off by default), and opens the system voice-input settings.
- **Added**: stop words. Saying just 「停止」 or "stop" (whole utterance; repeats
  and particles such as 「吧」 are tolerated) cancels the running task.
- **Added**: the panel says "Getting ready…" until the service is listening,
  turns green for the send zone and red for cancel, and ticks once when the zone
  changes.
- **Fixed**: the 60-second limit no longer discards a final transcript that had
  already arrived while the button was still held.
- **Fixed**: a phone with no speech recognition service selected now gets that
  explanation and a settings link instead of only "unavailable". A speech service
  that lacks its own microphone permission gets its own message and its app page.
- **Fixed**: speech services that reject the language tag are retried once
  without it; the app waits 2.5 s for the final before falling back to the last
  partial.
- **Fixed**: Chinese text from voice is appended without a stray space.
- **Note**: audio is handled by the phone's speech service (which may use the
  network). PhoneGo itself stores no recording and sends no audio anywhere else.

**中文**

- **新增**：聊天框里的「按住说话」。按住发送键旁的麦克风说话，松手后文字填进
  输入框，可以先改再发；按住时上滑直接发送、再上滑取消。不到 0.5 秒的轻点
  算误触；一次最长 60 秒。识别由手机自带的语音服务完成，不需要 API key。
- **新增**：无障碍的点按说话——点一下麦克风开始免手说话，再点一下结束
  （读屏的双击就是一次点击）。
- **新增**：长按设置 → 语音输入：显示当前用的语音识别服务、可打开
  「说完自动发送」（默认关），并可跳到系统的语音输入设置。
- **新增**：停止词——整句说「停止」/ "stop"（重复和「吧」之类的语气词也算）
  会取消正在跑的任务。
- **新增**：识别服务就绪前显示「准备中…」；松手落在发送区变绿、取消区变红，
  跨区时轻震一下。
- **修复**：60 秒上限不再丢掉「手还按着、识别已提前给出」的 final。
- **修复**：手机里没有选择语音识别服务时，会说明原因并给出设置入口，
  而不是只说一句「不可用」；系统语音服务自己缺麦克风权限时，会给出对应的
  说明并跳到那个应用的信息页。
- **修复**：拒绝语言标签的语音服务会自动去掉语言重试一次；final 等待从 1.5
  秒延长到 2.5 秒，超时才退回最后一段 partial。
- **修复**：语音转出的中文接在已有文字后面时不再多插一个空格。
- **说明**：语音由手机自带的语音服务处理（可能联网）；PhoneGo 自己不保存录音，
  也不把音频发到别处。

---

## 0.4.7 — 2026-12-14

`PhoneGo-0.4.7-arm64.apk` · SHA-256 `db1323a25a278e6634cfa9486b41ff217d1457709e0c6ca1dbafae1a28d1e891`

**English**

- **Fixed**: atomic writes no longer share one staging file. Two writers landing
  on the same `<path>.tmp` could remove each other's source before `os.replace`,
  and a failed write left the file behind. Every write now owns its temporary
  file, closes it before replacing, and cleans up in `finally`. (contributed by
  @asahikiko, #16)
- **Fixed**: the screenshot wrapper stacked across tasks in device mode
  (`keep_device=True`). Each task wrapped `device.screenshot` and never restored
  it: the Nth task encoded every screenshot N times and resurrected pruned tasks
  in `TASKS`, defeating the 30-task cap. `partial` tasks also release their frame
  and trigger pruning now. (contributed by @hobostay, #10)
- **Fixed**: a long-clickable container was treated as a tap target. The
  `clickable="true"` check also matched `long-clickable="true"`, so marks and
  macro replay could pick a parent that does nothing on tap. (contributed by
  @asahikiko, #17)
- **Fixed**: the 「重新配对」 button shown when wireless debugging lost its
  pairing had no click listener — it was drawn and did nothing.
- **Security** (#15): the evaluation helper (`adb_client.py`, not shipped in the
  APK) no longer passes adb commands to a shell, publishes its port on loopback
  only, requires a per-container token, and validates AVD names.
- **Unchanged in the APK**: the urllib3 / cryptography versions are capped by
  Chaquopy's package index (2.2.3 / 3.4.8); the review's suggested bumps are not
  installable without changing the toolchain.

**中文**

- **修复**：原子写不再共用一个临时文件。两个写入者落在同一个 `<path>.tmp` 上，可能
  在 `os.replace` 前把对方的源文件搬走；失败时还会残留临时文件。现在每次写入独占临时
  文件、关闭后再替换、失败在 `finally` 里清理。（@asahikiko 贡献，#16）
- **修复**：设备模式（`keep_device=True`）下截图包装跨任务堆叠。每个任务包一层
  `device.screenshot` 且从不还原：第 N 个任务一次截图要 N 次编码，并把已清理的任务
  复活回 `TASKS`，30 条上限形同虚设。另外 `partial` 状态现在也会释放帧并触发清理。
  （@hobostay 贡献，#10）
- **修复**：长按容器被当成可点目标。`clickable="true"` 的判断同时命中
  `long-clickable="true"`，编号标记和宏回放可能选中一个点不动的父节点。
  （@asahikiko 贡献，#17）
- **修复**：无线调试配对失效时出现的「重新配对」按钮没有挂监听——画出来了但点了没反应。
- **安全**（#15）：评测助手（`adb_client.py`，不随 APK 发布）不再把 adb 命令交给
  shell，端口只发布到本机，要求每个容器一个令牌，并校验 AVD 名称。
- **APK 内未变**：urllib3 / cryptography 的版本受限于 Chaquopy 的包索引
  （2.2.3 / 3.4.8），报告建议的升级在不更换工具链的前提下装不上。

---

## 0.4.6 — 2026-11-27

`PhoneGo-0.4.6-arm64.apk` · SHA-256 `c65cbc5404ed3919faf1ec4739446f8138b3f3e217485731363e15204cbad6d1`

**English**

- **Added**: long tasks now have four things they lacked — a checkpoint
  (`last-run.json`, written every round, resumable via `/run`), a workspace
  (`note()`/`notes()`, carried into the next task and saved as a result file),
  context compaction (older steps fold into a bounded summary instead of being
  dropped at five), plan milestones (`plan.json`, finished subtasks are skipped
  on resume) and an answer check (prices, ratings and quoted names are looked up
  in the notes and on the screen; what cannot be backed up is named).
- **Fixed**: a captcha hand-over no longer dies at four minutes — the server's
  stall watchdog counted steps, and waiting for a person produces none.
- **Fixed**: scrolling on the virtual display. The accessibility scroll acts on
  the phone's own screen, so it reported success while nothing moved; with a
  display id the scroll is now a targeted swipe (5-shop task: 32 steps instead
  of failing at 3 shops).
- **Fixed**: `CalledFromWrongThreadException` in `append()` — a message sent
  while the local agent was down killed the process. UI calls are marshalled in
  one place now, debug builds assert it, and a crash leaves a report behind.
- **Fixed**: reasoning models returning empty content (DeepSeek ``thinking``,
  OpenRouter ``reasoning``), launches landing on the phone's display (followed
  instead of turned into a question), and adb failures now say what to do
  (pairing lost / no listener) with a 「重新配对」 button.

**中文**

- **新增**：长任务补齐四件事——运行检查点（`last-run.json`，每轮写盘，`/run` 可续）、
  工作区笔记（`note()`/`notes()`，跨任务携带并留存结果文件）、上下文压缩（早期步骤折叠成
  有界摘要而不是只留 5 步）、计划里程碑（`plan.json`，续做时跳过已完成子任务）、结论自检
  （价格/评分/店名回查笔记与屏幕，对不上的如实标出）。
- **修复**：验证码接管不再在 4 分钟时被杀——服务端看门狗按步骤数判断进展，而等人不产生步骤。
- **修复**：虚拟屏滚动。无障碍滚动作用在手机自己的屏幕上，所以"成功"但画面不动；有 display id
  时改用定向 swipe（5 家店任务：32 步完成，而不是找到 3 家就失败）。
- **修复**：`append()` 的 `CalledFromWrongThreadException`——本地 agent 没起来时发消息会崩进程。
  UI 调用统一在门面里切线程，debug 包直接断言，崩溃会留下报告。
- **修复**：推理模型返回空内容（DeepSeek `thinking` / OpenRouter `reasoning`）、启动落到手机屏
  改成跟随、adb 失败给出可执行提示（配对失效 / 没在监听）并带「重新配对」按钮。

---

## 0.4.5 — 2026-11-22

`PhoneGo-0.4.5-arm64.apk` · SHA-256 `12dbe4cab5d8ac60d77ded130d2fb9bc7d1cfbee72de2d6778a554d65b5d60df`

**English**

- **Added**: `need_verification(reason)` — the model can hand a slider/puzzle
  captcha to the user mid-task; the app moves to their screen, the chat asks, and
  the run continues the same task afterwards. The built-in detector now asks too.
- **Added**: crawling an app on the phone's own screen (托管): a switch in both
  crawl dialogs, an offer when an app is marked ⛔, and a catalogue that says
  "cannot start on the virtual display, crawl it on the phone" instead of
  "cannot be crawled".
- **Fixed**: waiting for a person no longer trips the stall watchdog (10-minute
  wait, heartbeat kept alive); a launch that lands on the phone's screen is
  followed rather than turned into a question; the "opened twice" cap only
  applies while that app is on screen.
- **Fixed**: repetition nudges before ending; blind taps and endless scrolling
  lose their tool for a round; frames report non-black share and change, so a
  blank display is measured rather than guessed.

**中文**

- **新增**：`need_verification(reason)`——模型遇到滑块/拼图验证时可以中途交给你；
  App 移到你的屏幕、对话里问你，你回复后**继续原任务**。内置检测器也会主动问了。
- **新增**：在手机自己的屏幕上爬取（托管）：两个爬取对话框都有开关；被标 ⛔ 的 App
  会直接提供这条路；目录措辞改为「虚拟屏上起不来，可以在手机上爬」。
- **修复**：等用户处理时不再被看门狗误判（等待 10 分钟 + 保活心跳）；启动落到手机屏
  改为跟随而不是问你；"打开 2 次"的上限只在该 App 正在前台时生效。
- **修复**：重复动作先提醒再终止；盲点按与无限滚动会临时收回工具；每帧回报非黑像素
  占比与是否变化，黑屏从"猜"变成"测"。

---

## 0.4.4 — 2026-11-21

`PhoneGo-0.4.4-arm64.apk` · SHA-256 `fd639ff3694c4d895fa166fc060ff56e11ba405f8daa905534e151ed613d774b`

**English**

- **Changed**: a page that jumps to the phone's screen is pulled back to the
  virtual display, and only followed after two attempts. Measured on
  小红书 → 携程: four pulls, one follow, task done in 3m31s.
- **Fixed**: the chat could hang on 执行中 forever — a `finish`-only step batch
  returned before the terminal-state handling ran.
- **Fixed**: the transcript and session index are written atomically (temp file,
  fsync, rename, `.bak` fallback); a kill mid-write could leave an empty chat.
- **Fixed**: the connection to adbd heals itself after `ssl.SSLEOFError`; a read
  timeout retries five times instead of ending the poll.
- **Fixed**: `returnToChat` no longer creates a second MainActivity instance; the
  wake lock is renewed while a task is watched.
- **Fixed**: `task_on` reads a task's own display from `am stack list` (a moved
  task used to appear under both displays and trigger pointless follows).

**中文**

- **变更**：跳到手机屏幕的页面会先被搬回虚拟屏，连续两次才改为跟随。小红书 → 携程实测：
  4 次搬回、1 次跟随，3 分 31 秒完成。
- **修复**：对话可能永远停在「执行中…」——只有 `finish` 步骤时提前返回，跳过了终态处理。
- **修复**：会话文件与会话索引改为原子写入（临时文件 + fsync + 重命名，读取回退 `.bak`），
  写一半被杀不会再出现空对话。
- **修复**：与 adbd 的连接在 `ssl.SSLEOFError` 后会自己重建；读超时改为重试 5 次而不是结束观察。
- **修复**：`returnToChat` 不再开第二个 MainActivity 实例；唤醒锁在任务期间持续续期。
- **修复**：`task_on` 改用 `am stack list` 读取任务所在屏（迁移过的任务曾同时出现在两块屏下，
  导致无谓的跟随）。

---

## 0.4.3 — 2026-11-20

`PhoneGo-0.4.3-arm64.apk` · SHA-256 `e0cef8e8d3a858eb1bd8ef0b263b82d8e43ee957e747eb648243e1ad80950f9c`

**English**

- **Fixed**: `Failed to connect to /127.0.0.1:8765` could still appear after
  0.4.2. The restart was gated on `AgentService.isReady()`, a flag that is set
  once and never cleared, so an agent that hung after starting looked healthy.
  The submission loop now restarts on ten refusals regardless of the flag, and
  `restart()` clears it before rebuilding.
- **Changed**: the failure message says the app already tried a restart.
- **Known gap**: if the agent hangs during a task, polling stops and the task is
  not resumed.

**中文**

- **修复**：0.4.2 之后仍可能看到 `Failed to connect to /127.0.0.1:8765`。重启条件挂在
  `AgentService.isReady()` 上，而这个标志只置位、从不回退，服务假死时仍显示健康。现在提交循环
  在连续 10 次拒绝后无条件重启，`restart()` 会先清掉该标志。
- **变更**：失败提示会说明"已经尝试自动重启一次"。
- **已知缺口**：任务执行中如果服务失联，轮询会停止，不会自动接回该任务。

---

## 0.4.2 — 2026-11-19

`PhoneGo-0.4.2-arm64.apk` · SHA-256 `81be9339552c1757453b6f1733f2e1961894f2ac55832d8b6404ff4144ad0d54`

**English**

- **Fixed**: a finished task could leave an empty chat. The agent brings the chat
  forward when a task ends, and the window had no launch mode, so that start
  opened a second window which read the transcript before the first had saved it.
  The window is `singleTop` now and the transcript is flushed at once.
- **Fixed**: the session list dropped every conversation listed after the current
  one (their files stayed on disk). Talking in an older chat lost the newer ones.
- **Changed**: model settings is one provider row instead of five fields. Twelve
  providers plus **Custom**; base URL, model, vision model and step budget hide
  under Advanced; a pasted `sk-or-v1-…` / `sk-ant-…` key picks its provider; saving
  runs the connection test.
- **Changed**: 自主模式 is now 花钱时不再问我 / "Never ask me about money". It only
  ever skipped the confirmation before money steps and destructive shell commands.
  It asks once before switching on, defaults to off, and a stored old value is
  reset once.

**中文**

- **修复**：任务结束后聊天可能变成空的。收尾时 agent 会把对话拉到前台，而窗口没有设置
  launchMode，于是又开了一个新窗口——新窗口在前一个还没落盘时读取记录，读到空文件。现在
  窗口是 `singleTop`，任务结束立刻落盘。
- **修复**：会话列表会丢掉排在当前会话之后的所有会话（文件还在磁盘上）。在旧会话里发消息就会
  让更新的会话从列表里消失。
- **变更**：模型设置改为「一行提供商」而不是五个字段。12 个提供商 + **自定义**；base URL、
  模型、视觉模型、步数上限收进「高级设置」；粘贴 `sk-or-v1-…` / `sk-ant-…` 会自动选提供商；
  保存时自动测试连接。
- **变更**：「自主模式」改为「花钱时不再问我」。它本来就只跳过花钱步骤和危险 shell 命令的确认。
  现在打开前会确认一次、默认关闭，旧的已存值会被重置一次。

---

## 0.4.1 — 2026-11-19

`PhoneGo-0.4.1-arm64.apk` · SHA-256 `0adc9c56162e54e4ea76ef0e8b3eb4009c5614ed0337be6092a2e49adf4811de`

**English**

- **Fixed**: a stalled agent now restarts itself. A heartbeat older than two
  minutes used to end with "swipe PhoneGo away from Recents"; the app stops and
  starts the local agent once and only asks you if that fails. `Failed to connect
  to 127.0.0.1:8765` means the app's own server is not up, and gets the same
  treatment.
- **Fixed**: the first message waits up to 100 s (it was 60) and restarts the
  agent once if it is still silent at 25 s.
- **Fixed**: "Test connection" no longer prints a raw Java exception; it restarts
  the agent and says to try again in ten seconds.
- **Added**: a `.sha256` file next to the APK. "There was a problem parsing the
  package" is almost always an incomplete download.

**中文**

- **修复**：卡住的 agent 会自己重启。心跳超过两分钟时，以前只会提示"从最近任务里划掉它"；
  现在先停掉再启动一次，只有这次也失败才让你手动处理。`Failed to connect to
  127.0.0.1:8765` 说明 App 自己的服务没起来，同样处理。
- **修复**：首次发消息会重试 100 秒（原来 60），25 秒还没响应就中途重启一次 agent。
- **修复**：「测试连接」不再直接打印 Java 异常，而是触发重启并提示十秒后再试。
- **新增**：APK 旁边附带 `.sha256` 文件——「解析包时出现问题」几乎都是下载不完整。

---

## 0.4.0 — 2026-11-17

`PhoneGo-0.4.0-arm64.apk` · SHA-256 `ca8d8d1fc2060d4a7b9a8fd07638eb9080a4fae31622e378c5efa91ab80bf6c5`

**English**

- **Added**: an English interface. Every label goes through one translation table
  (300 literals in the chat screen alone); resource strings are translated by a
  pass over the view tree.
- **Added**: Settings → Language — Follow system · 中文 · English. The app follows
  the phone's language by default.
- Notes: the agent's answers follow the language you type, and old chat history
  keeps the language it was written in.

**中文**

- **新增**：英文界面。所有文案走一张翻译表（仅聊天界面就有 300 处）；资源字符串通过遍历
  视图树翻译。
- **新增**：设置 → 语言——跟随系统 · 中文 · English，默认跟随手机语言。
- 说明：agent 的回答语言取决于你输入的语言；历史消息保留写入时的语言。

---

## 0.3.0 — 2026-11-17

`PhoneGo-0.3.0-arm64.apk` · SHA-256 `3003dbe08cfc8e5e2bf56cb2335a84977dffcd8d99b1ca67a43ffdc6b593cbee`

**English**

- **Added**: cross-app hand-over. What a subtask reads is carried into the next
  one; the search box prefers the name quoted in that report; each subtask opens
  its own app first; a step that must produce a name has to open an item and read
  its body. Measured: 小红书 → note → 「合和酒店」 → 携程, 49 steps, 200 s.
- **Added**: the phone comes back at the end of a task — the app returns to its own
  screen, a full-screen viewer is closed, the chat comes forward with the answer
  and one question about moving that page over.
- **Fixed**: false endings. Waiting stops at 20 minutes instead of six, a subtask's
  failure reason reaches the step list, a cold app gets six seconds to draw.
- **Fixed**: the start-up warm-up no longer opens other apps on the agent's display
  (it looked like the agent wandering off in a demo).
- **Fixed**: crawl leaks and crashes — the replaced display is released, shell
  calls have timeouts, the partial save no longer crashes.

**中文**

- **新增**：跨 App 传递。子任务读到的内容会带进下一步；搜索框优先使用报告里引号中的名字；
  每个子任务先打开自己的 App；要产出名字的步骤必须打开一条内容读正文。实测：小红书 → 笔记
  →「合和酒店」→ 携程，49 步 / 200 秒。
- **新增**：任务结束把手机还给你——目标 App 回到自己的屏、关掉全屏查看器、对话带着回答回到
  前台，并问一句要不要把那个页面转过来。
- **修复**：假失败。等待上限从 6 分钟提到 20 分钟，子任务失败原因进入步骤流，冷启动的 App
  有 6 秒绘制时间。
- **修复**：启动预热不再在虚拟屏上打开别的 App（演示里看起来像 agent 走错了）。
- **修复**：爬取的泄漏与崩溃——被替换的虚拟屏会释放、shell 调用有超时、部分保存不再崩溃。

---

## 0.2.0 — 2026-11-15

`PhoneGo-0.2.0-arm64.apk` · SHA-256 `ff842d55f5932e32d5ecd3cce6e666c9dac60c8ba7f52f976c3ee786e89c8453`

**English**

- First public build: the agent runs **inside** the phone and drives the target app
  on a virtual display, so the phone's own screen stays usable.
- Requirements: Android 14+, arm64, wireless debugging, the accessibility service
  (it reads the pairing code), and your own model API key.
- Added after the first upload: export/import a backup zip (pairing identity,
  maps, chats, model settings) so a reinstall does not start from zero.

**中文**

- 首个公开版本：agent 跑在**手机内部**，在一块虚拟屏上驱动目标 App，手机自己的屏幕照常可用。
- 要求：Android 14+、arm64、无线调试、无障碍服务（用来读配对码），以及自己的模型 API Key。
- 首次上传后补充：备份导出/导入（配对身份、地图、会话、模型设置），重装不用从零开始。

---

## Where the details live / 细节在哪里

Each release's full notes are on its release page — install steps, signing, the
measured numbers behind a change. 每个版本的完整说明在其 release 页面：安装步骤、签名、
改动背后的实测数据。

- Releases: <https://github.com/HKUDS/PhoneGo/releases>
- Manual for the current version: [docs/manual.md](docs/manual.md) · [中文](docs/manual.zh.md)
- First-run walkthrough: [docs/getting-started.md](docs/getting-started.md) · [中文](docs/getting-started.zh.md)
