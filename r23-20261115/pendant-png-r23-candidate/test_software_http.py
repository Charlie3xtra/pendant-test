"""Actual loopback tests of the authenticated A03/A05 adapters and r17 contract."""
from pathlib import Path
from contextlib import closing
import argparse,hashlib,json,shutil,socket,sqlite3,subprocess,sys,threading,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from software_service import server,SoftwareHandler
from software_bridge import VERSION,NOTICE,NOTICE_SHA,SCOPES
from contact_service import ContactConfig
from test_contacts_http import ContactHTTPTests,RecordedHandler
from runtime_node import discover_node

class SoftwareRecorded(RecordedHandler,SoftwareHandler):
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if getattr(self.server,'lose_lab_ack',False) and isinstance(data,dict) and data.get('interface_version')==VERSION and data.get('code')=='REQUEST_RECORDED' and data.get('result',{}).get('code')=='RETENTION_PLAN_REGISTERED':
            self.server.lose_lab_ack=False;status=503;data=dict(error='FIC_LAB_ACK_WITHHELD_AFTER_ACTUAL_COMMIT')
        return super().reply(status,data,mime)

class SoftwareHTTPTests(ContactHTTPTests):
    def setUp(self):
        try:super().setUp()
        except BaseException:
            if hasattr(self,'http'):self.stop()
            raise
    def start(self):
        self.http=server(self.db,config=self.config,contact_config=ContactConfig(256,120),profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8')),software_root=self.db.parent/'FIC-plan-root',software_profile=json.loads((ROOT/'SOFTWARE-LAB-PROFILE.json').read_text(encoding='utf-8')),clock=lambda:self.clock[0],provision=self.provision)
        self.http.RequestHandlerClass=SoftwareRecorded;self.http.audit_lock=threading.Lock();self.http.audit_rows=[];self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)

    def lab(self,op,fields,token=None,rid=None):
        self.seq+=1
        return self.request('/api/software/commands',dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid or 'FIC-LAB-'+str(self.seq),op=op,fields=fields),token or self.ta)

    def state_lab(self,t=None):return self.request('/api/software/state',token=t or self.ta)
    def consent(self,t=None,rid=None,scopes=None):
        s,r=self.lab('retention.consent.synthetic',dict(notice_id=NOTICE,notice_sha256=NOTICE_SHA,scopes=sorted(SCOPES) if scopes is None else scopes,confirmed=True,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY'),t,rid)
        self.assertEqual(s,200,r);return r['result']
    def register(self,recording='FIC-RECORDING-1',days=14,epoch=1,t=None,rid=None):return self.lab('retention.register.plan',dict(recording_id=recording,retention_days=days,consent_epoch=epoch),t,rid)
    def check_asset(self,asset,t=None):return self.lab('retention.check',dict(asset_id=asset),t)
    def counts_lab(self):
        with self.http.gateway.software.open() as r:return {n:r.db.execute('SELECT count(*) FROM '+n).fetchone()[0] for n in ('grants','assets','copies','software_requests')}
    def voice(self,fixture='FIC-VOICE-HELLO',**kw):return self.lab('voice.candidate.synthetic',dict(fixture_id=fixture,client_context_id='FIC-VOICE-CONTEXT',client_edit_generation=1),**kw)

    def test_T01_auth_qualification_and_exact_own_routes(self):
        self.assertEqual(self.request('/api/software/state')[0],401);self.assertEqual(self.request('/api/software/state?owner=FIC-U-A',token=self.tb)[0],400)
        body=dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id='FIC-FORGE',op='retention.revoke',fields={'owner':'FIC-U-A','roles':['cleanup_worker']})
        self.assertEqual(self.request('/api/software/commands',body,self.tb)[0],400);self.assertEqual(self.counts_lab()['grants'],0)
        with closing(self.http.gateway.connection()) as db,db:db.execute("DELETE FROM identity_device_access WHERE owner_id='FIC-U-C'")
        self.assertEqual(self.state_lab(self.tc)[0],403);self.assertEqual(self.lab('retention.revoke',{},self.tc)[0],403)

    def test_T02_fake_voice_candidate_never_selects_or_sends(self):
        s,r=self.voice();self.assertEqual(s,200,r);v=r['result'];self.assertEqual(v['provider_calls'],3);self.assertEqual(v['candidate']['trust'],'UNTRUSTED_CANDIDATE');self.assertEqual(set(v['candidate']),{'candidate_action','target_alias','content','trust'});self.assertFalse(v['message_created']);self.assertFalse(v['proposal_created']);self.assertEqual(self.counts_contact()['contact_proposals'],0);self.assertEqual(self.counts_contact()['contact_messages'],0)
        self.assertEqual(self.voice(token=self.tc)[0],409);self.send(self.ta,'network',online=False);self.assertEqual(self.voice()[0],409);self.send(self.ta,'network',online=True);self.assertEqual(self.counts_contact()['contact_messages'],0)

    def test_T03_voice_failure_and_original_replay(self):
        for fixture in ('FIC-VOICE-TIMEOUT','FIC-VOICE-BAD-INTENT'):
            s,r=self.voice(fixture);self.assertEqual(s,200);self.assertIsNone(r['result']['candidate']);self.assertFalse(r['result']['message_created'])
        s,r=self.voice(rid='FIC-VOICE-ORIGINAL');self.assertEqual(s,200);original=self.http.gateway.software.voice
        async def never(*a):raise AssertionError('duplicate reran provider')
        self.http.gateway.software.voice=never
        try:self.assertTrue(self.voice(rid='FIC-VOICE-ORIGINAL')[1]['historical_receipt_only'])
        finally:self.http.gateway.software.voice=original
        self.assertEqual(self.voice('FIC-VOICE-TIMEOUT',rid='FIC-VOICE-ORIGINAL')[0],409)

    def test_T04_candidate_then_explicit_real_contact_preview_confirm(self):
        v=self.voice()[1]['result'];self.assertEqual(self.inbox(self.tb)[1]['messages'],[])
        p=self.preview_contact(v['candidate']['content']);self.assertEqual(p['recipient_account'],'FIC-U-B');self.assertEqual(self.counts_contact()['contact_messages'],0);self.assertEqual(self.cf(p)[0],200);self.assertEqual(self.inbox(self.tb)[1]['messages'][0]['text'],v['candidate']['content'])

    def test_T05_notice_scope_day_and_identity_forgery_closed(self):
        for fields in [dict(notice_id=NOTICE,notice_sha256=NOTICE_SHA,scopes=['diagnostic.retain'],confirmed=False,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY'),dict(notice_id=NOTICE,notice_sha256='0'*64,scopes=['diagnostic.retain'],confirmed=True,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY')]:self.assertEqual(self.lab('retention.consent.synthetic',fields)[0],400)
        for days in (None,17,True,'14'):self.assertEqual(self.register(days=days)[0],400)
        self.assertEqual(self.register()[0],403);self.assertEqual(self.counts_lab()['grants'],0);self.assertEqual(self.counts_lab()['assets'],0);self.assertIsNone(self.state_lab()[1]['retention_days_default'])

    def test_T06_explicit_14_30_original_anchor_and_exact_metadata(self):
        self.consent();s,r=self.register(rid='FIC-REG-14');self.assertEqual(s,200,r);a=r['result']['asset'];self.assertEqual(a['due_ms']-a['anchor_ms'],14*86400000);self.assertFalse(r['result']['media_bytes_created']);anchor=a['anchor_ms'];self.clock[0]+=10
        self.assertTrue(self.register(rid='FIC-REG-14')[1]['historical_receipt_only']);self.assertEqual(self.register()[1]['result']['asset']['anchor_ms'],anchor);self.assertEqual(self.register(days=30)[0],409)
        s,r=self.register('FIC-RECORDING-30',30);self.assertEqual(s,200,r);a30=r['result']['asset'];self.assertEqual(a30['due_ms']-a30['anchor_ms'],30*86400000);self.assertEqual(self.counts_lab()['assets'],2);self.assertEqual(list((self.db.parent/'FIC-plan-root').rglob('*.wav')),[])

    def test_T07_current_owner_reads_and_scopes(self):
        self.consent();asset=self.register()[1]['result']['asset']['id'];self.assertEqual(self.check_asset(asset)[0],200);self.consent(self.tb,scopes=['diagnostic.read']);self.assertEqual(self.check_asset(asset,self.tb)[0],404);self.assertEqual(self.state_lab(self.tb)[1]['assets'],[]);self.assertEqual(len(self.state_lab()[1]['assets']),1)
        self.assertEqual(self.register(t=self.tb)[0],403);self.assertEqual(self.counts_lab()['assets'],1)

    def test_T08_revoke_old_receipt_stale_epoch_and_fresh_consent(self):
        self.consent(rid='FIC-CONSENT-OLD');asset=self.register()[1]['result']['asset']['id'];self.assertEqual(self.lab('retention.revoke',{})[0],200);self.assertEqual(self.check_asset(asset)[0],403);old=self.consent(rid='FIC-CONSENT-OLD');self.assertTrue(old['active']);self.assertFalse(self.state_lab()[1]['consent']['active'])
        fresh=self.consent();self.assertGreater(fresh['epoch'],1);self.assertEqual(self.register('FIC-NEW-STALE',epoch=1)[0],409);self.assertEqual(self.check_asset(asset)[0],403);self.assertEqual(self.register('FIC-NEW',epoch=fresh['epoch'])[0],200)

    def test_T09_exact_expiry_clock_rollback_and_plan_worker_restart(self):
        self.consent();asset=self.register()[1]['result']['asset']['id'];self.clock[0]+=14*86400;self.ta=self.login();self.assertEqual(self.check_asset(asset)[0],403);self.clock[0]-=60;self.assertEqual(self.check_asset(asset)[0],403)
        plan=self.http.gateway.software.cleanup_plan();self.assertFalse(plan['production_delete_enabled']);self.stop();self.start();self.ta=self.login();self.assertEqual(self.check_asset(asset)[0],403);self.assertEqual(list((self.db.parent/'FIC-plan-root').rglob('*.wav')),[])

    def test_T10_atomic_module_business_and_ledger_rollback(self):
        bridge=self.http.gateway.software
        def fail(op):raise sqlite3.OperationalError('FIC_FAIL_BEFORE_LAB_COMMIT')
        bridge.before_commit=fail;self.assertEqual(self.lab('retention.consent.synthetic',dict(notice_id=NOTICE,notice_sha256=NOTICE_SHA,scopes=sorted(SCOPES),confirmed=True,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY'),rid='FIC-FAIL-CONSENT')[0],503);bridge.before_commit=None;self.assertEqual(self.counts_lab()['grants'],0);self.assertEqual(self.counts_lab()['software_requests'],0)
        self.consent();bridge.before_commit=fail;self.assertEqual(self.register(rid='FIC-FAIL-REG')[0],503);bridge.before_commit=None;self.assertEqual(self.counts_lab()['assets'],0);self.assertEqual(self.counts_lab()['copies'],0);self.assertEqual(self.counts_lab()['software_requests'],1)

    def test_T11_busy_revoke_survives_actual_service_restart(self):
        self.consent();asset=self.register()[1]['result']['asset']['id'];path=self.db.parent/'FIC-plan-root/retention.sqlite3';lock=sqlite3.connect(path);lock.execute('BEGIN IMMEDIATE')
        try:
            self.assertEqual(self.lab('retention.revoke',{},rid='FIC-BUSY-REVOKE')[0],503);self.assertFalse(self.state_lab()[1]['consent']['active']);self.assertTrue(self.state_lab()[1]['restriction_pending']);self.stop();self.start();self.ta=self.login();self.assertFalse(self.state_lab()[1]['consent']['active'])
        finally:lock.rollback();lock.close()
        q=self.request('/api/software/request?request_id=FIC-BUSY-REVOKE',token=self.ta)[1];self.assertTrue(q['historical_receipt_only']);self.assertEqual(self.check_asset(asset)[0],403);self.assertFalse(self.state_lab()[1]['consent']['active'])

    def test_T12_real_lost_ACK_query_one_original_and_startup_profile(self):
        self.consent();self.http.lose_lab_ack=True;self.assertEqual(self.register(rid='FIC-LAB-LOST')[0],503);self.assertEqual(self.counts_lab()['assets'],1);q=self.request('/api/software/request?request_id=FIC-LAB-LOST',token=self.ta)[1];self.assertTrue(q['historical_receipt_only']);self.assertEqual(self.register(rid='FIC-LAB-LOST')[1]['result']['asset']['id'],q['result']['asset']['id']);self.assertEqual(self.counts_lab()['assets'],1)
        old=self.db.parent/'FIC-r17-copy.sqlite';shutil.copyfile(self.db,old)
        with closing(sqlite3.connect(old)) as db,db:db.execute('DROP TABLE software_lab_profile')
        before=(old.read_bytes(),old.stat().st_mtime_ns)
        with self.assertRaisesRegex(ValueError,'R18_REQUIRES_NEW'):server(old,config=self.config,contact_config=ContactConfig(256,120),profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8')),software_root=self.db.parent/'new-refused-root',software_profile=json.loads((ROOT/'SOFTWARE-LAB-PROFILE.json').read_text(encoding='utf-8')))
        self.assertEqual((old.read_bytes(),old.stat().st_mtime_ns),before);self.assertFalse((self.db.parent/'new-refused-root').exists())

    def test_T13_interactive_workbench_minimum_DOM_actual_HTTP(self):
        node=discover_node();r=subprocess.run([node.path,str(ROOT/'software-client-check.mjs'),self.url],capture_output=True,text=True,encoding='utf-8',timeout=60);self.assertEqual(r.returncode,0,r.stderr);data=json.loads(r.stdout);self.assertTrue(data['all_pass']);self.assertFalse(data['native_browser']);SoftwareHTTPTests.SOFTWARE_CLIENT_EVIDENCE=data

    def test_T14_denied_expiry_highwater_survives_outer_receipt_failure(self):
        self.consent();asset=self.register()[1]['result']['asset']['id'];self.clock[0]+=14*86400;self.ta=self.login()
        def fail(op):raise sqlite3.OperationalError('FIC_RECEIPT_FAIL_AFTER_EXPIRY_OBSERVED')
        self.http.gateway.software.before_commit=fail;self.assertEqual(self.check_asset(asset)[0],503);self.http.gateway.software.before_commit=None;self.clock[0]-=60;self.assertEqual(self.check_asset(asset)[0],403)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--group',choices=['integration','contacts','all'],default='all');p.add_argument('--case');a=p.parse_args();out=Path(a.out).resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('new output outside package required')
    out.mkdir(parents=True);names=[n for n in dir(SoftwareHTTPTests) if n.startswith('test_') and (not a.case or n.startswith('test_'+a.case)) and ((n.startswith('test_T') and a.group in ('integration','all')) or (n.startswith('test_S') and a.group in ('contacts','all')))]
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(SoftwareHTTPTests(n) for n in names));report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,group=a.group,failures=len(r.failures),errors=len(r.errors),actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,case_results=[dict(name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],A08_executed=False,real_providers=False,production_delete=False)
    (out/'software-http-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if hasattr(SoftwareHTTPTests,'SOFTWARE_CLIENT_EVIDENCE'):(out/'software-client-evidence.json').write_text(json.dumps(SoftwareHTTPTests.SOFTWARE_CLIENT_EVIDENCE,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles','case_results')}));raise SystemExit(0 if r.wasSuccessful() else 1)
