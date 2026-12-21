# SQLite 忙时的状态一致性修复 r6

当前为修复候选，待独立 QA 复核，未宣告验收。仅本机虚构业务，无 SSH、现网操作或部署。

## 已复现的缺陷

使用归档 r5 ZIP（SHA256 `4464453cddf298b359902276b7baf80bfd8c994cef2335bc42834e45af75c0cb`）和独立 QA v5 原样探针 E05，实际复现 RAM 离线、SQLite 仍在线时旧预览提交成功。证据为 `evidence/qa-v5-before-r6.json`。运行器只重建本任务内的目录结构，未修改 QA 判断、HTTP fixture 或原专项文件。

旧实现先修改 RAM，再镜像 SQLite；503 没有撤销已生效的离线意图，但后续确认只检查旧 SQL 在线状态。修复保留真实离线意图，不把 RAM 回滚成在线来隐藏失败。

## 修复行为

`safety_state.py` 在 SQLite 之外保存同目录 `.safety.json`，每次状态变更先写临时文件、flush/fsync，再原子替换。记录网络状态、朋友/权威状态、取消和重置边界，不记录待发送消息。RAM 已生效而 SQL 失败时，HTTP 返回 503，快照和错误响应明确 `pending_reconciliation`、`cloud_writes_blocked`；UI 读取当前状态，不自动重发。

`StoreCompat` 在 `BEGIN IMMEDIATE` 事务中按序对账状态日志、失效旧预览，再处理当前明确请求。已应用序号与摘要同事务写入 `gateway_safety`，两端权限镜像也在同一事务，失败整体回滚。恢复网络不会跳过之前的离线失效边界。新提交的在线门禁同时取 RAM 与 SQL 的保守交集；已有提交仍返回原 ID，不补发、不回滚已提交记录。

重启默认未绑定且离线，恢复持久朋友/撤权意图，并把启动重置边界写入日志。所有未提交旧云预览先失效，再允许重新建立虚构绑定和权限。SQLite 仍忙时可保持待对账并拒绝云写入；日志损坏则拒绝启动，日志写入失败在当前进程锁定云写入。取消无须等待在线/朋友门禁，但仍按提案 actor 校验归属；已提交消息的取消只返回原结果，不撤销提交。

这里提供显式的待对账状态，不把 RAM/SQL 在故障期间伪装成同一物理状态。成功对账后两者网络/政策状态一致。一个网关进程独占一组 SQLite 和 sidecar；两者必须成对保存。已验证进程强制结束和重启，未验证物理断电或磁盘数据丢失；没有将 sidecar 摘要宣称为防篡改或生产鉴权。

## 事务失败验证

实际 journal mode 为默认 `delete`，没有为测试改变模式。自有写连接持有 `BEGIN IMMEDIATE` 验证事务开始 BUSY；写入后注入异常验证消息行、政策行和安全序号整体回滚；自有读事务阻塞 COMMIT 验证真实 `SQLITE_BUSY`。记录显示失败 COMMIT 时 `in_transaction=true`，随后回滚，显式关闭连接时已为 false。释放锁后，时钟等无关事件不提交失败消息；只在用户明确重试原提案时提交一次，回执不伪造。证据为 `evidence/sqlite-commit-busy-r6.json`。

SQLite 官方说明 BUSY 可以发生在事务开始及 COMMIT，读者阻塞 COMMIT 时事务可能保持活动，因此本地实现选择失败即回滚并关闭连接，不保存可被后续操作提交的连接。[结果码](https://www.sqlite.org/rescode.html)，[事务边界](https://www.sqlite.org/lang_transaction.html)。

## 本机结果及待复核边界

完整 130 项回归通过，新增 15 项 r6 测试。独立 QA v5 原样 H01–H09、E01–E06 探针及 5 项恢复合同共 20 项在本机通过；执行者仍为统一负责人，不等于独立 QA 已签收。四类限制写失败后实际强制结束自有子进程，并在锁仍持有时重启，结果见 `evidence/r6-crash-recovery.json`。DOM 为最小替身，浏览器视觉、键盘、真实设备未验收。

首轮 127 项中曾有 1 项失败：重连镜像失败后只重放了离线状态，SQL 继续离线，未出现云提交。现已把明确网络恢复也纳入有序日志，使对账完成后状态一致。首轮失败日志保留于 `evidence/r6-first-iteration-test-results.txt`，最终结果另见 `evidence/test-results.txt`，不以覆盖旧日志掩盖迭代。

核心、唱片引擎、固定 A06 0.1 Store 原文件及 7 场景 134 帧基线保持不变。A06 0.2 独立 Handler 未覆盖、未作为统一入口。已审阅 A06 `contract-handoff-0.1` 的接口映射及失效优先/持久补偿建议，采用持久状态意图加保守门禁；其 10 项结果包含一项已知风险观察通过，不作统一修复通过证据。

交付的另一个 ZIP `pendant-gateway-contract-r6.zip` 只含复测脚本、固定 FIC fixture、独立 QA 探针和说明。指定服务器负责人可通过指定 DSH 在获授权隔离环境执行，返回源码哈希、JSON 和日志供独立 QA 核对。该包不接现有端点，未执行跨端或生产验收。
