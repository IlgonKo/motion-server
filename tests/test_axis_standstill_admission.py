import unittest
from types import SimpleNamespace

from motion_server.app.standstill import StandstillFeedback
from motion_server.control.motion_admission import (
    axis_motion_idle,
    cancel_motion_operations,
    require_motion_idle,
    reserve_motion,
    update_motion_reservations,
)
from motion_server.failure import OperationConflictException


class AxisStandstillAdmissionTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.cycle = 0
        profile = SimpleNamespace(PROFILE_POSITION_MODE=1, PP_BASE_CONTROLWORD=15)
        self.axis = SimpleNamespace(
            device_profile=profile,
            rxpdo=SimpleNamespace(controlword=15, target_velocity=0),
            txpdo=SimpleNamespace(mode_of_operation_display=1, statusword=0,
                                  actual_position=0, actual_velocity=0),
        )
        self.standstill = StandstillFeedback(1, clock=lambda: self.now)
        self.runtime = SimpleNamespace(
            slaves=[self.axis],
            standstill=self.standstill,
            pdo_feedback_valid=True,
            pdo_command_boundary=0,
            axis_position_counts_per_api_unit=lambda axis: 1000,
        )
        self.state = {"motion_modes": ["pp"]}

    def sample(self, *, position=0, velocity=0, mode=1, bits=0, word=15, elapsed=.010):
        self.now += elapsed
        self.cycle += 1
        txpdo = self.axis.txpdo
        txpdo.actual_position = position
        txpdo.actual_velocity = velocity
        txpdo.mode_of_operation_display = mode
        txpdo.statusword = bits
        commands = ((mode, word),)
        self.runtime.pdo_feedback_commands = commands
        self.runtime.pdo_command_boundary = self.runtime.pdo_feedback_cycle = self.cycle
        self.standstill.observe(self.cycle, [self.axis], commands,
                               velocity_active=(mode == 3 and self.axis.rxpdo.target_velocity != 0,),
                               observed_at=self.now, cycle_time=.010)

    def window(self, **feedback):
        for _ in range(6):  # Six samples at 10 ms span 50 ms.
            self.sample(**feedback)

    def assert_held(self):
        update_motion_reservations(self.runtime, self.state)
        self.assertFalse(axis_motion_idle(self.runtime, self.state, 0))
        with self.assertRaises(OperationConflictException):
            require_motion_idle(self.runtime, self.state, [0], "test")

    def test_pp_releases_at_50ms_of_fresh_standstill_after_ack(self):
        reached = 1 << 10
        self.window(bits=reached)
        reserve_motion(self.runtime, self.state, 0, position=0, pp_acknowledged=True)
        self.sample(bits=reached)
        self.sample(bits=reached, elapsed=.025)
        self.sample(bits=reached, elapsed=.024999)
        self.assert_held()
        self.sample(bits=reached, elapsed=.000001)
        # A read must not release a reservation even when the feedback qualifies.
        self.assertFalse(axis_motion_idle(self.runtime, self.state, 0))
        update_motion_reservations(self.runtime, self.state)
        self.assertTrue(axis_motion_idle(self.runtime, self.state, 0))
        require_motion_idle(self.runtime, self.state, [0], "test")

    def test_stop_and_invalid_feedback_require_a_new_idle_window(self):
        self.window()
        self.assertTrue(axis_motion_idle(self.runtime, self.state, 0))
        cancel_motion_operations(self.runtime, self.state, [0], "stop", reserve_stop=True)
        for _ in range(5):
            self.sample()
            self.assert_held()
        self.sample()
        update_motion_reservations(self.runtime, self.state)
        self.assertTrue(axis_motion_idle(self.runtime, self.state, 0))
        self.runtime.pdo_feedback_valid = False
        self.assertFalse(axis_motion_idle(self.runtime, self.state, 0))
        self.standstill.invalidate(self.cycle)
        self.runtime.pdo_feedback_valid = True
        self.sample()
        self.assertFalse(axis_motion_idle(self.runtime, self.state, 0))
        self.window()
        self.assertTrue(axis_motion_idle(self.runtime, self.state, 0))
        self.now += .060
        self.assertFalse(axis_motion_idle(self.runtime, self.state, 0))

    def test_50ms_still_requires_three_distinct_samples(self):
        self.sample()
        self.sample(elapsed=.050)
        self.assertFalse(self.standstill.confirmed(0))
        self.sample()
        self.assertTrue(self.standstill.confirmed(0))

    def test_standstill_requires_zero_command_even_inside_both_tolerances(self):
        for command in (-1, 1):
            self.axis.rxpdo.target_velocity = command
            self.window(mode=3, velocity=command)
            self.assertFalse(self.standstill.confirmed(0))
            self.axis.rxpdo.target_velocity = 0
            for i in range(5):
                self.sample(mode=3, velocity=-2, position=i)
                self.assertFalse(self.standstill.confirmed(0))
            self.sample(mode=3, velocity=2, position=5)
            self.assertTrue(self.standstill.confirmed(0))
            self.sample(mode=3, position=-1)
            self.assertFalse(self.standstill.confirmed(0))

    def test_stop_uses_position_and_velocity_independently_of_mode_and_statusword(self):
        for mode in (1, 3, -3, 6, 8):
            self.window(mode=mode, velocity=-3, bits=1 << 10)
            self.assertFalse(self.standstill.confirmed(0), mode)
            for count in range(11):
                self.sample(mode=mode, position=2 * count)
            self.assertFalse(self.standstill.confirmed(0), mode)
            self.window(mode=mode, position=5, bits=1 << 8)
            self.assertTrue(self.standstill.confirmed(0, mode=mode), mode)

    def test_invalid_stale_and_changed_outputs_cannot_share_a_stationary_window(self):
        self.window()
        self.assertTrue(self.standstill.confirmed(0))
        self.now += .060
        self.assertFalse(self.standstill.confirmed(0))
        self.sample()
        self.assertFalse(self.standstill.confirmed(0))
        self.window()
        self.standstill.invalidate(self.cycle)
        self.assertFalse(self.standstill.confirmed(0))
        for _ in range(5):
            self.sample()
        self.sample(word=0x10F)
        self.assertFalse(self.standstill.confirmed(0))
        for _ in range(5):
            self.sample(word=0x10F)
        self.assertTrue(self.standstill.confirmed(0))

    def test_servo_on_can_use_valid_stationary_history(self):
        self.window(word=7)
        self.sample(word=15)
        self.assertTrue(self.standstill.confirmed(0))

    def test_pp_unlocks_only_after_acknowledged_target_and_fresh_stationary_feedback(self):
        self.axis.rxpdo.target_velocity = 10  # Retained PV target is irrelevant in PP.
        reached = 1 << 10
        self.window(position=2000, bits=reached)
        reserve_motion(self.runtime, self.state, 0, position=2000)
        self.window(position=2000, bits=reached)
        self.assert_held()
        reserve_motion(self.runtime, self.state, 0, position=2000, pp_acknowledged=True)
        self.assert_held()
        self.window(position=1500, bits=reached)
        self.assert_held()
        self.window(position=1994)
        self.assert_held()
        self.window(position=1994, bits=reached, velocity=3)
        self.assert_held()
        self.window(position=1994, bits=reached)
        update_motion_reservations(self.runtime, self.state)
        require_motion_idle(self.runtime, self.state, [0], "test")

    def test_stationary_pv_and_csp_commands_can_still_be_active(self):
        self.state["motion_modes"][0] = "pv"
        self.window(mode=3)
        self.axis.rxpdo.target_velocity = 10
        self.assert_held()

        self.axis.rxpdo.target_velocity = 0
        self.state["motion_modes"][0] = "csp"
        self.window(mode=8)
        trajectory = SimpleNamespace(timed_active=False, command_position=0.0,
                                     target_position=100.0, command_velocity=0.0)
        self.runtime.trajectory_generators = [trajectory]
        self.assert_held()
        trajectory.command_position = 100.0
        self.assertTrue(axis_motion_idle(self.runtime, self.state, 0))
        require_motion_idle(self.runtime, self.state, [0], "test")
