"""Executable cross-component scenarios. Events are exported for exact replay."""
from core import UnifiedSim, event, A, B

class Flow:
    def __init__(self,name,title):
        self.s=UnifiedSim(); self.name=name; self.title=title; self.checks=[]
    def step(self,kind,actor=A,**kw): return self.s.dispatch(event(kind,actor,**kw))
    def check(self,description,condition):
        if not condition: raise AssertionError(self.name+': '+description)
        self.checks.append(dict(description=description,result='PASS'))
    def pair(self,who):
        self.step('app_auth',who,principal='FIC-U-'+who[-1])
        p=self.step('pair_begin',who)['payload']
        self.step('pair_confirm',who,input='physical_button',challenge=p['challenge'])
    def prepare(self,online=True):
        for who in (A,B):
            self.pair(who); self.step('network',who,online=True); self.step('sync',who)
            if not online: self.step('network',who,online=False)
        self.step('nearby',peer=B,reachable=True)
    def proposal(self,route='cloud_simulated'):
        return self.step('message_preview',route=route,candidate='FIC-CANDIDATE-HELLO')['payload']
    def confirm(self,p,**kw):
        return self.step('message_confirm',input='physical_button',
            **{k:p[k] for k in ('proposal_id','revision','digest','challenge')},**kw)
    def result(self):
        return dict(name=self.name,title=self.title,checks=self.checks,trace=self.s.trace,
                    event_count=len(self.s.trace),final=self.s.snapshot())

def main_online():
    f=Flow('main-online','完整主线：开箱 → 唱片 → 相遇 → 云模拟收件')
    f.step('boot'); f.step('clock')
    r=f.step('private_video',choice='play')
    f.check('未绑定拒绝私人视频',r['code']=='APP_IDENTITY_AND_BINDING_REQUIRED')
    f.pair(A); f.pair(B)
    f.step('private_video',choice='skip')
    f.step('record',command={'kind':'place','tag':'FIC-NFC-01'}); f.step('tick',ms=120)
    f.check('离线放盘后模拟音频已启动',f.s.devices[A]['record'].playing=='FIC-TRACK-01')
    f.step('record',command={'kind':'remove'})
    f.check('拿下在同一事件停止',f.s.devices[A]['record'].playing is None)
    for who in (A,B):
        f.step('network',who,online=True); f.step('sync',who)
        f.step('auto_notice',who); f.step('auto_confirm',who,enabled=True)
    f.step('nearby',peer=B,reachable=True); f.step('encounter',peer=B,round_id='FIC-R-MAIN')
    f.check('双方授权相遇动画状态一致',f.s.devices[A]['animation']==f.s.devices[B]['animation'])
    f.step('voice_consent',enabled=True); f.step('voice_candidate',candidate='FIC-CANDIDATE-HELLO')
    p=f.proposal(); f.check('预览不产生消息',not f.s.messages)
    r=f.confirm(p); mid=r['payload']['message_id']
    f.check('云模拟提交与接收独立',r['code']=='COMMITTED_SIMULATED' and not f.s.devices[B]['inbox'])
    f.step('deliver',B,message_id=mid); f.step('present',B,message_id=mid)
    f.check('只展示一次，未宣称真人已读',f.s.devices[B]['present_count']==1)
    return f.result()

