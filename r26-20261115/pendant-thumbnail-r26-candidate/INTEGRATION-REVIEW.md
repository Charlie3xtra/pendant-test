# A06 A08 最小整合候选审阅

修订 `a06-a08-integration-r3`，2026-11-14，本机 Windows。候选入口 `run.cmd integration` 与 `candidate.html` 已生成；`run.cmd all` 会一并运行并打包。现有 `core.UnifiedSim` 的业务逻辑保持 BX40 修订原字节，原有 `demo.html` 继续可用。

## 只读兼容性审查

| 来源 | 可兼容部分 | 不能直接接管的部分 | 本轮决定 |
| --- | --- | --- | --- |
| A06 `a06-python-adapter/0.1.0` | 共享信封、虚构 actor、网络与离线云不排队 | 在线预览和确认返回未实现，内部状态不是完整统一快照 | 复制原件，仅作可选候选中的网络/预览旁路观察器；原统一引擎产生所有权威模拟输出 |
| A06 fixture 授权/回执扩展 | 可独立研究快照与基本去重 | 不是共享事件；回执样例未绑定收件人、内容摘要或会话，仅 message_id 去重不够 | 不接入。候选拒绝这些扩展，不能写统一权限或消息 |
| A08 `ui-validation` | 离线欢迎、公开/私人内容区分、焦点 CSS、aria-current 意图 | 自有 state/product 与统一状态不同，pair-verify 是合成布尔，无完整预览/挑战/回执映射 | 只原字节复用 style.css；另写只读投影，不运行 A08 原处理器 |
| A08 消息/产品处理器 | 独立 UX 样例 | UNKNOWN 有调用等待语义，不能直接当 commit_unknown；活动、视频、同意、音源字段不能替代统一权限和状态 | 继续独立，不将 App 点击升级为实体确认、服务授权或真实收件 |
| A08 时序观察器 | 独立 A01 合成实验 | protocol_version=0.1、profile、60/30 秒域不同于统一信封和 20 秒提案实验 | 不自动转换或接入，不冻结生产期限 |

附近本地消息、活动照片 ACL、隐私删除、原生 BLE/USB、身份与密码学均没有通过这次 CSS/观察器整合获得实际实现。相遇的两人朋友条件继续不能推导一般活动/照片 ACL。

## 真正集成的代码路径

`IntegrationCandidate.dispatch` 先调用原 `UnifiedSim.dispatch`。对已被原引擎接受的 network 和 message_preview 事件调用复制的 A06 代码，仅将其结果写入旁路 audit。网络结果和离线云拒绝须相符；在线预览的 `AUTHORITY_RESOLUTION_NOT_IMPLEMENTED` 只被记录，不能覆盖原预览。确认、提交、查询、接收、展示仍由统一引擎独立处理。候选返回的完整事件对象与原引擎逐字段一致。

候选页内嵌从统一状态生成的只读 project() 结果，实际引用 A08 原 style.css，并沿用 aria-current 和禁用控件后的焦点回退概念。场景/进度按钮只复放，不建立第二套设备、活动或消息状态，不提供发送或替代实体确认按钮。CSS SHA256 及运行源码指纹在 `evidence/integration-candidate.json`。

重连强制刷新未提交云预览沿用 BX40 的**明确本地实验规则**。生产业务 intent_id 是否更换未定，A06/A08 的独立样例没有改变这一边界。服务器保存、接收设备保存、设备展示分别投影；真人已读始终为 false。

## 验证与限制

- 原有 73 项、新增 8 项候选集成测试和复制后重跑的 A06 8 项测试共 **89 项 Python 测试通过**，按组在 `evidence/test-results.txt/json` 留证。
- 7 条场景、134 个完整事件输出由候选与基线精确比对通过。至少一条离线云请求实际经过 A06 旁路核对。三层回执、附近不宣称云保存、视频门槛、重连实验与 unknown 查询、扩展事件拒绝均有集成测试。
- A08 原 product-mock.js 的 10 项纯函数合成检查在 V8 通过，见 `evidence/a08-pure-state-review.json`。这是对源码子集的执行审阅，**原 regression.html 的 DOM 回归仍未执行**。
- 候选控制器在 V8 最小 DOM 替身中的结果见 `evidence/candidate-controller-check.json`；不代表浏览器、真实键盘、屏幕阅读器、窄屏或视觉验收。之前的浏览器本地 URL 安全限制保持，未绕过。

## 来源与备份

共 37 份按字节复制的参考来源：此前 26 份，加 A06 4 份、A08 7 份。没有复制或宣称集成 A08 全部 18 文件包；只复制必要样式、处理器审阅源与说明。精确路径、用途及 SHA256 见 `evidence/source-manifest.json`。构建校验副本和原件哈希，所有写入都在本任务目录。

上版 ZIP 与收据保存在本任务 outputs/history/before-integration-r3；新 ZIP、实际运行日志、解压复跑和 Library 收据随本轮更新。其他专项继续在独立目录，不因这次最小整合被签收为完整后端或朋友端。
