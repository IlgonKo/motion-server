import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

from device.cia402.state_machine import CiA402State, CiA402StateMachine
from motion_server.app.axis_preparation import clear_axis_controlwords, prepare_axes
from motion_server.app.cycle import exchange
from motion_server.app.startup import initialize_drive
from motion_server.app.recovery import reconnect_runtime, restart_axis_runtime
from motion_server.app.initialization import InitializationStatus
from motion_server.app.session import ServerSession
from motion_server.diagnostic import DiagnosticManager
from motion_server.failure import CommunicationException
from motion_server.handlers.command.axis_state import reset_faults, enable
from tests.test_bus_recovery import FakeProfile


class PreparationRuntime:
    def __init__(self, states):
        self.cycle_time = 0
        self.wkc = 1
        self.logger = SimpleNamespace(status=Mock())
        self.diagnostic_manager = DiagnosticManager()
        self.configured_modes = []
        self.machines = [CiA402StateMachine() for _ in states]
        self.slaves = []
        for machine, state in zip(self.machines, states):
            machine.state = state
            self.slaves.append(SimpleNamespace(
                rxpdo=SimpleNamespace(controlword=0x009F, mode_of_operation=1),
                txpdo=SimpleNamespace(statusword=machine.get_statusword() | 0x8600, mode_of_operation_display=1),
                device_profile=FakeProfile(),
            ))
        self.sent = []
        self.pdo_feedback_valid = False
        self.pdo_feedback_commands = ()
        self.at_op = []
        self.stuck = set()
        self.inject_fault = None

    @property
    def pdo_command_boundary(self): return len(self.sent)

    @property
    def pdo_feedback_cycle(self): return len(self.sent)

    def expected_wkc(self): return 1
    def close(self): pass
    def connect(self, **kwargs): pass
    def sync_trajectory_to_actual_positions(self): pass
    def prepare_processdata(self): pass
    def enter_operational(self, **kwargs):
        self.at_op.append(tuple(s.rxpdo.controlword for s in self.slaves))
    def send_processdata(self):
        self.sent.append(tuple(s.rxpdo.controlword for s in self.slaves))
    def receive_processdata(self):
        self.pdo_feedback_valid = self.wkc == self.expected_wkc()
        self.pdo_feedback_commands = tuple((int(slave.rxpdo.mode_of_operation), int(slave.rxpdo.controlword)) for slave in self.slaves)
        for slave in self.slaves:
            slave.txpdo.mode_of_operation_display = slave.rxpdo.mode_of_operation
        for axis, (machine, slave) in enumerate(zip(self.machines, self.slaves)):
            if axis not in self.stuck:
                machine.process(slave.rxpdo.controlword)
            if self.inject_fault == axis:
                machine.state = CiA402State.FAULT
            slave.txpdo.statusword = machine.get_statusword() | 0x8600


def finish_control(runtime, pending):
    for _ in range(30):
        exchange(runtime, cycles=1)
        result = pending.poll()
        if result is not None:
            return result
    raise AssertionError("Controlword transition did not complete")


def recovery_session(runtime):
    session = ServerSession(InitializationStatus.ready(),
                            diagnostic_manager=runtime.diagnostic_manager, runtime=runtime)
    return {
        "server_session": session, "diagnostic_manager": runtime.diagnostic_manager,
        "bus_reconnect_timeout": 10, "axis_restart_timeout": 10,
        "server_mode": "basic", "motion_modes": ["pp"] * len(runtime.slaves),
        "recovery_in_progress": None,
    }


