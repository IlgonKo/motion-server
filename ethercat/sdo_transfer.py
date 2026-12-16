"""One cyclic SDO transfer. The transport owns frame IDs and mailbox I/O."""

from dataclasses import dataclass
from enum import Enum
import time

from motion_server.failure import CommunicationException, CommunicationTimeoutException


QUEUE_TIMEOUT = 1.0
SINGLE_TIMEOUT = 0.5
SEGMENTED_TIMEOUT = 1.0
READ_ATTEMPTS = 3
RETRY_DELAY = 0.020
GUARD_RATIO = 0.10


class Phase(Enum):
    # Wire adapter ABI in packaging/pysoem/motion_mailbox.h.
    CHECK_OUT = 1
    SEND = 2
    CHECK_IN = 3
    RECEIVE = 4


@dataclass(frozen=True)
class SdoRequest:
    slave: int
    index: int
    subindex: int
    size: int
    payload: bytes | None = None

    @property
    def reading(self):
        return self.payload is None


@dataclass(frozen=True)
class Reply:
    ready: bool = True
    data: bytes = b""
    last: bool = True
    abort: Exception | None = None


class SdoTransfer:
    """Progress at most one outstanding mailbox frame without blocking."""

    def __init__(self, mailbox, request, queued_at, before_send=None):
        self.mailbox = mailbox
        self.request = request
        self.before_send = before_send
        self.timeout = SEGMENTED_TIMEOUT if mailbox.segmented(request) else SINGLE_TIMEOUT
        self.queued_at = queued_at
        self.deadline = None
        self.attempts = 1
        self.resume_at = 0.0
        self.token = None
        self.phase = Phase.CHECK_OUT
        self.waiting = False
        self.buffer = bytearray()

    def cancel(self):
        if self.token is not None:
            self.mailbox.discard(self.token)
            self.token = None
        self.buffer.clear()
        self.waiting = False

    def check_deadline(self, now):
        if self.deadline is None:
            if now >= self.queued_at + QUEUE_TIMEOUT:
                raise CommunicationTimeoutException("sdo_queue", QUEUE_TIMEOUT)
            return
        if now >= self.deadline:
            self.cancel()
            operation = "sdo_read" if self.request.reading else "sdo_write"
            raise CommunicationTimeoutException(operation, self.timeout)

    def _receive(self, reply):
        self.waiting = False
        if reply.abort is not None:
            self.cancel()
            raise reply.abort
        if not reply.ready:
            if self.phase == Phase.RECEIVE:
                # An unrelated mailbox message (e.g. EMCY) consumed SM1.
                self.phase = Phase.CHECK_IN
            return None
        if self.phase == Phase.CHECK_OUT:
            self.phase = Phase.SEND
        elif self.phase == Phase.SEND:
            # A successful mailbox write does not acknowledge the CoE operation.
            self.phase = Phase.CHECK_IN
        elif self.phase == Phase.CHECK_IN:
            self.phase = Phase.RECEIVE
        else:
            self.buffer.extend(reply.data)
            if reply.last:
                data = bytes(self.buffer)
                self.cancel()
                return data
            self.phase = Phase.CHECK_OUT
        return None

    def advance(self, send_before):
        """Return bytes on completion (including b'' for a write), None while pending."""
        now = time.monotonic()
        self.check_deadline(now)
        if now < self.resume_at or now >= send_before:
            return None
        if self.waiting:
            try:
                reply = self.mailbox.poll(self.token)
            except CommunicationException as error:
                return self._retry_read(error)
            self.check_deadline(time.monotonic())
            if reply is None:
                return None
            # A received Abort is final, even when mapped to a timeout error.
            result = self._receive(reply)
            if result is not None:
                return result
        if self.phase == Phase.SEND and self.before_send is not None:
            self.before_send()
        now = time.monotonic()
        self.check_deadline(now)
        if now >= send_before:
            return None
        if self.deadline is None:
            # Planning and cycles deferred by the PDO guard still count as
            # queue time. Only the first mailbox attempt starts this clock.
            self.deadline = now + self.timeout
        try:
            if self.token is None:
                self.token = self.mailbox.begin(self.request)
            self.mailbox.send(self.token, self.phase)
            self.waiting = True
        except CommunicationException as error:
            return self._retry_read(error)
        return None

    def _retry_read(self, error):
        self.cancel()
        now = time.monotonic()
        self.check_deadline(now)
        if not self.request.reading or self.attempts >= READ_ATTEMPTS:
            raise error
        self.attempts += 1
        self.phase = Phase.CHECK_OUT
        self.resume_at = now + RETRY_DELAY
