# A01 V0.1 协议草案

最新产品决定入口：10-product-decisions-contract.md（A01-U01～U08）优先于冲突旧建议；实验计时仍为SYNTHETIC_ONLY。


版本 0.1.0-draft.5，最新产品语义以10-product-decisions-contract.md（A01-U01～U08）为准；本轮更新状态机，不授权上线。共同信封草案规范字段为protocol_version；实现与上线基线未冻结。本文定义语义mock草案，BLE UUID、字节帧、密码套件和完整JSON Schema仍待后续收敛，不能把mock投入真实设备或用作安全实现。

## 身份与所有权

| 标识 | 含义与签发 | 禁止用途 |
| --- | --- | --- |
| `user_id` | 后台预置的自然用户逻辑标识，示例 `usr_demo_amber` | 不作为公开 BLE 名称，不让访客自注册取得 |
| `device_id` | 后台预置设备实体，绑定设备公钥/证书及 user_id；一个用户可对应设备集合 | 不从 MAC 推导，不用手机登录 token 冒充设备 |
| `record_id` / `nfc_tag_ref` | 逻辑唱片与本地读到标签的映射，创建者维护带版本签名清单 | NFC UID 可复制，不能当用户鉴权凭证或秘密 |
| `friend_grant_id` | 有向许可，含主体、对方、scope、revision；互动通常需双方许可交集 | 不做共同好友传递授权；设备密钥被复制也不是新许可 |
| `asset_id` / `content_digest` | 资源逻辑 ID 与不可变内容 SHA-256 | 下载 URL 不能当永久授权，文件名不能替代摘要 |
| `intent_id / proposal_id / message_id` | 一次用户意图、AI 候选提案、已提交消息分别编号 | 不能把意图/提案当成已发送消息 |
| `encounter_id / activity_id` | 每个观察者的事实与确认后的活动分别编号 | 不由 RSSI 或一条相遇自动赋予相册权限 |

生产逻辑 ID 采用带类型前缀的随机 128-bit 值，不含姓名或时间；示例中的 demo 名称仅为虚构测试。设备预置不是完整转让系统；密钥吊销、设备丢失冻结仍是必要安全操作，不能由首版不做转让推导为无法撤销设备。

## 传输无关信封

```json
{
  "protocol_version": "0.1",
  "kind": "command",
  "id": "cmd_demo_001",
  "trace_id": "tr_demo_voice_01",
  "causation_id": "evt_demo_physical_01",
  "actor": {"type": "device", "id": "dev_demo_amber"},
  "target": {"type": "service", "id": "messages"},
  "name": "message.commit",
  "created_at": "2026-11-13T02:00:20Z",
  "time_quality": "server_anchored",
  "boot_id": "boot_demo_a1",
  "mono_ms": 22500,
  "seq": "42",
  "expires_at": "2026-11-13T02:05:00Z",
  "idempotency_key": "idem_demo_intent_01",
  "versions": {"firmware": "0.1.0-mock", "content": "demo-pack-1", "policy_revision": 7},
  "payload": {"proposal_id": "prop_demo_01", "confirmation_ref": "confirm_demo_01"},
  "auth": {"profile": "mock-only", "key_id": "demo-key", "proof": "NOT_A_REAL_SIGNATURE"}
}
```

`kind` 为 `command/event/state/proposal/result`。必需字段为 protocol_version、kind、id、trace_id、actor、target、name、created_at、time_quality、versions、payload；其余按场景必需。设备原始事件必须有 boot_id/mono_ms/seq；命令须有 idempotency_key；有副作用且可过时的远程命令须有 expires_at；受保护跨边界帧须有真实 auth。`auth.profile=mock-only` 只能存在隔离测试工具中，真实服务硬拒绝。

按本轮总控定向复审，共同信封草案规范字段统一为 `protocol_version`。旧A01正文必填version是笔误；A05把version作为规范、把protocol_version标为legacy的反向说明应撤回，A01不将它作为另一有效方向，也不宣称已修改A05文件或取得签收。

兼容适配器仅为提案，尚未实现或批准上线。拟议入口规则：仅protocol_version时按规范校验；仅旧version时由明确启用的适配器校验类型/支持值后映射为protocol_version；两字段相等时校验后归一为protocol_version；两字段不一致时拒绝并报告 `VERSION_FIELD_CONFLICT`（错误码提案），不得选边、猜测或继续鉴权业务；两者都缺失时拒绝。规范生成端只输出protocol_version，严格接收端在未启用适配器时不接受旧version。已签名旧输入不能直接改字段后沿用原签名，签名验证/转换的可信边界仍需RFC-003设计，不能以迁移为由绕过验签。

