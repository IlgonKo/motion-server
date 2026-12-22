from motion_server.app.axis_parameters import PROFILE_RAMPS, profile_job_key, software_limit_job_key
from motion_server.app.cyclic_sdo import sdo_call, submit_sdo
from motion_server.control.axis_units import (
    axis_motion_api_to_drive,
    axis_motion_drive_to_api,
    axis_position_api_to_drive,
    axis_position_drive_to_api,
    motion_limits_drive_to_api,
)
from motion_server.control.drive_mode_transition import DriveModeTransition
from motion_server.control.motion_admission import require_motion_idle
from motion_server.control.pdo_contract import require_pdo_fields_for_mode
from motion_server.device_manager.profile_access import (
    axis_device_profile,
    axis_motion_modes,
)
from motion_server.control.axis_operations import (
    axis_count,
    reject_if_pv_not_allowed,
)
from motion_server.api import (
    public_command_name,
    raise_operation_rejected,
    require_uint32,
    selected_axes,
)
from motion_server.failure import MotionServerException, OperationException


PROFILE_ACCESS_ERRORS = (
    MotionServerException,
    OSError,
    AttributeError,
    TypeError,
    ValueError,
    OverflowError,
    RuntimeError,
)


def set_motion_limits(message, runtime, state, client):
    return submit_sdo(
        runtime, set_motion_limits_steps(message, runtime, state, client),
        key="axis_settings", owner=client.get("id") if client else None,
    )


def set_motion_limits_steps(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
        for axis_index in axes:
            current_limits = list(runtime.axis_parameters.motion_limits[axis_index])
            positive_velocity_limit = axis_motion_api_to_drive(
                state,
                axis_index,
                message.get(
                    "positive_velocity_limit",
                    message.get(
                        "max_profile_velocity_positive",
                        message.get(
                            "max_profile_velocity",
                            axis_motion_drive_to_api(
                                state,
                                axis_index,
                                current_limits[0],
                                "velocity",
                            ),
                        ),
                    ),
                )
            )
            negative_velocity_limit = axis_motion_api_to_drive(
                state,
                axis_index,
                message.get(
                    "negative_velocity_limit",
                    message.get(
                        "max_profile_velocity_negative",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_limits[1],
                            "velocity",
                        ),
                    ),
                )
            )
            max_acceleration = axis_motion_api_to_drive(
                state,
                axis_index,
                message.get(
                    "max_acceleration",
                    message.get(
                        "acceleration",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_limits[2],
                            "acceleration",
                        ),
                    ),
                ),
                "acceleration",
            )
            max_deceleration = axis_motion_api_to_drive(
                state,
                axis_index,
                message.get(
                    "max_deceleration",
                    message.get(
                        "deceleration",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_limits[3],
                            "deceleration",
                        ),
                    ),
                ),
                "deceleration",
            )
            yield from update_axis_motion_limits_steps(
                runtime,
                state,
                axis_index,
                positive_velocity_limit,
                negative_velocity_limit,
                max_acceleration,
                max_deceleration,
            )
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return


def update_axis_motion_limits(
    runtime,
    state,
    axis_index,
    positive_velocity_limit,
    negative_velocity_limit,
    acceleration,
    deceleration,
):
    return submit_sdo(runtime, update_axis_motion_limits_steps(runtime, state, axis_index, positive_velocity_limit, negative_velocity_limit, acceleration, deceleration))


def update_axis_motion_limits_steps(
    runtime,
    state,
    axis_index,
    positive_velocity_limit,
    negative_velocity_limit,
    acceleration,
    deceleration,
):
    requested_limits = [
        positive_velocity_limit,
        negative_velocity_limit,
        acceleration,
        deceleration,
    ]
    profile = axis_device_profile(runtime, axis_index)
    write_error = None
    try:
        yield from profile.write_motion_limits_steps(runtime, axis_index, *requested_limits)
    except PROFILE_ACCESS_ERRORS as exc:
        write_error = exc
    try:
        readback = yield from profile.read_motion_limits_steps(runtime, axis_index)
    except PROFILE_ACCESS_ERRORS as readback_error:
        if write_error is not None:
            raise write_error from readback_error
        raise
    runtime.axis_parameters.update_axis(axis_index, motion_limits=readback)
    runtime.slaves[axis_index].motion_server_motion_limits = list(readback)
    api_axis_limits = motion_limits_drive_to_api(state, axis_index, readback)
    current_jerk = runtime.motion_limits[axis_index].jerk
    runtime.set_axis_motion_limits(
        axis_index,
        max(abs(api_axis_limits[0]), abs(api_axis_limits[1])),
        api_axis_limits[2],
        api_axis_limits[3],
        current_jerk,
    )
    if write_error is not None:
        raise write_error


def set_profile(message, runtime, state, client):
    return submit_sdo(
        runtime, set_profile_steps(message, runtime, state, client),
        key=profile_job_key(message["axis"]), owner=client.get("id") if client else None,
    )


