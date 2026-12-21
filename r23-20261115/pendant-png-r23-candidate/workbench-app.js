import {mountContactApp} from './contacts-app.js';
export function mountWorkbench({document=globalThis.document,...options}={}){
  const el=id=>document.getElementById(id);let snapshot=null;
  function render(s){
    snapshot=s;const disabled=!s.connected||s.busy||s.pending.length>0;
    for(const id of ['voice-draft','plan-refresh','plan-consent','plan-register','plan-revoke'])el(id).disabled=disabled;
    el('plan-status').textContent=s.softwareState?JSON.stringify(s.softwareState,null,2):'当前账户尚未读取留存计划；默认未选择天数、未同意范围。';
    el('plan-notice').textContent=s.softwareState?.notice_text||'仅虚构诊断计划元数据。无音频上传、读取或生产删除。';
    if(!s.connected){el('plan-days').value='';el('consent-confirm').checked=false;for(const id of ['scope-debug','scope-read','scope-retain'])el(id).checked=false;}
  }
  const app=mountContactApp({document,...options,onState:render});
  const error=e=>{if(!/^STALE_/.test(e.message))el('status').textContent=e.message||String(e);};
  el('voice-draft').addEventListener('click',()=>app.client.voiceCandidate('FIC-VOICE-HELLO').catch(error));
  el('plan-refresh').addEventListener('click',()=>app.client.readSoftwareState().catch(error));
  el('plan-consent').addEventListener('click',async()=>{
    try{
      const current=await app.client.readSoftwareState();
      const scopes=[['scope-debug','debug.read'],['scope-read','diagnostic.read'],['scope-retain','diagnostic.retain']].filter(([id])=>el(id).checked).map(([,scope])=>scope);
      if(!el('consent-confirm').checked||!scopes.length)throw Error('请明确勾选范围并确认当前合成告知。');
      await app.client.softwareCommand('retention.consent.synthetic',{notice_id:current.notice_id,notice_sha256:current.notice_sha256,scopes,confirmed:true,confirmation_kind:'FIC_VIRTUAL_BUTTON_ONLY'});
    }catch(e){error(e);}
  });
  el('plan-register').addEventListener('click',async()=>{
    try{
      const selected=el('plan-days').value;if(!['14','30'].includes(selected))throw Error('请明确选择14天或30天；没有默认值。');
      const current=await app.client.readSoftwareState();
      if(!current.consent.active)throw Error('当前账户尚未确认有效范围。');
      await app.client.softwareCommand('retention.register.plan',{recording_id:el('recording-id').value,retention_days:Number(selected),consent_epoch:current.consent.epoch});
    }catch(e){error(e);}
  });
  el('plan-revoke').addEventListener('click',()=>app.client.softwareCommand('retention.revoke',{}).catch(error));
  return {...app,softwareState:()=>snapshot};
}
if(typeof window!=='undefined'&&typeof document!=='undefined'&&document.body?.dataset.workbenchAuto!=='off')mountWorkbench();
