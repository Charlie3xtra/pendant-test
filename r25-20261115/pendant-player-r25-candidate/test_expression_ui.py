import json,sqlite3,subprocess
from pathlib import Path
from expression_service import ExpressionHandler
from test_expression_http import ExpressionHTTPTests
from provision_bridge import node_path

class ExpressionFaultHandler(ExpressionHandler):
    def do_GET(self):
        if self.path=='/__fixture/recover':
            lock=self.server.fixture_lock;lock.rollback();lock.close();self.server.fixture_lock=None;self.server.fail_reads=False
            return self.reply(200,dict(fixture='RECOVERED_TEST_ONLY'))
        if self.path=='/api/state' and getattr(self.server,'fail_reads',False):return self.reply(503,dict(error='FIC_READ_FAIL_TEST_ONLY'))
        return super().do_GET()
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if self.command=='POST' and status==503:self.server.fail_reads=True
        return super().reply(status,data,mime)

class ExpressionUIHTTPTests(ExpressionHTTPTests):
    def run_ui(self,mode):
        root=Path(__file__).parent
        r=subprocess.run([node_path(),str(root/'expression-ui-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(r.returncode,0,r.stderr);report=json.loads(r.stdout)
        (root/'evidence'/('expression-ui-'+mode+'-r8.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');return report
    def test_r8_ui_both_samples_actual_transport_to_receiver_renderer(self):self.run_ui('happy')
    def test_r8_ui_retains_r7_double_failure_handler_guard(self):
        self.ready();self.ep(self.draft())
        self.http.RequestHandlerClass=ExpressionFaultHandler;self.http.fail_reads=False;self.http.fixture_lock=sqlite3.connect(self.db,timeout=1,check_same_thread=False);self.http.fixture_lock.execute('BEGIN IMMEDIATE')
        try:self.run_ui('fault')
        finally:
            if self.http.fixture_lock:self.http.fixture_lock.rollback();self.http.fixture_lock.close();self.http.fixture_lock=None
