"""TD-051: delayed device mode feedback, cancellation and correlated replies."""
import unittest
from unittest.mock import patch

from device.cmmt.profile import CMMTASDeviceProfile, CMMTSTDeviceProfile
from motion_server.api.deferred import DeferredResponse
from motion_server.api.encoder import public_homing_state
from motion_server.api.router import request_response
from motion_server.app.client_transport import process_pending_responses
from motion_server.app.cycle import exchange
from motion_server.app.recovery import reconnect_runtime, restart_axis_runtime
from motion_server.failure import (
    AuthorityRequiredException, InvalidStateException,
    OperationConflictException, OperationTimeoutException,
)
from motion_server.handlers.command.axis_state import disable, stop_axes
from motion_server.handlers.command.homing import start_homing, update_homing_state
from tests.test_bus_recovery import recovery_state
from tests.test_homing_command_contract import HomingRuntime, home, restore
from tests.test_stop_command_contract import stop_state


class DelayedModeRuntime(HomingRuntime):
    """The device adopts mode 6 only after a configurable number of PDO cycles."""
    def __init__(self, delays=(20, 20), original_mode="pv", **kwargs):
        super().__init__(**kwargs)
        self.delays = delays
        self.mode_cycles = [0, 0]
        self.start_edges = []
        for slave in self.slaves:
            code = slave.device_profile.mode_code(original_mode)
            slave.rxpdo.mode_of_operation = code
            slave.txpdo.mode_of_operation_display = code

    def receive_processdata(self):
        frame = self.sent[-1]
        actual = []
        for index, (mode, cw) in enumerate(frame):
            slave = self.slaves[index]
            if mode == 6 and slave.txpdo.mode_of_operation_display != 6:
                self.mode_cycles[index] += 1
                if self.mode_cycles[index] >= self.delays[index]:
                    slave.txpdo.mode_of_operation_display = 6
            elif mode != 6:
                slave.txpdo.mode_of_operation_display = mode
                self.mode_cycles[index] = 0
            actual.append((slave.txpdo.mode_of_operation_display, cw))
        for index, (_mode, cw) in enumerate(actual):
            if cw & 0x10 and not self.previous[index] & 0x10:
                self.start_edges.append((index, tuple(m for m, _ in actual)))
        # The device's Homing state machine uses actual mode, not requested mode.
        self.sent[-1] = tuple(actual)
        try:
            super().receive_processdata()
        finally:
            self.sent[-1] = frame

    def transport_available(self):
        return True


def advance(runtime, deferred, limit=80):
    for _ in range(limit):
        exchange(runtime, cycles=1)
        result = deferred.poll()
        if result is not None:
            return result
    raise AssertionError("Home did not start after confirmed mode feedback")


