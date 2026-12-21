// Controller + actual localhost HTTP. Minimal DOM substitute, no browser claim.
import vm from 'node:vm';import assert from 'node:assert/strict';
const [base,mode='happy']=process.argv.slice(2),NEAR='nearby_ble_simulated',CLOUD='cloud_simulated';assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const elements={},handlers={},calls=[],checks=[];
class E{constructor(id){this.id=id;this.value='';this.textContent='';this.children=[];this.disabled=false;}replaceChildren(){this.children=[];}append(x){this.children.push(x);}setAttribute(){}}
const document={getElementById:id=>elements[id]??=new E(id),createElement:()=>new E(),addEventListener:(kind,fn)=>handlers[kind]=fn};document.getElementById('route').value=NEAR;
const context={document,Date,console,setTimeout,fetch:async(path,options)=>{const url=new URL(path,base);assert.equal(url.origin,base);const response=await fetch(url,options);calls.push({path,method:options?.method||'GET',body:options?.body?JSON.parse(options.body):null,status:response.status});return response;}};context.globalThis=context;vm.createContext(context);vm.runInContext(await(await fetch(base+'/nearby-expression-client.js')).text(),context);
for(let i=0;i<200&&!elements.snapshot?.textContent;i++)await new Promise(r=>setTimeout(r,10));
const click=async op=>handlers.click({target:{closest:()=>({dataset:{op}})}}),state=()=>JSON.parse(elements.snapshot.textContent),posts=()=>calls.filter(c=>c.method==='POST').length,check=(name,ok)=>{assert.ok(ok,name);checks.push(name);};
check('complete two-route state fetched',!!elements.snapshot.textContent);await click('setup');
if(mode==='logical'){elements.route.value=CLOUD;handlers.change({target:elements.route});await click('draft');await click('preview');await click('confirm');elements.route.value=NEAR;handlers.change({target:elements.route});}
await click('offline');await click('receiver-offline');await click('draft');await click('preview');
check('last-sync permission source and remote revocation uncertainty visible',elements['cache-risk'].textContent.includes('LAST_SYNCED_SIMULATED_SNAPSHOT')&&elements['cache-risk'].textContent.includes('未同步的远端撤权可能未知'));
const original=state().nearby.proposals.at(-1).id;await click('confirm');
if(mode==='happy'){
 check('both devices offline Nearby link accepts without cloud message',!state().state.devices['FIC-D-A'].online&&!state().state.devices['FIC-D-B'].online&&state().nearby.messages.length===1&&state().backend.messages.length===0);
 check('link acceptance distinct from receiver save and presentation',elements.linked.textContent.includes('是（不等于收到）')&&elements.received.textContent.endsWith('否')&&elements.presented.textContent.endsWith('否'));
 check('no cloud saved claim for Nearby',elements.saved.textContent.includes('不适用'));
 await click('deliver');check('RAM receiver save distinct from complete display',elements.received.textContent.includes('（RAM）')&&elements.received.textContent.endsWith('是')&&elements.presented.textContent.endsWith('否'));
 await click('play');check('actual receiver timeline completes with one presentation receipt',elements.presented.textContent.endsWith('是')&&state().nearby.receipts.length===2&&state().nearby.runs.at(-1).state==='COMPLETE');
 const before=posts(),business=state().nearby;await click('replay');await click('refresh');check('route-specific replay read only',posts()===before);assert.deepEqual(state().nearby,business);
 elements.sample.value='FIC-EXPR-TWO-STROKES';handlers.change({target:elements.sample});const selected=posts();elements['confirm-button'].disabled=false;await click('confirm');check('selection handler blocks stale confirm despite disabled tamper',posts()===selected);
 await click('draft');await click('preview');await click('confirm');await click('deliver');await click('play');check('handwriting sample traverses Nearby RAM path',state().nearby.messages.length===2&&state().nearby.runs.at(-1).state==='COMPLETE'&&state().backend.messages.length===0);
 check('notifications remain disabled',state().expression.phone_notifications_enabled===false&&state().expression.system_push_permission_requested===false);
}else if(mode==='logical'){
 await click('peer-off');await click('query');check('logical unreachable query holds original Nearby ID',elements['unknown-context'].textContent.includes(original)&&elements['unknown-context'].textContent.includes(NEAR));
 elements.route.value=CLOUD;handlers.change({target:elements.route});const held=posts();await click('draft');await click('history-query');check('draft and history cannot replace unknown original target',posts()===held);
 await click('query');let last=calls.filter(c=>c.method==='POST').at(-1);check('cloud dropdown cannot replace original Nearby query target',last.body.domain==='expression_nearby_experiment'&&last.body.event.proposal_id===original&&last.body.event.route===NEAR);
 check('unknown query neither resends Nearby nor creates second cloud message',state().nearby.messages.length===1&&state().backend.messages.length===1);
 await click('peer-on');await click('query');last=calls.filter(c=>c.method==='POST').at(-1);check('reconnection only resolves original query',last.body.event.proposal_id===original&&state().nearby.messages.length===1&&state().backend.messages.length===1&&elements['unknown-context'].textContent==='没有待查询的不确定发送结果。');
}else{
 check('lost acknowledgement followed by failed state read',calls.some(c=>c.body?.event.kind==='expression_confirm'&&c.status===503)&&calls.at(-1).status===503);
 const held=posts();for(const op of ['preview','confirm','cancel','deliver','play']){elements['confirm-button'].disabled=false;await click(op);}check('uncertain handlers issue no mutation',posts()===held);
 check('original Nearby route and proposal retained',elements['unknown-context'].textContent.includes(NEAR)&&elements['unknown-context'].textContent.includes(original));
 elements.route.value=CLOUD;handlers.change({target:elements.route});await fetch(base+'/__fixture/recover');await click('refresh');
 for(const op of ['preview','confirm','deliver','play'])await click(op);check('changing route cannot send while original result unknown',posts()===held);
 await click('query');const last=calls.filter(c=>c.method==='POST').at(-1);check('explicit query uses original Nearby ID after cloud selection',last.body.domain==='expression_nearby_experiment'&&last.body.event.route===NEAR&&last.body.event.proposal_id===original);
 check('one RAM message no resend or cloud fallback',state().nearby.messages.length===1&&state().backend.messages.length===0&&state().backend.receipts.length===0);
 check('original result resolved only through query',elements['unknown-context'].textContent==='没有待查询的不确定发送结果。');
}
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,transport:'ACTUAL_OWNED_LOOPBACK_HTTP',dom:'MINIMAL_SUBSTITUTE',browser_visual:'NOT_EXECUTED',final_nearby:state().nearby,final_backend:state().backend}));
