import vm from 'node:vm';import assert from 'node:assert/strict';import {webcrypto} from 'node:crypto';
const [base,mode='happy']=process.argv.slice(2);assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);const source=await(await fetch(base+'/album-client.js')).text(),html=await(await fetch(base+'/album')).text(),calls=[],checks=[];let hidden=false,holdPhoto=false,held=false,release;
const check=(name,ok)=>{assert.ok(ok,name);checks.push(name);};
class E{constructor(id=''){this.id=id;this.value='';this.textContent='';this.disabled=false;this.children=[];}replaceChildren(){this.children=[];}appendChild(x){this.children.push(x);return x;}}
function make(name,values=new Map()){
 const elements={},document={getElementById:id=>elements[id]??=new E(id),createElement:()=>new E()};for(const match of html.matchAll(/id="([^"]+)"/g))document.getElementById(match[1]);for(const [id,value] of Object.entries({account:'FIC-U-A','member-target':'FIC-U-B','extra-target':'FIC-U-C',title:'虚构三人UI活动',hint:'虚构晚间'}))document.getElementById(id).value=value;
 const storage={getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};
 const fetcher=async(path,opts)=>{const u=new URL(path,base);assert.equal(u.origin,base);const body=opts?.body?JSON.parse(opts.body):null,r=await fetch(u,opts);calls.push({context:name,path,status:r.status,method:opts?.method||'GET',op:body?.op,request_id:body?.request_id,request_fields:body?Object.keys(body):[]});if(mode==='lost_ack'&&!hidden&&body?.op==='photo.extra.confirm'){hidden=true;await r.json();throw Error('FIC_EXTRA_ACK_LOST_AFTER_COMMIT');}if(holdPhoto&&name==='C'&&path.startsWith('/api/album/photo?')){held=true;await new Promise(resolve=>release=resolve);}return r;};
 const context={document,JSON,URLSearchParams,TextEncoder,Uint8Array,crypto:webcrypto,localStorage:storage,fetch:fetcher};context.globalThis=context;vm.createContext(context);vm.runInContext(source,context);
 const data=()=>JSON.parse(elements.output.textContent),click=async id=>elements[id].onclick(),action=part=>{const b=elements.actions.children.find(x=>x.textContent.includes(part));assert.ok(b,'missing action '+part+' in '+elements.actions.children.map(x=>x.textContent).join('|'));return b;};
 async function login(user){elements.account.value=user;elements.account.onchange();elements.password.value='FIC-PASSWORD-'+user.at(-1)+'-ONLY-LOCAL-EXPERIMENT';await elements.login.onsubmit({preventDefault(){}});assert.equal(elements['account-label'].textContent,user);assert.equal(elements.password.value,'');}
 return {name,e:elements,values,data,click,action,login};
}
const A=make('A'),B=make('B'),C=make('C');check('served actual page has supported synthetic C option and distinct confirmation controls',html.includes('<option>FIC-U-C</option>')&&html.includes('id="extra-confirm"')&&html.includes('id="confirm"'));
await A.login('FIC-U-A');await A.click('create');const aid=A.data().receipt.result.activity_id;
async function openActivity(u){await u.click('list');await u.action(aid).onclick();}
async function openPhotos(u){await openActivity(u);await u.action('查看我有权看的照片元数据').onclick();}
await openActivity(A);await A.action('邀请所选成员').onclick();await B.login('FIC-U-B');await openActivity(B);await B.action('本人确认加入').onclick();await openActivity(A);await A.action('分享 FIC-META-A01').onclick();const pid=A.data().receipt.result.photo_id;
await openPhotos(B);check('actual joined B reads A synthetic descriptor with no face predicate',B.data().data.photos.length===1&&B.data().data.photos[0].uploader==='FIC-U-A');
await C.login('FIC-U-C');await C.click('extras');check('authenticated C has no grant before explicit confirmation',C.data().data.grants.length===0);
await openPhotos(A);await A.action('对所选非参与者的单照片额外访问').onclick();const preview=A.data().receipt.result;check('extra preview explicitly binds one photo and C without membership',preview.range.photo_id===pid&&preview.range.target==='FIC-U-C'&&preview.range.activity_membership_granted===false);
const before=calls.filter(x=>x.op==='photo.extra.confirm').length;await A.click('confirm');check('member old-photo confirmation button cannot confirm extra purpose',calls.filter(x=>x.op==='photo.extra.confirm').length===before);await C.click('extras');check('preview alone leaves C inbox empty',C.data().data.grants.length===0);
await A.click('extra-confirm');
if(mode==='lost_ack'){
 check('lost extra confirm ACK preserves original request barrier',A.data().pending!==null);const count=calls.filter(x=>x.path==='/api/album/commands').length;A.e.create.disabled=false;await A.click('create');check('handler does not send a new ID while unknown',calls.filter(x=>x.path==='/api/album/commands').length===count);
 const reload=make('A-reload',A.values);await reload.login('FIC-U-A');check('reload retains original ID and hash only',reload.data().pending?.request_id===A.data().pending.request_id);await reload.click('query');check('original query resolves exact committed extra grant without resend',reload.data().pending===null&&reload.data().receipt.code==='ORIGINAL_REQUEST_RECORDED'&&calls.filter(x=>x.path==='/api/album/commands').length===count);
 await C.click('extras');await C.action('读取额外授权照片').onclick();check('actual C read works after authoritative original-ID recovery',C.data().data.photo.photo_id===pid);
}else if(mode==='race'){
 await C.click('extras');holdPhoto=true;const read=C.action('读取额外授权照片').onclick();for(let i=0;i<200&&!held;i++)await new Promise(r=>setTimeout(r,5));assert.ok(held);
 await C.click('logout');await A.click('issued');await A.action('撤回给 FIC-U-C').onclick();holdPhoto=false;release();await read;
 check('old allowed read cannot repopulate signed-out C DOM',C.e['account-label'].textContent==='未登录'&&C.data().data===null);await C.login('FIC-U-C');await C.click('extras');check('new C session sees revoked grant absent',C.data().data.grants.length===0);
}else{
 await C.click('extras');check('C gets exactly one scoped extra item',C.data().data.grants.length===1);const staleButton=C.action('读取额外授权照片');await staleButton.onclick();check('C explicitly reads only granted synthetic descriptor',C.data().data.photo.photo_id===pid&&C.data().data.activity_membership_granted===false&&C.data().data.photo.media_bytes_available===false);
 await C.click('list');check('extra grant did not join C to activity',C.data().data.joined.length===0&&C.data().data.pending.length===0);
 await A.click('issued');await A.action('撤回给 FIC-U-C').onclick();await C.click('extras');check('explicit revoke removes current C inbox item',C.data().data.grants.length===0);await staleButton.onclick();check('stale UI button cannot bypass server revocation',C.data().data===null&&C.e.notice.textContent.includes('无权'));
}
for(const u of [A,B,C])check('no credentials rendered or persisted in '+u.name,!/[0-9a-f]{24}\.[A-Za-z0-9_-]{43}|FIC-PASSWORD/.test(JSON.stringify(u.data())+JSON.stringify([...u.values])));
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,ui:'ORIGINAL_CONTROLLER_MINIMUM_DOM_SUBSTITUTE_WITH_ACTUAL_HTTP_NOT_NATIVE_BROWSER',material:'SYNTHETIC_METADATA_NO_IMAGE_UPLOAD_OR_FACE_ANALYSIS',credentials_recorded:false}));
