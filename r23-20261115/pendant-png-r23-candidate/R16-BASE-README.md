# r16 合格设备用户与 PNG 存储类型拒绝修复：独立应用候选

本候选基于冻结r15 SHA889fd39395c7bcdbbbe5e59fd8ca9236fdaa5d35686c69b57c8eb422d3be617a，在新目录/新FIC库同时修两项：系统设备资格总门，以及合法内容查询遇到SQLite TEXT型original_png时仍返回既定404 MEDIA_NOT_AVAILABLE。冻结r15及独立QA的233通过/1失败、原失败JSON都保留。没有把原期望改成400，也没有通过加新CHECK让原TEXT故障不能复现。

资格：服务端预置FIC-U-A/B/C分别归属FIC-D-A/B/C，A/B/C都是合格设备用户。C非活动参与者不再表示无设备。判断使用identity_accounts与identity_device_access的当前owner事实，不把active设备控制开关当作设备归属。登录在发session前检查；每次私有session认证、活动/照片命令及读取还检查；邀请目标、成员目标、非参与者额外授权目标及有效授权的issuer/target都经资格验证。客户端eligible/device字段不能制造资格。设备每台单主人；未增加账户永久最多一台的反向唯一约束。

FIC-VISITOR-NO-DEVICE是专门负例：有孤立的公开测试凭据记录，但不是系统用户、没有设备、不能登录取得session，正确负例口令返回403 SYSTEM_DEVICE_QUALIFICATION_REQUIRED，错误口令401。该负记录只为测试旧孤立凭据不能绕过资格，不是访客注册功能/合法访客账户。邀请和额外照片预览均不能使其成为合格用户，不会写pending成员或正向授权。负例口令常量见identity_service.NEGATIVE_CREDENTIALS，只存盐/验证摘要，日志/回执不保存口令或新Bearer。

C设备active=0且固件/消息/设备控制不在本夹具运行范围；/me明确资格与归属事实，但控制C的请求403 DEVICE_RUNTIME_NOT_IMPLEMENTED_IN_THIS_FIXTURE。这不是物理设备证明或第三设备运行验收。A/B原有控制流程保留；关闭控制不改owner事实，因此不自动变成无设备。没有实现换绑、回收、停用、管理员删除资格等产品生命周期。测试中移除C归属只发生在独立自有合成DB故障注入，验证当前资格检查，不是新增解绑API。

原始PNG：仍只接受两个16×16、各98字节固定程序生成原件；没有真实用户媒体、缩略图、转码、EXIF解析/清除、JPEG/HEIC、相机/音视频或生产存储。对合格用户，无权/未知/缺失/完整性坏/原图存储类型不是bytes都同404 MEDIA_NOT_AVAILABLE且无图片字节。实际TEXT故障是对真实上传后的自有库进行受控修改，SQLite仍可保存98字符TEXT；读取先验证存储类型，不进行bytes(str)强制转换。恢复原BLOB后仍可读取原字节。上传入口没有接受该坏类型。

三个门分开：系统设备资格、活动/照片当前权限、好友互动/消息链。资格不自动授予活动或照片权；C在未授权时拒绝，明确单资源授权后只读该图，无列表/成员关系；后来成员旧照仍需原上传者确认。当前活动邀请/额外授权仍是已声明的本地工程候选，不能单凭助手提议宣称有设备但非好友的一般共同相册政策已定案；好友链适用/参与资格细则继续由完整规范核对。本版未创建C好友关系或全用户互通。

只用全新自有FIC DB，不迁移r15/r13或演示库。已有身份表却无system_eligibility_profile的旧库在写入前拒绝。正确r16库重启只读校验profile，再走既有只读初始化，不能INSERT OR IGNORE抢写锁；首轮源测试曾在此发现1个回归，失败回执/旧media_store保留，修复后定向与完整复测另存。另一次定向启动器因portable Python _pth不自动包含cwd而导入失败，没有运行SUT；原日志保留，随后用显式源路径runner，不改系统PATH/权限。

依赖Python3.10+标准库、已有Node20+（r14已验发现器），无安装。仅127.0.0.1随机端口。入口和r15相同名称，必须从本包运行：
python -B serve_media.py --db NEW_OWN_R16_WORK/FIC-media.sqlite --port 0 --log-retention-days 17 --session-ttl-seconds 600
python -B media_process_fixture.py NEW_OWN_R16_WORK/FIC-media.sqlite
子进程首行JSON给pid/url；stdin STOP换行/EOF关闭，wait并核对自有端口。
python -B portable_media_contract.py --out NEW_OWN_OUTPUT_OUTSIDE_PACKAGE
python -B test_qualified_media_http.py --out ANOTHER_NEW_OWN_OUTPUT_OUTSIDE_PACKAGE

--out必须不存在且在包外；测试只在新自有解包副本运行。当前51 HTTP测试=12本版资格/类型检查+19媒体回归+19旧相册回归+1按已明确资格要求调整的C用例，不把旧“C无设备”预期改写到冻结包。附加身份HTTP回归另记。便携合同43项，53HTTP、2个实际OS进程，确认C设备事实/撤销/有效授权及原BLOB重启保持、访客不能登录或由邀请/照片授权升级。正式结果与最终ZIP解包复跑回执在包外发布，不把首次源向量当最终ZIP向量，也不宣称全306复跑。

HTTP契约：上传POST /api/media/requests版本pendant-synthetic-png-http/0.1；活动/授权POST /api/album/commands版本pendant-album-http/0.1。新资格功能由/me boundaries.system_user_qualification与system_user_eligible明确标识，不擅定生产协议版本。内容GET /api/media/content?activity_id=...&photo_id=...，每次会话/资格/ACL/存储完整性核验；合格但无照片权404，非资格的当前会话403，未认证401。图片private,no-store、nosniff。资格与当前资源授权检查不是生产身份或硬件证明。

未接入A08（其指定加固候选NOT PASS及旧审批由专项处理），未改任何共享规范；未运行真实浏览器/硬件/语音、未接触真实用户/媒体、未SSH或代DSH服务器测试。SYSTEM-USER-PROFILE.json与ELIGIBILITY-INTERFACE.json是本地可复核的实际profile和接口。R15-BASE/R13-BASE、旧evidence与references是历史材料，不能当作本版本最新验收。

附加身份回归19项（18个HTTP用例、1配置单元）通过；资格凭据负例使记录为3合格用户+1孤立凭据，身份测试改为核对完整凭据集合及只有3合格用户，同时检查所有盐/哈希和明文排除。该适配过程的旧行数预期失败及变量笔误原日志亦保留，不算新的SUT问题。可直接python -B run_identity_checks.py运行本包身份回归。
