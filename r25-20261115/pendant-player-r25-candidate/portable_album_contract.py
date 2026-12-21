"""Standard-library real-process album HTTP contract; no production or media access."""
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
        p=subprocess.Popen([sys.executable,'-B',str(ROOT/'album_process_fixture.py'),str(db)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));children.append(p);q=queue.Queue();threading.Thread(target=lambda:q.put(p.stdout.readline()),daemon=True).start();line=q.get(timeout=15)
        if not line:raise RuntimeError(p.stderr.read())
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
    try:
        child=launch();check('private album requires session',call('/api/album/activities')[0]==401);check('no public session issuer',call('/fixture/session')[0]==401);ta,tb=login('FIC-U-A'),login('FIC-U-B')
        fields=dict(title='虚构合同活动',coarse_hint='虚构午后');s,r=cmd(ta,'activity.create',fields,'FIC-ORIGINAL-CREATE');aid=r['result']['activity_id'];check('actual authenticated create',s==201)
        replay=cmd(ta,'activity.create',fields,'FIC-ORIGINAL-CREATE');check('same original ID returns same activity',replay[1]['result']['activity_id']==aid);check('different body same ID rejected',cmd(ta,'activity.create',dict(title='虚构不同',coarse_hint='虚构午后'),'FIC-ORIGINAL-CREATE')[0]==409)
        check('other account cannot query private original request',call('/api/album/request?request_id=FIC-ORIGINAL-CREATE',tb)[1]['code']=='NOT_RECORDED_AT_QUERY');check('outsider cannot read existing activity',detail(tb,aid)[0]==403)
        old=cmd(ta,'photo.share',dict(activity_id=aid,asset_key='FIC-META-A01'))[1]['result']['photo_id'];m=cmd(ta,'activity.invite',dict(activity_id=aid,target='FIC-U-B',expected_membership_revision=1))[1]['result']['member_revision']
        pending=detail(tb,aid)[1];check('pending invite only minimal summary',set(pending)=={'scope','protocol_version','code','activity_id','inviter','coarse_hint','member_revision'});check('pending has zero album ACL',photos(tb,aid)[0]==403)
        check('recipient personally joins',cmd(tb,'activity.respond',dict(activity_id=aid,accept=True,expected_member_revision=m))[0]==200);check('later member cannot read old metadata',photos(tb,aid)[1]['photos']==[])
        new=cmd(ta,'photo.share',dict(activity_id=aid,asset_key='FIC-META-A02'))[1]['result']['photo_id'];check('current member sees newly shared metadata',photos(tb,aid)[1]['photos'][0]['photo_id']==new)
        p=preview(aid,old);check('preview does not grant old photos',len(photos(tb,aid)[1]['photos'])==1);check('other member cannot confirm uploader approval',cmd(tb,'photo.expansion.confirm',dict(approval_id=p['approval_id'],expected_digest=p['digest'],confirmed=True))[0]==403);check('original uploader confirms exact range',confirm(p)[0]==200);check('later member then sees old photo metadata',len(photos(tb,aid)[1]['photos'])==2)
        check('device control is separate from album membership',call('/api/identity/device-access',ta,dict(scope='SYNTHETIC_ONLY',device_id='FIC-D-A',active=False,expected_revision=1))[0]==200 and detail(ta,aid)[0]==200)
        call('/api/identity/logout',tb,dict(scope='SYNTHETIC_ONLY'));check('logout closes album reads',detail(tb,aid)[0]==401);tb=login('FIC-U-B');check('new session rechecks unchanged membership',detail(tb,aid)[0]==200)
        stale=preview(aid,old);check('uploader revokes expansion',cmd(ta,'photo.expansion.revoke',dict(activity_id=aid,photo_id=old,target='FIC-U-B',expected_acl_revision=2))[0]==200);check('revoked old metadata immediately hidden',len(photos(tb,aid)[1]['photos'])==1)
        rev=detail(tb,aid)[1]['member_revision'];exit_result=cmd(tb,'activity.exit',dict(activity_id=aid,expected_member_revision=rev));check('exit closes current reads without deciding photo disposition',exit_result[1]['result']['photo_disposition']=='UNDECIDED_NOT_EXECUTED' and photos(tb,aid)[0]==403)
        check('reinvite and personal rejoin works',invite_join(aid)[0]==200);check('rejoin clears old grants and changes historical boundary',photos(tb,aid)[1]['photos']==[]);check('old preview cannot confirm after membership or ACL change',confirm(stale)[0]==409);check('fresh bound confirmation works',confirm(preview(aid,old))[0]==200)
        oldta=ta;stop(child);child=launch();check('restart is a different OS process',processes[0]['pid']!=processes[1]['pid']);check('old Web session invalid after actual restart',detail(oldta,aid)[0]==401);ta,tb=login('FIC-U-A'),login('FIC-U-B')
        check('membership and explicit old-photo grant persist',photos(tb,aid)[1]['photos'][0]['photo_id']==old);query=call('/api/album/request?request_id=FIC-ORIGINAL-CREATE',ta)[1];check('original request query persists exact ID across restart',query['result']['activity_id']==aid and query['historical_receipt_only'] and not query['current_access_granted']);check('restart did not duplicate creation',len(call('/api/album/activities',ta)[1]['joined'])==1)
        raw=db.read_bytes()+Path(str(db)+'.safety.json').read_bytes();check('runtime SQLite and sidecar contain no plaintext credentials',all(s.encode() not in raw for s in secrets_seen));check('media descriptors contain no URL or real media bytes',all(not p['media_bytes_available'] and 'url' not in p for p in photos(ta,aid)[1]['photos']));result='PASS'
    except Exception as exc:error=type(exc).__name__+': '+str(exc)
    finally:
        for child in children:
            if child.poll() is None:
                try:stop(child)
                except Exception as exc:result='FAIL';error='cleanup '+str(exc)
        hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
        receipt=dict(result=result,error=error,scope='ACTUAL_LOCAL_HTTP_SQLITE_SYNTHETIC_ALBUM_METADATA_ONLY',checks=checks,calls=calls,owned_processes=processes,source_hashes=hashes,configuration=dict(log_retention_days=17,session_ttl_seconds=600,production_default=False),credentials_recorded=False,not_accepted=['REAL_MEDIA_UPLOAD','PRODUCTION_IDENTITY','NATIVE_BROWSER','REAL_BLE_HARDWARE','EXIT_PHOTO_DISPOSITION','R12_SERVER'])
        (out/'contract-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(result=result,error=error,checks=len(checks),receipt=str(out/'contract-receipt.json'))))
    return 0 if result=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
