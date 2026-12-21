// No socket: UI controls/handler contract against explicitly fictional fetch replies.
import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
const root=new URL('.',import.meta.url),checks=[];
const check=(name,value)=>{assert.ok(value,name);checks.push(name);};
const pause=()=>new Promise(r=>setTimeout(r,0));
const A='FIC-D-A',B='FIC-D-B',mutations=['preview','confirm','cancel','deliver','present'];
function fixture(){const device=()=>({bound:true,online:true,screen:'FIC_READY',record:{mode:'RECORD',playing_track_simulated:null},animation:null});return {scope:'SYNTHETIC_ONLY',interface_version:'pendant-local-http/0.1',state:{devices:{[A]:device(),[B]:device()},proposals:{},messages:{}},backend:{proposals:[{id:'FIC-P-NEW',actor:A,recipient:B,body:'FIC synthetic only',revision:1,digest:'FIC-D',challenge:'FIC-C',state:'PREVIEW'}],messages:[],receipts:[]},catalogs:{[A]:[],[B]:[]},safety:{cloud_writes_blocked:false,pending_reconciliation:false,journal_fault:false},last_event:null};}
function harness(deferred=false){
 const elements={},handlers={},calls=[],state={snapshot:fixture(),readMode:'ok',postMode:'ok',release:null};
 class E{constructor(){this.value='';this.textContent='';this.style={};this.children=[];this.disabled=false;this.classList={toggle(){}};}append(e){this.children.push(e);}replaceChildren(){this.children=[];this.value='';}setAttribute(){}}
 const document={getElementById:id=>elements[id]??=new E(),createElement:()=>new E(),addEventListener:(kind,handler)=>handlers[kind]=handler};document.getElementById('actor').value=A;document.getElementById('route').value='cloud_simulated';
 const response=(status,data,bad=false)=>({status,ok:status===200,json:async()=>{if(bad)throw new SyntaxError('FIC invalid JSON');return structuredClone(data);}});
 async function fetch(path,options){
  assert.ok(['/api/state','/api/event','/api/reset'].includes(path));const method=options?.method||'GET',body=options?.body?JSON.parse(options.body):null;calls.push({path,method,body});
  if(path==='/api/state'){
   if(deferred){deferred=false;await new Promise(r=>state.release=r);}
   if(state.readMode==='network')throw Error('FIC read network failure');
   if(state.readMode==='503')return response(503,{error:'FIC_READ_UNAVAILABLE'});
   if(state.readMode==='json-error')return response(200,null,true);
   if(state.readMode==='invalid-shape')return response(200,{scope:'SYNTHETIC_ONLY'});
   return response(200,state.snapshot);
  }
  if(state.postMode==='network')throw Error('FIC write transport uncertainty');
  if(state.postMode==='json-error')return response(200,null,true);
  if(state.postMode!=='ok')return response(Number(state.postMode),{error:'FIC_WRITE_UNCERTAIN'});
  return response(200,{seq:1,domain:body.domain,event:body.event,code:'FIXTURE_ONLY_NO_BACKEND',payload:{}});
 }
 const context={document,Date,console,fetch};context.globalThis=context;vm.createContext(context);
 for(const name of ['references/a08-event/interactive-engine.js','receipt-selection.js','interactive-client.js'])vm.runInContext(fs.readFileSync(new URL(name,root),'utf8'),context);
 return {elements,state,calls,click:async op=>handlers.click({target:{closest:()=>({dataset:{op}})}}),select:(id,value)=>{elements[id].value=value;handlers.change({target:elements[id]});},writes:()=>calls.filter(c=>c.body?.domain==='local_sqlite'&&['message_preview','message_confirm','message_cancel','deliver','present'].includes(c.body.event.kind))};
}
const initial=harness(true);
check('before first validated state all cloud writes disabled',mutations.every(op=>initial.elements['message-'+op].disabled));
await initial.click('confirm');check('handler blocks confirmation before initial GET resolves',initial.writes().length===0);
initial.state.release();await pause();check('initial valid read enables a pending online proposal',!initial.elements['message-confirm'].disabled);

