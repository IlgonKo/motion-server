import unittest
from unittest.mock import patch

from configuration import CspInterpolationMode
from configuration.bus import DeviceRole
from configuration.models import (
    BackendType,
    BusDeviceConfig,
    CmmtDeviceConfig,
    CommandLogConfig,
    CspCommandStepLogConfig,
    CspProfile,
    CycleConfig,
    CycleStatsLogConfig,
    DistributedClockConfig,
    EtherCATConfig,
    LoggingConfig,
    MotionConfig,
    PositionFeedbackLagLogConfig,
    PreLoggingConfig,
    StatusLogConfig,
    TrajectoryLogConfig,
    VelocityAnomalyLogConfig,
)
from device.cmmt.non_pdo_configuration import CMMT_NON_PDO_CONFIGURATIONS
from motion_server.app.cycle import exchange
from motion_server.app.startup import create_axis_runtime, refresh_axis_parameter_cache
from motion_server.control.setpoint_output import command_profile_velocities
from motion_server.control.motion_admission import axis_motion_idle, require_motion_idle, update_motion_reservations
from motion_server.failure import (
    InvalidStateException, LimitViolationException, OperationConflictException, OperationTimeoutException,
)
from motion_server.handlers.command.axis_settings import set_mode
from motion_server.handlers.command.axis_state import stop_motion_axes


