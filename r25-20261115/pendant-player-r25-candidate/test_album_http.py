"""Actual loopback/SQLite role and original-request tests, synthetic metadata only."""
import concurrent.futures,copy,json,sqlite3,uuid,threading,unittest,sys
from contextlib import closing
from pathlib import Path
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from album_service import server,VERSION,digest
from identity_service import IdentityConfig,USERS
from core import A

class AlbumHTTPTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parent;work=root.parent.parent/'work/r12-http';work.mkdir(parents=True,exist_ok=True)
        self.folder=work/uuid.uuid4().hex;self.folder.mkdir();self.db=self.folder/'FIC.sqlite';self.seq=0;self.clock=[1800000000];self.start();self.ta=self.login('FIC-U-A');self.tb=self.login('FIC-U-B')
    def start(self):
        self.http=server(self.db,config=IdentityConfig(17,600),clock=lambda:self.clock[0]);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def stop(self):self.http.shutdown();self.http.server_close();self.thread.join(3)
    def tearDown(self):self.stop();self.assertFalse(self.thread.is_alive()) # Preserve owned synthetic DB as evidence, no recursive cleanup.
    def call(self,path,token=None,body=None):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        req=Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=5) as r:return r.status,json.load(r)
        except HTTPError as exc:
            with exc:return exc.code,json.load(exc)
    def login(self,user):return self.call('/api/identity/login',body=dict(scope='SYNTHETIC_ONLY',account_id=user,password=USERS[user]))[1]['token']
    def body(self,op,fields,rid=None):
        self.seq+=1;return dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid or 'FIC-R12-'+str(self.seq),op=op,fields=fields)
    def cmd(self,t,op,rid=None,**f):return self.call('/api/album/commands',t,self.body(op,f,rid))
    def create(self):
        s,r=self.cmd(self.ta,'activity.create',title='虚构散步',coarse_hint='虚构午后');self.assertEqual(s,201);return r['result']['activity_id']
    def detail(self,t,aid):return self.call('/api/album/activity?activity_id='+aid,t)
    def invite(self,aid):
        rev=self.detail(self.ta,aid)[1]['membership_revision'];s,r=self.cmd(self.ta,'activity.invite',activity_id=aid,target='FIC-U-B',expected_membership_revision=rev);self.assertEqual(s,200);return r['result']['member_revision']
    def join(self,aid):
        rev=self.invite(aid);s,r=self.cmd(self.tb,'activity.respond',activity_id=aid,accept=True,expected_member_revision=rev);self.assertEqual(s,200);return r['result']['member_revision']
    def share(self,aid,key='FIC-META-A01'):
        s,r=self.cmd(self.ta,'photo.share',activity_id=aid,asset_key=key);self.assertIn(s,(200,201));return r['result']['photo_id']
    def photos(self,t,aid):return self.call('/api/album/photos?activity_id='+aid,t)
    def preview(self,aid,pid):
        s,r=self.cmd(self.ta,'photo.expansion.preview',activity_id=aid,photo_id=pid,target='FIC-U-B');self.assertEqual(s,201);return r['result']
    def confirm(self,p):return self.cmd(self.ta,'photo.expansion.confirm',approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True)
    def test_r12_01_all_private_paths_require_real_session_and_no_actor_forgery(self):
        for path in ('/api/album/activities','/api/album/assets','/api/album/activity?activity_id=FIC-X','/api/album/photos?activity_id=FIC-X','/api/album/request?request_id=FIC-X'):
            self.assertEqual(self.call(path)[0],401)
        q=self.body('activity.create',dict(title='FIC title',coarse_hint='FIC'));q['actor']='FIC-U-B';self.assertEqual(self.call('/api/album/commands',self.ta,q)[0],400)
        self.assertEqual(self.call('/api/album/commands',body=self.body('activity.create',dict(title='FIC',coarse_hint='FIC')))[0],401)
    def test_r12_02_create_is_self_only_and_nonmember_cannot_probe(self):
        aid=self.create();self.assertEqual(self.call('/api/album/activities',self.tb)[1]['joined'],[])
        pid=self.share(aid)
        for a,p in ((aid,pid),(aid,'FIC-NONE'),('FIC-NONE',pid)):
            s,r=self.call('/api/album/photo?activity_id='+a+'&photo_id='+p,self.tb);self.assertEqual((s,r['error']),(403,'ALBUM_NOT_AUTHORIZED_OR_NOT_FOUND'))
        self.assertFalse(self.call('/api/album/activities',self.tb)[1]['automatic_participation'])
    def test_r12_03_pending_summary_has_zero_photo_or_roster_acl(self):
        aid=self.create();self.share(aid);rev=self.invite(aid);r=self.detail(self.tb,aid)[1]
        self.assertEqual(set(r),{'scope','protocol_version','code','activity_id','inviter','coarse_hint','member_revision'})
        self.assertEqual(r['member_revision'],rev);self.assertEqual(self.photos(self.tb,aid)[0],403)
        self.assertNotIn('title',self.call('/api/album/activities',self.tb)[1]['pending'][0])
        self.assertEqual(self.cmd(self.tb,'photo.share',activity_id=aid,asset_key='FIC-META-B01')[0],403)
    def test_r12_04_later_member_old_photo_needs_uploader_bound_confirmation(self):
        aid=self.create();old=self.share(aid);self.join(aid);new=self.share(aid,'FIC-META-A02')
        self.assertEqual([p['photo_id'] for p in self.photos(self.tb,aid)[1]['photos']],[new]);self.assertEqual(self.call('/api/album/photo?activity_id='+aid+'&photo_id='+old,self.tb)[0],403)
        preview=self.preview(aid,old);self.assertEqual([p['photo_id'] for p in self.photos(self.tb,aid)[1]['photos']],[new])
        self.assertEqual(self.cmd(self.tb,'photo.expansion.confirm',approval_id=preview['approval_id'],expected_digest=preview['digest'],confirmed=True)[0],403)
        self.assertEqual(self.confirm(preview)[0],200);self.assertEqual({p['photo_id'] for p in self.photos(self.tb,aid)[1]['photos']},{old,new})
    def test_r12_05_exit_rejoin_invalidates_approval_and_prior_grants(self):
        aid=self.create();pid=self.share(aid);self.join(aid);old=self.preview(aid,pid);self.assertEqual(self.confirm(old)[0],200);stale=self.preview(aid,pid)
        rev=self.detail(self.tb,aid)[1]['member_revision'];self.assertEqual(self.cmd(self.tb,'activity.exit',activity_id=aid,expected_member_revision=rev)[0],200)
        self.assertEqual(self.photos(self.tb,aid)[0],403);self.join(aid);self.assertEqual(self.photos(self.tb,aid)[1]['photos'],[])
        self.assertEqual(self.confirm(stale)[0],409);self.assertEqual(self.confirm(self.preview(aid,pid))[0],200)
    def test_r12_06_grant_acl_change_invalidates_other_preview(self):
        aid=self.create();pid=self.share(aid);self.join(aid);p1=self.preview(aid,pid);p2=self.preview(aid,pid)
        self.assertEqual(self.confirm(p1)[0],200);self.assertEqual(self.confirm(p2)[0],409)
        r=self.call('/api/album/photo?activity_id='+aid+'&photo_id='+pid,self.ta)[1]['photo'];self.assertEqual(self.cmd(self.ta,'photo.expansion.revoke',activity_id=aid,photo_id=pid,target='FIC-U-B',expected_acl_revision=r['acl_revision'])[0],200)
        self.assertEqual(self.photos(self.tb,aid)[1]['photos'],[])
    def test_r12_07_original_request_replay_body_conflict_query_and_restart(self):
        q=self.body('activity.create',dict(title='虚构幂等',coarse_hint='虚构午后'),'FIC-ORIGINAL');s,r=self.call('/api/album/commands',self.ta,q);self.assertEqual(s,201);aid=r['result']['activity_id']
        for _ in range(2):self.assertEqual(self.call('/api/album/commands',self.ta,q)[1]['result']['activity_id'],aid)
        bad=copy.deepcopy(q);bad['fields']['title']='虚构不同';self.assertEqual(self.call('/api/album/commands',self.ta,bad)[0],409)
        self.assertEqual(self.call('/api/album/request?request_id=FIC-ORIGINAL',self.tb)[1]['code'],'NOT_RECORDED_AT_QUERY')
        self.stop();self.start();self.assertEqual(self.call('/api/album/activities',self.ta)[0],401);self.ta=self.login('FIC-U-A')
        query=self.call('/api/album/request?request_id=FIC-ORIGINAL',self.ta)[1];self.assertEqual(query['result']['activity_id'],aid);self.assertFalse(query['current_access_granted']);self.assertEqual(len(self.call('/api/album/activities',self.ta)[1]['joined']),1)
    def test_r12_08_concurrent_same_original_request_creates_once(self):
        q=self.body('activity.create',dict(title='虚构并发',coarse_hint='虚构'),'FIC-CONCURRENT')
        with concurrent.futures.ThreadPoolExecutor(4) as pool:results=list(pool.map(lambda _:self.call('/api/album/commands',self.ta,q),range(4)))
        self.assertTrue(all(s==201 for s,r in results));self.assertEqual(len({r['result']['activity_id'] for s,r in results}),1)
        with closing(sqlite3.connect(self.db)) as db:self.assertEqual(db.execute('SELECT count(*) FROM album_activities').fetchone()[0],1)
    def test_r12_09_sql_busy_positive_create_is_not_queued(self):
        q=self.body('activity.create',dict(title='虚构忙锁',coarse_hint='虚构'),'FIC-BUSY-CREATE');lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:self.assertEqual(self.call('/api/album/commands',self.ta,q)[0],503)
        finally:lock.rollback();lock.close()
        query=self.call('/api/album/request?request_id=FIC-BUSY-CREATE',self.ta)[1];self.assertEqual(query['code'],'NOT_RECORDED_AT_QUERY');self.assertFalse(query['resend']);self.assertEqual(self.call('/api/album/activities',self.ta)[1]['joined'],[])
        self.assertFalse(any(e['intent']['kind'].startswith('album_') for e in self.http.gateway.journal.entries))
    def test_r12_10_sql_busy_exit_closes_now_and_survives_restart(self):
        aid=self.create();self.join(aid);self.share(aid);rev=self.detail(self.tb,aid)[1]['member_revision'];lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:
            self.assertEqual(self.cmd(self.tb,'activity.exit',rid='FIC-BUSY-EXIT',activity_id=aid,expected_member_revision=rev)[0],503)
            self.assertEqual(self.photos(self.tb,aid)[0],403);self.assertEqual(self.call('/api/album/request?request_id=FIC-BUSY-EXIT',self.tb)[1]['code'],'RESTRICTIVE_INTENT_PENDING_SQL')
            self.assertEqual(self.cmd(self.ta,'photo.share',activity_id=aid,asset_key='FIC-META-A02')[0],503)
        finally:lock.rollback();lock.close()
        self.stop();self.start();self.tb=self.login('FIC-U-B');self.assertEqual(self.photos(self.tb,aid)[0],403);self.assertEqual(self.call('/api/album/request?request_id=FIC-BUSY-EXIT',self.tb)[1]['code'],'ORIGINAL_REQUEST_RECORDED')
    def test_r12_11_sql_busy_expansion_revoke_is_immediate_no_duplicate_intent(self):
        aid=self.create();pid=self.share(aid);self.join(aid);self.confirm(self.preview(aid,pid));lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:
            self.assertEqual(self.cmd(self.ta,'photo.expansion.revoke',rid='FIC-REVOKE',activity_id=aid,photo_id=pid,target='FIC-U-B',expected_acl_revision=2)[0],503)
            self.assertEqual(self.photos(self.tb,aid)[1]['photos'],[])
            self.assertEqual(self.cmd(self.ta,'photo.expansion.revoke',rid='FIC-REVOKE-SECOND',activity_id=aid,photo_id=pid,target='FIC-U-B',expected_acl_revision=2)[0],503)
            self.assertEqual(sum(e['intent']['kind']=='album_expansion_revoke' for e in self.http.gateway.journal.entries),1)
        finally:lock.rollback();lock.close()
        self.stop();self.start();self.tb=self.login('FIC-U-B');self.assertEqual(self.photos(self.tb,aid)[1]['photos'],[])
    def test_r12_12_logout_expiry_and_device_control_have_distinct_scopes(self):
        aid=self.create();self.join(aid);self.share(aid);self.call('/api/identity/device-access',self.ta,dict(scope='SYNTHETIC_ONLY',device_id=A,active=False,expected_revision=1))
        self.assertEqual(self.detail(self.ta,aid)[0],200);self.assertEqual(self.photos(self.tb,aid)[0],200)
        self.call('/api/identity/logout',self.ta,dict(scope='SYNTHETIC_ONLY'));self.assertEqual(self.detail(self.ta,aid)[0],401);self.assertEqual(self.detail(self.tb,aid)[0],200)
        self.clock[0]+=600;self.assertEqual(self.detail(self.tb,aid)[0],401)
    def test_r12_13_no_external_media_or_forged_uploader_and_no_secret_in_album_storage(self):
        aid=self.create();self.assertEqual(self.cmd(self.ta,'photo.share',activity_id=aid,asset_key='FIC-META-B01')[0],403)
        self.assertEqual(self.cmd(self.ta,'photo.share',activity_id=aid,asset_key='https://example.com/private.jpg')[0],403)
        pid=self.share(aid);r=self.call('/api/album/photo?activity_id='+aid+'&photo_id='+pid,self.ta)[1];self.assertFalse(r['photo']['media_bytes_available']);self.assertNotIn('url',json.dumps(r).lower())
        for path in ('/api/album/media','/api/album/thumb','/api/album/upload'):self.assertEqual(self.call(path,self.ta)[0],404)
        raw=self.db.read_bytes()+Path(str(self.db)+'.safety.json').read_bytes();self.assertTrue(all(s.encode() not in raw for s in [self.ta,self.tb,*USERS.values()]))
    def test_r12_14_exit_does_not_decide_photo_disposition_and_replay_grants_no_acl(self):
        aid=self.create();self.join(aid);pid=self.share(aid);r=self.cmd(self.ta,'activity.exit',rid='FIC-EXIT-A',activity_id=aid,expected_member_revision=1)
        self.assertEqual(r[1]['result']['photo_disposition'],'UNDECIDED_NOT_EXECUTED');self.assertEqual(self.detail(self.ta,aid)[0],403)
        self.assertEqual(self.photos(self.tb,aid)[1]['photos'][0]['photo_id'],pid)
        query=self.call('/api/album/request?request_id=FIC-EXIT-A',self.ta)[1];self.assertFalse(query['current_access_granted']);self.assertEqual(self.detail(self.ta,aid)[0],403)
    def test_r12_15_decline_requires_new_invite_and_new_join_revision(self):
        aid=self.create();rev=self.invite(aid);self.assertEqual(self.cmd(self.tb,'activity.respond',activity_id=aid,accept=False,expected_member_revision=rev)[0],200)
        self.assertEqual(self.detail(self.tb,aid)[0],403);self.assertEqual(self.cmd(self.tb,'activity.respond',activity_id=aid,accept=True,expected_member_revision=rev)[0],409)
        self.join(aid);self.assertEqual(self.detail(self.tb,aid)[0],200)
    def test_r12_16_strict_fields_wrong_revision_and_pending_cannot_invite(self):
        aid=self.create();self.assertEqual(self.cmd(self.ta,'activity.invite',activity_id=aid,target='FIC-U-B',expected_membership_revision=2)[0],409);self.invite(aid)
        self.assertEqual(self.cmd(self.tb,'activity.invite',activity_id=aid,target='FIC-U-A',expected_membership_revision=2)[0],403)
        self.assertEqual(self.cmd(self.tb,'activity.respond',activity_id=aid,accept=1,expected_member_revision=1)[0],400)
        self.assertEqual(self.cmd(self.ta,'photo.share',activity_id=aid,asset_key='FIC-META-A01',uploader='FIC-U-B')[0],400)
    def test_r12_17_fresh_adapter_initialization_closes_database_handle(self):
        from album_store import AlbumStore
        path=self.folder/'FIC-new-init.sqlite';store=AlbumStore(str(path));renamed=path.with_name('FIC-renamed.sqlite');path.rename(renamed);renamed.rename(path)
        self.assertTrue(path.exists());self.assertEqual(store.read('SELECT count(*) AS n FROM identity_accounts')[0]['n'],len(USERS))
    def test_r12_18_restart_while_sql_busy_restores_exit_restriction_without_positive_queue(self):
        aid=self.create();self.join(aid);rev=self.detail(self.tb,aid)[1]['member_revision'];lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:
            self.assertEqual(self.cmd(self.tb,'activity.exit',activity_id=aid,expected_member_revision=rev)[0],503)
            self.stop();self.start();self.assertEqual(self.call('/health')[0],200);self.assertTrue(self.http.gateway.safety_status()['pending_reconciliation'])
            self.assertEqual(self.call('/api/identity/login',body=dict(scope='SYNTHETIC_ONLY',account_id='FIC-U-B',password=USERS['FIC-U-B']))[0],503)
        finally:lock.rollback();lock.close()
        self.tb=self.login('FIC-U-B');self.assertEqual(self.photos(self.tb,aid)[0],403)

if __name__=='__main__':unittest.main(verbosity=2)
