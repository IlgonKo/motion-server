"""Optional native integration test, only in an isolated Linux Docker network.

Use the private veth pair in packaging/pysoem/README.md. No host interface,
external EtherCAT device or running server is used.
"""

import multiprocessing
import socket
from struct import pack, pack_into, unpack_from
import time
from types import SimpleNamespace

import pysoem

from ethercat.pysoem_mailbox import PysoemMailbox
from ethercat.sdo_transfer import SdoRequest, SdoTransfer
from motion_server.failure import CommunicationTimeoutException
from tests.td058_mailbox_peer import MailboxPeer


def test_eeprom():
    eeprom = bytearray(128)
    pack_into("<HHHH", eeprom, 0x30, 0x1000, 64, 0x1100, 64)
    # Four SyncManagers, a single 16-bit input PDO and a 16-bit output PDO.
    eeprom += pack("<HH", 41, 16)
    for sm, flags in enumerate((0x26, 0x22, 0x24, 0x20)):
        eeprom += pack("<HHBBBB", 0x1000 + sm * 256, 64 if sm < 2 else 2,
                       flags, 0, 1, sm + 1)
    for section, pdo, sm, obj in ((50, 0x1A00, 3, 0x6000), (51, 0x1600, 2, 0x7000)):
        eeprom += pack("<HHHBBI", section, 8, pdo, 1, sm, 0)
        eeprom += pack("<HBBBBH", obj, 1, 0, 6, 16, 0)
    return eeprom + b"\xff" * 16


def peer_loop(ready):
    peer = MailboxPeer()
    registers = bytearray(0x10000)
    registers[0x130] = 1
    eeprom = test_eeprom()
    delay = dropped = 0
    hold_until = 0.0
    transfer = None
    delayed = set()
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x88A4)) as link:
        link.bind(("t58peer", 0))
        ready.set()
        while True:
            frame = bytearray(link.recv(2048))
            command, _, _, reg, length = unpack_from("<BBHHH", frame, 16)
            length &= 0x7FF
            data = frame[26:26 + length]
            wkc = 1
            if command in (2, 5, 8):
                registers[reg:reg + length] = data
                if reg == 0x120:
                    registers[0x130] = data[0] & 15
                elif reg == 0x502 and len(data) >= 4:
                    start = unpack_from("<H", data, 2)[0] * 2
                    registers[0x502:0x504] = bytes(2)
                    registers[0x508:0x50C] = eeprom[start:start + 4].ljust(4, b"\xff")
                elif reg == 0x1000:
                    peer.receive(bytes(data))
                    cmd = data[8]
                    if cmd in (0x40, 0x21):
                        transfer = (cmd, unpack_from("<H", data, 9)[0])
                    # Hold a middle upload segment, then a final download ACK.
                    # The write is already committed when its ACK is held.
                    if (transfer == (0x40, 0x3003) and cmd == 0x70
                            or transfer == (0x21, 0x3004) and cmd < 0x20 and cmd & 1):
                        if transfer not in delayed:
                            delayed.add(transfer)
                            hold_until = time.monotonic() + 1.15
                    if data[8] == 0x23 and data[9:11] == b"\x01\x30":
                        delay = 8
                    if data[8] == 0x23 and data[9:11] == b"\x02\x30":
                        # The device processed the write, but the returning
                        # FPWR datagram is lost. Leave the CoE ACK in SM1.
                        dropped += 1
                        assert dropped == 1
                        continue
            elif command in (1, 4, 7):
                ready_now = peer.inbox and not delay and time.monotonic() >= hold_until
                registers[0x80D] = 8 if ready_now else 0
                if reg == 0x80D and delay:
                    delay -= 1
                if reg == 0x1100:
                    registers[reg:reg + length] = peer.inbox.pop(0).ljust(length, b"\0")
                frame[26:26 + length] = registers[reg:reg + length]
            elif command == 12:  # LRW
                wkc = 3
            pack_into("<H", frame, 26 + length, wkc)
            link.send(frame)


def main():
    if {name for _, name in socket.if_nameindex()} != {"lo", "t58master", "t58peer"}:
        raise RuntimeError("Only the isolated TD-058 veth network is allowed")
    ready = multiprocessing.Event()
    peer = multiprocessing.Process(target=peer_loop, args=(ready,), daemon=True)
    peer.start()
    assert ready.wait(3)
    port = pysoem.Master()
    port.open("t58master")
    try:
        assert port.config_init() == 1
        assert port._mbx_sizes(0) == (64, 64)
        assert port.config_map() == 4
        assert port.expected_wkc == 3
        master = SimpleNamespace(_master=port, _require_connected=lambda: None,
                                 emergency_messages=[])
        mailbox = PysoemMailbox(master)
        cycles = 0
        def run(request):
            nonlocal cycles
            transfer = SdoTransfer(mailbox, request, time.monotonic())
            while True:
                port.send_processdata()
                assert port.receive_processdata(10000) == 3
                cycles += 1
                result = transfer.advance(float("inf"))
                if result is not None:
                    return result
                # No PDO receive since send. Poll must not read the socket.
                assert port._mbx_poll() is None
                time.sleep(.002)

        for size in (1, 2, 4, 48, 49, 238, 512):
            value = bytes(i % 256 for i in range(size))
            assert run(SdoRequest(0, 0x3000, 1, size, value)) == b""
            assert run(SdoRequest(0, 0x3000, 1, size)) == value
        print(f"Seven read/write sizes passed, PDO cycles={cycles}, WKC=3")
        start = cycles
        assert run(SdoRequest(0, 0x3001, 1, 4, b"slow")) == b""
        assert cycles - start >= 13
        before = time.monotonic()
        start = cycles
        try:
            run(SdoRequest(0, 0x3002, 1, 4, b"lost"))
        except CommunicationTimeoutException:
            assert time.monotonic() - before >= .5 and cycles - start > 10
        else:
            raise AssertionError("Missing FPWR frame was reported as success")
        print(f"No retransmission during lost frame, PDO cycles={cycles-start}")
        assert run(SdoRequest(0, 0x3002, 1, 4)) == b"lost"
        value = bytes(i % 251 for i in range(512))
        assert run(SdoRequest(0, 0x3003, 1, 512, value)) == b""
        for request in (SdoRequest(0, 0x3003, 1, 512),
                        SdoRequest(0, 0x3004, 1, 512, value)):
            start = cycles
            before = time.monotonic()
            try:
                run(request)
            except CommunicationTimeoutException:
                assert time.monotonic() - before >= 1 and cycles - start > 10
            else:
                raise AssertionError("A delayed segment completed after the deadline")
            # The next upload must discard the old segment or ACK first.
            assert run(SdoRequest(0, request.index, 1, 512)) == value
            print(f"Segment timeout and late reply discarded: {request.index:#06x}")
        print(f"Native cyclic CoE round trips passed, PDO cycles={cycles}, WKC=3")
    finally:
        port.close()
        peer.terminate()
        peer.join(2)


if __name__ == "__main__":
    main()
