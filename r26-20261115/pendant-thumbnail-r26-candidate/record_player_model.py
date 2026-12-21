"""Complete local synthetic WAV -> PCM -> fake sink playback, never sound/hardware."""
from pathlib import Path
import copy,hashlib,io,json,secrets,wave
from vendor.turntable_mapping_f805.mapping import MappingResolver,MappingError,fic
from video_sqlite_repository import safe_path

ROOT=Path(__file__).resolve().parent
EVENTS={'place':{'tag','media_mode'},'remove':set(),'read_miss':set(),
        'repeat_read':{'tag','placement_id'},'advance':{'ms'},'stop':set(),'replay':{'explicit'},
        'bt_enable':{'explicit'},'bt_connect':{'connection_id','wait_token'},
        'bt_audio':{'connection_id','playing'},'bt_disconnect':{'connection_id'},
        'bt_disable':{'explicit'},'bt_timeout':{'wait_token'},
        'media_reply':{'request_id'},'media_failure':{'reference_id','reason'},
        'player_ended':{'play_id'},'network':{'online'}}

def load_profile():return json.loads((ROOT/'RECORD-PLAYER-PROFILE.json').read_text(encoding='utf-8'))
def validate_profile(p):
    if p!=load_profile():raise ValueError('EXACT_R25_PLAYER_PROFILE_REQUIRED')
    if hashlib.sha256((ROOT/'SYNTHETIC-PLAYER-MEDIA.json').read_bytes()).hexdigest()!=p['media_manifest_sha256']:raise ValueError('R25_MEDIA_MANIFEST_CHANGED')

def validate_event(e,p):
    if not isinstance(e,dict) or not isinstance(e.get('kind'),str) or e['kind'] not in EVENTS or set(e)!={'kind'}|EVENTS[e['kind']]:raise ValueError('EXACT_PLAYER_EVENT_REQUIRED')
    k=e['kind']
    for name in ('tag','connection_id','wait_token','request_id','reference_id','play_id'):
        if name in e and not fic(e[name]):raise ValueError('FIC_PLAYER_IDENTIFIER_REQUIRED')
    if k=='place' and e['media_mode'] not in ('LOCAL','SIMULATED_NETWORK'):raise ValueError('EXPLICIT_SYNTHETIC_SOURCE_MODE_REQUIRED')
    if k=='advance' and (type(e['ms']) is not int or not 0<=e['ms']<=p['max_advance_ms']):raise ValueError('BOUNDED_VIRTUAL_MS_REQUIRED')
    if k=='repeat_read' and (type(e['placement_id']) is not int or e['placement_id']<1):raise ValueError('POSITIVE_PLACEMENT_REQUIRED')
    if k in ('bt_audio','network') and type(e['playing'] if k=='bt_audio' else e['online']) is not bool:raise ValueError('EXPLICIT_BOOLEAN_REQUIRED')
    if k in ('bt_enable','bt_disable','replay') and e['explicit'] is not True:raise ValueError('EXPLICIT_ACTION_REQUIRED')
    if k=='media_failure' and e['reason'] not in ('NETWORK','MEDIA','OUTPUT'):raise ValueError('KNOWN_FAILURE_REASON_REQUIRED')

class SyntheticFiles:
    def __init__(self,profile):
        validate_profile(profile);self.profile=profile
        self.assets=json.loads((ROOT/'SYNTHETIC-PLAYER-MEDIA.json').read_text(encoding='utf-8'))['assets']
    def read(self,resource_id,content_id,fault=None):
        spec=self.assets.get(resource_id)
        if spec is None or spec['content_id']!=content_id:raise ValueError('MEDIA_NOT_REGISTERED')
        path=safe_path(ROOT/spec['path'])
        if ROOT.resolve() not in path.resolve().parents:raise ValueError('MEDIA_OUTSIDE_PACKAGE')
        if fault=='MISSING':raise FileNotFoundError('OWN_SYNTHETIC_MEDIA_MISSING')
        with open(path,'rb') as f:raw=f.read(self.profile['max_media_bytes']+1)
        if fault=='CORRUPT':raw=raw[:-1]+bytes([raw[-1]^1])
        if len(raw)!=spec['bytes'] or len(raw)>self.profile['max_media_bytes'] or hashlib.sha256(raw).hexdigest()!=spec['sha256']:raise ValueError('MEDIA_HASH_OR_SIZE_MISMATCH')
        with io.BytesIO(raw) as buffer:
            with wave.open(buffer,'rb') as f:
                if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes(),f.getcomptype())!=(self.profile['channels'],self.profile['sample_width'],self.profile['sample_rate'],spec['frames'],'NONE') or not 0<spec['frames']<=self.profile['max_frames']:raise ValueError('MEDIA_FORMAT_REJECTED')
                pcm=f.readframes(spec['frames'])
        if len(pcm)!=spec['frames']*self.profile['channels']*self.profile['sample_width'] or hashlib.sha256(pcm).hexdigest()!=spec['PCM_sha256']:raise ValueError('PCM_TRUNCATED_OR_CORRUPT')
        return dict(pcm=pcm,frames=spec['frames'],sample_rate=spec['sample_rate'],frame_bytes=spec['channels']*spec['sample_width'],title=spec['synthetic_title'],media_sha256=spec['sha256'],PCM_sha256=spec['PCM_sha256'])

