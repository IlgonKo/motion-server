"""Cyclic SDO contract with the built-in virtual drives and a controlled clock."""
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from device.virtual_device.od_model import VirtualOdModel
from ethercat.mock_mailbox import MockMailbox
from ethercat.mock_master import MockMaster
from ethercat.sdo_steps import sdo_call
from ethercat.sdo_transfer import Phase, Reply
from motion_server.app.cyclic_sdo import CyclicSdoScheduler
from motion_server.app.runtime_parameters import RuntimeParameterCache
from motion_server.device_manager.io_device_group import IoDeviceGroup
from motion_server.failure import (
    AuthorityRequiredException, CommunicationException, CommunicationTimeoutException,
    DeviceRejectedException, InvalidStateException, OperationTimeoutException,
    SdoObjectNotFoundException,
)
from motion_server.handlers.parameter_access.ap import read_ap_parameter, write_ap_parameter
from motion_server.handlers.parameter_access.iol import read_iol_parameter, write_iol_parameter
from tests.test_ap_parameter_handlers import read_message
from tests.test_iol_parameter_handlers import message as iol_message
from tests.test_mock_master_sdo import create_virtual_axis
from tests.test_virtual_cpx_ap import cpx_profile, virtual_cpx_master


class RecordingMailbox(MockMailbox):
    def __init__(self, master):
        super().__init__(master)
        self.frames = []
        self.hold = False
        self.losses = 0
        self.attempts = 0

    def begin(self, request):
        self.attempts += 1
        return super().begin(request)

    def send(self, token, phase):
        self.frames.append((token.request.slave, phase))
        super().send(token, phase)

    def poll(self, token):
        if self.hold:
            return None
        if self.losses:
            self.losses -= 1
            raise CommunicationException("test_link_error")
        return super().poll(token)


class CyclicSdoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.devices = [create_virtual_axis(i) for i in range(2)]

    def setUp(self):
        self.now = 0.0
        clock = patch("time.monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        profiles, slaves = zip(*self.devices)
        self.use_master(MockMaster(slaves, device_profiles=profiles, cycle_time=.01))

    def use_master(self, master):
        self.master = master
        self.mail = master.sdo_mailbox = RecordingMailbox(master)
        self.state = {"command_authority_owner": 1}
        self.scheduler = CyclicSdoScheduler(master, self.state)
        self.addCleanup(self.scheduler.cancel_all)

    def submit(self, operation, *args, owner=None, key=None, before_send=None):
        def transaction():
            return (yield sdo_call(operation, *args, before_send=before_send))
        return self.scheduler.submit(transaction(), owner=owner, key=key)

    def tick(self, count=1, **kwargs):
        for _ in range(count):
            before = len(self.mail.frames)
            self.scheduler.advance(**kwargs)
            self.assertLessEqual(len(self.mail.frames) - before, 1)
            self.now = round(self.now + .01, 8)

    def finish(self, reply):
        for _ in range(200):
            self.tick()
            result = reply.poll()
            if result is not None:
                return result
        self.fail("SDO did not terminate")

    def read(self, axis=0):
        return self.submit(self.master.sdo.read_uint32, axis, 0x6083, 0)

    def test_typed_od_and_separate_acknowledgement_on_two_slaves(self):
        for axis, kind, index, value in (
            (0, 'int8', 0x6098, 35), (1, 'uint16', 0x6068, 345),
            (0, 'uint32', 0x6083, 123456),
        ):
            with self.subTest(index=index):
                writer = getattr(self.master.sdo, 'write_' + kind)
                reader = getattr(self.master.sdo, 'read_' + kind)
                old = reader(axis, index, 0)
                write = self.submit(writer, axis, index, 0, value)
                read = self.submit(reader, axis, index, 0)
                self.tick()
                self.assertEqual(reader(axis, index, 0), old)
                self.tick(3)
                self.assertIsNone(write.poll())
                self.assertEqual(self.mail.frames[-4:], [(axis, phase) for phase in Phase])
                self.tick()
                self.assertEqual(write.poll(), {})
                self.assertIsNone(read.poll())
                self.assertEqual(self.finish(read), value)
                writer(axis, index, 0, old)

    def test_guard_including_boundary_spin_and_recheck_after_receive(self):
        reply = self.read()
        self.tick(next_pdo=.001)
        self.tick(next_pdo=self.now + .0029, spin_wait_time=.003)
        self.assertEqual(self.mail.frames, [])
        self.tick(next_pdo=self.now + .01)
        original = self.mail.poll
        def slow_poll(token):
            self.now += .0095
            return original(token)
        with patch.object(self.mail, "poll", slow_poll):
            self.tick(next_pdo=self.now + .010)
        self.assertEqual(len(self.mail.frames), 1)
        self.assertIsNotNone(self.finish(reply))

    def test_queue_timeout_and_full_transfer_deadline_while_paused(self):
        queued = self.read()
        self.tick(100, allow_io=False)
        self.tick()
        with self.assertRaises(CommunicationTimeoutException) as failure:
            queued.poll()
        self.assertEqual(failure.exception.operation, "sdo_queue")
        self.assertEqual(self.mail.frames, [])
        pending = self.read()
        self.tick(90, allow_io=False)
        self.tick()
        self.tick(49, allow_io=False)
        self.assertIsNone(pending.poll())
        self.tick(allow_io=False)
        with self.assertRaises(CommunicationTimeoutException) as failure:
            pending.poll()
        self.assertEqual(failure.exception.operation, "sdo_read")
        self.assertEqual(failure.exception.timeout_seconds, .5)
        self.assertEqual(len(self.mail.frames), 1)

    def test_guard_reached_during_planning_does_not_start_the_transfer_clock(self):
        def read():
            self.now += .0095
            return self.master.sdo.read_uint32(0, 0x6083, 0)

        pending = self.submit(read)
        self.tick(next_pdo=.01)
        self.assertEqual(self.mail.frames, [])
        self.now = .9
        self.assertIsNotNone(self.finish(pending))
        self.assertEqual(self.mail.attempts, 1)

    def test_busy_mailbox_rechecks_are_not_transport_retries(self):
        pending = self.read()
        for phase in (Phase.CHECK_OUT, Phase.CHECK_IN):
            self.tick()
            for _ in range(4):
                self.mail._active.response = Reply(ready=False)
                self.tick()
                self.assertEqual(self.mail.frames[-1], (0, phase))
            self.tick()
        self.assertIsNotNone(self.finish(pending))
        self.assertEqual(self.mail.attempts, 1)
        self.assertEqual(self.mail.frames.count((0, Phase.SEND)), 1)

    def test_multiple_slaves_share_bus_and_cancelled_jobs_do_not_reorder_waiters(self):
        first = self.read()
        second = self.read(1)
        third = self.read()
        cancelled = self.read(1)
        self.tick(4)
        cancelled.cancel()
        self.tick()
        self.assertIsNotNone(first.poll())
        self.assertIsNotNone(self.finish(second))
        self.assertIsNone(third.poll())
        self.assertIsNotNone(self.finish(third))
        self.assertEqual([slave for slave, phase in self.mail.frames if phase == Phase.SEND],
                         [0, 1, 0])

    def test_cancel_queued_and_active_discard_late_response(self):
        pending, queued = self.read(), self.read(1)
        self.tick(4)
        old = self.mail._active
        queued.cancel()
        pending.cancel()
        with self.assertRaises(CommunicationException):
            pending.poll()
        new = self.read()
        self.tick()
        old.response = Reply(data=b"\xff" * 4)
        self.assertEqual(self.finish(new), self.master.sdo.read_uint32(0, 0x6083, 0))
        self.assertEqual({slave for slave, _ in self.mail.frames}, {0})

    def test_reconnect_discards_inflight_token_and_reservations(self):
        pending = self.read()
        self.tick(2)
        old = self.mail._active
        self.scheduler.cancel_all()
        self.master.close()
        self.master.connect("preop")
        with self.assertRaises(CommunicationException):
            pending.poll()
        same = self.read()
        self.tick()
        with self.assertRaises(CommunicationException):
            self.mail.poll(old)
        self.assertIsNotNone(self.finish(same))

    def test_retry_only_transport_errors_with_shared_deadline(self):
        self.mail.losses = 2
        reply = self.read()
        self.tick(3)
        self.assertEqual(self.mail.attempts, 1)
        self.assertIsNotNone(self.finish(reply))
        self.assertEqual(self.mail.attempts, 3)
        self.mail.losses = 5
        with self.assertRaises(CommunicationException):
            self.finish(self.read())
        self.assertEqual(self.mail.attempts, 6)
        self.mail.losses = 1
        pending = self.read()
        self.tick()
        self.now += .48
        self.tick()
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(pending)
        self.assertEqual(self.mail.attempts, 7)

    def test_no_retry_for_missing_od_read_only_and_timeout_abort(self):
        with self.assertRaises(SdoObjectNotFoundException):
            self.finish(self.submit(self.master.sdo.read_uint8, 0, 0x7777, 0))
        with self.assertRaises(DeviceRejectedException):
            self.finish(self.submit(self.master.sdo.write_int32, 0, 0x6064, 0, 37))
        pending = self.read()
        self.tick(4)
        self.mail._active.response = Reply(abort=CommunicationTimeoutException("abort"))
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(pending)
        self.assertEqual(self.mail.attempts, 3)

    def test_stalled_write_is_never_replayed(self):
        sdo = self.master.sdo
        old = sdo.read_uint16(0, 0x6068, 0)
        self.addCleanup(sdo.write_uint16, 0, 0x6068, 0, old)
        pending = self.submit(sdo.write_uint16, 0, 0x6068, 0, 51)
        self.tick(2)
        self.mail.hold = True
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(pending)
        self.assertEqual(sdo.read_uint16(0, 0x6068, 0), 51)
        self.assertEqual(self.mail.frames.count((0, Phase.SEND)), 1)

    def test_authority_or_precondition_lost_before_send(self):
        def reject():
            raise InvalidStateException("axis_restart", "not_idle")
        for lost, error in ((False, InvalidStateException), (True, AuthorityRequiredException)):
            pending = self.submit(self.master.sdo.write_uint8, 0, 0x2000, 1, 1,
                                  owner=1, before_send=reject)
            self.tick()
            if lost:
                self.state["command_authority_owner"] = None
            with self.assertRaises(error):
                self.finish(pending)
        self.assertNotIn((0, Phase.SEND), self.mail.frames)

    def test_multi_segment_cpx_buffers_and_incomplete_write(self):
        master, _ = virtual_cpx_master(cpx_profile((1, "iol:4:in8:out8")))
        self.use_master(master)
        for index, size in ((0x27F0, 512), (0x2011, 238)):
            payload = bytes(i % 251 for i in range(size))
            self.finish(self.submit(master.write_sdo, 0, index, 7, payload))
            self.assertEqual(self.finish(self.submit(master.read_sdo, 0, index, 7, size)), payload)
            pending = self.submit(master.write_sdo, 0, index, 7, bytes(size))
            self.tick(7)
            self.mail.hold = True
            with self.assertRaises(CommunicationTimeoutException) as failure:
                self.finish(pending)
            self.assertEqual(failure.exception.timeout_seconds, 1.0)
            self.assertEqual(master.read_sdo(0, index, 7, size), payload)
            self.mail.hold = False
            pending = self.submit(master.read_sdo, 0, index, 7, size)
            start = self.now
            self.tick(6)
            self.now = start + 1.0
            self.tick()
            with self.assertRaises(CommunicationTimeoutException):
                pending.poll()

    def test_large_payload_fits_in_one_exchange_when_capacity_allows(self):
        master, _ = virtual_cpx_master(cpx_profile((1, "iol:4:in8:out8")))
        self.use_master(master)
        self.mail.segment_size = 512
        for index, size in ((0x27F0, 512), (0x2011, 238)):
            payload = b"Z" * size
            self.mail.frames.clear()
            self.finish(self.submit(master.write_sdo, 0, index, 7, payload))
            self.assertEqual(self.finish(self.submit(master.read_sdo, 0, index, 7, size)), payload)
            self.assertEqual(self.mail.frames.count((0, Phase.SEND)), 2)

    def gateway_runtime(self, gateway):
        profile = cpx_profile((1, "iol:4:in8:out8"))
        master, _ = virtual_cpx_master(profile, ap_gateway=gateway, isdu_gateway=gateway)
        variable = SimpleNamespace(index=0x10, access="rw", subindices=())
        binding = SimpleNamespace(module=1, port=1, device=SimpleNamespace(
            device_name="Test", variables=[variable],
        ))
        profile.config = replace(profile.config, io_link_devices=(binding,))
        self.use_master(master)
        return SimpleNamespace(
            ethercat_master=master, cyclic_sdo=self.scheduler,
            device_manager=SimpleNamespace(io=IoDeviceGroup(master)),
            parameter_cache=RuntimeParameterCache(),
        )

    def test_ap_and_isdu_handlers_use_segmented_data_once_per_direction(self):
        requests = []

        def gateway(request):
            requests.append(request)
            return {"status": 0, "data": (42).to_bytes(4, "little")}

        runtime = self.gateway_runtime(gateway)
        client = {"id": 1}
        for name, read, write, message, width in (
            ("ap", read_ap_parameter, write_ap_parameter, read_message, 4),
            ("iol", read_iol_parameter, write_iol_parameter, iol_message, 2),
        ):
            with self.subTest(gateway=name):
                result = self.finish(read(message(), runtime, client))
                self.assertEqual(result["value"], 42)
                msg = message(type=f"system/io/{name}/param_write", value=43)
                result = self.finish(write(msg, runtime, client))
                self.assertEqual(result["status"], 0)
                self.assertEqual(requests[-1]["data"], (43).to_bytes(width, "little"))
        self.assertEqual([req["direction"] for req in requests], [0, 1, 0, 1])

    def test_gateway_busy_and_unanswered_status_sdo_have_separate_failures(self):
        for read, message, operation in (
            (read_ap_parameter, read_message, "ap_parameter_access"),
            (read_iol_parameter, iol_message, "iolink_isdu_access"),
        ):
            for missing in (False, True):
                with self.subTest(operation=operation, missing=missing):
                    requests = []
                    def busy(request):
                        requests.append(request)
                        return {"status": 0xFFFF}

                    runtime = self.gateway_runtime(busy)
                    poll = self.mail.poll
                    def inject(token):
                        if missing and token.request.reading and token.request.subindex == 5:
                            return None
                        return poll(token)

                    pending = read(message(), runtime, {"id": 1})
                    expected = CommunicationTimeoutException if missing else OperationTimeoutException
                    with patch.object(self.mail, "poll", inject), self.assertRaises(expected) as failure:
                        self.finish(pending)
                    self.assertEqual(failure.exception.operation, "sdo_read" if missing else operation)
                    self.assertEqual(failure.exception.timeout_seconds, .5 if missing else 1.0)
                    self.assertEqual(len(requests), 1)

    def test_cached_roles_follow_redefinition_and_duplicate_detection(self):
        od = VirtualOdModel()
        od.define(1, name="a", data_type="uint8", bit_size=8, role="a")
        self.assertEqual(od.read_role("a"), 0)
        od.write_role("a", 7)
        self.assertEqual(od.read_role("a"), 7)
        od.overlay(1, role="b")
        with self.assertRaises(KeyError):
            od.read_role("a")
        self.assertEqual(od.read_role("b"), 7)
        od.define(2, name="b", data_type="uint8", bit_size=8, role="b")
        with self.assertRaises(KeyError):
            od.read_role("b")
