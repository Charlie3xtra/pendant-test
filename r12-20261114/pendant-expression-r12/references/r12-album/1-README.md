# A07 活动相册 ACL 纯合成模型与测试（L1 独立实验沙箱）

> **边界与数据声明**：
> - 本目录为 **A07 专项独立纯合成模型与测试**，仅使用虚构用户与虚构照片元数据，**不连接任何真实服务器、不读取真实用户/照片/定位数据、不修改跨专项共享契约、不实现 BLE 动画或统一工程**。
> - 退出相册后历史照片处理规则**尚未由总控/用户最终拍板**，本模型通过显式实验策略参数 `ExitPhotoPolicy` 进行双分支对照实验，不将未决策略硬编码为已定规则，也不等用户选择或提前冻结。
> - 媒体签名 URL TTL（示例参数）仅为纯内存模拟值，不代表已批准的生产 TTL。

## 已覆盖的规则边界（14 组纯合成单元测试）

1. **候选与待确认阶段零相册 ACL**：`ActivityCandidate` 与 `PendingConfirm` 成员均无权读取照片列表、单张照片或签发媒体访问令牌；`PendingConfirm` 仅可获取最小邀请摘要（无照片数、无完整成员名单、无地点详情）。
2. **不要求参与者两两好友 & 非参与者拒绝**：非互为好友的参与者各自确认 `Joined` 后，即可在活动上下文内共享照片，且**不要求本人人脸出镜**；非参与者（即使与某成员互为好友）一律拒绝，且探测未知照片不泄漏资产是否存在。
3. **新成员看旧照片选择 A（原上传者确认制）与扩展撤回**：成员加入前共享的旧照片默认不可见；仅原上传者本人可确认扩大可见范围，他人无权越权扩展/撤回，原上传者可撤回、再授权，底层照片撤回后即时失效且不可再扩展。
4. **加入 / 退出 / 重邀 / 重新加入边界**：退出后立即丧失权限；重邀回 `PendingConfirm` 仅得最小摘要；重新加入后更新 `JoinedAtTick`，退出前旧授权清空，重新加入前（含离开期间）共享照片需重新经原上传者确认；非法状态转移（如已退出者邀请、非 `PendingConfirm` 响应、重复退出）明确拒绝。
5. **重复事件幂等**：重复 `SharePhoto`（同 `idempotencyKey` 或同活动同资产重复共享）、`ConfirmActivity`、`RespondToInvite`、`SetOldPhotoExpansionGrant`、`RecallOrUnlinkPhoto`、`ExitOrRemoveMember` 均保持幂等，不产生重复链接。
6. **错误活动 ID、未知照片与时间 / TTL 边界**：未知 `activityId` 与未知 `assetId` 分场景安全拒绝；`SharedAtTick == JoinedAtTick - 1 / 0 / +1` 边界校验；负 TTL 拒绝、0 TTL 仅在 `IssuedAtTick` 有效、正 TTL 在 `[IssuedAtTick, ExpiresAtTick]` 闭区间有效与超时失效。
7. **退出相册照片规则双分支实验（未决）**：
   - `ExperimentalKeepWithUploaderRecall`：成员退出后历史共享照暂留（本人仍可主动撤回，重加后可见自己仍共享的资产）。
   - `ExperimentalAutoUnlinkOnExit`：成员退出后系统自动将其历史共享照从活动 `Unlink`（重加后仍保持未关联，除非重新共享）。

## 合规构建与运行（严格遵守系统执行策略，禁止 ExecutionPolicy Bypass）

方式一（直接调用正式允许的 Windows `csc.exe` 与编译二进制）：

```cmd
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:exe /out:bin\a07-acl-tests.exe src\AclModels.cs src\ActivityAlbumAclEngine.cs tests\AclTestSuite.cs
bin\a07-acl-tests.exe
```

方式二（运行批处理脚本）：

```cmd
run_tests.cmd
```
