import {mountWorkbench} from './workbench-app.js';
import {mountPairingView} from './pairing-view.mjs';
export function mountPairingWorkbench({document=globalThis.document,pairingOptions={},...options}={}){
  const app=mountWorkbench({document,...options});let view=mountPairingView({document,client:app.client,...pairingOptions});
  document.getElementById('pv-close-view').addEventListener('click',()=>{view?.destroy();view=null;});
  document.getElementById('pv-open-view').addEventListener('click',()=>{if(!view)view=mountPairingView({document,client:app.client,...pairingOptions});});
  return {...app,pairingView:()=>view};
}
if(typeof window!=='undefined'&&typeof document!=='undefined')mountPairingWorkbench();
