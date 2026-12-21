# r15 合成 PNG 原字节 HTTP 独立应用候选

本候选实际实现两份固定合成PNG的上传、SQLite原字节保存、按账户/照片ACL读取、撤销拒绝和真实进程重启保持。基于冻结r13业务服务和已独立验收r14 Node发现器；不是生产版，不改旧包，不接入A08适配器。现有r13 UI保留为历史元数据界面，未添加媒体UI或浏览器验收。

两张16×16棋盘PNG分别98字节，由程序生成，无外部图片/真人/用户文件。media_fixtures.py硬编码SHA并在启动/读取时核对原件；上传的fixture标签本身无权限，必须是白名单确切原字节、正确SHA及规范base64。新增接口不读取客户端路径、不抓取URL、不接受任意媒体。传输JSON沿用64KiB上限，解码上限32KiB；当前实际仍只允许两份98字节原件。这是相对上一份“64KiB图片/110KiB JSON”准备合同的收窄工程选择。

依赖Python3.10+及已有Node20+，无pip/npm依赖、安装或系统PATH改动。所有监听固定127.0.0.1。只用新建自有FIC数据库；有身份表却无媒体表的旧DB在任何迁移前拒绝。固定账户/公开合成口令沿用identity_service.py，临时会话仅放内存，不写交接日志。

```text
python -B serve_media.py --db NEW_OWN_WORK/FIC-media.sqlite --port 0 --log-retention-days 17 --session-ttl-seconds 600
python -B portable_media_contract.py --out NEW_OWN_OUTPUT_OUTSIDE_PACKAGE
python -B test_media_http.py --out ANOTHER_NEW_OWN_OUTPUT_OUTSIDE_PACKAGE
```

仅在新的自有解包副本执行测试，勿改冻结ZIP/已交QA候选。两个驱动的--out必须是包外不存在的自有目录。HTTP测试DB仍保存在该副本所在工作区的work/r12-http/UUID目录（继承测试夹具），不使用真实DB。portable驱动仅在自己的--out创建FIC数据库，追踪实际两个OS进程、STOP/wait/端口关闭，成功为38检查/47HTTP。test_media_http为19媒体用例+20继承r13回归，共39测试/首次519HTTP；它不是全量306复跑。包内evidence为冻结前首次源运行证据；最终ZIP解包复跑回执在包外单独发布，不能把首次源哈希向量当作最终ZIP向量。

上传：POST /api/media/requests，Authorization: Bearer <RAM_SESSION>，Content-Type: application/json。JSON精确字段为scope=SYNTHETIC_ONLY、protocol_version=pendant-synthetic-png-http/0.1、request_id=新的FIC-...、op=photo.upload.synthetic、fields={activity_id,fixture_id,media_type:image/png,content_sha256,data_base64}。程序可从media-fixtures/原件生成base64；不允许actor/uploader/path/url/target额外字段。上传者取会话身份且须当前参与活动。照片行、每照片BLOB及原请求回执同事务；同请求同正文只返回历史回执，换字节冲突；同账户同活动同夹具的新请求复用已有照片，不替换字节。

读取：GET /api/media/content?activity_id=...&photo_id=...，每次校验当前会话、当前照片权限及BLOB完整性，成功才返回image/png原字节，Content-Length=98，Cache-Control=private, no-store，nosniff。无会话401；已认证但未知/无权/非PNG/损坏均同一404 MEDIA_NOT_AVAILABLE，不返回图片/哈希。严格拒绝额外或重复查询字段；Range及条件GET头400（不是304），HEAD/PUT/DELETE405，无图片字节。此处是相对准备合同将带条件GET统一405的明确协议细化。

元数据单照片读取和原字节读取共用authorized_photo；当前成员按加入时序/老照片明确扩展，非参与者使用单资源明确授权。PNG的额外授权预览明确列出NONPARTICIPANT_SINGLE_SYNTHETIC_PNG_ORIGINAL_AND_METADATA_READ及真实SHA/字节数；旧DESCRIPTOR_READ不能开图片。成员老照片预览也明示原字节范围。原上传者、目标状态/修订、照片ACL及不可替换资源指纹共同绑定；两类确认不可互换，授权不创建参与关系或开放列表/其他照片。

撤销和读取共用现有RLock限制门；读取校验与小体积完整响应写入在同一门内，限制截止前已获准的读取可能先完成，截止之后的新读取拒绝。受控屏障用例验证这个顺序。已收到的字节无法远程收回；no-store不抹除已有副本。SQLite忙锁时仍沿用RAM优先+fsync限制日志关闭访问，重启恢复限制。重启后旧会话失效，需重新登录；持续有效的另一张PNG授权及原BLOB保持。历史确认/撤销回执不重新授予或覆盖新修订。

未做：任意用户媒体、相机/手机/硬件、视频/音频、JPEG/HEIC、原图之外的缩略图/转码/压缩、EXIF解析或清除、编辑/替换/删除/保留期产品决策、流式或分段读取、签名公开URL、CDN、浏览器展示、生产身份/存储、Linux实际执行。这里的“原图”仅指客户端上传的两张固定合成PNG原字节，绝不是生产照片原图方案。SQLite BLOB不是对象存储扩展性验证。A08专项审批/执行不由本候选代办。

MEDIA-INTERFACE.json给出协议边界。R13-BASE-README、R13-REVIEW及旧evidence是历史继承材料，不能当作本媒体候选的新验收。独立QA必须对照本候选ZIP SHA、当前新模块和最终独立回执。
