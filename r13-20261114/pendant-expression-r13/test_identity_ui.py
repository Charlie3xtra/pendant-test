import json,subprocess
from pathlib import Path
from account_device_service import AccountHandler
from provision_bridge import node_path
from test_identity_http import IdentityHTTPTests

class IdentityPolicyFaultHandler(AccountHandler):
    # Test fixture only. Not used by server()/run.py.
    def do_GET(self):
        if self.path=='/__fixture/recover':self.server.fail_reads=False;return self.reply(200,dict(fixture='RECOVERED_TEST_ONLY'))
        if self.path=='/api/identity/me' and getattr(self.server,'fail_reads',False):return self.reply(503,dict(error='FIC_READ_FAIL_TEST_ONLY'))
        return super().do_GET()
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if self.command=='POST' and isinstance(data,dict) and data.get('code')=='DEVICE_POLICY_UPDATED' and not getattr(self.server,'policy_ack_hidden',False):
            self.server.policy_ack_hidden=True;self.server.actual_policy=data;self.server.fail_reads=True
            return super().reply(503,dict(error='FIC_POLICY_ACK_WITHHELD_TEST_ONLY'))
        return super().reply(status,data,mime)

class IdentityUIHTTPTests(IdentityHTTPTests):
    def run_ui(self,mode):
        root=Path(__file__).parent;r=subprocess.run([node_path(),str(root/'identity-ui-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(r.returncode,0,r.stderr);report=json.loads(r.stdout)
        if mode=='fault':report['actual_sut_policy_ack_hidden']=self.http.actual_policy
        (root/'evidence'/('identity-ui-'+mode+'-r11.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r11_ui_own_devices_revoke_reenable_logout_and_other_account(self):self.run_ui('happy')
    def test_r11_ui_policy_ack_and_read_failure_closes_handler_no_auto_retry(self):
        self.http.RequestHandlerClass=IdentityPolicyFaultHandler;self.http.fail_reads=False;self.http.policy_ack_hidden=False;self.run_ui('fault')
    def test_r11_ui_account_change_during_login_discards_old_account_result(self):self.run_ui('race')
