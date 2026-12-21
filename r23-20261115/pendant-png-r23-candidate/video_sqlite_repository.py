"""Candidate A08 schema adapter: atomic business writes plus redacted receipts.

The pinned upstream constructor creates its three original tables in a NEW own
database. Its per-method commits cannot compose with our request ledger, so the
adapter overrides writes to use a single BEGIN IMMEDIATE connection. No upstream
FicAuthority or SyntheticPairService is instantiated.
"""
from contextlib import closing,contextmanager
from pathlib import Path
import hashlib,json,os,secrets,sqlite3,threading
from vendor.a08_sqlite_cleanup.synthetic_backend import SQLitePairRepository
from identity_service import IdentityError
from video_repository_contract import PairPrincipal

SOURCE_SHA='0470fccf4bb7286910277f1ce6887349bd8b60bc68da754e87c6227b5ce92302'
APP_ID=0x50563232
SCHEMA=2
def unavailable():raise IdentityError(403,'PAIRING_VIDEO_NOT_AVAILABLE')
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def fingerprint(profile):return hashlib.sha256(canonical(profile).encode()).hexdigest()

def safe_path(path):
    path=Path(os.path.abspath(path))
    for part in (path,*path.parents):
        if part.exists() and (part.is_symlink() or part.is_junction()):raise ValueError('OWN_ROOT_NO_LINKS_REQUIRED')
    if path.is_file() and path.stat().st_nlink!=1:raise ValueError('OWN_DB_NO_HARDLINK_REQUIRED')
    return path

