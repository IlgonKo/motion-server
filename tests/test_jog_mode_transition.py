"""TD-046: cyclic Jog phases, button release, cancellation and deadlines."""
import json
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from configuration.models import StandstillConfig
from device.cmmt.profile import CMMTASDeviceProfile
from motion_server.api.deferred import DeferredResponse
from motion_server.api.router import request_response
from motion_server.app.client_transport import service_client
from motion_server.app.standstill import StandstillFeedback
from motion_server.control.axis_operations import hold_faulted_axes
from motion_server.control.motion_admission import update_motion_reservations
from motion_server.failure import (
    AuthorityRequiredException, InvalidStateException, OperationConflictException,
    OperationTimeoutException, OperationException,
)
from motion_server.handlers.command.axis_state import disable, enable, stop_axes
from motion_server.handlers.command.jog import (
    RESTORE_MODE_TIMEOUT, cancel_all_jog_transitions, start_jog, stop_jog,
)


STANDSTILL_SAMPLES = 6  # Five 10 ms intervals.


class JogRuntime:
    def __init__(self, clock, modes=("pp", "pv"), missing=None):
        self.clock = clock
        self.cycle_time = .01
        self.slaves = []
        for mode in modes:
            profile = object.__new__(CMMTASDeviceProfile)
            code = profile.mode_code(mode)
            self.slaves.append(SimpleNamespace(
                device_profile=profile,
                rxpdo=SimpleNamespace(mode_of_operation=code, controlword=15,
                    target_position=0, target_velocity=0, velocity_offset=0,
                    has_field=lambda name: name != missing),
                txpdo=SimpleNamespace(mode_of_operation_display=code,
                    statusword=0x27, actual_position=0, actual_velocity=0),
            ))
        self.pdo_tx_cycle = self.pdo_feedback_cycle = 0
        self.pdo_session_generation = 0
        self.pdo_session_active = True
        self.standstill = StandstillFeedback(len(self.slaves))
        self.sent = []
        for _ in range(STANDSTILL_SAMPLES):
            self.frame()
        self.sent.clear()
        self.sdo = Mock()
        self.logger = Mock()
        self.exchange = Mock(side_effect=AssertionError("blocking exchange"))
        self.prepare_processdata = self.send_processdata = self.receive_processdata = self.exchange

    @property
    def pdo_command_boundary(self):
        return self.pdo_tx_cycle

    def commands(self):
        return tuple((s.rxpdo.mode_of_operation, s.rxpdo.controlword) for s in self.slaves)

    def frame(self, *, adopt_mode=True, dt=.01, valid=True):
        self.clock[0] += dt
        self.pdo_tx_cycle += 1
        self.pdo_transmit_time = self.clock[0]
        self.pdo_feedback_valid = valid
        commands = self.commands()
        self.pdo_sent_commands = commands
        self.sent.append(commands)
        if valid:
            self.pdo_feedback_cycle = self.pdo_tx_cycle
            self.pdo_feedback_time = self.clock[0]
            self.pdo_feedback_commands = commands
            if adopt_mode:
                for s in self.slaves:
                    s.txpdo.mode_of_operation_display = s.rxpdo.mode_of_operation
            self.standstill.observe(self.pdo_feedback_cycle, self.slaves, commands,
                                    velocity_active=[mode == 3 and axis.rxpdo.target_velocity != 0
                                                     for (mode, _), axis in zip(commands, self.slaves)],
                                    observed_at=self.pdo_feedback_time, cycle_time=self.cycle_time)
        else:
            self.standstill.invalidate(self.pdo_tx_cycle)

    def hold_axes(self, positions, axes):
        result = list(positions)
        for axis in axes:
            result[axis] = self.slaves[axis].txpdo.actual_position
            self.slaves[axis].rxpdo.target_position = result[axis]
        return result

    def sync_velocity_command(self, *args): pass
    def sync_trajectory_to_actual_position(self, *args): pass
    def set_target_positions(self, *args): pass
    def axis_csp_velocity_offset_enabled(self, axis): return False
    def transport_available(self): return True


