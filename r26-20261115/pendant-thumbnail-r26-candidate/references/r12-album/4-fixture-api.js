/* Fictional in-memory API candidate; never an authentication or authorization service. */
(function(g){'use strict';
const SCOPE='SYNTHETIC_ONLY',VERSION='pendant-sim/0.1',actors=['FIC-U-A','FIC-U-B','FIC-U-C'];
function create(){let next=1;const activities=[{id:'FIC-A-1',title:'虚构的午后散步',members:{'FIC-U-A':0,'FIC-U-B':20},candidate:['FIC-U-C'],photos:[{id:'FIC-P-OLD',title:'虚构旧照片',uploader:'FIC-U-A',shared:10,grants:[]},{id:'FIC-P-NEW',title:'虚构共享照片',uploader:'FIC-U-A',shared:30,grants:[]}]}],keys=new Map();
 const reply=(status,code,data=null)=>({scope:SCOPE,protocol_version:VERSION,status,code,data});
 function request(q){if(!q||q.scope!==SCOPE||q.protocol_version!==VERSION||!actors.includes(q.actor)||typeof q.op!=='string')return reply(400,'INVALID_FIXTURE_REQUEST');const actor=q.actor,activity=activities.find(a=>a.id===q.activity_id);
  if(q.op==='activity.list'){const joined=activities.filter(a=>Object.hasOwn(a.members,actor)).map(a=>({activity_id:a.id,title:a.title,relation:'JOINED'}));const candidates=activities.filter(a=>a.candidate.includes(actor)&&!Object.hasOwn(a.members,actor)).map(a=>({activity_id:a.id,title:'虚构活动建议',relation:'CANDIDATE'}));return reply(200,'OK',{joined,candidates});}
  if(q.op==='activity.create'){if(typeof q.title!=='string'||!q.title.trim()||q.title.length>40||typeof q.idempotency_key!=='string'||!/^FIC-[A-Za-z0-9-]{1,80}$/.test(q.idempotency_key))return reply(400,'INVALID_FIXTURE_REQUEST');const title=q.title.trim(),key=actor+'|'+q.idempotency_key,prior=keys.get(key);if(prior){if(prior.title!==title)return reply(409,'IDEMPOTENCY_CONFLICT');return reply(200,'CREATE_REPLAY',{activity_id:prior.id,title:prior.title});}const a={id:'FIC-A-NEW-'+next++,title,members:{[actor]:40},candidate:[],photos:[]};activities.push(a);keys.set(key,a);return reply(201,'CREATED',{activity_id:a.id,title:a.title});}
  if(!activity||!Object.hasOwn(activity.members,actor))return reply(403,'NOT_AUTHORIZED_OR_NOT_FOUND');
  if(q.op==='activity.detail')return reply(200,'OK',{activity_id:activity.id,title:activity.title,relation:'JOINED'});
  if(q.op==='photo.list'){const joined=activity.members[actor],visible=activity.photos.filter(p=>p.uploader===actor||p.shared>=joined||p.grants.includes(actor));return reply(200,'OK',{activity_id:activity.id,photos:visible.map(p=>({photo_id:p.id,title:p.title,uploader:p.uploader,kind:'SYNTHETIC_DESCRIPTOR_ONLY'}))});}
  if(q.op==='photo.approve_old'){const p=activity.photos.find(x=>x.id===q.photo_id);if(!p||p.uploader!==actor||!Object.hasOwn(activity.members,q.recipient)||q.recipient===actor||p.shared>=activity.members[q.recipient])return reply(403,'NOT_AUTHORIZED_OR_NOT_FOUND');if(!p.grants.includes(q.recipient))p.grants.push(q.recipient);return reply(200,'APPROVED_FIXTURE',{photo_id:p.id,recipient:q.recipient});}
  return reply(400,'INVALID_FIXTURE_REQUEST');}
 return {request};}
g.ActivityFixture={create,SCOPE,VERSION};})(globalThis);
