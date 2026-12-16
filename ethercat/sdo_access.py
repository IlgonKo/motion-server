import struct

from ethercat.sdo_transfer import SdoRequest
from motion_server.failure import DeviceAccessException


class SdoPlan:
    """Resolve one scheduled call through the existing selector and type codecs.

    Planning performs no device I/O. A typed read registers its decoder, while
    a write's return value is released only after the final mailbox reply.
    """

    def __init__(self):
        self.request = None
        self.decode = bytes
        self.result = None

    def _set(self, request):
        if self.request is not None:
            raise RuntimeError("A cyclic step must contain only one raw SDO operation")
        self.request = request

    def read(self, slave, index, subindex, size):
        self._set(SdoRequest(slave, index, subindex, size))
        return self

    def write(self, slave, index, subindex, payload):
        self._set(SdoRequest(slave, index, subindex, len(payload), bytes(payload)))

    def complete(self, data):
        return self.decode(data) if self.request.reading else self.result


class SdoPlanner:
    _sdo_plan = None

    def plan_sdo(self, operation):
        """Resolve the next raw transfer once, inside the single Master loop."""
        plan = SdoPlan()
        self._sdo_plan = plan
        try:
            result = operation()
        finally:
            self._sdo_plan = None
        if plan.request is not None and plan.request.reading:
            if result is not plan:
                raise RuntimeError("Consume SDO read results after yielding the request")
        else:
            plan.result = result
        return plan


class SdoAccess:
    """Typed CoE SDO access built on a master's raw SDO transport."""

    _FORMATS = {
        "int8": "<b",
        "uint8": "<B",
        "uint16": "<H",
        "int16": "<h",
        "int32": "<i",
        "uint32": "<I",
        "float32": "<f",
    }

    def __init__(self, transport):
        self.transport = transport

    def write_int8(self, slave_index, index, subindex, value):
        self._write("int8", slave_index, index, subindex, int(value))

    def write_uint8(self, slave_index, index, subindex, value):
        self._write("uint8", slave_index, index, subindex, int(value))

    def write_uint16(self, slave_index, index, subindex, value):
        self._write("uint16", slave_index, index, subindex, int(value))

    def write_int16(self, slave_index, index, subindex, value):
        self._write("int16", slave_index, index, subindex, int(value))

    def write_int32(self, slave_index, index, subindex, value):
        self._write("int32", slave_index, index, subindex, int(value))

    def write_uint32(self, slave_index, index, subindex, value):
        self._write("uint32", slave_index, index, subindex, int(value))

    def write_float32(self, slave_index, index, subindex, value):
        self._write("float32", slave_index, index, subindex, float(value))

    def write_string(self, slave_index, index, subindex, value):
        payload = encode_string_payload(value)
        self.transport.write_sdo(slave_index, index, subindex, payload)

    def read_int8(self, slave_index, index, subindex):
        return self._read("int8", slave_index, index, subindex)

    def read_uint8(self, slave_index, index, subindex):
        return self._read("uint8", slave_index, index, subindex)

    def read_uint16(self, slave_index, index, subindex):
        return self._read("uint16", slave_index, index, subindex)

    def read_int16(self, slave_index, index, subindex):
        return self._read("int16", slave_index, index, subindex)

    def read_int32(self, slave_index, index, subindex):
        return self._read("int32", slave_index, index, subindex)

    def read_uint32(self, slave_index, index, subindex):
        return self._read("uint32", slave_index, index, subindex)

    def read_float32(self, slave_index, index, subindex):
        return self._read("float32", slave_index, index, subindex)

    def read_string(self, slave_index, index, subindex, size):
        payload = self.transport.read_sdo(
            slave_index,
            index,
            subindex,
            int(size),
        )
        if isinstance(payload, SdoPlan):
            payload.decode = decode_string_payload
            return payload
        return decode_string_payload(payload)

    def _write(self, data_type, slave_index, index, subindex, value):
        payload = struct.pack(self._FORMATS[data_type], value)
        self.transport.write_sdo(slave_index, index, subindex, payload)

    def _read(self, data_type, slave_index, index, subindex):
        data_format = self._FORMATS[data_type]
        size = struct.calcsize(data_format)
        payload = self.transport.read_sdo(
            slave_index, index, subindex, size
        )
        if isinstance(payload, SdoPlan):
            payload.decode = lambda data: self._decode(data_format, size, data)
            return payload
        return self._decode(data_format, size, payload)

    @staticmethod
    def _decode(data_format, size, payload):
        if len(payload) < size:
            raise DeviceAccessException(
                operation="sdo_read_short_payload",
            )
        return struct.unpack(data_format, payload[:size])[0]


def encode_string_payload(value):
    return str(value).encode("ascii", errors="replace")


def decode_string_payload(payload):
    return bytes(payload).split(b"\x00", 1)[0].decode(
        "ascii",
        errors="replace",
    )
