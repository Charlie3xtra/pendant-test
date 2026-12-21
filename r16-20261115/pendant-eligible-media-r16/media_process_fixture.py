"""Owned synthetic PNG process; STOP/EOF closes only its own HTTP listener."""
import json,os,sys,threading
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from media_service import server,VERSION
from identity_service import IdentityConfig
from runtime_node import discover_node
if __name__=='__main__':
    node=discover_node();db=Path(sys.argv[1]);db.parent.mkdir(parents=True,exist_ok=True);http=server(db,config=IdentityConfig(17,600))
    t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
    print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),scope='SYNTHETIC_PNG_ONLY',interface_version=VERSION,existing_node=dict(path=node.path,version=node.version,discovery=node.discovery))),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
    finally:http.shutdown();http.server_close();t.join(3)
