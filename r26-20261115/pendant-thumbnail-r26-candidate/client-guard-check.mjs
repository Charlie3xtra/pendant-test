import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {createInterface} from 'node:readline';
import {createContactClient} from './contacts-client.js';
import {mountPairingWorkbench} from './pairing-workbench-app.js';
import {mountPairingView} from './pairing-view.mjs';
const base=process.argv[2],lines=createInterface({input:process.stdin});const replies=[];lines.on('line',s=>replies.shift()?.(JSON.parse(s)));
const control=body=>new Promise(resolve=>{replies.push(resolve);process.stdout.write(JSON.stringify({control:body})+'\n');});
const checks=[],rows=[],faults=[];const ck=(name,v)=>{assert.ok(v,name);checks.push({name,passed:true});process.stdout.write(JSON.stringify({checkpoint:name})+'\n');};
const defer=()=>{let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve};};
class Storage{constructor(){this.m=new Map();}get length(){return this.m.size;}key(i){return [...this.m.keys()][i]??null;}getItem(k){return this.m.get(k)??null;}setItem(k,v){this.m.set(k,String(v));}removeItem(k){this.m.delete(k);}}
class El{
  constructor(){this.value='';this.disabled=false;this.hidden=false;this.checked=false;this.dataset={};this.children=[];this.listeners=new Map();this._text='';this.width=640;this.height=300;this.paint=[];}
  set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  append(...x){this.children.push(...x);}appendChild(x){this.children.push(x);}replaceChildren(...x){this.children=x;this._text='';}
  addEventListener(k,f){this.listeners.set(k,[...(this.listeners.get(k)||[]),f]);}removeEventListener(k,f){this.listeners.set(k,(this.listeners.get(k)||[]).filter(x=>x!==f));}
  async emit(k){for(const f of [...(this.listeners.get(k)||[])])await f({target:this,preventDefault(){}});}
  getContext(){return{fillRect(){},fillText:s=>this.paint.push(s)};}
}
class Doc{constructor(ids){this.nodes=Object.fromEntries(ids.map(x=>[x,new El()]));}getElementById(x){assert.ok(this.nodes[x],x);return this.nodes[x];}createElement(){return new El();}}
const password=x=>'FIC-PASSWORD-'+x.at(-1)+'-ONLY-LOCAL-EXPERIMENT';
async function realFetch(url,opts={}){const r=await fetch(url,opts);rows.push({method:opts.method||'GET',path:new URL(url).pathname,status:r.status,op:opts.body?JSON.parse(opts.body).op:null});return r;}
const frameCount=()=>rows.filter(x=>x.path==='/api/pairing-video/frame').length,commandCount=op=>rows.filter(x=>x.op===op).length;
const a=createContactClient({baseURL:base,fetchImpl:realFetch,storage:new Storage(),cryptoImpl:webcrypto}),b=createContactClient({baseURL:base,fetchImpl:realFetch,storage:new Storage(),cryptoImpl:webcrypto});await a.login('FIC-U-A',password('FIC-U-A'));await b.login('FIC-U-B',password('FIC-U-B'));
async function pair(){const code=(await a.pairingVideoCommand('pair.begin',{target_account:'FIC-U-B'})).invite_code;const p=(await b.pairingVideoCommand('pair.accept',{code})).pair_id;await b.pairingVideoCommand('video.choose',{pair_id:p,choice:'SKIP'});return p;}
const p1=await pair(),p2=await pair();const html=await(await realFetch(base+'/pairing-workbench')).text(),doc=new Doc([...html.matchAll(/id="([^"]+)"/g)].map(x=>x[1])),el=x=>doc.getElementById(x),storage=new Storage();let serial=0,hook=null,paintClock=0;const rafs=new Map();
async function observed(url,opts={}){
  const r=await realFetch(url,opts),path=new URL(url).pathname,body=opts.body?JSON.parse(opts.body):null;
  if(!hook||!hook.match(path,body))return r;
  const h=hook;hook=null;const data=await r.json();faults.push(h.name);if(h.change)h.change(data);h.entered?.resolve();if(h.release)await h.release.promise;
  return{status:h.status??r.status,json:async()=>{if(h.badJSON)throw Error('CONTROLLED_BAD_JSON');return data;}};
}
const app=mountPairingWorkbench({document:doc,baseURL:base,fetchImpl:observed,storage,cryptoImpl:webcrypto,pairingOptions:{raf:f=>{const id=++serial;rafs.set(id,f);return id;},cancelRaf:id=>rafs.delete(id),clock:()=>paintClock}});
const paints=()=>el('pv-screen').paint.filter(x=>x.startsWith('SYNTHETIC FRAME')).length;
async function login(who){el('account').value=who;el('password').value=password(who);await el('login').emit('click');assert.equal(app.state().account,who);}
async function select(p=p1){await el('pv-refresh').emit('click');el('pv-pairs').value=p;await el('pv-pairs').emit('change');assert.equal(app.pairingView().state().selected_pair,p);}
async function play(p=p1){await select(p);await el('pv-replay').emit('click');assert.equal(rafs.size,1);}
async function tick(){paintClock+=250;const [id,f]=[...rafs.entries()][0];rafs.delete(id);await f();}
function cleared(){const s=app.state(),v=app.pairingView().state();return !s.connected&&s.account===null&&s.directory===null&&s.preview===null&&s.inbox.length===0&&s.softwareState===null&&s.text===''&&s.entry_id===''&&v.server_state===null&&v.selected_pair===''&&el('pv-code').value===''&&el('pv-pairs').children.length===1&&el('pv-target').children.length===1&&rafs.size===0&&['pv-play','pv-refresh','pv-accept','pv-create'].every(x=>el(x).disabled);}
function arm(name,match,extra={}){hook={name,match,...extra};return hook;}

await login('FIC-U-B');await play();await tick();ck('PREFLIGHT_CURRENT_BOUND_FRAME',paints()===1);el('pv-code').value='FIC-PRIVATE-OLD';await control({op:'advance-clock',seconds:601});await tick();ck('P2_REAL_SESSION_EXPIRY_CLEARS_ALL_PRIVATE_STATE',cleared());await login('FIC-U-B');ck('P2_REAUTH_DOES_NOT_AUTO_RESTORE_SELECTION',app.state().connected&&app.pairingView().state().selected_pair===''&&rafs.size===0);
await play();el('pv-code').value='FIC-PRIVATE-OLD';await control({op:'drop-owner',account:'FIC-U-B'});await tick();ck('P2_REAL_QUALIFICATION_REVOCATION_FAILS_CLOSED',cleared());await control({op:'restore-owner',account:'FIC-U-B'});await login('FIC-U-B');await a.login('FIC-U-A',password('FIC-U-A'));

for(const who of ['FIC-U-A','FIC-U-B']){
  await login('FIC-U-B');await select();const h=arm('late-old-401-'+who,p=>p==='/api/pairing-video/state',{status:401,entered:defer(),release:defer()}),pending=el('pv-refresh').emit('click');await h.entered.promise;await login(who);const status=el('status').textContent;h.release.resolve();await pending;ck('P2_LATE_OLD_401_CANNOT_LOGOUT_'+who,app.state().connected&&app.state().account===who&&el('status').textContent===status&&app.pairingView().state().server_state===null);
}
await login('FIC-U-B');const q=arm('late-old-qualification-403',p=>p==='/api/pairing-video/state',{status:403,change:d=>{d.error='SYSTEM_DEVICE_QUALIFICATION_REQUIRED';},entered:defer(),release:defer()}),late=el('pv-refresh').emit('click');await q.entered.promise;await login('FIC-U-A');q.release.resolve();await late;ck('P2_LATE_OLD_QUALIFICATION_403_IGNORED_AFTER_SWITCH',app.state().connected&&app.state().account==='FIC-U-A');
arm('401-malformed-json',p=>p==='/api/pairing-video/state',{status:401,badJSON:true});await el('pv-refresh').emit('click');ck('P2_401_STATUS_FAILS_CLOSED_WITHOUT_JSON',cleared());

await login('FIC-U-A');await el('pv-refresh').emit('click');el('pv-target').value='FIC-U-B';await el('pv-target').emit('change');arm('401-after-actual-invite-commit',(_,body)=>body?.op==='pair.begin',{status:401});const beforeBegin=commandCount('pair.begin');await el('pv-create').emit('click');ck('P2_MUTATION_401_CLEARS_VIEW_BUT_PRESERVES_PENDING',cleared()&&storage.length===1&&commandCount('pair.begin')===beforeBegin+1);await login('FIC-U-A');ck('P2_SAME_OWNER_REAUTH_RESTORES_PENDING_BARRIER',app.state().pending.length===1&&el('pv-create').disabled);await assert.rejects(app.client.pairingVideoCommand('pair.begin',{target_account:'FIC-U-B'}),/QUERY_PENDING/);ck('P2_PENDING_NO_AUTOMATIC_RESEND',commandCount('pair.begin')===beforeBegin+1);const hist=await app.client.queryPending(app.state().pending[0].request_id);ck('P2_QUERY_HISTORY_ONLY_NO_SECRET_RESTORE',hist.historical_receipt_only&&!hist.result.invite_code&&app.state().pending.length===0&&el('pv-code').value===''&&rafs.size===0);

await login('FIC-U-B');for(const field of ['pair_id','repository_epoch']){
  await select();arm('wrong-open-'+field,(_,body)=>body?.op==='video.open',{change:d=>{if(field==='pair_id')d.result.pair_id=p2;else d.repository_epoch='FIC-PV-REPO-WRONG';}});const beforeFrames=frameCount();await el('pv-replay').emit('click');ck('P3_WRONG_OPEN_'+field+'_NO_FRAME_OR_PLAYBACK',app.state().connected&&rafs.size===0&&frameCount()===beforeFrames&&app.pairingView().state().selected_pair==='');
}
for(const field of ['pair_id','repository_epoch','second']){
  await play();const painted=paints();arm('wrong-frame-'+field,p=>p==='/api/pairing-video/frame',{change:d=>{d[field]=field==='pair_id'?p2:field==='repository_epoch'?'FIC-PV-REPO-WRONG':-1;}});await tick();ck('P3_WRONG_FRAME_'+field+'_NEVER_PAINTED',app.state().connected&&paints()===painted&&rafs.size===0&&app.pairingView().state().selected_pair==='');
}
await play();let h=arm('late-frame-pair-change',p=>p==='/api/pairing-video/frame',{entered:defer(),release:defer()}),read=tick();await h.entered.promise;const n=paints();el('pv-pairs').value=p2;await el('pv-pairs').emit('change');h.release.resolve();await read;ck('P3_LATE_FRAME_IGNORED_AFTER_SELECTED_PAIR_CHANGE',paints()===n&&rafs.size===0&&app.pairingView().state().selected_pair===p2);
await select();h=arm('late-open-pair-change',(_,body)=>body?.op==='video.open',{entered:defer(),release:defer()});read=el('pv-replay').emit('click');await h.entered.promise;el('pv-pairs').value=p2;await el('pv-pairs').emit('change');h.release.resolve();await read;ck('P3_LATE_OPEN_CANNOT_PLAY_AS_NEW_SELECTION',rafs.size===0&&app.pairingView().state().selected_pair===p2);
await play();h=arm('late-frame-code-option-change',p=>p==='/api/pairing-video/frame',{entered:defer(),release:defer()});read=tick();await h.entered.promise;const paintsBeforeOption=paints();el('pv-code').value='FIC-NEW-INPUT';await el('pv-code').emit('input');h.release.resolve();await read;ck('P3_LATE_FRAME_IGNORED_AFTER_INPUT_CHANGE',paints()===paintsBeforeOption&&rafs.size===0);
await play();h=arm('late-frame-account-change',p=>p==='/api/pairing-video/frame',{entered:defer(),release:defer()});read=tick();await h.entered.promise;await login('FIC-U-A');const paintsAfterSwitch=paints();h.release.resolve();await read;ck('P3_LATE_FRAME_IGNORED_AFTER_ACCOUNT_CHANGE',paints()===paintsAfterSwitch&&app.state().account==='FIC-U-A'&&app.pairingView().state().selected_pair==='');

await login('FIC-U-B');await play();h=arm('late-frame-repository-capability-change',p=>p==='/api/pairing-video/frame',{entered:defer(),release:defer()});read=tick();await h.entered.promise;arm('changed-repository-capability',p=>p==='/api/contacts',{change:d=>{d.pairing_video_fixture.repository_epoch='FIC-PV-REPO-CHANGED';}});await app.client.refresh();const paintedBeforeEpoch=paints();h.release.resolve();await read;ck('P3_CAPABILITY_EPOCH_CHANGE_CLEARS_OLD_VIEW',app.state().connected&&app.pairingView().state().server_state===null&&app.pairingView().state().selected_pair===''&&paints()===paintedBeforeEpoch&&rafs.size===0);await app.client.refresh();
await select();h=arm('late-open-same-owner-reauth',(_,body)=>body?.op==='video.open',{entered:defer(),release:defer()});read=el('pv-replay').emit('click');await h.entered.promise;await login('FIC-U-B');h.release.resolve();await read;ck('P2_P3_LATE_OPEN_AFTER_REAUTH_STAYS_PENDING_NO_PLAY',app.state().pending.length===1&&rafs.size===0&&app.pairingView().state().selected_pair==='');await app.client.queryPending(app.state().pending[0].request_id);ck('P3_HISTORICAL_OPEN_HAS_NO_ACTIVATABLE_HANDLE',app.state().pending.length===0&&!app.state().lastResult.result.handle&&rafs.size===0);

await play();await a.pairingVideoCommand('pair.revoke',{pair_id:p1});await tick();ck('P2_ORDINARY_RESOURCE_403_DOES_NOT_LOGOUT_ACCOUNT',app.state().connected&&app.state().account==='FIC-U-B'&&app.pairingView().state().selected_pair===''&&rafs.size===0);
ck('PENDING_STORAGE_HAS_NO_TOKENS_CODES_HANDLES',[...storage.m.values()].every(x=>!x.includes('Bearer ')&&!x.includes('PASSWORD')&&!x.includes('FICPAIR1:')&&!x.includes('FIC-PV-H-')));
app.pairingView().destroy();await app.client.logout();await a.logout();await b.logout();
// Exercise the view's own binding checks independently of the SDK checks above.
for(const layer of ['open','frame'])for(const field of ['pair_id','repository_epoch']){
  const d=new Doc(Object.keys(doc.nodes)),frames=new Map(),epoch='FIC-VIEW-EXPECTED-EPOCH';
  const fake={subscribe(fn){fn({connected:true,account:'FIC-U-B',subject_version:1,busy:false,pending:[],directory:{pairing_video_fixture:{fixture_only:true,durability_accepted:false,repository_epoch:epoch}}});return()=>{};},async readPairingVideoState(){return{targets:[],pairs:[{pair_id:p1,stage:'READY_TO_REWATCH'}]};},async pairingVideoCommand(){return{handle:'FIC-PV-H-'+'1'.repeat(32),pair_id:layer==='open'&&field==='pair_id'?p2:p1,repository_epoch:layer==='open'&&field==='repository_epoch'?'FIC-WRONG':epoch};},async pairingVideoFrame(){return{pair_id:field==='pair_id'?p2:p1,repository_epoch:field==='repository_epoch'?'FIC-WRONG':epoch,second:0,duration:12};}};
  const view=mountPairingView({document:d,client:fake,raf:f=>{frames.set(1,f);return 1;},cancelRaf:id=>frames.delete(id),clock:()=>0});await view.refresh();d.getElementById('pv-pairs').value=p1;await d.getElementById('pv-pairs').emit('change');await d.getElementById('pv-replay').emit('click');
  if(layer==='frame'){const tick=frames.get(1);frames.delete(1);await tick();}
  ck('P3_VIEW_ONLY_WRONG_'+layer+'_'+field,view.state().selected_pair===''&&frames.size===0&&!d.getElementById('pv-screen').paint.some(x=>x.startsWith('SYNTHETIC FRAME')));view.destroy();
}
lines.close();process.stdout.write(JSON.stringify({final:{result:'PASS',checks,actual_HTTP:rows.length,HTTP:rows,controller_only_model_checks:4,controlled_response_faults:faults,native_browser:false,actual_camera:false,evidence_level:'CONTROLLED_MINIMUM_DOM_PLUS_REAL_HTTP_REAL_EXPIRY_REAL_QUALIFICATION_REVOKE',server_wrong_resource_observed:false}})+'\n');
