// Real HTTP/controller flow with a minimal DOM; not a browser display test.
import vm from 'node:vm';import assert from 'node:assert/strict';
const [base,mode='happy']=process.argv.slice(2);assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const elements={},handlers={},calls=[],checks=[];
class E{constructor(){this.value='';this.textContent='';this.children=[];this.disabled=false;}replaceChildren(){this.children=[];}append(x){this.children.push(x);}setAttribute(){}}
const document={getElementById:id=>elements[id]??=new E(),createElement:()=>new E(),addEventListener:(kind,handler)=>handlers[kind]=handler};document.getElementById('route').value='cloud_simulated';
const context={document,Date,console,setTimeout,fetch:async(path,options)=>{const url=new URL(path,base);assert.equal(url.origin,base);const response=await fetch(url,options);calls.push({path,method:options?.method||'GET',body:options?.body?JSON.parse(options.body):null,status:response.status});return response;}};context.globalThis=context;vm.createContext(context);vm.runInContext(await(await fetch(base+'/expression-client.js')).text(),context);
for(let i=0;i<200&&!elements.snapshot?.textContent;i++)await new Promise(r=>setTimeout(r,10));
const click=async op=>handlers.click({target:{closest:()=>({dataset:{op}})}}),state=()=>JSON.parse(elements.snapshot.textContent),check=(name,value)=>{assert.ok(value,name);checks.push(name);};
check('initial full expression snapshot fetched',!!elements.snapshot.textContent);
if(mode==='happy'){
 await click('setup');await click('draft');await click('preview');await click('cancel');check('cancel before physical confirmation creates zero messages',state().backend.messages.length===0);
 await click('preview');await click('confirm');check('real expression submitted, not a fixed hello overlay',state().backend.messages.length===1&&state().backend.proposals.at(-1).body.includes('FIC-EXPR-PAPER-STAR'));
 check('server save is not receive/presentation',elements.saved.textContent.endsWith('是')&&elements.received.textContent.endsWith('否')&&elements.presented.textContent.endsWith('否'));
 await click('deliver');check('receive remains distinct from renderer completion',elements.received.textContent.endsWith('是')&&elements.presented.textContent.endsWith('否'));
 await click('play');check('only completed receiver renderer creates presentation receipt',elements.presented.textContent.endsWith('是')&&state().backend.expression_render_runs.at(-1).state==='COMPLETE');
 const posts=calls.filter(c=>c.method==='POST').length,before=state().backend;await click('replay');check('replay causes no POST or business mutation',calls.filter(c=>c.method==='POST').length===posts);await click('refresh');assert.deepEqual(state().backend,before);
 check('notifications remain off without system permission API',state().expression.phone_notifications_enabled===false&&state().expression.system_push_permission_requested===false);
 elements.sample.value='FIC-EXPR-TWO-STROKES';handlers.change({target:elements.sample});const count=calls.length;elements['confirm-button'].disabled=false;await click('confirm');check('changed local selection cannot submit stale preview',calls.length===count);
 await click('draft');await click('preview');await click('confirm');await click('deliver');await click('play');check('second original handwriting asset traverses actual HTTP and SQLite',state().backend.messages.length===2&&state().backend.expression_render_runs.at(-1).state==='COMPLETE');
}else{
 check('test fixture begins with a pending expression preview',!elements['confirm-button'].disabled);await click('offline');
 check('actual write503 followed by injected GET503 observed',calls.at(-1).status===503&&calls.some(c=>c.body?.event.kind==='network'&&c.status===503));
 const before=calls.filter(c=>c.method==='POST').length;
 for(const op of ['preview','confirm','cancel','deliver','play']){elements['confirm-button'].disabled=false;await click(op);}
 check('uncertainty closes all expression writes at handler',calls.filter(c=>c.method==='POST').length===before);
 await fetch(base+'/__fixture/recover');await click('refresh');check('recovery read stays offline and does not resend',elements['confirm-button'].disabled&&calls.filter(c=>c.method==='POST').length===before);
}
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,transport:'ACTUAL_OWNED_LOOPBACK_HTTP',dom:'MINIMAL_SUBSTITUTE',browser_visual:'NOT_EXECUTED',final_backend:state().backend}));
