"""Pinned A03 fake providers and A05 plan-only state behind trusted server calls."""
from contextlib import contextmanager, closing
from dataclasses import asdict
from pathlib import Path
import asyncio, hashlib, json, os, sqlite3
from vendor.a03_candidate.voice_runtime import VoiceRuntime, FakeProvider, ProviderResponse, Limits
from vendor.a03_candidate.adapter import candidate_from_runtime
from vendor.a05_candidate.retention import Retention, RetentionError, Principal, ConsentEvidence
from identity_service import IdentityError
from album_service import digest, valid_key

VERSION = 'pendant-software-lab-http/0.1'
SCOPE = 'SYNTHETIC_ONLY'
NOTICE = 'FIC-DIAGNOSTIC-PLAN-NOTICE-1'
NOTICE_TEXT = '仅保存虚构诊断对象的留存计划与授权元数据。显式选择14或30天；可撤销。无真实录音、对象读取、生产删除或物理擦除证明。'
NOTICE_SHA = hashlib.sha256(NOTICE_TEXT.encode()).hexdigest()
SCOPES = {'debug.read', 'diagnostic.read', 'diagnostic.retain'}
OPS = {
    'voice.candidate.synthetic': {'fixture_id', 'client_context_id', 'client_edit_generation'},
    'retention.consent.synthetic': {'notice_id', 'notice_sha256', 'scopes', 'confirmed', 'confirmation_kind'},
    'retention.register.plan': {'recording_id', 'retention_days', 'consent_epoch'},
    'retention.revoke': set(),
    'retention.check': {'asset_id'},
}

def reply(code, **kw):
    return dict(scope=SCOPE, interface_version=VERSION, code=code, **kw)

class JournaledRetention(Retention):
    """Pinned private transaction hook: nest A05 business in our same-DB ledger tx.

    Preserve A05's expiry highwater on a denied business savepoint. Non-nested
    use retains the exact upstream transaction method. Vendor bytes stay intact.
    """
    @contextmanager
    def _tx(self):
        if not self.db.in_transaction:
            with super()._tx():
                yield
            return
        self.db.execute('SAVEPOINT a05_business')
        try:
            yield
            self.db.execute('RELEASE a05_business')
        except BaseException:
            self.db.execute('ROLLBACK TO a05_business')
            self.db.execute('RELEASE a05_business')
            self.db.execute("UPDATE meta SET value=CAST(MAX(CAST(value AS INTEGER),?) AS TEXT) WHERE key='highwater_ms'", (self._observed_highwater,))
            raise

