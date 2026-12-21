"""Exercise A08 controller + our DOM handlers through actual local HTTP."""
import json,subprocess,unittest
from pathlib import Path
from test_local_interactive import LocalHTTPTests
from provision_bridge import node_path
class FrontendHTTPTests(LocalHTTPTests):
    # Inherit setup/teardown helpers, not the parent's tests (selected explicitly in run.py).
    def test_frontend_controller_to_http_to_sqlite_and_observable_receipts(self):
        root=Path(__file__).resolve().parent
        r=subprocess.run([node_path(),str(root/'ui-http-check.mjs'),self.url],capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(r.returncode,0,r.stderr)
        report=json.loads(r.stdout);self.assertEqual(report['result'],'PASS')
        (root/'evidence/ui-http-controller.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
