// A08 controller(adapter).send is reused; the subset A08.create() is never invoked.
'use strict';
const $=id=>document.getElementById(id),A='FIC-D-A',B='FIC-D-B';
let snapshot=null,domain='unified_simulation',busy=false,previewSequence=0;
const pairs={},proposalChoices={},historyChoices={};
function contextKey(){return $('actor').value+'|'+$('route').value;}
function model(){return ReceiptSelection.context(snapshot,$('actor').value,$('route').value,proposalChoices[contextKey()],historyChoices[contextKey()]);}
async function call(path,body){
 const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
 const data=await r.json();
 if(!r.ok){const err=Error('HTTP '+r.status+' '+(data.error||'REQUEST_FAILED'));err.httpStatus=r.status;throw err;}
 return data;
}
const client=A08Interactive.controller({dispatch:e=>call('/api/event',{domain,event:e})});
function selectedProposal(){return model().proposal;}
function selectedMessage(){return model().message;}
function text(id,s){$(id).textContent=s;}
function options(id,items,idOf,labelOf,selected){
 const root=$(id);root.replaceChildren();
 if(!items.length){const o=document.createElement('option');o.value='';o.textContent='无';root.append(o);}
 for(const item of items){const o=document.createElement('option');o.value=idOf(item);o.textContent=labelOf(item);root.append(o);}
 root.value=selected||'';root.disabled=!items.length;
}
function render(){
 if(!snapshot)return;
 for(const [who,id,img] of [[A,'deviceA','assetA'],[B,'deviceB','assetB']]){
  const d=snapshot.state.devices[who];
  text(id,(d.bound?'已模拟绑定':'未绑定')+' · '+(d.online?'模拟在线':'离线')+'\n'+d.screen+'\n'+d.record.mode+'\n唱片：'+(d.record.playing_track_simulated||'未播放')+'\n相遇：'+(d.animation?'两颗星':'无'));
  $(id).style.whiteSpace='pre-line';$(img).src='/assets/'+who+'.svg?seq='+(snapshot.last_event?.seq||0);
 }
 const actor=$('actor').value,previous=$('track').value;
 options('track',snapshot.catalogs[actor],t=>t.tag,t=>t.tag+' · '+t.title+(t.descriptor_available?'':'（资源缺失）'),snapshot.catalogs[actor].some(t=>t.tag===previous)?previous:snapshot.catalogs[actor][0]?.tag);
 $('pair-confirm').disabled=!pairs[actor];
 const view=model(),p=view.proposal,m=view.message,key=contextKey();
 proposalChoices[key]=p?.proposal_id||'';
 historyChoices[key]=view.historical?.message_id||'';
 options('proposal-choice',view.proposals,x=>x.proposal_id,x=>x.proposal_id+' · '+x.state,p?.proposal_id);
 options('history-choice',view.history,x=>x.message_id,x=>x.message_id+' / '+x.proposal_id,view.historical?.message_id);
 text('preview',p?JSON.stringify({proposal_id:p.proposal_id,actor:p.actor,recipient:p.recipient,content:p.content,revision:p.revision,digest:p.digest,challenge:p.challenge,state:p.state},null,2):'尚无预览');
 const binding='预览 '+(p?.proposal_id||'无')+' / 消息 '+(m?.message_id||'无，尚未提交');
 text('current-context','当前对象 '+actor+' / '+view.route+' / '+binding);
 for(const [id,value,label] of [['saved',view.flags.saved,'① 本机 SQLite 保存'],['received',view.flags.received,'② 模拟接收设备保存'],['presented',view.flags.presented,'③ 模拟设备展示，不代表真人已读']]){
  const labelText=label+' ['+binding+']：'+(value?'是':'否');text(id,labelText);$(id).classList.toggle('yes',!!value);$(id).setAttribute('aria-label',labelText);
 }
 text('history-context',view.historical?'历史消息 '+view.historical.message_id+' / 原预览 '+view.historical.proposal_id+' / '+view.historical.sender+' → '+view.historical.recipient+' / '+view.route:'此对象/路径没有历史消息');
 text('history-detail',view.historical?JSON.stringify({message_id:view.historical.message_id,proposal_id:view.historical.proposal_id,...view.historicalFlags,human_read:false,mode:'HISTORY_VIEW_ONLY_NOT_CURRENT_CONFIRM_TARGET'},null,2):'历史仅供查看，不会替代当前预览或消息操作目标。');
 for(const id of ['message-confirm','message-cancel','message-query'])$(id).disabled=!p;
 for(const id of ['message-deliver','message-present'])$(id).disabled=!m;
 const safety=snapshot.safety;
 text('storage',(safety?.cloud_writes_blocked?'限制已生效，存储待对账；云写入暂停。':'')+'SQLite 历史累计 '+snapshot.backend.messages.length+' 条；核心内存历史 '+Object.keys(snapshot.state.messages).length+' 条。当前回执只跟随所选预览，不取最后一条历史消息。');
 if(safety?.cloud_writes_blocked&&$('route').value==='cloud_simulated')$('message-confirm').disabled=true;
 text('snapshot',JSON.stringify(snapshot,null,2));
}
async function refresh(){snapshot=await call('/api/state');render();}
document.addEventListener('change',e=>{
 if(e.target.id==='proposal-choice')proposalChoices[contextKey()]=e.target.value;
 if(e.target.id==='history-choice')historyChoices[contextKey()]=e.target.value;
 if(['actor','route','proposal-choice','history-choice'].includes(e.target.id))render();
});
document.addEventListener('click',async e=>{
 const op=e.target.closest('[data-op]')?.dataset.op;if(!op||busy)return;busy=true;
 try{
  const actor=$('actor').value;let kind,values={},who=actor;domain='unified_simulation';
  const p=selectedProposal(),m=selectedMessage();
  if(op==='refresh'){await refresh();return;}
  if(op==='reset'){snapshot=await call('/api/reset',{});for(const k of Object.keys(pairs))delete pairs[k];render();text('result','RAM 已重置，SQLite 保留；回执按当前预览关联');return;}
  switch(op){
   case 'boot':case 'clock':case 'sync':kind=op;break;
   case 'auth':kind='app_auth';values={principal:'FIC-U-'+actor.slice(-1)};break;
   case 'pair-begin':kind='pair_begin';break;
   case 'pair-confirm':kind='pair_confirm';values={input:'physical_button',challenge:pairs[actor]};break;
   case 'online':case 'offline':kind='network';values={online:op==='online'};break;
   case 'nearby':case 'away':kind='nearby';values={peer:actor===A?B:A,reachable:op==='nearby'};break;
   case 'encounter':kind='encounter';values={peer:actor===A?B:A,round_id:'FIC-INTERACTIVE-ROUND'};break;
   case 'tick':kind='tick';values={ms:120};break;
   case 'place':
    if(actor===A){kind='provisioned_nfc_place';values={uid_fixture:snapshot.catalogs[A].find(t=>t.tag===$('track').value).source_uid};break;}
   case 'remove':case 'bt-enable':case 'bt-connect':case 'bt-disconnect':case 'record-confirm':{
    kind='record';const r=snapshot.state.devices[actor].record;
    values={command:op==='place'?{kind:'place',tag:$('track').value}:op==='remove'?{kind:'remove'}:op==='bt-enable'?{kind:'bt_enable',explicit:true}:op==='bt-connect'?{kind:'bt_connect',connection_id:'FIC-BT-'+(snapshot.last_event?.seq||0),wait_token:r.wait_token}:op==='bt-disconnect'?{kind:'bt_disconnect',connection_id:r.connection_id}:{kind:'confirm_record',explicit:true}};break;
   }
   case 'preview':kind='message_preview';values={route:$('route').value,candidate:'FIC-CANDIDATE-HELLO',idempotency_key:'FIC-UI-PREVIEW-'+Date.now()+'-'+(++previewSequence)};domain=values.route==='cloud_simulated'?'local_sqlite':'unified_simulation';break;
   case 'confirm':
    if(!p)throw Error('请先选择当前对象的预览');
    kind='message_confirm';values={proposal_id:p.proposal_id,revision:p.revision,digest:p.digest,challenge:p.challenge,input:'physical_button'};domain=$('route').value==='cloud_simulated'?'local_sqlite':'unified_simulation';break;
   case 'cancel':case 'query':
    if(!p)throw Error('请先选择当前对象的预览');
    kind=op==='cancel'?'message_cancel':'message_query';values={proposal_id:p.proposal_id};domain=$('route').value==='cloud_simulated'?'local_sqlite':'unified_simulation';break;
   case 'deliver':case 'present':
    if(!m)throw Error('当前预览没有对应消息，不能注入历史消息回执');
    kind=op;who=m.recipient;values={message_id:m.message_id};domain=$('route').value==='cloud_simulated'?'local_sqlite':'unified_simulation';break;
   default:throw Error('未知操作');
  }
  const row=await client.send(kind,values,who);
  if(row.code==='PAIR_PENDING_SIMULATED')pairs[actor]=row.payload.challenge;
  if(row.code==='BOUND_SIMULATED_OFFLINE_CAPABLE')delete pairs[actor];
  if(kind==='message_preview'&&['PREVIEW_SHOWN_SIMULATED','PREVIEW_REPLAY_SIMULATED'].includes(row.code))proposalChoices[contextKey()]=row.payload.proposal_id;
  text('result',row.domain+' / '+row.code+' / seq '+row.seq);await refresh();
 }catch(err){
  try{await refresh();}catch(readError){text('storage','状态读取失败，当前显示可能已过期；请重新读取后操作。');}
  text('result','请求未完整完成（不自动重发）：'+err.message+'；限制意图可能已经生效，请以读取状态和原 ID 查询为准。');
 }
 finally{busy=false;}
});
refresh().catch(e=>text('result','本机服务不可达：'+e.message));
