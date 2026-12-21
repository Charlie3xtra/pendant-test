import vm from 'node:vm';import assert from 'node:assert/strict';import {webcrypto} from 'node:crypto';
const [base,mode='happy']=process.argv.slice(2);assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const source=await(await fetch(base+'/album-client.js')).text(),calls=[],checks=[],values=new Map();let hidden=false,holdRead=false,held=false,release;
const storage={getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};
const check=(name,ok)=>{assert.ok(ok,name);checks.push(name);};
const fetcher=async(path,opts)=>{const url=new URL(path,base);assert.equal(url.origin,base);const body=opts?.body?JSON.parse(opts.body):null,r=await fetch(url,opts);calls.push({path,status:r.status,method:opts?.method||'GET',op:body?.op,request_id:body?.request_id,request_fields:body?Object.keys(body):[]});if(mode==='lost_ack'&&!hidden&&path==='/api/album/commands'){hidden=true;await r.json();throw Error('FIC_ACK_LOST_AFTER_ACTUAL_COMMIT');}if(holdRead&&path==='/api/album/activities'){held=true;await new Promise(resolve=>release=resolve);}return r;};
const context={JSON,URLSearchParams,TextEncoder,Uint8Array,crypto:webcrypto};context.globalThis=context;vm.createContext(context);vm.runInContext(source,context);
const make=()=>context.AlbumClient.create({fetcher,storage});let c=make();const login=async(user='FIC-U-A')=>c.login(user,user==='FIC-U-A'?'FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT':'FIC-PASSWORD-B-ONLY-LOCAL-EXPERIMENT');
const create=async(rid='FIC-CONTROLLER-ORIGINAL')=>c.write('activity.create',{title:'虚构控制器私有活动',coarse_hint:'虚构午后'},rid);
await login();check('actual local password session established',c.snapshot().account==='FIC-U-A'&&c.snapshot().phase==='active');
if(mode==='happy'){
 await create();check('actual create receipt known and original barrier cleared',c.snapshot().receipt.result.code==='ACTIVITY_CREATED'&&c.snapshot().pending===null);
 await c.read('list');check('actual private activity list has created activity',c.snapshot().data.joined.length===1);
 await c.logout();check('logout clears account and private content',c.snapshot().account===null&&c.snapshot().data===null);
 const count=calls.length;await c.read('list');check('signed-out read emits no request',calls.length===count);
 await login('FIC-U-B');await c.read('list');check('new account does not inherit A activity',c.snapshot().account==='FIC-U-B'&&c.snapshot().data.joined.length===0);
}else if(mode==='lost_ack'){
 await create();check('lost ACK keeps original ID after actual server commit',c.snapshot().pending.request_id==='FIC-CONTROLLER-ORIGINAL');const count=calls.filter(x=>x.path==='/api/album/commands').length;
 await create('FIC-SHOULD-NOT-SEND');check('unknown original request blocks new writes',calls.filter(x=>x.path==='/api/album/commands').length===count);
 c=make();await login();check('controller reload restores only original request metadata',c.snapshot().pending.request_id==='FIC-CONTROLLER-ORIGINAL');await c.query();check('original-ID query resolves exact committed result without resend',c.snapshot().pending===null&&c.snapshot().receipt.code==='ORIGINAL_REQUEST_RECORDED'&&calls.filter(x=>x.path==='/api/album/commands').length===count);
 await c.read('list');check('lost ACK did not create a duplicate',c.snapshot().data.joined.length===1);
}else if(mode==='race'){
 await create();holdRead=true;const pending=c.read('list');for(let i=0;i<200&&!held;i++)await new Promise(r=>setTimeout(r,5));assert.ok(held);
 await c.logout();await login('FIC-U-B');holdRead=false;release();await pending;
 check('old A read cannot populate new B session',c.snapshot().account==='FIC-U-B'&&c.snapshot().data===null);await c.read('list');check('fresh B list stays isolated',c.snapshot().data.joined.length===0);
}else throw Error('unknown mode');
check('no password/token in state or persistent original-request metadata',!/[0-9a-f]{24}\.[A-Za-z0-9_-]{43}|FIC-PASSWORD/.test(JSON.stringify(c.snapshot())+JSON.stringify([...values])));
check('persisted values contain only original ID and body hash',Array.from(values.values()).every(v=>Object.keys(JSON.parse(v)).sort().join(',')==='body_sha256,request_id'));
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,controller:'ORIGINAL_CODE_ACTUAL_HTTP_NO_DOM_OR_BROWSER',credentials_recorded:false,persistent_values:[...values]}));
