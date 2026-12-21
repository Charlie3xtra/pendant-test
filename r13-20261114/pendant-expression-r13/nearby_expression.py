"""Pure process-RAM Nearby expression transport/receiver model. No SQL or I/O."""
import copy,secrets
from expression_model import canonical,digest,validate,start,advance,replay,ExpressionError
from core import A,B
NEAR='nearby_ble_simulated'

class NearbyExpression:
    def __init__(self,catalog):self.catalog=copy.deepcopy(catalog);self.reset()
    def reset(self):
        self.epoch='FIC-NEAR-EPOCH-'+secrets.token_hex(8);self.drafts={};self.proposals={};self.messages={};self.receipts=[];self.runs={};self.keys={};self.events=0
    def snapshot(self):return copy.deepcopy(dict(storage='PROCESS_RAM_ONLY_RESTART_CLEARS',epoch=self.epoch,drafts=self.drafts,proposals=list(self.proposals.values()),messages=list(self.messages.values()),receipts=self.receipts,runs=list(self.runs.values()),business_events=self.events,message_retry_queue=[],notifications_created=0))
    def invalidate(self,reason):
        for p in self.proposals.values():
            if p['state']=='PREVIEW' and not p['message_id']:p.update(state='NEEDS_NEW_PREVIEW',invalidated_reason=reason)
    def retire(self):
        for run in self.runs.values():
            if run['state']=='PLAYING':run['state']='SUPERSEDED'
    def select(self,binding,payload,title,force=False):
        old=self.drafts.get(A)
        if old and old['binding']==binding and not force:return copy.deepcopy(old)
        self.invalidate('DRAFT_OR_ROUTE_CHANGED')
        ready=binding['recipient']==B and binding['route']==NEAR and binding['resource_version']==payload['resource_version'] and binding['content_sha256']==payload['content_sha256']
        draft=dict(actor=A,draft_id='FIC-ND-'+secrets.token_hex(10),binding=copy.deepcopy(binding),binding_hash=digest(binding),payload=copy.deepcopy(payload),title=title,ready=ready,reason='READY' if ready else 'FIXED_RECIPIENT_AND_CURRENT_RESOURCE_REQUIRED',contains_executable_confirmation=False)
        self.drafts[A]=draft;self.events+=1;return copy.deepcopy(draft)
    def preview(self,actor,draft_id,key,permission_revision,now_ms):
        d=self.drafts.get(actor)
        if not d or d['draft_id']!=draft_id:return 'EXPRESSION_DRAFT_CHANGED',{}
        if not d['ready']:return 'EXPRESSION_DRAFT_UNSUPPORTED',{}
        validate(d['payload'])
        old=self.keys.get((actor,key))
        if old:
            p=self.proposals[old]
            if p['binding_hash']!=d['binding_hash']:return 'IDEMPOTENCY_CONFLICT',{}
            if p['message_id']:return 'QUERY_ORIGINAL_ONLY',{'proposal_id':old,'message_id':p['message_id'],'route':NEAR}
            if p['state']!='PREVIEW' or p['draft_id']!=draft_id:return 'NEW_PREVIEW_REQUIRED',{'proposal_id':old,'route':NEAR}
            if now_ms>=p['expires_ms']:return 'PROPOSAL_EXPIRED_EXPERIMENT',{'proposal_id':old}
            return 'PREVIEW_REPLAY_SIMULATED',self.public(p)
        pid='FIC-NP-'+secrets.token_hex(10)
        p=dict(id=pid,proposal_id=pid,actor=actor,recipient=B,route=NEAR,draft_id=draft_id,binding_hash=d['binding_hash'],expression_binding=copy.deepcopy(d['binding']),revision=1,policy_revision=copy.deepcopy(permission_revision),expires_ms=now_ms+20000,challenge='FIC-NC-'+secrets.token_hex(10),content=canonical(dict(experiment='FIC_NEARBY_RAM_ONLY',draft=d)),epoch=self.epoch)
        p['body']=p['content'];p['digest']=digest(self.bound(p));p.update(state='PREVIEW',message_id=None)
        self.proposals[pid]=p;self.keys[(actor,key)]=pid;self.events+=1;return 'PREVIEW_SHOWN_SIMULATED',self.public(p)
    @staticmethod
    def bound(p):return {k:p[k] for k in ('actor','proposal_id','recipient','route','draft_id','binding_hash','expression_binding','revision','policy_revision','expires_ms','challenge','content','epoch')}
    @staticmethod
    def public(p):return copy.deepcopy({k:v for k,v in p.items() if k not in ('body','message_id')})
    def confirm(self,e,permission_revision,now_ms):
        p=self.proposals.get(e['proposal_id'])
        if not p:return 'NEARBY_RESULT_UNKNOWN_RESTART_OR_ABSENT',{'proposal_id':e['proposal_id'],'route':NEAR,'resend':False}
        if p['actor']!=e['actor']:return 'PROPOSAL_NOT_OWNED',{}
        if p['message_id']:return 'QUERY_ORIGINAL_ONLY',{'message_id':p['message_id'],'proposal_id':p['id'],'route':NEAR}
        d=self.drafts.get(e['actor'])
        if p['state']!='PREVIEW' or not d or d['draft_id']!=p['draft_id']:return 'NEW_PREVIEW_REQUIRED',{}
        if now_ms>=p['expires_ms']:return 'PROPOSAL_EXPIRED_EXPERIMENT',{}
        if p['policy_revision']!=permission_revision:p['state']='NEEDS_NEW_PREVIEW';return 'POLICY_CHANGED_NEW_PREVIEW_REQUIRED',{}
        if e.get('input')!='physical_button' or any(e.get(k)!=p[k] for k in ('revision','digest','challenge','draft_id','binding_hash','expression_binding')):return 'EXPRESSION_CONFIRMATION_BINDING_MISMATCH',{}
        if digest(self.bound(p))!=p['digest']:return 'EXPRESSION_PROPOSAL_INTEGRITY_FAILED',{}
        validate(d['payload'])
        if canonical(dict(experiment='FIC_NEARBY_RAM_ONLY',draft=d))!=p['content'] or digest(d['binding'])!=p['binding_hash'] or d['binding']['content_sha256']!=d['payload']['content_sha256']:return 'EXPRESSION_PROPOSAL_INTEGRITY_FAILED',{}
        mid='FIC-NM-'+secrets.token_hex(10);m=dict(id=mid,proposal_id=p['id'],sender=p['actor'],recipient=B,route=NEAR,payload=copy.deepcopy(d['payload']),binding_hash=d['binding_hash'],status='TRANSPORT_ACCEPTED_SIMULATED',link_accepted=True,server_saved=False,recipient_saved=False,presented=False)
        self.messages[mid]=m;p.update(state='COMMITTED',message_id=mid);self.events+=1
        return 'TRANSPORT_ACCEPTED_SIMULATED',{'message_id':mid,'proposal_id':p['id'],'route':NEAR,'server_saved':False,'recipient_saved':False,'presented':False,'human_read':False}
    def cancel(self,actor,pid):
        p=self.proposals.get(pid)
        if not p:return 'NEARBY_RESULT_UNKNOWN_RESTART_OR_ABSENT',{'proposal_id':pid,'route':NEAR,'resend':False}
        if p['actor']!=actor:return 'PROPOSAL_NOT_OWNED',{}
        if p['message_id']:return 'ALREADY_SUBMITTED_QUERY_ONLY',{'message_id':p['message_id'],'route':NEAR}
        p['state']='CANCELLED';self.events+=1;return 'CANCELLED_NOT_SENT',{'proposal_id':pid,'route':NEAR}
    def query(self,actor,pid,reachable):
        p=self.proposals.get(pid)
        if not p:return 'NEARBY_RESULT_UNKNOWN_RESTART_OR_ABSENT',{'proposal_id':pid,'route':NEAR,'resend':False,'cloud_fallback':False}
        if p['actor']!=actor:return 'PROPOSAL_NOT_OWNED',{}
        if not reachable:return 'NEARBY_RECEIPT_UNKNOWN_LINK_UNREACHABLE',{'proposal_id':pid,'message_id':p['message_id'],'route':NEAR,'recipient_saved':None,'presented':None,'resend':False,'cloud_fallback':False}
        m=self.messages.get(p['message_id'])
        return 'NEARBY_QUERY_ORIGINAL_ONLY',dict(proposal_id=pid,message_id=p['message_id'],route=NEAR,proposal_state=p['state'],link_accepted=bool(m),recipient_saved=m['recipient_saved'] if m else False,presented=m['presented'] if m else False,resend=False,human_read=False)
    def deliver(self,actor,mid):
        m=self.messages.get(mid)
        if not m:return 'NEARBY_RESULT_UNKNOWN_RESTART_OR_ABSENT',{'message_id':mid,'route':NEAR,'resend':False}
        if m['recipient']!=actor:return 'MESSAGE_NOT_OWNED',{}
        if m['recipient_saved']:return 'DUPLICATE_NEARBY_RECEIPT',{'message_id':mid,'route':NEAR}
        m['recipient_saved']=True;m['status']='NEARBY_RECIPIENT_SAVED_RAM';self.receipts.append(dict(message_id=mid,actor=actor,kind='NEARBY_RECIPIENT_SAVED_RAM',storage='RAM_ONLY'));self.events+=1
        return 'NEARBY_RECIPIENT_SAVED_RAM',{'message_id':mid,'route':NEAR,'presented':False}
    def begin(self,actor,mid):
        m=self.messages.get(mid)
        if not m:return 'NEARBY_RESULT_UNKNOWN_RESTART_OR_ABSENT',{'message_id':mid,'route':NEAR,'resend':False}
        if m['recipient']!=actor:return 'MESSAGE_NOT_OWNED',{}
        if not m['recipient_saved']:return 'NOT_RECEIVED',{}
        if m['presented']:return 'ALREADY_PRESENTED_QUERY_OR_REPLAY_ONLY',{'message_id':mid}
        rid='FIC-NR-'+secrets.token_hex(10);self.retire()
        try:s=start(m['payload'],rid,mid)
        except ExpressionError as exc:
            self.runs[rid]=dict(run_id=rid,message_id=mid,recipient=actor,route=NEAR,state='FAILED',session=None,error=exc.code);self.events+=1
            return 'RENDER_FAILED_SIMULATED',{'message_id':mid,'run_id':rid,'error':exc.code,'resend':False,'route':NEAR}
        self.runs[rid]=dict(run_id=rid,message_id=mid,recipient=actor,route=NEAR,state='PLAYING',session=s,error=None);self.events+=1
        return 'RENDER_STARTED_SIMULATED',{'run_id':rid,'message_id':mid,'route':NEAR}
    def tick(self,actor,rid,mid,delta):
        run=self.runs.get(rid);m=self.messages.get(mid)
        if not run or not m or run['message_id']!=mid or run['recipient']!=actor:return 'STALE_RENDER_CALLBACK',{}
        if run['state']!='PLAYING':return 'RENDER_NOT_ACTIVE',{'state':run['state']}
        try:s,code=advance(m['payload'],run['session'],rid,delta)
        except (ExpressionError,ValueError,TypeError,KeyError) as exc:
            error=exc.code if isinstance(exc,ExpressionError) else 'RENDER_STORAGE_INVALID';run.update(state='FAILED',error=error);self.events+=1
            return 'RENDER_FAILED_SIMULATED',{'message_id':mid,'route':NEAR,'error':error,'resend':False}
        run.update(session=s,state=s['state']);self.events+=1
        if s['state']=='COMPLETE' and not m['presented']:
            m['presented']=True;m['status']='NEARBY_PRESENTED_SIMULATED_NOT_HUMAN_READ';self.receipts.append(dict(message_id=mid,actor=actor,kind=m['status'],storage='RAM_ONLY'));code=m['status']
        return code,dict(run_id=rid,message_id=mid,route=NEAR,render_state=s['state'],elapsed_ms=s['elapsed_ms'],human_read=False)
    def replay(self,actor,mid):
        m=self.messages.get(mid)
        if not m or m['recipient']!=actor or not m['presented']:return dict(code='NOT_PRESENTED_NO_REPLAY',frames=[])
        return dict(code='LOCAL_REPLAY_READ_ONLY',message_id=mid,route=NEAR,frames=replay(m['payload']),business_events_created=0,receipts_created=0,notifications_created=0)
