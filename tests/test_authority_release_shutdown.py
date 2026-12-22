import json
import unittest
from types import SimpleNamespace

from motion_server.api.deferred import DeferredResponse
from motion_server.api.schema_loader import api_contracts
from motion_server.app.client_transport import close_client
from motion_server.app.initialization import InitializationStatus
from motion_server.app.recovery import mark_bus_disconnected
from motion_server.app.session import ServerRuntimeState, ServerSession
from motion_server.app.standstill import StandstillFeedback
from motion_server.diagnostic import DiagnosticManager
from motion_server.failure import AuthorityBusyException, AuthorityRequiredException, PartialFailure
from motion_server.handlers.status.server_health import process_data_is_valid
from motion_server.app.authority_release import (
    begin_authority_release,
    process_pending_authority_release,
)


class Connection:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class Runtime:
    def __init__(self, statuswords):
        self.slaves = [
            SimpleNamespace(
                txpdo=SimpleNamespace(statusword=value, actual_position=float(index + 1),
                                      mode_of_operation_display=3, actual_velocity=50 if value & 0x0100 else 0),
                rxpdo=SimpleNamespace(
                    controlword=0x000F, target_velocity=100, velocity_offset=23,
                    has_field=lambda field: field in ("target_velocity", "velocity_offset"),
                ),
            )
            for index, value in enumerate(statuswords)
        ]
        self.logger = SimpleNamespace(status=lambda _message: None)
        self.velocity_commands = {}
        self.pdo_command_boundary = 0
        self.standstill = StandstillFeedback(len(self.slaves), clock=lambda: self.pdo_command_boundary * .01)

    def close(self):
        self.standstill.invalidate(self.pdo_command_boundary)

    def frame(self, *, valid=True):
        self.pdo_command_boundary += 1
        if valid:
            commands = tuple((3, slave.rxpdo.controlword) for slave in self.slaves)
            self.standstill.observe(self.pdo_command_boundary, self.slaves, commands,
                                    velocity_active=[s.rxpdo.target_velocity != 0 for s in self.slaves],
                                    observed_at=self.pdo_command_boundary * .01, cycle_time=.01)
        else:
            self.standstill.invalidate(self.pdo_command_boundary)

    def hold_axes(self, positions, axes):
        held = list(positions)
        for axis_index in axes:
            held[axis_index] = self.slaves[axis_index].txpdo.actual_position
        return held

    def sync_trajectory_to_actual_position(self, _axis_index):
        pass

    def sync_velocity_command(self, axis_index, velocity):
        self.velocity_commands[axis_index] = velocity

    def set_target_positions(self, positions):
        self.target_positions = list(positions)


def client(client_id=1):
    return {
        "id": client_id,
        "conn": Connection(),
        "output_buffer": bytearray(),
    }


def state(owner=1, axis_count=2):
    return {
        "command_authority_owner": owner,
        "authority_release": None,
        "motion_modes": ["pv"] * axis_count,
        "target_positions": [100.0] * axis_count,
        "trajectory": {"active": False},
        "homing": {"active": False},
        "diagnostic_manager": DiagnosticManager(),
    }


def buffered_response(active_client):
    return json.loads(bytes(active_client["output_buffer"]).decode("utf-8"))


