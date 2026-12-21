import {writeFileSync,readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {boot} from './frontend-under-test.mjs';
const [base,out]=process.argv.slice(2);
if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw Error('Owned loopback URL required');
const calls=[],checks=[],observations=[];
function check(name,value){if(!value)throw Error(name);checks.push(name);}
class E{
 constructor(id){this.id=id;this.value='';this.textContent='';this.children=[];this.style={};this.attrs={};this.disabled=false;this.classes=new Set();this.classList={toggle:(k,v)=>v?this.classes.add(k):this.classes.delete(k)};}
 append(e){this.children.push(e);if(!this.value)this.value=e.value;}
 replaceChildren(){this.children=[];this.value='';}
 setAttribute(k,v){this.attrs[k]=String(v);}
}
const elements=Object.fromEntries(['actor','route','track','pair-confirm','deviceA','deviceB','assetA','assetB','preview','storage','saved','received','presented','result','snapshot'].map(id=>[id,new E(id)]));
elements.actor.value='FIC-D-A';elements.route.value='cloud_simulated';
const handlers={},document={getElementById:id=>{if(!elements[id])throw Error('unknown DOM ID '+id);return elements[id];},createElement:()=>new E(''),addEventListener:(k,f)=>handlers[k]=f};
async function transport(path,options){const url=new URL(path,base);if(url.origin!==base)throw Error('External network forbidden');const r=await fetch(url,options);const body=options?.body?JSON.parse(options.body):null;const copy=r.clone();const data=(copy.headers.get('content-type')||'').includes('application/json')?await copy.json():await copy.text();calls.push({url:url.href,path:url.pathname,method:options?.method||'GET',request:body,status:r.status,response:data});return r;}
const state=()=>JSON.parse(elements.snapshot.textContent);
const receipt=()=>Object.fromEntries(['saved','received','presented'].map(id=>[id,{text:elements[id].textContent,aria:elements[id].attrs['aria-label']}]));
function actor(value){elements.actor.value=value;handlers.change({target:elements.actor});}
async function click(op){await handlers.click({target:{closest:()=>({dataset:{op}})}});if(elements.result.textContent.startsWith('未完成：'))throw Error(op+': '+elements.result.textContent);return calls.filter(x=>x.path==='/api/event').at(-1)?.response;}
async function ready(){for(const id of ['FIC-D-A','FIC-D-B']){actor(id);for(const op of ['auth','pair-begin','pair-confirm','online','sync'])await click(op);}actor('FIC-D-A');}
async function main(){
 boot(document,transport);
 for(let i=0;i<300&&!elements.snapshot.textContent;i++)await new Promise(r=>setTimeout(r,10));
 check('initial state is fetched via real HTTP',!!elements.snapshot.textContent);
 check('initial SQLite receipt flags are explicit no',Object.values(receipt()).every(v=>v.text.endsWith('否')&&v.aria===v.text));
 let r=await click('preview');check('unbound preview denied with no durable message',r.code==='FRIEND_PERMISSION_DENIED'&&state().backend.messages.length===0);
 await ready();await click('nearby');r=await click('encounter');check('A08 controller drives both-actor authenticated-fixture encounter over HTTP',r.code==='MUTUAL_ANIMATION_SIMULATED');
 r=await click('preview');const proposal=JSON.parse(elements.preview.textContent);check('UI preview uses returned proposal ID/digest/challenge',proposal.proposal_id===r.payload.proposal_id&&proposal.digest===r.payload.digest&&proposal.challenge===r.payload.challenge);
 actor('FIC-D-B');r=await click('confirm');check('changing actor cannot confirm sender proposal',r.code==='PROPOSAL_NOT_OWNED'&&state().backend.messages.length===0);
 actor('FIC-D-A');r=await click('confirm');check('cloud confirm dispatch goes to local_sqlite domain',r.domain==='local_sqlite'&&r.event.kind==='message_confirm'&&r.code==='COMMITTED_SIMULATED');const mid=r.payload.message_id;
 check('commit is server save only',elements.saved.textContent.endsWith('是')&&elements.received.textContent.endsWith('否')&&elements.presented.textContent.endsWith('否'));
 r=await click('confirm');check('duplicate UI confirmation queries original exactly once',r.code==='QUERY_ORIGINAL_ONLY'&&state().backend.messages.length===1);
 r=await click('deliver');check('delivery injects intended recipient through HTTP',r.event.actor==='FIC-D-B'&&r.payload.message_id===mid&&elements.received.textContent.endsWith('是')&&elements.presented.textContent.endsWith('否'));
 r=await click('present');check('presentation is separate and human read remains false',r.code==='PRESENTED_SIMULATED_NOT_HUMAN_READ'&&r.payload.human_read===false&&elements.presented.textContent.endsWith('是'));
 check('text and accessible labels match all three receipt layers',Object.values(receipt()).every(v=>v.text===v.aria));
 r=await click('present');check('duplicate UI display does not add receipt',r.code==='DUPLICATE_RECEIPT_SIMULATED'&&state().backend.receipts.length===2);
 // Record message/preview correlation rather than assume old receipt flags belong to a new proposal.
 const prior=state().backend.messages[0];await click('preview');const newer=JSON.parse(elements.preview.textContent);const text=receipt();
 observations.push({id:'UI-CORRELATION-01',new_preview_id:newer.proposal_id,previous_message_id:prior.id,previous_message_proposal_id:prior.proposal_id,preview_differs:newer.proposal_id!==prior.proposal_id,receipt_text:text,no_message_id_in_receipt_labels:!Object.values(text).some(v=>v.text.includes(prior.id)),all_receipts_still_yes:Object.values(text).every(v=>v.text.endsWith('是')),classification:'UNSCOPED_PREVIOUS_MESSAGE_RECEIPTS_STATIC_DOM_OBSERVATION'});
 await click('reset');check('reset preserves SQLite and clears fixture bindings',state().backend.messages.length===1&&!state().state.devices['FIC-D-A'].bound);
 r=await click('query');check('query action denied until fixture permissions restored',r.code==='FRIEND_PERMISSION_DENIED');
 await ready();await click('offline');r=await click('preview');check('offline UI cloud preview not queued',r.code==='OFFLINE_NOT_QUEUED'&&state().backend.messages.length===1);
 elements.route.value='nearby_ble_simulated';handlers.change({target:elements.route});await click('nearby');r=await click('preview');check('BLE preview domain remains unified_simulation',r.domain==='unified_simulation');r=await click('confirm');check('BLE link acceptance is not SQLite save',r.code==='TRANSPORT_ACCEPTED_SIMULATED'&&elements.saved.textContent.endsWith('否')&&state().backend.messages.length===1);
 await click('deliver');await click('present');check('BLE receipt flags are independent of cloud rows',elements.received.textContent.endsWith('是')&&elements.presented.textContent.endsWith('是')&&state().backend.messages.length===1&&state().backend.receipts.length===2);
 check('all event requests use explicit valid domain and synthetic envelope',calls.filter(c=>c.path==='/api/event').every(c=>['unified_simulation','local_sqlite'].includes(c.request.domain)&&c.request.event.scope==='SYNTHETIC_ONLY'&&c.request.event.protocol_version==='pendant-sim/0.1'));
 check('core has no duplicate cloud message',Object.values(state().state.messages).every(m=>m.route==='nearby_ble_simulated'));
 return {scope:'SYNTHETIC_ONLY',result:'PASS',checks:checks.length,check_names:checks,observations,calls,transport:'ACTUAL_OWNED_LOOPBACK_HTTP',sqlite:'ACTUAL_QA_LOCAL_FILE',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED',real_keyboard:'NOT_EXECUTED',standalone_create_engine:'FORBIDDEN_SENTINEL_NOT_TRIGGERED'};
}
try{const result=await main();writeFileSync(out,JSON.stringify(result,null,2),{encoding:'utf8',flag:'wx'});console.log(JSON.stringify({result:result.result,checks:result.checks,http_requests:calls.length,observations,dom:result.dom,browser_visual:result.browser_visual}));}
catch(error){const result={scope:'SYNTHETIC_ONLY',result:'FAIL',error:String(error.stack||error),checks,calls,observations,dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED'};writeFileSync(out,JSON.stringify(result,null,2),{encoding:'utf8',flag:'wx'});console.error(JSON.stringify({result:'FAIL',error:String(error)}));process.exitCode=1;}
