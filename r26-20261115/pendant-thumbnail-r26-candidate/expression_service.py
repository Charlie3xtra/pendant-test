"""Internal expression experiment over real localhost HTTP and owned SQLite.

Not a production protocol, authentication system or physical display proof.
"""
import copy,json,secrets,sqlite3,threading
from pathlib import Path
from contextlib import closing
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from core import A,B,event,SCOPE,PROTOCOL
from local_interactive import Gateway,Handler,ROOT
from store_compat import StoreCompat
from safety_state import SafetyJournal,SafetyJournalError
from provision_bridge import load_provision
from expression_model import ExpressionError,canonical,digest,validate,start,advance,svg,replay,load_catalog
DOMAIN='expression_local_experiment'
KINDS=('expression_draft','expression_preview','expression_confirm','expression_render_start','expression_render_tick')

class ExpressionJournal(SafetyJournal):
    INTENT_KINDS=SafetyJournal.INTENT_KINDS+('expression_draft',)

class ExpressionStore(StoreCompat):
    def tables(self,db):
        for sql in (
            'CREATE TABLE IF NOT EXISTS expression_drafts(actor TEXT PRIMARY KEY,draft_json TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS expression_proposals(proposal_id TEXT PRIMARY KEY,draft_id TEXT NOT NULL,binding_hash TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS expression_render_runs(run_id TEXT PRIMARY KEY,message_id TEXT NOT NULL,recipient TEXT NOT NULL,state TEXT NOT NULL,session_json TEXT,error TEXT)',
            'CREATE TABLE IF NOT EXISTS expression_receiver_heads(actor TEXT PRIMARY KEY,run_id TEXT NOT NULL)'):
            db.execute(sql)
    def _safety_apply(self,db,intent):
        self.tables(db)
        if intent['kind']=='expression_draft':
            draft=intent['draft']
            db.execute('INSERT OR REPLACE INTO expression_drafts VALUES(?,?)',(draft['actor'],canonical(draft)))
            db.execute("UPDATE proposals SET state='NEEDS_NEW_PREVIEW' WHERE actor=? AND state='PREVIEW' AND id IN (SELECT proposal_id FROM expression_proposals)",(draft['actor'],))
            return
        super()._safety_apply(db,intent)
        if intent['kind']=='reset':
            db.execute("UPDATE expression_render_runs SET state='INTERRUPTED' WHERE state='PLAYING'")
            db.execute('DELETE FROM expression_receiver_heads')
    def material(self,db,message_id,actor):
        row=db.execute('SELECT m.*,p.body,x.binding_hash FROM messages m JOIN proposals p ON p.id=m.proposal_id JOIN expression_proposals x ON x.proposal_id=p.id WHERE m.id=? AND m.recipient=?',(message_id,actor)).fetchone()
        if row is None:raise ExpressionError('EXPRESSION_MESSAGE_NOT_OWNED')
        try:
            material=json.loads(row['body']);draft=material['draft'];payload=draft['payload'];validate(payload)
            if digest(draft['binding'])!=row['binding_hash'] or draft['binding']['content_sha256']!=payload['content_sha256'] or draft['binding']['resource_version']!=payload['resource_version'] or draft['binding']['resource_id']!=payload['resource_id'] or draft['binding']['recipient']!=actor or draft['binding']['route']!='cloud_simulated':raise ExpressionError('EXPRESSION_BINDING_CORRUPT')
        except (ValueError,TypeError,KeyError) as exc:
            if isinstance(exc,ExpressionError):raise
            raise ExpressionError('EXPRESSION_STORAGE_CORRUPT') from exc
        return row,payload
    def _apply(self,db,e,device):
        kind=e['kind'];actor=e['actor'];self.tables(db)
        if kind=='message_confirm' and db.execute('SELECT 1 FROM expression_proposals WHERE proposal_id=?',(e.get('proposal_id'),)).fetchone():return 'EXPRESSION_CONFIRMATION_REQUIRED',{}
        if kind=='present' and db.execute('SELECT 1 FROM messages m JOIN expression_proposals x ON x.proposal_id=m.proposal_id WHERE m.id=?',(e.get('message_id'),)).fetchone():
            return 'RECEIVER_RENDER_COMPLETION_REQUIRED',{}
        if kind=='expression_preview':
            row=db.execute('SELECT draft_json FROM expression_drafts WHERE actor=?',(actor,)).fetchone()
            if not row:return 'EXPRESSION_DRAFT_REQUIRED',{}
            draft=json.loads(row['draft_json'])
            if e.get('draft_id')!=draft['draft_id']:return 'EXPRESSION_DRAFT_CHANGED',{}
            if not draft['ready']:return 'EXPRESSION_DRAFT_UNSUPPORTED',{'reason':draft['reason']}
            if not device['online']:return 'OFFLINE_NOT_QUEUED',{}
            validate(draft['payload'])
            adapted={**e,'kind':'message_preview','recipient':draft['binding']['recipient'],'route':draft['binding']['route'],'content':canonical(dict(experiment='FIC_EXPRESSION_ONLY',draft=draft))}
            code,payload=super()._apply(db,adapted,device)
            pid=payload.get('proposal_id')
            if code in ('PREVIEW_SHOWN_SIMULATED','PREVIEW_REPLAY_SIMULATED') and pid:
                db.execute('INSERT OR IGNORE INTO expression_proposals VALUES(?,?,?)',(pid,draft['draft_id'],draft['binding_hash']))
                payload={**payload,'expression_binding':copy.deepcopy(draft['binding']),'binding_hash':draft['binding_hash'],'draft_id':draft['draft_id']}
            return code,payload
        if kind=='expression_confirm':
            row=db.execute('SELECT p.*,x.draft_id,x.binding_hash FROM proposals p JOIN expression_proposals x ON x.proposal_id=p.id WHERE p.id=? AND p.actor=?',(e.get('proposal_id'),actor)).fetchone()
            if row is None:return 'PROPOSAL_NOT_OWNED',{}
            old=db.execute('SELECT id FROM messages WHERE proposal_id=?',(row['id'],)).fetchone()
            if old:return 'QUERY_ORIGINAL_ONLY',{'message_id':old['id']}
            current=db.execute('SELECT draft_json FROM expression_drafts WHERE actor=?',(actor,)).fetchone()
            if not current:return 'EXPRESSION_DRAFT_REQUIRED',{}
            draft=json.loads(current['draft_json'])
            if row['draft_id']!=draft['draft_id'] or e.get('draft_id')!=draft['draft_id']:return 'EXPRESSION_DRAFT_CHANGED',{}
            if e.get('binding_hash')!=row['binding_hash'] or e.get('expression_binding')!=draft['binding']:return 'EXPRESSION_CONFIRMATION_BINDING_MISMATCH',{}
            try:
                material=json.loads(row['body'])
                if material.get('draft')!=draft or digest(draft['binding'])!=row['binding_hash']:return 'EXPRESSION_PROPOSAL_INTEGRITY_FAILED',{}
                validate(draft['payload'])
            except (ValueError,TypeError,KeyError):return 'EXPRESSION_PROPOSAL_INTEGRITY_FAILED',{}
            bound=dict(actor=row['actor'],proposal_id=row['id'],revision=row['revision'],policy_revision=row['policy_revision'],route='cloud_simulated',recipient=row['recipient'],content=row['body'],expires_ms=row['expires_ms'])
            if digest(bound)!=row['digest']:return 'EXPRESSION_PROPOSAL_INTEGRITY_FAILED',{}
            adapted={**e,'kind':'message_confirm','fixture_confirmation':'FIC-PHYSICAL-EVENT-NOT-REAL-PROOF' if e.get('input')=='physical_button' else None}
            return super()._apply(db,adapted,device)
        if kind not in ('expression_render_start','expression_render_tick'):return super()._apply(db,e,device)
        if not device['online']:return 'RECIPIENT_OFFLINE_COMMITTED_ONLY',{}
        if kind=='expression_render_start':
            mid=e.get('message_id');run_id='FIC-RENDER-'+secrets.token_hex(10)
            # The failure is a rendering outcome, not a delivery failure or resend.
            try:
                row,payload=self.material(db,mid,actor)
                if not db.execute("SELECT 1 FROM receipts WHERE message_id=? AND actor=? AND kind='RECIPIENT_PERSISTED_SIMULATED'",(mid,actor)).fetchone():return 'NOT_RECEIVED',{}
                if db.execute("SELECT 1 FROM receipts WHERE message_id=? AND kind='PRESENTED_SIMULATED_NOT_HUMAN_READ'",(mid,)).fetchone():return 'ALREADY_PRESENTED_QUERY_OR_REPLAY_ONLY',{'message_id':mid}
                if not device['grant_active'] or not db.execute('SELECT grant_active FROM devices WHERE actor=?',(row['sender'],)).fetchone()[0]:return 'CURRENT_POLICY_DENIED',{}
                head=db.execute('SELECT r.* FROM expression_receiver_heads h JOIN expression_render_runs r ON r.run_id=h.run_id WHERE h.actor=?',(actor,)).fetchone()
                if head and head['message_id']==mid and head['state']=='PLAYING':return 'RENDER_ALREADY_ACTIVE',{'run_id':head['run_id'],'message_id':mid}
                session=start(payload,run_id,mid)
            except ExpressionError as exc:
                # Only an owned, already-received message can produce a failed render attempt.
                owned=db.execute("SELECT 1 FROM messages m JOIN receipts r ON r.message_id=m.id WHERE m.id=? AND m.recipient=? AND r.kind='RECIPIENT_PERSISTED_SIMULATED'",(mid,actor)).fetchone()
                if not owned:return exc.code,{}
                db.execute("UPDATE expression_render_runs SET state='SUPERSEDED' WHERE recipient=? AND state='PLAYING'",(actor,))
                db.execute('INSERT INTO expression_render_runs VALUES(?,?,?,?,?,?)',(run_id,mid,actor,'FAILED',None,exc.code))
                db.execute('INSERT OR REPLACE INTO expression_receiver_heads VALUES(?,?)',(actor,run_id))
                return 'RENDER_FAILED_SIMULATED',{'message_id':mid,'error':exc.code,'resend':False}
            db.execute("UPDATE expression_render_runs SET state='SUPERSEDED' WHERE recipient=? AND state='PLAYING'",(actor,))
            db.execute('INSERT INTO expression_render_runs VALUES(?,?,?,?,?,NULL)',(run_id,mid,actor,'PLAYING',canonical(session)))
            db.execute('INSERT OR REPLACE INTO expression_receiver_heads VALUES(?,?)',(actor,run_id))
            return 'RENDER_STARTED_SIMULATED',{'run_id':run_id,'message_id':mid,'content_sha256':payload['content_sha256']}
        run=db.execute('SELECT * FROM expression_render_runs WHERE run_id=? AND recipient=?',(e.get('run_id'),actor)).fetchone()
        head=db.execute('SELECT run_id FROM expression_receiver_heads WHERE actor=?',(actor,)).fetchone()
        if not run or not head or head['run_id']!=run['run_id'] or run['message_id']!=e.get('message_id'):return 'STALE_RENDER_CALLBACK',{}
        if run['state']!='PLAYING':return 'RENDER_NOT_ACTIVE',{'message_id':run['message_id'],'state':run['state']}
        try:
            row,payload=self.material(db,run['message_id'],actor)
            session=json.loads(run['session_json']);session,code=advance(payload,session,e['run_id'],e.get('delta_ms'))
        except (ExpressionError,ValueError,TypeError,KeyError) as exc:
            error=exc.code if isinstance(exc,ExpressionError) else 'RENDER_STORAGE_INVALID'
            db.execute("UPDATE expression_render_runs SET state='FAILED',error=? WHERE run_id=?",(error,run['run_id']))
            return 'RENDER_FAILED_SIMULATED',{'error':error,'message_id':run['message_id'],'resend':False}
        if session['state']=='COMPLETE':
            code,receipt=super()._apply(db,{**e,'kind':'present','message_id':run['message_id']},device)
            if code!='PRESENTED_SIMULATED_NOT_HUMAN_READ':return code,receipt
        db.execute('UPDATE expression_render_runs SET state=?,session_json=? WHERE run_id=?',(session['state'],canonical(session),run['run_id']))
        return code,{'run_id':run['run_id'],'message_id':run['message_id'],'render_state':session['state'],'elapsed_ms':session['elapsed_ms'],'render_output_sha256':digest(session['operations']),'human_read':False}

