"""Two local clients exercising the normal Motion Server loop, no physical bus."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference_clients" / "python"))
from motion_server_reference_client import MotionServerClient


def run_mock_server():
    from configuration import ConfigurationSource
    from device.io_link.iodd_catalog import IoddDeviceInfo, IoddProcessDataInfo, IoddVariableInfo
    from device.virtual_cpx_ap_i_ec.device import VirtualCpxApDevice
    from ethercat.mock_mailbox import MockMailbox
    from motion_server.application import MotionServerApplication
    import motion_server.server as server

    server.MOTION_SERVER_BIND_HOST = "127.0.0.1"
    app = MotionServerApplication.from_source(ConfigurationSource(project_root=Path.cwd()))
    assert app.config.ethercat.backend.value == "mock" and app.config.axis_count == 6
    poll = MockMailbox.poll
    delayed = {}

    def inject(self, token):
        req = token.request
        if req.reading and req.slave == 0 and token.data is not None:
            if req.index in (0x6083, 0x6084) and req.index not in delayed:
                delayed[req.index] = (token, time.monotonic())
                Path(str(req.index)).touch()
            if req.index in delayed:
                first, started = delayed[req.index]
                if token is first and (req.index == 0x6084 or time.monotonic() - started < .25):
                    return None
        return poll(self, token)

    # Only the test device supplies parameter values. The CPX gateway and both
    # SDO buffers use the server's normal handlers and virtual OD.
    device = IoddDeviceInfo(
        "sample", Path("sample.xml"), 1, 2, "Test", "Test",
        (IoddProcessDataInfo("sample", 8, 8),),
        (IoddVariableInfo("test", 16, "rw", "uint16", 16, "Test"),),
    )
    values = {}

    def gateway(handler, request):
        key = "ap" if "parameter_id" in request else "iol"
        if request["direction"] == 1:
            values[key] = request["data"]
        return {"status": 0, "data": values.get(key, b"")}

    with (
        patch.object(MockMailbox, "poll", inject),
        patch("device.cpx_ap_i_ec.io_config.iodd_device_info", return_value=device),
        patch.object(VirtualCpxApDevice, "_gateway_response", staticmethod(gateway)),
    ):
        app.run()


class Observer(MotionServerClient):
    def __init__(self, port):
        super().__init__("127.0.0.1", port)
        self.beats = []
        self.feedback = []
        self.responses = Counter()

    def _route_message(self, message):
        if message["type"] == "system/heartbeat":
            self.beats.append(time.monotonic())
        elif message["type"] == "system/feedback":
            self.feedback.append(message)
        elif "request_id" in message:
            self.responses[message["request_id"]] += 1
        super()._route_message(message)


class MockSdoTcpTest(unittest.TestCase):
    def test_sdo_delay_and_timeout_keep_two_sessions_and_authority(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
            probe.close()
            root = Path(tmp)
            bus = ",".join(f"{i}:axis:cmmt-as" for i in range(6))
            presets = ",".join(f"{i}:linear_mm" for i in range(6))
            (root / ".env").write_text(f"""MOTION_SERVER_BACKEND=mock
