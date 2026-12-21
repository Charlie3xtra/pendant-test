"""Sixteen real HTTP contract scenarios. All subjects/messages/storage are FIC."""
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import argparse,copy,hashlib,json,shutil,socket,sqlite3,subprocess,sys,threading,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_identity_http import IdentityHTTPTests
from identity_service import IdentityConfig,USERS,NEGATIVE_CREDENTIALS
from contact_service import server,ContactConfig,ContactHandler,VERSION
from runtime_node import discover_node

class RecordedHandler(ContactHandler):
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if self.command=='POST' and getattr(self.server,'lose_confirm_ack',False) and isinstance(data,dict) and data.get('code')=='REQUEST_RECORDED' and data.get('result',{}).get('code')=='CONTACT_MESSAGE_COMMITTED_LOCAL':
            self.server.lose_confirm_ack=False;status=503;data=dict(error='FIC_ACK_WITHHELD_AFTER_REAL_COMMIT')
        with self.server.audit_lock:self.server.audit_rows.append(dict(method=self.command,path=self.path.split('?')[0],status=status))
        return super().reply(status,data,mime)

class ContactHTTPTests(IdentityHTTPTests):
    AUDIT=[];LIFECYCLES=[];CASE_RESULTS=[]
    def start(self):
        profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8'));self.http=server(self.db,config=self.config,contact_config=ContactConfig(256,120),profile=profile,clock=lambda:self.clock[0],provision=self.provision)
        self.http.RequestHandlerClass=RecordedHandler;self.http.audit_lock=threading.Lock();self.http.audit_rows=[];self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def setUp(self):
        super().setUp();self.seq=0;self.ta,self.tb=self.ready();self.tc=self.login('FIC-U-C')
    def stop(self):
        h=self.http;t=self.thread;h.shutdown();h.server_close();t.join(3);ContactHTTPTests.AUDIT.extend(h.audit_rows)
        with socket.socket() as s:s.settimeout(.3);closed=s.connect_ex(('127.0.0.1',h.server_port))!=0
        ContactHTTPTests.LIFECYCLES.append(dict(port=h.server_port,thread_joined=not t.is_alive(),port_closed=closed));self.assertFalse(t.is_alive());self.assertTrue(closed)
    def cm(self,t,op,fields,rid=None):
        self.seq+=1;return self.request('/api/contact-messages/commands',dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid or 'FIC-CM-'+str(self.seq),op=op,fields=fields),t)
    def contacts(self,t):return self.request('/api/contacts',token=t)
    def inbox(self,t):return self.request('/api/contact-messages/inbox',token=t)
    def preview_contact(self,text='FIC exact text',entry='FIC-CONTACT-A-B',gen=1,context='FIC-CONTEXT-1',token=None):
        t=token or self.ta;rev=self.contacts(t)[1]['directory_revision'];s,r=self.cm(t,'message.preview',dict(contact_entry_id=entry,expected_directory_revision=rev,client_context_id=context,client_edit_generation=gen,text=text));self.assertEqual(s,201,r);return r['result']['preview']
    def cf(self,p,token=None,rid=None,**overrides):
        fields=dict(proposal_id=p['proposal_id'],expected_revision=p['revision'],expected_digest=p['digest'],preview_challenge=p['preview_challenge'],client_edit_generation=p['client_edit_generation'],confirmed=True,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY');fields.update(overrides);return self.cm(token or self.ta,'message.confirm.synthetic',fields,rid)
    def counts_contact(self):return {t:self.http.gateway.store.read('SELECT count(*) AS n FROM '+t)[0]['n'] for t in ('contact_proposals','contact_messages','contact_requests','messages')}
    def test_S01_personal_directories(self):
        a=self.contacts(self.ta)[1];b=self.contacts(self.tb)[1];c=self.contacts(self.tc)[1];self.assertEqual((len(a['contacts']),len(b['contacts']),len(c['contacts'])),(4,1,0));self.assertEqual(a['account_id'],'FIC-U-A');self.assertEqual(self.request('/api/contacts?owner=FIC-U-A',token=self.tb)[0],400)
        self.assertEqual(self.cm(self.tb,'message.preview',dict(contact_entry_id='FIC-CONTACT-A-B',expected_directory_revision=1,client_context_id='FIC-B',client_edit_generation=1,text='FIC'))[0],403)
    def test_S02_C_qualified_but_no_message_destination(self):
        self.assertTrue(self.me(self.tc)['system_user_eligible']);self.assertEqual(self.cm(self.ta,'message.preview',dict(contact_entry_id='FIC-CONTACT-A-C',expected_directory_revision=1,client_context_id='FIC-C',client_edit_generation=1,text='FIC'))[0],409);self.assertEqual(self.counts_contact()['contact_messages'],0)
    def test_S03_visitor_and_no_session_closed(self):
        v='FIC-VISITOR-NO-DEVICE';self.assertEqual(self.request('/api/identity/login',dict(scope='SYNTHETIC_ONLY',account_id=v,password=NEGATIVE_CREDENTIALS[v]))[0],403)
        for p in ('/api/contacts','/api/contact-messages/inbox','/api/contact-messages/request?request_id=FIC-X'):self.assertEqual(self.request(p)[0],401)
        self.assertEqual(self.cm('FIC-FAKE','message.edit',dict(client_context_id='FIC-X',client_edit_generation=1))[0],401)
    def test_S04_visible_DENY_and_missing_policy_closed(self):
        for entry in ('FIC-CONTACT-A-B-DENY','FIC-CONTACT-A-B-UNSET'):
            s,r=self.cm(self.ta,'message.preview',dict(contact_entry_id=entry,expected_directory_revision=1,client_context_id='FIC-X',client_edit_generation=1,text='FIC'));self.assertEqual(s,403);self.assertEqual(r['result']['code'],'EXPLICIT_CONTACT_PERMISSION_REQUIRED')
        self.assertEqual(self.counts_contact()['contact_proposals'],0);self.assertEqual(self.counts_contact()['contact_messages'],0)
    def test_S05_complete_preview_without_message(self):
        text='FIC 全文 <script>不是脚本</script>\n第二行';p=self.preview_contact(text);self.assertEqual((p['sender_account'],p['recipient_account'],p['recipient_device'],p['text']),('FIC-U-A','FIC-U-B','FIC-D-B',text));self.assertEqual(p['text_sha256'],hashlib.sha256(text.encode()).hexdigest());self.assertEqual(p['expires_at'],self.clock[0]+120);self.assertEqual(self.counts_contact()['contact_messages'],0);self.assertEqual(self.inbox(self.tb)[1]['messages'],[])
    def test_S06_untrusted_actor_recipient_and_protocol(self):
        f=dict(contact_entry_id='FIC-CONTACT-A-B',expected_directory_revision=1,client_context_id='FIC-X',client_edit_generation=1,text='FIC')
        for key in ('actor','recipient_device','recipient_id','AI_id'):
            forged={**f,key:'FIC-D-A'};self.assertEqual(self.cm(self.ta,'message.preview',forged)[0],400)
        self.assertEqual(self.cm(self.ta,'message.preview',{**f,'client_edit_generation':True})[0],400);self.assertEqual(self.counts_contact()['contact_proposals'],0)
        q=dict(scope='SYNTHETIC_ONLY',protocol_version='WRONG',request_id='FIC-X',op='message.preview',fields=f);self.assertEqual(self.request('/api/contact-messages/commands',q,self.ta)[0],400)
    def test_S07_edits_directory_and_policy_invalidate_old_preview(self):
        p=self.preview_contact();p2=self.preview_contact('FIC changed',gen=2);self.assertEqual(self.cf(p)[0],409)
        self.assertEqual(self.cm(self.ta,'message.edit',dict(client_context_id='FIC-CONTEXT-1',client_edit_generation=3))[0],200);self.assertEqual(self.cf(p2)[0],409)
        p3=self.preview_contact('FIC new',gen=3);self.http.gateway.fixture_restrict('directory','FIC-U-A',expected_revision=1);self.assertEqual(self.cf(p3)[0],409)
        p4=self.preview_contact('FIC latest',gen=4);self.http.gateway.fixture_restrict('revoke','FIC-U-A','FIC-CONTACT-A-B',1);self.assertEqual(self.cf(p4)[0],403);self.assertEqual(self.counts_contact()['contact_messages'],0)
    def test_S08_confirmation_subject_proof_and_expiry(self):
        p=self.preview_contact()
        for kw in (dict(confirmed=False),dict(expected_digest='0'*64),dict(preview_challenge='FIC-WRONG'),dict(expected_revision=2)):self.assertEqual(self.cf(p,**kw)[0],403)
        self.assertEqual(self.cf(p,token=self.tb)[0],403);other=self.login();self.assertEqual(self.cf(p,token=other)[0],403);self.clock[0]+=120;self.assertEqual(self.cf(p)[0],409);self.assertEqual(self.counts_contact()['contact_messages'],0)
    def test_S09_atomic_explicit_commit_and_receiver_read(self):
        p=self.preview_contact('FIC one canonical message');s,r=self.cf(p);self.assertEqual(s,200);mid=r['result']['message_id'];self.assertFalse(r['result']['device_delivered']);counts=self.counts_contact();self.assertEqual((counts['contact_messages'],counts['messages']),(1,0));m=self.inbox(self.tb)[1]['messages'];self.assertEqual((len(m),m[0]['message_id'],m[0]['text']),(1,mid,p['text']));self.assertEqual(m[0]['text_sha256'],p['text_sha256']);self.assertFalse(m[0]['human_read'])
    def test_S10_lost_ACK_query_duplicate_and_restart(self):
        p=self.preview_contact();self.http.lose_confirm_ack=True;s,r=self.cf(p,rid='FIC-LOST-ACK');self.assertEqual(s,503);self.assertEqual(self.counts_contact()['contact_messages'],1)
        q=self.request('/api/contact-messages/request?request_id=FIC-LOST-ACK',token=self.ta)[1];self.assertTrue(q['historical_receipt_only']);mid=q['result']['message_id'];self.assertEqual(self.cf(p,rid='FIC-LOST-ACK')[1]['result']['message_id'],mid);self.assertEqual(self.cf(p,rid='FIC-LOST-ACK',confirmed=False)[0],409)
        with ThreadPoolExecutor(4) as pool:results=list(pool.map(lambda _:self.cf(p,rid='FIC-DUPLICATE-CONFIRM'),range(4)))
        self.assertTrue(all(x[0]==200 for x in results));self.assertEqual(self.counts_contact()['contact_messages'],1)
        old=self.tb;self.stop();self.start();self.assertEqual(self.inbox(old)[0],401);self.ta,self.tb=self.ready();self.assertEqual(self.inbox(self.tb)[1]['messages'][0]['message_id'],mid);self.assertEqual(self.counts_contact()['contact_messages'],1)
    def test_S11_cancel_and_late_edit_do_not_send(self):
        p=self.preview_contact();self.assertEqual(self.cm(self.ta,'message.cancel',dict(proposal_id=p['proposal_id'],expected_revision=1))[1]['result']['code'],'CANCELLED_NOT_SENT');self.assertEqual(self.cf(p)[0],409)
        p2=self.preview_contact('FIC new',gen=2);self.assertEqual(self.cm(self.ta,'message.edit',dict(client_context_id='FIC-CONTEXT-1',client_edit_generation=1))[0],409);self.assertEqual(self.cf(p2)[0],200);r=self.cm(self.ta,'message.cancel',dict(proposal_id=p2['proposal_id'],expected_revision=1))[1]['result'];self.assertEqual(r['code'],'ALREADY_COMMITTED_QUERY_ONLY');self.assertEqual(self.counts_contact()['contact_messages'],1)
    def test_S12_offline_and_runtime_permission_require_fresh_preview(self):
        p=self.preview_contact();self.send(self.ta,'network',online=False);self.assertEqual(self.cf(p)[0],409);self.send(self.ta,'network',online=True);self.assertEqual(self.cf(p)[0],409);p2=self.preview_contact(gen=2)
        self.policy(self.ta,'FIC-D-A',False,1);self.policy(self.ta,'FIC-D-A',True,2);self.assertEqual(self.cf(p2)[0],409);self.assertEqual(self.counts_contact()['contact_messages'],0)
    def test_S13_inbox_owner_and_permission_revocation(self):
        p=self.preview_contact();self.cf(p);self.assertEqual(len(self.inbox(self.tb)[1]['messages']),1);self.assertEqual(self.inbox(self.ta)[1]['messages'],[]);self.assertEqual(self.inbox(self.tc)[1]['messages'],[]);self.assertEqual(self.request('/api/contact-messages/inbox?recipient=FIC-U-B',token=self.ta)[0],400)
        self.http.gateway.fixture_restrict('revoke','FIC-U-A','FIC-CONTACT-A-B',1);self.assertEqual(self.inbox(self.tb)[1]['messages'],[]);self.assertEqual(self.counts_contact()['contact_messages'],1)
    def test_S14_SQL_busy_commit_failure_and_durable_restriction(self):
        lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:self.assertEqual(self.cm(self.ta,'message.preview',dict(contact_entry_id='FIC-CONTACT-A-B',expected_directory_revision=1,client_context_id='FIC-BUSY',client_edit_generation=1,text='FIC'),rid='FIC-BUSY-PREVIEW')[0],503)
        finally:lock.rollback();lock.close()
        self.assertEqual(self.counts_contact()['contact_proposals'],0);self.assertEqual(self.request('/api/contact-messages/request?request_id=FIC-BUSY-PREVIEW',token=self.ta)[1]['code'],'NOT_RECORDED_AT_QUERY')
        p=self.preview_contact();original=self.http.gateway.apply_contact
        def fail(db,principal,op,fields):
            r=original(db,principal,op,fields)
            if op=='message.confirm.synthetic':raise sqlite3.OperationalError('FIC_ABORT_BEFORE_COMMIT')
            return r
        with patch.object(self.http.gateway,'apply_contact',side_effect=fail):self.assertEqual(self.cf(p,rid='FIC-PRECOMMIT-FAIL')[0],503)
        self.contacts(self.ta);self.assertEqual(self.counts_contact()['contact_messages'],0)
        lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:
            self.assertTrue(self.http.gateway.fixture_restrict('revoke','FIC-U-A','FIC-CONTACT-A-B',1)['pending_SQL']);self.assertEqual(self.cf(p)[0],503);self.stop();self.start();self.assertEqual(self.request('/health')[0],200)
        finally:lock.rollback();lock.close()
        self.ta,self.tb=self.ready();self.assertEqual(self.cm(self.ta,'message.preview',dict(contact_entry_id='FIC-CONTACT-A-B',expected_directory_revision=1,client_context_id='FIC-NEW',client_edit_generation=1,text='FIC'))[0],403);self.assertEqual(self.counts_contact()['contact_messages'],0);self.assertEqual(self.http.gateway.safety_status()['message_retry_queue'],[])
    def test_S15_interactive_client_real_HTTP_and_account_races(self):
        node=discover_node();r=subprocess.run([node.path,str(ROOT/'contacts-client-check.mjs'),self.url],capture_output=True,text=True,encoding='utf-8',timeout=30);self.assertEqual(r.returncode,0,r.stderr);data=json.loads(r.stdout);self.assertTrue(data['all_pass']);self.assertGreater(data['actual_HTTP'],0);self.assertFalse(data['native_browser']);ContactHTTPTests.CLIENT_EVIDENCE=data
    def test_S16_new_DB_profile_and_frozen_boundary(self):
        old=self.db.parent/'FIC-old-r16.sqlite'
        with closing(sqlite3.connect(old)) as db,db:db.execute('CREATE TABLE identity_accounts(id TEXT PRIMARY KEY)')
        before=(old.read_bytes(),old.stat().st_mtime_ns);profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8'))
        with self.assertRaisesRegex(ValueError,'R17_REQUIRES_NEW'):server(old,config=self.config,contact_config=ContactConfig(256,120),profile=profile)
        self.assertEqual((old.read_bytes(),old.stat().st_mtime_ns),before)
        copydb=self.db.parent/'FIC-other-profile.sqlite';shutil.copyfile(self.db,copydb);profile['revision']='FIC-CHANGED-PROFILE';before=copydb.read_bytes()
        with self.assertRaisesRegex(ValueError,'PROFILE_CHANGED'):server(copydb,config=self.config,contact_config=ContactConfig(256,120),profile=profile)
        self.assertEqual(copydb.read_bytes(),before)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--case');a=parser.parse_args();out=Path(a.out).resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('new own output outside package required')
    out.mkdir(parents=True);names=[n for n in dir(ContactHTTPTests) if n.startswith('test_S') and (not a.case or n.startswith('test_'+a.case))];suite=unittest.TestSuite(ContactHTTPTests(n) for n in names);r=unittest.TextTestRunner(verbosity=2).run(suite)
    report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',contract_cases=r.testsRun,case_ids=[n.split('_')[1] for n in names],actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,failures=len(r.failures),errors=len(r.errors),native_browser=False,actual_platform=sys.platform,A08_executed=False,external_messages_sent=False)
    (out/'contact-http-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'case-results.json').write_text(json.dumps([dict(case=n.split('_')[1],name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors),encoding='utf-8')
    if hasattr(ContactHTTPTests,'CLIENT_EVIDENCE'):(out/'client-evidence.json').write_text(json.dumps(ContactHTTPTests.CLIENT_EVIDENCE,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles')}));raise SystemExit(0 if r.wasSuccessful() else 1)
