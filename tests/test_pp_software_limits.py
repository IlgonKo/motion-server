import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configuration import ConfigurationSource
from motion_server.app.cyclic_sdo import CyclicSdoScheduler
from motion_server.app.initialization import InitializationStatus
from motion_server.app.session import ServerSession
from motion_server.app.startup import create_axis_runtime, read_startup_axis_sdo, refresh_axis_parameter_cache
from motion_server.application import MotionServerApplication
from motion_server.failure import (
    InvalidStateException, LimitViolationException, OperationConflictException, OperationException,
)
from motion_server.handlers.command.registry import handle_command
from motion_server.handlers.parameter_access.ethercat import read_parameter
from motion_server.handlers.status.axis_status import axis_status_message, axes_status_message
from motion_server.server import build_initialized_server_state


class PpCommandFixture(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / ".env").write_text(
                "MOTION_SERVER_BACKEND=mock\n"
                "MOTION_SERVER_BUS=0:axis:cmmt-as,1:axis:cmmt-as\n"
                "MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS=0:linear_mm,1:rotary_deg\n"
            )
            app = MotionServerApplication.from_source(ConfigurationSource(project_root=folder), environ={})
            self.assertIsNotNone(app.config, app.initialization_exception)
            self.config = app.config
        config = self.config
        self.assertEqual(config.ethercat.backend.value, "mock")
        runtime = self.runtime = create_axis_runtime(config.ethercat, config.motion, config.logging, config.devices)
        self.addCleanup(runtime.close)
        runtime.connect(target_state="preop")
        runtime.enter_operational()
        self.initialize()
        self.limits = runtime.axis_parameters
        self.limits.update_axis(0, software_position_limits=(-4000, 100000))
        self.limits.update_axis(1, software_position_limits=(-2000000, 5000000))
        for slave in runtime.slaves:
            slave.txpdo.statusword = 0x8027
            slave.txpdo.mode_of_operation_display = 1
            slave.rxpdo.mode_of_operation = 1
            slave.rxpdo.controlword = 0x000F
        runtime.pdo_feedback_valid = True
        self.enterContext(patch.object(runtime.standstill, "confirmed", return_value=True))

    def initialize(self):
        session = ServerSession(InitializationStatus.ready(), runtime=self.runtime)
        self.state = build_initialized_server_state(
            session, self.runtime, read_startup_axis_sdo(self.runtime),
            server_config=self.config.server, ethercat_config=self.config.ethercat,
            motion_config=self.config.motion, axis_count_value=2,
        )
        self.state["command_authority_owner"] = 1

    def command(self, cmd, **fields):
        return handle_command(cmd, dict(cmd=cmd, **fields), self.runtime, self.state, {"id": 1})

    def outputs(self):
        return (
            [(s.rxpdo.controlword, s.rxpdo.target_position, s.rxpdo.profile_velocity)
             for s in self.runtime.slaves],
            list(self.state["target_positions"]),
            [list(profile) for profile in self.limits.profile_settings],
            dict(self.state.get("_pending_motion", {})),
            dict(self.state.get("_motion_reservations", {})),
        )


