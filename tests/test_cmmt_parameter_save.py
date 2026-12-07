"""Manufacturer method-state regressions, including both TD-050 wire traces."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from device.cmmt.parameter_save import CmmtParameterSave
from device.cmmt.profile import CMMTASDeviceProfile
from motion_server.api.deferred import DeferredResponse
from motion_server.api.router import request_response
from motion_server.failure import (
    CommunicationException, DeviceRejectedException, InvalidStateException,
    OperationConflictException, OperationException, OperationTimeoutException, map_exception,
)
from motion_server.handlers.parameter_access.ethercat import save_parameters


class MethodSdo:
    def __init__(self, status=0, *, fast=False, code=0, value=1, terminal=2):
        self.status = status
        self.control = 0
        self.fast = fast
        self.terminal = terminal
        self.code = code
        self.value = value
        self.calls = []
        self.reset_stuck = False
        self.reject_reset = False
        self.reject_start = False
        self.read_failure = None

    def read_uint8(self, axis, index, sub):
        self.calls.append(("read8", axis, index, sub))
        if self.read_failure:
            raise self.read_failure
        return self.control if sub == 1 else self.status

    def read_uint16(self, axis, index, sub):
        self.calls.append(("read16", axis, index, sub))
        return self.code if sub == 4 else self.value

    def write_uint16(self, axis, index, sub, value):
        self.calls.append(("write16", axis, index, sub, value))

    def write_uint8(self, axis, index, sub, value):
        self.calls.append(("write8", axis, index, sub, value))
        if value == 1:
            if self.reject_start or self.status != 0:
                raise DeviceRejectedException("sdo_write", 0x08000000)
            self.control = 1
            self.status = self.terminal if self.fast else 1
        else:
            if self.status == 1 or self.reject_reset:
                raise DeviceRejectedException("sdo_write", 0x08000000)
            self.control = 0
            if not self.reset_stuck:
                self.status = 0

    def writes(self):
        return [call[-1] for call in self.calls if call[0] == "write8"]


class CmmtParameterSaveTest(unittest.TestCase):
    def setUp(self):
        self.clock = 0.0
        timer = patch("device.cmmt.parameter_save.time.monotonic", lambda: self.clock)
        timer.start()
        self.addCleanup(timer.stop)

    def begin(self, sdo=None):
        self.sdo = sdo or MethodSdo()
        self.profile = object.__new__(CMMTASDeviceProfile)
        self.profile._parameter_saves = {}
        self.master = SimpleNamespace(sdo=self.sdo)
        self.pending = self.profile.save_parameters(self.master, 0)
        self.operation = self.profile._parameter_saves[0]
        return self.pending

    def tick(self, seconds=.021):
        self.clock += seconds
        return self.pending.poll()

    def reach(self, phase):
        for _ in range(30):
            if self.operation.phase == phase:
                return
            self.assertIsNone(self.tick())
        self.fail(f"did not reach {phase}: {self.operation.phase}")

    def finish(self):
        for _ in range(30):
            result = self.tick()
            if result is not None:
                return result
        self.fail(f"did not finish: {self.operation.phase}")

    def test_initial_ended_with_control_zero_is_reset_before_start(self):
        for previous in (2, 3):
            with self.subTest(previous=previous):
                self.begin(MethodSdo(previous, fast=True))
                self.assertEqual(self.finish(), {"status": 0, "return_code": 0, "return_value": 1})
                self.assertEqual(self.sdo.writes(), [0, 1, 0])
                self.assertFalse(self.profile._parameter_saves)

    def test_busy_result_is_not_consumed_and_busy_method_is_never_reset(self):
        self.begin()
        self.reach("wait_end")
        for _ in range(20):
            self.assertIsNone(self.tick())
        self.assertEqual(self.sdo.writes(), [1])
        self.assertFalse(any(c[0] == "read16" for c in self.sdo.calls))
        self.sdo.status = 2
        self.assertEqual(self.finish()["status"], 0)
        self.assertEqual(self.sdo.writes(), [1, 0])

    def test_fast_completion_and_two_consecutive_saves(self):
        self.begin(MethodSdo(fast=True))
        self.finish()
        self.pending = self.profile.save_parameters(self.master, 0)
        self.operation = self.profile._parameter_saves[0]
        self.assertEqual(self.finish()["return_value"], 1)
        self.assertEqual(self.sdo.writes(), [1, 0, 1, 0])

    def test_status_zero_after_start_is_not_success(self):
        self.begin()
        self.reach("wait_end")
        self.sdo.status = 0
        with self.assertRaises(OperationTimeoutException):
            self.tick(11)
        self.assertEqual(self.sdo.writes(), [1])

    def test_duplicate_is_rejected_before_first_poll_and_during_save(self):
        self.begin()
        with self.assertRaises(OperationConflictException):
            self.profile.save_parameters(self.master, 0)
        self.reach("wait_end")
        with self.assertRaises(OperationConflictException):
            self.profile.save_parameters(self.master, 0)
        self.assertEqual(self.sdo.writes(), [1])

    def test_outstanding_start_with_delayed_status_is_not_reset(self):
        self.begin()
        self.sdo.control = 1
        with self.assertRaises(OperationConflictException):
            self.finish()
        self.assertEqual(self.sdo.writes(), [])

    def test_unexpected_exception_releases_reservation_without_reset(self):
        self.begin()
        self.sdo.read_failure = RuntimeError("test programming failure")
        with self.assertRaises(RuntimeError):
            self.tick()
        self.assertFalse(self.profile._parameter_saves)
        self.assertEqual(self.sdo.writes(), [])

    def test_existing_busy_method_is_not_restarted_or_reset(self):
        self.begin(MethodSdo(1))
        with self.assertRaises(OperationConflictException):
            self.tick()
        self.assertEqual(self.sdo.writes(), [])

    def test_prepare_waits_for_confirmed_ready_before_selection_or_start(self):
        self.begin(MethodSdo(2))
        self.sdo.reset_stuck = True
        self.reach("wait_ready")
        self.assertIsNone(self.tick())
        self.assertEqual(self.sdo.writes(), [0])
        self.assertFalse(any(c[0] == "write16" for c in self.sdo.calls))
        with self.assertRaises(OperationTimeoutException) as caught:
            self.tick(3)
        self.assertEqual(caught.exception.operation_context["stage"], "wait_ready")
        self.assertEqual(self.sdo.writes(), [0])

    def test_success_waits_for_ready_after_reset(self):
        self.begin(MethodSdo(fast=True))
        self.reach("reset_after")
        self.sdo.reset_stuck = True
        self.reach("wait_reset")
        self.assertIsNone(self.tick())
        with self.assertRaises(OperationTimeoutException) as caught:
            self.tick(3)
        context = map_exception(caught.exception).details["operation_context"]
        self.assertEqual(context["stage"], "wait_reset")
        self.assertEqual(context["store_result"], {"status": 2, "return_code": 0, "return_value": 1})

    def test_error_status_or_return_code_is_failure_even_after_successful_reset(self):
        for status, code in ((3, 0), (3, 1), (2, 4)):
            with self.subTest(status=status, code=code):
                self.begin(MethodSdo(fast=True, terminal=status, code=code))
                with self.assertRaises(DeviceRejectedException) as caught:
                    self.finish()
                self.assertEqual(caught.exception.device_code, code)
                self.assertEqual(caught.exception.operation_context["store_result"]["status"], status)
                self.assertEqual(self.sdo.status, 0)
                self.assertEqual(self.sdo.writes(), [1, 0])

    def test_unexpected_return_value_is_not_reported_as_success(self):
        self.begin(MethodSdo(fast=True, value=0))
        with self.assertRaises(OperationException):
            self.finish()
        self.assertEqual(self.sdo.writes(), [1, 0])

    def test_cleanup_failure_preserves_primary_device_failure_and_both_codes(self):
        self.begin(MethodSdo(fast=True, terminal=3, code=7))
        self.reach("reset_after")
        self.sdo.reject_reset = True
        with self.assertRaises(DeviceRejectedException) as caught:
            self.tick()
        failure = map_exception(caught.exception)
        self.assertEqual(failure.details["device_code"], 7)
        context = failure.details["operation_context"]
        self.assertEqual(context["stage"], "result")
        self.assertEqual(context["cleanup_failure"]["details"]["device_code"], 0x08000000)
        self.assertEqual(context["store_result"]["return_code"], 7)

    def test_cleanup_failure_after_saved_result_is_distinct(self):
        self.begin(MethodSdo(fast=True))
        self.reach("reset_after")
        self.sdo.reject_reset = True
        with self.assertRaises(DeviceRejectedException) as caught:
            self.tick()
        context = caught.exception.operation_context
        self.assertEqual(context["stage"], "reset_after")
        self.assertEqual(context["store_result"]["status"], 2)
        self.assertEqual(context["store_result"]["return_code"], 0)

    def test_start_rejection_is_not_overwritten_by_a_cleanup_write(self):
        self.begin(MethodSdo())
        self.sdo.reject_start = True
        with self.assertRaises(DeviceRejectedException) as caught:
            self.finish()
        self.assertEqual(caught.exception.operation_context["stage"], "start")
        self.assertEqual(self.sdo.writes(), [1])

    def test_busy_timeout_leaves_device_operation_running(self):
        self.begin()
        self.reach("wait_end")
        with self.assertRaises(OperationTimeoutException):
            self.tick(11)
        self.assertEqual(self.sdo.writes(), [1])
        self.assertFalse(self.profile._parameter_saves)
        self.pending = self.profile.save_parameters(self.master, 0)
        with self.assertRaises(OperationConflictException):
            self.tick()

    def test_communication_failure_does_not_write_to_disconnected_device(self):
        self.begin()
        self.reach("wait_end")
        self.sdo.read_failure = CommunicationException("sdo_read")
        with self.assertRaises(CommunicationException) as caught:
            self.tick()
        self.assertEqual(caught.exception.operation, "sdo_read")
        self.assertEqual(caught.exception.operation_context["stage"], "wait_end")
        self.assertEqual(self.sdo.writes(), [1])
        self.assertFalse(self.profile._parameter_saves)

    def test_unknown_status_is_failure_without_writes(self):
        self.begin(MethodSdo(9))
        with self.assertRaises(InvalidStateException):
            self.tick()
        self.assertEqual(self.sdo.writes(), [])

    def test_cancel_never_writes_or_retries_in_any_phase(self):
        for phase in ("check_status", "select", "wait_end", "read_code", "wait_reset"):
            with self.subTest(phase=phase):
                self.begin(MethodSdo(fast=True))
                self.reach(phase)
                before = list(self.sdo.calls)
                self.pending.cancel()
                self.pending.cancel()
                self.assertEqual(self.sdo.calls, before)
                self.assertFalse(self.profile._parameter_saves)
                with self.assertRaises(CommunicationException):
                    self.tick()
                self.assertEqual(self.sdo.calls, before)

    def test_one_sdo_transaction_per_poll_with_throttled_poll_interval(self):
        self.begin(MethodSdo(fast=True))
        for _ in range(15):
            count = len(self.sdo.calls)
            result = self.tick()
            self.assertLessEqual(len(self.sdo.calls) - count, 1)
            if result is not None:
                break
            count = len(self.sdo.calls)
            self.assertIsNone(self.pending.poll())
            self.assertEqual(len(self.sdo.calls), count)
        else:
            self.fail("method did not finish")

    def test_non_mock_runtime_uses_deferred_correlated_response(self):
        self.begin(MethodSdo(fast=True))
        self.pending.cancel()
        request = {"cmd": "system/axis/param_save", "axis": 0, "request_id": "ec-save"}
        # There is deliberately no MockMaster or ethercat_master backend test.
        with patch("motion_server.handlers.parameter_access.ethercat.axis_device_profile", return_value=self.profile):
            with patch("motion_server.handlers.parameter_access.ethercat.selected_single_axis", return_value=0):
                deferred = save_parameters(request, self.master, {})
        self.assertIsInstance(deferred, DeferredResponse)
        self.pending = deferred
        for _ in range(30):
            result = self.tick()
            if result is not None:
                response = request_response(request, lambda: result)
                break
        else:
            self.fail("no response")
        self.assertEqual(response["request_id"], "ec-save")
        self.assertEqual(response["result"], "success")
        self.assertEqual(response["data"]["result"]["status"], 0)
        from motion_server.api.schema_loader import api_contracts
        validator = api_contracts().response_validator(request["cmd"])
        validator.validate(response)
        for invalid in (1, 2, 3):
            response["data"]["result"]["status"] = invalid
            self.assertTrue(list(validator.iter_errors(response)))
