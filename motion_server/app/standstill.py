"""Qualify per-axis standstill using consecutive, distinct PDO responses."""

MOVING_STATUSWORD_BIT = 1 << 8
STANDSTILL_CYCLES = 3


class StandstillFeedback:
    def __init__(self, axis_count):
        self._counts = [0] * axis_count
        self._keys = [None] * axis_count
        self._cycle = 0

    def invalidate(self, cycle):
        self._cycle = max(self._cycle, cycle)
        for axis in range(len(self._counts)):
            self._counts[axis] = 0
            self._keys[axis] = None

    def observe(self, cycle, axes, sent_commands):
        if cycle <= self._cycle:
            return
        if len(sent_commands) != len(self._counts):
            self.invalidate(cycle)
            return

        consecutive = cycle == self._cycle + 1
        self._cycle = cycle
        for index, axis in enumerate(axes):
            if int(axis.txpdo.statusword) & MOVING_STATUSWORD_BIT:
                self._counts[index] = 0
                self._keys[index] = None
                continue

            # Keep evidence for one command and mode. In particular, feedback
            # for an old prepared command cannot qualify a later Jog Stop.
            key = (int(axis.txpdo.mode_of_operation_display), sent_commands[index])
            if consecutive and self._keys[index] == key:
                self._counts[index] = min(self._counts[index] + 1, STANDSTILL_CYCLES)
            else:
                self._counts[index] = 1
            self._keys[index] = key

    def confirmed(self, axis, *, after_cycle=0, mode=None):
        return (
            self._counts[axis] >= STANDSTILL_CYCLES
            and self._cycle - after_cycle >= STANDSTILL_CYCLES
            and (mode is None or self._keys[axis][0] == mode)
        )