for(const [postMode,readMode] of [['503','network'],['500','503'],['network','json-error'],['json-error','invalid-shape'],['ok','503']]){
 const h=harness();await pause();h.state.postMode=postMode;h.state.readMode=readMode;await h.click('confirm');
 check(postMode+'/'+readMode+' issues one explicit mutation only',h.writes().length===1);
 const sent=h.writes()[0].body.event;check('confirm binding retained '+postMode+'/'+readMode,sent.actor===A&&sent.proposal_id==='FIC-P-NEW'&&sent.revision===1&&sent.digest==='FIC-D'&&sent.challenge==='FIC-C'&&sent.input==='physical_button');
 check('failed refresh disables all cloud mutations '+postMode+'/'+readMode,mutations.every(op=>h.elements['message-'+op].disabled));
 for(const op of mutations)await h.click(op);
 h.select('actor',B);h.select('actor',A);h.select('route','nearby_ble_simulated');h.select('route','cloud_simulated');h.elements['message-confirm'].disabled=false;await h.click('confirm');
 check('handler/selector/disabled tampering cannot submit '+postMode+'/'+readMode,h.writes().length===1);
 check('query remains explicitly available '+postMode+'/'+readMode,!h.elements['message-query'].disabled);
 h.state.postMode='ok';await h.click('query');check('successful query without state read cannot clear uncertainty '+postMode+'/'+readMode,h.elements['message-confirm'].disabled&&h.writes().length===1);
 h.state.readMode='invalid-shape';await h.click('refresh');check('HTTP200 incomplete state cannot unlock '+postMode+'/'+readMode,h.elements['message-confirm'].disabled);
 h.state.readMode='ok';h.state.snapshot.safety.pending_reconciliation=true;await h.click('refresh');check('fresh pending safety stays closed '+postMode+'/'+readMode,h.elements['message-confirm'].disabled);
 h.state.snapshot.safety.pending_reconciliation=false;h.state.snapshot.safety.journal_fault=true;await h.click('refresh');check('fresh journal fault stays closed '+postMode+'/'+readMode,h.elements['message-confirm'].disabled);
 h.state.snapshot.safety.journal_fault=false;h.state.snapshot.state.devices[A].online=false;await h.click('refresh');check('fresh sender offline stays closed '+postMode+'/'+readMode,h.elements['message-confirm'].disabled&&h.elements['message-preview'].disabled);
 h.state.snapshot.state.devices[A].online=true;h.state.snapshot.backend.proposals[0].state='NEEDS_NEW_PREVIEW';await h.click('refresh');const before=h.writes().length;await h.click('confirm');check('fresh invalidated proposal cannot submit '+postMode+'/'+readMode,h.writes().length===before&&h.elements['message-confirm'].disabled&&!h.elements['message-preview'].disabled);
 h.state.snapshot.backend.proposals[0].state='PREVIEW';await h.click('refresh');check('only complete healthy state restores eligibility '+postMode+'/'+readMode,!h.elements['message-confirm'].disabled);
 check('all recovery reads stayed free of automatic mutation '+postMode+'/'+readMode,h.writes().length===1);
}
const delivered=harness();await pause();delivered.state.snapshot.backend.proposals[0].state='COMMITTED';delivered.state.snapshot.backend.messages=[{id:'FIC-M-ORIGINAL',proposal_id:'FIC-P-NEW',sender:A,recipient:B}];delivered.state.snapshot.state.devices[A].online=false;await delivered.click('refresh');
check('committed proposal is query only for sender',delivered.elements['message-confirm'].disabled&&!delivered.elements['message-query'].disabled);
check('online recipient can receive an already committed message while sender offline',!delivered.elements['message-deliver'].disabled);
delivered.state.snapshot.state.devices[B].online=false;await delivered.click('refresh');const count=delivered.writes().length;await delivered.click('deliver');await delivered.click('present');
check('offline recipient disables and guards receipt mutations',delivered.elements['message-deliver'].disabled&&delivered.elements['message-present'].disabled&&delivered.writes().length===count);
console.log(JSON.stringify({result:'PASS',assertions:checks.length,checks,transport:'IN_MEMORY_FETCH_STUB_NO_SOCKET',dom:'MINIMAL_TEST_SUBSTITUTE',backend_acceptance:'NOT_TESTED_OR_INFERRED',browser_visual:'NOT_EXECUTED',client_sha256:createHash('sha256').update(fs.readFileSync(new URL('interactive-client.js',root))).digest('hex')}));