class VelocityCommandContractTest(unittest.TestCase):
    def test_move_vel_accepts_mixed_linear_and_rotary_axes(self):
        runtime, state = self._runtime_state()

        pending = command_profile_velocities(
            runtime,
            state,
            [0, 1],
            [10, 10000],
            "system/axes/move_vel",
            None,
        )

        self.assertIsNone(pending.poll())
        self.finish_command(runtime, pending)

        self.assertEqual(runtime.slaves[0].rxpdo.target_velocity, 10)
        self.assertEqual(runtime.slaves[1].rxpdo.target_velocity, 10000)
        self.assertEqual(state["motion_modes"], ["pv", "pv"])

    def finish_command(self, runtime, pending):
        for _ in range(12):
            exchange(runtime, sleep_after=False)
            if pending.poll() is not None:
                return
        self.fail("The command output was not confirmed")

    def test_confirmed_pv_updates_zero_and_signed_velocity_without_waiting_for_standstill(self):
        runtime, state = self._runtime_state()
        command = "system/axes/move_vel"
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0, 1], [0, 0], command))
        with patch.object(runtime.standstill, "confirmed", side_effect=AssertionError("standstill consulted")):
            for vector in ([0, 0], [10, 0], [25, 500], [0, 500], [5, 0], [0, 0], [-8, 0]):
                with self.subTest(vector=vector):
                    pending = command_profile_velocities(runtime, state, [0, 1], vector, command)
                    self.assertIsNone(pending.poll())
                    self.finish_command(runtime, pending)
                    self.assertEqual(list(runtime.pdo_feedback_target_velocities), vector)
                    for axis, velocity in enumerate(vector):
                        if velocity:
                            self.assertFalse(axis_motion_idle(runtime, state, axis))

    def test_move_vel_rejects_pp_until_explicit_mode_change_is_confirmed(self):
        runtime, state = self._runtime_state(pv_axes=())
        command = "system/axis/move_vel"
        with patch.object(runtime.logger, "status") as log:
            with self.assertRaises(InvalidStateException) as rejected:
                command_profile_velocities(runtime, state, [0], [10], command)
            self.assertEqual(rejected.exception.state, "pv_mode_unconfirmed")
            self.assertEqual(runtime.slaves[0].rxpdo.mode_of_operation, 1)
            self.assertEqual(runtime.slaves[0].rxpdo.target_velocity, 0)

            mode = set_mode({"cmd": "system/axis/mode", "axis": 0, "mode": "pv"}, runtime, state)
            self.assertIsNone(mode.poll())
            log.assert_not_called()
            self.finish_command(runtime, mode)
            log.assert_called_once_with("Motion mode changed axes=[0] to PV modes=['pv', 'pp']")

            self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [10], command))
            log.assert_called_once()

    def test_move_vel_rejects_mixed_mode_vector_and_preserves_running_axis(self):
        runtime, state = self._runtime_state(pv_axes=(0,))
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [8], "system/axis/move_vel"))
        modes = [slave.rxpdo.mode_of_operation for slave in runtime.slaves]

        with self.assertRaises(InvalidStateException) as rejected:
            command_profile_velocities(runtime, state, [0, 1], [20, 0], "system/axes/move_vel")

        self.assertEqual(rejected.exception.state, "pv_mode_unconfirmed")
        self.assertEqual([slave.rxpdo.target_velocity for slave in runtime.slaves], [8, 0])
        self.assertEqual([slave.rxpdo.mode_of_operation for slave in runtime.slaves], modes)
        self.assertEqual(state["motion_modes"], ["pv", "pp"])

    def test_move_vel_requires_matching_drive_mode_display(self):
        runtime, state = self._runtime_state()
        runtime.slaves[1].txpdo.mode_of_operation_display = 1

        with self.assertRaises(InvalidStateException) as rejected:
            command_profile_velocities(runtime, state, [0, 1], [10, 0], "system/axes/move_vel")

        self.assertEqual(rejected.exception.state, "pv_mode_unconfirmed")
        self.assertEqual([slave.rxpdo.target_velocity for slave in runtime.slaves], [0, 0])

    def test_mode_confirmation_timeout_logs_failure_once(self):
        runtime, state = self._runtime_state(pv_axes=())
        with patch.object(runtime.logger, "status") as log:
            pending = set_mode({"cmd": "system/axis/mode", "axis": 0, "mode": "pv"}, runtime, state)
            with patch("motion_server.control.drive_mode_transition.time.monotonic", return_value=float("inf")):
                with self.assertRaises(OperationTimeoutException):
                    pending.poll()
            pending.cancel()
            log.assert_called_once()
            self.assertIn("Motion mode change failed axes=[0] requested=PV", log.call_args.args[0])
            self.assertIn("mode_display", log.call_args.args[0])
        self.assertEqual(runtime.slaves[0].rxpdo.mode_of_operation, 1)
        self.assertEqual(state["motion_modes"], ["pp", "pp"])

    def test_zero_velocity_gates_mode_change_but_allows_another_pv_update(self):
        runtime, state = self._runtime_state()
        command = "system/axis/move_vel"
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [8], command))
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [0], command))
        with self.assertRaises(OperationConflictException):
            require_motion_idle(runtime, state, [0], "system/axis/mode")
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [-8], command))
        self.assertEqual(runtime.pdo_feedback_target_velocities[0], -8)

    def test_stop_cancels_pending_pv_update_and_gates_new_command_even_after_invalid_feedback(self):
        runtime, state = self._runtime_state()
        command = "system/axis/move_vel"
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [8], command))
        pending = command_profile_velocities(runtime, state, [0], [20], command)
        with self.assertRaises(OperationConflictException):
            command_profile_velocities(runtime, state, [0], [25], command)

        runtime._invalidate_pdo_feedback()
        # The in-flight vector is cancelled rather than sent after Stop.
        stop_motion_axes(runtime, state, [0])
        with self.assertRaises(InvalidStateException):
            pending.poll()
        exchange(runtime, sleep_after=False)
        self.assertEqual(runtime.pdo_feedback_target_velocities[0], 0)
        with self.assertRaises(OperationConflictException):
            command_profile_velocities(runtime, state, [0], [-8], command)
        for _ in range(50):
            exchange(runtime)
            update_motion_reservations(runtime, state)
            if not state.get("_motion_reservations"):
                break
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [-8], command))
        self.assertEqual(runtime.pdo_feedback_target_velocities[0], -8)

    def test_stop_with_invalid_feedback_still_protects_idle_pv(self):
        runtime, state = self._runtime_state()
        command = "system/axis/move_vel"
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0], [0], command))
        runtime._invalidate_pdo_feedback()
        stop_motion_axes(runtime, state, [0])
        exchange(runtime, sleep_after=False)
        with self.assertRaises(OperationConflictException):
            command_profile_velocities(runtime, state, [0], [10], command)

    def test_steady_pv_validates_entire_vector_before_applying_it(self):
        runtime, state = self._runtime_state()
        command = "system/axes/move_vel"
        self.finish_command(runtime, command_profile_velocities(runtime, state, [0, 1], [8, 0], command))
        with self.assertRaises(LimitViolationException):
            command_profile_velocities(runtime, state, [0, 1], [25, 60000], command)
        with patch.object(runtime, "pdo_feedback_time", 0.0):
            with self.assertRaises(InvalidStateException):
                command_profile_velocities(runtime, state, [0, 1], [25, 0], command)
        # The PDO controlword may have been changed before the drive reports it.
        runtime.slaves[1].rxpdo.controlword = 0x0007
        with self.assertRaises(InvalidStateException):
            command_profile_velocities(runtime, state, [0, 1], [25, 0], command)
        self.assertEqual([slave.rxpdo.target_velocity for slave in runtime.slaves], [8, 0])

    def test_move_vel_rejects_velocity_above_axis_motion_limit(self):
        runtime, state = self._runtime_state()

        with self.assertRaises(LimitViolationException) as context:
            command_profile_velocities(
                runtime,
                state,
                [0],
                [101],
                "system/axis/move_vel",
                None,
            )

        self.assertEqual(context.exception.field, "axis 0 target_velocity")
        self.assertEqual(context.exception.maximum, 100.0)

    def test_move_vel_validates_pdo_fields_before_writing_any_axis(self):
        runtime, state = self._runtime_state()

        def require_fields(runtime_value, mode_name, axis_index):
            if axis_index == 1:
                raise RuntimeError("axis 1 target_velocity missing")

        with patch(
            "motion_server.control.setpoint_output.require_pdo_fields_for_mode",
            side_effect=require_fields,
        ):
            with self.assertRaisesRegex(RuntimeError, "axis 1 target_velocity missing"):
                command_profile_velocities(
                    runtime,
                    state,
                    [0, 1],
                    [10, 10000],
                    "system/axes/move_vel",
                    None,
                )

        self.assertEqual(runtime.slaves[0].rxpdo.target_velocity, 0)
        self.assertEqual(runtime.slaves[1].rxpdo.target_velocity, 0)
        self.assertEqual(state["motion_modes"], ["pv", "pv"])

    def test_linear_axis_metadata_marks_velocity_mode_available(self):
        runtime, _state = self._runtime_state()

        metadata = runtime.device_manager.axes.unit_metadata()

        self.assertEqual(metadata[0]["motion_kind"], "linear")
        self.assertTrue(metadata[0]["pv_allowed"])
        self.assertEqual(metadata[0]["velocity_unit"], "mm/s")
        self.assertEqual(metadata[1]["motion_kind"], "rotary")
        self.assertTrue(metadata[1]["pv_allowed"])
        self.assertEqual(metadata[1]["velocity_unit"], "deg/s")

    def _runtime_state(self, *, pv_axes=(0, 1)):
        runtime = create_axis_runtime(
            EtherCATConfig(
                BackendType.MOCK,
                "",
                None,
                CycleConfig(0.01, 0.0),
                DistributedClockConfig(
                    False,
                    0,
                    False,
                    False,
                    0,
                    0.0,
                    0.0,
                    0.0,
                ),
            ),
            MotionConfig(
                "pp",
                CspProfile.QUINTIC,
                100000.0,
                CspInterpolationMode.CSP,
                False,
            ),
            LoggingConfig(
                CommandLogConfig(False),
                StatusLogConfig(False, 1.0),
                CycleStatsLogConfig(False, 1.0),
                TrajectoryLogConfig(False, False),
                VelocityAnomalyLogConfig(False, 0.0, 0.0, 1.0),
                PositionFeedbackLagLogConfig(False, 1.0),
                CspCommandStepLogConfig(False, 0.0, 0.0),
                PreLoggingConfig(False, 0),
            ),
            (
                BusDeviceConfig(
                    0,
                    DeviceRole.AXIS,
                    "cmmt_as",
                    None,
                    CmmtDeviceConfig(
                        "cmmt_as",
                        0,
                        "motion_server_default",
                        CMMT_NON_PDO_CONFIGURATIONS["linear_mm"],
                    ),
                ),
                BusDeviceConfig(
                    1,
                    DeviceRole.AXIS,
                    "cmmt_as",
                    None,
                    CmmtDeviceConfig(
                        "cmmt_as",
                        1,
                        "motion_server_default",
                        CMMT_NON_PDO_CONFIGURATIONS["rotary_deg"],
                    ),
                ),
            ),
        )
        runtime.connect(target_state="preop")
        runtime.enter_operational()
        for axis_index in range(2):
            refresh_axis_parameter_cache(runtime, axis_index)
        runtime.device_manager.axes.configure_unit_conversion(
            runtime.axis_parameters.user_position_units,
            runtime.axis_parameters.converting_unit_exponents,
        )
        for axis, slave in enumerate(runtime.slaves):
            profile = runtime.device_manager.axis_devices[axis].device_profile
            profile.configure_mode_code(runtime, axis, profile.PROFILE_POSITION_MODE)
        for word in (0x0006, 0x0007, 0x000F):
            for slave in runtime.slaves:
                slave.rxpdo.controlword = word
            exchange(runtime, cycles=4, sleep_after=False)
        exchange(runtime, cycles=12)
        runtime.set_axis_motion_limits(0, 100, 1000, 1000, 1)
        runtime.set_axis_motion_limits(1, 50, 1000, 1000, 1)
        state = {
            "axis_devices": runtime.device_manager.axes,
            "motion_modes": ["pp", "pp"],
            "target_positions": [0, 0],
        }
        for axis in pv_axes:
            pending = set_mode({"cmd": "system/axis/mode", "axis": axis, "mode": "pv"}, runtime, state)
            self.finish_command(runtime, pending)
        return runtime, state


if __name__ == "__main__":
    unittest.main()
