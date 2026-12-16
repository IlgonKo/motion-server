"""CiA402 preparation without automatic operation enable or fault reset."""

import logging
import time

from motion_server.app.cycle import exchange
from motion_server.failure import CommunicationException


LOGGER = logging.getLogger(__name__)


def clear_axis_controlwords(runtime):
    """Discard old enable, motion trigger and reset requests before OP."""
    for slave in runtime.slaves:
        slave.rxpdo.controlword = 0


def prepare_axes(runtime, *, deadline=None, timeout_s=2.0):
    """Prepare healthy axes independently within one bounded PDO loop.

    Unready/faulted axes do not fail bus recovery. Transport failures still
    propagate. The returned indices identify axes confirmed Switched On.
    """
    end = time.monotonic() + timeout_s
    if deadline is not None:
        end = min(end, deadline)
    pending = {}
    mode_wait = set()
    ready = []
    for axis, slave in enumerate(runtime.slaves):
        if int(slave.txpdo.statusword) & 0x0008:
            slave.rxpdo.controlword = 0
        elif not _startup_mode_confirmed(runtime, axis):
            slave.rxpdo.controlword = 0
            mode_wait.add(axis)
        else:
            slave.rxpdo.controlword = 0x0006
            pending[axis] = 0x0021
    while (pending or mode_wait) and time.monotonic() < end:
        exchange(runtime)
        expected_wkc = runtime.expected_wkc()
        if expected_wkc <= 0 or runtime.wkc != expected_wkc:
            raise CommunicationException("axis_preparation_processdata")
        for axis, expected in tuple(pending.items()):
            slave = runtime.slaves[axis]
            status = int(slave.txpdo.statusword)
            if status & 0x0008:
                slave.rxpdo.controlword = 0
                del pending[axis]
            elif (status & 0x006F) == expected:
                if expected == 0x0021:
                    slave.rxpdo.controlword = 0x0007
                    pending[axis] = 0x0023
                else:
                    ready.append(axis)
                    del pending[axis]
        for axis in tuple(mode_wait):
            slave = runtime.slaves[axis]
            if int(slave.txpdo.statusword) & 0x0008:
                mode_wait.remove(axis)
            elif _startup_mode_confirmed(runtime, axis):
                mode_wait.remove(axis)
                slave.rxpdo.controlword = 0x0006
                pending[axis] = 0x0021
    for axis in sorted(mode_wait):
        LOGGER.warning("Axis preparation incomplete: axis=%s mode display unconfirmed", axis)
    for axis, expected in pending.items():
        slave = runtime.slaves[axis]
        slave.rxpdo.controlword = 0
        LOGGER.warning(
            "Axis preparation incomplete: axis=%s expected=0x%04X "
            "statusword=0x%04X; waiting for user recovery (no automatic Enable/Fault Reset).",
            axis, expected, int(slave.txpdo.statusword),
        )
    return tuple(sorted(ready))


def _startup_mode_confirmed(runtime, axis):
    slave = runtime.slaves[axis]
    return (
        runtime.pdo_feedback_valid
        and runtime.pdo_feedback_commands[axis][0] == int(slave.rxpdo.mode_of_operation)
        and int(slave.txpdo.mode_of_operation_display) == int(slave.rxpdo.mode_of_operation)
    )
