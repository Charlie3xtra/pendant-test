# r19 配对视频接口准备包：可运行，未作发布验收

已实现：沿用统一服务端身份/设备归属资格的配对与私人视频接口夹具、明确播放/跳过/以后重看、当前主体/会话/配对版本绑定的合成帧、撤回重查、一次性配对和原请求回执，以及异步视图销毁清理。仓储必须显式注入MemoryPairingFixture。无默认持久化、无真实视频/摄像头。INTERFACE_PREPARATION_NOT_RELEASE_ACCEPTED，不是持久视频验收版。

基线是冻结r18 ZIP acb37f29818ae72b8a336c9435c4069bb1e639dfc1e36a6642bc36148d1e9a95。其独立QA已正式封存：589实际HTTP、598/598条驱动检查，另13/13客户端场景、9/9启动拒绝检查；QA ZIP df1e2d3e2093dfdac89906f190dcab3d1a04944f7ffc621aadf2802d4e72d2ed。该验收范围不自动覆盖本包新增配对接口。r18包/演示库未改，下一候选使用独立新目录/新库。

版本分开：

| 输入 | 精确固定SHA256 | 本包使用与门槛 |
|---|---|---|
| A08 teardown DOM | b9b47ed4fdb609a956a5eebc3b62c909454cdb78fa5a79ab9cfecfd35b0af3ca | 7个纯JS文件逐字节保留；独立QA原P2销毁监听缺陷已修；原5套纯JS复验已完成，不默认重复 |
| 该DOM独立QA | 03ac00f4b5b6785134b7dcec6a1760642876dbcdbec4135971f0ce2c83b5c1af | 无原生浏览器/真实摄像头/SQLite结论 |
| A08 SQLite cleanup-fix | eabe133657444d3d23b60c81018c113209151991536f6be8f557df36644b7cfd | 总控转达作者正式9/9、exit0无警告；已核ZIP/代码摘要，未复制Python后端到本运行包、未导入/执行；仍需准确独立回执及适配迁移 |
| 作者SQLite最终证据 | 468bb0b7fa8e52174b0708982d223ca5df10828b04c73cff78326b2cd244afc0 | 与cleanup-fix后端/测试摘要一致；未重复作者测试 |
| A06 PNG r2 | 1eae8e4d8db1f68afee78935de465633397df57859e6ed927c937f94c9ecf9e1 | 只读AST/API核对；未导入/执行/接入通用PNG，等待独立QA |

实际HTTP主体来自既有凭据session；video_owner查询当前服务端identity_device_access归属，不用A08的本地signIn/用户自报qualified/owner/device当鉴权。active是设备控制开关，不代替资格。FIC-C的合成归属不被称为第三设备固件或物理持有证明。视频配对不改账号设备归属，不生成消息、相册成员或照片ACL。

PAIRING-VIDEO-FIXTURE-PROFILE显式只有A→B这一案例许可，不推断好友方向/反向权限/一般产品规则。120秒配对码、60秒帧能力、12秒占位动画均为显式本地夹具值，不是生产默认。配对接受后不自动播放；PLAY/SKIP必须明确选择。当前夹具保留A08原型的配对级choice形态，不将它宣布为最终多查看者选择策略。

仓储在进程RAM中，重启会丢失配对、选择、撤回和视频原请求账本。新进程旧session/旧handle/旧repository_epoch不能使用；查询不到旧回执保持未知，不自动重发。**这项丢失边界的测试不是持久化通过**。现有r18身份/资格/诊断计划使用既有SQLite；这不是A08视频SQLite后端，也不是换目录/解释器重跑其受审测试。

启动（Python3.10+标准库及已有Node20+；无需安装，只有127.0.0.1）：
```text
python -B serve_pairing_fixture.py --db NEW_OWN_R19/FIC-core.sqlite --software-root NEW_OWN_R19/FIC-plan-root --contact-profile CONTACTS-FIC-PROFILE.json --software-profile SOFTWARE-LAB-PROFILE.json --pairing-profile PAIRING-VIDEO-FIXTURE-PROFILE.json --test-only-memory-repository --port 0 --max-text-codepoints 256 --preview-ttl-seconds 120 --log-retention-days 17 --session-ttl-seconds 600
```
默认拒绝既有DB/root；--allow-owned-core-reopen仅供同一次自有夹具重启，视频状态仍重置，不能指向原演示/他人/生产库。首行JSON提供/pairing-workbench地址和显式内存边界。公开FIC口令为FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT（B/C换字母）。A登录后刷新配对入口、明确选B、创建并手工复制FIC码；B登录后粘贴并明确接受，选择跳过，之后刷新并选择自己的配对再回看。无需把视频段当作真实BLE/USB配对证明。摄像头默认未接入，扫码仅有可注入测试接口，支持粘贴FIC码。

新异步控制器借用已修复的disposed/移除监听模式，并新增每次await的主体/视图代数检查。destroy移除子视图监听、取消/封锁RAF、退订SDK状态并丢弃迟到扫描/HTTP结果；保留父级已认证会话，不注销整个工作台。它关闭当前视图，不声明撤回配对或细粒度撤销服务器播放会话。每帧仍重查当前session、设备归属、配对/许可、revision及expiry。无原生DOM、摄像头或实际视频测试。

```text
python -B test_pairing_fixture_http.py --out NEW_OWN_TEST_OUT --regression
python -B portable_pairing_fixture.py --out ANOTHER_NEW_OWN_OUT
```
source共17场景、553实际HTTP通过：12新增接口/异步DOM场景＋5条受影响r18主体/未知结果/高水位回归。新接口全部在真实loopback HTTP上执行。先前source便携35检查、84HTTP，包含一项已完成上游JS重复检查；总控要求不重复专项后，当前便携入口不再运行该上游项，最终固定ZIP复跑另记实际计数。原5套上游JS的44个reported checks及销毁场景另存；不与17HTTP场景相加当独立功能数。

视频仓储seam在video_repository_contract.py，现有A08 SQLite类不能直接替换：缺execute原子回执/query_request/list_pairs/存储epoch和pair revision，session/邀请码格式也要明确映射。PERSISTENT-REPOSITORY-ADAPTATION.json列明持久化启用前的源码、独立QA、事务及真实重启条件。拒绝未验证持久仓储对象发生在打开主库前；无悄然fallback。A06-INTERFACE-REVIEW.json记录应只接入已验guard，保留统一require_system_user/authorized_photo/逐上传者旧照授权；不能导入其独立FixtureGateway来替换统一资格/ACL。

本包只准备接口与测试夹具，不改共享规范、不实现一般好友策略、不推断相册退出规则。未SSH、操作服务器、变更权限、绕过审批或重复专项SQLite测试。无真实媒体/设备/账户，也未验收全部模块。R18-BASE-README及旧evidence属于历史材料。
