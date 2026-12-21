# A03 分层合成仿真

本目录是 `SYNTHETIC_ONLY` 软件场景，复用同级已冻结 `A03-mock/model.js` 与 `timing-adapter.js`，不改原文件。所有事件和场景配置必须显式带 `scope: SYNTHETIC_ONLY`；身份、权限、按钮、NFC 及确认数据为虚构值。模拟授权标志是注入的替身，不是认证、密码学或真实设备证明。实验 profile `synth-dispatch60-stage30-proposal60`、`0.1.0-experiment.1`、`protocol_version=0.1` 显式加载自 A01 原文件，A06 REVIEW_ONLY/null 不补值；各期限仅合成实验值。

最新产品决定的合成增量使用 `scenario-v2.js`、`tests-v2.js` 和可选 `run-v2.js`；旧入口及其 31 条基线保留供审计，不代表最新离线授权策略。增量的 BLE 本地消息与音箱均只是合成事件，详见 `最新决策与合成增量.md`。

`scenario.js` 是能力/事件层，提供离线时钟/提醒/动画、内存日志队列及合成快照恢复、虚构朋友发现、调用原多人状态机、调用原预览和明确确认适配器、11 个固定合成音轨 ID 及底座事件。`fixtures.js` 是合成输入；`tests.js` 是断言。`run.js` 是无第三方依赖的 Node.js 可选入口（当前机器未找到 Node，命令行入口尚未运行），从本目录运行示例：

```text
node run.js <A01合成profile的绝对路径> <A01合成fixtures的绝对路径>
```

本轮实际使用已有 `functions.exec` V8：读入原 model、timing adapter、本目录三文件及 A01 两个 JSON；先分别以 `new Function` 创建 model 和 timing，将这两个对象和 profile/fixture 注入 `scenario.js`，再注入 `tests.js`。具体记录见 `运行证据.md`。没有运行 `run.js` 的 Node 命令；不要将 V8 内存执行误报为 Node CLI 或固件运行。

快照恢复只是调用方手动传递的内存对象，不是真实掉电持久化；ACK 与授权都是注入测试值，不是服务端回执或真实权限快照。模拟发现不等于 BLE，曲目 ID 不包含音频/NFC 射频，底座事件不模拟供电、音质、I2S 或蓝牙。没有屏幕渲染、实际上传、调度、音频播放或真实 HAL。未来板卡、屏幕、输入件、GPIO、底座与音频方案均未冻结。

硬件候选继续保留 Waveshare 一体板和 XIAO/M5 模块化方案；底座音频候选继续保留 DFR0782 UART 模块与经典 ESP32。**具体板卡和音频路线均未冻结**，也没有被本仿真选定。参见 `覆盖矩阵.md` 和 `运行证据.md`。
