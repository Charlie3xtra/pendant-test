import json,subprocess
from pathlib import Path
from nearby_expression_service import RouteHandler
from test_nearby_http import NearbyHTTPTests
from provision_bridge import node_path

class NearbyAckFaultHandler(RouteHandler):
    def do_GET(self):
        if self.path=='/__fixture/recover':
            self.server.fail_reads=False
            return self.reply(200,dict(fixture='RECOVERED_TEST_ONLY'))
        if self.path=='/api/state' and getattr(self.server,'fail_reads',False):return self.reply(503,dict(error='FIC_READ_FAIL_TEST_ONLY'))
        return super().do_GET()
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        # Business mutation really happened; lose only its acknowledgement.
        if self.command=='POST' and isinstance(data,dict) and data.get('code')=='TRANSPORT_ACCEPTED_SIMULATED':
            self.server.fail_reads=True
            return super().reply(503,dict(error='FIC_ACK_LOST_TEST_ONLY'))
        return super().reply(status,data,mime)

class NearbyUIHTTPTests(NearbyHTTPTests):
    def run_ui(self,mode):
        root=Path(__file__).parent
        r=subprocess.run([node_path(),str(root/'nearby-ui-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=25)
        self.assertEqual(r.returncode,0,r.stderr)
        report=json.loads(r.stdout);(root/'evidence'/('nearby-ui-'+mode+'-r9.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        return report
    def test_r9_ui_offline_both_samples_separate_stages_and_read_only_replay(self):self.run_ui('happy')
    def test_r9_ui_logical_unknown_retains_original_route_across_cloud_selection(self):self.run_ui('logical')
    def test_r9_ui_lost_ack_and_read_fail_stays_with_original_nearby_id(self):
        self.http.RequestHandlerClass=NearbyAckFaultHandler;self.http.fail_reads=False
        self.run_ui('fault')
