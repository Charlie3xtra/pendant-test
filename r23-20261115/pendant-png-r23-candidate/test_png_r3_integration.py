"""Targeted unified HTTP+SQLite checks; no in-flight client or specialist suite."""
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import argparse,base64,hashlib,json,sqlite3,struct,sys,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_png_subset_http import PNGHTTPTests
from test_contacts_http import ContactHTTPTests
from png_subset_service import server,PROFILE,GUARD_SHA,SEMANTIC,TAG,inspect_png
from png_subset_fixtures import png
from album_service import digest

class R3IntegrationTests(PNGHTTPTests):
    def test_H01_r3_loaded_opaque_originals_and_current_metadata(self):
        self.assertEqual(inspect_png.__module__,'vendor.a06_png_r3.png_guard');self.assertEqual(GUARD_SHA,'22adb36aba0e25b83a7cb380cedd9c9d947b80d7d65dcf49cfcd52ab272a3618')
        aid=self.create();self.join(aid)
        for color,bits in ((0,4),(2,16),(3,2)):
            raw=png(color=color,bits=bits,width=7,height=3,seed=31);s,r=self.upload(aid,raw);self.assertEqual(s,201,r);pid=r['result']['photo_id'];self.assert_image(self.tb,aid,pid,raw);d=self.single(self.tb,aid,pid)[1]['photo'];self.assertEqual(d['semantic_profile'],SEMANTIC);self.assertFalse(d['full_png_decoder'])
        boundary=self.me(self.ta)['boundaries']['png_subset'];self.assertEqual(boundary['guard_revision'],'A06_R3');self.assertEqual(boundary['guard_sha256'],GUARD_SHA);self.assertFalse(boundary['alpha_supported']);self.assertFalse(boundary['date_or_ancillary_supported'])

    def test_H02_exit_denies_before_guard_qualification_remains_rejoin_needs_expansion(self):
        aid=self.create();self.join(aid);raw=png();pid=self.upload(aid,raw)[1]['result']['photo_id'];self.assert_image(self.tb,aid,pid,raw);revision=self.detail(self.tb,aid)[1]['member_revision'];self.assertEqual(self.album(self.tb,'activity.exit',activity_id=aid,expected_member_revision=revision)[0],200)
        self.assertTrue(self.me(self.tb)['system_user_eligible'])
        with patch('png_subset_service.inspect_png',side_effect=AssertionError('EXITED_MEMBER_MUST_NOT_REACH_GUARD')):
            self.assertEqual(self.image(self.tb,aid,pid)[0],404);self.assertEqual(self.upload(aid,raw,t=self.tb)[0],403)
        self.join(aid);self.assertEqual(self.image(self.tb,aid,pid)[0],404);self.expand(self.ta,aid,pid);self.assert_image(self.tb,aid,pid,raw)

    def test_H03_each_uploader_authorizes_only_own_old_photo(self):
        self.test_G03_late_member_each_uploader_expansion_and_revoke_history()

    def test_H04_receipt_failure_rolls_back_photo_blob_sequence_and_request(self):
        aid=self.create();before=self.png_counts()
        with closing(self.http.gateway.connection()) as db:before_seq=db.execute('SELECT seq FROM album_clock WHERE id=1').fetchone()[0]
        factory=self.http.gateway.connection
        class Fault:
            def __init__(self,db):self.db=db
            def __enter__(self):self.db.__enter__();return self
            def __exit__(self,*a):return self.db.__exit__(*a)
            def close(self):return self.db.close()
            def execute(self,sql,*a):
                if sql.startswith('INSERT INTO album_requests'):raise sqlite3.OperationalError('OWNED_R3_RECEIPT_COMMIT_FAULT')
                return self.db.execute(sql,*a)
        with patch.object(self.http.gateway,'connection',side_effect=lambda:Fault(factory())):self.assertEqual(self.upload(aid,rid='FIC-R3-LEDGER-FAIL')[0],503)
        self.assertEqual(self.png_counts(),before)
        with closing(self.http.gateway.connection()) as db:self.assertEqual(db.execute('SELECT seq FROM album_clock WHERE id=1').fetchone()[0],before_seq)
        q=self.request('/api/album/request?request_id=FIC-R3-LEDGER-FAIL',token=self.ta)[1];self.assertEqual(q['code'],'NOT_RECORDED_AT_QUERY');self.assertFalse(q['positive_work_queued']);self.assertEqual(self.upload(aid,rid='FIC-R3-EXPLICIT-AFTER-FAULT')[0],201)

    def test_H05_corrupt_text_hash_metadata_and_matching_digest_bad_png(self):
        aid=self.create();self.join(aid);raw=png();pid=self.upload(aid,raw)[1]['result']['photo_id']
        with closing(self.http.gateway.connection()) as db:blob=dict(db.execute('SELECT * FROM album_media_blobs WHERE photo_id=?',(pid,)).fetchone());photo=dict(db.execute('SELECT * FROM album_photos WHERE id=?',(pid,)).fetchone())
        for bad in ('X'*len(raw),b'X'*len(raw)):
            with closing(self.http.gateway.connection()) as db,db:db.execute('UPDATE album_media_blobs SET original_png=? WHERE photo_id=?',(bad,pid))
            self.assertEqual(self.image(self.ta,aid,pid)[0],404);self.assertEqual(self.image(self.tb,aid,pid)[0],404)
        corrupt=raw[:-1]+bytes([raw[-1]^1]);h=hashlib.sha256(corrupt).hexdigest();spec=json.loads(photo['asset_key'][len(TAG):]);spec[0]=h;key=TAG+json.dumps(spec,separators=(',',':'))
        with closing(self.http.gateway.connection()) as db,db:
            db.execute('UPDATE album_media_blobs SET original_png=?,content_sha256=? WHERE photo_id=?',(corrupt,h,pid));db.execute('UPDATE album_photos SET asset_key=? WHERE id=?',(key,pid))
        with patch('png_subset_service.inspect_png',wraps=inspect_png) as guard:
            self.assertEqual(self.image(self.ta,aid,pid)[0],404);self.assertEqual(self.image(self.tb,aid,pid)[0],404);self.assertEqual(guard.call_count,2)
        with closing(self.http.gateway.connection()) as db,db:
            db.execute('UPDATE album_media_blobs SET original_png=?,content_sha256=?,media_type=? WHERE photo_id=?',(blob['original_png'],blob['content_sha256'],'image/jpeg',pid));db.execute('UPDATE album_photos SET asset_key=? WHERE id=?',(photo['asset_key'],pid))
        self.assertEqual(self.image(self.tb,aid,pid)[0],404)
        with closing(self.http.gateway.connection()) as db,db:db.execute('UPDATE album_media_blobs SET media_type=? WHERE photo_id=?',('image/png',pid))
        self.assert_image(self.tb,aid,pid,raw)

    def test_H06_transparency_dates_including_unsupported_year_still_rejected(self):
        aid=self.create()
        samples=[png(color=4),png(color=6),png(color=0,ancillary=(b'tRNS',b'\0\0')),png(color=0,ancillary=(b'tRNS',b'\1\0'))]
        for year,month,day,second in ((2024,2,29,0),(2026,2,31,0),(10000,1,1,0),(2026,11,15,60)):
            samples.append(png(ancillary=(b'tIME',struct.pack('>HBBBBB',year,month,day,12,30,second))))
        for raw in samples:
            s,r=self.upload(aid,raw);self.assertEqual(s,400,r);self.assertIn(r['result']['code'],('PNG_ALPHA_NOT_SUPPORTED','PNG_ANCILLARY_SEMANTICS_NOT_SUPPORTED','PNG_SUBSET_INVALID'))
        self.assertEqual(self.png_counts()['album_photos'],0);self.assertEqual(self.png_counts()['album_media_blobs'],0)

    def test_H07_live_qualification_loss_denies_without_loading_or_guard(self):
        aid=self.create();self.join(aid);pid=self.upload(aid)[1]['result']['photo_id'];self.assert_image(self.tb,aid,pid,png())
        with closing(self.http.gateway.connection()) as db,db:db.execute("DELETE FROM identity_device_access WHERE owner_id='FIC-U-B'")
        with patch('png_subset_service.inspect_png',side_effect=AssertionError('UNQUALIFIED_MUST_NOT_REACH_GUARD')):
            self.assertEqual(self.image(self.tb,aid,pid)[0],403);self.assertEqual(self.upload(aid,t=self.tb)[0],403)

    def test_H08_old_profile_rejected_before_core_write_and_no_gateway_loaded(self):
        old=json.loads((ROOT/'references/R22-PNG-PROFILE.json').read_text(encoding='utf-8'));kw=self.kwargs();kw['png_profile']=old;target=self.db.parent/'FIC-rejected-before-create.sqlite'
        with self.assertRaisesRegex(ValueError,'EXACT_EXPLICIT'):server(target,**kw)
        self.assertFalse(target.exists());self.stop()
        try:
            with closing(sqlite3.connect(self.db)) as db,db:db.execute('UPDATE png_subset_profile SET fingerprint=? WHERE id=1',(digest(old),))
            before=(self.db.read_bytes(),self.db.stat().st_mtime_ns)
            with self.assertRaisesRegex(ValueError,'PNG_PROFILE_CHANGED'):server(self.db,**self.kwargs())
            self.assertEqual((self.db.read_bytes(),self.db.stat().st_mtime_ns),before)
        finally:
            with closing(sqlite3.connect(self.db)) as db,db:db.execute('UPDATE png_subset_profile SET fingerprint=? WHERE id=1',(digest(PROFILE),))
            self.start()
        self.assertFalse(any(n.endswith('fixture_gateway') or n.endswith('transaction_hooks') for n in sys.modules));self.assertNotIn('vendor.a06_png_r2.png_guard',sys.modules)

    def test_H09_busy_photo_revoke_journal_denies_and_survives_restart(self):
        self.test_G10_busy_live_revoke_journal_survives_restart()

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);a=ap.parse_args();out=Path(a.out).resolve();assert not out.exists() and out!=ROOT and ROOT not in out.parents;out.mkdir(parents=True)
    names=[n for n in dir(R3IntegrationTests) if n.startswith('test_H')];r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(R3IntegrationTests(n) for n in names));loaded={}
    for module in list(sys.modules.values()):
        value=getattr(module,'__file__',None)
        if value:
            path=Path(value).resolve()
            if path.is_file() and ROOT in path.parents:loaded[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),case_results=[dict(name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,loaded_source_hashes=loaded,guard_sha256=GUARD_SHA,guard_revision='A06_R3',format_policy=SEMANTIC,FixtureGateway_or_transaction_hooks_used=False,client_tests_repeated=False,upstream_specialist_tests_repeated=False,unified_independent_QA='PENDING',native_browser=False)
    (out/'r3-integration-http-receipt.json').write_bytes((json.dumps(report,indent=2)+'\n').encode())
    if r.failures or r.errors:(out/'failure-traces.txt').write_bytes(('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors)).encode())
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles','case_results','loaded_source_hashes')}));raise SystemExit(0 if r.wasSuccessful() else 1)
