// Async adaptation of the pinned A08 disposal pattern. No camera by default.
export function mountPairingView({document=globalThis.document,client,raf=globalThis.requestAnimationFrame,cancelRaf=globalThis.cancelAnimationFrame,clock=()=>performance.now(),scanner=null}={}){
  if(!client?.subscribe)throw Error('AUTHENTICATED_CLIENT_REQUIRED');
  const ids=['pv-refresh','pv-target','pv-create','pv-code','pv-accept','pv-pairs','pv-play','pv-skip','pv-replay','pv-revoke','pv-scan','pv-screen','pv-notice'];
  const ui=Object.fromEntries(ids.map(id=>[id,document.getElementById(id)]));
  if(Object.values(ui).some(x=>!x))throw Error('PAIRING_VIEW_NODES_REQUIRED');
  const ctx=ui['pv-screen'].getContext('2d'),listeners=[];
  let disposed=false,viewGeneration=0,playGeneration=0,frameId=null,latest=null,subjectKey='',currentPair='',serverState=null;
  const live=stamp=>!disposed&&stamp===viewGeneration;
  const status=value=>{if(!disposed)ui['pv-notice'].textContent=value;};
  const paint=(second=null)=>{
    const canvas=ui['pv-screen'];ctx.fillStyle='#e5ecef';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#30424e';ctx.textAlign='center';ctx.font='20px sans-serif';ctx.fillText(second===null?'FIC 配对视频接口夹具':'一段虚构的温柔时光',canvas.width/2,canvas.height*.48);ctx.font='13px sans-serif';ctx.fillText(second===null?'尚无播放 · 未接真实视频':`SYNTHETIC FRAME · ${second.toFixed(1)}s`,canvas.width/2,canvas.height*.62);
  };
  const stop=()=>{playGeneration++;if(frameId!==null&&typeof cancelRaf==='function')cancelRaf(frameId);frameId=null;paint();};
  const options=(node,items,placeholder,value='')=>{node.replaceChildren();const first=document.createElement('option');first.value='';first.textContent=placeholder;node.appendChild(first);for(const item of items){const option=document.createElement('option');option.value=item.value;option.textContent=item.label;node.appendChild(option);}node.value=items.some(x=>x.value===value)?value:'';};
  function clearPrivate(message){viewGeneration++;stop();currentPair='';serverState=null;ui['pv-code'].value='';options(ui['pv-target'],[],'先刷新当前账户的目标');options(ui['pv-pairs'],[],'请选择自己的配对');status(message);controls();}
  function controls(){
    const capability=latest?.directory?.pairing_video_fixture;
    const available=latest?.connected&&capability?.fixture_only===true&&capability?.durability_accepted===false;
    const locked=disposed||!available||latest.busy||latest.pending.length>0;
    for(const id of ['pv-create','pv-accept','pv-play','pv-skip','pv-replay','pv-revoke'])ui[id].disabled=locked;
    for(const id of ['pv-play','pv-skip','pv-replay','pv-revoke'])ui[id].disabled=locked||!currentPair;
    ui['pv-refresh'].disabled=disposed||!available||latest.busy;
    ui['pv-target'].disabled=disposed||!available;ui['pv-pairs'].disabled=disposed||!available;ui['pv-code'].disabled=disposed||!available;
    ui['pv-scan'].disabled=locked||typeof scanner!=='function';
  }
  let unsubscribe=()=>{};
  unsubscribe=client.subscribe(state=>{
    if(disposed)return;latest=state;const key=(state.account||'')+':'+state.subject_version+':'+(state.directory?.pairing_video_fixture?.repository_epoch||'');
    if(key!==subjectKey){subjectKey=key;clearPrivate(state.connected?'当前主体或仓储已切换，请刷新自己的配对入口。':'会话未连接，请重新登录并刷新配对入口。');}
    controls();
  });
  const on=(id,event,handler)=>{const node=ui[id],guarded=(...args)=>{if(!disposed)return handler(...args);};node.addEventListener(event,guarded);listeners.push({node,event,guarded});};
  const safe=async action=>{if(disposed||!latest?.connected)return;const stamp=viewGeneration;try{return await action(stamp);}catch(error){if(live(stamp)){if(/VIDEO_RESPONSE_BINDING_MISMATCH|STALE_VIDEO_REPOSITORY/.test(error.message))clearPrivate(error.message);else{stop();status(error.message||String(error));}}}};
  async function refresh(stamp){
    if(!live(stamp))return;const state=await client.readPairingVideoState();if(!live(stamp))return;
    serverState=state;options(ui['pv-target'],state.targets.map(x=>({value:x.account_id,label:x.account_id+' / '+x.device_id})),'明确选择预设目标',ui['pv-target'].value);options(ui['pv-pairs'],state.pairs.map(x=>({value:x.pair_id,label:x.pair_id+' · '+x.stage})),'明确选择自己的配对',currentPair);currentPair=ui['pv-pairs'].value;controls();return state;
  }
  async function play(stamp,pairId){
    if(!live(stamp)||!pairId||pairId!==currentPair)return;const expectedEpoch=latest?.directory?.pairing_video_fixture?.repository_epoch;stop();const opened=await client.pairingVideoCommand('video.open',{pair_id:pairId});if(!live(stamp))return;
    if(opened.pair_id!==pairId||opened.repository_epoch!==expectedEpoch)throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
    const run=++playGeneration,started=clock();let lastPoll=-Infinity;
    async function tick(){
      frameId=null;if(!live(stamp)||run!==playGeneration)return;
      if(clock()-lastPoll<250){frameId=raf(tick);return;}
      try{
        const second=Math.max(0,(clock()-started)/1000),frame=await client.pairingVideoFrame(opened.handle,second,pairId);
        if(!live(stamp)||run!==playGeneration)return;
        if(currentPair!==pairId||frame.pair_id!==pairId||frame.repository_epoch!==expectedEpoch)throw Error('VIDEO_RESPONSE_BINDING_MISMATCH');
        lastPoll=clock();paint(frame.second);
        if(second<frame.duration)frameId=raf(tick);else status('合成占位播放结束，可在当前配对中重新观看。');
      }catch(error){if(live(stamp)&&run===playGeneration)clearPrivate('当前帧访问失效：'+error.message);}
    }
    frameId=raf(tick);status('正在显示服务端鉴权的合成帧；不是实际视频。');
  }
  on('pv-refresh','click',()=>safe(async stamp=>{stop();await refresh(stamp);if(live(stamp))status('只列出当前账户的配对。SQLite 保留配对与播放选择；专项独立 QA 待完成。');}));
  on('pv-target','change',()=>{viewGeneration++;stop();ui['pv-code'].value='';});
  on('pv-code','input',()=>{viewGeneration++;stop();});
  on('pv-pairs','change',()=>{viewGeneration++;stop();currentPair=ui['pv-pairs'].value;controls();});
  on('pv-create','click',()=>safe(async stamp=>{const target=ui['pv-target'].value;if(!target)throw Error('请明确选择服务端预设目标。');stop();const result=await client.pairingVideoCommand('pair.begin',{target_account:target});if(!live(stamp))return;ui['pv-code'].value=result.invite_code;status('FIC 配对码已创建；请由指定目标登录后明确接受。');}));
  on('pv-accept','click',()=>safe(async stamp=>{const code=ui['pv-code'].value.trim();stop();const result=await client.pairingVideoCommand('pair.accept',{code});if(!live(stamp))return;currentPair=result.pair_id;ui['pv-code'].value='';await refresh(stamp);if(live(stamp))status('已完成FIC配对步骤。现在播放，或先跳过；以后可重新观看。');}));
  on('pv-play','click',()=>safe(async stamp=>{const pairId=currentPair;if(!pairId)throw Error('请明确选择自己的配对。');stop();await client.pairingVideoCommand('video.choose',{pair_id:pairId,choice:'PLAY'});if(!live(stamp))return;await refresh(stamp);if(live(stamp))await play(stamp,pairId);}));
  on('pv-skip','click',()=>safe(async stamp=>{const pairId=currentPair;if(!pairId)throw Error('请明确选择自己的配对。');stop();await client.pairingVideoCommand('video.choose',{pair_id:pairId,choice:'SKIP'});if(!live(stamp))return;await refresh(stamp);if(live(stamp))status('已跳过本次播放；重启后重新登录，也可在配对入口明确重新观看。');}));
  on('pv-replay','click',()=>safe(stamp=>play(stamp,currentPair)));
  on('pv-revoke','click',()=>safe(async stamp=>{const pairId=currentPair;if(!pairId)throw Error('请明确选择自己的配对。');stop();await client.pairingVideoCommand('pair.revoke',{pair_id:pairId});if(!live(stamp))return;currentPair='';await refresh(stamp);if(live(stamp))status('配对夹具已撤回，旧帧能力不可再用；不声明媒体物理删除。');}));
  on('pv-scan','click',()=>safe(async stamp=>{
    if(typeof scanner!=='function')throw Error('未接摄像头；可粘贴FIC配对码。');stop();let acquired;
    try{acquired=await scanner();if(!live(stamp))return;if(!/^FICPAIR1:[a-f0-9]{32}$/.test(acquired?.code))throw Error('未获得有效FIC配对码。');ui['pv-code'].value=acquired.code;status('已读取测试扫码结果，仍需明确接受。');}
    finally{if(acquired&&typeof acquired.stop==='function')acquired.stop();}
  }));
  paint();controls();
  return {refresh:()=>safe(refresh),destroy(){if(disposed)return;disposed=true;viewGeneration++;stop();unsubscribe();for(const {node,event,guarded} of listeners)node.removeEventListener?.(event,guarded);listeners.length=0;serverState=null;currentPair='';ui['pv-code'].value='';options(ui['pv-target'],[],'视图已关闭');options(ui['pv-pairs'],[],'视图已关闭');ui['pv-notice'].textContent='配对视图已关闭；会话保持，未继续播放。';controls();},state:()=>({disposed,selected_pair:currentPair,server_state:serverState?JSON.parse(JSON.stringify(serverState)):null})};
}