class SoftwareBridge:
    def __init__(self, root, profile, clock, *, new):
        self.root = Path(root).resolve()
        self.profile = profile
        self.fingerprint = digest(profile)
        self.clock = clock
        self.before_commit = None  # Owned test injection only; no HTTP setter.
        if profile.get('scope') != SCOPE or profile.get('version') != VERSION or profile.get('retention_mode') != 'plan' or profile.get('not_production_defaults') is not True:
            raise ValueError('EXPLICIT_PLAN_ONLY_SOFTWARE_PROFILE_REQUIRED')
        self.limits = Limits(**profile['voice_limits'])
        self.retry_ms = profile['retention_worker']['retry_ms']
        self.lease_ms = profile['retention_worker']['lease_ms']
        self.busy_ms = profile['sqlite_busy_timeout_ms']
        if type(self.busy_ms) is not int or not 1 <= self.busy_ms <= 5000:
            raise ValueError('EXPLICIT_BOUNDED_SQL_BUSY_WAIT_REQUIRED')
        if any(type(x) is not int or x < 1 for x in (self.retry_ms, self.lease_ms)):
            raise ValueError('EXPLICIT_WORKER_BUDGET_REQUIRED')
        if new:
            if self.root.exists():
                raise ValueError('R18_REQUIRES_NEW_OWN_PLAN_ROOT')
            self.root.parent.mkdir(parents=True, exist_ok=True)
            with JournaledRetention.initialize(self.root, mode='plan', clock=clock, retry_ms=self.retry_ms, lease_ms=self.lease_ms) as r:
                with r._tx():
                    r.db.execute('CREATE TABLE software_profile(fingerprint TEXT NOT NULL)')
                    r.db.execute('INSERT INTO software_profile VALUES(?)', (self.fingerprint,))
                    r.db.execute('CREATE TABLE software_requests(owner TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,http_status INTEGER NOT NULL,result TEXT NOT NULL,PRIMARY KEY(owner,request_id))')
        else:
            path = self.root/'retention.sqlite3'
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
                names = {x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {'software_profile', 'software_requests'} <= names:
                    raise ValueError('R18_OWN_SOFTWARE_PROFILE_REQUIRED')
                if db.execute('SELECT fingerprint FROM software_profile').fetchone() != (self.fingerprint,):
                    raise ValueError('R18_SOFTWARE_PROFILE_CHANGED')
        self.instance = json.loads((self.root/'.a05-retention.json').read_text(encoding='utf-8'))['instance_id']
        self.safety_path = self.root/'software-restrictions.json'
        self.pending = []
        if self.safety_path.exists():
            value = json.loads(self.safety_path.read_text(encoding='utf-8'))
            if set(value) != {'instance_id', 'entries'} or value['instance_id'] != self.instance or not isinstance(value['entries'], list):
                raise ValueError('INVALID_SOFTWARE_RESTRICTION_JOURNAL')
            for item in value['entries']:
                if set(item) != {'owner', 'body', 'body_sha256'} or item['body'].get('op') != 'retention.revoke' or item['body_sha256'] != digest(item['body']):
                    raise ValueError('INVALID_SOFTWARE_RESTRICTION_ENTRY')
                self.validate(item['body'])
            self.pending = value['entries']

    def open(self):
        result = JournaledRetention(self.root, clock=self.clock, retry_ms=self.retry_ms, lease_ms=self.lease_ms)
        result.db.execute('PRAGMA busy_timeout='+str(self.busy_ms))
        return result

    def save_pending(self):
        tmp = self.safety_path.with_suffix('.new')
        raw = json.dumps(dict(instance_id=self.instance, entries=self.pending), sort_keys=True, separators=(',', ':')).encode()
        with tmp.open('wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.safety_path)

    def closed(self, owner):
        return any(x['owner'] == owner for x in self.pending)

    @staticmethod
    def validate(body):
        if not isinstance(body, dict) or set(body) != {'scope', 'protocol_version', 'request_id', 'op', 'fields'} or body['scope'] != SCOPE or body['protocol_version'] != VERSION or not valid_key(body['request_id']) or body['op'] not in OPS or not isinstance(body['fields'], dict) or set(body['fields']) != OPS[body['op']]:
            raise IdentityError(400, 'EXACT_SOFTWARE_COMMAND_REQUIRED')
        f = body['fields']; op = body['op']
        if op == 'voice.candidate.synthetic':
            if f['fixture_id'] not in ('FIC-VOICE-HELLO', 'FIC-VOICE-TIMEOUT', 'FIC-VOICE-BAD-INTENT') or not valid_key(f['client_context_id']) or type(f['client_edit_generation']) is not int or not 1 <= f['client_edit_generation'] <= 2147483647:
                raise IdentityError(400, 'EXACT_FAKE_VOICE_FIXTURE_REQUIRED')
        elif op == 'retention.consent.synthetic':
            if f['notice_id'] != NOTICE or f['notice_sha256'] != NOTICE_SHA or f['confirmed'] is not True or f['confirmation_kind'] != 'FIC_VIRTUAL_BUTTON_ONLY' or not isinstance(f['scopes'], list) or not f['scopes'] or any(not isinstance(x,str) for x in f['scopes']) or len(set(f['scopes'])) != len(f['scopes']) or not set(f['scopes']) <= SCOPES:
                raise IdentityError(400, 'EXPLICIT_CURRENT_SYNTHETIC_NOTICE_AND_SCOPES_REQUIRED')
        elif op == 'retention.register.plan':
            if not valid_key(f['recording_id']) or type(f['retention_days']) is not int or f['retention_days'] not in (14, 30) or type(f['consent_epoch']) is not int or f['consent_epoch'] < 1:
                raise IdentityError(400, 'EXPLICIT_14_OR_30_AND_CURRENT_EPOCH_REQUIRED')
        elif op == 'retention.check':
            if not isinstance(f['asset_id'],str) or len(f['asset_id']) != 32 or any(c not in '0123456789abcdef' for c in f['asset_id']):
                raise IdentityError(400, 'EXACT_OWN_ASSET_REQUIRED')

    def prior(self, r, owner, body):
        row = r.db.execute('SELECT * FROM software_requests WHERE owner=? AND request_id=?', (owner, body['request_id'])).fetchone()
        if row and row['body_sha256'] != digest(body):
            raise IdentityError(409, 'ORIGINAL_REQUEST_BODY_CONFLICT')
        return row

    def execute(self, owner, body):
        self.validate(body)
        if body['op'] == 'retention.revoke':
            with self.open() as r:
                row = self.prior(r, owner, body)
            same = next((x for x in self.pending if x['owner'] == owner and x['body']['request_id'] == body['request_id']), None)
            if same and same['body_sha256'] != digest(body):
                raise IdentityError(409, 'ORIGINAL_REQUEST_BODY_CONFLICT')
            if not row and not same:
                self.pending.append(dict(owner=owner, body=body, body_sha256=digest(body)))
                self.save_pending()
        self.reconcile()
        return self.transaction(owner, body)

    def reconcile(self):
        for item in list(self.pending):
            self.transaction(item['owner'], item['body'])
            self.pending.remove(item)
            self.save_pending()

    def transaction(self, owner, body):
        with self.open() as r:
            r.db.execute('BEGIN IMMEDIATE')
            try:
                row = self.prior(r, owner, body)
                if row:
                    status, result, historical = row['http_status'], json.loads(row['result']), True
                else:
                    try:
                        result = self.business(r, owner, body)
                        status = 200
                    except RetentionError as e:
                        status = 404 if e.code == 'ASSET_NOT_FOUND' else 409 if e.code in ('IDEMPOTENCY_CONFLICT','CONSENT_IDEMPOTENCY_CONFLICT','STALE_CONSENT_EPOCH') else 403
                        result = dict(code=e.code)
                    if self.before_commit:
                        self.before_commit(body['op'])
                    r.db.execute('INSERT INTO software_requests VALUES(?,?,?,?,?)', (owner, body['request_id'], digest(body), status, json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(',', ':'))))
                    historical = False
                r.db.execute('COMMIT')
            except BaseException:
                r.db.execute('ROLLBACK')
                # Preserve the pinned A05 rollback rule even when our outer
                # receipt transaction fails after the nested business call.
                # Persist time only; no grant, asset or successful receipt.
                if r._observed_highwater:
                    r.db.execute('BEGIN IMMEDIATE')
                    try:
                        r.db.execute("UPDATE meta SET value=CAST(MAX(CAST(value AS INTEGER),?) AS TEXT) WHERE key='highwater_ms'", (r._observed_highwater,))
                        r.db.execute('COMMIT')
                    except BaseException:
                        r.db.execute('ROLLBACK')
                        raise
                raise
        return status, reply('ORIGINAL_REQUEST_REPLAY' if historical else 'REQUEST_RECORDED', account_id=owner, request_id=body['request_id'], body_sha256=digest(body), result=result, historical_receipt_only=historical, current_access_granted=False, retry_automatically=False)

    def business(self, r, owner, body):
        op, f = body['op'], body['fields']; principal = Principal(owner)
        if op == 'voice.candidate.synthetic':
            return asyncio.run(self.voice(owner, body['request_id'], f))
        if op == 'retention.revoke':
            return dict(code='RETENTION_REVOKED_LOCAL_PLAN', **r.revoke(principal, owner))
        if op == 'retention.consent.synthetic':
            result = r.consent(principal, owner, ConsentEvidence(NOTICE, NOTICE_SHA, body['request_id'], True), f['scopes'])
            return dict(code='SYNTHETIC_CONSENT_RECORDED', **result, real_consent_verified=False)
        if op == 'retention.register.plan':
            key = hashlib.sha256((owner+'\0'+f['recording_id']).encode()).hexdigest()
            refs = {layer: 'FIC-PLAN-'+layer+'-'+key for layer in ('primary_object', 'object_replica', 'backup')}
            asset = r.register(principal, owner, f['recording_id'], retention_days=f['retention_days'], consent_epoch=f['consent_epoch'], object_refs=refs)
            return dict(code='RETENTION_PLAN_REGISTERED', asset=asset, mode='plan', object_refs_are_synthetic=True, media_bytes_created=False, production_delete_enabled=False)
        if op == 'retention.check':
            return dict(code='RETENTION_ACCESS_DECISION_ONLY', **r.check_audio(principal, owner, f['asset_id']))
        raise IdentityError(400, 'UNKNOWN_SOFTWARE_OPERATION')

    async def voice(self, owner, rid, fields):
        fixture = fields['fixture_id']
        asr = ProviderResponse('FIC-ASR-'+rid, {'text': 'FIC 合成语音占位'})
        if fixture == 'FIC-VOICE-TIMEOUT':
            asr = ('sleep', self.limits.stage_timeout_seconds*3, asr)
        intent = dict(candidate_action='message_candidate', target_alias='虚构乙（未信任别名，需手选）', content='FIC 语音草稿：纸月亮亮起了。', actor='FIC-IGNORED-MODEL-ACTOR', recipient_id='FIC-IGNORED-MODEL-RECIPIENT')
        if fixture == 'FIC-VOICE-BAD-INTENT':
            intent['candidate_action'] = 'send_now'
        runtime = VoiceRuntime(FakeProvider([asr]), FakeProvider([ProviderResponse('FIC-LLM-'+rid, intent)]), FakeProvider([ProviderResponse('FIC-TTS-'+rid, {'synthetic_speech': 'FIC 仅文字占位，未生成声音'})]), self.limits)
        runtime.create_session(rid)
        result = await runtime.run(rid, b'FIC GENERATED NON-AUDIO INPUT', online=True, synthetic=True)
        candidate = asdict(candidate_from_runtime(result)) if result.state == 'READY' else None
        return dict(code='UNTRUSTED_VOICE_CANDIDATE_ONLY' if candidate else 'NO_VOICE_CANDIDATE', account_id=owner, client_context_id=fields['client_context_id'], client_edit_generation=fields['client_edit_generation'], state=result.state, candidate=candidate, provider_calls=result.provider_calls, stage_attempts=result.stage_attempts, reason=result.reason, providers='A03_FAKE_ONLY', audio_uploaded=False, synthetic_speech=result.synthetic_speech, proposal_created=False, message_created=False, confirmation_performed=False)

    def query(self, owner, rid):
        # Reconcile only already-durable restrictive work; never resend a
        # positive request when its response is unknown.
        if any(x['owner']==owner and x['body']['request_id']==rid for x in self.pending):
            self.reconcile()
        with self.open() as r:
            row = r.db.execute('SELECT * FROM software_requests WHERE owner=? AND request_id=?', (owner, rid)).fetchone()
        if not row:
            return reply('RESTRICTION_PENDING_SQL' if any(x['owner']==owner and x['body']['request_id']==rid for x in self.pending) else 'NOT_RECORDED_AT_QUERY', request_id=rid, may_still_arrive=True, retry_automatically=False, current_access_granted=False)
        return reply('ORIGINAL_REQUEST_RECORDED', request_id=rid, body_sha256=row['body_sha256'], http_status=row['http_status'], result=json.loads(row['result']), historical_receipt_only=True, current_access_granted=False, retry_automatically=False)

    def state(self, owner):
        with self.open() as r:
            grant = r.db.execute('SELECT active,epoch,scopes FROM grants WHERE owner=?', (owner,)).fetchone()
            assets = [dict(x) for x in r.db.execute('SELECT * FROM assets WHERE owner=? ORDER BY anchor_ms,id', (owner,))]
        return reply('OWN_RETENTION_PLAN_STATE', account_id=owner, mode='plan', notice_id=NOTICE, notice_text=NOTICE_TEXT, notice_sha256=NOTICE_SHA, available_scopes=sorted(SCOPES), retention_days_choices=[14,30], retention_days_default=None, consent=dict(active=bool(grant and grant['active'] and not self.closed(owner)), epoch=grant['epoch'] if grant else 0, scopes=json.loads(grant['scopes']) if grant else []), assets=assets, restriction_pending=self.closed(owner), production_delete_enabled=False, media_bytes_created=False)

    def cleanup_plan(self):
        self.reconcile()
        with self.open() as r:
            worker = Principal('FIC-OWNED-PLAN-WORKER', frozenset({'cleanup_worker'}))
            due = r.schedule_due(worker)
            result = r.run_cleanup(worker)
            return dict(scheduled=due, result=result, plan=r.deletion_plan(worker), production_delete_enabled=False)
