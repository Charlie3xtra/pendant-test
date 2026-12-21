"""Session-authenticated, durable synthetic activity and album metadata HTTP service."""
from contextlib import closing
from pathlib import Path
import copy,hashlib,json,re,secrets,sqlite3
from urllib.parse import urlsplit
from account_device_service import AccountGateway,AccountHandler,AccountServer
from album_store import AlbumStore,AlbumJournal
from identity_service import IdentityError

ROOT=Path(__file__).resolve().parent
SCOPE='SYNTHETIC_ONLY';VERSION='pendant-album-http/0.1'
KEY=re.compile(r'FIC-[A-Za-z0-9-]{1,80}')
ASSETS={k:dict(asset_key=k,uploader=u,title=t,kind='SYNTHETIC_METADATA_ONLY') for k,u,t in [('FIC-META-A01','FIC-U-A','虚构甲照片一'),('FIC-META-A02','FIC-U-A','虚构甲照片二'),('FIC-META-B01','FIC-U-B','虚构乙照片一')]}
OPS={
    'activity.create':{'title','coarse_hint'},'activity.invite':{'activity_id','target','expected_membership_revision'},
    'activity.respond':{'activity_id','accept','expected_member_revision'},'activity.exit':{'activity_id','expected_member_revision'},
    'photo.share':{'activity_id','asset_key'},'photo.expansion.preview':{'activity_id','photo_id','target'},
    'photo.expansion.confirm':{'approval_id','expected_digest','confirmed'},
    'photo.expansion.revoke':{'activity_id','photo_id','target','expected_acl_revision'}}
def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def response(code,**kw):return dict(scope=SCOPE,protocol_version=VERSION,code=code,**kw)
def deny():raise IdentityError(403,'ALBUM_NOT_AUTHORIZED_OR_NOT_FOUND')
def valid_key(value):return isinstance(value,str) and bool(KEY.fullmatch(value))

