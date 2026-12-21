"""Compare copied A04 model; never replace the existing turntable implementation."""
import unittest
from core import UnifiedSim,event,A
from vendor.a04.a04_dock_state_machine import A04DockStateMachine,DockConfig,evaluate_power_budget_scenarios
class DockComparison(unittest.TestCase):
    def test_connected_idle_suppresses_disc_in_both_models(self):
        s=UnifiedSim();r=s.devices[A]['record'];s.dispatch(event('record',command={'kind':'bt_enable','explicit':True}));s.dispatch(event('record',command={'kind':'bt_connect','connection_id':'FIC-BT-COMPARE','wait_token':r.wait_token}));s.dispatch(event('record',command={'kind':'place','tag':'FIC-NFC-01'}))
        d=A04DockStateMachine(DockConfig(bt_unconnected_timeout_ms=5000));d.cmd_bt_switch(True);d.bt_peer_connect('FIC-PHONE');d.set_physical_disc_input(True,next(iter(d.cfg.valid_uid_map)));d.step(200)
        self.assertIsNone(r.playing);self.assertIsNone(d.active_track_id);self.assertFalse(d.display_record_ui);self.assertIsNone(r.snapshot()['display']['track'])
    def test_raw_debounce_and_trusted_removal_are_distinguished(self):
        s=UnifiedSim();s.dispatch(event('record',command={'kind':'place','tag':'FIC-NFC-01'}));s.dispatch(event('tick',ms=120))
        d=A04DockStateMachine(DockConfig(bt_unconnected_timeout_ms=5000));d.set_physical_disc_input(True,next(iter(d.cfg.valid_uid_map)));d.step(200)
        d.set_physical_disc_input(True,None);d.step(120);s.dispatch(event('record',command={'kind':'nfc_miss'}))
        self.assertIsNotNone(d.active_track_id);self.assertIsNotNone(s.devices[A]['record'].playing)
        d.set_physical_disc_input(False,None);d.step(260);s.dispatch(event('record',command={'kind':'remove'}))
        self.assertIsNone(d.active_track_id);self.assertIsNone(s.devices[A]['record'].playing)
    def test_modeled_peak_currents_exceed_2a_without_hardware_claim(self):
        rows=evaluate_power_budget_scenarios();peaks=[r for r in rows if r.total_current_ma in (2520,2940)]
        self.assertEqual({r.total_current_ma for r in peaks},{2520,2940});self.assertTrue(all(not r.within_2000ma_budget for r in peaks))
