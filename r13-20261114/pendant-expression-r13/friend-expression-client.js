// Explicit two-route local experiment. Unknown results stay with original route/ID.
'use strict';
const $=id=>document.getElementById(id),A='FIC-D-A',B='FIC-D-B',CLOUD='cloud_simulated',NEAR='nearby_ble_simulated',EXP='expression_local_experiment',NEXP='expression_nearby_experiment';
let snapshot=null,stale=true,busy=false,dirty=true,counter=0,generation=0,unknownTarget=null;
const editorBridge=globalThis.FriendEditorBridge;let editorOps=Promise.resolve(),editorPending=0,editorFault=false,observedRevision=editorBridge.snapshot().revision;
const choices={},mutationIds={preview:'preview-button',confirm:'confirm-button',cancel:'cancel-button',deliver:'deliver-button',play:'play-button'};
const text=(id,value)=>$(id).textContent=value,route=()=>$('route').value;
function messages(r){return r===NEAR?snapshot.nearby.messages:snapshot.backend.messages;}
function current(r=route()){
 const draft=snapshot?.expression.route_drafts[r]?.[A];let proposals=[];
 if(snapshot){if(r===NEAR)proposals=snapshot.nearby.proposals.filter(p=>p.actor===A&&p.draft_id===draft?.draft_id);else{const links=snapshot.backend.expression_proposals.filter(x=>x.draft_id===draft?.draft_id);proposals=snapshot.backend.proposals.filter(p=>links.some(x=>x.proposal_id===p.id)&&p.actor===A);}}
 const p=proposals.find(p=>p.id===choices[r])||proposals.at(-1)||null;
 const m=p?messages(r).find(m=>m.proposal_id===p.id&&m.sender===p.actor&&m.recipient===p.recipient)||null:null;
 const receipts=m?(r===NEAR?snapshot.nearby.receipts:snapshot.backend.receipts).filter(x=>x.message_id===m.id&&x.actor===B):[];
 const received=receipts.some(x=>x.kind===(r===NEAR?'NEARBY_RECIPIENT_SAVED_RAM':'RECIPIENT_PERSISTED_SIMULATED'));
 const presented=receipts.some(x=>x.kind===(r===NEAR?'NEARBY_PRESENTED_SIMULATED_NOT_HUMAN_READ':'PRESENTED_SIMULATED_NOT_HUMAN_READ'));
 const runs=snapshot?(r===NEAR?snapshot.nearby.runs:snapshot.backend.expression_render_runs):[];
 return {route:r,draft,p,m,received,presented,run:m?runs.filter(x=>x.message_id===m.id).at(-1):null};
}
function block(op){
 if(stale||!snapshot)return '当前状态不确定，先刷新或按原路由/原 ID 查询';
 if(unknownTarget)return '原结果尚未知，只允许原路由查询，不补发也不转云';
 if(editorPending||editorFault)return '画稿变更尚未完整核对，请刷新后重新导入';
 if(snapshot.safety.journal_fault!==false)return '本地安全状态故障，消息写入暂停';
 const r=route(),c=current(r),cache=snapshot.expression.permission_cache;
 if(r===CLOUD&&(snapshot.safety.cloud_writes_blocked!==false||snapshot.safety.pending_reconciliation!==false))return '云存储待协调';
 if(r===NEAR){
  if(cache.known_authority_revoked||[A,B].some(w=>!cache.devices[w].bound||!cache.devices[w].local_friends||!cache.devices[w].cached_message_allowed))return '已知许可不足或已撤权';
  if(['preview','confirm','deliver'].includes(op)&&!cache.reachable)return '附近不可达，不建立任务或排队';
 }else{
  if(['preview','confirm','cancel'].includes(op)&&snapshot.state.devices[A].online!==true)return '发送挂件离线，不建云任务';
  if(['deliver','play','tick'].includes(op)&&snapshot.state.devices[B].online!==true)return '接收挂件离线';
 }
 if(dirty)return '画稿或路由已改变，请导入当前手写候选后重新核对';
 if(!c.draft?.ready)return '需要当前资源、固定收件人和明确路由';
 if(['confirm','cancel'].includes(op)&&(!c.p||c.p.state!=='PREVIEW'||c.m))return '当前预览不可提交，请查询原结果或新建预览';
 if(['deliver','play','tick'].includes(op)&&!c.m)return '当前预览没有对应消息';
 if(op==='play'&&(!c.received||c.presented))return '先接收保存，已展示内容使用只读重播';
 return '';
}
function controls(){
 for(const [op,id] of Object.entries(mutationIds))$(id).disabled=!!block(op);
 const c=snapshot?current():{};$('query-button').disabled=!unknownTarget&&!c.p;$('replay-button').disabled=!c.presented;
 $('import-button').disabled=stale||!snapshot||!!unknownTarget||editorPending>0;
}
async function call(path,body){
 if(body){stale=true;controls();}
 const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
 const data=await r.json();if(!r.ok)throw Error('HTTP '+r.status+' '+(data.error||'REQUEST_FAILED'));return data;
}
function validateState(s){
 if(s?.scope!=='SYNTHETIC_ONLY'||s.interface_version!=='pendant-local-http/0.1'||!s.expression?.route_drafts||s.nearby?.storage!=='PROCESS_RAM_ONLY_RESTART_CLEARS')throw Error('路由状态不完整');
 for(const f of ['cloud_writes_blocked','pending_reconciliation','journal_fault'])if(typeof s.safety?.[f]!=='boolean')throw Error('安全状态不完整');
 for(const who of [A,B])if(typeof s.state?.devices?.[who]?.online!=='boolean'||!s.expression.permission_cache?.devices?.[who])throw Error('许可来源不完整');
 if(typeof s.expression.resource_import?.editor_epoch!=='string'||!Number.isSafeInteger(s.expression.resource_import?.edit_sequence))throw Error('编辑上下文不完整');
 for(const f of ['messages','proposals','receipts','runs'])if(!Array.isArray(s.nearby[f]))throw Error('附近RAM状态不完整');
 for(const f of ['proposals','messages','receipts','expression_proposals','expression_render_runs'])if(!Array.isArray(s.backend?.[f]))throw Error('云状态不完整');
}
async function refresh(){
 try{const s=await call('/api/state');validateState(s);snapshot=s;stale=false;render();}
 catch(error){stale=true;generation++;controls();text('safety','读取失败，旧画面可能过期；所有消息副作用操作暂停。');error.readFailure=true;throw error;}
}
function render(){
 if(!snapshot)return;const r=route(),c=current(),{draft,p,m,received,presented,run}=c;
 text('editor-context','当前画稿修订 '+editorBridge.snapshot().revision+'；'+(dirty?'尚未导入当前画稿':'当前候选已导入，仍须设备预览和明确确认')+'。');
 text('safety',stale?'状态不确定，消息操作暂停':r===CLOUD&&snapshot.safety.cloud_writes_blocked?'云存储待对账；Nearby仍受独立许可/键保护':'当前状态已读取；不申请手机通知权限。');
 const cache=snapshot.expression.permission_cache;
 text('cache-risk',r===NEAR?cache.risk_notice+' 甲来源 '+cache.devices[A].source+'，revision '+cache.devices[A].revision+'，最后同步模拟时刻 '+cache.devices[A].last_synced_ms+' ms。附近'+(cache.reachable?'可达':'不可达')+'；RAM消息/回执重启清空。':'云路径独立使用本机SQLite；不会接管未知Nearby结果。');
 text('unknown-context',unknownTarget?'结果待查询：原路由 '+unknownTarget.route+' / 原预览 '+unknownTarget.proposal_id+'；不补发、不转云。':'没有待查询的不确定发送结果。');
 text('draft-info',draft?draft.title+' / '+r+' / 资源版本 '+draft.binding.resource_version+(dirty?' / 选择未保存':' / 本地草稿无自动确认'):'先选择路由和样例并保存本地草稿');
 text('review',p?JSON.stringify({proposal_id:p.id,recipient:p.recipient,route:r,resource:draft?.binding.resource_id,content_sha256:draft?.binding.content_sha256,digest:p.digest,state:p.state},null,2):'当前路由/草稿尚无预览');
 const binding=r+' / P '+(p?.id||'无')+' / M '+(m?.id||'无');
 text('saved',r===NEAR?'本机云服务器保存 ['+binding+']：不适用，Nearby不写云消息':'本机服务器已保存 ['+binding+']：'+(m?'是':'否'));
 text('linked',r===NEAR?'交给附近链路 ['+binding+']：'+(m?.link_accepted?'是（不等于收到）':'否'):'附近链路：不适用');
 for(const [id,flag,label] of [['received',received,r===NEAR?'接收设备已保存（RAM）':'接收设备已保存'],['presented',presented,'接收设备已展示（非人已读）']]){text(id,label+' ['+binding+']：'+(flag?'是':'否'));$(id).setAttribute('aria-label',$(id).textContent);}
 const head=snapshot.expression.display_heads[B];text('receiver-info',head?'当前接收显示头 '+head.route+' / '+head.message_id+' / generation '+head.generation:'接收显示头为空，不恢复旧回调');
 text('render-error',run?.error?'保存但展示失败：'+run.error+'，不重发。':'');
 $('sender-screen').src='/expression/draft.svg?actor='+A+'&route='+r;$('receiver-screen').src='/expression/device/'+B+'.svg?seq='+(snapshot.last_event?.seq||0);
 const history=$('history'),previous=history.value;history.replaceChildren();
 for(const which of [CLOUD,NEAR])for(const msg of messages(which)){const o=document.createElement('option');o.value=which+'|'+msg.id;o.textContent=which+' / '+msg.id+' / '+msg.proposal_id;history.append(o);}history.value=previous||history.children[0]?.value||'';
 text('history-info','云历史持久；Nearby仅RAM，历史选择只查询原路由，不替代当前确认。');controls();text('snapshot',JSON.stringify(snapshot,null,2));
}
async function send(kind,fields={},actor=A,r=route(),core=false){
 let domain=core?'unified_simulation':r===NEAR?NEXP:['message_query','message_cancel','deliver'].includes(kind)?'local_sqlite':EXP;
 const event={scope:'SYNTHETIC_ONLY',protocol_version:'pendant-sim/0.1',kind,actor,...fields};if(!core&&r===NEAR&&kind!=='expression_draft')event.route=NEAR;
 if(kind==='expression_draft'){domain=EXP;event.route=r;}
 const sensitive=!core&&['expression_confirm','deliver','expression_render_start','expression_render_tick'].includes(kind);
 if(sensitive||kind==='message_query'){const msg=fields.message_id?messages(r).find(m=>m.id===fields.message_id):null;unknownTarget={route:r,proposal_id:fields.proposal_id||msg?.proposal_id};text('unknown-context','结果待查询：原路由 '+unknownTarget.route+' / 原预览 '+unknownTarget.proposal_id+'；不补发、不转云。');}
 const row=await call('/api/event',{domain,event});if(kind==='expression_preview'&&row.payload.proposal_id)choices[r]=row.payload.proposal_id;
 text('result',r+' / '+row.code);await refresh();
 if(sensitive&&!row.code.includes('UNKNOWN'))unknownTarget=null;
 if(kind==='message_query'&&!row.code.includes('UNKNOWN')&&['NEARBY_QUERY_ORIGINAL_ONLY','COMMITTED_SIMULATED','RECIPIENT_PERSISTED_SIMULATED','PRESENTED_SIMULATED_NOT_HUMAN_READ','NOT_SUBMITTED'].includes(row.code))unknownTarget=null;
 render();return row;
}
const pause=ms=>new Promise(r=>setTimeout(r,ms));

