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
    reserve_motion,
    track_pv_setpoint,
)
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    AuthorityRequiredException,
    InvalidStateException,
    OperationTimeoutException,
)


class DriveModeTransition:
    def __init__(self, runtime, state, axes, mode, command, client, velocities=None):
        self.runtime = runtime
        self.state = state
        self.axes = tuple(axes)
        self.mode = mode
        self.command = command
        self.owner = None if client is None else client["id"]
        self.velocities = velocities
        self.old_modes = {axis: state["motion_modes"][axis] for axis in self.axes}
        self.requested_modes = {
            axis: axis_device_profile(runtime, axis).mode_code(mode) for axis in self.axes
        }
        self.changing_axes = tuple(
            axis for axis, code in self.requested_modes.items()
            if (int(self.runtime.slaves[axis].rxpdo.mode_of_operation) != code
                or int(self.runtime.slaves[axis].txpdo.mode_of_operation_display) != code)
        )
        self.velocity_applied = False
        self.error = None
        self.mode_confirmed = False
        self.timeout = max(0.25, 5 * runtime.cycle_time)

    def start(self):
        register_motion_operation(self.state, self)
        try:
            if self.changing_axes:
                for axis in self.changing_axes:
                    clear_axis_velocity_command(self.runtime, axis)
                    hold_axis_at_actual_position(self.runtime, self.state, axis)
                    pdo = self.runtime.slaves[axis].rxpdo
                    pdo.controlword &= ~(0x0070 | 0x1800)
                for axis in self.changing_axes:
                    # Preserve the device profile's online SDO mode write.
                    # Normal cyclic PDOs replace the old per-axis exchange loop.
                    axis_device_profile(self.runtime, axis).configure_mode_code(
                        self.runtime, axis, self.requested_modes[axis],
                    )
                self.arm("mode_display")
            else:
                self.apply_confirmed_mode()
        except Exception:
            self.cancel("mode_request_failed")
            raise
        if self.phase == "done":
            release_motion_operation(self.state, self)
            return {}
        return DeferredResponse(self.poll, self.cancel)

    def arm(self, phase):
        self.phase = phase
        self.boundary = self.runtime.pdo_command_boundary
        self.deadline = time.monotonic() + self.timeout
        self.words = {
            axis: int(self.runtime.slaves[axis].rxpdo.controlword) for axis in self.axes
        }

    def apply_confirmed_mode(self):
        for axis in self.axes:
            self.state["motion_modes"][axis] = self.mode
        update_motion_mode_summary(self.state)
        if self.mode == "pv":
            for axis in self.changing_axes:
                # The old mode's Halt can be released once the new mode has
                # been confirmed with neutral output.
                self.runtime.slaves[axis].rxpdo.controlword &= ~0x0100
        self.mode_confirmed = True
        if self.velocities is None:
            self.phase = "done"
            return
        self.velocity_applied = True
        for axis, velocity in self.velocities.items():
            track_pv_setpoint(self.runtime, self.state, axis, velocity)
            self.runtime.slaves[axis].rxpdo.target_velocity = velocity
            self.runtime.sync_velocity_command(axis, velocity)
        self.arm("velocity_sent")

    def poll(self):
        if self.error is not None:
            raise self.error
        runtime = self.runtime
        try:
            if self.owner is not None and (self.state.get("command_authority_owner") != self.owner
                                           or self.state.get("authority_release")):
                raise AuthorityRequiredException()
            for axis in self.axes:
                slave = runtime.slaves[axis]
                unchanged = (int(slave.rxpdo.mode_of_operation) == self.requested_modes[axis]
                             and self.words[axis] == int(slave.rxpdo.controlword))
                if not unchanged:
                    raise InvalidStateException(self.command, "axis_mode_output_changed")
            if time.monotonic() >= self.deadline:
                raise OperationTimeoutException(self.phase, self.timeout)
            if (not runtime.pdo_feedback_valid or runtime.pdo_feedback_cycle <= self.boundary
                    or any(runtime.pdo_feedback_commands[axis] != (self.requested_modes[axis], self.words[axis])
                           for axis in self.axes)):
                return None
            for axis in self.axes:
                bits = int(runtime.slaves[axis].txpdo.statusword)
                if bits & 8 or (self.velocities is not None and not bits & 4):
                    raise InvalidStateException(self.command, "axis_disabled_or_fault")
            if not all(int(runtime.slaves[axis].txpdo.mode_of_operation_display) == code
                       for axis, code in self.requested_modes.items()):
                return None
            if self.phase == "mode_display":
                self.apply_confirmed_mode()
            elif all(runtime.pdo_feedback_target_velocities[axis] == velocity
                     for axis, velocity in self.velocities.items()):
                self.phase = "done"
            if self.phase != "done":
                return None
            release_motion_operation(self.state, self)
            return {}
        except Exception:
            self.cancel("mode_or_velocity_unconfirmed")
            raise

    def cancel(self, reason="client_closed"):
        if self.error is not None:
            return
        self.error = InvalidStateException(self.command, reason)
        release_motion_operation(self.state, self)
        if reason == "axis_fault" and self.mode_confirmed:
            return
        affected_axes = self.axes if self.velocity_applied else self.changing_axes
        for axis in affected_axes:
            slave = self.runtime.slaves[axis]
            if int(slave.txpdo.statusword) & 8:
                continue
            try:
                clear_axis_velocity_command(self.runtime, axis)
                if not self.mode_confirmed:
                    slave.rxpdo.mode_of_operation = axis_device_profile(
                        self.runtime, axis,
                    ).mode_code(self.old_modes[axis])
                if self.velocities is not None:
                    hold_axis_at_actual_position(self.runtime, self.state, axis)
                    reserve_motion(self.runtime, self.state, axis)
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as error:
                self.runtime.logger.event(f"Motion transition cleanup failed: axis={axis} error={error}",
                                          include_history=False)
