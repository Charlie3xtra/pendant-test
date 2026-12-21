"""Python standard-library-only local contract probe for a copied frozen r10 ZIP.
Run: python -B portable_freehand_contract.py --out /absolute/NEW-evidence-directory
No SSH, production URL, external network, installation or existing service control.
"""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from core import event,A,B
from expression_model import seal
NEAR='nearby_ble_simulated';CLOUD='cloud_simulated';EXP='expression_local_experiment';NEXP='expression_nearby_experiment'

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',required=True);args=ap.parse_args();out=Path(args.out).resolve()
    if out.exists():raise ValueError('--out must be a new directory; no existing evidence is overwritten')
    if out.is_relative_to(ROOT):raise ValueError('evidence must be outside the copied package')
    out.mkdir(parents=True);db=out/'FIC-portable.sqlite';opener=build_opener(ProxyHandler({}));children=[];checks=[];calls=[];processes=[];base=''
    def check(name,ok):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def launch():
        nonlocal base
        p=subprocess.Popen([sys.executable,'-B',str(ROOT/'resource_process_fixture.py'),str(db)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'})
        children.append(p);line=p.stdout.readline()
        if not line:raise RuntimeError('owned fixture failed to start: '+p.stderr.read())
        info=json.loads(line);processes.append(info);base=info['url'];check('owned server uses loopback',base.startswith('http://127.0.0.1:'));return p
    def stop(p):
        stdout,stderr=p.communicate('STOP\n',timeout=12)
        check('owned child stopped normally',p.returncode==0)
        (out/('child-'+str(p.pid)+'-stderr.txt')).write_text(stderr,encoding='utf-8')
    def get():
        with opener.open(base+'/api/state',timeout=4) as r:return json.load(r)
    def send(kind,actor=A,domain='unified_simulation',**kw):
        body=dict(domain=domain,event=event(kind,actor,**kw));req=Request(base+'/api/event',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with opener.open(req,timeout=4) as r:result=json.load(r)
        calls.append(dict(request=body,response=result));return result
    def ready():
        for who in (A,B):
            send('app_auth',who,principal='FIC-U-'+who[-1]);p=send('pair_begin',who);send('pair_confirm',who,input='physical_button',challenge=p['payload']['challenge']);send('network',who,online=True);send('sync',who)
        send('nearby',peer=B,reachable=True)
    def commit(route,key):
        ctx=get()['expression']['resource_import']
        resource=seal('FIC-EXPR-EDITOR','handwriting',[dict(at_ms=0,op='pen_down',point=[12,20]),dict(at_ms=240,op='move',point=[36,48]),dict(at_ms=480,op='pen_up'),dict(at_ms=900,op='pen_down',point=[72,52]),dict(at_ms=1260,op='move',point=[88,76]),dict(at_ms=1500,op='pen_up')],duration=3000)
        d=send('expression_import_draft',domain='expression_resource_experiment',editor_epoch=ctx['editor_epoch'],edit_sequence=ctx['edit_sequence'],resource=resource,route=route,recipient=B,editor_revision=1)['payload'];extra=dict(route=NEAR) if route==NEAR else {};domain=NEXP if route==NEAR else EXP
        p=send('expression_preview',domain=domain,draft_id=d['draft_id'],idempotency_key=key,**extra)['payload'];fields={k:p[k] for k in ('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding')}
        result=send('expression_confirm',domain=domain,input='physical_button',**fields,**extra);return p,result['payload']['message_id']
    result='FAIL';error=None
    try:
        child=launch();ready();initial_editor=get()['expression']['resource_import'];cp,cm=commit(CLOUD,'FIC-PORTABLE-CLOUD');send('deliver',B,'local_sqlite',message_id=cm)
        cr=send('expression_render_start',B,EXP,message_id=cm)['payload']['run_id'];send('network',online=False);send('network',B,online=False)
        np,nm=commit(NEAR,'FIC-PORTABLE-NEAR');state=get();check('offline Nearby link has no receive or cloud save claim',not state['state']['devices'][A]['online'] and not state['state']['devices'][B]['online'] and len(state['nearby']['messages'])==1 and state['nearby']['receipts']==[] and len(state['backend']['messages'])==1)
        cache=state['expression']['permission_cache'];check('cache source and unknown remote revocation risk explicit',cache['devices'][A]['source']=='LAST_SYNCED_SIMULATED_SNAPSHOT' and 'UNKNOWN' in cache['remote_unsynced_revocation'])
        send('deliver',B,NEXP,route=NEAR,message_id=nm);nr=send('expression_render_start',B,NEXP,route=NEAR,message_id=nm)['payload']['run_id'];send('network',B,online=True)
        check('old cloud callback cannot advance Nearby head',send('expression_render_tick',B,EXP,message_id=cm,run_id=cr,delta_ms=120)['code']=='STALE_RENDER_CALLBACK')
        for _ in range(25):send('expression_render_tick',B,NEXP,route=NEAR,message_id=nm,run_id=nr,delta_ms=120)
        state=get();check('Nearby receive and completed presentation are separate RAM receipts',len(state['nearby']['receipts'])==2 and len(state['backend']['receipts'])==1)
        send('nearby',peer=B,reachable=False);q=send('message_query',domain=NEXP,route=NEAR,proposal_id=np['proposal_id']);check('link loss query unknown no resend or cloud fallback','UNKNOWN' in q['code'] and not q['payload']['resend'] and not q['payload']['cloud_fallback'])
        send('local_friends',B,enabled=False);check('known withdrawal denies original Nearby query',send('message_query',domain=NEXP,route=NEAR,proposal_id=np['proposal_id'])['code']=='FRIEND_PERMISSION_DENIED')
        send('local_friends',B,enabled=True)  # Explicit fixture recovery; restart never restores withdrawn permission.
        before=get();stop(child);child=launch();initial=get();check('actual new OS process',processes[0]['pid']!=processes[1]['pid']);check('new process changes editor epoch',initial['expression']['resource_import']['editor_epoch']!=initial_editor['editor_epoch']);check('restart clears Nearby proofs and display head',all(initial['nearby'][k]==[] for k in ('messages','receipts','runs','proposals')) and initial['expression']['display_heads']=={})
        check('cloud keeps full imported candidate',any('FIC-EXPR-EDITOR-CANDIDATE' in p['body'] for p in initial['backend']['proposals']));check('cloud saved ID and received receipt survive',len(initial['backend']['messages'])==1 and initial['backend']['messages'][0]['id']==cm and len(initial['backend']['receipts'])==1)
        ready();q=send('message_query',domain=NEXP,route=NEAR,proposal_id=np['proposal_id']);check('old Nearby result after restart remains unknown','UNKNOWN' in q['code'] and not q['payload']['resend'] and not q['payload']['cloud_fallback'])
        check('cloud original ID still queries same commit',send('message_query',domain='local_sqlite',proposal_id=cp['proposal_id'])['payload']['message_id']==cm)
        final=get();check('no restart auto task or notification',final['nearby']['messages']==[] and final['nearby']['message_retry_queue']==[] and final['nearby']['notifications_created']==0);result='PASS'
    except Exception as exc:error=type(exc).__name__+': '+str(exc)
    finally:
        for p in children:
            if p.poll() is None:stop(p)
        hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
        report=dict(result=result,error=error,scope='SYNTHETIC_ONLY',execution_location='CALLER_ENVIRONMENT_NOT_INFERRED',python=sys.version,processes=processes,checks=checks,calls=calls,source_hashes=hashes,production_server='NOT_CONNECTED',ssh='NOT_USED',radio='NOT_EXECUTED',browser='NOT_EXECUTED',authentication='FICTIONAL_FIXTURE_ONLY')
        (out/'contract-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(result=result,checks=len(checks),error=error,receipt=str(out/'contract-receipt.json'))))
    return 0 if result=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
