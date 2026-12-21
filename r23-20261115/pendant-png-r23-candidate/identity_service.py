"""Local credential/session/device-control service. Only synthetic fixture accounts.
Real SQL enforcement; no OIDC, trusted device possession or production deployment.
"""
import hashlib,json,secrets,sqlite3,time
from contextlib import closing
from dataclasses import dataclass
from resource_expression_service import ResourceStore,ResourceJournal
from expression_model import canonical
from core import A,B
USERS={'FIC-U-A':'FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT','FIC-U-B':'FIC-PASSWORD-B-ONLY-LOCAL-EXPERIMENT','FIC-U-C':'FIC-PASSWORD-C-ONLY-LOCAL-EXPERIMENT'}
OWNERS={A:'FIC-U-A',B:'FIC-U-B','FIC-D-C':'FIC-U-C'}
# Deliberate orphan credential record for negative qualification tests only.
# This is NOT a system user and cannot obtain a login session.
NEGATIVE_CREDENTIALS={'FIC-VISITOR-NO-DEVICE':'FIC-PASSWORD-VISITOR-NEGATIVE-ONLY'}
ITERATIONS=600000

@dataclass(frozen=True)
class IdentityConfig:
    log_retention_days:int
    session_ttl_seconds:int
    def __post_init__(self):
        if type(self.log_retention_days) is not int or not 14<=self.log_retention_days<=30:raise ValueError('explicit log retention 14..30 days required; no production default')
        if type(self.session_ttl_seconds) is not int or not 30<=self.session_ttl_seconds<=86400:raise ValueError('explicit local experiment session TTL 30..86400 seconds required')

class IdentityError(ValueError):
    def __init__(self,status,code):self.status=status;self.code=code;super().__init__(code)

def password_hash(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,ITERATIONS).hex()
def verifier(secret):return hashlib.sha256(secret.encode('ascii')).hexdigest()

class IdentityJournal(ResourceJournal):
    INTENT_KINDS=ResourceJournal.INTENT_KINDS+('identity_device_policy','identity_session_revoke')

