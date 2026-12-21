"""Actual owned HTTP/SQLite lock failures and safety recovery. No real identity."""
import concurrent.futures,json,sqlite3,subprocess,time
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from test_local_interactive import LocalHTTPTests
from core import event,A,B
from safety_state import SafetyJournalError
from provision_bridge import node_path

class R6SafetyTests(LocalHTTPTests):
    def attempt(self,kind,actor=A,domain='unified_simulation',**fields):
        try:return 200,self.send(kind,actor,domain,**fields)
        except HTTPError as exc:return exc.code,json.loads(exc.read())
    def hold(self):
        connection=sqlite3.connect(self.db,timeout=1);connection.execute('BEGIN IMMEDIATE');return connection
    def release(self,connection):connection.rollback();connection.close()
    def no_messages(self):self.assertEqual(self.get()['backend']['messages'],[])
    def test_r6_offline_busy_preserves_ram_denies_commit_and_reconnect_invalidates(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            began=time.monotonic();status,row=self.attempt('network',online=False)
            self.assertEqual(status,503);self.assertLess(time.monotonic()-began,2)
            state=self.get();self.assertFalse(state['state']['devices'][A]['online'])
            self.assertEqual(state['backend']['devices'][0]['online'],1)
            self.assertTrue(state['safety']['pending_reconciliation']);self.assertTrue(row['safety']['cloud_writes_blocked'])
        finally:self.release(lock)
        self.assertEqual(self.confirm(p)['code'],'OFFLINE_NOT_QUEUED');self.no_messages()
        self.send('network',online=True);self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
        fresh=self.preview('FIC-R6-FRESH')['payload'];self.assertEqual(self.confirm(fresh)['code'],'COMMITTED_SIMULATED')
    def test_r6_actual_restart_during_lock_keeps_offline_intent_and_no_old_preview(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            self.assertEqual(self.attempt('network',online=False)[0],503)
            self.stop();self.start()
            self.assertFalse(self.get()['state']['devices'][A]['online'])
            self.assertTrue(self.get()['safety']['pending_reconciliation'])
        finally:self.release(lock)
        self.ready();self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
        self.assertFalse(self.get()['safety']['pending_reconciliation'])
    def test_r6_failed_local_withdrawal_then_failed_enable_cannot_erase_barrier(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            self.assertEqual(self.attempt('local_friends',B,enabled=False)[0],503)
            self.assertFalse(self.get()['state']['devices'][B]['local_friends'])
            self.assertEqual(self.confirm(p)['code'],'FRIEND_PERMISSION_DENIED')
            self.assertEqual(self.attempt('local_friends',B,enabled=True)[0],503)
        finally:self.release(lock)
        self.assertEqual(self.confirm(p)['code'],'POLICY_CHANGED_NEW_PREVIEW_REQUIRED');self.no_messages()
        self.assertEqual(self.confirm(self.preview('FIC-R6-POLICY-FRESH')['payload'])['code'],'COMMITTED_SIMULATED')
    def test_r6_authority_revoke_write_failure_survives_restart_and_repair(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:self.assertEqual(self.attempt('authority_revoke',peer=B)[0],503)
        finally:self.release(lock)
        self.stop();self.start();self.ready()
        self.assertFalse(self.get()['state']['authority']['message'])
        self.assertEqual(self.confirm(p)['code'],'FRIEND_PERMISSION_DENIED');self.no_messages()
        self.assertTrue(all(not d['grant_active'] for d in self.get()['backend']['devices']))
    def test_r6_cancel_write_failure_survives_restart_under_lock(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            status,row=self.attempt('message_cancel',domain='local_sqlite',proposal_id=p['proposal_id'])
            self.assertEqual(status,503);self.assertTrue(row['safety']['pending_reconciliation'])
            self.stop();self.start()
        finally:self.release(lock)
        self.ready();self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
        self.assertEqual(self.get()['backend']['proposals'][0]['state'],'CANCELLED')
    def test_r6_cancel_busy_committed_message_retains_original_id_and_receipt(self):
        self.ready();p=self.preview()['payload'];mid=self.confirm(p)['payload']['message_id']
        self.send('deliver',B,'local_sqlite',message_id=mid);lock=self.hold()
        try:self.assertEqual(self.attempt('message_cancel',domain='local_sqlite',proposal_id=p['proposal_id'])[0],503)
        finally:self.release(lock)
        self.stop();self.start();self.ready()
        self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['payload']['message_id'],mid)
        self.assertEqual(self.confirm(p)['code'],'QUERY_ORIGINAL_ONLY')
        state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(len(state['backend']['receipts']),1)
    def test_r6_policy_mirror_is_atomic_and_replay_is_exactly_once(self):
        self.ready();p=self.preview()['payload'];store=self.http.gateway.store;original=store._apply
        before=[(d['grant_active'],d['policy_revision']) for d in self.get()['backend']['devices']]
        def fail_second(db,e,device):
            if e['kind']=='policy_fixture' and e['actor']==B:raise sqlite3.OperationalError('FIC second row failure')
            return original(db,e,device)
        with patch.object(store,'_apply',side_effect=fail_second):
            self.assertEqual(self.attempt('local_friends',B,enabled=False)[0],503)
        self.assertEqual([(d['grant_active'],d['policy_revision']) for d in self.get()['backend']['devices']],before)
        self.send('local_friends',B,enabled=True)
        self.assertEqual(self.confirm(p)['code'],'POLICY_CHANGED_NEW_PREVIEW_REQUIRED');self.no_messages()
        revisions=[d['policy_revision'] for d in self.get()['backend']['devices']]
        for _ in range(2):self.stop();self.start();self.ready()
        self.assertEqual([d['policy_revision'] for d in self.get()['backend']['devices']],revisions)
    def test_r6_failed_reconnect_and_concurrent_confirms_remain_closed(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            self.assertEqual(self.attempt('network',online=False)[0],503)
            self.assertEqual(self.attempt('network',online=True)[0],503)
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                futures=[pool.submit(self.attempt,'message_confirm',domain='local_sqlite',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')}) for _ in range(3)]
                self.assertTrue(all(f.result()[0]==503 for f in futures))
            self.no_messages()
        finally:self.release(lock)
        self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
    def test_r6_busy_reset_invalidates_old_preview_without_deleting_committed_data(self):
        self.ready();p=self.preview()['payload'];lock=self.hold()
        try:
            with self.assertRaises(HTTPError) as caught:
                from urllib.request import Request,urlopen
                urlopen(Request(self.url+'/api/reset',data=b'{}',headers={'Content-Type':'application/json'}),timeout=3)
            self.assertEqual(caught.exception.code,503);self.assertFalse(self.get()['state']['devices'][A]['bound'])
        finally:self.release(lock)
        self.ready();self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
    def test_r6_journal_write_failure_latches_closed_without_online_rollback(self):
        self.ready();p=self.preview()['payload']
        with patch('safety_state.os.replace',side_effect=OSError('FIC disk failure')):
            status,row=self.attempt('network',online=False)
        self.assertEqual(status,503);self.assertEqual(row['error'],'LOCAL_SAFETY_UNAVAILABLE')
        self.assertFalse(self.get()['state']['devices'][A]['online']);self.assertTrue(self.get()['safety']['journal_fault'])
        self.assertEqual(self.attempt('network',online=True)[0],503)
        self.assertEqual(self.attempt('message_confirm',domain='local_sqlite',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')})[0],503)
        self.no_messages()
    def test_r6_corrupt_journal_refuses_startup(self):
        self.ready();path=self.http.gateway.journal.path;data=path.read_bytes();self.stop();path.write_bytes(b'{broken')
        try:
            with self.assertRaises(SafetyJournalError):self.start()
        finally:path.write_bytes(data);self.start()
    def test_r6_frontend_refreshes_real_offline_state_after_503_without_resend(self):
        self.ready();p=self.preview()['payload'];lock=self.hold();root=Path(__file__).resolve().parent
        try:
            run=subprocess.run([node_path(),str(root/'ui-safety-check.mjs'),self.url],capture_output=True,text=True,encoding='utf-8',timeout=10)
            self.assertEqual(run.returncode,0,run.stderr)
            report=json.loads(run.stdout);self.assertEqual(report['result'],'PASS')
            (root/'evidence/ui-safety-r6.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        finally:self.release(lock)
        self.assertEqual(self.confirm(p)['code'],'OFFLINE_NOT_QUEUED');self.no_messages()
    def reader(self):
        connection=sqlite3.connect(self.db,timeout=1)
        self.assertEqual(connection.execute('PRAGMA journal_mode').fetchone()[0],'delete')
        connection.execute('BEGIN');connection.execute('SELECT * FROM devices').fetchall()
        return connection
    def test_r6_confirm_commit_busy_rolls_back_closes_and_never_commits_later(self):
        self.ready();p=self.preview()['payload'];reader=self.reader();events=[];real_connect=sqlite3.connect
        class Tracked(sqlite3.Connection):
            def commit(connection):
                try:return super().commit()
                except sqlite3.OperationalError as exc:
                    events.append(dict(phase='COMMIT',code=exc.sqlite_errorcode,name=exc.sqlite_errorname,in_transaction=connection.in_transaction,connection=id(connection)));raise
            def close(connection):
                events.append(dict(phase='CLOSE',in_transaction=connection.in_transaction,connection=id(connection)))
                return super().close()
        try:
            with patch('store_compat.sqlite3.connect',side_effect=lambda *args,**kw:real_connect(*args,**kw,factory=Tracked)):
                status,row=self.attempt('message_confirm',domain='local_sqlite',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')})
            self.assertEqual(status,503)
            failed=next(e for e in events if e['phase']=='COMMIT');self.assertEqual(failed['code'],sqlite3.SQLITE_BUSY);self.assertTrue(failed['in_transaction'])
            self.assertTrue(any(e['phase']=='CLOSE' and e['connection']==failed['connection'] and not e['in_transaction'] for e in events))
        finally:self.release(reader)
        self.send('clock');self.no_messages()
        self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'NOT_SUBMITTED')
        self.assertEqual(self.confirm(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.confirm(p)['code'],'QUERY_ORIGINAL_ONLY')
        self.assertEqual(len(self.get()['backend']['messages']),1);self.assertFalse(self.get()['backend']['receipts'])
        root=Path(__file__).resolve().parent
        (root/'evidence/sqlite-commit-busy-r6.json').write_text(json.dumps(dict(journal_mode='delete',events=events,after_unrelated_event_messages=0,explicit_retry_messages=1,receipts=0,result='PASS'),indent=2),encoding='utf-8')
    def test_r6_offline_commit_busy_keeps_ram_and_atomic_sql_rollback(self):
        self.ready();p=self.preview()['payload'];reader=self.reader()
        try:
            self.assertEqual(self.attempt('network',online=False)[0],503)
            state=self.get();self.assertFalse(state['state']['devices'][A]['online'])
            self.assertEqual(state['backend']['devices'][0]['online'],1)
            self.assertEqual(state['backend']['proposals'][0]['state'],'PREVIEW')
            self.assertTrue(state['safety']['pending_reconciliation'])
        finally:self.release(reader)
        self.send('clock');self.no_messages();self.send('network',online=True)
        self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.no_messages()
        state=self.get();self.assertTrue(state['state']['devices'][A]['online']);self.assertEqual(state['backend']['devices'][0]['online'],1)
        self.assertFalse(state['safety']['pending_reconciliation'])
    def test_r6_failure_after_message_insert_rolls_back_without_receipts_or_later_send(self):
        self.ready();p=self.preview()['payload'];store=self.http.gateway.store;original=store._apply;inside=[]
        def fail_after_insert(db,e,device):
            result=original(db,e,device)
            if e['kind']=='message_confirm':
                inside.append(db.execute('SELECT count(*) FROM messages').fetchone()[0]);raise sqlite3.OperationalError('FIC injected write failure')
            return result
        with patch.object(store,'_apply',side_effect=fail_after_insert):
            self.assertEqual(self.attempt('message_confirm',domain='local_sqlite',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')})[0],503)
        self.assertEqual(inside,[1]);self.no_messages();self.assertFalse(self.get()['backend']['receipts'])
        self.send('clock');self.no_messages()
        self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'NOT_SUBMITTED')
        self.assertEqual(self.confirm(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.confirm(p)['code'],'QUERY_ORIGINAL_ONLY')
