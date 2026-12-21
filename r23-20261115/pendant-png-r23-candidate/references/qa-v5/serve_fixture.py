"""Owned QA process: loopback listener and SQLite only in this task's work/v5."""
import argparse,importlib.util,json,os,sys,threading
from pathlib import Path
sys.dont_write_bytecode=True
def main():
    p=argparse.ArgumentParser();p.add_argument('--target',type=Path,required=True);p.add_argument('--db',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True)
    a=p.parse_args();own=Path(__file__).resolve().parents[2];scratch=(own/'work/v5').resolve();db=a.db.resolve();target=a.target.resolve();fixture=a.fixture.resolve()
    assert scratch in db.parents and fixture==scratch/'FIC-provision.json' and db.suffix=='.sqlite'
    provision=json.loads(fixture.read_text(encoding='utf-8'));assert provision['scope']=='SYNTHETIC_ONLY' and not provision['audio_bytes_present']
    db.parent.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(target))
    def audit(event,args):
        if event=='socket.bind':
            address=args[1];assert address[0]=='127.0.0.1' and address[1]==0,'loopback ephemeral bind only'
        if event=='socket.connect':raise RuntimeError('QA child outbound connections forbidden')
        if event=='sqlite3.connect':assert scratch in Path(args[0]).resolve().parents,'SQLite outside QA scratch forbidden'
        if event in ('subprocess.Popen','os.system','os.startfile'):raise RuntimeError('QA child process launch forbidden')
        if event=='open':
            path,mode,flags=args
            writes=(isinstance(mode,str) and any(x in mode for x in 'wax+')) or (isinstance(flags,int) and bool(flags&(os.O_CREAT|os.O_WRONLY|os.O_RDWR|os.O_TRUNC|os.O_APPEND)))
            if writes:assert scratch in Path(path).resolve().parents,'target or non-QA write forbidden'
    sys.addaudithook(audit)
    spec=importlib.util.spec_from_file_location('qa_local_http',target/'local_interactive.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    http=m.server(db,0,provision)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    print(json.dumps({'ready':True,'url':'http://127.0.0.1:'+str(http.server_port),'db':str(db),'pid':os.getpid(),'scope':'SYNTHETIC_ONLY'}),flush=True)
    try:
        for line in sys.stdin:
            if line.strip()=='STOP':break
    finally:http.shutdown();http.server_close();thread.join(3)
if __name__=='__main__':main()