字段作用域：能力对象 `version` 是该能力版本；更新对象 `version` 是更新版本；资源对象的 `content_version` 是内容版本；局部对象 `schema_version` 只表示该对象结构版本；顶层 `versions` 是组件版本集合。它们均不代替共同信封的protocol_version，不做全局替换。

本节JSON及后文轨迹使用显式示例配置 `a01-example-300s`：提案有效期300秒只是待选参数之一，不是默认值；另一候选为60秒。proposal对象用 `proposal_expires_at`，顶层命令expires_at仍是命令截止时间，两者分开。示例中二者恰取同一时刻并不表示字段可互换；提交须同时满足命令、确认凭证及提案期限。示例时间为虚构值，配置变更须重新计算提案期限及绑定摘要，不能在确认后延长。参数与错误码差异见07-l0-coordination-revision.md。

`actor` 由认证结果校验，不信任客户端自报。桥接不改 actor/id/trace；外层可加 transport_attempt_id。`causation_id` 指直接原因，trace_id 贯穿录音、AI、确认、权限判断和提交；事件有自己的 id，result 的 `request_id` 指命令。result 的 `phase=accepted/succeeded/failed`：accepted 仅意味着受理，不表示动作已完成。`state` 必含 `entity_id, revision, updated_at`；更新用 expected_revision，不一致返回 CONFLICT。

JSON 是 mock/HTTP 调试表示。内容摘要覆盖规范化的业务对象，排除可变路由字段；签名覆盖 actor/target/id/name/有效期及内容摘要等完整受保护上下文，具体规范化和算法由 RFC-003 固定。不得各自 `JSON.stringify` 后随意签名；生产签名实现未交付。

UTC 用 RFC3339，显示时区用 IANA 名称，如 `Asia/Shanghai`。重复闹钟存本地墙钟规则、时区、DST 缺失/重复时间策略；mock 取缺失时顺延、重复时只响一次，待批准。未知绝对时间用 `created_at:null,time_quality:unknown`，保留单调时间；不能将上报时间伪装为发生时间。误差用 `uncertainty_ms`，跨重启无法证明的间隔标为未知。

单条控制信封上限提案 16 KiB，媒体通过引用传送；解码需限制深度、集合数量和字符串长度。未知 `name` 拒绝；未知可选扩展只放 `extensions` 并可忽略；授权/确认载荷中的未知字段或未知 required_features 应拒绝，防止“忽略字段”改变安全语义。

## 能力与传输协商

初次连接 `session.hello` 交换 `protocol_supported:["0.1"], required_features, firmware, hardware_revision, content_manifest_digest, policy_revision, max_control_bytes, max_chunk_bytes, capabilities`。`session.selected` 明确选中版本、会话 nonce 和限制，之后才允许业务命令；无交集返回 VERSION_UNSUPPORTED，本地功能继续。未认证 hello 仅暴露通用协议能力，不包含用户/设备稳定身份；设备信息在认证后的会话内交换。

云端 mock 接口提案如下，A06 可实现同义适配器，未经总控批准不锁 URL：

| 接口 | 请求与返回 | 权威边界 |
| --- | --- | --- |
| `POST /api/v0/commands` | command → result + request_id | actor 权限、幂等与实体修订 |
| `GET /api/v0/commands/{id}` | 查询已有结果 | 只给有权主体，不重执行 |
| `POST /api/v0/sync/push` | events + batch_id → 每项 accepted/duplicate/rejected | 逐项事务持久化后 ACK；禁止整包虚假成功 |
| `GET /api/v0/sync/pull?cursor=...` | events + opaque next_cursor | 身份作用域内游标，无全局顺序承诺 |
| `POST /api/v0/media/uploads` | 目的、类型、字节数、摘要 → 上传会话 | 额度与业务对象权限；完成验摘要后才可引用 |
| `POST /api/v0/media/{id}/access` | 用途与对象关系 → 短时访问许可或代理流 | 每次重检 ACL；相册缩略图也需权限 |

建议 Wi-Fi HTTPS 优先，确认服务可达才标 online；Wi-Fi 仅关联不等于互联网可用。可选 App 桥接作为替代，不是公开 BLE 写入代理。设备帧在应用层端到端认证并加密到服务端；App 持有自己的用户会话，不持有设备私钥。两种可比较实现为 TLS 流隧道与标准库实现的签名加密信封，具体 RFC-003 待定，mock 不模拟密码学。

