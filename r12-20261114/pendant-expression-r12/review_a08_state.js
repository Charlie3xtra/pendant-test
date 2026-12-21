// Function body: new Function('source', text)(unmodifiedProductMockSource).
// Pure function review in V8; no browser, DOM regression or visual acceptance.
const runtime=new Function('button',source+'\nreturn {action:productAction,snapshot:()=>({...product}),audio:audioView};')(()=>'<button></button>');
const checks=[];function check(name,condition){if(!condition)throw new Error(name);checks.push(name);}
check('initial suggestion is not auto-join consent',runtime.snapshot().autoChoice&&!runtime.snapshot().autoEnabled);
runtime.action('auto-confirm');check('explicit synthetic confirmation enables choice',runtime.snapshot().autoEnabled);
runtime.action('auto-revoke');check('withdrawal disables auto join',!runtime.snapshot().autoEnabled);
runtime.action('video-play');check('private video blocked before fixture binding',runtime.snapshot().video==='未播放');
runtime.action('pair-verify');runtime.action('video-play');check('post-fixture video remains synthetic descriptor',runtime.snapshot().video.includes('无真实视频'));
runtime.action('speaker-on');runtime.action('audio-connect');runtime.action('record-toggle');check('connected idle keeps Bluetooth presentation',runtime.audio().includes('蓝牙模式')&&!runtime.snapshot().audioPlaying);
runtime.action('local-reach');runtime.action('local-send');check('local prepare waits for device event',runtime.snapshot().localStatus==='等待设备实体确认（模拟）');
runtime.action('local-revoke');runtime.action('local-external-confirm');check('known revoke blocks new local confirmation',runtime.snapshot().localStatus==='等待设备实体确认（模拟）');
runtime.action('local-revoke');runtime.action('local-external-confirm');check('transport status is not recipient receipt',runtime.snapshot().localStatus==='已交给本地链路（模拟）');
runtime.action('local-receipt');check('receipt status does not claim human read',!runtime.snapshot().localStatus.includes('已读'));
return {scope:'SYNTHETIC_ONLY',runner:'functions.exec V8; pure productAction/audioView functions only',result:'PASS',checks:checks.length,details:checks,original_dom_regression:'NOT_EXECUTED',browser_visual:'NOT_EXECUTED',integration_status:'A08 app/product/timing handlers remain independent; CSS only reused'};
