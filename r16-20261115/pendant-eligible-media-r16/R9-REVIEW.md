# r9：表达 Nearby 的最小独立切片

本版实现两份 r8 固定原创资源的 Nearby 表达路径。使用真实本机 HTTP，链路与双方挂件由同进程模型模拟，消息/接收回执/呈现回执只在 RAM。不是 BLE 射频、生产协议或真实物理按键认证。A08 自由手写编辑器独立验证，未导入本轮。

先在根页面建立双方虚构绑定与同步许可，明确选择附近路由并保存草稿，再预览、虚拟实体键确认。双方逻辑离线但附近可达时，可以经过实际 HTTP 完成链路接受、接收保存、渲染完成、只读重播。链路接受不等于接收保存；完成时间线才产生展示回执，展示不代表人已读。云控制路径仍在本机 SQLite。

## 已实现的边界

- Nearby 使用最后同步的模拟许可，状态和页面显示来源、revision、last_synced_ms 及未同步远端撤权可能未知的风险。已知撤权、本地朋友开关关闭立即拒绝，即使 SQL 镜像忙也先限制 RAM。没有新增生产缓存有效期规则。
- 附近不可达不预览/确认/投递、不排队；恢复不会复活旧预览。取消、草稿/资源/收件人/路由变化、许可变化都要求新预览。确认绑定完整资源身份与摘要，复用原 r8 校验器和纯时间线渲染器。
- 未知结果保留原路由/原提案 ID；已确认消息仍绑定原 message_id。页面在敏感请求或原 ID 查询前立即保存并显示该目标，任何错误或 UNKNOWN 都不换目标。切路由、历史选择与草稿操作不能替换待查目标。查询返回 UNKNOWN 时，接收/展示字段为 null，不能说成未发送。没有自动重发或云回退。
- 接收显示头统一以 route/run_id/message_id/generation 隔离。两路旧回调都被服务端拒绝；从 Nearby 回到旧云消息须明确创建新的渲染 run。已保存载荷损坏只记展示失败，不重发。
- 真实子进程停止后启动不同 PID：Nearby 草稿/预览/消息/回执/run/显示头清空；云已提交 ID/回执保留，未完成云渲染中断。重启后旧 Nearby ID 查询是 UNKNOWN，不从云历史或持久键元数据推断收到/展示。
- 跨路由同键冲突由 SQLite 的 actor/key/route/fingerprint/epoch 元数据保护。这里没有 Nearby 载荷、message_id、接收/展示记录或发送任务。前一进程 Nearby 键只能提示结果未知，不恢复或补发任务。安全日志仅保存限制/失效元数据，不保存附近消息。

## 入口与证据

`run.cmd serve --port 8769`，根页面为 r9；`/r8` 是保留的云页面，`/legacy` 是旧逻辑界面。默认数据库 `work/local-http/FIC-expression-r9.sqlite`，不接触 r6/r8 正在运行的库。`run.cmd all` 复跑全部测试、7 个规范场景和候选比较并构建 r9 ZIP。完整日志在 ZIP 外 `final-run-r9.log`，解压复跑与同版 QA 回执也在 ZIP 外，避免反写冻结包。

本轮新测试覆盖纯模型、真实本机 HTTP、原样客户端最小 DOM 加真实 HTTP、两类 UNKNOWN 故障和不同 OS PID 的重启。最小 DOM 是替身，不能作为浏览器布局、键盘、读屏、CSP 验收。独立 QA 结论以冻结 ZIP 的逐文件匹配回执为准，早期快照结果不能代替最终包。

QA 的 N9-UI-UNKNOWN-01（逻辑链路未知后切云查询错目标）与 N9-UI-UNKNOWN-02（双失败时原 ID 提示未立即更新）已补实现及回归；独立关闭以最终回执为准。

## 兼容与移交

r8 的 core.py、expression_model.py、expression_service.py 和两份资源保持原字节；扩展在 nearby_expression.py / nearby_expression_service.py。A06 expression-contract-r9 只作为带哈希参考，未实例化其 Adapter、未导入不兼容的 expression-fixture/1 schema 或同名表。其独立缓存/未知回执模型不能代替本版 HTTP/时间线证据。

`portable_contract.py --out NEW_ABSOLUTE_DIRECTORY` 是只需 Python 标准库的最小可移植合同入口：启动并停止自己创建的回环子进程，生成全新的虚构 SQLite、调用/源码哈希与合同回执，不下载依赖、不读密钥、不连生产。`DSH-HANDOFF.txt` 说明服务器专线执行边界。当前仅本地执行；r8/r9 均未获服务器或跨端验证，不能引用 r6 替代。

冻结 r6/r7/r8 ZIP、目录、历史回执和旧输出均不修改。无 SSH、现网、权限调整或浏览器拒绝绕过；手机通知默认关闭，语音/自由编辑器/真实射频/实体设备/生产鉴权/跨端均未验收。