USB 用相同业务信封，通过长度分帧；BLE GATT 用分片和流控。L0 模型帧字段为 `transfer_id, fragment_index, fragment_count, total_bytes, body_digest, bytes`；重复片忽略、片序重排、总长不符拒绝。MTU 必须协商，不假定一个 BLE write 就是一条命令。CRC 若采用只能检传输损坏，不能替代认证。连接断开不算已提交；片段回执和业务 ACK 分离。UUID、端序、重传窗在 L1 决议前保持可替换。

### 路由 超时与补传

合成实验补充：若显式选择profile `synth-dispatch60-stage30-proposal60` / `0.1.0-experiment.1`，本次实验计时统一按08-synthetic-timing-contract.md：caller从本地持久dispatch起算，queue从服务端accepted起算，execution从带租约的execution.started起算。下表保留此前生产待协商候选，**不能混入该实验**；实验不改变生产默认、期限或留存决定。

控制受理5秒、普通本地动作2秒仍为待测候选。撤销draft.2把60s与30s直接合并为一个AI等待参数的写法，三个计时域分别如下；所有字段名均是草案，数值未定。

| 计时域与字段 | 时钟、起点、终点 | 达到边界的语义 | 候选归属 |
| --- | --- | --- | --- |
| 调用方等待 `caller_wait_timeout`，单位秒 | 调用方单调时钟；拟从收到任务accepted回执开始，到取得结果或等待时长用尽。提交至回执的网络等待另算；具体纳入阶段待协商 | 本地显示TIMEOUT/结果待查，不推断服务端取消、失败或已发送。重连查询原task/intent，不能重置业务期限 | A01原60s保留为此域候选；以上起点是当前提案，原稿未充分定义，待确认。A05的30s不能自动填入此域 |
| 服务端执行 `server_execution_budget`，单位秒；`server_execution_deadline`，服务端UTC截止时间 | 服务端自己的单调时钟计预算；拟从worker实际开始执行到预算耗尽或任务结束。队列等待、上传/ASR/模型/TTS纳入范围及跨进程恢复换算待协商 | 拟到期停止接纳该执行尝试的晚到结果并记录execution状态；外部提供商是否能中止及何时释放资源须实测。预算到期不是已完成取消，更不触发发送 | 没有已归属的数值。A05原30s在等待/执行预算之间归属未知，其时钟、起点、终点均待A05说明；不得默认写入此字段 |
| 提案有效期 `proposal_expires_at`，UTC绝对时刻 | 服务端权威UTC；拟从创建可确认proposal开始，到提交事务核验时刻；设备单调时钟只做可信锚定后的倒计时 | 到期拒绝新commit，需新预览确认；与AI执行预算和调用方等待独立 | `proposal_valid_for_s`候选为A01 300s/A05 60s；不是上面的AI 60s/30s，同数值不代表同一计时域 |

三个计时域均不能互相复制或自动续期。调用方超时不等于服务端取消、业务发送或自动重试，也不自动延长提案有效期。服务端预算截止与调用方超时分别报告，取消请求有单独状态机；未知执行结果查询原task_id，不靠超时推断。尚未生成proposal时不存在proposal_expires_at；proposal一旦生成，即使结果晚到客户端也不能重新起算其有效期。重试如获明确策略允许，仍使用原幂等键并独立检查各期限；调用方TIMEOUT本身不启动自动重试或新意图。传输断线退避与大媒体续传是另外的策略，其60秒退避候选不是上述任何期限。

计时示例为虚构审阅向量 `a01-timeout-example`，与后文正常发送轨迹分开，不表示实现或批准值：调用方在02:00:00Z收到accepted并从本地单调计时0开始，示例caller_wait_timeout=60；02:01:00Z本地等待用尽，仅显示待查询。服务端在02:00:02Z开始执行，执行预算/截止时间未配置（示例字段为null，表示待定，不能视为无限授权）；示例假设任务仍运行，于02:01:10Z生成proposal，按单独300s演示配置得到proposal_expires_at=02:06:10Z。调用方在02:01:20Z查询取回后只剩290秒，不因查询或先前超时延长；02:06:10Z起提交拒绝。没有实体确认就不会发送。A05原30s不参与这条向量，等待其明确归属，不能把该向量当成对30s的否决。

队列所有权按对象分开：日志/相遇事实outbox保留到服务端逐项持久ACK，App relay ACK不能删除事实。云消息无网不发、不建立等待联网自动发送队列；提交前断网进入needs_user_resubmit，联网不自动补发。已可能送达服务的提交进入commit_unknown，只查询同intent/键，不自动重发；在线并行路由仍须服务唯一约束防双发。已在云committed后的收件投递由服务保留到目标设备持久ACK，展示回执另行发送。桥接缓存不得成为离线代发队列。

