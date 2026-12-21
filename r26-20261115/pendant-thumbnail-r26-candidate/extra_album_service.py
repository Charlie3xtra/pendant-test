"""Actual local three-account single-photo extra authorization, synthetic metadata only."""
from contextlib import closing
import secrets
from album_service import AlbumGateway,AlbumHandler,OPS,ASSETS,response,digest,deny
from account_device_service import AccountServer
from extra_album_store import ExtraAlbumStore,ExtraAlbumJournal
from identity_service import IdentityError
EXTRA_SCOPE='NONPARTICIPANT_SINGLE_PHOTO_DESCRIPTOR_READ'
EXTRA_INTERFACE='pendant-photo-extra/0.1'
EXTRA_OPS={'photo.extra.preview':{'activity_id','photo_id','target'},'photo.extra.confirm':{'approval_id','expected_digest','confirmed'},'photo.extra.revoke':{'grant_id','expected_grant_revision'}}

class ExtraAlbumGateway(AlbumGateway):
    STORE=ExtraAlbumStore;JOURNAL=ExtraAlbumJournal
    OPERATIONS={**OPS,**EXTRA_OPS}
    RESTRICTIVE_OPS=AlbumGateway.RESTRICTIVE_OPS|{'photo.extra.revoke'}
    def __init__(self,*a,**kw):self.extra_closed={};super().__init__(*a,**kw)
    def remember_album_restriction(self,i):
        super().remember_album_restriction(i)
        if i['kind']=='album_extra_revoke':self.extra_closed[i['grant_id']]=i['expected_grant_revision']+1
    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['extra_photo_access']=EXTRA_INTERFACE;r['boundaries']['extra_grant_policy']='LOCAL_CANDIDATE_UPLOADER_SINGLE_RESOURCE_UNTIL_REVOKED_NOT_PRODUCTION_POLICY';return r
    def target_state(self,db,aid,account):
        row=db.execute('SELECT * FROM album_members WHERE activity_id=? AND account_id=?',(aid,account)).fetchone();closed=self.album_closed.get((aid,account),0)
        if not row:return 'ABSENT',0
        if row['revision']<=closed:return 'LEFT',closed
        return row['state'],row['revision']
    def require_nonparticipant(self,db,aid,account):
        if not self.store.is_system_user(account,db):deny()
        state,revision=self.target_state(db,aid,account)
        if state not in ('ABSENT','LEFT','DECLINED'):raise IdentityError(409,'EXTRA_TARGET_MUST_BE_NONPARTICIPANT_NOT_PENDING')
        return state,revision
    @staticmethod
    def resource_hash(photo):
        return digest(dict(activity_id=photo['activity_id'],photo_id=photo['id'],asset_key=photo['asset_key'],uploader=photo['uploader'],descriptor_sha256=digest(ASSETS[photo['asset_key']])))
    def grant_active(self,db,g):
        if g['state']!='ACTIVE' or g['scope']!=EXTRA_SCOPE or g['revision']<=self.extra_closed.get(g['id'],0):return False
        photo=db.execute('SELECT * FROM album_photos WHERE id=? AND activity_id=?',(g['photo_id'],g['activity_id'])).fetchone()
        if not photo or photo['uploader']!=g['issuer'] or self.resource_hash(photo)!=g['resource_sha256']:return False
        try:issuer=self.member(db,g['activity_id'],g['issuer']);state,rev=self.require_nonparticipant(db,g['activity_id'],g['target'])
        except IdentityError:return False
        return issuer['revision']==g['issuer_member_revision'] and state==g['target_state'] and rev==g['target_member_revision']
    def grant_summary(self,g):
        return dict(grant_id=g['id'],activity_id=g['activity_id'],photo_id=g['photo_id'],target=g['target'],issuer=g['issuer'],scope=g['scope'],resource_sha256=g['resource_sha256'],grant_revision=g['revision'])
    def album_get(self,p,path,q):
        user=p['account_id']
        self.store.require_system_user(user)
        if path=='/api/album/extra-inbox' and not q:
            with closing(self.connection()) as db:
                db.execute('BEGIN');grants=[self.grant_summary(g) for g in db.execute('SELECT * FROM album_extra_grants WHERE target=? ORDER BY rowid',(user,)) if self.grant_active(db,g)]
                return 200,response('EXTRA_INBOX_CURRENT_SCOPE_ONLY',extra_interface_version=EXTRA_INTERFACE,grants=grants,activity_membership_granted=False)
        if path=='/api/album/extra-issued' and (not q or set(q)=={'activity_id','photo_id'}):
            with closing(self.connection()) as db:
                db.execute('BEGIN')
                if q:
                    photo=self.photo(db,q['activity_id'],q['photo_id'])
                    if photo['uploader']!=user:deny()
                # Uploader can inspect/restrict its issued grants even after leaving.
                sql='SELECT g.* FROM album_extra_grants g JOIN album_photos p ON p.id=g.photo_id WHERE g.issuer=? AND p.uploader=?';args=[user,user]
                if q:sql+=' AND g.photo_id=?';args.append(photo['id'])
                grants=[dict(**self.grant_summary(g),state=g['state'],currently_effective=self.grant_active(db,g)) for g in db.execute(sql+' ORDER BY g.rowid',args)]
                return 200,response('OWN_ISSUED_EXTRA_GRANTS',extra_interface_version=EXTRA_INTERFACE,grants=grants)
        if path=='/api/album/photo' and set(q)=={'activity_id','photo_id'}:
            with closing(self.connection()) as db:
                db.execute('BEGIN');photo=self.photo(db,q['activity_id'],q['photo_id'])
                try:m=self.member(db,q['activity_id'],user)
                except IdentityError:m=None
                if m is not None:
                    if not self.visible(db,photo,m):deny()
                    return 200,response('OK',photo=self.descriptor(photo),access_basis='CURRENT_MEMBER_PHOTO_ACL')
                grant=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(photo['id'],user)).fetchone()
                if not grant or not self.grant_active(db,grant):deny()
                return 200,response('EXPLICIT_EXTRA_SINGLE_PHOTO_READ',photo=self.descriptor(photo),access_basis=EXTRA_SCOPE,grant_id=grant['id'],grant_revision=grant['revision'],activity_membership_granted=False)
        return super().album_get(p,path,q)
    def apply_album(self,db,user,op,f,seq):
        if op=='photo.extra.preview':
            aid=f['activity_id'];a=self.activity(db,aid);issuer=self.member(db,aid,user);photo=self.photo(db,aid,f['photo_id'])
            if photo['uploader']!=user or f['target']==user:deny()
            state,rev=self.require_nonparticipant(db,aid,f['target']);old=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(photo['id'],f['target'])).fetchone();previous=old['revision'] if old else 0
            bound=dict(purpose=EXTRA_SCOPE,activity_id=aid,photo_id=photo['id'],target=f['target'],issuer=user,resource_sha256=self.resource_hash(photo),issuer_member_revision=issuer['revision'],target_state=state,target_member_revision=rev,album_membership_revision=a['membership_revision'],photo_acl_revision=photo['acl_revision'],expected_grant_revision=previous,activity_membership_granted=False)
            h=digest(bound);approval='FIC-EXTRA-PREVIEW-'+secrets.token_hex(10)
            db.execute('INSERT INTO album_extra_approvals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(approval,user,aid,photo['id'],f['target'],EXTRA_SCOPE,bound['resource_sha256'],issuer['revision'],state,rev,a['membership_revision'],photo['acl_revision'],previous,h,'PREVIEW'))
            return 201,dict(code='EXTRA_ACCESS_PREVIEW_ONLY',approval_id=approval,digest=h,range=bound,requires_explicit_confirmation=True,local_candidate_policy=True)
        if op=='photo.extra.confirm':
            row=db.execute('SELECT * FROM album_extra_approvals WHERE id=? AND issuer=?',(f['approval_id'],user)).fetchone()
            if not row or f['confirmed'] is not True or not secrets.compare_digest(row['digest'],f['expected_digest']) or row['scope']!=EXTRA_SCOPE:deny()
            aid=row['activity_id'];issuer=self.member(db,aid,user);photo=self.photo(db,aid,row['photo_id']);a=self.activity(db,aid);state,rev=self.require_nonparticipant(db,aid,row['target']);old=db.execute('SELECT * FROM album_extra_grants WHERE photo_id=? AND target=?',(photo['id'],row['target'])).fetchone();previous=old['revision'] if old else 0
            if photo['uploader']!=user:deny()
            if row['state']!='PREVIEW' or self.resource_hash(photo)!=row['resource_sha256'] or issuer['revision']!=row['issuer_member_revision'] or state!=row['target_state'] or rev!=row['target_member_revision'] or a['membership_revision']!=row['album_revision'] or photo['acl_revision']!=row['photo_acl_revision'] or previous!=row['expected_grant_revision']:raise IdentityError(409,'EXTRA_SCOPE_CHANGED_NEW_PREVIEW_REQUIRED')
            ident=old['id'] if old else 'FIC-EXTRA-GRANT-'+secrets.token_hex(10);revision=previous+1
            db.execute('INSERT OR REPLACE INTO album_extra_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(ident,aid,photo['id'],row['target'],user,EXTRA_SCOPE,row['resource_sha256'],issuer['revision'],state,rev,revision,'ACTIVE'));db.execute("UPDATE album_extra_approvals SET state='CONFIRMED' WHERE id=?",(row['id'],))
            return 200,dict(code='EXTRA_SINGLE_PHOTO_ACCESS_CONFIRMED',grant_id=ident,photo_id=photo['id'],target=row['target'],grant_revision=revision,scope=EXTRA_SCOPE,activity_membership_granted=False)
        return super().apply_album(db,user,op,f,seq)
    def restrict_album(self,p,body,h):
        if body['op']!='photo.extra.revoke':return super().restrict_album(p,body,h)
        f=body['fields'];user=p['account_id']
        with closing(self.connection()) as db:
            g=db.execute('SELECT * FROM album_extra_grants WHERE id=?',(f['grant_id'],)).fetchone()
            if not g or g['issuer']!=user:deny()
            photo=self.photo(db,g['activity_id'],g['photo_id'])
            if photo['uploader']!=user:deny()
            if g['revision']!=f['expected_grant_revision']:raise IdentityError(409,'EXTRA_GRANT_REVISION_CHANGED')
            if g['state']!='ACTIVE':raise IdentityError(409,'EXTRA_GRANT_ALREADY_CLOSED')
            result=dict(code='EXTRA_SINGLE_PHOTO_ACCESS_CLOSED',grant_id=g['id'],photo_id=g['photo_id'],target=g['target'],grant_revision=g['revision']+1)
            i=dict(kind='album_extra_revoke',account_id=user,grant_id=g['id'],expected_grant_revision=g['revision'],request_id=body['request_id'],body_sha256=h,result=result)
        self.remember_album_restriction(i);self.journal.append(i);self.sql()
        return 200,response('RESTRICTIVE_REQUEST_RECORDED',request_id=body['request_id'],result=result,retry_automatically=False)

def server(db,port=0,provision=None,config=None,clock=None):
    g=ExtraAlbumGateway(db,config,provision,clock);http=AccountServer(('127.0.0.1',port),AlbumHandler);http.gateway=g;http.next_cleanup=0;return http
