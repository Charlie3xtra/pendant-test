# 私有联系人接口 / 0.1

所有 API 需现有 /api/identity/login 的凭据验证会话；每次认证重新检查服务端设备归属资格。匿名401、无资格403；相册成员和客户端 eligible 声明不产生系统资格。每个 GET/POST 都是实际 HTTP。返回 scope=SYNTHETIC_ONLY、interface_version=pendant-contact-message-http/0.1。

- GET /api/contacts：只当前账户的目录；拒绝所有 query。返回目录修订、联系人项 ID/显示名/目标账户、明确许可状态和版本、runtime_supported、显式长度/TTL。ALLOW 也须满足运行时门。
- POST /api/contact-messages/commands：精确 JSON 顶层 scope,protocol_version,request_id,op,fields。拒绝额外字段。request_id 为 FIC- 开头的有限引用，不是可信主体。
- message.edit：client_context_id,client_edit_generation。单调编辑代数，立即使旧预览失效；晚到低代拒绝。
- message.preview：contact_entry_id,expected_directory_revision,client_context_id,client_edit_generation,text。完整文本不裁切；不建立消息。返回 result.preview，包括精确绑定、digest、preview_challenge、proposal_id、revision=1、expires_at 与全文。
- message.confirm.synthetic：proposal_id,expected_revision,expected_digest,preview_challenge,client_edit_generation,confirmed=true,confirmation_kind=FIC_VIRTUAL_BUTTON_ONLY。只针对该账户该会话该服务 epoch 的当前全文预览。
- message.cancel：proposal_id,expected_revision。已提交只返回 ALREADY_COMMITTED_QUERY_ONLY，不能宣称撤回或未发送。
- GET /api/contact-messages/inbox：只当前 recipient；拒绝 query。每条重查系统资格、发送端该明确许可版本和当前运行门。撤销后旧已存行仍保留但读不到。device_delivered/presented/human_read 均 false。
- GET /api/contact-messages/request?request_id=FIC-...：只当前主体原回执，ORIGINAL_REQUEST_RECORDED 含 body_sha256/result/historical_receipt_only；NOT_RECORDED_AT_QUERY 仍可能在途，不能自动重发。

命令事务回执 REQUEST_RECORDED/ORIGINAL_REQUEST_REPLAY 含 request_id、body_sha256、result。SHA256 使用 UTF8、对象 key 排序、紧凑 JSON、ensure_ascii=false；数组保持顺序。重复原请求永远历史用途、不授予当前权限。HTTP 503/异常/不匹配回执为未知，保留客户端原请求日志，禁止新正向工作直到查询原请求。明确 COMMAND_REJECTED_NO_NEW_WRITE 且 terminal_no_write=true 可移除该次日志；正文冲突不当作可安全重发。拒绝的事务回执可能持久化，不能将回执行误计成正向消息/授权。

预览绑定的 runtime_binding 涵盖 authority_revision、双方 control_revision 和 grant_revision；当前 explicit policy ALLOW、匹配 policy_rule_ref/版本、目录/entry 目标/显示名、设备解析及全文 binding 全部检查。当前支持唯一 A/B 设备解析；不是账户永久最多一台的产品限制。用户资格与控制 active 分开；C 有 owner 但运行不支持409。

QA 启动进程：python -B contact_process_fixture.py NEW_OWN_DB CONTACTS-FIC-PROFILE.json；第一行 JSON 返回 pid/url。stdin STOP 或 EOF 正常退出。私有 stdin 仅测试 revoke/directory/advance-clock；不能通过 HTTP 构造 grant/admin。该进程显式使用 references/qa-v5/FIC-provision.json 和 profile，17天审计、600秒 session，只用于合成测试。服务默认 CLI 也使用同一显式 FIC provision，/contacts 操作准备 A/B，不自动发送消息。

语音/意图适配者可请求选择与预览；生成预览不能自动调用 confirm。此接口目前无可信硬件确认适配器，FIC 按钮不可冒充实物 proof。