消息提交审计（不可自动执行）、确认凭证、权限版本与消费游标需要可恢复写入；本地幂等记录至少覆盖命令有效期与重启。服务端 `sender_device_id+intent_id` 唯一约束随消息记录保留，拒绝过期的新命令，不依赖几分钟缓存。事件以 `actor_id+event_id` 去重，另用 actor+boot_id+seq 检查序列冲突。服务端 ACK 必须在数据和 outbox 事务提交后发送。

同幂等键、同规范载荷返回原结果；同键异载荷返回 IDEMPOTENCY_CONFLICT；命令超时先查结果。消息结果查询须校验身份与当前读取权限；已提交效果不能再做一次。无网/重连不自动重试发送，权威确认未提交后需用户重新发起和确认。配置以修订 CAS 合并；相遇只追加事实；活动/记忆撤回用 tombstone 和修订；不采用跨对象“最后时间戳覆盖”。

队列容量由 A02/A03 给出。逻辑分区为关键确认与提交审计（不可自动发送）、相遇摘要、低优先诊断、媒体；饱和优先丢低优先诊断并写 `log.gap`，关键记录不能悄悄丢失。新录音空间不足明确 STORAGE_FULL。补传超过容量无法承诺无限历史，需测容量与告知保留范围。

## 离线权限与私密发现

签名快照包含 `snapshot_id, subject_device_id, owner_user_id, revision, issued_at, refresh_after, valid_until, key_id, grants[], revoked_grant_ids[], policy_digest, signature`。每 grant 包含对方设备认证材料引用、可用 scope、是否允许展示身份、有效期和版本。原子替换且不接受修订回退。初始化密钥/用户绑定由创建者；手机关联需实体配对动作加一次性设备证明，不能靠扫到 BLE 或知道序列号关联。

A01-U03已决定好友互动使用offline_mode=last_synced_until_revoked，沿用最后同步授权，不因离线时长或refresh_after暂停。已知撤回、无scope、认证失败仍拒绝；未知远端撤回必须明示可能尚未同步。需由授权方签发该策略新快照，不能客户端删掉旧签名许可期限。基础发现/主题不授权云消息或媒体；附近消息另需peer.message。旧硬到期好友方案已被替代，旧mock有限期用例仅用于其他期限机制或历史审阅。

其他用途的有限期许可只用可信服务时间锚+单调时钟/经验证 RTC 判断。断电丢失可信时间时 `POLICY_TIME_UNKNOWN`，不把用户调早时钟当续期；仅显式无期限的基础许可仍可工作。受保护云端动作总是按服务器当前权限判定，快照不能覆盖服务端拒绝。

发现广播不得有 user_id/device_id/姓名/头像/公开稳定公钥。MAC 和发现 nonce 允许轮换，广播只能触发候选；只有 `peer.authenticate` 成功且双方许可有效后才能产生获授权相遇。A01-D03-A 的广播容量提案是 flags 3 bytes + 128-bit service-data AD 27 bytes（含类型、长度、16-byte UUID、1-byte version、8-byte随机 nonce），合计 30 bytes；不再另塞服务列表、Local Name 或身份。实际控制器/栈编码和广播间隔须测。nonce 约 60 秒轮换是实验值，不代表安全承诺；服务 UUID 只识别产品类别，无法保证旁观者完全察觉不到设备。

认证 profile 必须提供双向密钥证明、新鲜挑战、防重放、会话加密及身份仅对获授权对方披露。L0 用 `peer.authenticate -> authenticated_peer_ref/scopes/session_key_ref` 抽象，不指定自创握手投入实机。失败限速、随机退避与有限连接预算，避免陌生广播耗尽电池。硬件私钥保护与生产协议经 RFC-002/003 评审后才能称为私密认证。

### 多人会话

单点扫描事实不构成全员同时在场。每台记录独立 encounter，含 `observer_device_id, peer_ref, first/last_seen_mono, boot_id, time_quality, sample_count, rssi_summary, auth_grant_revision`；不保存陌生设备长期 MAC，不把 RSSI 输出为距离。

建议在重复观测、认证成功后轻反馈；mock 去抖 3 次、同对 60 秒抑制重复提醒、离开候选 30 秒，全部待实测。许可只对本人可见，对未获授权第三方不转发好友名单。

3/4 台及更多的会话采用有界邻居表和分时短连接，不依赖全员同时长连接。发起者先提出 `session_id, theme_id, members_digest, content_version, expires_in_ms`；每个设备独立验许可和资源。A01-D06-A 要求全互许，缺边拒绝完整组或拆合法子组，不能把新成员姓名先发给无权限的人；预检用加密成对会话中的不透明引用与许可证明。对合法集合按短期随机竞选 token 确定一个协调者，冲突收敛前不开始。

