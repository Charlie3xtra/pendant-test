"""Owned unified PNG subset candidate. New roots or exact bound R20 roots; no migration."""
from pathlib import Path
import argparse,hashlib,json,os,sys,threading,time
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from png_subset_service import server,GUARD_SHA
from video_sqlite_repository import SOURCE_SHA
from contact_service import ContactConfig
from identity_service import IdentityConfig

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--db',required=True);a.add_argument('--plan-root',required=True);a.add_argument('--video-root',required=True);a.add_argument('--explicit-sqlite-candidate',action='store_true');a.add_argument('--test-clock',type=int);a=a.parse_args()
    if not a.explicit_sqlite_candidate:raise ValueError('EXPLICIT_SQLITE_CANDIDATE_REQUIRED')
    offset=[0];clock=lambda:(a.test_clock if a.test_clock is not None else int(time.time()))+offset[0]
    db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True)
    http=server(db,software_root=Path(a.plan_root),video_root=Path(a.video_root),explicit_sqlite_candidate=True,provision=json.loads((ROOT/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8')),config=IdentityConfig(17,600),contact_config=ContactConfig(256,120),profile=json.loads((ROOT/'CONTACTS-FIC-PROFILE.json').read_text(encoding='utf-8')),software_profile=json.loads((ROOT/'SOFTWARE-LAB-PROFILE.json').read_text(encoding='utf-8')),video_profile=json.loads((ROOT/'PAIRING-VIDEO-SQLITE-PROFILE.json').read_text(encoding='utf-8')),png_profile=json.loads((ROOT/'PNG-SUBSET-PROFILE.json').read_text(encoding='utf-8')),clock=clock)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),repository_epoch=http.gateway.video.repo.epoch,video_repository='A08_SQLITE_ADAPTER_CANDIDATE',durability_implemented=True,durability_accepted=False,A08_SQLite_executed=True,upstream_source_sha256=SOURCE_SHA,A06_guard_sha256=GUARD_SHA,png_semantics='OPAQUE_NO_ANCILLARY_V1',full_png_decoder=False)),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
            body=json.loads(line)
            if body.get('op')=='advance-clock' and a.test_clock is not None and type(body.get('seconds')) is int and -3600<=body['seconds']<=3600:
                offset[0]+=body['seconds'];result=dict(code='OWNED_TEST_CLOCK_CHANGED')
            elif body.get('op')=='source-audit':
                loaded={}
                for module in list(sys.modules.values()):
                    value=getattr(module,'__file__',None)
                    if not value:continue
                    path=Path(value).resolve()
                    if path.is_file() and ROOT in path.parents:loaded[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
                result=dict(loaded_source_hashes=loaded,A08_SQLite_module_loaded=loaded.get('vendor/a08_sqlite_cleanup/synthetic_backend.py')==SOURCE_SHA,memory_repository_loaded='video_memory_fixture.py' in loaded,A06_guard_loaded=loaded.get('vendor/a06_png_r3/png_guard.py')==GUARD_SHA,FixtureGateway_loaded=any(n.endswith('fixture_gateway.py') for n in loaded))
            else:raise ValueError('OWNED_TEST_CONTROL_ONLY')
            print(json.dumps(dict(result=result)),flush=True)
    finally:http.shutdown();http.server_close();thread.join(3)
