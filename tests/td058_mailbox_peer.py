"""Small test peer for one CoE slave. Independent of the master codec."""

from struct import pack, unpack_from


def response(command, body, service=0x3000):
    return pack("<HHBBHB", len(body) + 3, 0, 0, 3, service, command) + body


class MailboxPeer:
    def __init__(self, capacity=64):
        self.capacity = capacity
        self.values = {}
        self.sent = []
        self.frames = []
        self.inbox = []
        self.upload = None
        self.download = None
        self.abort = None
        self.busy = 0
        self.pending = None

    def _mbx_sizes(self, slave):
        return self.capacity, self.capacity

    def _mbx_send(self, slave, phase, data):
        assert self.pending is None
        self.frames.append((slave, phase))
        if phase == 1:
            result = bytes((8 if self.busy else 0, 0))
            self.busy = max(0, self.busy - 1)
        if phase == 2:
            self.receive(data)
            result = data
        if phase == 3:
            result = bytes((8 if self.inbox else 0, 0))
        if phase == 4:
            result = self.inbox.pop(0)
        self.pending = (1, result)

    def _mbx_poll(self):
        result, self.pending = self.pending, None
        return result

    def _mbx_discard(self):
        self.pending = None

    def receive(self, packet):
        length, address, channel, kind, service, cmd = unpack_from("<HHBBHB", packet)
        assert (address, channel, kind & 15, service) == (0, 0, 3, 0x2000)
        data = packet[9:length + 6]
        assert len(data) == length - 3
        self.sent.append(packet[:length + 6])
        if self.abort is not None:
            reply = response(0x80, data[:3] + pack("<I", self.abort))
        elif cmd == 0x40:
            value = self.values[data[:3]]
            if 1 <= len(value) <= 4:
                code = {1: 0x4F, 2: 0x4B, 3: 0x47, 4: 0x43}[len(value)]
                reply = response(code, data[:3] + value.ljust(4, b"\0"))
            else:
                take = self.capacity - 16
                reply = response(0x41, data[:3] + pack("<I", len(value)) + value[:take])
                self.upload = value[take:]
                self.toggle = 0
        elif cmd in (0x60, 0x70):
            assert cmd == 0x60 + self.toggle
            take = self.capacity - 9
            chunk, self.upload = self.upload[:take], self.upload[take:]
            last = int(not self.upload)
            code = self.toggle + last + 2 * max(0, 7 - len(chunk))
            reply = response(code, chunk.ljust(7, b"\0"))
            self.toggle ^= 16
        elif cmd in (0x2F, 0x2B, 0x27, 0x23):
            self.values[data[:3]] = data[3:7 - ((cmd >> 2) & 3)]
            reply = response(0x60, data[:3] + bytes(4))
        elif cmd == 0x21:
            self.key = data[:3]
            self.length = unpack_from("<I", data, 3)[0]
            self.download = data[7:]
            if len(self.download) == self.length:
                self.values[self.key] = self.download
            self.toggle = 0
            reply = response(0x60, self.key + bytes(4))
        else:
            assert cmd & 0xF0 == self.toggle
            self.download += data[:len(data) - ((cmd >> 1) & 7)]
            if cmd & 1:
                assert len(self.download) == self.length
                self.values[self.key] = self.download
            reply = response(0x20 + self.toggle, bytes(7))
            self.toggle ^= 16
        self.inbox.append(reply)
