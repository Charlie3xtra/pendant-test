"""Real owned HTTP/process/SQLite validation; analytic pixels independent of decoder."""
from pathlib import Path
from contextlib import closing
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
import base64,concurrent.futures,copy,hashlib,json,os,queue,socket,sqlite3,struct,subprocess,sys,threading,traceback,zlib
sys.dont_write_bytecode=True;ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))

def sha(b):return hashlib.sha256(b).hexdigest()
def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
def image(color=2,bits=8,w=83,h=11,seed=19,extra=None):
    channels=3 if color in (2,6) else 2 if color==4 else 1
    if color==6:channels=4
    maximum=(1<<bits)-1;palette=[(13,37,59),(71,89,107),(131,151,173),(191,211,239)][:min(4,1<<bits)]
    rgb=[];previous=None;scans=[]
    for y in range(h):
        values=[]
        for x in range(w):
            samples=[(seed+17*x+29*y+43*c)&maximum for c in range(channels)]
            if color==3:
                samples=[(x+3*y+seed)%len(palette)];rgb.extend(palette[samples[0]])
            elif color in (0,4):rgb.extend([samples[0]*255//maximum]*3)
            else:rgb.extend(v*255//maximum for v in samples[:3])
            values.extend(samples)
        if bits<8:
            line=bytearray((len(values)*bits+7)//8)
            for i,v in enumerate(values):line[i*bits//8]|=v<<(8-bits-i*bits%8)
        elif bits==8:line=bytearray(values)
        else:line=bytearray(b''.join(v.to_bytes(2,'big') for v in values))
        prior=previous if previous is not None else bytearray(len(line));kind=y%5;bpp=max(1,(channels*bits+7)//8);filtered=bytearray()
        for j,v in enumerate(line):
            a=line[j-bpp] if j>=bpp else 0;b=prior[j];c=prior[j-bpp] if j>=bpp else 0
            if kind==0:pred=0
            elif kind==1:pred=a
            elif kind==2:pred=b
            elif kind==3:pred=(a+b)//2
            else:
                q=a+b-c;dist=[abs(q-a),abs(q-b),abs(q-c)];pred=(a,b,c)[dist.index(min(dist))]
            filtered.append((v-pred)&255)
        scans.append(bytes([kind])+filtered);previous=line
    payload=chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,bits,color,0,0,0))
    if color==3:payload+=chunk(b'PLTE',bytes(v for p in palette for v in p))
    if extra:payload+=chunk(*extra)
    raw=b'\x89PNG\r\n\x1a\n'+payload+chunk(b'IDAT',zlib.compress(b''.join(scans)))+chunk(b'IEND',b'')
    if w<=64 and h<=64:tw,th=w,h
    elif w>=h:tw,th=64,max(1,h*64//w)
    else:tw,th=max(1,w*64//h),64
    expected=bytes(rgb[((y*h//th)*w+x*w//tw)*3+c] for y in range(th) for x in range(tw) for c in range(3))
    return raw,(tw,th,expected)

def pixels(raw):
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    pos=8;data=[];header=None;types=[]
    while pos<len(raw):
        n=int.from_bytes(raw[pos:pos+4],'big');k=raw[pos+4:pos+8];b=raw[pos+8:pos+8+n]
        assert int.from_bytes(raw[pos+8+n:pos+12+n],'big')==zlib.crc32(k+b)&0xffffffff
        types.append(k)
        if k==b'IHDR':header=struct.unpack('>IIBBBBB',b)
        if k==b'IDAT':data.append(b)
        pos+=n+12
    assert header[2:]==(8,2,0,0,0) and types==[b'IHDR',b'IDAT',b'IEND'] and pos==len(raw)
    w,h=header[:2];decoded=zlib.decompress(b''.join(data));assert len(decoded)==h*(1+3*w)
    assert all(decoded[y*(1+3*w)]==0 for y in range(h))
    return w,h,b''.join(decoded[y*(1+3*w)+1:(y+1)*(1+3*w)] for y in range(h))

class Probe:
    def __init__(self,out):
        self.out=out;self.opener=build_opener(ProxyHandler({}));self.calls=[];self.checks=[];self.groups=[];self.children=[];self.current=None;self.seq=0;self.tokens=[]
    def ck(self,name,value):
        self.checks.append({'group':self.group,'name':name,'passed':bool(value)})
        if not value:raise AssertionError(name)
    def request(self,path,token=None,body=None,headers=None,method=None):
        h={'Content-Type':'application/json',**(headers or {})}
        if token:h['Authorization']='Bearer '+token
        req=Request(self.url+path,data=None if body is None else json.dumps(body).encode(),headers=h,method=method)
        try:r=self.opener.open(req,timeout=8)
        except HTTPError as e:r=e
        with r:status=r.status;raw=r.read();rh=dict(r.headers);mime=r.headers.get('Content-Type','')
        parsed=json.loads(raw) if raw and 'json' in mime else raw
        record={'group':self.group,'path':path,'method':req.get_method(),'status':status,'bytes':len(raw),'body_sha256':sha(raw),'headers':rh}
        if isinstance(parsed,dict):record['response']={k:v for k,v in parsed.items() if k!='token'}
        self.calls.append(record)
        return status,parsed,rh
    def login(self,owner):
        s,r,_=self.request('/api/identity/login',body={'scope':'SYNTHETIC_ONLY','account_id':owner,'password':'FIC-PASSWORD-'+owner[-1]+'-ONLY-LOCAL-EXPERIMENT'})
        self.ck('login '+owner,s==200);self.tokens.append(r['token']);return r['token']
    def cmd(self,t,op,rid=None,**fields):
        self.seq+=1;body={'scope':'SYNTHETIC_ONLY','protocol_version':'pendant-album-http/0.1','request_id':rid or 'FIC-R26-CMD-'+str(self.seq),'op':op,'fields':fields}
        return self.request('/api/album/commands',t,body)
    def create(self,a):
        s,r,_=self.cmd(a,'activity.create',title='FIC generated thumbnail album',coarse_hint='FIC synthetic only');self.ck('create activity',s==201);return r['result']['activity_id']
    def join(self,a,t,owner,aid):
        s,r,_=self.request('/api/album/activity?activity_id='+aid,a);self.ck('current membership revision',s==200)
        s,r,_=self.cmd(a,'activity.invite',activity_id=aid,target=owner,expected_membership_revision=r['membership_revision']);self.ck('invite',s==200)
        s,r,_=self.cmd(t,'activity.respond',activity_id=aid,accept=True,expected_member_revision=r['result']['member_revision']);self.ck('join',s==200);return r['result']['member_revision']
    def upload(self,t,aid,raw,expect=201):
        self.seq+=1
        body={'scope':'SYNTHETIC_ONLY','protocol_version':'pendant-opaque-png-subset-candidate-http/0.1','request_id':'FIC-R26-UP-'+str(self.seq),'op':'photo.upload.png-subset.synthetic','fields':{'activity_id':aid,'media_type':'image/png','content_sha256':sha(raw),'data_base64':base64.b64encode(raw).decode(),'semantic_profile':'OPAQUE_NO_ANCILLARY_V1'}}
        s,r,_=self.request('/api/png-subset/requests',t,body);self.ck('upload expected '+str(expect),s==expect)
        return r['result'].get('photo_id')
    def thumb(self,t,aid,pid,descriptor=False,headers=None,method=None):return self.request(('/api/media/thumbnail-descriptor' if descriptor else '/api/media/thumbnail')+'?activity_id='+aid+'&photo_id='+pid,t,headers=headers,method=method)
    def original(self,t,aid,pid):return self.request('/api/media/content?activity_id='+aid+'&photo_id='+pid,t)
    def allow(self,a,towner,aid,pid,rid=None,extra=False):
        stem='photo.extra' if extra else 'photo.expansion'
        s,r,_=self.cmd(a,stem+'.preview',activity_id=aid,photo_id=pid,target=towner);self.ck('uploader preview',s==201);preview=r['result']
        s,r,_=self.cmd(a,stem+'.confirm',rid=rid,approval_id=preview['approval_id'],expected_digest=preview['digest'],confirmed=True);self.ck('uploader confirmation',s==200)
        return r['result'],preview
    def revoke(self,a,aid,pid,owner,g,rid=None):return self.cmd(a,'photo.expansion.revoke',rid=rid,activity_id=aid,photo_id=pid,target=owner,expected_acl_revision=g['acl_revision'])
    def control(self,body):
        p=self.current['proc'];p.stdin.write(json.dumps(body)+'\n');p.stdin.flush()
        line=self.current['queue'].get(timeout=10)
        if not line:raise RuntimeError('private control EOF')
        return json.loads(line)['result']
    def cache(self):return self.control({'op':'source-audit'})['thumbnail_cache']
    def start(self,root,legacy=False):
        n=len(self.children)+1;stderr=open(self.out/f'process-{n}.stderr.txt','wb')
        command=[sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/('record_playback_process.py' if legacy else 'thumbnail_process.py')),'--run-root',str(root),'--explicit-r25' if legacy else '--explicit-r26']
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,text=True,encoding='utf-8',cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        q=queue.Queue();lines=[]
        def reader():
            for line in p.stdout:lines.append(line);q.put(line)
            q.put('')
        thread=threading.Thread(target=reader,daemon=True);thread.start()
        row={'proc':p,'stderr':stderr,'queue':q,'lines':lines,'reader':thread,'n':n,'root':str(root),'legacy':legacy};self.children.append(row);self.current=row
        line=q.get(timeout=15)
        if not line:raise RuntimeError('owned worker failed startup')
        info=json.loads(line);self.url=info['url'];row['info']=info
        self.ck('owned worker PID',info['pid']==p.pid)
    def stop(self):
        row=self.current
        if row is None:return
        p=row['proc']
        if p.poll() is None:p.stdin.write('STOP\n');p.stdin.flush()
        p.wait(timeout=15);row['reader'].join(3);p.stdin.close();p.stdout.close();row['stderr'].close();self.current=None
        row['exit_code']=p.returncode;self.ck('worker normal exit',p.returncode==0 and not row['reader'].is_alive())
        tail=json.loads(row['lines'][-1]);row['cleanup']=tail
        self.ck('worker resources closed',tail['cleanup'] and tail['listener_fileno']==-1 and not tail['thread_alive'] and tail['mapping_closed'] and tail['video_closed'] and tail['player_closed'] and tail['player_outputs_released'])
        if not row['legacy']:self.ck('cache released',tail['thumbnail_cache']['closed'] and tail['thumbnail_cache']['entries']==0 and tail['thumbnail_cache']['cached_bytes']==0)
        with socket.socket() as s:
            s.settimeout(.3);closed=s.connect_ex(('127.0.0.1',int(row['info']['url'].rsplit(':',1)[1])))!=0
        self.ck('owned port no longer listening',closed)
        text=''.join(row['lines']);err=(self.out/f"process-{row['n']}.stderr.txt").read_text(encoding='utf-8')
        self.ck('no leaked bearer or resource warning',all(t not in text+err for t in self.tokens) and not any(v in err for v in ('ResourceWarning','Exception ignored')))
        (self.out/f"process-{row['n']}.stdout.txt").write_text(text,encoding='utf-8')
    def ok(self,name):self.groups.append(name)

def run(out):
    out=out.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError('NEW_EVIDENCE_OUTSIDE_PACKAGE_REQUIRED')
    out.mkdir(parents=True);q=Probe(out);q.group='startup';root=out/'FIC-R26';before={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in ROOT.rglob('*') if p.is_file()};report={'result':'RUNNING'}
    try:
        q.start(root);a,b,c=(q.login('FIC-U-'+x) for x in 'ABC')
        q.group='formats-and-independent-pixels';aid=q.create(a);samples=[]
        for color,depths in ((0,(1,2,4,8,16)),(2,(8,16)),(3,(1,2,4,8))):
            for bits in depths:
                raw,expected=image(color,bits);pid=q.upload(a,aid,raw);s,data,h=q.thumb(a,aid,pid)
                q.ck('analytic pixels all row filters '+str((color,bits)),s==200 and pixels(data)==expected)
                q.ck('private PNG headers',h.get('Cache-Control')=='private, no-store' and h.get('X-Content-Type-Options')=='nosniff' and h.get('Content-Type')=='image/png')
                s,d,_=q.thumb(a,aid,pid,True);q.ck('descriptor bound source and derivative',s==200 and d['source_sha256']==sha(raw) and d['thumbnail_sha256']==sha(data) and (d['width'],d['height'])==expected[:2])
                (out/f'FIC-source-{color}-{bits}.png').write_bytes(raw);(out/f'FIC-thumb-{color}-{bits}.png').write_bytes(data)
                samples.append((pid,raw,expected))
        for w,h in ((17,129),(1,256),(256,1),(7,5),(256,256)):
            raw,expected=image(0,8,w,h);pid=q.upload(a,aid,raw);s,data,_=q.thumb(a,aid,pid);q.ck('aspect/no upscale/bounds '+str((w,h)),s==200 and pixels(data)==expected)
        q.ck('warm cache exercised',q.cache()['hits']>=11);q.ok(q.group)

        q.group='per-uploader-late-member-and-revoke';album=q.create(a);raw,expected=image(seed=23);pa=q.upload(a,album,raw);q.thumb(a,album,pa)
        q.join(a,b,'FIC-U-B',album);pb=q.upload(b,album,raw);q.thumb(b,album,pb);revC=q.join(a,c,'FIC-U-C',album)
        for pid in (pa,pb):q.ck('late member denied both derivatives and originals',q.thumb(c,album,pid)[0]==404 and q.thumb(c,album,pid,True)[0]==404 and q.original(c,album,pid)[0]==404)
        q.ck('other uploader cannot grant A photo',q.cmd(b,'photo.expansion.preview',activity_id=album,photo_id=pa,target='FIC-U-C')[0]==403)
        gb,_=q.allow(b,'FIC-U-C',album,pb);q.ck('B consent does not authorize A same pixels',q.thumb(c,album,pb)[0]==200 and q.thumb(c,album,pa)[0]==404)
        ga,preview=q.allow(a,'FIC-U-C',album,pa,rid='FIC-R26-GRANT-A');q.ck('A consent permits both exact original and derivative',q.original(c,album,pa)[:2]==(200,raw) and pixels(q.thumb(c,album,pa)[1])==expected)
        q.ck('revoke acknowledged',q.revoke(a,album,pa,'FIC-U-C',ga)[0]==200)
        q.ck('warm cache cannot bypass per-photo revoke',q.thumb(c,album,pa)[0]==404 and q.thumb(c,album,pa,True)[0]==404 and q.thumb(c,album,pb)[0]==200)
        s,r,_=q.cmd(a,'photo.expansion.confirm',rid='FIC-R26-GRANT-A',approval_id=preview['approval_id'],expected_digest=preview['digest'],confirmed=True)
        q.ck('old receipt never restores derivative permission',s==200 and r['historical_receipt_only'] and not r['current_access_granted'] and q.thumb(c,album,pa)[0]==404)
        q.allow(a,'FIC-U-C',album,pa);q.ck('fresh consent can permit existing cache',q.thumb(c,album,pa)[0]==200)
        q.ck('member exit',q.cmd(c,'activity.exit',activity_id=album,expected_member_revision=revC)[0]==200)
        q.ck('exit closes warm derivatives',q.thumb(c,album,pa)[0]==404 and q.thumb(c,album,pb)[0]==404)
        q.join(a,c,'FIC-U-C',album);q.ck('rejoin does not inherit old photo grants',q.thumb(c,album,pa)[0]==404 and q.thumb(c,album,pb)[0]==404);q.ok(q.group)

        q.group='cache-corruption-and-original-integrity';pid,source,expected=samples[0]
        q.thumb(a,aid,pid);q.thumb(a,aid,samples[1][0])
        for kind in ('CORRUPT_BYTES','TEXT','WRONG_SOURCE','SWAP_OTHER_ENTRY'):
            q.control({'op':'thumbnail.lab-cache','photo_id':pid,'kind':kind});old=q.cache()['generated'];s,data,_=q.thumb(a,aid,pid)
            q.ck('corrupt or cross-photo cache regenerated '+kind,s==200 and pixels(data)==expected and q.cache()['generated']==old+1)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db:
            db.row_factory=sqlite3.Row;blob=dict(db.execute('SELECT * FROM album_media_blobs WHERE photo_id=?',(pid,)).fetchone())
        for bad in (b'X'*len(source),'X'*len(source)):
            with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute('UPDATE album_media_blobs SET original_png=? WHERE photo_id=?',(bad,pid))
            old=q.cache();q.ck('warm cache cannot bypass missing/corrupt original type/hash',q.thumb(a,aid,pid)[0]==404 and q.thumb(a,aid,pid,True)[0]==404 and q.cache()==old)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute('DELETE FROM album_media_blobs WHERE photo_id=?',(pid,))
        q.ck('warm cache cannot bypass missing original',q.thumb(a,aid,pid)[0]==404)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute('INSERT INTO album_media_blobs VALUES(?,?,?,?,?,?)',tuple(blob[k] for k in ('photo_id','fixture_id','media_type','content_sha256','byte_count','original_png')))
        q.ck('restored valid source yields correct pixels',pixels(q.thumb(a,aid,pid)[1])==expected);q.ok(q.group)

        q.group='extra-photo-and-current-qualification';extra=q.create(a);eraw,eexp=image(seed=61);ep=q.upload(a,extra,eraw)
        q.allow(a,'FIC-U-C',extra,ep,extra=True);q.ck('original byte grant inherits derivative only for same resource',q.thumb(c,extra,ep)[0]==200 and q.original(c,extra,ep)[0]==200)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:
            saved=db.execute("SELECT * FROM identity_device_access WHERE device_id='FIC-D-C'").fetchone();db.execute("DELETE FROM identity_device_access WHERE device_id='FIC-D-C'")
        old=q.cache();q.ck('current actor qualification checked before warm cache',q.thumb(c,extra,ep)[0]==403 and q.thumb(c,extra,ep,True)[0]==403 and q.original(c,extra,ep)[0]==403 and q.cache()==old)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute('INSERT INTO identity_device_access VALUES(?,?,?,?)',saved)
        q.ck('C inactive control is still qualified owner',q.thumb(c,extra,ep)[0]==200)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:
            savedA=db.execute("SELECT * FROM identity_device_access WHERE device_id='FIC-D-A'").fetchone();db.execute("DELETE FROM identity_device_access WHERE device_id='FIC-D-A'")
        q.ck('extra grant issuer qualification follows original gate',q.thumb(c,extra,ep)[0]==404 and q.original(c,extra,ep)[0]==404)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute('INSERT INTO identity_device_access VALUES(?,?,?,?)',savedA)
        q.ck('qualified issuer restored only as explicit owned fixture',q.thumb(c,extra,ep)[0]==200)
        with closing(sqlite3.connect(root/'FIC-core.sqlite')) as db,db:db.execute("UPDATE album_extra_grants SET scope='NONPARTICIPANT_SINGLE_PHOTO_DESCRIPTOR_READ' WHERE photo_id=?",(ep,))
        q.ck('descriptor-only grant does not authorize bytes',q.thumb(c,extra,ep)[0]==404 and q.thumb(c,extra,ep,True)[0]==404 and q.original(c,extra,ep)[0]==404)
        q.ok(q.group)

        q.group='strict-transport-and-same-PNG-subset';pid=samples[0][0]
        missing=q.thumb(b,aid,pid);unknown=q.thumb(b,aid,'FIC-UNKNOWN')
        q.ck('qualified forbidden and unknown uniform',missing[:2]==unknown[:2] and missing[0]==404)
        q.ck('anonymous rejected',q.thumb(None,aid,pid)[0]==401)
        for header in ({'Range':'bytes=0-3'},{'If-None-Match':'FIC-etag'},{'If-Modified-Since':'FIC-date'},{'If-Range':'FIC-range'}):q.ck('no conditional/range bytes or 304',q.thumb(a,aid,pid,headers=header)[0]==400 and q.thumb(a,aid,pid,True,headers=header)[0]==400)
        for method in ('HEAD','PUT','DELETE'):q.ck('unsupported method '+method,q.thumb(a,aid,pid,method=method)[0]==405)
        for suffix in ('&actor=FIC-U-C','&token=FIC-forged','&photo_id='+pid,'&profile=FIC-forged'):
            q.ck('strict exact query',q.request('/api/media/thumbnail?activity_id='+aid+'&photo_id='+pid+suffix,a)[0]==400)
        q.ck('no public digest route',q.request('/api/media/thumbnail/'+sha(source),a)[0]==404)
        for raw in (image(4,8)[0],image(6,8)[0],image(extra=(b'tIME',struct.pack('>HBBBBB',2026,11,15,1,2,3)))[0],image(extra=(b'eXIf',b'FIC synthetic EXIF'))[0],b'FIC-not-PNG',source[:-1]+bytes([source[-1]^1])):q.upload(a,aid,raw,400)
        temp=q.login('FIC-U-A');q.thumb(temp,aid,pid);q.request('/api/identity/logout',temp,{'scope':'SYNTHETIC_ONLY'});q.ck('logout denies cached read and descriptor',q.thumb(temp,aid,pid)[0]==401 and q.thumb(temp,aid,pid,True)[0]==401)
        q.ok(q.group)

        q.group='bounded-cache-and-unmodified-player-smoke'
        for seed in range(100,134):
            raw,_=image(0,8,8,8,seed);p=q.upload(a,aid,raw);q.ck('bounded cache fixture read',q.thumb(a,aid,p)[0]==200)
        ca=q.cache();q.ck('LRU bounded private memory',ca['entries']==32 and ca['evicted']>0)
        for event in ({'kind':'place','tag':'FIC-TAG-A-01','media_mode':'LOCAL'},{'kind':'advance','ms':40},{'kind':'advance','ms':125},{'kind':'remove'}):
            q.seq+=1;s,d,_=q.request('/api/record-player/commands',a,{'scope':'SYNTHETIC_ONLY','protocol_version':'pendant-record-player-http/0.1','request_id':'FIC-R26-PLAYER-'+str(q.seq),'event':event});q.ck('inherited player endpoint available',s==200)
            if event=={'kind':'advance','ms':125}:q.ck('inherited actual fake PCM consumption',d['result']['state']['output']['cursor_frames']==1000)
        q.ck('inherited removal output released',not d['result']['state']['output']['active'] and d['result']['state']['output']['retained_PCM_bytes']==0)
        audit=q.control({'op':'source-audit'});q.ck('loaded exact fork sources',all(before.get(n)==v for n,v in audit['loaded_source_hashes'].items()))
        q.ck('new decoder and unchanged guard loaded',audit['loaded_source_hashes'].get('thumbnail_model.py')==before['thumbnail_model.py'] and audit['loaded_source_hashes'].get('vendor/a06_png_r3/png_guard.py')==before['vendor/a06_png_r3/png_guard.py'])
        (out/'source-audit.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8');q.ok(q.group)

        q.group='busy-revoke-and-restart-reconciliation';busy=q.create(a);braw,bexp=image(seed=77);bp=q.upload(a,busy,braw);q.join(a,b,'FIC-U-B',busy);g,pr=q.allow(a,'FIC-U-B',busy,bp,rid='FIC-R26-BUSY-GRANT');q.ck('warm B derivative before revoke',q.thumb(b,busy,bp)[0]==200)
        with closing(sqlite3.connect(root/'FIC-core.sqlite',timeout=.25)) as lock:
            lock.execute('BEGIN IMMEDIATE');s,d,_=q.revoke(a,busy,bp,'FIC-U-B',g,rid='FIC-R26-BUSY-REVOKE');q.ck('busy revoke reports unknown',s==503)
            q.ck('durable restriction blocks warm cache before SQL commit',q.thumb(b,busy,bp)[0]==404 and q.thumb(b,busy,bp,True)[0]==404 and q.original(b,busy,bp)[0]==404)
            q.stop();lock.rollback()
        q.start(root);q.ck('old session invalid after process restart',q.thumb(b,busy,bp)[0]==401);a,b=q.login('FIC-U-A'),q.login('FIC-U-B')
        q.ck('cache starts cold',q.cache()['entries']==0)
        q.ck('revoke survives restart and cold cache',q.thumb(b,busy,bp)[0]==404 and q.original(b,busy,bp)[0]==404)
        s,r,_=q.request('/api/album/request?request_id=FIC-R26-BUSY-REVOKE',a);q.ck('original revoke query reconciled historical only',s==200 and r['historical_receipt_only'] and not r['current_access_granted'])
        q.ck('uploader can regenerate deterministic correct derivative',pixels(q.thumb(a,busy,bp)[1])==bexp)
        old,qpreview=g,pr
        s,r,_=q.cmd(a,'photo.expansion.confirm',rid='FIC-R26-BUSY-GRANT',approval_id=pr['approval_id'],expected_digest=pr['digest'],confirmed=True);q.ck('old grant replay after restart cannot restore cache access',s==200 and r['historical_receipt_only'] and q.thumb(b,busy,bp)[0]==404)
        q.stop();q.ok(q.group)

        q.group='startup-generation-and-profile-guards';bad=out/'FIC-bad-profile.json';profile=json.loads((ROOT/'THUMBNAIL-PROFILE.json').read_text(encoding='utf-8'));profile['max_width']=128;bad.write_text(json.dumps(profile),encoding='utf-8')
        args=[sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'thumbnail_process.py'),'--run-root',str(out/'FIC-reject-profile'),'--explicit-r26','--thumbnail-profile',str(bad)]
        r=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',timeout=15,cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));(out/'negative-profile.stderr.txt').write_text(r.stderr,encoding='utf-8')
        q.ck('changed experiment profile rejected before core creation',r.returncode==1 and 'EXACT_EXPLICIT_R26' in r.stderr and not (out/'FIC-reject-profile/FIC-core.sqlite').exists())
        legacy=out/'FIC-owned-r25-negative-fixture';q.start(legacy,legacy=True);q.stop();snap={p.relative_to(legacy).as_posix():(sha(p.read_bytes()),p.stat().st_mtime_ns) for p in legacy.rglob('*') if p.is_file()}
        args=[sys.executable,'-B','-W','error::ResourceWarning',str(ROOT/'thumbnail_process.py'),'--run-root',str(legacy),'--explicit-r26'];r=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',timeout=15,cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));(out/'negative-generation.stderr.txt').write_text(r.stderr,encoding='utf-8')
        q.ck('r25 core not adopted',r.returncode==1 and 'R26_NEW_CORE_REQUIRED_NO_R25_ADOPTION' in r.stderr)
        after={p.relative_to(legacy).as_posix():(sha(p.read_bytes()),p.stat().st_mtime_ns) for p in legacy.rglob('*') if p.is_file()};q.ck('owned old-generation fixture bytes and mtimes unchanged',after==snap)
        q.ok(q.group)
        report['result']='PASS'
    except Exception as e:
        report.update(result='FAIL',error=type(e).__name__+': '+str(e));(out/'failure-traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        if q.current:
            try:q.stop()
            except Exception as e:
                report['cleanup_error']=str(e);p=q.current['proc'];p.kill();p.wait(5)
                for key in ('stdin','stdout'):
                    stream=getattr(p,key)
                    if stream:stream.close()
                q.current['stderr'].close()
        current={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in ROOT.rglob('*') if p.is_file()}
        report.update(groups_passed=q.groups,checks=q.checks,checks_total=len(q.checks),actual_HTTP=len(q.calls),HTTP=q.calls,
            source_unchanged=current==before,source_hashes_before=before,
            owned_processes=[{k:v for k,v in row.items() if k in ('n','root','legacy','info','exit_code','cleanup')} for row in q.children],
            test_scope='SYNTHETIC_OPAQUE_PNG_DERIVATIVE_AND_CURRENT_ORIGINAL_AUTHORIZATION_ONLY',
            browser_tested=False,real_media_used=False,real_hardware_tested=False,
            no_new_friend_policy=True,no_EXIF_or_time_location_matching=True,voice_HTTP_integrated=False,
            prior_r25_independent_suite_rerun=False)
        if not report['source_unchanged']:report['result']='FAIL'
        (out/'thumbnail-validation-receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report.get(k) for k in ('result','error','checks_total','actual_HTTP','groups_passed','source_unchanged','cleanup_error')},ensure_ascii=False))
    return 0 if report['result']=='PASS' else 1
