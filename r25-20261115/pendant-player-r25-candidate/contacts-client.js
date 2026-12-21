export const CONTACT_VERSION='pendant-contact-message-http/0.1';
export const SOFTWARE_VERSION='pendant-software-lab-http/0.1';
export const VIDEO_FIXTURE_VERSION='pendant-pairing-video-sqlite-candidate-http/0.2';
const S='SYNTHETIC_ONLY',ALLOWED_ACCOUNTS=['FIC-U-A','FIC-U-B','FIC-U-C'];
const clone=x=>JSON.parse(JSON.stringify(x));
const freeze=x=>{if(x&&typeof x==='object'){Object.values(x).forEach(freeze);Object.freeze(x);}return x;};
export function createContactClient({baseURL,fetchImpl=globalThis.fetch,storage=globalThis.localStorage,cryptoImpl=globalThis.crypto,onChange=()=>{},hashHook=null,idFactory=null}){
  const base=new URL(baseURL);if(base.protocol!=='http:'||base.hostname!=='127.0.0.1'||base.username||base.password||base.search||base.hash)throw Error('OWN_LOOPBACK_ONLY');
  const origin=base.origin,prefix='fic-contact-pending-v1:'+origin+':';
  const subscribers=new Set();
  const playbacks=new Map(); // Ephemeral, never persisted or restored by a receipt.
  const uid=()=>idFactory?idFactory():'FIC-CM-'+cryptoImpl.randomUUID().replaceAll('-','');
  let token=null,account=null,epoch=0,generation=1,context=uid(),entry='',text='',preview=null,directory=null,inbox=[],softwareState=null,activeOp=null,lastResult=null,error=null,edits=new Set();
  const pending=owner=>{
    if(!storage||typeof storage.setItem!=='function')throw Error('PENDING_STORAGE_REQUIRED');
    const rows=[];for(let i=0;i<storage.length;i++){const k=storage.key(i);if(!k?.startsWith(prefix+owner+':'))continue;const r=JSON.parse(storage.getItem(k));if(r.version!==1||r.owner!==owner||r.origin!==origin||typeof r.request_id!=='string'||typeof r.body_sha256!=='string')throw Error('PENDING_JOURNAL_INVALID');rows.push(r);}return rows;
  };
  const safePending=()=>{try{return account?pending(account):[];}catch{return [{invalid:true}];}};
  const state=()=>({account,subject_version:epoch,connected:!!token,busy:!!activeOp||edits.size>0,generation,context,entry_id:entry,text,preview:preview?clone(preview):null,directory:directory?clone(directory):null,inbox:clone(inbox),softwareState:softwareState?clone(softwareState):null,pending:safePending(),lastResult:lastResult?clone(lastResult):null,error});
  const notify=()=>{onChange(state());for(const subscriber of [...subscribers])subscriber(state());};
  const capture=()=>{if(!token||!account)throw Error('LOGIN_REQUIRED');return {token,account,epoch,generation,context,entry,text};};
  const same=(s,draft=false)=>s.epoch===epoch&&s.account===account&&s.token===token&&(!draft||(s.generation===generation&&s.context===context));
  const check=(s,draft=false)=>{if(!same(s,draft))throw Error('STALE_SUBJECT_OR_DRAFT');};
  function clearSubject(reason=null){
    epoch++;token=null;account=null;preview=null;directory=null;inbox=[];softwareState=null;activeOp=null;edits.clear();entry='';text='';lastResult=null;context=uid();generation=1;error=reason;playbacks.clear();notify();
    // The owner-scoped pending journal survives invalidation and reauthentication.
  }
  function invalidate(s){check(s);clearSubject('SESSION_INVALIDATED_REAUTH_REQUIRED');throw Error('SESSION_INVALIDATED_REAUTH_REQUIRED');}
  const videoCapability=()=>{
    const c=directory?.pairing_video_fixture;
    if(c?.interface_version!==VIDEO_FIXTURE_VERSION||c.fixture_only!==true||c.durability_accepted!==false||c.durability_implemented!==true||c.repository_kind!=='A08_SQLITE_ADAPTER_CANDIDATE'||typeof c.repository_epoch!=='string')throw Error('EXPLICIT_SQLITE_VIDEO_CANDIDATE_CAPABILITY_REQUIRED');
    return c;
  };
  const currentVideo=c=>{if(videoCapability().repository_epoch!==c.repository_epoch)throw Error('STALE_VIDEO_REPOSITORY');};
  async function request(path,body,s){
    check(s);const h={'Content-Type':'application/json','Authorization':'Bearer '+s.token};
    const r=await fetchImpl(origin+path,{method:body===undefined?'GET':'POST',headers:h,body:body===undefined?undefined:JSON.stringify(body)});check(s);
    if(r.status===401)invalidate(s); // Status alone suffices, even with a bad JSON body.
    const data=await r.json();check(s);
    if(r.status===403&&(data.error==='SYSTEM_DEVICE_QUALIFICATION_REQUIRED'||data.result?.code==='SYSTEM_DEVICE_QUALIFICATION_REQUIRED'))invalidate(s);
    return {status:r.status,data};
  }
  async function hash(raw){if(hashHook)return hashHook(raw);const bytes=new TextEncoder().encode(raw);const h=await cryptoImpl.subtle.digest('SHA-256',bytes);return Array.from(new Uint8Array(h),x=>x.toString(16).padStart(2,'0')).join('');}
  async function mutate(s,op,fields,{draft=true,positive=true,software=false,video=false}={}){
    check(s,draft);if(positive&&pending(s.account).length)throw Error('QUERY_PENDING_ORIGINAL_ONLY');
    const version=video?VIDEO_FIXTURE_VERSION:software?SOFTWARE_VERSION:CONTACT_VERSION;
    const rid=uid(),body={scope:S,protocol_version:version,request_id:rid,op,fields:clone(fields)};
    // The wire body hash uses canonical sorted keys, same as the server.
    const sorted=v=>Array.isArray(v)?v.map(sorted):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,sorted(v[k])])):v;
    const canonicalHash=await hash(JSON.stringify(sorted(body)));check(s,draft);
    const key=prefix+s.account+':'+rid,record={version:1,origin,owner:s.account,request_id:rid,body_sha256:canonicalHash,op,context:s.context,generation:s.generation,protocol_version:version,query_path:video?'/api/pairing-video/request':software?'/api/software/request':'/api/contact-messages/request'};
    storage.setItem(key,JSON.stringify(record));if(storage.getItem(key)!==JSON.stringify(record))throw Error('PENDING_STORAGE_NOT_CONFIRMED');
    let r;try{r=await request(video?'/api/pairing-video/commands':software?'/api/software/commands':'/api/contact-messages/commands',body,s);}catch(e){if(same(s)){error='结果未知：只查询原请求，不自动重发';preview=null;notify();}throw e;}
    check(s,draft);const d=r.data;
    if(d.scope!==S||d.interface_version!==version){preview=null;notify();throw Error('QUERY_PENDING_ORIGINAL_ONLY');}
    const recorded=d.request_id===rid&&d.body_sha256===canonicalHash&&['REQUEST_RECORDED','ORIGINAL_REQUEST_REPLAY'].includes(d.code);
    const terminal=d.request_id===rid&&d.code==='COMMAND_REJECTED_NO_NEW_WRITE'&&d.terminal_no_write===true;
    if(recorded||terminal)storage.removeItem(key);
    else{preview=null;notify();throw Error('QUERY_PENDING_ORIGINAL_ONLY');}
    if(r.status<200||r.status>=300){preview=null;throw Error(d.result?.code||d.error||'CONTACT_COMMAND_REJECTED');}
    return d;
  }
  async function positive(fn){
    const s=capture();if(activeOp||edits.size)throw Error('MUTATION_BUSY');if(pending(s.account).length)throw Error('QUERY_PENDING_ORIGINAL_ONLY');const id=uid();activeOp=id;error=null;notify();
    try{return await fn(s);}catch(e){if(same(s)){error=e.message;preview=null;notify();}throw e;}finally{if(activeOp===id){activeOp=null;notify();}}
  }
  const api={
    state,
    async login(owner,password){
      if(!ALLOWED_ACCOUNTS.includes(owner))throw Error('FIC_SUBJECT_REQUIRED');clearSubject();const e=epoch;
      const r=await fetchImpl(origin+'/api/identity/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scope:S,account_id:owner,password})});const d=await r.json();if(e!==epoch)throw Error('STALE_LOGIN_RESULT');if(r.status!==200||d.scope!==S||d.account_id!==owner||typeof d.token!=='string')throw Error(d.error||'LOGIN_REJECTED');
      const temporary={account:owner,token:d.token,epoch:e};const meR=await fetchImpl(origin+'/api/identity/me',{headers:{Authorization:'Bearer '+temporary.token}});const me=await meR.json();if(e!==epoch)throw Error('STALE_LOGIN_RESULT');if(meR.status!==200||me.account_id!==owner||me.system_user_eligible!==true||me.boundaries?.contact_messages!==CONTACT_VERSION)throw Error('QUALIFIED_CONTACT_IDENTITY_REQUIRED');
      token=temporary.token;account=owner;notify();return api.refresh();
    },
    async logout(){const s=token?capture():null;clearSubject();if(s){try{await fetchImpl(origin+'/api/identity/logout',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+s.token},body:JSON.stringify({scope:S})});}catch{}}},
    async refresh(){const s=capture();const r=await request('/api/contacts',undefined,s);if(r.status!==200||r.data.account_id!==s.account||r.data.interface_version!==CONTACT_VERSION)throw Error('DIRECTORY_MISMATCH');preview=null;if(directory?.pairing_video_fixture?.repository_epoch!==r.data.pairing_video_fixture?.repository_epoch)playbacks.clear();directory=freeze(clone(r.data));notify();return state();},
    async prepareRuntime(){return positive(async s=>{
      const actor=s.account==='FIC-U-A'?'FIC-D-A':s.account==='FIC-U-B'?'FIC-D-B':null;if(!actor)throw Error('C_MESSAGE_RUNTIME_NOT_IMPLEMENTED');
      const send=async(kind,extra={})=>{check(s);const r=await request('/api/event',{domain:'unified_simulation',event:{scope:S,protocol_version:'pendant-sim/0.1',kind,actor,...extra}},s);check(s);if(r.status!==200)throw Error(r.data.error||'RUNTIME_NOT_READY');return r.data;};
      await send('app_auth',{principal:s.account});const p=await send('pair_begin');await send('pair_confirm',{input:'physical_button',challenge:p.payload.challenge});await send('network',{online:true});await send('sync');check(s);lastResult={code:'FIC_RUNTIME_PREPARED',account:s.account,physical_proof:false};await api.refresh();return state();
    });},
    edit(nextEntry,nextText){
      entry=nextEntry;text=nextText;generation++;preview=null;error=null;notify();if(!token)return Promise.resolve(state());const s=capture(),id=uid();edits.add(id);notify();
      return mutate(s,'message.edit',{client_context_id:s.context,client_edit_generation:s.generation},{draft:false,positive:false}).then(()=>state()).catch(e=>{if(same(s)){error=e.message;notify();}throw e;}).finally(()=>{edits.delete(id);notify();});
    },
    async preview(){return positive(async s=>{
      if(!directory||!s.entry||!s.text.trim())throw Error('SELECT_CONTACT_AND_COMPLETE_TEXT');
      if(Array.from(s.text).length>directory.max_text_codepoints)throw Error('COMPLETE_TEXT_EXCEEDS_EXPLICIT_EXPERIMENT_LIMIT');
      const d=await mutate(s,'message.preview',{contact_entry_id:s.entry,expected_directory_revision:directory.directory_revision,client_context_id:s.context,client_edit_generation:s.generation,text:s.text});check(s,true);
      const p=d.result?.preview;if(d.historical_receipt_only||!p||p.sender_account!==s.account||p.text!==s.text||p.contact_entry_id!==s.entry||p.client_context_id!==s.context||p.client_edit_generation!==s.generation||p.confirmation_kind!=='FIC_VIRTUAL_BUTTON_ONLY')throw Error('PREVIEW_BINDING_MISMATCH');preview=freeze(clone(p));lastResult={code:'PREVIEW_ONLY_NO_MESSAGE',proposal_id:p.proposal_id};notify();return clone(p);
    });},
    async confirm(){return positive(async s=>{
      const p=preview;if(!p||p.client_edit_generation!==s.generation||p.sender_account!==s.account)throw Error('NEW_COMPLETE_PREVIEW_REQUIRED');
      const d=await mutate(s,'message.confirm.synthetic',{proposal_id:p.proposal_id,expected_revision:p.revision,expected_digest:p.digest,preview_challenge:p.preview_challenge,client_edit_generation:p.client_edit_generation,confirmed:true,confirmation_kind:'FIC_VIRTUAL_BUTTON_ONLY'});check(s,true);preview=null;lastResult=clone(d.result);notify();return clone(d.result);
    });},
    async cancel(){return positive(async s=>{const p=preview;if(!p)throw Error('NO_CURRENT_PREVIEW');preview=null;notify();const d=await mutate(s,'message.cancel',{proposal_id:p.proposal_id,expected_revision:p.revision});check(s);lastResult=clone(d.result);notify();return clone(d.result);});},
    async readInbox(){const s=capture();const r=await request('/api/contact-messages/inbox',undefined,s);if(r.status!==200||r.data.account_id!==s.account||!Array.isArray(r.data.messages)||r.data.messages.some(m=>m.recipient_account!==s.account))throw Error('OWN_INBOX_REQUIRED');inbox=freeze(clone(r.data.messages));notify();return clone(inbox);},
    async queryPending(requestId){const s=capture();const row=pending(s.account).find(r=>r.request_id===requestId);if(!row)throw Error('OWN_PENDING_REQUEST_REQUIRED');const path=row.query_path||'/api/contact-messages/request';if(!['/api/contact-messages/request','/api/software/request','/api/pairing-video/request'].includes(path))throw Error('PENDING_JOURNAL_INVALID');const r=await request(path+'?request_id='+encodeURIComponent(requestId),undefined,s);check(s);if(r.status!==200||r.data.interface_version!==(row.protocol_version||CONTACT_VERSION))throw Error('QUERY_FAILED');
      if(r.data.code==='ORIGINAL_REQUEST_RECORDED'&&r.data.request_id===row.request_id&&r.data.body_sha256===row.body_sha256){storage.removeItem(prefix+s.account+':'+requestId);preview=null;lastResult={code:'HISTORICAL_RECEIPT_ONLY',request_id:requestId,result:r.data.result,current_access_granted:false};error=null;notify();return clone(r.data);}error='原请求尚未记录，仍可能在途；保持未知，不重发';preview=null;notify();return clone(r.data);
    },
    async voiceCandidate(fixtureId='FIC-VOICE-HELLO'){
      const initial=capture();await api.edit('','');check(initial);
      return positive(async s=>{
        if(directory?.software_lab?.interface_version!==SOFTWARE_VERSION)throw Error('SOFTWARE_CAPABILITY_REQUIRED');
        const d=await mutate(s,'voice.candidate.synthetic',{fixture_id:fixtureId,client_context_id:s.context,client_edit_generation:s.generation},{software:true});check(s,true);const result=d.result;
        if(d.historical_receipt_only||result?.account_id!==s.account||result.client_context_id!==s.context||result.client_edit_generation!==s.generation)throw Error('VOICE_SUBJECT_OR_DRAFT_MISMATCH');
        if(result.candidate){if(result.candidate.trust!=='UNTRUSTED_CANDIDATE'||result.candidate.candidate_action!=='message_candidate'||typeof result.candidate.content!=='string')throw Error('UNTRUSTED_VOICE_DRAFT_REQUIRED');await api.edit('',result.candidate.content);check(s);}
        lastResult=clone(result);notify();return clone(result);
      });
    },
    async readSoftwareState(){const s=capture();const r=await request('/api/software/state',undefined,s);if(r.status!==200||r.data.account_id!==s.account||r.data.interface_version!==SOFTWARE_VERSION||r.data.mode!=='plan')throw Error('OWN_PLAN_STATE_REQUIRED');softwareState=freeze(clone(r.data));notify();return clone(softwareState);},
    async softwareCommand(op,fields){return positive(async s=>{
      if(directory?.software_lab?.interface_version!==SOFTWARE_VERSION||!['retention.consent.synthetic','retention.register.plan','retention.revoke','retention.check'].includes(op))throw Error('EXACT_SOFTWARE_CAPABILITY_REQUIRED');
      softwareState=null;notify();
      const d=await mutate(s,op,fields,{software:true,draft:false});check(s);lastResult=clone(d.result);await api.readSoftwareState();check(s);notify();return clone(d.result);
    });},
    async readPairingVideoState(){const s=capture(),capability=videoCapability();const r=await request('/api/pairing-video/state',undefined,s);check(s);currentVideo(capability);if(r.status!==200||r.data.account_id!==s.account||r.data.interface_version!==VIDEO_FIXTURE_VERSION||r.data.repository_epoch!==capability.repository_epoch||r.data.durability_accepted!==false)throw Error('OWN_PAIRING_VIDEO_FIXTURE_STATE_REQUIRED');return clone(r.data);},
    async pairingVideoCommand(op,fields){return positive(async s=>{
      const capability=videoCapability(),f=freeze(clone(fields));if(!['pair.begin','pair.accept','video.choose','video.open','pair.revoke'].includes(op))throw Error('EXACT_VIDEO_OPERATION_REQUIRED');
      const d=await mutate(s,op,{...f,expected_repository_epoch:capability.repository_epoch},{video:true,draft:false});check(s);currentVideo(capability);if(d.account_id!==s.account||d.repository_epoch!==capability.repository_epoch)throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');if(d.historical_receipt_only)throw Error('HISTORICAL_VIDEO_RECEIPT_QUERY_ONLY');
      const result=clone(d.result);
      if(['video.open','video.choose','pair.revoke'].includes(op)&&result?.pair_id!==f.pair_id)throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
      if(op==='video.choose'&&result.choice!==f.choice)throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
      if(op==='video.choose'||op==='pair.revoke')for(const [h,b] of playbacks)if(b.pair_id===f.pair_id)playbacks.delete(h);
      if(op==='video.open'){
        if(result.code!=='SYNTHETIC_VIDEO_HANDLE_FIXTURE'||!/^FIC-PV-H-[a-f0-9]{32}$/.test(result.handle)||result.video_kind!=='SYNTHETIC_ANIMATED_PLACEHOLDER')throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
        result.repository_epoch=capability.repository_epoch;
        playbacks.set(result.handle,freeze({pair_id:f.pair_id,repository_epoch:capability.repository_epoch,subject:s.epoch}));
      }
      lastResult={code:result?.code,fixture_only:true,durability_accepted:false};notify();return result;
    });},
    async pairingVideoFrame(handle,second,expectedPairId){
      const s=capture(),capability=videoCapability(),binding=playbacks.get(handle);
      if(!binding||binding.subject!==s.epoch||binding.repository_epoch!==capability.repository_epoch||(expectedPairId!==undefined&&expectedPairId!==binding.pair_id))throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
      const r=await request('/api/pairing-video/frame',{scope:S,protocol_version:VIDEO_FIXTURE_VERSION,handle,second,expected_repository_epoch:binding.repository_epoch},s);check(s);currentVideo(capability);
      if(r.status!==200){playbacks.delete(handle);throw Error(r.data.error||'PAIRING_VIDEO_NOT_AVAILABLE');}const d=r.data;
      if(playbacks.get(handle)!==binding||d.scope!==S||d.code!=='SYNTHETIC_FRAME_ONLY'||d.account_id!==s.account||d.interface_version!==VIDEO_FIXTURE_VERSION||d.repository_epoch!==binding.repository_epoch||d.pair_id!==binding.pair_id||d.kind!=='SYNTHETIC_ANIMATED_PLACEHOLDER'||d.real_video_bytes!==false||!Number.isFinite(d.second)||!Number.isFinite(d.duration)||d.duration<=0||d.duration>3600||d.second<0||d.second>d.duration){playbacks.delete(handle);throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');}
      return clone(d);
    },
    subscribe(subscriber){if(typeof subscriber!=='function')throw Error('SUBSCRIBER_REQUIRED');subscribers.add(subscriber);subscriber(state());let active=true;return ()=>{if(active){active=false;subscribers.delete(subscriber);}};},
    refreshPending(){notify();return safePending();}
  };
  return api;
}
