# 验收与校验清单

本清单限定为逻辑模拟；执行结果以同包本轮日志为准。

| 要求 | 检查入口 | 证据 |
| --- | --- | --- |
| 本机 Windows 与独立目录 | 本机 shell 环境读取 | `evidence/environment.json` |
| 先统一接口并贯通 | `UnifiedSim.dispatch` | `contract.json`、`test_entire_offline_box_to_online_recipient` |
| 离线开箱、未绑定公开功能、配对确认 | `main-online` | 完整事件与状态，身份/按键错误测试 |
| 唱片虚拟 NFC 播放/立即停止 | `main-online`、`bluetooth-priority` | 新接口测试 + 原引擎 40 项重跑 |
| 双方授权相遇、陈旧撤权风险/本地关闭 | `revocation-sync` | 快照同步与离线长期测试 |
| 自动参加先说明确认/可关闭/同轮退出 | `activity-exit` | 本轮退出标记与新轮关闭断言 |
| 消息完整预览/实体事件确认 | `main-online`、`cloud-unknown` | 挑战、设备、摘要、修订、到期、撤权反例 |
| 云离线不排队、不自动补发 | `offline-nearby` | 空队列、重连零补发测试 |
| BX40 断网重连旧预览失效（明确实验） | `preview-reconnect`、6 项 `test_bx40_*` | `evidence/bx40/before.json` 与 `after.json`、原 17 事件夹具及复制运行器复测；不冻结生产 intent_id |
| A06/A08 最小整合候选不改变基线 | `run.cmd integration`、8 项候选测试 | `evidence/integration-candidate.json`；7 场景 134 完整事件输出相同；A06 只旁路、A08 只 CSS |
| r4 可操作输入至真实本机 HTTP/SQLite | `run.cmd serve`、10 项 HTTP 测试与前端控制器 HTTP 测试 | `evidence/ui-http-controller.json`；原 A08 controller 接入 HTTP，SQLite 分层回执与重启保存 |
| r4 旁路故障隔离 | 3 项 observer 回归 | `evidence/r4-independent-probes.json`，归档 r3 反例与修复对照，成功业务不回滚/重做 |
| r4 A09/A10 接入 | 固定虚构 UID 到原 tag 解析、A10 状态 SVG | `evidence/provision-import.json`，11 个描述符，factory_ready=false，不是真实播放/出厂验收 |
| r4 A07/A04 边界 | A07 独立 14 合同探针；A04 3 对照 | ACL 未集成，2.52A/2.94A 模型峰值超 2A，真机未测 |
| r5 预览与历史回执归属 | 新预览、取消、切换挂件/路径、客户端重载、真实本地服务重启 | `ui-correlation-before-r5.json`、`ui-correlation-after-r5.json`、`ui-correlation-restart-r5.json` |
| r5 A06 0.2 包装层适配 | 9 项 r5 HTTP/界面回归 | `R5-REVIEW.md`；独立 A06 Handler 未修改，重复预览/解析/并发/丢回执/存储错误分别测 |
| 附近独立路径、链路回执不等收件 | `offline-nearby` | 本地路径云提交为零、断链未知测试 |
| 服务器保存/设备接收/设备展示分层 | `main-online`、`cloud-unknown` | 独立事件、重复回执/展示去重 |
| 语音处理与可选诊断留存分开 | `test_voice_processing_independent_from_diagnostic_retention` | 未选留存拒绝、14/30 元数据实验 |
| 来源不修改、可验证 ZIP | `run.cmd verify` | `source-manifest.json`、SHA256SUMS、相邻 package-verification |

浏览器视觉与实际浏览器操作见 `evidence/ui-validation.json`。硬件、无线、实际密码学、真实网络、媒体播放、删除服务、生产发布均未执行。没有采购、部署或改变安全策略。ZIP 包外附完整运行记录、解压复跑与备份收据时，以相邻 outputs 文件为准。

| r6 SQLite 忙与失败关闭 | 15 项新增回归，BEGIN/写后/COMMIT 失败、原 ID 去重及 UI 错误刷新 | R6-REVIEW.md；待独立 QA 复核 |
| r6 进程崩溃恢复 | 离线/朋友关闭/撤权/取消四类实际强制结束与持锁重启 | evidence/r6-crash-recovery.json |

| r7 UI 状态不确定 | 3 项真实 HTTP/SQLite + 1 项 71 断言纯替身 | R7-REVIEW.md；独立 QA 待复核，浏览器未验收 |
