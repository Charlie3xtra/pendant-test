"""R26 derived reads share r25 current original authorization, never cache authority."""
from contextlib import closing
import hashlib,sqlite3
from urllib.parse import urlsplit,parse_qs
from album_service import valid_key,digest
from identity_service import IdentityError
from safety_state import SafetyJournalError
from video_sqlite_repository import safe_path
from record_player_service import PlaybackGateway,PlaybackHandler,PlaybackServer
from thumbnail_model import ThumbnailCache,validate_profile

VERSION='pendant-thumbnail-r26/0.1'
CONTENT='/api/media/thumbnail'
DESCRIPTOR='/api/media/thumbnail-descriptor'

class ThumbnailGateway(PlaybackGateway):
    def __init__(self,*args,thumbnail_profile=None,**kwargs):
        validate_profile(thumbnail_profile)
        core=safe_path(args[0] if args else kwargs['db']);existing=core.exists();fp=digest(thumbnail_profile)
        if existing:
            with closing(sqlite3.connect(core.as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
                try:row=db.execute('SELECT profile_sha256 FROM thumbnail_r26_binding WHERE id=1').fetchone()
                except sqlite3.Error:raise ValueError('R26_NEW_CORE_REQUIRED_NO_R25_ADOPTION') from None
            if row!=(fp,):raise ValueError('R26_THUMBNAIL_PROFILE_CHANGED')
        super().__init__(*args,**kwargs)
        try:
            if not existing:
                with closing(self.connection()) as db,db:
                    db.execute('CREATE TABLE thumbnail_r26_binding(id INTEGER PRIMARY KEY CHECK(id=1),profile_sha256 TEXT NOT NULL)')
                    db.execute('INSERT INTO thumbnail_r26_binding VALUES(1,?)',(fp,))
            self.thumbnails=ThumbnailCache(thumbnail_profile,self.png_limits)
        except BaseException:self.player.close();self.records.close();self.video.repo.close();raise
    def thumbnail(self,p,q):
        self.store.require_system_user(p['account_id'])
        if set(q)!={'activity_id','photo_id'} or any(not valid_key(v) for v in q.values()):raise IdentityError(400,'EXACT_THUMBNAIL_QUERY_REQUIRED')
        if self.journal.failed:raise SafetyJournalError('thumbnail safety unavailable')
        try:
            with closing(self.connection()) as db:
                db.execute('BEGIN')
                # Same transaction sees current qualification and the exact original's ACL.
                self.store.require_system_user(p['account_id'],db)
                photo,basis,_=self.authorized_photo(db,p,q['activity_id'],q['photo_id'])
                spec=self.media_asset(photo)
                if not spec:raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
                row=db.execute('SELECT * FROM album_media_blobs WHERE photo_id=?',(photo['id'],)).fetchone()
                if not row or row['fixture_id']!=spec['fixture_id'] or row['media_type']!='image/png' or row['byte_count']!=spec['byte_count'] or row['content_sha256']!=spec['media_sha256']:raise ValueError('SOURCE_BINDING')
                raw=row['original_png']
                if type(raw) is not bytes or len(raw)!=row['byte_count'] or hashlib.sha256(raw).hexdigest()!=spec['media_sha256'] or not self.verify_original(spec,raw):raise ValueError('SOURCE_INTEGRITY')
                # Cache lookup deliberately follows all gates and original integrity checks.
                entry=self.thumbnails.resolve(photo['id'],raw,spec['media_sha256'],spec['width'],spec['height'])
                descriptor=dict(scope='SYNTHETIC_ONLY',interface_version=VERSION,
                    photo_id=photo['id'],activity_id=photo['activity_id'],uploader=photo['uploader'],
                    acl_revision=photo['acl_revision'],access_basis=basis,
                    source_sha256=spec['media_sha256'],media_type='image/png',
                    thumbnail_sha256=entry['sha256'],byte_count=len(entry['png']),
                    width=entry['width'],height=entry['height'],algorithm=entry['algorithm'],
                    content_path=CONTENT,authorization='CURRENT_ORIGINAL_ACL_RECHECK_EVERY_REQUEST',
                    production_defaults=False)
                return entry['png'],descriptor
        except IdentityError as e:
            if e.status==403 and e.code=='SYSTEM_DEVICE_QUALIFICATION_REQUIRED':raise
            raise IdentityError(404,'MEDIA_NOT_AVAILABLE') from None
        except (ValueError,KeyError,TypeError):raise IdentityError(404,'MEDIA_NOT_AVAILABLE') from None
    def identity_me(self,p):
        result=super().identity_me(p)
        result['boundaries']['thumbnail']=dict(interface_version=VERSION,
            current_original_ACL=True,private_memory_cache_only=True,
            synthetic_opaque_PNG_only=True,EXIF_processing=False,production_accepted=False)
        return result

class ThumbnailHandler(PlaybackHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path not in (CONTENT,DESCRIPTOR):return super().do_GET()
        g=self.server.gateway
        try:
            with g.lock:
                p=self.principal()
                if any(self.headers.get(h) is not None for h in ('Range','If-None-Match','If-Modified-Since','If-Range')):raise IdentityError(400,'THUMBNAIL_CONDITIONAL_OR_RANGE_NOT_SUPPORTED')
                q=parse_qs(urlsplit(self.path).query,keep_blank_values=True,strict_parsing=True)
                if any(len(v)!=1 for v in q.values()):raise IdentityError(400,'SINGLE_QUERY_FIELDS_REQUIRED')
                raw,descriptor=g.thumbnail(p,{k:v[0] for k,v in q.items()})
                self.connection.settimeout(2)
                return self.reply(200,raw,'image/png') if path==CONTENT else self.reply(200,descriptor)
        except IdentityError as exc:return self.denied(exc)
        except sqlite3.OperationalError:return self.unavailable()
        except SafetyJournalError:return self.unavailable(journal=True)
        except (ValueError,KeyError,TypeError):return self.reply(400,dict(error='INVALID_SYNTHETIC_REQUEST'))

class ThumbnailServer(PlaybackServer):
    def server_close(self):
        try:super().server_close()
        finally:self.gateway.thumbnails.close()

def server(db,port=0,**kwargs):
    gateway=ThumbnailGateway(db,**kwargs)
    try:
        http=ThumbnailServer(('127.0.0.1',port),ThumbnailHandler)
        http.gateway=gateway;http.next_cleanup=0;return http
    except BaseException:
        gateway.thumbnails.close();gateway.player.close();gateway.records.close();gateway.video.repo.close();raise
