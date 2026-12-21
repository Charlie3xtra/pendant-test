import copy,json,sqlite3,threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen,Request
from core import A,B
from expression_service import DOMAIN
from nearby_expression import NEAR
from nearby_expression_service import CLOUD,NEAR_DOMAIN
from resource_expression import SAMPLE_ID
from resource_expression_service import server,RESOURCE_DOMAIN
from test_nearby_http import NearbyHTTPTests
from test_resource_expression import resource,resign

class ResourceHTTPTests(NearbyHTTPTests):
    def start(self):
        self.http=server(self.db,0,self.provision);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def editor_context(self):
        i=self.get()['expression']['resource_import'];return dict(editor_epoch=i['editor_epoch'],edit_sequence=i['edit_sequence'])
    def imp(self,route=CLOUD,payload=None,revision=1,context=None,**extra):
        return self.send('expression_import_draft',domain=RESOURCE_DOMAIN,resource=payload or resource(),recipient=B,route=route,editor_revision=revision,**(context or self.editor_context()),**extra)
    def barrier(self,context=None):return self.send('expression_edit_barrier',domain=RESOURCE_DOMAIN,**(context or self.editor_context()))
    def ip(self,d,route,key):return self.np(d,key) if route==NEAR else self.ep(d,key)
    def ic(self,p,route):return self.nc(p) if route==NEAR else self.ec(p)
    def imported_commit(self,route=CLOUD,key='FIC-IMPORT',payload=None):
        d=self.imp(route,payload)['payload'];p=self.ip(d,route,key)['payload'];m=self.ic(p,route);return p,m['payload']['message_id']
    def complete(self,route,mid):
        if route==NEAR:self.near('deliver',B,message_id=mid);rid=self.near_start(mid)['payload']['run_id']
        else:self.deliver(mid);rid=self.begin(mid)['payload']['run_id']
        for _ in range(25):last=self.near_tick(rid,mid) if route==NEAR else self.tick(rid,mid)
        return last
    def test_r10_import_is_local_non_executable_and_creates_no_preview_or_send(self):
        for route in (CLOUD,NEAR):
            row=self.imp(route);self.assertEqual(row['code'],'LOCAL_IMPORTED_DRAFT_ONLY_NOT_QUEUED');self.assertFalse(row['payload']['contains_executable_confirmation'])
        state=self.get();self.assertEqual(state['backend']['messages'],[]);self.assertEqual(state['backend']['proposals'],[]);self.assertEqual(state['nearby']['messages'],[]);self.assertEqual(state['nearby']['proposals'],[])
    def test_r10_actual_cloud_import_to_receive_and_25_step_renderer(self):
        self.ready();p,mid=self.imported_commit();state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(state['backend']['receipts'],[])
        self.assertIn(SAMPLE_ID,state['backend']['proposals'][0]['body']);self.assertEqual(self.complete(CLOUD,mid)['code'],'PRESENTED_SIMULATED_NOT_HUMAN_READ')
        with urlopen(self.url+'/expression/device/'+B+'.svg') as r:self.assertEqual(r.read().count(b'<polyline'),2)
        (Path(__file__).parent/'evidence/resource-cloud-flow-r10.json').write_text(json.dumps(self.get(),ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r10_actual_offline_nearby_import_receive_render_without_sql_payload(self):
        self.ready();self.send('network',online=False);self.send('network',B,online=False);p,mid=self.imported_commit(NEAR)
        self.assertEqual(self.get()['backend']['messages'],[]);self.assertEqual(self.get()['backend']['proposals'],[])
        raw=self.db.read_bytes()+Path(str(self.db)+'.safety.json').read_bytes();self.assertNotIn(resource()['content_sha256'].encode(),raw)
        self.assertEqual(self.complete(NEAR,mid)['code'],'NEARBY_PRESENTED_SIMULATED_NOT_HUMAN_READ');self.assertEqual(len(self.get()['nearby']['receipts']),2)
        (Path(__file__).parent/'evidence/resource-nearby-flow-r10.json').write_text(json.dumps(self.get(),ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r10_import_bad_payload_or_unknown_fields_has_zero_business_mutation(self):
        self.ready();before=self.get();p=resource();p['url']='https://FIC.invalid';resign(p)
        for fields in (dict(payload=p),dict(executable_confirmation=True)):
            with self.assertRaises(HTTPError) as exc:self.imp(**fields)
            self.assertEqual(exc.exception.code,400)
        after=self.get();self.assertEqual(after['backend'],before['backend']);self.assertEqual(after['nearby'],before['nearby'])
    def test_r10_changed_content_invalidates_both_route_confirmations(self):
        self.ready()
        for index,route in enumerate((CLOUD,NEAR)):
            d=self.imp(route)['payload'];old=self.ip(d,route,'FIC-OLD-'+str(index))['payload'];new=self.imp(route,resource(1),2)['payload']
            self.assertNotEqual(new['draft_id'],d['draft_id']);self.assertNotIn(self.ic(old,route)['code'],('COMMITTED_SIMULATED','TRANSPORT_ACCEPTED_SIMULATED'))
        self.assertEqual(self.get()['backend']['messages'],[]);self.assertEqual(self.get()['nearby']['messages'],[])
    def test_r10_edit_barrier_rejects_old_confirm_and_old_async_import_context(self):
        self.ready();ctx=self.editor_context();d=self.imp()['payload'];p=self.ep(d)['payload'];self.barrier(ctx)
        self.assertEqual(self.ec(p)['code'],'EDITOR_CHANGED_REIMPORT_REQUIRED');self.assertEqual(self.imp(context=ctx)['code'],'EDITOR_CONTEXT_CHANGED_REIMPORT_REQUIRED');self.assertEqual(self.get()['backend']['messages'],[])
    def test_r10_busy_barrier_restriction_survives_until_explicit_reimport(self):
        self.ready();d=self.imp()['payload'];p=self.ep(d)['payload'];lock=sqlite3.connect(self.db,timeout=1);lock.execute('BEGIN IMMEDIATE')
        try:
            with self.assertRaises(HTTPError) as exc:self.barrier()
            self.assertEqual(exc.exception.code,503);self.assertEqual(self.ec(p)['code'],'EDITOR_CHANGED_REIMPORT_REQUIRED')
        finally:lock.rollback();lock.close()
        self.send('network',online=True);self.assertEqual(self.ec(p)['code'],'EDITOR_CHANGED_REIMPORT_REQUIRED');self.assertFalse(self.get()['backend']['messages'])
        new=self.imp()['payload'];fresh=self.ep(new,'FIC-IMPORT-AFTER-FENCE')['payload'];self.assertEqual(self.ec(fresh)['code'],'COMMITTED_SIMULATED')
    def test_r10_route_change_invalidates_old_cloud_no_implicit_fallback(self):
        self.ready();d=self.imp()['payload'];p=self.ep(d)['payload'];self.imp(NEAR)
        self.assertNotEqual(self.ec(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.get()['backend']['messages'],[])
        with self.assertRaises(HTTPError):self.send('expression_import_draft',domain=RESOURCE_DOMAIN,resource=resource(),recipient=A,route=NEAR,editor_revision=2,**self.editor_context())
    def test_r10_import_binding_revision_and_digest_tamper_denied(self):
        self.ready();d=self.imp()['payload'];p=self.ep(d)['payload'];changed=copy.deepcopy(p['expression_binding']);changed['editor_revision']+=1
        self.assertEqual(self.ec(p,expression_binding=changed)['code'],'EXPRESSION_CONFIRMATION_BINDING_MISMATCH');self.assertNotEqual(self.ec(p,digest='0'*64)['code'],'COMMITTED_SIMULATED')
        with self.assertRaises(HTTPError):self.send('expression_draft',domain=DOMAIN,sample_id=SAMPLE_ID)
    def test_r10_repeat_import_is_idempotent_but_new_content_cannot_reuse_route_key(self):
        self.ready();d=self.imp()['payload'];again=self.imp()['payload'];self.assertEqual(d['draft_id'],again['draft_id']);self.ep(d,'FIC-IMPORT-KEY')
        near=self.imp(NEAR)['payload'];self.assertEqual(self.np(near,'FIC-IMPORT-KEY')['code'],'IDEMPOTENCY_CONFLICT')
    def test_r10_imported_replay_is_read_only_actual_svg(self):
        self.ready();_,mid=self.imported_commit(NEAR);self.complete(NEAR,mid);before=self.get();result=self.get('/api/expression/replay?actor='+B+'&message_id='+mid+'&route='+NEAR)
        self.assertEqual(result['code'],'LOCAL_REPLAY_READ_ONLY');self.assertEqual(len(result['frames']),25)
        with urlopen(self.url+'/expression/replay.svg?actor='+B+'&message_id='+mid+'&route='+NEAR+'&frame=24') as r:self.assertEqual(r.read().count(b'<polyline'),2)
        after=self.get();self.assertEqual(after['backend'],before['backend']);self.assertEqual(after['nearby'],before['nearby'])
    def test_r10_sender_preview_shows_complete_candidate_and_is_read_only(self):
        self.imp();before=self.get()
        with urlopen(self.url+'/expression/draft.svg?actor='+A+'&route='+CLOUD) as r:self.assertEqual(r.read().count(b'<polyline'),2)
        after=self.get();self.assertEqual(after['backend'],before['backend']);self.assertEqual(after['nearby'],before['nearby'])
        self.barrier()
        with urlopen(self.url+'/expression/draft.svg?actor='+A+'&route='+CLOUD) as r:self.assertEqual(r.read().count(b'<polyline'),0)
    def test_r10_restart_changes_editor_context_clears_nearby_keeps_cloud(self):
        self.ready();oldctx=self.editor_context();cp,cm=self.imported_commit();self.deliver(cm);np,nm=self.imported_commit(NEAR,'FIC-IMPORT-NEAR')
        self.stop();self.start();self.ready();state=self.get();self.assertNotEqual(self.editor_context()['editor_epoch'],oldctx['editor_epoch']);self.assertEqual(state['nearby']['messages'],[]);self.assertEqual(state['backend']['messages'][0]['id'],cm)
        self.assertEqual(self.imp(context=oldctx)['code'],'EDITOR_CONTEXT_CHANGED_REIMPORT_REQUIRED');self.assertIn('UNKNOWN',self.near('message_query',proposal_id=np['proposal_id'])['code'])
    def test_r10_corrupt_imported_received_cloud_payload_fails_render_no_resend(self):
        self.ready();p,mid=self.imported_commit();self.deliver(mid)
        with sqlite3.connect(self.db) as db:
            body=json.loads(db.execute('SELECT body FROM proposals WHERE id=?',(p['proposal_id'],)).fetchone()[0]);body['draft']['payload']['chunks'].pop();db.execute('UPDATE proposals SET body=? WHERE id=?',(json.dumps(body),p['proposal_id']))
        self.assertEqual(self.begin(mid)['code'],'RENDER_FAILED_SIMULATED');state=self.get();self.assertEqual(len(state['backend']['messages']),1);self.assertEqual(len(state['backend']['receipts']),1)
    def test_r10_fixed_samples_keep_r9_flow_in_new_gateway(self):
        self.ready();_,mid=self.commit();self.assertEqual(self.get()['backend']['messages'][0]['id'],mid)
    def test_r10_dynamic_resources_keep_cross_route_old_callback_gate(self):
        self.ready();_,cm=self.imported_commit(CLOUD,'FIC-DYNAMIC-CLOUD');self.deliver(cm);cr=self.begin(cm)['payload']['run_id']
        _,nm=self.imported_commit(NEAR,'FIC-DYNAMIC-NEAR');self.near('deliver',B,message_id=nm);nr=self.near_start(nm)['payload']['run_id']
        self.assertEqual(self.tick(cr,cm)['code'],'STALE_RENDER_CALLBACK')
        fresh=self.begin(cm)['payload']['run_id'];self.assertNotEqual(fresh,cr);self.assertEqual(self.near_tick(nr,nm)['code'],'STALE_RENDER_CALLBACK')
        self.assertEqual(len(self.get()['backend']['receipts']),1);self.assertEqual(len(self.get()['nearby']['receipts']),1)
