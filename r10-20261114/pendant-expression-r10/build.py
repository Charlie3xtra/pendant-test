"""Build a self-contained trace viewer and verifiable local ZIP; no remote I/O."""
from pathlib import Path
import hashlib, json, zipfile
ROOT=Path(__file__).resolve().parent
ZIP=ROOT.parent/'pendant-expression-r10.zip'

def sha(data): return hashlib.sha256(data).hexdigest()
def files():
    return sorted((p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts
                   and p.suffix!='.pyc' and p.name!='SHA256SUMS.txt'),key=lambda p:p.relative_to(ROOT).as_posix())

def source_audit():
    rows=json.loads((ROOT/'evidence/source-manifest.json').read_text(encoding='utf-8'))
    report=[]
    for r in rows:
        copied=sha((ROOT/r['copy']).read_bytes())
        assert copied==r['sha256'], 'Copied reference changed: '+r['copy']
        src=Path(r['source'])
        original=sha(src.read_bytes()) if src.exists() else None
        assert original is None or original==r['sha256'] or r.get('allow_upstream_changes'), 'Original source changed: '+r['source']
        report.append(dict(copy=r['copy'],copy_matches=True,
                           original_status=('UNCHANGED' if original==r['sha256'] else 'UPSTREAM_DIFFERS_PINNED_COPY_VERIFIED') if original else 'NOT_PRESENT_ON_THIS_MACHINE'))
    return report

def verify():
    sums={}
    for line in (ROOT/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        value,name=line.split('  ',1); sums[name]=value
    current={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in files()}
    assert sums==current,'Directory differs from SHA256SUMS.txt'
    with zipfile.ZipFile(ZIP) as z:
        assert z.testzip() is None,'ZIP CRC failure'
        expected=set(current)|{'SHA256SUMS.txt'}
        assert set(z.namelist())==expected,'ZIP member mismatch'
        for name in expected:
            assert z.read(name)==(ROOT/name).read_bytes(),'ZIP byte mismatch: '+name
    report=dict(scope='SYNTHETIC_ONLY',archive=str(ZIP),sha256=sha(ZIP.read_bytes()),
                entries=len(expected),crc='PASS',archive_directory_byte_comparison='PASS',
                directory_manifest='PASS',source_audit=source_audit(),remote_backup=False)
    print(json.dumps({k:v for k,v in report.items() if k!='source_audit'},ensure_ascii=False))
    return report

def build():
    # Fail before packaging if a reference was changed or any scenario regresses.
    source_audit()
    from scenarios import all_scenarios
    actual=all_scenarios()
    recorded=json.loads((ROOT/'evidence/scenario-traces.json').read_text(encoding='utf-8'))
    assert actual==recorded,'Recorded traces differ; run scenarios first'
    tests=json.loads((ROOT/'evidence/test-results.json').read_text(encoding='utf-8'))
    assert tests['passed'] and tests['failures']==0 and tests['errors']==0,'Tests must pass first'
    assert tests.get('revision')=='freehand-expression-r10' and tests.get('source_stable_during_tests'),'Current r10 run required; copied historical results do not qualify'
    for name,value in tests['runtime_code_sha256'].items():assert sha((ROOT/name).read_bytes())==value,'Runtime changed after tests: '+name
    lock=json.loads((ROOT/'evidence/r10-editor-lock.json').read_text(encoding='utf-8'))
    assert sha((ROOT/'friend-editor-core.js').read_bytes())==lock['source_hashes']['editor-core.js']
    body=(ROOT/'references/a08-editor/editor-ui.js').read_bytes();prefix=lock['ui_adapter']['prefix_bytes']
    assert (ROOT/'friend-editor-ui.js').read_bytes()[prefix:prefix+len(body)]==body,'Original A08 UI body changed'
    assert sha(body)==lock['source_hashes']['editor-ui.js']
    integration=json.loads((ROOT/'evidence/integration-candidate.json').read_text(encoding='utf-8'))
    assert integration['canonical_output_equivalence']=='PASS'
    for name,value in integration['code_fingerprints'].items():
        assert sha((ROOT/name).read_bytes())==value,'Integration source changed; run integration first: '+name
    template=(ROOT/'demo-template.html').read_text(encoding='utf-8')
    encoded=json.dumps(recorded,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    assert template.count('__TRACE_DATA__')==1
    (ROOT/'demo.html').write_text(template.replace('__TRACE_DATA__',encoded),encoding='utf-8')
    status=json.loads((ROOT/'INTERFACE-STATUS.json').read_text(encoding='utf-8'))
    status['status']='RUNNABLE_UNIFIED_SCENARIOS_AND_TESTS_PASS'
    status['test_count']=tests['tests']; status['scenarios']=len(recorded)
    status['event_count']=sum(r['event_count'] for r in recorded)
    (ROOT/'INTERFACE-STATUS.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'SHA256SUMS.txt').write_text(''.join(sha(p.read_bytes())+'  '+p.relative_to(ROOT).as_posix()+'\n' for p in files()),encoding='utf-8')
    with zipfile.ZipFile(ZIP,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in files()+[ROOT/'SHA256SUMS.txt']:
            info=zipfile.ZipInfo(p.relative_to(ROOT).as_posix(),date_time=(2026,11,14,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,p.read_bytes())
    report=verify()
    (ROOT.parent/'package-verification-r10.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT.parent/'pendant-expression-r10.zip.sha256').write_text(report['sha256']+'  '+ZIP.name+'\n',encoding='utf-8')
