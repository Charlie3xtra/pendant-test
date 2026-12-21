"""Actual loopback upload/read of two allowlisted synthetic PNG originals."""
from contextlib import closing
import hashlib,secrets,sqlite3
from urllib.parse import urlsplit,parse_qs
from album_service import response,digest,deny,valid_key,SCOPE
from extra_album_service import ExtraAlbumGateway
from album_service import AlbumHandler
from account_device_service import AccountServer
from identity_service import IdentityError
from safety_state import SafetyJournalError
from media_store import MediaStore
from media_fixtures import FIXTURES,MEDIA_SCOPE,asset,asset_key,decode,original

VERSION='pendant-synthetic-png-http/0.1'
EXTRA_MEDIA_SCOPE='NONPARTICIPANT_SINGLE_SYNTHETIC_PNG_ORIGINAL_AND_METADATA_READ'
UPLOAD='photo.upload.synthetic'
UPLOAD_FIELDS={'activity_id','fixture_id','media_type','content_sha256','data_base64'}

class MediaGateway(ExtraAlbumGateway):
    STORE=MediaStore
    OPERATIONS={**ExtraAlbumGateway.OPERATIONS,UPLOAD:UPLOAD_FIELDS}
    def __init__(self,*a,**kw):
        for ident in FIXTURES:original(ident)
        super().__init__(*a,**kw)
    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['activity_album']='ACTUAL_LOCAL_SYNTHETIC_PNG_BYTES_AND_METADATA';r['boundaries']['media']=VERSION;r['boundaries']['arbitrary_media']='NOT_ACCEPTED';r['boundaries']['system_user_qualification']='SERVER_PREPROVISIONED_SYNTHETIC_DEVICE_OWNER_REQUIRED';r['system_user_eligible']=self.store.is_system_user(p['account_id']);r['device_runtime_scope']='A_B_ONLY_C_OWNER_FACT_NOT_C_FIRMWARE';return r
    def validate_command(self,body):
        if body.get('op')!=UPLOAD:return super().validate_command(body)
        if set(body)!={'scope','protocol_version','request_id','op','fields'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']) or not isinstance(body['fields'],dict) or set(body['fields'])!=UPLOAD_FIELDS:raise IdentityError(400,'EXACT_SYNTHETIC_MEDIA_COMMAND_REQUIRED')
        f=body['fields']
        if any(not isinstance(v,str) for v in f.values()) or not valid_key(f['activity_id']) or any(len(v)>160 for k,v in f.items() if k!='data_base64'):raise IdentityError(400,'BOUNDED_MEDIA_FIELDS_REQUIRED')
        decode(f)
    def media_asset(self,photo):return asset(photo)
    def verify_original(self,spec,raw):return secrets.compare_digest(raw,original(spec['fixture_id']))
    def resource_hash(self,photo):
        a=self.media_asset(photo)
        if a:return digest(dict(activity_id=photo['activity_id'],photo_id=photo['id'],uploader=photo['uploader'],resource=a,read_scope=MEDIA_SCOPE))
        return ExtraAlbumGateway.resource_hash(photo)
    def descriptor(self,row):
        a=self.media_asset(row)
        if not a:return super().descriptor(row)
        return dict(photo_id=row['id'],activity_id=row['activity_id'],**a,acl_revision=row['acl_revision'],descriptor_sha256=digest(a),media_bytes_available=True,availability='CONTENT_ROUTE_RECHECKS_CURRENT_ACL_AND_INTEGRITY')
    def grant_active(self,db,g):
        photo=db.execute('SELECT * FROM album_photos WHERE id=? AND activity_id=?',(g['photo_id'],g['activity_id'])).fetchone()
        if not photo or not self.media_asset(photo):return super().grant_active(db,g)
        if g['scope']!=EXTRA_MEDIA_SCOPE or g['state']!='ACTIVE' or g['revision']<=self.extra_closed.get(g['id'],0) or photo['uploader']!=g['issuer'] or self.resource_hash(photo)!=g['resource_sha256']:return False
        try:issuer=self.member(db,g['activity_id'],g['issuer']);state,rev=self.require_nonparticipant(db,g['activity_id'],g['target'])
        except IdentityError:return False
        return issuer['revision']==g['issuer_member_revision'] and state==g['target_state'] and rev==g['target_member_revision']
    def authorized_photo(self,db,p,aid,pid):
        photo=self.photo(db,aid,pid);user=p['account_id']
        try:m=self.member(db,aid,user)
        except IdentityError:m=None
        if m is not None:
            if not self.visible(db,photo,m):deny()
            return photo,'CURRENT_MEMBER_PHOTO_ACL',None
        g=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(pid,user)).fetchone()
        if not g or not self.grant_active(db,g):deny()
        return photo,g['scope'],g
    def album_get(self,p,path,q):
        self.store.require_system_user(p['account_id'])
        if path=='/api/album/photo' and set(q)=={'activity_id','photo_id'}:
            with closing(self.connection()) as db:
                db.execute('BEGIN');photo,basis,g=self.authorized_photo(db,p,q['activity_id'],q['photo_id'])
                extra=dict(grant_id=g['id'],grant_revision=g['revision'],activity_membership_granted=False) if g is not None else {}
                return 200,response('EXPLICIT_EXTRA_SINGLE_PHOTO_READ' if g is not None else 'OK',photo=self.descriptor(photo),access_basis=basis,**extra)
        return super().album_get(p,path,q)
    def media_content(self,p,q):
        self.store.require_system_user(p['account_id'])
        if set(q)!={'activity_id','photo_id'} or any(not valid_key(v) for v in q.values()):raise IdentityError(400,'EXACT_MEDIA_QUERY_REQUIRED')
        if self.journal.failed:raise SafetyJournalError('media safety unavailable')
        try:
            with closing(self.connection()) as db:
                db.execute('BEGIN');photo,_,_=self.authorized_photo(db,p,q['activity_id'],q['photo_id']);spec=self.media_asset(photo)
                if not spec:raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
                row=db.execute('SELECT * FROM album_media_blobs WHERE photo_id=?',(photo['id'],)).fetchone()
                if not row or row['fixture_id']!=spec['fixture_id'] or row['media_type']!='image/png' or row['byte_count']!=spec['byte_count'] or row['content_sha256']!=spec['media_sha256']:raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
                # SQLite BLOB affinity does not prevent same-length TEXT values.
                # Invalid stored types are a missing/corrupt resource, not a bad query.
                raw=row['original_png']
                if type(raw) is not bytes:raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
                if len(raw)!=row['byte_count'] or hashlib.sha256(raw).hexdigest()!=row['content_sha256'] or not self.verify_original(spec,raw):raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
                return raw
        except IdentityError:raise IdentityError(404,'MEDIA_NOT_AVAILABLE') from None
    def apply_album(self,db,user,op,f,seq):
        if op==UPLOAD:
            self.activity(db,f['activity_id']);self.member(db,f['activity_id'],user);raw=decode(f);key=asset_key(f['fixture_id'],user)
            old=db.execute('SELECT * FROM album_photos WHERE activity_id=? AND asset_key=?',(f['activity_id'],key)).fetchone()
            if old:
                self.media_content(dict(account_id=user),dict(activity_id=f['activity_id'],photo_id=old['id']))
                return 200,dict(code='SYNTHETIC_PNG_ALREADY_UPLOADED',photo_id=old['id'],media_sha256=f['content_sha256'],byte_count=len(raw))
            pid='FIC-PHOTO-'+secrets.token_hex(10)
            db.execute('INSERT INTO album_photos VALUES(?,?,?,?,?,1)',(pid,f['activity_id'],key,user,seq))
            db.execute('INSERT INTO album_media_blobs VALUES(?,?,?,?,?,?)',(pid,f['fixture_id'],'image/png',f['content_sha256'],len(raw),raw))
            return 201,dict(code='SYNTHETIC_PNG_ORIGINAL_STORED',photo_id=pid,media_sha256=f['content_sha256'],byte_count=len(raw),read_scope=MEDIA_SCOPE,acl_revision=1)
        if op=='photo.extra.preview':
            photo=self.photo(db,f['activity_id'],f['photo_id'])
            if self.media_asset(photo):
                aid=f['activity_id'];a=self.activity(db,aid);issuer=self.member(db,aid,user)
                if photo['uploader']!=user or f['target']==user:deny()
                state,rev=self.require_nonparticipant(db,aid,f['target']);old=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(photo['id'],f['target'])).fetchone();previous=old['revision'] if old else 0
                bound=dict(purpose=EXTRA_MEDIA_SCOPE,activity_id=aid,photo_id=photo['id'],target=f['target'],issuer=user,resource_sha256=self.resource_hash(photo),resource=self.media_asset(photo),issuer_member_revision=issuer['revision'],target_state=state,target_member_revision=rev,album_membership_revision=a['membership_revision'],photo_acl_revision=photo['acl_revision'],expected_grant_revision=previous,activity_membership_granted=False)
                h=digest(bound);approval='FIC-EXTRA-PREVIEW-'+secrets.token_hex(10)
                db.execute('INSERT INTO album_extra_approvals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(approval,user,aid,photo['id'],f['target'],EXTRA_MEDIA_SCOPE,bound['resource_sha256'],issuer['revision'],state,rev,a['membership_revision'],photo['acl_revision'],previous,h,'PREVIEW'))
                return 201,dict(code='EXTRA_ACCESS_PREVIEW_ONLY',approval_id=approval,digest=h,range=bound,requires_explicit_confirmation=True,local_candidate_policy=True)
        if op=='photo.extra.confirm':
            row=db.execute('SELECT * FROM album_extra_approvals WHERE id=? AND issuer=?',(f['approval_id'],user)).fetchone()
            if row and row['scope']==EXTRA_MEDIA_SCOPE:
                if f['confirmed'] is not True or not secrets.compare_digest(row['digest'],f['expected_digest']):deny()
                aid=row['activity_id'];photo=self.photo(db,aid,row['photo_id']);issuer=self.member(db,aid,user);a=self.activity(db,aid);state,rev=self.require_nonparticipant(db,aid,row['target']);old=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(photo['id'],row['target'])).fetchone();previous=old['revision'] if old else 0
                if photo['uploader']!=user:deny()
                if row['state']!='PREVIEW' or self.resource_hash(photo)!=row['resource_sha256'] or issuer['revision']!=row['issuer_member_revision'] or state!=row['target_state'] or rev!=row['target_member_revision'] or a['membership_revision']!=row['album_revision'] or photo['acl_revision']!=row['photo_acl_revision'] or previous!=row['expected_grant_revision']:raise IdentityError(409,'EXTRA_SCOPE_CHANGED_NEW_PREVIEW_REQUIRED')
                ident=old['id'] if old else 'FIC-EXTRA-GRANT-'+secrets.token_hex(10);revision=previous+1
                db.execute('INSERT OR REPLACE INTO album_extra_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(ident,aid,photo['id'],row['target'],user,EXTRA_MEDIA_SCOPE,row['resource_sha256'],issuer['revision'],state,rev,revision,'ACTIVE'));db.execute("UPDATE album_extra_approvals SET state='CONFIRMED' WHERE id=?",(row['id'],))
                return 200,dict(code='EXTRA_SINGLE_PHOTO_ACCESS_CONFIRMED',grant_id=ident,photo_id=photo['id'],target=row['target'],grant_revision=revision,scope=EXTRA_MEDIA_SCOPE,activity_membership_granted=False)
        status,result=super().apply_album(db,user,op,f,seq)
        if op=='photo.expansion.preview':
            photo=self.photo(db,f['activity_id'],f['photo_id'])
            if self.media_asset(photo):
                result['range']['resource']=self.media_asset(photo);result['range']['read_scope']=MEDIA_SCOPE;result['digest']=digest(result['range']);db.execute('UPDATE album_approvals SET digest=? WHERE id=?',(result['digest'],result['approval_id']))
        return status,result

class MediaHandler(AlbumHandler):
    def reply(self,status,data,mime='application/json; charset=utf-8'):
        if mime!='image/png':return super().reply(status,data,mime)
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','private, no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if urlsplit(self.path).path!='/api/media/content':return super().do_GET()
        g=self.server.gateway
        try:
            with g.lock:
                p=self.principal()
                if any(self.headers.get(h) is not None for h in ('Range','If-None-Match','If-Modified-Since')):raise IdentityError(400,'MEDIA_CONDITIONAL_OR_RANGE_NOT_SUPPORTED')
                q=parse_qs(urlsplit(self.path).query,keep_blank_values=True,strict_parsing=True)
                if any(len(v)!=1 for v in q.values()):raise IdentityError(400,'SINGLE_QUERY_FIELDS_REQUIRED')
                data=g.media_content(p,{k:v[0] for k,v in q.items()});self.connection.settimeout(2)
                return self.reply(200,data,'image/png')
        except IdentityError as exc:return self.denied(exc)
        except sqlite3.OperationalError:return self.unavailable()
        except SafetyJournalError:return self.unavailable(journal=True)
        except (ValueError,KeyError,TypeError):return self.reply(400,dict(error='INVALID_SYNTHETIC_REQUEST'))
    def extension_post(self,g,p,path,body):
        if path=='/api/media/requests':
            if body.get('op')!=UPLOAD:raise IdentityError(400,'MEDIA_UPLOAD_OPERATION_REQUIRED')
            return g.album_command(p,body)
        if path=='/api/album/commands' and body.get('op')==UPLOAD:raise IdentityError(400,'MEDIA_UPLOAD_ENDPOINT_REQUIRED')
        return super().extension_post(g,p,path,body)
    def do_HEAD(self):return self.reply(405,b'')
    def do_PUT(self):return self.reply(405,dict(error='METHOD_NOT_SUPPORTED'))
    def do_DELETE(self):return self.reply(405,dict(error='METHOD_NOT_SUPPORTED'))

def server(db,port=0,provision=None,config=None,clock=None):
    g=MediaGateway(db,config,provision,clock);http=AccountServer(('127.0.0.1',port),MediaHandler);http.gateway=g;http.next_cleanup=0;return http
