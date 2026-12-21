// Original hash-locked A08 component + own R10 controller, actual loopback HTTP.
// Canvas/capture/local interval are substitutes. No native browser claim.
import vm from 'node:vm';import assert from 'node:assert/strict';import {webcrypto} from 'node:crypto';
const [base,mode='happy']=process.argv.slice(2),CLOUD='cloud_simulated',NEAR='nearby_ble_simulated';assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const elements={},handlers={},calls=[],checks=[],intervals=new Map();let intervalId=0,heldImport=false,releaseImport,importRelease=new Promise(r=>releaseImport=r);
class E{
 constructor(id){this.id=id;this.value='';this.textContent='';this.children=[];this.disabled=false;this.width=512;this.height=512;this.events={};this.draws=[];this.onclick=null;}
 replaceChildren(){this.children=[];}append(x){this.children.push(x);}setAttribute(){}
 addEventListener(type,fn){(this.events[type]??=[]).push(fn);}setPointerCapture(){}getBoundingClientRect(){return {left:0,top:0,width:512,height:512};}
 getContext(){const c={};for(const n of ['clearRect','beginPath','moveTo','lineTo','stroke'])c[n]=(...args)=>this.draws.push([n,...args]);return c;}
 fire(type,fields){for(const f of this.events[type]||[])f({type,...fields});}
}
const document={getElementById:id=>elements[id]??=new E(id),createElement:()=>new E(),addEventListener:(kind,fn)=>handlers[kind]=fn};document.getElementById('route').value=mode==='fault'?NEAR:CLOUD;
const context={document,Date,console,setTimeout,clearTimeout,TextEncoder,crypto:webcrypto,performance:{now:()=>0},setInterval:fn=>{const id=++intervalId;intervals.set(id,fn);return id;},clearInterval:id=>intervals.delete(id),fetch:async(path,options)=>{
 const url=new URL(path,base);assert.equal(url.origin,base);const body=options?.body?JSON.parse(options.body):null;const response=await fetch(url,options);calls.push({path,method:options?.method||'GET',body,status:response.status});
 if(mode==='race'&&!heldImport&&body?.event.kind==='expression_import_draft'){heldImport=true;await importRelease;}
 return response;
}};context.globalThis=context;vm.createContext(context);
for(const file of ['friend-editor-core.js','friend-editor-ui.js','friend-expression-client.js'])vm.runInContext(await(await fetch(base+'/'+file)).text(),context,{filename:file});
const waitFor=async fn=>{for(let i=0;i<300;i++){if(fn())return;await new Promise(r=>setTimeout(r,10));}throw Error('condition timeout');};await waitFor(()=>!!elements.snapshot?.textContent);
const click=async op=>handlers.click({target:{closest:()=>({dataset:{op}})}}),local=async id=>elements[id].onclick(),state=()=>JSON.parse(elements.snapshot.textContent),posts=()=>calls.filter(c=>c.method==='POST').length,check=(name,ok)=>{assert.ok(ok,name);checks.push(name);};
const settle=async()=>{await vm.runInContext('editorOps',context);await new Promise(r=>setTimeout(r,0));};
function stroke(id,x1,y1,x2,y2,t){elements.ink.fire('pointerdown',{pointerId:id,clientX:x1,clientY:y1,timeStamp:t});elements.ink.fire('pointermove',{pointerId:id,clientX:x2,clientY:y2,timeStamp:t+240});elements.ink.fire('pointerup',{pointerId:id,clientX:x2,clientY:y2,timeStamp:t+480});}
function changeRoute(r){elements.route.value=r;handlers.change({target:elements.route});}
check('complete import and route state fetched',!!state().expression.resource_import.editor_epoch);await click('setup');stroke(1,80,100,180,220,0);await settle();
if(mode==='happy'){
 await local('preview');const beforeLocal=posts();await local('play');for(let i=0;i<30;i++)for(const fn of [...intervals.values()])fn();check('A08 local candidate replay does not send HTTP messages',posts()===beforeLocal);
 await click('draft');check('actual drawn candidate imported without message or executable confirm',state().expression.route_drafts[CLOUD]['FIC-D-A'].binding.sample_id==='FIC-EXPR-EDITOR-CANDIDATE'&&state().backend.messages.length===0);
 await click('preview');const oldDraft=state().expression.route_drafts[CLOUD]['FIC-D-A'],oldP=state().backend.proposals.at(-1);stroke(2,300,180,420,320,900);await settle();
 const held=posts();elements['confirm-button'].disabled=false;await click('confirm');check('edit immediately stops handler confirmation despite disabled tamper',posts()===held);
 const direct={scope:'SYNTHETIC_ONLY',protocol_version:'pendant-sim/0.1',kind:'expression_confirm',actor:'FIC-D-A',proposal_id:oldP.id,revision:oldP.revision,digest:oldP.digest,challenge:oldP.challenge,draft_id:oldDraft.draft_id,binding_hash:oldDraft.binding_hash,expression_binding:oldDraft.binding,input:'physical_button'};
 const denied=await(await fetch(base+'/api/event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({domain:'expression_local_experiment',event:direct})})).json();check('authoritative edit barrier also rejects original direct confirm',denied.code==='EDITOR_CHANGED_REIMPORT_REQUIRED');
 await click('draft');await click('preview');const d=state().expression.route_drafts[CLOUD]['FIC-D-A'];
 const sender=await(await fetch(base+'/expression/draft.svg?actor=FIC-D-A&route='+CLOUD)).text();check('sender device read-only SVG shows complete two-stroke candidate',sender.match(/<polyline/g)?.length===2);
 await click('confirm');check('cloud save not receive or display',elements.saved.textContent.endsWith('是')&&elements.received.textContent.endsWith('否')&&elements.presented.textContent.endsWith('否'));
 await click('deliver');await click('play');check('drawn cloud payload reaches actual 3000ms receiver timeline',state().backend.expression_render_runs.at(-1).state==='COMPLETE'&&elements.presented.textContent.endsWith('是'));
 const session=JSON.parse(state().backend.expression_render_runs.at(-1).session_json);assert.deepEqual(session.paths,JSON.parse(JSON.stringify(context.FriendEditorBridge.snapshot().paths)));
 check('receiver paths retain original two separate drawn strokes',session.paths.length===2&&session.content_sha256===d.binding.content_sha256);
 const replayPosts=posts(),cloudBefore=state().backend;await click('replay');await click('refresh');check('cloud replay read only through route-specific GET',posts()===replayPosts);assert.deepEqual(state().backend,cloudBefore);
 changeRoute(NEAR);await settle();await click('offline');await click('receiver-offline');await click('draft');await click('preview');await click('confirm');check('same drawn candidate explicitly goes offline Nearby with no cloud fallback',state().nearby.messages.length===1&&state().backend.messages.length===1&&elements.linked.textContent.includes('不等于收到'));
 await click('deliver');await click('play');check('Nearby imported candidate completes independently in RAM',state().nearby.runs.at(-1).state==='COMPLETE'&&state().nearby.receipts.length===2&&state().backend.messages.length===1);
 check('no notifications or system permission requested',state().expression.phone_notifications_enabled===false&&state().expression.system_push_permission_requested===false);
}else if(mode==='race'){
 const importing=click('draft');await waitFor(()=>heldImport);stroke(2,300,180,420,320,900);releaseImport();await importing;await settle();
 check('late import ACK cannot reopen changed local editor',elements['confirm-button'].disabled&&state().expression.route_drafts[CLOUD]['FIC-D-A'].ready===false);
 const held=posts();elements['confirm-button'].disabled=false;await click('confirm');check('changed-during-import handler emits no confirmation',posts()===held&&state().backend.messages.length===0);
 const d=state().expression.route_drafts[CLOUD]['FIC-D-A'];const row=await(await fetch(base+'/api/event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({domain:'expression_local_experiment',event:{scope:'SYNTHETIC_ONLY',protocol_version:'pendant-sim/0.1',kind:'expression_preview',actor:'FIC-D-A',draft_id:d.draft_id,idempotency_key:'FIC-IMPORT-RACE-DIRECT'}})})).json();check('post-import edit fence is authoritative for stale candidate',row.code==='EDITOR_CHANGED_REIMPORT_REQUIRED');
 await click('draft');await click('preview');await click('confirm');check('fresh explicit reimport submits new two-stroke candidate once',state().backend.messages.length===1&&state().expression.route_drafts[CLOUD]['FIC-D-A'].payload.chunks.length===6);
}else{
 await click('offline');await click('receiver-offline');await click('draft');await click('preview');const original=state().nearby.proposals.at(-1).id;await click('confirm');
 check('successful actual Nearby confirm ACK withheld plus GET503 closes handlers',calls.some(c=>c.body?.event.kind==='expression_confirm'&&c.status===503)&&calls.at(-1).status===503&&elements['confirm-button'].disabled);
 check('original Nearby target visible immediately',elements['unknown-context'].textContent.includes(original)&&elements['unknown-context'].textContent.includes(NEAR));
 const held=posts();for(const op of ['draft','preview','confirm','cancel','deliver','play']){elements['confirm-button'].disabled=false;await click(op);}check('all forced message/import handlers remain closed',posts()===held);
 stroke(2,300,180,420,320,900);await settle();changeRoute(CLOUD);await settle();check('editing or changing route while unknown does not resend or transfer',posts()===held);
 await fetch(base+'/__fixture/recover');await click('refresh');await click('query');const query=calls.filter(c=>c.method==='POST').at(-1);check('explicit query after edit/cloud selection remains original Nearby proposal',query.body.domain==='expression_nearby_experiment'&&query.body.event.route===NEAR&&query.body.event.proposal_id===original);
 check('one original RAM message zero cloud submissions no auto import',state().nearby.messages.length===1&&state().backend.messages.length===0&&state().nearby.messages[0].payload.chunks.length===3);
}
for(const fn of [...intervals.values()]){}intervals.clear();
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,final_state:state(),transport:'ACTUAL_OWNED_LOOPBACK_HTTP',component:'HASH_LOCKED_A08_CORE_AND_UNCHANGED_UI_BODY_WITH_OBSERVER_WRAPPER',dom:'MINIMAL_SUBSTITUTE',canvas_capture:'SUBSTITUTE',local_replay_timers:'MANUAL_MAP',receiver_ui_pauses:'ACTUAL_NODE_TIMEOUT_NOT_BROWSER',browser:'NOT_EXECUTED'}));
