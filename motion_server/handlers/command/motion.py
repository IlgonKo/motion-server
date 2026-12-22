from motion_server.app.axis_parameters import profile_job_key, software_limit_job_key
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.control.axis_units import (
    axis_motion_api_to_drive,
    axis_position_api_to_drive,
)
from motion_server.control.axis_operations import (
    actual_positions,
    disabled_operation_axes,
    faulted_axes,
    hold_faulted_axes,
)
from motion_server.control.setpoint_output import (
    command_csp_positions,
    command_profile_velocities,
)
from motion_server.control.motion_admission import require_motion_idle, reserve_motion
from motion_server.control.pdo_contract import require_pdo_fields_for_mode
from motion_server.control.pp_handshake import PpHandshake
from motion_server.api import (
    public_command_name,
    raise_operation_rejected,
    require_int32,
    require_uint32,
    selected_axes,
)
from motion_server.failure import (
    InvalidArgumentException, InvalidStateException, LimitViolationException, OperationConflictException,
)


def unreferenced_axes(runtime, axes):
    return [
        axis_index
        for axis_index in axes
        if not int(runtime.slaves[axis_index].txpdo.statusword)
        & axis_device_profile(runtime, axis_index).HOMING_REFERENCED_MASK
    ]


def require_pp_position_limits(runtime, axes, positions, command):
    scheduler = getattr(runtime, "cyclic_sdo", None)
    for axis in axes:
        if scheduler is not None and scheduler.has_pending_write(software_limit_job_key(axis)):
            raise OperationConflictException(command, "software_position_limits_pending")
        limits = runtime.axis_parameters.software_limits_for_axis(axis)
        if limits is None or limits[0] > limits[1]:
            raise InvalidStateException(command, "software_position_limits_unconfirmed")
        lower, upper = limits
        if not lower <= positions[axis] <= upper:
            raise LimitViolationException(
                f"axis {axis} target_position", positions[axis], minimum=lower, maximum=upper,
            )


def require_pp_profiles(runtime, axes, velocities, command):
    scheduler = getattr(runtime, "cyclic_sdo", None)
    for axis in axes:
        if scheduler is not None and scheduler.has_pending_write(profile_job_key(axis)):
            raise OperationConflictException(command, f"axis {axis} profile_write_pending")
        # PP requires 0x6081 in RxPDO. B4 will latch the next output value.
        velocity = velocities.get(axis, runtime.slaves[axis].rxpdo.profile_velocity)
        for field, index, value in (
            ("profile_velocity", 0x6081, velocity),
            ("profile_acceleration", 0x6083, runtime.axis_parameters.profile_value(axis, 0x6083)),
            ("profile_deceleration", 0x6084, runtime.axis_parameters.profile_value(axis, 0x6084)),
        ):
            if value is not None and value > 0:
                continue
            reason = "profile_unconfirmed" if value is None else "profile_must_be_positive"
            if index == 0x6081 and axis in velocities:
                error = InvalidArgumentException(field, reason, public_value=value)
            else:
                error = InvalidStateException(command, reason)
            error.operation_context = {
                "axis": axis, "field": field, "index": index, "subindex": 0, "raw_value": value,
            }
            raise error


def command_position_axes(message, runtime, state, axes, positions, client):
    command = public_command_name(message)
    faults = faulted_axes(runtime)
    if faults:
        hold_faulted_axes(runtime, state)
        runtime.sync_trajectory_to_actual_positions()
        raise InvalidStateException(command, "axis_fault")

    if disabled_operation_axes(runtime, axes):
        raise InvalidStateException(command, "axis_disabled")

    pp_axes = [axis for axis in axes if state["motion_modes"][axis] == "pp"]
    csp_axes = [axis for axis in axes if state["motion_modes"][axis] == "csp"]
    if len(pp_axes) + len(csp_axes) != len(axes):
        raise InvalidStateException(command, "axis_position_mode_required")
    pending = state.get("_pending_motion", {})
    if any(axis in pending for axis in csp_axes):
        raise OperationConflictException(command, "axis_motion_active")
    if pp_axes:
        require_motion_idle(runtime, state, pp_axes, command)
        for axis in pp_axes:
            require_pdo_fields_for_mode(runtime, "pp", axis)
            slave = runtime.slaves[axis]
            code = axis_device_profile(runtime, axis).PROFILE_POSITION_MODE
            if int(slave.txpdo.mode_of_operation_display) != code or int(slave.rxpdo.mode_of_operation) != code:
                raise InvalidStateException(command, "pp_mode_unconfirmed")
        require_pp_position_limits(runtime, pp_axes, positions, command)

    velocities = move_profile_velocity_values(message, runtime, state, axes)
    require_pp_profiles(runtime, pp_axes, velocities, command)

    def apply_pp():
        # Direct OD reads can refresh the cache during the initial ACK clear.
        require_pp_position_limits(runtime, pp_axes, positions, command)
        require_pp_profiles(runtime, pp_axes, velocities, command)
        apply_move_profile_velocity(runtime, velocities, pp_axes)
        for axis in pp_axes:
            state["target_positions"][axis] = positions[axis]
            runtime.slaves[axis].rxpdo.target_position = positions[axis]
            reserve_motion(runtime, state, axis, position=positions[axis])

    def apply_csp():
        if csp_axes:
            apply_move_profile_velocity(runtime, velocities, csp_axes)
            for axis in csp_axes:
                state["target_positions"][axis] = positions[axis]
            command_csp_positions(runtime, state["target_positions"], csp_axes)

    if pp_axes:
        return PpHandshake(
            runtime, state, axes, pp_axes, positions, apply_pp, apply_csp, message, client,
        ).start()
    apply_csp()


