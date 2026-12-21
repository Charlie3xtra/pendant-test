"""Integration tests compare full baseline outputs and protect narrow reuse boundaries."""
import copy,unittest
from core import UnifiedSim,event,A,B
from integration_candidate import IntegrationCandidate,project
from scenarios import all_scenarios

def ready(c):
    for who in (A,B):
        c.dispatch(event('app_auth',who,principal='FIC-U-'+who[-1]))
        p=c.dispatch(event('pair_begin',who))['payload']
        c.dispatch(event('pair_confirm',who,input='physical_button',challenge=p['challenge']))
        c.dispatch(event('network',who,online=True));c.dispatch(event('sync',who))
    c.dispatch(event('nearby',peer=B,reachable=True))

def preview(c,route='cloud_simulated'):
    return c.dispatch(event('message_preview',route=route,candidate='FIC-CANDIDATE-HELLO'))['payload']

def confirm(c,p,**kw):
    return c.dispatch(event('message_confirm',input='physical_button',
        **{k:p[k] for k in ('proposal_id','revision','digest','challenge')},**kw))

class CandidateTests(unittest.TestCase):
    def test_observer_exception_does_not_hide_successful_business_result(self):
        c=IntegrationCandidate();baseline=UnifiedSim()
        class Broken:
            def dispatch(self,e):raise RuntimeError('FIC_OBSERVER_UNAVAILABLE')
        c.boundary=Broken();e=event('network',online=True)
        self.assertEqual(c.dispatch(e),baseline.dispatch(e));self.assertEqual(c.snapshot(),baseline.snapshot())
        self.assertEqual(c.audit[-1]['observer_status'],'ERROR')
        self.assertEqual(c.audit[-1]['diagnostic']['message'],'FIC_OBSERVER_UNAVAILABLE')
        self.assertEqual(len(c.engine.trace),1)

    def test_observer_mismatch_is_diagnostic_not_business_failure(self):
        c=IntegrationCandidate();baseline=UnifiedSim()
        class Wrong:
            def dispatch(self,e):return {'code':'FIC_WRONG_OBSERVATION'}
        c.boundary=Wrong();e=event('network',online=True)
        self.assertEqual(c.dispatch(e),baseline.dispatch(e));self.assertFalse(c.audit[-1]['agreement'])
        self.assertEqual(c.audit[-1]['observer_status'],'MISMATCH')

    def test_mutating_observer_cannot_change_returned_event(self):
        c=IntegrationCandidate();baseline=UnifiedSim()
        class Mutates:
            def dispatch(self,e):e['online']=False;raise RuntimeError('FIC_MUTATING_OBSERVER')
        c.boundary=Mutates();e=event('network',online=True)
        self.assertEqual(c.dispatch(e),baseline.dispatch(e));self.assertTrue(c.snapshot()['devices'][A]['online'])

    def test_all_seven_scenarios_exactly_preserve_baseline_outputs(self):
        observed=0
        for story in all_scenarios():
            c=IntegrationCandidate()
            for frame in story['trace']:
                self.assertEqual(c.dispatch(frame['event']),frame)
            self.assertEqual(c.snapshot(),story['final'])
            observed+=len([r for r in c.audit if r['offline_cloud_check']])
        self.assertGreater(observed,0)

    def test_a06_online_not_implemented_does_not_replace_canonical_preview(self):
        c=IntegrationCandidate();ready(c);p=preview(c)
        self.assertIn('digest',p)
        self.assertEqual(c.audit[-1]['observed_code'],'AUTHORITY_RESOLUTION_NOT_IMPLEMENTED')
        self.assertEqual(c.audit[-1]['canonical_code'],'PREVIEW_SHOWN_SIMULATED')
        self.assertEqual(confirm(c,p)['code'],'COMMITTED_SIMULATED')

    def test_a06_fixture_commands_cannot_create_grants_or_receipts_in_candidate(self):
        for kind,kw in (('sync_fixture',{'grant':'ACTIVE'}),('grant_check_fixture',{}),
                        ('receipt_fixture',{'message_id':'FIC-M-1','layer':'RECIPIENT_PERSISTED_SIMULATED'})):
            c=IntegrationCandidate()
            with self.assertRaises(ValueError):c.dispatch(event(kind,**kw))
            self.assertEqual(c.audit,[])
            self.assertFalse(c.snapshot()['messages'])

    def test_projection_preserves_three_receipt_layers_and_no_human_read(self):
        c=IntegrationCandidate();ready(c);p=preview(c);mid=confirm(c,p)['payload']['message_id']
        m=c.projection()['messages'][0]
        self.assertEqual((m['server_saved_simulated'],m['recipient_saved_simulated'],m['device_presented_simulated']),(True,False,False))
        c.dispatch(event('deliver',B,message_id=mid));m=c.projection()['messages'][0]
        self.assertEqual((m['server_saved_simulated'],m['recipient_saved_simulated'],m['device_presented_simulated']),(True,True,False))
        c.dispatch(event('present',B,message_id=mid));m=c.projection()['messages'][0]
        self.assertTrue(m['device_presented_simulated']);self.assertFalse(m['human_read'])

    def test_nearby_projection_cannot_claim_cloud_save(self):
        c=IntegrationCandidate();ready(c);c.dispatch(event('network',online=False))
        p=preview(c,'nearby_ble_simulated');confirm(c,p)
        m=c.projection()['messages'][0]
        self.assertEqual(m['route'],'nearby_ble_simulated')
        self.assertFalse(m['server_saved_simulated']);self.assertFalse(m['recipient_saved_simulated'])

    def test_private_video_projection_requires_both_app_identity_and_binding(self):
        c=IntegrationCandidate()
        self.assertTrue(c.projection()['people'][0]['public_offline_available'])
        self.assertFalse(c.projection()['people'][0]['private_video_allowed'])
        ready(c);self.assertTrue(c.projection()['people'][0]['private_video_allowed'])
        c.dispatch(event('app_logout'));self.assertFalse(c.projection()['people'][0]['private_video_allowed'])

    def test_reconnect_experiment_and_submitted_unknown_result_survive_projection(self):
        c=IntegrationCandidate();ready(c);old=preview(c)
        c.dispatch(event('network',online=False));c.dispatch(event('network',online=True))
        self.assertEqual(confirm(c,old)['code'],'NEW_PREVIEW_REQUIRED')
        p=preview(c);mid=confirm(c,p,simulate_ack_loss=True)['payload']['message_id']
        c.dispatch(event('network',online=False));c.dispatch(event('network',online=True))
        self.assertEqual(confirm(c,p)['code'],'QUERY_ORIGINAL_ONLY')
        self.assertEqual(c.dispatch(event('message_query',proposal_id=p['proposal_id']))['payload']['message_id'],mid)
        self.assertEqual(c.projection()['reconnect_preview_rule'],'LOCAL_EXPERIMENT_NOT_PRODUCT_DEFAULT')

    def test_projection_and_observer_cannot_mutate_engine_or_returned_snapshots(self):
        c=IntegrationCandidate();ready(c);before=c.snapshot();view=c.projection()
        view['people'][0]['bound']=False
        self.assertEqual(c.snapshot(),before)
        c.boundary.dispatch(event('receipt_fixture',message_id='FIC-M-FAKE',layer='RECIPIENT_PERSISTED_SIMULATED'))
        self.assertEqual(c.snapshot(),before)
        self.assertEqual(c.projection()['messages'],[])

if __name__=='__main__':unittest.main(verbosity=2)
