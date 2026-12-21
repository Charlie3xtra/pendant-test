"""Independent real loopback HTTP/SQLite tests. No existing service is contacted."""
import argparse,concurrent.futures,copy,datetime as dt,hashlib,json,os,queue,sqlite3,subprocess,sys,threading,time
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
sys.dont_write_bytecode=True
OWN=Path(__file__).resolve().parent;WORKSPACE=OWN.parents[1];SCRATCH=WORKSPACE/'work/v5'
A,B='FIC-D-A','FIC-D-B';SCOPE='SYNTHETIC_ONLY';VERSION='pendant-sim/0.1'
NODE=Path(os.environ.get('QA_PENDANT_NODE',r'C:/Users/Charlie/AppData/Local/Programs/DeepSeek Harness/resources/runtime/primary-runtime/dependencies/node/bin/node.exe'))

def require(x,label):
    if not x:raise AssertionError(label)
def equal(a,b,label):require(a==b,f'{label}: expected {b!r}, got {a!r}')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Fixture:
    def __init__(self,target,name):
        self.target=target;self.db=SCRATCH/name/'FIC.sqlite';require(not self.db.exists(),'fresh QA database path required');self.calls=[];self.restarts=[];self.process=None;self.start()
    def start(self):
        args=[sys.executable,'-B',str(OWN/'serve_fixture.py'),'--target',str(self.target),'--db',str(self.db),'--fixture',str(SCRATCH/'FIC-provision.json')]
        self.process=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        line=queue.Queue();threading.Thread(target=lambda:line.put(self.process.stdout.readline()),daemon=True).start()
        try:raw=line.get(timeout=12)
        except queue.Empty:self.stop(force=True);raise RuntimeError('owned loopback fixture startup timeout')
        if not raw:
            error=self.process.stderr.read(3000);self.stop(force=True);raise RuntimeError('owned fixture failed: '+error)
        info=json.loads(raw);require(info['url'].startswith('http://127.0.0.1:'),'owned loopback only');self.url=info['url'];self.pid=info['pid'];self.restarts.append(info)
    def stop(self,force=False):
        if self.process is None:return
        if self.process.poll() is None:
            if force:self.process.terminate()
            else:
                try:self.process.stdin.write('STOP\n');self.process.stdin.flush()
                except (BrokenPipeError,OSError):pass
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)
        self.process=None
    def restart(self):self.stop();self.start()
    def request(self,path='/api/state',body=None,headers=None,method=None):
        require(path.startswith('/') and not path.startswith('//'),'relative path only')
        data=None if body is None else json.dumps(body,ensure_ascii=False).encode('utf-8')
        h={'Content-Type':'application/json'} if body is not None else {}
        h.update(headers or {});req=Request(self.url+path,data=data,headers=h,method=method)
        entry={'url':self.url+path,'body':copy.deepcopy(body)}
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=5) as r:
                raw=r.read();status=r.status;ctype=r.headers.get('Content-Type','')
        except HTTPError as exc:raw=exc.read();status=exc.code;ctype=exc.headers.get('Content-Type','')
        response=json.loads(raw) if 'application/json' in ctype else raw.decode('utf-8')
        entry.update(status=status,response=response);self.calls.append(entry);return status,response
    def send(self,kind,actor=A,domain='unified_simulation',**kw):
        status,row=self.request('/api/event',{'domain':domain,'event':{'scope':SCOPE,'protocol_version':VERSION,'actor':actor,'kind':kind,**kw}})
        equal(status,200,'HTTP event status');return row
    def state(self):status,row=self.request();equal(status,200,'state HTTP');return row
    def ready(self):
        for actor in (A,B):
            self.send('app_auth',actor,principal='FIC-U-'+actor[-1]);p=self.send('pair_begin',actor)['payload'];self.send('pair_confirm',actor,input='physical_button',challenge=p['challenge']);self.send('network',actor,online=True);self.send('sync',actor)
        self.send('nearby',peer=B,reachable=True)
    def preview(self,key='FIC-QA-KEY'):
        r=self.send('message_preview',domain='local_sqlite',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO',idempotency_key=key)
        require('proposal_id' in r['payload'],'real HTTP preview has ID');return r['payload']
    def confirm(self,p,**kw):
        values={k:p[k] for k in ('proposal_id','revision','digest','challenge')};values.update(input='physical_button',**kw);return self.send('message_confirm',domain='local_sqlite',**values)
    def counts(self):s=self.state();return len(s['backend']['messages']),len(s['backend']['receipts']),len(s['state']['messages'])

def h01(f):
    s=f.state();equal(s['levels']['http'],'ACTUAL_LOCAL_LOOPBACK','actual transport label');require(not s['state']['devices'][A]['bound'],'fresh RAM unbound')
    equal(f.send('boot')['code'],'OFFLINE_PUBLIC_WELCOME','unbound welcome')
    equal(f.send('private_video',choice='play')['code'],'APP_IDENTITY_AND_BINDING_REQUIRED','private video gate')
    equal(f.send('message_preview',domain='local_sqlite',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO',idempotency_key='FIC-PREAUTH')['code'],'FRIEND_PERMISSION_DENIED','unbound SQL gate')
    equal(f.counts(),(0,0,0),'no preauth side effect')

def h02(f):
    f.ready();p=f.preview();mid=f.confirm(p)['payload']['message_id'];equal(f.counts(),(1,0,0),'server saved only')
    equal(f.send('present',B,'local_sqlite',message_id=mid)['code'],'NOT_RECEIVED','cannot display before receive')
    equal(f.send('deliver',A,'local_sqlite',message_id=mid)['code'],'MESSAGE_NOT_FOUND','wrong recipient')
    equal(f.send('deliver',B,'local_sqlite',message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED','device received');equal(f.counts(),(1,1,0),'one receipt')
    equal(f.send('deliver',B,'local_sqlite',message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED','duplicate receive')
    equal(f.send('present',B,'local_sqlite',message_id=mid)['code'],'PRESENTED_SIMULATED_NOT_HUMAN_READ','device display');equal(f.counts(),(1,2,0),'three separate layers')
    equal(f.send('present',B,'local_sqlite',message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED','duplicate display')
    equal(f.confirm(p)['code'],'QUERY_ORIGINAL_ONLY','duplicate confirmation');equal(f.counts(),(1,2,0),'no duplicate side effect')

def h03(f):
    f.ready();p=f.preview();mid=f.confirm(p)['payload']['message_id'];f.send('deliver',B,'local_sqlite',message_id=mid);f.send('present',B,'local_sqlite',message_id=mid)
    old_pid=f.pid;f.restart();require(f.pid!=old_pid,'real child process restart');equal(f.counts(),(1,2,0),'SQLite survives actual process restart')
    require(not f.state()['state']['devices'][A]['bound'],'restart resets RAM binding')
    equal(f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'FRIEND_PERMISSION_DENIED','no query action before reestablished fixture permissions')
    f.ready();q=f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id']);equal(q['payload']['message_id'],mid,'original durable ID')
    equal(f.confirm(p)['code'],'QUERY_ORIGINAL_ONLY','restart must not resubmit');equal(f.send('deliver',B,'local_sqlite',message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED','durable duplicate receipt');equal(f.counts(),(1,2,0),'durable exact counts')

def h04(f):
    f.ready();p=f.preview();mid=f.confirm(p)['payload']['message_id'];f.send('deliver',B,'local_sqlite',message_id=mid)
    f.send('authority_revoke',peer=B)
    equal(f.send('present',B,'local_sqlite',message_id=mid)['code'],'FRIEND_PERMISSION_DENIED','current withdrawal blocks display')
    equal(f.counts(),(1,1,0),'denied display has no receipt')
    equal(f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'FRIEND_PERMISSION_DENIED','query action respects current gate')
    f.send('sync',B);equal(f.send('encounter',peer=B,round_id='FIC-QA-R')['code'],'FRIEND_PERMISSION_DENIED','synced friend withdrawal stops interaction')

def h05(f):
    f.ready();f.send('network',online=False)
    r=f.send('message_preview',domain='local_sqlite',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO',idempotency_key='FIC-OFFLINE');equal(r['code'],'OFFLINE_NOT_QUEUED','offline SQL preview rejected');equal(f.state()['backend']['proposals'],[],'no offline proposal queue')
    f.send('network',online=True);p=f.preview('FIC-ONLINE');f.send('network',online=False);f.send('network',online=True);equal(f.confirm(p)['code'],'NEW_PREVIEW_REQUIRED','explicit reconnect experiment');equal(f.counts(),(0,0,0),'no auto resend')
    f.send('network',online=False);p=f.send('message_preview',route='nearby_ble_simulated',candidate='FIC-CANDIDATE-HELLO')['payload'];mid=f.send('message_confirm',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')})['payload']['message_id'];f.send('deliver',B,message_id=mid)
    s=f.state();equal(len(s['backend']['messages']),0,'BLE creates no SQLite cloud message');equal(len(s['state']['devices'][B]['inbox']),1,'BLE receipt only in RAM domain')

def h06(f):
    f.ready();p=f.preview('FIC-CONCURRENT');again=f.preview('FIC-CONCURRENT');equal(again['proposal_id'],p['proposal_id'],'same idempotency key original preview')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(lambda _:f.confirm(p),range(4)))
    equal(sum(r['code']=='COMMITTED_SIMULATED' for r in rows),1,'one concurrent commit');equal(sum(r['code']=='QUERY_ORIGINAL_ONLY' for r in rows),3,'three duplicate confirmations query original');equal(len({r['payload']['message_id'] for r in rows}),1,'same message across concurrent calls');equal(f.counts(),(1,0,0),'one actual SQLite row')

def h07(f):
    f.ready();p=f.preview();mid=f.confirm(p)['payload']['message_id'];f.send('network',B,online=False)
    equal(f.send('deliver',B,'local_sqlite',message_id=mid)['code'],'RECIPIENT_OFFLINE_COMMITTED_ONLY','recipient offline after commit')
    f.send('network',online=False);f.send('network',B,online=True);equal(f.send('deliver',B,'local_sqlite',message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED','committed delivery does not require sender online')
    equal(f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'QUERY_OFFLINE_UNKNOWN','sender query offline honest unknown')
    f.send('network',online=True);equal(f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['payload']['message_id'],mid,'same committed result');equal(f.counts(),(1,1,0),'no sender requeue')

def h08(f):
    equal(f.request('/api/reset',{},headers={'Origin':'https://example.invalid'})[0],403,'foreign origin write denied')
    equal(f.request('/api/event',{'domain':'local_sqlite','event':{'kind':'message_preview'}})[0],400,'unversioned denied')
    equal(f.request('/core.py')[0],404,'source files not served')
    equal(f.request('/api/event',{'domain':'unified_simulation','event':{'scope':SCOPE,'protocol_version':VERSION,'actor':A,'kind':'message_preview','route':'cloud_simulated','candidate':'FIC-CANDIDATE-HELLO'}})[0],400,'no duplicate core cloud path')
    equal(f.counts(),(0,0,0),'bad requests no business side effect')

def h09(f):
    f.ready();p=f.preview('FIC-POLICY-BEFORE')
    f.send('local_friends',B,enabled=False)
    equal(f.confirm(p)['code'],'FRIEND_PERMISSION_DENIED','known local withdrawal blocks pending confirmation');equal(f.counts(),(0,0,0),'withdrawn confirmation no commit')
    f.send('local_friends',B,enabled=True)
    equal(f.confirm(p)['code'],'POLICY_CHANGED_NEW_PREVIEW_REQUIRED','old SQL policy revision does not regain confirmation eligibility')
    fresh=f.preview('FIC-POLICY-AFTER');equal(f.confirm(fresh)['code'],'COMMITTED_SIMULATED','fresh fixture preview after policy change');equal(f.counts(),(1,0,0),'one fresh commit only')

CASES=[('H01','preauth and public/offline gates',h01),('H02','three receipt layers and duplicate callbacks',h02),('H03','actual process restart and durable dedup',h03),('H04','withdrawal before display and sync',h04),('H05','no offline cloud queue and independent BLE',h05),('H06','four concurrent confirmations one commit',h06),('H07','committed recipient-offline delivery',h07),('H08','loopback request and domain boundaries',h08),('H09','pending confirmation and policy revision change',h09)]

def main():
    p=argparse.ArgumentParser();p.add_argument('--target',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--case',choices=[r[0] for r in CASES]);args=p.parse_args();target=args.target.resolve();out=args.out.resolve()
    require(OWN in out.parents and not out.exists(),'new QA v4 output required');out.mkdir(parents=True)
    reference=json.loads((OWN/'evidence/source-stability-before.json').read_text(encoding='utf-8'));before={n:sha(target/n) for n in reference['hashes']};require(before==reference['hashes'],'relevant target files changed during preparation; capture a new stable version before testing')
    results=[]
    for ident,title,fn in CASES:
        if args.case and ident!=args.case:continue
        f=None
        try:f=Fixture(target,out.name+'-'+ident);fn(f);status,reason='PASS_ACTUAL_LOOPBACK_HTTP','assertions satisfied'
        except Exception as exc:status,reason='FAIL_ACTUAL_LOOPBACK_HTTP',repr(exc)
        finally:
            if f:f.stop()
        integrity=None
        if f and f.db.exists():
            with sqlite3.connect(f.db) as db:integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        row={'id':ident,'title':title,'status':status,'reason':reason,'calls':f.calls if f else [],'process_lifecycles':f.restarts if f else [],'sqlite_integrity':integrity,'db':str(f.db) if f else None};results.append(row);print(ident+' '+status+': '+reason,flush=True)
    after={n:sha(target/n) for n in before}
    result={'scope':SCOPE,'level':'ACTUAL_OWNED_127_0_0_1_HTTP_AND_SQLITE_FICTIONAL_BUSINESS','at_shanghai':dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(),'target':str(target),'results':results,'source_hashes_before':before,'source_hashes_after':after,'source_stable':before==after,'production_authentication':'NOT_VERIFIED','production_server':'NOT_CONTACTED','real_device':'NOT_TESTED','ssh':'NOT_USED_OR_READ','browser':'NOT_EXECUTED'}
    (out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':sum(r['status'].startswith('PASS') for r in results),'total':len(results),'source_stable':before==after},ensure_ascii=False))
    return 1 if before!=after or any(r['status'].startswith('FAIL') for r in results) else 0
if __name__=='__main__':raise SystemExit(main())
