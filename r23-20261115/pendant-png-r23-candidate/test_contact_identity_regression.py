"""Existing identity regression expectations on the new ContactGateway/Store."""
from pathlib import Path
import argparse,json,sys,threading,unittest
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from test_identity_http import IdentityHTTPTests
from test_contacts_http import ContactHTTPTests

class ContactIdentityRegression(IdentityHTTPTests):
    start=ContactHTTPTests.start
    stop=ContactHTTPTests.stop

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out).resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('new output outside package required')
    out.mkdir(parents=True);r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ContactIdentityRegression));report=dict(result='PASS' if r.wasSuccessful() else 'FAIL',tests=r.testsRun,actual_HTTP=len(ContactHTTPTests.AUDIT),HTTP=ContactHTTPTests.AUDIT,lifecycles=ContactHTTPTests.LIFECYCLES,errors=len(r.errors),failures=len(r.failures),scope='UNCHANGED_IDENTITY_EXPECTATIONS_ON_CONTACT_GATEWAY')
    (out/'identity-on-contact-receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    if r.failures or r.errors:(out/'failure-traces.txt').write_text('\n'.join(trace for t,trace in r.failures+r.errors),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('HTTP','lifecycles')}));raise SystemExit(0 if r.wasSuccessful() else 1)
