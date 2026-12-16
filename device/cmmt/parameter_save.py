"""CMMT 0x2005 method lifecycle. One bounded SDO transaction per poll.

The device owns the save operation. Cancelling the response wait must never
reset a method that may still be writing nonvolatile memory.
"""
import time

from device.parameter_save import PendingParameterSave
from ethercat.sdo_steps import run_sdo_steps, sdo_call
from motion_server.failure import (
    CommunicationException,
    DeviceRejectedException,
    InvalidStateException,
    MotionServerException,
    OperationConflictException,
    OperationException,
    OperationTimeoutException,
    map_exception,
)


class CmmtParameterSave:
    POLL_INTERVAL = 0.02
    SAVE_TIMEOUT = 10.0
    RESET_TIMEOUT = 2.0

    def __init__(self, profile, sdo, axis, release):
        self.profile = profile
        self.sdo = sdo
        self.axis = axis
        self.release = release
        self.phase = "check_status"
        self.status = None
        self.return_code = None
        self.store_result = None
        self.primary_failure = None
        self.active = True
        self.next_poll = 0.0
        self.deadline = None

    def pending(self):
        return PendingParameterSave(self.poll, self.cancel, self.poll_steps)

    def cancel(self):
        # The accepted device operation is not a cancellable database request.
        # A later request checks the real status and rejects an executing method.
        if self.active:
            self.active = False
            self.release()

    def poll(self):
        return run_sdo_steps(self.poll_steps())

    def poll_steps(self):
        if not self.active:
            failure = CommunicationException("parameter_save_cancelled")
            failure.operation_context = {
                "stage": "cancelled",
                "interrupted_stage": self.phase,
                "method_status": self.status,
                "store_result": self.store_result,
            }
            raise failure
        now = time.monotonic()
        if now < self.next_poll:
            return None
        self.next_poll = now + self.POLL_INTERVAL
        try:
            result = yield from self._step()
        except Exception as failure:
            # Release the reservation even on an unexpected programming error.
            # Preserve a confirmed device result when subsequent reset fails.
            primary = self.primary_failure or failure
            if isinstance(primary, MotionServerException):
                context = {
                    "stage": "result" if self.primary_failure else self.phase,
                    "method_status": self.status,
                    "store_result": self.store_result,
                }
                if self.primary_failure and failure is not primary:
                    cleanup = map_exception(failure)
                    context["cleanup_failure"] = {
                        "stage": self.phase,
                        "code": cleanup.code.value,
                        "details": cleanup.details,
                    }
                primary.operation_context = context
            self.cancel()
            if primary is failure:
                raise
            raise primary from failure
        if result is not None:
            self.cancel()
        return result

    def _read(self, subindex, *, wide=False):
        reader = self.sdo.read_uint16 if wide else self.sdo.read_uint8
        return sdo_call(reader, self.axis, self.profile.PARAMETER_SAVE_INDEX, subindex)

    def _control(self, value):
        return sdo_call(self.sdo.write_uint8,
            self.axis, self.profile.PARAMETER_SAVE_INDEX,
            self.profile.PARAMETER_SAVE_COMMAND_SUBINDEX, value,
        )

    def _status(self):
        self.status = yield self._read(self.profile.PARAMETER_SAVE_STATUS_SUBINDEX)
        if self.status not in (0, 1, 2, 3):
            raise InvalidStateException("parameter_save", self.status)
        return self.status

    def _wait(self, now, operation, timeout):
        if now >= self.deadline:
            raise OperationTimeoutException(operation, timeout)

    def _step(self):
        p = self.profile
        if self.phase == "check_status":
            status = yield from self._status()
            if status == 1:
                raise OperationConflictException("parameter_save", "parameter_save")
            self.phase = "check_control" if status == 0 else "reset_before"
        elif self.phase == "check_control":
            command = yield self._read(p.PARAMETER_SAVE_COMMAND_SUBINDEX)
            if command != 0:
                # A start write may precede the first executing status update.
                # Do not clear an unconfirmed outstanding start request.
                raise OperationConflictException("parameter_save", "parameter_save")
            self.phase = "select"
        elif self.phase == "reset_before":
            yield self._control(0)
            self.deadline = time.monotonic() + self.RESET_TIMEOUT
            self.phase = "wait_ready"
        elif self.phase == "wait_ready":
            status = yield from self._status()
            if status == 0:
                self.phase = "select"
            elif status == 1:
                raise OperationConflictException("parameter_save", "parameter_save")
            else:
                self._wait(time.monotonic(), "parameter_save_prepare", self.RESET_TIMEOUT)
        elif self.phase == "select":
            yield sdo_call(self.sdo.write_uint16,
                self.axis, p.PARAMETER_SAVE_INDEX,
                p.PARAMETER_SAVE_SELECTION_SUBINDEX, 1,
            )
            self.phase = "start"
        elif self.phase == "start":
            yield self._control(1)
            self.deadline = time.monotonic() + self.SAVE_TIMEOUT
            self.phase = "wait_end"
        elif self.phase == "wait_end":
            status = yield from self._status()
            if status in (2, 3):
                self.phase = "read_code"
            else:
                # Ready immediately after start may be a delayed status update.
                # It is not evidence that the new save has completed.
                self._wait(time.monotonic(), "parameter_save", self.SAVE_TIMEOUT)
        elif self.phase == "read_code":
            self.return_code = yield self._read(p.PARAMETER_SAVE_RETURN_CODE_SUBINDEX, wide=True)
            self.phase = "read_value"
        elif self.phase == "read_value":
            value = yield self._read(p.PARAMETER_SAVE_RETURN_VALUE_SUBINDEX, wide=True)
            self.store_result = {
                "status": self.status,
                "return_code": self.return_code,
                "return_value": value,
            }
            if self.status == 3 or self.return_code != 0:
                self.primary_failure = DeviceRejectedException("parameter_save", self.return_code)
            elif value != 1:
                self.primary_failure = OperationException("parameter_save_result")
            self.phase = "reset_after"
        elif self.phase == "reset_after":
            yield self._control(0)
            self.deadline = time.monotonic() + self.RESET_TIMEOUT
            self.phase = "wait_reset"
        elif self.phase == "wait_reset":
            status = yield from self._status()
            if status == 0:
                if self.primary_failure:
                    raise self.primary_failure
                # Public status is the confirmed final ready state, whereas
                # operation_context.store_result retains the raw ended state.
                return {**self.store_result, "status": 0}
            self._wait(time.monotonic(), "parameter_save_reset", self.RESET_TIMEOUT)
        return None
