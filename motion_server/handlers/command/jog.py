"""Jog transitions advance on normal cyclic feedback; never exchange PDO here."""
import math
import time
from dataclasses import dataclass

from motion_server.api import public_command_name, selected_single_axis
from motion_server.api.deferred import DeferredResponse
from motion_server.app.standstill import MOVING_STATUSWORD_BIT
from motion_server.control.axis_operations import (
    disabled_operation_axes, hold_axis_at_actual_position, update_motion_mode_summary,
)
from motion_server.control.pdo_contract import require_pdo_fields_for_mode
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    AuthorityRequiredException, InvalidStateException, OperationConflictException,
    OperationTimeoutException, OperationException,
)

MODE_TIMEOUT = 0.100
RESTORE_MODE_TIMEOUT = 0.250
STOP_PROGRESS_TIMEOUT = 0.100
JOG_BITS = (1 << 4) | (1 << 5) | (1 << 11) | (1 << 12)


def _require_mapping(runtime, mode, axis):
    try:
        require_pdo_fields_for_mode(runtime, mode, axis)
    except RuntimeError as error:
        raise OperationException("jog_pdo_mapping") from error


def _operations(state):
    return state.setdefault("_jog_transitions", {})


def cancel_jog_transition(runtime, state, axis, reason="jog_cancelled"):
    operation = _operations(state).pop(axis, None)
    if operation is not None:
        operation.error = InvalidStateException(operation.command, reason)
        # Only remove our own Jog bits. The caller owns mode restoration and
        # stronger Stop/Disable/Fault handling; old cleanup cannot re-enable.
        if int(runtime.slaves[axis].rxpdo.mode_of_operation) == axis_device_profile(runtime, axis).JOG_MODE:
            runtime.slaves[axis].rxpdo.controlword &= ~JOG_BITS


def cancel_all_jog_transitions(runtime, state, reason="session_changed"):
    for axis in tuple(_operations(state)):
        cancel_jog_transition(runtime, state, axis, reason)


def _valid_feedback(runtime):
    return runtime.pdo_feedback_valid


def _clear_motion(runtime, state, axis):
    slave = runtime.slaves[axis]
    slave.rxpdo.controlword &= ~JOG_BITS
    hold_axis_at_actual_position(runtime, state, axis)
    runtime.sync_velocity_command(axis, 0.0)
    for name in ("target_velocity", "velocity_offset"):
        if slave.rxpdo.has_field(name):
            setattr(slave.rxpdo, name, 0)


