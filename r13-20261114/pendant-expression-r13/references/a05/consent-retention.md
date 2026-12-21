# A05 调试授权 录音留存与撤回清理契约

版本 0.4.0-draft；2026-11-13。按最新用户决定更新产品边界，接口实现仍为提案。本轮仅使用虚构元数据和 mock 源文件，没有真实录音、上传、API、部署或生产授权。

## 已决定与未决定

| 项目 | 当前产品决定 | 实现边界 |
| --- | --- | --- |
| 调试许可 | 激活介绍后，经本人真实知情确认，可持续启用直到撤回；本人能随时关闭 | 不设 7 天强制到期；未确认不启用；notice presented 不等于 consent granted |
| 原始录音 | 主动录音上传自有服务器用于排错，按保留期自动删除 | retention_days 候选为 14、30，selected=null；不采用旧 7 天/成功即删/失败 24h 默认；无最终值时不启用真实诊断留存 |
| 最小权限 | 按人、用途、数据类型和操作分权，访问与修改分离 | 调试读权限不等于记忆修改、原音频导出、好友管理或供应商新用途授权 |
| 离线 | 没网不发云端消息，不自动排队联网发送；最后同步的好友互动授权长期沿用 | 已知撤回立即禁止继续使用；仅离线时长不得使互动失效；无法获知的新撤回有明确残余风险 |
| 自动参加 | 初始化可以默认开启候选开关，逐项解释并由本人确认，之后可控制/撤回 | 预选开关不等于已授权；AI 发起新动作仍需相应实体确认；接收端可依据本人已确认的主题许可自动参加 |

### 初始化说明与确认

建议说明必须让本人知道：哪些主动录音会上传自有服务器、用于 AI 还是排错、赠送者能查看什么、未来选定的留存天数、删除范围与失败状态、哪些供应商接收内容、如何关闭调试及关闭后的影响。不能以下载 App、配对、扫码、已读说明、点击通用“下一步”或后台代操作作为调试授权。

确认收据应由认证后的本人操作产生，绑定 notice_version/content_digest、独立 scope、操作来源、确认时间、owner 与 grant revision。本人应能拒绝调试且继续使用已另行授权的聊天和本地功能。正式留存天数未选定时，不能把“14 或 30 天”作为已完成的生产同意说明；本包示例保持 PENDING_CONSENT，真实诊断留存不启用。

建议 scope：ai_processing、memory_auto_extract、raw_audio_troubleshooting_upload、creator_debug_chat_read、creator_debug_memory_read、creator_debug_audio_read、creator_memory_edit、creator_audio_export。可在一次清楚列出项目的流程中确认，但收据须逐项记录 enabled/disabled；不能借持续调试许可无限扩展数据类型或用途。调试 grant 的 expiry_mode=UNTIL_REVOKED、expires_at=null；这是授权期限，不是音频保留期限、URL TTL 或长期有效登录令牌。

## 对象及配置提案

共同信封仍用 protocol_version，业务结构用 schema_version；局部文件 version 不代表线协议。字段和路径由 A01 统筹，以下不冻结实现。

| 对象 | 字段与语义 |
| --- | --- |
| ConsentReceipt | owner_user_id, consent_id, notice_version, notice_digest, scopes[], explicit_confirmation_event_ref, confirmed_at, actor_binding_ref, receipt_revision；缺明确确认则不构成授权 |
| DebugGrant | grant_id, owner_user_id, grantee_role, scopes[], state=PENDING/ACTIVE/REVOKED, expiry_mode=UNTIL_REVOKED, expires_at=null, consent_receipt_id, consent_epoch, revoked_at?；ACTIVE 必须绑定有效收据 |
| AudioRetentionPolicy | policy_revision, purpose=troubleshooting, candidate_days=[14,30], retention_days=null, status=PENDING_USER_SELECTION；无生产默认或失败回退天数 |
| DiagnosticAudioAsset | asset_id, owner_user_id, consent_id, consent_epoch, purpose, audio_ingested_at, first_chunk_received_at?, source_recording_id, policy_revision, retention_days, delete_due_at, lineage_refs[], state, trace_id；不得只靠对象 URL 授权 |
| DeletionJob | job_id, owner_user_id, reason=retention_expired/consent_revoked/user_delete, asset_ids[], per_layer_state, attempts, last_error_code, next_retry_at?, original_delete_due_at, access_blocked, completed_at?；诊断对象排除上传正文 |

