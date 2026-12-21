# A01 最新产品决定、状态机与跨专项验收

修订：product-decisions-2026-11-13-r1。依据：总控转交的用户八项最新决定。性质：产品语义已决定；字段、实现、安全协议及硬件验证仍为草案，不是部署、真实上传、设置变更或硬件操作授权。共同信封protocol_version保持0.1，新增功能通过required_features协商，旧端不能忽略新授权语义后继续执行。

## 优先级与替代范围

本轮用户明确决定优先于冲突的旧建议；未涉及的既定要求、实体确认、审计和硬件R01/R02/R03禁令继续有效。下表编号A01-U01～U08仅为本专项追踪，不猜测全局决策号。旧记录保留为历史，不再作为现行候选；“第五个选A”只对应U05。

| 编号 | 当前产品决定 | 被替代或仍待定的部分 |
| --- | --- | --- |
| A01-U01 | 激活介绍后，本人真实知情确认可持续开启调试直到撤回，随时关闭 | 替代固定调试窗口作为唯一方式；隐私告知、预勾选、设备激活均不等于授权 |
| A01-U02 | 经同意的排错录音上传自有服务器，按参数化留存期自动删除 | 7天、成功即删/失败24h不再作为本用途当前候选；14或30天未选，不设默认，不擅自把范围解释为任选中间天数 |
| A01-U03 | 长期离线沿用最后同步的好友互动授权，联网更新；不因离线时长暂停 | 替代好友互动硬到期方案；已知撤回立即禁止，无法获知的远端撤回须明示延迟风险 |
| A01-U04 | 自动参加活动可在初始化默认开启建议，经逐项说明、本人确认后生效，可控制/撤回 | UI建议开启不等于生效；不偷偷加入，不自动扩大照片ACL |
| A01-U05 | 新相册成员看旧照片前必须取得原上传者确认 | 仅此项选A；退出相册后的照片处理未决定，不能套用A或默认删除/保留/转移 |
| A01-U06 | 无网不发云消息，不自动排队等联网发送；新增附近好友Bluetooth本地消息候选 | 撤销离线waiting_network/已确认待联网自动补发；日志补传和已在云提交后的收件投递不属此禁令 |
| A01-U07 | 按钮/设置显式开启蓝牙音箱；未连接超时退出；连接保持期间始终蓝牙模式 | 超时秒数待定；连接不等于播放，音频空闲不切唱片；连接时放唱片不打断、不显示唱片，可仅机械转动 |
| A01-U08 | 专属视频位于个性化App；赠礼卡扫码下载App或进官网配对，配对中/结束可选择播放，之后回看 | 扫码不证明身份或权限，不直接返回私有视频；不得把功能演示或第11张音频播放当成视频授权 |

## 同意、调试与录音生命周期

新增草案对象consent：consent_id、subject_user_id、purpose、notice_version、explained_items、confirmed_items、confirmed_by、confirmed_at、revision、state、revoked_at。purpose分为debug_content_access、diagnostic_recording_upload、auto_activity_join，分别说明并确认；默认建议和notice_seen只是展示事实。由可信用户会话确认本人、服务绑定主体与修订；远程管理员/创建者不能代本人同意。关闭入口常驻设置，撤回不要求先联网。

状态：not_confirmed → active → revoked；active无强制会话到期，持续至撤回，但新增用途/扩大范围需另行确认。调试开启不授权远程偷启麦克风。设备获知关闭后立即停止相应用途的采集/上传/访问发起，清除未上传排错副本及队列；服务收到撤回后拒绝新上传和新内容读取、撤销授权并记录实际生效时间。离线本地撤回保存高优先级tombstone，联网先同步撤回；不能谎称远端在本地离线时已即时知道。已上传排错副本默认继续按已告知留存期限删除；本人提出更早删除走可审计删除请求，不把关闭调试等同于已完成全域擦除。

配置raw_audio_retention_days=null，candidate_days=[14,30]，status=UNDECIDED。未选定或未告知确切期限时，真实排错录音上传不可启用；调试的已获同意元数据能力可独立存在。测试分别显式传14/30验证参数化，不选择生产默认。拟议起算点为服务器首次接受该排错对象的时间，记录first_accepted_at、delete_due_at和retention_policy_revision；重试、转码、失败/成功或恢复不重置。该起算点及本地待上传缓存上限仍需实施审阅，本轮不上传真实录音。

