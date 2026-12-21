"""Bounded best-effort cleanup of saved Popen objects and protected reporting."""
import json,threading
def bounded(stage,action,timeout,record):
    box={}
    def perform():
        try:box['value']=action()
        except BaseException as e:box['error']=dict(stage=stage,type=type(e).__name__)
    worker=threading.Thread(target=perform,name='FIC-close-'+stage,daemon=True)
    try:
        worker.start();worker.join(timeout)
        if worker.is_alive():error=dict(stage=stage,type='OWNED_ACTION_TIMEOUT',timeout=timeout)
        else:error=box.get('error')
    except BaseException as e:error=dict(stage=stage,type=type(e).__name__)
    record['attempts'].append(dict(stage=stage,ok=error is None))
    if error:record['errors'].append(error)
    return error is None,box.get('value')
def cleanup_owned(proc,reader=None,stderr_sink=None,*,send_stop=True,graceful_wait=15,fallback_wait=5,join_timeout=3,close_timeout=1):
    record=dict(pid=getattr(proc,'pid',None),attempts=[],errors=[],unreaped=False,reader_alive=False)
    ok,code=bounded('initial_poll',proc.poll,close_timeout,record)
    if not ok or code is None:
        if send_stop and getattr(proc,'stdin',None) is not None:
            def stop():
                pipe=proc.stdin;pipe.write('STOP\n' if getattr(pipe,'encoding',None) else b'STOP\n');pipe.flush()
            bounded('STOP_write_flush',stop,close_timeout,record)
        waited,_=bounded('graceful_wait',lambda:proc.wait(timeout=graceful_wait),graceful_wait+.1,record)
        ok,code=bounded('poll_after_graceful',proc.poll,close_timeout,record)
        if not waited or not ok or code is None:
            bounded('terminate',proc.terminate,close_timeout,record);bounded('fallback_wait',lambda:proc.wait(timeout=fallback_wait),fallback_wait+.1,record)
    if reader is not None:bounded('reader_join_before_close',lambda:reader.join(join_timeout),join_timeout+.1,record)
    seen=set()
    for label,pipe in [('stdin',getattr(proc,'stdin',None)),('stdout',getattr(proc,'stdout',None)),('stderr',getattr(proc,'stderr',None)),('stderr_sink',stderr_sink)]:
        if pipe is None or id(pipe) in seen:continue
        seen.add(id(pipe));bounded(label+'_close',pipe.close,close_timeout,record)
    if reader is not None:
        bounded('reader_join_after_close',lambda:reader.join(.1),.2,record)
        ok,alive=bounded('reader_observe',reader.is_alive,close_timeout,record);record['reader_alive']=not ok or bool(alive)
        if record['reader_alive']:record['errors'].append(dict(stage='reader_final',type='READER_STILL_ALIVE'))
    ok,code=bounded('final_poll',proc.poll,close_timeout,record);record['exit_code']=code;record['unreaped']=not ok or code is None
    if record['unreaped']:record['errors'].append(dict(stage='process_final',type='OWNED_PROCESS_NOT_REAPED'))
    return record
def atomic_write(path,data):
    temp=path.with_name(path.name+'.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)

def close_stderr_sink(sink,*,close_timeout=1):
    """The opener owns this file even when no Popen object was acquired."""
    record=dict(resource='app.stderr_sink',attempts=[],errors=[],closed=False)
    bounded('stderr_sink_close_independent_of_Popen',sink.close,close_timeout,record)
    ok,value=bounded('stderr_sink_closed_observation',lambda:sink.closed,close_timeout,record)
    record['closed']=ok and value is True
    if not record['closed']:record['errors'].append(dict(stage='stderr_sink_final',type='STDERR_SINK_NOT_CLOSED'))
    return record
def finalize_report(path,report,cleanup,enrich,*,writer=atomic_write,emergency_writer=atomic_write):
    """Persist a FAIL checkpoint before cleanup and a final report after it.

    Cleanup/code exceptions are contained. Primary write failure gets a separate
    minimal emergency file; total filesystem failure cannot promise disk bytes.
    """
    report.setdefault('finalization_errors',[]);report.setdefault('report_write_errors',[]);report.setdefault('report_paths',[])
    def save(data):
        try:writer(path,data);report['report_paths'].append(str(path));return
        except BaseException as e:report['report_write_errors'].append(dict(stage=data.get('finalization_phase'),type=type(e).__name__,target=str(path)));report['result']='FAIL_REPORT_WRITE'
        emergency=path.with_name(path.stem+'.emergency.json');minimal=dict(result='FAIL_REPORT_WRITE',finalization_phase=data.get('finalization_phase'),error=data.get('error') if isinstance(data.get('error'),str) else None,finalization_errors=report['finalization_errors'],report_write_errors=report['report_write_errors'])
        try:emergency_writer(emergency,minimal);report['report_paths'].append(str(emergency))
        except BaseException as e:report['report_write_errors'].append(dict(stage='emergency_write',type=type(e).__name__,target=str(emergency)))
    checkpoint=dict(report);checkpoint.update(result='FAIL_PENDING_FINALIZATION',provisional_result=report.get('result'),finalization_phase='before_cleanup');save(checkpoint)
    try:
        try:cleanup()
        except BaseException as e:report['finalization_errors'].append(dict(stage='cleanup_callback',type=type(e).__name__));report['result']='FAIL_CLEANUP'
        try:enrich()
        except BaseException as e:report['finalization_errors'].append(dict(stage='enrich_callback',type=type(e).__name__));report['result']='FAIL_ENRICH'
    finally:
        if report.get('result')=='RUNNING':report['result']='FAIL_INCOMPLETE'
        if report['finalization_errors'] or report['report_write_errors']:report['result']='FAIL_FINALIZATION'
        report['finalization_phase']='final';save(report)
    return report
