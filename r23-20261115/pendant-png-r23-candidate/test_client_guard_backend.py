"""Focused regressions for the changed time floor and affected client adapter."""
from pathlib import Path
from unittest.mock import patch
import argparse,json,sys,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_png_subset_http import PNGHTTPTests
from test_contacts_http import ContactHTTPTests
from png_subset_service import server

class GuardBackendTests(PNGHTTPTests):
    def test_F01_invalid_floor_fails_closed_and_startup_does_not_touch_core(self):
        pair=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'));h=self.open_video(pair);floor=self.db.parent/'FIC-video-root/.time-floor.json';old=floor.read_bytes();counts=self.counts()
        try:
            floor.write_bytes(b'{bad floor')
            self.assertEqual(self.frame(self.tb,h)[0],503);self.assertEqual(self.pv(self.tb,'video.open',dict(pair_id=pair),'FIC-FLOOR-BAD')[0],503);self.assertEqual(self.counts(),counts)
            before=self.db.read_bytes()
            with self.assertRaises(ValueError):server(self.db,**self.kwargs())
            self.assertEqual(self.db.read_bytes(),before)
        finally:floor.write_bytes(old)
        self.assertEqual(self.query(self.tb,'FIC-FLOOR-BAD')[1]['code'],'NOT_RECORDED_AT_QUERY');self.assertEqual(self.frame(self.tb,h)[0],200)

    def test_F02_floor_publish_failure_never_commits_a_new_grant(self):
        pair=self.pair();self.pv(self.tb,'video.choose',dict(pair_id=pair,choice='SKIP'));before=self.counts();self.clock[0]+=1
        with patch('video_sqlite_repository.os.replace',side_effect=OSError('OWNED_FLOOR_REPLACE_FAILURE')):self.assertEqual(self.pv(self.tb,'video.open',dict(pair_id=pair),'FIC-FLOOR-IO')[0],503)
        self.assertEqual(self.counts(),before);self.assertEqual(self.query(self.tb,'FIC-FLOOR-IO')[1]['code'],'NOT_RECORDED_AT_QUERY');h=self.open_video(pair);self.assertEqual(self.frame(self.tb,h)[0],200)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);a=ap.parse_args();out=Path(a.out).resolve();assert not out.exists() and out!=ROOT and ROOT not in out.parents;out.mkdir(parents=True)
    prefixes=('F01','F02','W04','W07','W10');names=[n for n in dir(GuardBackendTests) if any(n.startswith('test_'+s) for s in prefixes)];r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(GuardBackendTests(n) for n in names));report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),case_results=[dict(name=n,passed=not any(t._testMethodName==n for t,_ in r.failures+r.errors)) for n in names],actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,scope='FLOOR_FAULTS_PLUS_AFFECTED_SQL_ATOMIC_BUSY_AND_CLIENT_REGRESSIONS',native_browser=False)
    (out/'backend-guard-receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n\n'.join(str(t)+'\n'+trace for t,trace in r.failures+r.errors),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles','case_results')}));raise SystemExit(0 if r.wasSuccessful() else 1)