`invite -> ready -> start -> ended/aborted`；ready 5 秒内收集，最多两次重试是 mock 参数。start 包含 session_id、每接收者的相对单调延时、内容版本及成员摘要。参与者按 session_id 只播放一次；错过开始窗口不突然补播，返回 MISSED_START；新增成员下一会话加入。协调者中途离开则超时 abort，不能无声假定全员播放成功。时钟偏移经往返估计，误差超过阈值时允许异步近似联动并记录 `sync_quality:degraded`，不承诺帧级同步或精确物理距离。

## 数据对象提案

| 对象 | 最小字段与语义 | 拒绝/授权规则 |
| --- | --- | --- |
| `message` | id、sender、recipient_ids、intent_id、parts、created_at、status、content_digest；parts.type 为 text/strokes/pattern/animation/audio | 每收件人发信许可；多收件人原子全成或全拒，不能悄悄少发 |
| `strokes` | 有界画布宽高、色板、每笔有序点 x/y/dt_ms、笔宽、duration_ms | 坐标范围与点数限额；逐笔还原，禁可执行代码 |
| `pattern/animation` | asset_id、digest、格式版本、时长；可选触觉轨道与提示音引用 | 不支持资源时安全降为静态/文本；语义改变则重做预览 |
| `audio` | asset_id、mime、codec、duration_ms、sample_rate、channels、bytes、sha256 | 云端音频转码不能静默改变已确认的内容对象；新派生资源另编号 |
| `IntentCandidate` | intent_id、候选action、recipient_aliases、候选内容/资源引用、ambiguities | 模型输出的不可信候选；别名或模型声称的ID都不构成身份或许可，不可直接进入预览发送队列 |
| `proposal` | proposal_id、intent_id、action、服务端解析后固定 recipient_ids、message parts、preview_digest、challenge、proposal_expires_at、policy_revision | 服务端以已认证主体和当前许可解析候选，歧义先澄清；校验后生成可预览提案，提交时仍重检当前权限 |
| `confirmation` | confirmation_id、proposal_id、preview_digest、challenge、device_id、boot_id、mono_ms、input_counter、expires_at、设备证明 | input_counter 单调且唯一；来源必须可信硬件；签名不等于绝对防拆证明 |
| `encounter` | 独立事实 ID、观察者与已认证 peer、时钟质量、区间、RSSI 汇总、许可版本 | 重传不重复生成候选；相遇不等于参与活动授权 |
| `activity_candidate` | candidate_id、evidence_refs、推测时间/地点/成员、confidence、revision | EXIF/定位只是证据；用户可修正或拒绝，不能自动公开照片 |
| `activity` | activity_id、经确认成员、时间范围、地点可空、revision、confirmed_by、membership_provenance | 本人逐项确认的auto_activity_join偏好可授权后续自动参加；服务逐次校验资格/撤回修订，创建者不能代本人确认，旧图权限独立 |
| `media_share` | media_id、owner、activity_id、visibility=activity_members、acl_revision、share_state、exif_consent | 当前成员仍须逐照片ACL；新成员看旧照片先获原上传者对明确资产/名单/修订确认，不要求脸部出现；未共享个人照片不自动入册 |
| `memory` | memory_id、subject、source_refs、revision、consent_id、status、derived_refs | 不跨人检索；撤回使向量索引和派生检索失效，后台不能复活 tombstone |
| `record_mapping` | user_id、record_id、nfc_tag_ref、track_asset_id、manifest_version、role=chosen/special | 10 chosen + 1 special；创建者签名，用户无编辑权限；NFC未知则不随机播歌 |
| `log` | event_id、trace_id、component、level、code、versions、clock_quality、redacted_context | 默认不含录音/聊天/密钥/精确位置；完整 AI 内容另走同意和审计 |
| `update` | update_id、kind、target_hw、version、min_protocol、security_version、bytes、sha256、signature、dependencies | 固件、资源与数据迁移分别核验，失败保持旧版可用 |

文字、笔迹、图案、动画、音频均可组合为parts。`message_text_limit` 待定：A01原候选2000字，A05候选280；须先明确作用于整条消息还是text part，并统一Unicode码点/用户可见字符/字节的计数与规范化规则，不能只挑数字。本文不设生效默认值。strokes 10000点、单条录音60秒仍只是其他待测候选；录音时长与AI等待超时不同。媒体大小按能力协商，批准的上限超限后返回PAYLOAD_TOO_LARGE，不静默截断已预览内容。

