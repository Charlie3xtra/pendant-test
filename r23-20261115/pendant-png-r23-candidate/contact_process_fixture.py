"""Owned FIC HTTP process and restrictive-only private stdin controls. No external send."""
from pathlib import Path
import json,os,sys,threading,time
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from contact_service import server,ContactConfig,VERSION
from identity_service import IdentityConfig
from runtime_node import discover_node
if __name__=='__main__':
    node=discover_node();profile=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'));c=profile['experimental_config'];clock=[int(time.time())];offset=[0]
    now=lambda:int(time.time())+offset[0]
    provision=json.loads((ROOT/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8'))
    http=server(Path(sys.argv[1]),port=int(sys.argv[3]) if len(sys.argv)>3 else 0,config=IdentityConfig(17,600),contact_config=ContactConfig(c['max_text_codepoints'],c['preview_ttl_seconds']),profile=profile,clock=now,provision=provision)
    t=threading.Thread(target=http.serve_forever,daemon=True);t.start();print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),interface_version=VERSION,scope='SYNTHETIC_CONTACT_TEXT_ONLY',existing_node=dict(path=node.path,version=node.version,discovery=node.discovery))),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
            try:
                cmd=json.loads(line);op=cmd['op']
                if op in ('revoke','directory'):result=http.gateway.fixture_restrict(op,cmd['owner'],cmd.get('entry_id'),cmd['expected_revision'])
                elif op=='advance-clock' and type(cmd['seconds']) is int and 0<=cmd['seconds']<=3600:offset[0]+=cmd['seconds'];result=dict(code='FIC_CLOCK_ADVANCED',seconds=cmd['seconds'])
                else:raise ValueError('RESTRICTIVE_OWNED_FIC_CONTROL_ONLY')
                print(json.dumps(dict(control_id=cmd.get('control_id'),result=result)),flush=True)
            except Exception as e:print(json.dumps(dict(control_error=type(e).__name__)),flush=True)
    finally:http.shutdown();http.server_close();t.join(3)
