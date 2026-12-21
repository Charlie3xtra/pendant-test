"""Owned software workbench: A03 fake intent, r17 text, A05 plan only."""
from pathlib import Path
import argparse,json,sys
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from software_service import server
from contact_service import ContactConfig
from identity_service import IdentityConfig
from runtime_node import discover_node

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('db','software-root','contact-profile','software-profile'):p.add_argument('--'+name,required=True)
    for name in ('max-text-codepoints','preview-ttl-seconds','log-retention-days','session-ttl-seconds'):p.add_argument('--'+name,required=True,type=int)
    p.add_argument('--port',type=int,default=0);a=p.parse_args();node=discover_node();db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True)
    http=server(db,port=a.port,provision=json.loads((ROOT/'references/qa-v5/FIC-provision.json').read_text(encoding='utf-8')),config=IdentityConfig(a.log_retention_days,a.session_ttl_seconds),contact_config=ContactConfig(a.max_text_codepoints,a.preview_ttl_seconds),profile=json.loads(Path(a.contact_profile).read_text(encoding='utf-8')),software_root=a.software_root,software_profile=json.loads(Path(a.software_profile).read_text(encoding='utf-8')))
    print(json.dumps(dict(url='http://127.0.0.1:'+str(http.server_port)+'/workbench',scope='SYNTHETIC_ONLY',voice='A03_FAKE',retention='A05_PLAN_ONLY',existing_node=node.version)),flush=True)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
