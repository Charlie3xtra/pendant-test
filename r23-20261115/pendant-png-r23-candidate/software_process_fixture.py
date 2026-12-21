"""Owned real process. Only restrictive contacts, plan worker and test clock stdin."""
from pathlib import Path
import json,os,sys,threading,time
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from software_service import server
from software_bridge import VERSION
from contact_service import ContactConfig
from identity_service import IdentityConfig
from runtime_node import discover_node

if __name__=='__main__':
    node=discover_node();offset=[0];clock=lambda:int(time.time())+offset[0]
    http=server(Path(sys.argv[1]),software_root=Path(sys.argv[2]),provision=json.loads((ROOT/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8')),config=IdentityConfig(17,600),clock=clock,contact_config=ContactConfig(256,120),profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8')),software_profile=json.loads((ROOT/'SOFTWARE-LAB-PROFILE.json').read_text(encoding='utf-8')))
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),interface_version=VERSION,scope='SYNTHETIC_ONLY',voice='A03_FAKE_ONLY',retention='A05_PLAN_ONLY',existing_node=dict(path=node.path,version=node.version,discovery=node.discovery))),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
            try:
                body=json.loads(line);op=body['op']
                if op=='advance-clock' and type(body['seconds']) is int and 0<=body['seconds']<=31*86400:offset[0]+=body['seconds'];result=dict(code='FIC_TEST_CLOCK_ADVANCED')
                elif op=='lab-cleanup':result=http.gateway.software.cleanup_plan()
                elif op in ('revoke','directory'):result=http.gateway.fixture_restrict(op,body['owner'],body.get('entry_id'),body['expected_revision'])
                else:raise ValueError('OWNED_TEST_CONTROL_ONLY')
                print(json.dumps(dict(control_id=body.get('control_id'),result=result)),flush=True)
            except Exception as e:print(json.dumps(dict(control_error=type(e).__name__)),flush=True)
    finally:http.shutdown();http.server_close();thread.join(3)
