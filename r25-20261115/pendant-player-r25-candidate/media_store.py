"""Per-photo PNG BLOBs commit in the existing photo/request transaction."""
from pathlib import Path
from contextlib import closing
import sqlite3
from extra_album_store import ExtraAlbumStore

class MediaStore(ExtraAlbumStore):
    def __init__(self,path):
        existing_profile=False
        if Path(path).exists():
            with closing(sqlite3.connect(path,timeout=.25)) as db:
                names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'identity_accounts' in names and 'system_eligibility_profile' not in names:raise ValueError('R16_REQUIRES_NEW_QUALIFIED_FIC_DB_NO_OLD_DB_MIGRATION')
                if 'identity_accounts' in names and 'album_media_blobs' not in names:raise ValueError('R15_REQUIRES_NEW_OWN_FIC_MEDIA_DB_NO_OLD_DB_MIGRATION')
                if {'system_eligibility_profile','album_media_blobs'}<=names:
                    row=db.execute('SELECT version FROM system_eligibility_profile WHERE id=1').fetchone()
                    if not row or row[0]!='qualified-device-users-r16/0.1':raise ValueError('UNSUPPORTED_QUALIFICATION_PROFILE')
                    existing_profile=True
        super().__init__(path)
        # Existing complete DBs must open under another connection's write lock.
        # Do not issue CREATE/INSERT or mutate even an unchanged profile at restart.
        if existing_profile:return
        with closing(sqlite3.connect(path,timeout=.25)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS album_media_blobs(photo_id TEXT PRIMARY KEY,fixture_id TEXT NOT NULL,media_type TEXT NOT NULL,content_sha256 TEXT NOT NULL,byte_count INTEGER NOT NULL CHECK(byte_count BETWEEN 1 AND 32768),original_png BLOB NOT NULL CHECK(length(original_png)=byte_count))')
            db.execute('CREATE TABLE IF NOT EXISTS system_eligibility_profile(id INTEGER PRIMARY KEY CHECK(id=1),version TEXT NOT NULL)')
            db.execute("INSERT OR IGNORE INTO system_eligibility_profile VALUES(1,'qualified-device-users-r16/0.1')")
            if db.execute('SELECT version FROM system_eligibility_profile WHERE id=1').fetchone()[0]!='qualified-device-users-r16/0.1':raise ValueError('UNSUPPORTED_QUALIFICATION_PROFILE')
