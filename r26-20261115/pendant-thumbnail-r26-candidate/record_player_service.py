"""R25 current-owner full synthetic player API, local WAV and fake PCM output only."""
from contextlib import closing
from pathlib import Path
import json,secrets,sqlite3
from album_service import digest,valid_key
from identity_service import IdentityError
from record_mapping_service import RecordMappingGateway,RecordMappingHandler,RecordMappingServer
from record_player_model import SoftwareRecordPlayer,SyntheticFiles,validate_profile,validate_event
from vendor.turntable_mapping_f805.mapping import MappingError
from video_sqlite_repository import safe_path

VERSION='pendant-record-player-http/0.1'
SCOPE='SYNTHETIC_ONLY'

class PlayerBridge:
    def __init__(self,records,profile):
        validate_profile(profile);self.records=records;self.profile=profile;self.files=SyntheticFiles(profile);self.players={};self.before_commit=None;self.closed=False
    def context(self,p,revision,friend):
        owner=p['account_id']
        if owner not in self.players:self.players[owner]=dict(revision=revision,model=SoftwareRecordPlayer(self.records.catalog,friend,self.files,self.profile))
        item=self.players[owner]
        if item['revision']!=revision:item['model'].fail_closed('DEVICE_CONTROL_REVISION_STOPPED');item['revision']=revision
        return item['model']
    def state(self,p,revision,friend):
        model=self.context(p,revision,friend)
        return dict(scope=SCOPE,interface_version=VERSION,account_id=p['account_id'],friend_id=friend,device_id=self.records.profile['owner_bindings'][p['account_id']]['device_id'],catalog_revision=self.records.catalog.load(friend)['revision'],state=model.snapshot(),physical_output=False)
    @staticmethod
    def validate(body,profile):
        if not isinstance(body,dict) or set(body)!={'scope','protocol_version','request_id','event'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']):raise IdentityError(400,'EXACT_PLAYER_COMMAND_REQUIRED')
        try:validate_event(body['event'],profile)
        except (ValueError,TypeError):raise IdentityError(400,'EXACT_PLAYER_EVENT_REQUIRED') from None
    def command(self,p,revision,friend,body):
        self.validate(body,self.profile);model=self.context(p,revision,friend);owner=p['account_id'];h=digest(body)
        with closing(self.records.connect()) as db:
            try:
                db.execute('BEGIN IMMEDIATE')
                old=db.execute('SELECT body_sha256,result FROM record_player_requests WHERE owner=? AND request_id=?',(owner,body['request_id'])).fetchone()
                if old:
                    if old[0]!=h:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
                    result=json.loads(old[1]);historical=True
                else:
                    code=model.apply(body['event']);result=dict(code=code,state=model.snapshot(),physical_output=False)
                    if self.before_commit:self.before_commit()
                    # History never recreates a current device, callback or playback projection.
                    stored=dict(code=code,physical_output=False,current_state_restored=False)
                    db.execute('INSERT INTO record_player_requests VALUES(?,?,?,?)',(owner,body['request_id'],h,json.dumps(stored,sort_keys=True)))
                    historical=False
                db.execute('COMMIT')
            except IdentityError:
                if db.in_transaction:db.execute('ROLLBACK')
                raise
            except BaseException:
                if db.in_transaction:db.execute('ROLLBACK')
                # Never roll a failed stop/removal back into a playing state.
                model.fail_closed('RECEIPT_OUTCOME_UNKNOWN_STOPPED');raise
        return 200,dict(scope=SCOPE,interface_version=VERSION,account_id=owner,request_id=body['request_id'],body_sha256=h,code='ORIGINAL_REQUEST_REPLAY' if historical else 'REQUEST_RECORDED',result=result,historical_receipt_only=historical,current_access_granted=False,retry_automatically=False)
    def query(self,p,rid):
        with closing(self.records.connect()) as db:row=db.execute('SELECT body_sha256,result FROM record_player_requests WHERE owner=? AND request_id=?',(p['account_id'],rid)).fetchone()
        return dict(scope=SCOPE,interface_version=VERSION,account_id=p['account_id'],request_id=rid,code='ORIGINAL_REQUEST_RECORDED' if row else 'NOT_RECORDED_AT_QUERY',body_sha256=row[0] if row else None,result=json.loads(row[1]) if row else None,historical_receipt_only=True,current_access_granted=False,retry_automatically=False,positive_work_queued=False)
    def lab_update(self,snapshot,expected):
        if any(item['model'].busy() for item in self.players.values()):raise MappingError('RECORD_BUSY_UPDATE_NOT_QUEUED')
        for record in snapshot.get('records',[]):
            if record.get('role')=='regular' and isinstance(record.get('content'),dict):
                content=record['content'];spec=self.files.assets.get(content.get('resource_id'))
                if spec is None or spec['content_id']!=content.get('content_id'):raise MappingError('SYNTHETIC_MEDIA_NOT_REGISTERED')
        return self.records.lab_update(snapshot,expected)
    def lab_fault(self,owner,kind):
        item=self.players.get(owner)
        if item is None:raise ValueError('OWN_PLAYER_CONTEXT_REQUIRED')
        if kind in ('MISSING','CORRUPT'):item['model'].next_read_fault=kind
        elif kind=='OUTPUT_FAIL':item['model'].output.fail_next_write=True
        else:raise ValueError('OWN_KNOWN_MEDIA_FAULT_ONLY')
    def close(self):
        for item in self.players.values():item['model'].close()
        self.closed=True

class PlaybackGateway(RecordMappingGateway):
    def __init__(self,*args,player_profile=None,**kwargs):
        validate_profile(player_profile);core=safe_path(args[0] if args else kwargs['db']);existing=core.exists();fp=digest(player_profile)
        if existing:
            with closing(sqlite3.connect(core.as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
                try:row=db.execute('SELECT profile_sha256 FROM record_player_binding WHERE id=1').fetchone()
                except sqlite3.Error:raise ValueError('R25_NEW_CORE_REQUIRED_NO_R24_ADOPTION') from None
            if row!=(fp,):raise ValueError('R25_PLAYER_PROFILE_CHANGED')
        super().__init__(*args,**kwargs)
        try:
            if not existing:
                with closing(self.connection()) as db,db:db.execute('CREATE TABLE record_player_binding(id INTEGER PRIMARY KEY CHECK(id=1),profile_sha256 TEXT NOT NULL)');db.execute('INSERT INTO record_player_binding VALUES(1,?)',(fp,))
                with closing(self.records.connect()) as db,db:db.execute('CREATE TABLE record_player_requests(owner TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(owner,request_id))')
            self.player=PlayerBridge(self.records,player_profile)
        except BaseException:self.records.close();self.video.repo.close();raise
    def player_get(self,p,path,query):
        revision,friend=self.record_context(p)
        if path=='/api/record-player/state' and not query:return 200,self.player.state(p,revision,friend)
        if path=='/api/record-player/request' and set(query)=={'request_id'} and valid_key(query['request_id']):return 200,self.player.query(p,query['request_id'])
        raise IdentityError(400,'EXACT_OWN_PLAYER_QUERY_REQUIRED')
    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['record_player']=dict(interface_version=VERSION,full_software_bridge=True,output='FAKE_PCM_SINK_NO_SOUND',real_hardware=False,independent_integration_QA=False);return r

class PlaybackHandler(RecordMappingHandler):
    def extension_get(self,g,p,path,query):
        if path.startswith('/api/record-player/'):return g.player_get(p,path,query)
        return super().extension_get(g,p,path,query)
    def extension_post(self,g,p,path,body):
        if path=='/api/record-player/commands':
            try:
                revision,friend=g.record_context(p);return g.player.command(p,revision,friend,body)
            except IdentityError as e:return e.status,dict(scope=SCOPE,interface_version=VERSION,code='COMMAND_REJECTED_NO_NEW_WRITE',error=e.code,request_id=body.get('request_id'),terminal_no_write=e.code!='ORIGINAL_REQUEST_BODY_CONFLICT')
            except (RuntimeError,sqlite3.Error):return 503,dict(scope=SCOPE,interface_version=VERSION,code='PLAYER_OUTCOME_UNKNOWN',current_access_granted=False,retry_automatically=False)
        return super().extension_post(g,p,path,body)

class PlaybackServer(RecordMappingServer):
    def server_close(self):
        try:super().server_close()
        finally:self.gateway.player.close()

def server(db,port=0,**kwargs):
    gateway=PlaybackGateway(db,**kwargs)
    try:
        http=PlaybackServer(('127.0.0.1',port),PlaybackHandler);http.gateway=gateway;http.next_cleanup=0;return http
    except BaseException:gateway.player.close();gateway.records.close();gateway.video.repo.close();raise
