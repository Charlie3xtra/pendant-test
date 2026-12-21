"""Unified, deterministic, in-memory simulation. No network/hardware/media I/O.

Fixture identity flags and button events are NOT authentication or trust proofs.
"""
import copy
import hashlib
import json
from pathlib import Path
from vendor.turntable.model import Simulator as Turntable, event as record_event

SCOPE = 'SYNTHETIC_ONLY'
PROTOCOL = 'pendant-sim/0.1'
A, B = 'FIC-D-A', 'FIC-D-B'
HERE = Path(__file__).resolve().parent
FIXTURES = json.loads((HERE / 'vendor/turntable/fixtures.json').read_text(encoding='utf-8'))
UNDECIDED = dict(recording_retention_days=None, bt_no_connection_timeout_ms=None,
                 disconnect_record_resume=None, album_exit_photo_policy=None)
CANDIDATES = {'FIC-CANDIDATE-HELLO': {'alias':'虚构朋友乙', 'recipient':B, 'text':'虚构问候：纸月亮亮起了。'}}

def event(kind, actor=A, **values):
    return dict(scope=SCOPE, protocol_version=PROTOCOL, kind=kind, actor=actor, **values)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',',':')).encode('utf-8')).hexdigest()

def boolean(value):
    if type(value) is not bool:
        raise ValueError('explicit boolean required')
    return value

def fixture_id(value):
    if not isinstance(value,str) or not value.startswith('FIC-') or len(value)>120:
        raise ValueError('fictional FIC- identifier required')
    return value

