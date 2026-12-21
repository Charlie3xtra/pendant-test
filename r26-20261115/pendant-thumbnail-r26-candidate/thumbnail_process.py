"""Explicit new r26 synthetic roots; private stdin controls, no production endpoints."""
from pathlib import Path
import argparse,copy,hashlib,json,os,sys,threading
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from thumbnail_service import server
from thumbnail_model import load_profile as thumbnail_profile
from record_player_model import load_profile as player_profile
from record_mapping_bridge import read_profile
from identity_service import IdentityConfig
from contact_service import ContactConfig
from video_sqlite_repository import safe_path

def load(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run-root',type=Path,required=True)
    parser.add_argument('--explicit-r26',action='store_true');parser.add_argument('--thumbnail-profile',type=Path)
    a=parser.parse_args()
    if not a.explicit_r26:raise ValueError('EXPLICIT_R26_SYNTHETIC_THUMBNAIL_REQUIRED')
    run=safe_path(a.run_root)
    if not run.name.startswith('FIC-'):raise ValueError('FIC_OWN_R26_ROOT_REQUIRED')
    run.mkdir(parents=True,exist_ok=True)
    profile=load('THUMBNAIL-PROFILE.json') if a.thumbnail_profile is None else json.loads(a.thumbnail_profile.read_text(encoding='utf-8'))
    http=server(run/'FIC-core.sqlite',thumbnail_profile=profile,software_root=run/'FIC-plan',video_root=run/'FIC-video',mapping_root=run/'FIC-mapping',mapping_profile=read_profile(),player_profile=player_profile(),explicit_sqlite_candidate=True,
        provision=load('references/qa-v5/FIC-provision.json'),config=IdentityConfig(17,600),
        contact_config=ContactConfig(256,120),profile=load('CONTACTS-FIC-PROFILE.json'),
        software_profile=load('SOFTWARE-LAB-PROFILE.json'),video_profile=load('PAIRING-VIDEO-SQLITE-PROFILE.json'),
        png_profile=load('PNG-SUBSET-PROFILE.json'))
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),
                         generation='R26_THUMBNAIL',output='FAKE_PCM_SINK_NO_SOUND',
                         profile_sha256=hashlib.sha256((ROOT/'THUMBNAIL-PROFILE.json').read_bytes()).hexdigest())),flush=True)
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
                    result=dict(loaded_source_hashes=loaded,thumbnail_cache=http.gateway.thumbnails.audit())
                elif set(body)=={'op','photo_id','kind'} and body['op']=='thumbnail.lab-cache':
                    cache=http.gateway.thumbnails
                    key=next((k for k in cache.entries if k[0]==body['photo_id']),None)
                    if key is None:raise ValueError('OWN_WARM_CACHE_REQUIRED')
                    entry=cache.entries[key]
                    if body['kind']=='CORRUPT_BYTES':entry['png']=entry['png'][:-1]+bytes([entry['png'][-1]^1])
                    elif body['kind']=='TEXT':entry['png']='FIC-not-PNG'
                    elif body['kind']=='WRONG_SOURCE':entry['source_sha256']='0'*64
                    elif body['kind']=='SWAP_OTHER_ENTRY':
                        other=next((v for k,v in cache.entries.items() if k!=key and v['source_sha256']!=entry['source_sha256']),None)
                        if other is None:raise ValueError('OWN_OTHER_SOURCE_CACHE_REQUIRED')
                        cache.entries[key]=copy.deepcopy(other)
                    else:raise ValueError('OWN_KNOWN_CACHE_FAULT_ONLY')
                    result={'code':'OWN_CACHE_FAULT_ARMED','kind':body['kind']}
                else:raise ValueError('OWN_R26_PRIVATE_CONTROL_ONLY')
            print(json.dumps({'result':result}),flush=True)
    finally:
        http.shutdown();http.server_close();thread.join(5)
        print(json.dumps(dict(cleanup=True,pid=os.getpid(),listener_fileno=http.socket.fileno(),thread_alive=thread.is_alive(),
            mapping_closed=http.gateway.records.closed,video_closed=http.gateway.video.repo.closed,
            player_closed=http.gateway.player.closed,player_outputs_released=all(x['model'].closed and not x['model'].output.active and not x['model'].output.pcm for x in http.gateway.player.players.values()),
            thumbnail_cache=http.gateway.thumbnails.audit())),flush=True)
if __name__=='__main__':main()
