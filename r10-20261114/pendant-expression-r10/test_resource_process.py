import json,subprocess,sys,unittest,uuid
from pathlib import Path

class ResourceProcessTests(unittest.TestCase):
    def test_r10_dynamic_resource_actual_process_restart_and_cloud_nearby_separation(self):
        root=Path(__file__).resolve().parent;out=root.parents[1]/'work'/('r10-process-'+uuid.uuid4().hex)
        run=subprocess.run([sys.executable,'-B',str(root/'portable_freehand_contract.py'),'--out',str(out)],capture_output=True,text=True,encoding='utf-8',timeout=45)
        self.assertEqual(run.returncode,0,run.stdout+'\n'+run.stderr);receipt=json.loads((out/'contract-receipt.json').read_text(encoding='utf-8'));self.assertEqual(receipt['result'],'PASS');self.assertEqual(len(receipt['processes']),2);self.assertNotEqual(receipt['processes'][0]['pid'],receipt['processes'][1]['pid'])
        result=dict(result='PASS',checks=receipt['checks'],processes=receipt['processes'],scope='ACTUAL_OWNED_LOOPBACK_HTTP_DISTINCT_OS_PROCESSES',runtime_source_hashes={n:h for n,h in receipt['source_hashes'].items() if n in ('resource_expression.py','resource_expression_service.py','expression_model.py','nearby_expression_service.py')},full_raw_receipt=str(out/'contract-receipt.json'),browser='NOT_EXECUTED',radio='NOT_EXECUTED',production='NOT_CONNECTED')
        (root/'evidence/resource-process-r10.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
