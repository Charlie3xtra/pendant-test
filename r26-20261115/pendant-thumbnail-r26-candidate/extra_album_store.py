"""Single-photo nonparticipant grants; distinct from member old-photo expansion."""
from contextlib import closing
from pathlib import Path
import json,sqlite3
from album_store import AlbumStore,AlbumJournal

class ExtraAlbumJournal(AlbumJournal):
    INTENT_KINDS=AlbumJournal.INTENT_KINDS+('album_extra_revoke',)

class ExtraAlbumStore(AlbumStore):
    @staticmethod
    def extra_tables(db):
        db.execute('CREATE TABLE IF NOT EXISTS album_extra_grants(id TEXT PRIMARY KEY,activity_id TEXT NOT NULL,photo_id TEXT NOT NULL,target TEXT NOT NULL,issuer TEXT NOT NULL,scope TEXT NOT NULL,resource_sha256 TEXT NOT NULL,issuer_member_revision INTEGER NOT NULL,target_state TEXT NOT NULL,target_member_revision INTEGER NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,UNIQUE(photo_id,target))')
        db.execute('CREATE TABLE IF NOT EXISTS album_extra_approvals(id TEXT PRIMARY KEY,issuer TEXT NOT NULL,activity_id TEXT NOT NULL,photo_id TEXT NOT NULL,target TEXT NOT NULL,scope TEXT NOT NULL,resource_sha256 TEXT NOT NULL,issuer_member_revision INTEGER NOT NULL,target_state TEXT NOT NULL,target_member_revision INTEGER NOT NULL,album_revision INTEGER NOT NULL,photo_acl_revision INTEGER NOT NULL,expected_grant_revision INTEGER NOT NULL,digest TEXT NOT NULL,state TEXT NOT NULL)')
    def __init__(self,path):
        # Do not migrate or partially mutate a prior A/B-only release database.
        if Path(path).exists():
            with closing(sqlite3.connect(path,timeout=.25)) as db:
                names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'identity_accounts' in names and not db.execute("SELECT 1 FROM identity_accounts WHERE id='FIC-U-C'").fetchone():raise ValueError('R13_REQUIRES_NEW_FIC_DB_WITH_C_PROVISIONING; old release DB is not migrated')
        super().__init__(path)
        with closing(sqlite3.connect(path,timeout=.25)) as db:
            names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {'album_extra_grants','album_extra_approvals'}<=names:return
        with closing(sqlite3.connect(path,timeout=.25)) as db,db:db.execute('BEGIN IMMEDIATE');self.extra_tables(db)
    def _safety_apply(self,db,i):
        if i['kind']!='album_extra_revoke':return super()._safety_apply(db,i)
        self.extra_tables(db)
        row=db.execute('SELECT * FROM album_extra_grants WHERE id=?',(i['grant_id'],)).fetchone()
        if not row or row['issuer']!=i['account_id'] or row['revision']!=i['expected_grant_revision'] or row['state']!='ACTIVE':raise sqlite3.OperationalError('extra grant restrictive journal revision mismatch')
        db.execute("UPDATE album_extra_grants SET state='REVOKED',revision=revision+1 WHERE id=?",(i['grant_id'],))
        db.execute('INSERT INTO album_requests VALUES(?,?,?,?,?)',(i['account_id'],i['request_id'],i['body_sha256'],200,json.dumps(i['result'],ensure_ascii=False,sort_keys=True,separators=(',',':'))))