def axis_velocities_from_message(message, runtime, state, command):
    axes = selected_axes(message, runtime, command)
    if "velocities" in message:
        values = [
            float(value)
            for value in message.get("velocities", [])
        ]
    elif "velocity" in message:
        values = [float(message.get("velocity"))]
    else:
        raise ValueError(f"{command} requires velocities or velocity")

    if len(values) != len(axes):
        raise ValueError(
            f"{command} value count must match selected axes. "
            f"axes={len(axes)} values={len(values)}"
        )
    return axes, [
        axis_motion_api_to_drive(state, axis_index, value)
        for axis_index, value in zip(axes, values)
    ]


def axis_positions_from_message(message, runtime, state, command):
    axes = selected_axes(message, runtime, command)
    if "positions" in message:
        values = [
            float(value)
            for value in message.get("positions", [])
        ]
    elif "position" in message:
        values = [float(message.get("position"))]
    else:
        raise ValueError(f"{command} requires positions or position")

    if len(values) != len(axes):
        raise ValueError(
            f"{command} value count must match selected axes. "
            f"axes={len(axes)} values={len(values)}"
        )

    positions = list(state["target_positions"])
    for axis_index, value in zip(axes, values):
        positions[axis_index] = require_int32(
            axis_position_api_to_drive(state, axis_index, value),
            f"axis {axis_index} target_position",
        )
    return positions


def axis_distances_from_message(message, runtime, state, command):
    axes = selected_axes(message, runtime, command)
    if "distances" in message:
        values = [
            float(value)
            for value in message.get("distances", [])
        ]
    elif "distance" in message:
        values = [float(message.get("distance"))]
    else:
        raise ValueError(f"{command} requires distances or distance")

    if len(values) != len(axes):
        raise ValueError(
            f"{command} value count must match selected axes. "
            f"axes={len(axes)} values={len(values)}"
        )
    return axes, [
        require_int32(
            axis_position_api_to_drive(state, axis_index, value),
            f"axis {axis_index} target_distance",
        )
        for axis_index, value in zip(axes, values)
    ]


def move_absolute(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
        positions = axis_positions_from_message(message, runtime, state, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    not_referenced = unreferenced_axes(runtime, axes)
    if not_referenced:
        message_text = (
            "Absolute move requires referenced axes. "
            f"unreferenced_axes={not_referenced} "
            f"statuswords={[f'0x{runtime.slaves[index].txpdo.statusword:04X}' for index in not_referenced]}"
        )
        raise_operation_rejected(client, command, message_text)
        print(f"Ignored {command}: {message_text}", flush=True)
        return

    return command_position_axes(message, runtime, state, axes, positions, client)


def move_relative(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes, distances = axis_distances_from_message(message, runtime, state, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    positions = runtime.relative_target_positions(axes, distances)
    for axis_index in axes:
        positions[axis_index] = require_int32(
            positions[axis_index],
            f"axis {axis_index} target_position",
        )
    return command_position_axes(message, runtime, state, axes, positions, client)


def move_velocity(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes, velocities = axis_velocities_from_message(message, runtime, state, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    return command_profile_velocities(runtime, state, axes, velocities, command, client)


def move_profile_velocity_values(message, runtime, state, axes):
    if "profile_velocity" not in message and "profile_velocities" not in message:
        return {}

    if "profile_velocities" in message:
        values = [
            float(value)
            for value in message.get("profile_velocities", [])
        ]
        if len(values) != len(axes):
            raise InvalidArgumentException("profile_velocities", "count must match selected axes")
    else:
        values = [float(message.get("profile_velocity")) for _axis in axes]

    velocities = {}
    for axis, velocity in zip(axes, values):
        raw = axis_motion_api_to_drive(state, axis, velocity)
        if runtime.slaves[axis].rxpdo.has_field("profile_velocity"):
            try:
                raw = require_uint32(raw, f"axis {axis} profile_velocity")
            except (ValueError, OverflowError) as exc:
                error = InvalidArgumentException(
                    "profile_velocity", "outside uint32 drive range", public_value=velocity,
                )
                error.operation_context = {
                    "axis": axis, "field": "profile_velocity", "index": 0x6081, "subindex": 0,
                }
                raise error from exc
        velocities[axis] = raw
    return velocities


def apply_move_profile_velocity(runtime, velocities, axes):
    for axis in axes:
        if axis in velocities:
            runtime.axis_parameters.update_profile_value(axis, 0x6081, velocities[axis], source="motion_command")
            pdo = runtime.slaves[axis].rxpdo
            if pdo.has_field("profile_velocity"):
                pdo.profile_velocity = velocities[axis]
