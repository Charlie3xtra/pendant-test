"""R9 explicit Nearby RAM transport + cloud SQLite, fictional loopback only."""
import copy,json,secrets,sqlite3,threading,time
from contextlib import closing
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from core import A,B,SCOPE,PROTOCOL,event
from expression_model import digest,start,advance,svg,load_catalog
from expression_service import ExpressionGateway,ExpressionHandler,ExpressionStore,ExpressionJournal,DOMAIN,ROOT
from provision_bridge import load_provision
from nearby_expression import NearbyExpression,NEAR
NEAR_DOMAIN='expression_nearby_experiment';CLOUD='cloud_simulated'

class RouteJournal(ExpressionJournal):
    INTENT_KINDS=ExpressionJournal.INTENT_KINDS+('expression_route_fence',)

class RouteStore(ExpressionStore):
    def route_tables(self,db):db.execute('CREATE TABLE IF NOT EXISTS expression_route_keys(actor TEXT NOT NULL,idem TEXT NOT NULL,route TEXT NOT NULL,fingerprint TEXT NOT NULL,epoch TEXT NOT NULL,PRIMARY KEY(actor,idem))')
    def _safety_apply(self,db,intent):
        self.route_tables(db)
        if intent['kind']=='expression_route_fence':
            db.execute("UPDATE proposals SET state='NEEDS_NEW_PREVIEW' WHERE actor=? AND state='PREVIEW' AND id IN (SELECT proposal_id FROM expression_proposals)",(intent['actor'],));return
        return super()._safety_apply(db,intent)
    def _apply(self,db,e,device):
        self.route_tables(db);kind=e['kind'];actor=e['actor']
        if kind=='nearby_key_reserve':
            key=e['idempotency_key'];fp=e['fingerprint'];old=db.execute('SELECT * FROM expression_route_keys WHERE actor=? AND idem=?',(actor,key)).fetchone()
            if db.execute('SELECT 1 FROM proposals WHERE actor=? AND idem=?',(actor,key)).fetchone():return 'IDEMPOTENCY_CONFLICT',{}
            if old:
                if old['route']!=NEAR or old['fingerprint']!=fp:return 'IDEMPOTENCY_CONFLICT',{}
                if old['epoch']!=e['epoch']:return 'NEARBY_PREVIOUS_EPOCH_UNKNOWN_QUERY_ONLY',{'route':NEAR,'resend':False,'cloud_fallback':False}
                return 'KEY_FENCE_REPLAY',{}
            db.execute('INSERT INTO expression_route_keys VALUES(?,?,?,?,?)',(actor,key,NEAR,fp,e['epoch']));return 'KEY_FENCE_RESERVED',{}
        if kind=='cloud_display_retire':
            db.execute("UPDATE expression_render_runs SET state='SUPERSEDED' WHERE recipient=? AND state='PLAYING'",(actor,));db.execute('DELETE FROM expression_receiver_heads WHERE actor=?',(actor,));return 'DISPLAY_HEAD_RETIRED',{}
        if kind in ('expression_preview','message_preview'):
            key=e.get('idempotency_key');old=db.execute('SELECT * FROM expression_route_keys WHERE actor=? AND idem=?',(actor,key)).fetchone()
            if old and old['route']!=CLOUD:return 'IDEMPOTENCY_CONFLICT',{}
            if kind=='expression_preview':
                d=db.execute('SELECT draft_json FROM expression_drafts WHERE actor=?',(actor,)).fetchone();binding=json.loads(d[0])['binding'] if d else None
            else:binding=dict(actor=actor,recipient=e.get('recipient'),route=CLOUD,legacy_content=e.get('content'))
            fp=digest(dict(binding=binding))
            if old and old['fingerprint']!=fp:return 'IDEMPOTENCY_CONFLICT',{}
            code,payload=super()._apply(db,e,device)
            if code in ('PREVIEW_SHOWN_SIMULATED','PREVIEW_REPLAY_SIMULATED','QUERY_ORIGINAL_ONLY') and binding is not None:
                db.execute('INSERT OR IGNORE INTO expression_route_keys VALUES(?,?,?,?,?)',(actor,key,CLOUD,fp,'CLOUD_DURABLE'))
            return code,payload
        return super()._apply(db,e,device)

