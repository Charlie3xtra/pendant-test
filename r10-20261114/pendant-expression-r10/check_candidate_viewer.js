// Function body: new Function('html', source)(candidateHtml).
// Minimal DOM substitute; not browser, keyboard, accessibility or visual acceptance.
const stories=JSON.parse(html.match(/<script id="candidate-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const source=html.match(/<script>([\s\S]*?)<\/script>/)[1];
let document;
class E{
 constructor(){this.textContent='';this.children=[];this.handlers={};this.attributes={};this.classes=new Set();this.classList={toggle:(k,on)=>on?this.classes.add(k):this.classes.delete(k)};}
 append(e){this.children.push(e);}
 replaceChildren(){this.children=[];}
 addEventListener(k,fn){this.handlers[k]=fn;}
 setAttribute(k,v){this.attributes[k]=v;}
 removeAttribute(k){delete this.attributes[k];}
 querySelectorAll(selector){if(selector!=='button')throw Error('Unsupported test selector');return this.children;}
 focus(){document.activeElement=this;}
}
const ids=['candidate-data','nav','prev','next','reset','seek','position','content','personA','personB','route','saved','received','presented','empty','code','observer','raw'];
const elements=Object.fromEntries(ids.map(id=>[id,new E()]));elements['candidate-data'].textContent=JSON.stringify(stories);
document={getElementById:id=>elements[id],createElement:()=>new E(),activeElement:null};
new Function('document',source)(document);
const checks=[];function check(name,value){if(!value)throw Error(name);checks.push(name);}
check('all seven scenario buttons rendered',elements.nav.children.length===stories.length&&stories.length===7);
check('initial current scenario marked',elements.nav.children[0].attributes['aria-current']==='page');
check('initial previous disabled',elements.prev.disabled===true);
elements.next.handlers.click();check('next advances position',elements.position.textContent.startsWith('事件 2 /'));
elements.prev.handlers.click();check('previous returns to first',elements.position.textContent.startsWith('事件 1 /'));
document.activeElement=elements.next;
elements.seek.handlers.input({target:{value:String(stories[0].frames.length-1)}});
check('last frame disables next',elements.next.disabled===true);
check('disabled focus falls back to content',document.activeElement===elements.content);
check('three receipt stages shown independently',elements.saved.classes.has('on')&&elements.received.classes.has('on')&&elements.presented.classes.has('on'));
elements.reset.handlers.click();check('reset returns to beginning',elements.position.textContent.startsWith('事件 1 /'));
elements.nav.children[1].handlers.click();check('navigation current marker changes',elements.nav.children[1].attributes['aria-current']==='page'&&!elements.nav.children[0].attributes['aria-current']);
elements.seek.handlers.input({target:{value:String(stories[1].frames.length-1)}});
check('nearby never claims cloud save',!elements.saved.classes.has('on')&&elements.received.classes.has('on'));
let frames=0;
for(let i=0;i<stories.length;i++){
 elements.nav.children[i].handlers.click();
 for(let j=0;j<stories[i].frames.length;j++){
  elements.seek.handlers.input({target:{value:String(j)}});frames++;
  if(!elements.code.textContent.endsWith(stories[i].frames[j].code))throw Error('frame output mismatch');
 }
}
check('all 134 candidate frames render',frames===134);
check('human read is never asserted',stories.every(s=>s.frames.every(f=>f.view.messages.every(m=>m.human_read===false))));
check('recorded state is canonical projection only',stories.every(s=>s.frames.every(f=>f.view.source==='UnifiedSim.snapshot ONLY')));
return {scope:'SYNTHETIC_ONLY',runner:'functions.exec V8 with minimal DOM substitute',checks:checks.length,frames_drawn:frames,result:'PASS',details:checks,browser_visual:'NOT_EXECUTED',real_keyboard_and_screen_reader:'NOT_EXECUTED'};
