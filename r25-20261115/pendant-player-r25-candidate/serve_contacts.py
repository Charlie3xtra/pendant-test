"""Interactive local contact-message slice, explicit FIC profile/config, new own DB."""
from pathlib import Path
import argparse,json,sys
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from contact_service import server,ContactConfig,VERSION
from identity_service import IdentityConfig
from runtime_node import discover_node
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--profile',required=True);p.add_argument('--port',type=int,default=0);p.add_argument('--max-text-codepoints',required=True,type=int);p.add_argument('--preview-ttl-seconds',required=True,type=int);p.add_argument('--log-retention-days',required=True,type=int);p.add_argument('--session-ttl-seconds',required=True,type=int);a=p.parse_args()
    node=discover_node();profile=json.loads(Path(a.profile).read_text(encoding='utf-8'));db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True)
    provision=json.loads((Path(__file__).resolve().parent/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8'))
    http=server(db,a.port,config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds),contact_config=ContactConfig(a.max_text_codepoints,a.preview_ttl_seconds),profile=profile,provision=provision)
    print(json.dumps(dict(url='http://127.0.0.1:'+str(http.server_port)+'/contacts',interface_version=VERSION,scope='SYNTHETIC_ONLY',existing_node=dict(path=node.path,version=node.version))),flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
if __name__=='__main__':main()
