import time

from motion_server.app.recovery import restart_axis_runtime

from device.capabilities import DeviceCapability

from motion_server.handlers.command.homing import finish_homing
from motion_server.control.motion_admission import cancel_motion_operations
from motion_server.app.cycle import exchange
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
from motion_server.app.state import inactive_trajectory_state
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    DeviceAccessException,
    MotionServerException,
    PartialFailure,
    collect_target_results,
)
from motion_server.diagnostic.models import DiagnosticSource, DiagnosticSourceType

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

        if enabled and motion_mode in {"pp", "csp"}:
            request_axis_halt(runtime, axis_index)
    except (OSError, AttributeError, IndexError, TypeError, ValueError) as exc:
        raise DeviceAccessException("axis_stop") from exc


def stop_motion_axes(runtime, state, axes):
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
    runtime.logger.status(
        "Received fault reset: pulsing fault reset bit, then switching on",
    )
    if axis_indices is None:
        axis_indices = list(range(axis_count(runtime)))
    original_controlwords = [
        int(runtime.slaves[axis_index].rxpdo.controlword)
        for axis_index in axis_indices
    ]

    for axis_index, controlword in zip(axis_indices, original_controlwords):
        slave = runtime.slaves[axis_index]
        slave.rxpdo.controlword = controlword & ~0x0080
    exchange(runtime, cycles=2)

    for axis_index, controlword in zip(axis_indices, original_controlwords):
        slave = runtime.slaves[axis_index]
        slave.rxpdo.controlword = controlword | 0x0080
    exchange(runtime, cycles=2)

    for axis_index, controlword in zip(axis_indices, original_controlwords):
        slave = runtime.slaves[axis_index]
        slave.rxpdo.controlword = controlword & ~0x0080
    exchange(runtime, cycles=2)

    for axis_index in axis_indices:
        runtime.slaves[axis_index].rxpdo.controlword = 0x0006
    exchange(runtime, cycles=5)

    for axis_index in axis_indices:
        runtime.slaves[axis_index].rxpdo.controlword = 0x0007
    exchange(runtime, cycles=5)

    runtime.logger.status(
        "Fault reset complete. "
        f"axes={axis_indices} "
        f"statuswords={[f'0x{runtime.slaves[index].txpdo.statusword:04X}' for index in axis_indices]} "
        f"controlwords={[f'0x{runtime.slaves[index].rxpdo.controlword:04X}' for index in axis_indices]}",
    )


def fault_reset_axes(message, runtime, state, client):
    command = public_command_name(message)
    try:
        axes = selected_axes(message, runtime, command)
    except Exception as exc:
        raise_operation_rejected(client, command, str(exc))
        return
    reset_faults(runtime, state, axes)
    manager = state["diagnostic_manager"]
    acknowledged = []
    for axis_index in axes:
        acknowledged.extend(
            manager.acknowledge_faults(
                source=DiagnosticSource(DiagnosticSourceType.AXIS, axis_index),
            )
        )
    return {
        "axes": axes,
        "fault_count": len(acknowledged),
        "message": "Axis Fault Reset completed.",
    }


def wait_axis_not_operation_enabled(runtime, axis_index, max_cycles=50):
    for _ in range(max(1, int(max_cycles))):
        exchange(runtime, cycles=1)
        statusword = int(runtime.slaves[axis_index].txpdo.statusword)
        if (statusword & OPERATION_ENABLED_MASK) != OPERATION_ENABLED_STATUS:
            return True
    return False


def keep_pdo_alive_for_seconds(runtime, seconds):
    deadline = time.monotonic() + max(0.0, float(seconds))
    while time.monotonic() < deadline:
        exchange(runtime, cycles=1)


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
    try:
        homing = state.get("homing", {})
        if homing.get("active"):
            finish_homing(
                runtime,
                state,
                "stopped",
                "All homing stopped by axis/restart recovery.",
            )

        trajectory = state.get("trajectory", {})
        if trajectory.get("active"):
            state["trajectory"] = inactive_trajectory_state("axis_restart")

        for held_axis_index in range(axis_count(runtime)):
            hold_axis_at_actual_position(runtime, state, held_axis_index)
        runtime.set_target_positions(state["target_positions"])
        runtime.sync_trajectory_to_actual_positions()
        runtime.set_controlword_all(0x0007)
        axes_not_disabled = [
            disabled_axis_index
            for disabled_axis_index in range(axis_count(runtime))
            if not wait_axis_not_operation_enabled(
                runtime,
                disabled_axis_index,
            )
        ]
        if axes_not_disabled:
            raise RuntimeError(
                "All Axes must leave Operation Enabled before restart. "
                f"axes={axes_not_disabled}"
            )
        disable_settle_time = max(
            0.0,
            float(state.get("axis_restart_disable_settle_time", 1.0)),
        )
        keep_pdo_alive_for_seconds(runtime, disable_settle_time)
        disabled_controlwords = [
            int(slave.rxpdo.controlword) for slave in runtime.slaves
        ]
        disabled_statuswords = [
            int(slave.txpdo.statusword) for slave in runtime.slaves
        ]
        result = profile.request_axis_restart(runtime, axis_index)
        recovery_result = restart_axis_runtime(runtime, state, axis_index)
        result["disabled_controlwords"] = [
            f"0x{value:04X}" for value in disabled_controlwords
        ]
        result["disabled_statuswords"] = [
            f"0x{value:04X}" for value in disabled_statuswords
        ]
        result["disable_settle_time"] = disable_settle_time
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
    try:
        result = set_axes_controlword(runtime, axes, 0x000F)
    except MotionServerException as exc:
        raise_operation_rejected(client, command, str(exc))
        return
    if isinstance(result, PartialFailure):
        raise_operation_rejected(client, command, "Axis command partially failed.")
        return result
    exchange(runtime, cycles=3)
    runtime.logger.status(
        "Received axis/enable: "
        f"axes={axes} "
        f"statuswords={[f'0x{runtime.slaves[index].txpdo.statusword:04X}' for index in axes]}",
    )
    return status_data(axes_status_message(runtime, state, client["id"]))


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
    exchange(runtime, cycles=3)
    runtime.logger.status(
        "Received axis/disable: "
        f"axes={axes} "
        f"statuswords={[f'0x{runtime.slaves[index].txpdo.statusword:04X}' for index in axes]}",
    )
    if isinstance(result, PartialFailure):
        return result
    return status_data(axes_status_message(runtime, state, client["id"]))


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
