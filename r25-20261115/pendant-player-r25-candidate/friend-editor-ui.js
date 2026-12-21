(function(){
'use strict';
const editor=ExpressionEditor.create(),ink=document.getElementById('ink'),replay=document.getElementById('replay'),status=document.getElementById('status'),meta=document.getElementById('meta'),json=document.getElementById('json');let prepared=null,timer=null,generation=0;
function paint(canvas,paths){const c=canvas.getContext('2d');c.clearRect(0,0,canvas.width,canvas.height);c.strokeStyle='#725b86';c.lineWidth=16;c.lineCap='round';c.lineJoin='round';for(const path of paths){if(!path.length)continue;c.beginPath();c.moveTo(path[0][0]*4,path[0][1]*4);for(const p of path.slice(1))c.lineTo(p[0]*4,p[1]*4);c.stroke();}}
function changed(){generation++;if(timer!==null){clearInterval(timer);timer=null;}prepared=null;json.textContent='';meta.textContent='';status.textContent='内容已改变；旧预览失效。';paint(ink,editor.snapshot().paths);paint(replay,[]);}
ink.addEventListener('pointerdown',e=>{try{if(editor.down(e.pointerId,e.clientX,e.clientY,ink.getBoundingClientRect(),e.timeStamp)){try{ink.setPointerCapture(e.pointerId);}catch(err){editor.cancel(e.pointerId,e.timeStamp);changed();status.textContent='无法捕获指针，已结束笔画。';return;}changed();}else status.textContent='当前笔画未结束或操作分片已达上限。';}catch(err){status.textContent=err.message;}});
ink.addEventListener('pointermove',e=>{try{if(editor.move(e.pointerId,e.clientX,e.clientY,ink.getBoundingClientRect(),e.timeStamp))changed();}catch(err){status.textContent=err.message;}});
for(const type of ['pointerup','pointercancel','lostpointercapture'])ink.addEventListener(type,e=>{try{if(editor.up(e.pointerId,e.timeStamp))changed();}catch(err){status.textContent=err.message;}});
document.getElementById('sample').onclick=()=>{const rect={left:0,top:0,width:128,height:128},t=performance.now();if(editor.down('keyboard',20,64,rect,t)){editor.move('keyboard',64,28,rect,t+100);editor.move('keyboard',108,64,rect,t+200);editor.up('keyboard',t+300);changed();}else status.textContent='请先结束笔画，或清空后再试。';};
document.getElementById('clear').onclick=()=>{if(editor.clear())changed();};
document.getElementById('preview').onclick=async()=>{if(timer!==null){clearInterval(timer);timer=null;}const token=++generation;try{const result=await editor.previewOnly();if(token!==generation)return;prepared=result.resource;json.textContent=JSON.stringify(prepared,null,2);meta.textContent=`编辑修订 ${result.preview.revision} · 资源版本 ${prepared.resource_version}\nSHA-256 ${prepared.content_sha256}\n确认：不可执行，仅本地预览`;status.textContent='预览已生成，未发送。';}catch(err){if(token===generation)status.textContent=err.message;}};
document.getElementById('play').onclick=()=>{if(!prepared){status.textContent='请先生成预览。';return;}if(timer!==null)clearInterval(timer);const token=++generation,resource=prepared,data=resource.chunks.map(c=>c.data);let elapsed=0;paint(replay,ExpressionEditor.render(data.filter(a=>a.at_ms===0)));timer=setInterval(()=>{if(token!==generation||prepared!==resource)return;elapsed+=100;paint(replay,ExpressionEditor.render(data.filter(a=>a.at_ms<=elapsed)));if(elapsed>=resource.duration_ms){clearInterval(timer);timer=null;status.textContent='只读预览完成，未发送。';}},100);};
document.getElementById('stop').onclick=()=>{generation++;if(timer!==null){clearInterval(timer);timer=null;}status.textContent='预览已停止，未发送。';};

// R10 adapter: module scope + read-only edit observation; original UI body above is unchanged.
const friendListeners=new Set(),friendOriginalChanged=changed;
changed=function(){friendOriginalChanged();for(const fn of friendListeners)fn(editor.snapshot());};
globalThis.FriendEditorBridge=Object.freeze({snapshot:()=>editor.snapshot(),seal:()=>editor.seal(),subscribe(fn){friendListeners.add(fn);return ()=>friendListeners.delete(fn);}});
})();
