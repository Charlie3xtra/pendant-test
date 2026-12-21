"""Run the integration driver once; capture interpreter-finalization warnings too."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    if out.exists():raise ValueError('NEW_OWN_OUTPUT_DIRECTORY_REQUIRED')
    result=subprocess.run([sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'portable_record_mapping_slice.py'),'--out',str(out)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if not out.exists():out.mkdir(parents=True)
    (out/'driver.stdout.txt').write_bytes(result.stdout.encode());(out/'driver.stderr.txt').write_bytes(result.stderr.encode())
    body=json.loads((out/'result.json').read_text(encoding='utf-8')) if (out/'result.json').is_file() else {'status':'NO_RESULT'}
    clean='ResourceWarning' not in result.stderr and 'Exception ignored' not in result.stderr
    report=dict(status='PASS' if result.returncode==0 and body['status']=='PASS' and clean else 'FAIL',driver_exit_code=result.returncode,parent_finalization_stderr_clean=clean,driver_source_sha256=hashlib.sha256((ROOT/'portable_record_mapping_slice.py').read_bytes()).hexdigest(),scenario_count=body.get('scenario_count'),check_count=body.get('check_count'),actual_HTTP=body.get('actual_HTTP'),new_test_groups_added=False)
    (out/'strict-run.json').write_bytes((json.dumps(report,indent=2)+'\n').encode());print(json.dumps(report));raise SystemExit(0 if report['status']=='PASS' else 1)
