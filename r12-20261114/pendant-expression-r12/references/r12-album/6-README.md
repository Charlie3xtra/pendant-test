# A08 活动相册可注入传输：独立 r11 候选

2026-11-14；仅虚构数据。本目录使用可注入 `identity` 与 `album` 传输，默认页面注入内存 `fixture-proxy.js` 和 A08 原内存相册 fixture；没有调用真实服务器、账户、数据库或设备。打开 `index.html` 可操作合成甲/乙会话；显示的数据及模拟令牌均不持久化，刷新即清空。选择身份不是真实身份认证。

## 只读 r11 来源与字段映射

参考统一 `pendant-expression-r11/account_device_service.py`、`identity_service.py`、`identity-client.js` 与 `test_identity_http.py`，未复制/执行服务源码、修改统一工程或 A06。只读时文件 SHA-256 分别为：

```text
account_device_service.py 332a9ed208dbb188b3899b2d9daae7e12dcba67c37fea9ce88f85e01507c2645
identity_service.py       38f67efde7d9240e4ff35197c19f482af1654b572be4ad48c5378c55eaad20a3
identity-client.js        4d6497c00d0fe5e083fcf5fa35c970c8fa704b6474b3d5dbb5cbb5e4cffba7b9
```

|r11 已有局部接口|本候选处理|边界|
|---|---|---|
|`POST /api/identity/login`，`scope/account_id/password`；返回 `token/account_id/expires_at/scope`|本包不实现登录表单或发送口令；`begin(token, expectedAccount)` 接受调用者给的合成 token 后读取本人状态|r11 是本机 fixture 凭据，不是生产身份；不在 URL、日志或持久存储保存 token|
|`GET /api/identity/me`，`Authorization: Bearer …`；返回 `scope/interface_version/account_id/expires_at/devices[]/boundaries`|`httpIdentity` 显式注入 fetch 后发相对路径；核对 scope、接口值、账号及设备列表；UI 仅保留内存会话|当前演示注入的是内存函数，不是 HTTP 服务器；设备列表不是活动 ACL|
|`POST /api/identity/logout`，body `{scope:'SYNTHETIC_ONLY'}`|立即清除本地会话及可见内容，再请求退出；失败只显示服务端结果待确认，不重试|本地清除不等于已经完成服务端撤销；r11 的服务端行为需要独立联测|
|`POST /api/identity/device-access`，body `scope/device_id/active/expected_revision`|明确模拟关闭当前设备操作权，先清空内容并进入未知状态，成功后重读 `me`|设备控制关闭不代表退出活动或删除照片；本候选保守隐藏内容，活动权限仍须服务端独立判定|
|401 `AUTHENTICATION_REQUIRED` / `SESSION_INVALID_OR_EXPIRED`|当前会话清除 token 和受保护页面；旧会话的迟到 401 不能注销新会话|错误不暴露他人数据；会话过期、服务重启和凭据轮换仍需真实服务测试|
|403 如 `DEVICE_ACCESS_DENIED` / `DEVICE_CONTROL_REVOKED` / `OPERATION_NOT_AUTHORIZED`|活动读取侧使用通用拒绝，清空内容，失效在途结果|不把设备 403 等同于已知的活动成员撤权；真实活动接口及错误码尚待 A06/A07 定义|
|r11 `boundaries.activity_album='NOT_IMPLEMENTED'`|`unavailableAlbum()` 返回**本地占位** `501 REAL_ALBUM_NOT_IMPLEMENTED`，不发网络请求|这不是实际 r11 的 HTTP 状态；未实现相册 API 不能伪造成功|

原相册 `activity.list/detail/create/photo.list/photo.approve_old` 只是 A08 内存候选，仍未与 r11 账号会话或 A07 ACL 服务对接。候选请求的 `actor` 由适配器固定为当前已模拟会话，不能用传入字段覆盖；内存 fixture 可被本机代码伪造，不能作为真实服务端身份/授权。

## 竞态与失败策略

会话开始、退出、账号切换和设备操作权变更增加 generation，读取请求另有序号；旧读取和写入回执不能覆盖当前会话。401 清除会话；403 清除受保护内容并使在途旧结果失效。设备状态未知或无可用模拟设备控制权时，页面保守隐藏活动内容，不由此推断成员资格。

写请求进入内存未知屏障后才发出；发生 503、网络异常、会话失效或账号切换时，不自动重发或生成新键，当前账号可查看原合成请求 ID；新写暂时阻止。**屏障与 ID 仅在页面内存：刷新/进程重启后丢失**。当前没有活动 API 的原请求查询/对账，因此不能把本实现接到真实写接口；正式方案须先由 A06/A07 定义可靠跨重启恢复与原 ID 查询。退出不会取消已在途服务请求，也不会声称已经删除照片。无照片/活动退出真实接口，退出成员后的照片处理仍未定。

`httpIdentity(fetcher)` 的 fetch 由调用方显式注入，路径固定为相对 `/api/identity/...`，本目录默认只注入 `FixtureProxy.create()`。如将来另获批准连接隔离 localhost，需确认独占来源、CORS/CSRF、服务身份和可信会话，禁止把用户真实 token 用于 fixture 或日志；要先确认服务允许与契约对齐。本次未启动或连接任何端点。

## 执行证据与范围

`tests.mjs` 在 `mcp__node_repl__js` 实际运行 **22 项 PASS**，原始结果和源码哈希见 `test-results.json`。故障代理使用内存函数、不打开 socket，覆盖无授权、模拟 401/403/503、原请求未知不重发、退出/换账号的旧响应、撤销竞争、token 不出现在 UI 快照等。测试用的 `FIC-TOKEN-*` 是公开虚构常量，不是实际 r11 token 或凭据。

真实 r11 HTTP、服务端校验/撤销、跨进程持久化、活动真实 ACL、DOM、真实浏览器、键盘与设备均 **NOT_EXECUTED**。之前的浏览器策略阻碍未绕过；不能把内存代理结果称为服务器验证。后续由统一负责人引入与 A06/A07 协商的新接口并单独执行端到端与安全测试。
