# r21 A06 PNG 子集统一适配候选

本候选将固定 A06 r2 的 png_guard.py 接到统一服务的照片事务、当前资格、活动成员和逐照片授权路径。只复制和导入校验模块，没有复制或实例化 FixtureGateway；没有第二套 users/members/photo_acl。状态为 CANDIDATE_INDEPENDENT_INTEGRATION_QA_PENDING，尚不是统一集成验收或生产媒体解码保证。

## 两项专项限制如何处理

A06 独立 QA ZIP SHA256 a13149adba4f0941bc965c680dbdc0f9874b8a9c89273cd170582e03bf70c108，55成员／54清单，模块范围 PASS：专项重跑作者11项、另27项检查、76个网关连接全部关闭，0 HTTP。此计数属于专项独立执行，本候选没有重复这些脚本，也不拿它替代统一集成复验。

L01：FixtureGateway.read 不检查当前活动成员变化。这里完全不用该网关；继续使用统一 require_system_user、member、authorized_photo、visible、grant_active，以及既有成员 revision、joined_seq、逐上传者旧照扩权和非参与者单资源授权。PNG 模块只判断 bytes；不决定谁能读取。

L02：原校验器的 tIME 只查字段范围，tRNS 只查部分结构，不能保证日期/透明样本语义。本候选的新入口明确拒绝全部附属块（包括合法或非法 tIME、tRNS、gAMA 等），并拒绝颜色类型4和6。只接受非隔行、不透明、无附属块的灰度/RGB/索引子集。alpha_supported=false，date_or_ancillary_supported=false，full_png_decoder=false。不宣称支持完整 PNG、颜色管理、缩略图、恶意压力或生产安全解码。

## 启动与复验

Python3.14标准库与已有Node20+，无需安装，绑定127.0.0.1。所有路径使用全新自有目录，不指向r20、外来或生产库。

```text
python -B png_subset_process.py --db NEW_R21/FIC-core.sqlite --plan-root NEW_R21/FIC-plan-root --video-root NEW_R21/FIC-video-root --explicit-sqlite-candidate
python -B test_png_subset_http.py --out NEW_HTTP_OUT
python -B portable_png_subset.py --out NEW_PROCESS_OUT
```

首行JSON给出URL；/pairing-workbench包含候选范围说明和原有配对界面，PNG上传通过下述API，不宣称新增了PNG上传界面或原生浏览器验收。保持标准输入打开，STOP或EOF关闭服务。重启只接收同一r21 profile绑定库；只读预检拒绝没有png_subset_profile的r20或其他旧库。无旧库迁移、无权限模型替换。既有A08实际SQLite配对适配保留，仍标为专项独立QA待完成。

## 新API与事务

POST /api/png-subset/requests，JSON与当前统一凭据Bearer会话，精确字段如下。body中的request_id、activity_id使用实际创建的FIC引用，data_base64为当前合成PNG的规范Base64，content_sha256为该原件小写SHA256。

```json
{"scope":"SYNTHETIC_ONLY","protocol_version":"pendant-opaque-png-subset-candidate-http/0.1","request_id":"FIC-OWN-PNG-REQUEST","op":"photo.upload.png-subset.synthetic","fields":{"activity_id":"FIC-OWN-ACTIVITY","media_type":"image/png","content_sha256":"64_LOWER_HEX_SHA256","data_base64":"CANONICAL_BASE64","semantic_profile":"OPAQUE_NO_ANCILLARY_V1"}}
```

成功/拒绝响应保留统一album协议封套，另带png_subset_interface_version和语义限制。用/api/album/request?request_id=...查询本账户原回执；重复原请求仅返回历史，换body冲突409，不自动重发。客户端不能传owner/uploader/qualified或授予自身资格。

先检查当前统一资格、活动和成员，再在既有BEGIN IMMEDIATE事务内解码/校验、写album_photos和album_media_blobs、写原请求回执。照片/BLOB/回执失败整体回滚，无孤立成功行或正向队列。同活动、同上传者、同原件去重；不同上传者同字节仍是不同照片，不能互相代为扩权。数据库中只有一个额外png_subset_profile摘要表；所有成员、资格、照片和授权仍是原有权威表。

原件读取仍为GET /api/media/content?activity_id=...&photo_id=...，每次在统一门控下检查当前资格、成员/单资源额外授权及当前修订，读取BLOB后重新核对类型、长度、摘要、受限PNG和绑定元数据。响应private,no-store及nosniff；不提供公共URL、条件读取或Range。描述符只说明原件路径仍需实时复查，不是通行证。

旧照只能由各自上传者明确预览并确认photo.expansion.*；非参与者走独立photo.extra.*单资源预览确认，不授予活动成员或整个相册。新加入、退出、重新加入、上传者退出、资格消失、授权撤回都沿用既有拒绝逻辑。撤销在SQLite繁忙时仍通过既有限制日志立即阻断；503只表示SQL尚未确认，限制日志会跨重启协调。历史确认回执不能恢复读取。不推断退出后的照片处置，不宣称物理删除。

显式实验配置在PNG-SUBSET-PROFILE.json：原件32768字节、宽高各256、解压后262144字节、32块。不是产品默认。块仅允许IHDR/PLTE/连续IDAT/IEND；上游另拒绝隔行、APNG、无效CRC/顺序/索引/解压等。原先两张固定生成PNG仍走既有allowlist原件路由，不把其固定字节验收外推为一般透明PNG支持。

## 固定输入与证据范围

基线r20 SHA256 e784e4883d5a9f2c9a541e542ef179503ac05c8d77aa6b434120ec034fbe96ff；A06源ZIP 1eae8e4d8db1f68afee78935de465633397df57859e6ed927c937f94c9ecf9e1；实际guard SHA256 1954ae40ab851b4b920744a65f6997dc620c9e9ee7f291c2369c5be06e36240f。运行前核对guard和显式profile，不悄然启用更宽语义。新入口与三个实际OS进程的加载摘要单独保存。

自有集成测试16场景：12项新增PNG/实时权威场景＋S10/T13/W02/W10四项受影响确认、故障高水位、持久配对与异步DOM回归。受控最小DOM不等于原生浏览器。另55项实际进程检查覆盖原件与旧照授权跨强制终止重启保留、忙库撤销即时拒绝、持久限制日志跨再重启生效。最终固定ZIP提取复验的计数和PID见外部交接与验证包。本候选仍需精确哈希专项独立集成QA；所有PNG/账户/数据库均为本地生成的合成测试，未读取真实照片或操作服务器。

R20-BASE-README及旧evidence只证明各自历史范围；旧包、旧演示库和独立回执保持原字节与mtime。本候选不修改共享规范、不扩展一般好友政策或设备持有证明。
