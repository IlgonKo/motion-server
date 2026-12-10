import time

from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.app.cycle import exchange
from motion_server.control.motion_admission import require_motion_idle
from motion_server.api.encoder import public_homing_state
from motion_server.control.axis_operations import (
    axis_count,
    clear_axis_velocity_command,
    configure_mode_code,
    configure_motion_mode,
    disabled_operation_axes,
    hold_axis_at_actual_position,
    update_motion_mode_summary,
)
from motion_server.api import parse_axis_indices
from motion_server.api.encoder import status_data
from motion_server.api.deferred import DeferredResponse
from motion_server.failure import (
    AuthorityRequiredException, DeviceAccessException, InvalidArgumentException,
    InvalidStateException, MotionServerException, OperationConflictException,
    OperationTimeoutException,
)
from motion_server.app.state import inactive_homing_state

HOMING_MODE_TIMEOUT_SECONDS = 2.0


def homing_axis_status(runtime, axis_index):
    profile = axis_device_profile(runtime, axis_index)
    statusword = int(runtime.slaves[axis_index].txpdo.statusword)
    return {
        "axis": axis_index,
        "statusword": statusword,
        "statusword_hex": f"0x{statusword:04X}",
        "operation_enabled": (statusword & 0x006F) == 0x0027,
        "target_reached": bool(statusword & (1 << 10)),
        "referenced": bool(statusword & profile.HOMING_REFERENCED_MASK),
        "homing_error": bool(statusword & profile.HOMING_ERROR_MASK),
        "fault": bool(statusword & 0x0008),
        "error": bool(statusword & profile.HOMING_ERROR_MASK),
        "warning": bool(statusword & (1 << 7)),
        "actual_position": float(runtime.slaves[axis_index].txpdo.actual_position),
        "mode_display": int(runtime.slaves[axis_index].txpdo.mode_of_operation_display),
    }


def homing_status_message(runtime, state):
    homing = public_homing_state(state)
    axes = homing["axes"] or list(range(axis_count(runtime)))
    homing["per_axis"] = [
        homing_axis_status(runtime, axis_index)
        for axis_index in axes
    ]
    return {
        "type": "homing_status",
        "homing": homing,
    }


def set_homing_start_bit(runtime, axis_indices, enabled):
    for axis_index in axis_indices:
        slave = runtime.slaves[axis_index]
        controlword = int(slave.rxpdo.controlword)
        if enabled:
            controlword |= axis_device_profile(runtime, axis_index).HOMING_START_BIT
        else:
            controlword &= ~axis_device_profile(runtime, axis_index).HOMING_START_BIT
        slave.rxpdo.controlword = controlword


def finish_homing(runtime, state, result, message):
    homing = state.get("homing", {})
    axes = [
        axis for axis in homing.get("axes", [])
        if axis not in homing.get("fault_cancelled_axes", [])
    ]
    if not axes:
        return

    if result == "stopped":
        # Invalidate any pending start before sending the cancellation. A
        # restored PV/PP/CSP mode must receive neutral outputs on its first PDO.
        homing.pop("_start_pending", None)
        homing.update(active=False, state=result, message=message)
    set_homing_start_bit(runtime, axes, False)
    if result == "stopped":
        try:
            for axis in axes:
                clear_axis_velocity_command(runtime, axis)
                hold_axis_at_actual_position(runtime, state, axis)
        except (AttributeError, IndexError, OSError, TypeError, ValueError) as exc:
            raise DeviceAccessException("homing_stop") from exc
    exchange(runtime, cycles=2)

    original_modes = homing.get("original_motion_modes", {})
    for axis_index in axes:
        original_mode = original_modes.get(axis_index)
        if original_mode in axis_device_profile(runtime, axis_index).MOTION_MODES:
            configure_motion_mode(runtime, original_mode, axis_index)
            state["motion_modes"][axis_index] = original_mode

    update_motion_mode_summary(state)
    if homing.get("fault_cancelled_axes") and result == "complete":
        result = "fault"
        message = "Drive Fault cancelled axis motion."
    homing.pop("_start_pending", None)
    homing["active"] = False
    homing["state"] = result
    homing["message"] = message
    runtime.logger.status(
        "Homing finished: "
        f"state={result} axes={axes} message={message} "
        f"modes={state['motion_modes']} "
        f"controlwords={[f'0x{runtime.slaves[index].rxpdo.controlword:04X}' for index in axes]}",
    )


