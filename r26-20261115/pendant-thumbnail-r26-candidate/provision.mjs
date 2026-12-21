// Actual copied A09 validator runs here; no media bytes, credentials or factory claims.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {validateManifestText} from './vendor/a09/src/validate-text.mjs';
import {evaluateFactoryGate} from './vendor/a09/src/factory-gate.mjs';
const text=readFileSync(new URL('./vendor/a09/samples/valid.json',import.meta.url),'utf8');
const checked=validateManifestText(text),m=JSON.parse(text);
if(!checked.ok||!checked.gate.factory_ready)throw Error('Copied A09 sample rejected');
if(m.recipient.id!=='rcp_syn_alpha'||m.device.id!=='dev_syn_a1')throw Error('Fictional fixed fixture identity required');
const factory=evaluateFactoryGate(m,{});
if(factory.factory_ready||factory.attestations.confirmed_count!==0)throw Error('No hardware attestations may be inferred');
const catalog=m.tracks.map(t=>({scope:'SYNTHETIC_ONLY',tag:`FIC-NFC-${String(t.slot).padStart(2,'0')}`,track:`FIC-TRACK-${String(t.slot).padStart(2,'0')}`,title:t.title,asset:`FIC-PROVISION-ASSET-${t.slot}`}));
const resources=Object.fromEntries(catalog.map(c=>[c.asset,{scope:'SYNTHETIC_ONLY',kind:'fake_audio_descriptor',track:c.track,note:'A09 declared metadata only; no decoded audio bytes'}]));
console.log(JSON.stringify({scope:'SYNTHETIC_ONLY',manifest_sha256:createHash('sha256').update(text).digest('hex'),schema_report:checked,factory_gate:factory,actor:'FIC-D-A',catalog,resources,nfc_aliases:m.tracks.map((t,i)=>({source_uid:t.nfc.uid,synthetic_tag:catalog[i].tag})),audio_bytes_present:false,private_video:{kind:'DESCRIPTOR_ONLY_APP_IDENTITY_REQUIRED',skippable:m.video.delivery.skippable,replayable:m.video.delivery.replayable}}));
