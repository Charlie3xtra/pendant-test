"""A06 guard only; current unified album authority and transactions remain in use."""
from pathlib import Path
from contextlib import closing
import base64,hashlib,json,re,secrets,sqlite3
from vendor.a06_png_r3.png_guard import inspect_png,Limits,InvalidPNG
from video_sqlite_service import SQLitePairingGateway,SQLitePairingHandler,SQLitePairingServer
from album_service import digest,valid_key,SCOPE
from media_fixtures import MEDIA_SCOPE
from identity_service import IdentityError

ROOT=Path(__file__).resolve().parent
VERSION='pendant-opaque-png-subset-candidate-http/0.1'
UPLOAD='photo.upload.png-subset.synthetic'
FIELDS={'activity_id','media_type','content_sha256','data_base64','semantic_profile'}
SEMANTIC='OPAQUE_NO_ANCILLARY_V1'
GUARD_SHA='22adb36aba0e25b83a7cb380cedd9c9d947b80d7d65dcf49cfcd52ab272a3618'
TAG='FIC-PNG21:'
FIXTURE='FIC-PNG21-OPAQUE-SUBSET'
PROFILE=dict(scope=SCOPE,version=VERSION,status='CANDIDATE_INDEPENDENT_INTEGRATION_QA_PENDING',guard_sha256=GUARD_SHA,guard_revision='A06_R3',semantic_profile=SEMANTIC,max_bytes=32768,max_width=256,max_height=256,max_decoded_bytes=262144,max_chunks=32,production_defaults=False,full_png_decoder=False)

def png_error(code='PNG_SUBSET_NOT_SUPPORTED'):raise IdentityError(400,code)

def validate_profile(profile):
    if profile!=PROFILE:raise ValueError('EXACT_EXPLICIT_PNG_CANDIDATE_PROFILE_REQUIRED')
    if hashlib.sha256((ROOT/'vendor/a06_png_r3/png_guard.py').read_bytes()).hexdigest()!=GUARD_SHA:raise ValueError('A06_GUARD_HASH_MISMATCH')
    return Limits(**{k:profile[k] for k in ('max_bytes','max_width','max_height','max_decoded_bytes','max_chunks')})

def inspect_subset(raw,sha,limits):
    try:spec=inspect_png(raw,sha,limits)
    except InvalidPNG as e:raise IdentityError(400,'PNG_SUBSET_INVALID') from e
    # The r3 module has a scoped independent pass. The unified format policy
    # stays narrower: reject ALL ancillary chunks and alpha color types.
    if spec['color_type'] in (4,6):png_error('PNG_ALPHA_NOT_SUPPORTED')
    pos=8
    while pos<len(raw):
        size=int.from_bytes(raw[pos:pos+4],'big');kind=raw[pos+4:pos+8]
        if kind not in (b'IHDR',b'PLTE',b'IDAT',b'IEND'):png_error('PNG_ANCILLARY_SEMANTICS_NOT_SUPPORTED')
        pos+=size+12
    return spec