def start_homing(message, runtime, state, client):
    command = str(message.get("cmd", "system/axis/home")).strip()
    # One Homing session is tracked by the server. Reject before parsing or
    # changing state so even a malformed repeat cannot erase the active session.
    if state.get("homing", {}).get("active"):
        raise OperationConflictException(command, "homing")
    try:
        axis_indices = parse_axis_indices(message, runtime, command)
    except (TypeError, ValueError) as exc:
        state["homing"] = inactive_homing_state("rejected")
        state["homing"]["message"] = str(exc)
        raise InvalidArgumentException("axis", "is invalid") from exc
    disabled_axes = disabled_operation_axes(runtime, axis_indices)
    if disabled_axes:
        state["homing"] = inactive_homing_state("rejected")
        state["homing"]["message"] = f"Axis operation is disabled: {disabled_axes}"
        raise InvalidStateException(command, "axis_disabled")

    require_motion_idle(runtime, state, axis_indices, command)
    original_modes = {
        axis_index: state["motion_modes"][axis_index]
        for axis_index in axis_indices
    }
    homing = {
        "active": True,
        "state": "starting",
        "axes": axis_indices,
        "start_time": time.monotonic(),
        "message": "",
        "per_axis": [],
        "original_motion_modes": original_modes,
        "_start_pending": True,
    }
    state["homing"] = homing

    def abort_start(result="cancelled", message_text="Homing start cancelled."):
        if (state.get("homing") is not homing or not homing.get("active")
                or not homing.get("_start_pending")):
            return
        # No SDO or blocking exchange during teardown. Keep Enable/Reset bits
        # unchanged and do not overwrite the per-axis Drive Fault response.
        for axis_index in axis_indices:
            if axis_index in homing.get("fault_cancelled_axes", []):
                continue
            slave = runtime.slaves[axis_index]
            slave.rxpdo.controlword = (
                int(slave.rxpdo.controlword)
                & ~axis_device_profile(runtime, axis_index).HOMING_START_BIT
            ) | (1 << 8)
            profile = axis_device_profile(runtime, axis_index)
            if int(slave.rxpdo.mode_of_operation) == profile.HOMING_MODE:
                # Restore the requested mode with Halt retained; never resume
                # a previous velocity command when preparation fails.
                slave.rxpdo.mode_of_operation = profile.mode_code(original_modes[axis_index])
                state["motion_modes"][axis_index] = original_modes[axis_index]
        update_motion_mode_summary(state)
        homing.update(active=False, state=result, message=message_text)
        homing.pop("_start_pending", None)

    try:
        # Deliver Start=0 before the SDO mode request can change device mode.
        set_homing_start_bit(runtime, axis_indices, False)
        exchange(runtime, cycles=2)
        for axis_index in axis_indices:
            configure_mode_code(runtime, "homing", axis_index)
            state["motion_modes"][axis_index] = "homing"
        update_motion_mode_summary(state)
    except Exception:
        # Cleanup of a partially issued start preparation, then preserve cause.
        abort_start("error", "Homing mode request failed.")
        raise

    deadline = time.monotonic() + HOMING_MODE_TIMEOUT_SECONDS

    def checked_statuses():
        if state.get("homing") is not homing or not homing.get("active"):
            raise InvalidStateException(command, "homing_start_cancelled")
        if (state.get("command_authority_owner") != client["id"]
                or state.get("authority_release")):
            raise AuthorityRequiredException()
        if homing.get("fault_cancelled_axes"):
            raise InvalidStateException(command, "axis_fault")
        statuses = [homing_axis_status(runtime, axis) for axis in axis_indices]
        homing["per_axis"] = statuses
        if any(status["fault"] or not status["operation_enabled"] for status in statuses):
            raise InvalidStateException(command, "axis_disabled_or_fault")
        if any(
            int(runtime.slaves[axis].rxpdo.mode_of_operation)
            != axis_device_profile(runtime, axis).HOMING_MODE
            for axis in axis_indices
        ):
            raise InvalidStateException(command, "homing_mode_request_changed")
        return statuses

    def modes_ready(statuses):
        return all(
            status["mode_display"] == axis_device_profile(runtime, status["axis"]).HOMING_MODE
            for status in statuses
        )

    def poll_start():
        try:
            statuses = checked_statuses()
            if time.monotonic() >= deadline:
                raise OperationTimeoutException(
                    "homing_mode_transition", HOMING_MODE_TIMEOUT_SECONDS,
                )
            if not modes_ready(statuses):
                return None
            # Only release Halt once every selected device confirms Homing mode.
            for axis_index in axis_indices:
                slave = runtime.slaves[axis_index]
                slave.rxpdo.controlword = int(slave.rxpdo.controlword) & ~(1 << 8)
            exchange(runtime, cycles=2)
            statuses = checked_statuses()
            if not modes_ready(statuses):
                raise InvalidStateException(command, "homing_mode_lost_before_start")
            initial_referenced = {status["axis"]: status["referenced"] for status in statuses}
            homing["initial_referenced"] = initial_referenced
            homing["referenced_seen_low"] = {
                axis: not referenced for axis, referenced in initial_referenced.items()
            }
            set_homing_start_bit(runtime, axis_indices, True)
            exchange(runtime, cycles=2)
            homing.pop("_start_pending", None)
            homing.update(state="running", start_time=time.monotonic())
            runtime.logger.status(
                f"Received {command}: axes={axis_indices} "
                f"original_modes={original_modes} initial_referenced={initial_referenced} "
                f"mode_displays={[status['mode_display'] for status in statuses]} "
                f"controlwords={[f'0x{runtime.slaves[index].rxpdo.controlword:04X}' for index in axis_indices]}",
            )
            return status_data(homing_status_message(runtime, state))
        except Exception as exception:
            if isinstance(exception, MotionServerException):
                exception.operation_context = {
                    "stage": "homing_start",
                    "axes": axis_indices,
                    "mode_displays": [
                        int(runtime.slaves[axis].txpdo.mode_of_operation_display)
                        for axis in axis_indices
                    ],
                }
            abort_start(
                "timeout" if isinstance(exception, OperationTimeoutException) else "error",
                str(exception),
            )
            raise

    result = poll_start()
    return DeferredResponse(poll_start, abort_start) if result is None else result


def update_homing_state(runtime, state):
    homing = state.get("homing", {})
    if not homing.get("active") or homing.get("_start_pending"):
        return

    axes = [
        axis for axis in homing.get("axes", [])
        if axis not in homing.get("fault_cancelled_axes", [])
    ]
    statuses = [
        homing_axis_status(runtime, axis_index)
        for axis_index in axes
    ]
    homing["per_axis"] = statuses

    status_by_axis = {
        status["axis"]: status
        for status in statuses
    }
    referenced_seen_low = homing.setdefault("referenced_seen_low", {})
    for axis_index, status in status_by_axis.items():
        if not status["referenced"]:
            referenced_seen_low[axis_index] = True

    if any(status["homing_error"] for status in statuses):
        finish_homing(runtime, state, "error", "Homing error bit is set.")
        return

    elapsed = time.monotonic() - float(homing.get("start_time") or time.monotonic())
    monitor_ready = elapsed >= 0.05
    completion_ready = (
        bool(statuses)
        and monitor_ready
        and all(
            status_by_axis[axis_index]["referenced"]
            and bool(referenced_seen_low.get(axis_index, False))
            for axis_index in axes
        )
    )
    if completion_ready:
        finish_homing(runtime, state, "complete", "Axis referenced.")
