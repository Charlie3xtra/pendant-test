"""Own targeted P2/P3 regressions over an actual child service and minimum DOM."""
from pathlib import Path
import argparse,hashlib,json,os,queue,socket,subprocess,sys,threading
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from runtime_node import discover_node
def run(out):
    out=out.resolve();assert not out.exists() and out!=ROOT and ROOT not in out.parents;out.mkdir(parents=True);env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'};server=None;node=None;report=dict(result='RUNNING',controls=[],checkpoints=[])
    before={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*') if p.is_file()}
    try:
        server=subprocess.Popen([sys.executable,'-B',str(ROOT/'client_guard_process.py'),'--package',str(ROOT),'--owned-root',str(out/'FIC-runtime')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env=env);q=queue.Queue();threading.Thread(target=lambda:q.put(server.stdout.readline()),daemon=True).start();line=q.get(timeout=15)
        if not line:raise RuntimeError('OWNED_SERVER_START_FAILED')
        info=json.loads(line);report['server']=info;runtime=discover_node();node=subprocess.Popen([runtime.path,str(ROOT/'client-guard-check.mjs'),info['url']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env=env);report['node_pid']=node.pid
        feed=queue.Queue()
        def reader():
            for line in node.stdout:feed.put(line)
            feed.put(None)
        threading.Thread(target=reader,daemon=True).start()
        while True:
            line=feed.get(timeout=20)
            if line is None:break
            value=json.loads(line)
            if 'control' in value:
                server.stdin.write(json.dumps(value['control'])+'\n');server.stdin.flush();reply=json.loads(server.stdout.readline());report['controls'].append(value['control']);node.stdin.write(json.dumps(reply['result'])+'\n');node.stdin.flush()
            elif 'checkpoint' in value:report['checkpoints'].append(value['checkpoint'])
            elif 'final' in value:report.update(value['final'])
        node.wait(8);stderr=node.stderr.read();(out/'node.stderr.txt').write_text(stderr,encoding='utf-8');report['node_exit']=node.returncode
        if node.returncode!=0 or report['result']!='PASS':raise RuntimeError('TARGETED_CLIENT_CHECK_FAILED')
        server.stdin.write(json.dumps(dict(op='source-audit'))+'\n');server.stdin.flush();audit=json.loads(server.stdout.readline())['result'];assert all(before.get(n)==h for n,h in audit['loaded_source_hashes'].items());(out/'loaded-sources.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8')
    except Exception as ex:report.update(result='FAIL',error=type(ex).__name__+': '+str(ex))
    finally:
        if node is not None and node.poll() is None:node.kill();node.wait(5)
        if node is not None and not (out/'node.stderr.txt').exists():(out/'node.stderr.txt').write_text(node.stderr.read(),encoding='utf-8')
        if server is not None:
            if server.poll() is None:server.stdin.write('STOP\n');server.stdin.flush()
            try:_,stderr=server.communicate(timeout=10)
            except subprocess.TimeoutExpired:server.kill();_,stderr=server.communicate(timeout=5);report['cleanup_error']='OWNED_SERVER_TIMEOUT'
            (out/'server.stderr.txt').write_text(stderr,encoding='utf-8');report['server_exit']=server.returncode
            if 'server' in report:
                with socket.socket() as s:s.settimeout(.3);report['port_closed']=s.connect_ex(('127.0.0.1',int(report['server']['url'].rsplit(':',1)[1])))!=0
        report['source_unchanged']=before=={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*') if p.is_file()};report['checks_total']=len(report.get('checks',[]));(out/'client-guard-receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('checks','HTTP','controls','checkpoints','controlled_response_faults')}));return 0 if report['result']=='PASS' else 1
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);a=ap.parse_args();raise SystemExit(run(Path(a.out)))
