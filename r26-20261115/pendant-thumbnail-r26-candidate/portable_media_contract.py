"""Two actual OS processes and HTTP PNG-byte ACL contract, owned loopback only."""
import argparse,base64,hashlib,json,os,queue,socket,subprocess,sys,threading
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from media_fixtures import FIXTURES,original
from media_service import VERSION,EXTRA_MEDIA_SCOPE,UPLOAD
from album_service import VERSION as ALBUM_VERSION
from identity_service import USERS,NEGATIVE_CREDENTIALS
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def run(out):
    out=out.resolve()
    if out==ROOT or ROOT in out.parents or out.exists():raise ValueError('new owned output directory outside package required')
    out.mkdir(parents=True);before={p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    report=dict(result='RUNNING',error=None,scope='ACTUAL_SYNTHETIC_PNG_ORIGINAL_BYTES_LOOPBACK',checks=[],calls=[],owned_processes=[],source_hashes=before,actual_platform=sys.platform,actual_Linux=sys.platform.startswith('linux'),credentials_recorded=False,not_accepted=['ARBITRARY_OR_REAL_MEDIA','THUMBNAIL_OR_TRANSCODING','EXIF_EXTRACTION_OR_STRIPPING','NATIVE_BROWSER','PRODUCTION_IDENTITY_OR_STORAGE','A08_ADAPTER','REAL_HARDWARE'])
    children=[];secrets_seen=[];sequence=0;opener=build_opener(ProxyHandler({}));db=out/'FIC-media.sqlite'
    def check(name,ok):
        report['checks'].append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def call(url,path,token=None,body=None):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        request=Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:r=opener.open(request,timeout=8)
        except HTTPError as e:r=e
        with r:status=r.status;raw=r.read();h=dict(r.headers)
        report['calls'].append(dict(method='POST' if body is not None else 'GET',path=path,status=status,response_bytes=len(raw),content_type=h.get('Content-Type')))
        return status,(json.loads(raw) if h.get('Content-Type','').startswith('application/json') else raw),h
    def login(url,user):
        s,b,_=call(url,'/api/identity/login',body=dict(scope='SYNTHETIC_ONLY',account_id=user,password=USERS[user]));assert s==200
        secrets_seen.append(b['token']);return b['token']
    def cmd(url,t,op,fields,rid=None):
        nonlocal sequence
        sequence+=1
        return call(url,'/api/album/commands',t,dict(scope='SYNTHETIC_ONLY',protocol_version=ALBUM_VERSION,request_id=rid or 'FIC-R15-'+str(sequence),op=op,fields=fields))
    def upload(url,t,aid,ident,rid):
        return call(url,'/api/media/requests',t,dict(scope='SYNTHETIC_ONLY',protocol_version=VERSION,request_id=rid,op=UPLOAD,fields=dict(activity_id=aid,fixture_id=ident,media_type='image/png',content_sha256=FIXTURES[ident]['sha256'],data_base64=base64.b64encode(original(ident)).decode())))
    def content(url,t,aid,pid):return call(url,'/api/media/content?activity_id='+aid+'&photo_id='+pid,t)
    def exact(result,ident):return result[0]==200 and result[1]==original(ident) and result[2].get('Content-Type')=='image/png' and int(result[2].get('Content-Length','0'))==98 and result[2].get('Cache-Control')=='private, no-store' and result[2].get('X-Content-Type-Options')=='nosniff'
    def start():
        p=subprocess.Popen([sys.executable,'-B',str(ROOT/'media_process_fixture.py'),str(db)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
        children.append(p);q=queue.Queue();threading.Thread(target=lambda:q.put(p.stdout.readline()),daemon=True).start()
        try:line=q.get(timeout=15)
        except queue.Empty:raise RuntimeError('owned startup timed out') from None
        if not line:raise RuntimeError('owned startup failed before ready')
        info=json.loads(line);assert info['pid']==p.pid and info['url'].startswith('http://127.0.0.1:');report['owned_processes'].append(dict(**info,stopped=False));return p,info['url']
    def stop(p):
        info=next((x for x in report['owned_processes'] if x['pid']==p.pid),None)
        if p.poll() is None:
            try:p.stdin.write('STOP\n');p.stdin.flush()
            except (BrokenPipeError,OSError):pass
        try:stdout,stderr=p.communicate(timeout=8)
        except subprocess.TimeoutExpired:p.kill();stdout,stderr=p.communicate(timeout=5)
        clean=not any(x in stdout+stderr for x in secrets_seen+list(USERS.values()))
        if info:
            info.update(stopped=p.poll() is not None,exit_code=p.returncode,output_credentials_absent=clean)
            port=int(info['url'].rsplit(':',1)[1])
            with socket.socket() as s:s.settimeout(.5);closed=s.connect_ex(('127.0.0.1',port))!=0
            info['port_closed']=closed
            check('owned child output has no credentials',clean);check('owned process waits exit0',p.returncode==0);check('owned port released',closed)
    try:
        p,url=start();ta=login(url,'FIC-U-A');tb=login(url,'FIC-U-B');tc=login(url,'FIC-U-C')
        check('actual media interface on authenticated self',call(url,'/api/identity/me',tc)[1]['boundaries']['media']==VERSION)
        me=call(url,'/api/identity/me',tc)[1];check('C is a qualified synthetic device owner, not a device-less visitor',me['system_user_eligible'] and [d['device_id'] for d in me['devices']]==['FIC-D-C'])
        check('valid orphan credential cannot obtain a system session',call(url,'/api/identity/login',body=dict(scope='SYNTHETIC_ONLY',account_id='FIC-VISITOR-NO-DEVICE',password=NEGATIVE_CREDENTIALS['FIC-VISITOR-NO-DEVICE']))[0]==403)
        s,r,_=cmd(url,ta,'activity.create',dict(title='FIC generated PNG walk',coarse_hint='FIC afternoon'));aid=r['result']['activity_id'];check('A creates actual activity',s==201)
        rev=call(url,'/api/album/activity?activity_id='+aid,ta)[1]['membership_revision'];check('activity invitation cannot turn visitor into qualified user',cmd(url,ta,'activity.invite',dict(activity_id=aid,target='FIC-VISITOR-NO-DEVICE',expected_membership_revision=rev))[0]==403)
        rev=call(url,'/api/album/activity?activity_id='+aid,ta)[1]['membership_revision'];m=cmd(url,ta,'activity.invite',dict(activity_id=aid,target='FIC-U-B',expected_membership_revision=rev))[1]['result']['member_revision'];check('B personally joins before upload',cmd(url,tb,'activity.respond',dict(activity_id=aid,accept=True,expected_member_revision=m))[0]==200)
        s,r,_=upload(url,ta,aid,'FIC-PIXELS-A','FIC-UPLOAD-A');pid=r['result']['photo_id'];check('actual PNG upload commits98 bytes and hash',s==201 and r['result']['byte_count']==98 and r['result']['media_sha256']==FIXTURES['FIC-PIXELS-A']['sha256'])
        check('uploader reads exact original PNG bytes and private no-store headers',exact(content(url,ta,aid,pid),'FIC-PIXELS-A'));check('joined-before-share B reads same bytes without face predicate',exact(content(url,tb,aid,pid),'FIC-PIXELS-A'))
        check('C receives identical unavailable for known and unknown photo',content(url,tc,aid,pid)[:2]==content(url,tc,aid,'FIC-UNKNOWN')[:2] and content(url,tc,aid,pid)[0]==404)
        check('anonymous content URL requires session',content(url,None,aid,pid)[0]==401)
        check('photo preview cannot grant system eligibility to visitor',cmd(url,ta,'photo.extra.preview',dict(activity_id=aid,photo_id=pid,target='FIC-VISITOR-NO-DEVICE'))[0]==403)
        check('same upload request replays one photo',upload(url,ta,aid,'FIC-PIXELS-A','FIC-UPLOAD-A')[1]['result']['photo_id']==pid);check('different content under same id conflicts',upload(url,ta,aid,'FIC-PIXELS-B','FIC-UPLOAD-A')[0]==409)
        s,r,_=cmd(url,ta,'photo.extra.preview',dict(activity_id=aid,photo_id=pid,target='FIC-U-C'));preview=r['result'];confirm=dict(approval_id=preview['approval_id'],expected_digest=preview['digest'],confirmed=True)
        check('preview explicitly binds PNG byte scope and actual hash',s==201 and preview['range']['purpose']==EXTRA_MEDIA_SCOPE and preview['range']['resource']['media_sha256']==FIXTURES['FIC-PIXELS-A']['sha256']);check('preview alone cannot read bytes',content(url,tc,aid,pid)[0]==404)
        s,r,_=cmd(url,ta,'photo.extra.confirm',confirm,'FIC-CONFIRM-A');grant=r['result'];check('fresh confirm allows C exact byte resource only',s==200 and exact(content(url,tc,aid,pid),'FIC-PIXELS-A'));check('C still has no album list or roster',call(url,'/api/album/photos?activity_id='+aid,tc)[0]==403 and call(url,'/api/album/activity?activity_id='+aid,tc)[0]==403)
        s,r,_=upload(url,ta,aid,'FIC-PIXELS-B','FIC-UPLOAD-B');other=r['result']['photo_id'];check('second original PNG has different hash and bytes',s==201 and FIXTURES['FIC-PIXELS-A']['sha256']!=FIXTURES['FIC-PIXELS-B']['sha256'] and exact(content(url,ta,aid,other),'FIC-PIXELS-B'));check('first grant does not authorize second PNG',content(url,tc,aid,other)[0]==404)
        x=cmd(url,ta,'photo.extra.preview',dict(activity_id=aid,photo_id=other,target='FIC-U-C'))[1]['result'];cmd(url,ta,'photo.extra.confirm',dict(approval_id=x['approval_id'],expected_digest=x['digest'],confirmed=True));check('second fresh scoped grant enables second exact PNG',exact(content(url,tc,aid,other),'FIC-PIXELS-B'))
        check('explicit revoke closes first resource',cmd(url,ta,'photo.extra.revoke',dict(grant_id=grant['grant_id'],expected_grant_revision=grant['grant_revision']),'FIC-REVOKE-A')[0]==200 and content(url,tc,aid,pid)[0]==404)
        check('old confirmation replay stays history and cannot restore bytes',cmd(url,ta,'photo.extra.confirm',confirm,'FIC-CONFIRM-A')[1]['current_access_granted'] is False and content(url,tc,aid,pid)[0]==404)
        old_token=tc;stop(p);p,url=start();check('real distinct second OS process',len({x['pid'] for x in report['owned_processes']})==2);check('old session is invalid after actual process restart',content(url,old_token,aid,other)[0]==401)
        ta=login(url,'FIC-U-A');tc=login(url,'FIC-U-C');check('revoked byte ACL remains closed after restart',content(url,tc,aid,pid)[0]==404);check('active byte grant and exact BLOB survive restart',exact(content(url,tc,aid,other),'FIC-PIXELS-B'));check('uploader retained exact A BLOB despite C revoke',exact(content(url,ta,aid,pid),'FIC-PIXELS-A'))
        me=call(url,'/api/identity/me',tc)[1];check('C qualified owner fact persists across actual OS restart',me['system_user_eligible'] and [d['device_id'] for d in me['devices']]==['FIC-D-C'])
        check('restart query is historical receipt only',call(url,'/api/album/request?request_id=FIC-CONFIRM-A',ta)[1]['current_access_granted'] is False)
        check('old confirm after restart still cannot reauthorize bytes',cmd(url,ta,'photo.extra.confirm',confirm,'FIC-CONFIRM-A')[1]['current_access_granted'] is False and content(url,tc,aid,pid)[0]==404)
        x=cmd(url,ta,'photo.extra.preview',dict(activity_id=aid,photo_id=pid,target='FIC-U-C'))[1]['result'];s,r,_=cmd(url,ta,'photo.extra.confirm',dict(approval_id=x['approval_id'],expected_digest=x['digest'],confirmed=True));check('fresh regrant uses new revision and enables original PNG',s==200 and r['result']['grant_revision']==3 and exact(content(url,tc,aid,pid),'FIC-PIXELS-A'))
        check('replay old revoke does not overwrite current byte grant',cmd(url,ta,'photo.extra.revoke',dict(grant_id=grant['grant_id'],expected_grant_revision=grant['grant_revision']),'FIC-REVOKE-A')[1]['current_access_granted'] is False and exact(content(url,tc,aid,pid),'FIC-PIXELS-A'))
        import sqlite3
        with sqlite3.connect(db) as c:
            check('cold durable SQLite integrity and exactly2 PNG resources',c.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and c.execute('SELECT count(*) FROM album_media_blobs').fetchone()[0]==2)
            rows=c.execute('SELECT content_sha256,original_png FROM album_media_blobs').fetchall();check('persisted bytes match their actual hashes',all(hashlib.sha256(bytes(raw)).hexdigest()==h for h,raw in rows))
        stop(p)
        raw=db.read_bytes()+Path(str(db)+'.safety.json').read_bytes();check('runtime DB and safety contain no raw passwords or bearer sessions',not any(x.encode() in raw for x in secrets_seen+list(USERS.values())+list(NEGATIVE_CREDENTIALS.values())))
        after={p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts};check('package source hashes unchanged throughout actual contract',before==after)
        report['result']='PASS'
    except Exception as exc:report['result']='FAIL';report['error']=type(exc).__name__+': '+str(exc)
    finally:
        for p in children:
            info=next((x for x in report['owned_processes'] if x['pid']==p.pid),None)
            if not info or not info.get('stopped'):
                try:stop(p)
                except Exception as exc:report['result']='FAIL';report['cleanup_error']=type(exc).__name__
        text=json.dumps(report,ensure_ascii=False,indent=2)
        for value in secrets_seen+list(USERS.values()):text=text.replace(value,'<FIC_CREDENTIAL_REDACTED>')
        (out/'contract-receipt.json').write_text(text,encoding='utf-8')
    print(json.dumps(dict(result=report['result'],checks=len(report['checks']),http_calls=len(report['calls']),error=report['error'],receipt=str(out/'contract-receipt.json'))))
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True);a=p.parse_args();raise SystemExit(run(Path(a.out)))