class FakePCMOutput:
    def __init__(self):
        self.active=False;self.pcm=b'';self.cursor=0;self.frames=0;self.rate=0;self.frame_bytes=0
        self.starts=0;self.stops=0;self.total_frames=0;self.last_hash=hashlib.sha256(b'').hexdigest();self.fail_next_write=False
    def start(self,media):
        if self.active:raise RuntimeError('FAKE_SINK_ALREADY_ACTIVE')
        self.pcm=media['pcm'];self.frames=media['frames'];self.rate=media['sample_rate'];self.frame_bytes=media['frame_bytes'];self.cursor=0;self.active=True;self.starts+=1;self.last_hash=hashlib.sha256(b'').hexdigest()
    def advance(self,ms):
        if not self.active:return False
        frames=min(self.frames-self.cursor,ms*self.rate//1000)
        if frames and self.fail_next_write:self.fail_next_write=False;raise OSError('OWN_FAKE_OUTPUT_FAILURE')
        self.cursor+=frames;self.total_frames+=frames
        self.last_hash=hashlib.sha256(self.pcm[:self.cursor*self.frame_bytes]).hexdigest()
        return self.cursor==self.frames
    def stop(self):
        if self.active:self.stops+=1
        self.active=False;self.pcm=b''
    def snapshot(self):return dict(device='FAKE_PCM_SINK_NO_SOUND',active=self.active,cursor_frames=self.cursor,total_frames_consumed=self.total_frames,frames_in_current_clip=self.frames,starts=self.starts,stops=self.stops,consumed_prefix_sha256=self.last_hash,retained_PCM_bytes=len(self.pcm),audible_output=False,open_file_handles=0)

class SoftwareRecordPlayer:
    def __init__(self,catalog,friend,files,profile):
        self.profile=profile;self.catalog=catalog;self.friend=friend;self.files=files;self.resolver=MappingResolver(catalog,friend)
        self.runtime_epoch='FIC-PLAYER-'+secrets.token_hex(12).upper();self.now=0;self.placement=0;self.generation=0
        self.tag=None;self.source_mode='LOCAL';self.pending=None;self.playing=None;self.hold=False;self.status='EMPTY';self.output=FakePCMOutput()
        self.network=True;self.bt_enabled=False;self.connection=None;self.bt_playing=False;self.wait_token=None;self.deadline=None;self.retired=set();self.bt_interruptions=0
        self.trace=[];self.next_read_fault=None;self.closed=False
    def log(self,code):
        self.trace.append(dict(at_ms=self.now,code=code,generation=self.generation,record_output_active=self.output.active,bt_connected=self.connection is not None))
        self.trace=self.trace[-self.profile['trace_limit']:]
        return code
    def _retire_record(self,reason,hold=True):
        self.generation+=1;self.pending=None;self.resolver.remove();self.output.stop();self.playing=None;self.hold=bool(self.tag is not None and hold);self.status=reason
    def fail_closed(self,reason):self._retire_record(reason);return self.log(reason)
    def busy(self):return self.pending is not None or self.playing is not None
    def _request(self):
        if self.connection is not None:return self.log('BT_PRIORITY_NO_RECORD_REQUEST')
        try:value=self.resolver.request(self.tag)
        except (MappingError,OSError,ValueError):return self.fail_closed('MEDIA_MAPPING_UNAVAILABLE_STOPPED')
        if value['status']=='SPECIAL_UNSPECIFIED':self.status='SPECIAL_UNSPECIFIED';self.hold=True;return self.log(self.status)
        token=value.get('token')
        if token is None:return self.fail_closed('MEDIA_MAPPING_UNAVAILABLE_STOPPED')
        self.pending=dict(request_id='FIC-MEDIA-'+secrets.token_hex(12).upper(),token=token,generation=self.generation,placement=self.placement,tag=self.tag,due_ms=self.now+self.profile['resolve_delay_ms'],media_mode=self.source_mode)
        self.status='RESOLVING_SYNTHETIC_MEDIA';self.hold=False;return self.log('MEDIA_REQUESTED')
    def _resolve(self,rid):
        pending=self.pending
        if pending is None or pending['request_id']!=rid or self.connection or pending['generation']!=self.generation or pending['placement']!=self.placement or pending['tag']!=self.tag:return self.log('STALE_MEDIA_REPLY_IGNORED')
        self.pending=None
        if pending['media_mode']=='SIMULATED_NETWORK' and not self.network:return self.fail_closed('NETWORK_MEDIA_FAILED_STOPPED')
        try:
            value=self.resolver.complete(pending['token'])
            if value['status']!='RESOLVED_SYNTHETIC_DESCRIPTOR':return self.fail_closed('CATALOG_CHANGED_STOPPED')
            fault=self.next_read_fault;self.next_read_fault=None
            media=self.files.read(value['content']['resource_id'],value['content']['content_id'],fault)
            self.output.start(media)
            self.playing=dict(play_id='FIC-PLAY-'+secrets.token_hex(12).upper(),record_id=value['record_id'],track_id=value['track_id'],content_id=value['content']['content_id'],resource_id=value['content']['resource_id'],content_version=value['content_version'],catalog_revision=pending['token'].catalog_revision,media_mode=pending['media_mode'],media_sha256=media['media_sha256'],PCM_sha256=media['PCM_sha256'],title=media['title'])
            self.status='PLAYING_SYNTHETIC_PCM';return self.log('SIM_START_PCM')
        except (MappingError,OSError,ValueError,wave.Error,EOFError):return self.fail_closed('MEDIA_READ_FAILED_STOPPED')
    def _wait(self):
        self.wait_token='FIC-BT-WAIT-'+secrets.token_hex(12).upper();self.deadline=self.now+self.profile['bt_wait_ms']
    def _advance(self,ms):
        target=self.now+ms
        if self.pending is not None and self.pending['due_ms']<=target:
            self.now=self.pending['due_ms'];self._resolve(self.pending['request_id'])
        elapsed=target-self.now
        if self.playing is not None:
            try:
                to_end=(self.output.frames-self.output.cursor)*1000//self.output.rate
                if self.output.advance(min(elapsed,to_end)):
                    self.now+=to_end;self._retire_record('ENDED_WAIT_EXPLICIT_REPLAY');self.log('SIM_END_PCM')
            except OSError:self.fail_closed('OUTPUT_FAILED_STOPPED')
        self.now=target
        if self.bt_enabled and self.connection is None and self.deadline is not None and self.now>=self.deadline:
            self.bt_enabled=False;self.wait_token=None;self.deadline=None;self.log('BT_WAIT_EXPIRED_EXPERIMENT')
        return self.log('VIRTUAL_TIME_ADVANCED')
    def apply(self,e):
        validate_event(e,self.profile);k=e['kind']
        if k=='place':
            if e['tag']==self.tag:return self.log('DUPLICATE_PLACEMENT_IGNORED')
            self._retire_record('NEW_PLACEMENT',False);self.tag=e['tag'];self.source_mode=e['media_mode'];self.placement+=1
            code=self.log('BT_ROTATION_ONLY') if self.connection else self._request()
        elif k=='remove':self._retire_record('REMOVED_STOPPED');self.tag=None;self.hold=False;code=self.log('REMOVED_STOPPED')
        elif k=='read_miss':code=self.log('READ_MISS_IS_NOT_REMOVAL')
        elif k=='repeat_read':code=self.log('DUPLICATE_READ_IGNORED' if e['tag']==self.tag and e['placement_id']==self.placement else 'STALE_READ_IGNORED')
        elif k=='stop':self._retire_record('USER_STOPPED_WAIT_EXPLICIT');code=self.log(self.status)
        elif k=='replay':
            if self.connection:code=self.log('BT_PRIORITY_NO_RECORD_REQUEST')
            elif self.tag is None:code=self.log('NO_RECORD')
            else:self._retire_record('EXPLICIT_REPLAY',False);code=self._request()
        elif k=='advance':code=self._advance(e['ms'])
        elif k=='media_reply':code=self._resolve(e['request_id'])
        elif k=='player_ended':
            if self.playing is None or self.playing['play_id']!=e['play_id']:code=self.log('STALE_PLAYER_EVENT_IGNORED')
            else:self._retire_record('ENDED_WAIT_EXPLICIT_REPLAY');code=self.log('SIM_END_PCM')
        elif k=='media_failure':
            match=(self.pending and self.pending['request_id']==e['reference_id']) or (self.playing and self.playing['play_id']==e['reference_id'])
            code=self.fail_closed(e['reason']+'_FAILED_STOPPED') if match and self.connection is None else self.log('STALE_MEDIA_FAILURE_IGNORED')
        elif k=='network':
            self.network=e['online']
            active_mode=self.pending['media_mode'] if self.pending else self.playing['media_mode'] if self.playing else None
            code=self.fail_closed('NETWORK_MEDIA_FAILED_STOPPED') if not self.network and active_mode=='SIMULATED_NETWORK' else self.log('NETWORK_STATE_ONLY_LOCAL_OR_BT_UNAFFECTED')
        elif k=='bt_enable':
            if self.bt_enabled:code=self.log('BT_ALREADY_ENABLED_DEADLINE_UNCHANGED')
            else:self.bt_enabled=True;self._wait();code=self.log('BT_WAITING_EXPERIMENT')
        elif k=='bt_connect':
            if e['connection_id']==self.connection:code=self.log('DUPLICATE_BT_CONNECTION_IGNORED')
            elif not self.bt_enabled or self.connection is not None or e['wait_token']!=self.wait_token or e['connection_id'] in self.retired:code=self.log('STALE_BT_CONNECTION_IGNORED')
            else:
                self._retire_record('BT_PRIORITY');self.connection=e['connection_id'];self.bt_playing=False;self.wait_token=None;self.deadline=None;self.resolver.set_bluetooth(True);code=self.log('BT_CONNECTED_IDLE')
        elif k=='bt_audio':
            if e['connection_id']!=self.connection:code=self.log('STALE_BT_AUDIO_IGNORED')
            else:self.bt_playing=e['playing'];code=self.log('BT_PLAYING' if self.bt_playing else 'BT_CONNECTED_IDLE')
        elif k in ('bt_disconnect','bt_disable'):
            if k=='bt_disconnect' and e['connection_id']!=self.connection:code=self.log('STALE_BT_DISCONNECT_IGNORED')
            else:
                if self.connection is not None:
                    self.retired.add(self.connection);self.bt_interruptions+=int(self.bt_playing);self.connection=None;self.bt_playing=False
                self._retire_record('WAIT_EXPLICIT_RECORD' if self.tag else 'EMPTY');self.resolver.set_bluetooth(False)
                if k=='bt_disable':self.bt_enabled=False;self.wait_token=None;self.deadline=None
                else:self._wait()
                code=self.log('BT_DISABLED' if k=='bt_disable' else 'BT_DISCONNECTED_WAIT_EXPLICIT_RECORD_EXPERIMENT')
        elif k=='bt_timeout':
            if self.connection or e['wait_token']!=self.wait_token or self.deadline is None or self.now<self.deadline:code=self.log('STALE_BT_TIMEOUT_IGNORED')
            else:self.bt_enabled=False;self.wait_token=None;self.deadline=None;code=self.log('BT_WAIT_EXPIRED_EXPERIMENT')
        else:raise ValueError('UNKNOWN_PLAYER_EVENT')
        self.assert_invariants();return code
    def snapshot(self):
        bt=self.connection is not None
        display=dict(screen='BLUETOOTH',record_id=None,track_id=None,content_id=None,title=None) if bt else dict(screen=self.status,record_id=self.playing['record_id'] if self.playing else None,track_id=self.playing['track_id'] if self.playing else None,content_id=self.playing['content_id'] if self.playing else None,title=self.playing['title'] if self.playing else None)
        return dict(scope='SYNTHETIC_ONLY',runtime_epoch=self.runtime_epoch,at_ms=self.now,presence_simulated=self.tag is not None,placement_id=self.placement,rotation_simulated=self.tag is not None,record_generation=self.generation,status='BT_PLAYING' if bt and self.bt_playing else 'BT_CONNECTED_IDLE' if bt else self.status,record_tag=None if bt else self.tag,pending_request_id=None if self.pending is None or bt else self.pending['request_id'],playback=None if bt else copy.deepcopy(self.playing),hold_for_explicit_record=self.hold,network_online_simulated=self.network,bt_enabled_simulated=self.bt_enabled,connection_id=self.connection,bt_playing_simulated=self.bt_playing,wait_token=self.wait_token,deadline_ms=self.deadline,bt_interruptions=self.bt_interruptions,display=display,output=self.output.snapshot(),recent_events=copy.deepcopy(self.trace),real_audio=False,special_content_trigger='UNRESOLVED_NOT_IMPLEMENTED')
    def assert_invariants(self):
        assert (self.playing is not None)==self.output.active
        assert not (self.connection and (self.playing or self.pending))
        assert not (self.tag is None and (self.playing or self.pending))
        assert not (self.hold and (self.playing or self.pending))
        assert not self.output.active or self.output.pcm
        if self.connection:assert self.snapshot()['display']==dict(screen='BLUETOOTH',record_id=None,track_id=None,content_id=None,title=None)
    def close(self):
        self._retire_record('CLOSED');self.connection=None;self.bt_playing=False;self.bt_enabled=False;self.wait_token=None;self.deadline=None;self.closed=True
