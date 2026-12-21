# r26：相册原图派生缩略图的授权闭环候选

新增缩略图字节和描述符读取，命中私有缓存也重验当前原图ACL、资格及原图完整性。严格沿用合成不透明PNG子集，无EXIF/时地匹配、真实用户图或语音provider接入。作者首轮8组244检查241实际HTTP通过；最终同哈希独立QA待完成。见R26-THUMBNAIL-REVIEW.txt、THUMBNAIL-INTERFACE.json及THUMBNAIL-PROFILE.json。

只从thumbnail_process.py --run-root /ABS/NEW/FIC-R26 --explicit-r26启动；复验run_thumbnail_validation.py --out /ABS/NEW_EVIDENCE。64×64与32条LRU为显式实验值，非产品默认。以下r25及更早说明/接口标签保持为历史；冻结r25的独立限定软件链路PASS已有原始回执另存references/r25-independent-qa/，不代表本r26已被独立签收。

# r25：完整软件播放桥接候选（本机合成WAV、无声假PCM输出）

已有目录/描述符已连到播放状态和真实合成PCM帧消费，支持放盘播放、拿下停止、BT优先、更新保持和失败停止。作者10组107检查135HTTP通过，另12步13HTTP事件轨迹单列；完整桥接独立QA仍待。无真实音乐/音频/蓝牙/NFC/浏览器。说明和入口见 R25-FULL-PLAYBACK-REVIEW.txt、RECORD-PLAYER-INTERFACE.json、R25-CANDIDATE-STATUS.json。下面保留r24历史说明。

# r24：新增统一认证唱片映射描述符接口候选

本候选以固定 r23 为基线，新增合成目录与解析 HTTP slice。作者最终定向验证 7组／62检查／49HTTP；独立集成QA仍待。旧播放引擎未替换，特别内容/触发未实现，语音HTTP r2未接入。入口与证据见 R24-RECORD-MAPPING-REVIEW.txt、RECORD-MAPPING-INTERFACE.json 和 R24-CANDIDATE-STATUS.json。下面保留原r23说明作为历史基线。

# r23 固定 PNG r3 校验器统一接入候选

本候选基于冻结r22另建新目录和新库，只接入已经独立专项验收的A06 r3 png_guard.py。保持OPAQUE_NO_ANCILLARY_V1：非隔行、不透明、无附属块；继续拒绝颜色类型4/6及全部附属块（有效或无效tIME/tRNS均拒绝）。没有扩大格式承诺，也没有引入FixtureGateway或通用transaction_hooks回调层。

统一独立集成QA仍待完成；A05的模块SCOPED_PASS_WITH_LIMITATIONS不等于本候选统一权限、事务、真实媒体或生产验收。客户端、当前资格、成员与照片ACL、r22时间保护均逐字节继承，未重复总QA在途的客户端测试。

## 固定输入和限制

基线r22 ZIP SHA256 9dd12760d2ccc184fc325e07c408977ea48be3d60317b8e9e32a7d1db372ee04。
A06 r3源ZIP 4ab20327fd718042ed7068137fc321569b4cf1d23ac980ee2ada8f02d55b41a6；实际guard 22adb36aba0e25b83a7cb380cedd9c9d947b80d7d65dcf49cfcd52ab272a3618。
A05独立证据ZIP c2c7246ebb8f145af5877bb86f72a9ec7904c174dedfe8df889981a8a30703b5，298678字节，786成员／785清单，本线程核对全部字节数与SHA256。回执34/34、754个合成PNG、36连接全关闭均属于独立模块专项，未在这里重跑，也不与下述统一HTTP计数相加。

上游限制继续明确：tRNS高位严格拒绝是更窄策略，不等于所有被拒文件都非法；日历实现年份限1…9999，年份10000等被拒不等于日期不存在；秒只查0…60，不验证真实闰秒/时间真实性。这里统一新入口仍把所有tIME/tRNS一律排除，未承诺开放其语义。示例FixtureGateway停用成员仍可读的限制不被移植，禁止把其ACL作为统一权威。不是完整PNG或生产安全解码器。

## 实现

vendor/a06_png_r3仅含逐字节固定的guard和空包初始化文件。png_subset_service切换明确vendor路径、GUARD_SHA及显式guard_revision=A06_R3；PNG-SUBSET-PROFILE.json对应更新。identity_me返回guard修订与摘要，过程审计核对实际加载r3；旧r2只保留为历史文件，运行不导入。

运行参数仍为原件32768字节、宽高各256、解压262144字节、32块，属于显式实验配置。格式语义、HTTP协议和操作字段保持不变；r3可能更早以PNG_SUBSET_INVALID拒绝不支持的附属内容，HTTP仍400。新profile摘要与旧r22不同，启动先只读拒绝旧profile/旧库，不迁移、不就地替换guard、不重用旧演示根。

上传继续先由统一服务器核对当前资格、活动、成员，再在现有BEGIN IMMEDIATE事务里校验原件、写照片/BLOB/原回执。每次读取仍走authorized_photo、成员joined_seq/revision、逐上传者旧照授权或独立非参与者单资源额外授权，再核对BLOB类型、长度、media_type、摘要及绑定描述，最后执行r3和更窄格式过滤。guard不授予权限。退出/资格撤销和忙库限制日志沿用原实现，不重新定义照片退出处置或物理删除。

## 启动和有针对性的复验

Python3.14标准库与已有Node20+。只绑定127.0.0.1，不安装依赖。所有路径使用全新自有目录；输入STOP或EOF停止服务。

```text
python -B png_subset_process.py --db NEW_R23/FIC-core.sqlite --plan-root NEW_R23/FIC-plan-root --video-root NEW_R23/FIC-video-root --explicit-sqlite-candidate
python -B -W error::ResourceWarning test_png_r3_integration.py --out NEW_HTTP_OUT
python -B portable_png_subset.py --out NEW_PROCESS_OUT
```

沿用/api/png-subset/requests上传和/api/media/content读取，精确字段与凭据/会话要求见R21-BASE-README。/pairing-workbench保留原有配对界面与修复范围说明，不宣称新的PNG上传界面或原生浏览器验收。公开FIC口令与原工作台一致。身份信息中的png_subset.guard_revision应为A06_R3。

9项统一HTTP/SQLite场景覆盖：r3实际加载和不透明原件；退出成员仍有资格但读/上传拒绝，重加后旧照重新授权；各上传者分别授权；原回执提交失败时照片/BLOB/序列/请求全回滚；错误SQL类型、错误媒体类型和同摘要绑定条件下的坏CRC；透明/日期（含超范围年份）继续拒绝；资格丢失在guard之前拒绝；旧profile启动拒绝无核心写入；忙库撤销立即拒绝并跨重启保持。source运行9/9、236实际HTTP，另55进程检查/25HTTP通过；最终固定ZIP新提取复跑证据在外部交接，不混同独立模块计数。

没有执行作者13项、9项内存钩子、A05的34项专项或总QA客户端测试。独立进程加载源码摘要、停止与端口检查单独保存。所有PNG、账户、数据库都是合成数据，无真实照片/设备/服务器或生产鉴权结论。

R23-RUNTIME-DIFF.patch是UTF-8/LF规范化审阅diff，文件摘要从实际落盘字节计算；精确源码字节摘要见SHA256SUMS和R23-SOURCE-DELTA。r22冻结包及其原diff保持不变，原diff摘要更正在references/r22-history中留档；旧README/evidence只说明各自历史范围。本新候选仍需按新精确哈希独立集成QA，不替代r22在途验收。
