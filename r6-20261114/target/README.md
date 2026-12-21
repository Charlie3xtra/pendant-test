# 智能挂件统一端到端本地模拟

r6 修复 SQLite 忙时 RAM/SQL 状态分裂：持久状态意图、事务对账及保守门禁阻止旧预览离线提交；取消/撤权跨重启恢复。当前为本机回归通过的修复候选，待独立 QA 复核，未宣告验收，详见 `R6-REVIEW.md`。r5 回执归属修复及历史基线保留。

最新入口为本机可交互仿真：`run.cmd serve --port 8765`，打开 `http://127.0.0.1:8765/`。它实际执行 A06 SQLite 云模拟事务并复用 A08 事件控制器，支持 A09 虚构 UID/11 曲导入和 A10 状态图。操作、接口与准确验收边界见 `INTERACTIVE-README.md`、`interactive-interface.json`；下方 demo/candidate 仍是可保留的记录复放入口。

此工程在本机 Windows 的独立目录运行，用一条事件链串起开箱、离线配对、唱片、双方已授权朋友相遇、消息预览与实体输入确认、云模拟收件与附近本地消息模拟。所有身份、设备、正文与媒体描述均为虚构；新增 API 仅监听本机回环地址，不接真实业务服务，没有真实录音、用户消息、媒体播放或设备操作。

## 运行

在 PowerShell 执行（无依赖安装、不改执行策略）：

```powershell
Set-Location -LiteralPath 'C:\Users\Charlie\Documents\Codex\2026-11-14\smart-pendant-unified-sim\outputs\pendant-unified-sim'
.\run.cmd all
.\run.cmd verify
```

`all` 依次实际执行统一接口测试和复制来的唱片引擎测试、七条贯通场景、生成本地演示和 ZIP、校验目录及 ZIP。默认使用本机已有的便携 Python 3.14.10，完整路径记录在 `run.cmd` 和 `evidence/environment.json`。没有把 Python 装进 ZIP。

其他电脑需已有 Python 3.10+，在本目录执行 `python run.py all`，或设置 `PENDANT_SIM_PYTHON` 为现有解释器的绝对路径。便携版隔离 `_pth` 由入口显式加入本工程模块目录；不修改解释器或系统策略。双击 `run.cmd` 也会执行 `all`。

单项运行及精确复放：

```powershell
.\run.cmd test
.\run.cmd scenarios
.\run.cmd integration
.\run.cmd replay --events evidence/events/main-online.json --out replay-main.json
.\run.cmd build
```

`replay` 接受完整合成事件数组；事件必须含 `scope: SYNTHETIC_ONLY`、`protocol_version: pendant-sim/0.1`、固定虚构 `actor`。自由编排只限已实现事件与虚构 fixture；不存在真实服务连接配置。`build` 要求已有通过的测试证据，且会重新执行场景比对记录；改源码后应运行完整 `all`。

## 本地演示

双击 `demo.html`。它内嵌真实运行生成的场景状态，不需要 HTTP 服务、网络或 Python。可选场景、上一步/下一步、拖动时间轴、自动复放和查看原始事件。页面按钮只控制复放；事件中的 `physical_button` 是合成输入，不能证明设备实体按键被按下。动画只用于示意，实际音频/视频字节均不存在。

演示为记录复放，新增事件用 CLI 同一 Python 引擎执行。`demo-template.html` 是构建模板，不能当作已生成演示使用。浏览器视觉验证状态以 `evidence/ui-validation.json` 为准，未执行前明确标 `NOT_EXECUTED`。

新增可选整合候选 `candidate.html`：实际复用 A08 原 CSS，显示统一引擎的只读投影；A06 复制适配器只作网络/离线云预览旁路观察。`run.cmd integration` 核对 7 条场景、134 个完整事件输出与基线一致。在线授权、确认、回执及 A08 原应用/产品/时序处理器均未替换现有链路。详见 `INTEGRATION-REVIEW.md`；原核心逻辑与 BX40 修订相同。

本轮浏览器工具因 URL 安全策略拒绝 `file:`，没有打开页面或尝试绕过；因此浏览器视觉与实际控件操作均未验收。另在 functions.exec V8 的最小 DOM 替身中执行控制器检查、遍历全部记录帧，结果见 `evidence/controller-check.json`；这是脚本检查，不是浏览器验收。七个导出事件文件还通过 CLI 逐一精确复放比对，见 `evidence/replay-check.json`。

