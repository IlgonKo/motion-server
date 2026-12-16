import time

from motion_server.diagnostic import DiagnosticManager
from motion_server.app.axis_parameters import AxisParameterRuntimeCache
from motion_server.app.runtime_parameters import RuntimeParameterCache
from motion_server.app.standstill import StandstillFeedback


class AxisRuntime:
    """Coordinates an EtherCAT master with an independent motion controller."""

    def __init__(
        self,
        device_manager,
        motion_controller,
        diagnostic_manager=None,
        runtime_logger=None,
        expert_mode=False,
        standstill_config=None,
    ):
        self.parameter_store = None
        self.cyclic_sdo = None
        self.pdo_session_active = False
        self.pdo_session_generation = 0
        self.sdo_pause_through_cycle = -1
        # Internal evidence for non-blocking command transitions: prepared bytes
        # may predate a request when absolute-shift scheduling is enabled.
        self.pdo_tx_cycle = 0
        self.pdo_feedback_cycle = 0
        self.pdo_feedback_valid = False
        self.pdo_feedback_time = 0.0
        self.pdo_transmit_time = 0.0
        self.pdo_feedback_commands = ()
        self._prepared_axis_commands = ()
        self._prepared_target_velocities = ()
        self._sent_target_velocities = ()
        self._prepared_velocity_active = ()
        self._sent_velocity_active = ()
        self.pdo_feedback_target_velocities = ()
        self.pdo_sent_commands = ()
        self._pdo_prepared = False
        self.standstill = StandstillFeedback(motion_controller.axis_count, config=standstill_config)
        self.device_manager = device_manager
        self.motion_controller = motion_controller
        self.diagnostic_manager = diagnostic_manager or DiagnosticManager()
        self.logger = runtime_logger
        self.expert_mode = bool(expert_mode)
        self.parameter_cache = RuntimeParameterCache()
        self.axis_parameters = AxisParameterRuntimeCache(
            self.motion_controller.axis_count,
            parameter_cache=self.parameter_cache,
        )
        if len(self.device_manager.axis_devices) != self.motion_controller.axis_count:
            raise ValueError(
                "axis device count must match MotionController axis_count"
            )

    @property
    def ethercat_master(self):
        return self.device_manager.ethercat_master

    @property
    def last_diagnostics(self):
        return self.device_manager.last_diagnostics

    @last_diagnostics.setter
    def last_diagnostics(self, value):
        self.device_manager.last_diagnostics = value

    @property
    def slaves(self):
        return self.device_manager.axis_devices

    @property
    def ethercat_devices(self):
        return self.device_manager.ethercat_devices

    @property
    def sdo(self):
        return self.device_manager.sdo

    @property
    def cycle_time(self):
        return self.ethercat_master.cycle_time

    @property
    def trajectory_generators(self):
        return self.motion_controller.trajectory_generators

    @property
    def motion_limits(self):
        return self.motion_controller.motion_limits

    def axis_position_counts_per_api_unit(self, axis_index):
        return self.motion_controller.position_counts_per_api_unit(axis_index)

    @property
    def csp_velocity_offset_enabled(self):
        return self.motion_controller.csp_velocity_offset_enabled

    def axis_csp_velocity_offset_enabled(self, axis_index):
        return self.motion_controller.csp_velocity_offset_by_axis[int(axis_index)]

    @property
    def last_csp_command_steps(self):
        return self.motion_controller.last_csp_command_steps

    @property
    def last_csp_output_steps(self):
        return self.motion_controller.last_csp_output_steps

    @property
    def last_tx_dc_time_ns(self):
        return self.ethercat_master.last_tx_dc_time_ns

    @last_tx_dc_time_ns.setter
    def last_tx_dc_time_ns(self, value):
        self.ethercat_master.last_tx_dc_time_ns = value

    def __getattr__(self, name):
        if name.startswith("last_") or name in {"dc_time_ns", "wkc"}:
            return getattr(self.ethercat_master, name)
        raise AttributeError(name)

    def connect(self, target_state=None, timeout_s=None):
        self._invalidate_pdo_feedback()
        self._pdo_prepared = False
        self.device_manager.connect(
            target_state=target_state,
            timeout_s=timeout_s,
        )

    def enter_operational(self, timeout_s=None):
        self.device_manager.enter_operational(timeout_s=timeout_s)
        self.pdo_session_active = True

    def close(self):
        self.pdo_session_active = False
        self.pdo_session_generation += 1
        if self.cyclic_sdo is not None:
            self.cyclic_sdo.cancel_all()
        self._invalidate_pdo_feedback()
        self._pdo_prepared = False
        self.device_manager.close()

    def expected_wkc(self):
        return self.device_manager.expected_wkc()

    def transport_available(self):
        return self.device_manager.transport_available()

    def get_dc_time_ns(self):
        return self.ethercat_master.get_dc_time_ns()

    def get_slave_input_bytes(self, slave_index=0):
        return self.ethercat_master.get_slave_input_bytes(slave_index)

    def get_slave_output_bytes(self, slave_index=0):
        return self.ethercat_master.get_slave_output_bytes(slave_index)

    def _prepared_velocity_command_active(self, index, axis):
        mode, _ = self._prepared_axis_commands[index]
        if mode == axis.device_profile.PROFILE_VELOCITY_MODE:
            return self._prepared_target_velocities[index] != 0
        if mode == axis.device_profile.CSP_MODE:
            return self.trajectory_generators[index].command_velocity != 0 or (
                self.axis_csp_velocity_offset_enabled(index)
                and getattr(axis.rxpdo, "velocity_offset", None) != 0
            )
        return False

    def prepare_processdata(self):
        commands = self.motion_controller.update_commands(
            self.device_manager.axes.modes_of_operation(),
            self.device_manager.axes.target_positions(),
        )
        self.device_manager.axes.apply_commands(commands)
        self.device_manager.prepare_processdata()
        self._prepared_axis_commands = tuple(
            (int(axis.rxpdo.mode_of_operation), int(axis.rxpdo.controlword))
            for axis in self.slaves
        )
        self._prepared_target_velocities = tuple(
            getattr(axis.rxpdo, "target_velocity", None) for axis in self.slaves
        )
        # A Stop may change the live command before the prepared frame returns.
        self._prepared_velocity_active = tuple(
            self._prepared_velocity_command_active(i, axis)
            for i, axis in enumerate(self.slaves)
        )
        self._pdo_prepared = True

    @property
    def pdo_command_boundary(self):
        """Last cycle that may use output prepared before a new command."""
        return self.pdo_tx_cycle + int(self._pdo_prepared)

    def send_processdata(self):
        self.device_manager.send_processdata()
        self._pdo_prepared = False
        self.pdo_tx_cycle += 1
        self.pdo_transmit_time = time.monotonic()
        self.pdo_sent_commands = self._prepared_axis_commands
        self._sent_target_velocities = self._prepared_target_velocities
        self._sent_velocity_active = self._prepared_velocity_active

    def _invalidate_pdo_feedback(self):
        self.pdo_feedback_valid = False
        self.standstill.invalidate(self.pdo_tx_cycle)

    def receive_processdata(self):
        try:
            result = self.device_manager.receive_processdata()
            valid = result > 0 and result >= self.expected_wkc()
        except Exception:
            self._invalidate_pdo_feedback()
            raise

        if valid:
            self.pdo_feedback_valid = True
            self.pdo_feedback_cycle = self.pdo_tx_cycle
            self.pdo_feedback_time = time.monotonic()
            self.pdo_feedback_commands = self.pdo_sent_commands
            self.pdo_feedback_target_velocities = self._sent_target_velocities
            self.standstill.observe(
                self.pdo_feedback_cycle, self.slaves, self.pdo_feedback_commands,
                velocity_active=self._sent_velocity_active,
                observed_at=self.pdo_feedback_time, cycle_time=self.cycle_time,
            )
        else:
            self._invalidate_pdo_feedback()
        return result

    def set_target_positions(self, target_positions):
        self.motion_controller.set_target_positions(target_positions)

    def sync_trajectory_to_actual_positions(self):
        self.motion_controller.sync_trajectory_to_actual_positions(
            self.device_manager.axes.actual_positions()
        )

    def sync_trajectory_to_actual_position(self, axis_index):
        self.motion_controller.sync_trajectory_to_actual_position(
            axis_index,
            self.device_manager.axes.actual_positions()[axis_index],
        )

    def set_controlword_all(self, controlword):
        self.device_manager.axes.set_controlword_all(controlword)

    def set_mode_of_operation_all(self, mode_of_operation):
        self.device_manager.axes.set_mode_of_operation_all(mode_of_operation)

    def set_axis_motion_limits(self, *args, **kwargs):
        self.motion_controller.set_axis_motion_limits(*args, **kwargs)

    def set_axis_position_counts_per_api_unit(self, *args, **kwargs):
        self.motion_controller.set_axis_position_counts_per_api_unit(
            *args,
            **kwargs,
        )

    def hold_axes(self, target_positions, axis_indices):
        actual_positions = self.device_manager.axes.actual_positions()
        positions = self.motion_controller.hold_axes(
            target_positions,
            actual_positions,
            axis_indices,
        )
        for axis_index in axis_indices:
            self.device_manager.axes.set_target_position(
                axis_index,
                positions[axis_index],
            )
        return positions

    def relative_target_positions(self, axis_indices, distances):
        return self.motion_controller.relative_target_positions(
            self.device_manager.axes.actual_positions(),
            axis_indices,
            distances,
        )

    def trajectory_progress(self, axis_indices):
        return self.motion_controller.trajectory_progress(axis_indices)

    def complete_trajectory(self, axis_indices, final_positions):
        completed = self.motion_controller.complete_trajectory(
            axis_indices,
            final_positions,
        )
        for axis_index, final_position in completed.items():
            self.device_manager.axes.set_target_position(
                axis_index,
                final_position,
            )
        return completed

    def command_positions(self, axis_indices):
        return self.motion_controller.command_positions(axis_indices)

    def set_axis_trajectories(self, axis_indices, timed_points_by_axis):
        self.motion_controller.set_axis_trajectories(
            axis_indices,
            timed_points_by_axis,
        )

    def sync_velocity_command(self, axis_index, velocity):
        self.motion_controller.sync_velocity_command(
            axis_index,
            velocity,
            self.device_manager.axes.actual_positions()[axis_index],
        )
