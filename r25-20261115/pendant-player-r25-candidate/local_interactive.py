"""Loopback HTTP gateway: original RAM model + copied A06 SQLite cloud simulation.

No production server, real identity, real media or physical input. Two state domains
are returned separately, so durable local rows never masquerade as core RAM state.
"""
import copy,json,socket,sqlite3,threading,xml.etree.ElementTree as ET
from pathlib import Path
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from core import UnifiedSim,event,A,B,SCOPE,PROTOCOL,CANDIDATES
from vendor.turntable.model import Simulator as Turntable
from store_compat import StoreCompat as Store
from safety_state import SafetyJournal,SafetyJournalError
from provision_bridge import load_provision
ROOT=Path(__file__).resolve().parent
INTERFACE='pendant-local-http/0.1'
ASSETS=('01_welcome_unbound.svg','02_clock_uncalibrated.svg','03a_disc_playing.svg','03b_disc_stopped.svg','04_bt_priority.svg')

def safe_svg(name,title=None):
    if name not in ASSETS:raise ValueError('unknown asset')
    data=(ROOT/'vendor/a10'/name).read_bytes()
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():raise ValueError('SVG entities forbidden')
    tree=ET.fromstring(data)
    if tree.attrib.get('viewBox')!='0 0 128 128':raise ValueError('unexpected SVG canvas')
    for n in tree.iter():
        tag=n.tag.rsplit('}',1)[-1]
        if tag in ('script','foreignObject','image','use','style'):raise ValueError('active/external SVG not allowed')
        if any(k.lower().startswith('on') or k.rsplit('}',1)[-1]=='href' for k in n.attrib):raise ValueError('active SVG attribute')
        if tag=='text' and name=='03a_disc_playing.svg' and n.attrib.get('y')=='91':n.text=(title or '虚构唱片')[:8]
    return ET.tostring(tree,encoding='utf-8',xml_declaration=True)

