// Function body: execute with new Function('html', source)(htmlText).
// Static V8 controller test with a DOM substitute; NEVER browser visual evidence.
const data=JSON.parse(html.match(/<script id="trace-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
class Element {
  constructor(){this.textContent='';this.children=[];this.style={};this.handlers={};this.classes=new Set();this.classList={toggle:(c,on)=>on?this.classes.add(c):this.classes.delete(c)};}
  append(e){this.children.push(e);}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this[k]=v;}
  addEventListener(k,fn){this.handlers[k]=fn;}
}
const ids=['trace-data','scenario','prev','play','next','reset','seek','position','deviceA','deviceB','route','commit','receive','present','counts','code','explain','eventname','preview','checks','raw'];
const els=Object.fromEntries(ids.map(id=>[id,new Element()]));
els['trace-data'].textContent=JSON.stringify(data);
const document={getElementById:id=>els[id],createElement:()=>new Element()};
let callback=null;const checks=[];
function check(name,value){if(!value)throw new Error(name);checks.push(name);}
const runtime=new Function('document','setInterval','clearInterval',script+'\nreturn {state:()=>({selected,index,timer})};')(document,fn=>{callback=fn;return 1;},()=>{callback=null;});
check('all scenario options',els.scenario.children.length===data.length);
check('initial prev disabled',els.prev.disabled===true);
els.next.handlers.click();check('next advances',runtime.state().index===1);
els.prev.handlers.click();check('prev returns',runtime.state().index===0);
let frames=0;
for(let j=0;j<data.length;j++){
  els.scenario.handlers.change({target:{value:String(j)}});
  for(let i=0;i<data[j].trace.length;i++){
    els.seek.handlers.input({target:{value:String(i)}});frames++;
    if(els.code.textContent!==data[j].trace[i].code)throw new Error('frame code mismatch');
  }
}
check('every recorded frame draws',frames===data.reduce((n,s)=>n+s.trace.length,0));
check('last frame next disabled',els.next.disabled===true);
els.reset.handlers.click();check('reset returns to beginning',runtime.state().index===0);
els.play.handlers.click();check('autoplay timer starts',runtime.state().timer===1);
callback();check('autoplay advances',runtime.state().index===1);
els.play.handlers.click();check('pause clears timer',runtime.state().timer===null);
els.scenario.handlers.change({target:{value:'0'}});
els.seek.handlers.input({target:{value:String(data[0].trace.length-1)}});
check('three receipt indicators on at main final',els.commit.classes.has('on')&&els.receive.classes.has('on')&&els.present.classes.has('on'));
els.scenario.handlers.change({target:{value:'1'}});
els.seek.handlers.input({target:{value:String(data[1].trace.length-1)}});
check('nearby route leaves cloud commit off',!els.commit.classes.has('on')&&els.receive.classes.has('on')&&els.present.classes.has('on'));
return {runner:'functions.exec V8 with minimal DOM substitute',result:'PASS',checks:checks.length,scenarios:data.length,frames_drawn:frames,details:checks,browser_visual:'NOT_EXECUTED',browser_interaction:'NOT_EXECUTED'};
