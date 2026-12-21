import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {createContactClient} from './contacts-client.js';
import {mountContactApp} from './contacts-app.js';
const base=process.argv[2];if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw Error('OWN_LOOPBACK_ONLY');
const rows=[],checks=[];const check=(id,ok)=>{checks.push({id,passed:!!ok});assert.ok(ok,id);};
async function realFetch(url,options={}){const body=options.body?JSON.parse(options.body):null;const r=await fetch(url,options);rows.push({method:options.method||'GET',path:new URL(url).pathname,status:r.status,op:body?.op||null});return r;}
class Storage{constructor(){this.m=new Map();this.block=false;}get length(){return this.m.size;}key(i){return [...this.m.keys()][i]??null;}getItem(k){return this.m.get(k)??null;}setItem(k,v){if(this.block)throw Error('FIC_STORAGE_QUOTA');this.m.set(k,String(v));}removeItem(k){this.m.delete(k);}}
class El{constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.listeners={};this.dataset={};this.value='';this.disabled=false;this.hidden=false;this._text='';}set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}append(...x){this.children.push(...x);}replaceChildren(...x){this.children=x;this._text='';}addEventListener(k,fn){(this.listeners[k]??=[]).push(fn);}async emit(k){for(const fn of this.listeners[k]||[])await fn({target:this,preventDefault(){}});}}
class Doc{constructor(ids){this.nodes=Object.fromEntries(ids.map(id=>[id,new El()]));}getElementById(id){assert.ok(this.nodes[id],id);return this.nodes[id];}createElement(tag){return new El(tag);}}
const pwd=a=>'FIC-PASSWORD-'+a.at(-1)+'-ONLY-LOCAL-EXPERIMENT';
const commandCount=op=>rows.filter(r=>r.path==='/api/contact-messages/commands'&&(!op||r.op===op)).length;
const sha=async raw=>Array.from(new Uint8Array(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))),x=>x.toString(16).padStart(2,'0')).join('');
const htmlR=await realFetch(base+'/contacts');const html=await htmlR.text();check('UI_ENTRY_ACTUALLY_SERVED',htmlR.status===200&&html.includes('只存入本机合成库'));
for(const path of ['/contacts-client.js','/contacts-app.js','/contacts-style.css']){const r=await realFetch(base+path);await r.arrayBuffer();check('UI_ASSET_'+path,r.status===200);}
const ids=[...html.matchAll(/id="([^"]+)"/g)].map(x=>x[1]),doc=new Doc(ids),el=id=>doc.getElementById(id),storage=new Storage();
el('account').value='FIC-U-A';el('password').value=pwd('FIC-U-A');const app=mountContactApp({document:doc,baseURL:base,fetchImpl:realFetch,storage,cryptoImpl:webcrypto});
await el('login').emit('click');check('DOM_LOGINS_REAL_A',app.state().account==='FIC-U-A');
if(process.argv.includes('--bootstrap')){
  await el('prepare').emit('click');check('DOM_PREPARES_OWN_A_WITH_EXPLICIT_VIRTUAL_BUTTON',app.state().lastResult?.code==='FIC_RUNTIME_PREPARED');
  el('account').value='FIC-U-B';await el('account').emit('change');await el('login').emit('click');await el('prepare').emit('click');check('DOM_PREPARES_OWN_B_WITH_EXPLICIT_VIRTUAL_BUTTON',app.state().lastResult?.code==='FIC_RUNTIME_PREPARED');
  el('account').value='FIC-U-A';await el('account').emit('change');await el('login').emit('click');
}
el('contact').value='FIC-CONTACT-A-B';await el('contact').emit('change');el('text').value='FIC DOM 全文 <img src=x>\n第二行';await el('text').emit('input');
await el('preview').emit('click');check('DOM_COMPLETE_AUTHORITATIVE_PREVIEW',el('full-text').textContent===el('text').value&&el('recipient').textContent.includes('FIC-U-B')&&!el('confirm').disabled);
el('text').value='FIC DOM edited exact text';const editPromise=el('text').emit('input');check('DOM_EDIT_SYNCHRONOUSLY_CLOSES_OLD_CONFIRM',el('confirm').disabled&&app.state().preview===null);await editPromise;
await el('preview').emit('click');await el('confirm').emit('click');check('DOM_EXPLICIT_REAL_COMMIT',app.state().lastResult?.code==='CONTACT_MESSAGE_COMMITTED_LOCAL');
el('account').value='FIC-U-B';await el('account').emit('change');check('DOM_ACCOUNT_SELECTION_CLEARS_OLD_SUBJECT',!app.state().connected&&app.state().preview===null&&el('confirm').disabled);await el('login').emit('click');await el('inbox').emit('click');check('DOM_REAL_B_OWNS_READ_TEXT',app.state().account==='FIC-U-B'&&app.state().inbox.some(x=>x.text==='FIC DOM edited exact text'&&x.recipient_account==='FIC-U-B'));
check('PENDING_STORAGE_HAS_NO_PASSWORD_TOKEN_OR_TEXT',[...storage.m.values()].every(x=>!x.includes('PASSWORD')&&!x.includes('Bearer ')&&!x.includes('FIC DOM edited')));

