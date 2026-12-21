import json,subprocess
from pathlib import Path
from provision_bridge import node_path
from resource_expression_service import ResourceHandler
from test_resource_http import ResourceHTTPTests

class ResourceAckFaultHandler(ResourceHandler):
    def do_GET(self):
        if self.path=='/__fixture/recover':self.server.fail_reads=False;return self.reply(200,dict(fixture='RECOVERED_TEST_ONLY'))
        if self.path=='/api/state' and getattr(self.server,'fail_reads',False):return self.reply(503,dict(error='FIC_READ_FAIL_TEST_ONLY'))
        return super().do_GET()
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if self.command=='POST' and isinstance(data,dict) and data.get('code')=='TRANSPORT_ACCEPTED_SIMULATED' and not getattr(self.server,'ack_hidden',False):
            self.server.ack_hidden=True;self.server.actual_ack=data;self.server.fail_reads=True
            return super().reply(503,dict(error='FIC_SUCCESS_ACK_WITHHELD_TEST_ONLY'))
        return super().reply(status,data,mime)

class ResourceUIHTTPTests(ResourceHTTPTests):
    def run_ui(self,mode):
        root=Path(__file__).parent;r=subprocess.run([node_path(),str(root/'friend-ui-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=35)
        self.assertEqual(r.returncode,0,r.stderr);result=json.loads(r.stdout)
        if mode=='fault':result['actual_sut_ack_withheld']=self.http.actual_ack
        (root/'evidence'/('friend-ui-'+mode+'-r10.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result
    def test_r10_ui_original_editor_to_import_and_both_routes_receiver_render(self):self.run_ui('happy')
    def test_r10_ui_edit_during_import_stays_closed_and_requires_reimport(self):self.run_ui('race')
    def test_r10_ui_lost_nearby_ack_then_get_failure_edit_and_route_change_no_resend(self):
        self.http.RequestHandlerClass=ResourceAckFaultHandler;self.http.fail_reads=False;self.http.ack_hidden=False;self.run_ui('fault')
