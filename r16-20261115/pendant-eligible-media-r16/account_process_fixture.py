"""Owned R11 service fixture. Explicit test configuration, no production defaults."""
import json,os,sys,threading
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from account_device_service import server
from identity_service import IdentityConfig
root=Path(__file__).resolve().parent;http=server(Path(sys.argv[1]),0,json.loads((root/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8')),config=IdentityConfig(14,600))
thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();print(json.dumps(dict(pid=os.getpid(),url='http://127.0.0.1:'+str(http.server_port),configuration=dict(log_retention_days=14,session_ttl_seconds=600,fixture_only=True))),flush=True)
try:
    for line in sys.stdin:
        if line.strip()=='STOP':break
finally:http.shutdown();http.server_close();thread.join(3)
