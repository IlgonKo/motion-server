import concurrent.futures
import json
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
from device.virtual_servo_drive.servo_model import VirtualCiA402Servo
from motion_server.app.runtime import AxisRuntime
from motion_server.application import MotionServerApplication

folder = Path(sys.argv[1])
real_receive = AxisRuntime.receive_processdata
init_servo = VirtualCiA402Servo.__init__
ack_cycles = 0

def commissioned_servo(model, *args, **kwargs):
    init_servo(model, *args, **kwargs)
    model.homing_referenced = True

VirtualCiA402Servo.__init__ = commissioned_servo

def receive(runtime):
    global ack_cycles
    result = real_receive(runtime)
    if runtime.pdo_feedback_valid:
        # The low-speed CMMT-AS case never asserts Statusword B8.
        runtime.slaves[0].txpdo.statusword &= ~(1 << 8)
        words = [cw for _, cw in runtime.pdo_feedback_commands]
        ack_cycles = ack_cycles + 1 if all(cw & 16 for cw in words) else 0
        gate = int((folder / "ack-limit").read_text())
        if any(cw & 16 for cw in words) and (gate < 0 or (folder / "guard-profile").exists()):
            (folder / "invalid-start").touch()
        if gate < 0:
            runtime.slaves[1].txpdo.statusword |= 1 << 12
        elif ack_cycles and ack_cycles <= gate:
            runtime.slaves[1].txpdo.statusword &= ~(1 << 12)
    return result

AxisRuntime.receive_processdata = receive
MotionServerApplication.from_source(ConfigurationSource(project_root=folder), argv=[]).run()
'''


class ObservedClient(MotionServerClient):
    def __init__(self, port):
        self.connections = 0
        self.beats = []
        self.responses = []
        self.idle_samples = []
        super().__init__("127.0.0.1", port, request_timeout=3)

    def _connect(self):
        super()._connect()
        self.connections += 1

    def _route_message(self, message):
        if message.get("type") == "system/heartbeat":
            self.beats.append(time.monotonic())
        elif message.get("type") == "system/feedback":
            self.idle_samples.append(message["motion_idle"])
        elif message.get("request_id"):
            self.responses.append(message["request_id"])
        super()._route_message(message)


class PpHandshakeTcpTest(unittest.TestCase):
    def test_delayed_missing_and_cancelled_ack_keep_clients_online(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with socket.socket() as endpoint:
                endpoint.bind(("127.0.0.1", 0))
                port = endpoint.getsockname()[1]
            (folder / ".env").write_text(f'''MOTION_SERVER_BACKEND=mock
