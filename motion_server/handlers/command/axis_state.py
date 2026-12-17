from motion_server.app.recovery import restart_axis_runtime
from motion_server.app.cyclic_sdo import sdo_call, submit_sdo

from device.capabilities import DeviceCapability

from motion_server.handlers.command.homing import finish_homing
from motion_server.control.axis_control_transition import await_axis_control
from motion_server.control.motion_admission import cancel_motion_operations, require_motion_idle
from motion_server.handlers.status import axes_status_message
from motion_server.control.axis_operations import (
    axis_count,
    clear_axis_velocity_command,
    hold_axis_at_actual_position,
    operation_enabled_axes,
)
from motion_server.api import (
    public_command_name,
    raise_operation_rejected,
    selected_axes,
)
from motion_server.api.encoder import status_data
from motion_server.api.deferred import DeferredResponse
from motion_server.app.state import inactive_trajectory_state
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    DeviceAccessException,
    MotionServerException,
    PartialFailure,
    InvalidStateException,
    OperationConflictException,
    collect_target_results,
)

HALT_BIT = 1 << 8
OPERATION_ENABLED_MASK = 0x006F
OPERATION_ENABLED_STATUS = 0x0027


def request_axis_halt(runtime, axis_index):
    slave = runtime.slaves[axis_index]
    slave.rxpdo.controlword = int(slave.rxpdo.controlword) | HALT_BIT


def stop_axis_motion(runtime, state, axis_index, *, disabling=False):
    from motion_server.handlers.command.jog import cancel_jog_transition
    reason = "axis_disabled" if disabling else "axis_stop"
    try:
        cancel_jog_transition(runtime, state, axis_index, reason)
        if disabling:
            # A mode change or Servo On must never revive a retained velocity.
            clear_axis_velocity_command(runtime, axis_index)
        hold_axis_at_actual_position(runtime, state, axis_index)
        runtime.sync_trajectory_to_actual_position(axis_index)

        slave = runtime.slaves[axis_index]
        enabled = axis_index in operation_enabled_axes(runtime, [axis_index])
        motion_mode = state["motion_modes"][axis_index]

        if motion_mode == "pv" and not disabling:
            slave.rxpdo.target_velocity = 0
            runtime.sync_velocity_command(axis_index, 0.0)
        elif motion_mode == "jog":
            jog_bits = (1 << 4) | (1 << 5) | (1 << 11) | (1 << 12)
            slave.rxpdo.controlword = int(slave.rxpdo.controlword) & ~jog_bits

        if enabled and int(slave.rxpdo.controlword) & 8 and motion_mode in {"pp", "csp"}:
            request_axis_halt(runtime, axis_index)
    except (OSError, AttributeError, IndexError, TypeError, ValueError) as exc:
        raise DeviceAccessException("axis_stop") from exc


def stop_motion_axes(runtime, state, axes):
    runtime.sdo_pause_through_cycle = runtime.pdo_command_boundary
    cancel_motion_operations(runtime, state, axes, "axis_stop", reserve_stop=True)
    result = collect_target_results(
        axes,
        lambda axis_index: stop_axis_motion(runtime, state, axis_index),
    )
    runtime.set_target_positions(state["target_positions"])
    return result


def disable_axis_motion(runtime, state, axis_index):
    stop_failure = None
    try:
        stop_axis_motion(runtime, state, axis_index, disabling=True)
    except MotionServerException as exc:
        stop_failure = exc

    try:
        set_axis_controlword(runtime, axis_index, 0x0007)
    except MotionServerException:
        if stop_failure is None:
            raise

    if stop_failure is not None:
        raise stop_failure


def disable_motion_axes(runtime, state, axes):
    runtime.sdo_pause_through_cycle = runtime.pdo_command_boundary
    cancel_motion_operations(runtime, state, axes, "axis_disabled", reserve_stop=True)
    result = collect_target_results(
        axes,
        lambda axis_index: disable_axis_motion(runtime, state, axis_index),
    )
    runtime.set_target_positions(state["target_positions"])
    return result


