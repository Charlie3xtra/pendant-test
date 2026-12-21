"""Actual owned HTTP account sessions and device control, fictional credentials only."""
import copy,json,re,secrets,sqlite3,threading,time,socket
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from core import A,B,event
from expression_model import load_catalog,svg
from expression_service import ROOT,DOMAIN
from nearby_expression import NearbyExpression,NEAR
from nearby_expression_service import CLOUD,NEAR_DOMAIN
from resource_expression_service import ResourceGateway,RESOURCE_DOMAIN
from provision_bridge import load_provision
from local_interactive import Handler,unique_object,invalid_constant,require_bounded_depth
from safety_state import SafetyJournalError
from identity_service import IdentityConfig,IdentityError,IdentityJournal,IdentityStore,OWNERS,verifier
TOKEN=re.compile(r'([0-9a-f]{24})\.([A-Za-z0-9_-]{43})')
READ_INTERFACE='pendant-account-device-http/0.1'
OWNER_CORE={'boot','app_auth','pair_begin','pair_confirm','network','sync','local_friends','nearby'}
EXPRESSION={'expression_draft','expression_preview','expression_confirm','expression_render_start','expression_render_tick'}
NEAR_KINDS={'expression_preview','expression_confirm','message_cancel','message_query','deliver','present','expression_render_start','expression_render_tick'}
SQL_KINDS={'message_query','message_cancel','deliver','present'}

