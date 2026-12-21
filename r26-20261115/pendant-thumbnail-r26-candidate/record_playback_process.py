"""Owned r25 player: localhost control, local synthetic WAV, silent fake sink."""
from pathlib import Path
import argparse,hashlib,json,os,sys,threading
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from record_player_service import server
from record_player_model import load_profile
from record_mapping_bridge import read_profile
from vendor.turntable_mapping_f805.mapping import MappingError
from identity_service import IdentityConfig
from contact_service import ContactConfig
from video_sqlite_repository import safe_path

def load(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-root',type=Path,required=True);p.add_argument('--explicit-r25',action='store_true');p.add_argument('--player-profile',type=Path);a=p.parse_args()
    if not a.explicit_r25:raise ValueError('EXPLICIT_R25_SYNTHETIC_PLAYER_REQUIRED')
    run=safe_path(a.run_root)
    if not run.name.startswith('FIC-'):raise ValueError('FIC_OWN_PLAYER_ROOT_REQUIRED')
    run.mkdir(parents=True,exist_ok=True)
    pp=json.loads(a.player_profile.read_text(encoding='utf-8')) if a.player_profile else load_profile()
    http=server(run/'FIC-core.sqlite',software_root=run/'FIC-plan',video_root=run/'FIC-video',mapping_root=run/'FIC-mapping',mapping_profile=read_profile(),player_profile=pp,explicit_sqlite_candidate=True,
                provision=load('references/qa-v5/FIC-provision.json'),config=IdentityConfig(17,600),contact_config=ContactConfig(256,120),profile=load('CONTACTS-FIC-PROFILE.json'),software_profile=load('SOFTWARE-LAB-PROFILE.json'),video_profile=load('PAIRING-VIDEO-SQLITE-PROFILE.json'),png_profile=load('PNG-SUBSET-PROFILE.json'))
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),mapping_instance=http.gateway.records.instance,full_software_bridge=True,output='FAKE_PCM_SINK_NO_SOUND')),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
            body=json.loads(line)
            with http.gateway.lock:
                if body=={'op':'source-audit'}:
                    loaded={}
                    for module in list(sys.modules.values()):
                        value=getattr(module,'__file__',None)
                        if not value:continue
                        path=Path(value).resolve()
                        if path.is_file() and ROOT in path.parents:loaded[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
                    result=dict(loaded_source_hashes=loaded,synthetic_media_manifest_sha256=hashlib.sha256((ROOT/'SYNTHETIC-PLAYER-MEDIA.json').read_bytes()).hexdigest())
                elif set(body)=={'op','snapshot','expected_revision'} and body['op']=='player.lab-update':
                    try:value=http.gateway.player.lab_update(body['snapshot'],body['expected_revision']);result=dict(code='OWN_CATALOG_UPDATED',revision=value['revision'])
                    except MappingError as error:result=dict(code='OWN_UPDATE_REJECTED',error=error.code)
                elif set(body)=={'op','owner','kind'} and body['op']=='player.lab-fault':
                    http.gateway.player.lab_fault(body['owner'],body['kind']);result=dict(code='OWN_PLAYER_FAULT_ARMED')
                elif body=={'op':'player.fail-next-receipt'}:
                    def fail():http.gateway.player.before_commit=None;raise RuntimeError('OWN_PLAYER_RECEIPT_FAILURE')
                    http.gateway.player.before_commit=fail;result=dict(code='OWN_NEXT_PLAYER_RECEIPT_FAULT_ARMED')
                else:raise ValueError('OWN_R25_PRIVATE_CONTROL_ONLY')
            print(json.dumps(dict(result=result)),flush=True)
    finally:
        http.shutdown();http.server_close();thread.join(5)
        clean=all(x['model'].closed and not x['model'].output.active and not x['model'].output.pcm for x in http.gateway.player.players.values())
        print(json.dumps(dict(cleanup=True,pid=os.getpid(),listener_fileno=http.socket.fileno(),thread_alive=thread.is_alive(),mapping_closed=http.gateway.records.closed,video_closed=http.gateway.video.repo.closed,player_closed=http.gateway.player.closed,player_outputs_released=clean)),flush=True)
