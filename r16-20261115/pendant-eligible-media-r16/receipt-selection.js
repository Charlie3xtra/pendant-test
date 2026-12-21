// Presentation-only correlation. No network, authorization or business state mutation.
(function(g){'use strict';
function rows(snapshot,route){
 const cloud=route==='cloud_simulated';
 const proposals=cloud?snapshot.backend.proposals.map(p=>({...p,proposal_id:p.id,content:p.body})):Object.values(snapshot.state.proposals).filter(p=>p.route===route);
 const messages=(cloud?snapshot.backend.messages:Object.values(snapshot.state.messages).filter(m=>m.route===route)).map(m=>({...m,message_id:m.id||m.message_id}));
 return {cloud,proposals,messages};
}
function context(snapshot,actor,route,proposalId,historyId){
 const r=rows(snapshot,route),proposals=r.proposals.filter(p=>p.actor===actor);
 const proposal=proposals.find(p=>p.proposal_id===proposalId)||proposals[proposals.length-1]||null;
 const message=proposal?r.messages.find(m=>m.proposal_id===proposal.proposal_id&&m.sender===proposal.actor&&m.recipient===proposal.recipient)||null:null;
 const history=r.messages.filter(m=>m.sender===actor||m.recipient===actor);
 const historical=history.find(m=>m.message_id===historyId)||history[history.length-1]||null;
 function flags(m){if(!m)return {saved:false,received:false,presented:false};
  const received=r.cloud?snapshot.backend.receipts.some(x=>x.message_id===m.message_id&&x.actor===m.recipient&&x.kind==='RECIPIENT_PERSISTED_SIMULATED'):!!m.recipient_persisted;
  const presented=r.cloud?snapshot.backend.receipts.some(x=>x.message_id===m.message_id&&x.actor===m.recipient&&x.kind==='PRESENTED_SIMULATED_NOT_HUMAN_READ'):!!m.presented;
  return {saved:r.cloud&&!!m,received,presented};
 }
 return {actor,route,proposals,proposal,message,flags:flags(message),history,historical,historicalFlags:flags(historical)};
}
g.ReceiptSelection={rows,context};})(globalThis);
