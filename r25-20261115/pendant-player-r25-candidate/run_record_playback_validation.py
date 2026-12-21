"""Capture finalization stderr as well as full-player targeted result."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    if out.exists():raise ValueError('NEW_OWN_OUTPUT_REQUIRED')
    r=subprocess.run([sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'portable_record_playback.py'),'--out',str(out)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if not out.exists():out.mkdir(parents=True)
    (out/'driver.stdout.txt').write_bytes(r.stdout.encode());(out/'driver.stderr.txt').write_bytes(r.stderr.encode());body=json.loads((out/'result.json').read_text(encoding='utf-8')) if (out/'result.json').is_file() else {'status':'NO_RESULT'}
    clean='ResourceWarning' not in r.stderr and 'Exception ignored' not in r.stderr
    report=dict(status='PASS' if r.returncode==0 and body['status']=='PASS' and clean else 'FAIL',driver_exit_code=r.returncode,strict_parent_stderr_clean=clean,driver_source_sha256=hashlib.sha256((ROOT/'portable_record_playback.py').read_bytes()).hexdigest(),scenario_count=body.get('scenario_count'),check_count=body.get('check_count'),actual_HTTP=body.get('actual_HTTP'),error=body.get('error'),real_audio_or_hardware=False,prior_suites_rerun=False)
    (out/'strict-run.json').write_bytes((json.dumps(report,indent=2)+'\n').encode());print(json.dumps(report));raise SystemExit(0 if report['status']=='PASS' else 1)
