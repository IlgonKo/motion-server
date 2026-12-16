"""CoE SDO request/response codec. No socket access or PDO scheduling here."""

from dataclasses import dataclass
from struct import pack, unpack_from

from ethercat.sdo_transfer import Reply, SdoRequest
from motion_server.failure import (
    CommunicationException,
    CommunicationTimeoutException,
    DeviceRejectedException,
    SdoObjectNotFoundException,
)

# Six mailbox bytes, two CoE bytes and either eight initiate bytes or
# a single segment command byte. The native port supplies the mailbox counter.
INIT_HEADER = 16
SEGMENT_HEADER = 9
COE = 3
SDO_REQUEST = 0x2000
SDO_RESPONSE = 0x3000
EMERGENCY = 0x1000


def sdo_abort(operation, index, subindex, code):
    if code in (0x06020000, 0x06090011):
        return SdoObjectNotFoundException(index, subindex)
    if code == 0x05040000:
        return CommunicationTimeoutException(operation)
    return DeviceRejectedException(operation, device_code=code)


def _request(command, body):
    return pack("<HHBBHB", 3 + len(body), 0, 0, COE, SDO_REQUEST, command) + body


def unpack_mailbox(frame):
    if len(frame) < 6:
        raise CommunicationException("sdo_mailbox_header")
    length, _, _, kind = unpack_from("<HHBB", frame)
    if length + 6 > len(frame) or length < 3:
        raise CommunicationException("sdo_mailbox_length")
    if kind & 0x0F != COE:
        raise CommunicationException("sdo_mailbox_type")
    service = unpack_from("<H", frame, 6)[0] & 0xF000
    return service, frame[8:6 + length]


@dataclass
class CoeExchange:
    request: SdoRequest
    outgoing: int
    segmented: bool = False
    toggle: int = 0
    offset: int = 0
    total: int = 0

    def encode(self):
        req = self.request
        address = pack("<HB", req.index, req.subindex)
        if req.reading:
            command = (0x60 | self.toggle) if self.segmented else 0x40
            return _request(command, address + bytes(4))
        if not self.segmented:
            if 1 <= req.size <= 4:
                command = 0x23 | ((4 - req.size) << 2)
                return _request(command, address + req.payload.ljust(4, b"\0"))
            self.offset = min(req.size, self.outgoing - INIT_HEADER)
            return _request(0x21, address + pack("<I", req.size) + req.payload[:self.offset])
        data = req.payload[self.offset:self.offset + self.outgoing - SEGMENT_HEADER]
        self.offset += len(data)
        last = self.offset == req.size
        unused = max(0, 7 - len(data))
        return _request(self.toggle | unused << 1 | int(last), data + bytes(unused))

    def matches(self, service, body):
        """Do not attribute other addresses, directions or segments to this SDO."""
        cmd = body[0]
        if service != SDO_RESPONSE and not (service == SDO_REQUEST and cmd == 0x80):
            return False
        if self.segmented and cmd != 0x80:
            kind = 0 if self.request.reading else 0x20
            return (cmd & 0xF0) == (kind | self.toggle)
        if len(body) < 4 or unpack_from("<HB", body, 1) != (
                self.request.index, self.request.subindex):
            return False
        return cmd == 0x80 or (cmd & 0xE0 == 0x40 if self.request.reading else cmd == 0x60)

    def accept(self, body):
        """Consume one matching response, and advance the toggle only on ACK."""
        req = self.request
        cmd = body[0]
        if cmd == 0x80:
            if len(body) != 8:
                raise CommunicationException("sdo_abort_length")
            operation = "sdo_read" if req.reading else "sdo_write"
            return Reply(abort=sdo_abort(operation, req.index, req.subindex,
                                         unpack_from("<I", body, 4)[0]))
        if self.segmented:
            self.toggle ^= 0x10
        if not req.reading:
            self.segmented = True
            return Reply(last=req.size <= 4 or self.offset == req.size)
        if self.segmented:
            return self._upload_segment(cmd, body[1:])
        if len(body) < 8:
            raise CommunicationException("sdo_upload_header")
        if cmd & 2:
            size = 4 - ((cmd >> 2) & 3) if cmd & 1 else min(4, req.size)
            if size > req.size or len(body) != 8:
                raise CommunicationException("sdo_upload_size")
            return Reply(data=body[4:4 + size])
        self.total = unpack_from("<I", body, 4)[0]
        data = body[8:]
        self.offset = len(data)
        if not cmd & 1 or self.offset > self.total or self.total > req.size:
            raise CommunicationException("sdo_upload_size")
        self.segmented = True
        return Reply(data=data, last=self.offset == self.total)

    def _upload_segment(self, cmd, data):
        last = bool(cmd & 1)
        unused = (cmd >> 1) & 7
        if unused:
            if not last or len(data) != 7:
                raise CommunicationException("sdo_segment_padding")
            data = data[:-unused]
        self.offset += len(data)
        if not data or self.offset > self.total or last != (self.offset == self.total):
            raise CommunicationException("sdo_segment_length")
        return Reply(data=data, last=last)