class PNGCandidateGateway(SQLitePairingGateway):
    def __init__(self,*args,png_profile=None,**kwargs):
        self.png_limits=validate_profile(png_profile);self.png_profile=png_profile
        dbpath=Path(args[0] if args else kwargs['db']);existing=dbpath.exists();fp=digest(png_profile)
        if existing:
            with closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
                names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'png_subset_profile' not in names:raise ValueError('R21_NEW_CORE_REQUIRED_NO_R20_MIGRATION')
                row=db.execute('SELECT fingerprint FROM png_subset_profile WHERE id=1').fetchone()
                if row!=(fp,):raise ValueError('R21_PNG_PROFILE_CHANGED')
        super().__init__(*args,**kwargs)
        try:
            if not existing:
                with closing(self.connection()) as db,db:
                    db.execute('CREATE TABLE png_subset_profile(id INTEGER PRIMARY KEY CHECK(id=1),fingerprint TEXT NOT NULL)')
                    db.execute('INSERT INTO png_subset_profile VALUES(1,?)',(fp,))
        except BaseException:self.video.repo.close();raise

    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['png_subset']=dict(version=VERSION,profile=SEMANTIC,guard_revision='A06_R3',guard_sha256=GUARD_SHA,guard_only=True,current_unified_qualification_membership_photo_ACL=True,full_png_decoder=False,production_accepted=False,alpha_supported=False,date_or_ancillary_supported=False);return r

    def validate_command(self,body):
        if body.get('op')!=UPLOAD:return super().validate_command(body)
        if set(body)!={'scope','protocol_version','request_id','op','fields'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']) or not isinstance(body['fields'],dict) or set(body['fields'])!=FIELDS:png_error('EXACT_PNG_SUBSET_COMMAND_REQUIRED')
        f=body['fields']
        if any(type(v) is not str for v in f.values()) or not valid_key(f['activity_id']) or f['media_type']!='image/png' or f['semantic_profile']!=SEMANTIC or not re.fullmatch('[a-f0-9]{64}',f['content_sha256']):png_error('EXACT_PNG_SUBSET_FIELDS_REQUIRED')
        if len(f['data_base64'])>4*((self.png_limits.max_bytes+2)//3):raise IdentityError(413,'PNG_SUBSET_BYTES_LIMIT')
        # Decode/guard runs AFTER current qualification and member checks inside
        # the existing BEGIN IMMEDIATE photo+blob+original-receipt transaction.

    def decode_png(self,f):
        try:
            raw=base64.b64decode(f['data_base64'],validate=True)
            if base64.b64encode(raw).decode('ascii')!=f['data_base64']:raise ValueError('noncanonical')
        except (ValueError,UnicodeEncodeError):png_error('CANONICAL_BASE64_REQUIRED')
        return raw,inspect_subset(raw,f['content_sha256'],self.png_limits)

    def media_asset(self,photo):
        key=photo['asset_key']
        if not key.startswith(TAG):return super().media_asset(photo)
        try:
            values=json.loads(key[len(TAG):]);sha,size,width,height,bits,color,user=values
            if len(values)!=7 or type(sha) is not str or not re.fullmatch('[a-f0-9]{64}',sha) or user!=photo['uploader'] or not valid_key(user) or any(type(v) is not int for v in (size,width,height,bits,color)) or not 1<=size<=self.png_limits.max_bytes or not 1<=width<=self.png_limits.max_width or not 1<=height<=self.png_limits.max_height or color not in (0,2,3):raise ValueError('spec')
        except (ValueError,TypeError):raise IdentityError(404,'MEDIA_NOT_AVAILABLE') from None
        return dict(fixture_id=FIXTURE,asset_key=key,uploader=user,kind=MEDIA_SCOPE,media_type='image/png',media_sha256=sha,byte_count=size,width=width,height=height,bit_depth=bits,color_type=color,semantic_profile=SEMANTIC,validation_scope='BOUNDED_OPAQUE_NO_ANCILLARY_SUBSET',full_png_decoder=False)

    def verify_original(self,spec,raw):
        if spec['fixture_id']!=FIXTURE:return super().verify_original(spec,raw)
        try:
            actual=inspect_subset(raw,spec['media_sha256'],self.png_limits)
            return all(actual[k]==spec[k] for k in ('width','height','bit_depth','color_type','byte_count'))
        except IdentityError:return False

    def apply_album(self,db,user,op,f,seq):
        if op!=UPLOAD:return super().apply_album(db,user,op,f,seq)
        self.store.require_system_user(user,db);self.activity(db,f['activity_id']);self.member(db,f['activity_id'],user)
        raw,spec=self.decode_png(f)
        key=TAG+json.dumps([spec['content_sha256'],len(raw),spec['width'],spec['height'],spec['bit_depth'],spec['color_type'],user],separators=(',',':'))
        old=db.execute('SELECT * FROM album_photos WHERE activity_id=? AND asset_key=?',(f['activity_id'],key)).fetchone()
        if old:
            row=db.execute('SELECT * FROM album_media_blobs WHERE photo_id=?',(old['id'],)).fetchone()
            if not row or row['fixture_id']!=FIXTURE or row['media_type']!='image/png' or row['content_sha256']!=spec['content_sha256'] or row['byte_count']!=len(raw) or type(row['original_png']) is not bytes or not secrets.compare_digest(row['original_png'],raw):raise IdentityError(404,'MEDIA_NOT_AVAILABLE')
            return 200,dict(code='PNG_SUBSET_ALREADY_UPLOADED',photo_id=old['id'],media_sha256=spec['content_sha256'],byte_count=len(raw),validation_scope=SEMANTIC)
        pid='FIC-PHOTO-'+secrets.token_hex(10)
        db.execute('INSERT INTO album_photos VALUES(?,?,?,?,?,1)',(pid,f['activity_id'],key,user,seq))
        db.execute('INSERT INTO album_media_blobs VALUES(?,?,?,?,?,?)',(pid,FIXTURE,'image/png',spec['content_sha256'],len(raw),raw))
        return 201,dict(code='PNG_SUBSET_ORIGINAL_STORED',photo_id=pid,media_sha256=spec['content_sha256'],byte_count=len(raw),read_scope=MEDIA_SCOPE,acl_revision=1,validation_scope=SEMANTIC,full_png_decoder=False)

class PNGCandidateHandler(SQLitePairingHandler):
    def extension_post(self,g,p,path,body):
        if path=='/api/png-subset/requests':
            if body.get('op')!=UPLOAD:png_error('PNG_SUBSET_UPLOAD_ENDPOINT_REQUIRED')
            try:
                status,result=g.album_command(p,body)
                return status,dict(result,png_subset_interface_version=VERSION,semantic_profile=SEMANTIC,full_png_decoder=False,alpha_and_ancillary_supported=False)
            except IdentityError as e:return e.status,dict(scope=SCOPE,protocol_version=VERSION,code='COMMAND_REJECTED_NO_NEW_WRITE',error=e.code,request_id=body.get('request_id'),terminal_no_write=e.code!='ORIGINAL_REQUEST_BODY_CONFLICT')
        if path in ('/api/album/commands','/api/media/requests') and body.get('op')==UPLOAD:png_error('PNG_SUBSET_UPLOAD_ENDPOINT_REQUIRED')
        return super().extension_post(g,p,path,body)

def server(db,port=0,**kwargs):
    gateway=PNGCandidateGateway(db,**kwargs)
    try:
        http=SQLitePairingServer(('127.0.0.1',port),PNGCandidateHandler);http.gateway=gateway;http.next_cleanup=0;return http
    except BaseException:gateway.video.repo.close();raise