class AxisPreparationTest(unittest.TestCase):
    def assert_no_enable_or_reset(self, runtime):
        self.assertTrue(all(cw in (0, 6, 7) for packet in runtime.sent for cw in packet))

    def startup(self, runtime, **kwargs):
        with ExitStack() as stack:
            for name in ("require_txpdo_fields", "clear_axis_restart_commands",
                         "configure_motion_mode_without_exchange"):
                stack.enter_context(patch("motion_server.app.startup." + name))
            initialize_drive(runtime, "pp", (), server_mode="basic", **kwargs)

    def test_startup_prepares_healthy_axis_preserving_fault_without_reset(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED, CiA402State.FAULT])
        self.startup(r)
        self.assertEqual(r.at_op, [(0, 0)])
        self.assertEqual(r.machines[0].state, CiA402State.SWITCHED_ON)
        self.assertEqual(r.machines[1].state, CiA402State.FAULT)
        self.assertEqual([s.rxpdo.controlword for s in r.slaves], [7, 0])
        self.assert_no_enable_or_reset(r)

    def test_reconnect_and_axis_restart_share_preparation_without_reset(self):
        for restart in (False, True):
            with self.subTest(restart=restart):
                r = PreparationRuntime([CiA402State.OPERATION_ENABLED, CiA402State.FAULT])
                state = recovery_session(r)
                with (patch("motion_server.app.recovery.clear_axis_restart_commands"),
                      patch("motion_server.app.recovery.refresh_after_recovery")):
                    if restart:
                        restart_axis_runtime(r, state, 0)
                    else:
                        self.assertTrue(reconnect_runtime(r, state)["connected"])
                self.assertEqual(r.at_op, [(0, 0)])
                self.assertEqual(r.machines[0].state, CiA402State.SWITCHED_ON)
                self.assertEqual(r.machines[1].state, CiA402State.FAULT)
                self.assert_no_enable_or_reset(r)

    def test_user_fault_reset_prepares_then_separate_enable_grants_operation(self):
        r = PreparationRuntime([CiA402State.FAULT])
        self.startup(r)
        self.assertEqual(r.machines[0].state, CiA402State.FAULT)
        pending = reset_faults(r, {"diagnostic_manager": r.diagnostic_manager}, [0])
        self.assertEqual(finish_control(r, pending)["axes"], [0])
        self.assertEqual(r.machines[0].state, CiA402State.SWITCHED_ON)
        self.assertEqual(r.slaves[0].rxpdo.controlword, 7)
        self.assertTrue(any(packet[0] & 0x80 for packet in r.sent))
        with (patch("motion_server.handlers.command.axis_state.axes_status_message"),
              patch("motion_server.handlers.command.axis_state.status_data")):
            finish_control(r, enable({"cmd": "system/axis/enable", "axis": 0}, r, {}, {"id": 1}))
        self.assertEqual(r.machines[0].state, CiA402State.OPERATION_ENABLED)

    def test_fault_during_preparation_does_not_block_other_axis(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED] * 2)
        r.inject_fault = 0
        self.assertEqual(prepare_axes(r), (1,))
        self.assertEqual(r.slaves[0].rxpdo.controlword, 0)
        self.assertEqual(r.machines[0].state, CiA402State.FAULT)
        self.assert_no_enable_or_reset(r)

    def test_stuck_axis_times_out_without_blocking_healthy_axis(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED] * 2)
        r.stuck.add(0)
        with self.assertLogs("motion_server.app.axis_preparation", "WARNING"):
            ready = prepare_axes(r, timeout_s=.005)
        self.assertEqual(ready, (1,))
        self.assertEqual([s.rxpdo.controlword for s in r.slaves], [0, 7])
        self.assertIn(7, [packet[1] for packet in r.sent[:4]])
        self.assert_no_enable_or_reset(r)

    def test_expired_budget_is_axis_incomplete_not_transport_failure(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED])
        with self.assertLogs("motion_server.app.axis_preparation", "WARNING"):
            self.assertEqual(prepare_axes(r, deadline=0), ())
        self.assertEqual(r.sent, [])
        self.assertEqual(r.slaves[0].rxpdo.controlword, 0)

    def test_initialization_reconnect_checks_budget_before_preparation(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED])
        with self.assertRaises(TimeoutError):
            self.startup(r, recovery_deadline=0)
        self.assertTrue(all(packet == (0,) for packet in r.sent))

    def test_initialization_reconnect_passes_remaining_budget(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED])
        with patch("motion_server.app.startup.prepare_axes") as prepare:
            self.startup(r, recovery_deadline=float("inf"))
        prepare.assert_called_once_with(r, deadline=float("inf"))

    def test_bus_reconnect_axis_timeout_does_not_fail_bus(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED] * 2)
        r.stuck.add(0)
        state = recovery_session(r)
        def bounded_prepare(runtime, **kwargs):
            return prepare_axes(runtime, timeout_s=.005, **kwargs)
        with (patch("motion_server.app.recovery.clear_axis_restart_commands"),
              patch("motion_server.app.recovery.refresh_after_recovery"),
              patch("motion_server.app.recovery.prepare_axes", side_effect=bounded_prepare),
              self.assertLogs("motion_server.app.axis_preparation", "WARNING")):
            result = reconnect_runtime(r, state)
        self.assertTrue(result["connected"])
        self.assertEqual(r.machines[1].state, CiA402State.SWITCHED_ON)
        self.assertEqual(r.slaves[0].rxpdo.controlword, 0)

    def test_transport_failure_still_propagates(self):
        r = PreparationRuntime([CiA402State.SWITCH_ON_DISABLED])
        r.wkc = 0
        with self.assertRaises(CommunicationException): prepare_axes(r)
        self.assert_no_enable_or_reset(r)

    def test_fault_is_not_reset_by_disable_shutdown_switch_on_or_enable(self):
        for cw in (0, 6, 7, 15):
            with self.subTest(controlword=cw):
                machine = CiA402StateMachine()
                machine.state = CiA402State.FAULT
                machine.process(cw)
                self.assertEqual(machine.state, CiA402State.FAULT)
                machine.process(0x80)
                self.assertEqual(machine.state, CiA402State.SWITCH_ON_DISABLED)

    def test_zero_axes_is_noop(self):
        r = PreparationRuntime([])
        clear_axis_controlwords(r)
        self.assertEqual(prepare_axes(r), ())
        self.assertEqual(r.sent, [])


if __name__ == "__main__": unittest.main()