建议自有服务器完整录音从首次成功持久化的 audio_ingested_at 起算；失败/未完成上传从 first_chunk_received_at 单独追踪，需选定同一保留参数并防残留。重传、修复、重编码、管理员读取、对象版本切换或删除重试都不重置原起点。来源录音重复上传应由 `(owner, source_recording_id)` 归并；不是按音频 hash 跨用户共用权限。线上的具体起算、失败分块和备份清理保证仍待 A01/A06 对齐，不能称已实现。

`delete_due_at = accepted_anchor + retention_days` 仅在最终天数确定后计算；14/30 两分支均可在虚构测试里显式指定，不写入生产默认。若未来变更保留政策，不自动延长既存录音的已告知期限；延长需要重新明确告知及授权，缩短可触发更早清理。

## 录音与访问状态流

```text
NOTICE_PRESENTED -> AWAITING_EXPLICIT_CONSENT -> ACTIVE_UNTIL_REVOKED
                                     拒绝 -> DISABLED
ACTIVE_UNTIL_REVOKED -> REVOKED -> DENY_NEW_DEBUG_ACCESS_AND_RETENTION

音频: UPLOADING -> RETAINED_UNTIL_DUE -> ACCESS_BLOCKED -> DELETING
                                          ^                |
                                          |       失败 -> RETRY_PENDING
                                          |                |
                                          +----------------+
                                  全部层完成 -> PURGED
```

新的排错录音上传必须同时满足本人有效的 raw_audio_troubleshooting_upload 同意、绑定设备身份、最小上传 scope、已选留存参数和当前 consent_epoch。未选择天数时返回 RETENTION_CONFIGURATION_REQUIRED，不能暗用 14 或 30；未同意则 CONSENT_REQUIRED，模型或后台不能代开。

AI 处理与排错留存是不同用途：停止排错留存不自动授权任何供应商保留，也不自动删掉另有授权的文字聊天/记忆。若用户另行同意 AI 处理，可保留最小处理管线；临时音频规则和已进行请求的终止/清理仍须明确，不能以“处理临时文件”为由绕过排错关闭或自动进入新用途。每次读取都检查主体、owner、scope、epoch、delete_due_at 及资产状态，不把长期调试授权当长期有效音频直链。

## 撤回与清理

本人关闭调试后，权威服务提交 grant=REVOKED、增加 epoch，拒绝新的调试读/导出/签发及诊断留存；离线管理会话、工作队列、缓存命中与进行中的处理结果入库都须重查。A05 建议同时为该诊断用途的原音频及派生副本创建清理作业，作为撤回实现提案交 A06/A09；不因此级联删除其他用途聊天、长期记忆或相册。

| 删除层 | 清理/验证要求 |
| --- | --- |
| 自有对象 | 原始音频、重编码版本、失败分块、历史版本/复制品、派生音频逐项清理；先禁止访问，再异步删除 |
| 应用缓存与下载临时区 | 从 lineage 定位设备桥接/服务临时副本与缓存；并发写入用 epoch 拒绝，不允许旧任务复活对象 |
| 元数据与审计 | 去掉可恢复录音的链接/凭据，仅留必要资源 ID、删除原因、结果和时间；不在日志或错误报告再复制正文 |
| 备份及提供商 | 标注各层实际能力/清理期限；备份恢复先重放 tombstone；提供商若有合法留存或删除限制必须如实显示，不能笼统标 PURGED |
| 文字与记忆 | 音频自动删除不等于相关文字/事实已经删除；显示各自用途、同意与保留策略，用户提出全量删除时走另一个明确范围的作业 |