## 结构与证据

- `contract.json`：最小统一输入/输出、路由、回执、实验与未决参数。
- `core.py`：统一状态与事件分发。`scenarios.py`：七条场景及跨组件断言。`test_core.py`：通过公开事件 API 测试。
- `vendor/turntable/`：最新本机唱片工程的按字节复制源；实际运行 `model.py`，不修改副本算法；复制来的 40 项测试在本工程重跑，旧报告保留为历史参考。
- `references/`、`evidence/source-manifest.json`：五专项、唱片、QA 和本轮 A06/A08 材料共 37 份来源 SHA256。QA 原报告对 BX40 的产品分类保留原字节；本工程的分类审阅见 `BX40-REVIEW.md`。
- `evidence/test-results.txt/json`：本轮测试原始日志及结果；`evidence/scenario-traces.json`、`scenario-summary.json`、`events/`：场景输出与可复放输入。
- `SOURCE-AND-LIMITS.md`、`CHECKLIST.md`：来源、限制、未实现功能及验收映射。
- `SHA256SUMS.txt`：所有交付文件（排除自身及 Python 缓存）的 SHA256。相邻 `pendant-unified-sim.zip`、`.zip.sha256`、`package-verification.json`：ZIP、整包哈希和 CRC/字节核对。

## 产品语义

未绑定可看非敏感欢迎与虚拟时钟。配对只模拟 App 身份与归属 fixture、一次性挑战和实体按键事件；没有真实认证。私人视频必须已模拟绑定并通过 App 身份门，可跳过、主动选择描述符及回看；挂件不启用触控。

唱片放入和 NFC 识别合成进入复制引擎，移除是独立可信的模拟在场边沿，不能用 NFC 丢读代替。拿下在同一事件停止唱片音频状态。蓝牙连接时始终优先，即使空闲也不切唱片；唱片只可模拟转动、不播放且不显示唱片信息。5000 ms 无连接窗口、120 ms 解析和断连已有盘等待明确确认属于实验，不是产品决定。没有引入任何空闲后自动切换规则。

两位朋友须已绑定、双方启用且拥有最后同步的相遇许可。离线不因时长失效，远端撤权直到同步才知道，本地关闭立即禁止本机操作。`nearby` 仅是合成可达性，不是 BLE 发现。**双方朋友许可仅用于此两人相遇实验，不能泛化成一般活动或照片 ACL。** 本工程没有一般活动 ACL、照片上传/相册 ACL；自动参加字段仅演示初始化说明确认、关闭和同轮退出不自动重入。

消息仅固定虚构候选，不能冒充实际 ASR 或 AI。预览绑定收件人、正文、路由、修订、挑战、摘要与实验截止；只有匹配的实体按键事件可提交。无网络不发云消息、不建待联网执行队列，重连不会自动发。**本模拟的明确实验规则**：发送方提交前断网立即作废其所有待确认云预览，即使离线期间从未按确认也一样；重连须主动重新预览、使用新挑战作实体确认。新的 `proposal_id` 只是此模拟的预览标识，不据此冻结生产业务 `intent_id` 的更新/保留规则。接收方掉线不作废发送方预览；已提交/提交结果未知仍查询原消息。附近 BLE 模拟必须明确选择，双方许可与当前可达性重检，无自动云回退，云可达性变化不自动作废附近预览。

三层回执分别是 `COMMITTED_SIMULATED`（模拟服务器在 RAM 保存）、`RECIPIENT_PERSISTED_SIMULATED`（模拟设备在 RAM 保存）、`PRESENTED_SIMULATED_NOT_HUMAN_READ`（设备模拟展示一次）。这里的 persisted 是被模拟的语义，实际没有磁盘事务或掉电持久性，展示不代表真人已读。已提交云消息的收件方稍后上线投递，和发件方离线排队是两种情况。

语音处理同意与可选排错录音留存同意分开。这里只产生固定候选或排错元数据，没有麦克风、ASR、录音、上传或自动删除。留存期产品值仍为 null，显式传入 14/30 的元数据测试不选择产品默认。真实删除及副本策略均缺失。