MOTION_SERVER_PORT={port}
MOTION_SERVER_BUS={bus},6:io:cpx_ap_i_ec:io0
MOTION_SERVER_IO_io0_MODULES=1:iol:4
MOTION_SERVER_IO_io0_IOL_PORTS=1:sample
MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS={presets}
MOTION_SERVER_MODE=basic
MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_ENABLED=0
PYSOEM_CYCLE_TIME=0.01
PYSOEM_DC_ENABLED=0
MOTION_SERVER_HEARTBEAT_PERIOD=0.05
MOTION_SERVER_HEARTBEAT_TIMEOUT=0.2
""", encoding="utf-8")
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("MOTION_SERVER_", "PYSOEM_", "MOCK_", "AXIS_"))}
            env["PYTHONPATH"] = str(ROOT)
            program = "from tests.test_td058_mock_tcp import run_mock_server; run_mock_server()"
            with (root / "server.log").open("w+", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", "-u", "-c", program],
                    cwd=tmp, env=env, stdout=log, stderr=subprocess.STDOUT,
                )
                clients = [Observer(port), Observer(port)]
                try:
                    for client in clients:
                        client.start()
                        self.assertTrue(client.wait_connected(10))
                    self.check_sessions(root, *clients)
                except Exception:
                    log.seek(0)
                    print(log.read())
                    raise
                finally:
                    for client in clients:
                        client.stop()
                    process.terminate()
                    process.wait(timeout=5)

    def check_sessions(self, root, control, observer):
        clients = [control, observer]
        sockets = [c._socket for c in clients]

        def request(client, cmd, **args):
            reply = client.request({"cmd": cmd, **args})
            self.assertEqual(reply["result"], "success", reply)
            return reply.get("data", {})

        request(control, "system/authority/request")
        request(control, "system/axis/profile", axis=4, profile_velocity=50.0,
                profile_acceleration=100.0, profile_deceleration=100.0)
        settings = request(observer, "system/axis/param_read", axis=4,
                           index=0x6081, subindex=0, data_type="uint32")
        # linear_mm uses exponent 3 for velocity and 6 for position.
        self.assertEqual(settings["value"], 50)
        for gateway, address, value in (
            ("ap", dict(parameter_id=246), 42),
            ("iol", dict(port=1, index=16, subindex=0), 43),
        ):
            fields = dict(io="io0", module=1, data_type="uint16", **address)
            for action, args in (("write", {"value": value}), ("read", {})):
                cmd = f"system/io/{gateway}/param_{action}"
                started = time.monotonic()
                data = request(control, cmd, **fields, **args)
                elapsed = time.monotonic() - started
                print(f"{cmd} round trip {elapsed * 1000:.1f} ms")
                self.assertLess(elapsed, 3.0)  # IO Control Panel's default request timeout.
                if action == "read":
                    self.assertEqual(data["value"], value)
        for axis, index, kind, value in (
            (1, 0x6098, "int8", 35), (2, 0x6068, "uint16", 321),
            (3, 0x6083, "uint32", 81000),
        ):
            fields = dict(axis=axis, index=index, subindex=0, data_type=kind)
            request(control, "system/axis/param_write", value=value, **fields)
            self.assertEqual(request(observer, "system/axis/param_read", **fields)["value"], value)

        for index in (0x6083, 0x6084):
            msg = dict(cmd="system/axis/param_read", axis=0, index=index, subindex=0,
                       data_type="uint32")
            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(control.request, msg)
                end = time.monotonic() + 2
                while not (root / str(index)).exists():
                    self.assertLess(time.monotonic(), end)
                    time.sleep(.005)
                counts = [(len(c.beats), len(c.feedback)) for c in clients]
                status = request(observer, "system/axis/status", axis=5)
                self.assertFalse(status["command_authority"]["available"])
                self.assertFalse(pending.done())
                reply = pending.result(timeout=2)
                if index == 0x6083:
                    self.assertEqual(reply["result"], "success", reply)
                else:
                    self.assertEqual(reply["failure"]["code"], "TIMEOUT", reply)
                    self.assertEqual(reply["failure"]["details"]["operation"], "sdo_read")
                    request(control, **msg)  # Same OD can be read after cleanup.
                for client, (beats, feedback) in zip(clients, counts):
                    self.assertGreaterEqual(len(client.beats) - beats, 2)
                    self.assertGreater(len(client.feedback), feedback)
                    self.assertTrue(all(f["process_data_valid"] and len(f["statuswords"]) == 6
                                        for f in client.feedback[feedback:]))
            self.assertTrue(request(control, "system/axis/status", axis=0)
                            ["command_authority"]["owned_by_this_client"])
        for name, c, sock in zip(("control", "observer"), clients, sockets):
            self.assertIs(c._socket, sock)
            self.assertTrue(c.is_connected)
            self.assertEqual(set(c.responses.values()), {1})
            max_gap = max(b - a for a, b in zip(c.beats, c.beats[1:]))
            print(f"{name} heartbeat max gap {max_gap * 1000:.1f} ms")
            self.assertLess(max_gap, .2)
