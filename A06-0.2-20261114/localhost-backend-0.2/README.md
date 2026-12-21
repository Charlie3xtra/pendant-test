# A06 localhost 合成服务 0.2

0.2 是与 0.1 并存的候选补丁；未改动统一工程或其复制版本。统一 r4 有自己的 HTTP 包装层并直接调用 Store，下面的独立 HTTP handler 修复不会自动改变 r4 的 `/api/event`。具体兼容影响见 `integration-review.md`；完整独立测试结果见 `test-results-0.2.txt`。原 0.1 测试记录保留在 `test-results.txt`。

这是独立的本地 HTTP + SQLite 测试服务，不是生产后端。只监听 `127.0.0.1`，接受 `SYNTHETIC_ONLY`、`pendant-sim/0.1` 和两个人造设备 ID；没有真实用户数据、真实身份验证、设备签名、加密、TLS 或安全管理员功能。任何本机进程都能伪造 fixture 身份、授权和确认，**禁止暴露到公网、真实服务器或接入真实数据**。

## 运行与测试

Python 3.10+ 标准库；实际测试使用本机便携 Python 3.14.10。经允许的环境中，运行 `python -B test_http.py` 启动随机 localhost 端口和独立临时 SQLite 数据库，测试期间重启服务，结束后停止子进程。测试需要本地网络和临时文件权限。也可用 `python -B service.py --db <独立合成数据库路径> --port 0` 启动，输出随机端口；手动停止进程。绝不能指定真实数据库。实际测试结果见 `test-results.txt`。

## 契约及差异

`POST /event` 接收统一 r3 合成信封，返回 `seq/event/code/payload/state`；事件及响应映射见 `contract.json`。序号持久递增，SQLite 事务串行化状态变更。实现预览、fixture 确认、持久提交与查询、接收和展示两层回执、权限版本、离线不入队；发送方提交前断网立即令现有预览失效，重连后必须重预览（r3 实验，不决定生产 intent ID）。20 秒是 r3 的本地实验 TTL，不是产品默认。

假设备名 `actor` 和 `fixture_confirmation` 是公开、可伪造的合成输入，不能证明用户、设备、屏幕展示、按键、身份或授权；和统一 r3 的 `physical_button` 是需要明确映射的两种虚构表示。收件人由客户端提供，缺少 A05 候选权威解析；fixture policy 可由请求修改，不是可信 ACL。客户端传输可访问时才发事件，本服务不能代表真断网检测或真实消息送达。仅模拟一个有向授权标志及 revision，不实现真实完整好友图；无本地 BLE、照片 ACL、录音、配对、真实网络恢复和真实加密。r3 的状态结构、所有事件和确认凭据并非全部实现；集成由统一负责人评审、复制及验证，未声称已集成。

数据库在本地保存模拟预览、提交、回执和事件序号；`COMMITTED_SIMULATED` 指 SQLite 事务已提交，`RECIPIENT_PERSISTED_SIMULATED` 指合成接收回执写入该同一本地库，并非真实收件设备持久化；`PRESENTED_SIMULATED_NOT_HUMAN_READ` 不证明人看过。提交不含真实递送 worker，不能当作生产 outbox 投递保证。重复确认返回查询原消息的提示；同键异内容拒绝。不存在安全登录与跨设备防伪。

下一步：可信设备凭据和展示证明、权威用户/目标解析、完整 ACL/撤销、规范摘要与签名、期限和幂等策略、真实队列和收件 ACK、并发/故障/安全测试，以及统一工程实际合同测试；服务部署须另行授权。旧 PowerShell 限制和历史不合规测试记录保持在 A06-L0 README 中。
