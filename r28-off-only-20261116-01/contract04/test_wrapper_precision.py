"""Exact wrapper regressions only. Never imports/executes frozen SUT or Node."""
from pathlib import Path
import argparse,ast,hashlib,json,os,queue,subprocess,sys,threading,time
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from owned_finalization import cleanup_owned,finalize_report,atomic_write

class Pipe:
    encoding='utf-8'
    def __init__(self,fail=False,gate=None):self.closed=False;self.calls=[];self.fail=fail;self.gate=gate;self.finished=threading.Event()
    def write(self,value):self.calls.append('write')
    def flush(self):self.calls.append('flush')
    def close(self):
        self.calls.append('close')
        if self.gate:self.gate.wait()
        if self.fail:raise OSError('FIC_CLOSE_ERROR')
        self.closed=True;self.finished.set()
class Reader:
    def __init__(self,fail=False):self.fail=fail;self.calls=[]
    def join(self,timeout):
        self.calls.append(timeout)
        if self.fail:raise RuntimeError('FIC_READER_JOIN_ERROR')
    def is_alive(self):return self.fail
class Process:
    pid=777001;stderr=None
    def __init__(self,terminate_error=False,close_error=False):self.stdin=Pipe();self.stdout=Pipe(close_error);self.returncode=None;self.terminate_error=terminate_error;self.wait_calls=[];self.terminate_calls=0
    def poll(self):return self.returncode
    def wait(self,timeout):self.wait_calls.append(timeout);raise subprocess.TimeoutExpired('FIC_OWNED_DOUBLE',timeout)
    def terminate(self):
        self.terminate_calls+=1
        if self.terminate_error:raise OSError('FIC_TERMINATE_ERROR')

