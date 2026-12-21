"""Independent synthetic expression adapter. No auth, Bluetooth or real rendering."""
import hashlib
import json
import secrets
import sqlite3

VERSION = "expression-fixture/1"
LIMIT = 8192  # Local experiment, not product policy.

def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj: raise ValueError("duplicate key")
        obj[key] = value
    return obj

def decode(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT: raise ValueError("invalid size")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid constant")))
    except (UnicodeDecodeError, RecursionError) as exc: raise ValueError("invalid json") from exc
    validate(obj)
    return obj

def validate(obj):
    if not isinstance(obj,dict) or set(obj) != {"version","resource_id","kind","chunks"}: raise ValueError("invalid fields")
    if obj["version"] != VERSION: raise ValueError("unsupported version")
    if not isinstance(obj["resource_id"],str) or not obj["resource_id"].startswith("FIC-R-"): raise ValueError("invalid resource")
    if obj["kind"] not in ("strokes","animation"): raise ValueError("invalid kind")
    chunks=obj["chunks"]
    if not isinstance(chunks,list) or not chunks or len(chunks)>64: raise ValueError("missing chunks")
    for i,chunk in enumerate(chunks):
        if not isinstance(chunk,dict) or set(chunk)!={"index","total","events"} or type(chunk["index"]) is not int or type(chunk["total"]) is not int or chunk["index"]!=i or chunk["total"]!=len(chunks): raise ValueError("missing or unordered chunks")
        if not isinstance(chunk["events"],list) or not chunk["events"] or len(chunk["events"])>128: raise ValueError("invalid events")
    events=[event for chunk in chunks for event in chunk["events"]]
    if obj["kind"]=="strokes":
        down=False
        for item in events:
            if not isinstance(item,dict) or set(item)!={"op","x","y"} or item["op"] not in ("down","move","up") or type(item["x"]) is not int or type(item["y"]) is not int or not 0<=item["x"]<=127 or not 0<=item["y"]<=127: raise ValueError("invalid stroke")
            if (item["op"]=="down" and down) or (item["op"] in ("move","up") and not down): raise ValueError("stroke order")
            if item["op"]=="down": down=True
            if item["op"]=="up": down=False
        if down: raise ValueError("unfinished stroke")
    else:
        for item in events:
            if not isinstance(item,dict) or set(item)!={"frame","duration_ms"} or type(item["frame"]) is not int or not 0<=item["frame"]<=15 or type(item["duration_ms"]) is not int or not 1<=item["duration_ms"]<=2000: raise ValueError("invalid frame")

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def hash_obj(obj): return hashlib.sha256(canonical(obj)).hexdigest()

class Adapter:
    def __init__(self, db_path):
        self.path=db_path; self.nearby_proposals={}; self.nearby_messages={}; self.nearby_keys={}
        with sqlite3.connect(self.path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, idem TEXT UNIQUE NOT NULL, binding TEXT NOT NULL, digest TEXT NOT NULL, challenge TEXT NOT NULL, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE NOT NULL, binding TEXT NOT NULL, saved INTEGER NOT NULL DEFAULT 0, presented INTEGER NOT NULL DEFAULT 0, error TEXT);
            """)
    def prepare(self,actor,recipient,route,raw,key,online=True,nearby=False,grant=True):
        if actor not in ("FIC-D-A","FIC-D-B") or recipient not in ("FIC-D-A","FIC-D-B") or actor==recipient or not isinstance(key,str) or not key.startswith("FIC-"): raise ValueError("fixture only")
        if route not in ("cloud_simulated","nearby_ble_simulated"): raise ValueError("route required")
        if not grant: return {"code":"FRIEND_PERMISSION_DENIED"}
        if route=="cloud_simulated" and not online: return {"code":"OFFLINE_NOT_QUEUED"}
        if route=="nearby_ble_simulated" and not nearby: return {"code":"PEER_UNREACHABLE"}
        resource=decode(raw); binding={"actor":actor,"recipient":recipient,"route":route,"resource":resource}
        dg=hash_obj(binding); serialized=canonical(binding).decode()
        if route=="cloud_simulated":
            if (actor,key) in self.nearby_keys: return {"code":"IDEMPOTENCY_CONFLICT"}
            with sqlite3.connect(self.path,timeout=5) as db:
                db.execute("BEGIN IMMEDIATE"); old=db.execute("SELECT id,binding,digest,challenge,state FROM proposals WHERE idem=?",(actor+"|"+key,)).fetchone()
                if old:
                    if old[1]!=serialized: return {"code":"IDEMPOTENCY_CONFLICT"}
                    return {"code":"PREVIEW_REPLAY_SIMULATED","proposal_id":old[0],"digest":old[2],"challenge":old[3],"state":old[4]}
                p={"proposal_id":"FIC-P-"+secrets.token_hex(10),"digest":dg,"challenge":"FIC-C-"+secrets.token_hex(10)}
                db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(p["proposal_id"],actor+"|"+key,serialized,dg,p["challenge"],"PREVIEW"))
        else:
            with sqlite3.connect(self.path) as db:
                if db.execute("SELECT 1 FROM proposals WHERE idem=?",(actor+"|"+key,)).fetchone(): return {"code":"IDEMPOTENCY_CONFLICT"}
            scope=(actor,key); old=self.nearby_keys.get(scope)
            if old:
                p=self.nearby_proposals[old]
                if p["binding"]!=binding: return {"code":"IDEMPOTENCY_CONFLICT"}
                return {"code":"PREVIEW_REPLAY_SIMULATED",**{k:p[k] for k in ("proposal_id","digest","challenge")},"state":p["state"]}
            p={"proposal_id":"FIC-P-"+secrets.token_hex(10),"digest":dg,"challenge":"FIC-C-"+secrets.token_hex(10)}
            self.nearby_keys[scope]=p["proposal_id"]; self.nearby_proposals[p["proposal_id"]]={**p,"binding":binding,"state":"PREVIEW"}
        return {"code":"PREVIEW_SHOWN_SIMULATED",**p}
    def confirm(self,proposal_id,binding,digest,challenge,fixture_event,grant=True,online=True,nearby=False):
        route=binding.get("route") if isinstance(binding,dict) else None
        if route not in ("cloud_simulated","nearby_ble_simulated"): return {"code":"CONFIRMATION_MISMATCH"}
        if not grant: return {"code":"FRIEND_PERMISSION_DENIED"}
        if route=="cloud_simulated" and not online: return {"code":"OFFLINE_NOT_QUEUED"}
        if route=="nearby_ble_simulated" and not nearby: return {"code":"PEER_UNREACHABLE"}
        if fixture_event!="FIC-PHYSICAL-EVENT-NOT-REAL-PROOF": return {"code":"CONFIRMATION_MISMATCH"}
        if route=="cloud_simulated":
            with sqlite3.connect(self.path,timeout=5) as db:
                db.execute("BEGIN IMMEDIATE"); p=db.execute("SELECT binding,digest,challenge,state FROM proposals WHERE id=?",(proposal_id,)).fetchone()
                if not p or p[0]!=canonical(binding).decode() or p[1]!=digest or p[2]!=challenge or hash_obj(binding)!=digest: return {"code":"CONFIRMATION_MISMATCH"}
                old=db.execute("SELECT id FROM messages WHERE proposal_id=?",(proposal_id,)).fetchone()
                if old: return {"code":"QUERY_ORIGINAL_ONLY","message_id":old[0]}
                mid="FIC-M-"+secrets.token_hex(10); db.execute("INSERT INTO messages(id,proposal_id,binding) VALUES(?,?,?)",(mid,proposal_id,p[0])); db.execute("UPDATE proposals SET state='COMMITTED' WHERE id=?",(proposal_id,))
                return {"code":"COMMITTED_SIMULATED","message_id":mid}
        p=self.nearby_proposals.get(proposal_id)
        if not p or p["binding"]!=binding or p["digest"]!=digest or p["challenge"]!=challenge or hash_obj(binding)!=digest: return {"code":"CONFIRMATION_MISMATCH"}
        if p.get("message_id"): return {"code":"QUERY_ORIGINAL_ONLY","message_id":p["message_id"]}
        mid="FIC-M-"+secrets.token_hex(10); p["message_id"]=mid; p["state"]="COMMITTED"; self.nearby_messages[mid]={"binding":binding,"saved":False,"presented":False,"error":None}
        return {"code":"TRANSPORT_ACCEPTED_SIMULATED","message_id":mid}
    def receive(self,route,message_id,action,raw=None):
        if action not in ("save","render"): raise ValueError("action required")
        def evaluate(binding,saved,presented):
            if action=="save": return True,presented,None,"RECIPIENT_SAVED_SIMULATED"
            if not saved: return False,presented,None,"NOT_SAVED"
            try:
                if decode(raw)!=json.loads(binding)["resource"]: raise ValueError("resource mismatch")
            except (ValueError,TypeError): return True,presented,"RENDER_FAILED","SAVED_RENDER_FAILED_NO_RETRY"
            return True,True,None,"RENDER_MODEL_COMPLETED_SIMULATED"
        if route=="cloud_simulated":
            with sqlite3.connect(self.path) as db:
                row=db.execute("SELECT binding,saved,presented FROM messages WHERE id=?",(message_id,)).fetchone()
                if not row: return {"code":"NOT_FOUND"}
                saved,presented,error,code=evaluate(row[0],bool(row[1]),bool(row[2]))
                db.execute("UPDATE messages SET saved=?,presented=?,error=? WHERE id=?",(int(saved),int(presented),error,message_id))
        elif route=="nearby_ble_simulated":
            m=self.nearby_messages.get(message_id)
            if not m: return {"code":"NOT_FOUND"}
            saved,presented,error,code=evaluate(canonical(m["binding"]).decode(),m["saved"],m["presented"])
            m.update(saved=saved,presented=presented,error=error)
        else: raise ValueError("route required")
        return {"code":code,"saved":saved,"presented":presented,"human_read":False}
    def history(self):
        with sqlite3.connect(self.path) as db: return db.execute("SELECT id,saved,presented,error FROM messages ORDER BY rowid").fetchall()
