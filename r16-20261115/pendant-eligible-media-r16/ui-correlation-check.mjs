// Original client/controller bodies + minimal DOM + actual loopback HTTP.
import vm from 'node:vm';import {createHash} from 'node:crypto';
const [base,phase='after']=process.argv.slice(2);if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw Error('Loopback only');
const checks=[],calls=[],observations=[];const check=(name,value)=>{if(!value)throw Error(name);checks.push(name);};
class E{constructor(id){this.id=id;this.value='';this.textContent='';this.style={};this.children=[];this.disabled=false;this.attrs={};this.classes=new Set();this.classList={toggle:(k,v)=>v?this.classes.add(k):this.classes.delete(k)};}append(e){this.children.push(e);if(!this.value)this.value=e.value;}replaceChildren(){this.children=[];this.value='';}setAttribute(k,v){this.attrs[k]=String(v);}}
const ids=['message-preview','actor','route','track','pair-confirm','deviceA','deviceB','assetA','assetB','preview','storage','saved','received','presented','result','snapshot','proposal-choice','history-choice','current-context','history-context','history-detail','message-confirm','message-cancel','message-query','message-deliver','message-present'];
const elements=Object.fromEntries(ids.map(id=>[id,new E(id)]));elements.actor.value='FIC-D-A';elements.route.value='cloud_simulated';
const handlers={},document={getElementById:id=>{if(!elements[id])throw Error('unknown DOM ID '+id);return elements[id];},createElement:()=>new E(''),addEventListener:(k,fn)=>handlers[k]=fn};
async function transport(path,options){const url=new URL(path,base);if(url.origin!==base)throw Error('External network forbidden');const r=await fetch(url,options);calls.push({path:url.pathname,method:options?.method||'GET',request:options?.body?JSON.parse(options.body):null,status:r.status});return r;}
const context={document,console,Date,fetch:transport};context.globalThis=context;vm.createContext(context);
const clientSource=await(await fetch(base+'/interactive-client.js')).text();
vm.runInContext(await(await fetch(base+'/a08-controller.js')).text(),context);
if(phase!=='before')vm.runInContext(await(await fetch(base+'/receipt-selection.js')).text(),context);
vm.runInContext(clientSource,context);
for(let i=0;i<500&&!elements.snapshot.textContent;i++)await new Promise(r=>setTimeout(r,10));
check('initial state fetched',!!elements.snapshot.textContent);
const state=()=>JSON.parse(elements.snapshot.textContent),preview=()=>JSON.parse(elements.preview.textContent);
const receipts=()=>Object.fromEntries(['saved','received','presented'].map(id=>[id,{text:elements[id].textContent,aria:elements[id].attrs['aria-label']}]));
function select(id,value){elements[id].value=value;handlers.change({target:elements[id]});}
async function click(op){await handlers.click({target:{closest:()=>({dataset:{op}})}});if(elements.result.textContent.startsWith('未完成'))throw Error(op+': '+elements.result.textContent);}
if(phase==='resume'){
 const s=state(),p=preview(),old=s.backend.messages[0];
 check('actual server restart resets RAM bindings',!s.state.devices['FIC-D-A'].bound);
 check('actual server restart preserves one historical SQLite message',s.backend.messages.length===1);
 check('newest unsubmitted preview remains distinct after server restart',p.proposal_id!==old.proposal_id&&Object.values(receipts()).every(r=>r.text.includes(p.proposal_id)&&r.text.endsWith('否')));
 check('historical IDs stay explicitly visible after server restart',elements['history-context'].textContent.includes(old.id)&&elements['history-context'].textContent.includes(old.proposal_id));
 console.log(JSON.stringify({phase,result:'PASS',checks:checks.length,details:checks,calls,transport:'ACTUAL_RESTARTED_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED'}));
}else{
for(const actor of ['FIC-D-A','FIC-D-B']){select('actor',actor);for(const op of ['auth','pair-begin','pair-confirm','online','sync'])await click(op);}select('actor','FIC-D-A');await click('nearby');
await click('preview');const p1=preview().proposal_id;await click('confirm');await click('deliver');await click('present');const m1=state().backend.messages[0].id;
check('first message has three independent receipts',Object.values(receipts()).every(r=>r.text.endsWith('是')));
await click('preview');const p2=preview().proposal_id;
observations.push({case:'new_preview',p1,p2,m1,receipts:receipts(),current_context:elements['current-context'].textContent,history_context:elements['history-context'].textContent,messages:state().backend.messages.length});
if(phase==='before'){
 check('archived r4 reproduces uncorrelated receipts',p1!==p2&&Object.values(receipts()).every(r=>r.text.endsWith('是'))&&state().backend.messages.length===1);
 console.log(JSON.stringify({phase,result:'COUNTEREXAMPLE_REPRODUCED',checks:checks.length,details:checks,observations,client_sha256:createHash('sha256').update(clientSource).digest('hex'),calls,transport:'ACTUAL_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED'}));
}else{
 check('new preview has no message and no receipts',p1!==p2&&Object.values(receipts()).every(r=>r.text.endsWith('否'))&&state().backend.messages.length===1);
 check('new current receipt text binds current proposal',Object.values(receipts()).every(r=>r.text.includes(p2)&&r.aria===r.text)&&!elements['current-context'].textContent.includes(m1));
 check('history explicitly identifies prior message and proposal',elements['history-context'].textContent.includes(m1)&&elements['history-context'].textContent.includes(p1));
 await click('cancel');check('cancelled preview remains unsent',preview().state==='CANCELLED'&&Object.values(receipts()).every(r=>r.text.endsWith('否'))&&state().backend.messages.length===1);
 await click('preview');const p3=preview().proposal_id;check('fresh preview after cancellation remains unsent',p3!==p2&&Object.values(receipts()).every(r=>r.text.endsWith('否')));
 select('actor','FIC-D-B');check('actor switch cannot reuse sender current preview',elements.preview.textContent==='尚无预览'&&Object.values(receipts()).every(r=>r.text.endsWith('否'))&&elements['message-confirm'].disabled);
 select('actor','FIC-D-A');check('actor return restores explicit proposal context',preview().proposal_id===p3&&Object.values(receipts()).every(r=>r.text.endsWith('否')));
 select('route','nearby_ble_simulated');check('route switch cannot inherit cloud receipts',elements.preview.textContent==='尚无预览'&&Object.values(receipts()).every(r=>r.text.endsWith('否')));
 select('route','cloud_simulated');select('proposal-choice',p1);check('explicit old proposal selection recovers its own receipts',Object.values(receipts()).every(r=>r.text.includes(m1)&&r.text.includes(p1)&&r.text.endsWith('是')));
 select('proposal-choice',p3);await click('reset');check('RAM reset keeps SQLite but current uncommitted preview has no receipts',preview().proposal_id===p3&&state().backend.messages.length===1&&Object.values(receipts()).every(r=>r.text.endsWith('否')));
 // Load the client anew to model refresh/restart while keeping durable SQLite rows.
 const reload=vm.createContext({...context,globalThis:context});vm.runInContext(clientSource,reload);
 for(let i=0;i<500&&!vm.runInContext('snapshot!==null',reload);i++)await new Promise(r=>setTimeout(r,10));
 check('client reload completes fresh HTTP state read',vm.runInContext('snapshot!==null',reload));
 check('client reload keeps new preview separate from historical receipts',Object.values(receipts()).every(r=>r.text.endsWith('否'))&&elements['history-context'].textContent.includes(m1));
 console.log(JSON.stringify({phase,result:'PASS',checks:checks.length,details:checks,observations,client_sha256:createHash('sha256').update(clientSource).digest('hex'),calls,transport:'ACTUAL_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED'}));
}
}
