"""R13 actual local FIC metadata service; requires existing Python and Node20+."""
import argparse,json,sys
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from extra_album_service import server
from identity_service import IdentityConfig
from runtime_node import discover_node
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--port',type=int,default=8773);p.add_argument('--log-retention-days',type=int,required=True);p.add_argument('--session-ttl-seconds',type=int,required=True);a=p.parse_args();config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds);node=discover_node();db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,a.port,config=config)
    print(json.dumps(dict(url='http://127.0.0.1:'+str(http.server_port)+'/album',scope='SYNTHETIC_METADATA_ONLY',existing_node=dict(path=node.path,version=node.version,discovery=node.discovery),production=False)),flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except ValueError as exc:print('STARTUP_FAILED: '+str(exc),file=sys.stderr);raise SystemExit(2)
