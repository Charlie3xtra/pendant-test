# A06 合成接口适配与交接包

版本 `a06-integration/0.1.0-draft`，2026-11-13；仅供 L0 隔离审阅，未批准实现为生产协议，未取得 A03/A05/A08 签收。输入：A01 `0.1.0-draft.3` 的 03、05、07；A05 `0.3.0-draft` 的 alignment、handoff-security、intent/proposal 样例。本包是映射提案和审阅 fixture，不是已实现的信封适配器或联调证明。现有函数级 mock 为 `a06-synthetic-mock/0.3.0`，不是 HTTP 服务；A01/A05 均未因此改动。

## 共同信封与转换边界

共同信封草案使用 `protocol_version`；值域、协商及迁移适配器未冻结。`DRAFT_VALUE_PENDING_A01` 只是不可执行占位。`schema_version`、对象 revision、内容版本和组件 `versions` 不等于信封版本。拟议转换：规范生成仅输出 `protocol_version`；旧信封仅 `version` 时，只能在明确启用适配器、识别来源且存在获批准的旧值映射后转换；两字段相同仍须验证支持范围，不同拒绝 `VERSION_FIELD_CONFLICT`（名称候选），两者缺失或不支持则拒绝。不能从 `schema_version` 猜版本，不能直接将旧字符串当作已支持。转换已签名信封前必须在可信边界验证原始上下文，转换后签名/证明如何处理仍待 RFC-003；不得沿用失效签名或绕过验证。本包不实现、不测试迁移。

## 数据流及责任

1. A05 输出不可信 `IntentCandidate`：`source_turn_id`、候选动作、`target_aliases`、正文/资源及不确定性。模型自报 user/device ID、关系、许可、确认标志不作为身份或授权来源。
2. A06 从已认证的 user/device 绑定取得主体；在该用户当前可见和获许可范围解析别名。不明确则澄清，目标不可用则拒绝，避免泄露未授权人员；多收件人按 A01 草案全成或全拒。解析固定权威 recipient IDs、内容、资源摘要和 policy revision，再生成权威 proposal ID 和修订。A05 不直接创建可发送的消息或确认凭据。
3. A03 从 A06 获得可确认提案，完整呈现实际目标、正文和呈现语义；无法完整呈现时禁止确认。A03 采集设备实体输入并提交与提案/修订/摘要/挑战及设备绑定的证明。A08 可展示状态和辅助桥接，但 App token、界面点击、转发 ACK、AI 的 `confirmed=true` 都不能替代设备确认。可信展示证明、输入硬件及签名格式尚未确定，现有 mock 的 preview 函数仅生成模拟数据，不能证明已展示或按键。
4. A06 以服务端时间、已认证主体及设备、最新权限与三类有效期检查确认，在事务中消费一次性凭证、固定结果并写唯一 outbox；先提交数据库再 ACK。无有效确认不发送。客户端未知结果或提交回执丢失时，使用原 command/action ID 或幂等键查询，不创建新意图、不重新发送。明确允许重试传输时仍使用原键与原载荷；不可将桥接 ACK 当持久业务 ACK。

## 字段映射与现有 mock 差距

| 源/语义 | 草案交接对象 | 当前 mock 对应及差距 |
|---|---|---|
| A05 `intent_candidate.target_aliases`、`arguments`、`source_turn_id` | 模型候选，经 A06 认证主体范围内解析 | `propose` 直接收 `recipient` 与文本；**没有**别名解析、权威身份认证、澄清或真实策略版本 |
| 服务端 `proposal_id`、`intent_id`、`preview_revision`、`resolved_targets`、`policy_version_at_preview` | 独立权威提案、已解析 ID 和策略版本 | `id` 是服务端生成的内存消息/提案混合 ID；`candidate_id` 按 owner/device 隔离但不等同全局权威 intent ID；无策略版本与 intent 唯一持久约束 |
| `preview_digest`、`confirmation_challenge`、`proposal_expires_at` | 修订绑定不可变预览及服务端期限 | `digest`、`challenge`、`expires` 为本地函数字段；模拟有效期五分钟只是 fixture，不是产品 TTL；预览按 revision 缓存，读取不续期；`reissue` 显式增 revision |
| A03 `confirmation_id`、`device_id`、`boot_id`、`mono_ms`、`input_counter`、`expires_at`、设备证明 | 绑定完整提案及设备事件，防重放 | 仅传 revision/digest/challenge，设备来自模拟名称查表；无真实签名、计数器、时间可信锚、展示/实体按键证明或独立确认截止 |
| 共同命令 `expires_at` 和 `idempotency_key` | 命令有效期和操作键；与确认及提案期限独立 | 本地 `key` 只覆盖提案操作，confirm 无完整命令封套和键存储；没有命令截止、持久回执查询或跨重启去重 |
| commit 结果、message ID、持久 outbox、业务 ACK | 结果查询和至少一次投递 | 内存 `confirmed`、`sent` 与 outbox 仅作状态示意，无数据库事务、可靠持久化、跨进程并发或真实投递；`deliver` 非生产投递 |

拟议授权绑定：`(authenticated_user, authenticated_device, proposal_id, revision, preview_digest, challenge)`；摘要覆盖规范化后的收件人、内容、资源与呈现语义；确认凭证和命令还绑定各自适用的时限和受保护上下文。生产规范化、签名、防重放和设备可信根由 A01/A03 RFC 决定，mock 的本地摘要不得当成跨专项签名规范。

## 状态、幂等和错误提案

