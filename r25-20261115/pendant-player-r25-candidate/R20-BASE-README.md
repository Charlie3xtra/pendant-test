# r20 SQLite 配对视频持久适配候选

本候选已经实现真实 SQLite 仓储适配，并接入现有统一服务端凭据、会话和设备归属资格。配对、PLAY/SKIP 选择、撤回和原请求回执跨进程保留。返回内容仍是合成动画参数；真实视频、生产鉴权、真实配对设备均未验收。状态为 SQLITE_ADAPTER_CANDIDATE_INDEPENDENT_QA_PENDING，durability_implemented=true，durability_accepted=false。

冻结 r19 包 SHA256 为 4a9d07be1aad3e221170396fc0ce5babe71b930a94cce432c956c13930189d54；原包和演示库不变。本目录是从其独立提取的新候选。旧内存入口和相关说明移到 references/r19-interface-history，扩展名 .txt，仅作历史材料。旧 evidence、R18-BASE-README 等也只证明各自原有范围。

## 启动和复验

Python 3.14 标准库及已有 Node 20+；无需安装。所有示例均使用全新自有路径。启动仅绑定 127.0.0.1，首行 JSON 给出 URL，打开其 /pairing-workbench。保持进程标准输入打开；输入 STOP 或 EOF 会关闭服务器和仓储锁。

```text
python -B pairing_sqlite_process.py --db NEW_R20/FIC-core.sqlite --plan-root NEW_R20/FIC-plan-root --video-root NEW_R20/FIC-video-root --explicit-sqlite-candidate
python -B test_pairing_sqlite_http.py --out NEW_HTTP_OUT
python -B portable_pairing_sqlite.py --out NEW_PROCESS_OUT
```

重启使用完全相同的 R20 自有路径。会先只读核对核心库绑定、仓储标记、profile 和 schema，再获取进程独占锁；不接管 r19、外来库或不匹配的实例，不提供迁移和内存回退。启动中途失败留下的目录需保留排查，另用新目录。根目录禁止符号链接、junction 和数据库硬链接。本候选仅支持一个运行服务持有该仓储。

A 使用公开合成口令 FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT 登录，刷新配对入口并明确选择 B，创建并复制 FIC 码；B 用对应 B 口令登录后粘贴接受。接受不自动播放。选择跳过后不创建播放句柄；以后刷新、明确选择自己的配对并回看。重启后须重新登录；旧会话的句柄不可继承。每帧重查当前资格、会话、配对许可、撤回状态、配对 revision 和有效期。关闭子视图清除监听和帧回调，保留父级会话。

## 存储与输入固定

A08 cleanup-fixed ZIP eabe133657444d3d23b60c81018c113209151991536f6be8f557df36644b7cfd；最终证据 ZIP 468bb0b7fa8e52174b0708982d223ca5df10828b04c73cff78326b2cd244afc0。逐字节 vendor 后端 SHA256 0470fccf4bb7286910277f1ce6887349bd8b60bc68da754e87c6227b5ce92302。启动核对该文件摘要，实际执行其 SQLitePairRepository 构造器建原始三表。原类每个方法自开连接提交，不能组成统一原子回执，所以本适配器覆盖写操作，把原始表与政策、revision、请求回执扩展表放进同一个 BEGIN IMMEDIATE 事务。没有使用 FicAuthority 或 SyntheticPairService 鉴权。

原接口 FICPAIR1:32 位十六进制码和 FIC-PV-H-32 位句柄通过 SHA256 映射到上游仓储的哈希列；不宣称与其独立 SyntheticPairService 的 64 位线格式直接互通。会话绑定哈希包含统一服务端 session_id 与本次服务 epoch。repository_epoch 稳定存入 SQL，服务 epoch 每进程更新。核心库另存仓储实例和 profile 摘要，防止跨库拼接。

业务写入与原回执一并提交；发生已知权限拒绝时回滚业务，仅记录拒绝回执。私有提交检查点故障时业务及回执均回滚。邀请码、播放句柄、Bearer、会话 ID、完整请求体不存入视频库或日志；原回执只保留去除邀请码/句柄后的元数据和 body SHA256。初次成功响应中的秘密只在请求内存中返回。重复原请求和查询永远是历史结果，不授予当前访问、不重新生成秘密、不自动播放或重发。

SQL 高水位时间跨重启保留；拒绝或业务事务失败也不能把已经观察到的到期时间回退。显式夹具值为邀请码 120 秒、句柄 60 秒、动画 12 秒；这些不是生产默认。配对许可仍仅有显式案例 A→B，不推导一般好友/反向授权策略。choice 沿用配对级形态，未宣布为最终多查看者策略。

写锁繁忙时返回 503 未知，不排队、不后台重放。失败的撤回没有成功承诺，也没有持久撤回意图队列；锁释放后原配对仍可能有效，用户须查询原请求并明确再次操作。持锁期间帧检查也因时间高水位写入受阻而拒绝。成功确认的撤回会持久保留，旧句柄及历史回执不能恢复访问。不声明物理媒体删除。

## 验证边界

本候选自有 HTTP 检查包含身份精确字段、无附带消息/相册授权、重启后的跳过回看、会话与 revision、成功撤回持久化、并发接受、原请求冲突、ACK 丢失后历史查询、业务/回执原子回滚、到期高水位、锁冲突和只读启动拒绝。客户端使用受控最小 DOM 加实际 HTTP，明确不代表原生浏览器或摄像头。便携测试创建三个实际 OS 子进程，首次强制终止后在相同 SQL 上重启，再撤回并再次重启，等待所有测试进程退出并检查端口关闭。完整计数见当前候选外部封存回执，不与上游测试计数合并。

没有重复 A08 已完成的九项独立后端测试或五套 DOM 专项。A08 原始专项及 r19 精确包独立 QA 仍按独立队列处理，本候选需要另行精确哈希专项 QA。A06 PNG r2 未导入、未执行、未接入；其独立网关没有替代统一 require_system_user、authorized_photo 或逐上传者旧照授权。现有主库资格和相册政策保持原实现。
