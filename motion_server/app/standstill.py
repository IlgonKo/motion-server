"""Qualify per-axis standstill from consecutive, distinct PDO responses."""
from collections import deque
import math
import time

from configuration.models import StandstillConfig


MIN_STANDSTILL_SAMPLES = 3
ENABLE_OPERATION_BIT = 1 << 3


class StandstillFeedback:
    def __init__(self, axis_count, *, config=None, clock=None):
        self.config = config if config is not None else StandstillConfig()
        self._samples = [deque() for _ in range(axis_count)]
        self._keys = [None] * axis_count
        self._clock = clock or time.monotonic
        self._cycle = 0
        self._observed_ns = None
        self._max_gap_ns = 0
        self._window_ns = round(self.config.window * 1e9)

    def invalidate(self, cycle):
        self._cycle = max(self._cycle, cycle)
        self._observed_ns = None
        for samples in self._samples:
            samples.clear()

    def observe(self, cycle, axes, sent_commands, *, velocity_active, observed_at, cycle_time):
        if cycle <= self._cycle:
            return
        if not (len(axes) == len(sent_commands) == len(velocity_active) == len(self._samples)):
            self.invalidate(cycle)
            return

        observed_ns = round(observed_at * 1e9)
        self._max_gap_ns = round(max(0.050, 3 * cycle_time) * 1e9)
        consecutive = (
            self._observed_ns is not None and cycle == self._cycle + 1
            and 0 < observed_ns - self._observed_ns <= self._max_gap_ns
        )
        self._cycle = cycle
        self._observed_ns = observed_ns
        cutoff = observed_ns - self._window_ns

        for index, axis in enumerate(axes):
            feedback = axis.txpdo
            samples = self._samples[index]
            sent_mode, sent_word = sent_commands[index]
            mode = int(feedback.mode_of_operation_display)
            # Servo On alone carries no motion command. Readiness still
            # checks drive enable and any pending motion separately.
            key = (mode, sent_word & ~ENABLE_OPERATION_BIT)
            if not consecutive or key != self._keys[index]:
                samples.clear()
            self._keys[index] = key

            position = feedback.actual_position
            speed = feedback.actual_velocity
            if (velocity_active[index] or mode != sent_mode
                    or not math.isfinite(position) or not math.isfinite(speed)
                    or abs(speed) > self.config.velocity_tolerance):
                samples.clear()
                continue

            samples.append((cycle, observed_ns, position))
            # Keep the sample at or immediately before the start of the window.
            while len(samples) > MIN_STANDSTILL_SAMPLES and samples[1][1] <= cutoff:
                samples.popleft()

    def confirmed(self, axis, *, after_cycle=0, mode=None):
        samples = self._samples[axis]
        if len(samples) < MIN_STANDSTILL_SAMPLES:
            return False
        first_cycle, first_ns, _ = samples[0]
        last_ns = samples[-1][1]
        if (first_cycle <= after_cycle or last_ns - first_ns < self._window_ns
                or round(self._clock() * 1e9) - last_ns > self._max_gap_ns
                or (mode is not None and self._keys[axis][0] != mode)):
            return False
        positions = [sample[2] for sample in samples]
        return max(positions) - min(positions) <= self.config.position_tolerance
