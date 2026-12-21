"""Owned loopback, new FIC database, explicit experimental identity/log configuration."""
import argparse,sys
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from album_service import server
from identity_service import IdentityConfig
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--port',type=int,default=8772);p.add_argument('--log-retention-days',type=int,required=True);p.add_argument('--session-ttl-seconds',type=int,required=True);a=p.parse_args()
    db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,a.port,config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds))
    print('LISTENING http://127.0.0.1:'+str(http.server_port)+'/album / SYNTHETIC_METADATA_ONLY_ACTUAL_LOCAL_HTTP_SQLITE',flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
