"""Own actual HTTP+SQLite integration checks. Upstream nine tests not repeated."""
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import argparse,copy,hashlib,json,sqlite3,subprocess,sys,threading,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_software_http import SoftwareHTTPTests,SoftwareRecorded
from test_contacts_http import ContactHTTPTests
from video_sqlite_service import server,SQLitePairingHandler
from video_pairing_service import VERSION
from video_sqlite_repository import SOURCE_SHA
from contact_service import ContactConfig
from runtime_node import discover_node

class SQLiteRecorded(SoftwareRecorded,SQLitePairingHandler):
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if getattr(self.server,'lose_video_ack',False) and isinstance(data,dict) and data.get('interface_version')==VERSION and data.get('result',{}).get('code')=='PAIR_CREATED_FIXTURE' and data.get('code')=='REQUEST_RECORDED':
            self.server.lose_video_ack=False;status=503;data=dict(error='FIC_ACK_WITHHELD_AFTER_SQLITE_COMMIT')
        return super().reply(status,data,mime)

class SQLiteHTTPTests(SoftwareHTTPTests):
    def kwargs(self):
        return dict(config=self.config,contact_config=ContactConfig(256,120),profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8')),software_root=self.db.parent/'FIC-plan-root',software_profile=json.loads((ROOT/'SOFTWARE-LAB-PROFILE.json').read_text(encoding='utf-8')),video_profile=json.loads((ROOT/'PAIRING-VIDEO-SQLITE-PROFILE.json').read_text(encoding='utf-8')),video_root=self.db.parent/'FIC-video-root',explicit_sqlite_candidate=True,clock=lambda:self.clock[0],provision=self.provision)
    def start(self):
        self.http=server(self.db,**self.kwargs());self.http.RequestHandlerClass=SQLiteRecorded;self.http.audit_lock=threading.Lock();self.http.audit_rows=[];self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def setUp(self):
        super().setUp();self.repo_epoch=self.pv_state(self.ta)[1]['repository_epoch']
    def pv_state(self,t):return self.request('/api/pairing-video/state',token=t)
    def pv(self,t,op,fields,rid=None,epoch=None):
        self.seq+=1;return self.request('/api/pairing-video/commands',dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid or 'FIC-SQL-REQ-'+str(self.seq),op=op,fields=dict(fields,expected_repository_epoch=epoch or self.repo_epoch)),t)
    def begin(self,rid=None):
        s,r=self.pv(self.ta,'pair.begin',dict(target_account='FIC-U-B'),rid);self.assertEqual(s,201,r);return r['result']['invite_code']
    def pair(self):
        s,r=self.pv(self.tb,'pair.accept',dict(code=self.begin()));self.assertEqual(s,200,r);return r['result']['pair_id']
    def open_video(self,pair,t=None,rid=None):
        s,r=self.pv(t or self.tb,'video.open',dict(pair_id=pair),rid);self.assertEqual(s,200,r);return r['result']['handle']
    def frame(self,t,handle,second=0):return self.request('/api/pairing-video/frame',dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,handle=handle,second=second,expected_repository_epoch=self.repo_epoch),t)
    def query(self,t,rid):return self.request('/api/pairing-video/request?request_id='+rid,token=t)
    def counts(self):
        with closing(self.http.gateway.video.repo.connect()) as db:return {t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('invites','pairs','links','request_receipts')}

    def test_W01_unified_authority_exact_fields_and_no_side_grants(self):
        self.assertEqual(self.pv_state(None)[0],401)
        for key in ('actor','owner','device_id','eligible','session_id'):self.assertEqual(self.pv(self.ta,'pair.begin',dict(target_account='FIC-U-B',**{key:'FIC-FORGE'}))[0],400)
        self.assertEqual(self.pv(self.ta,'pair.begin',dict(target_account='FIC-U-C'))[0],403);self.assertEqual(self.pv(self.ta,'pair.begin',dict(target_account='FIC-UNKNOWN'))[0],403)
        code=self.begin();self.assertEqual(self.pv(self.tc,'pair.accept',dict(code=code))[0],403);s,r=self.pv(self.tb,'pair.accept',dict(code=code));self.assertEqual(s,200);p=r['result']['pair_id']
        self.assertEqual(self.pv(self.tb,'video.open',dict(pair_id=p))[0],409);self.assertEqual(self.counts()['links'],0);self.assertEqual(self.pv_state(self.tc)[1]['pairs'],[]);self.assertEqual(self.counts_contact()['contact_messages'],0)
        with closing(self.http.gateway.connection()) as db:
            for t in ('album_members','album_expansion_grants','album_extra_grants'):self.assertEqual(db.execute('SELECT count(*) FROM '+t).fetchone()[0],0)
            self.assertFalse({'pairs','links','invites'}&{r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")})

    def test_W02_restart_skip_explicit_rewatch_and_persistent_revoke(self):
        pair=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'),'FIC-SKIP');self.assertEqual(self.counts()['links'],0);h=self.open_video(pair);self.assertEqual(self.frame(self.tb,h)[0],200);old=self.tb;epoch=self.repo_epoch
        self.stop();self.start();self.assertEqual(self.pv_state(old)[0],401);self.ta=self.login('FIC-U-A');self.tb=self.login('FIC-U-B');state=self.pv_state(self.tb)[1]
        self.assertEqual(state['repository_epoch'],epoch);self.assertFalse(state['reset_on_process_restart']);self.assertTrue(state['durability_implemented']);self.assertFalse(state['durability_accepted']);self.assertEqual(state['pairs'][0]['choice'],'SKIP');self.assertEqual(self.counts()['links'],1)
        self.assertEqual(self.frame(self.tb,h)[0],403);self.assertTrue(self.query(self.tb,'FIC-SKIP')[1]['historical_receipt_only']);fresh=self.open_video(pair);self.assertEqual(self.frame(self.tb,fresh)[0],200)
        self.assertEqual(self.pv(self.ta,'pair.revoke',dict(pair_id=pair),'FIC-REVOKE')[0],200);self.assertEqual(self.frame(self.tb,fresh)[0],403)
        self.stop();self.start();self.tb=self.login('FIC-U-B');self.ta=self.login('FIC-U-A');self.assertEqual(self.pv_state(self.tb)[1]['pairs'],[]);self.assertEqual(self.pv(self.tb,'video.open',dict(pair_id=pair))[0],403);self.assertEqual(self.query(self.ta,'FIC-REVOKE')[1]['result']['code'],'PAIR_REVOKED_FIXTURE')

    def test_W03_exact_expiry_and_highwater_survives_failed_transaction_restart(self):
        code=self.begin();pair=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'));h=self.open_video(pair)
        self.clock[0]+=59;self.assertEqual(self.frame(self.tb,h)[0],200);self.clock[0]+=1;self.assertEqual(self.frame(self.tb,h)[0],403)
        self.clock[0]+=60;repo=self.http.gateway.video.repo
        def fail():raise RuntimeError('FIC_SQL_RECEIPT_ABORT')
        repo.before_commit=fail;self.assertEqual(self.pv(self.tb,'pair.accept',dict(code=code),'FIC-TIME-FAIL')[0],503);repo.before_commit=None
        self.assertIsNone(repo.query_request('FIC-U-B','FIC-TIME-FAIL'));self.clock[0]-=120;self.stop();self.start();self.tb=self.login('FIC-U-B');self.assertEqual(self.pv(self.tb,'pair.accept',dict(code=code))[0],403)
        for x in (-1,True,'0',float('nan')):self.assertEqual(self.frame(self.tb,h,x)[0],400)

    def test_W04_accept_failure_atomic_business_and_receipt(self):
        code=self.begin();repo=self.http.gateway.video.repo;before=self.counts()
        def fail():raise RuntimeError('FIC_SQL_COMMIT_CHECKPOINT')
        repo.before_commit=fail;self.assertEqual(self.pv(self.tb,'pair.accept',dict(code=code),'FIC-ATOMIC-FAIL')[0],503);repo.before_commit=None;self.assertEqual(self.counts(),before)
        with closing(repo.connect()) as db:self.assertEqual(db.execute('SELECT used FROM invites').fetchone()[0],0)
        self.assertEqual(self.query(self.tb,'FIC-ATOMIC-FAIL')[1]['code'],'NOT_RECORDED_AT_QUERY');self.assertEqual(self.pv(self.tb,'pair.accept',dict(code=code),'FIC-EXPLICIT-AFTER-FAULT')[0],200)

    def test_W05_concurrent_accept_and_request_identity_conflict(self):
        code=self.begin()
        with ThreadPoolExecutor(2) as pool:r=list(pool.map(lambda rid:self.pv(self.tb,'pair.accept',dict(code=code),rid),('FIC-RACE-1','FIC-RACE-2')))
        self.assertEqual(sorted(x[0] for x in r),[200,403]);self.assertEqual(self.counts()['pairs'],1)
        code=self.begin()
        with ThreadPoolExecutor(3) as pool:r=list(pool.map(lambda _:self.pv(self.tb,'pair.accept',dict(code=code),'FIC-RACE-SAME'),range(3)))
        self.assertEqual([x[0] for x in r],[200]*3);self.assertEqual(len({x[1]['result']['pair_id'] for x in r}),1);self.assertEqual(self.counts()['pairs'],2);self.assertEqual(self.pv(self.tb,'pair.accept',dict(code='FICPAIR1:'+'0'*32),'FIC-RACE-SAME')[0],409)

    def test_W06_lost_ack_historical_query_and_no_persisted_secrets(self):
        code=self.begin('FIC-SECRET-BEGIN');self.http.lose_video_ack=True;self.assertEqual(self.pv(self.tb,'pair.accept',dict(code=code),'FIC-ACK')[0],503);q=self.query(self.tb,'FIC-ACK')[1];self.assertTrue(q['historical_receipt_only']);pair=q['result']['pair_id'];self.assertEqual(self.counts()['pairs'],1)
        self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'));h=self.open_video(pair,rid='FIC-SECRET-OPEN');self.assertEqual(self.frame(self.tb,h)[0],200)
        for rid,op,f,key in [('FIC-SECRET-BEGIN','pair.begin',dict(target_account='FIC-U-B'),'invite_code'),('FIC-SECRET-OPEN','video.open',dict(pair_id=pair),'handle')]:
            t=self.ta if op=='pair.begin' else self.tb;r=self.pv(t,op,f,rid)[1];self.assertTrue(r['historical_receipt_only']);self.assertNotIn(key,r['result']);self.assertTrue(r['result']['secret_material_not_replayed']);self.assertNotIn(key,self.query(t,rid)[1]['result'])
        self.assertEqual(self.query(self.tc,'FIC-ACK')[1]['code'],'NOT_RECORDED_AT_QUERY')
        for p in (self.db.parent/'FIC-video-root').rglob('*'):
            if p.is_file() and p.name!='.writer-lock':
                raw=p.read_bytes()
                for secret in (code,h,self.ta,self.tb,'FIC-PASSWORD-B-ONLY-LOCAL-EXPERIMENT'):self.assertNotIn(secret.encode(),raw)
        # Inspect the one-byte lock only after releasing its Windows range lock.
        self.stop()
        try:self.assertEqual((self.db.parent/'FIC-video-root/.writer-lock').read_bytes(),b'0')
        finally:self.start()

    def test_W07_busy_db_unknown_no_queued_positive_or_false_revoke_success(self):
        pair=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'));h=self.open_video(pair);before=self.counts()
        with closing(sqlite3.connect(self.http.gateway.video.repo.path,timeout=.25)) as lock:
            lock.execute('BEGIN IMMEDIATE')
            self.assertEqual(self.pv(self.ta,'pair.revoke',dict(pair_id=pair),'FIC-BUSY-REVOKE')[0],503);self.assertEqual(self.frame(self.tb,h)[0],503)
            self.assertEqual(self.pv(self.ta,'pair.begin',dict(target_account='FIC-U-B'),'FIC-BUSY-BEGIN')[0],503);lock.rollback()
        self.assertEqual(self.counts(),before);self.assertEqual(self.query(self.ta,'FIC-BUSY-REVOKE')[1]['code'],'NOT_RECORDED_AT_QUERY');self.assertEqual(self.query(self.ta,'FIC-BUSY-BEGIN')[1]['code'],'NOT_RECORDED_AT_QUERY');self.assertEqual(self.frame(self.tb,h)[0],200)
        self.assertEqual(self.pv(self.ta,'pair.revoke',dict(pair_id=pair),'FIC-USER-EXPLICIT-REVOKE')[0],200);self.assertEqual(self.frame(self.tb,h)[0],403)

    def test_W08_qualification_policy_session_revision_per_frame(self):
        p=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=p,choice='SKIP'));h=self.open_video(p);self.assertEqual(self.frame(self.ta,h)[0],403);other=self.login('FIC-U-B');self.assertEqual(self.frame(other,h)[0],403)
        self.pv(self.tb,'video.choose',dict(pair_id=p,choice='PLAY'));self.assertEqual(self.frame(self.tb,h)[0],403);h=self.open_video(p)
        with closing(self.http.gateway.connection()) as db,db:db.execute("UPDATE identity_device_access SET active=0 WHERE owner_id='FIC-U-B'")
        self.assertEqual(self.frame(self.tb,h)[0],200);facts=copy.deepcopy(self.http.gateway.video.facts);self.http.gateway.video.facts.clear();self.assertEqual(self.frame(self.tb,h)[0],403);self.http.gateway.video.facts=facts
        with closing(self.http.gateway.connection()) as db,db:db.execute("DELETE FROM identity_device_access WHERE owner_id='FIC-U-B'")
        self.assertEqual(self.frame(self.tb,h)[0],403);self.assertEqual(self.pv_state(self.tb)[0],403)

    def test_W09_second_writer_profile_and_binding_fail_before_core_change(self):
        kw=self.kwargs();before=self.db.read_bytes();sessions=self.http.gateway.identity_epoch
        with self.assertRaisesRegex(ValueError,'ALREADY_OWNED'):server(self.db,**kw)
        self.assertEqual(self.db.read_bytes(),before);self.assertEqual(self.me(self.ta)['service_epoch'],sessions) if 'service_epoch' in self.me(self.ta) else self.assertEqual(self.pv_state(self.ta)[0],200)
        wrong=copy.deepcopy(kw);wrong['video_profile']['handle_ttl_seconds']=61
        with self.assertRaisesRegex(ValueError,'PROFILE_OR_SCHEMA'):server(self.db,**wrong)
        self.assertEqual(self.db.read_bytes(),before)
        foreign=self.db.parent/'FIC-foreign.sqlite'
        with closing(sqlite3.connect(foreign)) as db,db:db.execute('CREATE TABLE foreign_data(x)')
        raw=foreign.read_bytes()
        with self.assertRaisesRegex(ValueError,'NO_R19_MIGRATION'):server(foreign,**kw)
        self.assertEqual(foreign.read_bytes(),raw)

    def test_W10_async_minimum_DOM_actual_HTTP_with_SQLite(self):
        node=discover_node();r=subprocess.run([node.path,str(ROOT/'pairing-client-check.mjs'),self.url],capture_output=True,text=True,encoding='utf-8',timeout=60);self.assertEqual(r.returncode,0,r.stderr);data=json.loads(r.stdout);self.assertTrue(data['all_pass']);self.assertTrue(data['A08_SQLite_executed']);SQLiteHTTPTests.CLIENT_EVIDENCE=data

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',required=True);a.add_argument('--case');a=a.parse_args();out=Path(a.out).resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('NEW_OUTPUT_OUTSIDE_PACKAGE_REQUIRED')
    out.mkdir(parents=True);names=[n for n in dir(SQLiteHTTPTests) if n.startswith('test_') and (n.startswith('test_W') or any(n.startswith('test_'+s) for s in ('S10','S15','T01','T13','T14'))) and (not a.case or n.startswith('test_'+a.case))]
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(SQLiteHTTPTests(n) for n in names));report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),case_results=[dict(name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,video_repository='A08_SQLITE_ADAPTER_CANDIDATE',durability_implemented=True,durability_accepted=False,A08_SQLite_executed=True,upstream_source_sha256=SOURCE_SHA,completed_upstream_nine_tests_repeated=False,native_browser=False)
    (out/'pairing-sqlite-http-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors),encoding='utf-8')
    if hasattr(SQLiteHTTPTests,'CLIENT_EVIDENCE'):(out/'pairing-client-evidence.json').write_text(json.dumps(SQLiteHTTPTests.CLIENT_EVIDENCE,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles','case_results')}));raise SystemExit(0 if r.wasSuccessful() else 1)
