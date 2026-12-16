"""Complete CiA 402 controlword transitions from cyclic PDO evidence."""
import time

from motion_server.api.deferred import DeferredResponse
from motion_server.control.motion_admission import register_motion_operation, release_motion_operation
from motion_server.diagnostic.models import DiagnosticSource, DiagnosticSourceType
from motion_server.failure import InvalidStateException, MotionServerException, OperationTimeoutException
from motion_server.failure.partial import ItemFailure, PartialFailure


STATE_MASK = 0x006F
OPERATION_ENABLED = 0x0027
FAULT_BIT = 0x0008
RESET_BIT = 0x0080
STATE_TIMEOUT = 0.5
RESET_PULSE_CYCLES = 2


class AxisControlTransition:
    def __init__(self, runtime, state, axis, command, action):
        self.runtime = runtime
        self.state = state
        self.axis = axis
        self.axes = (axis,)
        self.command = command
        self.action = action
        self.done = False
        self.error = None
        self.acknowledged = 0
        self.phase = action
        original = int(runtime.slaves[axis].rxpdo.controlword)
        self.reset_base = original & ~(RESET_BIT | 0x1878)
        word = original
        if action == "enable":
            word = 0x000F
        elif action == "fault_reset":
            self.phase = "reset_low"
            word = self.reset_base
        self._output(word)
        register_motion_operation(state, self)

    def _output(self, word):
        self.word = word
        self.runtime.slaves[self.axis].rxpdo.controlword = word
        self.boundary = self.runtime.pdo_command_boundary
        self.observed = self.boundary
        self.samples = 0
        self.deadline = time.monotonic() + max(STATE_TIMEOUT, 5 * self.runtime.cycle_time)

    def _finish(self, error=None):
        self.error = error
        self.done = True
        release_motion_operation(self.state, self)

    def cancel(self, reason="client_closed"):
        if self.done or (self.action == "disable" and reason in {"axis_stop", "axis_fault"}):
            return
        pdo = self.runtime.slaves[self.axis].rxpdo
        if int(pdo.controlword) == self.word and self.action != "disable":
            pdo.controlword = 0x0007
        self._finish(InvalidStateException(self.command, reason))

    def poll(self):
        if self.done:
            return
        runtime = self.runtime
        if time.monotonic() >= self.deadline:
            if self.phase == "fault_clear" and runtime.pdo_feedback_valid:
                self._finish()
            else:
                self.cancel("timeout")
                self.error = OperationTimeoutException(self.phase, max(STATE_TIMEOUT, 5 * runtime.cycle_time))
            return
        if not runtime.pdo_feedback_valid or runtime.pdo_feedback_cycle <= self.observed:
            return
        self.observed = runtime.pdo_feedback_cycle
        _, word = runtime.pdo_feedback_commands[self.axis]
        if word != self.word:
            return
        status = int(runtime.slaves[self.axis].txpdo.statusword)
        self.samples += 1
        phase = self.phase
        if phase == "enable":
            if status & FAULT_BIT:
                self.cancel("axis_fault")
            elif status & STATE_MASK == OPERATION_ENABLED:
                self._finish()
        elif phase == "disable":
            if status & STATE_MASK != OPERATION_ENABLED:
                self._finish()
        elif phase.startswith("reset_") and self.samples >= RESET_PULSE_CYCLES:
            if phase == "reset_low":
                self.phase = "reset_high"
                self._output(self.reset_base | RESET_BIT)
            elif phase == "reset_high":
                self.phase = "reset_release"
                self._output(self.reset_base)
            else:
                source = DiagnosticSource(DiagnosticSourceType.AXIS, self.axis)
                self.acknowledged = len(self.state["diagnostic_manager"].acknowledge_faults(source=source))
                self.phase = "fault_clear"
                self.deadline = time.monotonic() + max(STATE_TIMEOUT, 5 * runtime.cycle_time)
                if not status & FAULT_BIT:
                    self.phase = "ready_to_switch_on"
                    self._output(0x0006)
        elif phase == "fault_clear" and not status & FAULT_BIT:
            self.phase = "ready_to_switch_on"
            self._output(0x0006)
        elif phase == "ready_to_switch_on" and status & STATE_MASK == 0x0021:
            self.phase = "switched_on"
            self._output(0x0007)
        elif phase == "switched_on" and status & STATE_MASK == 0x0023:
            self._finish()


def await_axis_control(runtime, state, axes, command, action, result, failures=()):
    transitions = []
    errors = list(failures)
    for axis in axes:
        try:
            transitions.append(AxisControlTransition(runtime, state, axis, command, action))
        except MotionServerException as error:
            errors.append(ItemFailure(axis, error))

    def poll():
        for transition in transitions:
            transition.poll()
        if any(not transition.done for transition in transitions):
            return None
        failed = errors + [
            ItemFailure(transition.axis, transition.error)
            for transition in transitions if transition.error is not None
        ]
        succeeded = [transition.axis for transition in transitions if transition.error is None]
        if failed:
            if not succeeded:
                raise failed[0].exception
            return PartialFailure(succeeded=succeeded, failed=failed)
        return result(sum(transition.acknowledged for transition in transitions))

    def cancel():
        for transition in transitions:
            transition.cancel()

    return DeferredResponse(poll, cancel)
