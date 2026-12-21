"""Linux branches are simulated locally; actual Linux validation remains with DSH."""
from pathlib import Path
import json,os,subprocess,sys,unittest,uuid
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from runtime_node import discover_node,NodeRuntimeError,WINDOWS_FALLBACK
class NodeDiscoveryTests(unittest.TestCase):
    def probe(self,**kw):
        self.calls=[]
        def run(args,**opts):self.calls.append(args);return subprocess.CompletedProcess(args,0,'v22.12.0\n','')
        values=dict(environ={},platform='linux',which=lambda _:None,is_file=lambda _:True,run=run);values.update(kw);return discover_node(**values)
    def test_r13_node_linux_unset_variable_discovers_existing_PATH_executable_simulated(self):
        r=self.probe(which=lambda name:'/usr/bin/node');self.assertEqual((r.path,r.discovery),('/usr/bin/node','PATH'));self.assertEqual(self.calls,[['/usr/bin/node','--version']])
    def test_r13_node_linux_explicit_existing_path_has_priority_simulated(self):
        r=self.probe(environ={'PENDANT_SIM_NODE':'/opt/existing/node'},which=lambda name:'/usr/bin/node');self.assertEqual((r.path,r.discovery),('/opt/existing/node','PENDANT_SIM_NODE'))
    def test_r13_node_linux_missing_does_not_use_Windows_path_simulated(self):
        with self.assertRaisesRegex(NodeRuntimeError,'Put node on PATH'):self.probe(is_file=lambda p:p==WINDOWS_FALLBACK)
        self.assertEqual(self.calls,[])
    def test_r13_node_explicit_invalid_path_does_not_silently_fallback(self):
        with self.assertRaisesRegex(NodeRuntimeError,'explicit path is invalid'):self.probe(environ={'PENDANT_SIM_NODE':'/missing/node'},which=lambda _:'/usr/bin/node',is_file=lambda p:p=='/usr/bin/node')
        self.assertEqual(self.calls,[])
    def test_r13_node_blank_explicit_setting_is_diagnosed(self):
        with self.assertRaisesRegex(NodeRuntimeError,'explicit path is invalid'):self.probe(environ={'PENDANT_SIM_NODE':' '})
    def test_r13_node_existing_Windows_fallback_is_Windows_only(self):
        r=self.probe(platform='win32',is_file=lambda p:p==WINDOWS_FALLBACK);self.assertEqual(r.discovery,'EXISTING_WINDOWS_FALLBACK')
    def test_r13_node_old_runtime_fails_clear_version_gate(self):
        with self.assertRaisesRegex(NodeRuntimeError,'older/invalid version'):self.probe(which=lambda _:'/usr/bin/node',run=lambda args,**kw:subprocess.CompletedProcess(args,0,'v18.20.0\n',''))
    def test_r13_node_nonzero_or_invalid_version_output_fails(self):
        for code,out in [(1,'v22.12.0'),(0,'not a Node runtime')]:
            with self.assertRaises(NodeRuntimeError):self.probe(which=lambda _:'/usr/bin/node',run=lambda args,**kw:subprocess.CompletedProcess(args,code,out,''))
    def test_r13_node_execution_error_has_actionable_no_install_diagnostic(self):
        def denied(args,**kw):raise PermissionError('FIC EXECUTION DENIED')
        with self.assertRaisesRegex(NodeRuntimeError,'could not execute --version'):self.probe(which=lambda _:'/usr/bin/node',run=denied)
    def test_r13_node_timeout_is_not_accepted_as_available(self):
        def timeout(args,**kw):raise subprocess.TimeoutExpired(args,5)
        with self.assertRaises(NodeRuntimeError):self.probe(which=lambda _:'/usr/bin/node',run=timeout)
    def test_r13_node_actual_existing_local_runtime_and_provision_validator_smoke(self):
        from provision_bridge import load_provision
        r=discover_node();p=load_provision();self.assertEqual(p['scope'],'SYNTHETIC_ONLY');self.assertFalse(p['audio_bytes_present']);report=dict(result='PASS_EXISTING_LOCAL_NODE',path=r.path,version=r.version,discovery=r.discovery,local_platform=sys.platform,linux_branch_tests='SIMULATED_NOT_ACTUAL_LINUX',download_or_install=False,actual_linux_execution='DSH_ONLY_NOT_EXECUTED_HERE');(Path(__file__).parent/'evidence/r13-node-local-smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r13_node_actual_service_missing_explicit_runtime_fails_before_DB_or_listen(self):
        root=Path(__file__).resolve().parent;folder=root.parents[1]/'work'/('r13-missing-node-'+uuid.uuid4().hex);folder.mkdir();db=folder/'FIC.sqlite';env=dict(os.environ);env['PENDANT_SIM_NODE']=str(folder/'FIC-NOT-AN-INSTALLED-NODE.exe');r=subprocess.run([sys.executable,'-B',str(root/'extra_album_process_fixture.py'),str(db)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=15);self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,'');detail=json.loads(r.stderr);self.assertEqual(detail['error'],'STARTUP_FAILED');self.assertIn('PENDANT_SIM_NODE',detail['detail']);self.assertFalse(db.exists());(root/'evidence/r13-node-missing-process.json').write_text(json.dumps(dict(result='EXPECTED_CLEAR_STARTUP_FAILURE',exit_code=r.returncode,diagnostic=detail,db_created=False,checks_executed=0,actual_platform=sys.platform,actual_linux=False),ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':unittest.main(verbosity=2)
