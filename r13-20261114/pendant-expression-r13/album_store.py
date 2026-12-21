"""Real SQLite album metadata and restrictive-only journal. No media bytes or URL."""
from contextlib import closing
import sqlite3
from identity_service import IdentityStore,IdentityJournal

class AlbumJournal(IdentityJournal):
    INTENT_KINDS=IdentityJournal.INTENT_KINDS+('album_member_exit','album_expansion_revoke')

class AlbumStore(IdentityStore):
    @staticmethod
    def album_tables(db):
        for sql in (
            'CREATE TABLE IF NOT EXISTS album_clock(id INTEGER PRIMARY KEY CHECK(id=1),seq INTEGER NOT NULL)',
            'CREATE TABLE IF NOT EXISTS album_activities(id TEXT PRIMARY KEY,title TEXT NOT NULL,creator TEXT NOT NULL,coarse_hint TEXT NOT NULL,membership_revision INTEGER NOT NULL)',
            'CREATE TABLE IF NOT EXISTS album_members(activity_id TEXT NOT NULL,account_id TEXT NOT NULL,state TEXT NOT NULL,revision INTEGER NOT NULL,joined_seq INTEGER,inviter TEXT NOT NULL,PRIMARY KEY(activity_id,account_id))',
            'CREATE TABLE IF NOT EXISTS album_photos(id TEXT PRIMARY KEY,activity_id TEXT NOT NULL,asset_key TEXT NOT NULL,uploader TEXT NOT NULL,shared_seq INTEGER NOT NULL,acl_revision INTEGER NOT NULL,UNIQUE(activity_id,asset_key))',
            'CREATE TABLE IF NOT EXISTS album_expansion_grants(photo_id TEXT NOT NULL,account_id TEXT NOT NULL,member_revision INTEGER NOT NULL,grant_acl_revision INTEGER NOT NULL,PRIMARY KEY(photo_id,account_id))',
            'CREATE TABLE IF NOT EXISTS album_approvals(id TEXT PRIMARY KEY,account_id TEXT NOT NULL,activity_id TEXT NOT NULL,photo_id TEXT NOT NULL,target TEXT NOT NULL,member_revision INTEGER NOT NULL,album_revision INTEGER NOT NULL,acl_revision INTEGER NOT NULL,digest TEXT NOT NULL,state TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS album_requests(account_id TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,http_status INTEGER NOT NULL,result TEXT NOT NULL,PRIMARY KEY(account_id,request_id))'):
            db.execute(sql)
        db.execute('INSERT OR IGNORE INTO album_clock VALUES(1,0)')
    def __init__(self,path):
        super().__init__(path)
        with closing(sqlite3.connect(path,timeout=.25)) as db:
            names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {'album_clock','album_activities','album_members','album_photos','album_expansion_grants','album_approvals','album_requests'}<=names:return
        with closing(sqlite3.connect(path,timeout=.25)) as db,db:
            db.execute('BEGIN IMMEDIATE');self.album_tables(db)
    def _safety_apply(self,db,intent):
        if intent['kind'] not in ('album_member_exit','album_expansion_revoke'):return super()._safety_apply(db,intent)
        self.album_tables(db)
        if intent['kind']=='album_member_exit':
            row=db.execute('SELECT * FROM album_members WHERE activity_id=? AND account_id=?',(intent['activity_id'],intent['account_id'])).fetchone()
            if not row or row['revision']!=intent['expected_member_revision']:raise sqlite3.OperationalError('album membership journal revision mismatch')
            db.execute("UPDATE album_members SET state='LEFT',revision=revision+1,joined_seq=NULL WHERE activity_id=? AND account_id=?",(intent['activity_id'],intent['account_id']))
            db.execute('UPDATE album_activities SET membership_revision=membership_revision+1 WHERE id=?',(intent['activity_id'],))
            db.execute('DELETE FROM album_expansion_grants WHERE account_id=? AND photo_id IN (SELECT id FROM album_photos WHERE activity_id=?)',(intent['account_id'],intent['activity_id']))
        else:
            row=db.execute('SELECT * FROM album_photos WHERE id=? AND activity_id=?',(intent['photo_id'],intent['activity_id'])).fetchone()
            if not row or row['uploader']!=intent['account_id'] or row['acl_revision']!=intent['expected_acl_revision']:raise sqlite3.OperationalError('album grant journal revision mismatch')
            db.execute('DELETE FROM album_expansion_grants WHERE photo_id=? AND account_id=?',(intent['photo_id'],intent['target']))
            db.execute('UPDATE album_photos SET acl_revision=acl_revision+1 WHERE id=?',(intent['photo_id'],))
        # A restriction and its original-request receipt reconcile together; no positive work is queued.
        import json
        db.execute('INSERT INTO album_requests VALUES(?,?,?,?,?)',(intent['account_id'],intent['request_id'],intent['body_sha256'],200,json.dumps(intent['result'],ensure_ascii=False,sort_keys=True,separators=(',',':'))))