### 预览与实体确认状态机

云消息当前状态为`draft -> preparing -> preview_shown -> confirmed_online -> submitting -> committed -> recipient_persisted -> presented`。发起/确认无网返回OFFLINE_NOT_QUEUED；提交前断网进入needs_user_resubmit，重连不自动发。附近BLE候选使用独立route与回执状态，见10。`cancelled/expired/rejected` 为提交前终止状态。`commit_unknown` 表示请求发出但未取得结果，须查询原 ID。

模型只输出 `IntentCandidate`，如 `recipient_aliases:["Birch"]`。服务端用已认证发送用户及当前可用好友/别名目录做权威解析；无匹配拒绝、有歧义澄清，不能按模型置信度自动授予身份/权限。即使模型输出recipient_ids，服务端也必须视为不可信输入重新解析校验；不能由模型直接生成权威ID集合。模型可见目录本身按权限最小化。

服务端解析和权限预检后创建不可变proposal，摘要包含权威收件人ID集合、展示名称快照、全部消息内容摘要、动作、challenge与有效期；设备核对显示的同一对象。目录/收件人变化导致提案内容变化时重新预览；提交仍按当前权限最终判断。小屏可分屏展示，必须能查看全部正文/收件人；音频用可试听的原片段，不能仅用可能错误的转录文本替代。预览材料缺失则不进入可确认状态。

按键由 A03 可信输入路径触发，绑定当前显示的 proposal_id。手机、AI、远程 API、串口调试命令都不能生成生产 `input.confirmed`。固件持久保存确认凭证并确认服务可达后才进行本次提交；该记录不是离线待发队列，断线或重启不能触发自动补发。模拟按键仅允许隔离 mock 构建；服务器拒绝 mock 设备凭证。

服务器依次检查：真实设备认证→提案归属与固定摘要→挑战和期限→可信设备确认凭证→未取消/未撤销→最新好友权限与媒体可用性→唯一约束事务提交。两次实体点击也只生成一个消息。批准后内容、收件人、音频/图案摘要有任何变化都生成新提案重新确认。

提案有效期 `proposal_valid_for_s` 待定：A01候选300秒，A05候选60秒。共同拟议语义为服务端创建可确认proposal时起算，得到绝对proposal_expires_at；有效期含设备预览、点击与本次在线提交，服务端处理提交时核验。它不是AI请求等待超时或服务端执行预算。设备显示剩余期限，时间不确定则查询服务端或请求新提案，不能直接刷新旧提案期限；过期不能复用旧点击。旧proposal对象expires_at仅作为迁移源映射至proposal_expires_at，顶层命令expires_at与confirmation.expires_at各保留原作用域，适配仍未实现。

提交前取消持久化并删除待提交项；AI晚到结果按intent状态丢弃。若commit已发出，取消与提交在服务器同一对象上串行比较：取消先落库则后续提交拒绝；消息先落库则取消不能再阻止发送，返回已提交状态，不承诺撤回别人已看到的内容。此已提交取消错误的传输枚举待协商：A01候选ALREADY_COMMITTED，A05候选TOO_LATE。A01文本暂沿用前者作候选名称，非冻结；仅当TOO_LATE明确指同一已提交状态才可作对照，不能把过期、超时或未知提交结果都映射为已提交。

## 完整轨迹一 离线三人相遇

前置虚构用户 Amber/Birch/Cedar，设备 A/B/C；双方基础 scope=`peer.discover,peer.identity,theme.join`，快照 rev7，显式长期基础许可；均有 `toast-v1`。A01-D03 认证和硬件由 mock 替代，非真实广播包。