class HomingModeTransitionTest(unittest.TestCase):
    def test_one_home_waits_for_actual_mode_for_as_st_and_pp_pv(self):
        for profile in (CMMTASDeviceProfile, CMMTSTDeviceProfile):
            for original in ("pp", "pv"):
                with self.subTest(profile=profile.__name__, original=original):
                    runtime = DelayedModeRuntime(original_mode=original, profile_type=profile)
                    state = stop_state([original, original])
                    deferred = home(runtime, state)
                    self.assertIsInstance(deferred, DeferredResponse)
                    self.assertEqual(runtime.start_edges, [])
                    self.assertEqual(state["homing"]["state"], "starting")
                    self.assertNotIn("_start_pending", public_homing_state(state))
                    advance(runtime, deferred)
                    self.assertEqual(runtime.started, [1, 0])
                    self.assertEqual(runtime.start_edges[0][1][0], 6)
                    self.assertEqual(state["homing"]["state"], "running")
                    # The drive reports Homing attained and Target reached in mode 6.
                    update_homing_state(runtime, state)
                    exchange(runtime, cycles=4)
                    state["homing"]["start_time"] -= 1
                    update_homing_state(runtime, state)
                    restore(runtime, state)
                    self.assertEqual(state["homing"]["state"], "complete")
                    self.assertEqual(state["motion_modes"], [original, original])
                    self.assertFalse(runtime.slaves[0].rxpdo.controlword & 0x10)

    def test_all_selected_devices_must_confirm_before_any_start(self):
        runtime = DelayedModeRuntime(delays=(1, 30))
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state, (0, 1))
        for _ in range(4):
            exchange(runtime, cycles=1)
            deferred.poll()
        self.assertEqual(runtime.slaves[0].txpdo.mode_of_operation_display, 6)
        self.assertEqual(runtime.slaves[1].txpdo.mode_of_operation_display, 3)
        self.assertEqual(runtime.start_edges, [])
        advance(runtime, deferred)
        self.assertEqual(runtime.started, [1, 1])
        self.assertTrue(all(modes == (6, 6) for _, modes in runtime.start_edges))

    def test_timeout_is_correlated_fail_without_start_or_enable_reset(self):
        runtime = DelayedModeRuntime(delays=(10000, 10000))
        state = stop_state(["pv", "pv"])
        with patch("motion_server.handlers.command.homing.time.monotonic", return_value=10) as clock:
            deferred = home(runtime, state)
            clock.return_value = 12.01
            response = request_response(
                {"cmd": "system/axis/home", "request_id": "home-timeout"}, deferred.poll)
        self.assertEqual(response["result"], "fail")
        self.assertEqual(response["request_id"], "home-timeout")
        self.assertEqual(response["failure"]["code"], "TIMEOUT")
        self.assertEqual(response["failure"]["details"]["operation"], "homing_mode_transition")
        self.assertEqual(state["homing"]["state"], "timeout")
        self.assertEqual(runtime.start_edges, [])
        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x010F)
        self.assertEqual(state["motion_modes"][0], "pv")
        self.assertEqual(runtime.slaves[0].rxpdo.mode_of_operation, 3)
        self.assertTrue(all(cw & 0x8F == 0x0F for frame in runtime.sent for _, cw in frame))

    def test_repeat_while_starting_or_running_cannot_overwrite_session(self):
        for running in (False, True):
            runtime = DelayedModeRuntime()
            state = stop_state(["pv", "pv"])
            deferred = home(runtime, state)
            if running:
                advance(runtime, deferred)
            original = state["homing"]
            pdo = [dict(vars(s.rxpdo)) for s in runtime.slaves]
            for message in (
                {"cmd": "system/axis/home", "axis": 0},
                {"cmd": "system/axis/home", "axis": 1},
                {"cmd": "system/axes/home", "axes": ["invalid"]},
            ):
                with self.assertRaises(OperationConflictException):
                    start_homing(message, runtime, state, {"id": 1})
                self.assertIs(state["homing"], original)
                self.assertEqual(original["original_motion_modes"], {0: "pv"})
                self.assertEqual([vars(s.rxpdo) for s in runtime.slaves], pdo)

    def test_existing_referenced_bit_cannot_complete_preparation(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        runtime.slaves[0].txpdo.statusword |= 0x8000
        home(runtime, state)
        state["homing"]["start_time"] -= 10
        update_homing_state(runtime, state)
        self.assertTrue(state["homing"]["active"])
        self.assertEqual(state["homing"]["state"], "starting")
        self.assertEqual(runtime.start_edges, [])

    def test_stop_during_wait_cancels_late_start(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state)
        stop_axes({"cmd": "system/axis/stop", "axis": 0}, runtime, state, {"id": 1})
        with self.assertRaises(InvalidStateException):
            deferred.poll()
        restore(runtime, state)
        self.assertEqual(runtime.start_edges, [])
        self.assertEqual(state["homing"]["state"], "stopped")
        self.assertEqual(state["motion_modes"][0], "pv")

    def test_authority_loss_and_release_cancel_preparation(self):
        for owner, release in ((None, None), (2, None), (1, {"pending": True})):
            runtime = DelayedModeRuntime()
            state = stop_state(["pv", "pv"])
            deferred = home(runtime, state)
            state.update(command_authority_owner=owner, authority_release=release)
            with self.assertRaises(AuthorityRequiredException):
                deferred.poll()
            self.assertEqual(runtime.start_edges, [])
            restore(runtime, state)
            self.assertFalse(state["homing"]["active"])

    def test_disabled_or_fault_feedback_prevents_late_start(self):
        for statusword in (0x23, 0x08):
            runtime = DelayedModeRuntime()
            state = stop_state(["pv", "pv"])
            deferred = home(runtime, state)
            runtime.slaves[0].txpdo.statusword = statusword
            with self.assertRaises(InvalidStateException):
                deferred.poll()
            self.assertEqual(runtime.start_edges, [])

    def test_fault_response_controlword_is_not_overwritten_by_cancel(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state, (0, 1))
        state["homing"]["fault_cancelled_axes"] = [0]
        runtime.slaves[0].rxpdo.controlword = 7
        runtime.slaves[0].rxpdo.mode_of_operation = 3
        state["motion_modes"][0] = "pv"
        with self.assertRaises(InvalidStateException):
            deferred.poll()
        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 7)
        self.assertEqual(runtime.start_edges, [])

    def test_cancel_on_client_close_has_no_sdo_or_exchange(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state)
        count = len(runtime.sent)
        runtime.sdo.write_int8.reset_mock()
        deferred.cancel()
        self.assertEqual(len(runtime.sent), count)
        runtime.sdo.write_int8.assert_not_called()
        self.assertNotIn("_start_pending", state["homing"])
        with self.assertRaises(InvalidStateException):
            deferred.poll()
        restore(runtime, state)
        self.assertFalse(state["homing"]["active"])
        self.assertEqual(runtime.start_edges, [])

    def test_mode_lost_before_start_does_not_send_start(self):
        runtime = DelayedModeRuntime(delays=(1, 1), controlword=0x010F)
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state)
        for _ in range(3):
            exchange(runtime, cycles=1)
            deferred.poll()
        exchange(runtime, cycles=2)
        runtime.slaves[0].txpdo.mode_of_operation_display = 3
        with self.assertRaises(InvalidStateException):
            deferred.poll()
        self.assertEqual(runtime.start_edges, [])

    def test_stale_start_is_cleared_without_mailbox_write(self):
        runtime = DelayedModeRuntime(controlword=0x001F)
        state = stop_state(["pv", "pv"])
        runtime.sdo.write_int8.side_effect = OSError("mailbox unavailable")
        deferred = home(runtime, state)
        self.assertEqual(runtime.slaves[0].rxpdo.controlword & 0x0010, 0)
        advance(runtime, deferred)
        runtime.sdo.write_int8.assert_not_called()
        self.assertEqual(runtime.started[0], 1)

    def test_runtime_replacement_returns_correlated_failure_and_cancels(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state)
        request = {"cmd": "system/axis/home", "request_id": "home-replaced"}
        client = {"pending_responses": [(request, deferred, runtime, 0)]}
        with patch("motion_server.app.client_transport.send_client_message") as send:
            process_pending_responses(client, object())
        response = send.call_args.args[1]
        self.assertEqual(response["request_id"], "home-replaced")
        self.assertEqual(response["result"], "fail")
        self.assertFalse(client["pending_responses"])
        self.assertNotIn("_start_pending", state["homing"])
        self.assertEqual(runtime.start_edges, [])

    def test_confirmation_after_deadline_cannot_start(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        with patch("motion_server.handlers.command.homing.time.monotonic", return_value=10) as clock:
            deferred = home(runtime, state)
            runtime.slaves[0].txpdo.mode_of_operation_display = 6
            clock.return_value = 12.01
            with self.assertRaises(OperationTimeoutException):
                deferred.poll()
        self.assertEqual(runtime.start_edges, [])

    def test_old_pending_reply_cannot_cancel_new_home(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        old = home(runtime, state)
        stop_axes({"cmd": "system/axis/stop", "axis": 0}, runtime, state, {"id": 1})
        restore(runtime, state)
        new = home(runtime, state)
        current = state["homing"]
        with self.assertRaises(InvalidStateException):
            old.poll()
        self.assertIs(state["homing"], current)
        self.assertTrue(current["active"])
        advance(runtime, new)
        self.assertEqual(runtime.started[0], 1)
        self.assertEqual(current["original_motion_modes"], {0: "pv"})

    def test_disable_cancels_wait_without_reenabling_axis(self):
        runtime = DelayedModeRuntime()
        state = stop_state(["pv", "pv"])
        deferred = home(runtime, state)
        with patch("motion_server.handlers.command.axis_state.axes_status_message", return_value={}):
            disable({"cmd": "system/axis/disable", "axis": 0}, runtime, state, {"id": 1})
        with self.assertRaises(InvalidStateException):
            deferred.poll()
        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 7)
        self.assertEqual(runtime.start_edges, [])

    def test_disable_clears_homing_and_velocity_before_first_mode_restore_pdo(self):
        for running in (False, True):
            with self.subTest(running=running):
                runtime = DelayedModeRuntime()
                state = stop_state(["pv", "pv"])
                pending = home(runtime, state, (0, 1))
                if running:
                    advance(runtime, pending)
                else:
                    for _ in range(2):
                        exchange(runtime, cycles=1)
                        pending.poll()
                for slave in runtime.slaves:
                    slave.rxpdo.target_velocity = 200
                    slave.rxpdo.velocity_offset = 50
                peer_stop_cw = runtime.slaves[1].rxpdo.controlword & ~0x10
                frames = []
                send = runtime.send_processdata

                def record():
                    frames.append([
                        (s.rxpdo.mode_of_operation, s.rxpdo.controlword,
                         s.rxpdo.target_velocity, s.rxpdo.velocity_offset)
                        for s in runtime.slaves
                    ])
                    send()

                with (
                    patch.object(runtime, "send_processdata", side_effect=record),
                    patch("motion_server.handlers.command.axis_state.axes_status_message", return_value={}),
                ):
                    disable({"cmd": "system/axis/disable", "axis": 0}, runtime, state, {"id": 1})
                    restore(runtime, state)

                self.assertEqual(frames[0][0], (6, 0x0007, 0, 0))
                for axis_index in (0, 1):
                    restored = next(frame[axis_index] for frame in frames if frame[axis_index][0] == 3)
                    expected_cw = 0x0007 if axis_index == 0 else peer_stop_cw | 0x0100
                    self.assertEqual(restored[1:], (expected_cw, 0, 0))
                self.assertTrue(peer_stop_cw & 0x0008)
                self.assertEqual(state["homing"]["state"], "stopped")
                self.assertEqual(state["motion_modes"], ["pv", "pv"])
                if not running:
                    with self.assertRaises(InvalidStateException):
                        pending.poll()

    def test_same_runtime_recovery_cancels_pending_home(self):
        for operation, args in ((reconnect_runtime, ()), (restart_axis_runtime, (0,))):
            runtime, _session, state = recovery_state()
            state["motion_modes"] = ["homing"]
            state["homing"] = {"active": True, "_start_pending": True, "axes": [0],
                               "original_motion_modes": {0: "pv"}}
            with (
                patch("motion_server.app.recovery._restore_process_image"),
                patch("motion_server.app.recovery.prepare_axes"),
            ):
                operation(runtime, state, *args)
            self.assertFalse(state["homing"]["active"])
            self.assertEqual(state["homing"]["state"], "stopped")
            self.assertEqual(state["motion_modes"], ["pv"])


if __name__ == "__main__":
    unittest.main()
