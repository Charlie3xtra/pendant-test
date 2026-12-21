# r11：账号会话与设备操作授权服务切片

本版优先处理原项目缺少真实服务门禁的账号/设备路径。已有 r10 表达切片保留；新增服务实际验证本机合成口令、签发随机 Web 会话、读取服务端设备归属与操作权，再允许业务。调用方 actor、用户名、二维码或虚拟 physical_button 都不能自己授予服务能力。这是实际本机 HTTP/SQLite 处理器，不是把客户端认证布尔量当权限；但它仍不是生产身份、真实设备持有证明或生产认证验收。

## 账号、设备与私有读取

只有显式预置的 FIC-U-A / FIC-U-B 合成账号及 FIC-D-A / FIC-D-B 归属。登录适配器对口令执行每账号独立随机盐的 PBKDF2-HMAC-SHA256（600000轮），随机会话由公开查找ID和随机verifier组成，仅持久化verifier摘要。会话只从唯一Authorization Bearer头接受，不能从URL、body、cookie或虚构actor取得；口令与完整token不写日志、数据库或sidecar。演示口令是公开FIC素材，不是真实凭据。

甲只能操作甲设备，乙才能接收/渲染乙设备。原 r10 /api/event 真实入口逐请求校验会话、归属及当前操作权；返回去除全局backend/state/event原文。/api/state改为本人账号投影，原trace、公开fixture/session、全局reset/tick及admin authority操作不开放。新私有view只返回本人的发送草稿/发出记录及收件头；乙不能读甲的待确认草稿，收件资源须接收保存后才能读取。Nearby失联时发送方view也把接收/展示字段标为未知，不能利用同进程双端RAM绕过原ID查询语义；接收方仍可知自己的本地事实。SVG和重播也受本人设备门禁。

设备操作权更改由本人会话发起并CAS当前revision。撤回先限制RAM，再fsync限制日志并协调SQL；SQL忙/回执不确定也不能继续控制，重启重放限制。重新开启用新修订且使旧预览/渲染回调保持失效，不删除合法云历史、不偷偷退出活动或转移归属。账号Web会话过期/退出不改写长期离线好友缓存许可；两种概念分开。

服务重启换随机服务epoch，旧Web会话需重新登录。这是本机实验恢复策略，不代表用户已选择生产会话期限。设备操作权、账号口令摘要与限制性日志持久；Nearby业务仍只在RAM。安全审计仅记录账号/动作/设备/授权决定/时间/到期，不记录载荷、消息ID、收到/展示回执或会话秘密，不能从审计推断Nearby送达。

## 14–30天配置与保留边界

日志留存必须显式配置为14–30天整数，无默认。每条元数据记录固定创建时到期时间；之后改配置不延长已有期限。到期读接口立即隐藏，维护仅清理过期审计行；SQL忙标记maintenance_pending，不谎报已清理。启动必须另显式给本机Web会话TTL；演示14天/600秒仅为测试参数。没有实现真实诊断录音上传、真实素材采集、完整调试用途同意/删除或生产日志管线。旧A01中录音14或30待定不被自动套成日志默认或录音上传授权。

## 设备数量需求冲突

QA的A06候选R11-REQ-01依据“一人固定一实体设备”；保存的A03两份来源明确写“每台设备固定归属一人，不限制同一人拥有多台设备”，且注明完整PRD ZIP未落盘。当前仍需总控核对原始决定，不能把任一专项转述当用户新决定。本服务只预置两条一对一fixture归属，不提供新增绑定、重新分配或转让入口，未设置每账号唯一设备的数据库约束。负向检查证明伪造bind/confirm/owner字段不能新增或转移归属，不把它说成产品已确定一账号一台。来源与哈希见 evidence/r11-requirements-review.json。

## 独立候选的边界

A06独立服务的公开fixture/session用于主体与撤销语义实验，不能直接作为可信身份签发器；本版未导入其Handler或公开admin issuer。A08活动相册仍为内存模型与DOM候选，未接入本服务，不能从朋友关系、模拟参与或点击确认授予照片权限。活动/照片的真实成员、原上传者扩权确认、缩略图/媒体HTTP ACL、真实诊断上传仍未实现。

## 运行、测试与资料

完整目录执行 run.cmd serve --port 8771 --log-retention-days 14 --session-ttl-seconds 600；或标准库入口 python -B serve_identity.py --db NEW_OWN_FIC_DB --port 8771 --log-retention-days 14 --session-ttl-seconds 600。根页面是账号/设备服务控制台，不把旧r10公开fixture页面升级为已认证客户端。已有r10画稿演示保持其独立8770入口；新服务对原表达API的角色链路另有实际HTTP测试。私有验证只使用自有随机端口/FIC库，不操作演示库。

设计核对使用 [Python 3.14 hashlib](https://docs.python.org/3.14/library/hashlib.html#hashlib.pbkdf2_hmac)、[OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)、[OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)。这些只支持本机实现选择，不代表标准符合性或生产安全认证。生产身份提供方、TLS/框架化部署、限流、账户恢复/注册、设备密钥与可信按键证明、真实浏览器/原生捕获、BLE/硬件仍未验收。服务器只交DSH；r10服务器隔离18项只属于该冻结合同，不替代r11。
