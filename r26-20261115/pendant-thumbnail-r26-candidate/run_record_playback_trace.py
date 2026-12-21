from pathlib import Path
import argparse,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    if out.exists():raise ValueError('NEW_TRACE_OUTPUT_REQUIRED')
    r=subprocess.run([sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'record_playback_trace.py'),'--out',str(out)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if not out.exists():out.mkdir(parents=True)
    (out/'driver.stdout.txt').write_bytes(r.stdout.encode());(out/'driver.stderr.txt').write_bytes(r.stderr.encode());body=json.loads((out/'trace-result.json').read_text(encoding='utf-8')) if (out/'trace-result.json').is_file() else {'status':'NO_RESULT'}
    clean='ResourceWarning' not in r.stderr and 'Exception ignored' not in r.stderr
    report=dict(status='PASS' if r.returncode==0 and body['status']=='PASS' and clean else 'FAIL',strict_parent_stderr_clean=clean,trace_steps=body.get('trace_steps'),actual_HTTP=body.get('actual_HTTP'),new_coverage_groups=0)
    (out/'strict-trace.json').write_bytes((json.dumps(report,indent=2)+'\n').encode());print(json.dumps(report));raise SystemExit(0 if report['status']=='PASS' else 1)
