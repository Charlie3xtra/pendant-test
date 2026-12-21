import json,os,subprocess,sys,unittest,uuid
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
from core import event,A,B
from expression_service import DOMAIN
from nearby_expression import NEAR
from nearby_expression_service import NEAR_DOMAIN

class NearbyProcessTests(unittest.TestCase):
    def test_r9_real_process_restart_clears_nearby_keeps_cloud_without_auto_tasks(self):
        root=Path(__file__).resolve().parent;scratch=root.parents[1]/'work/r9-process'/uuid.uuid4().hex;scratch.mkdir(parents=True);db=scratch/'FIC.sqlite';opener=build_opener(ProxyHandler({}));children=[]
        def launch():
            p=subprocess.Popen([sys.executable,'-B',str(root/'r9_process_fixture.py'),str(db)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env={**os.environ,'PYTHONIOENCODING':'utf-8'})
            children.append(p);line=p.stdout.readline();self.assertTrue(line,'child failed to start');info=json.loads(line);return p,info
        def stop(p):
            stdout,stderr=p.communicate('STOP\n',timeout=10);self.assertEqual(p.returncode,0,stderr)
        p,first=launch();base=first['url']
        def get():
            with opener.open(base+'/api/state',timeout=3) as r:return json.load(r)
        def send(kind,actor=A,domain='unified_simulation',**fields):
            req=Request(base+'/api/event',data=json.dumps(dict(domain=domain,event=event(kind,actor,**fields))).encode(),headers={'Content-Type':'application/json'})
            with opener.open(req,timeout=3) as r:return json.load(r)
        def ready():
            for who in (A,B):
                send('app_auth',who,principal='FIC-U-'+who[-1]);challenge=send('pair_begin',who)['payload']['challenge'];send('pair_confirm',who,input='physical_button',challenge=challenge);send('network',who,online=True);send('sync',who)
            send('nearby',peer=B,reachable=True)
        def commit(route,key):
            d=send('expression_draft',domain=DOMAIN,sample_id='FIC-EXPR-PAPER-STAR',recipient=B,route=route)['payload'];domain=NEAR_DOMAIN if route==NEAR else DOMAIN;extra=dict(route=NEAR) if route==NEAR else {}
            preview=send('expression_preview',domain=domain,draft_id=d['draft_id'],idempotency_key=key,**extra)['payload'];fields={k:preview[k] for k in ('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding')}
            mid=send('expression_confirm',domain=domain,input='physical_button',**fields,**extra)['payload']['message_id'];return preview,mid
        try:
            ready();cp,cm=commit('cloud_simulated','FIC-PROC-CLOUD');send('deliver',B,'local_sqlite',message_id=cm)
            np,nm=commit(NEAR,'FIC-PROC-NEAR');send('deliver',B,NEAR_DOMAIN,route=NEAR,message_id=nm)
            nr=send('expression_render_start',B,NEAR_DOMAIN,route=NEAR,message_id=nm)['payload']['run_id'];send('expression_render_tick',B,NEAR_DOMAIN,route=NEAR,run_id=nr,message_id=nm,delta_ms=120)
            before=get();stop(p);p,second=launch();base=second['url'];self.assertNotEqual(first['pid'],second['pid']);initial=get()
            self.assertEqual(initial['nearby']['messages'],[]);self.assertEqual(initial['nearby']['receipts'],[]);self.assertEqual(initial['nearby']['runs'],[]);self.assertEqual(initial['nearby']['proposals'],[]);self.assertEqual(initial['expression']['display_heads'],{})
            self.assertEqual([m['id'] for m in initial['backend']['messages']],[cm]);self.assertEqual(len(initial['backend']['receipts']),1);self.assertFalse(initial['state']['devices'][A]['bound'])
            ready();query=send('message_query',domain=NEAR_DOMAIN,route=NEAR,proposal_id=np['proposal_id']);self.assertIn('UNKNOWN',query['code']);self.assertFalse(query['payload']['resend']);self.assertFalse(query['payload']['cloud_fallback'])
            self.assertEqual(send('message_query',domain='local_sqlite',proposal_id=cp['proposal_id'])['payload']['message_id'],cm)
            final=get();self.assertEqual(final['nearby']['message_retry_queue'],[]);self.assertEqual(final['nearby']['messages'],[])
            report=dict(result='PASS',processes=[first,second],distinct_os_processes=True,cloud_message=cm,nearby_message=nm,before=before,after_startup=initial,original_query=query,final=final,transport='ACTUAL_OWNED_LOOPBACK_HTTP',radio='NOT_EXECUTED',production='NOT_CONNECTED')
            (root/'evidence/nearby-process-restart-r9.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        finally:
            for child in children:
                if child.poll() is None:stop(child)
