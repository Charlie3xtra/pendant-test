// Minimal DOM/controller bodies; every app request uses actual owned loopback HTTP.
import vm from 'node:vm';import assert from 'node:assert/strict';
const [base,phase='after',mode='offline']=process.argv.slice(2);
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const elements={},handlers={},calls=[],checks=[];
class E{constructor(){this.value='';this.textContent='';this.style={};this.children=[];this.disabled=false;this.classList={toggle(){}};}replaceChildren(){this.children=[];this.value='';}append(e){this.children.push(e);}setAttribute(){}}
const document={getElementById:id=>elements[id]??=new E(),createElement:()=>new E(),addEventListener:(kind,handler)=>handlers[kind]=handler};
document.getElementById('actor').value='FIC-D-A';document.getElementById('route').value='cloud_simulated';
const context={document,Date,console,fetch:async(path,options)=>{const url=new URL(path,base);assert.equal(url.origin,base);const response=await fetch(url,options);calls.push({path,method:options?.method||'GET',body:options?.body?JSON.parse(options.body):null,status:response.status});return response;}};context.globalThis=context;vm.createContext(context);
for(const path of ['/a08-controller.js','/receipt-selection.js','/interactive-client.js'])vm.runInContext(await(await fetch(base+path)).text(),context);
for(let i=0;i<200&&!elements.snapshot?.textContent;i++)await new Promise(r=>setTimeout(r,10));
const check=(name,value)=>{assert.ok(value,name);checks.push(name);};
const state=()=>JSON.parse(elements.snapshot.textContent);
const click=async op=>handlers.click({target:{closest:()=>({dataset:{op}})}});
const select=(id,value)=>{elements[id].value=value;handlers.change({target:elements[id]});};
const writes=()=>calls.filter(c=>c.body?.domain==='local_sqlite'&&['message_preview','message_confirm','message_cancel','deliver','present'].includes(c.body.event.kind));
check('fresh online preview starts confirmable',!elements['message-confirm'].disabled);
await click(mode==='offline'?'offline':'confirm');
const faultPosts=calls.filter(c=>c.method==='POST');
check('one explicit write, then actual HTTP state-read failure',faultPosts.length===1&&calls.at(-1).path==='/api/state'&&calls.at(-1).status===503);
check('write status matches injected boundary',faultPosts[0].status===(mode==='committed-200'?200:503));
if(phase==='before'){
 check('r6 leaves confirmation enabled after write/read failure',elements['message-confirm'].disabled===false);
 const count=writes().length;await click('confirm');
 check('r6 handler still emits old confirmation HTTP request',writes().length===count+1);
 console.log(JSON.stringify({phase,result:'COUNTEREXAMPLE_REPRODUCED',checks:checks.length,details:checks,calls,transport:'ACTUAL_OWNED_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',backend_acceptance:'NOT_INFERRED_FROM_UI_REQUEST',browser_visual:'NOT_EXECUTED'}));
}else{
 const count=writes().length;
 for(const id of ['message-preview','message-confirm','message-cancel','message-deliver','message-present'])check('uncertain state disables '+id,elements[id].disabled);
 check('original-ID query remains available',!elements['message-query'].disabled);
 for(const op of ['preview','confirm','cancel','deliver','present'])await click(op);
 check('all synthetic handler calls stopped without POST',writes().length===count);
 select('actor','FIC-D-B');select('actor','FIC-D-A');select('route','nearby_ble_simulated');select('route','cloud_simulated');
 elements['message-confirm'].disabled=false;await click('confirm');
 check('actor/route changes and disabled tampering cannot bypass stale guard',writes().length===count);
 await click('query');check('explicit original-ID query can run while stale',calls.filter(c=>c.body?.event.kind==='message_query').length===1);
 check('query reply cannot clear uncertainty without a good state read',elements['message-confirm'].disabled&&writes().length===count);
 await fetch(base+'/__fixture/recover');await click('refresh');
 check('successful recovery is read-only',writes().length===count);
 if(mode==='offline'){
  check('fresh pending/offline state remains closed',elements['message-confirm'].disabled&&state().state.devices['FIC-D-A'].online===false);
  await click('online');check('reconnect does not revive invalidated proposal',elements['message-confirm'].disabled&&!elements['message-preview'].disabled);
  const prior=writes().length;await click('confirm');check('known invalidated proposal is guarded in handler',writes().length===prior);
  await click('preview');check('new explicit proposal can be confirmed after fresh state',!elements['message-confirm'].disabled);
  await click('confirm');check('only fresh explicit confirm commits one actual message',state().backend.messages.length===1&&state().backend.receipts.length===0);
 }else{
  check('uncertain committed result is recovered by original ID only',state().backend.messages.length===1&&elements['message-confirm'].disabled);
  const prior=writes().length;await click('confirm');await click('query');check('original committed proposal never resent',writes().length===prior&&state().backend.messages.length===1&&state().backend.receipts.length===0);
 }
 console.log(JSON.stringify({phase,mode,result:'PASS',checks:checks.length,details:checks,calls,final_messages:state().backend.messages.length,final_device_receipts:state().backend.receipts.length,transport:'ACTUAL_OWNED_LOOPBACK_HTTP',fault_setup:'TEST_HANDLER_GET_503_AND_OWN_SQLITE_LOCK_OR_REPLY_OVERRIDE_ONLY',fixture_control:'GET /__fixture/recover exists in test Handler only',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED'}));
}
