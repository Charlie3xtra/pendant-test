"""Authenticated additive A03/A05 software slice. New own DB/root only."""
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
import json, sqlite3
from contact_service import ContactGateway, ContactHandler, ContactConfig, response as contact_response
from account_device_service import AccountServer
from identity_service import IdentityError
from album_service import digest, valid_key
from core import A, B
from software_bridge import SoftwareBridge, VERSION, reply

ROOT = Path(__file__).resolve().parent

class SoftwareGateway(ContactGateway):
    def __init__(self, db, config, contact_config, profile, software_root, software_profile, provision=None, clock=None):
        fingerprint = digest(dict(contacts=profile, software=software_profile))
        existing = Path(db).exists()
        expected_instance = None
        if existing:
            with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro', uri=True)) as connection:
                names = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'software_lab_profile' not in names:
                    raise ValueError('R18_REQUIRES_NEW_SOFTWARE_DB_NO_R17_MIGRATION')
                row = connection.execute('SELECT fingerprint,retention_instance FROM software_lab_profile WHERE id=1').fetchone()
                if not row or row[0] != fingerprint:
                    raise ValueError('R18_SOFTWARE_PROFILE_CHANGED')
                expected_instance = row[1]
            marker = json.loads((Path(software_root)/'.a05-retention.json').read_text(encoding='utf-8'))
            if marker.get('instance_id') != expected_instance:
                raise ValueError('R18_DIFFERENT_OWN_RETENTION_INSTANCE')
        elif Path(software_root).exists():
            raise ValueError('R18_REQUIRES_NEW_OWN_PLAN_ROOT')
        super().__init__(db, config, contact_config, profile, provision, clock)
        self.software = SoftwareBridge(software_root, software_profile, lambda: self.now()*1000, new=not existing)
        if not existing:
            with closing(self.connection()) as connection, connection:
                connection.execute('CREATE TABLE software_lab_profile(id INTEGER PRIMARY KEY CHECK(id=1),fingerprint TEXT NOT NULL,retention_instance TEXT NOT NULL)')
                connection.execute('INSERT INTO software_lab_profile VALUES(1,?,?)', (fingerprint, self.software.instance))

    def identity_me(self, principal):
        result = super().identity_me(principal)
        result['boundaries']['software_lab'] = VERSION
        result['boundaries']['voice_providers'] = 'A03_FAKE_ONLY'
        result['boundaries']['retention'] = 'A05_PLAN_ONLY_NO_AUDIO_OR_PRODUCTION_DELETE'
        return result

    def get_contacts(self, principal, path, query):
        status, result = super().get_contacts(principal, path, query)
        if path == '/api/contacts' and status == 200:
            result['software_lab'] = dict(interface_version=VERSION, voice_fixture_ids=['FIC-VOICE-HELLO','FIC-VOICE-TIMEOUT','FIC-VOICE-BAD-INTENT'], retention_mode='plan', retention_days_choices=[14,30], retention_days_default=None)
        return status, result

    def software_command(self, principal, body):
        owner = principal['account_id']
        self.store.require_system_user(owner)
        self.software.validate(body)
        if body['op'] == 'voice.candidate.synthetic':
            actor = A if owner == 'FIC-U-A' else B if owner == 'FIC-U-B' else None
            if actor is None:
                raise IdentityError(409, 'VOICE_DEVICE_RUNTIME_NOT_IMPLEMENTED')
            self.require_device(principal, actor)
            if not self.engine.devices[actor]['online']:
                raise IdentityError(409, 'OFFLINE_VOICE_NOT_QUEUED')
        return self.software.execute(owner, body)

    def software_get(self, principal, path, query):
        owner = principal['account_id']
        self.store.require_system_user(owner)
        if path == '/api/software/state' and not query:
            return 200, self.software.state(owner)
        if path == '/api/software/request' and set(query) == {'request_id'} and valid_key(query['request_id']):
            return 200, self.software.query(owner, query['request_id'])
        raise IdentityError(400, 'EXACT_OWN_SOFTWARE_QUERY_REQUIRED')

class SoftwareHandler(ContactHandler):
    def do_GET(self):
        files = {'/workbench': ('workbench.html','text/html; charset=utf-8'), '/workbench-app.js': ('workbench-app.js','application/javascript; charset=utf-8')}
        path = urlsplit(self.path).path
        if path in files:
            name, mime = files[path]
            return self.reply(200, (ROOT/name).read_bytes(), mime)
        return super().do_GET()

    def extension_get(self, gateway, principal, path, query):
        if path.startswith('/api/software/'):
            return gateway.software_get(principal, path, query)
        return super().extension_get(gateway, principal, path, query)

    def extension_post(self, gateway, principal, path, body):
        if path == '/api/software/commands':
            try:
                return gateway.software_command(principal, body)
            except IdentityError as error:
                return error.status, reply('COMMAND_REJECTED_NO_NEW_WRITE', error=error.code, request_id=body.get('request_id'), terminal_no_write=error.code != 'ORIGINAL_REQUEST_BODY_CONFLICT')
        return super().extension_post(gateway, principal, path, body)

def server(db, port=0, provision=None, config=None, clock=None, contact_config=None, profile=None, software_root=None, software_profile=None):
    if software_root is None or software_profile is None:
        raise ValueError('EXPLICIT_SOFTWARE_PROFILE_AND_NEW_OWN_ROOT_REQUIRED')
    gateway = SoftwareGateway(db, config, contact_config, profile, software_root, software_profile, provision, clock)
    http = AccountServer(('127.0.0.1',port), SoftwareHandler)
    http.gateway = gateway
    http.next_cleanup = 0
    return http
