"""R20 persistent synthetic candidate; no production-media endpoint."""
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
from account_device_service import AccountServer
from software_service import SoftwareGateway,SoftwareHandler
from identity_service import IdentityError
from album_service import valid_key
from video_repository_contract import PairPrincipal
from video_pairing_service import VideoPairingService,VERSION,reply
from video_sqlite_repository import SQLitePairingCandidate,fingerprint,safe_path
import sqlite3

ROOT=Path(__file__).resolve().parent

class SQLitePairingGateway(SoftwareGateway):
    def __init__(self,db,config,contact_config,profile,software_root,software_profile,video_profile,video_root,*,explicit_sqlite_candidate=False,provision=None,clock=None):
        if explicit_sqlite_candidate is not True:raise ValueError('EXPLICIT_SQLITE_CANDIDATE_REQUIRED')
        # Validate the profile and the root/core binding before core startup can
        # invalidate sessions or touch existing state. No adoption or migration.
        class Descriptor:
            repository_kind='A08_SQLITE_ADAPTER_CANDIDATE'
            durability_accepted=False
        VideoPairingService(Descriptor(),video_profile,lambda _:None,lambda:0)
        db=safe_path(db);existing=db.exists();root=safe_path(video_root)
        if existing:
            marker=SQLitePairingCandidate.inspect(root,video_profile)
            with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=.25)) as c:
                names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'pairing_candidate_binding' not in names:raise ValueError('R20_NEW_CORE_REQUIRED_NO_R19_MIGRATION')
                row=c.execute('SELECT instance,profile_sha FROM pairing_candidate_binding WHERE id=1').fetchone()
                if row!=(marker['instance'],fingerprint(video_profile)):raise ValueError('R20_CORE_VIDEO_BINDING_MISMATCH')
        elif root.exists() or Path(software_root).exists():raise ValueError('R20_ALL_ROOTS_MUST_BE_NEW')
        repo=SQLitePairingCandidate(root,video_profile,new=not existing,clock=clock or __import__('time').time)
        try:
            super().__init__(db,config,contact_config,profile,software_root,software_profile,provision,clock)
            if not existing:
                with closing(self.connection()) as c,c:
                    c.execute('CREATE TABLE pairing_candidate_binding(id INTEGER PRIMARY KEY CHECK(id=1),instance TEXT NOT NULL,profile_sha TEXT NOT NULL)')
                    c.execute('INSERT INTO pairing_candidate_binding VALUES(1,?,?)',(repo.epoch,repo.profile_sha))
            self.video=VideoPairingService(repo,video_profile,self.video_owner,repo.now)
        except BaseException:repo.close();raise

    def video_owner(self,account):
        self.store.require_system_user(account)
        with closing(self.connection()) as db:
            rows=db.execute('SELECT device_id FROM identity_device_access WHERE owner_id=? ORDER BY device_id',(account,)).fetchall()
        if len(rows)!=1:raise IdentityError(403,'SUPPORTED_SINGLE_OWNER_FIXTURE_REQUIRED')
        # active is device control, not the system-owner qualification fact.
        return PairPrincipal(account,rows[0]['device_id'])

    def video_context(self,authenticated):
        self.store.require_system_user(authenticated['account_id'])
        return self.video.context(dict(authenticated,service_epoch=self.identity_epoch))

    def identity_me(self,principal):
        result=super().identity_me(principal)
        result['boundaries']['pairing_video_fixture']=dict(interface_version=VERSION,repository_kind=self.video.repo.repository_kind,durability_accepted=False,A08_SQLite_executed=True,durability_implemented=True,release_accepted=False)
        return result

    def get_contacts(self,principal,path,query):
        status,result=super().get_contacts(principal,path,query)
        if path=='/api/contacts' and status==200:
            result['pairing_video_fixture']=dict(interface_version=VERSION,repository_epoch=self.video.repo.epoch,durability_accepted=False,durability_implemented=True,repository_kind=self.video.repo.repository_kind,fixture_only=True)
        return status,result

    def video_get(self,principal,path,query):
        context=self.video_context(principal)
        if path=='/api/pairing-video/state' and not query:return 200,self.video.state(context)
        if path=='/api/pairing-video/request' and set(query)=={'request_id'} and valid_key(query['request_id']):return 200,self.video.query(context,query['request_id'])
        raise IdentityError(400,'EXACT_OWN_PAIRING_VIDEO_QUERY_REQUIRED')

class SQLitePairingHandler(SoftwareHandler):
    def do_GET(self):
        files={'/pairing-workbench':('pairing-workbench.html','text/html; charset=utf-8'),'/pairing-workbench-app.js':('pairing-workbench-app.js','application/javascript; charset=utf-8'),'/pairing-view.mjs':('pairing-view.mjs','application/javascript; charset=utf-8')}
        path=urlsplit(self.path).path
        if path in files:
            name,mime=files[path];return self.reply(200,(ROOT/name).read_bytes(),mime)
        return super().do_GET()

    def extension_get(self,gateway,principal,path,query):
        if path.startswith('/api/pairing-video/'):return gateway.video_get(principal,path,query)
        return super().extension_get(gateway,principal,path,query)

    def extension_post(self,gateway,principal,path,body):
        if path in ('/api/pairing-video/commands','/api/pairing-video/frame'):
            try:
                context=gateway.video_context(principal)
                if path.endswith('/frame'):return 200,gateway.video.frame(context,body)
                return gateway.video.command(context,body)
            except IdentityError as error:
                return error.status,reply('COMMAND_REJECTED_NO_NEW_WRITE',error=error.code,request_id=body.get('request_id'),terminal_no_write=error.code!='ORIGINAL_REQUEST_BODY_CONFLICT')
            except RuntimeError:
                # Owned SQL checkpoints roll business writes and the receipt back together.
                return 503,reply('VIDEO_FIXTURE_OUTCOME_UNKNOWN',retry_automatically=False,current_access_granted=False)
        return super().extension_post(gateway,principal,path,body)

class SQLitePairingServer(AccountServer):
    def server_close(self):
        try:super().server_close()
        finally:self.gateway.video.repo.close()

def server(db,port=0,provision=None,config=None,clock=None,contact_config=None,profile=None,software_root=None,software_profile=None,video_profile=None,video_root=None,explicit_sqlite_candidate=False):
    gateway=SQLitePairingGateway(db,config,contact_config,profile,software_root,software_profile,video_profile,video_root,explicit_sqlite_candidate=explicit_sqlite_candidate,provision=provision,clock=clock)
    try:
        http=SQLitePairingServer(('127.0.0.1',port),SQLitePairingHandler);http.gateway=gateway;http.next_cleanup=0;return http
    except BaseException:gateway.video.repo.close();raise
