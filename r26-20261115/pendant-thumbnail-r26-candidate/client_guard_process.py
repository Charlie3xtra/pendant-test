"""Private owned test controls, never exposed as HTTP administration routes."""
from pathlib import Path
import argparse,hashlib,json,os,sys,threading
sys.dont_write_bytecode=True
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--package',required=True);ap.add_argument('--owned-root',required=True);args=ap.parse_args();ROOT=Path(args.package).resolve();sys.path.insert(0,str(ROOT))
    from png_subset_service import server
    from video_repository_contract import ViewerContext,PairPrincipal
    from video_pairing_service import VERSION,token_hash
    from identity_service import IdentityConfig,IdentityError
    from contact_service import ContactConfig
    from contextlib import closing
    def load(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
    owned=Path(args.owned_root);owned.mkdir(parents=True,exist_ok=True);clock=[1800000000]
    http=server(owned/'FIC-core.sqlite',software_root=owned/'FIC-plan-root',video_root=owned/'FIC-video-root',explicit_sqlite_candidate=True,provision=load('references/qa-v5/FIC-provision.json'),config=IdentityConfig(17,600),contact_config=ContactConfig(256,120),profile=load('CONTACTS-FIC-PROFILE.json'),software_profile=load('SOFTWARE-LAB-PROFILE.json'),video_profile=load('PAIRING-VIDEO-SQLITE-PROFILE.json'),png_profile=load('PNG-SUBSET-PROFILE.json'),clock=lambda:clock[0])
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();saved_owners={}
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),repository_epoch=http.gateway.video.repo.epoch)),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
            body=json.loads(line);op=body['op'];g=http.gateway
            with g.lock:
                if op=='advance-clock':clock[0]+=body['seconds'];result=dict(code='OWNED_CLOCK_CHANGED')
                elif op=='fail-next-video-commit':
                    def fail():g.video.repo.before_commit=None;raise RuntimeError('OWNED_VIDEO_RECEIPT_CHECKPOINT')
                    g.video.repo.before_commit=fail;result=dict(code='OWNED_FAULT_ARMED')
                elif op in ('drop-owner','restore-owner'):
                    account=body['account']
                    if account not in ('FIC-U-A','FIC-U-B','FIC-U-C'):raise ValueError('FIC_ONLY')
                    with closing(g.connection()) as db,db:
                        if op=='drop-owner':
                            saved_owners[account]=[dict(r) for r in db.execute('SELECT * FROM identity_device_access WHERE owner_id=?',(account,))];db.execute('DELETE FROM identity_device_access WHERE owner_id=?',(account,))
                        else:
                            for row in saved_owners.pop(account):
                                keys=list(row);db.execute('INSERT INTO identity_device_access('+','.join(keys)+') VALUES('+','.join('?' for _ in keys)+')',tuple(row[k] for k in keys))
                    result=dict(code='OWNED_QUALIFICATION_FACT_CHANGED')
                elif op=='expiry-only-internal-frame':
                    # Isolate expiry with the stored binding, without changing SQL
                    # or pretending this bypass of HTTP auth is public acceptance.
                    link=g.video.repo.get_link(token_hash(body['handle']));ctx=ViewerContext(link['principal'],link['session_binding'])
                    try:g.video.frame(ctx,dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,handle=body['handle'],second=0,expected_repository_epoch=g.video.repo.epoch));result=dict(status=200)
                    except IdentityError as e:result=dict(status=e.status,error=e.code)
                elif op=='source-audit':
                    files={}
                    for module in list(sys.modules.values()):
                        value=getattr(module,'__file__',None)
                        if value:
                            path=Path(value).resolve()
                            if path.is_file() and ROOT in path.parents:files[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
                    result=dict(loaded_source_hashes=files)
                else:raise ValueError('OWNED_TEST_CONTROL_ONLY')
            print(json.dumps(dict(result=result)),flush=True)
    finally:http.shutdown();http.server_close();thread.join(3)