存储故障时保持 ACCESS_BLOCKED/RETRY_PENDING，记录 last_error、attempts 与 next_retry_at；重试使用仅能删除指定对象的服务身份，不依赖已经撤回的 debug_read 权限。重试间隔/最大重试/告警阈值待定，不能为方便排错自动延长 delete_due_at；持续失败向管理员暴露最小化状态并允许人工修复，不返回“已删除”。完成所有约定层之前只能报告“访问已禁用，删除处理中/部分完成”。

应用 ACL 生效只阻止新的受鉴权请求及签发；既有直链可能仍在有效期内，代理/对象撤销策略待实现；已下载副本不能远程收回。沿用 handoff-security.md 的分层撤权边界，不作即时失效承诺。

本人撤回时若设备断网，只能先在本机禁用诊断并提示“服务器撤回待同步”，联网优先提交撤回/删除控制事件；控制事件不是待发云端消息。直到服务端收到撤回前，既有服务器授权可能仍有效，不伪称云端即时生效；也可提供已认证 App 在线直接撤回入口，具体由客户端/A06 设计。原始录音与消息内容不进入自动重连发送队列。

## A06/A09 交接 API 语义提案

| 操作占位 | 输入与输出 | 授权/失败边界 |
| --- | --- | --- |
| POST /draft/consents/confirm | notice digest、逐项选择、本人明确操作证据 → receipt/grant revision | 认证本人，不能凭 notice 已展示；幂等重复确认不扩大 scope |
| GET /draft/debug/status | → scope、UNTIL_REVOKED、当前状态、已选留存参数/待定、关闭入口信息 | 本人可查，管理员须有相应 scope；不给音频内容 |
| POST /draft/debug/revoke | grant revision、request_id → revoke status/epoch、cleanup job IDs | 本人随时关闭；不以等待确认窗口到期阻止撤回；离线状态明确本机/服务端差别 |
| POST /draft/diagnostic-audio/authorize-upload | recording_id、格式/大小/摘要、consent epoch → 私有 scoped upload grant、delete_due_at | 绑定设备与本人、同意有效且天数已选；配置未定不签发；不自动收集环境常录音 |
| GET /draft/diagnostic-audio/{id} | → metadata 或经鉴权内容引用 | 本人/授权调试角色 + audio_read，逐次检查到期/撤回；导出另授权 |
| POST /draft/deletion-jobs/{id}/retry | job_id、expected_revision → per-layer states | 受限清理 worker/运维修复角色；不能借重试权限读取原音频 |

延续现有 caller/server/proposal 三类计时，不用音频留存期替代超时。API/队列失败返回真实 effect_status 与 job 状态；撤回、清理请求按请求 ID 去重，未知结果先查状态，不盲目重放数据上传。trace 关联授权判断、读取/导出、上传、到期、撤回、每层删除与重试，排除真实音频和密钥。

## 本轮证据与剩余选择

新增 debug-retention.example.json、lifecycle-cases.json 与 lifecycle-mock.ps1，仅含虚构元数据与布尔注入；mock 不是签名校验、音频存储、删除服务或生产权限系统。旧 28 条动作断言保留，新增 24 条生命周期预期；全部未执行，主机执行策略未改。只做 JSON/语法与清单静态检查。

剩余选择集中到 handoff-security.md：录音 14/30 天、蓝牙音箱无连接退出超时、退出相册照片规则仍未确定；A05 其他供应商、计时、正文及协议实现问题一并列出，不零碎追问。调试“确认后持续至撤回”、长期离线授权沿用及可确认的初始化自动参加已是产品决定，不再重复请求用户选择。