class ExpressionGateway(Gateway):
    def __init__(self,db,provision=None):
        self.catalog=load_catalog();self.drafts={}
        self.provision=copy.deepcopy(provision if provision is not None else load_provision())
        self.store=ExpressionStore(str(db));self.journal=ExpressionJournal(db);self.lock=threading.RLock();self.sequence=0;self.last=None;self.reset(startup=True)
    def reset(self,startup=False):
        super().reset(startup)
        self.drafts={}
        for entry in self.journal.entries:
            if entry['intent']['kind']=='expression_draft':
                d=entry['intent']['draft'];self.drafts[d['actor']]=copy.deepcopy(d)
        return self.snapshot()
    def backend(self):
        backend=super().backend()
        with closing(sqlite3.connect(self.store.path,timeout=0.25)) as db:
            db.row_factory=sqlite3.Row
            for name in ('expression_drafts','expression_proposals','expression_render_runs','expression_receiver_heads'):
                backend[name]=[dict(r) for r in db.execute('SELECT * FROM '+name+' ORDER BY rowid')]
        return backend
    def snapshot(self):
        state=super().snapshot()
        state['expression']=dict(experiment_only=True,phone_notifications_enabled=False,system_push_permission_requested=False,catalog=copy.deepcopy(self.catalog),drafts=copy.deepcopy(self.drafts),nearby_expression='NOT_IMPLEMENTED_NO_FALLBACK',presentation='RECEIVER_RENDER_COMPLETION_ONLY',replay='READ_ONLY_NO_MESSAGE_RECEIPT_OR_NOTIFICATION')
        return state
    def dispatch(self,request):
        if not isinstance(request,dict) or request.get('domain')!=DOMAIN:return super().dispatch(request)
        e=copy.deepcopy(request.get('event'))
        if not isinstance(e,dict) or e.get('scope')!=SCOPE or e.get('protocol_version')!=PROTOCOL or e.get('actor') not in (A,B) or e.get('kind') not in KINDS:raise ValueError('invalid internal expression experiment')
        fields={'expression_draft':('sample_id','resource_version','recipient','route','content_sha256'),'expression_preview':('draft_id','idempotency_key'),'expression_confirm':('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding','input'),'expression_render_start':('message_id',),'expression_render_tick':('run_id','message_id','delta_ms')}
        if set(e)-set(('scope','protocol_version','actor','kind')+fields[e['kind']]):raise ValueError('unknown experimental event field')
        for key,value in e.items():
            if key in ('revision','resource_version','delta_ms'):
                if type(value) is not int:raise ValueError('integer experimental field required')
            elif key=='expression_binding':
                if not isinstance(value,dict):raise ValueError('explicit expression binding required')
            elif not isinstance(value,str) or len(value)>200:raise ValueError('bounded string field required')
        if e['kind']=='expression_render_tick' and not 1<=e.get('delta_ms',0)<=500:raise ValueError('bounded renderer step required')
        with self.lock:
            if e['kind']=='expression_draft':
                if e['actor']!=A:return self._result(e,'FIXED_FICTIONAL_SENDER_REQUIRED',{})
                item=self.catalog.get(e.get('sample_id'))
                if not item:raise ValueError('known fictional sample required')
                payload=copy.deepcopy(item['payload']);version=e.get('resource_version',payload['resource_version']);recipient=e.get('recipient',B);route=e.get('route','cloud_simulated');content=e.get('content_sha256',payload['content_sha256'])
                if type(version) is not int or recipient not in (A,B) or route not in ('cloud_simulated','nearby_ble_simulated') or not isinstance(content,str):raise ValueError('invalid draft binding')
                binding=dict(actor=A,sample_id=e['sample_id'],resource_id=payload['resource_id'],resource_version=version,content_sha256=content,recipient=recipient,route=route)
                previous=self.drafts.get(A)
                if previous and previous['binding']==binding:draft=previous
                else:
                    reason='READY' if recipient==B and route=='cloud_simulated' and version==payload['resource_version'] and content==payload['content_sha256'] else 'FIXED_RECIPIENT_CLOUD_ROUTE_AND_CURRENT_RESOURCE_REQUIRED'
                    draft=dict(actor=A,draft_id='FIC-DRAFT-'+secrets.token_hex(10),binding=binding,binding_hash=digest(binding),ready=reason=='READY',reason=reason,title=item['title'],payload=payload,contains_executable_confirmation=False)
                    self.drafts[A]=draft
                    try:self.journal.append(dict(kind='expression_draft',draft=copy.deepcopy(draft)))
                    except SafetyJournalError:
                        self.record(DOMAIN,e,'EXPRESSION_DRAFT_UNCERTAIN',{});raise
                self.sql()
                return self._result(e,'LOCAL_DRAFT_ONLY_NOT_QUEUED',dict(draft_id=draft['draft_id'],ready=draft['ready'],binding=copy.deepcopy(binding),binding_hash=draft['binding_hash']))
            if not self.allowed():return self._result(e,'FRIEND_PERMISSION_DENIED',{})
            row=self.sql(e)
            return self._result(e,row['code'],row['payload'])
    def _result(self,e,code,payload):
        self.record(DOMAIN,e,code,payload)
        return {**self.last,'state':self.engine.snapshot(),'backend':self.backend(),'safety':self.safety_status()}
    def receiver_svg(self,actor):
        with self.lock,closing(sqlite3.connect(self.store.path,timeout=0.25)) as db:
            db.row_factory=sqlite3.Row
            row=db.execute('SELECT r.* FROM expression_receiver_heads h JOIN expression_render_runs r ON r.run_id=h.run_id WHERE h.actor=?',(actor,)).fetchone()
            session=json.loads(row['session_json']) if row and row['session_json'] else dict(paths=[],frame=None)
            return svg(session)
    def draft_svg(self,actor):
        with self.lock:
            draft=self.drafts.get(actor)
            if not draft:return svg(dict(paths=[],frame=None))
            session=start(draft['payload'],'FIC-DRAFT-READ-ONLY','FIC-DRAFT-READ-ONLY');session,_=advance(draft['payload'],session,session['run_id'],120)
            return svg(session)
    def replay(self,actor,mid):
        with self.lock:
            if actor!=B or not self.allowed():return dict(code='FRIEND_PERMISSION_DENIED',frames=[])
            with closing(sqlite3.connect(self.store.path,timeout=0.25)) as db:
                db.row_factory=sqlite3.Row
                if not db.execute("SELECT 1 FROM receipts WHERE message_id=? AND actor=? AND kind='PRESENTED_SIMULATED_NOT_HUMAN_READ'",(mid,actor)).fetchone():return dict(code='NOT_PRESENTED_NO_REPLAY',frames=[])
                row,payload=self.store.material(db,mid,actor)
                return dict(code='LOCAL_REPLAY_READ_ONLY',message_id=mid,frames=replay(payload),business_events_created=0,receipts_created=0,notifications_created=0)

