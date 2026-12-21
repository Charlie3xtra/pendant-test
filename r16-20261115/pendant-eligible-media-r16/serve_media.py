"""Experimental fixed synthetic PNG HTTP server; explicit new FIC DB/config."""
import argparse,json,sys
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from media_service import server,VERSION
from identity_service import IdentityConfig
from runtime_node import discover_node
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--port',type=int,default=0);p.add_argument('--log-retention-days',type=int,required=True);p.add_argument('--session-ttl-seconds',type=int,required=True);a=p.parse_args()
    node=discover_node();db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,a.port,config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds))
    print(json.dumps(dict(url='http://127.0.0.1:'+str(http.server_port),scope='SYNTHETIC_PNG_ONLY',interface_version=VERSION,existing_node=dict(path=node.path,version=node.version,discovery=node.discovery))),flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
if __name__=='__main__':main()