// Serialize restrictive editor metadata and explicit local imports only. Never queue a message send.
function queueEditor(fn){
 editorPending++;controls();
 const work=editorOps.then(fn);editorOps=work.catch(()=>{});
 return work.finally(()=>{editorPending--;controls();});
}
async function resourceEvent(kind,fields={}){
 if(stale||!snapshot)throw Error('状态不完整，先刷新再明确导入');
 const ctx=snapshot.expression.resource_import;
 const row=await call('/api/event',{domain:'expression_resource_experiment',event:{scope:'SYNTHETIC_ONLY',protocol_version:'pendant-sim/0.1',kind,actor:A,editor_epoch:ctx.editor_epoch,edit_sequence:ctx.edit_sequence,...fields}});
 await refresh();if(row.code==='EDITOR_CONTEXT_CHANGED_REIMPORT_REQUIRED')throw Error('编辑上下文已改变，需重新导入');return row;
}
function markEditorChange(){
 dirty=true;generation++;if(snapshot)render();else controls();
 if(!snapshot||editorFault)return;
 queueEditor(async()=>{if(editorFault||stale)throw Error('前次画稿核对未完成');await resourceEvent('expression_edit_barrier');}).catch(error=>{editorFault=true;controls();text('result','画稿变更未完整核对：'+error.message+'；消息操作暂停，先刷新再明确导入。');});
}
editorBridge.subscribe(s=>{if(s.revision!==observedRevision){observedRevision=s.revision;markEditorChange();}});
async function importCurrent(r){
 if(unknownTarget)throw Error('先查询原路由/原ID的不确定结果');
 const token=generation,local=editorBridge.snapshot();
 if(local.active||!local.ops.length)throw Error('先画一笔并抬笔，再导入当前候选');
 const sealed=editorBridge.seal();sealed.catch(()=>{});
 await queueEditor(async()=>{
  if(editorFault||stale){await refresh();editorFault=false;}
  const resource=await sealed;
  if(generation!==token||route()!==r||editorBridge.snapshot().revision!==local.revision)throw Error('生成期间画稿或路由改变，旧候选已丢弃');
  await resourceEvent('expression_edit_barrier');
  if(generation!==token||route()!==r)throw Error('核对期间画稿或路由改变，请重新导入');
  const row=await resourceEvent('expression_import_draft',{resource,recipient:B,route:r,editor_revision:local.revision});
  if(row.code!=='LOCAL_IMPORTED_DRAFT_ONLY_NOT_QUEUED')throw Error(row.code);
  if(generation!==token||route()!==r||editorBridge.snapshot().revision!==local.revision)throw Error('导入期间画稿已改变，旧候选不可确认');
  const d=current(r).draft;
  if(d?.draft_id!==row.payload.draft_id||d.binding.content_sha256!==resource.content_sha256||d.binding.editor_revision!==local.revision)throw Error('导入后的完整状态未匹配当前画稿');
  dirty=false;choices[r]='';text('result','当前手写候选已导入为本地草稿，未发送；请在设备核对后明确确认。');render();
 });
}

