"""Release may send Stop before a delayed Start response; no Tk display required."""
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference_clients/python"))
from examples.pick_place.jog import run_held_jog
from tests.test_reference_python_client import JsonLineServer, send_message
from motion_server_reference_client import MotionServerClient


class JogGuiReleaseTest(unittest.TestCase):
    def test_release_while_start_response_pending_sends_stop_in_order(self):
        received = []
        start_received = threading.Event()
        stop_received = threading.Event()
        def handler(connection, message):
            received.append(message["cmd"])
            if message["cmd"].endswith("jog_start"):
                start_received.set()
                if not stop_received.wait(1):
                    return
            else:
                stop_received.set()
            send_message(connection, {"type": message["cmd"], "result": "success",
                                      "request_id": message["request_id"], "data": {}})
        server = JsonLineServer(handler).start()
        self.addCleanup(server.stop)
        client = MotionServerClient("127.0.0.1", server.port, request_timeout=1)
        client.start()
        self.addCleanup(client.stop)
        self.assertTrue(client.wait_connected(2))
        release = threading.Event()
        errors = []
        def run():
            try:
                run_held_jog(client, 0, "positive", "slow", release, Mock(), Mock())
            except Exception as error:
                errors.append(error)
        worker = threading.Thread(target=run)
        worker.start()
        self.assertTrue(start_received.wait(1))
        release.set()
        self.assertTrue(stop_received.wait(.2), "Stop incorrectly waited for Start's response")
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(errors, errors)
        self.assertEqual(received, ["system/axis/jog_start", "system/axis/jog_stop"])


if __name__ == "__main__":
    unittest.main()