def offline_nearby():
    f=Flow('offline-nearby','离线分流：云不排队 → 明确选择附近 BLE 模拟')
    f.prepare(False)
    f.step('encounter',peer=B,round_id='FIC-R-LOCAL')
    r=f.step('message_preview',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO')
    f.check('离线云请求无待发队列',r['code']=='OFFLINE_NOT_QUEUED' and not f.s.messages)
    p=f.proposal('nearby_ble_simulated'); r=f.confirm(p); mid=r['payload']['message_id']
    f.check('链路接受不算收件',r['code']=='TRANSPORT_ACCEPTED_SIMULATED' and not f.s.devices[B]['inbox'])
    f.step('deliver',B,message_id=mid); f.step('present',B,message_id=mid)
    f.step('network',online=True)
    f.check('恢复网络没有补发云消息',f.s.snapshot()['cloud_commits']==0)
    return f.result()

def revocation_sync():
    f=Flow('revocation-sync','撤权边界：离线旧快照 → 同步知悉 → 立即拒绝')
    f.prepare(False); f.step('authority_revoke',peer=B)
    r=f.step('encounter',peer=B,round_id='FIC-R-STALE')
    f.check('离线诚实沿用旧许可',r['code']=='MUTUAL_ANIMATION_SIMULATED')
    f.step('network',online=True); f.step('sync')
    r=f.step('encounter',peer=B,round_id='FIC-R-REVOKED')
    f.check('获知撤权后拒绝',r['code']=='FRIEND_PERMISSION_DENIED')
    f.step('local_friends',B,enabled=False)
    f.check('本地关闭立即清除本机动画',f.s.devices[B]['animation'] is None)
    return f.result()

def activity_exit():
    f=Flow('activity-exit','参加控制：说明确认 → 主动退出 → 同轮不自动重入')
    f.prepare(); f.step('encounter',peer=B,round_id='FIC-R-ACTIVITY')
    f.check('预选开启没有生效',not f.s.devices[A]['rounds']['FIC-R-ACTIVITY']['joined'])
    f.step('auto_notice'); f.step('auto_confirm',enabled=True)
    f.step('encounter',peer=B,round_id='FIC-R-ACTIVITY')
    f.check('本人确认后自动参加模拟活动',f.s.devices[A]['rounds']['FIC-R-ACTIVITY']['joined'])
    f.step('activity_exit',round_id='FIC-R-ACTIVITY')
    f.step('encounter',peer=B,round_id='FIC-R-ACTIVITY')
    f.check('同轮退出标记阻止自动重入',not f.s.devices[A]['rounds']['FIC-R-ACTIVITY']['joined'])
    f.step('auto_confirm',enabled=False); f.step('encounter',peer=B,round_id='FIC-R-NEW')
    f.check('关闭后新轮也不自动参加',not f.s.devices[A]['rounds']['FIC-R-NEW']['joined'])
    return f.result()

def cloud_unknown():
    f=Flow('cloud-unknown','提交回执丢失：保持未知 → 查询原 ID → 只收一份')
    f.prepare(); p=f.proposal(); r=f.confirm(p,simulate_ack_loss=True); mid=r['payload']['message_id']
    f.check('提交回执丢失显示未知',r['code']=='COMMIT_UNKNOWN_SIMULATED')
    r=f.confirm(p); f.check('重复确认只允许查询',r['code']=='QUERY_ORIGINAL_ONLY')
    f.step('message_query',proposal_id=p['proposal_id'])
    f.step('deliver',B,message_id=mid); r=f.step('deliver',B,message_id=mid)
    f.step('present',B,message_id=mid); f.step('present',B,message_id=mid)
    f.check('重复投递与展示不会增加消息或展示次数',r['code']=='DUPLICATE_RECEIPT_SIMULATED' and len(f.s.messages)==1 and f.s.devices[B]['present_count']==1)
    return f.result()

def bluetooth_priority():
    f=Flow('bluetooth-priority','音源优先：蓝牙空闲仍优先 → 断开等待明确播盘')
    f.step('record',command={'kind':'bt_enable','explicit':True})
    token=f.s.devices[A]['record'].wait_token
    f.step('record',command={'kind':'bt_connect','connection_id':'FIC-BT-1','wait_token':token})
    f.step('record',command={'kind':'place','tag':'FIC-NFC-02'}); f.step('tick',ms=6000)
    st=f.s.devices[A]['record'].snapshot()
    f.check('蓝牙连接空闲不播盘且不显示唱片',st['mode']=='BT_CONNECTED_IDLE' and st['display']['track'] is None and st['playing_track_simulated'] is None)
    f.step('record',command={'kind':'bt_disconnect','connection_id':'FIC-BT-1'})
    f.check('实验规则：断开后已有盘不自动开始',f.s.devices[A]['record'].playing is None)
    f.step('record',command={'kind':'confirm_record','explicit':True}); f.step('tick',ms=120)
    f.check('明确确认后才播放',f.s.devices[A]['record'].playing=='FIC-TRACK-02')
    f.step('record',command={'kind':'remove'})
    f.check('移除立即停止',f.s.devices[A]['record'].playing is None)
    return f.result()

def preview_reconnect():
    f=Flow('preview-reconnect','断网预览实验：旧预览作废 → 重新预览确认 → 分层收件')
    f.prepare(); old=f.proposal()
    f.step('network',online=False)
    f.check('发送方断网立即作废云预览',f.s.proposals[old['proposal_id']]['state']=='NEEDS_NEW_PREVIEW')
    f.step('network',online=True); r=f.confirm(old)
    f.check('重连旧确认不提交且不排队',r['code']=='NEW_PREVIEW_REQUIRED' and not f.s.messages and f.s.snapshot()['cloud_unsent_queue']==[])
    fresh=f.proposal()
    r=f.step('message_confirm',input='physical_button',proposal_id=fresh['proposal_id'],revision=fresh['revision'],digest=fresh['digest'],challenge=old['challenge'])
    f.check('旧挑战不能确认新预览',r['code']=='CONFIRMATION_MISMATCH')
    r=f.confirm(fresh); mid=r['payload']['message_id']
    f.check('新预览实体确认后仅服务器保存',r['code']=='COMMITTED_SIMULATED' and not f.s.devices[B]['inbox'])
    r=f.step('deliver',B,message_id=mid)
    f.check('设备保存仍未展示',r['code']=='RECIPIENT_PERSISTED_SIMULATED' and f.s.devices[B]['present_count']==0)
    r=f.step('present',B,message_id=mid)
    f.check('独立展示回执不代表真人已读',r['code']=='PRESENTED_SIMULATED_NOT_HUMAN_READ' and r['payload']['human_read'] is False)
    return f.result()

def all_scenarios():
    return [fn() for fn in (main_online,offline_nearby,revocation_sync,activity_exit,cloud_unknown,bluetooth_priority,preview_reconnect)]
