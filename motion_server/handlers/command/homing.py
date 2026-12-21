import time

from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.control.motion_admission import require_motion_idle
from motion_server.api.encoder import public_homing_state
from motion_server.control.axis_operations import (
    axis_count,
    clear_axis_velocity_command,
    configure_mode_code,
    disabled_operation_axes,
    hold_axis_at_actual_position,
    update_motion_mode_summary,
)
from motion_server.api import parse_axis_indices
from motion_server.api.encoder import status_data
from motion_server.api.deferred import DeferredResponse
from motion_server.failure import (
    AuthorityRequiredException, InvalidArgumentException,
    InvalidStateException, MotionServerException, OperationConflictException,
    OperationTimeoutException,
)
from motion_server.app.state import inactive_homing_state

HOMING_MODE_TIMEOUT_SECONDS = 2.0
HOMING_MONITOR_DELAY_SECONDS = 0.05


def homing_axis_status(runtime, axis_index):
    profile = axis_device_profile(runtime, axis_index)
    statusword = int(runtime.slaves[axis_index].txpdo.statusword)
    mode_display = int(runtime.slaves[axis_index].txpdo.mode_of_operation_display)
    homing_error = mode_display == profile.HOMING_MODE and bool(statusword & profile.HOMING_ERROR_MASK)
    return {
        "axis": axis_index,
        "statusword": statusword,
        "statusword_hex": f"0x{statusword:04X}",
        "operation_enabled": (statusword & 0x006F) == 0x0027,
        "target_reached": bool(statusword & (1 << 10)),
        "referenced": bool(statusword & profile.HOMING_REFERENCED_MASK),
        "homing_error": homing_error,
        "fault": bool(statusword & 0x0008),
        "error": homing_error,
        "warning": bool(statusword & (1 << 7)),
        "actual_position": float(runtime.slaves[axis_index].txpdo.actual_position),
        "mode_display": mode_display,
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


def _capture_homing_output(runtime, homing, axes):
    homing["_boundary"] = runtime.pdo_command_boundary
    homing["_output"] = {
        axis: (int(runtime.slaves[axis].rxpdo.mode_of_operation),
               int(runtime.slaves[axis].rxpdo.controlword))
        for axis in axes
    }


def _homing_output_confirmed(runtime, homing, axes, *, cycles=1):
    return (
        runtime.pdo_feedback_valid
        and runtime.pdo_feedback_cycle >= homing["_boundary"] + cycles
        and all(runtime.pdo_feedback_commands[axis] == homing["_output"][axis]
                for axis in axes)
    )


def finish_homing(runtime, state, result, message):
    homing = state.get("homing", {})
    if homing.get("_restoring"):
        if result == "stopped":
            homing["_result"] = result
            homing["_result_message"] = message
        return
    axes = [
        axis for axis in homing.get("axes", [])
        if axis not in homing.get("fault_cancelled_axes", [])
    ]
    if not axes:
        return
    homing.pop("_start_pending", None)
    set_homing_start_bit(runtime, axes, False)
    temporary_halt = set()
    if result == "stopped" or (result == "error" and homing["state"] == "running"):
        for axis in axes:
            clear_axis_velocity_command(runtime, axis)
            hold_axis_at_actual_position(runtime, state, axis)
            pdo = runtime.slaves[axis].rxpdo
            profile = axis_device_profile(runtime, axis)
            if pdo.mode_of_operation == profile.HOMING_MODE and pdo.controlword & 8 and not pdo.controlword & 0x100:
                pdo.controlword |= 0x100
                temporary_halt.add(axis)
    homing.update(_restoring=True, _temporary_halt=temporary_halt, _result=result, _result_message=message,
                  _restore_deadline=time.monotonic() + HOMING_MODE_TIMEOUT_SECONDS,
                  _restore_requested=False)
    _capture_homing_output(runtime, homing, axes)


def _continue_homing_restore(runtime, state, homing):
    axes = [axis for axis in homing["axes"] if axis not in homing.get("fault_cancelled_axes", ())]
    timed_out = time.monotonic() >= homing["_restore_deadline"]
    if not timed_out and axes:
        # Stop, Disable or disconnect may replace the controlword while the
        # restore is pending. Wait for that replacement to be sent first.
        if any(int(runtime.slaves[axis].rxpdo.controlword) != homing["_output"][axis][1]
               for axis in axes):
            _capture_homing_output(runtime, homing, axes)
            return
        if not _homing_output_confirmed(runtime, homing, axes, cycles=1 if homing["_restore_requested"] else 2):
            return
        if not homing["_restore_requested"]:
            if homing["_result"] == "error":
                # B13=1 with B10=0 reports an error while still moving.
                for axis in axes:
                    status = homing_axis_status(runtime, axis)
                    if status["homing_error"] and not status["target_reached"]:
                        return
            for axis in axes:
                original = homing["original_motion_modes"][axis]
                configure_mode_code(runtime, original, axis)
                state["motion_modes"][axis] = original
            update_motion_mode_summary(state)
            homing["_restore_requested"] = True
            _capture_homing_output(runtime, homing, axes)
            return
        if any(int(runtime.slaves[axis].txpdo.mode_of_operation_display) != homing["_output"][axis][0]
               for axis in axes):
            return

    if not timed_out:
        # Once neutral PV output and its mode are confirmed, return to the
        # normal zero-velocity Stop behavior. A disabled axis stays disabled.
        for axis in homing["_temporary_halt"].intersection(axes):
            pdo = runtime.slaves[axis].rxpdo
            if state["motion_modes"][axis] == "pv" and pdo.controlword & 8:
                pdo.controlword &= ~0x100
    result = homing["_result"]
    message = homing["_result_message"]
    if timed_out:
        result, message = "error", "Homing mode restore timed out."
    elif homing.get("fault_cancelled_axes") and result == "complete":
        result, message = "fault", "Drive Fault cancelled axis motion."
    homing.pop("_restoring", None)
    homing.update(active=False, state=result, message=message)
    runtime.logger.status(f"Homing finished: state={result} axes={axes} message={message}")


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
        # Keep the stopped output in the old mode until cyclic PDO confirms
        # transmission. A disconnect can still replace it with Servo Off.
        axes = [axis for axis in axis_indices if axis not in homing.get("fault_cancelled_axes", ())]
        if not axes:
            homing.pop("_start_pending", None)
            homing.update(active=False, state=result, message=message_text)
            return
        for axis in axes:
            pdo = runtime.slaves[axis].rxpdo
            pdo.controlword |= 1 << 8
            clear_axis_velocity_command(runtime, axis)
            hold_axis_at_actual_position(runtime, state, axis)
        finish_homing(runtime, state, result, message_text)
        homing.update(state=result, message=message_text)

    set_homing_start_bit(runtime, axis_indices, False)
    _capture_homing_output(runtime, homing, axis_indices)
    phase = "start_low"

    deadline = time.monotonic() + HOMING_MODE_TIMEOUT_SECONDS

    def checked_statuses():
        if state.get("homing") is not homing or not homing.get("_start_pending"):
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
        return statuses

    def modes_ready(statuses):
        return all(
            status["mode_display"] == axis_device_profile(runtime, status["axis"]).HOMING_MODE
            for status in statuses
        )

    def poll_start():
        nonlocal phase
        try:
            if time.monotonic() >= deadline:
                raise OperationTimeoutException("homing_mode_transition", HOMING_MODE_TIMEOUT_SECONDS)
            statuses = checked_statuses()
            if not _homing_output_confirmed(runtime, homing, axis_indices):
                return None
            if phase != "mode" and not _homing_output_confirmed(runtime, homing, axis_indices, cycles=2):
                return None
            if phase == "start_low":
                for axis in axis_indices:
                    configure_mode_code(runtime, "homing", axis)
                    state["motion_modes"][axis] = "homing"
                update_motion_mode_summary(state)
                phase = "mode"
            elif phase == "mode":
                if not modes_ready(statuses):
                    return None
                for axis in axis_indices:
                    runtime.slaves[axis].rxpdo.controlword &= ~(1 << 8)
                phase = "halt_clear"
            elif phase == "halt_clear":
                if not modes_ready(statuses):
                    raise InvalidStateException(command, "homing_mode_lost_before_start")
                set_homing_start_bit(runtime, axis_indices, True)
                phase = "start_high"
            else:
                homing.pop("_start_pending", None)
                # Evaluate completion only on feedback after the confirmed Start.
                homing["_boundary"] = runtime.pdo_feedback_cycle
                homing.update(state="running", start_time=time.monotonic())
                runtime.logger.status(f"Received {command}: axes={axis_indices} original_modes={original_modes}")
                return status_data(homing_status_message(runtime, state))
            _capture_homing_output(runtime, homing, axis_indices)
            return None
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

    return DeferredResponse(poll_start, abort_start)


def update_homing_state(runtime, state):
    homing = state.get("homing", {})
    if not homing.get("active") or homing.get("_start_pending"):
        return
    if homing.get("_restoring"):
        _continue_homing_restore(runtime, state, homing)
        return

    axes = [
        axis for axis in homing.get("axes", [])
        if axis not in homing.get("fault_cancelled_axes", [])
    ]
    if not axes or not _homing_output_confirmed(runtime, homing, axes):
        return
    statuses = [
        homing_axis_status(runtime, axis_index)
        for axis_index in axes
    ]
    homing["per_axis"] = statuses

    if any(status["homing_error"] for status in statuses):
        finish_homing(runtime, state, "error", "Homing error bit is set.")
        return

    if time.monotonic() - homing["start_time"] < HOMING_MONITOR_DELAY_SECONDS:
        return

    # B12 means Homing attained only in mode 6. B15 independently gates position commands.
    for status in statuses:
        profile = axis_device_profile(runtime, status["axis"])
        if not (
            status["mode_display"] == profile.HOMING_MODE
            and status["operation_enabled"]
            and status["statusword"] & profile.HOMING_ATTAINED_MASK
            and status["target_reached"]
        ):
            return
    finish_homing(runtime, state, "complete", "Homing completed.")