class RouteGateway(ExpressionGateway):
    def __init__(self,db,provision=None):
        self.catalog=load_catalog();self.drafts={};self.nearby_engine=NearbyExpression(self.catalog);self.active_routes={A:CLOUD};self.display_heads={};self.head_generation=0
        self.provision=copy.deepcopy(provision if provision is not None else load_provision());self.store=RouteStore(str(db));self.journal=RouteJournal(db);self.lock=threading.RLock();self.sequence=0;self.last=None;self.reset(startup=True)
    def reset(self,startup=False):
        self.nearby_engine.reset();self.active_routes={A:CLOUD};self.display_heads={};self.head_generation+=1
        return super().reset(startup)
    def backend(self):
        result=super().backend()
        with closing(sqlite3.connect(self.store.path,timeout=0.25)) as db:
            db.row_factory=sqlite3.Row;result['expression_route_keys']=[dict(r) for r in db.execute('SELECT * FROM expression_route_keys ORDER BY rowid')]
        return result
    def permission_cache(self):
        devices={}
        for actor,d in self.engine.devices.items():
            grant=d['grant'];devices[actor]=dict(source='LAST_SYNCED_SIMULATED_SNAPSHOT' if grant else 'NO_SYNCED_PERMISSION',revision=grant.get('revision') if grant else None,last_synced_ms=grant.get('last_synced_ms') if grant else None,cached_message_allowed=bool(grant and grant['message']),online=d['online'],bound=d['bound'],local_friends=d['local_friends'])
        return dict(devices=devices,known_authority_revoked=not self.engine.authority['message'],remote_unsynced_revocation='MAY_BE_UNKNOWN_LAST_SYNCED_PERMISSION_IS_NOT_CURRENT_REMOTE_AUTHORITY',risk_notice='附近使用最后同步许可；未同步的远端撤权可能未知。已知撤权立即拒绝。',reachable=self.engine.nearby)
    def snapshot(self):
        result=super().snapshot();near=self.nearby_engine.snapshot()
        result['nearby']=near;result['expression'].update(nearby_expression='IMPLEMENTED_LOCAL_RAM_TRANSPORT_NOT_RADIO',route_drafts={CLOUD:copy.deepcopy(self.drafts),NEAR:copy.deepcopy(self.nearby_engine.drafts)},active_routes=copy.deepcopy(self.active_routes),display_heads=copy.deepcopy(self.display_heads),permission_cache=self.permission_cache(),idempotency_fences='SQLITE_METADATA_ONLY_NO_NEARBY_PAYLOAD_MESSAGE_OR_RECEIPTS')
        result['expression']['drafts']=copy.deepcopy(self.nearby_engine.drafts if self.active_routes.get(A)==NEAR else self.drafts)
        return result
    def revisions(self):return {actor:self.engine.devices[actor]['grant']['revision'] for actor in (A,B)}
    def denied(self,link=False):
        if self.journal.failed:return 'LOCAL_SAFETY_UNAVAILABLE'
        if not self.allowed():return 'FRIEND_PERMISSION_DENIED'
        if link and not self.engine.nearby:return 'PEER_UNREACHABLE'
        return ''
    def head(self,route,rid,mid,actor=B):
        self.head_generation+=1;self.display_heads[actor]=dict(route=route,run_id=rid,message_id=mid,generation=self.head_generation)
        if route==CLOUD:self.nearby_engine.retire()
    def _near_result(self,e,code,payload):
        self.record(NEAR_DOMAIN,e,code,payload)
        return {**self.last,'state':self.engine.snapshot(),'backend':self.backend(),'nearby':self.nearby_engine.snapshot(),'safety':self.safety_status(),'display_heads':copy.deepcopy(self.display_heads)}
    @staticmethod
    def envelope(e):
        if not isinstance(e,dict) or e.get('scope')!=SCOPE or e.get('protocol_version')!=PROTOCOL or e.get('actor') not in (A,B) or not isinstance(e.get('kind'),str):raise ValueError('versioned fictional envelope required')
    def select_near(self,e):
        allowed={'scope','protocol_version','actor','kind','sample_id','route','recipient','resource_version','content_sha256'}
        if set(e)-allowed or e['actor']!=A or e.get('route')!=NEAR:raise ValueError('explicit fixed Nearby draft required')
        item=self.catalog.get(e.get('sample_id'))
        if not item:raise ValueError('fixed fictional sample required')
        payload=item['payload'];recipient=e.get('recipient',B);version=e.get('resource_version',payload['resource_version']);content=e.get('content_sha256',payload['content_sha256'])
        if recipient not in (A,B) or type(version) is not int or not isinstance(content,str) or len(content)>200:raise ValueError('invalid local draft binding')
        binding=dict(actor=A,sample_id=e['sample_id'],resource_id=payload['resource_id'],resource_version=version,content_sha256=content,recipient=recipient,route=NEAR)
        prior=self.nearby_engine.drafts.get(A);changed=self.active_routes.get(A)!=NEAR or not prior or prior['binding']!=binding
        draft=self.nearby_engine.select(binding,payload,item['title'],force=self.active_routes.get(A)!=NEAR);self.active_routes[A]=NEAR
        if changed:self.journal.append(dict(kind='expression_route_fence',actor=A,route=NEAR))
        self.sql()  # Only cloud invalidation metadata; never a Nearby task/payload.
        return self._near_result(e,'LOCAL_NEARBY_DRAFT_RAM_ONLY',dict(draft_id=draft['draft_id'],ready=draft['ready'],binding=draft['binding'],binding_hash=draft['binding_hash']))
    def nearby_dispatch(self,e):
        fields={'expression_preview':('draft_id','idempotency_key'),'expression_confirm':('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding','input'),'message_cancel':('proposal_id',),'message_query':('proposal_id',),'deliver':('message_id',),'present':('message_id',),'expression_render_start':('message_id',),'expression_render_tick':('run_id','message_id','delta_ms')}
        kind=e['kind']
        if kind not in fields or e.get('route')!=NEAR or set(e)-set(('scope','protocol_version','actor','kind','route')+fields[kind]):raise ValueError('explicit Nearby experiment operation required')
        for key,value in e.items():
            if key in ('revision','delta_ms'):
                if type(value) is not int:raise ValueError('integer field required')
            elif key=='expression_binding':
                if not isinstance(value,dict):raise ValueError('binding object required')
            elif not isinstance(value,str) or len(value)>200:raise ValueError('bounded string required')
        if kind=='expression_render_tick' and not 1<=e.get('delta_ms',0)<=500:raise ValueError('bounded renderer step required')
        for field,prefix in (('proposal_id','FIC-NP-'),('message_id','FIC-NM-'),('run_id','FIC-NR-')):
            if field in e and not e[field].startswith(prefix):return self._near_result(e,'ROUTE_MISMATCH_NO_FALLBACK',{})
        deny=self.denied(link=kind in ('expression_preview','expression_confirm','deliver'))
        if deny:return self._near_result(e,deny,{})
        n=self.nearby_engine;actor=e['actor'];now=int(time.time()*1000)
        if kind in ('expression_preview','expression_confirm') and self.active_routes.get(actor)!=NEAR:return self._near_result(e,'EXPRESSION_ROUTE_CHANGED_NEW_PREVIEW_REQUIRED',{})
        if kind=='expression_preview':
            d=n.drafts.get(actor);key=e.get('idempotency_key')
            if not isinstance(key,str) or not key.startswith('FIC-') or not d or e.get('draft_id')!=d['draft_id']:raise ValueError('current draft and fictional key required')
            if not d['ready']:return self._near_result(e,'EXPRESSION_DRAFT_UNSUPPORTED',{})
            fence=self.sql(event('nearby_key_reserve',actor,idempotency_key=key,fingerprint=digest(dict(binding=d['binding'])),epoch=n.epoch))
            if fence['code'] not in ('KEY_FENCE_RESERVED','KEY_FENCE_REPLAY'):return self._near_result(e,fence['code'],fence['payload'])
            code,payload=n.preview(actor,e['draft_id'],key,self.revisions(),now)
        elif kind=='expression_confirm':code,payload=n.confirm(e,self.revisions(),now)
        elif kind=='message_cancel':code,payload=n.cancel(actor,e['proposal_id'])
        elif kind=='message_query':code,payload=n.query(actor,e['proposal_id'],self.engine.nearby)
        elif kind=='deliver':code,payload=n.deliver(actor,e['message_id'])
        elif kind=='present':code,payload='RECEIVER_RENDER_COMPLETION_REQUIRED',{}
        elif kind=='expression_render_start':
            code,payload=n.begin(actor,e['message_id'])
            if payload.get('run_id'):self.head(NEAR,payload['run_id'],e['message_id'],actor)
        else:
            head=self.display_heads.get(actor)
            if not head or (head['route'],head['run_id'],head['message_id'])!=(NEAR,e['run_id'],e['message_id']):return self._near_result(e,'STALE_RENDER_CALLBACK',{})
            code,payload=n.tick(actor,e['run_id'],e['message_id'],e['delta_ms'])
        return self._near_result(e,code,payload)
    def dispatch(self,request):
        if not isinstance(request,dict):return super().dispatch(request)
        domain=request.get('domain');e=copy.deepcopy(request.get('event'));self.envelope(e)
        with self.lock:
            if domain==DOMAIN and e['kind']=='expression_draft' and e.get('route')==NEAR:return self.select_near(e)
            if domain==NEAR_DOMAIN:return self.nearby_dispatch(e)
            if any(isinstance(e.get(k),str) and e[k].startswith(prefix) for k,prefix in (('proposal_id','FIC-NP-'),('message_id','FIC-NM-'),('run_id','FIC-NR-'))):return self._near_result(e,'EXPLICIT_NEARBY_ROUTE_REQUIRED_NO_FALLBACK',{})
            if domain==DOMAIN and e['kind'] in ('expression_render_start','expression_render_tick'):
                fields={'scope','protocol_version','actor','kind','message_id'}|({'run_id','delta_ms'} if e['kind']=='expression_render_tick' else set())
                if set(e)!=fields or not isinstance(e['message_id'],str):raise ValueError('exact cloud render fields required')
                if e['kind']=='expression_render_tick' and (not isinstance(e['run_id'],str) or type(e['delta_ms']) is not int or not 1<=e['delta_ms']<=500):raise ValueError('bounded cloud render step required')
                if self.allowed():
                    head=self.display_heads.get(e['actor'])
                    if e['kind']=='expression_render_tick' and (not head or (head['route'],head['run_id'],head['message_id'])!=(CLOUD,e['run_id'],e['message_id'])):return self._result(e,'STALE_RENDER_CALLBACK',{})
                    if e['kind']=='expression_render_start' and head and head['route']!=CLOUD:self.sql(event('cloud_display_retire',e['actor']))
            selecting_cloud=domain==DOMAIN and e['kind']=='expression_draft' and e.get('route',CLOUD)==CLOUD and e.get('sample_id') in self.catalog and e['actor']==A
            if selecting_cloud:self.nearby_engine.invalidate('EXPLICIT_ROUTE_CHANGED_TO_CLOUD');self.active_routes[A]=CLOUD
            try:row=super().dispatch(request)
            finally:
                # RAM restrictions survive SQL mirror failure; reopening never revives old Near previews.
                revoked=domain=='unified_simulation' and ((e['kind']=='local_friends' and not self.engine.devices[e['actor']]['local_friends']) or (e['kind']=='authority_revoke' and not self.engine.authority['message']))
                lost=domain=='unified_simulation' and e['kind']=='nearby' and not self.engine.nearby
                if revoked or lost:self.nearby_engine.invalidate('KNOWN_PERMISSION_WITHDRAWAL' if revoked else 'LINK_LOST_BEFORE_CONFIRMATION')
                if revoked:
                    self.nearby_engine.retire()
                    if self.display_heads.get(B,{}).get('route')==NEAR:self.display_heads.pop(B,None)
            if domain==DOMAIN and e['kind']=='expression_render_start' and row['code'] in ('RENDER_STARTED_SIMULATED','RENDER_ALREADY_ACTIVE','RENDER_FAILED_SIMULATED'):
                rid=row['payload'].get('run_id')
                if not rid:
                    matching=[r for r in self.backend()['expression_render_runs'] if r['message_id']==e['message_id'] and r['recipient']==e['actor']];rid=matching[-1]['run_id'] if matching else None
                if rid:self.head(CLOUD,rid,e['message_id'],e['actor'])
            return row
    def receiver_svg(self,actor):
        with self.lock:
            head=self.display_heads.get(actor)
            if not head:return svg(dict(paths=[],frame=None))
            if head['route']==CLOUD:return super().receiver_svg(actor)
            run=self.nearby_engine.runs.get(head['run_id']);return svg(run['session'] if run and run['session'] else dict(paths=[],frame=None))
    def route_draft_svg(self,route,actor):
        if route==CLOUD:return super().draft_svg(actor)
        with self.lock:
            d=self.nearby_engine.drafts.get(actor)
            if not d:return svg(dict(paths=[],frame=None))
            s=start(d['payload'],'FIC-DRAFT-READ-ONLY','FIC-DRAFT-READ-ONLY');s,_=advance(d['payload'],s,s['run_id'],120);return svg(s)
    def route_replay(self,route,actor,mid):
        if route==CLOUD:return super().replay(actor,mid)
        if route!=NEAR:raise ValueError('explicit route required')
        with self.lock:
            if self.denied():return dict(code='FRIEND_PERMISSION_DENIED',frames=[])
            return self.nearby_engine.replay(actor,mid)

