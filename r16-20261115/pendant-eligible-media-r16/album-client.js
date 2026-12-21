/* Real local HTTP transport; no public fixture transport and no persisted credentials. */
(function(g){'use strict';
const SCOPE='SYNTHETIC_ONLY',VERSION='pendant-album-http/0.1',PREFIX='FIC-r13-album-original:';
function create({fetcher,storage,render=()=>{}}){
 let token=null,account=null,generation=0,readSeq=0,pending=null,storageFault=false;
 let state={phase:'signed_out',notice:'请用公开合成账号登录',data:null,receipt:null};
 const snapshot=()=>JSON.parse(JSON.stringify({...state,account,pending,storageFault}));
 const emit=()=>render(snapshot());
 function load(){storageFault=false;try{const raw=storage.getItem(PREFIX+account);pending=raw?JSON.parse(raw):null;if(pending&&(!/^FIC-[A-Za-z0-9-]{1,80}$/.test(pending.request_id)||! /^[0-9a-f]{64}$/.test(pending.body_sha256)))throw Error('invalid');}catch{pending=null;storageFault=true;}}
 function save(value){try{if(value)storage.setItem(PREFIX+account,JSON.stringify(value));else storage.removeItem(PREFIX+account);pending=value;return true;}catch{storageFault=true;return false;}}
 function invalidate(notice='本页会话已清除'){generation++;readSeq++;token=null;account=null;pending=null;state={phase:'signed_out',notice,data:null,receipt:null};emit();}
 async function request(path,body,secret=token){const r=await fetcher(path,{method:body?'POST':'GET',headers:{...(body?{'Content-Type':'application/json'}:{}),...(secret?{Authorization:'Bearer '+secret}:{})},...(body?{body:JSON.stringify(body)}:{})});return {status:r.status,data:await r.json()};}
 async function login(user,password){invalidate('正在校验本机合成凭据');const e=generation;state.phase='signing_in';emit();try{const r=await request('/api/identity/login',{scope:SCOPE,account_id:user,password},null);if(e!==generation)return;if(r.status!==200||r.data.account_id!==user||typeof r.data.token!=='string')throw Error('login');token=r.data.token;account=user;load();state.phase='active';state.notice=pending?'有原请求待查询，禁止新写入':'会话已验证；设备操作权与相册成员资格分别判断';emit();}catch{if(e===generation)invalidate('登录失败或结果不可用');}}
 async function logout(){const old=token;invalidate('已清除页面；服务端退出结果待确认');if(old)try{await request('/api/identity/logout',{scope:SCOPE},old);}catch{/* no retry */}}
 async function read(kind,fields={}){
  if(!token||state.phase!=='active')return;const paths={list:'/api/album/activities',activity:'/api/album/activity',photos:'/api/album/photos',assets:'/api/album/assets',extra:'/api/album/extra-inbox',issued:'/api/album/extra-issued',photo:'/api/album/photo'};if(!paths[kind])return;
  const query=new URLSearchParams(fields).toString(),e=generation,s=++readSeq;state.data=null;state.notice='正在读取';emit();
  try{const r=await request(paths[kind]+(query?'?'+query:''));if(e!==generation||s!==readSeq)return;if(r.status===401){invalidate('会话失效，内容已清除');return;}if(r.status!==200||r.data.scope!==SCOPE||r.data.protocol_version!==VERSION)throw Error('denied');state.data={kind,...r.data};state.notice='已读取服务端当前授权范围';emit();}catch{if(e===generation&&s===readSeq){state.data=null;state.notice='读取失败或无权访问，内容已清除';emit();}}
 }
 async function hash(body){const bytes=new TextEncoder().encode(JSON.stringify(sort(body)));const out=await g.crypto.subtle.digest('SHA-256',bytes);return Array.from(new Uint8Array(out),x=>x.toString(16).padStart(2,'0')).join('');}
 function sort(v){if(Array.isArray(v))return v.map(sort);if(v&&typeof v==='object')return Object.fromEntries(Object.keys(v).sort().map(k=>[k,sort(v[k])]));return v;}
 async function write(op,fields,requestId){
  if(!token||state.phase!=='active'||pending||storageFault){state.notice='会话不可用或原请求未确定，禁止新写入';emit();return;}
  if(!/^FIC-[A-Za-z0-9-]{1,80}$/.test(requestId)){state.notice='需要合成原请求ID';emit();return;}
  const e=generation,owner=account,body={scope:SCOPE,protocol_version:VERSION,request_id:requestId,op,fields};state.phase='preparing';state.data=null;emit();
  let fingerprint;try{fingerprint=await hash(body);}catch{if(e===generation){state.phase='active';state.notice='无法建立原请求指纹，未发送';emit();}return;}
  if(e!==generation||owner!==account)return;
  if(!save({request_id:requestId,body_sha256:fingerprint})){state.phase='active';state.notice='无法保存原请求屏障，未发送';emit();return;}
  state.phase='submitting';state.notice='正在提交；未知时只查询此ID';emit();
  try{const r=await request('/api/album/commands',body);if(e!==generation)return;if(r.status===401){invalidate('会话失效；保留原请求，重新登录后查询');return;}
   if(r.data.scope!==SCOPE||r.data.protocol_version!==VERSION)throw Error('unknown');
   const recorded=['REQUEST_RECORDED','RESTRICTIVE_REQUEST_RECORDED','ORIGINAL_REQUEST_REPLAY'].includes(r.data.code)&&r.data.request_id===requestId;
   if(recorded||(r.data.code==='COMMAND_REJECTED_NO_NEW_WRITE'&&r.data.terminal_no_write===true&&r.data.request_id===requestId)){state.receipt=r.data;save(null);state.notice='服务端已给出此请求结果；查看原回执，不自动重发';}
   else throw Error('unknown');state.phase='active';emit();
  }catch{if(e===generation){state.phase='active';state.notice='提交结果未知；仅查询原ID，不重发';emit();}}
 }
 async function query(){if(!token||!pending||state.phase!=='active')return;const e=generation,original={...pending};state.data=null;state.notice='正在查询原请求';emit();try{const r=await request('/api/album/request?request_id='+encodeURIComponent(original.request_id));if(e!==generation)return;if(r.status===401){invalidate('会话失效，原请求仍保留');return;}if(r.status!==200||r.data.scope!==SCOPE||r.data.protocol_version!==VERSION)throw Error('query');state.receipt=r.data;if(r.data.code==='ORIGINAL_REQUEST_RECORDED'&&r.data.body_sha256===original.body_sha256){save(null);state.notice='原请求已记录；历史回执不授予当前访问权';}else state.notice='查询当时尚未记录或限制待落库；仍可能迟到，继续保留原ID';emit();}catch{if(e===generation){state.notice='原请求查询失败；不重发';emit();}}}
 emit();return {login,logout,read,write,query,invalidate,snapshot};
}
g.AlbumClient={create};
if(typeof document!=='undefined'){
 const $=id=>document.getElementById(id);let client;const actions=$('actions'),out=$('output');
 const button=(label,fn)=>{const b=document.createElement('button');b.textContent=label;b.onclick=fn;actions.appendChild(b);};
 const rid=()=> 'FIC-ALBUM-'+g.crypto.randomUUID();
 const write=(op,f)=>client.write(op,f,rid());
 function render(s){$('notice').textContent=s.notice;$('account-label').textContent=s.account||'未登录';out.textContent=JSON.stringify({data:s.data,receipt:s.receipt,pending:s.pending},null,2);actions.replaceChildren();$('create').disabled=s.phase!=='active'||!!s.pending||s.storageFault;$('query').disabled=!s.pending||s.phase!=='active';
  const d=s.data;if(!d)return;
  if(d.kind==='list')for(const item of [...d.joined,...d.pending])button((item.title||'待确认邀请')+' · '+item.activity_id,()=>client.read('activity',{activity_id:item.activity_id}));
  if(d.kind==='activity'){
   if(d.code==='PENDING_MINIMAL_SUMMARY'){button('本人确认加入',()=>write('activity.respond',{activity_id:d.activity_id,accept:true,expected_member_revision:d.member_revision}));button('拒绝邀请',()=>write('activity.respond',{activity_id:d.activity_id,accept:false,expected_member_revision:d.member_revision}));}
   else{button('查看我有权看的照片元数据',()=>client.read('photos',{activity_id:d.activity_id}));button('邀请所选成员（须对方确认）',()=>write('activity.invite',{activity_id:d.activity_id,target:$('member-target').value,expected_membership_revision:d.membership_revision}));for(const key of s.account==='FIC-U-A'?['FIC-META-A01','FIC-META-A02']:s.account==='FIC-U-B'?['FIC-META-B01']:[])button('分享 '+key+' 元数据',()=>write('photo.share',{activity_id:d.activity_id,asset_key:key}));button('本人退出访问（照片处置未定）',()=>write('activity.exit',{activity_id:d.activity_id,expected_member_revision:d.member_revision}));}
  }
  if(d.kind==='photos')for(const p of d.photos)if(p.uploader===s.account){button('预览 '+p.photo_id+' 的成员旧照片扩权',()=>write('photo.expansion.preview',{activity_id:d.activity_id,photo_id:p.photo_id,target:$('member-target').value}));button('撤回 '+p.photo_id+' 的成员旧照片扩权',()=>write('photo.expansion.revoke',{activity_id:d.activity_id,photo_id:p.photo_id,target:$('member-target').value,expected_acl_revision:p.acl_revision}));button('预览 '+p.photo_id+' 对所选非参与者的单照片额外访问',()=>write('photo.extra.preview',{activity_id:d.activity_id,photo_id:p.photo_id,target:$('extra-target').value}));button('查看 '+p.photo_id+' 的额外授权',()=>client.read('issued',{activity_id:d.activity_id,photo_id:p.photo_id}));}
  if(d.kind==='extra')for(const item of d.grants)button('读取额外授权照片 '+item.photo_id,()=>client.read('photo',{activity_id:item.activity_id,photo_id:item.photo_id}));
  if(d.kind==='issued')for(const item of d.grants)if(item.state==='ACTIVE')button('撤回给 '+item.target+' 的额外授权 '+item.photo_id,()=>write('photo.extra.revoke',{grant_id:item.grant_id,expected_grant_revision:item.grant_revision}));
 }
 client=create({fetcher:(...a)=>fetch(...a),storage:g.localStorage,render});
 $('login').onsubmit=e=>{e.preventDefault();const pass=$('password').value;$('password').value='';return client.login($('account').value,pass);};$('account').onchange=()=>client.invalidate('账号已切换，请重新登录');$('logout').onclick=()=>client.logout();$('list').onclick=()=>client.read('list');$('query').onclick=()=>client.query();$('create').onclick=()=>write('activity.create',{title:$('title').value,coarse_hint:$('hint').value});$('extras').onclick=()=>client.read('extra');$('issued').onclick=()=>client.read('issued');
 $('confirm').onclick=()=>{const p=client.snapshot().receipt?.result;if(p?.code==='UPLOADER_EXPANSION_PREVIEW_ONLY')return write('photo.expansion.confirm',{approval_id:p.approval_id,expected_digest:p.digest,confirmed:true});};
 $('extra-confirm').onclick=()=>{const p=client.snapshot().receipt?.result;if(p?.code==='EXTRA_ACCESS_PREVIEW_ONLY')return write('photo.extra.confirm',{approval_id:p.approval_id,expected_digest:p.digest,confirmed:true});};
}
})(globalThis);