class SQLitePairingCandidate(SQLitePairRepository):
    repository_kind='A08_SQLITE_ADAPTER_CANDIDATE'
    durability_implemented=True
    durability_accepted=False

    def __init__(self,root,profile,*,new,clock):
        source=Path(__file__).parent/'vendor/a08_sqlite_cleanup/synthetic_backend.py'
        if hashlib.sha256(source.read_bytes()).hexdigest()!=SOURCE_SHA:raise ValueError('A08_SOURCE_HASH_MISMATCH')
        self.root=safe_path(root);self.path=str(safe_path(self.root/'pairing.sqlite'))
        self.profile_sha=fingerprint(profile);self.clock=clock;self.observed=0
        self.lock=threading.RLock();self.local=threading.local();self.before_commit=None;self.closed=False
        if new:
            if self.root.exists():raise ValueError('NEW_OWN_VIDEO_ROOT_REQUIRED')
            self.root.mkdir(parents=True)
        else:self.inspect(self.root,profile)
        lockpath=safe_path(self.root/'.writer-lock')
        self.lockfile=open(lockpath,'a+b');self.lockfile.seek(0)
        # Windows byte-range locks also prohibit reads through another handle.
        # Size inspection leaves the held byte alone when checking a second owner.
        if os.fstat(self.lockfile.fileno()).st_size==0:self.lockfile.write(b'0');self.lockfile.flush()
        self.lockfile.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.lockfile.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lockfile.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError):
            self.lockfile.close();raise ValueError('VIDEO_REPOSITORY_ALREADY_OWNED') from None
        try:
            if new:
                # This is the exact upstream constructor, not a copied substitute.
                super().__init__(self.path)
                self.epoch='FIC-PV-REPO-'+secrets.token_hex(16)
                with closing(self.connect()) as db,db:
                    db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA application_id='+str(APP_ID))
                    db.executescript('''
                      CREATE TABLE repository_meta(id INTEGER PRIMARY KEY CHECK(id=1),schema_version INTEGER NOT NULL,instance TEXT NOT NULL,profile_sha TEXT NOT NULL,highwater INTEGER NOT NULL);
                      CREATE TABLE invite_policy(token_hash TEXT PRIMARY KEY,rule TEXT NOT NULL,policy_revision INTEGER NOT NULL);
                      CREATE TABLE pair_metadata(pair_id TEXT PRIMARY KEY,rule TEXT NOT NULL,policy_revision INTEGER NOT NULL,pair_revision INTEGER NOT NULL CHECK(pair_revision>0));
                      CREATE TABLE link_metadata(token_hash TEXT PRIMARY KEY,pair_revision INTEGER NOT NULL);
                      CREATE TABLE request_receipts(owner TEXT NOT NULL,request_id TEXT NOT NULL,body_sha256 TEXT NOT NULL,status INTEGER NOT NULL,result_json TEXT NOT NULL,PRIMARY KEY(owner,request_id));
                    ''')
                    db.execute('INSERT INTO repository_meta VALUES(1,?,?,?,?)',(SCHEMA,self.epoch,self.profile_sha,0))
                marker=dict(schema=SCHEMA,instance=self.epoch,profile_sha=self.profile_sha,source_sha256=SOURCE_SHA)
                with open(self.root/'.a08-pairing-repository.json','x',encoding='utf-8') as f:
                    f.write(canonical(marker)+'\n');f.flush();os.fsync(f.fileno())
                self.write_floor(0)
            else:
                self.epoch=self.inspect(self.root,profile)['instance'];self.observed=self.read_floor()
        except BaseException:self.close();raise

    @staticmethod
    def inspect(root,profile):
        root=safe_path(root);path=safe_path(root/'pairing.sqlite');marker=safe_path(root/'.a08-pairing-repository.json')
        m=json.loads(marker.read_text(encoding='utf-8'))
        if set(m)!={'schema','instance','profile_sha','source_sha256'} or m['schema']!=SCHEMA or m['profile_sha']!=fingerprint(profile) or m['source_sha256']!=SOURCE_SHA:raise ValueError('OWN_VIDEO_PROFILE_OR_SCHEMA_MISMATCH')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.25)) as db:
            if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID:raise ValueError('OWN_VIDEO_DATABASE_REQUIRED')
            row=db.execute('SELECT schema_version,instance,profile_sha FROM repository_meta WHERE id=1').fetchone()
            if row!=(SCHEMA,m['instance'],m['profile_sha']):raise ValueError('OWN_VIDEO_INSTANCE_MISMATCH')
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('VIDEO_DATABASE_INTEGRITY_FAILURE')
            expected={'invites','pairs','links','repository_meta','invite_policy','pair_metadata','link_metadata','request_receipts'}
            if {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}!=expected:raise ValueError('EXACT_VIDEO_SCHEMA_REQUIRED')
            sql_time=db.execute('SELECT highwater FROM repository_meta WHERE id=1').fetchone()[0]
        floor=json.loads(safe_path(root/'.time-floor.json').read_text(encoding='utf-8'))
        if set(floor)!={'instance','profile_sha','highwater'} or floor['instance']!=m['instance'] or floor['profile_sha']!=m['profile_sha'] or type(floor['highwater']) is not int or floor['highwater']<sql_time:raise ValueError('VIDEO_TIME_FLOOR_MISMATCH')
        return m

    def read_floor(self):
        try:
            f=json.loads(safe_path(self.root/'.time-floor.json').read_text(encoding='utf-8'))
            if set(f)!={'instance','profile_sha','highwater'} or f['instance']!=self.epoch or f['profile_sha']!=self.profile_sha or type(f['highwater']) is not int or f['highwater']<0:raise ValueError('floor')
            return f['highwater']
        except (OSError,ValueError,TypeError):raise RuntimeError('VIDEO_TIME_FLOOR_UNAVAILABLE') from None

    def write_floor(self,value):
        # The writer lock serializes this restriction-only metadata. Write and
        # fsync before attempting SQLite so a busy DB cannot lose observed time
        # across process death. This never queues a positive business action.
        target=safe_path(self.root/'.time-floor.json');temporary=safe_path(self.root/('.time-floor-'+secrets.token_hex(12)+'.tmp'))
        try:
            with open(temporary,'x',encoding='utf-8') as f:
                f.write(canonical(dict(instance=self.epoch,profile_sha=self.profile_sha,highwater=value))+'\n');f.flush();os.fsync(f.fileno())
            os.replace(temporary,target)
        except OSError:raise RuntimeError('VIDEO_TIME_FLOOR_UNAVAILABLE') from None

    def observe_clock(self):
        floor=self.read_floor();self.observed=max(self.observed,floor,int(self.clock()))
        if self.observed>floor:self.write_floor(self.observed)
        return self.observed

    def connect(self):
        db=sqlite3.connect(Path(self.path).as_uri()+'?mode=rw',uri=True,timeout=.25)
        db.row_factory=sqlite3.Row;db.execute('PRAGMA synchronous=FULL');return db

    @contextmanager
    def reading(self):
        if getattr(self.local,'db',None) is not None:yield self.local.db
        else:
            with self.lock,closing(self.connect()) as db:yield db

    def writing(self):
        db=getattr(self.local,'db',None)
        if db is None:raise RuntimeError('REQUEST_TRANSACTION_REQUIRED')
        return db

    def now(self):
        with self.lock:
            self.observe_clock()
            def advance(db):
                high=db.execute('SELECT highwater FROM repository_meta WHERE id=1').fetchone()[0]
                self.observed=max(self.observed,high)
                if self.observed>self.read_floor():self.write_floor(self.observed)
                db.execute('UPDATE repository_meta SET highwater=? WHERE id=1',(self.observed,))
            if getattr(self.local,'db',None) is not None:advance(self.local.db)
            else:
                with closing(self.connect()) as db,db:db.execute('BEGIN IMMEDIATE');advance(db)
            return self.observed

    @staticmethod
    def receipt(row):
        if row is None:return None
        return dict(body_sha256=row['body_sha256'],status=row['status'],result=json.loads(row['result_json']))

    def query_request(self,owner,rid):
        with self.reading() as db:return self.receipt(db.execute('SELECT * FROM request_receipts WHERE owner=? AND request_id=?',(owner,rid)).fetchone())

    def execute(self,owner,rid,body_sha256,action):
        with self.lock:
            self.observe_clock()
            return self.execute_observed(owner,rid,body_sha256,action)

    def execute_observed(self,owner,rid,body_sha256,action):
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE');self.local.db=db
            try:
                old=self.receipt(db.execute('SELECT * FROM request_receipts WHERE owner=? AND request_id=?',(owner,rid)).fetchone())
                if old:
                    if old['body_sha256']!=body_sha256:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
                    db.rollback();return old['status'],old['result'],True
                self.now();db.execute('SAVEPOINT business')
                try:status,result=action()
                except IdentityError as e:
                    db.execute('ROLLBACK TO business');status,result=e.status,dict(code=e.code)
                # Time is the sole monotone metadata allowed to survive denial.
                db.execute('UPDATE repository_meta SET highwater=max(highwater,?) WHERE id=1',(self.observed,))
                persisted={k:v for k,v in result.items() if k not in ('invite_code','handle')}
                if len(persisted)!=len(result):persisted['secret_material_not_replayed']=True
                db.execute('INSERT INTO request_receipts VALUES(?,?,?,?,?)',(owner,rid,body_sha256,status,canonical(persisted)))
                if self.before_commit:self.before_commit()
                db.commit();return status,result,False
            except BaseException:
                db.rollback()
                # Failed receipt/business transaction must not rewind observed expiry.
                if self.observed:
                    with db:db.execute('UPDATE repository_meta SET highwater=max(highwater,?) WHERE id=1',(self.observed,))
                raise
            finally:self.local.db=None

    def make_invite(self,token_hash,creator,target,expires,policy):
        db=self.writing();db.execute('INSERT INTO invites VALUES(?,?,?,?,?,?,0)',(token_hash,creator.account,creator.device,target.account,target.device,expires))
        db.execute('INSERT INTO invite_policy VALUES(?,?,?)',(token_hash,policy['rule'],policy['revision']))

    def accept(self,token_hash,target,now,pair_id,eligible,policy_current):
        db=self.writing();v=db.execute('SELECT i.*,p.rule,p.policy_revision FROM invites i JOIN invite_policy p USING(token_hash) WHERE token_hash=?',(token_hash,)).fetchone()
        if not v:unavailable()
        creator=PairPrincipal(v['a'],v['ad']);policy=dict(rule=v['rule'],revision=v['policy_revision'])
        if v['used'] or now>=v['expires'] or (v['b'],v['bd'])!=(target.account,target.device) or not eligible(creator) or not eligible(target) or not policy_current(creator,target,policy):unavailable()
        db.execute('INSERT INTO pairs VALUES(?,?,?,?,?,NULL,0)',(pair_id,v['a'],v['ad'],v['b'],v['bd']))
        db.execute('INSERT INTO pair_metadata VALUES(?,?,?,1)',(pair_id,policy['rule'],policy['revision']))
        db.execute('UPDATE invites SET used=1 WHERE token_hash=?',(token_hash,));return pair_id

    @staticmethod
    def pair_row(r):
        if r is None:return None
        if r['choice'] not in (None,'PLAY','SKIP') or r['revoked'] not in (0,1) or type(r['pair_revision']) is not int or r['pair_revision']<1:raise RuntimeError('VIDEO_ROW_INVALID')
        return dict(id=r['id'],creator=PairPrincipal(r['a'],r['ad']),target=PairPrincipal(r['b'],r['bd']),choice=r['choice'],revoked=bool(r['revoked']),revision=r['pair_revision'],policy=dict(rule=r['rule'],revision=r['policy_revision']))

    def get_pair(self,pair_id):
        with self.reading() as db:return self.pair_row(db.execute('SELECT p.*,m.rule,m.policy_revision,m.pair_revision FROM pairs p JOIN pair_metadata m ON m.pair_id=p.id WHERE p.id=?',(pair_id,)).fetchone())

    def list_pairs(self):
        with self.reading() as db:return [self.pair_row(r) for r in db.execute('SELECT p.*,m.rule,m.policy_revision,m.pair_revision FROM pairs p JOIN pair_metadata m ON m.pair_id=p.id ORDER BY p.id')]

    def owns(self,pair_id,principal):
        p=self.get_pair(pair_id)
        if not p or p['revoked'] or principal not in (p['creator'],p['target']):unavailable()
        return p

    def select(self,pair_id,principal,choice):
        self.owns(pair_id,principal)
        if choice not in ('PLAY','SKIP'):unavailable()
        db=self.writing();db.execute('UPDATE pairs SET choice=? WHERE id=?',(choice,pair_id));db.execute('UPDATE pair_metadata SET pair_revision=pair_revision+1 WHERE pair_id=?',(pair_id,))

    def revoke(self,pair_id,principal):
        self.owns(pair_id,principal);db=self.writing();db.execute('UPDATE pairs SET revoked=1 WHERE id=?',(pair_id,));db.execute('UPDATE pair_metadata SET pair_revision=pair_revision+1 WHERE pair_id=?',(pair_id,))

    def put_link(self,token_hash,pair_id,principal,session_binding,expires,pair_revision):
        p=self.owns(pair_id,principal)
        if p['choice'] is None or p['revision']!=pair_revision:unavailable()
        db=self.writing();db.execute('INSERT INTO links VALUES(?,?,?,?,?,?)',(token_hash,pair_id,principal.account,principal.device,session_binding,expires));db.execute('INSERT INTO link_metadata VALUES(?,?)',(token_hash,pair_revision))

    def get_link(self,token_hash):
        with self.reading() as db:
            r=db.execute('SELECT l.*,m.pair_revision FROM links l JOIN link_metadata m USING(token_hash) WHERE token_hash=?',(token_hash,)).fetchone()
            return None if r is None else dict(pair_id=r['pair_id'],principal=PairPrincipal(r['account'],r['device']),session_binding=r['session_hash'],expires=r['expires'],pair_revision=r['pair_revision'])

    def close(self):
        if not self.closed:
            self.closed=True
            if not self.lockfile.closed:
                self.lockfile.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(self.lockfile.fileno(),msvcrt.LK_UNLCK,1)
                else:
                    import fcntl
                    fcntl.flock(self.lockfile.fileno(),fcntl.LOCK_UN)
                self.lockfile.close()
