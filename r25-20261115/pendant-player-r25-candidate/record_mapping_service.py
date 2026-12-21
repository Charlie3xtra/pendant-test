"""Authenticated additive record descriptor API on the unchanged r23 PNG service."""
from contextlib import closing
from pathlib import Path
import sqlite3
from png_subset_service import PNGCandidateGateway,PNGCandidateHandler
from video_sqlite_service import SQLitePairingServer
from video_sqlite_repository import safe_path
from identity_service import IdentityError
from album_service import valid_key,digest
from record_mapping_bridge import MappingBridge,VERSION,validate_profile

class RecordMappingGateway(PNGCandidateGateway):
    def __init__(self,*args,mapping_root=None,mapping_profile=None,**kwargs):
        validate_profile(mapping_profile);core=safe_path(args[0] if args else kwargs['db']);existing=core.exists()
        if existing:
            marker=MappingBridge.inspect(mapping_root,mapping_profile,core)
            with closing(sqlite3.connect(core.as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
                try:row=db.execute('SELECT instance,profile_sha256 FROM record_mapping_binding WHERE id=1').fetchone()
                except sqlite3.Error:raise ValueError('R24_NEW_CORE_REQUIRED_NO_R23_ADOPTION') from None
            if row!=(marker['instance'],digest(mapping_profile)):raise ValueError('R24_CORE_MAPPING_BINDING_MISMATCH')
        elif any(Path(p).exists() for p in (mapping_root,kwargs['software_root'],kwargs['video_root'])):raise ValueError('R24_ALL_OWN_ROOTS_MUST_BE_NEW')
        bridge=MappingBridge(mapping_root,mapping_profile,core,new=not existing)
        try:
            super().__init__(*args,**kwargs)
            if not existing:
                with closing(self.connection()) as db,db:
                    db.execute('CREATE TABLE record_mapping_binding(id INTEGER PRIMARY KEY CHECK(id=1),instance TEXT,profile_sha256 TEXT)')
                    db.execute('INSERT INTO record_mapping_binding VALUES(1,?,?)',(bridge.instance,digest(mapping_profile)))
            self.records=bridge
        except BaseException:
            bridge.close()
            if hasattr(self,'video'):self.video.repo.close()
            raise

    def record_context(self,p):
        self.store.require_system_user(p['account_id']);b=self.records.profile['owner_bindings'].get(p['account_id'])
        if not b:raise IdentityError(409,'RECORD_OWNER_RUNTIME_NOT_IMPLEMENTED')
        device=self.require_device(p,b['device_id'])
        return device['revision'],b['friend_id']

    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['record_mapping']=dict(version=VERSION,descriptor_only=True,public_update=False,real_playback=False,integrated_candidate_independent_QA=False);return r

    def record_get(self,p,path,query):
        revision,friend=self.record_context(p)
        if path=='/api/record-mapping/state' and not query:return 200,self.records.state(p,revision,friend)
        if path=='/api/record-mapping/request' and set(query)=={'request_id'} and valid_key(query['request_id']):return 200,self.records.query(p,query['request_id'])
        raise IdentityError(400,'EXACT_OWN_RECORD_QUERY_REQUIRED')

class RecordMappingHandler(PNGCandidateHandler):
    def extension_get(self,g,p,path,query):
        if path.startswith('/api/record-mapping/'):return g.record_get(p,path,query)
        return super().extension_get(g,p,path,query)
    def extension_post(self,g,p,path,body):
        if path=='/api/record-mapping/commands':
            try:
                revision,friend=g.record_context(p);return g.records.command(p,revision,friend,body)
            except IdentityError as e:return e.status,dict(scope='SYNTHETIC_ONLY',interface_version=VERSION,code='COMMAND_REJECTED_NO_NEW_WRITE',error=e.code,request_id=body.get('request_id'),terminal_no_write=e.code!='ORIGINAL_REQUEST_BODY_CONFLICT')
            except RuntimeError:return 503,dict(scope='SYNTHETIC_ONLY',interface_version=VERSION,code='RECORD_OUTCOME_UNKNOWN',current_access_granted=False,retry_automatically=False)
        return super().extension_post(g,p,path,body)

class RecordMappingServer(SQLitePairingServer):
    def server_close(self):
        try:super().server_close()
        finally:self.gateway.records.close()

def server(db,port=0,**kwargs):
    gateway=RecordMappingGateway(db,**kwargs)
    try:
        http=RecordMappingServer(('127.0.0.1',port),RecordMappingHandler);http.gateway=gateway;http.next_cleanup=0;return http
    except BaseException:gateway.records.close();gateway.video.repo.close();raise