权限采用按用户/用途/时段限定的内容角色、理由和审计，运维日志仅元数据，不包含原始音频、完整聊天或凭据。存储私有，短期上传授权绑定主体/用途/同意修订/对象摘要及大小，不把访问URL当永久许可。排错副本与本人主动保存或作为消息发送的业务音频分asset_id/purpose，删除任务不能误删独立合法用途。

删除范围清单：本地未上传排错缓存、上传临时/分片、服务主对象、排错派生音频/转录/索引与缓存、对象历史版本/副本、备份恢复路径及任何已实际引入的处理方副本。每层记录owner、deadline、status和证明；不能宣称未核实的副本已删除。到期立即停止应用访问，删除作业幂等重试并告警；pending/retrying/partial/verified分开，失败不延长业务保留期限。备份物理清理窗口待实现确认，恢复先重放删除tombstone，过期数据不可重新服务。最小删除审计不保留内容本身。

## 最后同步好友授权与活动相册

好友互动快照增加offline_mode=last_synced_until_revoked、last_synced_at、revision、grants、revoked_grant_ids和签名。refresh_after只触发提示/同步，不构成暂停条件；offline_age不参与允许判定。缺快照/无该scope/认证失败/已知撤回仍拒绝，修订回退拒绝。旧有限期好友许可不能在客户端抹掉期限伪造签名：由授权方发出明确新策略快照并迁移，测试旧配置只作历史；迁移前旧端不得宣称符合U03。其他用途的临时上传、云消息提案、命令和证书安全校验不随U03变成永久授权。

联网后先同步已知撤回和最新好友策略；服务动作始终用当前ACL。离线可标“基于最后同步授权，撤回可能尚未同步”，不伪称即时撤权。附近消息另需peer.message scope，不把发现/主题scope自动扩大成发送权限。

自动参加状态：suggested_on（尚未授权）→ consented_enabled 或 disabled；withdrawn立即阻止之后自动加入。服务activity.auto_join只在本人已确认、当前enabled、活动资格/候选事实校验及对应修订均通过时执行；操作带幂等键，竞争时重检撤回修订。离线只记录相遇事实，不能伪造云活动成员关系；重连时按届时偏好/权限处理。关闭不自动退出已加入活动，也不决定退出后的照片处理。

旧照片扩权：membership.pending/active与photo_acl.revision分离，新成员入册不自动继承旧照片。生成photo_audience_expansion请求，绑定原上传者、明确asset_id集合、新成员集合/摘要、membership_revision、旧ACL修订、approval_id；仅原上传者可信确认后服务CAS扩权，名单或照片集合变化必须重确认。批量确认须逐项展示范围，不能管理员/其他成员代同意。无确认、拒绝、上传者不可联系或修订冲突，旧ACL保持；新成员不可读旧缩略图、原图、索引或通过旧链接绕过。成员退出后的访问资格按当前ACL撤销，照片所有权/保留/删除/转移规则独立待定，不自动删除。

## 云消息与附近Bluetooth候选

云消息要求发起时服务实际可达，App可提供有网桥接；仅Wi-Fi关联不代表online。状态草案：draft → preparing → preview_shown → confirmed_online → submitting → committed → recipient_persisted → presented。无网发起/确认返回OFFLINE_NOT_QUEUED，不写可自动执行的发送队列。提交前断网转needs_user_resubmit，重连只提示，用户重新发起并预览/实体确认后才发送；旧离线队列迁移到隔离的非执行审计记录，禁止恢复自动发送。草稿存储不是待发队列，不能自行改换为本地链路。

若请求已可能越过网络边界但ACK丢失，进入commit_unknown；只允许查询同intent/idempotency_key的结果，不自动重发变更命令。已提交返回原message_id；权威确认未提交后再请求用户新确认，服务仍对原intent作唯一约束，防止延迟旧包与重试双发。断网不能撤回已经在途的请求，也不能伪称没有发送。取消与提交沿用串行事务语义。云端已committed后收件人离线的服务投递可继续，与发件人离线自动排队不同。