@dataclass
class JogTransition:
    runtime: object
    state: dict
    axis: int
    owner: object
    command: str
    previous_mode: str
    phase: str
    run_controlword: int = 0
    request_id: object = None
    error: object = None
    complete: bool = False

    def _log_phase(self, next_phase, now):
        message = (
            f"Jog phase timing: axis={self.axis} request_id={self.request_id!r} "
            f"from={self.phase} to={next_phase}"
        )
        issued_at = getattr(self, "issued_at", None)
        if issued_at is not None:
            message += f" phase_elapsed_ms={(now - issued_at) * 1000:.1f}"
            if self.first_tx_at is not None:
                message += (
                    f" first_tx_ms={(self.first_tx_at - issued_at) * 1000:.1f}"
                    f" observed_after_tx_ms={(self.runtime.pdo_feedback_time - self.first_tx_at) * 1000:.1f}"
                )
        self.runtime.logger.status(message)

    def arm(self, phase):
        now = time.monotonic()
        self._log_phase(phase, now)
        self.phase = phase
        self.issued_at = now
        self.after_cycle = self.runtime.pdo_command_boundary
        self.last_cycle = self.after_cycle
        slave = self.runtime.slaves[self.axis]
        self.expected = (int(slave.rxpdo.mode_of_operation), int(slave.rxpdo.controlword))
        self.first_tx_at = None
        self.last_matching_feedback_at = now
        self.deadline = None
        self.mode_confirmed = False
        self.restore_moving = bool(int(slave.txpdo.statusword) & MOVING_STATUSWORD_BIT)
        self.progress_speed = (
            abs(float(slave.txpdo.actual_velocity))
            if int(slave.txpdo.statusword) & MOVING_STATUSWORD_BIT else None
        )
        self.progress_at = self.issued_at
        self.stationary_sample_seen = False

    def cancel(self):
        if _operations(self.state).get(self.axis) is self:
            cancel_jog_transition(self.runtime, self.state, self.axis)

    def deferred(self):
        return DeferredResponse(self.poll, self.cancel)

    def _check_owner(self):
        if self.error is not None:
            raise self.error
        if _operations(self.state).get(self.axis) is not self:
            raise InvalidStateException(self.command, "jog_cancelled")
        if (self.state.get("command_authority_owner") != self.owner
                or self.state.get("authority_release")
                or self.state.get("recovery_in_progress")):
            raise AuthorityRequiredException()
        slave = self.runtime.slaves[self.axis]
        if int(slave.txpdo.statusword) & 8:
            raise InvalidStateException(self.command, "axis_fault")
        if self.phase in ("entering", "starting") and (
            self.axis in disabled_operation_axes(self.runtime, [self.axis])
            or not int(slave.rxpdo.controlword) & 8
        ):
            raise InvalidStateException(self.command, "axis_disabled")
        current = (int(slave.rxpdo.mode_of_operation), int(slave.rxpdo.controlword))
        if current != self.expected:
            raise InvalidStateException(self.command, "jog_command_changed")
        return slave

    def _check_stop_deadline(self, now, operation):
        if now >= self.progress_at + STOP_PROGRESS_TIMEOUT:
            raise OperationTimeoutException(operation, STOP_PROGRESS_TIMEOUT)

    def _wait_for_standstill(self, slave, now, operation):
        self._check_stop_deadline(now, operation)
        if int(slave.txpdo.statusword) & MOVING_STATUSWORD_BIT:
            speed = abs(float(slave.txpdo.actual_velocity))
            if not math.isfinite(speed):
                raise InvalidStateException(self.command, "invalid_velocity_feedback")
            if self.progress_speed is None or speed < self.progress_speed:
                self.progress_speed = speed
                self.progress_at = now
        elif not self.stationary_sample_seen:
            # Reaching the first stationary sample is progress. Allow time
            # for its confirmation without repeatedly extending on flicker.
            self.stationary_sample_seen = True
            self.progress_at = now

    def _standstill_confirmed(self):
        return self.runtime.standstill.confirmed(
            self.axis, after_cycle=self.after_cycle, mode=self.expected[0],
        )

    def _fresh_frame(self, now):
        runtime = self.runtime
        mode_timeout = RESTORE_MODE_TIMEOUT if self.phase == "restoring" else MODE_TIMEOUT
        if (self.first_tx_at is None
                and runtime.pdo_tx_cycle > self.after_cycle
                and runtime.pdo_sent_commands[self.axis] == self.expected):
            self.first_tx_at = runtime.pdo_transmit_time
            self.deadline = self.first_tx_at + mode_timeout
            self.progress_at = self.first_tx_at
        stop_wait = None
        if self.phase == "stopping" and self.deadline is not None:
            stop_wait = "jog_stop_progress"
        elif self.phase == "restoring" and self.mode_confirmed:
            stop_wait = "jog_restore_standstill"
        if (not _valid_feedback(runtime)
                or runtime.pdo_feedback_cycle <= self.after_cycle
                or runtime.pdo_feedback_commands[self.axis] != self.expected):
            if stop_wait is not None:
                self._check_stop_deadline(now, stop_wait)
            elif now >= self.last_matching_feedback_at + MODE_TIMEOUT:
                raise OperationTimeoutException("jog_pdo_feedback", MODE_TIMEOUT)
            elif self.deadline is not None and now > self.deadline:
                raise OperationTimeoutException("jog_" + self.phase, mode_timeout)
            return False
        if self.phase != "stopping" and not self.mode_confirmed and now > self.deadline:
            raise OperationTimeoutException("jog_" + self.phase, mode_timeout)
        if runtime.pdo_feedback_cycle == self.last_cycle:
            if stop_wait is not None:
                self._check_stop_deadline(now, stop_wait)
            return False
        self.last_cycle = runtime.pdo_feedback_cycle
        self.last_matching_feedback_at = runtime.pdo_feedback_time
        return True

    def poll(self):
        if self.complete:
            return {}
        try:
            slave = self._check_owner()
            now = time.monotonic()
            if not self._fresh_frame(now):
                return None
            mode = int(slave.txpdo.mode_of_operation_display)
            if self.phase == "entering":
                if mode != self.expected[0]:
                    return None
                slave.rxpdo.controlword = self.run_controlword
                self.state["motion_modes"][self.axis] = "jog"
                update_motion_mode_summary(self.state)
                self.arm("starting")
                return None
            if self.phase == "starting":
                if mode != self.expected[0]:
                    return None
                return self.finish()
            if self.phase == "stopping":
                if mode != self.expected[0]:
                    self._check_stop_deadline(now, "jog_stop_progress")
                    return None
                if not self._standstill_confirmed():
                    self._wait_for_standstill(slave, now, "jog_stop_progress")
                    return None
                _require_mapping(self.runtime, self.previous_mode, self.axis)
                _clear_motion(self.runtime, self.state, self.axis)
                slave.rxpdo.mode_of_operation = axis_device_profile(
                    self.runtime, self.axis).mode_code(self.previous_mode)
                self.arm("restoring")
                return None
            if self.phase == "restoring":
                moving = bool(int(slave.txpdo.statusword) & MOVING_STATUSWORD_BIT)
                if moving != self.restore_moving:
                    self.restore_moving = moving
                    self.runtime.logger.status(
                        f"Jog restore moving changed: axis={self.axis} request_id={self.request_id!r} "
                        f"moving={moving} mode_display={mode} "
                        f"observed_after_tx_ms={(self.runtime.pdo_feedback_time - self.first_tx_at) * 1000:.1f}"
                    )
                if mode != self.expected[0]:
                    if self.mode_confirmed:
                        self._check_stop_deadline(now, "jog_restore_standstill")
                    return None
                if not self.mode_confirmed:
                    self.mode_confirmed = True
                    self.progress_at = now
                    self.runtime.logger.status(
                        f"Jog restore mode confirmed: axis={self.axis} request_id={self.request_id!r} "
                        f"mode_display={mode} moving={moving} "
                        f"observed_after_tx_ms={(self.runtime.pdo_feedback_time - self.first_tx_at) * 1000:.1f}"
                    )
                if not self._standstill_confirmed():
                    self._wait_for_standstill(slave, now, "jog_restore_standstill")
                    return None
                self.state["motion_modes"][self.axis] = self.previous_mode
                self.state["jog_previous_modes"][self.axis] = None
                update_motion_mode_summary(self.state)
                return self.finish()
            raise InvalidStateException(self.command, "invalid_jog_phase")
        except Exception as error:
            if self.error is None:
                self.error = error
                if isinstance(error, OperationTimeoutException):
                    slave = self.runtime.slaves[self.axis]
                    self.runtime.logger.event(
                        f"Jog transition timeout: axis={self.axis} phase={self.phase} "
                        f"request_id={self.request_id!r} "
                        f"operation={error.operation} "
                        f"phase_elapsed_ms={(time.monotonic() - self.issued_at) * 1000:.1f} "
                        f"mode_command={self.expected[0]} "
                        f"mode_display={int(slave.txpdo.mode_of_operation_display)} "
                        f"controlword=0x{int(slave.rxpdo.controlword):04X} "
                        f"statusword=0x{int(slave.txpdo.statusword):04X} "
                        f"actual_velocity_raw={slave.txpdo.actual_velocity} "
                        f"feedback_valid={self.runtime.pdo_feedback_valid} "
                        f"feedback_cycle={self.runtime.pdo_feedback_cycle} "
                        f"after_cycle={self.after_cycle}",
                        include_history=False,
                    )
            if _operations(self.state).get(self.axis) is self:
                # Hold Stop on failure. No automatic Disable, Enable, Reset,
                # mode rollback or future start after a TIMEOUT response.
                slave = self.runtime.slaves[self.axis]
                if int(slave.rxpdo.mode_of_operation) == axis_device_profile(self.runtime, self.axis).JOG_MODE:
                    slave.rxpdo.controlword &= ~JOG_BITS
                self.phase = "failed"
            raise

    def finish(self):
        self._log_phase("jogging" if self.phase == "starting" else "ready", time.monotonic())
        self.complete = True
        if _operations(self.state).get(self.axis) is self:
            del _operations(self.state)[self.axis]
        self.runtime.logger.status(
            f"Jog transition completed: axis={self.axis} command={self.command} "
            f"mode={self.state['motion_modes'][self.axis]}")
        return {}