状态提议：`CANDIDATE_UNTRUSTED → RESOLVING → CLARIFICATION_REQUIRED | PREVIEW_READY → COMMITTED | CANCELLED | EXPIRED`；提交后投递独立为 `PENDING → SENT → ACKNOWLEDGED`，失败和撤权需明确独立状态。状态名是映射草案；proposal 未确认不得进入持久投递队列。到期仅拒绝尚未提交的动作，不回滚已提交效果。重新签发是显式新 revision 或新 proposal，必须重新预览和实体确认；旧材料失效。取消与提交用原子条件更新，已提交时取消不能消除既有动作，`ALREADY_COMMITTED` / `TOO_LATE` 名称仍待定。

建议持久唯一约束 `(authenticated_device, intent_id)` 防不同通道双发；按 `(authenticated_principal, operation, idempotency_key)` 持久保存规范请求摘要及结果。相同键、相同载荷返回原结果；相同键、不同载荷拒绝 `IDEMPOTENCY_CONFLICT`。实际主体/设备作用域、键保留期及隐私删除与约束寿命需协商。确认/提交的去重和 outbox 应同事务；查询需重新鉴权与检查读取权。`AMBIGUOUS_TARGET`、`TARGET_UNAVAILABLE`、`UNAUTHENTICATED`、`FORBIDDEN`、`NOT_FOUND`、`CONFIRMATION_MISMATCH`、`EXPIRED`、`STATE_CONFLICT`、`VERSION_FIELD_CONFLICT` 为语义候选而非冻结 wire code；响应关联 trace/request ID，不泄露不可见对象。授权拒绝不自动重试；未知提交结果查询；过期需要新预览，不自动延长。

## 独立时限与未解决差异

| 域 | A01 draft.3 | A05 draft.3 | 本包处理 |
|---|---|---|---|
| 调用方等待 | 拟从收到 accepted 到结果/超时，单调时钟；A01 原 60s 作为该域候选，但起点未充分定义 | 拟从每次请求发出到响应/停止等待，单调时钟；原 60/30s 归属均标待定 | 起点不一致；A01 对 60s 的拟议归属与 A05 的未归属记录并存，不声称统一。超时仅本地等待停止，查询原任务 |
| 服务端执行预算 | 拟从 worker 实际开始至结束/耗尽；队列和各阶段范围待定 | 拟从 turn 持久化受理开始，包含排队、ASR、检索、理解/校验；上传、确认、投递和 TTS 不含 | 起点、范围、单位、恢复和原 60/30s 归属待协商；null 表示未配置，不能授权无限执行 |
| `proposal_expires_at` | 服务端 UTC，从创建可确认提案起拟算；300s 候选 | 服务端 UTC，从持久化 PREVIEW_READY 的 issued_at 拟算；60s 候选 | 两个起算事件是否一致、TTL、单位待批准；读取、等待、重连不续期 |
| 命令 `expires_at` | 命令截止；有副作用且可过时时需有 | 不替代提案期限 | 命令、confirmation `expires_at`、proposal `proposal_expires_at` 各自独立，提交应同时满足适用期限 |
| confirmation `expires_at` | 确认凭证独立截止 | 设备确认受 proposal 及凭证限制 | 值、签发事件、时间可信度及约束关系待定；没有可用有效期时 fail closed，不将 null 当永久授权 |

原 AI 60/30 秒的时钟、起止和单位转换尚未共同决定；不与 proposal TTL 300/60 秒混同。时钟不可信、无已批准策略或截止无法确定时，受保护动作不执行。样例的 null 全部表示待定/不可执行，不表示无限、默许或默认值。

## 交接验收请求与决策清单

| 接收方 | 提供给对方 / 依赖 | 仍需证据及阻塞 |
|---|---|---|
| A03 | 修订、预览摘要/挑战和确认语义 / 可信展示、设备密钥、实体输入事件、反重放、离线 outbox | 真实硬件与固件证明、时间锚、断电及竞态测试，当前均无 |
| A08 | 状态查询、业务 ACK 与桥接边界 / 可读显示、原封套透传、离线与重连体验 | 不代设备确认；桥接 ACK 不释放业务 outbox；平台前后台和网络中断需实测 |
| A05 | 候选输入、权威解析/澄清结果、proposal 状态 / 候选别名、源 turn、完整内容及歧义 | 双方语义及版本映射尚未签收；不信任模型自报主体、权限或确认 |

总控待定：协议值域和迁移/签名边界；等待和预算起止与原 60/30 秒归属；proposal/command/confirmation 各自期限与可靠时间；实体确认/展示证明；正文 280/2000 候选的单位与作用域；取消错误名称；幂等保留与删除策略；音频、聊天、记忆、备份和供应商副本的隐私留存及删除范围；调试角色与授权；媒体撤权方式与残余窗口。候选均未作为产品默认，用户暂缓决策，不提出重复问卷。

## 验证状态与执行政策

本包只基于指定文件的只读静态对照和设计；未运行脚本、适配器、跨专项测试或设备/服务。0.3 mock 及新增测试仍 `NOT_EXECUTED`；历史绕过执行策略的结果仍不具合规验收资格，保留原审计。

本轮在同一正常 PowerShell 上下文读取 `Get-ExecutionPolicy -List` 和 `Get-ExecutionPolicy` 的原始输出如下：

```text
        Scope ExecutionPolicy
        ----- ---------------
MachinePolicy       Undefined
   UserPolicy       Undefined
      Process       Undefined
  CurrentUser       Undefined
 LocalMachine       Undefined
Restricted
```

不修改策略，不重复运行已知被阻止的脚本，不以其他方式绕过。
