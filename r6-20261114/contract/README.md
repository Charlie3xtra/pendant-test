# 统一网关 r6 隔离复测合同

供指定服务器负责人通过指定 DSH，在获授权的隔离环境中复测统一工程 `/api/event`。不连接任何已有服务，不包含 SSH、凭据、部署脚本或真实数据。A06 独立 `/event` 的 9/9 或 10/10 结果不能替代这里的统一入口复测；A06 风险观察用例的通过表示旧缺陷成功复现，也不能算失败关闭通过。

先解压统一工程 ZIP，再将此合同包解压到另一个可写目录。用 Python 3.10+ 标准库执行：

```text
python -B probe.py --target /absolute/path/to/pendant-unified-sim --out /absolute/path/to/new-r6-evidence
```

`--target` 必须是解压的统一工程源码目录；`--out` 必须是未存在且不在目标源码内的新证据目录。Windows 可使用已有 Python 的完整路径。脚本自行建立随机 127.0.0.1 端口和 `qa/work/v5` 下的虚构 SQLite，结束后停止自有进程。它不接受远程 URL，也不会修改待测源码；固定 provision fixture 避免依赖 Node。保留输出 JSON、日志以及自有 scratch 中数据库与 `.safety.json`，交还独立 QA 核对。

20 项合同用例包括独立 QA v5 原样复制的 H01–H09、E01–E06，以及 COMMIT 忙回滚、四类限制写入失败后的实际进程强制结束和重启。每项都记录请求、响应、进程生命周期和目标源码前后哈希。READ/COMMIT 竞争使用实际默认 DELETE journal mode；若环境使用其他模式，报告失败并由负责人选择匹配场景，脚本不会改为特定模式。

必须同时满足：离线 RAM 不回滚成在线；SQLite 忙时明确 503 和待对账状态；释放锁及重连后旧预览仍不能提交；撤权和取消跨重启保持；已提交消息只按原 ID 查询且不重复；失败事务不被后续无关事件提交；没有虚假接收/展示回执。新消息只允许在恢复后主动新预览并确认。

统一请求为 `{domain,event}`，`event` 含 `SYNTHETIC_ONLY`、`pendant-sim/0.1`、虚构 actor。网络/朋友/撤权用 `unified_simulation`；云预览/确认/取消/查询/回执用 `local_sqlite`。确认的 `input=physical_button` 只是公开 fixture，不能作生产鉴权或真机按键证明。安全日志与 SQLite 必须成对保留；一个网关进程独占一组文件。

本包通过仅表示该执行环境下统一入口的本机合成合同通过，不表示跨端互操作、生产鉴权、实体设备、真实网络或上线验收。跨端实际调用仍待指定负责人单独授权执行，当前验收状态保持待独立 QA 复核。