MOTION_SERVER_PORT={port}
MOTION_SERVER_BUS=0:axis:cmmt-as,1:axis:cmmt-as
MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS=0:linear_mm,1:linear_mm
PYSOEM_CYCLE_TIME=0.01
PYSOEM_DC_ENABLED=0
MOTION_SERVER_STATUS_LOGS=1
''')
            (folder / "ack-limit").write_text("30")
            env = {key: value for key, value in os.environ.items() if not key.startswith(
                ("MOTION_SERVER_", "PYSOEM_", "MOCK_", "AXIS_"))}
            env["PYTHONPATH"] = str(ROOT)
            with (folder / "server.log").open("w+", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [sys.executable, "-B", "-u", "-c", SERVER_CODE, directory],
                    cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                )
                owner = ObservedClient(port)
                observer = ObservedClient(port)
                try:
                    owner.start()
                    observer.start()
                    self.assertTrue(owner.wait_connected(8) and observer.wait_connected(8))
                    self.execute_scenarios(folder, owner, observer)
                finally:
                    owner.stop()
                    observer.stop()
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                    log.flush()
                    log.seek(0)
                    output = log.read()
                    if sys.exc_info()[0] is not None:
                        print(output[-10000:])

                events = [json.loads(line.split("PP set-point handshake: ", 1)[1])
                          for line in output.splitlines() if "PP set-point handshake: " in line]
                by_id = {event["request_id"]: event for event in events}
                self.assertNotIn(self.request_ids["delayed"], by_id)
                self.assertTrue(all(event["result"] != "success" for event in events))
                missing = by_id[self.request_ids["missing"]]
                self.assertEqual(missing["phase"], "ack_set")
                self.assertIsNotNone(missing["axis_feedback"]["0"]["first_rise"])
                self.assertIsNone(missing["axis_feedback"]["1"]["first_rise"])

    def check_software_limits(self, owner, request):
        initial = request("system/axes/status")["software_position_limits"]
        for axis in (0, 1):
            request("system/axis/software_position_limits", axis=axis, negative_limit=-4, positive_limit=100)
        request("system/axis/param_write", axis=1, index=0x607D, subindex=2, data_type="int32", value=80000)
        before = request("system/axes/status")
        self.assertAlmostEqual(before["software_position_limits"][3], 80)
        for command, targets, axis in (
            ("move_abs", {"positions": [110, 110]}, 0),
            ("move_abs", {"positions": [90, 90]}, 1),
            ("move_rel", {"distances": [1, -4.001]}, 1),
        ):
            reply = owner.request(dict(cmd=f"system/axes/{command}", axes=[0, 1], profile_velocity=20, **targets))
            self.assertEqual(reply["failure"]["code"], "LIMIT_VIOLATION", reply)
            self.assertEqual(reply["failure"]["details"]["field"], f"axis {axis} target_position")
            after = request("system/axes/status")
            self.assertEqual(owner.responses.count(reply["request_id"]), 1)
            for field in ("actual_positions", "target_positions", "profile_settings", "motion_idle"):
                self.assertEqual(after[field], before[field])
        for axis in (0, 1):
            request("system/axis/software_position_limits", axis=axis,
                    negative_limit=initial[2 * axis], positive_limit=initial[2 * axis + 1])

    def check_profiles(self, folder, owner, request):
        guard = folder / "guard-profile"
        guard.touch()
        request("system/axis/profile", axis=1, profile_velocity=2, profile_deceleration=0)
        before = request("system/axes/status")
        for fields, code, axis, index in (
            (dict(cmd="system/axis/move_abs", axis=0, position=1), "INVALID_STATE", 0, 0x6081),
            (dict(cmd="system/axes/move_abs", axes=[0, 1], positions=[1, 2], profile_velocity=5),
             "INVALID_STATE", 1, 0x6084),
            (dict(cmd="system/axes/move_rel", axes=[0, 1], distances=[1, 2], profile_velocities=[5, .1]),
             "INVALID_ARGUMENT", 1, 0x6081),
        ):
            reply = owner.request(fields)
            self.assertEqual(reply["failure"]["code"], code, reply)
            reason_field = "reason" if code == "INVALID_ARGUMENT" else "state"
            self.assertEqual(reply["failure"]["details"][reason_field], "profile_must_be_positive")
            context = reply["failure"]["details"]["operation_context"]
            self.assertEqual((context["axis"], context["index"], context["raw_value"]), (axis, index, 0))
            after = request("system/axes/status")
            self.assertEqual(owner.responses.count(reply["request_id"]), 1)
            for field in ("actual_positions", "target_positions", "profile_settings", "motion_idle"):
                self.assertEqual(after[field], before[field])
        request("system/axis/profile", axis=1, profile_deceleration=1000)
        self.assertFalse((folder / "invalid-start").exists())
        guard.unlink()

    def execute_scenarios(self, folder, owner, observer):
        def request(command, **params):
            reply = owner.request(dict(cmd=command, **params))
            self.assertEqual(reply["result"], "success", reply)
            return reply["data"]

        request("system/authority/request")
        owner_id = request("system/authority/status")["owner"]
        self.assertNotIn("motion_idle", request("system/axes/enable", axes=[0, 1]))
        time.sleep(.14)
        self.assertEqual(request("system/axes/status")["motion_idle"], [True, True])
        self.check_software_limits(owner, request)
        self.check_profiles(folder, owner, request)
        # Leave several feedback periods between PP acceptance and arrival.
        sample_start = len(observer.idle_samples)
        request("system/axis/move_abs", axis=0, position=1.0, profile_velocity=2)
        self.assertEqual(request("system/axes/status")["motion_idle"], [False, True])
        self.assertFalse(request("system/axis/status", axis=0)["motion_idle"])
        self.assertTrue(request("system/axis/status", axis=1)["motion_idle"])
        end = time.monotonic() + 3
        while time.monotonic() < end:
            status = request("system/axis/status", axis=0)
            if (abs(status["actual_position"] - 1.0) < .05 and status["actual_velocity"] == 0
                    and status["motion_idle"]):
                break
            time.sleep(.025)
        else:
            self.fail("single-axis PP did not reach its target")
        self.assertIn([False, True], observer.idle_samples[sample_start:])
        self.assertEqual(request("system/axes/status")["motion_idle"], [True, True])
        measurements = []
        self.request_ids = {}
        with concurrent.futures.ThreadPoolExecutor(1) as executor:
            for name, delay, command, values in (
                ("initial-stuck", -1, "move_abs", {"positions": [3.0, 3.0]}),
                ("delayed", 30, "move_abs", {"positions": [3.0, 3.0]}),
                ("missing", 1000, "move_rel", {"distances": [30.0, 30.0]}),
                ("stopped", 1000, "move_rel", {"distances": [30.0, 30.0]}),
                ("disabled", 1000, "move_rel", {"distances": [30.0, 30.0]}),
            ):
                temporary = folder / "ack-limit.tmp"
                temporary.write_text(str(delay))
                temporary.replace(folder / "ack-limit")
                started = time.monotonic()
                future = executor.submit(owner.request, {
                    "cmd": f"system/axes/{command}", "axes": [0, 1],
                    "profile_velocity": 20, **values,
                })
                query_times = []
                interrupted = False
                overlap_checked = False
                while not future.done():
                    before = time.monotonic()
                    data = observer.request({"cmd": "system/server/status"})
                    self.assertEqual(data["result"], "success")
                    query_times.append(time.monotonic() - before)
                    if name == "delayed" and not overlap_checked and time.monotonic() - started > .10:
                        self.assertEqual(request("system/axes/status")["motion_idle"], [False, False])
                        reply = owner.request({"cmd": "system/axis/move_abs", "axis": 0,
                                               "position": 8.0, "profile_velocity": 5})
                        self.assertEqual(reply["failure"]["code"], "OPERATION_CONFLICT", reply)
                        self.assertEqual(request("system/axis/status", axis=0)["profile_settings"][0], 20)
                        overlap_checked = True
                    if name in {"stopped", "disabled"} and not interrupted and time.monotonic() - started > .10:
                        operation = "stop" if name == "stopped" else "disable"
                        request(f"system/axes/{operation}", axes=[0, 1])
                        interrupted = True
                    time.sleep(.01)
                result = future.result()
                self.request_ids[name] = result["request_id"]
                self.assertEqual(owner.responses.count(result["request_id"]), 1)
                if name == "delayed":
                    self.assertEqual(result["result"], "success", result)
                    self.assertGreater(time.monotonic() - started, .25)
                    self.assertTrue(overlap_checked)
                elif name in {"missing", "initial-stuck"}:
                    self.assertEqual(result["failure"]["code"], "TIMEOUT", result)
                    if name == "initial-stuck":
                        self.assertFalse((folder / "invalid-start").exists())
                else:
                    self.assertTrue(interrupted, result)
                    self.assertEqual(result["failure"]["code"], "INVALID_STATE", result)
                    self.assertLess(time.monotonic() - started, .45)
                self.assertGreater(len(query_times), 2)
                self.assertLess(max(query_times), .2)
                measurements.extend(query_times)
                request("system/axes/stop", axes=[0, 1])
                end = time.monotonic() + 3
                while time.monotonic() < end:
                    axes = request("system/axes/status")
                    if all(velocity == 0 for velocity in axes["actual_velocities"]):
                        break
                    time.sleep(.025)
                else:
                    self.fail("axes did not stop")
                time.sleep(.14)
                if name in {"stopped", "disabled"}:
                    neutral_position = request("system/axes/status")["actual_positions"]
                    if name == "disabled":
                        request("system/axes/enable", axes=[0, 1])
                    time.sleep(.15)
                    self.assertEqual(request("system/axes/status")["actual_positions"], neutral_position)
                self.assertEqual(request("system/authority/status")["owner"], owner_id)
            self.assertEqual((owner.connections, observer.connections), (1, 1))
            for client in (owner, observer):
                self.assertGreater(len(client.beats), 9)
                self.assertLess(max(b-a for a, b in zip(client.beats, client.beats[1:])), .2)
            print("PP TCP max heartbeat interval ms:", {
                label: round(1000 * max(b-a for a,b in zip(c.beats,c.beats[1:])), 2)
                for label,c in (("owner",owner),("observer",observer))
            }, "max status response ms:", round(1000 * max(measurements), 2))


if __name__ == "__main__":
    unittest.main()
