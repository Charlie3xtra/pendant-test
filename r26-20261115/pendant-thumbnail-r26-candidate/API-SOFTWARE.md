# 新软件扩展HTTP / 0.1

GET /api/software/state：当前账户的notice/sha、可选scope、consent active/epoch、自己的asset元数据。retention_days_choices=[14,30]，default=null，mode=plan。客户端notice存在不代表同意。GET拒绝owner/target query。

POST /api/software/commands：精确顶层scope=SYNTHETIC_ONLY,protocol_version=pendant-software-lab-http/0.1,request_id=FIC-...,op,fields。当前主体只来自已认证服务端session/资格；请求不可自报owner/roles。操作：

- voice.candidate.synthetic：fixture_id=FIC-VOICE-HELLO|FIC-VOICE-TIMEOUT|FIC-VOICE-BAD-INTENT、client_context_id、正整数client_edit_generation。返回完整未信任候选/状态/预算统计，永不生成提案/消息或确认。客户端先发送正常message.edit失效旧预览，候选回来仍需手选联系人；迟到主体/代数结果拒绝应用。
- retention.consent.synthetic：notice_id,notice_sha256,scopes（非空、不重复、只可debug.read/diagnostic.read/diagnostic.retain）,confirmed=true,confirmation_kind=FIC_VIRTUAL_BUTTON_ONLY。acceptance_ref由原请求ID构造，不接受客户端owner/签名权威。真实告知/密码学同意未接入。
- retention.register.plan：recording_id为有限FIC引用、retention_days整数14或30、consent_epoch为当前明确同意epoch。anchor/due及3层虚构opaque对象ref均在服务端生成，不接受路径/上传字节/客户端anchor。重复同记录不重置anchor；策略变化冲突。
- retention.revoke：fields={}。只撤销自己的诊断范围；已持久限制可在SQL忙时关闭访问并恢复，不产生媒体物理删除声明。
- retention.check：asset_id为服务端返回的32位十六进制id。只当前账户；返回访问判定元数据，content_returned=false，真实媒体仍依赖A06。

请求账本回执含request_id/body_sha256/result，与业务同留存DB事务提交；409拒绝原ID不同正文，重放始终historical_receipt_only/current_access_granted=false。GET /api/software/request?request_id=... 查询原回执；未记录仍可能在途，不自动重发。已持久revoke的原GET仅收敛限制，不能重发consent/register。SDK持久日志只存主体/ID/摘要/domain/context/generation，凭据/token/全文只在RAM，账号切换先增加epoch清除状态再await。

GET/POST使用不同版本域的未知结果在各自原查询路径恢复；不能把旧contact receipt当作软件授权。联系人API仍为pendant-contact-message-http/0.1，其确认接口完全独立，没有模型自动确认映射。

私有owned进程：python -B software_process_fixture.py NEW_MAIN_DB NEW_PLAN_ROOT。首行JSON给pid/url；stdin STOP/EOF关闭。advance-clock（有限正秒）/lab-cleanup（plan worker）以及既有revoke/directory限制只用于自有合成测试管道，不是HTTP管理员入口。清理worker不开放客户端角色，不部署自动任务，不执行生产对象删除。