def set_profile_steps(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
        for axis_index in axes:
            current_settings = list(runtime.axis_parameters.profile_settings[axis_index])
            is_pv_axis = state["motion_modes"][axis_index] == "pv"
            profile_velocity = float(
                message.get(
                    "profile_velocity",
                    message.get(
                        "velocity",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_settings[0],
                            "velocity",
                        ),
                    ),
                )
            )
            if is_pv_axis:
                profile_velocity = axis_motion_drive_to_api(
                    state,
                    axis_index,
                    current_settings[0],
                    "velocity",
                )
            profile_acceleration = float(
                message.get(
                    "profile_acceleration",
                    message.get(
                        "acceleration",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_settings[1],
                            "acceleration",
                        ),
                    ),
                )
            )
            profile_deceleration = float(
                message.get(
                    "profile_deceleration",
                    message.get(
                        "deceleration",
                        axis_motion_drive_to_api(
                            state,
                            axis_index,
                            current_settings[2],
                            "deceleration",
                        ),
                    ),
                )
            )
            profile_jerk = None
            if (
                not is_pv_axis
                and ("profile_jerk" in message or "jerk" in message)
            ):
                profile_jerk = float(
                    message.get(
                        "profile_jerk",
                        message.get("jerk"),
                    )
                )
            yield from update_axis_profile_settings_steps(
                runtime,
                state,
                axis_index,
                axis_motion_api_to_drive(state, axis_index, profile_velocity),
                axis_motion_api_to_drive(
                    state,
                    axis_index,
                    profile_acceleration,
                    "acceleration",
                ),
                axis_motion_api_to_drive(
                    state,
                    axis_index,
                    profile_deceleration,
                    "deceleration",
                ),
                (
                    axis_motion_api_to_drive(state, axis_index, profile_jerk, "jerk")
                    if profile_jerk is not None
                    else None
                ),
            )
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    runtime.logger.status(
        "Received axis/profile: "
        f"axes={axes} profile_settings={runtime.axis_parameters.profile_settings}",
    )


def update_axis_profile_settings(
    runtime,
    state,
    axis_index,
    profile_velocity,
    profile_acceleration,
    profile_deceleration,
    profile_jerk=None,
):
    return submit_sdo(runtime, update_axis_profile_settings_steps(runtime, state, axis_index, profile_velocity, profile_acceleration, profile_deceleration, profile_jerk))


def update_axis_profile_settings_steps(
    runtime,
    state,
    axis_index,
    profile_velocity,
    profile_acceleration,
    profile_deceleration,
    profile_jerk=None,
):
    current_jerk = runtime.axis_parameters.profile_settings[axis_index][3]
    is_pv_axis = state["motion_modes"][axis_index] == "pv"
    profile = axis_device_profile(runtime, axis_index)
    write_error = None
    profile_velocity_pdo_mapped = (
        not is_pv_axis and profile_velocity_is_pdo_mapped(runtime, axis_index)
    )
    for index in PROFILE_RAMPS:
        runtime.axis_parameters.invalidate_profile_value(axis_index, index)
    try:
        if is_pv_axis:
            yield sdo_call(runtime.sdo.write_uint32,
                axis_index,
                profile.PROFILE_ACCELERATION_INDEX,
                0,
                max(0, int(profile_acceleration)),
            )
            yield sdo_call(runtime.sdo.write_uint32,
                axis_index,
                profile.PROFILE_DECELERATION_INDEX,
                0,
                max(0, int(profile_deceleration)),
            )
        else:
            if profile_velocity_pdo_mapped:
                yield from write_profile_settings_with_pdo_velocity(
                    runtime,
                    axis_index,
                    profile,
                    profile_velocity,
                    profile_acceleration,
                    profile_deceleration,
                )
            else:
                yield from profile.write_profile_settings_steps(
                    runtime,
                    axis_index,
                    profile_velocity,
                    profile_acceleration,
                    profile_deceleration,
                )
        if profile_jerk is not None:
            yield from profile.write_profile_jerk_steps(runtime, axis_index, profile_jerk)
    except PROFILE_ACCESS_ERRORS as exc:
        write_error = exc

    try:
        readback = yield from profile.read_profile_settings_steps(
            runtime, axis_index, require_jerk=profile_jerk is not None and write_error is None,
        )
    except PROFILE_ACCESS_ERRORS as readback_error:
        if write_error is not None:
            raise write_error from readback_error
        raise

    if profile_velocity_pdo_mapped:
        readback = list(readback)
        readback[0] = runtime.slaves[axis_index].rxpdo.profile_velocity
    runtime.axis_parameters.update_axis(axis_index, profile_settings=readback)
    if not is_pv_axis:
        synchronize_profile_velocity_command(runtime, axis_index, readback[0])
    if write_error is not None:
        raise write_error


def synchronize_profile_velocity_command(runtime, axis_index, profile_velocity):
    rxpdo = runtime.slaves[axis_index].rxpdo
    if not profile_velocity_is_pdo_mapped(runtime, axis_index):
        return
    rxpdo.profile_velocity = require_uint32(
        profile_velocity,
        f"axis {axis_index} profile_velocity",
    )


def profile_velocity_is_pdo_mapped(runtime, axis_index):
    return runtime.slaves[axis_index].rxpdo.has_field("profile_velocity")


