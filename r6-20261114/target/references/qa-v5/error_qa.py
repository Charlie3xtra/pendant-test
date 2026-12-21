"""Raw HTTP errors, idempotent previews, cancellation and actual SQLite lock recovery."""
import argparse,copy,datetime as dt,hashlib,http.client,json,sqlite3,sys,time
from pathlib import Path
from urllib.parse import urlsplit
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from http_qa import Fixture,A,B,SCOPE,VERSION,OWN,require,equal,sha

def raw(f,body,content_type='application/json'):
    parsed=urlsplit(f.url);require(parsed.hostname=='127.0.0.1','owned loopback only')
    conn=http.client.HTTPConnection('127.0.0.1',parsed.port,timeout=9);began=time.monotonic()
    try:
        conn.request('POST','/api/event',body=body,headers={'Content-Type':content_type})
        response=conn.getresponse();data=response.read();ctype=response.getheader('Content-Type','')
        try:payload=json.loads(data)
        except (ValueError,UnicodeError):payload=data.decode('utf-8',errors='replace')
        result={'status':response.status,'content_type':ctype,'response':payload,'elapsed_s':time.monotonic()-began}
    except Exception as exc:result={'status':None,'transport_error':type(exc).__name__,'message':str(exc),'elapsed_s':time.monotonic()-began}
    finally:conn.close()
    f.calls.append({'raw_body_bytes':len(body),'raw_body_sha256':hashlib.sha256(body).hexdigest(),'content_type':content_type,**copy.deepcopy(result)})
    return result
def encoded(kind,domain='local_sqlite',actor=A,**kw):
    return json.dumps({'domain':domain,'event':{'scope':SCOPE,'protocol_version':VERSION,'actor':actor,'kind':kind,**kw}}).encode('utf-8')
def structured_rejection(result):
    data=result.get('response');status=result.get('status')
    return isinstance(data,dict) and ((isinstance(status,int) and 400<=status<600 and ('error' in data or 'code' in data)) or (status==200 and any(w in str(data.get('code','')).upper() for w in ('BUSY','LOCKED','ERROR'))))

def e01(f):
    cases=[b'{',b'null',b'[]',b'"FIC-invalid-root"',b'{"domain":"local_sqlite","event":null}',b'\xff\xfe\xff']
    rows=[]
    for body in cases:
        r=raw(f,body);rows.append(r);require(structured_rejection(r),'malformed JSON must receive bounded structured rejection')
    equal(f.counts(),(0,0,0),'malformed requests no message side effects')
    equal(f.send('boot')['code'],'OFFLINE_PUBLIC_WELCOME','service healthy after malformed requests')
    return {'rejections':rows}
def e02(f):
    oversized=b'{"FIC-padding":"'+b'x'*70000+b'"}'
    r=raw(f,oversized);require(structured_rejection(r),'oversized JSON must return structured 4xx/explicit error')
    wrong=raw(f,b'{}','text/plain');require(structured_rejection(wrong),'wrong content type rejected')
    equal(f.counts(),(0,0,0),'size/type rejection no state effects');equal(f.send('clock')['code'],'PUBLIC_CLOCK_SIMULATED','service recovers after bad requests')
    return {'oversized':r,'wrong_type':wrong}
def e03(f):
    f.ready();first=f.preview('FIC-V5-REPEAT');again=f.preview('FIC-V5-REPEAT')
    for key in ('proposal_id','revision','digest','challenge','expires_ms','recipient','content'):
        equal(again[key],first[key],'idempotent preview '+key)
    equal(len(f.state()['backend']['proposals']),1,'one persistent proposal')
    return {'proposal_id':first['proposal_id'],'expiry_not_renewed':True,'critical_fields_unchanged':True}
def e04(f):
    f.ready();p=f.preview('FIC-V5-BUSY-CONFIRM');fields={k:p[k] for k in ('proposal_id','revision','digest','challenge')}
    lock=sqlite3.connect(f.db,timeout=2)
    try:
        lock.execute('BEGIN IMMEDIATE')
        busy=raw(f,encoded('message_confirm',input='physical_button',**fields))
    finally:lock.rollback();lock.close()
    empty=f.counts();retry=f.confirm(p);mid=retry['payload'].get('message_id');duplicate=f.confirm(p)
    recovery=empty==(0,0,0) and retry['code']=='COMMITTED_SIMULATED' and duplicate['code']=='QUERY_ORIGINAL_ONLY' and duplicate['payload'].get('message_id')==mid and f.counts()==(1,0,0)
    detail={'busy_response':busy,'structured_busy_error':structured_rejection(busy),'counts_before_retry':empty,'manual_retry_same_proposal_code':retry['code'],'recovery_exactly_once':recovery}
    require(recovery,'releasing actual SQLite lock must allow one same-proposal manual retry')
    if not structured_rejection(busy):raise ProbeFailure('FAIL_HTTP_BUSY_BOUNDARY','SQLite busy escaped as connection loss instead of structured response',detail)
    return detail
