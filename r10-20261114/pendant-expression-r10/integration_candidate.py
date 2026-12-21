"""Optional A06 boundary observer + A08-styled projection over the existing engine.

Canonical results ALWAYS come from UnifiedSim. No external adapter can authorize,
commit, receive, or present a message here. The copied A06 adapter is only observed.
"""
import copy
from core import UnifiedSim, SCOPE, PROTOCOL, A, B
from vendor.a06_boundary.adapter import Adapter as A06Adapter

REVISION='freehand-expression-r10'

class IntegrationCandidate:
    def __init__(self):
        self.engine=UnifiedSim()
        self.boundary=A06Adapter()
        self.audit=[]

    def dispatch(self,envelope):
        # The original engine validates before the optional observer sees an event.
        row=self.engine.dispatch(envelope)
        e=row['event']
        if e['kind'] in ('network','message_preview'):
            audit=dict(seq=row['seq'],actor=e['actor'],kind=e['kind'],
                adapter='a06-python-adapter/0.1.0',role='OBSERVE_ONLY_NOT_AUTHORITY',canonical_code=row['code'])
            try:
                # Pass a copy: an observer cannot mutate a successfully returned business row.
                observed=self.boundary.dispatch(copy.deepcopy(e))
                offline_check=(e['kind']=='message_preview' and e.get('route')=='cloud_simulated'
                               and not row['state']['devices'][e['actor']]['online'])
                agrees=(observed['code']==row['code']) if offline_check or e['kind']=='network' else None
                audit.update(observed_code=observed['code'],offline_cloud_check=offline_check,agreement=agrees,
                             observer_status='MISMATCH' if agrees is False else 'OBSERVED')
            except Exception as exc:
                audit.update(observer_status='ERROR',observed_code=None,agreement=None,offline_cloud_check=False,
                             diagnostic=dict(type=type(exc).__name__,message=str(exc)))
            self.audit.append(audit)
        return row

    def snapshot(self):return self.engine.snapshot()

    def projection(self):return project(self.snapshot())

def project(state):
    """A08 presentation concepts mapped ONLY from unified state; no UI-local truth."""
    if state.get('scope')!=SCOPE or state.get('protocol_version')!=PROTOCOL:
        raise ValueError('unified synthetic snapshot required')
    people=[]
    for who in (A,B):
        d=state['devices'][who]
        video_allowed=d['bound'] and d['app_principal']==d['owner']
        people.append(dict(device=who,bound=d['bound'],online=d['online'],screen=d['screen'],
            public_offline_available=True,touch_enabled=False,private_video_allowed=video_allowed,
            auto_join_enabled=d['auto_enabled'],auto_join_notice=d['auto_notice'],
            record=copy.deepcopy(d['record']),animation=copy.deepcopy(d['animation']),
            received_messages=len(d['inbox']),presented_messages=d['present_count']))
    messages=[]
    for m in state['messages'].values():
        messages.append(dict(message_id=m['message_id'],route=m['route'],
            server_saved_simulated=m['cloud_committed'],
            recipient_saved_simulated=m['recipient_persisted'],
            device_presented_simulated=m['presented'],human_read=False))
    return dict(scope=SCOPE,revision=REVISION,virtual_ms=state['virtual_ms'],people=people,
                messages=messages,cloud_unsent_queue=copy.deepcopy(state['cloud_unsent_queue']),
                source='UnifiedSim.snapshot ONLY',a08_reuse='CSS/focus styling ONLY; no app/product/timing handlers',
                reconnect_preview_rule='LOCAL_EXPERIMENT_NOT_PRODUCT_DEFAULT')
