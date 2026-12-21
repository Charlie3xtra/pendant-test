"""One canonical contact-message domain in the existing owned SQLite DB."""
from pathlib import Path
from contextlib import closing
import json,sqlite3
from media_store import MediaStore
from extra_album_store import ExtraAlbumJournal

class ContactJournal(ExtraAlbumJournal):
    INTENT_KINDS=ExtraAlbumJournal.INTENT_KINDS+('contact_edit','contact_cancel','contact_policy_revoke','contact_directory_bump')

class ContactStore(MediaStore):
    @staticmethod
    def contact_tables(db):
        for sql in (
            'CREATE TABLE IF NOT EXISTS contact_profile(id INTEGER PRIMARY KEY CHECK(id=1),fingerprint TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS contact_directories(owner TEXT PRIMARY KEY,revision INTEGER NOT NULL)',
            'CREATE TABLE IF NOT EXISTS contact_entries(id TEXT PRIMARY KEY,owner TEXT NOT NULL,target TEXT NOT NULL,label TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS contact_permissions(owner TEXT NOT NULL,entry_id TEXT NOT NULL,decision TEXT NOT NULL,revision INTEGER NOT NULL,rule_ref TEXT NOT NULL,PRIMARY KEY(owner,entry_id))',
            'CREATE TABLE IF NOT EXISTS contact_drafts(owner TEXT NOT NULL,session_id TEXT NOT NULL,context_id TEXT NOT NULL,generation INTEGER NOT NULL,current_proposal TEXT,PRIMARY KEY(owner,session_id,context_id))',
            'CREATE TABLE IF NOT EXISTS contact_proposals(id TEXT PRIMARY KEY,owner TEXT NOT NULL,session_id TEXT NOT NULL,service_epoch TEXT NOT NULL,context_id TEXT NOT NULL,generation INTEGER NOT NULL,binding TEXT NOT NULL,digest TEXT NOT NULL,state TEXT NOT NULL,message_id TEXT)',
            'CREATE TABLE IF NOT EXISTS contact_messages(id TEXT PRIMARY KEY,proposal_id TEXT NOT NULL UNIQUE,sender TEXT NOT NULL,recipient TEXT NOT NULL,sender_device TEXT NOT NULL,recipient_device TEXT NOT NULL,entry_id TEXT NOT NULL,policy_revision INTEGER NOT NULL,text TEXT NOT NULL,text_sha256 TEXT NOT NULL,created_at INTEGER NOT NULL)',
            'CREATE TABLE IF NOT EXISTS contact_requests(owner TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,http_status INTEGER NOT NULL,result TEXT NOT NULL,PRIMARY KEY(owner,request_id))'):
            db.execute(sql)
    def __init__(self,path,profile,fingerprint):
        existing=False
        if Path(path).exists():
            with closing(sqlite3.connect(path,timeout=.25)) as db:
                names={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'identity_accounts' in names and 'contact_profile' not in names:raise ValueError('R17_REQUIRES_NEW_CONTACT_FIC_DB_NO_MIGRATION')
                if 'contact_profile' in names:
                    row=db.execute('SELECT fingerprint FROM contact_profile WHERE id=1').fetchone()
                    if not row or row[0]!=fingerprint:raise ValueError('CONTACT_PROFILE_CHANGED_USE_NEW_OWN_DB')
                    needed={'contact_directories','contact_entries','contact_permissions','contact_drafts','contact_proposals','contact_messages','contact_requests'}
                    if not needed<=names:raise ValueError('INCOMPLETE_CONTACT_SCHEMA')
                    existing=True
        super().__init__(path)
        if existing:return
        with closing(sqlite3.connect(path,timeout=.25)) as db,db:
            db.execute('BEGIN IMMEDIATE');self.contact_tables(db);db.execute('INSERT INTO contact_profile VALUES(1,?)',(fingerprint,))
            for owner,entries in profile['directories'].items():
                self.require_system_user(owner,db);db.execute('INSERT INTO contact_directories VALUES(?,1)',(owner,))
                for e in entries:
                    self.require_system_user(e['target'],db);db.execute('INSERT INTO contact_entries VALUES(?,?,?,?)',(e['id'],owner,e['target'],e['label']))
            for p in profile['permissions']:db.execute('INSERT INTO contact_permissions VALUES(?,?,?,?,?)',(p['owner'],p['entry'],p['decision'],p['revision'],p['rule']))
    def _safety_apply(self,db,i):
        kind=i['kind']
        if kind not in ContactJournal.INTENT_KINDS[-4:]:
            result=super()._safety_apply(db,i)
            if kind=='reset':
                self.contact_tables(db);db.execute("UPDATE contact_proposals SET state='STALE_SERVICE_EPOCH' WHERE state='PREVIEW'")
            elif kind in ('policy','identity_device_policy'):
                self.contact_tables(db);db.execute("UPDATE contact_proposals SET state='RUNTIME_PERMISSION_CHANGED' WHERE state='PREVIEW'")
            elif kind=='network' and not i['online']:
                self.contact_tables(db);db.execute("UPDATE contact_proposals SET state='OFFLINE_INVALIDATED' WHERE owner IN (SELECT owner_id FROM identity_device_access WHERE device_id=?) AND state='PREVIEW'",(i['actor'],))
            return result
        self.contact_tables(db)
        if kind=='contact_edit':
            key=(i['account_id'],i['session_id'],i['context_id']);row=db.execute('SELECT generation FROM contact_drafts WHERE owner=? AND session_id=? AND context_id=?',key).fetchone()
            if not row:db.execute('INSERT INTO contact_drafts VALUES(?,?,?,?,NULL)',(*key,i['generation']))
            elif row[0]<i['generation']:db.execute('UPDATE contact_drafts SET generation=?,current_proposal=NULL WHERE owner=? AND session_id=? AND context_id=?',(i['generation'],*key))
            db.execute("UPDATE contact_proposals SET state='SUPERSEDED' WHERE owner=? AND session_id=? AND context_id=? AND generation<? AND state='PREVIEW'",(*key,i['generation']))
        elif kind=='contact_cancel':
            row=db.execute('SELECT owner,state,message_id FROM contact_proposals WHERE id=?',(i['proposal_id'],)).fetchone()
            if not row or row[0]!=i['account_id'] or row[2]:raise sqlite3.OperationalError('contact cancellation journal mismatch')
            db.execute("UPDATE contact_proposals SET state='CANCELLED' WHERE id=?",(i['proposal_id'],))
        elif kind=='contact_policy_revoke':
            row=db.execute('SELECT revision FROM contact_permissions WHERE owner=? AND entry_id=?',(i['account_id'],i['entry_id'])).fetchone()
            if not row or row[0]!=i['expected_revision']:raise sqlite3.OperationalError('contact policy journal revision mismatch')
            db.execute("UPDATE contact_permissions SET decision='DENY',revision=revision+1 WHERE owner=? AND entry_id=?",(i['account_id'],i['entry_id']))
        else:
            row=db.execute('SELECT revision FROM contact_directories WHERE owner=?',(i['account_id'],)).fetchone()
            if not row or row[0]!=i['expected_revision']:raise sqlite3.OperationalError('contact directory journal mismatch')
            db.execute('UPDATE contact_directories SET revision=revision+1 WHERE owner=?',(i['account_id'],))
            db.execute("UPDATE contact_proposals SET state='DIRECTORY_CHANGED' WHERE owner=? AND state='PREVIEW'",(i['account_id'],))
        if 'request_id' in i:
            db.execute('INSERT INTO contact_requests VALUES(?,?,?,?,?)',(i['account_id'],i['request_id'],i['body_sha256'],200,json.dumps(i['result'],ensure_ascii=False,sort_keys=True,separators=(',',':'))))
