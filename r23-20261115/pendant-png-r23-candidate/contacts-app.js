import {createContactClient} from './contacts-client.js';
export function mountContactApp({document=globalThis.document,baseURL=globalThis.location?.origin,fetchImpl=globalThis.fetch,storage=globalThis.localStorage,cryptoImpl=globalThis.crypto,onState=()=>{}}={}){
  const el=id=>document.getElementById(id);let latest=null;
  const report=e=>{if(!/^STALE_/.test(e.message))el('status').textContent=e.message||String(e);};
  const client=createContactClient({baseURL,fetchImpl,storage,cryptoImpl,onChange:render});
  function render(s){
    latest=s;const locked=!s.connected||s.busy||s.pending.length>0;el('status').textContent=s.error||(!s.connected?'尚未登录':s.pending.length?'结果未知：只查询原请求':s.busy?'正在处理当前主体请求':s.account+' · 本机合成会话');
    for(const id of ['prepare','refresh','inbox'])el(id).disabled=!s.connected||s.busy;
    el('contact').disabled=!s.connected;el('text').disabled=!s.connected;el('preview').disabled=locked||!s.entry_id||!s.text.trim();el('confirm').disabled=locked||!s.preview;el('cancel').disabled=locked||!s.preview;
    const options=JSON.stringify(s.directory?.contacts||[]);if(el('contact').dataset.options!==options){el('contact').replaceChildren();const first=document.createElement('option');first.value='';first.textContent='请明确选择联系人';el('contact').append(first);for(const c of s.directory?.contacts||[]){const o=document.createElement('option');o.value=c.entry_id;o.textContent=c.display_label+' · '+c.policy_decision;el('contact').append(o);}el('contact').dataset.options=options;}
    el('contact').value=s.entry_id;el('text').value=s.text;el('directory-note').textContent=s.directory?'目录修订 '+s.directory.directory_revision+' · '+(s.directory.runtime_ready?'A/B 合成运行状态已准备':'请分别准备 A/B 合成运行状态')+' · 目录展示不等于发信许可':'目录不是发信授权，服务端会再次检查。';
    el('preview-empty').hidden=!!s.preview;el('preview-body').hidden=!s.preview;
    if(s.preview){const p=s.preview;el('recipient').textContent=p.recipient_label+' / '+p.recipient_account+' / '+p.recipient_device;el('full-text').textContent=p.text;el('content-sha').textContent=p.text_sha256;el('expires').textContent=new Date(p.expires_at*1000).toISOString();el('proposal').textContent=p.proposal_id;}
    else{for(const id of ['recipient','full-text','content-sha','expires','proposal'])el(id).textContent='';}
    el('result').textContent=s.lastResult?JSON.stringify(s.lastResult,null,2):'尚无请求';el('messages').replaceChildren();
    if(!s.inbox.length)el('messages').textContent='当前账户暂无可读的已提交消息。';else for(const m of s.inbox){const box=document.createElement('article');box.className='message';const meta=document.createElement('small');meta.textContent=m.sender_account+' → '+m.recipient_account+' · '+m.message_id;const p=document.createElement('p');p.textContent=m.text;box.append(meta,p);el('messages').append(box);}
    el('pending').replaceChildren();for(const p of s.pending){const b=document.createElement('button');b.className='secondary';b.textContent=p.invalid?'请求日志不可用，已禁止提交':'查询原请求 '+p.request_id;b.disabled=!!p.invalid;b.addEventListener('click',()=>client.queryPending(p.request_id).catch(report));el('pending').append(b);}
    onState(s);
  }
  el('account').addEventListener('change',()=>{el('password').value='FIC-PASSWORD-'+el('account').value.at(-1)+'-ONLY-LOCAL-EXPERIMENT';return client.logout().catch(report);});
  el('login').addEventListener('click',()=>client.login(el('account').value,el('password').value).catch(report));el('logout').addEventListener('click',()=>client.logout().catch(report));el('prepare').addEventListener('click',()=>client.prepareRuntime().catch(report));el('refresh').addEventListener('click',()=>client.refresh().catch(report));
  const edit=()=>client.edit(el('contact').value,el('text').value).catch(report);el('contact').addEventListener('change',edit);el('text').addEventListener('input',edit);el('preview').addEventListener('click',()=>client.preview().catch(report));el('confirm').addEventListener('click',()=>client.confirm().catch(report));el('cancel').addEventListener('click',()=>client.cancel().catch(report));el('inbox').addEventListener('click',()=>client.readInbox().catch(report));
  render(client.state());return {client,state:()=>latest};
}
if(typeof window!=='undefined'&&typeof document!=='undefined'&&document.body?.dataset.contactAuto!=='off')mountContactApp();