class AlbumGateway(AccountGateway):
    STORE=AlbumStore;JOURNAL=AlbumJournal
    OPERATIONS=OPS
    RESTRICTIVE_OPS={'activity.exit','photo.expansion.revoke'}
    def __init__(self,*a,**kw):
        self.album_closed={};self.album_revoked={};super().__init__(*a,**kw)
        for entry in self.journal.entries:self.remember_album_restriction(entry['intent'])
    def remember_album_restriction(self,i):
        if i['kind']=='album_member_exit':self.album_closed[(i['activity_id'],i['account_id'])]=i['expected_member_revision']+1
        if i['kind']=='album_expansion_revoke':self.album_revoked[(i['photo_id'],i['target'])]=i['expected_acl_revision']+1
    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['activity_album']='ACTUAL_LOCAL_HTTP_SQLITE_SYNTHETIC_METADATA_ONLY';r['boundaries']['album_membership']='INDEPENDENT_FROM_DEVICE_CONTROL';return r
    def connection(self):
        db=sqlite3.connect(self.store.path,timeout=.25);db.row_factory=sqlite3.Row;return db
    def member(self,db,aid,account,joined=True):
        if not self.store.is_system_user(account,db):deny()
        m=db.execute('SELECT * FROM album_members WHERE activity_id=? AND account_id=?',(aid,account)).fetchone()
        if not m or m['revision']<=self.album_closed.get((aid,account),0) or (joined and m['state']!='JOINED'):deny()
        return m
    def activity(self,db,aid):
        a=db.execute('SELECT * FROM album_activities WHERE id=?',(aid,)).fetchone()
        if not a:deny()
        return a
    def photo(self,db,aid,pid):
        row=db.execute('SELECT * FROM album_photos WHERE id=? AND activity_id=?',(pid,aid)).fetchone()
        if not row:deny()
        return row
    def visible(self,db,row,m):
        if row['uploader']==m['account_id'] or row['shared_seq']>=m['joined_seq']:return True
        grant=db.execute('SELECT * FROM album_expansion_grants WHERE photo_id=? AND account_id=?',(row['id'],m['account_id'])).fetchone()
        return bool(grant and grant['member_revision']==m['revision'] and grant['grant_acl_revision']>self.album_revoked.get((row['id'],m['account_id']),0))
    def descriptor(self,row):
        return dict(photo_id=row['id'],activity_id=row['activity_id'],**ASSETS[row['asset_key']],acl_revision=row['acl_revision'],descriptor_sha256=digest(ASSETS[row['asset_key']]),media_bytes_available=False)
    def album_get(self,p,path,q):
        user=p['account_id']
        self.store.require_system_user(user)
        if path=='/api/album/assets' and not q:return 200,response('OK',assets=[copy.deepcopy(a) for a in ASSETS.values() if a['uploader']==user])
        with closing(self.connection()) as db:
            db.execute('BEGIN')
            if path=='/api/album/request' and set(q)=={'request_id'} and valid_key(q['request_id']):
                row=db.execute('SELECT * FROM album_requests WHERE account_id=? AND request_id=?',(user,q['request_id'])).fetchone()
                pending=next((x['intent'] for x in self.journal.entries if x['intent'].get('request_id')==q['request_id'] and x['intent'].get('account_id')==user),None)
                if not row:return 200,response('RESTRICTIVE_INTENT_PENDING_SQL' if pending else 'NOT_RECORDED_AT_QUERY',request_id=q['request_id'],retry_automatically=False,resend=False,may_still_arrive=True,positive_work_queued=False)
                return 200,response('ORIGINAL_REQUEST_RECORDED',request_id=row['request_id'],body_sha256=row['body_sha256'],http_status=row['http_status'],result=json.loads(row['result']),historical_receipt_only=True,current_access_granted=False,retry_automatically=False)
            if path=='/api/album/activities' and not q:
                joined=[];pending=[]
                for row in db.execute('SELECT m.*,a.title,a.coarse_hint FROM album_members m JOIN album_activities a ON a.id=m.activity_id WHERE m.account_id=? ORDER BY a.rowid',(user,)):
                    if row['revision']<=self.album_closed.get((row['activity_id'],user),0):continue
                    if row['state']=='JOINED':joined.append(dict(activity_id=row['activity_id'],title=row['title'],relation='JOINED',member_revision=row['revision']))
                    if row['state']=='PENDING':pending.append(dict(activity_id=row['activity_id'],inviter=row['inviter'],coarse_hint=row['coarse_hint'],relation='PENDING',member_revision=row['revision']))
                return 200,response('OK',joined=joined,pending=pending,candidates=[],automatic_participation=False)
            if path=='/api/album/activity' and set(q)=={'activity_id'}:
                m=self.member(db,q['activity_id'],user,joined=False);a=self.activity(db,q['activity_id'])
                if m['state']=='PENDING':return 200,response('PENDING_MINIMAL_SUMMARY',activity_id=a['id'],inviter=m['inviter'],coarse_hint=a['coarse_hint'],member_revision=m['revision'])
                if m['state']!='JOINED':deny()
                members=[dict(account_id=r['account_id'],state=r['state'],member_revision=r['revision']) for r in db.execute('SELECT * FROM album_members WHERE activity_id=?',(a['id'],)) if r['revision']>self.album_closed.get((a['id'],r['account_id']),0) and r['state'] in ('JOINED','PENDING')]
                return 200,response('OK',activity_id=a['id'],title=a['title'],coarse_hint=a['coarse_hint'],membership_revision=a['membership_revision'],member_revision=m['revision'],members=members,exit_photo_disposition='UNDECIDED_NOT_IMPLEMENTED')
            if path in ('/api/album/photos','/api/album/photo') and set(q)==({'activity_id'} if path.endswith('photos') else {'activity_id','photo_id'}):
                m=self.member(db,q['activity_id'],user);rows=db.execute('SELECT * FROM album_photos WHERE activity_id=? ORDER BY shared_seq',(q['activity_id'],)).fetchall()
                allowed=[r for r in rows if self.visible(db,r,m)]
                if path.endswith('photos'):return 200,response('OK',activity_id=q['activity_id'],photos=[self.descriptor(r) for r in allowed])
                row=next((r for r in allowed if r['id']==q['photo_id']),None)
                if row is None:deny()
                return 200,response('OK',photo=self.descriptor(row))
        raise IdentityError(404,'NOT_FOUND')
    def validate_command(self,body):
        if set(body)!={'scope','protocol_version','request_id','op','fields'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']) or body['op'] not in self.OPERATIONS or not isinstance(body['fields'],dict) or set(body['fields'])!=self.OPERATIONS[body['op']]:raise IdentityError(400,'EXACT_VERSIONED_ALBUM_COMMAND_REQUIRED')
        f=body['fields'];op=body['op']
        for k,v in f.items():
            if k.startswith('expected_') and k!='expected_digest':
                if type(v) is not int or v<1:raise IdentityError(400,'INTEGER_REVISION_REQUIRED')
            elif k in ('accept','confirmed'):
                if type(v) is not bool:raise IdentityError(400,'EXPLICIT_BOOLEAN_REQUIRED')
            elif not isinstance(v,str) or len(v)>160 or any(ord(c)<32 for c in v):raise IdentityError(400,'BOUNDED_TEXT_FIELDS_REQUIRED')
        if op=='activity.create' and (not f['title'].strip() or len(f['title'])>80 or not f['coarse_hint'].strip() or len(f['coarse_hint'])>80):raise IdentityError(400,'BOUNDED_ACTIVITY_TEXT_REQUIRED')
    def prior(self,db,user,rid,body_hash):
        row=db.execute('SELECT * FROM album_requests WHERE account_id=? AND request_id=?',(user,rid)).fetchone()
        if not row:return None
        if row['body_sha256']!=body_hash:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
        return row['http_status'],response('ORIGINAL_REQUEST_REPLAY',request_id=rid,result=json.loads(row['result']),historical_receipt_only=True,current_access_granted=False,retry_automatically=False)
    def album_command(self,p,body):
        self.validate_command(body);user=p['account_id'];rid=body['request_id'];h=digest(body);op=body['op'];f=body['fields']
        self.store.require_system_user(user)
        # Read a prior receipt without needing the write lock; a different body never replaces it.
        with closing(self.connection()) as db:
            old=self.prior(db,user,rid,h)
            if old:return old
        pending=next((e['intent'] for e in self.journal.entries if e['intent'].get('account_id')==user and e['intent'].get('request_id')==rid),None)
        if pending:
            if pending['body_sha256']!=h:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
            self.sql()
            with closing(self.connection()) as db:return self.prior(db,user,rid,h)
        if op in self.RESTRICTIVE_OPS:
            if self.safety_status()['pending_reconciliation']:self.sql()
            return self.restrict_album(p,body,h)
        self.sql() # Reconcile only durable restrictions; never a deferred album create/join/share.
        with closing(self.connection()) as db,db:
            db.execute('BEGIN IMMEDIATE');old=self.prior(db,user,rid,h)
            if old:return old
            db.execute('UPDATE album_clock SET seq=seq+1 WHERE id=1');seq=db.execute('SELECT seq FROM album_clock').fetchone()[0]
            db.execute('SAVEPOINT album_business')
            try:status,result=self.apply_album(db,user,op,f,seq)
            except IdentityError as exc:
                db.execute('ROLLBACK TO album_business');status=exc.status;result=dict(code=exc.code)
            db.execute('RELEASE album_business')
            db.execute('INSERT INTO album_requests VALUES(?,?,?,?,?)',(user,rid,h,status,json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'))))
        return status,response('REQUEST_RECORDED',request_id=rid,body_sha256=h,result=result,retry_automatically=False)
    def apply_album(self,db,user,op,f,seq):
        if op=='activity.create':
            aid='FIC-ALBUM-'+secrets.token_hex(10)
            db.execute('INSERT INTO album_activities VALUES(?,?,?,?,1)',(aid,f['title'].strip(),user,f['coarse_hint'].strip()))
            db.execute("INSERT INTO album_members VALUES(?,?,'JOINED',1,?,?)",(aid,user,seq,user));return 201,dict(code='ACTIVITY_CREATED',activity_id=aid)
        if op=='photo.expansion.confirm':
            row=db.execute('SELECT * FROM album_approvals WHERE id=? AND account_id=?',(f['approval_id'],user)).fetchone()
            if not row or f['confirmed'] is not True or not secrets.compare_digest(row['digest'],f['expected_digest']):deny()
            m=self.member(db,row['activity_id'],user);target=self.member(db,row['activity_id'],row['target']);a=self.activity(db,row['activity_id']);photo=self.photo(db,a['id'],row['photo_id'])
            if photo['uploader']!=user:deny()
            if row['state']!='PREVIEW' or row['member_revision']!=target['revision'] or row['album_revision']!=a['membership_revision'] or row['acl_revision']!=photo['acl_revision']:raise IdentityError(409,'EXPANSION_SCOPE_CHANGED_RECONFIRM_REQUIRED')
            revision=photo['acl_revision']+1;db.execute('UPDATE album_photos SET acl_revision=? WHERE id=?',(revision,photo['id']))
            db.execute('INSERT OR REPLACE INTO album_expansion_grants VALUES(?,?,?,?)',(photo['id'],target['account_id'],target['revision'],revision));db.execute("UPDATE album_approvals SET state='CONFIRMED' WHERE id=?",(row['id'],))
            return 200,dict(code='UPLOADER_EXPANSION_CONFIRMED',photo_id=photo['id'],target=target['account_id'],acl_revision=revision)
        aid=f['activity_id'];a=self.activity(db,aid)
        if op=='activity.respond':
            m=self.member(db,aid,user,joined=False)
            if m['state']!='PENDING':raise IdentityError(409,'PENDING_INVITE_REQUIRED')
            if m['revision']!=f['expected_member_revision']:raise IdentityError(409,'MEMBERSHIP_REVISION_CHANGED')
            state='JOINED' if f['accept'] else 'DECLINED';db.execute('UPDATE album_members SET state=?,revision=revision+1,joined_seq=? WHERE activity_id=? AND account_id=?',(state,seq if f['accept'] else None,aid,user));db.execute('UPDATE album_activities SET membership_revision=membership_revision+1 WHERE id=?',(aid,));return 200,dict(code='ACTIVITY_'+state,activity_id=aid,member_revision=m['revision']+1)
        self.member(db,aid,user)
        if op=='activity.invite':
            if a['membership_revision']!=f['expected_membership_revision']:raise IdentityError(409,'MEMBERSHIP_REVISION_CHANGED')
            if f['target']==user or not self.store.is_system_user(f['target'],db):deny()
            previous=db.execute('SELECT * FROM album_members WHERE activity_id=? AND account_id=?',(aid,f['target'])).fetchone()
            if previous and previous['state'] in ('JOINED','PENDING'):raise IdentityError(409,'MEMBER_ALREADY_ACTIVE_OR_PENDING')
            revision=(previous['revision']+1) if previous else 1
            db.execute("INSERT OR REPLACE INTO album_members VALUES(?,?,'PENDING',?,NULL,?)",(aid,f['target'],revision,user));db.execute('DELETE FROM album_expansion_grants WHERE account_id=? AND photo_id IN (SELECT id FROM album_photos WHERE activity_id=?)',(f['target'],aid));db.execute('UPDATE album_activities SET membership_revision=membership_revision+1 WHERE id=?',(aid,));return 200,dict(code='INVITED_PENDING_NO_ALBUM_ACL',activity_id=aid,target=f['target'],member_revision=revision)
        if op=='photo.share':
            asset=ASSETS.get(f['asset_key'])
            if not asset or asset['uploader']!=user:deny()
            existing=db.execute('SELECT * FROM album_photos WHERE activity_id=? AND asset_key=?',(aid,f['asset_key'])).fetchone()
            if existing:return 200,dict(code='PHOTO_ALREADY_SHARED',photo_id=existing['id'],acl_revision=existing['acl_revision'])
            pid='FIC-PHOTO-'+secrets.token_hex(10);db.execute('INSERT INTO album_photos VALUES(?,?,?,?,?,1)',(pid,aid,f['asset_key'],user,seq));return 201,dict(code='SYNTHETIC_METADATA_SHARED',photo_id=pid,acl_revision=1)
        if op=='photo.expansion.preview':
            photo=self.photo(db,aid,f['photo_id']);target=self.member(db,aid,f['target'])
            if photo['uploader']!=user or target['account_id']==user or photo['shared_seq']>=target['joined_seq']:deny()
            bound=dict(activity_id=aid,photo_id=photo['id'],target=target['account_id'],member_revision=target['revision'],membership_revision=a['membership_revision'],acl_revision=photo['acl_revision'],uploader=user)
            d=digest(bound);approval='FIC-APPROVAL-'+secrets.token_hex(10)
            db.execute('INSERT INTO album_approvals VALUES(?,?,?,?,?,?,?,?,?,?)',(approval,user,aid,photo['id'],target['account_id'],target['revision'],a['membership_revision'],photo['acl_revision'],d,'PREVIEW'))
            return 201,dict(code='UPLOADER_EXPANSION_PREVIEW_ONLY',approval_id=approval,digest=d,range=bound,requires_original_uploader_confirmation=True)
        raise IdentityError(400,'UNKNOWN_ALBUM_OPERATION')
    def restrict_album(self,p,body,h):
        user=p['account_id'];f=body['fields'];op=body['op'];aid=f['activity_id']
        with closing(self.connection()) as db:
            self.member(db,aid,user,joined=(op!='activity.exit'));self.activity(db,aid)
            if op=='activity.exit':
                m=self.member(db,aid,user,joined=False)
                if m['state'] not in ('JOINED','PENDING') or m['revision']!=f['expected_member_revision']:raise IdentityError(409,'MEMBERSHIP_REVISION_CHANGED')
                i=dict(kind='album_member_exit',activity_id=aid,account_id=user,expected_member_revision=m['revision']);result=dict(code='ACTIVITY_ACCESS_CLOSED',activity_id=aid,member_revision=m['revision']+1,photo_disposition='UNDECIDED_NOT_EXECUTED')
            else:
                photo=self.photo(db,aid,f['photo_id'])
                if photo['uploader']!=user:deny()
                if photo['acl_revision']!=f['expected_acl_revision']:raise IdentityError(409,'PHOTO_ACL_REVISION_CHANGED')
                target=self.member(db,aid,f['target'])
                if not db.execute('SELECT 1 FROM album_expansion_grants WHERE photo_id=? AND account_id=?',(photo['id'],target['account_id'])).fetchone():raise IdentityError(409,'NO_EXPANSION_GRANT_TO_REVOKE')
                i=dict(kind='album_expansion_revoke',activity_id=aid,account_id=user,photo_id=photo['id'],target=target['account_id'],expected_acl_revision=photo['acl_revision']);result=dict(code='OLD_PHOTO_EXPANSION_CLOSED',photo_id=photo['id'],target=target['account_id'],acl_revision=photo['acl_revision']+1)
        i.update(request_id=body['request_id'],body_sha256=h,result=result)
        self.remember_album_restriction(i);self.journal.append(i);self.sql()
        return 200,response('RESTRICTIVE_REQUEST_RECORDED',request_id=body['request_id'],result=result,retry_automatically=False)

class AlbumHandler(AccountHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ('/album','/album-client.js'):
            name,mime=('album.html','text/html; charset=utf-8') if path=='/album' else ('album-client.js','application/javascript; charset=utf-8')
            return self.reply(200,(ROOT/name).read_bytes(),mime)
        return super().do_GET()
    def extension_get(self,g,p,path,q):
        if path.startswith('/api/album/'):return g.album_get(p,path,q)
    def extension_post(self,g,p,path,body):
        if path=='/api/album/commands':
            try:return g.album_command(p,body)
            except IdentityError as exc:
                return exc.status,response('COMMAND_REJECTED_NO_NEW_WRITE',error=exc.code,request_id=body.get('request_id'),terminal_no_write=exc.code!='ORIGINAL_REQUEST_BODY_CONFLICT')

def server(db,port=0,provision=None,config=None,clock=None):
    g=AlbumGateway(db,config,provision,clock);http=AccountServer(('127.0.0.1',port),AlbumHandler);http.gateway=g;http.next_cleanup=0;return http
