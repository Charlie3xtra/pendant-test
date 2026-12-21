# r5 预览回执归属与 A06 适配审阅

2026-11-14，本机合成/回环 HTTP/SQLite。修订 `ui-correlation-r5`。r4 ZIP、SHA256、日志、Library 收据和事件基线保留在本任务 `outputs/history/before-ui-correlation-r5`，没有覆盖专项原件。

## UI-CORRELATION-01 复现与修复

使用归档 r4 的完整前端与本地服务，在独立目录实际启动 HTTP 重放：P1 确认并展示 M1 后，创建未确认 P2。SQLite 仍只有 M1，但原页面三个回执均为“是”，且未标消息 ID。证据 `evidence/ui-correlation-before-r5.json`；这不是后台误发，也不是浏览器视觉证据。

本轮明确**当前回执面板跟随所选预览**。选择范围由挂件 actor 与消息 route 共同限定，再由 proposal_id、发送者和收件人精确关联对应消息。未确认或已取消预览没有 message_id，三个状态均为“否”。每条可见文字和 aria-label 均带当前预览/消息标识。

历史消息单列，显式显示 message_id、原 proposal_id、发送者、收件人和路径，仅供查看，不自动充当确认、收件或展示的操作目标。要操作旧消息，须在预览选择器中明确选其原预览。切换挂件/路径分别保留自身选择，接收者不能继承发送者的待确认预览。

该选择是本地呈现契约，不新增生产业务规则；重连强制刷新预览、20 秒提案期限仍是实验，业务 intent_id 是否更换未定。

## A06 0.2 审阅结果

已只读审阅并复制 integration-review.md 与 service.py，记录来源 SHA256。**未导入或覆盖 A06 0.2 的独立 Handler**，原 vendor/a06_localhttp/service.py 也保持 r4 原字节。

| 建议 | 本轮适配 | 验证 |
| --- | --- | --- |
| 重复预览字段一致 | 自有 StoreCompat 基于固定 0.1 Store，重复响应使用与首次相同字段和原期限；已提交提示查询，失效/取消旧键拒绝，过期不续期 | 首次与重复 payload 完全一致、旧键和到期回归 |
| 请求边界 | 在自有 `/api/event` 包装层拒绝重复/缺失 Content-Length、Transfer-Encoding、无效 UTF-8、重复 JSON 键、非 JSON 常量、异常嵌套及类型；大请求 413、超时 408、其他解析错误 400 | 实际 socket/HTTP 回归，所有错误为 JSON |
| SQLite 错误与并发 | 自有包装层将 OperationalError 映射 JSON 503，不输出 SQL 详情；保留既有事务和唯一约束 | 八次并发确认只生成一条消息；503 无 SQL 详情 |
| 确认回执丢失 | 用测试专用 Handler 丢弃一次真实 HTTP 确认响应，随后查询原 proposal | 查询原 message_id，重复确认只查，不生成新消息 |
| UI 错误状态 | 显示 HTTP 状态/错误码，不自动重发，不把失败请求显示成新消息 | 控件回归与 API 错误回归分开留证 |
| 0.2 持久事件序列 | 未移植其新表/序列迁移，包装层 sequence 仍是本机进程内观察编号 | 不声称持久全局事件序列或跨主机事务 |

新增取消仅作用于本地未提交提案，在既有 SQLite 事务中置 CANCELLED。已提交消息返回 ALREADY_SUBMITTED_QUERY_ONLY，不能回滚既有提交。相册 ACL、生产身份、可信实体输入和真实设备回执未因此获得实现。

请求 65536 字节、2 秒读取超时和 32 层深度均是本地实验防护值，不冻结产品正文或协议上限。

## 本轮结果与证据

- 完整 Python 115 项通过，含新增 9 项 r5 本地 HTTP/界面回归；原有测试继续执行。
- 新前端回归 14 个检查，涵盖新预览、取消、挂件/路径切换、显式选旧预览、RAM 重置和客户端重新加载。真实本地服务重启另有 5 个检查。见 `evidence/ui-correlation-after-r5.json`、`ui-correlation-restart-r5.json`。
- 前端与原 A08 controller 使用测试 DOM 替身，但调用实际本机 HTTP 和 SQLite；不等于浏览器视觉、真实键盘或屏幕阅读器验收。
- `evidence/r5-baseline-preservation.json` 核对 r4 的核心、唱片引擎和原 7 场景/134 事件字节一致。SQL 数据域和 RAM 数据域仍独立且明示。

没有 SSH、部署、读取凭据或更改现网。真实设备与生产鉴权继续未验收。A09/A10 现有接入保持，A07 仍是独立合同探针、A04 仍只对照；不将旧独立探针数加成完整产品闭环验收。
