import time

from motion_server.api import require_int32
from motion_server.api.deferred import DeferredResponse
from motion_server.control.pdo_contract import require_pdo_fields_for_mode
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.control.axis_operations import (
    clear_axis_velocity_command,
    faulted_axes,
    hold_axis_at_actual_position,
    hold_faulted_axes,
    reject_if_any_axis_disabled,
)
from motion_server.control.motion_admission import (
    register_motion_operation,
    release_motion_operation,
    require_pv_velocity_admission,
    reserve_motion,
    track_pv_setpoint,
)
from motion_server.failure import (
    AuthorityRequiredException,
    InvalidStateException,
    LimitViolationException,
    MotionServerException,
    OperationTimeoutException,
)


def command_profile_velocities(
    runtime,
    state,
    axis_indices,
    velocities,
    command,
    client=None,
):
    faults = faulted_axes(runtime)
    if faults:
        hold_faulted_axes(runtime, state)
        runtime.sync_trajectory_to_actual_positions()
        print(
            f"Ignored {command} because at least one drive is faulted. "
            f"faulted_axes={faults} "
            f"statuswords={[f'0x{slave.txpdo.statusword:04X}' for slave in runtime.slaves]}",
            flush=True,
        )
        raise InvalidStateException(command, "axis_fault")

    if reject_if_any_axis_disabled(runtime, axis_indices, client, command):
        return

    for axis_index in axis_indices:
        require_pdo_fields_for_mode(runtime, "pv", axis_index)

    reject_if_velocity_limits_exceeded(runtime, state, axis_indices, velocities)
    for axis in axis_indices:
        # Respect a pending disable or Quick Stop even before TxPDO catches up.
        if int(runtime.slaves[axis].rxpdo.controlword) & 0x008F != 0x000F:
            raise InvalidStateException(command, "axis_output_not_enabled")
    require_pv_velocity_admission(runtime, state, axis_indices, command)

    targets = {
        axis: require_int32(velocity, f"axis {axis} target_velocity")
        for axis, velocity in zip(axis_indices, velocities)
    }
    return PvVelocityUpdate(runtime, state, targets, command, client).start()


class PvVelocityUpdate:
    def __init__(self, runtime, state, targets, command, client):
        self.runtime = runtime
        self.state = state
        self.axes = tuple(targets)
        self.targets = targets
        self.command = command
        self.owner = None if client is None else client["id"]
        self.error = None
        self.expected_commands = {
            axis: (int(runtime.slaves[axis].rxpdo.mode_of_operation),
                   int(runtime.slaves[axis].rxpdo.controlword))
            for axis in self.axes
        }
        self.boundary = runtime.pdo_command_boundary
        self.timeout = max(0.25, 5 * runtime.cycle_time)

    def start(self):
        register_motion_operation(self.state, self)
        try:
            for axis, velocity in self.targets.items():
                track_pv_setpoint(self.runtime, self.state, axis, velocity)
                self.runtime.slaves[axis].rxpdo.target_velocity = velocity
                self.runtime.sync_velocity_command(axis, velocity)
        except (MotionServerException, AttributeError, OSError, RuntimeError, TypeError, ValueError, IndexError):
            self.cancel("velocity_output_failed")
            raise
        self.deadline = time.monotonic() + self.timeout
        return DeferredResponse(self.poll, self.cancel)

    def poll(self):
        if self.error is not None:
            raise self.error
        runtime = self.runtime
        try:
            if self.owner is not None and (self.state.get("command_authority_owner") != self.owner
                                           or self.state.get("authority_release")):
                raise AuthorityRequiredException()
            for axis, expected in self.expected_commands.items():
                pdo = runtime.slaves[axis].rxpdo
                if (int(pdo.mode_of_operation), int(pdo.controlword)) != expected:
                    raise InvalidStateException(self.command, "axis_mode_output_changed")
            if time.monotonic() >= self.deadline:
                raise OperationTimeoutException("velocity_sent", self.timeout)
            if (not runtime.pdo_feedback_valid or runtime.pdo_feedback_cycle <= self.boundary
                    or any(runtime.pdo_feedback_commands[axis] != expected
                           for axis, expected in self.expected_commands.items())):
                return None
            for axis, (mode, _) in self.expected_commands.items():
                feedback = runtime.slaves[axis].txpdo
                if int(feedback.statusword) & 0x000C != 0x0004:
                    raise InvalidStateException(self.command, "axis_disabled_or_fault")
                if (int(feedback.mode_of_operation_display) != mode
                        or runtime.pdo_feedback_target_velocities[axis] != self.targets[axis]):
                    return None
        except (MotionServerException, AttributeError, OSError, RuntimeError, TypeError, ValueError, IndexError):
            self.cancel("velocity_unconfirmed")
            raise
        release_motion_operation(self.state, self)
        return {}

    def cancel(self, reason="client_closed"):
        if self.error is not None:
            return
        self.error = InvalidStateException(self.command, reason)
        release_motion_operation(self.state, self)
        if reason == "axis_fault":
            return
        for axis in self.axes:
            if int(self.runtime.slaves[axis].txpdo.statusword) & 8:
                continue
            try:
                clear_axis_velocity_command(self.runtime, axis)
                hold_axis_at_actual_position(self.runtime, self.state, axis)
                reserve_motion(self.runtime, self.state, axis)
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as error:
                self.runtime.logger.event(
                    f"Velocity output cleanup failed: axis={axis} error={error}",
                    include_history=False,
                )


def reject_if_velocity_limits_exceeded(runtime, state, axis_indices, velocities):
    for axis_index, velocity in zip(axis_indices, velocities):
        limit = float(runtime.motion_limits[axis_index].max_velocity)
        drive_limit = abs(
            state["axis_devices"].motion_api_to_drive(
                axis_index,
                limit,
                "velocity",
            )
        )
        if abs(float(velocity)) > drive_limit + 1e-9:
            raise LimitViolationException(
                f"axis {axis_index} target_velocity",
                velocity,
                minimum=-drive_limit,
                maximum=drive_limit,
            )


def command_csp_positions(runtime, target_positions, axis_indices):
    checked_positions = list(target_positions)
    for axis_index in axis_indices:
        checked_positions[axis_index] = require_int32(
            checked_positions[axis_index],
            f"axis {axis_index} target_position",
        )
    for axis_index in axis_indices:
        slave = runtime.slaves[axis_index]
        profile = axis_device_profile(runtime, axis_index)
        slave.rxpdo.mode_of_operation = profile.CSP_MODE
        slave.rxpdo.controlword = 0x000F

    runtime.set_target_positions(checked_positions)
