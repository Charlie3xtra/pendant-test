"""Python-standard-library driver plus existing Node20+; actual FIC three-subject extra access."""
import argparse,hashlib,json,os,queue,socket,subprocess,sys,threading
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from urllib.parse import urlsplit
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from identity_service import USERS
from album_service import VERSION
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);a=parser.parse_args();out=a.out.resolve()
    if out==ROOT or ROOT in out.parents or out.exists():raise ValueError('new owned output directory outside package required')
    out.mkdir(parents=True);db=out/'FIC-album.sqlite';calls=[];checks=[];processes=[];children=[];secrets_seen=list(USERS.values());url='';seq=0;result='FAIL';error=None
    def check(name,ok):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def clean(v):
        if isinstance(v,dict):return {k:('<PUBLIC_FIC_PASSWORD_REDACTED>' if k=='password' else clean(x)) for k,x in v.items()}
        if isinstance(v,list):return [clean(x) for x in v]
        if isinstance(v,str):
            for secret in secrets_seen:v=v.replace(secret,'<FIC_CREDENTIAL_REDACTED>')
        return v
    def launch():
        nonlocal url
        p=subprocess.Popen([sys.executable,'-B',str(ROOT/'extra_album_process_fixture.py'),str(db)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));children.append(p);q=queue.Queue();threading.Thread(target=lambda:q.put(p.stdout.readline()),daemon=True).start();line=q.get(timeout=15)
        if not line:
            detail=p.stderr.read();p.wait(timeout=3);raise RuntimeError('SERVICE_STARTUP_FAILED: '+detail)
        info=json.loads(line);url=info['url'];processes.append(dict(**info,stopped=False));return p
    def stop(p):
        if p.poll() is None:p.stdin.write('STOP\n');p.stdin.flush()
        try:p.wait(timeout=6)
        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=3)
        record=next(r for r in processes if r['pid']==p.pid);record.update(stopped=True,exit_code=p.returncode)
        stdout,stderr=p.stdout.read(),p.stderr.read();check('owned child output has no raw credential '+str(p.pid),all(s not in stdout+stderr for s in secrets_seen));record['stderr']=clean(stderr)
        check('owned child exits normally '+str(p.pid),p.returncode==0)
        address=urlsplit(record['url']);sock=socket.socket();sock.settimeout(.4)
        try:closed=sock.connect_ex((address.hostname,address.port))!=0
        finally:sock.close()
        check('owned listening port closes '+str(p.pid),closed)
    def call(path,token=None,body=None):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        req=Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=5) as r:status,reply=r.status,json.load(r)
        except HTTPError as exc:
            with exc:status,reply=exc.code,json.load(exc)
        if path=='/api/identity/login' and status==200:secrets_seen.extend([reply['token'],reply['token'].split('.')[1]])
        calls.append(dict(path=path,status=status,session_sha256=hashlib.sha256(token.encode()).hexdigest() if token else None,request=clean(body),reply=clean(reply)));return status,reply
    def login(user):return call('/api/identity/login',body=dict(scope='SYNTHETIC_ONLY',account_id=user,password=USERS[user]))[1]['token']
    def cmd(token,op,fields,rid=None):
        nonlocal seq
        seq+=1;return call('/api/album/commands',token,dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid or 'FIC-PORTABLE-'+str(seq),op=op,fields=fields))
    def detail(token,aid):return call('/api/album/activity?activity_id='+aid,token)
    def photos(token,aid):return call('/api/album/photos?activity_id='+aid,token)
    def preview(aid,pid):return cmd(ta,'photo.expansion.preview',dict(activity_id=aid,photo_id=pid,target='FIC-U-B'))[1]['result']
    def confirm(p):return cmd(ta,'photo.expansion.confirm',dict(approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True))
    def invite_join(aid):
        rev=detail(ta,aid)[1]['membership_revision'];m=cmd(ta,'activity.invite',dict(activity_id=aid,target='FIC-U-B',expected_membership_revision=rev))[1]['result']['member_revision'];return cmd(tb,'activity.respond',dict(activity_id=aid,accept=True,expected_member_revision=m))
    def extra_preview(aid,pid):return cmd(ta,'photo.extra.preview',dict(activity_id=aid,photo_id=pid,target='FIC-U-C'))[1]['result']
    def extra_confirm(p,rid=None):return cmd(ta,'photo.extra.confirm',dict(approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True),rid)
    def single(token,aid,pid):return call('/api/album/photo?activity_id='+aid+'&photo_id='+pid,token)
    try:
        child=launch();check('private extra inbox requires session',call('/api/album/extra-inbox')[0]==401);check('no public actor/session issuer',call('/fixture/session')[0]==401)
        ta,tb,tc=login('FIC-U-A'),login('FIC-U-B'),login('FIC-U-C');check('C authenticates with a qualified synthetic owned device',[d['device_id'] for d in call('/api/identity/me',tc)[1]['devices']]==['FIC-D-C'])
        fields=dict(title='虚构三人合同',coarse_hint='虚构晚间');s,r=cmd(ta,'activity.create',fields,'FIC-ORIGINAL-CREATE');aid=r['result']['activity_id'];check('A creates actual activity',s==201);check('B personally joins through supported invitation',invite_join(aid)[0]==200)
        pid=cmd(ta,'photo.share',dict(activity_id=aid,asset_key='FIC-META-A01'))[1]['result']['photo_id'];check('B reads A shared metadata without face predicate',single(tb,aid,pid)[0]==200);check('authenticated nonparticipant C denied without grant',single(tc,aid,pid)[0]==403);check('unknown photo denial indistinguishable for C',single(tc,aid,pid)==single(tc,aid,'FIC-UNKNOWN'))
        p=extra_preview(aid,pid);check('preview binds exact resource C and no membership',p['range']['photo_id']==pid and p['range']['target']=='FIC-U-C' and p['range']['activity_membership_granted'] is False);check('preview alone grants nothing',single(tc,aid,pid)[0]==403)
        check('member old-photo confirm cannot accept extra preview',cmd(ta,'photo.expansion.confirm',dict(approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True))[0]==403);check('B cannot act as original uploader',cmd(tb,'photo.extra.confirm',dict(approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True))[0]==403)
        g=extra_confirm(p,'FIC-ORIGINAL-EXTRA')[1]['result'];r=single(tc,aid,pid);check('C reads exactly granted single metadata resource',r[0]==200 and r[1]['grant_id']==g['grant_id'] and r[1]['photo']['photo_id']==pid);check('C remains nonparticipant with no album roster or list',detail(tc,aid)[0]==403 and photos(tc,aid)[0]==403 and call('/api/album/activities',tc)[1]['joined']==[]);check('C inbox includes one declared grant',len(call('/api/album/extra-inbox',tc)[1]['grants'])==1)
        other=cmd(ta,'photo.share',dict(activity_id=aid,asset_key='FIC-META-A02'))[1]['result']['photo_id'];check('extra grant did not open another photo',single(tc,aid,other)[0]==403)
        rev=detail(ta,aid)[1]['membership_revision'];m=cmd(ta,'activity.invite',dict(activity_id=aid,target='FIC-U-C',expected_membership_revision=rev))[1]['result']['member_revision'];check('pending membership invalidates prior nonparticipant binding',single(tc,aid,pid)[0]==403);cmd(tc,'activity.respond',dict(activity_id=aid,accept=True,expected_member_revision=m));check('joined later C cannot use extra grant to bypass old-photo rule',single(tc,aid,pid)[0]==403)
        member=cmd(ta,'photo.expansion.preview',dict(activity_id=aid,photo_id=pid,target='FIC-U-C'))[1]['result'];check('extra confirm cannot accept member old-photo preview',extra_confirm(member)[0]==403);check('uploader separately confirms current-member old photo',cmd(ta,'photo.expansion.confirm',dict(approval_id=member['approval_id'],expected_digest=member['digest'],confirmed=True))[0]==200 and single(tc,aid,pid)[0]==200)
        rev=detail(tc,aid)[1]['member_revision'];exit_result=cmd(tc,'activity.exit',dict(activity_id=aid,expected_member_revision=rev));check('exit closes access and leaves photo disposition undecided',exit_result[1]['result']['photo_disposition']=='UNDECIDED_NOT_EXECUTED' and single(tc,aid,pid)[0]==403)
        historical=extra_confirm(p,'FIC-ORIGINAL-EXTRA');check('old confirmation replay is history not renewed permission',historical[0]==200 and historical[1]['current_access_granted'] is False and single(tc,aid,pid)[0]==403)
        fresh=extra_confirm(extra_preview(aid,pid),'FIC-FRESH-EXTRA')[1]['result'];check('fresh explicit extra authorization after exit is separately bound',single(tc,aid,pid)[0]==200 and detail(tc,aid)[0]==403)
        oldtc=tc;stop(child);child=launch();check('actual second OS process',processes[0]['pid']!=processes[1]['pid']);check('old C Web session invalid after restart',single(oldtc,aid,pid)[0]==401);ta,tb,tc=login('FIC-U-A'),login('FIC-U-B'),login('FIC-U-C');r=single(tc,aid,pid);check('exact active grant and nonmembership survive actual restart',r[0]==200 and r[1]['grant_id']==fresh['grant_id'] and detail(tc,aid)[0]==403)
        q=call('/api/album/request?request_id=FIC-ORIGINAL-EXTRA',ta)[1];check('original request query returns historical receipt only',q['historical_receipt_only'] and not q['current_access_granted']);check('replaying older receipt cannot downgrade current grant',extra_confirm(p,'FIC-ORIGINAL-EXTRA')[0]==200 and single(tc,aid,pid)[1]['grant_revision']==fresh['grant_revision'])
        revoke=cmd(ta,'photo.extra.revoke',dict(grant_id=fresh['grant_id'],expected_grant_revision=fresh['grant_revision']),'FIC-REVOKE-EXTRA');check('uploader explicitly revokes current grant',revoke[0]==200);check('C resource and inbox immediately deny after revoke',single(tc,aid,pid)[0]==403 and call('/api/album/extra-inbox',tc)[1]['grants']==[]);check('old confirm receipt cannot resurrect revoked grant',extra_confirm(p,'FIC-ORIGINAL-EXTRA')[0]==200 and single(tc,aid,pid)[0]==403)
        raw=db.read_bytes()+Path(str(db)+'.safety.json').read_bytes();check('runtime files contain no raw passwords or session credentials',all(s.encode() not in raw for s in secrets_seen));check('metadata is not real media upload',all(not x['media_bytes_available'] for x in photos(ta,aid)[1]['photos']));result='PASS'
    except Exception as exc:error=type(exc).__name__+': '+str(exc)
    finally:
        for child in children:
            if child.poll() is None:
                try:stop(child)
                except Exception as exc:result='FAIL';error='cleanup '+str(exc)
        hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
        receipt=dict(result=result,error=error,scope='ACTUAL_LOCAL_THREE_SUBJECT_SINGLE_PHOTO_EXTRA_METADATA',checks=checks,calls=calls,owned_processes=processes,source_hashes=hashes,configuration=dict(log_retention_days=17,session_ttl_seconds=600,production_default=False),credentials_recorded=False,dependencies=dict(python='3.10+ standard library driver',node='EXISTING_NODE20_REQUIRED_NO_INSTALL',actual_linux='DSH_ONLY_NOT_EXECUTED_HERE'),not_accepted=['REAL_MEDIA_UPLOAD','PRODUCTION_IDENTITY','NATIVE_BROWSER','REAL_BLE_HARDWARE','EXIT_PHOTO_DISPOSITION','R12_SERVER'])
        (out/'contract-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(result=result,error=error,checks=len(checks),receipt=str(out/'contract-receipt.json'))))
    return 0 if result=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
