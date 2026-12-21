# r18 可运行软件：合成语音草稿、联系人文本、诊断留存计划

本候选在已独立验收的冻结r17上新增A03/A05适配；不修改r17或专项作者目录。r17 ZIP SHA256 be28e15f10c68fee111c99d405406345949e89e1009b1c45aa7b1de9c47ab4a7；其独立QA正式16/16场景、551次实际HTTP，原封stage-02 QA ZIP SHA256 982870e1a2c295bcc245aa92490c842c0402b851163368c334336d38d111fd7f。该结论不扩展到本r18；r18仍需独立QA。

实际行为：A03固定fake ASR/LLM/TTS产生UNTRUSTED_CANDIDATE，文字进入编辑框并清空收件人；用户仍须手选自己的联系人、核对完整预览、明确确认。模型别名/actor/recipient字段不产生授权或发送。r17文本的原子去重、主体/会话/全文/到期绑定及当前收件箱门继续使用原路径。

A05通过已认证合格账户接入自己的诊断留存计划。告知、明确勾选范围、明确确认、显式14/30天、当前consent_epoch后才能登记；没有天数默认值。服务端生成虚构opaque对象引用，不创建/上传/读取音频，不解引用媒体对象，不执行生产删除。到期和撤销后拒绝访问判定；计划worker只写清单状态。17天身份审计是另一个显式实验配置，不是录音留存默认值。

入口需要Python3.10+标准库和已有Node20+，不安装依赖，仅127.0.0.1。必须全新自有DB和全新自有plan-root；拒绝接管r17库/已有独立A05库，也绑定主库与留存root的instance及配置指纹。既有完整r18可用相同参数重启。

```text
python -B serve_software.py --db NEW_OWN_R18/FIC-software.sqlite --software-root NEW_OWN_R18/FIC-plan-root --contact-profile CONTACTS-FIC-PROFILE.json --software-profile SOFTWARE-LAB-PROFILE.json --port 0 --max-text-codepoints 256 --preview-ttl-seconds 120 --log-retention-days 17 --session-ttl-seconds 600
```

首行JSON给/workbench URL。公开合成口令FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT，B/C换字母。先分别登录A/B点击准备，再回A点击生成FIC语音意图草稿；手选B、全文预览、明确提交，B登录读收件箱。留存区域先读取自己的计划，勾选需要的范围和确认，再明确选择14或30天登记。切换账户立即清除旧状态与范围；原生浏览器未自动验收，已有最小DOM＋真实HTTP证据。

SOFTWARE-LAB-PROFILE显式选择plan模式、每次fake流程2秒总预算/0.05秒阶段等待/一次尝试/3次调用、worker1000/30000ms、SQL忙等250ms；CONTACTS-FIC-PROFILE明确逐案例联系人许可，缺失拒绝。全是本地可复核实验值，不擅定生产默认、一般好友方向或非好友相册政策。

新API版本pendant-software-lab-http/0.1。POST /api/software/commands只接受固定voice候选、合成consent、plan登记、revoke及自己的访问判定。GET /api/software/state只返回当前账户元数据；GET /api/software/request只查原请求。所有HTTP均先经现有凭据session与当前服务端设备归属资格；不接受客户端owner/roles/eligible/provider凭据。C仅有合成owner事实；voice仍限定已有A/B运行，C不被伪造为第三固件设备。

A05业务和software_requests回执在同一留存SQLite事务提交。JournaledRetention仅对固定版本的私有_tx钩子做嵌套SAVEPOINT适配，vendor字节未改；保留到期拒绝及外层回执失败后的highwater，避免回拨恢复。它与联系人消息库是两个独立事务域，不宣称跨两个数据库的分布式原子提交。撤销先fsync独占root限制日志，忙库/重启仍关闭访问；原请求GET可收敛已经持久的撤销，不重放正向登记或授权。所有未知响应只保留主体/原请求/摘要日志、查询原请求，不自动重发。历史回执不恢复预览或当前权限。

A03原包aee74a4f0b18731e78088dd841e613bf00c667ba32fbfb63f511210c5922ec84；A05原包6be87a789bdbfd4b5501453e0874195213f0b8415153655758dc2ff48e380b12。实际HTTP接入使用A03 VoiceRuntime和窄candidate_from_runtime；没有直接使用旧预览DTO冒充正式wire。选人/编辑代数/client_context_id/完整预览和确认由r17客户端真实接口承担。原始vendor哈希见INTEGRATION-INPUTS.json。

复验：
```text
python -B test_software_http.py --out NEW_OWN_TEST_OUT --group all
python -B portable_software_contract.py --out ANOTHER_NEW_OWN_OUT
```

输出必须在包外且不存在。source最终30/30（14新增适配场景＋16原联系人场景，在新SoftwareGateway执行）、734次实际HTTP。便携source 36检查、86HTTP、3个实际OS进程，包括从新库的界面准备、语音到文本确认、14/30计划、持锁撤销、重启及原请求恢复。正式ZIP解压复跑另在包外发布，不把source结果冒充最终ZIP结果。

首次测试记录和源码片段保留在evidence/r18-pre-freeze-history；含测试记录器继承错误、SQL等待过长、输出解码、客户端错误码断言不合上游，以及实际外层回执失败highwater反例与修复。没有改写旧冻结预期。A03既有11 fake合同和A05 46通过/1跳过另在独立副本复验；不累计成新HTTP场景。

历史相册规则只读核对另交文件；未修改相册/退出/非好友政策。未接入A06新通用媒体或A08视频；A08 DOM/模型和SQLite审批边界不被称为持久化完成。无真实语音、硬件确认、真人已读、Linux、生产身份、生产删除或完整产品验收。没有SSH、服务器操作、权限更改或外部发信。R17-BASE-README及既有evidence/references只作历史资料。
