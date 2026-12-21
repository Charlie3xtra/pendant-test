# 表达消息最小纵向切片 r8

当前为可运行的本机虚构候选，待独立 QA 对实际哈希复核；不是生产协议或发布批准。r6/r7 冻结不改。

## 已实现链路

两份原创代码原生样例：纸星向你挥手（五帧几何动画）、两笔小心意（九个带时间顺序的笔事件，含两次 pen-down/up）。文件为 expression-fixtures/samples.json，源生成逻辑在 expression_model.py。128×128、960ms、块数/坐标/时间上限都是内部实验参数，不冻结产品标准。

纯校验器验证总体内容 SHA256、每块 SHA256、块数量/顺序、资源版本、坐标与笔顺。纯渲染器按模拟时间执行全部操作，抬笔后另起路径，旧 run ID 不推进新会话。每一步从资源重建应有状态，损坏的 cursor/路径状态不能伪造完成。SVG 只生成受限几何，不加载外部素材或脚本。

实际闭环：选择样例并保存本地草稿 → 在发送挂件模拟屏核对内容、固定收件人乙与明确云路由 → 创建预览 → 虚拟实体键确认 → 实际 localhost HTTP/独立 SQLite 保存 → 接收模拟设备保存 → 接收端渲染时间线实际执行至完成 → 独立展示回执。发送成功、校验通过或一次 render-start 响应都不等于展示。回执文字不称人已读。

草稿允许离线保留，但没有可执行确认；离线创建预览返回 OFFLINE_NOT_QUEUED，零提案/消息任务。恢复只读或协调状态，不自动预览、确认或发送。当前表达仅接通明确 cloud_simulated；选择附近表达会使旧确认失效并返回不支持，无静默回退或 BLE 伪回执。保留的文字/BLE 模型在 /legacy，不冒充表达 BLE 已接通。

## 绑定评审与实现

内部 domain 为 expression_local_experiment，沿用 SYNTHETIC_ONLY 与既有事件外壳。新字段/资源 schema 均为本地实验，不另造生产协议。

草稿 binding 覆盖 actor、固定 recipient、route、sample/resource 身份、resource_version、content_sha256。完整资源及该 binding 以规范 JSON 存入既有 proposal.body，既有提案摘要因而覆盖完整内容、资源版本、路由、收件人以及原 revision/policy/expiry。新草稿 ID、binding_hash 与 expression_proposals 绑定；确认同时核对当前草稿、整个 binding、原摘要/挑战/物理 fixture。确认前再次验证资源及重算完整提案摘要，存储中换资源也不能挂在旧摘要上提交。

更换内容、资源版本、收件人或路由会先记录持久状态意图，再在同一 SQLite 事务使旧表达预览失效。SQL 忙时保留 r7 的已知意图和待对账门禁，恢复只能协调状态，不能恢复旧可执行确认。同键变内容返回冲突。已提交结果始终查询原 ID，不重新提交。

渲染会话有独立 run_id 与接收端当前 head；开始新接收呈现使旧运行 superseded，旧 tick 无法写新回执。重启中断未完成运行、清除活跃 head，保留实际已提交和已发生回执；不自动恢复播放或发送。资源/会话损坏或不支持仅写 FAILED 状态，保留接收保存，不写呈现、不重发。原手动 present 对表达消息被拒绝，只允许接收渲染状态机完成后内部写一次展示回执。

只读重播使用 GET 和纯渲染计划；不写 message/receipt/event_sequence、不提醒，不作为新呈现事件。手机通知在实验状态中默认 false，代码不调用系统通知或推送权限。

## r7 界面门禁

旧 r7 逻辑页面及脚本保留；新表达页也执行相同失败关闭原则：初始/POST 开始/读状态失败或不完整时关闭所有云副作用操作，按钮 disabled 与处理器守卫双重检查。只有完整新 GET 状态才重新计算。新选择未保存也停用旧确认；收到完整当前草稿后才可创建预览。恢复不触发消息、渲染或重播。播放中的失败会停止客户端推进，须明确操作继续；旧定时回调仍受 generation/run_id/head 隔离。

## A06 独立候选评审

已只读捕获 expression-adapter-r8/adapter.py、fixtures.json、test_adapter.py。其资源整体纳入绑定及区分云 SQLite/附近 RAM 的思路可参考，但未导入本工程运行时，原因如下：

| 对照 | A06 独立候选 | 本切片 |
|---|---|---|
| 接口 | 直接 Adapter.prepare/confirm/receive | 真实 /api/event + 明确实验 domain |
| 资源 | expression-fixture/1，frame 索引或 stroke events | FIC-EXPRESSION-EXPERIMENT/1，完整几何/带时间笔迹及分块/总校验 |
| 数据表 | 同名 proposals/messages 的独立简化结构 | 兼容原 Store，另建表达关联/草稿/渲染表；不能共库运行其 Adapter |
| 门禁 | online/grant 等调用者 fixture 参数 | 原 Gateway 当前 RAM 与 SQL 保守门禁、持久安全日志 |
| render | 验证 raw 与资源相同后置 presented | 按时间执行纯渲染器，完成才写独立回执 |
| 路由 | 独立附近 RAM 实验 | 表达 BLE 未接入；不暗中拼接其 RAM 状态 |

这些字段不能直接互认或把独立直接 Store/Adapter 测试当统一 HTTP 通过。生产摘要/资源身份/鉴权、跨端接口仍需单独协调；独立候选没有替代当前已验证失败关闭和接收渲染器。

## 测试及范围

新增定向测试分纯模型、真实 HTTP/SQLite、最小 DOM 经真实 HTTP 三层记录，不与原团队报告混算。完整 run.py all 还重新运行继承的 r7 回归；准确本轮总数与失败数见 evidence/test-results.json。表达 HTTP 证据见 expression-http-flow-r8.json，UI 请求序列见 expression-ui-happy-r8.json、expression-ui-fault-r8.json。

用测试专属 Handler 的 /__fixture/recover 和 GET 503 注入配合真实 SQL 写锁，验证写 503 + 读失败后的双重门禁；这些控制路由不加入实际 ExpressionHandler。Node VM/最小 DOM 不证明浏览器画面、键盘、读屏、CSP 或实体显示；纯 SVG/状态机完成只证明本机模拟渲染，不是物理屏幕。

已接通两个固定样例的选择/预览/确认/接收/播放/重播；尚未实现自由绘制编辑器、真实语音识别、表达 BLE 传输、生产鉴权、真实通知、硬件/射频或跨端执行。跨端执行 NOT_EXECUTED，所有服务器操作交指定 DSH；本轮无 SSH、现网/权限修改，也未绕过浏览器拒绝。