class AuthorityReleaseShutdownTest(unittest.TestCase):
    def disconnect_bus(self, runtime, active_state):
        active_state["server_session"] = ServerSession(
            InitializationStatus.ready(), runtime=runtime,
            diagnostic_manager=active_state["diagnostic_manager"],
        )
        mark_bus_disconnected(active_state, OSError("cable removed"))

    def test_disconnected_release_clears_local_motion_without_confirming_stop(self):
        runtime = Runtime([0x0127, 0x0027])
        active_state = state()
        active_state["trajectory"] = {"active": True, "axes": [1]}
        active_state["_motion_reservations"] = {0: object(), 1: object()}
        runtime.slaves[1].rxpdo.controlword = 0x001F
        self.disconnect_bus(runtime, active_state)
        self.assertEqual(active_state["command_authority_owner"], 1)
        with self.assertRaises(AuthorityBusyException):
            begin_authority_release({}, client(2), active_state, runtime)
        self.assertEqual(runtime.slaves[0].rxpdo.target_velocity, 100)

        data = begin_authority_release(
            {"cmd": "system/authority/release"}, client(), active_state, runtime,
        )

        self.assertEqual(data["release_mode"], "bus_disconnected")
        self.assertIn("unconfirmed", data["message"])
        self.assertNotIn("fallback_reason", data)
        self.assertTrue(data["available"])
        self.assertIsNone(active_state["command_authority_owner"])
        self.assertIsNone(active_state["authority_release"])
        self.assertFalse(active_state["_motion_reservations"])
        self.assertFalse(active_state["trajectory"]["active"])
        self.assertEqual(active_state["target_positions"], [1.0, 2.0])
        self.assertEqual(runtime.velocity_commands, {0: 0.0, 1: 0.0})
        for axis in runtime.slaves:
            self.assertEqual(axis.rxpdo.controlword, 0)
            self.assertEqual(axis.rxpdo.target_velocity, 0)
            self.assertEqual(axis.rxpdo.velocity_offset, 0)
        self.assertFalse(process_data_is_valid(active_state))
        self.assertIs(active_state["server_session"].runtime_state, ServerRuntimeState.BUS_DISCONNECTED)
        self.assertEqual(
            [s.definition.code for s in active_state["diagnostic_manager"].active_statuses()],
            ["BUS_CONNECTION_LOST"],
        )
        with self.assertRaises(AuthorityRequiredException):
            begin_authority_release({}, client(), active_state, runtime)

    def test_bus_loss_during_release_completes_once_even_after_deadline(self):
        runtime = Runtime([0x0127, 0x0127])
        active_state = state()
        owner = client()
        command = "system/authority/release"
        result = begin_authority_release(
            {"cmd": command, "request_id": "release-2"}, owner, active_state, runtime,
        )
        self.assertIsInstance(result, DeferredResponse)
        deadline = active_state["authority_release"]["deadline"]
        self.disconnect_bus(runtime, active_state)
        runtime.standstill = None  # The disconnected path cannot use PDO evidence.
        self.assertTrue(process_pending_authority_release(runtime, active_state, now=deadline + 1))
        self.assertFalse(process_pending_authority_release(runtime, active_state, now=deadline + 2))
        response = buffered_response(owner)
        api_contracts().response_validator(command).validate(response)
        self.assertEqual(response["request_id"], "release-2")
        self.assertEqual(response["result"], "success")
        self.assertEqual(response["data"]["release_mode"], "bus_disconnected")
        self.assertIsNone(active_state["command_authority_owner"])
        self.assertIsNone(active_state["authority_release"])
        self.assertFalse(active_state["_motion_reservations"])

    def test_release_waits_for_all_axes_standstill_and_keeps_owner(self):
        runtime = Runtime([0x0127, 0x0027])
        active_client = client()
        active_state = state()

        result = begin_authority_release(
            {"cmd": "system/authority/release", "request_id": "release-1"},
            active_client,
            active_state,
            runtime,
        )

        self.assertIsInstance(result, DeferredResponse)
        self.assertEqual(active_state["command_authority_owner"], 1)
        self.assertEqual(active_state["authority_release"]["phase"], "releasing")
        self.assertEqual(runtime.velocity_commands, {0: 0.0, 1: 0.0})
        self.assertFalse(process_pending_authority_release(runtime, active_state))

        for _ in range(3):
            runtime.frame()
        self.assertFalse(process_pending_authority_release(runtime, active_state))
        runtime.slaves[0].txpdo.actual_velocity = 0
        for _ in range(5):
            runtime.frame()
            self.assertFalse(process_pending_authority_release(runtime, active_state))
        runtime.frame(valid=False)
        for _ in range(5):
            runtime.frame()
            self.assertFalse(process_pending_authority_release(runtime, active_state))
        runtime.frame()
        self.assertTrue(process_pending_authority_release(runtime, active_state))

        response = buffered_response(active_client)
        self.assertEqual(response["result"], "success")
        self.assertEqual(response["request_id"], "release-1")
        self.assertEqual(response["data"]["release_mode"], "controlled_stop")
        self.assertIsNone(active_state["command_authority_owner"])

    def test_release_does_not_reuse_confirmed_standstill_from_before_stop(self):
        runtime = Runtime([0x0027, 0x0027])
        active_state = state()
        for _ in range(6):
            runtime.frame()
        begin_authority_release(
            {"cmd": "system/authority/release"}, client(), active_state, runtime,
        )
        self.assertFalse(process_pending_authority_release(runtime, active_state))
        for _ in range(5):
            runtime.frame()
            self.assertFalse(process_pending_authority_release(runtime, active_state))
        runtime.frame()
        self.assertTrue(process_pending_authority_release(runtime, active_state))

    def test_release_timeout_disables_all_axes_then_releases(self):
        runtime = Runtime([0x0127, 0x0127])
        active_client = client()
        active_state = state()

        begin_authority_release(
            {"cmd": "system/authority/release"},
            active_client,
            active_state,
            runtime,
        )
        deadline = active_state["authority_release"]["deadline"]

        self.assertTrue(
            process_pending_authority_release(
                runtime,
                active_state,
                now=deadline,
            )
        )

        response = buffered_response(active_client)
        self.assertEqual(response["result"], "success")
        self.assertEqual(response["data"]["release_mode"], "quick_stop_fallback")
        self.assertEqual(response["data"]["fallback_reason"], "standstill_timeout")
        self.assertEqual(
            [slave.rxpdo.controlword for slave in runtime.slaves],
            [0x0007, 0x0007],
        )
        self.assertIsNone(active_state["command_authority_owner"])

    def test_owner_disconnect_quick_stops_all_axes_and_releases(self):
        runtime = Runtime([0x0127, 0x0027])
        active_client = client()
        active_state = state()

        close_client(active_client, runtime, active_state)

        self.assertTrue(active_client["conn"].closed)
        self.assertEqual(
            [slave.rxpdo.controlword for slave in runtime.slaves],
            [0x0007, 0x0007],
        )
        self.assertIsNone(active_state["command_authority_owner"])

    def test_non_owner_disconnect_does_not_change_motion(self):
        runtime = Runtime([0x0127])
        other_client = client(2)
        active_state = state(axis_count=1)

        close_client(other_client, runtime, active_state)

        self.assertEqual(runtime.slaves[0].rxpdo.controlword, 0x000F)
        self.assertEqual(active_state["command_authority_owner"], 1)

    def test_stop_and_fallback_partial_failure_retains_authority(self):
        class FailingVelocityPdo:
            controlword = 0x000F

            def has_field(self, field):
                return field == "target_velocity"

            @property
            def target_velocity(self):
                return 100

            @target_velocity.setter
            def target_velocity(self, _value):
                raise OSError("target write failed")

        runtime = Runtime([0x0127, 0x0127])
        runtime.slaves[1].rxpdo = FailingVelocityPdo()
        active_state = state()

        result = begin_authority_release(
            {"cmd": "system/authority/release"},
            client(),
            active_state,
            runtime,
        )

        self.assertIsInstance(result, PartialFailure)
        self.assertEqual(active_state["command_authority_owner"], 1)
        self.assertEqual(active_state["authority_release"]["phase"], "failed")
        self.assertEqual(runtime.slaves[1].rxpdo.controlword, 0x0007)


if __name__ == "__main__":
    unittest.main()
