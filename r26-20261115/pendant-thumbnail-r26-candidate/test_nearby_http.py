import json,sqlite3,threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from core import A,B
from expression_service import DOMAIN
from nearby_expression import NEAR
from nearby_expression_service import server,NEAR_DOMAIN,CLOUD
from test_expression_http import ExpressionHTTPTests

class NearbyHTTPTests(ExpressionHTTPTests):
    def start(self):
        self.http=server(self.db,0,self.provision);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def near_draft(self,sample='FIC-EXPR-PAPER-STAR'):
        return self.send('expression_draft',domain=DOMAIN,sample_id=sample,recipient=B,route=NEAR)['payload']
    def near(self,kind,actor=A,**kw):return self.send(kind,actor,NEAR_DOMAIN,route=NEAR,**kw)
    def np(self,d,key='FIC-NEAR-KEY'):return self.near('expression_preview',draft_id=d['draft_id'],idempotency_key=key)
    def nc(self,p):return self.near('expression_confirm',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding')})
    def near_commit(self,key='FIC-NEAR-KEY',sample='FIC-EXPR-PAPER-STAR'):
        d=self.near_draft(sample);p=self.np(d,key)['payload'];return p,self.nc(p)['payload']['message_id']
    def near_start(self,mid):return self.near('expression_render_start',B,message_id=mid)
    def near_tick(self,rid,mid):return self.near('expression_render_tick',B,run_id=rid,message_id=mid,delta_ms=120)
    def sql_counts(self):
        state=self.get()['backend'];return {k:len(state[k]) for k in ('proposals','messages','receipts')}
    def test_r9_offline_nearby_actual_pipeline_no_cloud_business_rows(self):
        self.ready();self.send('network',online=False);self.send('network',B,online=False)
        before=self.sql_counts();p,mid=self.near_commit();self.assertEqual(self.sql_counts(),before)
        state=self.get();self.assertFalse(state['nearby']['messages'][0]['recipient_saved']);self.assertEqual(state['nearby']['receipts'],[])
        self.near('deliver',B,message_id=mid);rid=self.near_start(mid)['payload']['run_id']
        for _ in range(8):last=self.near_tick(rid,mid)
        self.assertEqual(last['code'],'NEARBY_PRESENTED_SIMULATED_NOT_HUMAN_READ');self.assertEqual(self.sql_counts(),before)
        self.assertEqual(len(self.get()['nearby']['receipts']),2)
        (Path(__file__).parent/'evidence/nearby-http-flow-r9.json').write_text(json.dumps(dict(proposal_id=p['proposal_id'],message_id=mid,cloud_counts=before,final=last,transport='ACTUAL_LOCALHOST_HTTP_RAM_LINK_SIMULATION_NOT_RADIO'),ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r9_unreachable_then_recovery_never_queues_or_revives_old_preview(self):
        self.ready();d=self.near_draft();p=self.np(d)['payload'];self.send('nearby',peer=B,reachable=False)
        self.assertEqual(self.nc(p)['code'],'PEER_UNREACHABLE');self.assertFalse(self.get()['nearby']['messages'])
        self.send('nearby',peer=B,reachable=True);self.assertEqual(self.nc(p)['code'],'NEW_PREVIEW_REQUIRED');self.assertFalse(self.get()['nearby']['messages'])
        fresh=self.np(d,'FIC-FRESH')['payload'];self.assertEqual(self.nc(fresh)['code'],'TRANSPORT_ACCEPTED_SIMULATED')
    def test_r9_cached_source_and_unknown_remote_revocation_risk_are_explicit(self):
        self.ready();self.send('network',online=False);state=self.get();cache=state['expression']['permission_cache']
        self.assertEqual(cache['devices'][A]['source'],'LAST_SYNCED_SIMULATED_SNAPSHOT');self.assertIsNotNone(cache['devices'][A]['last_synced_ms'])
        self.assertIn('UNKNOWN',cache['remote_unsynced_revocation']);self.assertTrue(cache['devices'][A]['cached_message_allowed'])
    def test_r9_known_revoke_and_failed_mirror_cannot_restore_old_preview(self):
        self.ready();d=self.near_draft();p=self.np(d)['payload'];lock=sqlite3.connect(self.db,timeout=1);lock.execute('BEGIN IMMEDIATE')
        try:
            with self.assertRaises(HTTPError):self.send('local_friends',B,enabled=False)
            self.assertEqual(self.nc(p)['code'],'FRIEND_PERMISSION_DENIED')
        finally:lock.rollback();lock.close()
        self.send('local_friends',B,enabled=True);self.assertEqual(self.nc(p)['code'],'NEW_PREVIEW_REQUIRED');self.assertFalse(self.get()['nearby']['messages'])
    def test_r9_unknown_original_query_no_resend_or_cross_route(self):
        self.ready();p,mid=self.near_commit();self.send('nearby',peer=B,reachable=False);before=self.sql_counts()
        result=self.near('message_query',proposal_id=p['proposal_id']);self.assertIn('UNKNOWN',result['code']);self.assertFalse(result['payload']['resend'])
        self.assertEqual(len(self.get()['nearby']['messages']),1);self.assertEqual(self.sql_counts(),before)
        self.send('nearby',peer=B,reachable=True);self.assertEqual(self.near('message_query',proposal_id=p['proposal_id'])['payload']['message_id'],mid)
    def test_r9_same_key_cross_route_conflicts_both_directions(self):
        self.ready();d=self.draft();cloud=self.ep(d,'FIC-SHARED')['payload'];near=self.near_draft();self.assertEqual(self.np(near,'FIC-SHARED')['code'],'IDEMPOTENCY_CONFLICT')
        p,mid=self.near_commit('FIC-OTHER');d=self.draft();self.assertEqual(self.ep(d,'FIC-OTHER')['code'],'IDEMPOTENCY_CONFLICT')
        self.assertEqual(self.get()['backend']['messages'],[])
    def test_r9_restart_ram_clears_cloud_saved_and_key_tombstones_survive(self):
        self.ready();cp,cm=self.commit('FIC-EXPR-PAPER-STAR','FIC-CLOUD');self.deliver(cm)
        np,nm=self.near_commit();self.near('deliver',B,message_id=nm);rid=self.near_start(nm)['payload']['run_id'];self.near_tick(rid,nm)
        self.stop();self.start();self.ready();state=self.get()
        self.assertEqual(state['nearby']['messages'],[]);self.assertEqual(state['nearby']['receipts'],[]);self.assertEqual(state['expression']['display_heads'],{})
        self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(len(state['backend']['receipts']),1)
        self.assertIn('UNKNOWN',self.near('message_query',proposal_id=np['proposal_id'])['code'])
        d=self.near_draft();self.assertEqual(self.np(d)['code'],'NEARBY_PREVIOUS_EPOCH_UNKNOWN_QUERY_ONLY');self.assertFalse(self.get()['nearby']['messages'])
        self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=cp['proposal_id'])['payload']['message_id'],cm)
    def test_r9_cloud_to_nearby_stale_render_tick_is_rejected(self):
        self.ready();_,cm=self.commit(key='FIC-C1');self.deliver(cm);cr=self.begin(cm)['payload']['run_id']
        _,nm=self.near_commit();self.near('deliver',B,message_id=nm);nr=self.near_start(nm)['payload']['run_id']
        self.assertEqual(self.tick(cr,cm)['code'],'STALE_RENDER_CALLBACK')
        for _ in range(8):self.near_tick(nr,nm)
        self.assertFalse(any(r['kind'].startswith('PRESENTED') for r in self.get()['backend']['receipts']))
    def test_r9_nearby_to_cloud_and_back_creates_new_run_not_old_callback(self):
        self.ready();cp,cm=self.commit(key='FIC-C1');self.deliver(cm);cr=self.begin(cm)['payload']['run_id']
        _,nm=self.near_commit();self.near('deliver',B,message_id=nm);nr=self.near_start(nm)['payload']['run_id']
        fresh=self.begin(cm)['payload']['run_id'];self.assertNotEqual(fresh,cr);self.assertEqual(self.tick(cr,cm)['code'],'STALE_RENDER_CALLBACK');self.assertEqual(self.near_tick(nr,nm)['code'],'STALE_RENDER_CALLBACK')
        for _ in range(8):self.tick(fresh,cm)
        self.assertEqual(len(self.get()['backend']['receipts']),2);self.assertEqual(len(self.get()['nearby']['receipts']),1)
    def test_r9_local_replay_no_sql_or_ram_business_effects(self):
        self.ready();_,mid=self.near_commit(sample='FIC-EXPR-TWO-STROKES');self.near('deliver',B,message_id=mid);rid=self.near_start(mid)['payload']['run_id']
        for _ in range(8):self.near_tick(rid,mid)
        before=self.get();data=self.get('/api/expression/replay?actor='+B+'&message_id='+mid+'&route='+NEAR);self.assertEqual(data['code'],'LOCAL_REPLAY_READ_ONLY')
        with urlopen(self.url+'/expression/replay.svg?actor='+B+'&message_id='+mid+'&route='+NEAR+'&frame=7') as response:self.assertEqual(response.read().count(b'<polyline'),2)
        after=self.get();self.assertEqual(after['nearby'],before['nearby']);self.assertEqual(after['backend'],before['backend'])
    def test_r9_legacy_wrong_route_never_queries_as_unsent_or_falls_back(self):
        self.ready();p,mid=self.near_commit();result=self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])
        self.assertEqual(result['code'],'EXPLICIT_NEARBY_ROUTE_REQUIRED_NO_FALLBACK');self.assertEqual(self.get()['backend']['messages'],[])
    def test_r9_confirm_and_render_receiver_dedup(self):
        self.ready();p,mid=self.near_commit();self.assertEqual(self.nc(p)['code'],'QUERY_ORIGINAL_ONLY');self.near('deliver',B,message_id=mid)
        self.assertEqual(self.near('present',B,message_id=mid)['code'],'RECEIVER_RENDER_COMPLETION_REQUIRED');self.assertEqual(self.near('deliver',B,message_id=mid)['code'],'DUPLICATE_NEARBY_RECEIPT')
        rid=self.near_start(mid)['payload']['run_id']
        for _ in range(8):self.near_tick(rid,mid)
        self.near_tick(rid,mid);self.assertEqual(len(self.get()['nearby']['receipts']),2)
