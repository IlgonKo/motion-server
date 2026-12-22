from unittest.mock import patch

from motion_server.app.cyclic_sdo import CyclicSdoScheduler
from motion_server.app.startup import refresh_axis_parameter_cache
from motion_server.failure import (
    InvalidArgumentException, InvalidStateException, OperationConflictException,
    SdoObjectNotFoundException,
)
from motion_server.handlers.command.axis_settings import update_axis_profile_settings
from motion_server.handlers.parameter_access.ethercat import read_parameter
from tests.test_pp_software_limits import PpCommandFixture


class PpProfileTest(PpCommandFixture):
    def assert_rejected(self, exception, axis_index, index, cmd, **fields):
        before = self.outputs()
        with (
            patch.object(self.runtime.sdo, "read_uint32", side_effect=AssertionError("SDO during PP")),
            patch("motion_server.handlers.command.motion.PpHandshake") as handshake,
            self.assertRaises(exception) as failure,
        ):
            self.command(cmd, **fields)
        handshake.assert_not_called()
        self.assertEqual(self.outputs(), before)
        context = failure.exception.operation_context
        self.assertEqual((context["axis"], context["index"]), (axis_index, index))
        return context

    def test_single_axis_zero_default_and_rounded_zero_reject_before_handshake(self):
        for cmd, fields in (("move_abs", {"position": 1}), ("move_rel", {"distance": 1})):
            with self.subTest(cmd=cmd):
                self.assert_rejected(InvalidStateException, 0, 0x6081, "system/axis/" + cmd,
                                     axis=0, **fields)
                for speed in (0, 0.49, -1, 2**32):
                    self.assert_rejected(InvalidArgumentException, 0, 0x6081, "system/axis/" + cmd,
                                         axis=0, profile_velocity=speed, **fields)

    def test_existing_velocity_is_the_outgoing_pdo_not_a_stale_readback(self):
        self.runtime.axis_parameters.update_profile_value(0, 0x6081, 7)
        self.assert_rejected(InvalidStateException, 0, 0x6081, "system/axis/move_abs",
                             axis=0, position=1)
        self.runtime.slaves[0].rxpdo.profile_velocity = 1
        self.command("system/axis/move_rel", axis=0, distance=1).cancel()

    def test_reordered_axes_use_their_own_scale_before_applying_any_velocity(self):
        # 0.49 deg/s is 490 raw on axis 1, but 0.49 mm/s rounds to zero on axis 0.
        for speed in (dict(profile_velocity=.49), dict(profile_velocities=[1, .49])):
            context = self.assert_rejected(InvalidArgumentException, 0, 0x6081, "system/axes/move_abs",
                                           axes=[1, 0], positions=[1, 1], **speed)
            self.assertEqual(context["raw_value"], 0)
        self.command("system/axes/move_rel", axes=[1, 0], distances=[1, 1],
                     profile_velocities=[.001, .51]).cancel()

    def test_profile_and_direct_od_access_share_raw_ramps(self):
        for index, field in ((0x6083, "profile_acceleration"), (0x6084, "profile_deceleration")):
            with self.subTest(index=index):
                self.command("system/axis/profile", axis=0, profile_velocity=5, **{field: .4})
                context = self.assert_rejected(InvalidStateException, 0, index, "system/axes/move_rel",
                                               axes=[1, 0], distances=[1, 1], profile_velocity=3)
                self.assertEqual(context["field"], field)
                args = dict(axis=0, index=index, subindex=0, data_type="uint32")
                self.command("system/axis/param_write", **args, value=1)
                self.command("system/axis/move_abs", axis=0, position=1).cancel()
                self.command("system/axis/param_write", **args, value=0)
                self.assert_rejected(InvalidStateException, 0, index, "system/axis/move_abs",
                                     axis=0, position=1, profile_velocity=5)
                self.runtime.sdo.write_uint32(0, index, 0, 10)
                read_parameter(args, self.runtime, None)
                self.command("system/axis/move_rel", axis=0, distance=1).cancel()

    def test_valid_request_uses_the_checked_raw_values_on_the_b4_edge(self):
        runtime = self.runtime
        with patch.object(runtime.sdo, "read_uint32", side_effect=AssertionError("SDO during PP")):
            pp = self.command("system/axes/move_abs", axes=[1, 0], positions=[1, 2],
                              profile_velocities=[.003, .51])
            operation = self.state["_pending_motion"][0]
            runtime.pdo_feedback_cycle = operation.boundary + 1
            runtime.pdo_feedback_commands = tuple(operation.expected[i] for i in (0, 1))
            self.assertIsNone(pp.poll())
            self.assertEqual([s.rxpdo.profile_velocity for s in runtime.slaves], [1, 3])
            self.assertEqual([p[0] for p in runtime.axis_parameters.profile_settings], [1, 3])
            self.assertTrue(all(s.rxpdo.controlword & 16 for s in runtime.slaves))
            pp.cancel()

    def test_readback_failure_prevents_using_previous_ramp(self):
        with patch.object(self.runtime.sdo, "read_uint32", side_effect=RuntimeError("timeout")):
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                self.command("system/axis/param_write", axis=0, index=0x6083, subindex=0,
                             data_type="uint32", value=100)
        context = self.assert_rejected(InvalidStateException, 0, 0x6083, "system/axis/move_rel",
                                       axis=0, distance=1, profile_velocity=1)
        self.assertIsNone(context["raw_value"])

    def test_missing_optional_jerk_keeps_drive_ramps_at_startup_and_refresh(self):
        original = self.runtime.sdo.read_uint32

        def read(axis, index, subindex):
            if (index, subindex) == (0x60A4, 1):
                raise SdoObjectNotFoundException(index, subindex)
            return original(axis, index, subindex)

        with patch.object(self.runtime.sdo, "read_uint32", side_effect=read):
            self.initialize()
            self.assertEqual(self.runtime.axis_parameters.profile_settings[0][1:], [1000, 1000, 0])
            refresh_axis_parameter_cache(self.runtime, 0)
            self.command("system/axis/profile", axis=0, profile_velocity=1)
            self.command("system/axis/move_rel", axis=0, distance=1).cancel()
            with self.assertRaises(SdoObjectNotFoundException):
                update_axis_profile_settings(self.runtime, self.state, 0, 1, 2, 3, profile_jerk=4)

    def test_refresh_after_initial_clear_can_still_prevent_b4(self):
        runtime = self.runtime
        before = self.outputs()
        pp = self.command("system/axes/move_abs", axes=[0, 1], positions=[1, 2], profile_velocity=4)
        runtime.sdo.write_uint32(1, 0x6084, 0, 0)
        read_parameter(dict(axis=1, index=0x6084, subindex=0, data_type="uint32"), runtime, None)
        operation = self.state["_pending_motion"][0]
        runtime.pdo_feedback_cycle = operation.boundary + 1
        runtime.pdo_feedback_commands = tuple(operation.expected[i] for i in (0, 1))
        with self.assertRaises(InvalidStateException) as error:
            pp.poll()
        self.assertEqual(error.exception.operation_context["axis"], 1)
        after = self.outputs()
        self.assertEqual(after[:2], before[:2])
        self.assertEqual(after[3:], ({}, {}))

    def test_profile_write_and_pp_cannot_overtake_each_other(self):
        scheduler = self.runtime.cyclic_sdo = CyclicSdoScheduler(self.runtime.ethercat_master, self.state)
        for cmd, fields in (("profile", dict(profile_velocity=5)),
                            ("param_write", dict(index=0x6084, subindex=0, data_type="uint32", value=1))):
            setting = self.command("system/axis/" + cmd, axis=0, **fields)
            for _ in range(40):
                if setting.poll() is not None:
                    break
                with self.assertRaises(OperationConflictException):
                    self.command("system/axis/move_abs", axis=0, position=1, profile_velocity=1)
                scheduler.advance()
            self.assertIsNotNone(setting.poll())
            pp = self.command("system/axis/move_rel", axis=0, distance=1)
            with self.assertRaises(OperationConflictException):
                self.command("system/axis/" + cmd, axis=0, **fields)
            pp.cancel()

    def test_csp_does_not_require_pp_profile_but_mixed_request_is_atomic(self):
        self.state["motion_modes"][1] = "csp"
        with patch("motion_server.handlers.command.motion.command_csp_positions") as send:
            self.assert_rejected(InvalidStateException, 0, 0x6081, "system/axes/move_rel",
                                 axes=[1, 0], distances=[1, 1])
            send.assert_not_called()
            self.command("system/axis/move_abs", axis=1, position=1, profile_velocity=0)
            send.assert_called_once()
