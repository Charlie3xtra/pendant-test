"""Loopback-only synthetic service, no production authentication or deployment."""
import argparse
import hashlib
import json
import secrets
import sqlite3
import time
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACTORS = {"FIC-D-A", "FIC-D-B"}
SCOPE, VERSION = "SYNTHETIC_ONLY", "pendant-sim/0.1"

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError("duplicate JSON key")
        result[key] = value
    return result

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

class Store:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS devices(actor TEXT PRIMARY KEY, online INTEGER NOT NULL, grant_active INTEGER NOT NULL, policy_revision INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, actor TEXT NOT NULL, recipient TEXT NOT NULL, body TEXT NOT NULL, revision INTEGER NOT NULL, policy_revision INTEGER NOT NULL, digest TEXT NOT NULL, challenge TEXT NOT NULL, expires_ms INTEGER NOT NULL, state TEXT NOT NULL, idem TEXT NOT NULL, fingerprint TEXT NOT NULL, UNIQUE(actor,idem));
            CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE NOT NULL, sender TEXT NOT NULL, recipient TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS receipts(message_id TEXT NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL, PRIMARY KEY(message_id,kind));
            CREATE TABLE IF NOT EXISTS event_sequence(seq INTEGER PRIMARY KEY AUTOINCREMENT);
            INSERT OR IGNORE INTO devices VALUES('FIC-D-A',0,1,1);
            INSERT OR IGNORE INTO devices VALUES('FIC-D-B',0,1,1);
            """)

    def dispatch(self, e):
        if not isinstance(e, dict) or e.get("scope") != SCOPE or e.get("protocol_version") != VERSION or not isinstance(e.get("actor"), str) or e.get("actor") not in ACTORS or not isinstance(e.get("kind"), str):
            raise ValueError("invalid synthetic envelope")
        for field in ("proposal_id", "message_id", "recipient", "content", "idempotency_key", "route", "digest", "challenge"):
            if field in e and not isinstance(e[field], str): raise ValueError("invalid field type")
        if "revision" in e and type(e["revision"]) is not int: raise ValueError("invalid revision")
        actor, kind = e["actor"], e["kind"]
        with sqlite3.connect(self.path, timeout=5) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            device = db.execute("SELECT * FROM devices WHERE actor=?", (actor,)).fetchone()
            code, payload = self._apply(db, e, device)
            seq = db.execute("INSERT INTO event_sequence DEFAULT VALUES").lastrowid
            db.commit()
            return {"seq": seq, "event": e, "code": code, "payload": payload,
                    "state": {"scope": SCOPE, "protocol_version": VERSION, "cloud_unsent_queue": [], "verification": "LOCAL_SQLITE_SYNTHETIC_ONLY"}}

    def _apply(self, db, e, device):
        actor, kind = e["actor"], e["kind"]
        if kind == "network":
            if type(e.get("online")) is not bool: raise ValueError("online must be boolean")
            db.execute("UPDATE devices SET online=? WHERE actor=?", (int(e["online"]),actor))
            if not e["online"]:
                db.execute("UPDATE proposals SET state='NEEDS_NEW_PREVIEW' WHERE actor=? AND state='PREVIEW'", (actor,))
            return ("NETWORK_SIMULATED_ONLINE" if e["online"] else "NETWORK_SIMULATED_OFFLINE"), {"auto_sent":0}
        if kind == "policy_fixture":
            if type(e.get("active")) is not bool: raise ValueError("active must be boolean")
            db.execute("UPDATE devices SET grant_active=?, policy_revision=policy_revision+1 WHERE actor=?", (int(e["active"]),actor))
            return "POLICY_CHANGED_SIMULATED", {"policy_revision":device["policy_revision"]+1}
        if kind == "message_preview":
            if e.get("route") != "cloud_simulated": return "EXPLICIT_CLOUD_ROUTE_REQUIRED", {}
            if not device["online"]: return "OFFLINE_NOT_QUEUED", {}
            recipient, body, idem = e.get("recipient"), e.get("content"), e.get("idempotency_key")
            if recipient not in ACTORS or recipient == actor or not isinstance(body,str) or not body or not isinstance(idem,str) or not idem.startswith("FIC-"):
                raise ValueError("invalid fixture proposal")
            if not device["grant_active"]: return "CURRENT_POLICY_DENIED", {}
            fp = digest({"recipient":recipient,"content":body,"route":"cloud_simulated"})
            old = db.execute("SELECT * FROM proposals WHERE actor=? AND idem=?", (actor,idem)).fetchone()
            if old:
                if old["fingerprint"] != fp: return "IDEMPOTENCY_CONFLICT", {}
                if old["state"] != "PREVIEW": return "NEW_PREVIEW_REQUIRED" if old["state"] != "COMMITTED" else "QUERY_ORIGINAL_ONLY", {"proposal_id":old["id"]}
                if int(time.time()*1000) >= old["expires_ms"]: return "PROPOSAL_EXPIRED_EXPERIMENT", {"proposal_id":old["id"]}
                return "PREVIEW_REPLAY_SIMULATED", {"actor":old["actor"],"proposal_id":old["id"],"revision":old["revision"],"policy_revision":old["policy_revision"],"route":"cloud_simulated","recipient":old["recipient"],"content":old["body"],"expires_ms":old["expires_ms"],"digest":old["digest"],"challenge":old["challenge"]}
            pid = "FIC-P-"+secrets.token_hex(12)
            expires = int(time.time()*1000)+20000  # r3 experiment only; not product TTL.
            bound = {"actor":actor,"proposal_id":pid,"revision":1,"policy_revision":device["policy_revision"],"route":"cloud_simulated","recipient":recipient,"content":body,"expires_ms":expires}
            dg, challenge = digest(bound), "FIC-C-"+secrets.token_hex(12)
            db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (pid,actor,recipient,body,1,device["policy_revision"],dg,challenge,expires,"PREVIEW",idem,fp))
            return "PREVIEW_SHOWN_SIMULATED", {**bound,"digest":dg,"challenge":challenge}
        if kind == "message_confirm":
            p=db.execute("SELECT * FROM proposals WHERE id=? AND actor=?", (e.get("proposal_id"),actor)).fetchone()
            if p is None: return "PROPOSAL_NOT_OWNED", {}
            m=db.execute("SELECT * FROM messages WHERE proposal_id=?",(p["id"],)).fetchone()
            if m: return "QUERY_ORIGINAL_ONLY", {"message_id":m["id"]}
            if not device["online"]: return "OFFLINE_NOT_QUEUED", {}
            if p["state"] != "PREVIEW": return "NEW_PREVIEW_REQUIRED", {}
            if not device["grant_active"] or p["policy_revision"] != device["policy_revision"]: return "POLICY_CHANGED_NEW_PREVIEW_REQUIRED", {}
            if int(time.time()*1000) >= p["expires_ms"]: return "PROPOSAL_EXPIRED_EXPERIMENT", {}
            if (e.get("fixture_confirmation") != "FIC-PHYSICAL-EVENT-NOT-REAL-PROOF" or e.get("revision") != p["revision"] or e.get("digest") != p["digest"] or e.get("challenge") != p["challenge"]): return "CONFIRMATION_MISMATCH", {}
            mid="FIC-M-"+secrets.token_hex(12)
            db.execute("INSERT INTO messages VALUES(?,?,?,?,?)",(mid,p["id"],actor,p["recipient"],"COMMITTED_SIMULATED"))
            db.execute("UPDATE proposals SET state='COMMITTED' WHERE id=?",(p["id"],))
            return "COMMITTED_SIMULATED", {"message_id":mid,"human_read":False}
        if kind == "message_query":
            m=db.execute("SELECT m.* FROM messages m JOIN proposals p ON p.id=m.proposal_id WHERE p.id=? AND p.actor=?",(e.get("proposal_id"),actor)).fetchone()
            return (m["status"], {"message_id":m["id"],"human_read":False}) if m else ("NOT_SUBMITTED",{})
        if kind in ("deliver", "present"):
            m=db.execute("SELECT * FROM messages WHERE id=? AND recipient=?",(e.get("message_id"),actor)).fetchone()
            if not m: return "MESSAGE_NOT_FOUND", {}
            if not device["online"]: return "RECIPIENT_OFFLINE_COMMITTED_ONLY", {}
            sender=db.execute("SELECT grant_active FROM devices WHERE actor=?",(m["sender"],)).fetchone()
            if not device["grant_active"] or not sender["grant_active"]: return "CURRENT_POLICY_DENIED", {}
            rk = "RECIPIENT_PERSISTED_SIMULATED" if kind == "deliver" else "PRESENTED_SIMULATED_NOT_HUMAN_READ"
            if kind == "present" and not db.execute("SELECT 1 FROM receipts WHERE message_id=? AND kind='RECIPIENT_PERSISTED_SIMULATED'",(m["id"],)).fetchone(): return "NOT_RECEIVED", {}
            old=db.execute("SELECT 1 FROM receipts WHERE message_id=? AND kind=?",(m["id"],rk)).fetchone()
            if old: return "DUPLICATE_RECEIPT_SIMULATED", {"message_id":m["id"],"kind":rk}
            db.execute("INSERT INTO receipts VALUES(?,?,?)",(m["id"],rk,actor))
            db.execute("UPDATE messages SET status=? WHERE id=?",(rk,m["id"]))
            return rk, {"message_id":m["id"],"human_read":False}
        raise ValueError("unknown operation")

class Handler(BaseHTTPRequestHandler):
    def respond(self,status,obj):
        data=json.dumps(obj,ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(data))); self.send_header("Connection","close"); self.end_headers(); self.wfile.write(data)
        self.close_connection=True
    def do_POST(self):
        if self.path != "/event": self.respond(404,{"error":"NOT_FOUND"}); return
        try:
            lengths=self.headers.get_all("Content-Length",[])
            if self.headers.get("Transfer-Encoding") or len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit():
                self.respond(400,{"error":"INVALID_LENGTH"}); return
            n=int(lengths[0])
            if n>65536: self.respond(413,{"error":"BODY_TOO_LARGE"}); return
            if n<1: self.respond(400,{"error":"INVALID_LENGTH"}); return
            self.connection.settimeout(3)
            raw=self.rfile.read(n)
            if len(raw)!=n: raise ValueError("incomplete body")
            e=json.loads(raw.decode("utf-8"),object_pairs_hook=unique_object,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid constant")))
            result=self.server.store.dispatch(e)
            self.respond(200,result)
        except (ValueError, UnicodeDecodeError, RecursionError): self.respond(400,{"error":"INVALID_REQUEST"})
        except socket.timeout: self.respond(408,{"error":"REQUEST_TIMEOUT"})
        except sqlite3.OperationalError: self.respond(503,{"error":"STORE_UNAVAILABLE"})
    def log_message(self, *args): pass

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--db",required=True); parser.add_argument("--port",type=int,default=0); args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler); server.store=Store(args.db)
    print("LISTENING 127.0.0.1:"+str(server.server_port),flush=True)
    server.serve_forever()
if __name__ == "__main__": main()