本地候选route=nearby_ble_direct必须由发送者明确选择，展示当前可达且双向认证、获peer.message许可的好友；不声称远端可达，不经陌生设备/共同好友转发，不自动升级到云或后台等待未来遇见。首轮候选先研究有界文本/预装资源引用，音频/大媒体的容量与体验未批准。离线云AI不可用，不伪造AI解析结果，采用本地可预览内容及明确收件人。

草案消息字段：message_id、intent_id、route、sender_device_id、recipient_device_id、content_digest、session_id、session_epoch、seq、consent/policy_revision、confirmation_ref；用户与设备绑定由认证确定。认证层要求双向密钥证明、新鲜挑战、会话密钥协商及标准AEAD；绑定双方身份、路由、会话和完整内容，计数器/nonce不可重用。BLE加密或bonding不等于好友许可；算法、密钥轮换、失钥恢复与规范编码交RFC-002/003审阅，不自创生产握手。

接收端在展示前完成认证/权限/完整性/重放检查，以sender_device_id+message_id持久去重并绑定摘要；同ID异内容拒绝，同内容重试返回原持久回执、不再展示。帧绑定session_epoch+seq与payload_digest，旧会话/计数回放不能执行；合法重试用新的受保护传输序列和相同业务ID。跨重启会话新随机挑战、去重记录可恢复；存储不足拒绝新消息，不能丢去重记录后重复执行。重新连接只查询已尝试消息的收件状态，未提交消息需用户重新发起，不能排队日后自动发送。

发送状态与回执：prepared → transmitting → awaiting_receipt → recipient_persisted；失败前可标not_sent；边界不明为delivery_unknown。BLE write/分片ACK仅transport_accepted，不是收件成功。recipient_persisted回执须接收端已验完整消息并原子持久保存，回执绑定收件人/message_id/digest并认证；presented表示设备展示，不等于真人已读。断链不得猜测成功或失败，不云端补发；未知状态通过同ID查询解开，无法查询持续显示未知。

### 官方资料核查与未验证边界