def start_jog(message, runtime, state, client):
    command = public_command_name(message)
    axis = selected_single_axis(message, runtime, command)
    if axis in _operations(state):
        raise OperationConflictException(command, "jog_transition")
    if not _valid_feedback(runtime):
        raise InvalidStateException(command, "process_data_invalid")
    slave = runtime.slaves[axis]
    if disabled_operation_axes(runtime, [axis]) or int(slave.txpdo.statusword) & 8:
        raise InvalidStateException(command, "axis_disabled_or_fault")
    current = state["motion_modes"][axis]
    jog_mode = axis_device_profile(runtime, axis).JOG_MODE
    # A fallback Stop can clear the transition while a timed-out restoration
    # still takes effect on the drive. Re-enter Jog if either PDO mode differs.
    already_in_jog = (
        current == "jog"
        and int(slave.rxpdo.mode_of_operation) == jog_mode
        and int(slave.txpdo.mode_of_operation_display) == jog_mode
    )
    if not already_in_jog:
        if not runtime.standstill.confirmed(axis):
            raise InvalidStateException(command, "axis_standstill_unconfirmed")
        if int(slave.txpdo.mode_of_operation_display) != int(slave.rxpdo.mode_of_operation):
            raise InvalidStateException(command, "axis_mode_unconfirmed")
    _require_mapping(runtime, "jog", axis)
    direction = message["direction"]
    speed = message.get("speed", "slow")
    cw = 0x000F | (1 << (4 if direction in ("positive", "+") else 5))
    if speed == "slow":
        cw |= 1 << 11
    elif speed == "fast":
        cw |= 1 << 12
    previous = state["jog_previous_modes"][axis] or (current if current != "jog" else "pp")
    operation = JogTransition(
        runtime, state, axis, client["id"], command, previous,
        "jogging" if already_in_jog else "ready", cw, request_id=message.get("request_id"),
    )
    if not already_in_jog:
        state["jog_previous_modes"][axis] = previous
        _clear_motion(runtime, state, axis)
        slave.rxpdo.mode_of_operation = jog_mode
        state["motion_modes"][axis] = "jog"
        update_motion_mode_summary(state)
        operation.arm("entering")
    else:
        slave.rxpdo.controlword = cw
        operation.arm("starting")
    _operations(state)[axis] = operation
    return operation.deferred()


def stop_jog(message, runtime, state, client):
    command = public_command_name(message)
    axis = selected_single_axis(message, runtime, command)
    active = _operations(state).get(axis)
    if active is not None and active.phase in ("stopping", "restoring"):
        return active.deferred()
    slave = runtime.slaves[axis]
    current = state["motion_modes"][axis]
    previous = state["jog_previous_modes"][axis]
    # A late button release must not modify a subsequent PP/PV operation or
    # overwrite the mode already restored by the per-axis Fault response.
    if active is None and current != "jog" and previous is None:
        if not runtime.standstill.confirmed(axis):
            raise InvalidStateException(command, "jog_not_active")
        return {}
    previous = previous or (current if current != "jog" else "pp")
    cancel_jog_transition(runtime, state, axis, "jog_start_cancelled_by_stop")
    slave.rxpdo.controlword &= ~JOG_BITS
    operation = JogTransition(
        runtime, state, axis, client["id"], command, previous,
        active.phase if active is not None else "jogging", request_id=message.get("request_id"),
    )
    operation.arm("stopping")
    _operations(state)[axis] = operation
    return operation.deferred()
