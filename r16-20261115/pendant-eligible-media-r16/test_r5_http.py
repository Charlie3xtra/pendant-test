"""R5 local-wrapper regressions; no production server or A06 handler replacement."""
import concurrent.futures,http.client,json,socket,sqlite3,subprocess,unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
from unittest.mock import patch
from local_interactive import Handler
from test_local_interactive import LocalHTTPTests
from provision_bridge import node_path

class R5HTTPTests(LocalHTTPTests):
    def raw(self,body,headers=None):
        req=Request(self.url+'/api/event',data=body,headers=headers or {'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=3) as r:return r.status,json.load(r)
        except HTTPError as e:return e.code,json.loads(e.read())
    def test_r5_replayed_preview_payload_matches_first_and_does_not_renew(self):
        self.ready();p=self.preview()['payload'];r=self.preview()
        self.assertEqual(r['code'],'PREVIEW_REPLAY_SIMULATED');self.assertEqual(r['payload'],p)
        self.confirm(p);self.assertEqual(self.preview()['code'],'QUERY_ORIGINAL_ONLY')
        self.assertEqual(self.send('message_cancel',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'ALREADY_SUBMITTED_QUERY_ONLY')
        self.assertEqual(len(self.get()['backend']['messages']),1)
    def test_r5_cancel_and_stale_preview_keys_never_restore_confirmability(self):
        self.ready();p=self.preview()['payload']
        self.assertEqual(self.send('message_cancel',domain='local_sqlite',proposal_id=p['proposal_id'])['code'],'CANCELLED_NOT_SENT')
        self.assertEqual(self.confirm(p)['code'],'NEW_PREVIEW_REQUIRED');self.assertEqual(self.preview()['code'],'NEW_PREVIEW_REQUIRED')
        fresh=self.preview('FIC-R5-NEW')['payload'];self.send('network',online=False);self.send('network',online=True)
        self.assertEqual(self.preview('FIC-R5-NEW')['code'],'NEW_PREVIEW_REQUIRED');self.assertFalse(self.get()['backend']['messages'])
    def test_r5_expired_replay_never_refreshes_deadline(self):
        self.ready();p=self.preview()['payload']
        with sqlite3.connect(self.db) as db:db.execute('UPDATE proposals SET expires_ms=0 WHERE id=?',(p['proposal_id'],))
        self.assertEqual(self.preview()['code'],'PROPOSAL_EXPIRED_EXPERIMENT')
        self.assertEqual(self.get()['backend']['proposals'][0]['expires_ms'],0)
    def test_r5_wrapper_rejects_duplicate_json_utf8_types_and_nesting(self):
        for body in (b'{"domain":"local_sqlite","domain":"unified_simulation"}',b'\xff',b'{"x":NaN}',b'['*40+b'0'+b']'*40):
            status,data=self.raw(body);self.assertEqual(status,400);self.assertEqual(data['error'],'INVALID_SYNTHETIC_REQUEST')
        bad={'domain':'local_sqlite','event':{'scope':'SYNTHETIC_ONLY','protocol_version':'pendant-sim/0.1','actor':'FIC-D-A','kind':'message_confirm','revision':True}}
        self.assertEqual(self.raw(json.dumps(bad).encode())[0],400)
    def test_r5_length_transfer_encoding_and_timeout_errors_are_json(self):
        def wire(headers,body=b''):
            with socket.create_connection(('127.0.0.1',self.http.server_port),timeout=2) as s:
                request=b'POST /api/event HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n'+headers+b'\r\n'+body
                s.sendall(request);chunks=[]
                while True:
                    data=s.recv(8192)
                    if not data:break
                    chunks.append(data)
                head,payload=b''.join(chunks).split(b'\r\n\r\n',1);return int(head.split()[1]),json.loads(payload)
        for headers in (b'',b'Content-Length: 2\r\nContent-Length: 2\r\n',b'Content-Length: 2\r\nTransfer-Encoding: chunked\r\n'):
            self.assertEqual(wire(headers,b'{}')[0],400)
        self.assertEqual(wire(b'Content-Length: 65537\r\n')[0],413)
        self.http.body_timeout_seconds=0.1
        self.assertEqual(wire(b'Content-Length: 20\r\n',b'{')[0],408)
    def test_r5_storage_errors_are_503_without_sql_details(self):
        self.ready()
        with patch.object(self.http.gateway.store,'dispatch',side_effect=sqlite3.OperationalError('FIC_SQL_DETAIL_DO_NOT_RETURN')):
            status,data=self.raw(json.dumps({'domain':'local_sqlite','event':{'scope':'SYNTHETIC_ONLY','protocol_version':'pendant-sim/0.1','actor':'FIC-D-A','kind':'message_preview','route':'cloud_simulated','candidate':'FIC-CANDIDATE-HELLO','idempotency_key':'FIC-K-ERR'}}).encode())
        self.assertEqual(status,503);self.assertEqual(data,{'error':'LOCAL_STORE_UNAVAILABLE'})
    def test_r5_concurrent_confirmations_commit_only_once(self):
        self.ready();p=self.preview()['payload']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:rows=list(pool.map(lambda _:self.confirm(p),range(8)))
        self.assertEqual(sum(r['code']=='COMMITTED_SIMULATED' for r in rows),1)
        self.assertTrue(all(r['code'] in ('COMMITTED_SIMULATED','QUERY_ORIGINAL_ONLY') for r in rows))
        self.assertEqual(len(self.get()['backend']['messages']),1)
    def test_r5_lost_commit_reply_queries_original_without_new_message(self):
        self.ready();p=self.preview()['payload']
        class DropReply(Handler):
            def reply(handler,status,data,mime='application/json; charset=utf-8'):
                if isinstance(data,dict) and data.get('code')=='COMMITTED_SIMULATED' and data.get('event',{}).get('kind')=='message_confirm':
                    handler.close_connection=True;handler.connection.shutdown(socket.SHUT_RDWR);handler.connection.close();return
                return super().reply(status,data,mime)
        self.http.RequestHandlerClass=DropReply
        with self.assertRaises((http.client.RemoteDisconnected,ConnectionError)):self.confirm(p)
        query=self.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])
        self.assertEqual(query['code'],'COMMITTED_SIMULATED');self.assertEqual(self.confirm(p)['code'],'QUERY_ORIGINAL_ONLY')
        self.assertEqual(len(self.get()['backend']['messages']),1)
    def test_r5_ui_new_preview_cancel_switch_and_reload_correlation(self):
        root=Path(__file__).resolve().parent
        r=subprocess.run([node_path(),str(root/'ui-correlation-check.mjs'),self.url,'after'],capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(r.returncode,0,r.stderr);report=json.loads(r.stdout);self.assertEqual(report['result'],'PASS')
        (root/'evidence/ui-correlation-after-r5.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        self.stop();self.start()
        restarted=subprocess.run([node_path(),str(root/'ui-correlation-check.mjs'),self.url,'resume'],capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(restarted.returncode,0,restarted.stderr);resumed=json.loads(restarted.stdout)
        self.assertEqual(resumed['result'],'PASS')
        (root/'evidence/ui-correlation-restart-r5.json').write_text(json.dumps(resumed,ensure_ascii=False,indent=2),encoding='utf-8')
