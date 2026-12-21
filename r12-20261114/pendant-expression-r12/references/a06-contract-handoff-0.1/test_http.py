import json
import subprocess
import sys
import tempfile
import unittest
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HERE=Path(__file__).resolve().parent
def event(kind,actor="FIC-D-A",**fields):
    return dict(scope="SYNTHETIC_ONLY",protocol_version="pendant-sim/0.1",kind=kind,actor=actor,**fields)

class HTTPTests(unittest.TestCase):
    def setUp(self):
        scratch=HERE.parent.parent/"work"/"localhost-tests"
        scratch.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=scratch,ignore_cleanup_errors=True); self.db=str(Path(self.temp.name)/"fixture.sqlite"); self.proc=None; self.start()
    def tearDown(self):
        self.stop(); self.temp.cleanup()
    def start(self):
        self.proc=subprocess.Popen([sys.executable,"-B",str(HERE/"service.py"),"--db",self.db],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        line=self.proc.stdout.readline().strip()
        if not line.startswith("LISTENING 127.0.0.1:"):
            error=self.proc.stderr.read(); self.stop()
            raise RuntimeError("server startup failed: "+line+" "+error)
        self.url="http://127.0.0.1:"+line.rsplit(":",1)[1]+"/event"
    def stop(self):
        if self.proc:
            self.proc.terminate(); self.proc.wait(timeout=5)
            self.proc.stdout.close(); self.proc.stderr.close(); self.proc=None
    def call(self,kind,actor="FIC-D-A",**data):
        req=Request(self.url,data=json.dumps(event(kind,actor,**data)).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=3) as r: return json.load(r)
    def online(self,actor="FIC-D-A",value=True): return self.call("network",actor,online=value)
    def preview(self,key="FIC-K-1",content="hello"):
        return self.call("message_preview",route="cloud_simulated",recipient="FIC-D-B",content=content,idempotency_key=key)
    def confirm(self,p,**changes):
        fields=dict(proposal_id=p["proposal_id"],revision=p["revision"],digest=p["digest"],challenge=p["challenge"],fixture_confirmation="FIC-PHYSICAL-EVENT-NOT-REAL-PROOF")
        fields.update(changes); return self.call("message_confirm",**fields)
    def test_offline_and_disconnect_no_automatic_queue(self):
        self.assertEqual(self.preview()["code"],"OFFLINE_NOT_QUEUED")
        self.online(); p=self.preview()["payload"]
        self.online(value=False)
        self.assertEqual(self.confirm(p)["code"],"OFFLINE_NOT_QUEUED")
        self.assertEqual(self.online()["payload"]["auto_sent"],0)
        self.assertEqual(self.confirm(p)["code"],"NEW_PREVIEW_REQUIRED")
        self.assertEqual(self.call("message_query",proposal_id=p["proposal_id"])["code"],"NOT_SUBMITTED")
    def test_confirmation_binding_and_idempotency(self):
        first=self.online(); preview=self.preview(); self.assertGreater(preview["seq"],first["seq"]); p=preview["payload"]
        self.assertEqual(self.confirm(p,fixture_confirmation=True)["code"],"CONFIRMATION_MISMATCH")
        self.assertEqual(self.confirm(p,digest="wrong")["code"],"CONFIRMATION_MISMATCH")
        self.assertEqual(self.preview(content="HELLO")["code"],"IDEMPOTENCY_CONFLICT")
        commit=self.confirm(p); self.assertEqual(commit["code"],"COMMITTED_SIMULATED")
        self.assertEqual(self.confirm(p)["code"],"QUERY_ORIGINAL_ONLY")
        self.assertEqual(self.call("message_query",proposal_id=p["proposal_id"])["payload"]["message_id"],commit["payload"]["message_id"])
    def test_revoke_before_commit_or_delivery(self):
        self.online(); p=self.preview()["payload"]
        self.call("policy_fixture",active=False)
        self.assertEqual(self.confirm(p)["code"],"POLICY_CHANGED_NEW_PREVIEW_REQUIRED")
        self.call("policy_fixture",active=True); p=self.preview("FIC-K-2")["payload"]
        mid=self.confirm(p)["payload"]["message_id"]
        self.online("FIC-D-B"); self.call("policy_fixture",active=False)
        self.assertEqual(self.call("deliver","FIC-D-B",message_id=mid)["code"],"CURRENT_POLICY_DENIED")
    def test_restart_receipts_and_query(self):
        self.online(); self.online("FIC-D-B"); p=self.preview()["payload"]
        mid=self.confirm(p)["payload"]["message_id"]
        self.assertEqual(self.call("deliver","FIC-D-B",message_id=mid)["code"],"RECIPIENT_PERSISTED_SIMULATED")
        self.stop(); self.start()
        self.assertEqual(self.call("message_query",proposal_id=p["proposal_id"])["code"],"RECIPIENT_PERSISTED_SIMULATED")
        self.assertEqual(self.call("deliver","FIC-D-B",message_id=mid)["code"],"DUPLICATE_RECEIPT_SIMULATED")
        r=self.call("present","FIC-D-B",message_id=mid)
        self.assertEqual(r["code"],"PRESENTED_SIMULATED_NOT_HUMAN_READ"); self.assertFalse(r["payload"]["human_read"])
        self.stop(); self.start()
        self.assertEqual(self.call("message_query",proposal_id=p["proposal_id"])["code"],"PRESENTED_SIMULATED_NOT_HUMAN_READ")
    def test_preview_replay_shape_and_disconnected_revision(self):
        self.online(); p=self.preview()["payload"]
        replay=self.preview(); self.assertEqual(replay["code"],"PREVIEW_REPLAY_SIMULATED"); self.assertEqual(replay["payload"],p)
        self.online(value=False); self.online()
        self.assertEqual(self.preview()["code"],"NEW_PREVIEW_REQUIRED")
        fresh=self.preview("FIC-K-2"); self.assertNotEqual(fresh["payload"]["proposal_id"],p["proposal_id"])
    def test_concurrent_confirm_commits_once_and_query_recovers(self):
        self.online(); p=self.preview()["payload"]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:self.confirm(p),range(8)))
        self.assertEqual(sum(r["code"]=="COMMITTED_SIMULATED" for r in results),1)
        self.assertEqual(sum(r["code"]=="QUERY_ORIGINAL_ONLY" for r in results),7)
        ids={r["payload"]["message_id"] for r in results}
        self.assertEqual(len(ids),1)
        self.assertEqual(self.call("message_query",proposal_id=p["proposal_id"])["payload"]["message_id"],next(iter(ids)))
        with sqlite3.connect(self.db) as db: self.assertEqual(db.execute("SELECT count(*) FROM messages").fetchone()[0],1)
    def test_concurrent_same_key_conflict(self):
        self.online()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda content:self.preview("FIC-SAME",content),["hello","HELLO"]))
        self.assertEqual(sorted(r["code"] for r in results),["IDEMPOTENCY_CONFLICT","PREVIEW_SHOWN_SIMULATED"])
    def test_invalid_requests_return_json_and_service_survives(self):
        bodies=[b'{',b'\xff',b'{"scope":"SYNTHETIC_ONLY","scope":"SYNTHETIC_ONLY"}',json.dumps(event("network",actor=["FIC-D-A"],online=True)).encode(),json.dumps(event("message_query",proposal_id=[])).encode()]
        for body in bodies:
            req=Request(self.url,data=body,headers={"Content-Type":"application/json"})
            with self.assertRaises(HTTPError) as err: urlopen(req,timeout=3)
            self.assertEqual(err.exception.code,400); self.assertEqual(json.load(err.exception)["error"],"INVALID_REQUEST"); err.exception.close()
        req=Request(self.url,data=b'x'*65537,headers={"Content-Type":"application/json"})
        with self.assertRaises(HTTPError) as err: urlopen(req,timeout=3)
        self.assertEqual(err.exception.code,413); self.assertEqual(json.load(err.exception)["error"],"BODY_TOO_LARGE"); err.exception.close()
        self.assertEqual(self.online()["code"],"NETWORK_SIMULATED_ONLINE")
    def test_sqlite_write_lock_returns_503_then_recovers(self):
        lock=sqlite3.connect(self.db,timeout=1)
        try:
            lock.execute("BEGIN IMMEDIATE")
            req=Request(self.url,data=json.dumps(event("network",online=True)).encode(),headers={"Content-Type":"application/json"})
            with self.assertRaises(HTTPError) as err: urlopen(req,timeout=8)
            self.assertEqual(err.exception.code,503); self.assertEqual(json.load(err.exception)["error"],"STORE_UNAVAILABLE"); err.exception.close()
        finally: lock.rollback(); lock.close()
        self.assertEqual(self.online()["code"],"NETWORK_SIMULATED_ONLINE")
    def test_observe_unpersisted_offline_intent_needs_gateway_fence(self):
        # This records a known gap, not a successful fail-closed implementation.
        self.online(); p=self.preview()["payload"]
        lock=sqlite3.connect(self.db,timeout=1)
        try:
            lock.execute("BEGIN IMMEDIATE")
            req=Request(self.url,data=json.dumps(event("network",online=False)).encode(),headers={"Content-Type":"application/json"})
            with self.assertRaises(HTTPError) as err: urlopen(req,timeout=8)
            self.assertEqual(err.exception.code,503); err.exception.close()
        finally: lock.rollback(); lock.close()
        result=self.confirm(p)
        self.assertEqual(result["code"],"COMMITTED_SIMULATED", "If this changes, re-evaluate the documented boundary and gateway fence")

if __name__ == "__main__": unittest.main(verbosity=2)
