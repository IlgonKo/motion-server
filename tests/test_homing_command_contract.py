"""Homing command boundaries; no EtherCAT interface or physical motion."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from device.cmmt.profile import CMMTASDeviceProfile, CMMTSTDeviceProfile
from motion_server.app.cycle import exchange
from motion_server.control.motion_admission import update_motion_reservations
from motion_server.failure import InvalidStateException
from motion_server.handlers.command.axis_state import stop_axes
from motion_server.handlers.command.homing import (
    finish_homing, start_homing, update_homing_state,
)
from tests.test_stop_command_contract import StopRuntime, axis, stop_state


class HomingRuntime(StopRuntime):
    """Record cycles and return a Halt-aware device's Homing feedback."""
    def __init__(self, profile_type=CMMTASDeviceProfile, controlword=0x000F):
        super().__init__([
            axis(enabled=True, controlword=controlword, actual_position=12.0),
            axis(enabled=True, controlword=0x010F, actual_position=34.0),
        ])
        self.cycle_time = 0
        self.sdo = SimpleNamespace(write_int8=Mock())
        self.sent = []
        self.pdo_feedback_valid = True
        self.pdo_session_active = True
        self.standstill = Mock()
        self.standstill.confirmed.return_value = True
        self.ready = [False, False]
        self.pending = [0, 0]
        self.previous = [controlword, 0x010F]
        self.started = [0, 0]
        for slave in self.slaves:
            slave.device_profile = object.__new__(profile_type)
            slave.rxpdo.mode_of_operation = 1
            slave.rxpdo.has_field = lambda field: True
            slave.txpdo.mode_of_operation_display = 1
            slave.txpdo.has_field = lambda field: True

    @property
    def pdo_command_boundary(self):
        return len(self.sent)

    @property
    def pdo_feedback_cycle(self):
        return len(self.sent)

    @property
    def pdo_feedback_commands(self):
        return self.sent[-1] if self.sent else ()

    def prepare_processdata(self):
        pass

    def send_processdata(self):
        self.sent.append(tuple(
            (s.rxpdo.mode_of_operation, s.rxpdo.controlword) for s in self.slaves
        ))

    def receive_processdata(self):
        for index, slave in enumerate(self.slaves):
            mode, cw = self.sent[-1][index]
            slave.txpdo.mode_of_operation_display = mode
            if cw & 0x0F == 7:
                slave.txpdo.statusword = 0x23
            if mode == 6:
                if not cw & 0x110:
                    self.ready[index] = True
                if cw & 0x100:
                    self.pending[index] = 0
                elif cw & 0x10 and not self.previous[index] & 0x10:
                    if self.ready[index]:
                        self.started[index] += 1
                        self.pending[index] = 3
                        slave.txpdo.statusword &= ~0x8000
                if self.pending[index]:
                    self.pending[index] -= 1
                    if not self.pending[index]:
                        slave.txpdo.statusword |= 0x8400
            self.previous[index] = cw


def home(runtime, state, axes=(0,)):
    state.setdefault("command_authority_owner", 1)
    if state.get("_motion_reservations"):
        exchange(runtime, cycles=3)
        update_motion_reservations(runtime, state)
    return start_homing(
        {"cmd": "system/axes/home", "axes": list(axes)},
        runtime, state, {"id": 1},
    )


def run_home(runtime, state, axes=(0,)):
    pending = home(runtime, state, axes)
    for _ in range(12):
        exchange(runtime, cycles=1)
        result = pending.poll()
        if result is not None:
            return result
    raise AssertionError("Homing start did not complete")


def restore(runtime, state):
    for _ in range(6):
        exchange(runtime, cycles=1)
        update_homing_state(runtime, state)
        if not state["homing"]["active"]:
            return
    raise AssertionError("Homing mode restoration did not complete")