def write_profile_settings_with_pdo_velocity(
    runtime,
    axis_index,
    profile,
    profile_velocity,
    profile_acceleration,
    profile_deceleration,
):
    yield sdo_call(runtime.sdo.write_uint32,
        axis_index,
        profile.PROFILE_VELOCITY_INDEX,
        0,
        max(0, int(profile_velocity)),
    )
    synchronize_profile_velocity_command(runtime, axis_index, profile_velocity)
    yield sdo_call(runtime.sdo.write_uint32,
        axis_index,
        profile.PROFILE_ACCELERATION_INDEX,
        0,
        max(0, int(profile_acceleration)),
    )
    yield sdo_call(runtime.sdo.write_uint32,
        axis_index,
        profile.PROFILE_DECELERATION_INDEX,
        0,
        max(0, int(profile_deceleration)),
    )


def set_software_position_limits(message, runtime, state, client):
    return submit_sdo(
        runtime, set_software_position_limits_steps(message, runtime, state, client),
        key=software_limit_job_key(message["axis"]), owner=client.get("id") if client else None,
    )


def set_software_position_limits_steps(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
        for axis_index in axes:
            profile = axis_device_profile(runtime, axis_index)
            current_limits = runtime.axis_parameters.software_limits_for_axis(axis_index)
            if current_limits is None and not {"negative_limit", "positive_limit"} <= message.keys():
                current_limits = yield from profile.read_software_position_limits_steps(
                    runtime, axis_index,
                )
            negative_limit_api, positive_limit_api = (
                float(message[field]) if field in message else
                axis_position_drive_to_api(state, axis_index, current_limits[i])
                for i, field in enumerate(("negative_limit", "positive_limit"))
            )
            negative_limit = int(round(axis_position_api_to_drive(
                state,
                axis_index,
                negative_limit_api,
            )))
            positive_limit = int(round(axis_position_api_to_drive(
                state,
                axis_index,
                positive_limit_api,
            )))
            if negative_limit > positive_limit:
                raise ValueError(
                    "negative software position limit is greater than "
                    f"positive limit. axis={axis_index} "
                    f"negative={negative_limit} positive={positive_limit}"
                )
            write_error = None
            runtime.axis_parameters.invalidate_axis(
                axis_index, "Software limit write awaiting readback",
                fields=("software_position_limits",),
            )
            try:
                yield from profile.write_software_position_limits_steps(
                    runtime,
                    axis_index,
                    negative_limit,
                    positive_limit,
                )
            except PROFILE_ACCESS_ERRORS as exc:
                write_error = exc
            try:
                readback_limits = yield from profile.read_software_position_limits_steps(
                    runtime,
                    axis_index,
                )
            except PROFILE_ACCESS_ERRORS as readback_error:
                if write_error is not None:
                    raise write_error from readback_error
                raise
            runtime.axis_parameters.update_axis(
                axis_index,
                software_position_limits=readback_limits,
            )
            runtime.logger.status(
                "Axis software position limits write: "
                f"axis={axis_index} "
                f"api=({negative_limit_api}, {positive_limit_api}) "
                f"drive=({negative_limit}, {positive_limit}) "
                f"readback={readback_limits} "
                f"metadata={runtime.axis_parameters.axis_metadata[axis_index]}",
            )
            if write_error is not None:
                raise write_error
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    runtime.logger.status(
        "Received axis/software_position_limits: "
        f"axes={axes} limits={runtime.axis_parameters.software_position_limits}",
    )


def reject_command(client, command, message):
    if client is None:
        return
    raise OperationException(command)


def set_mode(message, runtime, state, client=None):
    command = public_command_name(message)
    requested_mode = str(message.get("mode", "")).strip().lower()
    if requested_mode not in axis_motion_modes(runtime):
        error_message = f"Ignored invalid motion mode: {requested_mode}"
        print(error_message, flush=True)
        reject_command(client, command, error_message)
        return

    axis_value = message.get("axis", None)
    if axis_value is None:
        axis_indices = list(range(axis_count(runtime)))
    else:
        try:
            axis_index = int(axis_value)
        except (TypeError, ValueError):
            error_message = f"Ignored motion mode for invalid axis: {axis_value}"
            print(error_message, flush=True)
            reject_command(client, command, error_message)
            return
        if axis_index < 0 or axis_index >= axis_count(runtime):
            error_message = f"Ignored motion mode for invalid axis: {axis_index}"
            print(error_message, flush=True)
            reject_command(client, command, error_message)
            return
        axis_indices = [axis_index]

    require_motion_idle(runtime, state, axis_indices, command)

    if requested_mode == "pv" and reject_if_pv_not_allowed(
        state,
        axis_indices,
        client,
        command,
    ):
        return

    try:
        for axis_index in axis_indices:
            require_pdo_fields_for_mode(runtime, requested_mode, axis_index)
    except Exception as exc:
        error_message = (
            f"Ignored motion mode {requested_mode.upper()}: {exc}"
        )
        print(error_message, flush=True)
        reject_command(client, command, error_message)
        return

    return DriveModeTransition(runtime, state, axis_indices, requested_mode, command, client).start()
