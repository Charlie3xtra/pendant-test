# 状态不确定时的 UI 失败关闭候选 r7

r7 仅在独立目录修改界面安全状态与测试/打包入口，待独立 QA 复核。冻结 r6 主包、合同包和原 347 份输出均保留原字节及修改时间，不静默重打包。DSH 的 r6 服务器合同测试继续使用原冻结包。

## 先复现再修复

A08-HTTP-01 的原样 Node VM/内存 fetch 替身实际复跑，15 项原断言通过，同时观察到写请求 503、后续读状态失败时 `message-confirm.disabled=false`。证据为 `evidence/a08-stub-before-r7.json`。它只证明 UI 仍可操作，不证明后端接受提交。

另在自有随机 127.0.0.1 端口、FIC SQLite/sidecar 上复现：用实际 SQLite 写锁使离线镜像返回 503，测试 Handler 再使 GET 状态返回 503。旧 UI 处理器随后仍发出原提案确认 HTTP 请求，但真实 r6 后端未提交，实际消息/回执均为 0。证据为 `evidence/ui-uncertain-before-offline-r7.json`。后端门禁仍然有效，不将 UI 反例误报为 r6 本机 P1 重新开放。

## 界面行为

初次状态尚未读取、任何 POST 开始、读状态失败或返回不完整状态时，界面进入不确定状态。云预览、确认、取消、设备保存与展示按钮禁用；处理器也在发送前独立检查，直接调用处理器或修改 disabled 均不能绕过。切换 actor、route、proposal 不清除全局不确定状态。

显式读取状态和按当前提案原 ID 查询仍可用。POST 成功响应本身不能清除此状态；仅成功取得范围、接口版本、安全布尔值、挂件在线状态和消息列表完整的新 GET 快照后，重新计算操作资格。安全待对账或日志故障继续阻断，发送挂件离线禁止新云写，接收回执依目标接收挂件在线判断。已提交、已取消或已失效的预览不能再次确认；恢复不会自动预览、确认或重发。Nearby BLE 路径与后端权限语义没有改写。

UI 检查仅用于避免凭陈旧页面发请求，不是鉴权或原子提交证明。权威业务校验仍由未修改的 r6 Gateway/Store 执行。后端、核心和唱片引擎与冻结 r6 逐字节一致。

## 实际测试与边界

新增 4 项定向回归：3 项真实本机 HTTP/SQLite 集成，1 项纯 Node VM/fetch 替身矩阵。后者含 71 条 UI 断言，涵盖初始 GET 未完成、503/500、网络异常、JSON 异常、200 不完整状态、成功写入后读失败、篡改 disabled 和切换上下文；不启动 socket，也不证明后端接受或拒绝提交。

3 项集成使用最小 DOM 替身和真实 HTTP：离线写锁导致 503 后 GET 503；真实提交后测试 Handler 将响应改为 503；真实提交返回 200 后 GET 503。后两项保留实际已提交原消息，证明结果不确定不能解释为未生效。恢复只读取/查询原 ID，实际消息恰好 1 条、设备回执 0 条，不自动补发。前一项在恢复、明确重连、新预览和新确认后才产生 1 条消息。

故障注入和 `/__fixture/recover` 只存在于 `test_r7_ui.py` 的测试 Handler，不加入生产 `local_interactive.py`。直接 SQLite 操作只用来制造自有写锁；后端计数用独立读取核对。业务请求全部经真实 HTTP，未绕过网关直接调用 Store 来代替业务断言。源码及响应记录见各 `ui-uncertain-after-*-r7.json`。

完整回归入口为 r7 目录下 `run.cmd all` 或 `python -B run.py all`；本轮准确计数、结果和解压复跑以新日志为准，不以继承的 r6 130 项报告代替。r6 原包内的历史报告、PENDING 文本及其后独立 QA v6 局部关闭回执不被追溯改写。

首轮源码目录 134 项通过；首轮解压复跑中，既有 Origin 拒绝用例遇到一次 WinError 10053 连接中止，原日志保留于 `evidence/r7-first-extracted-tests.txt`，未将其计作通过。随后同一未修改用例定向复核 5 次通过，见 `evidence/r7-origin-transport-recheck.txt`；中止的根因未确认，没有修改后端或放宽断言来掩盖。最终全量和解压复跑结果另行记录。

真实浏览器 DOM、视觉、键盘和读屏均未验收。没有绕过先前浏览器拒绝，没有 SSH、服务器/现网访问、凭据或真实设备。跨端执行仍 NOT_EXECUTED，生产未验收。

## 版本与备份

候选仅位于 `outputs/pendant-unified-sim-r7`，ZIP 为 `pendant-unified-sim-r7.zip`，独立日志/校验结果使用 r7 文件名。默认数据库为 `work/local-http/FIC-r7-interactive.sqlite`；要运行可交互入口请使用独立端口，例如 `python -B run.py serve --port 8766`，不要替换原 8765 服务。来源副本按哈希固定，A08 专项原件未修改。

冻结 r6 主 ZIP SHA256：`7bf772793af31fd59c0ab73a8493a9f65ca75d2fa86106b620653913f1dfe0f9`。

冻结 r6 合同 ZIP SHA256：`2dcd5b97e0ed2b5c4760dbb0f01adc3979057befed467d6ae451f641454d054f`。

原输出保留核对见 `evidence/r7-r6-preservation.json`；r7 与 r6 运行时差异及当前哈希见 `evidence/r7-version.json`。
