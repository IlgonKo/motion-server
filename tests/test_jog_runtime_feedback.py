"""Evidence must describe transmitted PDO, including prepare/send separation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from motion_server.app.runtime import AxisRuntime


class JogRuntimeFeedbackTest(unittest.TestCase):
    def runtime(self):
        axis = SimpleNamespace(
            rxpdo=SimpleNamespace(mode_of_operation=1, controlword=15),
            txpdo=SimpleNamespace(statusword=0x27, mode_of_operation_display=1,
                                  actual_position=0, actual_velocity=0),
        )
        manager = SimpleNamespace(
            axis_devices=[axis], ethercat_master=SimpleNamespace(cycle_time=.01), axes=Mock(), prepare_processdata=Mock(),
            send_processdata=Mock(), receive_processdata=Mock(return_value=2),
            expected_wkc=lambda: 2,
        )
        self.clock = 0.0
        timer = patch("motion_server.app.runtime.time.monotonic", side_effect=lambda: self.clock)
        timer.start()
        self.addCleanup(timer.stop)
        controller = Mock(axis_count=1)
        return AxisRuntime(manager, controller), axis

    def test_prepared_old_command_cannot_confirm_new_live_rxpdo_values(self):
        runtime, axis = self.runtime()
        runtime.prepare_processdata()
        axis.rxpdo.mode_of_operation = -3
        axis.rxpdo.controlword = 0x101F
        runtime.send_processdata()
        runtime.receive_processdata()
        self.assertEqual(runtime.pdo_feedback_commands, ((1, 15),))
        self.assertEqual(runtime.pdo_feedback_cycle, 1)
        runtime.prepare_processdata()
        runtime.send_processdata()
        runtime.receive_processdata()
        self.assertEqual(runtime.pdo_feedback_commands, ((-3, 0x101F),))
        self.assertEqual(runtime.pdo_feedback_cycle, 2)

    def test_incomplete_wkc_does_not_confirm_output(self):
        runtime, axis = self.runtime()
        runtime.prepare_processdata()
        runtime.send_processdata()
        runtime.device_manager.receive_processdata.return_value = 1
        runtime.receive_processdata()
        self.assertFalse(runtime.pdo_feedback_valid)
        self.assertEqual(runtime.pdo_feedback_cycle, 0)
        self.assertEqual(runtime.pdo_feedback_commands, ())

    def test_standstill_requires_a_full_fresh_window_and_excludes_prepared_output(self):
        runtime, _ = self.runtime()
        runtime.prepare_processdata()
        boundary = runtime.pdo_command_boundary
        self.assertEqual(boundary, 1)
        for _ in range(11):
            self.clock += .01
            runtime.send_processdata()
            runtime.receive_processdata()
            runtime.prepare_processdata()
        self.assertTrue(runtime.standstill.confirmed(0))
        self.assertFalse(runtime.standstill.confirmed(0, after_cycle=boundary))
        runtime.receive_processdata()  # same transmission, so the window cannot advance
        self.assertFalse(runtime.standstill.confirmed(0, after_cycle=boundary))
        self.clock += .01
        runtime.send_processdata()
        runtime.receive_processdata()
        self.assertTrue(runtime.standstill.confirmed(0, after_cycle=boundary))
        runtime.device_manager.receive_processdata.return_value = 0
        runtime.receive_processdata()
        self.assertFalse(runtime.standstill.confirmed(0))

    def test_failed_send_cannot_advance_transmission_evidence(self):
        runtime, axis = self.runtime()
        runtime.prepare_processdata()
        runtime.device_manager.send_processdata.side_effect = OSError("send")
        with self.assertRaises(OSError): runtime.send_processdata()
        self.assertEqual(runtime.pdo_tx_cycle, 0)


if __name__ == "__main__":
    unittest.main()
