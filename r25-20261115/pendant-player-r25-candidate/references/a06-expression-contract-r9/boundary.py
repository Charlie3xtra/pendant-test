"""Independent r9 synthetic boundary experiment; never use for real messages."""
from adapter import Adapter

class Boundary:
    def __init__(self,db):
        self.adapter=Adapter(db)
        self.snapshot={"active":True,"revision":1}
        self.authority={"active":True,"revision":1}
        self.operations={}

    def remote_revoke(self):
        self.authority={"active":False,"revision":self.authority["revision"]+1}

    def sync(self): self.snapshot=dict(self.authority)

    def start(self,logical_id,actor,recipient,route,raw,key,online=True,nearby=False):
        if logical_id in self.operations:
            return {"code":"QUERY_ORIGINAL_ONLY","proposal_id":self.operations[logical_id]["proposal_id"],"message_id":self.operations[logical_id].get("message_id")}
        # Cloud uses authority; nearby uses last synced local grant, which can be stale.
        grant=self.authority["active"] if route=="cloud_simulated" else self.snapshot["active"]
        r=self.adapter.prepare(actor,recipient,route,raw,key,online=online,nearby=nearby,grant=grant)
        if r["code"]=="PREVIEW_SHOWN_SIMULATED":
            self.operations[logical_id]={"proposal_id":r["proposal_id"],"route":route,"status":"PREVIEW"}
        return r

    def send(self,logical_id,binding,digest,challenge,online=True,nearby=False):
        op=self.operations.get(logical_id)
        if not op: return {"code":"UNKNOWN_OPERATION_NO_AUTO_SEND"}
        if op["status"]!="PREVIEW": return {"code":"QUERY_ORIGINAL_ONLY","proposal_id":op["proposal_id"],"message_id":op.get("message_id")}
        if binding.get("route") != op["route"]: return {"code":"CONFIRMATION_MISMATCH"}
        grant=self.authority["active"] if op["route"]=="cloud_simulated" else self.snapshot["active"]
        r=self.adapter.confirm(op["proposal_id"],binding,digest,challenge,"FIC-PHYSICAL-EVENT-NOT-REAL-PROOF",grant=grant,online=online,nearby=nearby)
        if r["code"] in ("COMMITTED_SIMULATED","TRANSPORT_ACCEPTED_SIMULATED"):
            op.update(status="RECEIPT_UNKNOWN",message_id=r["message_id"])
        return r

    def inspect(self,logical_id):
        op=self.operations.get(logical_id)
        if not op: return {"code":"UNKNOWN_OPERATION_NO_AUTO_SEND"}
        return {"code":op["status"],"proposal_id":op["proposal_id"],"message_id":op.get("message_id"),"route":op["route"]}

    def reconcile(self,logical_id,proposal_id,message_id,observed):
        op=self.operations.get(logical_id)
        if not op or op["proposal_id"]!=proposal_id or op.get("message_id")!=message_id:
            return {"code":"CORRELATION_MISMATCH"}
        if observed not in ("RECIPIENT_SAVED_SIMULATED","RENDER_MODEL_COMPLETED_SIMULATED","UNKNOWN"):
            raise ValueError("invalid fixture observation")
        if observed!="UNKNOWN": op["status"]=observed
        return {"code":op["status"],"proposal_id":proposal_id,"message_id":message_id}
