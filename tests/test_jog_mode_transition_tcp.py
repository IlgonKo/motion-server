"""Two independently stopping Mock axes over TCP; no physical EtherCAT."""
import concurrent.futures
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference_clients/python"))
from motion_server_reference_client import MotionServerClient

SERVER_CODE = """
import sys
from pathlib import Path
from configuration import ConfigurationSource
from motion_server.application import MotionServerApplication
MotionServerApplication.from_source(ConfigurationSource(project_root=Path(sys.argv[1])), argv=[]).run()
"""


class JogModeTransitionTcpTest(unittest.TestCase):
    def test_repeated_pair_stop_keeps_two_clients_and_authority(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            (folder / ".env").write_text(f"""MOTION_SERVER_BACKEND=mock
MOTION_SERVER_MODE=basic
MOTION_SERVER_PORT={port}
MOTION_SERVER_BUS=0:axis:cmmt-as,1:axis:cmmt-as
MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS=0:linear_mm,1:linear_mm
PYSOEM_CYCLE_TIME=0.01
PYSOEM_DC_ENABLED=0
""")
            env = {k: v for k, v in os.environ.items() if not k.startswith(
                ("MOTION_SERVER_", "PYSOEM_", "MOCK_", "AXIS_"))}
            env["PYTHONPATH"] = str(ROOT)
            with (folder / "server.log").open("w+", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", "-u", "-c", SERVER_CODE, str(folder)],
                    cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT)
                owner = MotionServerClient("127.0.0.1", port, request_timeout=3)
                observer = MotionServerClient("127.0.0.1", port, request_timeout=3)
                try:
                    owner.start(); observer.start()
                    self.assertTrue(owner.wait_connected(10))
                    self.assertTrue(observer.wait_connected(10))
                    def request(cmd, **args):
                        response = owner.request(dict(cmd=cmd, **args))
                        self.assertEqual(response["result"], "success", response)
                        return response.get("data", {})
                    request("system/authority/request")
                    owner_id = request("system/authority/status")["owner"]
                    for axis in (0, 1):
                        request("system/axis/profile", axis=axis, profile_velocity=20,
                                profile_acceleration=100, profile_deceleration=50)
                        request("system/axis/enable", axis=axis)
                    stop_times = []
                    # Each normal stop lasts >200 ms; waiting must not starve
                    # 50 ms heartbeats with the unchanged 200 ms ACK deadline.
                    for iteration in range(8):
                        direction = "positive" if iteration % 2 == 0 else "negative"
                        for axis in (0, 1):
                            request("system/axis/jog_start", axis=axis, direction=direction, speed="fast")
                        time.sleep(.25)
                        self.assertEqual(request("system/axes/status")["motion_idle"], [False, False])
                        began = time.monotonic()
                        with concurrent.futures.ThreadPoolExecutor(2) as executor:
                            pending = [executor.submit(owner.request, {
                                "cmd": "system/axis/jog_stop", "axis": axis}) for axis in (0, 1)]
                            queries = 0
                            while not all(f.done() for f in pending):
                                status = observer.request({"cmd": "system/server/status"})
                                self.assertEqual(status["result"], "success", status)
                                self.assertTrue(owner.is_connected)
                                self.assertTrue(observer.is_connected)
                                queries += 1
                                time.sleep(.01)
                            responses = [f.result() for f in pending]
                        stop_times.append(time.monotonic() - began)
                        self.assertGreater(queries, 2)
                        self.assertEqual(len({v["request_id"] for v in responses}), 2)
                        self.assertTrue(all(v["result"] == "success" for v in responses), responses)
                        # Query fresh axis status instead of an older queued feedback.
                        for axis in (0, 1):
                            value = request("system/axis/status", axis=axis)
                            self.assertFalse(value["statusword"] & 256, value)
                            self.assertEqual(value["motion_mode"], "pp", value)
                            self.assertTrue(value["motion_idle"], value)
                        self.assertEqual(request("system/authority/status")["owner"], owner_id)
                    self.assertGreater(min(stop_times), .2)
                    self.assertTrue(owner.is_connected and observer.is_connected)
                    print("Jog TCP: 8 paired stops; min/max completion seconds",
                          round(min(stop_times), 3), round(max(stop_times), 3))
                except Exception:
                    log.flush(); log.seek(0)
                    print(log.read()[-14000:])
                    raise
                finally:
                    owner.stop(); observer.stop()
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
