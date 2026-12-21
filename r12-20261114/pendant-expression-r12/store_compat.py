"""Pinned A06 Store compatibility plus ordered local safety transactions; no specialty Handler."""
import time,sqlite3
from pathlib import Path
from contextlib import closing
from vendor.a06_localhttp.service import Store,ACTORS,SCOPE,VERSION

class StoreCompat(Store):
    def __init__(self,path):
        self.path=path;self.applied_safety_seq=0
        # Existing DBs must be readable at startup even while another owned
        # connection holds BEGIN IMMEDIATE. Schema writes occur in our transaction.
        if Path(path).exists():
            with closing(sqlite3.connect(path,timeout=0.25)) as db:
                tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if {'devices','proposals','messages','receipts','event_sequence'}<=tables:return
        # Preserve the pinned schema while closing initialization immediately.
        # The pinned producer's connection context only commits; on Windows its
        # unclosed handle can retain a freshly created fixture DB until GC.
        with closing(sqlite3.connect(path,timeout=.25)) as db,db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS devices(actor TEXT PRIMARY KEY, online INTEGER NOT NULL, grant_active INTEGER NOT NULL, policy_revision INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, actor TEXT NOT NULL, recipient TEXT NOT NULL, body TEXT NOT NULL, revision INTEGER NOT NULL, policy_revision INTEGER NOT NULL, digest TEXT NOT NULL, challenge TEXT NOT NULL, expires_ms INTEGER NOT NULL, state TEXT NOT NULL, idem TEXT NOT NULL, fingerprint TEXT NOT NULL, UNIQUE(actor,idem));
            CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE NOT NULL, sender TEXT NOT NULL, recipient TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS receipts(message_id TEXT NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL, PRIMARY KEY(message_id,kind));
            CREATE TABLE IF NOT EXISTS event_sequence(seq INTEGER PRIMARY KEY AUTOINCREMENT);
            INSERT OR IGNORE INTO devices VALUES('FIC-D-A',0,1,1);
            INSERT OR IGNORE INTO devices VALUES('FIC-D-B',0,1,1);
            """)
    def reconcile(self,entries):return self.dispatch(None,safety_entries=entries)
    def dispatch(self,e,safety_entries=(),ram_online=None):
        if e is not None and (not isinstance(e,dict) or e.get('scope')!=SCOPE or e.get('protocol_version')!=VERSION or e.get('actor') not in ACTORS or not isinstance(e.get('kind'),str)):
            raise ValueError('invalid synthetic envelope')
        with closing(sqlite3.connect(self.path,timeout=0.25)) as db, db:
            db.row_factory=sqlite3.Row;db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS gateway_safety(seq INTEGER PRIMARY KEY,digest TEXT NOT NULL)')
            applied={r['seq']:r['digest'] for r in db.execute('SELECT * FROM gateway_safety')}
            if applied and max(applied)>len(safety_entries):raise sqlite3.OperationalError('Safety journal missing committed entries')
            for entry in safety_entries:
                seq=entry['seq']
                if seq in applied:
                    if applied[seq]!=entry['digest']:raise sqlite3.OperationalError('Safety journal identity mismatch')
                    continue
                self._safety_apply(db,entry['intent'])
                db.execute('INSERT INTO gateway_safety VALUES(?,?)',(seq,entry['digest']))
            if e is not None:
                device=db.execute('SELECT * FROM devices WHERE actor=?',(e['actor'],)).fetchone()
                if ram_online is not None:
                    device=dict(device);device['online']=int(bool(device['online']) and ram_online)
                code,payload=self._apply(db,e,device)
                seq=db.execute('INSERT INTO event_sequence DEFAULT VALUES').lastrowid
                result=dict(seq=seq,event=e,code=code,payload=payload)
            else:result=None
            db.commit();self.applied_safety_seq=len(safety_entries)
            return result
    def _safety_apply(self,db,intent):
        def apply(kind,actor,**kw):
            e=dict(scope=SCOPE,protocol_version=VERSION,kind=kind,actor=actor,**kw)
            device=db.execute('SELECT * FROM devices WHERE actor=?',(actor,)).fetchone()
            return self._apply(db,e,device)
        if intent['kind']=='reset':
            for actor in sorted(ACTORS):apply('network',actor,online=False)
        elif intent['kind']=='offline':apply('network',intent['actor'],online=False)
        elif intent['kind']=='network':apply('network',intent['actor'],online=intent['online'])
        elif intent['kind']=='policy':
            for actor in sorted(ACTORS):apply('policy_fixture',actor,active=intent['friends'][actor] and intent['authority_message'])
        elif intent['kind']=='cancel':apply('message_cancel',intent['actor'],proposal_id=intent['proposal_id'])
        else:raise ValueError('unsupported safety intent')
    def _apply(self,db,e,device):
        if e['kind']=='message_cancel':
            p=db.execute('SELECT * FROM proposals WHERE id=? AND actor=?',(e.get('proposal_id'),e['actor'])).fetchone()
            if p is None:return 'PROPOSAL_NOT_OWNED',{}
            m=db.execute('SELECT id FROM messages WHERE proposal_id=?',(p['id'],)).fetchone()
            if m:return 'ALREADY_SUBMITTED_QUERY_ONLY',{'proposal_id':p['id'],'message_id':m['id']}
            db.execute("UPDATE proposals SET state='CANCELLED' WHERE id=?",(p['id'],))
            return 'CANCELLED_NOT_SENT',{'proposal_id':p['id']}
        code,payload=super()._apply(db,e,device)
        if code=='PREVIEW_REPLAY_SIMULATED':
            p=payload;pid=p['id']
            m=db.execute('SELECT id FROM messages WHERE proposal_id=?',(pid,)).fetchone()
            if m:return 'QUERY_ORIGINAL_ONLY',{'proposal_id':pid,'message_id':m['id']}
            if p['state']!='PREVIEW':return 'NEW_PREVIEW_REQUIRED',{'proposal_id':pid}
            if int(time.time()*1000)>=p['expires_ms']:return 'PROPOSAL_EXPIRED_EXPERIMENT',{'proposal_id':pid}
            payload=dict(actor=p['actor'],proposal_id=pid,revision=p['revision'],policy_revision=p['policy_revision'],
                         route='cloud_simulated',recipient=p['recipient'],content=p['body'],expires_ms=p['expires_ms'],digest=p['digest'],challenge=p['challenge'])
        return code,payload
