import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {createContactClient} from './contacts-client.js';
import {mountPairingWorkbench} from './pairing-workbench-app.js';
const base=process.argv[2];if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw Error('OWN_LOOPBACK_ONLY');
const rows=[],checks=[];const ck=(name,passed)=>{checks.push({name,passed:!!passed});assert.ok(passed,name);};
const defer=()=>{let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve};};
async function realFetch(url,options={}){const body=options.body?JSON.parse(options.body):null,r=await fetch(url,options);rows.push({method:options.method||'GET',path:new URL(url).pathname,status:r.status,op:body?.op||null});return r;}
class Storage{constructor(){this.m=new Map();}get length(){return this.m.size;}key(i){return [...this.m.keys()][i]??null;}getItem(k){return this.m.get(k)??null;}setItem(k,v){this.m.set(k,String(v));}removeItem(k){this.m.delete(k);}}
class El{
  constructor(tag='div'){this.tagName=tag.toUpperCase();this.value='';this.disabled=false;this.hidden=false;this.checked=false;this.dataset={};this.children=[];this.listeners=new Map();this._text='';this.width=640;this.height=300;this.paint=[];}
  set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  append(...items){this.children.push(...items);}appendChild(item){this.children.push(item);}replaceChildren(...items){this.children=items;this._text='';}
  addEventListener(type,fn){const handlers=this.listeners.get(type)||[];handlers.push(fn);this.listeners.set(type,handlers);}removeEventListener(type,fn){this.listeners.set(type,(this.listeners.get(type)||[]).filter(x=>x!==fn));}
  async emit(type){for(const fn of [...(this.listeners.get(type)||[])])await fn({target:this,preventDefault(){}});}
  getContext(){return{fillRect(){},fillText:text=>this.paint.push(text)};}
}
class Doc{constructor(ids){this.nodes=Object.fromEntries(ids.map(x=>[x,new El()]));}getElementById(id){assert.ok(this.nodes[id],id);return this.nodes[id];}createElement(tag){return new El(tag);}}
const password=account=>'FIC-PASSWORD-'+account.at(-1)+'-ONLY-LOCAL-EXPERIMENT';
const count=op=>rows.filter(x=>x.op===op).length,frameCount=()=>rows.filter(x=>x.path==='/api/pairing-video/frame').length;
const htmlR=await realFetch(base+'/pairing-workbench'),html=await htmlR.text();ck('ACTUAL_INTERFACE_FIXTURE_ENTRY',htmlR.status===200&&html.includes('SQLite 候选仓储')&&html.includes('A08 SQLite'));
for(const path of ['/pairing-workbench-app.js','/pairing-view.mjs']){const r=await realFetch(base+path);await r.arrayBuffer();ck('ACTUAL_ASSET_'+path,r.status===200);}
const doc=new Doc([...html.matchAll(/id="([^"]+)"/g)].map(x=>x[1])),el=id=>doc.getElementById(id),storage=new Storage();el('account').value='FIC-U-A';el('password').value=password('FIC-U-A');el('recording-id').value='FIC-NOT-USED';
let rafSerial=0;const frames=new Map(),clock=[0],raf=fn=>{const id=++rafSerial;frames.set(id,fn);return id;},cancelRaf=id=>frames.delete(id);
const scanGate=defer();let scans=0,scanStops=0;
let holdState=null,holdBegin=null,holdFrame=null;
async function observedFetch(url,options={}){
  const r=await realFetch(url,options),path=new URL(url).pathname,body=options.body?JSON.parse(options.body):null;
  let holder=null;
  if(path==='/api/pairing-video/state'&&holdState){holder=holdState;holdState=null;}
  if(body?.op==='pair.begin'&&holdBegin){holder=holdBegin;holdBegin=null;}
  if(path==='/api/pairing-video/frame'&&holdFrame){holder=holdFrame;holdFrame=null;}
  if(holder){const value=await r.json();holder.entered.resolve();return{status:r.status,json:async()=>{await holder.release.promise;return value;}};}
  return r;
}
const app=mountPairingWorkbench({document:doc,baseURL:base,fetchImpl:observedFetch,storage,cryptoImpl:webcrypto,pairingOptions:{raf,cancelRaf,clock:()=>clock[0],scanner:()=>{scans++;return scanGate.promise;}}});
async function loginAs(account){el('account').value=account;await el('account').emit('change');await el('login').emit('click');assert.equal(app.state().account,account);}
await el('login').emit('click');await el('pv-refresh').emit('click');el('pv-target').value='FIC-U-B';await el('pv-target').emit('change');await el('pv-create').emit('click');const invite=el('pv-code').value;ck('SERVER_SCOPED_INVITE_NOT_LOCAL_SIGNIN',/^FICPAIR1:[a-f0-9]{32}$/.test(invite)&&count('pair.begin')===1);
await loginAs('FIC-U-B');ck('SUBJECT_SWITCH_CLEARS_PRIVATE_CODE_AND_VIEW',el('pv-code').value===''&&app.pairingView().state().selected_pair===''&&frames.size===0);await el('pv-refresh').emit('click');el('pv-code').value=invite;await el('pv-code').emit('input');await el('pv-accept').emit('click');const pair=app.pairingView().state().selected_pair;ck('APP_PAIR_THEN_EXPLICIT_CHOICE',pair.startsWith('FIC-PV-PAIR-')&&count('video.open')===0&&frameCount()===0);await el('pv-skip').emit('click');ck('SKIP_DOES_NOT_OPEN_OR_READ_VIDEO',count('video.open')===0&&frameCount()===0&&el('pv-notice').textContent.includes('跳过'));
await el('pv-close-view').emit('click');ck('CHILD_CLOSE_KEEPS_AUTHENTICATED_PARENT',app.state().connected&&app.pairingView()===null);await el('pv-open-view').emit('click');await el('pv-refresh').emit('click');el('pv-pairs').value=pair;await el('pv-pairs').emit('change');await el('pv-replay').emit('click');ck('LATER_EXPLICIT_REWATCH_CURRENT_PAIR',frames.size===1&&count('video.open')===1);const first=[...frames.entries()][0];frames.delete(first[0]);await first[1]();ck('SERVER_AUTHORIZED_SYNTHETIC_FRAME',frameCount()===1&&el('pv-screen').paint.at(-1).includes('SYNTHETIC FRAME'));
const childIds=[...doc.nodes?Object.keys(doc.nodes):[]].filter(id=>id.startsWith('pv-')&&!['pv-open-view','pv-close-view'].includes(id));
const retained=childIds.flatMap(id=>[...el(id).listeners.values()].flat()),queued=[...frames.values()];ck('ONE_CHILD_HANDLER_SET',retained.length===11);await el('pv-close-view').emit('click');const commandsAfterClose=rows.length,closedNotice=el('pv-notice').textContent;
for(const callback of retained)await callback();for(const callback of queued)await callback();for(const id of childIds)await el(id).emit('click');ck('DESTROY_REMOVES_LISTENERS_AND_SAVED_CALLBACKS_INERT',childIds.every(id=>[...el(id).listeners.values()].every(x=>x.length===0))&&rows.length===commandsAfterClose&&scans===0&&el('pv-notice').textContent===closedNotice&&frames.size===0);
await el('pv-open-view').emit('click');const beforeRefresh=rows.filter(x=>x.path==='/api/pairing-video/state').length;await el('pv-refresh').emit('click');ck('REMOUNT_ONE_CLICK_ONE_HTTP_READ',rows.filter(x=>x.path==='/api/pairing-video/state').length===beforeRefresh+1);
const scan=el('pv-scan').emit('click');assert.equal(scans,1);await el('pv-close-view').emit('click');const scanNotice=el('pv-notice').textContent;scanGate.resolve({code:invite,stop(){scanStops++;}});await scan;ck('LATE_INJECTED_SCANNER_RESULT_STOPPED_AND_IGNORED',scanStops===1&&el('pv-code').value===''&&el('pv-notice').textContent===scanNotice);
await el('pv-open-view').emit('click');holdState={entered:defer(),release:defer()};const pendingState=holdState,read=el('pv-refresh').emit('click');await pendingState.entered.promise;await loginAs('FIC-U-A');pendingState.release.resolve();await read;ck('LATE_B_STATE_NOT_APPLIED_AS_A',app.pairingView().state().server_state===null&&el('pv-code').value===''&&app.state().account==='FIC-U-A');
await el('pv-refresh').emit('click');el('pv-target').value='FIC-U-B';await el('pv-target').emit('change');holdBegin={entered:defer(),release:defer()};const delayedBegin=holdBegin,begin=el('pv-create').emit('click');await delayedBegin.entered.promise;await el('pv-close-view').emit('click');delayedBegin.release.resolve();await begin;ck('LATE_BEGIN_AFTER_DESTROY_CANNOT_REFILL_CODE',el('pv-code').value===''&&app.state().account==='FIC-U-A'&&app.pairingView()===null);
await el('pv-open-view').emit('click');await loginAs('FIC-U-B');await el('pv-refresh').emit('click');el('pv-pairs').value=pair;await el('pv-pairs').emit('change');await el('pv-replay').emit('click');holdFrame={entered:defer(),release:defer()};const delayedFrame=holdFrame,next=[...frames.entries()][0];frames.delete(next[0]);const frameRead=next[1]();await delayedFrame.entered.promise;await loginAs('FIC-U-A');const paintsAfterSwitch=el('pv-screen').paint.length;delayedFrame.release.resolve();await frameRead;ck('LATE_FRAME_AFTER_SUBJECT_CHANGE_NOT_PAINTED',el('pv-screen').paint.length===paintsAfterSwitch&&frames.size===0&&app.pairingView().state().selected_pair==='');

const otherStorage=new Storage(),a=createContactClient({baseURL:base,fetchImpl:realFetch,storage:new Storage(),cryptoImpl:webcrypto});await a.login('FIC-U-A',password('FIC-U-A'));const ownInvite=(await a.pairingVideoCommand('pair.begin',{target_account:'FIC-U-B'})).invite_code;
let drop=false;async function lostFetch(url,options={}){const r=await realFetch(url,options),b=options.body?JSON.parse(options.body):null;if(drop&&b?.op==='pair.accept'){drop=false;await r.arrayBuffer();return new Response(JSON.stringify({error:'FIC_ACK_DROPPED_AFTER_ACTUAL_MEMORY_COMMIT'}),{status:503});}return r;}
const b=createContactClient({baseURL:base,fetchImpl:lostFetch,storage:otherStorage,cryptoImpl:webcrypto});await b.login('FIC-U-B',password('FIC-U-B'));drop=true;const accepts=count('pair.accept');await assert.rejects(b.pairingVideoCommand('pair.accept',{code:ownInvite}),/QUERY_PENDING/);ck('UNKNOWN_ACCEPT_KEEPS_ORIGINAL_JOURNAL',b.state().pending.length===1&&count('pair.accept')===accepts+1);await assert.rejects(b.pairingVideoCommand('pair.accept',{code:ownInvite}),/QUERY_PENDING/);const opens=count('video.open'),history=await b.queryPending(b.state().pending[0].request_id);ck('ORIGINAL_QUERY_CORRECT_DOMAIN_NO_RESEND_OR_AUTOPLAY',history.historical_receipt_only&&history.result.code==='PAIR_CREATED_FIXTURE'&&b.state().pending.length===0&&count('pair.accept')===accepts+1&&count('video.open')===opens);
const another=history.result.pair_id;await b.pairingVideoCommand('video.choose',{pair_id:another,choice:'SKIP'});const opened=await b.pairingVideoCommand('video.open',{pair_id:another});await b.pairingVideoFrame(opened.handle,0);await a.pairingVideoCommand('pair.revoke',{pair_id:another});await assert.rejects(b.pairingVideoFrame(opened.handle,0),/PAIRING_VIDEO_NOT_AVAILABLE/);ck('REVOKE_CHECKED_ON_CURRENT_FRAME',true);

const sha=async raw=>Array.from(new Uint8Array(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))),x=>x.toString(16).padStart(2,'0')).join('');
for(const account of ['FIC-U-B','FIC-U-A']){
  const hashGate=defer(),entered=defer();let hold=false;
  const race=createContactClient({baseURL:base,fetchImpl:realFetch,storage:new Storage(),cryptoImpl:webcrypto,hashHook:async raw=>{if(hold){hold=false;entered.resolve();await hashGate.promise;}return sha(raw);}});await race.login('FIC-U-A',password('FIC-U-A'));hold=true;const before=count('pair.begin'),request=race.pairingVideoCommand('pair.begin',{target_account:'FIC-U-B'});await entered.promise;await race.login(account,password(account));hashGate.resolve();await assert.rejects(request,/STALE/);ck('CAPTURE_BEFORE_HASH_'+account,count('pair.begin')===before&&race.state().account===account);await race.logout();
}
ck('NO_CODES_HANDLES_OR_CREDENTIALS_IN_PENDING_STORAGE',[...storage.m.values(),...otherStorage.m.values()].every(v=>!v.includes('PASSWORD')&&!v.includes('Bearer ')&&!v.includes('FICPAIR1:')&&!v.includes('FIC-PV-H-')));
app.pairingView()?.destroy();await app.client.logout();await a.logout();await b.logout();
process.stdout.write(JSON.stringify({all_pass:true,checks,actual_HTTP:rows.length,HTTP:rows,evidence_level:'CONTROLLED_MINIMUM_DOM_PLUS_REAL_LOOPBACK_HTTP',native_browser:false,actual_camera:false,A08_SQLite_executed:true,video_repository:'A08_SQLITE_ADAPTER_CANDIDATE',video_durability_accepted:false,fault_levels:'controlled decoded response holds, client ACK substitute after real commit, async hash gate, injected scanner double'}));
