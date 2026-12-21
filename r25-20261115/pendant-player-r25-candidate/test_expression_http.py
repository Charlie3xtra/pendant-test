import copy,json,sqlite3,threading,unittest
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
from core import A,B
from test_local_interactive import LocalHTTPTests
from expression_service import server,DOMAIN

class ExpressionHTTPTests(LocalHTTPTests):
    def start(self):
        self.http=server(self.db,0,self.provision);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def draft(self,sample='FIC-EXPR-PAPER-STAR',**kw):return self.send('expression_draft',domain=DOMAIN,sample_id=sample,**kw)['payload']
    def ep(self,d,key='FIC-EXPR-KEY'):return self.send('expression_preview',domain=DOMAIN,draft_id=d['draft_id'],idempotency_key=key)
    def ec(self,p,**kw):
        fields={k:p[k] for k in ('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding')};fields.update(input='physical_button');fields.update(kw)
        return self.send('expression_confirm',domain=DOMAIN,**fields)
    def commit(self,sample='FIC-EXPR-PAPER-STAR',key='FIC-EXPR-KEY'):
        d=self.draft(sample);p=self.ep(d,key)['payload'];return p,self.ec(p)['payload']['message_id']
    def deliver(self,mid):return self.send('deliver',B,'local_sqlite',message_id=mid)
    def begin(self,mid):return self.send('expression_render_start',B,DOMAIN,message_id=mid)
    def tick(self,run,mid):return self.send('expression_render_tick',B,DOMAIN,run_id=run,message_id=mid,delta_ms=120)
    def test_r8_real_http_save_receive_and_renderer_completion_are_separate(self):
        self.ready();p,mid=self.commit();state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(state['backend']['receipts'],[])
        self.assertEqual(self.begin(mid)['code'],'NOT_RECEIVED')
        self.deliver(mid);self.assertEqual(len(self.get()['backend']['receipts']),1)
        self.assertEqual(self.send('present',B,'local_sqlite',message_id=mid)['code'],'RECEIVER_RENDER_COMPLETION_REQUIRED')
        run=self.begin(mid)['payload']['run_id']
        for _ in range(7):self.tick(run,mid);self.assertEqual(len(self.get()['backend']['receipts']),1)
        final=self.tick(run,mid);self.assertEqual(final['code'],'PRESENTED_SIMULATED_NOT_HUMAN_READ');self.assertEqual(len(self.get()['backend']['receipts']),2)
        self.tick(run,mid);self.assertEqual(len(self.get()['backend']['receipts']),2)
        (Path(__file__).parent/'evidence/expression-http-flow-r8.json').write_text(json.dumps(dict(message_id=mid,proposal_id=p['proposal_id'],final=final,transport='ACTUAL_OWNED_LOOPBACK_HTTP',dom='NOT_USED',physical_display='NOT_TESTED'),ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r8_handwriting_two_paths_and_replay_zero_business_side_effects(self):
        self.ready();p,mid=self.commit('FIC-EXPR-TWO-STROKES');self.deliver(mid);run=self.begin(mid)['payload']['run_id']
        for _ in range(8):self.tick(run,mid)
        before=self.get()['backend']
        with sqlite3.connect(self.db) as db:sequence=db.execute('SELECT count(*) FROM event_sequence').fetchone()[0]
        for _ in range(2):
            data=self.get('/api/expression/replay?actor='+B+'&message_id='+mid);self.assertEqual(data['code'],'LOCAL_REPLAY_READ_ONLY');self.assertEqual(data['receipts_created'],0)
            with urlopen(self.url+'/expression/replay.svg?actor='+B+'&message_id='+mid+'&frame=7') as response:self.assertEqual(response.read().count(b'<polyline'),2)
        self.assertEqual(self.get()['backend'],before)
        with sqlite3.connect(self.db) as db:self.assertEqual(db.execute('SELECT count(*) FROM event_sequence').fetchone()[0],sequence)
    def test_r8_cancel_zero_messages(self):
        self.ready();d=self.draft();p=self.ep(d)['payload'];self.send('message_cancel',domain='local_sqlite',proposal_id=p['proposal_id'])
        self.assertNotEqual(self.ec(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.get()['backend']['messages'],[])
    def test_r8_offline_only_local_draft_no_cloud_task_or_recovery_auto_send(self):
        self.ready();self.send('network',online=False);d=self.draft();self.assertFalse(self.get()['expression']['drafts'][A]['contains_executable_confirmation'])
        self.assertEqual(self.ep(d)['code'],'OFFLINE_NOT_QUEUED');self.assertEqual(self.get()['backend']['proposals'],[])
        self.send('network',online=True);self.assertEqual(self.get()['backend']['messages'],[])
        p=self.ep(d)['payload'];self.assertEqual(self.ec(p)['code'],'COMMITTED_SIMULATED')
    def test_r8_changed_content_resource_recipient_route_invalidates_old_confirmation(self):
        self.ready()
        for index,change in enumerate((dict(sample='FIC-EXPR-TWO-STROKES'),dict(resource_version=2),dict(recipient=A),dict(route='nearby_ble_simulated'),dict(content_sha256='0'*64))):
            d=self.draft();p=self.ep(d,'FIC-CHANGE-'+str(index))['payload'];self.draft(**change)
            self.assertNotEqual(self.ec(p)['code'],'COMMITTED_SIMULATED')
        self.assertEqual(self.get()['backend']['messages'],[])
    def test_r8_same_key_conflict_and_tampered_confirmation_binding(self):
        self.ready();d=self.draft();p=self.ep(d)['payload'];self.assertEqual(self.ep(d)['payload']['proposal_id'],p['proposal_id'])
        altered=copy.deepcopy(p['expression_binding']);altered['route']='nearby_ble_simulated'
        self.assertEqual(self.ec(p,expression_binding=altered)['code'],'EXPRESSION_CONFIRMATION_BINDING_MISMATCH')
        new=self.draft('FIC-EXPR-TWO-STROKES');self.assertEqual(self.ep(new)['code'],'IDEMPOTENCY_CONFLICT');self.assertEqual(self.get()['backend']['messages'],[])
    def test_r8_corrupt_received_content_never_presents_or_resends(self):
        self.ready();p,mid=self.commit();self.deliver(mid)
        with sqlite3.connect(self.db) as db:
            body=json.loads(db.execute('SELECT body FROM proposals WHERE id=?',(p['proposal_id'],)).fetchone()[0]);body['draft']['payload']['chunks'].pop()
            db.execute('UPDATE proposals SET body=? WHERE id=?',(json.dumps(body),p['proposal_id']))
        result=self.begin(mid);self.assertEqual(result['code'],'RENDER_FAILED_SIMULATED');self.assertFalse(result['payload']['resend'])
        state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(len(state['backend']['receipts']),1)
        self.assertEqual(state['backend']['expression_render_runs'][-1]['state'],'FAILED')
    def test_r8_old_callback_cannot_complete_new_receiver_head(self):
        self.ready();_,m1=self.commit();self.deliver(m1);r1=self.begin(m1)['payload']['run_id']
        _,m2=self.commit('FIC-EXPR-TWO-STROKES','FIC-EXPR-SECOND');self.deliver(m2);r2=self.begin(m2)['payload']['run_id']
        self.assertEqual(self.tick(r1,m1)['code'],'STALE_RENDER_CALLBACK');self.assertEqual(len(self.get()['backend']['receipts']),2)
        for _ in range(8):self.tick(r2,m2)
        receipts=self.get()['backend']['receipts'];self.assertFalse(any(r['message_id']==m1 and r['kind'].startswith('PRESENTED') for r in receipts))
    def test_r8_restart_keeps_saved_history_but_no_automatic_render_or_send(self):
        self.ready();p,mid=self.commit();self.deliver(mid);run=self.begin(mid)['payload']['run_id'];self.tick(run,mid)
        self.stop();self.start();self.ready();self.assertEqual(self.tick(run,mid)['code'],'STALE_RENDER_CALLBACK')
        state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(len(state['backend']['receipts']),1)
        self.assertEqual(state['backend']['expression_render_runs'][0]['state'],'INTERRUPTED')
        self.assertEqual(self.ec(p)['code'],'QUERY_ORIGINAL_ONLY')
    def test_r8_draft_change_busy_is_durable_and_old_preview_never_revives(self):
        self.ready();d=self.draft();p=self.ep(d)['payload'];lock=sqlite3.connect(self.db,timeout=1);lock.execute('BEGIN IMMEDIATE')
        try:
            with self.assertRaises(HTTPError) as caught:self.draft('FIC-EXPR-TWO-STROKES')
            self.assertEqual(caught.exception.code,503);self.assertTrue(self.get()['safety']['pending_reconciliation'])
        finally:lock.rollback();lock.close()
        self.assertNotEqual(self.ec(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.get()['backend']['messages'],[])
    def test_r8_notifications_default_off_and_no_expression_ble_fallback(self):
        self.ready();d=self.draft(route='nearby_ble_simulated');self.assertEqual(self.ep(d)['code'],'EXPRESSION_DRAFT_UNSUPPORTED')
        state=self.get();self.assertFalse(state['expression']['phone_notifications_enabled']);self.assertFalse(state['expression']['system_push_permission_requested']);self.assertEqual(state['backend']['messages'],[])
        self.assertEqual(state['state']['messages'],{})
    def test_r8_stored_body_change_cannot_hang_new_asset_on_old_digest(self):
        self.ready();p=self.ep(self.draft())['payload']
        with sqlite3.connect(self.db) as db:
            body=json.loads(db.execute('SELECT body FROM proposals WHERE id=?',(p['proposal_id'],)).fetchone()[0]);body['draft']['payload']['chunks'].pop()
            db.execute('UPDATE proposals SET body=? WHERE id=?',(json.dumps(body),p['proposal_id']))
        self.assertEqual(self.ec(p)['code'],'EXPRESSION_PROPOSAL_INTEGRITY_FAILED');self.assertFalse(self.get()['backend']['messages'])
    def test_r8_corrupt_render_session_cannot_fake_presentation(self):
        self.ready();_,mid=self.commit();self.deliver(mid);run=self.begin(mid)['payload']['run_id']
        with sqlite3.connect(self.db) as db:
            s=json.loads(db.execute('SELECT session_json FROM expression_render_runs WHERE run_id=?',(run,)).fetchone()[0]);s['cursor']=5
            db.execute('UPDATE expression_render_runs SET session_json=? WHERE run_id=?',(json.dumps(s),run))
        self.assertEqual(self.tick(run,mid)['code'],'RENDER_FAILED_SIMULATED');self.assertEqual(len(self.get()['backend']['receipts']),1)
    def test_r8_known_revoke_blocks_receiver_renderer(self):
        self.ready();_,mid=self.commit();self.deliver(mid);run=self.begin(mid)['payload']['run_id'];self.send('authority_revoke',peer=B)
        self.assertEqual(self.tick(run,mid)['code'],'FRIEND_PERMISSION_DENIED');self.assertEqual(len(self.get()['backend']['receipts']),1)
    def test_r8_sender_offline_does_not_erase_already_committed_receiver_render(self):
        self.ready();_,mid=self.commit();self.deliver(mid);self.send('network',online=False);run=self.begin(mid)['payload']['run_id']
        for _ in range(8):self.tick(run,mid)
        self.assertEqual(len(self.get()['backend']['messages']),1);self.assertEqual(len(self.get()['backend']['receipts']),2)
    def test_r8_experiment_field_types_rejected_without_state_side_effects(self):
        self.ready();p,mid=self.commit();self.deliver(mid);run=self.begin(mid)['payload']['run_id']
        before=self.get()['backend']
        for fields in (dict(run_id={'bad':1},message_id=mid,delta_ms=120),dict(run_id=run,message_id=mid,delta_ms=True),dict(run_id=run,message_id=mid,delta_ms=99999),dict(run_id=run,message_id=mid,delta_ms=120,production_auth=True)):
            with self.assertRaises(HTTPError) as caught:self.send('expression_render_tick',B,DOMAIN,**fields)
            self.assertEqual(caught.exception.code,400)
        self.assertEqual(self.get()['backend'],before)
    def test_r8_legacy_confirm_cannot_bypass_expression_binding_checks(self):
        self.ready();p=self.ep(self.draft())['payload'];fields={k:p[k] for k in ('proposal_id','revision','digest','challenge')}
        self.assertEqual(self.send('message_confirm',domain='local_sqlite',input='physical_button',**fields)['code'],'EXPRESSION_CONFIRMATION_REQUIRED')
        self.assertFalse(self.get()['backend']['messages']);self.assertEqual(self.ec(p)['code'],'COMMITTED_SIMULATED')
