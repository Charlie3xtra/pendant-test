"""Exact Popen-before-assignment ownership regressions. No SUT execution."""
from pathlib import Path
import argparse,ast,builtins,contextlib,hashlib,importlib.util,io,json,sys
from unittest.mock import patch
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from owned_finalization import close_stderr_sink,finalize_report,atomic_write
class Version:
    pid=777004;returncode=0;stdin=None
    def __init__(self):self.stdout=io.StringIO();self.stderr=io.StringIO()
    def communicate(self,timeout):return ('v24.22.1\n' if sys.platform.startswith('linux') else 'v24.21.0\n','')
    def poll(self):return 0
class App(Version):
    pid=777005
    def __init__(self):super().__init__();self.stdin=io.StringIO();self.stderr=None
class BadClose:
    def __init__(self,raw):self.raw=raw;self.calls=0
    @property
    def closed(self):return self.raw.closed
    def close(self):self.calls+=1;raise OSError('FIC_SINK_CLOSE_FAILURE')
def run(out,old_source):
    out=out.resolve()
    if out.exists() or ROOT in out.parents:raise ValueError('NEW_OWN_OUTPUT_REQUIRED')
    out.mkdir(parents=True);checks=[];report={'result':'RUNNING','SUT_executed':False,'SUT_HTTP':0,'provider_HTTP':0,'actual_Linux':sys.platform.startswith('linux'),'OS_Popen_calls':0}
    def ck(name,ok):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    try:
        old=ast.parse(old_source.read_text(encoding='utf-8'));node=next(n for n in ast.walk(old) if isinstance(n,ast.FunctionDef) and n.name=='cleanup_all');node.body=[x for x in node.body if not isinstance(x,ast.Nonlocal)];code=compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'exact-old03-cleanup','exec')
        witness=open(out/'old03-witness.stderr','wb');env=dict(proc=None,cleanup_done=False,owned_commands=[],errfile=witness,report={})
        exec(code,env);env['cleanup_all']();ck('old03-exact-AST-leaves-open-sink',not witness.closed and 'owned_stderr_sink_cleanup' not in env['report']);witness.close()
        target=out/'direct-final-report.json';witness=open(out/'new04-witness.stderr','wb');r={'result':'FAIL_SPAWN','error':'ORIGINAL_POPEN_ERROR'}
        def clean():r['sink']=close_stderr_sink(witness)
        finalize_report(target,r,clean,lambda:None);d=json.loads(target.read_text(encoding='utf-8'));ck('unassigned-real-file-explicitly-closed-before-final-FAIL',witness.closed and d['sink']['closed'] and d['error']=='ORIGINAL_POPEN_ERROR' and d['finalization_phase']=='final')
        spec=importlib.util.spec_from_file_location('owned04_runner',ROOT/'run_portable_off_contract.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for index,case in enumerate(('Popen-raises','Popen-raises-and-sink-close-raises','Popen-acquired-then-startup-EOF','sink-open-raises')):
            actual_out=out/('c'+str(index));held=[];calls=[]
            def fakeopen(path,mode):
                if case=='sink-open-raises':raise OSError('FIC_SINK_OPEN_FAILURE')
                raw=builtins.open(path,mode);value=BadClose(raw) if 'sink-close-raises' in case else raw;held.append(value);return value
            def factory(command,**kw):
                calls.append(command)
                if '--version' in command:return Version()
                if case=='Popen-acquired-then-startup-EOF':return App()
                raise OSError('FIC_APP_POPEN_FAILURE')
            try:
                captured=io.StringIO()
                with patch.object(module.subprocess,'Popen',factory),patch.object(module,'open',fakeopen,create=True),contextlib.redirect_stdout(captured):result=module.run(actual_out,Path(sys.executable),ROOT/'pendant-unified-client-r28-candidate-01.zip')
                (actual_out/'coordinator.stdout.txt').write_text(captured.getvalue(),encoding='utf-8')
                d=json.loads((actual_out/'portable-off-report.json').read_text(encoding='utf-8'));ck(case+'-final-FAIL-and-zero-HTTP',result==1 and d['result'].startswith('FAIL') and d['total_unified_HTTP']==0 and d['finalization_phase']=='final')
                if case=='sink-open-raises':ck('failed-open-acquires-no-sink','app_stderr_resource' not in d and not held)
                elif 'sink-close-raises' in case:ck('close-error-preserves-launch-error-and-unclosed-fact','FIC_APP_POPEN_FAILURE' in d['error'] and d['owned_stderr_sink_cleanup']['errors'] and not d['owned_stderr_sink_cleanup']['closed'] and held[0].calls>0)
                else:ck(case+'-held-reference-confirms-explicit-close',held[0].closed and d['owned_stderr_sink_cleanup']['closed'] and d['app_stderr_resource']['closure_owner']=='coordinator_finally')
                if case=='Popen-raises':ck('ownership-remains-opener-until-Popen-return',d['app_stderr_resource']['owner']=='coordinator_before_Popen' and 'FIC_APP_POPEN_FAILURE' in d['error'])
                if case=='Popen-acquired-then-startup-EOF':ck('ownership-transfer-recorded-when-object-acquired',d['app_stderr_resource']['owner']=='saved_application_Popen')
            finally:
                for value in held:
                    raw=value.raw if isinstance(value,BadClose) else value
                    if not raw.closed:raw.close()
        ck('no-SUT-modules-imported',not any(x.startswith(('voice_http_experiment','unified_demo_process','unified_demo_service')) for x in sys.modules))
        report['result']='PASS_SCOPED_SINK_OWNERSHIP_FIX'
    except BaseException as e:report.update(result='FAIL',error_type=type(e).__name__,error=str(e))
    finally:report.update(checks=checks,checks_total=len(checks),wrapper_SHA={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('run_portable_off_contract.py','owned_finalization.py','test_sink_ownership.py')});atomic_write(out/'sink-ownership-report.json',report)
    print(json.dumps({k:report.get(k) for k in ('result','checks_total','SUT_executed','SUT_HTTP','error')}));return 0 if report['result'].startswith('PASS') else 1
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--old03-source',type=Path,required=True);a=p.parse_args();raise SystemExit(run(a.out,a.old03_source))