class HomingCommandContractTest(unittest.TestCase):
    def assert_clean_start(self, runtime, axis_index=0):
        frames = [frame[axis_index] for frame in runtime.sent]
        self.assertFalse(any(mode == 6 and cw & 0x110 == 0x110 for mode, cw in frames))
        first_start = next(i for i, (mode, cw) in enumerate(frames)
                           if mode == 6 and cw & 0x10)
        self.assertGreater(first_start, 0)
        self.assertTrue(any(mode == 6 and not cw & 0x110
                            for mode, cw in frames[:first_start]))
        self.assertEqual(runtime.started[axis_index], 1)

    def test_stop_then_home_clears_halt_for_both_cmmt_profiles(self):
        for profile in (CMMTASDeviceProfile, CMMTSTDeviceProfile):
            with self.subTest(profile=profile.__name__):
                runtime = HomingRuntime(profile)
                state = stop_state(["pp", "pp"])
                stop_axes({"cmd": "system/axis/stop", "axis": 0},
                          runtime, state, {"id": 1})
                self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x010F)
                run_home(runtime, state)
                self.assert_clean_start(runtime)
                self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x001F)
                self.assertEqual(state["homing"]["original_motion_modes"], {0: "pp"})

    def test_stale_start_is_low_on_entry_to_homing_mode(self):
        for previous_cw in (0x001F, 0x003F, 0x011F):
            with self.subTest(controlword=hex(previous_cw)):
                runtime = HomingRuntime(controlword=previous_cw)
                run_home(runtime, stop_state(["pp", "pp"]))
                first_home = next(frame[0] for frame in runtime.sent if frame[0][0] == 6)
                self.assertEqual(first_home[1] & 0x10, 0)
                self.assert_clean_start(runtime)

    def test_only_selected_axis_and_start_halt_bits_are_changed(self):
        runtime = HomingRuntime(controlword=0x050F)
        peer = dict(vars(runtime.slaves[1].rxpdo))
        run_home(runtime, stop_state(["pp", "pp"]))
        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x041F)
        self.assertEqual(vars(runtime.slaves[1].rxpdo), peer)
        self.assertTrue(all(frame[1] == (1, 0x010F) for frame in runtime.sent))
        self.assertTrue(all(cw & 0x000F == 0x000F and not cw & 0x80
                            for frame in runtime.sent for mode, cw in frame))
        runtime.sdo.write_int8.assert_not_called()

    def test_all_selected_axes_receive_clean_start(self):
        runtime = HomingRuntime(controlword=0x011F)
        run_home(runtime, stop_state(["pp", "pp"]), (0, 1))
        for index in (0, 1):
            self.assert_clean_start(runtime, index)
            self.assertEqual(runtime.slaves[index].rxpdo.controlword, 0x001F)

    def test_disabled_or_fault_axis_rejected_without_output_changes(self):
        for statusword in (0x0023, 0x0008):
            with self.subTest(statusword=hex(statusword)):
                runtime = HomingRuntime(controlword=0x0107)
                runtime.slaves[0].txpdo.statusword = statusword
                before = [dict(vars(s.rxpdo)) for s in runtime.slaves]
                with self.assertRaises(InvalidStateException):
                    run_home(runtime, stop_state(["pp", "pp"]))
                self.assertEqual([vars(s.rxpdo) for s in runtime.slaves], before)
                self.assertEqual(runtime.sent, [])
                runtime.sdo.write_int8.assert_not_called()

    def test_complete_then_stop_then_home_can_repeat(self):
        runtime = HomingRuntime()
        state = stop_state(["pp", "pp"])
        for count in (1, 2):
            stop_axes({"cmd": "system/axis/stop", "axis": 0},
                      runtime, state, {"id": 1})
            run_home(runtime, state)
            update_homing_state(runtime, state)
            exchange(runtime, cycles=3)
            state["homing"]["start_time"] -= 1
            update_homing_state(runtime, state)
            restore(runtime, state)
            self.assertEqual(state["homing"]["state"], "complete")
            self.assertFalse(state["homing"]["active"])
            self.assertEqual(state["motion_modes"], ["pp", "pp"])
            self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x000F)
            self.assertEqual(runtime.started[0], count)

    def test_finish_does_not_release_halt(self):
        runtime = HomingRuntime()
        state = stop_state(["pp", "pp"])
        run_home(runtime, state)
        runtime.slaves[0].rxpdo.controlword |= 0x100
        finish_homing(runtime, state, "stopped", "test stop")
        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x010F)
        restore(runtime, state)
        self.assertEqual(state["homing"]["state"], "stopped")


if __name__ == "__main__":
    unittest.main()
