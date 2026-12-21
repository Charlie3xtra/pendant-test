'use strict';
document.getElementById('run-tests').addEventListener('click',()=>{
 const lines=[];let passed=0,failed=0;const out=document.getElementById('results');
 function check(name,fn){try{if(!fn())throw Error('断言不成立');lines.push('PASS '+name);passed++;}catch(e){lines.push('FAIL '+name+': '+e.message);failed++;}}
 function nav(page){document.querySelector(`nav [data-page="${page}"]`).click();}
 function action(name){const b=document.querySelector(`#content [data-action="${name}"]`);if(!b)throw Error('缺少控件 '+name);b.click();return b;}
 function disabled(name){const b=document.querySelector(`#content [data-action="${name}"]`);return !!b&&b.disabled;}
 check('首次无需配网的离线欢迎',()=>state.page==='welcome'&&root.textContent.includes('无需注册'));
 nav('device');check('USB 未开放',()=>!root.querySelector('[data-action="usb"]'));
 nav('gift');check('未验证不能播放私人视频',()=>!product.pairVerified&&disabled('video-play'));
 action('pair-verify');check('显式合成身份后可模拟播放',()=>product.pairVerified&&!disabled('video-play'));
 check('建议开启不是活动授权',()=>product.autoChoice&&!product.autoConfirmed&&!product.autoEnabled);
 action('auto-confirm');check('本人模拟确认后启用',()=>product.autoConfirmed&&product.autoEnabled);
 action('auto-revoke');check('活动撤回后停用',()=>!product.autoConfirmed&&!product.autoEnabled);
 check('调试默认关闭',()=>!product.debug);action('debug-on');action('debug-off');check('调试可撤回',()=>!product.debug);
 nav('message');action('toggle-online');check('离线云提案禁用',()=>!state.online&&disabled('msg-create'));
 action('msg-create');check('处理器拒绝离线创建',()=>state.messageState==='draft'&&!state.proposal);
 action('toggle-online');check('联网恢复不自动创建',()=>state.messageState==='draft'&&!state.proposal);
 action('msg-create');action('msg-timeout');const old=state.proposal;action('msg-create');check('未知状态保留原提案并禁止新建',()=>state.messageState==='unknown'&&state.proposal===old&&disabled('msg-create'));
 action('msg-query');action('msg-query');check('重复查询不改变未知及提案',()=>state.messageState==='unknown'&&state.proposal===old);
 action('local-reach');action('local-revoke');action('local-send');check('已知撤回禁止本地发送',()=>product.localStatus==='未发送'&&disabled('local-send'));
 action('local-revoke');action('local-send');check('本地准备后等待实体确认',()=>product.localStatus==='等待设备实体确认（模拟）');action('local-revoke');action('local-external-confirm');check('已知撤回后合成确认不能发出',()=>product.localStatus==='等待设备实体确认（模拟）');
 nav('gift');action('speaker-on');action('audio-connect');action('record-toggle');check('已连接且空闲时唱片不抢占',()=>product.audioConnected&&!product.audioPlaying&&root.textContent.includes('蓝牙模式'));
 out.textContent=lines.join('\n')+`\n${passed} PASS, ${failed} FAIL；仅本地 DOM 状态，不是安全、视觉或真机验收。`;
});
