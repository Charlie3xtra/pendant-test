import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';
const base=process.argv[2],elements={},handlers={},calls=[];
class Element{constructor(){this.value='';this.textContent='';this.style={};this.children=[];this.classList={toggle(){}};}replaceChildren(){this.children=[];}append(item){this.children.push(item);}setAttribute(){}}
const document={getElementById:id=>elements[id]??=new Element(),createElement:()=>new Element(),addEventListener:(kind,handler)=>handlers[kind]=handler};
document.getElementById('actor').value='FIC-D-A';document.getElementById('route').value='cloud_simulated';
const context={document,Date,console,fetch:async(path,options)=>{const url=new URL(path,base);assert.equal(url.origin,base);calls.push({path,method:options?.method||'GET',body:options?.body?JSON.parse(options.body):null});return fetch(url,options);}};context.globalThis=context;vm.createContext(context);
for(const name of ['references/a08-event/interactive-engine.js','receipt-selection.js','interactive-client.js'])vm.runInContext(fs.readFileSync(new URL(name,import.meta.url),'utf8'),context);
for(let i=0;i<200&&!elements.deviceA?.textContent;i++)await new Promise(r=>setTimeout(r,10));
assert.match(elements.deviceA.textContent,/模拟在线/);
await handlers.click({target:{closest:()=>({dataset:{op:'offline'}})}});
assert.match(elements.result.textContent,/503/);assert.match(elements.deviceA.textContent,/离线/);
assert.match(elements.storage.textContent,/待对账/);assert.equal(calls.filter(c=>c.method==='POST').length,1);
assert.equal(JSON.parse(elements.snapshot.textContent).state.devices['FIC-D-A'].online,false);
console.log(JSON.stringify({scope:'SYNTHETIC_ONLY',result:'PASS',checks:5,transport:'ACTUAL_LOOPBACK_HTTP',dom:'MINIMAL_TEST_SUBSTITUTE',browser_visual:'NOT_EXECUTED',calls}));
