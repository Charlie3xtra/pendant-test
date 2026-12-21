# r17 联系人文本通讯：可运行的本机合成软件候选

本候选从冻结 r16 b2254a65afc70c76d6cd38df9de5645f34f0f9923100605d11d5259b62075a50 独立复制。新增每人预设联系人、服务端选人解析、消息全文预览、明确合成确认、SQLite 原子去重提交和当前授权收件箱，以及可交互中文网页 /contacts。r16 原文件和既有候选没有被改写。R16-BASE-README.md 及旧 evidence/references 为历史资料，不能当作本版验收。

使用 Python 3.10+ 标准库及已有 Node 20+；不安装依赖。只监听 127.0.0.1。全新自有 FIC DB，不迁移旧 r16 库。已有联系配置指纹不同也拒绝。所有账户、设备事实、联系人、文字及按钮均为合成夹具，没有外部发信、物理设备证明或真实身份认证。

启动：
```text
python -B serve_contacts.py --db NEW_OWN_R17_WORK/FIC-contact.sqlite --profile CONTACTS-FIC-PROFILE.json --port 0 --max-text-codepoints 256 --preview-ttl-seconds 120 --log-retention-days 17 --session-ttl-seconds 600
```
首行 JSON 返回 URL，打开其 /contacts。公开合成口令为 FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT（B/C 换末字母）。分别登录 A、B 并明确点击“准备当前 A/B 合成运行状态”；随后登录 A，明确选择“虚构乙 · B”，写完整文字，生成预览，核对姓名、服务端账户/设备、全文、摘要、到期，再点击明确提交。切到 B 登录，读自己的授权收件箱。切换账号立即清除旧主体和预览。C 有合成设备归属事实，但没有 C 消息运行时。未配置许可的联系人即使可见仍被拒绝。

CONTACTS-FIC-PROFILE.json 是本版明确逐案例许可事实：AB ALLOW 与 BA ALLOW 各自配置，不推导反向关系；另有 DENY、缺失许可及 C 无运行时负例。目录可见不是发信许可。一般好友方向、同名规则、生产联系人限额和非好友共同相册规则仍未定案。256 Unicode 码点、120 秒预览、17 天审计、600 秒会话只属于这里显式传入的本地配置，不是生产默认值；不自动裁切全文。

联系人命令使用新的私有接口 /api/contact-messages/commands，版本 pendant-contact-message-http/0.1；没有放开旧 /api/event 的消息白名单。服务端依据已认证 session 和当前 owner/资格解析账户与设备，拒绝客户端 actor/recipient/AI 字段。预览绑定主体、会话、服务 epoch、联系人/目录/许可版本、运行权限版本、全文及摘要、编辑代数、挑战与到期。改字、换人、离线、撤销、目录变更与重启使旧预览失效。收件人可离线；提交只是本机服务器持久化，不声称设备送达、展示或真人已读。

contact_messages 是此联系人文字域的唯一规范消息表，与提案提交状态及原请求回执同一 BEGIN IMMEDIATE 事务提交，proposal_id 唯一；不复制进旧表情 messages，也不把旧表情页面当作本版文本收件箱。相同请求 ID 不同正文拒绝，相同提案重复确认只查已有结果。响应未知保留按主体/原请求独立键保存的摘要日志；只 GET 原请求，不自动重发，不把历史预览回执重新激活。未查询到仍可能在途，维持未知。浏览器仅在 RAM 保存口令结果/token，localStorage 不保存口令/token/全文；原请求查询仍需当前已认证主体。

SQL busy 不排队正向工作。编辑、取消、撤销等限制先在 RAM 关闭，再 fsync 限制日志及 SQLite 收敛；重启可恢复限制。fixture_restrict 和测试进程 stdin 仅是自有合成测试控制，不是 HTTP 管理员/授权入口。首次完整测试发现未知响应错误分类不清；旧日志/旧源码片段保留在 evidence/r17-pre-freeze-history，修复后按原未知结果期望复测。

复验（输出目录必须不存在且在包外）：
```text
python -B test_contacts_http.py --out NEW_OWN_CONTRACT_OUT
python -B portable_contacts_contract.py --out NEW_OWN_PROCESS_OUT
python -B test_contact_identity_regression.py --out NEW_OWN_IDENTITY_OUT
```
16 个合同场景实际执行；source 首轮修复后 16/16、403 次 HTTP。独立进程合同 source 33 项、94 次 HTTP、两个实际 OS PID；包含从新库通过实际 UI 控制器准备 A/B、进程重启、会话失效及撤销。JS 使用实际网页 ID、最小 DOM 与真实本机 HTTP，明确不是原生浏览器验收。最终 ZIP 解压复跑结果另在包外发布，source 证据不冒充最终 ZIP 证据。未全量复跑旧 306 单元向量。

API-CONTACTS.md、CONTACT-API-EXAMPLES.json、ACCEPTANCE-R17.csv 提供接口和 QA 入口。现阶段独立 QA 尚未对本 r17 固定 ZIP 验收，作者测试不算独立 QA。r16 独立 QA 324/324、204 HTTP 是单独旧版本结论。

本候选未执行、导入或集成 A08；未更改审批/权限/共享规范，未 SSH 或操作生产服务器。没有通用 PNG、语音 provider、视频持久化、原生浏览器或实物端到端接入；其他专项交付须另做合同适配及独立集成验收。保留字段及真实服务接入仍在后续范围，不能宣称完整产品已完成。

现有身份与旧表情路径的18条原有回归预期，实际改用 ContactGateway/ContactStore 执行：18/18通过，273次HTTP。不是仅运行旧 AccountGateway 的无影响回归。