class AccountGateway(ResourceGateway):
    STORE=IdentityStore
    JOURNAL=IdentityJournal
    def __init__(self,db,config,provision=None,clock=None):
        if not isinstance(config,IdentityConfig):raise ValueError('explicit IdentityConfig required')
        self.config=config;self.clock=clock or time.time;self.identity_epoch='FIC-SERVICE-EPOCH-'+secrets.token_hex(12);self.revoked_session_ids=set();self.editor_epoch='';self.edit_sequence=0;self.maintenance_pending=False
        self.catalog=load_catalog();self.drafts={};self.nearby_engine=NearbyExpression(self.catalog);self.active_routes={A:CLOUD};self.display_heads={};self.head_generation=0
        self.provision=copy.deepcopy(provision if provision is not None else load_provision());self.store=self.STORE(str(db));self.journal=self.JOURNAL(db);self.lock=threading.RLock();self.sequence=0;self.last=None
        self.access_effective={r['device_id']:r for r in self.store.read('SELECT * FROM identity_device_access')}
        for entry in self.journal.entries:
            i=entry['intent']
            if i['kind']=='identity_device_policy':self.access_effective[i['actor']]=dict(device_id=i['actor'],owner_id=i['account_id'],active=int(i['active']),revision=i['revision'])
            if i['kind']=='identity_session_revoke':self.revoked_session_ids.add(i['session_id'])
        self.reset(startup=True)
    def now(self):return int(self.clock())
    def authenticate(self,token):
        match=TOKEN.fullmatch(token) if isinstance(token,str) else None
        if not match:raise IdentityError(401,'AUTHENTICATION_REQUIRED')
        sid,secret=match.groups();rows=self.store.read('SELECT * FROM identity_sessions WHERE id=?',(sid,));s=rows[0] if rows else None
        if not s or not secrets.compare_digest(verifier(secret),s['verifier_hash']) or s['epoch']!=self.identity_epoch or s['revoked'] or sid in self.revoked_session_ids or self.now()>=s['expires_at']:raise IdentityError(401,'SESSION_INVALID_OR_EXPIRED')
        self.store.require_system_user(s['account_id'])
        return dict(account_id=s['account_id'],session_id=sid,expires_at=s['expires_at'])
    def require_device(self,principal,actor,active=True):
        d=self.access_effective.get(actor)
        if not d or d['owner_id']!=principal['account_id']:raise IdentityError(403,'DEVICE_ACCESS_DENIED')
        if actor not in (A,B):raise IdentityError(403,'DEVICE_RUNTIME_NOT_IMPLEMENTED_IN_THIS_FIXTURE')
        if active and not d['active']:raise IdentityError(403,'DEVICE_CONTROL_REVOKED')
        return d
    def identity_me(self,p):
        return dict(scope='SYNTHETIC_ONLY',interface_version=READ_INTERFACE,account_id=p['account_id'],expires_at=p['expires_at'],devices=[dict(device_id=d['device_id'],control_active=bool(d['active']),revision=d['revision']) for d in self.access_effective.values() if d['owner_id']==p['account_id']],configuration=dict(log_retention_days=self.config.log_retention_days,session_ttl_seconds=self.config.session_ttl_seconds,production_default=False),boundaries=dict(identity='LOCAL_FIC_CREDENTIAL_ADAPTER',device_ownership='SERVER_PREPROVISIONED_FIC_NOT_HARDWARE_PROOF',activity_album='NOT_IMPLEMENTED',raw_recording='DISABLED',production_authentication='NOT_ACCEPTED'),maintenance_pending=self.maintenance_pending,safety=dict(pending_reconciliation=self.safety_status()['pending_reconciliation'],journal_fault=self.journal.failed))
    def login(self,body):
        if set(body)!={'scope','account_id','password'} or body['scope']!='SYNTHETIC_ONLY':raise IdentityError(400,'EXACT_SYNTHETIC_LOGIN_REQUIRED')
        with self.lock:return self.store.login(body['account_id'],body['password'],self.identity_epoch,self.now(),self.config)
    def logout(self,p,body):
        if body!={'scope':'SYNTHETIC_ONLY'}:raise IdentityError(400,'EXACT_SYNTHETIC_LOGOUT_REQUIRED')
        self.revoked_session_ids.add(p['session_id']);self.journal.append(dict(kind='identity_session_revoke',session_id=p['session_id'],account_id=p['account_id']));self.sql();return dict(code='SESSION_REVOKED',scope='SYNTHETIC_ONLY')
    def device_policy(self,p,body):
        if set(body)!={'scope','device_id','active','expected_revision'} or body['scope']!='SYNTHETIC_ONLY' or type(body['active']) is not bool or type(body['expected_revision']) is not int:raise IdentityError(400,'EXACT_DEVICE_POLICY_REQUIRED')
        actor=body['device_id'];d=self.require_device(p,actor,active=False)
        if body['expected_revision']!=d['revision']:raise IdentityError(409,'DEVICE_POLICY_REVISION_CHANGED')
        if bool(d['active'])==body['active']:return dict(code='DEVICE_POLICY_UNCHANGED',device_id=actor,active=bool(d['active']),revision=d['revision'])
        updated={**d,'active':int(body['active']),'revision':d['revision']+1}
        if not body['active']:self.access_effective[actor]=updated
        if actor==A:self.nearby_engine.invalidate('ACCOUNT_DEVICE_CONTROL_CHANGED')
        if actor==B:self.nearby_engine.retire();self.display_heads.pop(B,None)
        self.journal.append(dict(kind='identity_device_policy',actor=actor,account_id=p['account_id'],active=body['active'],revision=updated['revision'],at=self.now(),retention_days=self.config.log_retention_days));self.access_effective[actor]=updated;self.sql()
        return dict(code='DEVICE_POLICY_UPDATED',device_id=actor,active=body['active'],revision=updated['revision'])
    def dispatch_authenticated(self,p,request):
        if not isinstance(request,dict) or set(request)!={'domain','event'} or not isinstance(request['event'],dict):raise IdentityError(400,'EXACT_EVENT_ENVELOPE_REQUIRED')
        e=request['event'];actor=e.get('actor');self.require_device(p,actor)
        allowed={'unified_simulation':OWNER_CORE,DOMAIN:EXPRESSION,NEAR_DOMAIN:NEAR_KINDS,RESOURCE_DOMAIN:{'expression_import_draft','expression_edit_barrier'},'local_sqlite':SQL_KINDS}
        if e.get('kind') not in allowed.get(request['domain'],set()):raise IdentityError(403,'OPERATION_NOT_AUTHORIZED')
        if e['kind']=='app_auth' and e.get('principal')!=p['account_id']:raise IdentityError(403,'PRINCIPAL_MUST_MATCH_SESSION')
        if self.journal.failed:raise SafetyJournalError('identity safety unavailable')
        # Audit only access decision. No message ID, resource, token, receipt or payload is persisted here.
        self.store.audit(p['account_id'],e['kind'],actor,'AUTHORIZED_REQUEST',self.now(),self.config.log_retention_days)
        row=super().dispatch(request)
        return dict(scope='SYNTHETIC_ONLY',seq=row['seq'],domain=row['domain'],code=row['code'],payload=row['payload'])
    def view(self,p,actor,route):
        self.require_device(p,actor)
        if route not in (CLOUD,NEAR):raise IdentityError(400,'EXPLICIT_ROUTE_REQUIRED')
        backend=self.backend();near=self.nearby_engine.snapshot();messages=backend['messages'] if route==CLOUD else near['messages'];receipts=backend['receipts'] if route==CLOUD else near['receipts']
        outgoing=[copy.deepcopy(m) for m in messages if m['sender']==actor]
        if route==NEAR and not self.engine.nearby:
            for m in outgoing:m.update(recipient_saved=None,presented=None,status='NEARBY_RECEIPT_UNKNOWN_LINK_UNREACHABLE')
        incoming=[dict(id=m['id'],proposal_id=m['proposal_id'],sender=m['sender'],recipient=m['recipient'],route=route,received=any(r['message_id']==m['id'] and r['actor']==actor and 'RECIPIENT' in r['kind'] for r in receipts),presented=any(r['message_id']==m['id'] and r['actor']==actor and 'PRESENTED' in r['kind'] for r in receipts)) for m in messages if m['recipient']==actor]
        draft=(self.drafts if route==CLOUD else self.nearby_engine.drafts).get(actor);head=self.display_heads.get(actor)
        return dict(scope='SYNTHETIC_ONLY',interface_version=READ_INTERFACE,actor=actor,route=route,draft=copy.deepcopy(draft),outgoing=outgoing,incoming=incoming,display_head=copy.deepcopy(head),editor_context=dict(editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence) if actor==A else None)
    def received_material(self,p,actor,route,mid):
        self.require_device(p,actor)
        if route==NEAR:
            m=self.nearby_engine.messages.get(mid)
            if not m or m['recipient']!=actor or not m['recipient_saved']:raise IdentityError(404,'RECEIVED_MESSAGE_NOT_FOUND')
            return dict(scope='SYNTHETIC_ONLY',route=route,message_id=mid,resource=copy.deepcopy(m['payload']),presented=m['presented'])
        if route!=CLOUD:raise IdentityError(400,'EXPLICIT_ROUTE_REQUIRED')
        with __import__('contextlib').closing(sqlite3.connect(self.store.path,timeout=.25)) as db:
            db.row_factory=sqlite3.Row
            if not db.execute("SELECT 1 FROM receipts WHERE message_id=? AND actor=? AND kind='RECIPIENT_PERSISTED_SIMULATED'",(mid,actor)).fetchone():raise IdentityError(404,'RECEIVED_MESSAGE_NOT_FOUND')
            row,payload=self.store.material(db,mid,actor);return dict(scope='SYNTHETIC_ONLY',route=route,message_id=mid,resource=payload,presented=bool(db.execute("SELECT 1 FROM receipts WHERE message_id=? AND actor=? AND kind='PRESENTED_SIMULATED_NOT_HUMAN_READ'",(mid,actor)).fetchone()))
    def logs(self,p):
        return dict(scope='SYNTHETIC_ONLY',account_id=p['account_id'],retention_days=self.config.log_retention_days,metadata_only=True,events=self.store.read('SELECT action,device_id,result,created_at,expires_at,retention_days FROM identity_audit WHERE account_id=? AND expires_at>? ORDER BY id DESC LIMIT 100',(p['account_id'],self.now())))