class UnifiedSim:
    def __init__(self):
        self.now=0
        self.devices={}
        for who in (A,B):
            self.devices[who]=dict(owner='FIC-U-'+who[-1], app_principal=None, bound=False,
                pair_challenge=None, online=False, screen='PUBLIC_WELCOME', video=None,
                local_friends=True, grant=None, animation=None, auto_preselected=True,
                auto_notice=False, auto_enabled=False, rounds={}, inbox={}, present_count=0,
                voice_consent=False, diagnostic_notice=False, diagnostic_consent=False,
                record=Turntable(copy.deepcopy(FIXTURES['catalog']), copy.deepcopy(FIXTURES['resources']),
                                 bt_timeout_ms=5000, resolve_delay_ms=120))
        self.authority=dict(revision=1, encounter=True, message=True)
        self.nearby=False
        self.proposals={}
        self.messages={}
        self.trace=[]
        self.pair_sequence=0

    def _permission(self, scope, current=False):
        for d in self.devices.values():
            g=d['grant']
            if not d['bound'] or not d['local_friends'] or not g or not g[scope]:
                return False
        return not current or self.authority[scope]

    def _route_check(self, actor, route):
        if route not in ('cloud_simulated','nearby_ble_simulated'):
            return 'EXPLICIT_ROUTE_REQUIRED'
        if route=='cloud_simulated' and not self.devices[actor]['online']:
            return 'OFFLINE_NOT_QUEUED'
        if not self._permission('message'):
            return 'FRIEND_PERMISSION_DENIED'
        if route=='cloud_simulated' and not self.authority['message']:
            return 'CURRENT_POLICY_DENIED'
        if route=='nearby_ble_simulated' and not self.nearby:
            return 'PEER_UNREACHABLE'
        return None

    def _proposal(self, e):
        d=self.devices[e['actor']]
        denied=self._route_check(e['actor'],e.get('route'))
        if denied: return denied,{}
        c=CANDIDATES.get(e.get('candidate'))
        if c is None or c['recipient']==e['actor']:
            return 'CANDIDATE_UNAVAILABLE',{}
        pid='FIC-P-'+str(len(self.proposals)+1)
        p=dict(proposal_id=pid, actor=e['actor'], recipient=c['recipient'],
            recipient_label=c['alias'], content=c['text'], route=e['route'], revision=1,
            policy_revision=d['grant']['revision'], expires_ms=self.now+20000,
            challenge='FIC-CONFIRM-'+pid, state='PREVIEW_SHOWN_SIMULATED', message_id=None)
        p['digest']=digest({k:v for k,v in p.items() if k not in ('state','message_id')})
        self.proposals[pid]=p
        d['screen']='MESSAGE_PREVIEW_PHYSICAL_CONFIRM_REQUIRED'
        return 'PREVIEW_SHOWN_SIMULATED',p

    def _confirm(self,e):
        if e.get('input')!='physical_button': return 'PHYSICAL_INPUT_REQUIRED',{}
        p=self.proposals.get(e.get('proposal_id'))
        if p is None or p['actor']!=e['actor'] or any(e.get(k)!=p[k] for k in ('revision','digest','challenge')):
            return 'CONFIRMATION_MISMATCH',{}
        if p['message_id'] is not None:
            return 'QUERY_ORIGINAL_ONLY',dict(message_id=p['message_id'])
        if (p.get('invalidated_reason')=='SENDER_DISCONNECTED_BEFORE_SUBMISSION' and
                not self.devices[e['actor']]['online']):
            return 'OFFLINE_NOT_QUEUED',{}
        if p['state']!='PREVIEW_SHOWN_SIMULATED': return 'NEW_PREVIEW_REQUIRED',{}
        if self.now>=p['expires_ms']:
            p['state']='EXPIRED'
            return 'PROPOSAL_EXPIRED_EXPERIMENT',{}
        denied=self._route_check(e['actor'],p['route'])
        if denied:
            p['state']='NEEDS_NEW_PREVIEW'
            return denied,{}
        d=self.devices[e['actor']]
        if d['grant']['revision']!=p['policy_revision']:
            p['state']='NEEDS_NEW_PREVIEW'
            return 'POLICY_CHANGED_NEW_PREVIEW_REQUIRED',{}
        mid='FIC-M-'+str(len(self.messages)+1)
        cloud=p['route']=='cloud_simulated'
        m=dict(message_id=mid, proposal_id=p['proposal_id'], sender=e['actor'],
               recipient=p['recipient'], content=p['content'], digest=p['digest'], route=p['route'],
               cloud_committed=cloud, recipient_persisted=False, presented=False,
               status='COMMITTED_SIMULATED' if cloud else 'TRANSPORT_ACCEPTED_SIMULATED')
        self.messages[mid]=m
        p['message_id']=mid
        p['state']='COMMIT_UNKNOWN_SIMULATED' if cloud and e.get('simulate_ack_loss') is True else m['status']
        d['screen']=p['state']
        return p['state'],dict(message_id=mid, route=p['route'], human_read=False)

    def _deliver(self,e):
        m=self.messages.get(e.get('message_id'))
        if not m: return 'MESSAGE_NOT_FOUND',{}
        if m['recipient']!=e['actor']: return 'RECIPIENT_MISMATCH',{}
        d=self.devices[e['actor']]
        if not self._permission('message'): return 'FRIEND_PERMISSION_DENIED',{}
        if m['route']=='cloud_simulated':
            if not self.authority['message']: return 'CURRENT_POLICY_DENIED',{}
            if not d['online']: return 'RECIPIENT_OFFLINE_COMMITTED_ONLY',{}
        elif not self.nearby:
            return 'DELIVERY_UNKNOWN_SIMULATED',dict(message_id=m['message_id'], human_read=False)
        old=d['inbox'].get(m['message_id'])
        if old:
            return ('DUPLICATE_RECEIPT_SIMULATED' if old['digest']==m['digest'] else 'MESSAGE_DIGEST_CONFLICT'),dict(message_id=m['message_id'])
        d['inbox'][m['message_id']]=copy.deepcopy(m)
        m['recipient_persisted']=True
        m['status']='RECIPIENT_PERSISTED_SIMULATED'
        d['screen']='MESSAGE_RECEIVED_SIMULATED'
        return m['status'],dict(message_id=m['message_id'], persistence='IN_MEMORY_ONLY', human_read=False)

    def _apply(self,e):
        k=e['kind']; who=e['actor']; d=self.devices[who]; peer=B if who==A else A
        if k=='boot':
            d['screen']='PUBLIC_WELCOME'; return 'OFFLINE_PUBLIC_WELCOME',{}
        if k=='clock':
            d['screen']='PUBLIC_CLOCK'; return 'PUBLIC_CLOCK_SIMULATED',dict(virtual_ms=self.now)
        if k=='touch': return 'TOUCH_DISABLED',{}
        if k=='app_auth':
            if e.get('principal') not in ('FIC-U-A','FIC-U-B'): return 'FIXTURE_IDENTITY_ONLY',{}
            d['app_principal']=e['principal']; return 'APP_IDENTITY_FIXTURE_ASSERTED',{}
        if k=='app_logout':
            d['app_principal']=None; d['video']=None; d['pair_challenge']=None
            return 'APP_LOGGED_OUT',{}
        if k=='pair_begin':
            if not d['app_principal']: return 'APP_IDENTITY_REQUIRED',{}
            if d['app_principal']!=d['owner']: return 'OWNER_MISMATCH',{}
            self.pair_sequence+=1
            d['pair_challenge']='FIC-PAIR-'+str(self.pair_sequence)
            d['screen']='PAIR_PHYSICAL_CONFIRM_REQUIRED'
            return 'PAIR_PENDING_SIMULATED',dict(challenge=d['pair_challenge'])
        if k=='pair_confirm':
            if e.get('input')!='physical_button': return 'PHYSICAL_INPUT_REQUIRED',{}
            if not d['pair_challenge'] or e.get('challenge')!=d['pair_challenge']: return 'PAIR_CHALLENGE_MISMATCH',{}
            if d['app_principal']!=d['owner']: return 'OWNER_MISMATCH',{}
            d['bound']=True; d['pair_challenge']=None; d['screen']='BOUND_PUBLIC_IDLE'
            return 'BOUND_SIMULATED_OFFLINE_CAPABLE',{}
        if k=='private_video':
            if not d['bound'] or d['app_principal']!=d['owner']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            if e.get('choice')=='skip': return 'VIDEO_SKIPPED_BINDING_COMPLETE',{}
            if e.get('choice')!='play': return 'EXPLICIT_VIDEO_CHOICE_REQUIRED',{}
            d['video']='FIC-PRIVATE-VIDEO-DESCRIPTOR-'+who[-1]
            return 'PRIVATE_VIDEO_DESCRIPTOR_SIMULATED',dict(surface='APP_ONLY', media_bytes=False)
        if k=='network':
            online=boolean(e.get('online'))
            invalidated=[]
            if d['online'] and not online:
                # Local experiment: a sender disconnect ends pending cloud preview eligibility.
                # Keep its digest/challenge for audit; reconnect never revives the old preview.
                # Submitted/unknown messages and the nearby route keep their own receipt state.
                for p in self.proposals.values():
                    if (p['actor']==who and p['route']=='cloud_simulated' and
                            p['state']=='PREVIEW_SHOWN_SIMULATED' and p['message_id'] is None):
                        p['state']='NEEDS_NEW_PREVIEW'
                        p['invalidated_reason']='SENDER_DISCONNECTED_BEFORE_SUBMISSION'
                        invalidated.append(p['proposal_id'])
                if invalidated: d['screen']='MESSAGE_PREVIEW_INTERRUPTED_SIMULATED'
            d['online']=online
            return 'NETWORK_SIMULATED_ONLINE' if online else 'NETWORK_SIMULATED_OFFLINE',dict(
                auto_sent=0, auto_synced=False, invalidated_proposals=invalidated)
        if k=='sync':
            if not d['online']: return 'SYNC_OFFLINE_NO_CHANGE',{}
            if not d['bound']: return 'BINDING_REQUIRED',{}
            d['grant']={**self.authority, 'last_synced_ms':self.now}
            if not self.authority['encounter']: d['animation']=None
            return 'PERMISSION_SNAPSHOT_SYNCED_SIMULATED',dict(revision=self.authority['revision'])
        if k=='authority_revoke':
            if e.get('peer')!=peer: return 'FIXTURE_PEER_REQUIRED',{}
            self.authority.update(revision=self.authority['revision']+1, encounter=False, message=False)
            return 'AUTHORITY_REVOKED_DEVICES_NOT_YET_SYNCED',{}
        if k=='local_friends':
            d['local_friends']=boolean(e.get('enabled'))
            if not d['local_friends']: d['animation']=None
            return 'LOCAL_FRIEND_SWITCH_CHANGED_IMMEDIATELY',{}
        if k=='nearby':
            if e.get('peer')!=peer: return 'FIXTURE_PEER_REQUIRED',{}
            self.nearby=boolean(e.get('reachable'))
            if not self.nearby:
                for x in self.devices.values(): x['animation']=None
            return 'NEARBY_EDGE_SIMULATED',dict(reachable=self.nearby)
        if k=='auto_notice':
            if d['app_principal']!=d['owner'] or not d['bound']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            d['auto_notice']=True
            return 'AUTO_JOIN_NOTICE_SHOWN_SIMULATED',dict(preselected=True,effective=False)
        if k=='auto_confirm':
            enabled=boolean(e.get('enabled'))
            if enabled and not d['auto_notice']: return 'NOTICE_REQUIRED',{}
            if d['app_principal']!=d['owner'] or not d['bound']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            d['auto_enabled']=enabled
            return 'AUTO_JOIN_ENABLED_CONFIRMED' if enabled else 'AUTO_JOIN_DISABLED',{}
        if k=='activity_exit':
            rid=fixture_id(e.get('round_id'))
            r=d['rounds'].setdefault(rid,dict(joined=False,opted_out=False))
            r.update(joined=False,opted_out=True)
            return 'ROUND_EXITED_NO_AUTO_REJOIN',{}
        if k=='encounter':
            rid=fixture_id(e.get('round_id'))
            if e.get('peer')!=peer or not self._permission('encounter'): return 'FRIEND_PERMISSION_DENIED',{}
            if not self.nearby: return 'PEER_UNREACHABLE',{}
            for x in self.devices.values():
                x['animation']=dict(round_id=rid, name='FIC-TWO-STARS', stage='PLAY_SIMULATED')
                x['screen']='FRIEND_ENCOUNTER_ANIMATION_SIMULATED'
                r=x['rounds'].setdefault(rid,dict(joined=False,opted_out=False))
                if x['auto_enabled'] and x['online'] and self.authority['encounter'] and not r['opted_out']:
                    r['joined']=True
            return 'MUTUAL_ANIMATION_SIMULATED',dict(permission_basis='last_synced_bilateral_encounter_only',
                offline_revocation_risk='remote changes are unknown until sync',
                activity_acl='NOT_DEFINED_BY_FRIEND_PAIR_PERMISSION', round_id=rid)
        if k=='record':
            cmd=e.get('command')
            if not isinstance(cmd,dict) or 'kind' not in cmd or 'scope' in cmd: raise ValueError('record command required without scope')
            r=d['record'].dispatch(record_event(**cmd))
            return r['result'],dict(adapter='UNMODIFIED_TURNTABLE',record=r['state'])
        if k=='tick':
            ms=e.get('ms')
            if type(ms) is not int or ms<0: raise ValueError('nonnegative integer virtual ms required')
            for x in self.devices.values(): x['record'].dispatch(record_event('advance',ms=ms))
            self.now+=ms
            return 'VIRTUAL_TIME_ADVANCED',dict(virtual_ms=self.now)
        if k=='message_preview': return self._proposal(e)
        if k=='message_confirm': return self._confirm(e)
        if k=='message_cancel':
            p=self.proposals.get(e.get('proposal_id'))
            if not p or p['actor']!=who: return 'PROPOSAL_NOT_OWNED',{}
            if p['message_id']: return 'ALREADY_SUBMITTED_QUERY_ONLY',{}
            p['state']='CANCELLED'
            return 'CANCELLED_NOT_SENT',{}
        if k=='message_query':
            p=self.proposals.get(e.get('proposal_id'))
            if not p or p['actor']!=who: return 'QUERY_FORBIDDEN',{}
            if p['route']=='cloud_simulated' and not d['online']: return 'QUERY_OFFLINE_UNKNOWN',{}
            if p['route']=='nearby_ble_simulated' and not self.nearby: return 'DELIVERY_UNKNOWN_SIMULATED',{}
            m=self.messages.get(p['message_id'])
            if not m: return 'NOT_SUBMITTED',{}
            p['state']=m['status'] if m['cloud_committed'] else 'TRANSPORT_ACCEPTED_SIMULATED'
            return m['status'],dict(message_id=m['message_id'],human_read=False)
        if k=='deliver': return self._deliver(e)
        if k=='present':
            m=self.messages.get(e.get('message_id'))
            if not m or m['recipient']!=who or m['message_id'] not in d['inbox']: return 'NOT_RECEIVED',{}
            if not self._permission('message'): return 'FRIEND_PERMISSION_DENIED',{}
            if not m['presented']:
                m['presented']=True; d['present_count']+=1
            m['status']='PRESENTED_SIMULATED_NOT_HUMAN_READ'
            d['screen']='MESSAGE_PRESENTED_SIMULATED'
            return m['status'],dict(message_id=m['message_id'],human_read=False)
        if k=='voice_consent':
            if not d['bound'] or d['app_principal']!=d['owner']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            d['voice_consent']=boolean(e.get('enabled'))
            return 'VOICE_PROCESSING_CONSENT_CHANGED',dict(recording_retention_consent=False)
        if k=='voice_candidate':
            if not d['voice_consent']: return 'VOICE_PROCESSING_CONSENT_REQUIRED',{}
            if not d['online']: return 'OFFLINE_CLOUD_ASR_UNAVAILABLE',{}
            if e.get('candidate') not in CANDIDATES: return 'CANDIDATE_UNAVAILABLE',{}
            return 'SYNTHETIC_CANDIDATE_ONLY',dict(candidate=e['candidate'],asr_executed=False,recorded=False,retained=False)
        if k=='diagnostic_notice':
            if not d['bound'] or d['app_principal']!=d['owner']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            d['diagnostic_notice']=True
            return 'DIAGNOSTIC_NOTICE_SHOWN_SIMULATED',{}
        if k=='diagnostic_consent':
            enabled=boolean(e.get('enabled'))
            if not d['bound'] or d['app_principal']!=d['owner']: return 'APP_IDENTITY_AND_BINDING_REQUIRED',{}
            if enabled and not d['diagnostic_notice']: return 'NOTICE_REQUIRED',{}
            d['diagnostic_consent']=enabled
            return 'DIAGNOSTIC_CONSENT_CHANGED',dict(recorded=False,uploaded=False)
        if k=='diagnostic_metadata':
            if not d['diagnostic_consent']: return 'DIAGNOSTIC_CONSENT_REQUIRED',{}
            days=e.get('experiment_days')
            if days is None: return 'RETENTION_UNDECIDED_UPLOAD_DISABLED',{}
            if type(days) is not int or days not in (14,30): raise ValueError('explicit 14/30 experiment only')
            return 'DIAGNOSTIC_METADATA_EXPERIMENT_ONLY',dict(experiment_days=days,recorded=False,uploaded=False,
                synthetic_due_ms=self.now+days*86400000,product_default=None)
        raise ValueError('unknown simulation event kind: '+str(k))

    def dispatch(self,e):
        if not isinstance(e,dict) or e.get('scope')!=SCOPE or e.get('protocol_version')!=PROTOCOL or e.get('actor') not in self.devices:
            raise ValueError('versioned SYNTHETIC_ONLY fixture actor envelope required')
        e=copy.deepcopy(e)
        code,payload=self._apply(e)
        self.assert_invariants()
        row=dict(seq=len(self.trace)+1,event=e,code=code,payload=copy.deepcopy(payload),state=self.snapshot())
        self.trace.append(copy.deepcopy(row))
        return row

    def snapshot(self):
        devices={}
        for who,d in self.devices.items():
            devices[who]={k:copy.deepcopy(v) for k,v in d.items() if k not in ('record','pair_challenge')}
            devices[who]['record']=d['record'].snapshot()
        return dict(scope=SCOPE, protocol_version=PROTOCOL, virtual_ms=self.now,devices=devices,
                    nearby=self.nearby, authority=copy.deepcopy(self.authority),
                    proposals=copy.deepcopy(self.proposals), messages=copy.deepcopy(self.messages),
                    cloud_commits=sum(m['cloud_committed'] for m in self.messages.values()),
                    cloud_unsent_queue=[], product_undecided=copy.deepcopy(UNDECIDED),
                    verification='LOGIC_SIMULATION_ONLY')

    def assert_invariants(self):
        for d in self.devices.values():
            d['record'].assert_invariants()
            assert not d['auto_enabled'] or d['auto_notice']
            assert not d['diagnostic_consent'] or d['diagnostic_notice']
            for r in d['rounds'].values(): assert not (r['joined'] and r['opted_out'])
        for m in self.messages.values():
            assert m['cloud_committed']==(m['route']=='cloud_simulated')
            assert not m['presented'] or m['recipient_persisted']
        assert self.now==self.devices[A]['record'].now==self.devices[B]['record'].now