let hold=false,enteredResolve,releaseResolve;let entered=new Promise(r=>enteredResolve=r),release=new Promise(r=>releaseResolve=r);
const raceStorage=new Storage();const race=createContactClient({baseURL:base,fetchImpl:realFetch,storage:raceStorage,cryptoImpl:webcrypto,hashHook:async raw=>{if(hold){hold=false;enteredResolve();await release;}return sha(raw);}});
await race.login('FIC-U-A',pwd('FIC-U-A'));await race.edit('FIC-CONTACT-A-B','FIC capture before hash');hold=true;const before=commandCount('message.preview');const delayed=race.preview();await entered;await race.login('FIC-U-B',pwd('FIC-U-B'));releaseResolve();await assert.rejects(delayed,/STALE/);check('CAPTURE_BEFORE_ASYNC_HASH_NO_WRONG_SUBJECT_POST',commandCount('message.preview')===before&&race.state().account==='FIC-U-B'&&race.state().preview===null);

let inflightHold=false,emittedResolve,replyResolve;const emitted=new Promise(r=>emittedResolve=r),replyGate=new Promise(r=>replyResolve=r);const inflightStorage=new Storage();
async function delayedFetch(url,options={}){const r=await realFetch(url,options);const b=options.body?JSON.parse(options.body):null;if(inflightHold&&b?.op==='message.confirm.synthetic'){inflightHold=false;emittedResolve();await replyGate;}return r;}
const inflight=createContactClient({baseURL:base,fetchImpl:delayedFetch,storage:inflightStorage,cryptoImpl:webcrypto});await inflight.login('FIC-U-A',pwd('FIC-U-A'));await inflight.edit('FIC-CONTACT-A-B','FIC inflight A remains A');await inflight.preview();inflightHold=true;const inCall=inflight.confirm();await emitted;await inflight.login('FIC-U-B',pwd('FIC-U-B'));replyResolve();await assert.rejects(inCall,/STALE/);check('INFLIGHT_A_RESULT_NOT_SHOWN_AS_B',inflight.state().account==='FIC-U-B'&&inflight.state().lastResult===null&&inflight.state().preview===null);
await inflight.login('FIC-U-A',pwd('FIC-U-A'));const ownPending=inflight.state().pending;check('INFLIGHT_ORIGINAL_PENDING_STAYS_OWNED_A',ownPending.length===1&&ownPending[0].owner==='FIC-U-A');const q=await inflight.queryPending(ownPending[0].request_id);check('ACTUAL_QUERY_ORIGINAL_CLEARS_WITHOUT_RESEND',q.historical_receipt_only===true&&inflight.state().pending.length===0&&inflight.state().preview===null);

let lose=false;const lossStorage=new Storage();async function lossFetch(url,options={}){const r=await realFetch(url,options);const b=options.body?JSON.parse(options.body):null;if(lose&&b?.op==='message.confirm.synthetic'){lose=false;await r.arrayBuffer();return new Response(JSON.stringify({error:'FIC_CLIENT_RESPONSE_WITHHELD_AFTER_REAL_HTTP'}),{status:503,headers:{'Content-Type':'application/json'}});}return r;}
const loss=createContactClient({baseURL:base,fetchImpl:lossFetch,storage:lossStorage,cryptoImpl:webcrypto});await loss.login('FIC-U-A',pwd('FIC-U-A'));await loss.edit('FIC-CONTACT-A-B','FIC lost ACK original only');await loss.preview();lose=true;const sends=commandCount('message.confirm.synthetic');await assert.rejects(loss.confirm(),/QUERY_PENDING/);const pending=loss.state().pending;check('LOST_ACK_KEEPS_PENDING_AND_NO_AUTO_RESEND',pending.length===1&&commandCount('message.confirm.synthetic')===sends+1&&loss.state().preview===null);await assert.rejects(loss.preview(),/QUERY_PENDING/);const resolved=await loss.queryPending(pending[0].request_id);check('LOST_ACK_REAL_ORIGINAL_RECEIPT',resolved.result.code==='CONTACT_MESSAGE_COMMITTED_LOCAL'&&commandCount('message.confirm.synthetic')===sends+1);

const failStorage=new Storage(),fail=createContactClient({baseURL:base,fetchImpl:realFetch,storage:failStorage,cryptoImpl:webcrypto});await fail.login('FIC-U-A',pwd('FIC-U-A'));await fail.edit('FIC-CONTACT-A-B','FIC no storage no POST');failStorage.block=true;const count=commandCount('message.preview');await assert.rejects(fail.preview(),/STORAGE/);check('STORAGE_FAILURE_BEFORE_NETWORK',commandCount('message.preview')===count&&fail.state().preview===null);
await app.client.logout();await race.logout();await inflight.logout();await loss.logout();await fail.logout();
process.stdout.write(JSON.stringify({all_pass:true,checks,actual_HTTP:rows.length,HTTP:rows,native_browser:false,evidence_level:'MINIMUM_DOM_PLUS_REAL_LOOPBACK_HTTP',faults:'async checkpoint/response hold/client503/storage substitutes only; real server wire503 is separately tested in S10',external_messages_sent:false,A08:false}));
