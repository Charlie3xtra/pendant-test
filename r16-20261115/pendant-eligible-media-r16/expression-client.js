// Internal r8 UI. R7 semantics: uncertainty closes writes; only a validated GET clears it.
'use strict';
const $=id=>document.getElementById(id),A='FIC-D-A',B='FIC-D-B',EXP='expression_local_experiment';
let snapshot=null,stale=true,busy=false,dirty=false,currentPid='',counter=0,generation=0;
const text=(id,value)=>$(id).textContent=value;
const mutationIds={preview:'preview-button',confirm:'confirm-button',cancel:'cancel-button',deliver:'deliver-button',play:'play-button'};
function current(){
 const draft=snapshot?.expression.drafts[A];
 const links=snapshot?.backend.expression_proposals.filter(x=>x.draft_id===draft?.draft_id)||[];
 const proposals=(snapshot?.backend.proposals||[]).filter(p=>links.some(x=>x.proposal_id===p.id)&&p.actor===A);
 const p=proposals.find(p=>p.id===currentPid)||proposals.at(-1)||null;
 const m=p?snapshot.backend.messages.find(m=>m.proposal_id===p.id&&m.sender===p.actor&&m.recipient===p.recipient)||null:null;
 const receipts=m?snapshot.backend.receipts.filter(r=>r.message_id===m.id&&r.actor===B):[];
 const received=receipts.some(r=>r.kind==='RECIPIENT_PERSISTED_SIMULATED'),presented=receipts.some(r=>r.kind==='PRESENTED_SIMULATED_NOT_HUMAN_READ');
 const run=m?snapshot.backend.expression_render_runs.filter(r=>r.message_id===m.id).at(-1):null;
 return {draft,p,m,received,presented,run};
}
function block(op){
 if(stale||!snapshot)return '当前状态不确定，请先显式刷新或按原 ID 查询';
 const safe=snapshot.safety;if(safe.cloud_writes_blocked!==false||safe.pending_reconciliation!==false||safe.journal_fault!==false)return '存储待对账，云写入暂停';
 const {draft,p,m,received,presented}=current();
 if(dirty)return '选择已经变更，请先保存本地草稿';
 if(!draft?.ready)return '需要当前资源、固定收件人和已接入的明确云路由';
 if(['preview','confirm','cancel'].includes(op)&&snapshot.state.devices[A].online!==true)return '发送挂件离线，不创建云任务';
 if(['deliver','play','tick'].includes(op)&&snapshot.state.devices[B].online!==true)return '接收挂件离线，保持已保存状态';
 if(['confirm','cancel'].includes(op)&&(!p||p.state!=='PREVIEW'||m))return '当前提案不可确认，请新建预览或查询原结果';
 if(['deliver','play','tick'].includes(op)&&!m)return '当前提案尚未提交';
 if(op==='play'&&(!received||presented))return '先保存到接收设备；已展示内容请用只读重播';
 return '';
}
function controls(){
 for(const [op,id] of Object.entries(mutationIds))$(id).disabled=!!block(op);
 const c=snapshot?current():{};$('query-button').disabled=!c.p;$('replay-button').disabled=!c.presented;
}
async function call(path,body){
 if(body){stale=true;controls();}
 const response=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
 const data=await response.json();if(!response.ok)throw Error('HTTP '+response.status+' '+(data.error||'REQUEST_FAILED'));return data;
}
function validateState(s){
 if(s?.scope!=='SYNTHETIC_ONLY'||s.interface_version!=='pendant-local-http/0.1'||!s.expression?.experiment_only)throw Error('状态范围/实验版本不完整');
 for(const field of ['cloud_writes_blocked','pending_reconciliation','journal_fault'])if(typeof s.safety?.[field]!=='boolean')throw Error('安全状态不完整');
 for(const who of [A,B])if(typeof s.state?.devices?.[who]?.online!=='boolean')throw Error('挂件在线状态不完整');
 for(const table of ['proposals','messages','receipts','expression_proposals','expression_render_runs','expression_receiver_heads'])if(!Array.isArray(s.backend?.[table]))throw Error('表达状态不完整');
}
async function refresh(){
 try{const s=await call('/api/state');validateState(s);snapshot=s;stale=false;render();}
 catch(error){stale=true;generation++;controls();text('safety','状态读取失败，旧画面可能过期；所有云写入暂停，不自动重发。');error.readFailure=true;throw error;}
}
function render(){
 if(!snapshot)return;const c=current(),{draft,p,m,received,presented,run}=c;
 const sample=$('sample'),selected=sample.value;sample.replaceChildren();
 for(const [id,item] of Object.entries(snapshot.expression.catalog)){const option=document.createElement('option');option.value=id;option.textContent=item.title+' · '+item.payload.kind;sample.append(option);}
 sample.value=selected||draft?.binding.sample_id||Object.keys(snapshot.expression.catalog)[0];
 text('safety',stale?'状态不确定，云写暂停':snapshot.safety.cloud_writes_blocked?'限制已生效，存储待对账':'本机状态已读取；手机通知关闭，无系统推送权限请求。');
 text('draft-info',draft?draft.title+' · 资源 '+draft.binding.resource_version+' · '+draft.binding.route+(dirty?' · 选择未保存':' · 本地草稿，无自动发送确认'):'先选择并保存一个本地虚构草稿');
 text('review',p?JSON.stringify({proposal_id:p.id,recipient:p.recipient,route:draft?.binding.route,resource:draft?.binding.resource_id,resource_version:draft?.binding.resource_version,content_sha256:draft?.binding.content_sha256,digest:p.digest,challenge:p.challenge,state:p.state},null,2):'待实体确认：尚未创建当前草稿的预览');
 const binding='预览 '+(p?.id||'无')+' / 消息 '+(m?.id||'无');
 for(const [id,value,label] of [['saved',!!m,'本机服务器已保存'],['received',received,'接收设备已保存'],['presented',presented,'接收设备已展示（非人已读）']]){text(id,label+' ['+binding+']：'+(value?'是':'否'));$(id).setAttribute('aria-label',$(id).textContent);}
 const head=snapshot.backend.expression_receiver_heads.find(h=>h.actor===B),active=head?snapshot.backend.expression_render_runs.find(r=>r.run_id===head.run_id):null;
 text('receiver-info',active?'接收端 '+active.message_id+' / '+active.state:'接收端尚未开始渲染');
 text('render-error',run?.error?'接收已保存，但展示失败：'+run.error+'；不重发。':'');
 $('sender-screen').src='/expression/draft.svg?actor='+A;
 $('receiver-screen').src='/expression/device/'+B+'.svg?seq='+(snapshot.last_event?.seq||0);
 const history=$('history'),old=history.value;history.replaceChildren();
 for(const message of snapshot.backend.messages.filter(m=>snapshot.backend.expression_proposals.some(p=>p.proposal_id===m.proposal_id))){const o=document.createElement('option');o.value=message.id;o.textContent=message.id+' / '+message.proposal_id;history.append(o);}
 history.value=old||history.children[0]?.value||'';text('history-info','历史只读，不替代当前预览或接收目标。');
 controls();text('snapshot',JSON.stringify(snapshot,null,2));
}
async function send(kind,fields={},actor=A,domain=EXP){
 const row=await call('/api/event',{domain,event:{scope:'SYNTHETIC_ONLY',protocol_version:'pendant-sim/0.1',kind,actor,...fields}});
 if(kind==='expression_preview'&&row.payload.proposal_id)currentPid=row.payload.proposal_id;
 text('result',row.code);await refresh();return row;
}
const pause=ms=>new Promise(r=>setTimeout(r,ms));
document.addEventListener('change',e=>{if(['sample','route'].includes(e.target.id)){dirty=true;generation++;controls();text('result','选择已变更，旧确认暂停；请保存本地草稿。');}});
document.addEventListener('click',async e=>{
 const op=e.target.closest('[data-op]')?.dataset.op;if(!op)return;
 if(op==='stop'){generation++;text('result','界面播放已暂停，不发业务事件。');return;}
 if(busy)return;busy=true;
 try{
  if(op in mutationIds){const reason=block(op);if(reason){controls();text('result',reason+'；未发送请求。');return;}}
  let c=current();
  if(op==='refresh'){await refresh();return;}
  if(op==='setup'){
   for(const who of [A,B]){await send('app_auth',{principal:'FIC-U-'+who.at(-1)},who,'unified_simulation');const p=await send('pair_begin',{},who,'unified_simulation');await send('pair_confirm',{input:'physical_button',challenge:p.payload.challenge},who,'unified_simulation');await send('network',{online:true},who,'unified_simulation');await send('sync',{},who,'unified_simulation');}
  }else if(['offline','online'].includes(op)){await send('network',{online:op==='online'},A,'unified_simulation');
  }else if(op==='draft'){
   generation++;await send('expression_draft',{sample_id:$('sample').value,recipient:B,route:$('route').value});dirty=false;currentPid='';render();
  }else if(op==='preview'){await send('expression_preview',{draft_id:c.draft.draft_id,idempotency_key:'FIC-EXPR-UI-'+Date.now()+'-'+(++counter)});
  }else if(op==='confirm'){
   await send('expression_confirm',{proposal_id:c.p.id,revision:c.p.revision,digest:c.p.digest,challenge:c.p.challenge,draft_id:c.draft.draft_id,binding_hash:c.draft.binding_hash,expression_binding:c.draft.binding,input:'physical_button'});
  }else if(op==='cancel'||op==='query'){await send(op==='cancel'?'message_cancel':'message_query',{proposal_id:c.p.id},A,'local_sqlite');
  }else if(op==='deliver'){await send('deliver',{message_id:c.m.id},B,'local_sqlite');
  }else if(op==='play'){
   const token=++generation,mid=c.m.id,row=await send('expression_render_start',{message_id:mid},B);
   if(!['RENDER_STARTED_SIMULATED','RENDER_ALREADY_ACTIVE'].includes(row.code))return;
   const run=row.payload.run_id;
   for(let i=0;i<8&&generation===token;i++){await pause(120);if(generation!==token||block('tick'))break;const progress=await send('expression_render_tick',{run_id:run,message_id:mid,delta_ms:120},B);if(progress.payload.render_state==='COMPLETE'||!['RENDER_PROGRESS_SIMULATED'].includes(progress.code))break;}
  }else if(op==='replay'){
   const token=++generation,mid=c.m.id,data=await call('/api/expression/replay?actor='+B+'&message_id='+encodeURIComponent(mid));
   if(data.code!=='LOCAL_REPLAY_READ_ONLY'){text('result',data.code);return;}
   for(let i=0;i<data.frames.length&&generation===token;i++){$('receiver-screen').src='/expression/replay.svg?actor='+B+'&message_id='+encodeURIComponent(mid)+'&frame='+i;await pause(120);}
   text('result','只读重播完成：没有新消息、回执或提醒。');
  }else if(op==='history-query'){
   const m=snapshot.backend.messages.find(m=>m.id===$('history').value);if(!m)throw Error('请选择原历史消息');await send('message_query',{proposal_id:m.proposal_id},A,'local_sqlite');text('history-info','查询原消息 '+m.id+' / '+m.proposal_id);
  }
 }catch(error){generation++;if(!error.readFailure)try{await refresh();}catch(readError){}text('result','结果未完整确认：'+error.message+'；不自动重发，请刷新或查询原 ID。');}
 finally{busy=false;}
});
controls();refresh().catch(error=>text('result','请启动独立本机 r8 服务：'+error.message));
