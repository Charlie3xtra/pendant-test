// Minimal DOM, actual HTTP transport. Not browser/visual/keyboard evidence.
import fs from 'node:fs';import vm from 'node:vm';
const base=process.argv[2];if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw Error('Loopback only');
const calls=[],checks=[];const check=(name,x)=>{if(!x)throw Error(name);checks.push(name);};
class E{constructor(id){this.id=id;this.value='';this.textContent='';this.style={};this.children=[];this.attrs={};this.classes=new Set();this.classList={toggle:(k,v)=>v?this.classes.add(k):this.classes.delete(k)};}append(e){this.children.push(e);if(!this.value)this.value=e.value;}replaceChildren(){this.children=[];this.value='';}setAttribute(k,v){this.attrs[k]=v;}}
const ids=['message-preview','actor','route','track','pair-confirm','deviceA','deviceB','assetA','assetB','preview','storage','saved','received','presented','result','snapshot','proposal-choice','history-choice','current-context','history-context','history-detail','message-confirm','message-cancel','message-query','message-deliver','message-present'];
const elements=Object.fromEntries(ids.map(id=>[id,new E(id)]));elements.actor.value='FIC-D-A';elements.route.value='cloud_simulated';
const handlers={},document={getElementById:id=>elements[id],createElement:()=>new E(''),addEventListener:(k,fn)=>handlers[k]=fn};
const context={document,console,Date,fetch:async(path,options)=>{const url=new URL(path,base);if(url.origin!==base)throw Error('External network forbidden');calls.push({path:url.pathname,method:options?.method||'GET',body:options?.body?JSON.parse(options.body):null});return fetch(url,options);}};context.globalThis=context;
vm.createContext(context);vm.runInContext(fs.readFileSync(new URL('./references/a08-event/interactive-engine.js',import.meta.url),'utf8'),context);vm.runInContext(fs.readFileSync(new URL('./receipt-selection.js',import.meta.url),'utf8'),context);vm.runInContext(fs.readFileSync(new URL('./interactive-client.js',import.meta.url),'utf8'),context);
for(let i=0;i<500&&!elements.deviceA.textContent;i++)await new Promise(r=>setTimeout(r,10));
check('initial state fetched over actual loopback HTTP',!!elements.deviceA.textContent);
async function click(op){await handlers.click({target:{closest:()=>({dataset:{op}})}});if(elements.result.textContent.startsWith('未完成'))throw Error(op+': '+elements.result.textContent);}
for(const actor of ['FIC-D-A','FIC-D-B']){elements.actor.value=actor;handlers.change({target:elements.actor});for(const op of ['auth','pair-begin','pair-confirm','online','sync'])await click(op);}
elements.actor.value='FIC-D-A';handlers.change({target:elements.actor});await click('nearby');await click('encounter');check('two actor input flow establishes actual engine bindings',JSON.parse(elements.snapshot.textContent).state.devices['FIC-D-B'].bound);
elements.track.value='FIC-NFC-11';await click('place');await click('tick');check('A09 eleventh descriptor plays through UI event HTTP path',JSON.parse(elements.snapshot.textContent).state.devices['FIC-D-A'].record.playing_track_simulated==='FIC-TRACK-11');await click('remove');
await click('preview');check('HTTP preview contains real returned digest and challenge',elements.preview.textContent.includes('digest')&&elements.preview.textContent.includes('FIC-C-'));
await click('confirm');check('UI distinguishes server save before recipient receipt',elements.saved.textContent.endsWith('是')&&elements.received.textContent.endsWith('否'));
await click('deliver');check('UI observes recipient save separately from presentation',elements.received.textContent.endsWith('是')&&elements.presented.textContent.endsWith('否'));
await click('present');check('UI updates presentation text and accessible label',elements.presented.textContent.endsWith('是')&&elements.presented.attrs['aria-label'].endsWith('是'));
const state=JSON.parse(elements.snapshot.textContent);check('cloud persisted once and core has no duplicate cloud message',state.backend.messages.length===1&&Object.keys(state.state.messages).length===0);
check('actual HTTP requests use documented explicit domains',calls.filter(c=>c.path==='/api/event').every(c=>['unified_simulation','local_sqlite'].includes(c.body.domain)));
console.log(JSON.stringify({scope:'SYNTHETIC_ONLY',result:'PASS',checks:checks.length,details:checks,http_requests:calls.length,transport:'ACTUAL_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED',calls}));
