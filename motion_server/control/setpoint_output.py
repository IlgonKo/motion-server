from motion_server.control.pdo_contract import require_pdo_fields_for_mode
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.control.axis_operations import (
    faulted_axes,
    hold_faulted_axes,
    reject_if_any_axis_disabled,
)
from motion_server.control.drive_mode_transition import DriveModeTransition
from motion_server.control.motion_admission import require_pv_velocity_admission
from motion_server.api import require_int32
from motion_server.failure import InvalidStateException, LimitViolationException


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
    return DriveModeTransition(
        runtime, state, axis_indices, "pv", command, client, velocities=targets,
    ).start()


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
