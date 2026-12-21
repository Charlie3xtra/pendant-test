"""Private, real local text-message workflow with explicit FIC policy facts."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import hashlib,json,re,secrets,sqlite3
from urllib.parse import urlsplit
from core import A,B
from identity_service import IdentityError
from album_service import digest,valid_key
from media_service import MediaGateway,MediaHandler
from account_device_service import AccountServer
from contact_store import ContactStore,ContactJournal

ROOT=Path(__file__).resolve().parent
VERSION='pendant-contact-message-http/0.1';PURPOSE='CONTACT_TEXT_SYNTHETIC_PREVIEW_CONFIRM';SCOPE='SYNTHETIC_ONLY'
OPS={'message.edit':{'client_context_id','client_edit_generation'},'message.preview':{'contact_entry_id','expected_directory_revision','client_context_id','client_edit_generation','text'},'message.confirm.synthetic':{'proposal_id','expected_revision','expected_digest','preview_challenge','client_edit_generation','confirmed','confirmation_kind'},'message.cancel':{'proposal_id','expected_revision'}}
def response(code,**kw):return dict(scope=SCOPE,interface_version=VERSION,code=code,**kw)
def denied():raise IdentityError(403,'CONTACT_NOT_AUTHORIZED_OR_NOT_FOUND')

@dataclass(frozen=True)
class ContactConfig:
    max_text_codepoints:int
    preview_ttl_seconds:int
    def __post_init__(self):
        if type(self.max_text_codepoints) is not int or not 1<=self.max_text_codepoints<=4096 or type(self.preview_ttl_seconds) is not int or not 1<=self.preview_ttl_seconds<=3600:raise ValueError('EXPLICIT_BOUNDED_CONTACT_EXPERIMENT_CONFIG_REQUIRED')

def validate_profile(value,config):
    p=json.loads(json.dumps(value,ensure_ascii=False));required={'scope','version','revision','description','directories','permissions','experimental_config','not_production_defaults'}
    if set(p)!=required or p['scope']!=SCOPE or p['version']!='contact-message-fic/0.1' or p['not_production_defaults'] is not True or set(p['directories'])!={'FIC-U-A','FIC-U-B','FIC-U-C'}:raise ValueError('EXPLICIT_FIC_CONTACT_PROFILE_REQUIRED')
    if p['experimental_config']!=dict(max_text_codepoints=config.max_text_codepoints,preview_ttl_seconds=config.preview_ttl_seconds):raise ValueError('PROFILE_CONFIG_MISMATCH')
    ids={}
    for owner,entries in p['directories'].items():
        if not isinstance(entries,list) or len(entries)>16:raise ValueError('BOUNDED_FIC_DIRECTORY_REQUIRED')
        for e in entries:
            if set(e)!={'id','target','label'} or not valid_key(e['id']) or e['id'] in ids or e['target'] not in p['directories'] or e['target']==owner or not isinstance(e['label'],str) or not 1<=len(e['label'])<=80:raise ValueError('INVALID_FIC_CONTACT_ENTRY')
            ids[e['id']]=owner
    seen=set()
    for x in p['permissions']:
        if set(x)!={'owner','entry','decision','revision','rule'} or ids.get(x['entry'])!=x['owner'] or x['entry'] in seen or x['decision'] not in ('ALLOW','DENY','UNRESOLVED') or x['revision']!=1 or not valid_key(x['rule']):raise ValueError('EXPLICIT_FIC_POLICY_FACT_REQUIRED')
        seen.add(x['entry'])
    return p

class ContactGateway(MediaGateway):
    JOURNAL=ContactJournal
    def __init__(self,db,config,contact_config,profile,provision=None,clock=None):
        if not isinstance(contact_config,ContactConfig):raise ValueError('EXPLICIT_CONTACT_CONFIG_REQUIRED')
        self.contact_config=contact_config;self.contact_profile=validate_profile(profile,contact_config);fp=digest(self.contact_profile)
        self.STORE=lambda path:ContactStore(path,self.contact_profile,fp)
        self.contact_edit_closed={};self.contact_cancelled=set();self.contact_policy_closed={};self.contact_dir_closed={}
        super().__init__(db,config,provision,clock)
        for e in self.journal.entries:self.remember_contact(e['intent'])
    def remember_contact(self,i):
        k=i['kind'];owner=i.get('account_id')
        if k=='contact_edit':
            key=(owner,i['session_id'],i['context_id']);self.contact_edit_closed[key]=max(i['generation'],self.contact_edit_closed.get(key,0))
        elif k=='contact_cancel':self.contact_cancelled.add(i['proposal_id'])
        elif k=='contact_policy_revoke':self.contact_policy_closed[(owner,i['entry_id'])]=i['expected_revision']+1
        elif k=='contact_directory_bump':self.contact_dir_closed[owner]=i['expected_revision']+1
    def identity_me(self,p):
        r=super().identity_me(p);r['boundaries']['contact_messages']=VERSION;r['boundaries']['contact_policy']='EXPLICIT_FIC_FACTS_NOT_GENERAL_FRIEND_RULES';return r
    def permission(self,db,owner,entry):
        r=db.execute('SELECT * FROM contact_permissions WHERE owner=? AND entry_id=?',(owner,entry)).fetchone()
        if not r:return 'UNRESOLVED',0,None
        closed=self.contact_policy_closed.get((owner,entry),0)
        if closed>r['revision']:return 'DENY',closed,r['rule_ref']
        return r['decision'],r['revision'],r['rule_ref']
    def directory_revision(self,db,owner):
        r=db.execute('SELECT revision FROM contact_directories WHERE owner=?',(owner,)).fetchone()
        if not r:denied()
        return max(r[0],self.contact_dir_closed.get(owner,0))
    def runtime_pair(self,db,owner,target,check_online=True):
        self.store.require_system_user(owner,db);self.store.require_system_user(target,db)
        def resolve(account):
            rows=db.execute('SELECT device_id FROM identity_device_access WHERE owner_id=? AND device_id IN (?,?)',(account,A,B)).fetchall()
            if len(rows)!=1:raise IdentityError(409,'SUPPORTED_MESSAGE_DESTINATION_UNAVAILABLE')
            return rows[0][0]
        sender,recipient=resolve(owner),resolve(target)
        self.require_device(dict(account_id=owner),sender);self.require_device(dict(account_id=target),recipient)
        if not self.allowed():raise IdentityError(403,'CURRENT_MESSAGE_RUNTIME_PERMISSION_DENIED')
        if check_online and not self.engine.devices[sender]['online']:raise IdentityError(409,'OFFLINE_NOT_QUEUED')
        return sender,recipient
    def resolve_entry(self,db,owner,entry_id,expected_dir=None):
        e=db.execute('SELECT * FROM contact_entries WHERE owner=? AND id=?',(owner,entry_id)).fetchone()
        if not e:denied()
        rev=self.directory_revision(db,owner)
        if expected_dir is not None and expected_dir!=rev:raise IdentityError(409,'DIRECTORY_CHANGED_NEW_PREVIEW_REQUIRED')
        decision,policy,rule=self.permission(db,owner,entry_id)
        if decision!='ALLOW':raise IdentityError(403,'EXPLICIT_CONTACT_PERMISSION_REQUIRED')
        sender,recipient=self.runtime_pair(db,owner,e['target'])
        return e,rev,policy,rule,sender,recipient
    def get_contacts(self,p,path,q):
        owner=p['account_id'];self.store.require_system_user(owner)
        if self.journal.failed:raise IdentityError(503,'CONTACT_SAFETY_UNAVAILABLE')
        with closing(self.connection()) as db:
            db.execute('BEGIN')
            if path=='/api/contacts' and not q:
                rev=self.directory_revision(db,owner);entries=[]
                for e in db.execute('SELECT * FROM contact_entries WHERE owner=? ORDER BY rowid',(owner,)):
                    decision,policy,_=self.permission(db,owner,e['id']);entries.append(dict(entry_id=e['id'],display_label=e['label'],target_account=e['target'],policy_decision=decision,policy_revision=policy,runtime_supported=e['target'] in ('FIC-U-A','FIC-U-B') and owner in ('FIC-U-A','FIC-U-B')))
                return 200,response('OWN_PRESET_CONTACTS',account_id=owner,directory_revision=rev,contacts=entries,policy_is_explicit_fixture=True,runtime_ready=self.allowed(),max_text_codepoints=self.contact_config.max_text_codepoints,preview_ttl_seconds=self.contact_config.preview_ttl_seconds)
            if path=='/api/contact-messages/inbox' and not q:
                messages=[]
                for m in db.execute('SELECT * FROM contact_messages WHERE recipient=? ORDER BY rowid',(owner,)):
                    try:
                        self.store.require_system_user(m['sender'],db);decision,revision,_=self.permission(db,m['sender'],m['entry_id'])
                        if decision!='ALLOW' or revision!=m['policy_revision']:continue
                        self.runtime_pair(db,m['sender'],owner,check_online=False)
                    except IdentityError:continue
                    messages.append(dict(message_id=m['id'],proposal_id=m['proposal_id'],sender_account=m['sender'],recipient_account=m['recipient'],text=m['text'],text_sha256=m['text_sha256'],created_at=m['created_at'],state='LOCAL_SERVER_COMMITTED',device_delivered=False,presented=False,human_read=False))
                return 200,response('OWN_AUTHORIZED_INBOX',account_id=owner,messages=messages,device_delivery_claimed=False)
            if path=='/api/contact-messages/request' and set(q)=={'request_id'} and valid_key(q['request_id']):
                r=db.execute('SELECT * FROM contact_requests WHERE owner=? AND request_id=?',(owner,q['request_id'])).fetchone()
                if not r:return 200,response('NOT_RECORDED_AT_QUERY',request_id=q['request_id'],may_still_arrive=True,retry_automatically=False,current_access_granted=False)
                return 200,response('ORIGINAL_REQUEST_RECORDED',request_id=r['request_id'],body_sha256=r['body_sha256'],http_status=r['http_status'],result=json.loads(r['result']),historical_receipt_only=True,current_access_granted=False,retry_automatically=False)
        raise IdentityError(400,'EXACT_CONTACT_QUERY_REQUIRED')
    def validate_contact_command(self,b):
        if not isinstance(b,dict) or set(b)!={'scope','protocol_version','request_id','op','fields'} or b['scope']!=SCOPE or b['protocol_version']!=VERSION or not valid_key(b['request_id']) or b['op'] not in OPS or not isinstance(b['fields'],dict) or set(b['fields'])!=OPS[b['op']]:raise IdentityError(400,'EXACT_CONTACT_COMMAND_REQUIRED')
        f=b['fields']
        for k,v in f.items():
            if k in ('expected_revision','expected_directory_revision','client_edit_generation'):
                if type(v) is not int or not 1<=v<=2147483647:raise IdentityError(400,'POSITIVE_REVISION_REQUIRED')
            elif k=='confirmed':
                if type(v) is not bool:raise IdentityError(400,'EXPLICIT_BOOLEAN_REQUIRED')
            elif k=='text':
                if not isinstance(v,str) or not v.strip() or len(v)>self.contact_config.max_text_codepoints:raise IdentityError(400,'BOUNDED_COMPLETE_TEXT_REQUIRED')
            elif k=='expected_digest':
                if not isinstance(v,str) or not re.fullmatch('[0-9a-f]{64}',v):raise IdentityError(400,'EXACT_DIGEST_REQUIRED')
            elif k=='confirmation_kind':
                if v!='FIC_VIRTUAL_BUTTON_ONLY':raise IdentityError(400,'SYNTHETIC_CONFIRMATION_ONLY')
            elif not valid_key(v):raise IdentityError(400,'BOUNDED_FIC_REFERENCE_REQUIRED')
    def contact_prior(self,db,owner,rid,h):
        r=db.execute('SELECT * FROM contact_requests WHERE owner=? AND request_id=?',(owner,rid)).fetchone()
        if not r:return None
        if r['body_sha256']!=h:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
        return r['http_status'],response('ORIGINAL_REQUEST_REPLAY',request_id=rid,body_sha256=h,result=json.loads(r['result']),historical_receipt_only=True,current_access_granted=False,retry_automatically=False)
    def contact_command(self,p,b):
        with self.lock:
            self.store.require_system_user(p['account_id']);self.validate_contact_command(b);owner=p['account_id'];h=digest(b)
            with closing(self.connection()) as db:
                old=self.contact_prior(db,owner,b['request_id'],h)
                if old:return old
            pending=next((e['intent'] for e in self.journal.entries if e['intent'].get('account_id')==owner and e['intent'].get('request_id')==b['request_id'] and e['intent']['kind'].startswith('contact_')),None)
            if pending:
                if pending['body_sha256']!=h:raise IdentityError(409,'ORIGINAL_REQUEST_BODY_CONFLICT')
                self.sql()
                with closing(self.connection()) as db:return self.contact_prior(db,owner,b['request_id'],h)
            if b['op'] in ('message.edit','message.cancel'):
                restricted=self.restrict_contact(p,b,h)
                if restricted is not None:return restricted
            self.sql()
            with closing(self.connection()) as db,db:
                db.execute('BEGIN IMMEDIATE');old=self.contact_prior(db,owner,b['request_id'],h)
                if old:return old
                db.execute('SAVEPOINT contact_business')
                try:status,result=self.apply_contact(db,p,b['op'],b['fields'])
                except IdentityError as e:db.execute('ROLLBACK TO contact_business');status=e.status;result=dict(code=e.code)
                db.execute('RELEASE contact_business');db.execute('INSERT INTO contact_requests VALUES(?,?,?,?,?)',(owner,b['request_id'],h,status,json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'))))
            return status,response('REQUEST_RECORDED',request_id=b['request_id'],body_sha256=h,result=result,retry_automatically=False)
    def apply_contact(self,db,p,op,f):
        owner=p['account_id'];sid=p['session_id']
        if op=='message.edit':return 200,dict(code='EDIT_GENERATION_ALREADY_COVERED',generation=f['client_edit_generation'])
        if op=='message.preview':
            e,dirrev,policy,rule,sender,recipient=self.resolve_entry(db,owner,f['contact_entry_id'],f['expected_directory_revision']);key=(owner,sid,f['client_context_id']);row=db.execute('SELECT * FROM contact_drafts WHERE owner=? AND session_id=? AND context_id=?',key).fetchone();gen=f['client_edit_generation']
            if gen<max(row['generation'] if row else 0,self.contact_edit_closed.get(key,0)):raise IdentityError(409,'STALE_EDIT_GENERATION')
            pid='FIC-CONTACT-P-'+secrets.token_hex(12);challenge='FIC-CONTACT-C-'+secrets.token_hex(12)
            runtime_binding=dict(authority_revision=self.engine.authority['revision'],sender_control_revision=self.access_effective[sender]['revision'],recipient_control_revision=self.access_effective[recipient]['revision'],sender_grant_revision=self.engine.devices[sender]['grant']['revision'],recipient_grant_revision=self.engine.devices[recipient]['grant']['revision'])
            bound=dict(purpose=PURPOSE,proposal_id=pid,revision=1,sender_account=owner,sender_device=sender,recipient_account=e['target'],recipient_device=recipient,recipient_label=e['label'],contact_entry_id=e['id'],directory_revision=dirrev,policy_revision=policy,policy_rule_ref=rule,runtime_binding=runtime_binding,text=f['text'],text_sha256=hashlib.sha256(f['text'].encode('utf-8')).hexdigest(),client_context_id=f['client_context_id'],client_edit_generation=gen,created_at=self.now(),expires_at=self.now()+self.contact_config.preview_ttl_seconds,service_epoch=self.identity_epoch,session_binding=hashlib.sha256(sid.encode()).hexdigest(),preview_challenge=challenge,confirmation_kind='FIC_VIRTUAL_BUTTON_ONLY')
            h=digest(bound);db.execute("UPDATE contact_proposals SET state='SUPERSEDED' WHERE owner=? AND session_id=? AND context_id=? AND state='PREVIEW'",key)
            db.execute('INSERT OR REPLACE INTO contact_drafts VALUES(?,?,?,?,?)',(*key,gen,pid));db.execute("INSERT INTO contact_proposals VALUES(?,?,?,?,?,?,?,?, 'PREVIEW',NULL)",(pid,owner,sid,self.identity_epoch,f['client_context_id'],gen,json.dumps(bound,ensure_ascii=False,sort_keys=True,separators=(',',':')),h))
            return 201,dict(code='CONTACT_PREVIEW_ONLY',preview=dict(**bound,digest=h),message_created=False)
        row=db.execute('SELECT * FROM contact_proposals WHERE id=? AND owner=?',(f['proposal_id'],owner)).fetchone()
        if not row:denied()
        bound=json.loads(row['binding'])
        if op=='message.cancel':return 200,dict(code='ALREADY_COMMITTED_QUERY_ONLY' if row['message_id'] else 'ALREADY_CLOSED',proposal_id=row['id'],message_id=row['message_id'],historical_receipt_only=True,current_access_granted=False)
        if row['session_id']!=sid or row['service_epoch']!=self.identity_epoch:denied()
        if f['confirmed'] is not True or f['expected_revision']!=bound['revision'] or not secrets.compare_digest(f['expected_digest'],row['digest']) or not secrets.compare_digest(f['preview_challenge'],bound['preview_challenge']) or f['client_edit_generation']!=bound['client_edit_generation']:raise IdentityError(403,'CONFIRMATION_MISMATCH')
        if row['message_id']:return 200,dict(code='QUERY_ORIGINAL_ONLY',message_id=row['message_id'],historical_receipt_only=True,current_access_granted=False)
        if row['state']!='PREVIEW' or row['id'] in self.contact_cancelled:raise IdentityError(409,'NEW_PREVIEW_REQUIRED')
        if self.now()>=bound['expires_at']:raise IdentityError(409,'PREVIEW_EXPIRED_NEW_PREVIEW_REQUIRED')
        key=(owner,sid,row['context_id']);draft=db.execute('SELECT * FROM contact_drafts WHERE owner=? AND session_id=? AND context_id=?',key).fetchone()
        if not draft or draft['current_proposal']!=row['id'] or draft['generation']!=row['generation'] or self.contact_edit_closed.get(key,0)>row['generation']:raise IdentityError(409,'STALE_EDIT_GENERATION')
        e,dirrev,policy,rule,sender,recipient=self.resolve_entry(db,owner,bound['contact_entry_id'],bound['directory_revision'])
        current_runtime=dict(authority_revision=self.engine.authority['revision'],sender_control_revision=self.access_effective[sender]['revision'],recipient_control_revision=self.access_effective[recipient]['revision'],sender_grant_revision=self.engine.devices[sender]['grant']['revision'],recipient_grant_revision=self.engine.devices[recipient]['grant']['revision'])
        if current_runtime!=bound['runtime_binding']:raise IdentityError(409,'RUNTIME_PERMISSION_CHANGED_NEW_PREVIEW_REQUIRED')
        if policy!=bound['policy_revision'] or rule!=bound['policy_rule_ref'] or e['target']!=bound['recipient_account'] or e['label']!=bound['recipient_label'] or sender!=bound['sender_device'] or recipient!=bound['recipient_device']:raise IdentityError(409,'CURRENT_BINDING_CHANGED_NEW_PREVIEW_REQUIRED')
        mid='FIC-CONTACT-M-'+secrets.token_hex(12);db.execute('INSERT INTO contact_messages VALUES(?,?,?,?,?,?,?,?,?,?,?)',(mid,row['id'],owner,e['target'],sender,recipient,e['id'],policy,bound['text'],bound['text_sha256'],self.now()));db.execute("UPDATE contact_proposals SET state='COMMITTED',message_id=? WHERE id=?",(mid,row['id']))
        return 200,dict(code='CONTACT_MESSAGE_COMMITTED_LOCAL',message_id=mid,proposal_id=row['id'],recipient_account=e['target'],text_sha256=bound['text_sha256'],device_delivered=False,presented=False,human_read=False)
    def restrict_contact(self,p,b,h):
        owner=p['account_id'];f=b['fields']
        with closing(self.connection()) as db:
            if b['op']=='message.edit':
                key=(owner,p['session_id'],f['client_context_id']);row=db.execute('SELECT generation FROM contact_drafts WHERE owner=? AND session_id=? AND context_id=?',key).fetchone();current=max(row[0] if row else 0,self.contact_edit_closed.get(key,0))
                if f['client_edit_generation']<current:raise IdentityError(409,'STALE_EDIT_GENERATION')
                if f['client_edit_generation']==current:return None
                result=dict(code='DRAFT_INVALIDATED',generation=f['client_edit_generation']);i=dict(kind='contact_edit',account_id=owner,session_id=p['session_id'],context_id=f['client_context_id'],generation=f['client_edit_generation'])
            else:
                row=db.execute('SELECT * FROM contact_proposals WHERE id=? AND owner=?',(f['proposal_id'],owner)).fetchone()
                if not row:denied()
                if f['expected_revision']!=json.loads(row['binding'])['revision']:raise IdentityError(409,'PROPOSAL_REVISION_CHANGED')
                if row['message_id'] or row['state']!='PREVIEW' or row['id'] in self.contact_cancelled:return None
                result=dict(code='CANCELLED_NOT_SENT',proposal_id=row['id']);i=dict(kind='contact_cancel',account_id=owner,proposal_id=row['id'])
        i.update(request_id=b['request_id'],body_sha256=h,result=result);self.remember_contact(i);self.journal.append(i);self.sql()
        return 200,response('REQUEST_RECORDED',request_id=b['request_id'],body_sha256=h,result=result,retry_automatically=False)
    def fixture_restrict(self,op,owner,entry=None,expected_revision=None):
        """Owned test/control-pipe only; never exposed as an HTTP grant/admin API."""
        with self.lock:
            with closing(self.connection()) as db:
                self.store.require_system_user(owner,db)
                if op=='revoke':
                    row=db.execute('SELECT * FROM contact_permissions WHERE owner=? AND entry_id=?',(owner,entry)).fetchone()
                    if not row or row['decision']!='ALLOW':return dict(code='NO_ACTIVE_ALLOW',closed=True)
                    if self.contact_policy_closed.get((owner,entry),0)>row['revision']:return dict(code='ALREADY_CLOSED_PENDING',closed=True)
                    if type(expected_revision) is not int or row['revision']!=expected_revision:raise ValueError('FIC_POLICY_REVISION_MISMATCH')
                    i=dict(kind='contact_policy_revoke',account_id=owner,entry_id=entry,expected_revision=expected_revision)
                elif op=='directory':
                    row=db.execute('SELECT revision FROM contact_directories WHERE owner=?',(owner,)).fetchone()
                    if not row or type(expected_revision) is not int or row[0]!=expected_revision:raise ValueError('FIC_DIRECTORY_REVISION_MISMATCH')
                    i=dict(kind='contact_directory_bump',account_id=owner,expected_revision=expected_revision)
                else:raise ValueError('RESTRICTIVE_FIC_CONTROL_ONLY')
            self.remember_contact(i);self.journal.append(i)
            try:self.sql();pending=False
            except sqlite3.OperationalError:pending=True
            return dict(code='FIC_RESTRICTION_RECORDED',closed=True,pending_SQL=pending,positive_work_queued=False)

class ContactHandler(MediaHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        files={'/contacts':('contacts.html','text/html; charset=utf-8'),'/contacts-client.js':('contacts-client.js','application/javascript; charset=utf-8'),'/contacts-app.js':('contacts-app.js','application/javascript; charset=utf-8'),'/contacts-style.css':('contacts-style.css','text/css; charset=utf-8')}
        if path in files:
            name,mime=files[path];return self.reply(200,(ROOT/name).read_bytes(),mime)
        return super().do_GET()
    def extension_get(self,g,p,path,q):
        if path=='/api/contacts' or path.startswith('/api/contact-messages/'):return g.get_contacts(p,path,q)
        return super().extension_get(g,p,path,q)
    def extension_post(self,g,p,path,body):
        if path=='/api/contact-messages/commands':
            try:return g.contact_command(p,body)
            except IdentityError as e:return e.status,response('COMMAND_REJECTED_NO_NEW_WRITE',error=e.code,request_id=body.get('request_id'),terminal_no_write=e.code!='ORIGINAL_REQUEST_BODY_CONFLICT')
        return super().extension_post(g,p,path,body)

def server(db,port=0,provision=None,config=None,clock=None,contact_config=None,profile=None):
    g=ContactGateway(db,config,contact_config,profile,provision,clock);http=AccountServer(('127.0.0.1',port),ContactHandler);http.gateway=g;http.next_cleanup=0;return http
