# r10：朋友端自由手写到两条明确传输路径

本版在独立目录继承冻结 r9。朋友端 Web 编辑器产生手写候选，经受限导入成为本地草稿；随后在发送设备的只读完整预览核对内容/收件人/路由，以公开虚构 physical_button fixture 确认，再明确走本机 SQLite 云模拟或 Nearby RAM 链路模拟，接收保存后逐笔渲染。挂件保持非触屏，虚拟键不构成可信物理认证。

## 编辑器来源与适配

A08 当前 editor-core.js 固定 SHA256 为 e697515f209769a431729ab6c52e30a007027b7f732068d04eaa81f5c8ce7edf，editor-ui.js 为 cece59596336b10dfd4e43f2bf6044b96814f3f34671abe2cb63b241b508e19b。独立 Pointer 复核在这些字节下纯模型6项、DOM替身20项通过，未复现所给线索为功能缺陷。它不证明浏览器原生捕获/系统手势/实时重播，也不证明 r10 动态导入或投递。

原样副本保存在 references/a08-editor，独立锁定回执在 references/editor-pointer-qa。旧发布 ZIP 的 UI 不同，未用其替代本次接受版本。friend-editor-core.js 与锁定 core 原字节相同。friend-editor-ui.js 只在原 UI 正文之外增加函数作用域和只读变更观察桥；正文完整保留，不替换指针处理器。桥在原 changed() 结束后通知本版控制器，以便立即关闭旧确认。适配器及 r10 控制器需要另外的链路 QA，不把组件26项算作 r10 验收。

A08 对原样 r8 Python 校验器的8个资源兼容向量作为来源证据保留；本版仍使用同 SHA 的 expression_model.py，未放宽其 schema、时序、分片或渲染校验。编辑 revision 与固定 resource_version=1 分开；完整内容摘要和编辑上下文参与确认绑定，不冻结生产资源版本策略。

## 受限资源入口

resource-expression-interface.json 为本实验接口。expression_resource_experiment / expression_import_draft 仅接受固定 FIC-EXPR-EDITOR 的 handwriting 资源：128×128整数坐标、resource_version=1、3000ms、至多64块、规范 UTF-8 JSON 至多16384 bytes。根/块/事件字段精确匹配；每块和全包均校验 SHA256、顺序、落笔/移动/抬笔闭合。每笔至少两个点，单点触笔按 A08 输出的同点 move 表现为可见退化线段。标题由服务生成，不接任意文本、URL、SVG、脚本、媒体、确认或外部资源。

导入只建本地草稿，不产生可执行确认、消息、接收或展示回执。固定发送者/收件人 FIC-D-A/B，路由必须显式指定；错误载荷拒绝且不创建业务。云草稿仅在明确选择云模拟后保存在自有 SQLite/安全日志；Nearby 新载荷、提案、消息、回执、运行均只在进程 RAM。SQLite 的跨路由幂等键元数据与编辑/限制日志不持久化 Nearby 新载荷或投递结果。

## 编辑变更、失败关闭与不可变确认

服务为每进程发 editor_epoch 和单调 edit_sequence；客户端 editor_revision 单独绑定。编辑或路由改变立即使界面旧确认失效，发送限制性 expression_edit_barrier，服务先限制 RAM、持久化失效元数据，再协调 SQL；SQL 忙不会让旧确认恢复。旧异步导入的 epoch/sequence 不匹配时不接受，不把候选自动改成新意图。任何新内容/收件人/路由/编辑上下文变化须重新明确导入、设备预览和确认。

控制器只串行处理限制性编辑元数据与用户明确点击的本地导入，不排消息发送任务。失败后剩余状态操作保持关闭，完整刷新及新一次明确导入才能继续。导入在途时再画一笔，会丢弃旧完成结果并在服务记录后续失效；旧 ACK 不重开确认。确认结果未知时保留原 route/proposal，切路由或编辑不能替换待查询目标，不能导入/补发另一条消息。只刷新或查询原结果，沿用 r9 的按钮及处理器双重门禁。

发送前 SVG 是受限候选的完整只读投影，不是发送或展示回执。接收保存与时间线完成后的展示分别记录；3000ms 内按原始 pen-down/move/up 重放，每笔独立路径。两路仍共享 route/run/message/generation 显示头，旧回调拒绝；重播只读，不新增消息/回执/提醒。展示不代表人已读。

## 重启、运行与移交

真实不同 PID 的重启应清空 Nearby RAM 和接收头；云保存的完整候选、原消息 ID 和真实发生的回执保留，未完成运行中断。编辑 epoch 改变，旧编辑 token 不能重新建立确认；本页画稿也不从云历史恢复成可发送操作。消息不自动恢复或重发。

运行 `run.cmd serve --port 8770`，默认自有数据库 work/local-http/FIC-expression-r10.sqlite；根页面为 r10，/r9 和 /r8 保留旧页面，/legacy 保留旧逻辑入口。run.cmd all 重新运行全部测试、原7场景及候选比较后构建本版 ZIP。完整日志、解压复跑、最终独立 QA 同版回执和备份回执在 ZIP 外单列；冻结包内的“待独立 QA”状态由包外最终回执补充，不反写冻结包。

portable_freehand_contract.py 是 Python 标准库的服务器专线合同入口，只创建自己的回环子进程与 FIC 库，证据写入包外全新目录。服务器仍交指定 DSH；当前本版没有服务器、跨端或生产验收，不引用 r6/r9 替代。无 SSH、现网或权限修改。

r6–r9、旧 ZIP、原1116份输出及其字节/mtime全部冻结；手机通知默认关闭，无真实用户素材、账号或设备。浏览器视觉、键盘、读屏、原生捕获/手势、实时触控绘制、真实 BLE/射频、硬件、生产鉴权/物理认证均 NOT_EXECUTED。不绕过已发生的浏览器拒绝。