class Gateway:
    def __init__(self,db,provision=None):
        self.provision=copy.deepcopy(provision if provision is not None else load_provision())
        self.store=Store(str(db));self.journal=SafetyJournal(db);self.lock=threading.RLock();self.sequence=0;self.last=None;self.reset(startup=True)
    def reset(self,startup=False):
        with self.lock:
            self.engine=UnifiedSim()
            self.engine.devices[A]['record']=Turntable(self.provision['catalog'],copy.deepcopy(self.provision['resources']),bt_timeout_ms=5000,resolve_delay_ms=120)
            self.journal.restore_policy(self.engine)
            self.last=None;self.history=[]
            self.journal.append(dict(kind='reset'))
            try:self.store.reconcile(self.journal.entries)
            except sqlite3.OperationalError:
                if not startup:raise
        return self.snapshot()
    def safety_status(self):
        pending=len(self.journal.entries)-self.store.applied_safety_seq
        return dict(durable_intent_seq=len(self.journal.entries),sqlite_applied_seq=self.store.applied_safety_seq,
                    pending_reconciliation=bool(pending),journal_fault=self.journal.failed,
                    cloud_writes_blocked=bool(pending) or self.journal.failed,
                    message_retry_queue=[],recovery='RECONCILE_STATE_ONLY_NEVER_SEND')
    def sql(self,e=None):
        if self.journal.failed:raise SafetyJournalError('Safety journal fault latched')
        if e is None:return self.store.reconcile(self.journal.entries)
        return self.store.dispatch(e,safety_entries=self.journal.entries,ram_online=self.engine.devices[e['actor']]['online'])
    def record(self,domain,e,code,payload):
        self.sequence+=1
        self.last=dict(seq=self.sequence,domain=domain,event=e,code=code,payload=copy.deepcopy(payload))
        self.history.append(copy.deepcopy(self.last));self.history=self.history[-1000:]
    def backend(self):
        with closing(sqlite3.connect(self.store.path,timeout=0.25)) as db:
            db.row_factory=sqlite3.Row
            result={table:[dict(r) for r in db.execute('SELECT * FROM '+table+' ORDER BY rowid')] for table in ('devices','proposals','messages','receipts')}
        return dict(storage='LOCAL_SQLITE_ACTUAL',**result)
    def snapshot(self):
        with self.lock:
            catalogs={who:[dict(tag=tag,title=x['title'],track=x['track'],descriptor_available=x['asset'] in d['record'].resources) for tag,x in d['record'].catalog.items()] for who,d in self.engine.devices.items()}
            for item in catalogs[A]:
                item['source_uid']=next(x['source_uid'] for x in self.provision['nfc_aliases'] if x['synthetic_tag']==item['tag'])
            return dict(interface_version=INTERFACE,scope=SCOPE,levels=dict(http='ACTUAL_LOCAL_LOOPBACK',business='SYNTHETIC_ONLY',production_server='NOT_CONNECTED',physical_devices='NOT_TESTED'),state=self.engine.snapshot(),backend=self.backend(),safety=self.safety_status(),catalogs=catalogs,last_event=copy.deepcopy(self.last),provision=dict(schema_accepted=True,factory_ready=False,attestations_confirmed=0,audio_bytes_present=False))
    def allowed(self):
        s=self.engine.snapshot()
        return all(d['bound'] and d['local_friends'] and d['grant'] and d['grant']['message'] for d in s['devices'].values()) and s['authority']['message']
    def dispatch(self,request):
        if not isinstance(request,dict) or request.get('domain') not in ('unified_simulation','local_sqlite'):raise ValueError('explicit domain required')
        e=copy.deepcopy(request.get('event'));domain=request['domain']
        if not isinstance(e,dict) or e.get('scope')!=SCOPE or e.get('protocol_version')!=PROTOCOL or e.get('actor') not in (A,B):raise ValueError('versioned fixture envelope required')
        if not isinstance(e.get('kind'),str):raise ValueError('event kind must be a string')
        for field in ('proposal_id','message_id','route','candidate','idempotency_key','digest','challenge','input','uid_fixture'):
            if field in e and not isinstance(e[field],str):raise ValueError('invalid event field type')
        if 'revision' in e and type(e['revision']) is not int:raise ValueError('revision must be an integer')
        with self.lock:
            if domain=='unified_simulation':
                # Core cloud flow is retained as a baseline, but interactive cloud uses SQLite only.
                if e.get('kind')=='message_preview' and e.get('route')=='cloud_simulated':raise ValueError('interactive cloud preview must use local_sqlite domain')
                canonical=e
                if e.get('kind')=='provisioned_nfc_place':
                    match=next((x for x in self.provision['nfc_aliases'] if x['source_uid']==e.get('uid_fixture')),None)
                    if e['actor']!=A or not match:raise ValueError('known A09 fictional UID for actor A required')
                    canonical=event('record',A,command=dict(kind='place',tag=match['synthetic_tag']))
                row=self.engine.dispatch(canonical);code,payload=row['code'],row['payload']
                if canonical is not e:payload={**payload,'nfc_alias_resolution':dict(uid_fixture=e['uid_fixture'],tag=match['synthetic_tag'])}
                try:
                    if e['kind']=='network':
                        self.journal.append(dict(kind='network',actor=e['actor'],online=e['online']));self.sql()
                    if e['kind']=='local_friends' or (e['kind']=='authority_revoke' and code=='AUTHORITY_REVOKED_DEVICES_NOT_YET_SYNCED'):
                        self.journal.append(dict(kind='policy',friends={who:self.engine.devices[who]['local_friends'] for who in (A,B)},authority_message=self.engine.authority['message'],authority_revision=self.engine.authority['revision']))
                        self.sql()
                except (sqlite3.OperationalError,SafetyJournalError):
                    self.record(domain,e,'RAM_APPLIED_STORE_PENDING',dict(ram_code=code,ram_payload=payload,safety=self.safety_status()))
                    raise
            else:
                kind=e.get('kind')
                if kind not in ('message_preview','message_confirm','message_cancel','message_query','deliver','present'):raise ValueError('cloud operation not supported by adapter')
                if kind=='message_cancel':
                    if not e.get('proposal_id'):raise ValueError('proposal ID required')
                    try:
                        self.journal.append(dict(kind='cancel',actor=e['actor'],proposal_id=e['proposal_id']))
                        r=self.sql(e);code,payload=r['code'],r['payload']
                    except (sqlite3.OperationalError,SafetyJournalError):
                        self.record(domain,e,'CANCEL_INTENT_PENDING',dict(safety=self.safety_status()));raise
                elif not self.allowed():code,payload='FRIEND_PERMISSION_DENIED',{}
                elif kind=='message_query' and not self.engine.devices[e['actor']]['online']:code,payload='QUERY_OFFLINE_UNKNOWN',{}
                else:
                    adapted=copy.deepcopy(e)
                    if kind=='message_preview':
                        c=CANDIDATES.get(e.get('candidate'))
                        if c is None or c['recipient']==e['actor']:raise ValueError('fixed fictional candidate required')
                        adapted.update(recipient=c['recipient'],content=c['text'])
                    elif kind=='message_confirm':
                        adapted['fixture_confirmation']='FIC-PHYSICAL-EVENT-NOT-REAL-PROOF' if e.get('input')=='physical_button' else None
                    r=self.sql(adapted);code,payload=r['code'],r['payload']
            self.record(domain,e,code,payload)
            return {**self.last,'state':self.engine.snapshot(),'backend':self.backend(),'safety':self.safety_status()}
    def asset(self,who):
        with self.lock:
            d=self.engine.devices[who];r=d['record'].snapshot()
            if r['connection_id']:return safe_svg('04_bt_priority.svg')
            if r['playing_track_simulated']:return safe_svg('03a_disc_playing.svg',r['display']['title'])
            if d['screen']=='PUBLIC_CLOCK':return safe_svg('02_clock_uncalibrated.svg')
            if not d['bound'] and d['screen']=='PUBLIC_WELCOME' and not r['presence_simulated']:return safe_svg('01_welcome_unbound.svg')
            return safe_svg('03b_disc_stopped.svg')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
    def unavailable(self,journal=False):
        data=dict(error='LOCAL_SAFETY_UNAVAILABLE' if journal else 'LOCAL_STORE_UNAVAILABLE')
        safety=self.server.gateway.safety_status()
        if safety['pending_reconciliation'] or safety['journal_fault']:data['safety']=safety
        return self.reply(503,data)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/state':
            try:return self.reply(200,self.server.gateway.snapshot())
            except sqlite3.OperationalError:return self.unavailable()
        if path=='/api/trace':return self.reply(200,self.server.gateway.history)
        if path=='/':return self.reply(200,(ROOT/'interactive.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/interactive-client.js':return self.reply(200,(ROOT/'interactive-client.js').read_bytes(),'application/javascript; charset=utf-8')
        if path=='/receipt-selection.js':return self.reply(200,(ROOT/'receipt-selection.js').read_bytes(),'application/javascript; charset=utf-8')
        if path=='/a08-controller.js':return self.reply(200,(ROOT/'references/a08-event/interactive-engine.js').read_bytes(),'application/javascript; charset=utf-8')
        if path in ('/assets/'+A+'.svg','/assets/'+B+'.svg'):return self.reply(200,self.server.gateway.asset(path.split('/')[-1][:-4]),'image/svg+xml')
        return self.reply(404,dict(error='NOT_FOUND'))
    def do_POST(self):
        origin=self.headers.get('Origin')
        if origin and origin!='http://127.0.0.1:'+str(self.server.server_port):return self.reply(403,dict(error='LOOPBACK_ORIGIN_REQUIRED'))
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,dict(error='JSON_REQUIRED'))
        try:
            lengths=self.headers.get_all('Content-Length',[])
            if self.headers.get('Transfer-Encoding') or len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit():raise ValueError('one decimal Content-Length required')
            size=int(lengths[0])
            if size>65536:return self.reply(413,dict(error='LOCAL_BODY_TOO_LARGE'))
            if size<1:raise ValueError('empty body')
            self.connection.settimeout(getattr(self.server,'body_timeout_seconds',2))
            raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError('incomplete body')
            request=json.loads(raw.decode('utf-8'),object_pairs_hook=unique_object,parse_constant=invalid_constant)
            require_bounded_depth(request)
            if self.path=='/api/event':return self.reply(200,self.server.gateway.dispatch(request))
            if self.path=='/api/reset':return self.reply(200,self.server.gateway.reset())
            return self.reply(404,dict(error='NOT_FOUND'))
        except (ValueError,TypeError,KeyError,UnicodeDecodeError,RecursionError):return self.reply(400,dict(error='INVALID_SYNTHETIC_REQUEST'))
        except socket.timeout:return self.reply(408,dict(error='LOCAL_REQUEST_TIMEOUT'))
        except sqlite3.OperationalError:return self.unavailable()
        except SafetyJournalError:return self.unavailable(journal=True)

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result

def invalid_constant(value):raise ValueError('non-JSON constant')

def require_bounded_depth(value):
    stack=[(value,0)]
    while stack:
        current,depth=stack.pop()
        if depth>32:raise ValueError('local nesting limit')
        if isinstance(current,dict):stack.extend((v,depth+1) for v in current.values())
        elif isinstance(current,list):stack.extend((v,depth+1) for v in current)

def server(db,port=0,provision=None):
    gateway=Gateway(db,provision)
    http=ThreadingHTTPServer(('127.0.0.1',port),Handler);http.gateway=gateway;return http