| 顺序 | 请求/事件及关键载荷 | 校验与结果 |
| --- | --- | --- |
| 1 | A/B/C 广播 `{protocol:1,nonce:<各自随机值>}`，MAC 可轮换 | 不含个人 ID；没有手机/云 |
| 2 | A↔B、A↔C、B↔C 调 `peer.authenticate`，绑定双方 nonce 与会话 | mock 可信认证返回获许可 peer_ref；陌生 D 返回 AUTH_REQUIRED，D 不获任何成员身份 |
| 3 | 每个观察者写 `evt_demo_enc_a_b` 等；`boot_id:a1,mono_ms:10000,created_at:null,time_quality:unknown,policy_revision:7` | 同一次反复广播只延长区间；A 的轻反馈一次。raw MAC 不入日志 |
| 4 | A 用户实体操作触发 `cmd_demo_theme_1`，trace=`tr_demo_meet_1`，`session_id:s_demo_1,theme_id:toast-v1,members:[A,B,C]` | 仅在已授权加密会话内传成员；群组全互许检查通过 |
| 5 | B/C 各回 `theme.ready`，同 session、成员摘要和资源版本 | A 收齐才发送 start；少一人则明确本次可参与集合并重新确认集合摘要或 abort，不伪造 ready |
| 6 | A→B/C `theme.start {session_id:s_demo_1,delay_ms:1200,valid_for_ms:3000}` | 相对时间方案待测；每设备记已执行 session，再播动画/偏好允许的振动；start 重复不再播 |
| 7 | 各写 `presentation.ended` 和自己的 encounter 事实 outbox | 局部时钟无共同绝对时间，不武断合并成确定活动 |
| 8 | 后来 A 走 Wi-Fi、B 经 App 上传，各 `sync.push` 原 event_id；A 重试一次 | 服务器 ACK 为 accepted/duplicate；只保存一次事实 |
| 9 | 服务端形成 `candidate_demo_1`，带来源和时间不确定性；用户纠正并确认 | 经成员确认/授权后成为 `activity_demo_1`，共享照片才对成员可见，陌生 D 的媒体请求 DENIED |

4 台与更多使用同一语义，连接/内存上限由能力表发布；不能将“可描述任意集合”当成已测无限多人。若 B-C 不互许，整个三人组不得携带彼此身份启动，可拆 A-B/A-C 合法子组并明确结果。

## 完整轨迹二 AI 录音代发消息

前置 A 关联 usr_demo_amber，B 关联 usr_demo_birch，服务器双方消息许可有效；录音内容为虚构“给 Birch 发一个干杯动画，写今晚见”。

| 顺序 | 请求/事件及关键载荷 | 校验与结果 |
| --- | --- | --- |
| 1 | 实体触发 `recording.start` → `recording.ready {intent_id:i_demo_1,audio_ref:aud_demo_1}`，trace=`tr_demo_voice_01` | 麦克风工作有指示；录音保存在本地，自动结束或取消 |
| 2 | Wi-Fi 断开，A→已关联 App→服务 `media.upload` + `message.prepare {intent_id:i_demo_1}` | App 仅 relay；服务核设备证明/同意与媒体摘要，返回任务受理，不是已发送 |
| 3a | AI产 `IntentCandidate {intent_id:i_demo_1,recipient_aliases:[Birch],candidate_parts:[text:今晚见,animation:toast-v1]}` | 模型输出不能证明Birch身份或权限；无提交能力给模型 |
| 3b | 服务以已认证发送用户和当前好友许可权威解析，生成 `proposal {proposal_id:prop_demo_01,recipient_ids:[usr_demo_birch],parts:[text:今晚见,animation:toast-v1],proposal_expires_at:02:05Z}` | 无匹配拒绝、歧义澄清；假设02:00Z生成，固定H1、C1，示例配置a01-example-300s给出该期限，不是批准默认；与独立的超时向量分开 |
| 4 | 服务→A `preview.present {proposal_id:prop_demo_01,preview_digest:H1,challenge:C1}` | A 验签、资源、完整收件人与内容，显示 `preview_shown`；此时云端 message 数仍 0 |
| 5 | 02:00:20Z 本地实体点击 → `input.confirmed`，设备创建凭证 `{proposal_id,preview_digest:H1,challenge:C1,input_counter:42,device_id:A,...proof}` | 不接受 App 的模拟点击；重复点击返回同一次确认 |
| 6 | A 发上述信封的 `message.commit`；Wi-Fi 恢复与 App 都发送相同 ID、键与载荷 | 服务当前许可再检；原子消费 challenge 并创建 message=`msg_demo_01`；重复返回同 message_id，不再创建 |
| 7 | A 收 `result {phase:succeeded,payload:{status:committed,message_id:msg_demo_01}}` | 此时才能显示已发送；B 未联网则服务器等待，不能称 B 已收 |
| 8 | B 拉取 msg_demo_01，持久化 ACK，然后展示并回 `message.presented` | 服务记录独立状态；A 可按权限查询，不推断真人已阅读 |

分支：在步骤 5 前按取消→cancelled，后到的 AI 或提交均拒绝；换收件人/内容→新预览；步骤 6 前好友许可撤销→DENIED，无消息；响应丢失→commit_unknown，仅查询原命令/intent，不自动重发；超过 02:05Z 到达→EXPIRED，要求新预览确认；在提交已发出的未知状态取消→先查/串行取消，不能谎报取消成功。

## 错误与重试

错误 result 形如 `{"request_id":"cmd_demo_001","phase":"failed","error":{"code":"DENIED","retryable":false,"reason":"scope_not_granted","retry_after_ms":null},"trace_id":"tr_demo_voice_01"}`。错误文本不包含无权知道的用户身份、媒体路径或密钥。

