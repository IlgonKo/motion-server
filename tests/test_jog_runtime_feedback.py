"""Evidence must describe transmitted PDO, including prepare/send separation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from motion_server.app.runtime import AxisRuntime


class JogRuntimeFeedbackTest(unittest.TestCase):
    def runtime(self):
        axis = SimpleNamespace(
            device_profile=SimpleNamespace(PROFILE_VELOCITY_MODE=3, CSP_MODE=8),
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
        controller = Mock(axis_count=1, trajectory_generators=[SimpleNamespace(command_velocity=0)],
                          csp_velocity_offset_by_axis=[True])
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

    def test_standstill_ignores_velocity_fields_not_used_by_the_sent_mode(self):
        runtime, axis = self.runtime()
        for mode, target, velocity, offset_enabled in (
            (1, 10, 20, True),   # PP
            (-3, 10, 20, True),  # Jog
            (6, 10, 20, True),   # Homing
            (3, 0, 20, True),    # PV uses only Target Velocity
            (8, 10, 0, False),   # CSP without Velocity Offset
        ):
            with self.subTest(mode=mode):
                axis.rxpdo.mode_of_operation = axis.txpdo.mode_of_operation_display = mode
                axis.rxpdo.profile_velocity = 100
                axis.rxpdo.target_velocity = target
                axis.rxpdo.velocity_offset = -15
                runtime.trajectory_generators[0].command_velocity = velocity
                runtime.motion_controller.csp_velocity_offset_by_axis[0] = offset_enabled
                for _ in range(6):
                    self.clock += .01
                    runtime.prepare_processdata()
                    runtime.send_processdata()
                    runtime.receive_processdata()
                self.assertTrue(runtime.standstill.confirmed(0))

    def test_nonzero_prepared_velocity_blocks_standstill_until_fresh_zero_window(self):
        runtime, axis = self.runtime()
        generator = runtime.trajectory_generators[0]
        axis.rxpdo.profile_velocity = 100
        for mode, target, offset, velocity in (
            (3, -1, 0, 0), (8, 0, 0, .01), (8, 0, -1, 0),
        ):
            axis.rxpdo.mode_of_operation = axis.txpdo.mode_of_operation_display = mode
            for _ in range(6):
                axis.rxpdo.target_velocity = target
                axis.rxpdo.velocity_offset = offset
                generator.command_velocity = velocity
                runtime.prepare_processdata()
                axis.rxpdo.target_velocity = axis.rxpdo.velocity_offset = 0
                generator.command_velocity = 0
                self.clock += .01
                runtime.send_processdata()
                runtime.receive_processdata()
            self.assertFalse(runtime.standstill.confirmed(0))
            for i in range(6):
                self.clock += .01
                runtime.prepare_processdata()
                runtime.send_processdata()
                runtime.receive_processdata()
                self.assertEqual(runtime.standstill.confirmed(0), i == 5)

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
        for _ in range(6):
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