查阅2026-11-13：[Espressif ESP32-S3 BLE概览](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/ble/overview.html)明确其支持BLE、不支持Classic；[NimBLE peripheral示例](https://github.com/espressif/esp-idf/blob/master/examples/bluetooth/nimble/bleprph/README.md)展示GATT服务端、读写/订阅及可配置SMP安全；[central示例](https://github.com/espressif/esp-idf/blob/master/examples/bluetooth/nimble/blecent/README.md)列S3目标及扫描、连接、GATT客户端、加密能力。资料支持“有BLE本地数据通路可研究”的推论，不是产品已实现；不能把示例默认设置当生产安全方案。只读资料，未编译/烧录/改配置。

A03/A02须验证目标SKU、SDK锁版、中心/外设角色调度、发现/相遇与消息共存、MTU分片/流控/丢包、断链/重启持久性、内存/功耗及真实场景可达率；A01/A03审阅安全协议，A06提供身份/授权材料及撤回同步。手机平台后台行为若进入路径另由A08验证。本轮纯状态mock不模拟射频、真实密码学或存储掉电。Classic音箱为A04另一条硬件路径，BLE消息可行不证明A2DP可用，硬件R01/R02/R03禁令不变。

## 蓝牙音箱与唱片状态机

speaker.enabled由按钮/设置的明确操作产生，和speaker.connected、speaker.playing分开。状态为record_mode / bt_waiting_no_connection / bt_connected_idle / bt_connected_playing。无连接时音源仍为唱片，放上播放、拿下停止；不能把单次NFC丢读当移除。显式开启后进入等待窗口，bt_no_connection_timeout_s=null（待定）；配置未定则不宣称已实现产品超时，mock必须显式提供实验值。

连接成立即选择蓝牙源，即使没有正在播放；期间放/拿唱片不得抢音频或显示唱片卡片。可仅机械转动是允许的候选行为，不绕过电机保护/禁令；mock默认不驱动机械。暂停/静音/音频空闲保持蓝牙模式，不启动“无连接”超时。只有真实断开后才回唱片模式，重新等待连接的窗口从断开事件起算（实现提案），超时退出可连接状态；不得因任意播放状态事件误退出。断开时已经在场唱片如何重新触发播放，按明确在场确认处理并在A04测试记录中说明，不能重复NFC包重启曲目。

事件source_revision/connection_id隔离迟到连接事件，连接与超时竞争按当前真实连接状态处理；已连接的超时事件无效。显式关闭须结束蓝牙音频会话并切回无连接状态，不能在实际仍连着时显示已关闭。该源优先级已由用户决定，硬件模块/接口选型仍未批准。

## 个性化App视频与配对

gift.scan → download_app 或 official_pairing_entry → identity_authenticated → device_binding_verified → optional_video_offer → playing/skipped → replay_available。官网入口负责引导配对，专属视频在个性化App内；提供配对某步或结束时的可选择播放，后续在App回看。不自动播放，不强迫观看才能配对。

二维码只含入口引用，不含永久媒体URL/凭据；扫码、知道设备号、已安装App均不构成观看授权。服务对每次目录、缩略图和播放请求验证本人会话、设备绑定、视频归属/当前ACL，返回有界访问能力；绑定失效或撤权拒新访问。已合法交付副本不能保证远程抹除，沿用07媒体分层撤权边界。

## 跨专项验收与集中未决项

| 验收组 | 主责与交接 | 必测行为与证据 |
| --- | --- | --- |
| U01/U02 | A03采集/关闭；A08同意UI；A05用途；A06删除；A09访问审计 | 告知无确认不可启用、持续至撤回、离线关闭、14/30参数分别验证、未定拒上传、重复/失败不延长删除期、删除失败不谎报；无真实录音 |
| U03 | A03授权快照；A06同步；A07/A10风险说明 | 长离线允许最后同步scope、已知撤回拒绝、修订回退拒绝、无网未知撤回如实说明；签名和真机另测 |
| U04/U05 | A07流程；A08本人控制；A06事务ACL | 默认建议未确认不入活动、撤回与入会竞争；新成员无旧图权限、原上传者确认及修订绑定、缩略图/链接越权；退出照片规则不代定 |
| U06 | A03本地会话；A05无云AI降级；A06云提交/查询；A08/A10状态 | 离线无云待发队列、重连不自动发、unknown只查、同intent不双发；BLE帧ACK不等收件、重复/异载荷/重放拒绝；射频/密码学单列未验证 |
| U07 | A04音源状态；A03/A08控制；A10展示 | 显式开启、未连超时、已连空闲不退出、连接时唱片不抢占不显示、拿下停止本地、迟到事件；A2DP与电机实机另测 |
| U08 | A08 App/配对；A06媒体ACL；A10入口 | 扫码无权、绑定未完成拒视频、跳过可完成配对、本人选择播放、回看仍验权、撤权拒新请求 |

原PRD E2E-01～13编号及最低标准保持；上述用例为新增交叉验收，不能用mock替代原真机验收。

集中列表：PENDING-01录音保留14或30天；PENDING-02蓝牙音箱无连接超时秒数；PENDING-03退出相册后的照片保留/删除/所有权规则。这三项未最终确定，由总控统一询问。其他实施待审项包括删除各副本/备份时限、排错起算及本地缓存上限、BLE载荷/安全profile/容量/功耗、媒体撤权传播与旧A01-C03～C06参数；硬件A01-PWR-D01～D03继续待决，不把本轮产品决定当硬件选型批准。

后端连接信息只承认用户名更正为user；本包不保存、引用或传播任何密码，不尝试连接服务器。

## mock与审计可信度

product-policy-profile.json保存已定语义和null待定项；product-policy-fixtures.json只含虚构布尔验证结果/事件及显式实验参数；product-policy-mock.mjs为独立纯状态模型；product-policy-tests.mjs执行这些新语义断言并输出单独报告。它不读取或移植verify.ps1/A06实现，不实现密码学、设备、真实存储或网络，也不是绕过受限PowerShell脚本。旧verify.ps1仍NOT_EXECUTED，旧fixtures.json标为历史范围。

08契约及两份synthetic-timing JSON保持原字节、SYNTHETIC_ONLY；其“本地等待网络”等旧向量仅用于隔离计时研究，不能作为产品离线自动发送许可。新产品路由准入必须先于计时：无网不创建云发送任务，实验期限不替代同意/授权/可达性。测试结果分别标DOC_REVIEW、STATIC_CHECK、SEMANTIC_MOCK、CRYPTO_NOT_VERIFIED、RF_NOT_TESTED、HARDWARE_NOT_TESTED，不升级为生产就绪。