document.addEventListener('change',e=>{if(e.target.id==='route'){markEditorChange();text('result','路由已改变，需明确重新导入与预览；原不确定ID仍保留，不自动发送。');}});
document.addEventListener('click',async e=>{
 const op=e.target.closest('[data-op]')?.dataset.op;if(!op)return;if(op==='stop'){generation++;text('result','界面推进已暂停，不发业务事件。');return;}if(busy)return;busy=true;
 try{
  if(op in mutationIds){const reason=block(op);if(reason){controls();text('result',reason+'；没有发出请求。');return;}}
  if(unknownTarget&&['draft','history-query'].includes(op)){text('result','原结果尚未知，请使用按原 ID 查询；原路由/原ID保持。');return;}
  const r=route(),c=current();
  if(op==='refresh'){await refresh();return;}
  if(op==='setup'){
   for(const who of [A,B]){await send('app_auth',{principal:'FIC-U-'+who.at(-1)},who,CLOUD,true);const p=await send('pair_begin',{},who,CLOUD,true);await send('pair_confirm',{input:'physical_button',challenge:p.payload.challenge},who,CLOUD,true);await send('network',{online:true},who,CLOUD,true);await send('sync',{},who,CLOUD,true);}await send('nearby',{peer:B,reachable:true},A,CLOUD,true);
  }else if(['offline','online','receiver-offline'].includes(op)){await send('network',{online:op==='online'},op==='receiver-offline'?B:A,CLOUD,true);
  }else if(['peer-on','peer-off'].includes(op)){await send('nearby',{peer:B,reachable:op==='peer-on'},A,CLOUD,true);
  }else if(op==='draft'){await importCurrent(r);
  }else if(op==='preview'){await send('expression_preview',{draft_id:c.draft.draft_id,idempotency_key:'FIC-R9-UI-'+Date.now()+'-'+(++counter)},A,r);
  }else if(op==='confirm'){await send('expression_confirm',{proposal_id:c.p.id,revision:c.p.revision,digest:c.p.digest,challenge:c.p.challenge,draft_id:c.draft.draft_id,binding_hash:c.draft.binding_hash,expression_binding:c.draft.binding,input:'physical_button'},A,r);
  }else if(op==='cancel'){await send('message_cancel',{proposal_id:c.p.id},A,r);
  }else if(op==='query'){const target=unknownTarget||{route:r,proposal_id:c.p.id};await send('message_query',{proposal_id:target.proposal_id},A,target.route);
  }else if(op==='deliver'){await send('deliver',{message_id:c.m.id},B,r);
  }else if(op==='play'){
   const token=++generation,mid=c.m.id,row=await send('expression_render_start',{message_id:mid},B,r);if(!['RENDER_STARTED_SIMULATED','RENDER_ALREADY_ACTIVE'].includes(row.code))return;const rid=row.payload.run_id;
   for(let i=0;i<25&&generation===token;i++){await pause(120);const h=snapshot.expression.display_heads[B];if(generation!==token||block('tick')||!h||h.route!==r||h.run_id!==rid||h.message_id!==mid)break;const next=await send('expression_render_tick',{run_id:rid,message_id:mid,delta_ms:120},B,r);if(next.payload.render_state==='COMPLETE'||!['RENDER_PROGRESS_SIMULATED'].includes(next.code))break;}
  }else if(op==='replay'){
   const token=++generation,mid=c.m.id,data=await call('/api/expression/replay?actor='+B+'&message_id='+encodeURIComponent(mid)+'&route='+r);if(data.code!=='LOCAL_REPLAY_READ_ONLY'){text('result',data.code);return;}
   for(let i=0;i<data.frames.length&&generation===token;i++){$('receiver-screen').src='/expression/replay.svg?actor='+B+'&message_id='+encodeURIComponent(mid)+'&route='+r+'&frame='+i;await pause(120);}text('result','原路由只读重播，无消息/回执/提醒新增。');
  }else if(op==='history-query'){const [which,mid]=$('history').value.split('|');const m=messages(which).find(m=>m.id===mid);if(!m)throw Error('请选择原历史消息');await send('message_query',{proposal_id:m.proposal_id},A,which);text('history-info','只查询 '+which+' / '+m.proposal_id);}
 }catch(error){generation++;if(!error.readFailure)try{await refresh();}catch(readError){}text('result','结果未完整确认：'+error.message+'；保留原路由/原ID，仅刷新或查询，不重发。');}
 finally{busy=false;}
});
controls();refresh().catch(error=>text('result','请启动独立r10本机服务：'+error.message));
