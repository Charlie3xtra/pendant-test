"""Standalone R11 owned loopback service; explicit test policy configuration."""
import argparse,json,sys
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from account_device_service import server
from identity_service import IdentityConfig
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--port',type=int,default=8771);p.add_argument('--log-retention-days',type=int,required=True);p.add_argument('--session-ttl-seconds',type=int,required=True);a=p.parse_args();config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds)
    root=Path(__file__).resolve().parent;db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,a.port,json.loads((root/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8')),config=config)
    print('LISTENING http://127.0.0.1:'+str(http.server_port)+' / SYNTHETIC_ONLY local credential adapter; no production identity or hardware proof',flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
