"""Unified /api/event contract probes. Own ephemeral HTTP and fictional DBs only."""
import argparse,datetime,hashlib,json,sqlite3,sys,time,traceback,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent;QA=HERE/'qa/outputs/blackbox-qa-v5'
sys.dont_write_bytecode=True;sys.path.insert(0,str(QA))
import http_qa,error_qa

def commit_busy(f):
    f.ready();p=f.preview('FIC-CONTRACT-COMMIT');reader=sqlite3.connect(f.db,timeout=1)
    try:
        mode=reader.execute('PRAGMA journal_mode').fetchone()[0]
        if mode!='delete':raise AssertionError('This rollback-journal probe needs the actual default DELETE mode; not changing it')
        reader.execute('BEGIN');reader.execute('SELECT * FROM devices').fetchall()
        result=error_qa.raw(f,error_qa.encoded('message_confirm',input='physical_button',**{k:p[k] for k in ('proposal_id','revision','digest','challenge')}))
        assert result['status']==503,result
    finally:reader.rollback();reader.close()
    f.send('clock');assert f.counts()==(0,0,0)
    assert f.send('message_query',domain='local_sqlite',proposal_id=p['proposal_id'])['code']=='NOT_SUBMITTED'
    first=f.confirm(p);assert first['code']=='COMMITTED_SIMULATED';assert f.confirm(p)['payload']['message_id']==first['payload']['message_id']
    assert f.counts()==(1,0,0)
    return dict(journal_mode=mode,busy=result,after_unrelated_event=(0,0,0),after_explicit_retry=f.counts())

def crash(kind):
    def run(f):
        f.ready();p=f.preview('FIC-CONTRACT-CRASH');lock=sqlite3.connect(f.db,timeout=1)
        actor=http_qa.B if kind=='local_friends' else http_qa.A
        fields={'network':dict(online=False),'local_friends':dict(enabled=False),'authority_revoke':dict(peer=http_qa.B),'message_cancel':dict(proposal_id=p['proposal_id'])}[kind]
        try:
            lock.execute('BEGIN IMMEDIATE')
            result=error_qa.raw(f,error_qa.encoded(kind,'local_sqlite' if kind=='message_cancel' else 'unified_simulation',actor,**fields));assert result['status']==503,result
            pid=f.pid;f.process.kill();f.process.wait(timeout=3);f.stop();f.start();assert pid!=f.pid
            held=f.state();assert held['safety']['pending_reconciliation'];assert not held['state']['devices'][http_qa.A]['online']
        finally:lock.rollback();lock.close()
        f.ready()
        if kind=='local_friends':
            assert not f.state()['state']['devices'][http_qa.B]['local_friends'];f.send('local_friends',http_qa.B,enabled=True)
        confirmation=f.confirm(p);assert confirmation['code']!='COMMITTED_SIMULATED';assert f.counts()==(0,0,0)
        if kind=='authority_revoke':assert not f.state()['state']['authority']['message']
        if kind=='message_cancel':assert f.state()['backend']['proposals'][0]['state']=='CANCELLED'
        return dict(busy=result,old_confirmation=confirmation['code'],counts=f.counts(),abrupt_process_restart=True)
    return run

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--target',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    target=args.target.resolve();out=args.out.resolve()
    assert target.is_dir() and (target/'local_interactive.py').is_file()
    assert not out.exists() and not out.is_relative_to(target),'Use a new evidence directory outside the source target'
    assert not target.is_relative_to(http_qa.SCRATCH.resolve()),'Sources cannot be in writable fixture scratch'
    out.mkdir(parents=True);http_qa.SCRATCH.mkdir(parents=True,exist_ok=True)
    (http_qa.SCRATCH/'FIC-provision.json').write_bytes((HERE/'FIC-provision.json').read_bytes())
    names=('core.py','local_interactive.py','store_compat.py','safety_state.py','interactive-interface.json','interactive-client.js','vendor/a06_localhttp/service.py')
    hashes=lambda:{n:hashlib.sha256((target/n).read_bytes()).hexdigest() for n in names}
    before=hashes();rows=[];lines=[]
    cases=http_qa.CASES+error_qa.CASES+[('C01','COMMIT busy rollback and no deferred send',commit_busy)]+[(f'C{index:02d}',kind+' durable intent under actual process crash',crash(kind)) for index,kind in enumerate(('network','local_friends','authority_revoke','message_cancel'),2)]
    for ident,title,fn in cases:
        f=None;detail={};start=time.monotonic()
        try:
            f=http_qa.Fixture(target,'contract-'+uuid.uuid4().hex+'-'+ident);detail=fn(f);status='PASS_LOCAL_SYNTHETIC_CONTRACT';reason='Assertions satisfied'
        except Exception as exc:status='FAIL';reason=repr(exc);detail=getattr(exc,'detail',{})
        finally:
            if f:f.stop()
        rows.append(dict(id=ident,title=title,status=status,reason=reason,detail=detail,elapsed_seconds=time.monotonic()-start,calls=f.calls if f else [],process_lifecycles=f.restarts if f else [],db=str(f.db) if f else None))
        line=ident+' '+status+' '+reason;print(line,flush=True);lines.append(line)
    after=hashes();passed=all(r['status'].startswith('PASS') for r in rows) and before==after
    report=dict(scope='SYNTHETIC_ONLY',target=str(target),source_hashes_before=before,source_hashes_after=after,source_stable=before==after,result='PASS' if passed else 'FAIL',tests=len(rows),results=rows,captured_at=datetime.datetime.now().astimezone().isoformat(),network='ONLY_OWN_EPHEMERAL_127_0_0_1',production_and_cross_endpoint_acceptance='NOT_VERIFIED',independent_reviewer_acceptance='PENDING_EXTERNAL_QA')
    (out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');(out/'run.log').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if passed else 1
if __name__=='__main__':raise SystemExit(main())
