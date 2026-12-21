"""Integration-first checks through one public event API; all identities fictional."""
import copy, socket, unittest
from unittest.mock import patch
from core import UnifiedSim, event, A, B

def send(s, kind, actor=A, **kw):
    return s.dispatch(event(kind, actor, **kw))

def pair(s, who=A):
    send(s, 'app_auth', who, principal='FIC-U-' + who[-1])
    r = send(s, 'pair_begin', who)
    return send(s, 'pair_confirm', who, input='physical_button', challenge=r['payload']['challenge'])

def ready(online=True):
    s = UnifiedSim()
    for who in (A, B):
        pair(s, who)
        send(s, 'network', who, online=True)
        send(s, 'sync', who)
        send(s, 'network', who, online=online)
    send(s, 'nearby', A, peer=B, reachable=True)
    return s

def preview(s, route='cloud_simulated'):
    return send(s, 'message_preview', route=route, candidate='FIC-CANDIDATE-HELLO')['payload']

def confirm(s, p, actor=A, **kw):
    args = {k:p[k] for k in ('proposal_id','revision','digest','challenge')}
    args.update(input='physical_button')
    args.update(kw)
    return send(s, 'message_confirm', actor, **args)

class UnifiedIntegration(unittest.TestCase):
    def test_entire_offline_box_to_online_recipient(self):
        s = UnifiedSim()
        self.assertEqual(send(s, 'boot')['code'], 'OFFLINE_PUBLIC_WELCOME')
        self.assertFalse(s.snapshot()['devices'][A]['bound'])
        pair(s); pair(s, B)
        send(s, 'record', command={'kind':'place','tag':'FIC-NFC-01'})
        send(s, 'tick', ms=120)
        self.assertEqual(s.snapshot()['devices'][A]['record']['playing_track_simulated'], 'FIC-TRACK-01')
        send(s, 'record', command={'kind':'remove'})
        self.assertIsNone(s.snapshot()['devices'][A]['record']['playing_track_simulated'])
        for who in (A,B):
            send(s, 'network', who, online=True); send(s, 'sync', who)
            send(s, 'auto_notice', who); send(s, 'auto_confirm', who, enabled=True)
        send(s, 'nearby', peer=B, reachable=True)
        self.assertEqual(send(s, 'encounter', peer=B, round_id='FIC-R-1')['code'], 'MUTUAL_ANIMATION_SIMULATED')
        p = preview(s)
        self.assertEqual(len(s.messages), 0)
        r = confirm(s,p); mid=r['payload']['message_id']
        self.assertEqual(r['code'], 'COMMITTED_SIMULATED')
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'], 'RECIPIENT_PERSISTED_SIMULATED')
        self.assertEqual(send(s,'present',B,message_id=mid)['code'], 'PRESENTED_SIMULATED_NOT_HUMAN_READ')
        self.assertEqual(len(s.devices[B]['inbox']),1)

    def test_unbound_public_only_and_no_touch(self):
        s=UnifiedSim()
        self.assertEqual(send(s,'clock')['code'],'PUBLIC_CLOCK_SIMULATED')
        self.assertEqual(send(s,'private_video',choice='play')['code'],'APP_IDENTITY_AND_BINDING_REQUIRED')
        self.assertEqual(send(s,'touch')['code'],'TOUCH_DISABLED')
        self.assertEqual(send(s,'encounter',peer=B,round_id='FIC-R')['code'],'FRIEND_PERMISSION_DENIED')

    def test_pair_needs_matching_identity_and_physical_button(self):
        s=UnifiedSim()
        self.assertEqual(send(s,'pair_begin')['code'],'APP_IDENTITY_REQUIRED')
        send(s,'app_auth',principal='FIC-U-B')
        self.assertEqual(send(s,'pair_begin')['code'],'OWNER_MISMATCH')
        send(s,'app_auth',principal='FIC-U-A'); p=send(s,'pair_begin')['payload']
        self.assertEqual(send(s,'pair_confirm',input='touch',challenge=p['challenge'])['code'],'PHYSICAL_INPUT_REQUIRED')
        self.assertEqual(send(s,'pair_confirm',input='physical_button',challenge='bad')['code'],'PAIR_CHALLENGE_MISMATCH')
        self.assertFalse(s.devices[A]['bound'])

    def test_video_is_optional_app_only_and_rechecks_identity(self):
        s=UnifiedSim(); pair(s)
        self.assertEqual(send(s,'private_video',choice='skip')['code'],'VIDEO_SKIPPED_BINDING_COMPLETE')
        self.assertTrue(s.devices[A]['bound'])
        self.assertEqual(send(s,'private_video',choice='play')['code'],'PRIVATE_VIDEO_DESCRIPTOR_SIMULATED')
        send(s,'app_logout')
        self.assertEqual(send(s,'private_video',choice='play')['code'],'APP_IDENTITY_AND_BINDING_REQUIRED')

    def test_mutual_permission_and_no_offline_age_expiry(self):
        s=ready(False); send(s,'tick',ms=1000*86400*365)
        r=send(s,'encounter',peer=B,round_id='FIC-R')
        self.assertEqual(r['code'],'MUTUAL_ANIMATION_SIMULATED')
        self.assertIn('last_synced',r['payload']['permission_basis'])
        send(s,'local_friends',B,enabled=False)
        self.assertEqual(send(s,'encounter',peer=B,round_id='FIC-R2')['code'],'FRIEND_PERMISSION_DENIED')
        self.assertIsNone(s.devices[B]['animation'])

    def test_remote_revocation_is_unknown_until_sync(self):
        s=ready(False); send(s,'authority_revoke',peer=B)
        self.assertEqual(send(s,'encounter',peer=B,round_id='FIC-R')['code'],'MUTUAL_ANIMATION_SIMULATED')
        self.assertEqual(send(s,'sync')['code'],'SYNC_OFFLINE_NO_CHANGE')
        send(s,'network',online=True); send(s,'sync')
        self.assertEqual(send(s,'encounter',peer=B,round_id='FIC-R2')['code'],'FRIEND_PERMISSION_DENIED')

    def test_auto_preselected_needs_notice_and_confirmation(self):
        s=ready()
        send(s,'encounter',peer=B,round_id='FIC-R')
        self.assertFalse(s.devices[A]['rounds']['FIC-R']['joined'])
        self.assertEqual(send(s,'auto_confirm',enabled=True)['code'],'NOTICE_REQUIRED')
        send(s,'auto_notice'); send(s,'auto_confirm',enabled=True)
        send(s,'encounter',peer=B,round_id='FIC-R')
        self.assertTrue(s.devices[A]['rounds']['FIC-R']['joined'])

    def test_same_round_explicit_exit_cannot_auto_rejoin(self):
        s=ready(); send(s,'auto_notice'); send(s,'auto_confirm',enabled=True)
        send(s,'encounter',peer=B,round_id='FIC-R')
        send(s,'activity_exit',round_id='FIC-R')
        send(s,'encounter',peer=B,round_id='FIC-R')
        self.assertFalse(s.devices[A]['rounds']['FIC-R']['joined'])
        send(s,'encounter',peer=B,round_id='FIC-R2')
        self.assertTrue(s.devices[A]['rounds']['FIC-R2']['joined'])

    def test_offline_encounter_does_not_make_cloud_membership(self):
        s=ready(False); send(s,'auto_notice'); send(s,'auto_confirm',enabled=True)
        send(s,'encounter',peer=B,round_id='FIC-R')
        self.assertFalse(s.devices[A]['rounds']['FIC-R']['joined'])
        send(s,'network',online=True)
        self.assertFalse(s.devices[A]['rounds']['FIC-R']['joined'])

    def test_offline_cloud_no_queue_or_automatic_reconnect_send(self):
        s=ready(False)
        self.assertEqual(send(s,'message_preview',route='cloud_simulated',candidate='FIC-CANDIDATE-HELLO')['code'],'OFFLINE_NOT_QUEUED')
        send(s,'network',online=True)
        self.assertEqual(s.messages,{})
        self.assertEqual(s.proposals,{})
        self.assertEqual(s.snapshot()['cloud_unsent_queue'],[])

    def test_network_loss_after_preview_requires_new_preview(self):
        s=ready(); p=preview(s); send(s,'network',online=False)
        self.assertEqual(confirm(s,p)['code'],'OFFLINE_NOT_QUEUED')
        send(s,'network',online=True)
        self.assertEqual(confirm(s,p)['code'],'NEW_PREVIEW_REQUIRED')
        self.assertFalse(s.messages)

    def test_confirmation_binds_device_content_and_challenge(self):
        s=ready(); p=preview(s)
        self.assertEqual(confirm(s,p,actor=B)['code'],'CONFIRMATION_MISMATCH')
        self.assertEqual(confirm(s,p,digest='changed')['code'],'CONFIRMATION_MISMATCH')
        self.assertEqual(confirm(s,p,challenge='changed')['code'],'CONFIRMATION_MISMATCH')
        self.assertEqual(confirm(s,p,input='app_click')['code'],'PHYSICAL_INPUT_REQUIRED')
        self.assertFalse(s.messages)

    def test_expiry_cancel_and_revision_cannot_send(self):
        s=ready(); p=preview(s)
        self.assertEqual(confirm(s,p,revision=99)['code'],'CONFIRMATION_MISMATCH')
        send(s,'message_cancel',proposal_id=p['proposal_id'])
        self.assertEqual(confirm(s,p)['code'],'NEW_PREVIEW_REQUIRED')
        p=preview(s); send(s,'tick',ms=20000)
        self.assertEqual(confirm(s,p)['code'],'PROPOSAL_EXPIRED_EXPERIMENT')
        self.assertFalse(s.messages)

    def test_cloud_rechecks_authority_after_preview(self):
        s=ready(); p=preview(s); send(s,'authority_revoke',peer=B)
        self.assertEqual(confirm(s,p)['code'],'CURRENT_POLICY_DENIED')
        self.assertFalse(s.messages)

    def test_local_switch_after_preview_stops_send_immediately(self):
        for route in ('cloud_simulated','nearby_ble_simulated'):
            s=ready(); p=preview(s,route); send(s,'local_friends',B,enabled=False)
            self.assertEqual(confirm(s,p)['code'],'FRIEND_PERMISSION_DENIED')
            self.assertFalse(s.messages)

    def test_unknown_cloud_ack_queries_same_commit_without_resend(self):
        s=ready(); p=preview(s)
        r=confirm(s,p,simulate_ack_loss=True); mid=r['payload']['message_id']
        self.assertEqual(r['code'],'COMMIT_UNKNOWN_SIMULATED')
        self.assertEqual(confirm(s,p)['code'],'QUERY_ORIGINAL_ONLY')
        self.assertEqual(send(s,'message_query',proposal_id=p['proposal_id'])['code'],'COMMITTED_SIMULATED')
        self.assertEqual(len(s.messages),1)
        self.assertEqual(send(s,'message_query',B,proposal_id=p['proposal_id'])['code'],'QUERY_FORBIDDEN')
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'DUPLICATE_RECEIPT_SIMULATED')
        send(s,'present',B,message_id=mid); send(s,'present',B,message_id=mid)
        self.assertEqual(s.devices[B]['present_count'],1)

    def test_local_route_is_explicit_offline_and_no_cloud_commit(self):
        s=ready(False); p=preview(s,'nearby_ble_simulated'); r=confirm(s,p)
        self.assertEqual(r['code'],'TRANSPORT_ACCEPTED_SIMULATED')
        mid=r['payload']['message_id']
        self.assertFalse(s.devices[B]['inbox'])
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')
        self.assertEqual(s.snapshot()['cloud_commits'],0)

    def test_local_disconnect_is_unknown_no_cloud_fallback(self):
        s=ready(); p=preview(s,'nearby_ble_simulated'); mid=confirm(s,p)['payload']['message_id']
        send(s,'nearby',peer=B,reachable=False)
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'DELIVERY_UNKNOWN_SIMULATED')
        send(s,'network',online=True)
        self.assertEqual(s.snapshot()['cloud_commits'],0)
        self.assertFalse(s.devices[B]['inbox'])

    def test_local_no_peer_or_scope_denies_without_queue(self):
        s=ready(False); send(s,'nearby',peer=B,reachable=False)
        self.assertEqual(send(s,'message_preview',route='nearby_ble_simulated',candidate='FIC-CANDIDATE-HELLO')['code'],'PEER_UNREACHABLE')
        self.assertFalse(s.proposals)

    def test_committed_cloud_can_deliver_later_without_resubmission(self):
        s=ready(); p=preview(s); mid=confirm(s,p)['payload']['message_id']
        send(s,'network',B,online=False)
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_OFFLINE_COMMITTED_ONLY')
        send(s,'network',online=False); send(s,'network',B,online=True)
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')
        self.assertEqual(s.snapshot()['cloud_commits'],1)

    def test_recipient_cannot_receive_wrong_message_or_bypass_revocation(self):
        s=ready(); p=preview(s); mid=confirm(s,p)['payload']['message_id']
        self.assertEqual(send(s,'deliver',message_id=mid)['code'],'RECIPIENT_MISMATCH')
        send(s,'authority_revoke',peer=B)
        self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'CURRENT_POLICY_DENIED')
        self.assertFalse(s.devices[B]['inbox'])

    def test_bluetooth_idle_priority_and_record_removal(self):
        s=ready(); send(s,'record',command={'kind':'bt_enable','explicit':True})
        token=s.devices[A]['record'].wait_token
        send(s,'record',command={'kind':'bt_connect','connection_id':'FIC-BT-1','wait_token':token})
        send(s,'record',command={'kind':'place','tag':'FIC-NFC-01'}); send(s,'tick',ms=6000)
        st=s.snapshot()['devices'][A]['record']
        self.assertEqual(st['mode'],'BT_CONNECTED_IDLE')
        self.assertIsNone(st['display']['track']); self.assertIsNone(st['playing_track_simulated'])
        send(s,'record',command={'kind':'bt_disconnect','connection_id':'FIC-BT-1'})
        self.assertIsNone(s.devices[A]['record'].playing)
        send(s,'record',command={'kind':'confirm_record','explicit':True}); send(s,'tick',ms=120)
        self.assertIsNotNone(s.devices[A]['record'].playing)
        send(s,'record',command={'kind':'nfc_miss'})
        self.assertIsNotNone(s.devices[A]['record'].playing)
        send(s,'record',command={'kind':'remove'})
        self.assertIsNone(s.devices[A]['record'].playing)

    def test_voice_processing_independent_from_diagnostic_retention(self):
        s=ready()
        self.assertEqual(send(s,'voice_candidate',candidate='FIC-CANDIDATE-HELLO')['code'],'VOICE_PROCESSING_CONSENT_REQUIRED')
        send(s,'voice_consent',enabled=True)
        self.assertEqual(send(s,'voice_candidate',candidate='FIC-CANDIDATE-HELLO')['code'],'SYNTHETIC_CANDIDATE_ONLY')
        self.assertFalse(s.devices[A]['diagnostic_consent'])
        self.assertEqual(send(s,'diagnostic_metadata')['code'],'DIAGNOSTIC_CONSENT_REQUIRED')
        send(s,'diagnostic_notice'); send(s,'diagnostic_consent',enabled=True)
        self.assertEqual(send(s,'diagnostic_metadata')['code'],'RETENTION_UNDECIDED_UPLOAD_DISABLED')

    def test_diagnostic_14_30_are_explicit_metadata_experiments(self):
        for days in (14,30):
            s=ready(); send(s,'diagnostic_notice'); send(s,'diagnostic_consent',enabled=True)
            r=send(s,'diagnostic_metadata',experiment_days=days)
            self.assertEqual(r['payload']['experiment_days'],days)
            self.assertFalse(r['payload']['uploaded'])
            send(s,'diagnostic_consent',enabled=False)
            self.assertEqual(send(s,'diagnostic_metadata',experiment_days=days)['code'],'DIAGNOSTIC_CONSENT_REQUIRED')
            self.assertIsNone(s.snapshot()['product_undecided']['recording_retention_days'])

    def test_event_validation_rejects_real_or_unversioned_envelopes(self):
        s=UnifiedSim()
        for e in ({'kind':'boot'}, {**event('boot'), 'scope':'REAL'}, {**event('boot'), 'protocol_version':'0.1'}):
            with self.assertRaises(ValueError): s.dispatch(e)
        self.assertFalse(s.trace)

    def test_snapshots_and_proposals_do_not_alias_live_state(self):
        s=ready(); p=preview(s); saved=copy.deepcopy(p)
        p['digest']='tampered'
        st=s.snapshot(); st['devices'][A]['bound']=False
        self.assertTrue(s.devices[A]['bound'])
        self.assertEqual(confirm(s,saved)['code'],'COMMITTED_SIMULATED')

    def test_core_never_opens_network_or_media_devices(self):
        with patch.object(socket.socket,'connect',side_effect=AssertionError('NETWORK FORBIDDEN')), patch('builtins.open',side_effect=AssertionError('UNEXPECTED FILE IO')):
            s=ready(False); send(s,'encounter',peer=B,round_id='FIC-R')
            p=preview(s,'nearby_ble_simulated'); mid=confirm(s,p)['payload']['message_id']
            self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')

    def test_bx40_reconnect_without_offline_confirmation_invalidates_preview(self):
        s=ready(); p=preview(s)
        send(s,'network',online=False)
        self.assertEqual(s.snapshot()['proposals'][p['proposal_id']]['state'],'NEEDS_NEW_PREVIEW')
        send(s,'network',online=True)
        self.assertEqual(confirm(s,p)['code'],'NEW_PREVIEW_REQUIRED')
        self.assertFalse(s.messages)
        self.assertEqual(s.snapshot()['cloud_unsent_queue'],[])

    def test_bx40_sender_disconnect_invalidates_all_pending_cloud_previews(self):
        s=ready(); first=preview(s); second=preview(s)
        r=send(s,'network',online=False)
        self.assertEqual(r['payload']['invalidated_proposals'],[first['proposal_id'],second['proposal_id']])
        send(s,'network',online=True)
        for p in (first,second):
            self.assertEqual(confirm(s,p)['code'],'NEW_PREVIEW_REQUIRED')
        self.assertEqual(s.snapshot()['cloud_commits'],0)

    def test_bx40_new_preview_and_fresh_confirmation_after_reconnect_can_send(self):
        s=ready(); old=preview(s)
        send(s,'network',online=False); send(s,'network',online=True)
        fresh=preview(s)
        self.assertNotEqual(fresh['proposal_id'],old['proposal_id'])
        self.assertNotEqual(fresh['challenge'],old['challenge'])
        self.assertEqual(confirm(s,fresh,challenge=old['challenge'])['code'],'CONFIRMATION_MISMATCH')
        self.assertEqual(confirm(s,old)['code'],'NEW_PREVIEW_REQUIRED')
        self.assertEqual(confirm(s,fresh)['code'],'COMMITTED_SIMULATED')
        self.assertEqual(s.snapshot()['cloud_commits'],1)

    def test_bx40_committed_unknown_receipts_survive_sender_disconnect(self):
        for ack_loss in (False,True):
            s=ready(); p=preview(s); r=confirm(s,p,simulate_ack_loss=ack_loss)
            mid=r['payload']['message_id']; state=s.proposals[p['proposal_id']]['state']
            send(s,'network',online=False)
            self.assertEqual(s.proposals[p['proposal_id']]['state'],state)
            self.assertEqual(send(s,'message_query',proposal_id=p['proposal_id'])['code'],'QUERY_OFFLINE_UNKNOWN')
            send(s,'network',online=True)
            self.assertEqual(confirm(s,p)['code'],'QUERY_ORIGINAL_ONLY')
            self.assertEqual(send(s,'message_query',proposal_id=p['proposal_id'])['payload']['message_id'],mid)
            self.assertEqual(send(s,'deliver',B,message_id=mid)['code'],'RECIPIENT_PERSISTED_SIMULATED')
            self.assertEqual(s.devices[B]['present_count'],0)
            send(s,'present',B,message_id=mid)
            self.assertEqual(s.devices[B]['present_count'],1)
            send(s,'network',online=False); send(s,'network',online=True)
            self.assertEqual(send(s,'message_query',proposal_id=p['proposal_id'])['code'],'PRESENTED_SIMULATED_NOT_HUMAN_READ')
            self.assertEqual(confirm(s,p)['code'],'QUERY_ORIGINAL_ONLY')
            self.assertEqual(s.snapshot()['cloud_commits'],1)

    def test_bx40_receiver_disconnect_does_not_invalidate_sender_preview(self):
        s=ready(); p=preview(s)
        send(s,'network',B,online=False); send(s,'network',B,online=True)
        self.assertEqual(s.proposals[p['proposal_id']]['state'],'PREVIEW_SHOWN_SIMULATED')
        self.assertEqual(confirm(s,p)['code'],'COMMITTED_SIMULATED')

    def test_bx40_nearby_preview_is_independent_from_cloud_network(self):
        s=ready(); p=preview(s,'nearby_ble_simulated')
        send(s,'network',online=False); send(s,'network',online=True)
        self.assertEqual(confirm(s,p)['code'],'TRANSPORT_ACCEPTED_SIMULATED')
        self.assertEqual(s.snapshot()['cloud_commits'],0)

if __name__ == '__main__': unittest.main(verbosity=2)
