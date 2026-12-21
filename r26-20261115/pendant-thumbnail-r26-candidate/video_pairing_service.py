"""Candidate persistent service, current unified identity, synthetic frame parameters."""
import hashlib,math,re,secrets
from album_service import digest,valid_key
from identity_service import IdentityError
from video_repository_contract import PairPrincipal,ViewerContext,PairingRepository
from video_sqlite_repository import unavailable

VERSION='pendant-pairing-video-sqlite-candidate-http/0.2'
SCOPE='SYNTHETIC_ONLY'
OPS={'pair.begin':{'target_account'},'pair.accept':{'code'},'video.choose':{'pair_id','choice'},'video.open':{'pair_id'},'pair.revoke':{'pair_id'}}
def token_hash(value):return hashlib.sha256(value.encode('ascii')).hexdigest()
def reply(code,**fields):
    return dict(scope=SCOPE,interface_version=VERSION,fixture_only=True,repository_kind='A08_SQLITE_ADAPTER_CANDIDATE',durability_accepted=False,A08_SQLite_executed=True,durability_implemented=True,code=code,**fields)

class VideoPairingService:
    def __init__(self,repository:PairingRepository,profile,lookup_principal,now):
        if repository.repository_kind!='A08_SQLITE_ADAPTER_CANDIDATE' or repository.durability_accepted is not False:
            raise ValueError('EXPLICIT_SQLITE_ADAPTER_CANDIDATE_REQUIRED')
        if not isinstance(profile,dict):raise ValueError('EXPLICIT_VIDEO_TEST_PROFILE_REQUIRED')
        required={'scope','version','evidence_status','repository_kind','durability_accepted','invite_ttl_seconds','handle_ttl_seconds','frame_duration_seconds','explicit_pair_facts','not_production_defaults'}
        if set(profile)!=required or profile['scope']!=SCOPE or profile['version']!=VERSION or profile['repository_kind']!=repository.repository_kind or profile['durability_accepted'] is not False or profile['evidence_status']!='SQLITE_ADAPTER_CANDIDATE_INDEPENDENT_QA_PENDING' or profile['not_production_defaults'] is not True:
            raise ValueError('EXPLICIT_VIDEO_TEST_PROFILE_REQUIRED')
        for name in ('invite_ttl_seconds','handle_ttl_seconds','frame_duration_seconds'):
            if type(profile[name]) is not int or not 1<=profile[name]<=3600:raise ValueError('EXPLICIT_BOUNDED_FIXTURE_TIME_REQUIRED')
        facts={}
        for fact in profile['explicit_pair_facts']:
            if set(fact)!={'creator','target','revision','rule'} or not all(valid_key(fact[k]) for k in ('creator','target','rule')) or fact['creator']==fact['target'] or type(fact['revision']) is not int or fact['revision']<1 or (fact['creator'],fact['target']) in facts:raise ValueError('EXPLICIT_PAIR_FACT_REQUIRED')
            facts[(fact['creator'],fact['target'])]=dict(revision=fact['revision'],rule=fact['rule'])
        self.repo=repository;self.profile=profile;self.facts=facts;self.lookup=lookup_principal;self.now=now

    def eligible(self,principal):
        try:return self.lookup(principal.account)==principal
        except IdentityError:return False

    def context(self,authenticated):
        principal=self.lookup(authenticated['account_id'])
        return ViewerContext(principal,hashlib.sha256((authenticated['session_id']+'\0'+authenticated['service_epoch']).encode()).hexdigest())

    def policy(self,creator,target):return self.facts.get((creator.account,target.account))
    def policy_current(self,creator,target,policy):return self.policy(creator,target)==policy

    def pair(self,context,pair_id):
        pair=self.repo.get_pair(pair_id)
        if not pair or pair['revoked'] or context.principal not in (pair['creator'],pair['target']) or not self.eligible(pair['creator']) or not self.eligible(pair['target']) or not self.policy_current(pair['creator'],pair['target'],pair['policy']):unavailable()
        return pair

    def state(self,context):
        targets=[]
        for creator,target in self.facts:
            if creator==context.principal.account:
                try:principal=self.lookup(target)
                except IdentityError:continue
                targets.append(dict(account_id=principal.account,device_id=principal.device))
        pairs=[]
        for row in self.repo.list_pairs():
            try:pair=self.pair(context,row['id'])
            except IdentityError:continue
            pairs.append(dict(pair_id=pair['id'],creator_account=pair['creator'].account,target_account=pair['target'].account,revision=pair['revision'],choice=pair['choice'],stage='PAIRED_CHOOSE_PLAY_OR_SKIP' if pair['choice'] is None else 'READY_TO_REWATCH'))
        return reply('OWN_PAIRING_VIDEO_FIXTURE_STATE',account_id=context.principal.account,device_id=context.principal.device,repository_epoch=self.repo.epoch,targets=targets,pairs=pairs,purpose='APP_PAIRING_OPTIONAL_PRIVATE_VIDEO',video_kind='SYNTHETIC_ANIMATED_PLACEHOLDER',reset_on_process_restart=False)

    def validate(self,body):
        if not isinstance(body,dict) or set(body)!={'scope','protocol_version','request_id','op','fields'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not valid_key(body['request_id']) or not isinstance(body['op'],str) or body['op'] not in OPS or not isinstance(body['fields'],dict) or set(body['fields'])!=OPS[body['op']]|{'expected_repository_epoch'}:raise IdentityError(400,'EXACT_PAIRING_VIDEO_FIXTURE_COMMAND_REQUIRED')
        f=body['fields']
        if not valid_key(f['expected_repository_epoch']):raise IdentityError(400,'EXACT_REPOSITORY_EPOCH_REQUIRED')
        if f['expected_repository_epoch']!=self.repo.epoch:raise IdentityError(409,'VIDEO_FIXTURE_REPOSITORY_RESET')
        for key,value in f.items():
            if key=='code':
                if not isinstance(value,str) or not re.fullmatch(r'FICPAIR1:[a-f0-9]{32}',value):raise IdentityError(400,'EXACT_FIC_PAIR_CODE_REQUIRED')
            elif key=='choice':
                if value not in ('PLAY','SKIP'):raise IdentityError(400,'EXPLICIT_PLAY_OR_SKIP_REQUIRED')
            elif not valid_key(value):raise IdentityError(400,'BOUNDED_FIC_REFERENCE_REQUIRED')

    def command(self,context,body):
        self.validate(body);owner=context.principal.account;h=digest(body)
        status,result,historical=self.repo.execute(owner,body['request_id'],h,lambda:self.apply(context,body['op'],body['fields']))
        return status,reply('ORIGINAL_REQUEST_REPLAY' if historical else 'REQUEST_RECORDED',account_id=owner,repository_epoch=self.repo.epoch,request_id=body['request_id'],body_sha256=h,result=result,historical_receipt_only=historical,current_access_granted=False,retry_automatically=False)

    def apply(self,context,op,fields):
        principal=context.principal
        if op=='pair.begin':
            policy=self.facts.get((principal.account,fields['target_account']))
            if policy is None:unavailable()
            try:target=self.lookup(fields['target_account'])
            except IdentityError:unavailable()
            if target==principal:unavailable()
            code='FICPAIR1:'+secrets.token_hex(16);expires=self.now()+self.profile['invite_ttl_seconds']
            self.repo.make_invite(token_hash(code),principal,target,expires,policy)
            return 201,dict(code='PAIR_INVITE_FIXTURE_CREATED',invite_code=code,expires_at=expires,target_account=target.account,target_device=target.device)
        if op=='pair.accept':
            pair_id='FIC-PV-PAIR-'+secrets.token_hex(16)
            self.repo.accept(token_hash(fields['code']),principal,self.now(),pair_id,self.eligible,self.policy_current)
            return 200,dict(code='PAIR_CREATED_FIXTURE',pair_id=pair_id,stage='PAIRED_CHOOSE_PLAY_OR_SKIP')
        pair=self.pair(context,fields['pair_id'])
        if op=='video.choose':
            self.repo.select(pair['id'],principal,fields['choice'])
            return 200,dict(code='VIDEO_CHOICE_FIXTURE_RECORDED',pair_id=pair['id'],choice=fields['choice'],stage='READY_TO_REWATCH')
        if op=='pair.revoke':
            self.repo.revoke(pair['id'],principal)
            return 200,dict(code='PAIR_REVOKED_FIXTURE',pair_id=pair['id'],media_physically_deleted=False)
        if op=='video.open':
            if pair['choice'] is None:raise IdentityError(409,'EXPLICIT_PLAY_OR_SKIP_REQUIRED')
            handle='FIC-PV-H-'+secrets.token_hex(16);expires=self.now()+self.profile['handle_ttl_seconds']
            self.repo.put_link(token_hash(handle),pair['id'],principal,context.session_binding,expires,pair['revision'])
            return 200,dict(code='SYNTHETIC_VIDEO_HANDLE_FIXTURE',handle=handle,pair_id=pair['id'],expires_at=expires,video_kind='SYNTHETIC_ANIMATED_PLACEHOLDER')
        raise IdentityError(400,'UNKNOWN_VIDEO_FIXTURE_OPERATION')

    def frame(self,context,body):
        if not isinstance(body,dict) or set(body)!={'scope','protocol_version','handle','second','expected_repository_epoch'} or body['scope']!=SCOPE or body['protocol_version']!=VERSION or not isinstance(body['handle'],str) or not re.fullmatch(r'FIC-PV-H-[a-f0-9]{32}',body['handle']) or type(body['second']) not in (int,float) or not math.isfinite(body['second']) or not 0<=body['second']<=3600:raise IdentityError(400,'EXACT_SYNTHETIC_FRAME_REQUEST_REQUIRED')
        if body['expected_repository_epoch']!=self.repo.epoch:unavailable()
        link=self.repo.get_link(token_hash(body['handle']))
        if not link or link['principal']!=context.principal or link['session_binding']!=context.session_binding:unavailable()
        pair=self.pair(context,link['pair_id'])
        if pair['revision']!=link['pair_revision'] or pair['choice'] is None or self.now()>=link['expires']:unavailable()
        return reply('SYNTHETIC_FRAME_ONLY',account_id=context.principal.account,repository_epoch=self.repo.epoch,pair_id=pair['id'],kind='SYNTHETIC_ANIMATED_PLACEHOLDER',second=min(body['second'],self.profile['frame_duration_seconds']),duration=self.profile['frame_duration_seconds'],real_video_bytes=False)

    def query(self,context,rid):
        row=self.repo.query_request(context.principal.account,rid)
        if row is None:return reply('NOT_RECORDED_AT_QUERY',repository_epoch=self.repo.epoch,request_id=rid,may_still_arrive=True,reset_on_process_restart=False,retry_automatically=False,current_access_granted=False)
        return reply('ORIGINAL_REQUEST_RECORDED',repository_epoch=self.repo.epoch,request_id=rid,body_sha256=row['body_sha256'],http_status=row['status'],result=row['result'],historical_receipt_only=True,current_access_granted=False,retry_automatically=False)