class JogModeTransitionTest(unittest.TestCase):
    def setUp(self):
        self.clock = [10.]
        self.clock_patch = patch("motion_server.handlers.command.jog.time.monotonic",
                                 side_effect=lambda: self.clock[0])
        self.clock_patch.start()
        self.addCleanup(self.clock_patch.stop)
        self.runtime = JogRuntime(self.clock)
        self.state = dict(motion_modes=["pp", "pv"], motion_mode="mixed",
                          jog_previous_modes=[None, None], target_positions=[0, 0],
                          command_authority_owner=1, homing={"active": False},
                          trajectory={"active": False})
        self.client = {"id": 1}
    def start(self, axis=0, direction="positive"):
        return start_jog({"cmd": "system/axis/jog_start", "axis": axis,
                          "direction": direction, "speed": "fast"},
                         self.runtime, self.state, self.client)
    def stop(self, axis=0):
        return stop_jog({"cmd": "system/axis/jog_stop", "axis": axis},
                        self.runtime, self.state, self.client)
    def advance(self, deferred, n=30):
        for _ in range(n):
            self.runtime.frame()
            result = deferred.poll()
            if result is not None:
                return result
        self.fail("transition did not finish")
    def poll_frames(self, pending, count, **feedback):
        for _ in range(count):
            self.runtime.frame(**feedback)
            self.assertIsNone(pending.poll())

    def running(self, axis=0):
        deferred = self.start(axis)
        self.advance(deferred)
        return self.runtime.slaves[axis]
    def test_entry_uses_confirmed_mode_then_actual_transmission_without_sdo(self):
        pending = self.start()
        self.assertIsInstance(pending, DeferredResponse)
        self.assertIsNone(pending.poll())  # old feedback cannot confirm anything
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
        self.runtime.frame(adopt_mode=False)
        self.assertIsNone(pending.poll())
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
        self.runtime.frame()
        self.assertIsNone(pending.poll())  # set run bits, not yet transmitted
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword, 0x101F)
        self.assertIsNone(pending.poll())
        self.runtime.frame()
        self.assertEqual(pending.poll(), {})
        self.assertEqual(self.runtime.sdo.mock_calls, [])
        self.runtime.exchange.assert_not_called()
    def test_stop_and_restore_allow_configured_standstill_window(self):
        slave = self.running()
        self.runtime.standstill = StandstillFeedback(2, config=StandstillConfig(.20, 5, 1))
        slave.txpdo.actual_velocity = -1
        pending = self.stop()
        self.poll_frames(pending, 20)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.poll_frames(pending, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.assertEqual(self.advance(pending), {})

    def test_stop_waits_for_standstill_then_confirmed_previous_mode(self):
        slave = self.running()
        slave.txpdo.statusword |= 256
        slave.txpdo.actual_velocity = 100
        pending = self.stop()
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.assertEqual(slave.rxpdo.controlword, 15)
        self.runtime.frame()
        self.assertIsNone(pending.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        slave.txpdo.actual_velocity = 0
        self.poll_frames(pending, STANDSTILL_SAMPLES - 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.poll_frames(pending, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.runtime.frame(adopt_mode=False)
        self.assertIsNone(pending.poll())
        self.assertEqual(self.advance(pending), {})
        self.assertEqual(self.state["motion_modes"][0], "pp")
        self.assertIsNone(self.state["jog_previous_modes"][0])
    def test_normal_stop_ignores_a_transient_stationary_frame_before_restore(self):
        slave = self.running()
        pending = self.stop()
        self.poll_frames(pending, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        slave.txpdo.actual_velocity = 3
        self.poll_frames(pending, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)

        slave.txpdo.actual_velocity = 0
        self.poll_frames(pending, STANDSTILL_SAMPLES - 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.poll_frames(pending, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.assertEqual(self.advance(pending), {})

    def test_release_during_preparation_never_emits_run(self):
        old = self.start()
        stop = self.stop()
        with self.assertRaises(InvalidStateException): old.poll()
        self.advance(stop)
        self.assertTrue(all(not frame[0][1] & 0x30 for frame in self.runtime.sent))
        self.assertEqual(self.state["motion_modes"][0], "pp")
    def test_stop_before_run_transmission_cancels_unsent_run(self):
        old = self.start()
        self.runtime.frame()
        old.poll()
        self.assertTrue(self.runtime.slaves[0].rxpdo.controlword & 0x10)
        stop = self.stop()
        self.advance(stop)
        with self.assertRaises(InvalidStateException): old.poll()
        self.assertTrue(all(not f[0][1] & 0x30 for f in self.runtime.sent))
    def test_fast_release_waits_for_jog_and_standstill_on_consecutive_stop_frames(self):
        start = self.start()
        slave = self.runtime.slaves[0]
        self.runtime.frame(adopt_mode=False)
        self.assertIsNone(start.poll())
        stop = self.stop()

        # A response still in PP cannot confirm that the drive has processed Jog Stop.
        self.runtime.frame(adopt_mode=False)
        self.assertIsNone(stop.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.runtime.frame()
        self.assertIsNone(stop.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)

        # Actual motion invalidates the first stationary sample.
        slave.txpdo.actual_velocity = 12
        self.runtime.frame()
        self.assertIsNone(stop.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        slave.txpdo.statusword &= ~256
        slave.txpdo.actual_velocity = 0
        self.runtime.frame()
        self.assertIsNone(stop.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)

        # An invalid PDO cycle breaks the consecutive-sample requirement.
        self.runtime.frame(valid=False)
        self.assertIsNone(stop.poll())
        self.runtime.frame()
        self.assertIsNone(stop.poll())
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.poll_frames(stop, STANDSTILL_SAMPLES - 2)
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.poll_frames(stop, 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.assertEqual(self.advance(stop), {})
        with self.assertRaises(InvalidStateException):
            start.poll()
        self.assertTrue(all(not frame[0][1] & 0x30 for frame in self.runtime.sent))

    def test_disable_neutralizes_jog_preparation_running_and_restoration(self):
        for phase in ("entering", "running", "restoring"):
            with self.subTest(phase=phase):
                self.setUpRuntime()
                pending = None
                if phase == "entering":
                    pending = self.start()
                else:
                    self.running()
                    if phase == "restoring":
                        pending = self.stop()
                        self.poll_frames(pending, STANDSTILL_SAMPLES + 1)
                        self.assertEqual(self.runtime.slaves[0].rxpdo.mode_of_operation, 1)
                pdo = self.runtime.slaves[0].rxpdo
                pdo.target_velocity = 123
                pdo.velocity_offset = 45
                with patch("motion_server.handlers.command.axis_state.axes_status_message", return_value={}):
                    disabled = disable({"cmd": "system/axis/disable", "axis": 0},
                                       self.runtime, self.state, self.client)
                    self.runtime.slaves[0].txpdo.statusword = 0x0023
                    self.runtime.frame()
                    self.assertIsNotNone(disabled.poll())
                    self.assertEqual(pdo.controlword, 0x0007)
                    self.assertEqual((pdo.target_velocity, pdo.velocity_offset), (0, 0))
                    enabled = enable({"cmd": "system/axis/enable", "axis": 0},
                                     self.runtime, self.state, self.client)
                    self.runtime.slaves[0].txpdo.statusword = 0x0027
                    self.runtime.frame()
                    self.assertIsNotNone(enabled.poll())
                commands = self.runtime.commands()
                if pending is not None:
                    with self.assertRaises(InvalidStateException):
                        pending.poll()
                self.assertEqual(self.runtime.commands(), commands)
                self.assertEqual(pdo.controlword, 0x000F)

    def test_mode_deadline_is_100ms_not_two_seconds(self):
        pending = self.start()
        self.runtime.frame(adopt_mode=False)
        pending.poll()
        self.clock[0] += .101
        response = request_response({"cmd": "system/axis/jog_start", "request_id": "late"}, pending.poll)
        self.assertEqual(response["failure"]["code"], "TIMEOUT")
        self.assertEqual(response["request_id"], "late")
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword, 15)
        self.assertNotEqual(self.runtime.slaves[0].rxpdo.controlword, 7)
    def test_stale_or_invalid_feedback_cannot_start(self):
        for valid in (True, False):
            with self.subTest(valid=valid):
                self.setUpRuntime()
                pending = self.start()
                if not valid:
                    self.runtime.frame(valid=False)
                self.clock[0] += .101
                with self.assertRaises(OperationTimeoutException): pending.poll()
                self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
    def setUpRuntime(self):
        self.runtime = JogRuntime(self.clock)
        self.state.update(motion_modes=["pp", "pv"], jog_previous_modes=[None, None],
                          _jog_transitions={}, _motion_reservations={})
    def test_deceleration_longer_than_heartbeat_keeps_processing_both_axes(self):
        for axis in (0, 1):
            slave = self.running(axis)
            slave.txpdo.statusword |= 256
            slave.txpdo.actual_velocity = 50
        stops = [self.stop(0), self.stop(1)]
        for speed in range(49, 2, -1):
            for slave in self.runtime.slaves:
                slave.txpdo.actual_velocity = speed
            self.runtime.frame()
            for stop in stops: self.assertIsNone(stop.poll())
        for slave in self.runtime.slaves:
            slave.txpdo.statusword &= ~256
            slave.txpdo.actual_velocity = 0
        for _ in range(2 * STANDSTILL_SAMPLES - 1):
            self.runtime.frame()
            for stop in stops:
                self.assertIsNone(stop.poll())
        self.runtime.frame()
        for stop in stops:
            self.assertEqual(stop.poll(), {})
        self.assertEqual(self.state["motion_modes"], ["pp", "pv"])
    def test_no_deceleration_fails_without_disable_or_premature_mode_restore(self):
        slave = self.running()
        slave.txpdo.statusword |= 256
        slave.txpdo.actual_velocity = 50
        stop = self.stop()
        self.runtime.frame(); stop.poll()
        self.runtime.frame(dt=.101)
        with self.assertRaises(OperationTimeoutException): stop.poll()
        self.assertEqual((slave.rxpdo.controlword, slave.rxpdo.mode_of_operation), (15, -3))
        with self.assertRaises(OperationConflictException): self.start()
    def test_new_start_during_stop_is_not_saved_and_requires_new_request(self):
        self.running()
        stop = self.stop()
        before = self.runtime.commands()
        with self.assertRaises(OperationConflictException): self.start(direction="negative")
        self.assertEqual(self.runtime.commands(), before)
        self.advance(stop)
        self.runtime.frame()
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
        self.advance(self.start(direction="negative"))
        self.assertTrue(self.runtime.slaves[0].rxpdo.controlword & 0x20)
    def test_duplicate_stop_shares_result_without_resetting_deadline(self):
        self.running()
        first = self.stop()
        original = self.state["_jog_transitions"][0]
        at = original.issued_at
        second = self.stop()
        self.assertIs(self.state["_jog_transitions"][0], original)
        self.assertEqual(original.issued_at, at)
        self.advance(first)
        self.assertEqual(second.poll(), {})
        before = self.runtime.commands()
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.runtime.commands(), before)
    def test_additional_start_during_preparation_is_rejected(self):
        first = self.start()
        before = self.runtime.commands()
        with self.assertRaises(OperationConflictException): self.start()
        self.assertEqual(self.runtime.commands(), before)
        self.advance(first)
    def test_old_cancel_cannot_change_a_new_transition(self):
        old = self.start()
        stop = self.stop()
        self.advance(stop)
        new = self.start()
        before = self.runtime.commands()
        old.cancel()
        with self.assertRaises(InvalidStateException): old.poll()
        self.assertEqual(self.runtime.commands(), before)
        self.advance(new)
    def test_regular_stop_cancels_pending_start(self):
        old = self.start()
        stop_axes({"cmd": "system/axis/stop", "axis": 0},
                  self.runtime, self.state, self.client)
        with self.assertRaises(InvalidStateException): old.poll()
        self.runtime.frame()
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
    def test_fault_response_is_not_overwritten_by_late_poll(self):
        old = self.start()
        self.runtime.slaves[0].txpdo.statusword = 8
        hold_faulted_axes(self.runtime, self.state)
        before = self.runtime.commands()
        with self.assertRaises(InvalidStateException): old.poll()
        self.assertEqual(self.runtime.commands(), before)
        self.assertEqual(before[0], (1, 7))
    def test_owner_loss_prevents_late_start(self):
        old = self.start()
        self.state["command_authority_owner"] = None
        with self.assertRaises(AuthorityRequiredException): old.poll()
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
    def test_missing_required_pdo_mapping_is_rejected(self):
        self.runtime = JogRuntime(self.clock, missing="mode_of_operation")
        before = self.runtime.commands()
        with self.assertRaises(OperationException): self.start()
        self.assertEqual(before, self.runtime.commands())
        self.assertEqual(self.runtime.sdo.mock_calls, [])
    def test_missing_restore_mapping_still_stops_before_returning_fail(self):
        slave = self.running()
        slave.rxpdo.has_field = lambda name: name != "profile_velocity"
        pending = self.stop()
        self.assertEqual(slave.rxpdo.controlword & 0x30, 0)
        self.poll_frames(pending, STANDSTILL_SAMPLES - 1)
        self.runtime.frame()
        with self.assertRaises(OperationException): pending.poll()
        self.assertEqual(slave.rxpdo.mode_of_operation, -3)
        self.assertEqual(slave.rxpdo.controlword, 15)

    def test_already_jog_direction_update_uses_one_transmission(self):
        self.running()
        pending = self.start(direction="negative")
        self.runtime.frame()
        self.assertEqual(pending.poll(), {})
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword, 0x102F)
        self.assertEqual(self.state["jog_previous_modes"][0], "pp")

    def test_restoration_timeout_keeps_run_bits_clear_and_does_not_claim_mode(self):
        self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        self.poll_frames(pending, 1, adopt_mode=False)
        self.poll_frames(pending, 1, adopt_mode=False, dt=.249)
        self.runtime.frame(adopt_mode=False, dt=.002)
        with self.assertRaises(OperationTimeoutException) as failure:
            pending.poll()
        self.assertEqual(failure.exception.operation, "jog_restoring")
        self.assertEqual(failure.exception.timeout_seconds, .250)
        self.assertEqual(self.state["motion_modes"][0], "jog")
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword, 15)
        self.assertEqual(self.state["jog_previous_modes"][0], "pp")

    def test_start_after_late_restoration_and_fallback_stop_confirms_jog_again(self):
        slave = self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        self.runtime.frame(adopt_mode=False); pending.poll()
        self.runtime.frame(adopt_mode=False, dt=RESTORE_MODE_TIMEOUT + .001)
        with self.assertRaises(OperationTimeoutException): pending.poll()
        self.runtime.logger.event.assert_called_once()
        evidence = self.runtime.logger.event.call_args.args[0]
        self.assertIn("axis=0 phase=restoring", evidence)
        self.assertIn("operation=jog_restoring", evidence)
        self.assertIn("mode_command=1 mode_display=-3", evidence)

        # DT Demo falls back to ordinary Stop, then the late PP confirmation arrives.
        stop_axes({"cmd": "system/axis/stop", "axis": 0},
                  self.runtime, self.state, self.client)
        for _ in range(STANDSTILL_SAMPLES):
            self.runtime.frame()
            update_motion_reservations(self.runtime, self.state)
        self.assertEqual(self.state["motion_modes"][0], "jog")
        self.assertEqual(slave.txpdo.mode_of_operation_display, 1)
        new_start = self.start()
        self.assertEqual(slave.rxpdo.controlword & 0x30, 0)
        self.runtime.frame(adopt_mode=False)
        self.assertIsNone(new_start.poll())
        self.assertEqual(self.runtime.sent[-1][0][1] & 0x30, 0)
        self.assertEqual(self.advance(new_start), {})
        self.assertEqual(self.runtime.sent[-1][0], (-3, 0x101F))

    def test_mode_entry_requires_a_stationary_window_after_motion(self):
        slave = self.runtime.slaves[0]
        slave.txpdo.actual_velocity = 5
        self.runtime.frame()
        before = self.runtime.commands()
        slave.txpdo.actual_velocity = 0
        for _ in range(STANDSTILL_SAMPLES - 1):
            self.runtime.frame()
            with self.assertRaises(InvalidStateException):
                self.start()
            self.assertEqual(self.runtime.commands(), before)
        self.runtime.frame()
        self.assertIsInstance(self.start(), DeferredResponse)

    def test_late_mode_confirmation_waits_for_standstill_without_temporary_logs(self):
        slave = self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.poll_frames(pending, 16, adopt_mode=False)
        slave.txpdo.actual_velocity = 3
        self.poll_frames(pending, 1)
        self.assertEqual(self.state["motion_modes"][0], "jog")
        slave.txpdo.actual_velocity = 0
        self.poll_frames(pending, STANDSTILL_SAMPLES - 1)
        self.runtime.frame()
        self.assertEqual(pending.poll(), {})
        lines = "\\n".join(call.args[0] for call in self.runtime.logger.status.call_args_list)
        self.assertNotIn("Jog phase timing", lines)
        self.assertNotIn("Jog restore mode confirmed", lines)
        self.assertIn("Jog transition completed: axis=0 command=system/axis/jog_stop mode=pp", lines)

    def test_field_trial_keeps_the_100ms_feedback_deadline(self):
        self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        self.poll_frames(pending, 1, adopt_mode=False)
        self.runtime.frame(valid=False, dt=.101)
        with self.assertRaises(OperationTimeoutException) as fail:
            pending.poll()
        self.assertEqual(fail.exception.operation, "jog_pdo_feedback")
        self.assertEqual(fail.exception.timeout_seconds, .100)

    def test_moving_during_restoration_restarts_standstill_confirmation(self):
        slave = self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)

        self.poll_frames(pending, 24, adopt_mode=False)
        # PP arrives at 240 ms. Standstill can be confirmed after the 250 ms
        # mode deadline because the mode has already been confirmed.
        slave.txpdo.actual_velocity = 3
        self.poll_frames(pending, 1)
        self.assertEqual(slave.txpdo.mode_of_operation_display, 1)
        self.assertEqual(self.state["motion_modes"][0], "jog")
        with self.assertRaises(OperationConflictException):
            self.start()
        slave.txpdo.actual_velocity = 0
        self.poll_frames(pending, 2)
        slave.txpdo.actual_velocity = 3
        self.poll_frames(pending, 1)
        slave.txpdo.actual_velocity = 0
        self.poll_frames(pending, STANDSTILL_SAMPLES - 1)
        self.assertEqual(slave.rxpdo.mode_of_operation, 1)
        self.assertEqual(slave.rxpdo.controlword, 15)
        self.runtime.frame()
        self.assertEqual(pending.poll(), {})
        self.assertEqual(self.state["motion_modes"][0], "pp")

    def test_restoration_with_mode_confirmed_but_no_standstill_times_out(self):
        slave = self.running()
        pending = self.stop()
        self.poll_frames(pending, STANDSTILL_SAMPLES)
        slave.txpdo.actual_velocity = 3
        self.poll_frames(pending, 1)
        self.runtime.frame(dt=.101)
        with self.assertRaises(OperationTimeoutException) as fail:
            pending.poll()
        self.assertEqual(fail.exception.operation, "jog_restore_standstill")
        self.assertEqual((slave.rxpdo.mode_of_operation, slave.rxpdo.controlword), (1, 15))
        self.assertEqual(self.state["motion_modes"][0], "jog")
    def test_buffered_release_is_read_before_pending_start_poll(self):
        pending = self.start()
        self.runtime.frame()
        left, right = socket.socketpair()
        self.addCleanup(left.close); self.addCleanup(right.close)
        client = dict(id=1, conn=left, buffer="", output_buffer=bytearray(),
                      pending_responses=[({"cmd": "system/axis/jog_start",
                                           "request_id": "start"}, pending, self.runtime, 0)])
        right.sendall(b'{"cmd":"system/axis/jog_stop","axis":0}\n')
        def dispatch(message, runtime, state, client):
            stopped = stop_jog(message, runtime, state, client)
            client["pending_responses"].append((dict(message, request_id="stop"), stopped, runtime, 0))
        service_client(client, self.runtime, self.state, dispatch)
        response = json.loads(client["output_buffer"].splitlines()[0])
        self.assertEqual(response["result"], "fail")
        self.assertEqual(response["request_id"], "start")
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword & 0x30, 0)
    def test_recovery_cancellation_preserves_safety_output(self):
        pending = self.start()
        cancel_all_jog_transitions(self.runtime, self.state, "recovery")
        self.runtime.slaves[0].rxpdo.controlword = 7
        with self.assertRaises(InvalidStateException): pending.poll()
        self.assertEqual(self.runtime.slaves[0].rxpdo.controlword, 7)


if __name__ == "__main__":
    unittest.main()