| 错误码 | 含义 | 调用方动作 |
| --- | --- | --- |
| AUTH_REQUIRED / AUTH_FAILED | 缺认证或认证失败 | 停止业务，重建可信会话；限速 |
| DENIED / POLICY_EXPIRED / POLICY_TIME_UNKNOWN | 权限不足、期限结束、无法判断期限 | 不自动放宽；更新快照/时间或提示拒绝 |
| CONFIRM_REQUIRED / PREVIEW_MISMATCH / EXPIRED | 无实体确认、内容不符、过期 | 新预览和实体确认，不静默重试发送 |
| CANCELLED / ALREADY_COMMITTED（A01候选） | 已取消或取消到达时已提交；A05的TOO_LATE候选待协商 | 明确最终结果；不重复发送；枚举尚未冻结，未知结果须查询 |
| IDEMPOTENCY_CONFLICT / CONFLICT | 同键异载荷或修订冲突 | 拉取权威状态，不能换键绕过 |
| VERSION_UNSUPPORTED / UNSUPPORTED_CAPABILITY | 协议/资源/能力不支持 | 安全降级；不绕过 required_features |
| MODULE_GONE / RESOURCE_MISSING / MISSED_START | 模块拔出、资源缺失、会话迟到 | 清理旧代命令；本次失败可见 |
| OFFLINE_NOT_QUEUED / OFFLINE / TIMEOUT / BUSY / RATE_LIMITED | 无云路由、结果未知、忙或限流 | 云消息不入离线待发队列；未知提交只查结果，重新发送需本人发起/确认；其他无副作用查询可按retry_after退避 |
| STORAGE_FULL / PAYLOAD_TOO_LARGE | 容量或载荷超限 | 不宣称保存成功；释放空间或缩减内容 |
| INTEGRITY_FAILED / UPDATE_UNSAFE | 验签/摘要失败或更新条件不足 | 保留旧版；禁止激活；记审计与诊断 |

HTTP 可映射 401/403/409/413/429/503，业务 code 为权威语义。超时与断线不是授权成功；不可自动把 DENIED 转为排队待发，也不可将未授权对象是否存在泄露给请求者。


## A01-U01～U08增量命令与版本边界

| 草案命令/对象 | 最小业务约束 | 对应状态与拒绝 |
| --- | --- | --- |
| consent.confirm / consent.revoke | purpose、notice_version、本人主体、逐项确认、expected_revision、幂等键；撤回本地持久化后优先同步 | notice_seen不授权；旧修订确认不能覆盖撤回，CONFLICT需重新本人确认 |
| diagnostic.upload / diagnostic.delete | 同意修订、用途、retention_policy_revision、first_accepted_at、delete_due_at；days只能显式14/30，未定null | CONSENT_REQUIRED / RETENTION_UNDECIDED；删除pending/partial/verified分开，重试不续期 |
| activity.auto_join / photo_audience_expansion.confirm | 当前本人偏好/资格/修订；原上传者、asset集合、扩权成员集合及ACL/成员修订 | 默认建议不入会；旧图KEEP_OLD_ACL直到原上传者确认，修订冲突拒绝 |
| message.commit / message.status | online准入；同intent/幂等键；设备实体确认和现有提案期限 | 无网OFFLINE_NOT_QUEUED，提交未知commit_unknown只查询，联网不自动发 |
| peer.message / peer.message.receipt / peer.message.status | route=nearby_ble_direct、双方设备身份、message/intent/session/epoch/seq、内容摘要、peer.message许可、认证回执 | 候选功能；NOT_SENT / AWAITING_RECEIPT / RECIPIENT_PERSISTED / DELIVERY_UNKNOWN / PRESENTED；帧ACK不是收件，设备展示不是已读 |
| speaker.enable / speaker.connection_state / source.state | 显式启用；connection_id/revision；connected与playing分离；无连接超时参数null待定 | 连接存在时蓝牙优先，唱片不抢占不显示；旧事件拒绝、未定超时不可宣称实现 |
| pairing.complete / personalized_video.access | 本人认证、设备绑定证明、asset归属、当前ACL、用户选择播放/回看 | 扫码仅入口；缺绑定/权限DENIED，跳过视频不阻止完成配对 |

字段全定义和跨域状态机以10为准。新增语义通过product-policy-profile.json的required_features显式协商；不知道这些语义的旧端须拒绝相应操作，不可忽略后回退到自动待发/扩权。数据契约与mock不是生产JSON Schema或密码实现。
