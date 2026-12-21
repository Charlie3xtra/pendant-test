# r13 三账号单照片额外授权候选

真实本机 HTTP/SQLite 已接通三类权限：活动参与成员、后来成员看旧照片的原上传者确认、非参与者单照片额外访问。A/B 本人加入活动后，B 无需出镜判定即可读 A 新分享的合成元数据；C 实际口令登录，未授权403，原上传者单独预览/确认给 C 后只可读该照片，不加入活动、不开放相册列表/成员名单或其他照片。撤回立即关闭；重启重新登录后按持久当前权限判定，旧请求回执不授当前访问。

依赖是 Python 3.10+ 和现有 Node20+。Python 驱动只用标准库，但默认服务启动仍调用 Node 验证 provision.mjs；不是“无需Node”。不会下载、安装或改变执行策略。先用 `python -B runtime_node.py` 看现有路径/版本诊断；显式 PENDANT_SIM_NODE 优先，其次 PATH，Windows 才检查已有后备路径。Linux 分支本机模拟不等于实际 Linux 验收，最终仅交DSH。r12 原Linux未配置失败与显式Node成功的更正已另存，原冻结包不改。

在新解压目录启动，只用新 r13 FIC 库：

```text
python -B serve_extra_album.py --db NEW_OWN_R13_FIC_DB --port 8773 --log-retention-days 17 --session-ttl-seconds 600
```

访问 http://127.0.0.1:8773/album 。公开合成账号 FIC-U-A/B/C；对应公开测试口令 FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT、FIC-PASSWORD-B-ONLY-LOCAL-EXPERIMENT、FIC-PASSWORD-C-ONLY-LOCAL-EXPERIMENT。不输入真实凭据。C 无预置设备，设备操作权不等于照片授权；没有新增绑定/转让或永久设备数量策略。17天/600秒仅显式测试配置，身份安全元数据日志14–30天可配，无生产默认。

可操作路径：甲创建活动并邀请乙；乙显式登录并本人确认加入；甲分享FIC-META-A01合成元数据，乙可读。丙登录，额外授权收件箱为空。甲在照片页面选择“非参与者单照片授权目标C”，生成预览，核对资源/收件人与明确用途，点击独立的“确认单照片非参与者额外访问”。丙刷新收件箱，点开该照片。甲在“本人发出的单照片额外授权”撤回；丙刷新/旧按钮再读均拒绝。

“成员旧照片扩权”是另一组按钮和审批对象，不能和额外授权互换。当前候选限定原上传者且仍在活动内签发，仅单照片/明确收件人；这是最小工程候选，不冒称用户已定全部委托、期限或退出处置策略。C被邀请/加入/退出、上传者退出重加、资源绑定变化或撤回都不让旧授权偷偷复活。

API精确字段见EXTRA-INTERFACE.json。每次写前只保存账号的原请求ID与body摘要；口令/token不持久化。丢回执或刷新后只查原ID，不自动重发/换键。原请求历史回执明确current_access_granted=false，不能恢复撤回权限。一个gateway独占一新库/sidecar；旧A/B库只读识别后拒绝迁移。

跨进程合同入口：`python -B portable_extra_album_contract.py --out NEW_DIRECTORY_OUTSIDE_PACKAGE`；需要现有Node20+，实际用自有回环进程与新FIC库。Linux可显式 `PENDANT_SIM_NODE=/usr/bin/node python3 -B portable_extra_album_contract.py --out NEW_DIRECTORY_OUTSIDE_PACKAGE`，也应由DSH实测未设变量时的PATH发现。负责人不SSH、不改现网或权限。

只有合成元数据，没有真实照片上传、图片字节/EXIF/人脸分析。照片退出后保留/删除/所有权、完整调试记录主动删除、录音、自动参加consent/相遇入会、管理员移除仍未实现或未定。生产身份/可信设备、真实浏览器/BLE/硬件与r13服务器未验收。页面原样控制器+最小DOM+真实HTTP和真实浏览器分别计量，不用A08内存fixture代替服务。

包内继承历史不算本版执行；当前源码/解包与独立QA以最终外部回执为准。r12及原失败证据保持冻结。
