"""Targeted full-player checks; never real audio/BT/browser, no prior suites."""
from pathlib import Path
from contextlib import closing
import argparse,copy,hashlib,json,sqlite3,subprocess,sys,wave
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from portable_record_mapping_slice import Probe
VERSION='pendant-record-player-http/0.1';S='SYNTHETIC_ONLY'

class PlayerProbe(Probe):
    def start(self,root):
        n=len(self.children)+1;err=open(self.out/f'process-{n}.stderr.txt','wb')
        p=subprocess.Popen([sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'record_playback_process.py'),'--run-root',str(root),'--explicit-r25'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        child=dict(proc=p,stderr=err,n=n,root=str(root));self.children.append(child);self.current=child
        line=p.stdout.readline()
        if not line:raise RuntimeError('r25 startup failed; see owned stderr')
        info=json.loads(line);child['info']=info;self.url=info['url'];return info
    def stop(self):
        child=self.current
        super().stop()
        if child:self.check(child['cleanup']['player_closed'] and child['cleanup']['player_outputs_released'],'FAKE_PLAYER_OUTPUTS_RELEASED')
    def event(self,token,kind,rid=None,**values):
        self.seq+=1;body=dict(scope=S,protocol_version=VERSION,request_id=rid or 'FIC-R25-'+str(self.seq),event=dict(kind=kind,**values))
        return (*self.request('/api/record-player/commands',body,token),body)
    def player(self,token):
        c,d=self.request('/api/record-player/state',token=token);self.check(c==200,'CURRENT_OWN_PLAYER_STATE');return d
    def s(self,token):return self.player(token)['state']
    def catalog(self,token):
        c,d=self.request('/api/record-mapping/state',token=token);self.check(c==200,'CURRENT_CATALOG');return d['catalog']
    def play(self,token,tag,mode='LOCAL'):
        self.event(token,'remove');self.event(token,'place',tag=tag,media_mode=mode);_,d,_=self.event(token,'advance',ms=40)
        self.check(d['result']['state']['playback'] is not None,'SYNTHETIC_CLIP_STARTED');return d['result']['state']

def run(q):
    runroot=q.out/'FIC-service';first=q.start(runroot);ta=q.login('FIC-U-A');tb=q.login('FIC-U-B')
    q.check(q.request('/api/record-player/state')[0]==401,'UNAUTHENTICATED_PLAYER_DENIED')
    a=q.player(ta);b=q.player(tb);q.check(a['friend_id']=='FIC-FRIEND-A' and b['friend_id']=='FIC-FRIEND-B' and a['device_id']=='FIC-D-A' and not a['physical_output'],'OWNER_DEVICE_PLAYER_BINDING')
    _,bad,body=q.event(ta,'place',tag='FIC-TAG-A-01',media_mode='LOCAL',actor='FIC-D-B');q.check(bad.get('error')=='EXACT_PLAYER_EVENT_REQUIRED','ACTOR_INJECTION_REJECTED')
    q.check(not q.s(tb)['presence_simulated'],'OTHER_DEVICE_NOT_MUTATED')
    q.scenarios.append('AUTHENTICATED_DEVICE_PLAYER_ISOLATION')

    _,placed,original=q.event(ta,'place',rid='FIC-R25-PLACE-ORIGINAL',tag='FIC-TAG-A-01',media_mode='LOCAL');s=placed['result']['state'];rid=s['pending_request_id']
    q.check(s['presence_simulated'] and s['rotation_simulated'] and rid and not s['output']['active'],'PLACEMENT_QUEUES_SYNTHETIC_MEDIA')
    _,d,_=q.event(ta,'advance',ms=39);q.check(d['result']['state']['pending_request_id']==rid,'RESOLVE_DELAY_BOUNDARY')
    _,d,_=q.event(ta,'advance',ms=1);s=d['result']['state'];play1=s['playback']['play_id'];q.check(s['status']=='PLAYING_SYNTHETIC_PCM' and s['output']['cursor_frames']==0 and s['playback']['record_id']=='FIC-RECORD-A-01','DESCRIPTOR_TO_REAL_SYNTHETIC_WAV_TO_FAKE_SINK')
    _,d,_=q.event(ta,'advance',ms=125);s=d['result']['state']
    manifest=json.loads((ROOT/'SYNTHETIC-PLAYER-MEDIA.json').read_text(encoding='utf-8'));spec=manifest['assets']['FIC-RESOURCE-A-01-V1']
    with wave.open(str(ROOT/spec['path']),'rb') as f:prefix=f.readframes(1000)
    q.check(s['output']['cursor_frames']==1000 and s['output']['consumed_prefix_sha256']==hashlib.sha256(prefix).hexdigest() and not s['output']['audible_output'],'ACTUAL_PCM_BYTES_CONSUMED_1000_FRAMES')
    q.event(ta,'read_miss');q.event(ta,'repeat_read',tag='FIC-TAG-A-01',placement_id=s['placement_id']);q.event(ta,'place',tag='FIC-TAG-A-01',media_mode='LOCAL')
    q.check(q.s(ta)['output']['starts']==1,'READ_MISS_AND_DUPLICATE_READ_DO_NOT_RESTART')
    _,d,_=q.event(ta,'advance',ms=875);s=d['result']['state'];q.check(s['playback'] is None and s['hold_for_explicit_record'] and s['output']['cursor_frames']==8000 and s['output']['retained_PCM_bytes']==0,'EOF_STOPS_RELEASES_AND_HOLDS')
    q.event(ta,'advance',ms=1000);q.check(q.s(ta)['output']['starts']==1,'NO_AUTO_REPEAT_AFTER_END')
    q.scenarios.append('PLACEMENT_WAV_PCM_PROGRESS_EOF_AND_NO_REPEAT')

    _,d,_=q.event(ta,'replay',explicit=True);old_req=d['result']['state']['pending_request_id'];q.event(ta,'remove');_,d,_=q.event(ta,'media_reply',request_id=old_req)
    q.check(d['result']['code']=='STALE_MEDIA_REPLY_IGNORED' and not d['result']['state']['rotation_simulated'] and not d['result']['state']['output']['active'],'REMOVE_STOPS_AND_LATE_REPLY_CANNOT_START')
    _,d,_=q.event(ta,'place',tag='FIC-TAG-A-02',media_mode='LOCAL');old_req=d['result']['state']['pending_request_id'];q.event(ta,'place',tag='FIC-TAG-A-03',media_mode='LOCAL');_,d,_=q.event(ta,'media_reply',request_id=old_req)
    q.check(d['result']['code']=='STALE_MEDIA_REPLY_IGNORED','OLD_PLACEMENT_MEDIA_IGNORED');_,d,_=q.event(ta,'advance',ms=40);s=d['result']['state'];p3=s['playback']['play_id'];q.check(s['playback']['track_id']=='FIC-TRACK-A-03','NEW_PLACEMENT_PLAYS_CORRECT_STABLE_SLOT')
    _,d,_=q.event(ta,'player_ended',play_id=play1);q.check(d['result']['state']['playback']['play_id']==p3,'LATE_ENDED_EVENT_CANNOT_STOP_NEW_PLAY')
    q.event(ta,'remove');q.check(not q.s(ta)['output']['active'],'PLAYING_REMOVAL_STOPS_IMMEDIATELY')
    q.scenarios.append('REMOVAL_REPLACEMENT_AND_STALE_MEDIA_EVENTS')

    s=q.play(ta,'FIC-TAG-A-04');old_play=s['playback']['play_id'];_,d,_=q.event(ta,'bt_enable',explicit=True);wait=d['result']['state']['wait_token'];deadline=d['result']['state']['deadline_ms'];_,d,_=q.event(ta,'bt_enable',explicit=True)
    q.check(d['result']['state']['deadline_ms']==deadline and d['result']['state']['playback'] is not None,'BT_ENABLE_WAIT_DOES_NOT_INTERRUPT_RECORD_OR_EXTEND_DEADLINE')
    q.event(ta,'bt_connect',connection_id='FIC-BT-R25-1',wait_token=wait);q.event(ta,'bt_audio',connection_id='FIC-BT-R25-1',playing=True)
    for tag in ('FIC-TAG-A-05','FIC-TAG-A-11'):
        q.event(ta,'remove');_,d,_=q.event(ta,'place',tag=tag,media_mode='LOCAL');s=d['result']['state']
        q.check(s['bt_playing_simulated'] and s['rotation_simulated'] and s['playback'] is None and s['pending_request_id'] is None and s['display']==dict(screen='BLUETOOTH',record_id=None,track_id=None,content_id=None,title=None),'BT_UNINTERRUPTED_HIDDEN_RECORD_ROTATION_'+tag)
    _,d,_=q.event(ta,'media_failure',reference_id=old_play,reason='MEDIA');q.check(d['result']['state']['bt_playing_simulated'] and d['result']['state']['bt_interruptions']==0,'RECORD_FAILURE_CANNOT_INTERRUPT_BT')
    q.event(ta,'remove');q.check(q.s(ta)['bt_playing_simulated'],'RECORD_REMOVE_DOES_NOT_STOP_BT')
    q.event(ta,'bt_audio',connection_id='FIC-BT-R25-1',playing=False);q.event(ta,'place',tag='FIC-TAG-A-06',media_mode='LOCAL');q.check(q.s(ta)['status']=='BT_CONNECTED_IDLE' and q.s(ta)['playback'] is None,'BT_CONNECTED_IDLE_STILL_HAS_PRIORITY')
    q.event(ta,'bt_disconnect',connection_id='FIC-STALE-CONNECTION');q.check(q.s(ta)['connection_id']=='FIC-BT-R25-1','STALE_BT_DISCONNECT_IGNORED')
    q.event(ta,'bt_disconnect',connection_id='FIC-BT-R25-1');q.event(ta,'advance',ms=100);q.check(q.s(ta)['playback'] is None and q.s(ta)['hold_for_explicit_record'],'BT_DISCONNECT_NO_AUTO_RECORD_RESUME')
    q.event(ta,'replay',explicit=True);q.event(ta,'advance',ms=40);q.check(q.s(ta)['playback']['track_id']=='FIC-TRACK-A-06','EXPLICIT_REPLAY_AFTER_BT_DISCONNECT')
    q.event(ta,'advance',ms=5000);q.check(not q.s(ta)['bt_enabled_simulated'],'EXPLICIT_EXPERIMENT_BT_WAIT_EXPIRES')
    q.scenarios.append('BT_CONNECTED_IDLE_PLAYING_PRIORITY_HIDDEN_RECORD_AND_ROTATION')

    catalog=q.catalog(ta);other=q.catalog(tb);updated=copy.deepcopy(catalog);updated['revision']+=1;updated['display_order'].reverse();rec=next(r for r in updated['records'] if r['record_id']=='FIC-RECORD-A-09');old_resource=rec['content']['resource_id'];rec['content'].update(content_id='FIC-CONTENT-A-09-R25-V2',resource_id='FIC-RESOURCE-A-09-R25-V2');rec['content_version']+=1;updated['resources']=[r for r in updated['resources'] if r['resource_id']!=old_resource];updated['resources'].append(dict(scope=S,kind='fake_audio_descriptor',resource_id=rec['content']['resource_id'],content_id=rec['content']['content_id']))
    s=q.play(ta,'FIC-TAG-A-07');playing=s['playback']['play_id'];r=q.control(dict(op='player.lab-update',snapshot=updated,expected_revision=catalog['revision']))
    q.check(r.get('error')=='RECORD_BUSY_UPDATE_NOT_QUEUED' and q.catalog(ta)==catalog and q.s(ta)['playback']['play_id']==playing,'IN_PLAY_UPDATE_EXPLICITLY_REJECTED_NO_NEW_POLICY_OR_QUEUE')
    q.event(ta,'stop');q.check(q.control(dict(op='player.lab-update',snapshot=updated,expected_revision=catalog['revision']))['code']=='OWN_CATALOG_UPDATED','STOPPED_EXPLICIT_CATALOG_UPDATE')
    stable=lambda c:{r['record_id']:(r['tag'],r['track_id'],r['role']) for r in c['records']}
    q.check(stable(q.catalog(ta))==stable(catalog) and q.catalog(tb)==other,'ALL_ELEVEN_STABLE_BINDINGS_AND_OTHER_FRIEND_UNCHANGED')
    s=q.play(ta,'FIC-TAG-A-09');q.check(s['playback']['content_version']==2 and s['playback']['content_id']=='FIC-CONTENT-A-09-R25-V2' and s['playback']['PCM_sha256']==manifest['assets']['FIC-RESOURCE-A-09-R25-V2']['PCM_sha256'],'UPDATED_CONTENT_REACHES_FAKE_PCM_OUTPUT_CORRECT_SLOT');q.event(ta,'stop')
    q.scenarios.append('VERSIONED_UPDATE_BUSY_GUARD_STABLE_IDS_AND_NEW_MEDIA')

    q.event(ta,'network',online=False);s=q.play(ta,'FIC-TAG-A-08');q.event(ta,'advance',ms=100);q.check(q.s(ta)['output']['cursor_frames']==800 and q.s(ta)['output']['active'],'PRESTORED_LOCAL_MEDIA_PLAYS_OFFLINE')
    q.event(ta,'network',online=False);q.check(q.s(ta)['output']['active'],'ORDINARY_NETWORK_LOSS_DOES_NOT_STOP_LOCAL_FILE');q.event(ta,'stop');q.event(ta,'remove');q.event(ta,'place',tag='FIC-TAG-A-08',media_mode='SIMULATED_NETWORK');_,d,_=q.event(ta,'advance',ms=40)
    q.check(d['result']['state']['status']=='NETWORK_MEDIA_FAILED_STOPPED' and not d['result']['state']['output']['active'],'SIMULATED_NETWORK_MEDIA_FAILURE_STOPS_SAFELY')
    q.event(ta,'network',online=True);q.event(ta,'advance',ms=100);q.check(q.s(ta)['playback'] is None,'NETWORK_RECOVERY_DOES_NOT_AUTO_RESUME');q.event(ta,'replay',explicit=True);q.event(ta,'advance',ms=40);q.check(q.s(ta)['playback'] is not None,'EXPLICIT_REPLAY_CAN_RESOLVE_NETWORK_FIXTURE')
    q.event(ta,'network',online=False);q.check(q.s(ta)['playback'] is None and q.s(ta)['output']['retained_PCM_bytes']==0,'ACTIVE_SIMULATED_NETWORK_STREAM_FAILURE_RELEASES_OUTPUT');q.event(ta,'network',online=True)
    q.scenarios.append('LOCAL_OFFLINE_AND_BOUND_SIMULATED_NETWORK_FAILURE')

    for fault in ('MISSING','CORRUPT'):
        q.control(dict(op='player.lab-fault',owner='FIC-U-A',kind=fault));q.event(ta,'remove');q.event(ta,'place',tag='FIC-TAG-A-10',media_mode='LOCAL');_,d,_=q.event(ta,'advance',ms=40);s=d['result']['state']
        q.check(s['status']=='MEDIA_READ_FAILED_STOPPED' and not s['output']['active'] and s['output']['retained_PCM_bytes']==0,'MEDIA_READ_FAULT_SAFE_STOP_'+fault)
    s=q.play(ta,'FIC-TAG-A-10');q.control(dict(op='player.lab-fault',owner='FIC-U-A',kind='OUTPUT_FAIL'));_,d,_=q.event(ta,'advance',ms=10);q.check(d['result']['state']['status']=='OUTPUT_FAILED_STOPPED' and not d['result']['state']['output']['active'],'FAKE_OUTPUT_FAILURE_SAFE_STOP')
    s=q.play(ta,'FIC-TAG-A-10');pid=s['playback']['play_id'];_,d,_=q.event(ta,'media_failure',reference_id='FIC-OLD-MEDIA',reason='MEDIA');q.check(d['result']['state']['playback']['play_id']==pid,'UNBOUND_MEDIA_ERROR_CANNOT_STOP_CURRENT_CLIP');q.event(ta,'media_failure',reference_id=pid,reason='MEDIA');q.check(q.s(ta)['playback'] is None,'CURRENT_BOUND_MEDIA_ERROR_STOPS')
    q.scenarios.append('MISSING_CORRUPT_OUTPUT_FAILURE_AND_STALE_FAULT_BOUNDARIES')

    s=q.play(ta,'FIC-TAG-A-01');q.control({'op':'player.fail-next-receipt'});code,_,_=q.event(ta,'remove',rid='FIC-R25-UNKNOWN-REMOVE');q.check(code==503,'REMOVAL_RECEIPT_COMMIT_FAULT_UNKNOWN');s=q.s(ta);q.check(not s['presence_simulated'] and not s['output']['active'],'FAILED_REMOVAL_RECEIPT_CANNOT_REVIVE_PLAYBACK')
    history=q.request('/api/record-player/request?request_id=FIC-R25-UNKNOWN-REMOVE',token=ta)[1];q.check(history['code']=='NOT_RECORDED_AT_QUERY' and not history['retry_automatically'] and not history['positive_work_queued'],'UNKNOWN_REQUEST_NO_REPLAY_QUEUE')
    _,hist=q.request('/api/record-player/commands',original,ta);q.check(hist['historical_receipt_only'] and 'state' not in hist['result'] and not q.s(ta)['output']['active'],'HISTORICAL_PLACE_CANNOT_RESTORE_OR_PLAY')
    s=q.play(ta,'FIC-TAG-A-01');q.control({'op':'player.fail-next-receipt'});code,_,_=q.event(ta,'advance',rid='FIC-R25-UNKNOWN-ADVANCE',ms=100);q.check(code==503 and not q.s(ta)['output']['active'] and q.s(ta)['hold_for_explicit_record'],'UNKNOWN_APPLIED_EVENT_RETIRES_RECORD_NOT_ROLLBACK_TO_PLAYING')
    q.scenarios.append('ORIGINAL_RECEIPTS_UNKNOWN_STOP_RESTRICTIONS_AND_NO_REPLAY')

    q.event(ta,'remove');_,d,_=q.event(ta,'place',tag='FIC-TAG-A-11',media_mode='LOCAL');s=d['result']['state'];starts=s['output']['starts'];q.event(ta,'advance',ms=1000);s=q.s(ta)
    q.check(s['status']=='SPECIAL_UNSPECIFIED' and s['rotation_simulated'] and s['pending_request_id'] is None and s['playback'] is None and s['output']['starts']==starts and s['special_content_trigger']=='UNRESOLVED_NOT_IMPLEMENTED','SPECIAL_ROLE_ONLY_NO_CONTENT_TRIGGER_OR_UNBOXING_VIDEO')
    audit=q.control({'op':'source-audit'});q.check(audit['synthetic_media_manifest_sha256']==hashlib.sha256((ROOT/'SYNTHETIC-PLAYER-MEDIA.json').read_bytes()).hexdigest() and 'record_player_model.py' in audit['loaded_source_hashes'] and not any(n.endswith('http_provider.py') for n in audit['loaded_source_hashes']),'FROZEN_PLAYER_AND_MEDIA_NO_FAILED_VOICE_PROVIDER')
    (q.out/'source-audit.json').write_bytes((json.dumps(audit,indent=2)+'\n').encode());q.stop();q.scenarios.append('SPECIAL_GUARD_AND_LOADED_SOURCE_PIN')

    q.start(runroot);q.check(q.request('/api/record-player/state',token=ta)[0]==401,'OLD_AUTH_AFTER_PROCESS_RESTART_DENIED');ta=q.login('FIC-U-A');s=q.s(ta);q.check(not s['presence_simulated'] and not s['output']['active'] and s['pending_request_id'] is None and q.catalog(ta)==updated,'CATALOG_PERSISTS_PLAYER_AND_PRESENCE_DO_NOT_AUTORESTORE')
    s=q.play(ta,'FIC-TAG-A-09');q.check(s['playback']['content_version']==2 and s['playback']['track_id']=='FIC-TRACK-A-09','NEW_PROCESS_REPLAYS_UPDATED_STABLE_SLOT_FROM_NEW_PLACEMENT');q.stop()
    legacy=q.out/'FIC-unadopted';legacy.mkdir();path=legacy/'FIC-core.sqlite'
    with closing(sqlite3.connect(path)) as c,c:c.execute('CREATE TABLE record_mapping_binding(id INTEGER)')
    before=hashlib.sha256(path.read_bytes()).hexdigest();r=subprocess.run([sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'record_playback_process.py'),'--run-root',str(legacy),'--explicit-r25'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));(q.out/'unadopted-player.stderr.txt').write_bytes(r.stderr.encode())
    q.check(r.returncode==1 and 'R25_NEW_CORE_REQUIRED_NO_R24_ADOPTION' in r.stderr and '"url"' not in r.stdout and hashlib.sha256(path.read_bytes()).hexdigest()==before,'NO_R24_OR_UNBOUND_CORE_ADOPTION')
    (q.out/'updated-catalog.json').write_bytes((json.dumps(updated,indent=2)+'\n').encode());q.scenarios.append('RESTART_VERSION_PERSISTENCE_AND_NEW_ROOT_GUARD')

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    if out.exists():raise ValueError('NEW_OWN_OUTPUT_REQUIRED')
    out.mkdir(parents=True);q=PlayerProbe(out);error=None
    try:run(q)
    except BaseException as e:error=type(e).__name__+': '+str(e)
    finally:
        if q.current:
            try:q.stop()
            except BaseException as e:error=(error or '')+'; cleanup '+type(e).__name__+': '+str(e)
    result=dict(status='PASS' if error is None else 'FAIL',scope='R25_COMPLETE_SYNTHETIC_SOFTWARE_PLAYBACK_NOT_REAL_AUDIO_BT_NFC_OR_BROWSER',error=error,scenario_count=len(q.scenarios),scenarios=q.scenarios,check_count=len(q.checks),checks=q.checks,actual_HTTP=q.http,processes=[{k:v for k,v in c.items() if k not in ('proc','stderr','tail')} for c in q.children],real_audio_or_hardware=False,prior_suites_rerun=False)
    (out/'result.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps({k:v for k,v in result.items() if k not in ('checks','processes')}));return 0 if error is None else 1
if __name__=='__main__':raise SystemExit(main())
