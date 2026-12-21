"""Actual loopback byte/ACL checks plus inherited r13 HTTP regressions."""
import base64,concurrent.futures,copy,hashlib,json,sqlite3,sys,threading,time,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_extra_album_http import ExtraAlbumHTTPTests
from media_service import server,VERSION,EXTRA_MEDIA_SCOPE,UPLOAD
from media_fixtures import original,FIXTURES
from identity_service import IdentityConfig,IdentityError,USERS

class MediaHTTPTests(ExtraAlbumHTTPTests):
    requests_made=0
    def start(self):
        self.http=server(self.db,config=IdentityConfig(17,600),clock=lambda:self.clock[0]);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def call(self,*a,**kw):
        MediaHTTPTests.requests_made+=1;return super().call(*a,**kw)
    def upload_body(self,aid,ident='FIC-PIXELS-A',rid='FIC-MEDIA-UPLOAD'):
        return dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid,op=UPLOAD,fields=dict(activity_id=aid,fixture_id=ident,media_type='image/png',content_sha256=FIXTURES[ident]['sha256'],data_base64=base64.b64encode(original(ident)).decode()))
    def upload(self,aid,ident='FIC-PIXELS-A',token=None,rid='FIC-MEDIA-UPLOAD'):
        return self.call('/api/media/requests',token or self.ta,self.upload_body(aid,ident,rid))
    def setup_media(self,joined=True):
        aid=self.create()
        if joined:self.join(aid)
        s,r=self.upload(aid);self.assertEqual(s,201,r);return aid,r['result']['photo_id']
    def content(self,token,aid,pid,headers=None,method='GET',query=None):
        h=dict(headers or {})
        if token:h['Authorization']='Bearer '+token
        path='/api/media/content?'+(query if query is not None else 'activity_id='+aid+'&photo_id='+pid)
        MediaHTTPTests.requests_made+=1
        req=Request(self.url+path,headers=h,method=method)
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=5) as r:return r.status,r.read(),dict(r.headers)
        except HTTPError as e:
            with e:return e.code,e.read(),dict(e.headers)
    def assert_png(self,result,ident='FIC-PIXELS-A'):
        status,data,h=result;self.assertEqual(status,200);self.assertEqual(data,original(ident));self.assertEqual(hashlib.sha256(data).hexdigest(),FIXTURES[ident]['sha256']);self.assertEqual(h['Content-Type'],'image/png');self.assertEqual(int(h['Content-Length']),len(data));self.assertEqual(h['Cache-Control'],'private, no-store');self.assertEqual(h['X-Content-Type-Options'],'nosniff')
    def test_media_01_upload_roundtrip_existing_member_and_original_bytes(self):
        aid,pid=self.setup_media();self.assert_png(self.content(self.ta,aid,pid));self.assert_png(self.content(self.tb,aid,pid));self.assertTrue(self.single(self.tb,aid,pid)[1]['photo']['media_bytes_available'])
    def test_media_02_C_denial_matches_unknown_no_image(self):
        aid,pid=self.setup_media();a=self.content(self.tc,aid,pid);b=self.content(self.tc,aid,'FIC-UNKNOWN');self.assertEqual((a[0],a[1]),(b[0],b[1]));self.assertEqual(a[0],404);self.assertNotIn(b'PNG',a[1]);self.assertEqual(self.content(None,aid,pid)[0],401);self.assertEqual(self.upload(aid,token=self.tc)[0],403)
    def test_media_03_explicit_bytes_scope_single_resource_only(self):
        aid,pid=self.setup_media();p=self.xp(aid,pid);self.assertEqual(p['range']['purpose'],EXTRA_MEDIA_SCOPE);self.assertEqual(p['range']['resource']['media_sha256'],FIXTURES['FIC-PIXELS-A']['sha256']);self.assertEqual(self.content(self.tc,aid,pid)[0],404);self.assertEqual(self.xc(p)[0],200);self.assert_png(self.content(self.tc,aid,pid))
        other=self.upload(aid,'FIC-PIXELS-B',rid='FIC-OTHER')[1]['result']['photo_id'];self.assertEqual(self.content(self.tc,aid,other)[0],404);self.assertEqual(self.photos(self.tc,aid)[0],403);self.assertEqual(self.detail(self.tc,aid)[0],403)
    def test_media_04_upload_original_request_replay_conflict_and_query(self):
        aid=self.create();q=self.upload_body(aid);s,r=self.call('/api/media/requests',self.ta,q);pid=r['result']['photo_id'];self.assertEqual(s,201);self.assertEqual(self.call('/api/media/requests',self.ta,q)[1]['result']['photo_id'],pid)
        bad=self.upload_body(aid,'FIC-PIXELS-B');self.assertEqual(self.call('/api/media/requests',self.ta,bad)[0],409)
        self.assertEqual(self.call('/api/album/request?request_id=FIC-MEDIA-UPLOAD',self.tc)[1]['code'],'NOT_RECORDED_AT_QUERY');self.assertEqual(self.http.gateway.store.read('SELECT count(*) AS n FROM album_media_blobs')[0]['n'],1)
    def test_media_05_untrusted_payload_fields_and_fixture_label_rejected(self):
        aid=self.create();q=self.upload_body(aid)
        variants=[]
        for k,v in [('data_base64',base64.b64encode(b'not generated PNG').decode()),('content_sha256','0'*64),('fixture_id','FIC-UNKNOWN'),('media_type','image/jpeg'),('data_base64','@@@')]:
            b=copy.deepcopy(q);b['fields'][k]=v;variants.append(b)
        b=copy.deepcopy(q);b['fields']['uploader']='FIC-U-B';variants.append(b)
        b=copy.deepcopy(q);b['actor']='FIC-U-B';variants.append(b)
        for b in variants:self.assertEqual(self.call('/api/media/requests',self.ta,b)[0],400)
        self.assertEqual(self.http.gateway.store.read('SELECT count(*) AS n FROM album_photos')[0]['n'],0)
    def test_media_06_old_photo_member_confirmation_separate_from_extra(self):
        aid,pid=self.setup_media(False);self.join(aid);self.assertEqual(self.content(self.tb,aid,pid)[0],404);p=self.preview(aid,pid);self.assertEqual(p['range']['read_scope'],'SYNTHETIC_PNG_ORIGINAL_BYTES_AND_METADATA');self.assertEqual(self.confirm(p)[0],200);self.assert_png(self.content(self.tb,aid,pid));self.assertEqual(self.content(self.tc,aid,pid)[0],404)
    def test_media_07_revoke_old_confirm_history_and_fresh_regrant(self):
        aid,pid=self.setup_media();p=self.xp(aid,pid);g=self.xc(p,'FIC-MEDIA-CONFIRM')[1]['result'];self.assert_png(self.content(self.tc,aid,pid));self.assertEqual(self.revoke(g,'FIC-MEDIA-REVOKE')[0],200);self.assertEqual(self.content(self.tc,aid,pid)[0],404);self.assertFalse(self.xc(p,'FIC-MEDIA-CONFIRM')[1]['current_access_granted']);self.assertEqual(self.content(self.tc,aid,pid)[0],404)
        self.grant(aid,pid);self.assertEqual(self.revoke(g,'FIC-MEDIA-REVOKE')[0],200);self.assert_png(self.content(self.tc,aid,pid))
    def test_media_08_busy_revoke_closes_bytes_and_restores_after_restart(self):
        aid,pid=self.setup_media();g=self.grant(aid,pid);lock=sqlite3.connect(self.db);lock.execute('BEGIN IMMEDIATE')
        try:self.assertEqual(self.revoke(g)[0],503);self.assertEqual(self.content(self.tc,aid,pid)[0],404)
        finally:lock.rollback();lock.close()
        self.stop();self.start();self.tc=self.login('FIC-U-C');self.assertEqual(self.content(self.tc,aid,pid)[0],404)
    def test_media_09_issuer_exit_closes_C_content(self):
        aid,pid=self.setup_media();self.grant(aid,pid);self.cmd(self.ta,'activity.exit',activity_id=aid,expected_member_revision=1);self.assertEqual(self.content(self.tc,aid,pid)[0],404);self.assertEqual(self.content(self.ta,aid,pid)[0],404)
    def test_media_10_blob_and_digest_corruption_fail_closed(self):
        aid,pid=self.setup_media();self.grant(aid,pid)
        with closing(sqlite3.connect(self.db)) as db,db:db.execute('UPDATE album_media_blobs SET original_png=? WHERE photo_id=?',(b'X'*98,pid))
        self.assertEqual(self.content(self.ta,aid,pid)[0],404);self.assertEqual(self.content(self.tc,aid,pid)[0],404)
    def test_media_11_transaction_rolls_back_photo_and_blob_together(self):
        aid=self.create();apply=self.http.gateway.apply_album
        def abort(db,user,op,f,seq):
            result=apply(db,user,op,f,seq)
            if op==UPLOAD:raise IdentityError(503,'FIC_ABORT_BEFORE_COMMIT')
            return result
        with patch.object(self.http.gateway,'apply_album',side_effect=abort):self.assertEqual(self.upload(aid)[0],503)
        for table in ('album_photos','album_media_blobs'):self.assertEqual(self.http.gateway.store.read('SELECT count(*) AS n FROM '+table)[0]['n'],0)
    def test_media_12_logout_head_range_and_cache_boundary(self):
        aid,pid=self.setup_media();self.grant(aid,pid);self.assert_png(self.content(self.tc,aid,pid));self.assertEqual(self.content(self.tc,aid,pid,{'Range':'bytes=0-4'})[0],400);self.assertEqual(self.content(self.tc,aid,pid,{'If-None-Match':'anything'})[0],400);self.assertEqual(self.content(self.tc,aid,pid,method='HEAD')[:2],(405,b''));self.call('/api/identity/logout',self.tc,dict(scope='SYNTHETIC_ONLY'));self.assertEqual(self.content(self.tc,aid,pid)[0],401)
    def test_media_13_exact_routes_and_queries(self):
        aid,pid=self.setup_media();self.assertEqual(self.content(self.ta,aid,pid,query='activity_id='+aid+'&photo_id='+pid+'&photo_id='+pid)[0],400);self.assertEqual(self.content(self.ta,aid,pid,query='activity_id='+aid+'&photo_id='+pid+'&actor=FIC-U-C')[0],400);self.assertEqual(self.call('/api/album/commands',self.ta,self.upload_body(aid))[0],400);self.assertEqual(self.call('/api/media/requests',self.ta,self.body('activity.create',dict(title='FIC',coarse_hint='FIC')))[0],400)
    def test_media_14_read_revoke_barrier_uses_shared_gate(self):
        aid,pid=self.setup_media();g=self.grant(aid,pid);entered=threading.Event();release=threading.Event();read=self.http.gateway.media_content
        def pause(*args):
            raw=read(*args);entered.set()
            if not release.wait(3):raise RuntimeError('FIC barrier timeout')
            return raw
        with patch.object(self.http.gateway,'media_content',side_effect=pause),concurrent.futures.ThreadPoolExecutor(2) as pool:
            first=pool.submit(self.content,self.tc,aid,pid);self.assertTrue(entered.wait(3));revoke=pool.submit(self.revoke,g);time.sleep(.05);self.assertFalse(revoke.done());release.set();self.assert_png(first.result(5));self.assertEqual(revoke.result(5)[0],200)
        self.assertEqual(self.content(self.tc,aid,pid)[0],404)
    def test_media_15_descriptor_only_scope_cannot_authorize_PNG(self):
        aid,pid=self.setup_media();self.grant(aid,pid)
        with closing(sqlite3.connect(self.db)) as db,db:db.execute("UPDATE album_extra_grants SET scope='NONPARTICIPANT_SINGLE_PHOTO_DESCRIPTOR_READ'")
        self.assertEqual(self.content(self.tc,aid,pid)[0],404);self.assertEqual(self.single(self.tc,aid,pid)[0],403)
    def test_media_16_old_DB_refused_without_mutation(self):
        p=self.folder/'FIC-old-no-media.sqlite'
        with closing(sqlite3.connect(p)) as db,db:db.execute('CREATE TABLE identity_accounts(id TEXT PRIMARY KEY)')
        old=(p.read_bytes(),p.stat().st_mtime_ns)
        with self.assertRaisesRegex(ValueError,'R16_REQUIRES_NEW'):server(p,config=IdentityConfig(17,600))
        self.assertEqual((p.read_bytes(),p.stat().st_mtime_ns),old)
    def test_media_17_distinct_uploader_same_pixels_and_repeat_upload(self):
        aid,pid=self.setup_media();s,r=self.upload(aid,rid='FIC-NEW-UPLOAD-ID');self.assertEqual(s,200);self.assertEqual(r['result']['photo_id'],pid);s,r=self.upload(aid,token=self.tb,rid='FIC-B-UPLOAD');self.assertEqual(s,201);self.assertNotEqual(r['result']['photo_id'],pid);self.assert_png(self.content(self.tb,aid,r['result']['photo_id']));self.assertEqual(self.http.gateway.store.read('SELECT count(*) AS n FROM album_media_blobs')[0]['n'],2)
    def test_media_18_C_pending_join_exit_invalidates_old_extra_bytes(self):
        aid,pid=self.setup_media();self.grant(aid,pid);rev=self.detail(self.ta,aid)[1]['membership_revision'];m=self.cmd(self.ta,'activity.invite',activity_id=aid,target='FIC-U-C',expected_membership_revision=rev)[1]['result']['member_revision'];self.assertEqual(self.content(self.tc,aid,pid)[0],404);self.cmd(self.tc,'activity.respond',activity_id=aid,accept=True,expected_member_revision=m);self.assertEqual(self.content(self.tc,aid,pid)[0],404)
        rev=self.detail(self.tc,aid)[1]['member_revision'];self.cmd(self.tc,'activity.exit',activity_id=aid,expected_member_revision=rev);self.assertEqual(self.content(self.tc,aid,pid)[0],404)
    def test_media_19_transport_bound_and_saved_credentials(self):
        aid,pid=self.setup_media();q=self.upload_body(aid);q['fields']['data_base64']='A'*70000;self.assertEqual(self.call('/api/media/requests',self.ta,q)[0],413)
        raw=self.db.read_bytes()+Path(str(self.db)+'.safety.json').read_bytes();self.assertTrue(all(x.encode() not in raw for x in (self.ta,self.tb,self.tc,*USERS.values())))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',required=True);args=parser.parse_args();out=Path(args.out).resolve();root=Path(__file__).resolve().parent
    if out==root or root in out.parents or out.exists():raise ValueError('new owned output directory outside package required')
    out.mkdir(parents=True)
    suite=unittest.TestSuite(MediaHTTPTests(n) for n in dir(MediaHTTPTests) if n.startswith(('test_media_','test_r13_')))
    r=unittest.TextTestRunner(verbosity=2).run(suite);report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,new_media_tests=19,inherited_r13_regression_tests=20,actual_HTTP_requests=MediaHTTPTests.requests_made,failures=len(r.failures),errors=len(r.errors),actual_platform=sys.platform,native_browser=False,arbitrary_or_real_media=False)
    (out/'http-tests.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report));raise SystemExit(0 if r.wasSuccessful() else 1)