def e05(f):
    f.ready();p=f.preview('FIC-V5-BUSY-OFFLINE');lock=sqlite3.connect(f.db,timeout=2)
    try:
        lock.execute('BEGIN IMMEDIATE')
        offline=raw(f,encoded('network','unified_simulation',online=False))
        intermediate=f.state()
    finally:lock.rollback();lock.close()
    ram_online=intermediate['state']['devices'][A]['online'];sql_online=next(d['online'] for d in intermediate['backend']['devices'] if d['actor']==A)
    confirmed=f.confirm(p);counts=f.counts();offline_commit=(not ram_online and counts[0]>0)
    detail={'offline_request':offline,'ram_online_after_request':ram_online,'sqlite_online_after_request':sql_online,'confirmation_code_after_lock_release':confirmed['code'],'counts_after_confirmation':counts,'offline_sql_commit':offline_commit,'intermediate_state':intermediate}
    if offline_commit:
        raise ProbeFailure('FAIL_P1_OFFLINE_SQL_COMMIT','RAM device is offline, but stale SQLite network state permits a cloud-simulated commit',detail)
    require(not (not ram_online and confirmed['code']=='COMMITTED_SIMULATED'),'offline cloud commit must remain blocked')
    f.send('network',online=True)
    if counts[0]==0:
        old=f.confirm(p)
        detail['old_preview_after_reconnect_code']=old['code']
        if not ram_online and old['code']=='COMMITTED_SIMULATED':
            raise ProbeFailure('FAIL_STALE_PREVIEW_AFTER_BUSY_RECONNECT','Offline submission is blocked, but the old preview revives after reconnect despite the local experiment',detail)
        equal(f.counts()[0],0,'old preview must not revive after an applied offline edge')
        fresh=f.preview('FIC-V5-AFTER-BUSY');r=f.confirm(fresh);equal(r['code'],'COMMITTED_SIMULATED','fresh manual send after recovery')
    equal(f.counts()[0],1,'recovery has exactly one explicit commit')
    return detail
def e06(f):
    f.ready();p=f.preview('FIC-V5-CANCEL');status,row=f.request('/api/event',{'domain':'local_sqlite','event':{'scope':SCOPE,'protocol_version':VERSION,'kind':'message_cancel','actor':A,'proposal_id':p['proposal_id']}})
    if status==400 and 'not supported' in str(row).lower():raise CapabilityGap('local_sqlite message_cancel not exposed yet',{'http_status':status,'response':row})
    equal(status,200,'cancel HTTP accepted');require('CANCEL' in row['code'] and 'ALREADY' not in row['code'],'cancel terminal state')
    retry=f.preview('FIC-V5-CANCEL');equal(retry['proposal_id'],p['proposal_id'],'repeat preview keeps original cancelled ID');require(str(retry.get('state','')).upper()!='PREVIEW','cancelled proposal not resurrected')
    r=f.confirm(p);require(r['code']!='COMMITTED_SIMULATED','cancelled proposal cannot commit');equal(f.counts()[0],0,'cancel side effects empty')
    return {'cancel_code':row['code'],'confirm_code':r['code'],'idempotent_cancelled_state':retry.get('state')}

class ProbeFailure(AssertionError):
    def __init__(self,status,message,detail):super().__init__(message);self.status=status;self.detail=detail
class CapabilityGap(RuntimeError):
    def __init__(self,message,detail):super().__init__(message);self.detail=detail
CASES=[('E01','malformed JSON and healthy recovery',e01),('E02','oversized/wrong content-type requests',e02),('E03','repeated preview consistency',e03),('E04','SQLite busy confirm: structured response and exactly-once recovery',e04),('E05','SQLite busy network mirror: offline cloud gate',e05),('E06','cancelled preview cannot resurrect or commit',e06)]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--target',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--case',choices=[r[0] for r in CASES]);a=parser.parse_args();target=a.target.resolve();out=a.out.resolve();require(OWN in out.parents and not out.exists(),'new QA v5 output only');out.mkdir(parents=True)
    names=['local_interactive.py','vendor/a06_localhttp/service.py','interactive-interface.json','interactive-client.js','core.py'];names += [n for n in ('store_compat.py','receipt-selection.js') if (target/n).is_file()];before={n:sha(target/n) for n in names};rows=[]
    for ident,title,fn in CASES:
        if a.case and a.case!=ident:continue
        f=None;detail={}
        try:f=Fixture(target,out.name+'-'+ident);detail=fn(f);status,reason='PASS_ACTUAL_LOCAL_HTTP','assertions satisfied'
        except ProbeFailure as exc:status,reason,detail=exc.status,str(exc),exc.detail
        except CapabilityGap as exc:status,reason,detail='NOT_EXECUTED_CAPABILITY_GAP',str(exc),exc.detail
        except Exception as exc:status,reason='ERROR_OR_FAILURE',repr(exc)
        finally:
            if f:f.stop()
        rows.append({'id':ident,'title':title,'status':status,'reason':reason,'detail':detail,'calls':f.calls if f else [],'db':str(f.db) if f else None,'process_lifecycles':f.restarts if f else []});print(ident+' '+status+': '+reason,flush=True)
    after={n:sha(target/n) for n in names};result={'scope':SCOPE,'at_shanghai':dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(),'source_hashes_before':before,'source_hashes_after':after,'source_stable':before==after,'results':rows,'network':'OWN_EPHEMERAL_127_0_0_1_ONLY','sqlite_lock':'Actual BEGIN IMMEDIATE on owned fictional DB only','production_or_credentials':'NOT_ACCESSED','browser':'NOT_EXECUTED'}
    (out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'summary':{s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})},'source_stable':before==after},ensure_ascii=False))
    return 1 if before!=after or any(r['status'].startswith(('FAIL','ERROR')) for r in rows) else 0
if __name__=='__main__':raise SystemExit(main())
