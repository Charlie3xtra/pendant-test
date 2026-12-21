"""One bounded evidence trace, not another full test suite or new coverage count."""
from pathlib import Path
import argparse,json,sys
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from portable_record_playback import PlayerProbe

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    if out.exists():raise ValueError('NEW_TRACE_OUTPUT_REQUIRED')
    out.mkdir(parents=True);q=PlayerProbe(out);rows=[];error=None
    try:
        q.start(out/'FIC-trace-service');ta=q.login('FIC-U-A')
        def step(kind,**values):
            code,data,body=q.event(ta,kind,**values);rows.append(dict(step=len(rows)+1,input=body,http_status=code,response=data));q.check(code==200,'TRACE_EVENT_'+kind);return data['result']['state']
        step('place',tag='FIC-TAG-A-01',media_mode='LOCAL');started=step('advance',ms=40);play_id=started['playback']['play_id'];progress=step('advance',ms=125)
        q.check(progress['output']['cursor_frames']==1000,'TRACE_PCM_FRAME_PROGRESS')
        removed=step('remove');q.check(not removed['output']['active'] and removed['output']['retained_PCM_bytes']==0,'TRACE_REMOVE_RELEASES_PCM')
        waiting=step('bt_enable',explicit=True);step('bt_connect',connection_id='FIC-BT-TRACE-1',wait_token=waiting['wait_token']);step('bt_audio',connection_id='FIC-BT-TRACE-1',playing=True)
        bt=step('place',tag='FIC-TAG-A-11',media_mode='LOCAL');q.check(bt['bt_playing_simulated'] and bt['rotation_simulated'] and bt['display']['track_id'] is None,'TRACE_BT_PRIORITY_HIDDEN_RECORD_ROTATES')
        step('media_failure',reference_id=play_id,reason='MEDIA');bt=step('remove');q.check(bt['bt_playing_simulated'] and bt['bt_interruptions']==0,'TRACE_RECORD_EVENTS_DO_NOT_STOP_BT')
        step('bt_audio',connection_id='FIC-BT-TRACE-1',playing=False);idle=step('place',tag='FIC-TAG-A-02',media_mode='LOCAL');q.check(idle['status']=='BT_CONNECTED_IDLE' and idle['playback'] is None,'TRACE_BT_IDLE_PRIORITY')
    except BaseException as e:error=type(e).__name__+': '+str(e)
    finally:
        if q.current:
            try:q.stop()
            except BaseException as e:error=(error or '')+'; cleanup '+type(e).__name__+': '+str(e)
    (out/'event-trace.json').write_bytes((json.dumps(dict(scope='SYNTHETIC_EVENT_AND_PCM_EVIDENCE_NOT_NEW_COVERAGE',bearer_or_password_included=False,events=rows),ensure_ascii=False,indent=2)+'\n').encode())
    summary=dict(status='PASS' if error is None else 'FAIL',error=error,trace_steps=len(rows),actual_HTTP=q.http,normal_service_lifecycles=len(q.children),new_coverage_groups=0,cleanup=[c.get('cleanup') for c in q.children],checks=q.checks)
    (out/'trace-result.json').write_bytes((json.dumps(summary,indent=2)+'\n').encode());print(json.dumps({k:v for k,v in summary.items() if k not in ('checks','cleanup')}));return 0 if error is None else 1
if __name__=='__main__':raise SystemExit(main())
