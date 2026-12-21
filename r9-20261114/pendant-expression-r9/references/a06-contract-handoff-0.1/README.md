# A06 接口映射与合成合同交接 0.1

仅供指定服务器负责人在**单独授权的隔离环境**内评审和执行；本包不含凭据，不自行连接服务器。`service.py` 和 `test_http.py` 源于 A06 0.2，仅在交接副本增加一项风险观察用例；不修改统一工程。`python -B test_http.py` 会自行创建本机 127.0.0.1 随机端口、独立临时 SQLite 和虚构 FIC 数据，进程结束后关闭；需要 Python 3.10+ 标准库和本地文件/回环权限。不要指向现网端口、现网数据库或真实数据。

本包的风险观察用例刻意验证：A06 独立服务在离线请求被锁拒绝（503）后，只保留此前的 SQL 在线状态；旧确认仍可提交。这一用例**通过意味着复现了已知风险，不意味着失败关闭已实现**。它不直接运行统一 r5，不能证明其当前缺陷是否已修复。`test-results.txt` 记录实际执行证据，统一端修复须由负责人另行验证。

## 端点与字段映射

| 维度 | A06 独立 `/event` | 统一 r5 `/api/event` |
|---|---|---|
| 请求 | 直接 POST `event`，顶层 `scope/protocol_version/kind/actor` | POST `{domain,event}`；domain 为 `unified_simulation` 或 `local_sqlite`，内部 event 同样使用 `SYNTHETIC_ONLY` / `pendant-sim/0.1` 和虚构 actor |
| 预览 | `route=cloud_simulated`、`recipient`、`content`、`idempotency_key` | `local_sqlite` 指定 `candidate=FIC-CANDIDATE-HELLO`，包装层从固定候选解析 recipient/content，转发 key；不是生产权威身份解析 |
| 确认 | `proposal_id/revision/digest/challenge/fixture_confirmation` | 包装层将 `input=physical_button` 映射成公开 fixture token；均非实体按键证明或鉴权 |
| 响应 | `seq/event/code/payload/state`，state 是 A06 局部状态 | `seq/domain/event/code/payload/state/backend`，state 为 RAM 引擎，backend 为 SQLite 快照；不能把两者当成原子一致快照 |
| 网络 | `network` 直接写 A06 设备状态及失效预览 | `unified_simulation` 的 network 先更新 RAM，再镜像到 SQLite；镜像失败时存在分叉风险 |
| 错误 | 400 `INVALID_REQUEST`、408 `REQUEST_TIMEOUT`、413 `BODY_TOO_LARGE`、503 `STORE_UNAVAILABLE` | 400 `INVALID_SYNTHETIC_REQUEST`、408 `LOCAL_REQUEST_TIMEOUT`、413 `LOCAL_BODY_TOO_LARGE`、503 `LOCAL_STORE_UNAVAILABLE`；语义类似但字符串不相同，不可盲映射或自动重发 |
| 幂等 | `(fixture actor,idempotency_key)` 唯一；同键同内容稳定预览，同键不同内容冲突，失效预览不因读取续期 | key 由包装层透传；请求内容来自固定候选；统一负责人需在自己的代码和测试中确认并发、重试与修改候选语义 |
| 回执 | `COMMITTED_SIMULATED` 为服务 SQLite 行；`RECIPIENT_PERSISTED_SIMULATED` 为同一服务库的接收回执；`PRESENTED_SIMULATED_NOT_HUMAN_READ` 为另一行 | 含义相同，统一 UI 以 proposal、sender、recipient 关联。后两者不是独立设备持久化或人已读证明 |

统一包装层直接 `Store.dispatch`，绕过 A06 `Handler` 的 65536 字节、请求长度/传输编码、超时、UTF-8/重复 JSON key、错误 JSON 与独立 handler 的异常映射；r5 包装层有自己的大小、嵌套、来源和错误检查，须在**包装层**测试，不能由 A06 `/event` 测试推断。A06 Store 的事务和业务校验仍在直调用时执行。65536 字节、超时及 20 秒 TTL 均是本地实验参数，非已冻结产品限制。

## 离线写失败的失败关闭建议

现有读取快照的 `Gateway.dispatch` 在锁内先更新 RAM，再调用 SQLite。若后者因忙而返回 503，RAM 已离线、SQLite 仍在线，现有代码对 local_sqlite 确认只调用 `allowed()`，没有检查 sender RAM online；旧 preview 因 SQL 未失效而可能提交。此结论基于所读代码静态分析，不等于统一 r5 动态测试或负责人修复结果。

建议两个可比较方案：

1. **持久失效优先**：在 gateway 锁中先把发送方离线与所有待确认云预览失效写入同一 SQLite 事务，成功后才发布 RAM 离线及成功响应；写失败保留显式 `network_change_pending/unknown` 护栏，拒绝该 actor 的新预览和确认。不能用 RAM 回滚成在线来暗中丢弃用户的离线意图。
2. **网关暂态护栏 + 持久补偿**：收到离线意图立即设置 actor 的进程内 fence 并阻止提交，排队重试持久失效；只有持久化成功且重新同步的状态一致时按明确流程解除。503 表示状态未完成而不是允许重发消息；查询已提交结果仍遵守读取授权，不被解释成再次提交。

两方案都必须处理进程崩溃：只有进程内 fence 无法保证重启后记住未落盘意图。重启后应默认该 actor 网络/预览为未确认且禁止新提交，直至设备重新握手并完成持久失效与状态同步；若连持久恢复都失败则保持阻断。授权撤销、确认与离线状态变更要在同一权威事务或有可证明顺序的状态机中裁决；只靠 UI 状态或重试不够。需做 SQLite 锁竞争、失败时 RAM/SQL 对照、并发确认、释放锁后旧确认拒绝、断电重启及已提交查询不重复等端到端回归。

## 合同检查预期

套件检查预览重放字段、同键异内容冲突、并发确认唯一提交、离线不排队、旧预览失效、SQLite 写锁 503、重启后持久回执和查询。额外风险观察检查失败离线写未能保存在独立服务时旧确认可提交，用以促成网关护栏；不要把它当通过安全验收。fixture 身份/确认可伪造；不得把本机或服务器合成通过表述为真实鉴权或全链路生产验证。
