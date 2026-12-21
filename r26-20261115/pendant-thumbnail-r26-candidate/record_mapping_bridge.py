"""R24 synthetic descriptor slice. No playback, hardware or public maintenance."""
from contextlib import closing
from pathlib import Path
import copy,hashlib,json,os,secrets,sqlite3
from vendor.turntable_mapping_f805.mapping import CatalogStore,MappingResolver,MappingError
from video_sqlite_repository import safe_path
from identity_service import IdentityError
from album_service import valid_key,digest

ROOT=Path(__file__).resolve().parent
VERSION='pendant-record-mapping-slice-http/0.1'
SCOPE='SYNTHETIC_ONLY'
APP_ID=0x524d3234
SCHEMA=1
OPS={'record.resolve.synthetic':{'tag'},'record.complete.synthetic':{'resolution_id'},
     'record.remove.synthetic':set(),'record.bluetooth.synthetic':{'connected'}}

def read_profile():return json.loads((ROOT/'RECORD-MAPPING-PROFILE.json').read_text(encoding='utf-8'))
def validate_profile(profile):
    if profile!=read_profile():raise ValueError('EXACT_R24_MAPPING_PROFILE_REQUIRED')
    ref=ROOT/'references/turntable-mapping-fixed/turntable-mapping-source-readonly.zip'
    if hashlib.sha256(ref.read_bytes()).hexdigest()!=profile['module_zip_sha256']:raise ValueError('R24_MODULE_ZIP_HASH_MISMATCH')
    import zipfile
    with zipfile.ZipFile(ref) as z:
        for name in ('mapping.py','fixtures.json','MAPPING-CONTRACT.json','README.md'):
            if (ROOT/'vendor/turntable_mapping_f805'/name).read_bytes()!=z.read('turntable-mapping-candidate/'+name):raise ValueError('R24_VENDOR_BYTES_MISMATCH')

def binding(core):return digest(str(safe_path(core)))
def history(result):
    # Neither an original receipt nor a query recreates an ephemeral resolution.
    return {k:copy.deepcopy(v) for k,v in result.items() if k not in ('resolution_id','content','resource','token')}

