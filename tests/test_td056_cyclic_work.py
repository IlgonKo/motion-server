import unittest
from types import SimpleNamespace
from unittest.mock import patch

from device.cia402.state_machine import CiA402State
from motion_server.app.cyclic_sdo import CyclicSdoScheduler, SdoDelay, sdo_call
from motion_server.app.cycle import exchange
from motion_server.failure import AuthorityRequiredException, CommunicationException, InvalidStateException
from motion_server.failure.partial import PartialFailure
from motion_server.handlers.command.axis_state import disable, enable, stop_axes
from tests.test_axis_preparation import PreparationRuntime
from tests.test_stop_command_contract import StopRuntime, axis, stop_state


class CyclicSdoTest(unittest.TestCase):
    def setUp(self):
        self.clock = 0.0
        clock = patch("motion_server.app.cyclic_sdo.time.monotonic", side_effect=lambda: self.clock)
        clock.start()
        self.addCleanup(clock.stop)
        self.state = {"command_authority_owner": 1}
        self.master = SimpleNamespace(sdo_communication_retry_count=3, sdo_communication_retry_delay_s=.02)
        self.scheduler = CyclicSdoScheduler(self.master, self.state)
        self.calls = []

    def record(self, stage):
        self.calls.append((self.clock, stage))
        self.assertEqual(self.master.sdo_communication_retry_count, 1)

    def tick(self, count=1):
        for _ in range(count):
            self.clock += .01
            self.scheduler.advance()
        self.assertEqual(len({timestamp for timestamp, _ in self.calls}), len(self.calls))
        self.assertEqual(self.master.sdo_communication_retry_count, 3)

    def test_one_call_per_bus_cycle_and_mailbox_stays_reserved_while_busy(self):
        def gateway(name):
            yield sdo_call(self.record, name + " start")
            yield SdoDelay(.02)
            yield sdo_call(self.record, name + " status", retryable=True)
            return name

        first = self.scheduler.submit(gateway("A"), key=(0, 0x27F0))
        second = self.scheduler.submit(gateway("B"), key=(0, 0x27F0))
        other = self.scheduler.submit(gateway("C"), key=(1, 0x2011))
        self.tick(14)
        self.assertEqual((first.poll(), second.poll(), other.poll()), ("A", "B", "C"))
        stages = [stage for _, stage in self.calls]
        self.assertLess(stages.index("A status"), stages.index("B start"))
        self.assertLess(stages.index("C start"), stages.index("B start"))

    def test_ap_and_iol_busy_requests_share_the_bus_with_continuous_service(self):
        from motion_server.handlers.parameter_access.ap import AP_STATUS_BUSY, read_ap_parameter
        from motion_server.handlers.parameter_access.iol import ISDU_STATUS_BUSY, read_iol_parameter
        from tests.test_ap_parameter_handlers import read_message, runtime as ap_runtime
        from tests.test_iol_parameter_handlers import message, runtime as iol_runtime

        ap = ap_runtime(status=AP_STATUS_BUSY)
        iol = iol_runtime(status=ISDU_STATUS_BUSY)
        for runtime in (ap, iol):
            runtime.cyclic_sdo = self.scheduler
            master = runtime.ethercat_master
            for target, names in ((master, ("read_sdo",)),
                                  (master.sdo, ("read_uint8", "read_uint16", "write_uint8",
                                                "write_uint16", "write_uint32"))):
                for name in names:
                    if hasattr(target, name):
                        original = getattr(target, name)
                        def observe(*args, operation=original, stage=name):
                            self.record(stage)
                            return operation(*args)
                        setattr(target, name, observe)
        ap_reply = read_ap_parameter(read_message(), ap, {"id": 1})
        iol_reply = read_iol_parameter(message(), iol, {"id": 2})
        self.tick(18)
        self.assertIsNone(ap_reply.poll())
        self.assertIsNone(iol_reply.poll())
        ap.ethercat_master.sdo.status = iol.ethercat_master.sdo.status = 0
        self.tick(12)
        self.assertEqual(ap_reply.poll()["value"], 42)
        self.assertEqual(iol_reply.poll()["value"], 42)

    def test_read_retry_and_in_doubt_write_consume_separate_budget(self):
        attempts = 0
        def read():
            nonlocal attempts
            self.record("read")
            attempts += 1
            if attempts == 1:
                raise CommunicationException("sdo_read")
            return 42

        def write():
            self.record("write")
            raise CommunicationException("sdo_write")

        def one(operation, retryable):
            return (yield sdo_call(operation, retryable=retryable))

        reading = self.scheduler.submit(one(read, True))
        writing = self.scheduler.submit(one(write, False))
        self.tick(10)
        self.assertEqual(reading.poll(), 42)
        with self.assertRaises(CommunicationException):
            writing.poll()
        self.assertEqual([stage for _, stage in self.calls].count("write"), 1)
        reads = [timestamp for timestamp, stage in self.calls if stage == "read"]
        self.assertGreaterEqual(reads[1] - reads[0], .019)

    def test_authority_loss_cancels_next_write_and_keeps_reconciliation_stepped(self):
        def change():
            yield sdo_call(self.record, "write lower limit")
            try:
                yield sdo_call(self.record, "write upper limit")
            except AuthorityRequiredException:
                yield sdo_call(self.record, "readback", retryable=True)
                raise

        pending = self.scheduler.submit(change(), owner=1)
        self.tick()
        self.state["command_authority_owner"] = None
        self.tick(3)
        self.assertEqual([stage for _, stage in self.calls], ["write lower limit", "readback"])
        with self.assertRaises(AuthorityRequiredException):
            pending.poll()


class AxisControlTransitionTest(unittest.TestCase):
    def test_enable_returns_partial_failure_for_missing_new_feedback(self):
        runtime = PreparationRuntime([CiA402State.SWITCHED_ON] * 2)
        runtime.stuck.add(1)
        state = {}
        request = {"cmd": "system/axes/enable", "axes": [0, 1]}
        clock = 0.0
        with patch("motion_server.control.axis_control_transition.time.monotonic",
                   side_effect=lambda: clock):
            pending = enable(request, runtime, state, {"id": 1})
            self.assertIsNone(pending.poll())
            exchange(runtime)
            self.assertIsNone(pending.poll())
            clock = .6
            result = pending.poll()
        self.assertIsInstance(result, PartialFailure)
        self.assertEqual(result.succeeded, [0])
        self.assertEqual([failure.target for failure in result.failed], [1])
        self.assertEqual(runtime.slaves[1].rxpdo.controlword, 7)

    def test_stop_cannot_cancel_or_overwrite_newer_disable(self):
        runtime = StopRuntime([axis(enabled=True, controlword=15, actual_position=0)])
        state = stop_state(["pp"])
        client = {"id": 1}
        with patch("motion_server.handlers.command.axis_state.axes_status_message", return_value={}):
            enabled = enable({"cmd": "system/axis/enable", "axis": 0}, runtime, state, client)
            disabled = disable({"cmd": "system/axis/disable", "axis": 0}, runtime, state, client)
            stop_axes({"cmd": "system/axis/stop", "axis": 0}, runtime, state, client)
            self.assertIsNone(disabled.poll())
            self.assertEqual(runtime.slaves[0].rxpdo.controlword, 7)
            with self.assertRaises(InvalidStateException):
                enabled.poll()
            runtime.observe_controlwords()
            self.assertEqual(disabled.poll(), {})
