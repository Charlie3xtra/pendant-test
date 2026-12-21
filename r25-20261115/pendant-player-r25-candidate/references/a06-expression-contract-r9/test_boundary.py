import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from boundary import Boundary
FIX=json.loads((HERE/"fixtures.json").read_text(encoding="utf-8"))["stroke"]
def raw(): return json.dumps(FIX,ensure_ascii=False).encode()
def bind(route): return {"actor":"FIC-D-A","recipient":"FIC-D-B","route":route,"resource":copy.deepcopy(FIX)}

class BoundaryTests(unittest.TestCase):
    def setUp(self):
        base=HERE.parent.parent/"work"/"expression-contract-r9-tests";base.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=base,ignore_cleanup_errors=True);self.db=str(Path(self.tmp.name)/"new-fixture.sqlite");self.b=Boundary(self.db)
    def tearDown(self): self.tmp.cleanup()
    def start(self,logical="FIC-OP-1",route="nearby_ble_simulated",key="FIC-K-1",**kw):
        return self.b.start(logical,"FIC-D-A","FIC-D-B",route,raw(),key,nearby=True,**kw)
    def send(self,p,logical="FIC-OP-1",route="nearby_ble_simulated"):
        return self.b.send(logical,bind(route),p["digest"],p["challenge"],nearby=True)
    def test_unknown_receipt_keeps_original_ids_and_blocks_resend_or_cloud_switch(self):
        p=self.start(); m=self.send(p); before=self.b.inspect("FIC-OP-1")
        self.assertEqual(before["code"],"RECEIPT_UNKNOWN");self.assertEqual(before["message_id"],m["message_id"])
        self.assertEqual(self.send(p)["code"],"QUERY_ORIGINAL_ONLY")
        r=self.start(route="cloud_simulated",key="FIC-OTHER")
        self.assertEqual((r["code"],r["proposal_id"],r["message_id"]),("QUERY_ORIGINAL_ONLY",p["proposal_id"],m["message_id"]))
        self.assertEqual(self.b.adapter.history(),[])
    def test_wrong_receipt_ids_never_advance(self):
        p=self.start(); m=self.send(p)
        self.assertEqual(self.b.reconcile("FIC-OP-1",p["proposal_id"],"FIC-M-wrong","RECIPIENT_SAVED_SIMULATED")["code"],"CORRELATION_MISMATCH")
        self.assertEqual(self.b.inspect("FIC-OP-1")["code"],"RECEIPT_UNKNOWN")
        self.assertEqual(self.b.reconcile("FIC-OP-1",p["proposal_id"],m["message_id"],"UNKNOWN")["code"],"RECEIPT_UNKNOWN")
    def test_known_revoke_blocks_while_unsynced_stale_is_explicit(self):
        self.b.remote_revoke()
        self.assertTrue(self.b.snapshot["active"]);self.assertFalse(self.b.authority["active"])
        self.assertEqual(self.start()["code"],"PREVIEW_SHOWN_SIMULATED")
        self.assertEqual(self.start(logical="FIC-OP-C",route="cloud_simulated",key="FIC-K-C")["code"],"FRIEND_PERMISSION_DENIED")
        self.b.sync()
        self.assertEqual(self.start(logical="FIC-OP-2",key="FIC-K-2")["code"],"FRIEND_PERMISSION_DENIED")
    def test_revoke_after_preview_blocks_nearby_send(self):
        p=self.start();self.b.remote_revoke();self.b.sync()
        self.assertEqual(self.send(p)["code"],"FRIEND_PERMISSION_DENIED")
        self.assertEqual(self.b.adapter.nearby_messages,{})
    def test_cloud_history_and_nearby_ram_isolation_restart(self):
        p=self.start();m=self.send(p)
        self.assertEqual(self.b.adapter.history(),[])
        c=self.start("FIC-C","cloud_simulated","FIC-C-K");cm=self.send(c,"FIC-C","cloud_simulated")
        self.assertEqual(len(self.b.adapter.history()),1)
        new=Boundary(self.db)
        self.assertEqual(new.adapter.history()[0][0],cm["message_id"])
        self.assertEqual(new.adapter.nearby_messages,{})
        self.assertEqual(new.inspect("FIC-OP-1")["code"],"UNKNOWN_OPERATION_NO_AUTO_SEND")
        self.assertEqual(new.adapter.receive("nearby_ble_simulated",m["message_id"],"save")["code"],"NOT_FOUND")
    def test_cross_route_same_key_conflict_in_current_instance(self):
        self.start(route="cloud_simulated")
        self.assertEqual(self.start(logical="FIC-OP-2",route="nearby_ble_simulated")["code"],"IDEMPOTENCY_CONFLICT")
    def test_saved_is_not_rendered_and_failure_does_not_send(self):
        p=self.start();m=self.send(p);mid=m["message_id"]
        saved=self.b.adapter.receive("nearby_ble_simulated",mid,"save")
        self.assertTrue(saved["saved"]);self.assertFalse(saved["presented"])
        failed=self.b.adapter.receive("nearby_ble_simulated",mid,"render",b'{')
        self.assertEqual(failed["code"],"SAVED_RENDER_FAILED_NO_RETRY");self.assertFalse(failed["presented"])
        self.assertEqual(len(self.b.adapter.nearby_messages),1)
        self.assertEqual(self.send(p)["code"],"QUERY_ORIGINAL_ONLY")
    def test_reconcile_only_matches_ids_not_human_read_proof(self):
        p=self.start();m=self.send(p)
        r=self.b.reconcile("FIC-OP-1",p["proposal_id"],m["message_id"],"RECIPIENT_SAVED_SIMULATED")
        self.assertEqual(r["code"],"RECIPIENT_SAVED_SIMULATED")
        self.assertEqual(self.send(p)["code"],"QUERY_ORIGINAL_ONLY")

if __name__=="__main__": unittest.main(verbosity=2)
