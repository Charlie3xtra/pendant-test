'use strict';
const $=id=>document.getElementById(id);let token=null,me=null,busy=false,uncertain=true,generation=0;
function clearSession(){token=null;me=null;uncertain=true;$('devices').replaceChildren();$('session').textContent='';$('audit').textContent='';$('retention').textContent='';controls();}
function controls(){for(const id of ['logout','refresh','logs'])$(id).disabled=!token||busy;$('login').disabled=busy;$('account').disabled=busy;$('password').disabled=busy;for(const b of $('devices').children)b.disabled=busy||uncertain;}
async function call(path,body){
 const headers={...(body?{'Content-Type':'application/json'}:{}),...(token?{'Authorization':'Bearer '+token}:{})};const r=await fetch(path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined});const data=await r.json();if(r.status===401){generation++;clearSession();throw Error('会话已失效，请重新登录');}if(!r.ok)throw Error(data.error||'请求未确认');return data;
}
async function refresh(){
 uncertain=true;controls();const observed=generation,account=$('account').value,state=await call('/api/identity/me');if(observed!==generation||account!==$('account').value||state.account_id!==account)throw Error('账号已改变，旧读取结果已丢弃');if(state.scope!=='SYNTHETIC_ONLY'||state.interface_version!=='pendant-account-device-http/0.1'||!Array.isArray(state.devices))throw Error('本人设备状态不完整');me=state;uncertain=false;render();
}
function render(){
 $('session').textContent='当前账号 '+me.account_id+' · 只核对本人设备；未执行真实硬件认证。';$('retention').textContent='安全元数据日志按本次明确配置保留 '+me.configuration.log_retention_days+' 天；不含画稿、口令或完整会话令牌。此配置不是生产默认。';$('devices').replaceChildren();
 for(const d of me.devices){const b=document.createElement('button');b.className='device';b.textContent=d.device_id+' · 操作权'+(d.control_active?'已开启':'已关闭')+' · 修订 '+d.revision+' · '+(d.control_active?'关闭':'重新开启');b.onclick=()=>updatePolicy(d);$('devices').append(b);}controls();
}
async function updatePolicy(d){
 if(busy||uncertain||!token)return;busy=true;uncertain=true;controls();try{await call('/api/identity/device-access',{scope:'SYNTHETIC_ONLY',device_id:d.device_id,active:!d.control_active,expected_revision:d.revision});await refresh();$('status').textContent='设备操作权已重新读取。旧确认没有自动恢复。';}catch(e){try{await refresh();}catch(readError){}$('status').textContent='操作结果未完整确认：'+e.message+'；只刷新当前状态，不自动重试。';}finally{busy=false;controls();}
}
$('login').onclick=async()=>{if(busy)return;busy=true;const observed=++generation,account=$('account').value;clearSession();controls();try{const r=await call('/api/identity/login',{scope:'SYNTHETIC_ONLY',account_id:account,password:$('password').value});if(observed!==generation||account!==$('account').value)throw Error('登录期间账号已改变，旧结果已丢弃');if(typeof r.token!=='string'||r.scope!=='SYNTHETIC_ONLY'||r.account_id!==account)throw Error('登录结果不完整');token=r.token;$('password').value='';await refresh();$('status').textContent='登录完成，设备操作权由服务端校验。';}catch(e){clearSession();$('status').textContent='登录未完成：'+e.message;}finally{busy=false;controls();}};
$('logout').onclick=async()=>{if(busy||!token)return;busy=true;generation++;controls();try{await call('/api/identity/logout',{scope:'SYNTHETIC_ONLY'});$('status').textContent='当前会话已退出。';}catch(e){$('status').textContent='退出回执未完整确认，本页已清除会话；不会自动重试。';}finally{clearSession();busy=false;controls();}};
$('refresh').onclick=async()=>{if(busy||!token)return;busy=true;controls();try{await refresh();$('status').textContent='已读取本人设备状态，没有重新发起权限变更。';}catch(e){uncertain=true;$('status').textContent='读取失败：'+e.message+'；操作保持关闭。';}finally{busy=false;controls();}};
$('logs').onclick=async()=>{if(busy||!token)return;busy=true;controls();try{const r=await call('/api/identity/logs');$('audit').textContent=JSON.stringify(r.events,null,2);}catch(e){$('status').textContent='日志未读取：'+e.message;}finally{busy=false;controls();}};
$('account').onchange=()=>{generation++;clearSession();$('status').textContent='账号选择已改变，请明确登录；未复用上一账号会话。';};
controls();
