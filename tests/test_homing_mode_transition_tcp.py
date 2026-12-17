"""Homing mode delay over real TCP; isolated mock server, no physical EtherCAT."""
import concurrent.futures
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from motion_server.api.schema_loader import api_contracts

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference_clients/python"))
from motion_server_reference_client import MotionServerClient


SERVER_CODE = """
import sys, time
from pathlib import Path
from configuration import ConfigurationSource
from ethercat.mock_master import MockMaster
from motion_server.application import MotionServerApplication

folder = Path(sys.argv[1])
receive = MockMaster.receive_processdata
def delayed_feedback(self):
    result = receive(self)
    for slave in self.slaves:
        if slave.rxpdo.mode_of_operation == 6:
            if not hasattr(self, '_test_home_ready_at'):
                self._test_home_ready_at = time.monotonic() + .8
                (folder / 'waiting').touch()
            if time.monotonic() < self._test_home_ready_at:
                slave.txpdo.mode_of_operation_display = 3
                if slave.rxpdo.controlword & 0x10:
                    (folder / 'premature-start').touch()
    return result
MockMaster.receive_processdata = delayed_feedback
MotionServerApplication.from_source(ConfigurationSource(project_root=folder), argv=[]).run()
"""


class HomingModeTransitionTcpTest(unittest.TestCase):
    def run_case(self, stop_during_wait):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            (folder / ".env").write_text(f"""MOTION_SERVER_BACKEND=mock
MOTION_SERVER_MODE=basic
MOTION_SERVER_PORT={port}
MOTION_SERVER_BUS=0:axis:cmmt-as
MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS=0:linear_mm
PYSOEM_CYCLE_TIME=0.002
PYSOEM_DC_ENABLED=0
""")
            env = {k: v for k, v in os.environ.items() if not k.startswith(
                ("MOTION_SERVER_", "PYSOEM_", "MOCK_", "AXIS_"))}
            env["PYTHONPATH"] = str(ROOT)
            with (folder / "server.log").open("w+", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", "-u", "-c", SERVER_CODE, str(folder)],
                    cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT)
                client = MotionServerClient("127.0.0.1", port, request_timeout=4)
                observer = MotionServerClient("127.0.0.1", port, request_timeout=3)
                try:
                    client.start()
                    observer.start()
                    self.assertTrue(client.wait_connected(10))
                    self.assertTrue(observer.wait_connected(10))
                    def request(command, **args):
                        response = client.request({"cmd": command, **args})
                        self.assertEqual(response["result"], "success", response)
                        return response.get("data", {})
                    self.assertTrue(request("system/server/status")["initialized"])
                    request("system/authority/request")
                    request("system/axis/enable", axis=0)
                    time.sleep(.14)
                    request("system/axis/mode", axis=0, mode="pv")
                    time.sleep(.14)
                    with concurrent.futures.ThreadPoolExecutor(1) as executor:
                        pending = executor.submit(client.request, {
                            "cmd": "system/axis/home", "axis": 0})
                        deadline = time.monotonic() + 3
                        while not (folder / "waiting").exists() and time.monotonic() < deadline:
                            time.sleep(.005)
                        self.assertTrue((folder / "waiting").exists(), pending.result() if pending.done() else "Home is still pending")
                        self.assertFalse(pending.done())
                        response = observer.request({"cmd": "system/server/status"})
                        self.assertEqual(response["result"], "success", response)
                        self.assertFalse(pending.done(), "status blocked behind Home")
                        axis_status = observer.request({"cmd": "system/axis/status", "axis": 0})
                        self.assertEqual(axis_status["data"]["homing"]["state"], "starting")
                        self.assertFalse(axis_status["data"]["motion_idle"])
                        api_contracts().response_validator("system/axis/status").validate(axis_status)
                        # Discard queued feedback and require a fresh message during the wait.
                        while True:
                            try:
                                observer.get_feedback(timeout=0)
                            except queue.Empty:
                                break
                        feedback = observer.get_feedback(timeout=.3)
                        self.assertEqual(feedback["type"], "system/feedback")
                        self.assertEqual(feedback["motion_idle"], [False])
                        self.assertFalse(pending.done(), "feedback blocked behind Home")
                        if stop_during_wait:
                            request("system/axis/stop", axis=0)
                        else:
                            duplicate = client.request({"cmd": "system/axis/home", "axis": 0})
                            self.assertEqual(duplicate["result"], "fail")
                            self.assertEqual(duplicate["failure"]["code"], "OPERATION_CONFLICT")
                        response = pending.result(timeout=3)
                        self.assertTrue(response["request_id"].startswith("python-"))
                        api_contracts().response_validator("system/axis/home").validate(response)
                        self.assertEqual(response["result"], "fail" if stop_during_wait else "success")
                        if stop_during_wait:
                            time.sleep(.85)
                            status = request("system/axis/status", axis=0)
                            self.assertEqual(status["homing"]["state"], "stopped")
                            self.assertEqual(status["motion_mode"], "pv")
                        else:
                            self.assertEqual(response["data"]["homing"]["state"], "running")
                    self.assertFalse((folder / "premature-start").exists())
                    self.assertTrue(request("system/server/status")["initialized"])
                finally:
                    client.stop()
                    observer.stop()
                    process.terminate()
                    process.wait(timeout=5)
                    log.flush()
                    log.seek(0)
                    output = log.read()
                    if sys.exc_info()[0] is not None:
                        print(output)
                self.assertNotIn("Traceback", output)

    def test_delayed_home_keeps_status_feedback_and_heartbeat_responsive(self):
        self.run_case(False)

    def test_stop_during_pending_home_prevents_late_start(self):
        self.run_case(True)


if __name__ == "__main__":
    unittest.main()
