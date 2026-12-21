# r22 客户端失败关闭、帧绑定与忙库时间下限修复候选

本包基于冻结r21新建，修复A08只读审查的P2/P3，并补上独立核查发现的忙库观测时间窗口。状态仍为CANDIDATE_INDEPENDENT_INTEGRATION_QA_PENDING；不修改r20/r21冻结包、旧演示库或专项回执。不宣称真实媒体、生产鉴权、完整PNG或原生浏览器验收。

P2：所有已认证SDK请求先核对捕获的主体世代/token/账户；当前请求收到401，或403明确SYSTEM_DEVICE_QUALIFICATION_REQUIRED时，清除token、账户、目录、预览、消息、留存状态、播放能力和私人配对视图，推进主体世代并通知订阅者。401不依赖JSON体是否有效。普通资源403不会注销账户。旧会话迟到响应不能使新会话失效；旧异步错误不覆盖新会话状态。未决请求日志保留在原owner/origin域，重新登录后仍阻止新正向提交，只能查询原回执；不自动重发或从历史恢复秘密/播放。

P3：video.open结果必须匹配捕获的pair_id及当前repository_epoch。SDK将有效handle与这对标识和主体世代绑定在内存；每帧核对账户、pair_id、repository_epoch、接口、合成种类和有界帧数据。视图独立复核打开结果及帧，选择、输入、账户、仓储或播放世代变化后丢弃迟到响应。错误绑定立即清空画面和配对选择，要求刷新和明确操作。历史回执不能注册播放能力。无服务端错资源返回的实测证据，错误ID/epoch来自明确标记的受控响应模型。

时间保护核查：r20/r21早已有SQL高水位与会话绑定，正常到期/事务失败后回拨重启均拒绝；没有把A08独立服务缺陷直接宣布为统一公共句柄漏洞。另实测SQL忙时BEGIN失败前未持久观测时间，回拨重启后的显式旧邀请码可接受。r22增加SQL之前fsync并原子发布的实例绑定时间下限，仅持久限制性元数据，不队列业务。详细对照、内部期限隔离与实际HTTP区别、可执行反例见R22-CLOCK-ANALYSIS.txt。

## 启动和有针对性的复验

Python3.14标准库与已有Node20+，无需安装，只绑定127.0.0.1。仅用全新r22自有路径。数据库schema/app ID升至2，旧r20/r21库只读拒绝，无迁移；不要把旧演示根目录传进来。保持标准输入打开，STOP/EOF关闭服务。

```text
python -B png_subset_process.py --db NEW_R22/FIC-core.sqlite --plan-root NEW_R22/FIC-plan-root --video-root NEW_R22/FIC-video-root --explicit-sqlite-candidate
python -B run_client_guard.py --out NEW_CLIENT_OUT
python -B portable_pairing_clock.py --out NEW_CLOCK_OUT
python -B test_client_guard_backend.py --out NEW_BACKEND_OUT
```

第一条JSON提供URL，访问/pairing-workbench。公开FIC口令仍为FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT（B/C换字母）。会话失效须重新登录并刷新，配对列表或选择不会自动恢复。SDK接口pairingVideoFrame仍接收handle/second，视图另传期望pair_id；handle必须由同一当前SDK会话成功打开，不能从持久存储或历史回执重建。

私有client_guard_process.py仅是测试进程stdin控制，不是HTTP管理路由。它控制合成时钟、测试归属撤销和提交故障；内部期限探针刻意使用存储绑定以排除HTTP会话保护，不能当成公共鉴权验收。所有测试只使用新自有FIC库，无真实照片、账户、设备或服务器操作。

新增客户端30项检查/116实际HTTP：真实会话到期、真实归属撤销、晚到旧401/资格403、同账户重登、普通资源403、未决屏障、错误打开/帧ID与epoch、选项/输入/切号/仓储变化及迟到结果，另含4项独立视图模型检查。时钟58项检查/34HTTP/8真实进程，覆盖正常到期、提交失败、SQL忙、回拨和真实重启。另5项受影响后端场景（F01/F02/W04/W07/W10），验证时间文件故障失败关闭、事务回滚、忙库不排队和原有异步视图销毁；没有重复A06/A08已完成专项或全模块大套件。最终固定ZIP提取复验计数和PID在交接及验证包中分别保存，不能相加为独立功能数。

## 精确输入和范围

R22-REVIEW-PIN.json固定A08只读审查原文；该审查本身没有HTTP测试。R22-RUNTIME-DIFF.patch列出相对r21的精确运行时代码变化；R22-SOURCE-DELTA.json列出全树变更与摘要。A06仍为r21已固定的r2 guard，1954ae40ab851b4b920744a65f6997dc620c9e9ee7f291c2369c5be06e36240f；没有并入待独立验收的r3。PNG仍明确拒绝透明/日期等附属语义，不是完整PNG解码器。当前资格、成员、逐上传者旧照和额外授权政策未改。

R21-BASE-README/R20-BASE-README及旧evidence只证明其历史范围。本候选仍需按新固定ZIP精确哈希独立集成QA；所有本地检查通过不代表专项独立通过，不替代硬件、摄像头或生产媒体验收。