class PpSoftwareLimitTest(PpCommandFixture):
    def test_outside_by_one_count_or_more_rejects_every_axis_without_sdo_or_handshake(self):
        self.runtime.slaves[0].txpdo.actual_position = 99000
        self.runtime.slaves[1].txpdo.actual_position = -1000000
        before = self.outputs()
        cases = (
            ("axis/move_abs", dict(axis=0, position=-4.001), 0, -4001),
            ("axis/move_rel", dict(axis=0, distance=1.001), 0, 100001),
            ("axes/move_abs", dict(axes=[0, 1], positions=[90, 5.000001]), 1, 5000001),
            ("axes/move_abs", dict(axes=[1, 0], positions=[2, 110]), 0, 110000),
            ("axes/move_abs", dict(axes=[0, 1], positions=[110, 110]), 0, 110000),
            ("axes/move_rel", dict(axes=[0, 1], distances=[-1, -1.000001]), 1, -2000001),
        )
        with patch.object(self.runtime.sdo, "read_int32", side_effect=AssertionError("SDO during PP")):
            for command, fields, axis, target in cases:
                with self.subTest(command=command, fields=fields):
                    with self.assertRaises(LimitViolationException) as failure:
                        self.command("system/" + command, profile_velocity=10, **fields)
                    self.assertEqual(failure.exception.field, f"axis {axis} target_position")
                    self.assertEqual(failure.exception.value, target)
                    self.assertEqual(self.outputs(), before)

    def test_reordered_axes_and_inclusive_endpoints_use_each_axes_own_scale(self):
        pending = self.command("system/axes/move_abs", axes=[1, 0], positions=[-2, 100], profile_velocity=1)
        self.assertEqual(self.state["_pending_motion"][0].positions, [100000, -2000000])
        pending.cancel()
        self.runtime.slaves[0].txpdo.actual_position = 1000
        self.runtime.slaves[1].txpdo.actual_position = 2000000
        pending = self.command("system/axes/move_rel", axes=[1, 0], distances=[3, -5], profile_velocity=1)
        self.assertEqual(self.state["_pending_motion"][1].positions, [-4000, 5000000])
        pending.cancel()

    def test_startup_read_failure_permits_only_the_configured_fallback_range(self):
        with patch.object(self.runtime.slaves[0].device_profile, "read_software_position_limits",
                          side_effect=RuntimeError("unavailable")):
            self.initialize()
        self.assertEqual(self.limits.software_position_limits[0], [-1000000, 1000000])
        self.assertEqual(self.runtime.parameter_cache.get("axis.0.ethercat_od.0x607D.0x02").source,
                         "startup_fallback")
        with self.assertRaises(LimitViolationException):
            self.command("system/axis/move_abs", axis=0, position=1000.001)
        self.command("system/axis/move_abs", axis=0, position=1000, profile_velocity=1).cancel()

    def test_direct_and_grouped_access_status_and_recovery_share_two_signed_values(self):
        self.command("system/axis/software_position_limits", axis=0, negative_limit=-4, positive_limit=100)
        self.command("system/axis/param_write", axis=0, index=0x607D, subindex=2, data_type="int32", value=80000)
        raw = read_parameter(dict(axis=0, index=0x607D, subindex=1, data_type="uint32"), self.runtime, None)
        self.assertEqual(raw["value"], 2**32 - 4000)
        pair = axis_status_message(self.runtime, self.state, 0)["software_position_limits"]
        self.assertAlmostEqual(pair[0], -4)
        self.assertAlmostEqual(pair[1], 80)
        self.assertEqual(axes_status_message(self.runtime, self.state)["software_position_limits"][:2], pair)
        keys = {v.definition.key for v in self.limits.parameter_values(0) if v.definition.address.index == 0x607D}
        self.assertEqual(keys, {"axis.0.ethercat_od.0x607D.0x01", "axis.0.ethercat_od.0x607D.0x02"})
        with self.assertRaises(LimitViolationException):
            self.command("system/axis/move_abs", axis=0, position=90)
        self.runtime.sdo.write_int32(0, 0x607D, 2, 95000)
        refresh_axis_parameter_cache(self.runtime, 0)
        self.assertEqual(self.limits.software_limits_for_axis(0), [-4000, 95000])
        self.command("system/axis/move_abs", axis=0, position=90, profile_velocity=1).cancel()

    def test_unconfirmed_write_does_not_authorize_an_old_target(self):
        with patch.object(self.runtime.sdo, "read_int32", side_effect=RuntimeError("readback failed")):
            with self.assertRaises(RuntimeError):
                self.command("system/axis/param_write", axis=0, index=0x607D, subindex=2,
                             data_type="int32", value=80000)
        self.assertIsNone(self.limits.software_limits_for_axis(0))
        with self.assertRaises(InvalidStateException):
            self.command("system/axis/move_abs", axis=0, position=90)
        read_parameter(dict(axis=0, index=0x607D, subindex=2, data_type="int32"), self.runtime, None)
        with self.assertRaises(LimitViolationException):
            self.command("system/axis/move_abs", axis=0, position=90)

    def test_read_during_ack_clear_cannot_release_a_newly_invalid_setpoint(self):
        runtime = self.runtime
        pending = self.command("system/axes/move_abs", axes=[0, 1], positions=[90, 2], profile_velocity=1)
        runtime.sdo.write_int32(0, 0x607D, 2, 80000)
        read_parameter(dict(axis=0, index=0x607D, subindex=2, data_type="int32"), runtime, None)
        operation = self.state["_pending_motion"][0]
        runtime.pdo_feedback_cycle = operation.boundary + 1
        runtime.pdo_feedback_commands = tuple(operation.expected[i] for i in (0, 1))
        before = self.outputs()
        with self.assertRaises(LimitViolationException):
            pending.poll()
        self.assertEqual(self.outputs()[:3], before[:3])
        self.assertEqual(self.outputs()[3:], ({}, {}))

    def test_failed_pair_readback_blocks_pp_until_both_bounds_are_confirmed(self):
        profile = self.runtime.slaves[0].device_profile
        with patch.object(profile, "read_software_position_limits_steps", side_effect=RuntimeError("timeout")):
            with self.assertRaises(OperationException):
                self.command("system/axis/software_position_limits", axis=0, negative_limit=-8, positive_limit=80)
        read_parameter(dict(axis=0, index=0x607D, subindex=2, data_type="int32"), self.runtime, None)
        with self.assertRaises(InvalidStateException):
            self.command("system/axis/move_abs", axis=0, position=70)
        self.command("system/axis/software_position_limits", axis=0, positive_limit=90)
        self.assertEqual(self.limits.software_limits_for_axis(0), [-8000, 90000])
        self.command("system/axis/move_abs", axis=0, position=90, profile_velocity=1).cancel()

    def test_mixed_pp_csp_rejection_leaves_csp_untouched(self):
        self.state["motion_modes"][1] = "csp"
        before = self.outputs()
        with patch("motion_server.handlers.command.motion.command_csp_positions") as send:
            with self.assertRaises(LimitViolationException):
                self.command("system/axes/move_abs", axes=[0, 1], positions=[110, 2])
            send.assert_not_called()
        self.assertEqual(self.outputs(), before)

    def test_pending_limit_write_and_pp_handshake_cannot_overtake_each_other(self):
        scheduler = self.runtime.cyclic_sdo = CyclicSdoScheduler(self.runtime.ethercat_master, self.state)
        setting = self.command("system/axis/software_position_limits", axis=0, negative_limit=-4, positive_limit=80)
        for _ in range(40):
            if setting.poll() is not None:
                break
            with self.assertRaises(OperationConflictException):
                self.command("system/axis/move_abs", axis=0, position=90)
            scheduler.advance()
        self.assertEqual(setting.poll(), {})
        with self.assertRaises(LimitViolationException):
            self.command("system/axis/move_abs", axis=0, position=90)
        pp = self.command("system/axis/move_abs", axis=0, position=75, profile_velocity=1)
        with self.assertRaises(OperationConflictException):
            self.command("system/axis/param_write", axis=0, index=0x607D, subindex=2,
                         data_type="int32", value=70000)
        pp.cancel()
