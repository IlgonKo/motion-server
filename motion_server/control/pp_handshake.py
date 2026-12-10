import json
import time

from motion_server.api.deferred import DeferredResponse
from motion_server.control.axis_operations import hold_axis_at_actual_position
from motion_server.control.motion_admission import (
    register_motion_operation,
    release_motion_operation,
    reserve_motion,
)
from motion_server.device_manager.profile_access import axis_device_profile
from motion_server.failure import (
    AuthorityRequiredException,
    InvalidStateException,
    OperationTimeoutException,
)


class PpHandshake:
    def __init__(self, runtime, state, axes, pp_axes, positions, apply_targets, finish, message, client):
        self.runtime = runtime
        self.state = state
        self.axes = tuple(axes)
        self.pp_axes = tuple(pp_axes)
        self.positions = positions
        self.apply_targets = apply_targets
        self.finish = finish
        self.command = message["cmd"]
        self.request_id = message.get("request_id")
        self.owner = client["id"]
        self.profiles = {axis: axis_device_profile(runtime, axis) for axis in self.pp_axes}
        self.limit = runtime.cycle_time * max(p.PP_HANDSHAKE_MAX_CYCLES for p in self.profiles.values())
        self.started_at = time.monotonic()
        self.start_cycle = runtime.pdo_tx_cycle
        self.error = None
        self.samples = {}
        self.first_transmits = {}
        for axis in self.pp_axes:
            feedback = runtime.slaves[axis].txpdo
            ack = self.ack(axis)
            self.samples[axis] = {
                "start_position": feedback.actual_position,
                "target_position": positions[axis],
                "initial_b12": ack,
                "last_b12": ack,
                "first_rise": None,
                "first_fall": None,
                "last_statusword_waiting_ack": None,
                "statusword_after_release": None,
            }

    def ack(self, axis):
        return bool(int(self.runtime.slaves[axis].txpdo.statusword)
                    & self.profiles[axis].PP_SETPOINT_ACK_MASK)

    def start(self):
        register_motion_operation(self.state, self)
        self.arm("initial_clear")
        return DeferredResponse(self.poll, self.cancel)

    def arm(self, phase):
        self.phase = phase
        self.armed_at = time.monotonic()
        self.boundary = self.runtime.pdo_command_boundary
        self.last_feedback = self.boundary
        self.first_tx = None
        new_setpoint = phase == "ack_set"
        self.expected = {}
        for axis in self.pp_axes:
            slave = self.runtime.slaves[axis]
            profile = self.profiles[axis]
            word = (profile.PP_NEW_SETPOINT_CONTROLWORD if new_setpoint else profile.PP_BASE_CONTROLWORD)
            if phase == "initial_clear":
                word |= int(slave.rxpdo.controlword) & (1 << 8)
            slave.rxpdo.controlword = word
            self.expected[axis] = (profile.PROFILE_POSITION_MODE, word)

    def matches(self, commands):
        return all(commands[axis] == command for axis, command in self.expected.items())

    def observe(self):
        runtime = self.runtime
        if (self.first_tx is None and runtime.pdo_tx_cycle > self.boundary
                and self.matches(runtime.pdo_sent_commands)):
            self.first_tx = runtime.pdo_transmit_time
            self.first_transmits[self.phase] = round((self.first_tx - self.started_at) * 1000, 3)
        now = time.monotonic()
        if now - self.armed_at >= self.limit * 2 or now - (self.first_tx or self.armed_at) >= self.limit:
            raise OperationTimeoutException("pp_" + self.phase, self.limit)
        if (not runtime.pdo_feedback_valid or runtime.pdo_feedback_cycle <= self.last_feedback
                or not self.matches(runtime.pdo_feedback_commands)):
            return False
        self.last_feedback = runtime.pdo_feedback_cycle
        for axis, sample in self.samples.items():
            feedback = runtime.slaves[axis].txpdo
            ack = self.ack(axis)
            if ack != sample["last_b12"]:
                edge = "first_rise" if ack else "first_fall"
                if sample[edge] is None:
                    sample[edge] = {
                        "phase": self.phase,
                        "cycle": self.last_feedback,
                        "elapsed_ms": round((runtime.pdo_feedback_time - self.started_at) * 1000, 3),
                    }
                sample["last_b12"] = ack
            if self.phase == "ack_set":
                sample["last_statusword_waiting_ack"] = int(feedback.statusword)
            elif self.phase == "final_clear":
                sample["statusword_after_release"] = int(feedback.statusword)
        return True

    def poll(self):
        if self.error is not None:
            raise self.error
        try:
            if (self.state.get("command_authority_owner") != self.owner
                    or self.state.get("authority_release")):
                raise AuthorityRequiredException()
            for axis, (mode, word) in self.expected.items():
                slave = self.runtime.slaves[axis]
                if (int(slave.rxpdo.mode_of_operation), int(slave.rxpdo.controlword)) != (mode, word):
                    raise InvalidStateException(self.command, "pp_axis_output_changed")
            if not self.observe():
                return None
            for axis, (mode, _) in self.expected.items():
                feedback = self.runtime.slaves[axis].txpdo
                if int(feedback.statusword) & 0x000C != 0x0004:
                    raise InvalidStateException(self.command, "pp_axis_disabled_or_fault")
                if int(feedback.mode_of_operation_display) != mode:
                    raise InvalidStateException(self.command, "pp_mode_unconfirmed")
            expected_ack = self.phase == "ack_set"
            if not all(self.ack(axis) == expected_ack for axis in self.pp_axes):
                return None
            if self.phase == "initial_clear":
                self.apply_targets()
                self.arm("ack_set")
                return None
            if self.phase == "ack_set":
                self.arm("final_clear")
                return None
            self.finish()
            for axis in self.pp_axes:
                reserve_motion(self.runtime, self.state, axis, position=self.positions[axis],
                               pp_acknowledged=True)
            release_motion_operation(self.state, self)
            self.log("success")
            return {}
        except Exception as error:
            self.abort(error, "failed")
            raise

    def cancel(self, reason="client_closed"):
        if self.error is None:
            self.abort(InvalidStateException(self.command, "pp_" + reason), reason)

    def abort(self, error, reason):
        self.error = error
        old_phase = self.phase
        release_motion_operation(self.state, self)
        for axis, (mode, previous_cw) in self.expected.items():
            slave = self.runtime.slaves[axis]
            try:
                current = (int(slave.rxpdo.mode_of_operation), int(slave.rxpdo.controlword))
                if current != (mode, previous_cw):
                    continue
                slave.rxpdo.controlword &= ~(1 << 4)
                if old_phase != "initial_clear" and reason == "failed":
                    slave.rxpdo.controlword |= 1 << 8
                    hold_axis_at_actual_position(self.runtime, self.state, axis)
                    reserve_motion(self.runtime, self.state, axis)
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
                self.runtime.logger.event(
                    f"PP cleanup failed: request_id={self.request_id!r} axis={axis} error={exc}",
                    include_history=False,
                )
        self.log(reason)

    def log(self, result):
        for axis, sample in self.samples.items():
            feedback = self.runtime.slaves[axis].txpdo
            sample["mode_display"] = int(feedback.mode_of_operation_display)
            sample["last_statusword"] = int(feedback.statusword)
            sample["end_position"] = feedback.actual_position
            sample["error_code"] = feedback.error_code if feedback.has_field("error_code") else None
            sample["error_code_collected"] = sample["error_code"] is not None
        evidence = {
            "request_id": self.request_id, "axes": self.axes, "phase": self.phase, "result": result,
            "elapsed_ms": round((time.monotonic() - self.started_at) * 1000, 3),
            "pdo_cycles": self.runtime.pdo_tx_cycle - self.start_cycle,
            "first_tx_ms": self.first_transmits, "axis_feedback": self.samples,
        }
        message = "PP set-point handshake: " + json.dumps(evidence)
        if result == "success":
            self.runtime.logger.status(message)
        else:
            self.runtime.logger.event(message, include_history=False)
