"""Own unified HTTP integration, not a rerun of the A06 fixture gateway suite."""
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.request import Request
from urllib.error import HTTPError
import argparse,base64,copy,hashlib,json,sqlite3,struct,sys,threading,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_pairing_sqlite_http import SQLiteHTTPTests
from test_software_http import SoftwareRecorded
from test_contacts_http import ContactHTTPTests
from png_subset_service import server,PNGCandidateHandler,VERSION,UPLOAD,SEMANTIC,PROFILE,GUARD_SHA
from png_subset_fixtures import png
from album_service import VERSION as ALBUM_VERSION
from media_fixtures import original,FIXTURES

class PNGRecorded(SoftwareRecorded,PNGCandidateHandler):pass

class PNGHTTPTests(SQLiteHTTPTests):
    def kwargs(self):return dict(super().kwargs(),png_profile=copy.deepcopy(PROFILE))
    def start(self):
        self.http=server(self.db,**self.kwargs());self.http.RequestHandlerClass=PNGRecorded;self.http.audit_lock=threading.Lock();self.http.audit_rows=[];self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
    def album(self,t,op,rid=None,**fields):
        self.seq+=1;return self.request('/api/album/commands',dict(scope='SYNTHETIC_ONLY',protocol_version=ALBUM_VERSION,request_id=rid or 'FIC-PNG-ALBUM-'+str(self.seq),op=op,fields=fields),t)
    def create(self):
        s,r=self.album(self.ta,'activity.create',title='FIC PNG 子集',coarse_hint='FIC generated');self.assertEqual(s,201,r);return r['result']['activity_id']
    def detail(self,t,aid):return self.request('/api/album/activity?activity_id='+aid,token=t)
    def join(self,aid,t=None,account='FIC-U-B'):
        t=t or self.tb;rev=self.detail(self.ta,aid)[1]['membership_revision'];s,r=self.album(self.ta,'activity.invite',activity_id=aid,target=account,expected_membership_revision=rev);self.assertEqual(s,200,r);s,r=self.album(t,'activity.respond',activity_id=aid,accept=True,expected_member_revision=r['result']['member_revision']);self.assertEqual(s,200,r);return r['result']['member_revision']
    def upload_body(self,aid,raw,rid):return dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid,op=UPLOAD,fields=dict(activity_id=aid,media_type='image/png',content_sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode(),semantic_profile=SEMANTIC))
    def upload(self,aid,raw=None,t=None,rid=None):
        self.seq+=1;return self.request('/api/png-subset/requests',self.upload_body(aid,raw or png(),rid or 'FIC-PNG-UP-'+str(self.seq)),t or self.ta)
    def image(self,t,aid,pid,headers=None):
        h=dict(headers or {})
        if t:h['Authorization']='Bearer '+t
        req=Request(self.url+'/api/media/content?activity_id='+aid+'&photo_id='+pid,headers=h)
        try:r=self.opener.open(req,timeout=8)
        except HTTPError as e:r=e
        with r:return r.status,r.read(),dict(r.headers)
    def single(self,t,aid,pid):return self.request('/api/album/photo?activity_id='+aid+'&photo_id='+pid,token=t)
    def expand(self,issuer,aid,pid,target='FIC-U-B',rid=None):
        s,r=self.album(issuer,'photo.expansion.preview',activity_id=aid,photo_id=pid,target=target);self.assertEqual(s,201,r);p=r['result'];self.assertEqual(p['range']['resource']['semantic_profile'],SEMANTIC);s,r=self.album(issuer,'photo.expansion.confirm',rid=rid,approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True);self.assertEqual(s,200,r);return r['result'],p
    def extra(self,aid,pid,rid=None):
        s,r=self.album(self.ta,'photo.extra.preview',activity_id=aid,photo_id=pid,target='FIC-U-C');self.assertEqual(s,201,r);p=r['result'];self.assertEqual(p['range']['resource']['semantic_profile'],SEMANTIC);s,r=self.album(self.ta,'photo.extra.confirm',rid=rid,approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True);self.assertEqual(s,200,r);return r['result'],p
    def png_counts(self):
        with closing(self.http.gateway.connection()) as db:return {t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('album_photos','album_media_blobs','album_requests')}
    def assert_image(self,t,aid,pid,raw):
        s,b,h=self.image(t,aid,pid);self.assertEqual(s,200,b);self.assertEqual(b,raw);self.assertEqual(h['Content-Type'],'image/png');self.assertEqual(h['Cache-Control'],'private, no-store');self.assertEqual(h['X-Content-Type-Options'],'nosniff')

    def test_G01_generated_non_allowlisted_originals_and_bound_descriptors(self):
        aid=self.create();self.join(aid)
        for color,bits in ((0,4),(2,16),(3,2)):
            raw=png(color=color,bits=bits,width=5,height=3,seed=29);s,r=self.upload(aid,raw);self.assertEqual(s,201,r);self.assertEqual(r['png_subset_interface_version'],VERSION);self.assertFalse(r['full_png_decoder']);pid=r['result']['photo_id'];self.assert_image(self.tb,aid,pid,raw);d=self.single(self.tb,aid,pid)[1]['photo'];self.assertEqual((d['width'],d['height'],d['bit_depth'],d['color_type']),(5,3,bits,color));self.assertFalse(d['full_png_decoder']);self.assertEqual(d['semantic_profile'],SEMANTIC)

    def test_G02_current_qualification_membership_before_guard_and_no_actor_fields(self):
        aid=self.create();body=self.upload_body(aid,png(),'FIC-FORGE')
        for field in ('owner','uploader','qualified','device_id'):
            b=copy.deepcopy(body);b['fields'][field]='FIC-FORGE';self.assertEqual(self.request('/api/png-subset/requests',b,self.ta)[0],400)
        with patch('png_subset_service.inspect_subset',side_effect=AssertionError('NONMEMBER_MUST_NOT_VALIDATE_BYTES')):self.assertEqual(self.upload(aid,t=self.tc)[0],403)
        self.assertEqual(self.request('/api/png-subset/requests',body)[0],401);self.assertEqual(self.png_counts()['album_photos'],0);self.assertEqual(self.image(self.tc,aid,'FIC-MISSING')[0],404)

    def test_G03_late_member_each_uploader_expansion_and_revoke_history(self):
        aid=self.create();self.join(aid);rawA=png(seed=11);rawB=png(seed=37);pa=self.upload(aid,rawA)[1]['result']['photo_id'];pb=self.upload(aid,rawB,t=self.tb)[1]['result']['photo_id'];self.join(aid,self.tc,'FIC-U-C')
        self.assertEqual(self.image(self.tc,aid,pa)[0],404);self.assertEqual(self.image(self.tc,aid,pb)[0],404);self.assertEqual(self.album(self.ta,'photo.expansion.preview',activity_id=aid,photo_id=pb,target='FIC-U-C')[0],403)
        grant,preview=self.expand(self.ta,aid,pa,'FIC-U-C','FIC-EXPAND-A');self.assert_image(self.tc,aid,pa,rawA);self.assertEqual(self.image(self.tc,aid,pb)[0],404);self.expand(self.tb,aid,pb,'FIC-U-C');self.assert_image(self.tc,aid,pb,rawB)
        self.assertEqual(self.album(self.ta,'photo.expansion.revoke',activity_id=aid,photo_id=pa,target='FIC-U-C',expected_acl_revision=grant['acl_revision'])[0],200);self.assertEqual(self.image(self.tc,aid,pa)[0],404);self.assert_image(self.tc,aid,pb,rawB)
        r=self.album(self.ta,'photo.expansion.confirm',rid='FIC-EXPAND-A',approval_id=preview['approval_id'],expected_digest=preview['digest'],confirmed=True)[1];self.assertTrue(r['historical_receipt_only']);self.assertFalse(r['current_access_granted']);self.assertEqual(self.image(self.tc,aid,pa)[0],404)

    def test_G04_extra_single_resource_and_live_target_member_changes(self):
        aid=self.create();pa=self.upload(aid)[1]['result']['photo_id'];pb=self.upload(aid,png(seed=23))[1]['result']['photo_id'];raw=png();self.extra(aid,pa);self.assert_image(self.tc,aid,pa,raw);self.assertEqual(self.image(self.tc,aid,pb)[0],404);self.assertEqual(self.detail(self.tc,aid)[0],403)
        rev=self.detail(self.ta,aid)[1]['membership_revision'];s,r=self.album(self.ta,'activity.invite',activity_id=aid,target='FIC-U-C',expected_membership_revision=rev);self.assertEqual(s,200);self.assertEqual(self.image(self.tc,aid,pa)[0],404)
        self.album(self.tc,'activity.respond',activity_id=aid,accept=True,expected_member_revision=r['result']['member_revision']);self.assertEqual(self.image(self.tc,aid,pa)[0],404)
        rev=self.detail(self.tc,aid)[1]['member_revision'];self.album(self.tc,'activity.exit',activity_id=aid,expected_member_revision=rev);self.assertEqual(self.image(self.tc,aid,pa)[0],404);self.extra(aid,pa);self.assert_image(self.tc,aid,pa,raw)
        self.album(self.ta,'activity.exit',activity_id=aid,expected_member_revision=1);self.assertEqual(self.image(self.tc,aid,pa)[0],404)

    def test_G05_current_owner_loss_and_active_switch_are_separate(self):
        aid=self.create();self.join(aid);pid=self.upload(aid)[1]['result']['photo_id'];self.extra(aid,pid)
        with closing(self.http.gateway.connection()) as db,db:db.execute("UPDATE identity_device_access SET active=0 WHERE owner_id='FIC-U-A'")
        self.assert_image(self.tc,aid,pid,png())
        with closing(self.http.gateway.connection()) as db,db:db.execute("DELETE FROM identity_device_access WHERE owner_id='FIC-U-C'")
        self.assertEqual(self.image(self.tc,aid,pid)[0],403);self.assertEqual(self.single(self.tc,aid,pid)[0],403)
        with closing(self.http.gateway.connection()) as db,db:db.execute("DELETE FROM identity_device_access WHERE owner_id='FIC-U-B'")
        self.assertEqual(self.upload(aid,t=self.tb)[0],403);self.assertEqual(self.image(self.tb,aid,pid)[0],403)

    def test_G06_transparency_dates_ancillary_explicitly_rejected(self):
        aid=self.create();before=self.png_counts()['album_photos']
        samples=[png(color=6),png(color=4),png(color=0,bits=1,ancillary=(b'tRNS',b'\0\x02')),png(color=0,ancillary=(b'tRNS',b'\0\0')),png(ancillary=(b'tIME',struct.pack('>HBBBBB',2026,4,31,12,0,0))),png(ancillary=(b'tIME',struct.pack('>HBBBBB',2026,11,15,12,0,0))),png(ancillary=(b'gAMA',(45455).to_bytes(4,'big')))]
        for raw in samples:
            s,r=self.upload(aid,raw);self.assertEqual(s,400,r);self.assertIn(r['result']['code'],('PNG_ALPHA_NOT_SUPPORTED','PNG_ANCILLARY_SEMANTICS_NOT_SUPPORTED','PNG_SUBSET_INVALID'))
        self.assertEqual(self.png_counts()['album_photos'],before);self.assertEqual(self.png_counts()['album_media_blobs'],0)

    def test_G07_revalidate_stored_blob_types_hash_and_bounds(self):
        aid=self.create();raw=png();pid=self.upload(aid,raw)[1]['result']['photo_id'];self.extra(aid,pid)
        for bad in ('X'*len(raw),b'X'*len(raw)):
            with closing(self.http.gateway.connection()) as db,db:db.execute('UPDATE album_media_blobs SET original_png=? WHERE photo_id=?',(bad,pid))
            self.assertEqual(self.image(self.ta,aid,pid)[0],404);self.assertEqual(self.image(self.tc,aid,pid)[0],404)
        self.assertEqual(self.upload(aid,raw)[0],404);self.assertEqual(self.upload(aid,png(width=257))[0],400)

    def test_G08_sql_receipt_failure_rolls_back_photo_blob_and_seq(self):
        aid=self.create();before=self.png_counts();factory=self.http.gateway.connection
        class Fault:
            def __init__(self,db):self.db=db
            def __enter__(self):self.db.__enter__();return self
            def __exit__(self,*a):return self.db.__exit__(*a)
            def close(self):return self.db.close()
            def execute(self,sql,*a):
                if sql.startswith('INSERT INTO album_requests'):raise sqlite3.OperationalError('FIC_LEDGER_CHECKPOINT_FAILURE')
                return self.db.execute(sql,*a)
        with patch.object(self.http.gateway,'connection',side_effect=lambda:Fault(factory())):self.assertEqual(self.upload(aid,rid='FIC-PNG-SQL-FAIL')[0],503)
        self.assertEqual(self.png_counts(),before);q=self.request('/api/album/request?request_id=FIC-PNG-SQL-FAIL',token=self.ta)[1];self.assertEqual(q['code'],'NOT_RECORDED_AT_QUERY');self.assertFalse(q['positive_work_queued']);self.assertEqual(self.upload(aid,rid='FIC-PNG-EXPLICIT-AFTER-FAIL')[0],201)

    def test_G09_concurrent_dedup_owner_binding_and_original_body_conflict(self):
        aid=self.create();self.join(aid);raw=png()
        with ThreadPoolExecutor(3) as pool:rows=list(pool.map(lambda _:self.upload(aid,raw,rid='FIC-PNG-SAME'),range(3)))
        self.assertEqual([x[0] for x in rows],[201]*3);self.assertEqual(len({x[1]['result']['photo_id'] for x in rows}),1);pa=rows[0][1]['result']['photo_id'];self.assertEqual(self.upload(aid,raw)[1]['result']['photo_id'],pa);pb=self.upload(aid,raw,t=self.tb)[1]['result']['photo_id'];self.assertNotEqual(pa,pb);self.assertEqual(self.png_counts()['album_photos'],2);self.assertEqual(self.upload(aid,png(seed=19),rid='FIC-PNG-SAME')[0],409)

    def test_G10_busy_live_revoke_journal_survives_restart(self):
        aid=self.create();pid=self.upload(aid)[1]['result']['photo_id'];g,_=self.extra(aid,pid);self.assert_image(self.tc,aid,pid,png())
        with closing(sqlite3.connect(self.db,timeout=.25)) as lock:
            lock.execute('BEGIN IMMEDIATE');s,r=self.album(self.ta,'photo.extra.revoke',rid='FIC-PNG-BUSY-REVOKE',grant_id=g['grant_id'],expected_grant_revision=g['grant_revision']);self.assertEqual(s,503,r);self.assertEqual(self.image(self.tc,aid,pid)[0],404);lock.rollback()
        self.stop();self.start();self.tc=self.login('FIC-U-C');self.ta=self.login('FIC-U-A');self.assertEqual(self.image(self.tc,aid,pid)[0],404);q=self.request('/api/album/request?request_id=FIC-PNG-BUSY-REVOKE',token=self.ta)[1];self.assertTrue(q['historical_receipt_only'])

    def test_G11_legacy_fixed_png_and_exact_transport_remain_separate(self):
        aid=self.create();self.join(aid);raw=original('FIC-PIXELS-A');b=dict(scope='SYNTHETIC_ONLY',protocol_version='pendant-synthetic-png-http/0.1',request_id='FIC-LEGACY-PNG',op='photo.upload.synthetic',fields=dict(activity_id=aid,fixture_id='FIC-PIXELS-A',media_type='image/png',content_sha256=FIXTURES['FIC-PIXELS-A']['sha256'],data_base64=base64.b64encode(raw).decode()));s,r=self.request('/api/media/requests',b,self.ta);self.assertEqual(s,201,r);pid=r['result']['photo_id'];self.assert_image(self.tb,aid,pid,raw)
        self.assertEqual(self.image(self.tb,aid,pid,{'Range':'bytes=0-1'})[0],400);b=self.upload_body(aid,png(),'FIC-WRONG-ENDPOINT');self.assertEqual(self.request('/api/album/commands',b,self.ta)[0],400)

    def test_G12_exact_startup_profile_and_guard_only_source(self):
        kw=self.kwargs();kw['png_profile']['full_png_decoder']=True;before=self.db.read_bytes()
        with self.assertRaisesRegex(ValueError,'EXACT_EXPLICIT'):server(self.db,**kw)
        self.assertEqual(self.db.read_bytes(),before);self.assertEqual(hashlib.sha256((ROOT/'vendor/a06_png_r3/png_guard.py').read_bytes()).hexdigest(),GUARD_SHA)
        self.assertFalse((ROOT/'vendor/a06_png_r2/fixture_gateway.py').exists());self.assertFalse(any(n.endswith('fixture_gateway') for n in sys.modules));self.assertFalse(self.me(self.ta)['boundaries']['png_subset']['full_png_decoder'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--case');a=p.parse_args();out=Path(a.out).resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('NEW_OUTPUT_OUTSIDE_PACKAGE_REQUIRED')
    out.mkdir(parents=True);names=[n for n in dir(PNGHTTPTests) if n.startswith('test_') and (n.startswith('test_G') or any(n.startswith('test_'+s) for s in ('W02','W10','S10','T13'))) and (not a.case or n.startswith('test_'+a.case))]
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(PNGHTTPTests(n) for n in names));report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),case_results=[dict(name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,A06_guard_sha256=GUARD_SHA,FixtureGateway_imported_or_used=False,full_png_decoder=False,alpha_and_ancillary_supported=False,independent_integration_QA='PENDING',upstream_specialist_tests_repeated=False,native_browser=False)
    (out/'png-subset-http-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors),encoding='utf-8')
    if hasattr(SQLiteHTTPTests,'CLIENT_EVIDENCE'):(out/'pairing-client-evidence.json').write_text(json.dumps(SQLiteHTTPTests.CLIENT_EVIDENCE,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles','case_results')}));raise SystemExit(0 if r.wasSuccessful() else 1)
