import json,subprocess,sys,unittest,uuid
from pathlib import Path

class IdentityProcessTests(unittest.TestCase):
    def test_r11_node_free_account_service_contract_and_distinct_process_restart(self):
        root=Path(__file__).resolve().parent;out=root.parents[1]/'work'/('r11-identity-process-'+uuid.uuid4().hex);run=subprocess.run([sys.executable,'-B',str(root/'portable_identity_contract.py'),'--out',str(out)],capture_output=True,text=True,encoding='utf-8',timeout=50)
        self.assertEqual(run.returncode,0,run.stdout+'\n'+run.stderr);r=json.loads((out/'contract-receipt.json').read_text(encoding='utf-8'));self.assertEqual(r['result'],'PASS');self.assertEqual(len(r['processes']),2);self.assertNotEqual(r['processes'][0]['pid'],r['processes'][1]['pid']);self.assertTrue(all(x['passed'] for x in r['checks']))
        report=dict(result='PASS',checks=r['checks'],processes=r['processes'],configuration=r['configuration'],full_tokens_or_passwords_recorded=False,source_hashes={n:h for n,h in r['source_hashes'].items() if n in ('identity_service.py','account_device_service.py','account_process_fixture.py','portable_identity_contract.py')},full_raw_receipt=str(out/'contract-receipt.json'),scope='ACTUAL_OWNED_LOOPBACK_DISTINCT_PROCESSES_NOT_PRODUCTION')
        (root/'evidence/r11-identity-process.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