class RouteHandler(ExpressionHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        files={'/':('nearby-expression.html','text/html; charset=utf-8'),'/nearby-expression-client.js':('nearby-expression-client.js','application/javascript; charset=utf-8'),'/r8':('expression.html','text/html; charset=utf-8')}
        if path in files:
            name,mime=files[path];return self.reply(200,(ROOT/name).read_bytes(),mime)
        if path in ('/api/expression/replay','/expression/replay.svg','/expression/draft.svg'):
            q=parse_qs(urlsplit(self.path).query)
            if 'route' in q:
                try:
                    if any(len(v)!=1 for v in q.values()):raise ValueError('single explicit fields required')
                    route=q.pop('route')[0];actor=q.get('actor',[''])[0]
                    if route not in (CLOUD,NEAR) or actor not in (A,B):raise ValueError('fixed route/actor required')
                    if path=='/expression/draft.svg':
                        if set(q)!={'actor'}:raise ValueError('draft fields required')
                        return self.reply(200,self.server.gateway.route_draft_svg(route,actor),'image/svg+xml')
                    if set(q)!=({'actor','message_id','frame'} if path.endswith('.svg') else {'actor','message_id'}):raise ValueError('replay fields required')
                    data=self.server.gateway.route_replay(route,actor,q['message_id'][0])
                    if path.endswith('.svg'):
                        frame=int(q['frame'][0])
                        if data['code']!='LOCAL_REPLAY_READ_ONLY' or not 0<=frame<len(data['frames']):return self.reply(404,dict(error='REPLAY_FRAME_NOT_AVAILABLE'))
                        return self.reply(200,data['frames'][frame]['svg'].encode(),'image/svg+xml')
                    return self.reply(200,data)
                except sqlite3.OperationalError:return self.unavailable()
                except (ValueError,TypeError,KeyError):return self.reply(400,dict(error='INVALID_ROUTE_EXPERIMENT'))
        return super().do_GET()

def server(db,port=0,provision=None):
    gateway=RouteGateway(db,provision);http=ThreadingHTTPServer(('127.0.0.1',port),RouteHandler);http.gateway=gateway;return http