class AccountHandler(Handler):
    def extension_get(self,g,p,path,q):return None
    def extension_post(self,g,p,path,body):return None
    def principal(self):
        values=self.headers.get_all('Authorization',[])
        if len(values)!=1 or not values[0].startswith('Bearer '):raise IdentityError(401,'AUTHENTICATION_REQUIRED')
        return self.server.gateway.authenticate(values[0][7:])
    def denied(self,exc):return self.reply(exc.status,dict(error=exc.code,scope='SYNTHETIC_ONLY'))
    def do_GET(self):
        path=urlsplit(self.path).path;g=self.server.gateway
        if path in ('/','/identity-client.js'):
            name,mime=('identity.html','text/html; charset=utf-8') if path=='/' else ('identity-client.js','application/javascript; charset=utf-8')
            return self.reply(200,(ROOT/name).read_bytes(),mime)
        if path=='/health':return self.reply(200,dict(scope='SYNTHETIC_ONLY',interface_version=READ_INTERFACE,production=False))
        try:
            with g.lock:
                p=self.principal();q=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                if any(len(v)!=1 for v in q.values()):raise IdentityError(400,'SINGLE_QUERY_FIELDS_REQUIRED')
                q={k:v[0] for k,v in q.items()}
                if path in ('/api/state','/api/identity/me') and not q:return self.reply(200,g.identity_me(p))
                if path=='/api/identity/logs' and not q:return self.reply(200,g.logs(p))
                if path=='/api/identity/view' and set(q)=={'actor','route'}:return self.reply(200,g.view(p,q['actor'],q['route']))
                if path=='/api/identity/received' and set(q)=={'actor','route','message_id'}:return self.reply(200,g.received_material(p,q['actor'],q['route'],q['message_id']))
                if path=='/expression/draft.svg' and set(q)=={'actor','route'}:
                    if q['route'] not in (CLOUD,NEAR):raise IdentityError(400,'EXPLICIT_ROUTE_REQUIRED')
                    g.require_device(p,q['actor']);return self.reply(200,g.route_draft_svg(q['route'],q['actor']),'image/svg+xml')
                if path in ('/expression/device/'+A+'.svg','/expression/device/'+B+'.svg') and not q:
                    actor=path.split('/')[-1][:-4];g.require_device(p,actor);return self.reply(200,g.receiver_svg(actor),'image/svg+xml')
                if path=='/api/expression/replay' and set(q)=={'actor','route','message_id'}:
                    g.require_device(p,q['actor']);return self.reply(200,g.route_replay(q['route'],q['actor'],q['message_id']))
                extra=self.extension_get(g,p,path,q)
                if extra is not None:return self.reply(*extra)
                return self.reply(404,dict(error='NOT_FOUND'))
        except IdentityError as exc:return self.denied(exc)
        except sqlite3.OperationalError:return self.unavailable()
        except (ValueError,KeyError,TypeError):return self.reply(400,dict(error='INVALID_SYNTHETIC_REQUEST'))
    def do_POST(self):
        if self.headers.get('Origin') not in (None,'http://127.0.0.1:'+str(self.server.server_port)):return self.reply(403,dict(error='LOOPBACK_ORIGIN_REQUIRED'))
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,dict(error='JSON_REQUIRED'))
        try:
            lengths=self.headers.get_all('Content-Length',[])
            if self.headers.get('Transfer-Encoding') or len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit():raise ValueError('single decimal length required')
            size=int(lengths[0])
            if size>65536:return self.reply(413,dict(error='LOCAL_BODY_TOO_LARGE'))
            if size<1:raise ValueError('empty body')
            self.connection.settimeout(2);raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError('incomplete body')
            body=json.loads(raw.decode('utf-8'),object_pairs_hook=unique_object,parse_constant=invalid_constant);require_bounded_depth(body)
            if not isinstance(body,dict):raise ValueError('object required')
            g=self.server.gateway
            with g.lock:
                if self.path=='/api/identity/login':return self.reply(200,g.login(body))
                p=self.principal()
                if self.path=='/api/identity/logout':return self.reply(200,g.logout(p,body))
                if self.path=='/api/identity/device-access':return self.reply(200,g.device_policy(p,body))
                if self.path=='/api/event':return self.reply(200,g.dispatch_authenticated(p,body))
                extra=self.extension_post(g,p,self.path,body)
                if extra is not None:return self.reply(*extra)
                return self.reply(404,dict(error='NOT_FOUND'))
        except IdentityError as exc:return self.denied(exc)
        except sqlite3.OperationalError:return self.unavailable()
        except SafetyJournalError:return self.unavailable(journal=True)
        except socket.timeout:return self.reply(408,dict(error='LOCAL_REQUEST_TIMEOUT'))
        except (ValueError,TypeError,KeyError,UnicodeDecodeError,RecursionError):return self.reply(400,dict(error='INVALID_SYNTHETIC_REQUEST'))

class AccountServer(ThreadingHTTPServer):
    def service_actions(self):
        g=self.gateway;now=g.now()
        if now<self.next_cleanup:return
        self.next_cleanup=now+60
        with g.lock:
            try:g.store.maintenance(now);g.maintenance_pending=False
            except sqlite3.OperationalError:g.maintenance_pending=True

def server(db,port=0,provision=None,config=None,clock=None):
    gateway=AccountGateway(db,config,provision,clock);http=AccountServer(('127.0.0.1',port),AccountHandler);http.gateway=gateway;http.next_cleanup=0;return http
