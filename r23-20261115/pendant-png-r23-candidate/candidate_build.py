"""Generate the optional integration candidate; compare every canonical event output."""
from pathlib import Path
import hashlib,json
from integration_candidate import IntegrationCandidate,REVISION
from scenarios import all_scenarios
ROOT=Path(__file__).resolve().parent

def candidate():
    stories=[];checked=0;offline=0
    for baseline in all_scenarios():
        c=IntegrationCandidate();frames=[]
        for expected in baseline['trace']:
            row=c.dispatch(expected['event'])
            assert row==expected,'Candidate changed canonical output'
            frames.append(dict(seq=row['seq'],code=row['code'],kind=row['event']['kind'],
                actor=row['event']['actor'],view=c.projection()))
            checked+=1
        assert c.snapshot()==baseline['final']
        offline+=sum(x['offline_cloud_check'] for x in c.audit)
        stories.append(dict(name=baseline['name'],title=baseline['title'],frames=frames,
                            audit=c.audit,baseline_output_match='PASS'))
    css=(ROOT/'references/a08-ui/style.css').read_bytes()
    if any(x in css.lower() for x in (b'url(',b'@import')):raise ValueError('External CSS resources not allowed')
    report=dict(scope='SYNTHETIC_ONLY',revision=REVISION,scenarios=len(stories),
        canonical_frames_compared=checked,canonical_output_equivalence='PASS',
        a06_offline_cloud_checks=offline,a06_role='OBSERVE_ONLY_NOT_AUTHORITY',
        a08_runtime_reuse='STYLE.CSS_ONLY',a08_css_sha256=hashlib.sha256(css).hexdigest(),
        a08_original_app_handlers='NOT_INTEGRATED',browser_visual='NOT_EXECUTED',
        code_fingerprints={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in (
            'core.py','integration_candidate.py','candidate_build.py','candidate-template.html',
            'vendor/a06_boundary/adapter.py','references/a08-ui/style.css')},stories=stories)
    (ROOT/'evidence/integration-candidate.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    template=(ROOT/'candidate-template.html').read_text(encoding='utf-8')
    encoded=json.dumps(stories,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    assert template.count('__A08_CSS__')==template.count('__CANDIDATE_DATA__')==1
    html=template.replace('__A08_CSS__',css.decode('utf-8')).replace('__CANDIDATE_DATA__',encoded)
    (ROOT/'candidate.html').write_text(html,encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='stories'},ensure_ascii=False))
    return report
