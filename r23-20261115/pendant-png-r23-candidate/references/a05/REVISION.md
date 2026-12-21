# A05 L0 交叉审查修订说明

当前 0.4.0-draft；2026-11-13；范围仅 outputs/A05-L0。最新用户决定覆盖冲突的旧建议；以下当前变更在先，0.3/0.2 仅是明确标记的历史记录。

## 0.3 到 0.4 最新产品决定同步

1. 新增 consent-retention.md：介绍后本人真实知情确认的调试可持续至撤回；告知不是授权、可随时关闭、scope 最小化、本人收据/epoch 与撤回审计。撤回 7 天续期建议。
2. 排错录音上传自有服务器，retention_days 候选 [14,30]、当前 null，不设生产默认；旧 7 天/成功即删/失败 24h 被覆盖。设计自动到期、分层清理、失败重试、原期限不重置、备份/提供商残余与真实性反馈；未上传真实录音。
3. 新增 debug-retention.example.json：虚构元数据且 notice 非授权、grant pending、保留未选、上传关闭。新增 lifecycle-cases.json/lifecycle-mock.ps1 共 24 条预期，只操作模拟状态，不连接录音/服务/真实存储；全部未执行。原 28 条动作 fixture 和 mock 代码未改，合计 52 条未运行。
4. 同步长期离线沿用最后同步授权（已知撤回拒绝、未知撤回风险明示）、初始化可预选但必须本人确认的自动参加。无网云端消息不发、不自动排队；旧按离线时间停用方向撤回。
5. 新增 offline-bluetooth-candidate.md，实际打开 ESP32-S3 官方 BLE/SMP 文档，给附近本地消息的身份/加密/防重放/去重与回执分层提案；无 RF、吞吐、并发或硬件测试，不宣称远端可达。
6. 仅记录其余产品边界：相册旧照片扩权原上传者确认、退出照片处理待定；蓝牙连接保持期间一直蓝牙模式、唱片不抢占、无连接模式拿下停止；视频在个性化 App、扫码非身份/观看/调试授权。未替其他专项实现。
7. 把 14/30 天、无连接超时、退出相册照片规则及未批工程选型集中到 handoff-security.md。当前不零碎追问、不部署/采购/硬件操作、不调用真实 API、不写入连接凭据或密码。

本次新增 5 份：consent-retention.md、debug-retention.example.json、lifecycle-cases.json、lifecycle-mock.ps1、offline-bluetooth-candidate.md。

本次修改 11 份：README.md、system-memory.md、tools-state-machine.md、voice-adapters.md、handoff-security.md、evaluation.md、sources.md、alignment.md、REVISION.md、REVIEW.md、verification.json。proposal.example.json、intent.example.json、safety-cases.json、mock-gate.ps1 均未改。静态结果见 verification.json 的 product_decision_static_checks；历史快照不代表当前包行为已运行。

## 0.2 到 0.3 历史定向修订

1. 共同信封草案遵循 A01 使用 protocol_version；撤回 0.2 将 protocol_version 当 legacy、将 version 当规范信封字段的反向说明。旧 A05 version 只作为待定兼容输入，明确映射与双字段冲突拒绝规则，未实现或批准上线适配器。
2. schema_version 仅为业务结构；本地 fixture/verification/mock 输出的 version 仅为文件格式；同意文本、人物提示等版本分别限定作用域，不自动转换成共同信封。
3. 撤回将原 AI 60s/30s 合并为 ai_processing_timeout_ms。改为 caller_wait_timeout_ms、server_execution_budget_ms / server_execution_deadline、proposal_expires_at 三类时钟，分别说明起止提案；原两数归属和原起止均待协商，无默认值。
4. 明确停止等待不等于服务端取消/业务发送/自动重试，服务端预算到期也不证明上游取消成功；均不延长提案有效期。例子把两个 AI 候选的 clock_scope/start_event/end_event 全部标 TBD；提案仍不可执行。
5. 同步协调表、例子、文档和静态记录，保留历史执行策略阻止 mock 的事实；本轮不运行 mock、不进入 L1、不替用户决定期限或留存。

实际修改 12 份：alignment.md、tools-state-machine.md、system-memory.md、voice-adapters.md、handoff-security.md、proposal.example.json、intent.example.json、evaluation.md、README.md、REVISION.md、REVIEW.md、verification.json。safety-cases.json、mock-gate.ps1、sources.md 未改。静态证据见 verification.json 的 targeted_review_static_checks；0.2 检查快照仅保留历史效力。

## 0.1 到 0.2 历史变更 已由上述修订覆盖分叉

1. 新增 alignment.md：并列总控提供的双方原值、语义差异、建议/待决策和影响文件；补充给 A01 的对齐清单及硬件测点澄清。A01 草案未直接读取或修改。
2. 原始录音 7 天与成功尽快删除/失败 24h 并列为未批准方案；调试同意期限与实际数据保留分开，不设置默认隐私策略。
3. 修正“已签 URL 即时失效”承诺，区分权威 ACL 拒绝、新 URL 签发、现存直链残余、代理/对象撤销及已下载副本。
4. 统一提案 TTL、AI 处理超时、进度提示、录音时长、上传超时的语义；正文 280/2000 和取消错误名全部待协商。示例移除固定过期时间，mock 明示逻辑 tick 不等于秒。
5. 历史 0.2 曾错误以 version 为信封规范；该决定已由 0.3 撤回，当前共同信封为 protocol_version。业务 schema_version 与本地文件版本继续独立；迁移器未实现或上线。
6. 增加独立 intent.example.json（模型别名候选），明确 proposal.example.json 只由 A06 权威解析后生成；强化模型不能赋予稳定身份或权限。
7. 相遇/多人职责由错误的 A04 改为 A03/A06/A07/A10；A04 仅保留唱片机/底座及实际播放元数据边界；A05 不是 App/Web 负责人。
8. 裸 D01–D07 改为 A05-D01…A05-D07，保留旧标签对照；不重定义全局 D01–D19。
9. 更新 README、交接、评测、审查报告及静态检查记录。mock-gate.ps1 算法与 28 条断言预期未改；本轮不重试运行、不改变执行策略，mock 仍未执行、实机 E2E 仍未测。

变更文件：README.md、system-memory.md、tools-state-machine.md、voice-adapters.md、handoff-security.md、evaluation.md、proposal.example.json、safety-cases.json、verification.json、REVIEW.md；新增 alignment.md、REVISION.md、intent.example.json。sources.md 与 mock-gate.ps1 保持原内容。
