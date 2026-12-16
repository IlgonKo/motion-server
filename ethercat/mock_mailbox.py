"""In-memory mailbox for the cyclic SDO path. No EtherCAT wire emulation."""

from dataclasses import dataclass, field

from ethercat.sdo_transfer import Phase, Reply
from motion_server.failure import CommunicationException, MotionServerException


@dataclass
class _Exchange:
    request: object
    response: Reply | None = None
    data: bytes | None = None
    abort: Exception | None = None
    offset: int = 0
    written: bytearray = field(default_factory=bytearray)


class MockMailbox:
    """One isolated exchange per attempt. Discard makes old replies unreachable."""

    def __init__(self, master, segment_size=64):
        self.master = master
        self.segment_size = segment_size
        self._active = None

    def segmented(self, request):
        return request.size > self.segment_size

    def begin(self, request):
        if self._active is not None:
            raise RuntimeError("An SDO exchange is already active")
        self._active = _Exchange(request)
        return self._active

    def discard(self, token):
        if self._active is token:
            self._active = None

    def reset(self):
        self._active = None

    def _validate(self, token):
        if token is not self._active:
            raise CommunicationException("sdo_session_lost")

    def send(self, token, phase):
        self._validate(token)
        if token.response is not None:
            raise RuntimeError("Previous SDO frame has not been received")
        if phase == Phase.SEND:
            # A lost reply can follow a successful device write.
            try:
                self._device_request(token)
            except CommunicationException:
                raise
            except MotionServerException as exc:
                token.abort = exc
        token.response = self._segment_reply(token) if phase == Phase.RECEIVE else Reply()

    def _device_request(self, token):
        req = token.request
        if req.reading:
            if token.data is None:
                token.data = bytes(self.master.read_sdo(req.slave, req.index, req.subindex, req.size))
        else:
            token.written.extend(req.payload[token.offset:token.offset + self.segment_size])
            if len(token.written) == req.size:
                self.master.write_sdo(req.slave, req.index, req.subindex, bytes(token.written))

    def _segment_reply(self, token):
        if token.abort is not None:
            return Reply(abort=token.abort)
        if token.request.reading:
            chunk = token.data[token.offset:token.offset + self.segment_size]
            token.offset += len(chunk)
            return Reply(data=chunk, last=token.offset >= len(token.data))
        token.offset = len(token.written)
        return Reply(last=token.offset == token.request.size)

    def poll(self, token):
        self._validate(token)
        reply, token.response = token.response, None
        return reply
