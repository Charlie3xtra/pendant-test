"""Owned synthetic album process fixture. stdin STOP is the only lifetime command."""
import json,os,sys
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from album_service import server
from identity_service import IdentityConfig
import threading
if __name__=='__main__':
    db=Path(sys.argv[1]);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,config=IdentityConfig(17,600));t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),scope='SYNTHETIC_ONLY',configuration=dict(log_retention_days=17,session_ttl_seconds=600,production_default=False))),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
    finally:http.shutdown();http.server_close();t.join(3)