def stop_system(message, runtime, state):
    mode = str(message.get("mode", "controlled")).strip().lower()
    if mode != "controlled":
        print(f"Ignored unsupported system/stop mode: {mode}", flush=True)
        return

    axes = list(range(axis_count(runtime)))
    cancel_motion_operations(runtime, state, axes, "axis_stop")
    if state.get("homing", {}).get("active"):
        finish_homing(runtime, state, "stopped", "Homing stopped by system/stop.")

    state["trajectory"] = inactive_trajectory_state("system_stop")
    result = stop_motion_axes(runtime, state, axes)

    runtime.logger.status(
        "Received system/stop: "
        f"mode={mode} hold_positions={state['target_positions']}",
    )
    return result


def stop_axes(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return
    cancel_motion_operations(runtime, state, axes, "axis_stop")
    if state.get("homing", {}).get("active"):
        finish_homing(runtime, state, "stopped", "Homing stopped by axis/stop.")

    state["trajectory"] = inactive_trajectory_state("axis_stop")
    result = stop_motion_axes(runtime, state, axes)
    if isinstance(result, PartialFailure):
        return result

    runtime.logger.status(
        "Received axis stop: "
        f"command={command} axes={axes} hold_positions={state['target_positions']}",
    )


def reset_faults(runtime, state, axis_indices=None):
    axes = list(range(axis_count(runtime))) if axis_indices is None else axis_indices
    command = "axis_fault_reset"
    if any(axis in state.get("_pending_motion", {}) for axis in axes):
        raise OperationConflictException(command, "axis_transition_active")
    return await_axis_control(
        runtime, state, axes, command, "fault_reset",
        lambda count: {
            "axes": axes,
            "fault_count": count,
            "message": "Axis Fault Reset completed.",
        },
    )


def fault_reset_axes(message, runtime, state, client):
    command = public_command_name(message)
    return reset_faults(runtime, state, selected_axes(message, runtime, command))


def restart_axis(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return
    if len(axes) != 1:
        raise_operation_rejected(client, command, f"{command} requires exactly one axis.")
        return

    axis_index = axes[0]
    profile = axis_device_profile(runtime, axis_index)
    if DeviceCapability.AXIS_RESTART not in profile.capabilities:
        raise_operation_rejected(
            client,
            command,
            f"Device profile {profile.name!r} does not support axis restart.",
        )
        return
    def verify_ready():
        require_motion_idle(runtime, state, list(range(axis_count(runtime))), command)
        if any(
            int(slave.txpdo.statusword) & OPERATION_ENABLED_MASK == OPERATION_ENABLED_STATUS
            or int(slave.rxpdo.controlword) & 0x0008
            for slave in runtime.slaves
        ):
            raise InvalidStateException(command, "axis_servo_off_unconfirmed")

    verify_ready()
    disabled_controlwords = [int(slave.rxpdo.controlword) for slave in runtime.slaves]
    disabled_statuswords = [int(slave.txpdo.statusword) for slave in runtime.slaves]

    def write_restart(value):
        verify_ready()
        return profile.write_axis_restart_command(runtime, axis_index, value)

    def steps():
        yield sdo_call(write_restart, 0, before_send=verify_ready)
        result = yield sdo_call(write_restart, 1, before_send=verify_ready)
        return complete_restart(runtime, state, axis_index, result, disabled_controlwords, disabled_statuswords)

    result = submit_sdo(runtime, steps(), key="axis_restart", owner=client.get("id") if client else None)
    if isinstance(result, DeferredResponse):
        return DeferredResponse(result.poll, result.cancel, completes_bus_recovery=True)
    return result


def complete_restart(runtime, state, axis_index, result, disabled_controlwords, disabled_statuswords):
    try:
        recovery_result = restart_axis_runtime(runtime, state, axis_index)
        result["disabled_controlwords"] = [
            f"0x{value:04X}" for value in disabled_controlwords
        ]
        result["disabled_statuswords"] = [
            f"0x{value:04X}" for value in disabled_statuswords
        ]
        result["recovery"] = recovery_result
    except Exception as exc:
        raise DeviceAccessException("axis_restart") from exc
    runtime.logger.status(
        "Axis restart requested: "
        f"axis={axis_index} result={result}",
    )
    return {
        "axis": axis_index,
        "result": result,
        "message": "Axis restart completed.",
    }


def enable(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return
    if any(axis in state.get("_pending_motion", {}) for axis in axes):
        raise OperationConflictException(command, "axis_transition_active")
    return await_axis_control(
        runtime, state, axes, command, "enable",
        lambda _: status_data(axes_status_message(runtime, state, client["id"], include_motion_idle=False)),
    )


def disable(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return

    trajectory = state.get("trajectory", {})
    if trajectory.get("active") and set(axes) & set(trajectory.get("axes", [])):
        state["trajectory"] = inactive_trajectory_state("axis_disable")

    homing = state.get("homing", {})
    stop_homing = homing.get("active") and set(axes) & set(homing.get("axes", []))
    result = None
    failure = None
    try:
        result = disable_motion_axes(runtime, state, axes)
    except MotionServerException as exc:
        failure = exc

    if stop_homing:
        try:
            # Outputs for the selected axes are already disabled before the
            # Homing cleanup sends PDOs or restores the previous mode.
            finish_homing(runtime, state, "stopped", "Homing stopped by axis/disable.")
        except MotionServerException as exc:
            if failure is None and not isinstance(result, PartialFailure):
                failure = exc

    if failure is not None:
        raise failure
    failures = result.failed if isinstance(result, PartialFailure) else ()
    confirmed_axes = result.succeeded if isinstance(result, PartialFailure) else axes
    return await_axis_control(
        runtime, state, confirmed_axes, command, "disable",
        lambda _: status_data(axes_status_message(runtime, state, client["id"], include_motion_idle=False)),
        failures,
    )


def set_axis_controlword(runtime, axis_index, controlword):
    try:
        runtime.slaves[axis_index].rxpdo.controlword = controlword
    except (OSError, AttributeError, TypeError, ValueError) as exc:
        raise DeviceAccessException("axis_controlword_write") from exc


def set_axes_controlword(runtime, axes, controlword):
    return collect_target_results(
        axes,
        lambda axis_index: set_axis_controlword(runtime, axis_index, controlword),
    )


def is_operation_enabled_controlword(controlword):
    return (int(controlword) & 0x008F) in {0x000F, 0x001F}


def set_controlword(message, runtime, state):
    try:
        controlword = int(str(message.get("controlword")), 0)
    except (TypeError, ValueError):
        print(f"Ignored invalid controlword: {message.get('controlword')}", flush=True)
        return

    axis_value = message.get("axis", None)
    if axis_value is None:
        axis_indices = list(range(axis_count(runtime)))
        for slave in runtime.slaves:
            slave.rxpdo.controlword = controlword
        target_text = "all axes"
    else:
        try:
            axis_index = int(axis_value)
        except (TypeError, ValueError):
            print(f"Ignored controlword for invalid axis: {axis_value}", flush=True)
            return

        if axis_index < 0 or axis_index >= axis_count(runtime):
            print(f"Ignored controlword for invalid axis: {axis_index}", flush=True)
            return

        axis_indices = [axis_index]
        runtime.slaves[axis_index].rxpdo.controlword = controlword
        target_text = f"axis {axis_index}"

    if not is_operation_enabled_controlword(controlword):
        for axis_index in axis_indices:
            hold_axis_at_actual_position(runtime, state, axis_index)
        runtime.set_target_positions(state["target_positions"])

    runtime.logger.status(
        f"Manual controlword applied to {target_text}: 0x{controlword:04X}",
    )
