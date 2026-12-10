from dataclasses import dataclass

from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import InvalidStateException, OperationConflictException


# Endpoint tolerance in the axis API position unit (mm or degree).
PP_ENDPOINT_TOLERANCE = 0.020
PP_TARGET_REACHED_BIT = 1 << 10


@dataclass(frozen=True)
class MotionReservation:
    after_cycle: int
    target_position: int | None = None
    continuous: bool = False
    pp_acknowledged: bool = False


def require_motion_idle(runtime, state, axes, command):
    if any(_motion_active(runtime, state, axis) for axis in axes):
        raise OperationConflictException(command, "axis_motion_active")
    if not runtime.pdo_feedback_valid or any(not runtime.standstill.confirmed(axis) for axis in axes):
        raise InvalidStateException(command, "axis_standstill_unconfirmed")


def _motion_active(runtime, state, axis):
    if (axis in state.get("_pending_motion", {})
            or axis in state.get("_motion_reservations", {})
            or axis in state.get("_jog_transitions", {})):
        return True
    for operation in ("homing", "trajectory"):
        current = state.get(operation, {})
        if (current.get("active") and axis in current["axes"]
                and axis not in current.get("fault_cancelled_axes", ())):
            return True
    pdo = runtime.slaves[axis].rxpdo
    mode = state["motion_modes"][axis]
    if mode == "pv":
        return getattr(pdo, "target_velocity", 0) != 0
    if mode == "jog":
        return bool(int(pdo.controlword) & 0x0030)
    if mode == "csp":
        generator = runtime.trajectory_generators[axis]
        return (generator.timed_active
                or abs(generator.command_position - generator.target_position) > 1e-9
                or abs(generator.command_velocity) > 1e-9)
    return False


def reserve_motion(runtime, state, axis, *, position=None, continuous=False, pp_acknowledged=False):
    state.setdefault("_motion_reservations", {})[axis] = MotionReservation(
        runtime.pdo_command_boundary, position, continuous, pp_acknowledged,
    )


def update_motion_reservations(runtime, state):
    reservations = state.get("_motion_reservations")
    if not reservations or not runtime.pdo_feedback_valid:
        return
    for axis, reservation in list(reservations.items()):
        if reservation.continuous or not runtime.standstill.confirmed(
            axis, after_cycle=reservation.after_cycle,
        ):
            continue
        if reservation.target_position is not None and not _pp_target_reached(runtime, axis, reservation):
            continue
        del reservations[axis]


def _pp_target_reached(runtime, axis, reservation):
    if not reservation.pp_acknowledged:
        return False
    feedback = runtime.slaves[axis].txpdo
    mode, controlword = runtime.pdo_feedback_commands[axis]
    profile = axis_device_profile(runtime, axis)
    if (mode != profile.PROFILE_POSITION_MODE or controlword != profile.PP_BASE_CONTROLWORD
            or not int(feedback.statusword) & PP_TARGET_REACHED_BIT):
        return False
    tolerance = max(1, PP_ENDPOINT_TOLERANCE * runtime.axis_position_counts_per_api_unit(axis))
    return abs(feedback.actual_position - reservation.target_position) <= tolerance


def register_motion_operation(state, operation):
    state.setdefault("_pending_motion", {}).update(
        (axis, operation) for axis in operation.axes
    )


def release_motion_operation(state, operation):
    pending = state["_pending_motion"]
    for axis in operation.axes:
        if pending.get(axis) is operation:
            del pending[axis]


def cancel_motion_operations(runtime, state, axes, reason, *, reserve_stop=False):
    pending = state.get("_pending_motion", {})
    reservations = state.get("_motion_reservations", {})
    axes = tuple(axes)
    operations = {pending[axis] for axis in axes if axis in pending}
    for operation in operations:
        operation.cancel(reason)
    for axis in axes:
        reservations.pop(axis, None)
        if reserve_stop and (operations or getattr(runtime, "pdo_feedback_valid", False)):
            reserve_motion(runtime, state, axis)