class ExpressionHandler(Handler):
    def do_GET(self):
        path=urlsplit(self.path).path
        files={'/':('expression.html','text/html; charset=utf-8'),'/expression-client.js':('expression-client.js','application/javascript; charset=utf-8'),'/legacy':('interactive.html','text/html; charset=utf-8')}
        if path in files:
            name,mime=files[path];return self.reply(200,(ROOT/name).read_bytes(),mime)
        try:
            if path=='/api/expression/replay':
                q=parse_qs(urlsplit(self.path).query)
                if set(q)!={'actor','message_id'} or any(len(v)!=1 for v in q.values()):raise ValueError('explicit replay target required')
                return self.reply(200,self.server.gateway.replay(q['actor'][0],q['message_id'][0]))
            if path=='/expression/replay.svg':
                q=parse_qs(urlsplit(self.path).query)
                if set(q)!={'actor','message_id','frame'} or any(len(v)!=1 for v in q.values()):raise ValueError('explicit frame required')
                result=self.server.gateway.replay(q['actor'][0],q['message_id'][0]);frame=int(q['frame'][0])
                if result['code']!='LOCAL_REPLAY_READ_ONLY' or not 0<=frame<len(result['frames']):return self.reply(404,dict(error='REPLAY_FRAME_NOT_AVAILABLE'))
                return self.reply(200,result['frames'][frame]['svg'].encode(),'image/svg+xml')
            if path=='/expression/draft.svg':
                q=parse_qs(urlsplit(self.path).query)
                if q!={'actor':[A]}:raise ValueError('fixed fictional sender required')
                return self.reply(200,self.server.gateway.draft_svg(A),'image/svg+xml')
            if path in ('/expression/device/'+A+'.svg','/expression/device/'+B+'.svg'):return self.reply(200,self.server.gateway.receiver_svg(path.split('/')[-1][:-4]),'image/svg+xml')
        except sqlite3.OperationalError:return self.unavailable()
        except (ValueError,TypeError,KeyError):return self.reply(400,dict(error='INVALID_EXPRESSION_EXPERIMENT'))
        return super().do_GET()

def server(db,port=0,provision=None):
    gateway=ExpressionGateway(db,provision);http=ThreadingHTTPServer(('127.0.0.1',port),ExpressionHandler);http.gateway=gateway;return http
