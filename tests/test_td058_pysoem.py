"""TD-058 cyclic transport tests without a NIC or an attached device."""

from struct import pack
import unittest
from unittest.mock import patch

from ethercat.pysoem_master import PySOEMMaster
from ethercat.sdo_steps import sdo_call
from ethercat.sdo_transfer import SdoRequest, SdoTransfer
from motion_server.app.cyclic_sdo import CyclicSdoScheduler
from motion_server.failure import (
    CommunicationException, CommunicationTimeoutException,
    DeviceRejectedException, SdoObjectNotFoundException,
)
from tests.td058_mailbox_peer import MailboxPeer, response
from tests.test_sdo_exception_parity import EmptyProfile


ADDRESS = pack("<HB", 0x6083, 0)
VALUE = b"\x04\x03\x02\x01"


class CyclicPysoemTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        clock = patch("time.monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.master = PySOEMMaster("test", device_profiles=[EmptyProfile()] * 2,
                                   cycle_time=.01)
        self.peer = self.master._master = MailboxPeer()
        self.peer.values[ADDRESS] = VALUE
        self.mailbox = self.master.sdo_mailbox

    def start(self, size=4, payload=None, slave=0):
        request = SdoRequest(slave, 0x6083, 0, size, payload)
        return SdoTransfer(self.mailbox, request, self.now)

    def tick(self, transfer):
        before = len(self.peer.frames)
        result = transfer.advance(float("inf"))
        self.assertLessEqual(len(self.peer.frames) - before, 1)
        self.now += .01
        return result

    def finish(self, transfer):
        for _ in range(110):
            result = self.tick(transfer)
            if result is not None:
                return result
        self.fail("No result by deadline")

    def test_typed_scheduler_uses_native_port_only_in_cyclic_steps(self):
        scheduler = CyclicSdoScheduler(self.master, {})
        self.addCleanup(scheduler.cancel_all)

        def transaction():
            yield sdo_call(self.master.sdo.write_uint16, 0, 0x6083, 0, 0x9021)
            return (yield sdo_call(self.master.sdo.read_uint16, 0, 0x6083, 0))

        reply = scheduler.submit(transaction())
        for _ in range(10):
            scheduler.advance(next_pdo=self.now + .01)
            self.now += .01
        self.assertEqual(reply.poll(), 0x9021)
        self.assertEqual(self.peer.frames, [(0, p) for p in (1, 2, 3, 4)] * 2)
        self.assertEqual(self.peer.sent[0],
                         bytes.fromhex("0a00 0000 00 03 0020 2b 8360 00 2190 0000"))
        self.assertEqual(self.peer.sent[1],
                         bytes.fromhex("0a00 0000 00 03 0020 40 8360 00 0000 0000"))

    def test_expedited_normal_segmented_and_padded_final_fragments(self):
        for capacity, sizes in ((64, (1, 2, 3, 4, 5, 48, 49, 103, 104, 238, 512)),
                                (600, (238, 512))):
            self.peer.capacity = capacity
            for size in sizes:
                with self.subTest(capacity=capacity, size=size):
                    value = bytes(i % 251 for i in range(size))
                    write = self.start(size, value)
                    self.assertEqual(write.timeout, 1. if size > capacity - 16 else .5)
                    self.assertEqual(self.finish(write), b"")
                    self.assertEqual(self.peer.values[ADDRESS], value)
                    self.assertEqual(self.finish(self.start(size)), value)
                    self.assertTrue(all(len(p) <= capacity for p in self.peer.sent))
                    self.peer.sent.clear()

    def test_abort_is_terminal_including_timeout_abort(self):
        for code, failure in ((0x06020000, SdoObjectNotFoundException),
                              (0x05040000, CommunicationTimeoutException),
                              (0x08000000, DeviceRejectedException)):
            self.peer.abort = code
            transfer = self.start()
            with self.assertRaises(failure):
                self.finish(transfer)
            self.assertEqual(transfer.attempts, 1)
        self.assertEqual(len(self.peer.sent), 3)

    def test_unknown_address_and_emergency_are_not_the_sdo_response(self):
        self.peer.inbox.extend((response(1, bytes(7), 0x1000),
                                response(0x43, b"\xff\x60\x00" + bytes(4))))
        self.assertEqual(self.finish(self.start()), VALUE)
        self.assertEqual(len(self.master.emergency_messages), 1)
        self.assertEqual(len(self.peer.sent), 1)

    def test_missing_frame_does_not_repeat_write_or_block_other_slave(self):
        transfer = self.start(payload=VALUE)
        self.tick(transfer)
        self.tick(transfer)
        self.peer.pending = None
        late = self.peer.inbox.pop()
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(transfer)
        self.assertEqual(len(self.peer.sent), 1)
        self.assertEqual(self.finish(self.start(slave=1)), VALUE)
        self.peer.inbox.append(late)
        self.assertEqual(self.finish(self.start()), VALUE)
        self.assertEqual(len(self.peer.sent), 3)

    def test_cancelled_read_late_same_od_reply_is_drained_before_next_send(self):
        old = self.start()
        self.tick(old)
        self.tick(old)
        late = self.peer.inbox.pop()
        old.cancel()
        self.peer.values[ADDRESS] = bytes(4)
        new = self.start()
        for _ in range(4):
            self.tick(new)
        self.assertEqual(len(self.peer.sent), 1)
        self.peer.inbox.append(late)
        self.assertEqual(self.finish(new), bytes(4))
        self.assertEqual(len(self.peer.sent), 2)

    def test_cancel_after_read_frame_cached_does_not_quarantine_next_sdo(self):
        old = self.start()
        for _ in range(4):
            self.tick(old)
        old.cancel()
        self.peer.values[ADDRESS] = bytes(4)
        self.assertEqual(self.finish(self.start()), bytes(4))

    def test_cancel_during_sm1_read_does_not_lose_next_pdo_cached_reply(self):
        old = self.start()
        for _ in range(4):
            self.tick(old)
        in_flight, self.peer.pending = self.peer.pending, None
        old.cancel()
        # SM1 has already been consumed. Only the next PDO receive caches
        # the frame that proves the old reply can now be forgotten.
        self.peer.pending = in_flight
        self.mailbox.after_processdata()
        self.peer.values[ADDRESS] = bytes(4)
        self.assertEqual(self.finish(self.start()), bytes(4))

    def test_cancellation_without_a_reply_never_reuses_same_slave_data(self):
        old = self.start()
        self.tick(old)
        self.tick(old)
        self.peer.inbox.clear()
        old.cancel()
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(self.start())
        self.assertEqual(len(self.peer.sent), 1)
        self.assertEqual(self.finish(self.start(slave=1)), VALUE)

    def test_wrong_segment_toggle_cannot_complete_transfer(self):
        self.peer.values[ADDRESS] = bytes(50)
        transfer = self.start(50)
        for _ in range(6):
            self.tick(transfer)
        self.assertEqual(self.peer.sent[-1][8], 0x60)
        frame = bytearray(self.peer.inbox[0])
        frame[8] ^= 0x10
        self.peer.inbox[0] = bytes(frame)
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(transfer)
        self.assertEqual(transfer.buffer, b"")

    def test_wkc_retry_for_reads_but_no_repeated_writes(self):
        read = self.start()
        self.tick(read)
        self.peer.pending = (0, bytes(2))
        self.assertEqual(self.finish(read), VALUE)
        self.assertEqual(read.attempts, 2)
        write = self.start(payload=VALUE)
        self.tick(write)
        self.tick(write)
        self.peer.pending = (0, VALUE)
        with self.assertRaises(CommunicationException):
            self.tick(write)
        self.assertEqual(write.attempts, 1)
        self.assertEqual(len(self.peer.sent), 2)

    def test_session_reset_invalidates_pending_frame(self):
        transfer = self.start()
        self.tick(transfer)
        self.mailbox.reset()
        self.assertIsNone(self.peer.pending)
        with self.assertRaises(CommunicationException):
            self.mailbox.poll(transfer.token)

    def test_sm0_busy_and_silent_sm1_do_not_retransmit(self):
        self.peer.busy = 3
        transfer = self.start()
        for _ in range(5):
            self.tick(transfer)
        self.peer.inbox.clear()
        with self.assertRaises(CommunicationTimeoutException):
            self.finish(transfer)
        self.assertEqual(len(self.peer.sent), 1)
        self.assertEqual(self.peer.frames[:5], [(0, 1)] * 4 + [(0, 2)])
