// Actual owned HTTP + original controller in minimum DOM; credentials/tokens never recorded.
import vm from 'node:vm';import assert from 'node:assert/strict';
const [base,mode='happy']=process.argv.slice(2);assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const elements={},calls=[],checks=[];let held=false,release;const gate=new Promise(r=>release=r);
class E{constructor(id){this.id=id;this.value='';this.textContent='';this.children=[];this.disabled=false;}replaceChildren(){this.children=[];}append(x){this.children.push(x);}}
const document={getElementById:id=>elements[id]??=new E(id),createElement:()=>new E()};document.getElementById('account').value='FIC-U-A';
const context={document,JSON,console,fetch:async(path,opts)=>{const url=new URL(path,base);assert.equal(url.origin,base);const body=opts?.body?JSON.parse(opts.body):null;const response=await fetch(url,opts);calls.push({path,method:opts?.method||'GET',status:response.status,request_fields:body?Object.keys(body):[],account_id:body?.account_id,device_id:body?.device_id,active:body?.active});if(mode==='race'&&!held&&path==='/api/identity/login'){held=true;await gate;}return response;}};context.globalThis=context;vm.createContext(context);vm.runInContext(await(await fetch(base+'/identity-client.js')).text(),context);
const click=async id=>elements[id].onclick(),check=(name,ok)=>{assert.ok(ok,name);checks.push(name);},posts=()=>calls.filter(c=>c.method==='POST').length;
async function login(account='FIC-U-A'){elements.account.value=account;elements.password.value=account==='FIC-U-A'?'FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT':'FIC-PASSWORD-B-ONLY-LOCAL-EXPERIMENT';await click('login');}
if(mode==='race'){
 elements.password.value='FIC-PASSWORD-A-ONLY-LOCAL-EXPERIMENT';const pending=click('login');for(let i=0;i<200&&!held;i++)await new Promise(r=>setTimeout(r,10));assert.ok(held);
 elements.account.disabled=false;elements.account.value='FIC-U-B';elements.account.onchange();release();await pending;
 check('old login ACK cannot establish A session after selecting B',elements.devices.children.length===0&&elements.session.textContent===''&&vm.runInContext('token===null',context));check('stale login did not fetch private A state',!calls.some(c=>c.path==='/api/identity/me'));
 await login('FIC-U-B');check('fresh explicit login shows only B device',elements.devices.children.length===1&&elements.devices.children[0].textContent.includes('FIC-D-B')&&!elements.devices.children[0].textContent.includes('FIC-D-A'));
}else{
 await login();check('actual credential verification shows own device only',elements.devices.children.length===1&&elements.devices.children[0].textContent.includes('FIC-D-A')&&!elements.devices.children[0].textContent.includes('FIC-D-B'));check('raw password cleared and token not displayed',elements.password.value===''&&!Object.values(elements).some(e=>/[0-9a-f]{24}\.[A-Za-z0-9_-]{43}/.test(e.textContent)));
 await elements.devices.children[0].onclick();
 if(mode==='happy'){
  check('explicit revoke reflected in authoritative refreshed state',elements.devices.children[0].textContent.includes('已关闭')&&elements.devices.children[0].textContent.includes('修订 2'));
  await elements.devices.children[0].onclick();check('explicit reenable uses new revision',elements.devices.children[0].textContent.includes('已开启')&&elements.devices.children[0].textContent.includes('修订 3'));
  await click('logs');check('own audit is metadata without password/verifier',elements.audit.textContent.includes('DEVICE_ACCESS_POLICY')&&!elements.audit.textContent.includes('verifier_hash')&&!elements.audit.textContent.includes('FIC-PASSWORD'));
  check('retention comes from explicit server configuration',elements.retention.textContent.includes('14 天'));
  await click('logout');const count=calls.length;await click('refresh');check('logout clears state and disabled handler emits no request',elements.devices.children.length===0&&calls.length===count);
  elements.account.value='FIC-U-B';elements.account.onchange();await login('FIC-U-B');check('account switch requires explicit login and shows B only',elements.devices.children.length===1&&elements.devices.children[0].textContent.includes('FIC-D-B'));
 }else{
  check('policy ACK lost plus authoritative GET failure observed',calls.some(c=>c.path==='/api/identity/device-access'&&c.status===503)&&calls.at(-1).status===503&&elements.devices.children[0].disabled);
  const before=posts();elements.devices.children[0].disabled=false;await elements.devices.children[0].onclick();check('uncertain policy handler does not retry or reenable',posts()===before);
  await fetch(base+'/__fixture/recover');await click('refresh');check('recovery GET reveals revoked permission without mutation',posts()===before&&elements.devices.children[0].textContent.includes('已关闭'));
 }
}
check('identity console never sends a business message',!calls.some(c=>c.path==='/api/event'));
console.log(JSON.stringify({result:'PASS',mode,checks:checks.length,details:checks,calls,credentials_and_tokens_recorded:false,dom:'MINIMUM_SUBSTITUTE_NOT_BROWSER',transport:'ACTUAL_OWNED_LOOPBACK_HTTP',production:'NOT_ACCEPTED'}));