class IdentityStore(ResourceStore):
    def identity_tables(self,db):
        for sql in (
            'CREATE TABLE IF NOT EXISTS identity_accounts(id TEXT PRIMARY KEY,salt BLOB NOT NULL,password_hash TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS identity_device_access(device_id TEXT PRIMARY KEY,owner_id TEXT NOT NULL,active INTEGER NOT NULL,revision INTEGER NOT NULL)',
            'CREATE TABLE IF NOT EXISTS identity_sessions(id TEXT PRIMARY KEY,verifier_hash TEXT NOT NULL,account_id TEXT NOT NULL,epoch TEXT NOT NULL,created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,revoked INTEGER NOT NULL DEFAULT 0)',
            'CREATE TABLE IF NOT EXISTS identity_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id TEXT,action TEXT NOT NULL,device_id TEXT,result TEXT NOT NULL,created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,retention_days INTEGER NOT NULL)'):
            db.execute(sql)
    def __init__(self,path):
        super().__init__(path)
        with closing(sqlite3.connect(path,timeout=.25)) as db:
            names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'identity_accounts' not in names:
            with closing(sqlite3.connect(path,timeout=.25)) as db,db:
                db.execute('BEGIN IMMEDIATE');self.identity_tables(db)
                for ident,password in {**USERS,**NEGATIVE_CREDENTIALS}.items():
                    salt=secrets.token_bytes(16);db.execute('INSERT INTO identity_accounts VALUES(?,?,?)',(ident,salt,password_hash(password,salt)))
                for device,owner in OWNERS.items():db.execute('INSERT INTO identity_device_access VALUES(?,?,?,1)',(device,owner,int(device in (A,B))))
    def _safety_apply(self,db,intent):
        self.identity_tables(db)
        if intent['kind']=='identity_session_revoke':
            db.execute('UPDATE identity_sessions SET revoked=1 WHERE id=? AND account_id=?',(intent['session_id'],intent['account_id']));return
        if intent['kind']=='identity_device_policy':
            self.tables(db);d=db.execute('SELECT * FROM identity_device_access WHERE device_id=?',(intent['actor'],)).fetchone()
            if not d or d['owner_id']!=intent['account_id'] or d['revision']>=intent['revision']:raise sqlite3.OperationalError('identity policy journal mismatch')
            db.execute('UPDATE identity_device_access SET active=?,revision=? WHERE device_id=?',(int(intent['active']),intent['revision'],intent['actor']))
            db.execute("UPDATE proposals SET state='NEEDS_NEW_PREVIEW' WHERE actor=? AND state='PREVIEW'",(intent['actor'],))
            db.execute("UPDATE expression_render_runs SET state='INTERRUPTED' WHERE recipient=? AND state='PLAYING'",(intent['actor'],))
            db.execute('DELETE FROM expression_receiver_heads WHERE actor=?',(intent['actor'],))
            self.audit_row(db,intent['account_id'],'DEVICE_ACCESS_POLICY',intent['actor'],'RESTRICTED' if not intent['active'] else 'ENABLED_NEW_REVISION',intent['at'],intent['retention_days']);return
        return super()._safety_apply(db,intent)
    def read(self,sql,args=()):
        with closing(sqlite3.connect(self.path,timeout=.25)) as db:
            db.row_factory=sqlite3.Row;return [dict(r) for r in db.execute(sql,args)]
    @staticmethod
    def audit_row(db,account,action,device,result,now,days):
        db.execute('DELETE FROM identity_audit WHERE expires_at<=?',(now,))
        db.execute('INSERT INTO identity_audit(account_id,action,device_id,result,created_at,expires_at,retention_days) VALUES(?,?,?,?,?,?,?)',(account,action,device,result,now,now+days*86400,days))
    def audit(self,account,action,device,result,now,days):
        with closing(sqlite3.connect(self.path,timeout=.25)) as db,db:
            db.execute('BEGIN IMMEDIATE');self.audit_row(db,account,action,device,result,now,days)
    def login(self,account,password,epoch,now,config):
        if not isinstance(account,str) or not account.startswith('FIC-') or not 1<=len(account)<=64 or not isinstance(password,str) or not 1<=len(password.encode('utf-8'))<=256:raise IdentityError(400,'INVALID_LOCAL_CREDENTIAL_REQUEST')
        rows=self.read('SELECT * FROM identity_accounts WHERE id=?',(account,));row=rows[0] if rows else None
        calculated=password_hash(password,row['salt'] if row else b'FIC-DUMMY-SALT!!')
        valid=bool(row and secrets.compare_digest(calculated,row['password_hash']))
        if not valid:
            self.audit(None,'LOGIN',None,'DENIED',now,config.log_retention_days);raise IdentityError(401,'INVALID_CREDENTIALS')
        if not self.is_system_user(account):
            self.audit(account,'LOGIN',None,'DENIED_NO_QUALIFYING_DEVICE',now,config.log_retention_days);raise IdentityError(403,'SYSTEM_DEVICE_QUALIFICATION_REQUIRED')
        sid=secrets.token_hex(12);secret=secrets.token_urlsafe(32);expires=now+config.session_ttl_seconds
        with closing(sqlite3.connect(self.path,timeout=.25)) as db,db:
            db.execute('BEGIN IMMEDIATE');db.execute('INSERT INTO identity_sessions VALUES(?,?,?,?,?,?,0)',(sid,verifier(secret),account,epoch,now,expires));self.audit_row(db,account,'LOGIN',None,'ALLOWED',now,config.log_retention_days)
        return dict(token=sid+'.'+secret,account_id=account,expires_at=expires,scope='SYNTHETIC_ONLY',credential_adapter='LOCAL_FIC_PASSWORD_FIXTURE_NOT_PRODUCTION_IDENTITY')
    def is_system_user(self,account,db=None):
        if db is not None:
            return bool(db.execute('SELECT 1 FROM identity_accounts a JOIN identity_device_access d ON d.owner_id=a.id WHERE a.id=? LIMIT 1',(account,)).fetchone())
        return bool(self.read('SELECT 1 FROM identity_accounts a JOIN identity_device_access d ON d.owner_id=a.id WHERE a.id=? LIMIT 1',(account,)))
    def require_system_user(self,account,db=None):
        if not self.is_system_user(account,db):raise IdentityError(403,'SYSTEM_DEVICE_QUALIFICATION_REQUIRED')
    def maintenance(self,now):
        with closing(sqlite3.connect(self.path,timeout=.25)) as db,db:
            db.execute('BEGIN IMMEDIATE');count=db.execute('DELETE FROM identity_audit WHERE expires_at<=?',(now,)).rowcount
        return count
