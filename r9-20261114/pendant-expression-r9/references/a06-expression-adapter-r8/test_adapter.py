import copy
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from adapter import Adapter, decode, hash_obj
FIXTURES=json.loads((HERE/"fixtures.json").read_text(encoding="utf-8"))
def raw(obj): return json.dumps(obj,ensure_ascii=False).encode()
def binding(resource,route="cloud_simulated"): return {"actor":"FIC-D-A","recipient":"FIC-D-B","route":route,"resource":resource}

class ContractTests(unittest.TestCase):
    def setUp(self):
        scratch=HERE.parent.parent/"work"/"expression-tests"; scratch.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=scratch,ignore_cleanup_errors=True); self.path=str(Path(self.temp.name)/"fake.sqlite"); self.a=Adapter(self.path)
    def tearDown(self): self.temp.cleanup()
    def prepare(self,resource=None,route="cloud_simulated",key="FIC-K-1",**kw):
        return self.a.prepare("FIC-D-A","FIC-D-B",route,raw(resource or FIXTURES["stroke"]),key,**kw)
    def confirm(self,p,b,**kw):
        return self.a.confirm(p["proposal_id"],b,p["digest"],p["challenge"],"FIC-PHYSICAL-EVENT-NOT-REAL-PROOF",**kw)
    def test_resource_content_recipient_route_version_reject_old_confirmation(self):
        p=self.prepare(); b=binding(FIXTURES["stroke"])
        mutations=[]
        for path,value in [("recipient","FIC-D-A"),("route","nearby_ble_simulated")]:
            x=copy.deepcopy(b); x[path]=value; mutations.append(x)
        x=copy.deepcopy(b); x["resource"]["chunks"][0]["events"][0]["x"]=3; mutations.append(x)
        x=copy.deepcopy(b); x["resource"]["version"]="expression-fixture/2"; mutations.append(x)
        x=copy.deepcopy(b); x["resource"]["resource_id"]="FIC-R-OTHER"; mutations.append(x)
        for changed in mutations: self.assertEqual(self.confirm(p,changed,nearby=True)["code"],"CONFIRMATION_MISMATCH")
        self.assertEqual(self.confirm(p,b)["code"],"COMMITTED_SIMULATED")
    def test_idempotency_case_and_route_scope(self):
        p=self.prepare(); self.assertEqual(self.prepare()["proposal_id"],p["proposal_id"])
        changed=copy.deepcopy(FIXTURES["stroke"]); changed["resource_id"]="FIC-R-pen"
        self.assertEqual(self.prepare(changed)["code"],"IDEMPOTENCY_CONFLICT")
        # Route namespace is independent but never silently resends.
        self.assertEqual(self.prepare(route="nearby_ble_simulated",nearby=True)["code"],"PREVIEW_SHOWN_SIMULATED")
    def test_malformed_json_duplicates_limits_version_chunks_and_coordinates(self):
        cases=[b'{',b'\xff',b'{"version":1,"version":2}',b'x'*8193]
        for case in cases:
            with self.assertRaises(ValueError): decode(case)
        for mutate in ("version","chunk","coord","order"):
            x=copy.deepcopy(FIXTURES["stroke"])
            if mutate=="version": x["version"]="unknown"
            if mutate=="chunk": x["chunks"].pop()
            if mutate=="coord": x["chunks"][0]["events"][0]["x"]=128
            if mutate=="order": x["chunks"][0]["events"][0]["op"]="move"
            with self.assertRaises(ValueError): decode(raw(x))
    def test_stroke_order_animation_fixture(self):
        data=decode(raw(FIXTURES["stroke"]))
        self.assertEqual([e["op"] for c in data["chunks"] for e in c["events"]],["down","move","up","down","up"])
        self.assertEqual(decode(raw(FIXTURES["animation"]))["kind"],"animation")
    def test_save_render_failure_and_no_resend(self):
        p=self.prepare(); b=binding(FIXTURES["stroke"]); mid=self.confirm(p,b)["message_id"]
        self.assertEqual(self.a.receive("cloud_simulated",mid,"render",raw(FIXTURES["stroke"]))["code"],"NOT_SAVED")
        saved=self.a.receive("cloud_simulated",mid,"save"); self.assertTrue(saved["saved"]); self.assertFalse(saved["presented"])
        damaged=copy.deepcopy(FIXTURES["stroke"]); damaged["chunks"].pop()
        failed=self.a.receive("cloud_simulated",mid,"render",raw(damaged)); self.assertEqual(failed["code"],"SAVED_RENDER_FAILED_NO_RETRY"); self.assertFalse(failed["presented"])
        self.assertEqual(len(self.a.history()),1)
        self.assertEqual(self.confirm(p,b)["code"],"QUERY_ORIGINAL_ONLY")
        rendered=self.a.receive("cloud_simulated",mid,"render",raw(FIXTURES["stroke"])); self.assertTrue(rendered["presented"]); self.assertFalse(rendered["human_read"])
    def test_cloud_sqlite_and_nearby_ram_separate_after_restart(self):
        p=self.prepare(); cloud=self.confirm(p,binding(FIXTURES["stroke"]))["message_id"]
        n=self.prepare(route="nearby_ble_simulated",key="FIC-K-N",nearby=True)
        nb=binding(FIXTURES["stroke"],"nearby_ble_simulated"); near=self.confirm(n,nb,nearby=True)["message_id"]
        self.a.receive("nearby_ble_simulated",near,"save")
        self.assertEqual(len(self.a.history()),1); self.assertEqual(self.a.history()[0][0],cloud)
        again=Adapter(self.path); self.assertEqual(len(again.history()),1); self.assertEqual(again.receive("nearby_ble_simulated",near,"save")["code"],"NOT_FOUND")
    def test_offline_and_known_revoke_and_unreachable(self):
        self.assertEqual(self.prepare(online=False)["code"],"OFFLINE_NOT_QUEUED")
        self.assertEqual(self.prepare(grant=False)["code"],"FRIEND_PERMISSION_DENIED")
        self.assertEqual(self.prepare(route="nearby_ble_simulated",nearby=False)["code"],"PEER_UNREACHABLE")
        self.assertEqual(self.a.history(),[])
    def test_fake_confirmation_is_not_boolean(self):
        p=self.prepare(); b=binding(FIXTURES["stroke"])
        self.assertEqual(self.a.confirm(p["proposal_id"],b,p["digest"],p["challenge"],True)["code"],"CONFIRMATION_MISMATCH")
        self.assertEqual(self.a.history(),[])

if __name__=="__main__": unittest.main(verbosity=2)
