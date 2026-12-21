import json,subprocess
from pathlib import Path
from provision_bridge import node_path
from test_album_http import AlbumHTTPTests
class AlbumControllerHTTPTests(AlbumHTTPTests):
    def check_controller(self,mode):
        root=Path(__file__).resolve().parent;r=subprocess.run([node_path(),str(root/'album-client-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=25);self.assertEqual(r.returncode,0,r.stderr);report=json.loads(r.stdout);self.assertEqual(report['result'],'PASS');(root/'evidence'/('r12-controller-'+mode+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r12_ui_controller_actual_login_create_list_and_account_isolation(self):self.check_controller('happy')
    def test_r12_ui_lost_ack_persistent_original_id_query_no_resend(self):self.check_controller('lost_ack')
    def test_r12_ui_old_private_read_cannot_populate_switched_account(self):self.check_controller('race')
