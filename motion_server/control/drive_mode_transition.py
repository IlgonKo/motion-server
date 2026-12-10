import time

from motion_server.api.deferred import DeferredResponse
from motion_server.control.axis_operations import (
    clear_axis_velocity_command,
    hold_axis_at_actual_position,
    update_motion_mode_summary,
)
from motion_server.control.motion_admission import (
    register_motion_operation,
    release_motion_operation,
)
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    AuthorityRequiredException,
    InvalidStateException,
    OperationTimeoutException,
)


class DriveModeTransition:
    def __init__(self, runtime, state, axes, mode, command, client):
        self.runtime = runtime
        self.state = state
        self.axes = tuple(axes)
        self.mode = mode
        self.command = command
        self.owner = None if client is None else client["id"]
        self.old_modes = {axis: state["motion_modes"][axis] for axis in self.axes}
        self.requested_modes = {
            axis: axis_device_profile(runtime, axis).mode_code(mode) for axis in self.axes
        }
        self.changing_axes = tuple(
            axis for axis, code in self.requested_modes.items()
            if (int(runtime.slaves[axis].rxpdo.mode_of_operation) != code
                or int(runtime.slaves[axis].txpdo.mode_of_operation_display) != code)
        )
        self.error = None
        self.timeout = max(0.25, 5 * runtime.cycle_time)

    def start(self):
        register_motion_operation(self.state, self)
        if not self.changing_axes:
            return self.confirm_mode()
        try:
            for axis in self.changing_axes:
                clear_axis_velocity_command(self.runtime, axis)
                hold_axis_at_actual_position(self.runtime, self.state, axis)
                pdo = self.runtime.slaves[axis].rxpdo
                pdo.controlword &= ~(0x0070 | 0x1800)
            for axis in self.changing_axes:
                axis_device_profile(self.runtime, axis).configure_mode_code(
                    self.runtime, axis, self.requested_modes[axis],
                )
            self.boundary = self.runtime.pdo_command_boundary
            self.deadline = time.monotonic() + self.timeout
            self.words = {
                axis: int(self.runtime.slaves[axis].rxpdo.controlword) for axis in self.axes
            }
        except Exception as error:
            self.cancel("mode_request_failed", error=error)
            raise
        return DeferredResponse(self.poll, self.cancel)

    def confirm_mode(self):
        for axis in self.axes:
            self.state["motion_modes"][axis] = self.mode
        update_motion_mode_summary(self.state)
        if self.mode == "pv":
            for axis in self.changing_axes:
                # The old mode's Halt can be released after neutral PV output is confirmed.
                self.runtime.slaves[axis].rxpdo.controlword &= ~0x0100
        release_motion_operation(self.state, self)
        if self.changing_axes:
            self.runtime.logger.status(
                f"Motion mode changed axes={list(self.changing_axes)} "
                f"to {self.mode.upper()} modes={self.state['motion_modes']}"
            )
        return {}

    def poll(self):
        if self.error is not None:
            raise self.error
        runtime = self.runtime
        try:
            if self.owner is not None and (self.state.get("command_authority_owner") != self.owner
                                           or self.state.get("authority_release")):
                raise AuthorityRequiredException()
            for axis in self.axes:
                pdo = runtime.slaves[axis].rxpdo
                if (int(pdo.mode_of_operation) != self.requested_modes[axis]
                        or int(pdo.controlword) != self.words[axis]):
                    raise InvalidStateException(self.command, "axis_mode_output_changed")
            if time.monotonic() >= self.deadline:
                raise OperationTimeoutException("mode_display", self.timeout)
            if (not runtime.pdo_feedback_valid or runtime.pdo_feedback_cycle <= self.boundary
                    or any(runtime.pdo_feedback_commands[axis] != (self.requested_modes[axis], self.words[axis])
                           for axis in self.axes)):
                return None
            if any(int(runtime.slaves[axis].txpdo.statusword) & 8 for axis in self.axes):
                raise InvalidStateException(self.command, "axis_disabled_or_fault")
            if not all(int(runtime.slaves[axis].txpdo.mode_of_operation_display) == code
                       for axis, code in self.requested_modes.items()):
                return None
        except OperationTimeoutException as error:
            self.cancel("mode_display_timeout", error=error)
            raise
        except Exception as error:
            self.cancel(getattr(error, "state", None) or "mode_unconfirmed", error=error)
            raise
        return self.confirm_mode()

    def cancel(self, reason="client_closed", *, error=None):
        if self.error is not None:
            return
        self.error = InvalidStateException(self.command, reason)
        release_motion_operation(self.state, self)
        axes = list(self.changing_axes)
        previous = {axis: self.old_modes[axis].upper() for axis in axes}
        self.runtime.logger.status(
            f"Motion mode change failed axes={axes} requested={self.mode.upper()} "
            f"previous={previous} reason={reason} error={error or reason}"
        )
        for axis in axes:
            slave = self.runtime.slaves[axis]
            if int(slave.txpdo.statusword) & 8:
                continue
            try:
                clear_axis_velocity_command(self.runtime, axis)
                slave.rxpdo.mode_of_operation = axis_device_profile(
                    self.runtime, axis,
                ).mode_code(self.old_modes[axis])
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as cleanup_error:
                self.runtime.logger.event(
                    f"Motion transition cleanup failed: axis={axis} error={cleanup_error}",
                    include_history=False,
                )