def run(out):
    out=out.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('NEW_PRECISION_OUT_OUTSIDE_CONTRACT_REQUIRED')
    out.mkdir(parents=True);checks=[];real_children=[];probes=[];before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')};env={'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
    if os.name=='nt':env['SystemRoot']=os.environ.get('SystemRoot','C:\\Windows')
    def ck(name,condition,**evidence):
        checks.append(dict(name=name,passed=bool(condition),**evidence))
        if not condition:raise AssertionError(name)
    def fresh(name):p=out/name;p.mkdir();return p/'portable-off-report.json'
    report={'result':'RUNNING','SUT_executed':False,'unified_HTTP':0,'provider_HTTP':0,'native_Linux':sys.platform.startswith('linux'),'actual_platform':sys.platform,'platform_spoofing':False,'Node_processes':0}
    try:
        for case in ('broken_base_importerror','naive_exception_only_fix','fixed_optional_probe','downstream_loader_never_reached','r8_import_still_forbidden','uncaught_windows_dependency_fails','preloaded_windows_rejected','preloaded_subprocess_rejected','native_policy_stdlib_import'):
            p=subprocess.Popen([sys.executable,'-I','-S','-B',str(ROOT/'guard_probe.py'),case],stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,env=env)
            try:stdout,stderr=p.communicate(timeout=8)
            finally:
                if p.poll() is None:p.terminate();p.wait(3)
            (out/(case+'.stdout.json')).write_bytes(stdout);(out/(case+'.stderr.txt')).write_bytes(stderr)
            data=json.loads(stdout);probes.append(dict(case=case,pid=p.pid,exit_code=p.returncode,actual_platform=data['actual_platform'],native_Linux=data['native_Linux']))
            ck('fresh-import-'+case,p.returncode==0 and data['passed'] and not stderr and data['before']==[],case=case,pid=p.pid,level='actual import machinery; Linux policy injection where labelled; no sys.platform mutation')
        # P2 negative control: exact unprotected second-wait shape from old02.
        target=fresh('old02-negative-control');fake=Process()
        try:
            try:raise subprocess.TimeoutExpired('FIC_PRIMARY_STOP',15)
            except BaseException:fake.terminate();fake.wait(5)
            target.write_text('{"result":"FAIL"}',encoding='utf-8')
        except subprocess.TimeoutExpired:pass
        ck('old02-second-wait-loses-final-report-reproduced',not target.exists() and fake.wait_calls==[5])
        for name,term,pipe,reader_error in [('double_wait_timeout',False,False,False),('terminate_and_wait_errors',True,False,False),('pipe_close_and_reader_join_errors',False,True,True)]:
            target=fresh(name);fake=Process(term,pipe);reader=Reader(reader_error);sink=Pipe();r={'result':'FAIL_MAIN','error':'FIC_PRIMARY_FAILURE'}
            def cleanup():
                r['owned_cleanup']=cleanup_owned(fake,reader,sink,graceful_wait=.001,fallback_wait=.001,join_timeout=.001,close_timeout=.05)
                if r['owned_cleanup']['errors']:r['result']='FAIL_CLEANUP'
            finalize_report(target,r,cleanup,lambda:None);disk=json.loads(target.read_text(encoding='utf-8'));stages={x['stage'] for x in disk['owned_cleanup']['errors']}
            ck(name+'-final-FAIL-persisted',disk['result'].startswith('FAIL') and disk['finalization_phase']=='final' and {'graceful_wait','fallback_wait'}<=stages and fake.stdin.closed and sink.closed and len(reader.calls)==2,cleanup_error_stages=sorted(stages))
            if term:ck('terminate-error-contained-and-other-channels-attempted','terminate' in stages and fake.stdout.closed)
            if pipe:ck('pipe-reader-errors-do-not-skip-later-cleanup',{'stdout_close','reader_join_before_close','reader_join_after_close'}<=stages and sink.closed)
        target=fresh('checkpoint-before-exception');r={'result':'FAIL_MAIN'}
        def cleanup_error():
            assert json.loads(target.read_text(encoding='utf-8'))['result']=='FAIL_PENDING_FINALIZATION'
            raise RuntimeError('FIC_CALLBACK_ERROR')
        finalize_report(target,r,cleanup_error,lambda:None);disk=json.loads(target.read_text(encoding='utf-8'));ck('FAIL-checkpoint-exists-before-unsafe-cleanup-and-final-error-recorded',disk['finalization_phase']=='final' and disk['finalization_errors']==[{'stage':'cleanup_callback','type':'RuntimeError'}])
        target=fresh('enrich-exception');r={'result':'PASS_PROVISIONAL'}
        def enrich_error():raise OSError('FIC_HASH_READ_ERROR')
        finalize_report(target,r,lambda:None,enrich_error);disk=json.loads(target.read_text(encoding='utf-8'));ck('enrichment-failure-still-writes-final-FAIL',disk['result'].startswith('FAIL') and disk['finalization_phase']=='final' and disk['finalization_errors'][0]['stage']=='enrich_callback')
        target=fresh('primary-writer-fails-once');r={'result':'FAIL_MAIN'};writes=[]
        def flaky(path,data):
            writes.append(data['finalization_phase'])
            if len(writes)==1:raise OSError('FIC_PRIMARY_WRITE_FAILURE')
            atomic_write(path,data)
        finalize_report(target,r,lambda:None,lambda:None,writer=flaky);disk=json.loads(target.read_text(encoding='utf-8'));ck('primary-write-error-has-emergency-checkpoint-and-final-FAIL',target.with_name('portable-off-report.emergency.json').is_file() and disk['finalization_phase']=='final' and bool(disk['report_write_errors']))
        target=fresh('final-serialization-error');r={'result':'FAIL_MAIN'}
        def unserializable():r['bad_value']=object()
        finalize_report(target,r,lambda:None,unserializable);disk=json.loads(target.with_name('portable-off-report.emergency.json').read_text(encoding='utf-8'));ck('final-serialization-error-keeps-checkpoint-and-final-emergency-FAIL',target.is_file() and disk['result']=='FAIL_REPORT_WRITE' and disk['finalization_phase']=='final')
        target=fresh('bounded-blocking-close');r={'result':'FAIL_MAIN'};gate=threading.Event();fake=Process();fake.returncode=0;fake.stdout=Pipe(gate=gate)
        def blocked_cleanup():r['owned_cleanup']=cleanup_owned(fake,send_stop=False,close_timeout=.02)
        finalize_report(target,r,blocked_cleanup,lambda:None);disk=json.loads(target.read_text(encoding='utf-8'));ck('blocked-pipe-close-does-not-block-failure-report',not fake.stdout.closed and any(x['stage']=='stdout_close' and x['type']=='OWNED_ACTION_TIMEOUT' for x in disk['owned_cleanup']['errors']) and disk['result'].startswith('FAIL'));gate.set();ck('injected-blocking-close-worker-released-after-evidence',fake.stdout.finished.wait(1))
        # Real owned helper processes, not applications: no socket or SUT import.
        for role,code,wait in [('STOP-normal',"import sys;print('READY',flush=True);sys.stdin.readline()",1),('STOP-ignored',"import time;print('READY',flush=True);time.sleep(20)",.02)]:
            sink=open(out/(role+'.stderr.txt'),'wb');p=subprocess.Popen([sys.executable,'-I','-S','-B','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=sink,text=True,encoding='utf-8',env=env);q=queue.Queue();lines=[]
            def read():
                for line in p.stdout:lines.append(line);q.put(line)
            reader=threading.Thread(target=read,daemon=True);reader.start();assert q.get(timeout=3).strip()=='READY'
            result=cleanup_owned(p,reader,sink,graceful_wait=wait,fallback_wait=1,join_timeout=1,close_timeout=.2);real_children.append(dict(role=role,pid=p.pid,exit_code=p.returncode,cleanup=result))
            ck('real-owned-helper-'+role,not result['unreaped'] and not result['reader_alive'] and p.stdin.closed and p.stdout.closed and sink.closed and (not result['errors'] if role=='STOP-normal' else any(x['stage']=='graceful_wait' for x in result['errors'])),scope='new stdlib-only helper, no SUT/HTTP')
        parsed={p.name:ast.parse(p.read_text(encoding='utf-8')) for p in ROOT.glob('*.py')};runner=(ROOT/'run_portable_off_contract.py').read_text(encoding='utf-8');guarded=(ROOT/'guarded_off_process.py').read_text(encoding='utf-8')
        ck('actual-runner-protected-finalizer-and-separate-Node-roles',"finalize_report(out/'portable-off-report.json',report,cleanup_all,enrich)" in runner and "'Node-version-probe'" in runner and "'Node-DOM-driver'" in runner)
        ck('guard-installed-before-asyncio-with-narrow-alias-observation',guarded.index('guard=OffImportGuard().install()')<guarded.index('import asyncio') and 'http_bridge_alias_calls' in guarded and 'Runner' in guarded)
        # Exercise the real03 outer finally, stopping before ZIP/SUT admission.
        badout=out/'actual03-dependency-rejection';bad=subprocess.Popen([sys.executable,'-B',str(ROOT/'run_portable_off_contract.py'),'--out',str(badout),'--node',sys.executable],stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,env=env)
        try:stdout,stderr=bad.communicate(timeout=8)
        finally:
            if bad.poll() is None:bad.terminate();bad.wait(3)
        (out/'actual03-dependency-rejection.stdout.json').write_bytes(stdout);(out/'actual03-dependency-rejection.stderr.txt').write_bytes(stderr);disk=json.loads((badout/'portable-off-report.json').read_text(encoding='utf-8'))
        ck('actual03-entry-dependency-failure-writes-final-FAIL-before-SUT',bad.returncode==1 and not stderr and disk['result'].startswith('FAIL') and disk['finalization_phase']=='final' and not disk['source_hashes'] and disk['total_unified_HTTP']==0 and len(disk['process_audit'])==1 and disk['process_audit'][0]['role']=='Node-version-probe' and not disk['process_audit'][0]['cleanup']['errors'],injection='existing Python executable supplied as wrong Node; version rejection expected; no Node/SUT executed',runner_pid=bad.pid,version_probe_pid=disk['process_audit'][0]['pid'])
        ck('precision-tests-did-not-import-SUT',not any(n.startswith(('voice_http_experiment','unified_demo_service','unified_demo_process')) for n in sys.modules))
        ck('contract-python-bytes-unchanged-during-tests',before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')})
        report['result']='PASS_SCOPED_WRAPPER_PRECISION_ONLY'
    except BaseException as e:report.update(result='FAIL',error_type=type(e).__name__,error=str(e))
    finally:
        report.update(checks=checks,checks_total=len(checks),fresh_probe_processes=probes,real_owned_helper_processes=real_children,source_hashes=before)
        atomic_write(out/'precision-report.json',report)
    print(json.dumps({k:report.get(k) for k in ('result','checks_total','SUT_executed','unified_HTTP','provider_HTTP','native_Linux','error_type','error')}));return 0 if report['result'].startswith('PASS') else 1
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();raise SystemExit(run(a.out))
