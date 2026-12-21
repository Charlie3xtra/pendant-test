import json,subprocess
from pathlib import Path
from test_extra_album_http import ExtraAlbumHTTPTests
from provision_bridge import node_path
class ExtraAlbumUIHTTPTests(ExtraAlbumHTTPTests):
    def run_extra_ui(self,mode):
        root=Path(__file__).resolve().parent;r=subprocess.run([node_path(),str(root/'extra-album-ui-check.mjs'),self.url,mode],capture_output=True,text=True,encoding='utf-8',timeout=35);self.assertEqual(r.returncode,0,r.stderr);report=json.loads(r.stdout);self.assertEqual(report['result'],'PASS');(root/'evidence'/('r13-extra-ui-'+mode+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    def test_r13_ui_three_authenticated_subjects_preview_confirm_read_and_revoke(self):self.run_extra_ui('happy')
    def test_r13_ui_unknown_extra_confirm_reload_original_hash_query_no_resend(self):self.run_extra_ui('lost_ack')
    def test_r13_ui_delayed_C_read_after_logout_does_not_restore_DOM(self):self.run_extra_ui('race')
