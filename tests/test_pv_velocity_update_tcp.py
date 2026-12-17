import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from tests.test_jog_mode_transition_tcp import MotionServerClient, ROOT


SERVER_CODE = '''
import sys
from pathlib import Path
from configuration import ConfigurationSource
from motion_server.application import MotionServerApplication

source = ConfigurationSource(project_root=Path(sys.argv[1]))
MotionServerApplication.from_source(source, argv=[]).run()
'''


class PvVelocityUpdateTcpTest(unittest.TestCase):
    def test_six_axis_zero_to_nonzero_update_and_stop_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with socket.socket() as endpoint:
                endpoint.bind(("127.0.0.1", 0))
                port = endpoint.getsockname()[1]
            bus = ",".join(f"{axis}:axis:cmmt-as" for axis in range(6))
            presets = ",".join(f"{axis}:linear_mm" for axis in range(6))
            (folder / ".env").write_text(
                f"MOTION_SERVER_BACKEND=mock\nMOTION_SERVER_PORT={port}\n"
                f"MOTION_SERVER_BUS={bus}\nMOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS={presets}\n"
                "PYSOEM_CYCLE_TIME=0.01\nPYSOEM_DC_ENABLED=0\n",
                encoding="utf-8",
            )
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith(("MOTION_SERVER_", "PYSOEM_", "MOCK_", "AXIS_"))}
            env["PYTHONPATH"] = str(ROOT)
            with (folder / "server.log").open("w+", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", "-u", "-c", SERVER_CODE, directory],
                    cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                )
                owner = MotionServerClient("127.0.0.1", port, request_timeout=3)
                viewer = MotionServerClient("127.0.0.1", port, request_timeout=3)
                try:
                    owner.start()
                    viewer.start()
                    self.assertTrue(owner.wait_connected(8) and viewer.wait_connected(8))
                    self.exercise_velocity_updates(owner, viewer)
                finally:
                    owner.stop()
                    viewer.stop()
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                    if sys.exc_info()[0] is not None:
                        log.flush()
                        log.seek(0)
                        print(log.read()[-10000:])

    def exercise_velocity_updates(self, owner, viewer):
        axes = [3, 4, 5, 0, 1, 2]

        def success(client, command, **fields):
            reply = client.request(dict(cmd=command, **fields))
            self.assertEqual(reply["result"], "success", reply)
            return reply["data"]

        def move(velocities):
            success(owner, "system/axes/move_vel", axes=axes, velocities=velocities)
            status = success(viewer, "system/axes/status")
            for axis, speed in zip(axes, velocities):
                self.assertAlmostEqual(status["command_velocities"][axis], speed)
                if speed:
                    self.assertFalse(status["motion_idle"][axis])

        success(owner, "system/authority/request")
        success(owner, "system/axes/enable", axes=axes)
        rejected = owner.request({"cmd": "system/axis/move_vel", "axis": 3, "velocity": 25})
        self.assertEqual(rejected["failure"]["code"], "INVALID_STATE", rejected)
        self.assertEqual(rejected["failure"]["details"]["state"], "pv_mode_unconfirmed", rejected)

        success(owner, "system/axis/mode", axis=3, mode="pv")
        rejected = owner.request(dict(cmd="system/axes/move_vel", axes=axes, velocities=[25, 0, 0, 0, 0, 0]))
        self.assertEqual(rejected["failure"]["code"], "INVALID_STATE", rejected)
        self.assertEqual(rejected["failure"]["details"]["state"], "pv_mode_unconfirmed", rejected)
        status = success(viewer, "system/axes/status")
        self.assertEqual(status["command_velocities"], [0] * 6)
        for axis in axes:
            status = success(viewer, "system/axis/status", axis=axis)
            self.assertEqual(status["mode_display"], 3 if axis == 3 else 1)

        for axis in axes[1:]:
            success(owner, "system/axis/mode", axis=axis, mode="pv")

        success(owner, "system/axes/move_vel", axes=axes, velocities=[0] * 6)
        time.sleep(.06)
        move([25, 0, 0, 25, 0, 0])
        move([0, 5, 0, 0, 5, 0])
        move([0] * 6)
        move([-5, 0, 0, -5, 0, 0])
        unauthorized = viewer.request({"cmd": "system/axis/move_vel", "axis": 0, "velocity": 5})
        self.assertEqual(unauthorized["failure"]["code"], "AUTHORITY_BUSY", unauthorized)

        success(owner, "system/axes/stop", axes=axes)
        early = owner.request(dict(cmd="system/axes/move_vel", axes=axes, velocities=[5] * 6))
        self.assertEqual(early["failure"]["code"], "OPERATION_CONFLICT", early)
        time.sleep(.30)
        move([5] * 6)
        success(owner, "system/axes/disable", axes=axes)
        success(owner, "system/authority/release")


if __name__ == "__main__":
    unittest.main()