class MappingBridge:
    @staticmethod
    def inspect(root,profile,core):
        root=safe_path(root);path=safe_path(root/'FIC-record-mapping.sqlite')
        marker=json.loads((root/'.record-mapping.json').read_text(encoding='utf-8'))
        if set(marker)!={'instance','profile_sha256','core_binding'} or marker['profile_sha256']!=digest(profile) or marker['core_binding']!=binding(core):raise ValueError('R24_MAPPING_ROOT_BINDING_MISMATCH')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
            if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or db.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA:raise ValueError('R24_MAPPING_SCHEMA_MISMATCH')
            row=db.execute('SELECT instance,profile_sha256,core_binding FROM record_mapping_meta WHERE id=1').fetchone()
            if row!=(marker['instance'],marker['profile_sha256'],marker['core_binding']):raise ValueError('R24_MAPPING_META_MISMATCH')
        return marker

    def __init__(self,root,profile,core,*,new):
        validate_profile(profile);self.profile=copy.deepcopy(profile);self.root=safe_path(root)
        self.path=safe_path(self.root/'FIC-record-mapping.sqlite');self.contexts={};self.before_commit=None;self.closed=False
        if new:
            if self.root.exists():raise ValueError('R24_NEW_OWN_MAPPING_ROOT_REQUIRED')
            self.root.mkdir(parents=True)
        else:self.inspect(self.root,profile,core)
        self.lease=open(safe_path(self.root/'.writer-lock'),'a+b')
        if os.fstat(self.lease.fileno()).st_size==0:self.lease.write(b'0');self.lease.flush()
        self.lease.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.lease.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lease.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError):self.lease.close();raise ValueError('R24_MAPPING_ALREADY_OWNED') from None
        try:
            self.catalog=CatalogStore(self.path)
            if new:
                self.instance='FIC-RM-INSTANCE-'+secrets.token_hex(16)
                marker=dict(instance=self.instance,profile_sha256=digest(profile),core_binding=binding(core))
                with closing(self.connect()) as db,db:
                    db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA application_id='+str(APP_ID));db.execute('PRAGMA user_version='+str(SCHEMA))
                    db.execute('CREATE TABLE record_mapping_meta(id INTEGER PRIMARY KEY CHECK(id=1),instance TEXT,profile_sha256 TEXT,core_binding TEXT)')
                    db.execute('INSERT INTO record_mapping_meta VALUES(1,?,?,?)',(self.instance,digest(profile),binding(core)))
                    db.execute('CREATE TABLE record_mapping_requests(owner TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,status INTEGER NOT NULL,result TEXT NOT NULL,PRIMARY KEY(owner,request_id))')
                fixtures=json.loads((ROOT/'vendor/turntable_mapping_f805/fixtures.json').read_text(encoding='utf-8'))
                for snapshot in fixtures['friends']:self.catalog.install(snapshot,actor=profile['maintainer_id'])
                with open(self.root/'.record-mapping.json','x',encoding='utf-8') as f:
                    json.dump(marker,f,sort_keys=True);f.flush();os.fsync(f.fileno())
            else:self.instance=self.inspect(self.root,profile,core)['instance']
        except BaseException:self.close();raise

    def connect(self):return sqlite3.connect(self.path,timeout=.25,isolation_level=None)
    def close(self):
        if self.closed:return
        self.closed=True;self.contexts.clear();self.lease.close()

    def context(self,p,device_revision,friend):
        key=(p['account_id'],p['session_id'],device_revision)
        # A control revision cannot preserve an old pending resolution.
        for old in list(self.contexts):
            if old[0]==p['account_id'] and old[2]!=device_revision:self.contexts.pop(old)
        if key not in self.contexts:
            if len(self.contexts)>=self.profile['max_contexts']:raise IdentityError(409,'R24_CONTEXT_LIMIT_RELOGIN_OR_RESTART_REQUIRED')
            self.contexts[key]=dict(resolver=MappingResolver(self.catalog,friend),handle=None)
        return self.contexts[key]

    def state(self,p,revision,friend):
        ctx=self.context(p,revision,friend);r=ctx['resolver']
        return dict(scope=SCOPE,interface_version=VERSION,account_id=p['account_id'],friend_id=friend,
                    repository_instance=self.instance,catalog=self.catalog.load(friend),
                    placement_generation=r.generation,bluetooth_connected_synthetic=r.bt_connected,
                    has_pending=r.pending is not None,descriptor_only=True,playback_started=False,
                    public_maintenance=False,special_content_trigger='UNRESOLVED_NOT_IMPLEMENTED')

    @staticmethod
    def validate(body):
        if not isinstance(body,dict) or set(body)!={'scope','protocol_version','request_id','op','fields'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']) or body['op'] not in OPS or not isinstance(body['fields'],dict) or set(body['fields'])!=OPS[body['op']]:raise IdentityError(400,'EXACT_R24_MAPPING_COMMAND_REQUIRED')
        op,f=body['op'],body['fields']
        if op=='record.bluetooth.synthetic' and type(f['connected']) is not bool:raise IdentityError(400,'EXPLICIT_SYNTHETIC_BT_BOOLEAN_REQUIRED')
        if op=='record.resolve.synthetic' and not valid_key(f['tag']):raise IdentityError(400,'FIC_TAG_REQUIRED')
        if op=='record.complete.synthetic' and not valid_key(f['resolution_id']):raise IdentityError(400,'FIC_RESOLUTION_REQUIRED')

    def command(self,p,revision,friend,body):
        self.validate(body);owner=p['account_id'];ctx=self.context(p,revision,friend);before=copy.deepcopy(ctx);h=digest(body)
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                old=db.execute('SELECT body_sha256,status,result FROM record_mapping_requests WHERE owner=? AND request_id=?',(owner,body['request_id'])).fetchone()
                if old:
                    if old[0]!=h:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
                    status,result,historical=old[1],json.loads(old[2]),True
                else:
                    r=ctx['resolver'];op,f=body['op'],body['fields']
                    try:
                        if op=='record.resolve.synthetic':
                            value=r.request(f['tag']);ctx['handle']=None;result={k:v for k,v in value.items() if k!='token'}
                            if r.pending is not None:ctx['handle']='FIC-RM-'+secrets.token_hex(16);result['resolution_id']=ctx['handle']
                        elif op=='record.complete.synthetic':
                            if f['resolution_id']!=ctx['handle'] or r.pending is None:result=dict(status='STALE_RESOLUTION_IGNORED')
                            else:result=r.complete(r.pending);ctx['handle']=None
                        elif op=='record.remove.synthetic':result=r.remove();ctx['handle']=None
                        else:result=r.set_bluetooth(f['connected']);ctx['handle']=None
                        status=200
                    except MappingError as error:
                        # An invalid tag must not retire an otherwise valid placement.
                        ctx.clear();ctx.update(before);status=400;result=dict(status='MAPPING_REJECTED',error=error.code)
                    result=dict(result,descriptor_only=True,playback_started=False,special_triggered=False)
                    if self.before_commit:self.before_commit()
                    db.execute('INSERT INTO record_mapping_requests VALUES(?,?,?,?,?)',(owner,body['request_id'],h,status,json.dumps(history(result),sort_keys=True)))
                    historical=False
                db.execute('COMMIT')
            except BaseException:
                db.execute('ROLLBACK');ctx.clear();ctx.update(before);raise
        return status,dict(scope=SCOPE,interface_version=VERSION,account_id=owner,request_id=body['request_id'],body_sha256=h,
                           code='ORIGINAL_REQUEST_REPLAY' if historical else 'REQUEST_RECORDED',result=result,
                           historical_receipt_only=historical,current_access_granted=False,retry_automatically=False)

    def query(self,p,rid):
        with closing(self.connect()) as db:row=db.execute('SELECT body_sha256,status,result FROM record_mapping_requests WHERE owner=? AND request_id=?',(p['account_id'],rid)).fetchone()
        return dict(scope=SCOPE,interface_version=VERSION,account_id=p['account_id'],request_id=rid,
                    code='ORIGINAL_REQUEST_RECORDED' if row else 'NOT_RECORDED_AT_QUERY',body_sha256=row[0] if row else None,
                    original_http_status=row[1] if row else None,result=json.loads(row[2]) if row else None,
                    historical_receipt_only=True,current_access_granted=False,positive_work_queued=False,retry_automatically=False)

    def lab_update(self,snapshot,expected):
        # Called only by an owned process's private stdin control, never HTTP.
        return self.catalog.update(snapshot,actor=self.profile['maintainer_id'],expected_revision=expected)
