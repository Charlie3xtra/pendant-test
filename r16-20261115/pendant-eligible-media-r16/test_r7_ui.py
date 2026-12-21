"""Uncertain UI state through real loopback HTTP, using a minimal DOM substitute."""
import json,sqlite3,subprocess,unittest
from pathlib import Path
from local_interactive import Handler
from test_local_interactive import LocalHTTPTests
from provision_bridge import node_path

class FaultHandler(Handler):
    def do_GET(self):
        if self.path=='/__fixture/recover':
            lock=getattr(self.server,'fixture_lock',None)
            if lock is not None:lock.rollback();lock.close();self.server.fixture_lock=None
            self.server.fail_reads=False
            return self.reply(200,dict(scope='SYNTHETIC_ONLY',fixture='RECOVERED_TEST_ONLY'))
        if self.path=='/api/state' and getattr(self.server,'fail_reads',False):
            return self.reply(503,dict(error='FIC_TEST_READ_UNAVAILABLE'))
        return super().do_GET()
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if self.command=='POST' and getattr(self.server,'arm_fault',False) and isinstance(data,dict):
            is_busy=status==503 and data.get('error')=='LOCAL_STORE_UNAVAILABLE'
            is_commit=data.get('event',{}).get('kind')=='message_confirm' and data.get('code')=='COMMITTED_SIMULATED'
            if is_busy or is_commit:
                self.server.arm_fault=False;self.server.fail_reads=True
                if is_commit and self.server.fault_mode=='committed-503':status,data=503,dict(error='FIC_COMMITTED_REPLY_UNAVAILABLE')
        return super().reply(status,data,mime)

class R7UIHTTPTests(LocalHTTPTests):
    def exercise(self,mode='offline',phase='after'):
        self.ready();p=self.preview('FIC-R7-UNCERTAIN')['payload']
        self.http.RequestHandlerClass=FaultHandler;self.http.fault_mode=mode;self.http.arm_fault=True;self.http.fail_reads=False;self.http.fixture_lock=None
        if mode=='offline':
            lock=sqlite3.connect(self.db,timeout=1,check_same_thread=False);lock.execute('BEGIN IMMEDIATE');self.http.fixture_lock=lock
        root=Path(__file__).resolve().parent
        try:
            run=subprocess.run([node_path(),str(root/'ui-uncertain-http-check.mjs'),self.url,phase,mode],capture_output=True,text=True,encoding='utf-8',timeout=20)
            self.assertEqual(run.returncode,0,run.stderr)
            report=json.loads(run.stdout);backend=self.http.gateway.backend()
            report['backend_direct_read_verification']=dict(messages=len(backend['messages']),receipts=len(backend['receipts']))
            if phase=='before':
                self.assertEqual(len(backend['messages']),0);self.assertEqual(len(backend['receipts']),0)
                report['backend_conclusion']='UI emitted stale confirm; actual r6 backend did NOT commit under this fault'
            else:
                self.assertEqual(len(backend['messages']),1);self.assertEqual(len(backend['receipts']),0)
            (root/'evidence'/f'ui-uncertain-{phase}-{mode}-r7.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            return report
        finally:
            lock=self.http.fixture_lock
            if lock is not None:lock.rollback();lock.close();self.http.fixture_lock=None
    def test_r7_offline_503_and_read_503_guard_then_explicit_recovery(self):self.exercise()
    def test_r7_committed_503_and_read_failure_never_resends(self):self.exercise('committed-503')
    def test_r7_successful_commit_but_read_failure_never_resends(self):self.exercise('committed-200')

class R7UIStubTests(unittest.TestCase):
    def test_r7_dom_fetch_stub_failure_matrix_and_guard(self):
        root=Path(__file__).resolve().parent
        run=subprocess.run([node_path(),str(root/'ui-uncertain-stub-check.mjs')],capture_output=True,text=True,encoding='utf-8',timeout=10)
        self.assertEqual(run.returncode,0,run.stderr);report=json.loads(run.stdout)
        self.assertEqual(report['result'],'PASS')
        (root/'evidence/ui-uncertain-stub-after-r7.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
