"""Actual 127.0.0.1 HTTP + SQLite tests, using exclusively fictional event data."""
import json,uuid,threading,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from core import event,A,B,UnifiedSim
from local_interactive import server,safe_svg
from provision_bridge import load_provision

class LocalHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.provision=load_provision()
    def setUp(self):
        scratch=Path(__file__).resolve().parents[2]/'work/http-tests'/uuid.uuid4().hex
        scratch.mkdir(parents=True,exist_ok=False);self.db=scratch/'FIC.sqlite';self.start()
    def start(self):
        self.http=server(self.db,0,self.provision);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def stop(self):self.http.shutdown();self.http.server_close();self.thread.join(3)
    def tearDown(self):self.stop()  # Retain only synthetic SQLite evidence inside this task's work/.
    def get(self,path='/api/state'):
        with urlopen(self.url+path,timeout=3) as r:return json.load(r)
    def send(self,kind,actor=A,domain='unified_simulation',**kw):
        req=Request(self.url+'/api/event',data=json.dumps(dict(domain=domain,event=event(kind,actor,**kw))).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=3) as r:return json.load(r)
    def ready(self):
        for who in (A,B):
            self.send('app_auth',who,principal='FIC-U-'+who[-1]);p=self.send('pair_begin',who)['payload']
            self.send('pair_confirm',who,input='physical_button',challenge=p['challenge']);self.send('network',who,online=True);self.send('sync',who)
        self.send('nearby',peer=B,reachable=True)
    def preview(self,key='FIC-K-1'):
        return self.send('message_preview',domain='local_sqlite',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO',idempotency_key=key)
    def confirm(self,p,**kw):
        fields={k:p[k] for k in ('proposal_id','revision','digest','challenge')};fields.update(input='physical_button',**kw)
        return self.send('message_confirm',domain='local_sqlite',**fields)
    def test_unbound_http_welcome_and_private_video_gate(self):
        self.assertEqual(self.send('boot')['code'],'OFFLINE_PUBLIC_WELCOME')
        self.assertEqual(self.send('private_video',choice='play')['code'],'APP_IDENTITY_AND_BINDING_REQUIRED')
        with urlopen(self.url+'/assets/'+A+'.svg') as r:root=ET.fromstring(r.read())
        self.assertEqual(root.attrib['viewBox'],'0 0 128 128')
        self.assertFalse(self.get()['provision']['factory_ready'])
    def test_imported_eleventh_descriptor_plays_offline_baseline_still_missing(self):
        placed=self.send('provisioned_nfc_place',uid_fixture=self.provision['nfc_aliases'][10]['source_uid'])
        self.assertEqual(placed['payload']['nfc_alias_resolution']['tag'],'FIC-NFC-11');self.send('tick',ms=120)
        self.assertEqual(self.get()['state']['devices'][A]['record']['playing_track_simulated'],'FIC-TRACK-11')
        with urlopen(self.url+'/assets/'+A+'.svg') as r:svg=r.read().decode()
        self.assertIn('合成曲目 11',svg);self.assertNotIn('夏夜散步',svg)
        self.send('record',command={'kind':'remove'});self.assertIsNone(self.get()['state']['devices'][A]['record']['playing_track_simulated'])
        baseline=UnifiedSim();baseline.dispatch(event('record',command={'kind':'place','tag':'FIC-NFC-11'}));baseline.dispatch(event('tick',ms=120))
        self.assertIsNone(baseline.devices[A]['record'].playing)
    def test_cloud_cannot_bypass_binding_grants(self):
        self.assertEqual(self.preview()['code'],'FRIEND_PERMISSION_DENIED')
        self.assertEqual(self.get()['backend']['messages'],[])
    def test_actual_http_sqlite_three_layer_flow_and_dedup(self):
        self.ready();p=self.preview()['payload'];mid=self.confirm(p)['payload']['message_id']
        s=self.get();self.assertEqual(len(s['backend']['messages']),1);self.assertEqual(s['backend']['receipts'],[]);self.assertFalse(s['state']['messages'])
        self.assertEqual(self.send('present',B,'local_sqlite',message_id=mid)['code'],'NOT_RECEIVED')
        self.assertEqual(self.send('deliver',B,'local_sqlite',message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')
        self.assertEqual(len(self.get()['backend']['receipts']),1)
        self.assertEqual(self.send('deliver',B,'local_sqlite',message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED')
        self.assertEqual(self.send('present',B,'local_sqlite',message_id=mid)['code'],'PRESENTED_SIMULATED_NOT_HUMAN_READ')
        self.assertEqual(len(self.get()['backend']['receipts']),2)
    def test_restart_keeps_sqlite_and_requires_reestablished_fixture_permissions(self):
        self.ready();p=self.preview()['payload'];mid=self.confirm(p)['payload']['message_id'];self.send('deliver',B,'local_sqlite',message_id=mid)
        self.stop();self.start()
        self.assertFalse(self.get()['state']['devices'][A]['bound'])
        self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'FRIEND_PERMISSION_DENIED')
        self.ready();self.assertEqual(self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['payload']['message_id'],mid)
        self.assertEqual(self.send('deliver',B,'local_sqlite',message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED')
        self.assertEqual(len(self.get()['backend']['messages']),1)
    def test_disconnect_experiment_and_fresh_preview(self):
        self.ready();p=self.preview()['payload'];self.send('network',online=False);self.send('network',online=True)
        self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED')
        self.assertFalse(self.get()['backend']['messages'])
        fresh=self.preview('FIC-K-2')['payload'];self.assertEqual(self.confirm(fresh)['code'],'COMMITTED_SIMULATED')
    def test_preview_idempotency_and_confirmation_binding(self):
        self.ready();p=self.preview()['payload'];again=self.preview()
        self.assertEqual(again['code'],'PREVIEW_REPLAY_SIMULATED');self.assertEqual(again['payload']['proposal_id'],p['proposal_id'])
        self.assertEqual(self.confirm(p,digest='wrong')['code'],'CONFIRMATION_MISMATCH')
        self.assertEqual(self.confirm(p)['code'],'COMMITTED_SIMULATED');self.assertEqual(self.confirm(p)['code'],'QUERY_ORIGINAL_ONLY')
    def test_nearby_does_not_create_sqlite_cloud_messages(self):
        self.ready();self.send('network',online=False)
        p=self.send('message_preview',route='nearby_ble_simulated',candidate='FIC-CANDIDATE-HELLO')['payload']
        mid=self.send('message_confirm',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')})['payload']['message_id']
        self.send('deliver',B,message_id=mid);self.assertEqual(self.get()['backend']['messages'],[])
        self.assertEqual(len(self.get()['state']['devices'][B]['inbox']),1)
    def test_permissions_and_recipient_binding_block_delivery(self):
        self.ready();p=self.preview()['payload'];mid=self.confirm(p)['payload']['message_id']
        self.assertEqual(self.send('deliver',A,'local_sqlite',message_id=mid)['code'],'MESSAGE_NOT_FOUND')
        self.send('local_friends',B,enabled=False)
        self.assertEqual(self.send('deliver',B,'local_sqlite',message_id=mid)['code'],'FRIEND_PERMISSION_DENIED')
    def test_loopback_origin_and_static_file_allowlist(self):
        req=Request(self.url+'/api/reset',data=b'{}',headers={'Content-Type':'application/json','Origin':'https://example.invalid'})
        with self.assertRaises(HTTPError) as e:urlopen(req,timeout=3)
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(HTTPError) as e:urlopen(self.url+'/../core.py',timeout=3)
        self.assertEqual(e.exception.code,404)
        self.assertEqual(self.http.server_address[0],'127.0.0.1')

if __name__=='__main__':unittest.main(verbosity=2)
