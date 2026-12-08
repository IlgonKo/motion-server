"""Launch script checks use command doubles; they never run a real container."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DockerLauncherTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="motion launcher ")
        self.addCleanup(self.temp.cleanup)
        self.outside = Path(self.temp.name)
        self.root = self.outside / "checkout with spaces"
        shutil.copytree(ROOT / "scripts/docker", self.root / "scripts/docker")
        (self.root / ".env").write_text("MOTION_SERVER_BACKEND=mock\n")
        self.log = self.outside / "commands.jsonl"
        self.env = dict(os.environ, LAUNCH_TEST_LOG=str(self.log),
                        LAUNCH_TEST_BACKEND="mock", LAUNCH_TEST_FAIL="")
        if os.name == "nt":
            self.runner = self.outside / "invoke.ps1"
            self.runner.write_text(r"""
param([string]$Target)
function Get-TestConfiguration {
    $global:LASTEXITCODE = 0
    if ($env:LAUNCH_TEST_FAIL -eq 'parser') {
        $global:LASTEXITCODE = 3
        Write-Output 'configuration rejected'
        return
    }
    Write-Output ("MOTION_SERVER_BACKEND=" + $env:LAUNCH_TEST_BACKEND)
    Write-Output 'MOTION_SERVER_PORT=15000'
}
function docker {
    Add-Content -LiteralPath $env:LAUNCH_TEST_LOG -Value (ConvertTo-Json -InputObject @($args) -Compress)
    $global:LASTEXITCODE = 0
    if ($args -contains $env:LAUNCH_TEST_FAIL) {
        $global:LASTEXITCODE = 7
        return
    }
    if ($args -contains 'config') {
        '{"services":{"motion_server":{"environment":{"MOTION_SERVER_BACKEND":"' + $env:LAUNCH_TEST_BACKEND + '"}}}}'
    }
}
& $Target -Python Get-TestConfiguration
exit $LASTEXITCODE
""")
        else:
            self.bin = self.outside / "bin"
            self.bin.mkdir()
            stub = """#!{python}
import json, os, sys
from pathlib import Path
if Path(sys.argv[0]).name == "python3":
    if os.environ["LAUNCH_TEST_FAIL"] == "parser":
        print("configuration rejected", file=sys.stderr)
        sys.exit(3)
    print("MOTION_SERVER_BACKEND=mock")
    print("MOTION_SERVER_PORT=15000")
else:
    with open(os.environ["LAUNCH_TEST_LOG"], "a") as handle:
        handle.write(json.dumps(sys.argv[1:]) + "\\n")
    if os.environ["LAUNCH_TEST_FAIL"] in sys.argv[1:]:
        sys.exit(7)
""".format(python=sys.executable)
            for name in ("docker", "python3"):
                path = self.bin / name
                path.write_text(stub)
                path.chmod(0o755)
            self.env["PATH"] = str(self.bin) + os.pathsep + self.env["PATH"]

    def run_script(self, name, *, fail="", backend="mock", flags=()):
        self.env.update(LAUNCH_TEST_FAIL=fail, LAUNCH_TEST_BACKEND=backend)
        platform, suffix = ("windows", ".ps1") if os.name == "nt" else ("linux", ".sh")
        target = self.root / "scripts/docker" / platform / (name + suffix)
        if os.name == "nt":
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                   "-File", str(self.runner), "-Target", str(target)]
        else:
            cmd = ["bash", str(target), *flags]
        return subprocess.run(cmd, cwd=self.outside, env=self.env,
                              capture_output=True, text=True, timeout=20)

    def commands(self):
        return [json.loads(line.lstrip("\ufeff"))
                for line in self.log.read_text(encoding="utf-8-sig").splitlines()] if self.log.exists() else []

    def actions(self):
        actions = ("config", "build", "up", "ps", "logs", "stop", "rm")
        return [next(a for a in actions if a in cmd) for cmd in self.commands()]

    def test_start_outside_checkout_without_build(self):
        result = self.run_script("start")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.actions(), ["config", "up", "ps"])
        up = self.commands()[1]
        self.assertIn("--force-recreate", up)
        self.assertIn("--no-build", up)
        self.assertEqual(up[-1], "motion_server")
        self.assertTrue(any(str(self.root) in arg for arg in up))

    def test_rebuild_builds_before_container_replacement(self):
        result = self.run_script("rebuild")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.actions(), ["config", "build", "up", "ps"])

    def test_build_failure_does_not_stop_or_replace_running_container(self):
        result = self.run_script("rebuild", fail="build")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.actions(), ["config", "build"])

    def test_configuration_failure_never_calls_docker(self):
        result = self.run_script("start", fail="parser")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.commands(), [])

    def test_compose_validation_failure_never_starts_container(self):
        result = self.run_script("start", fail="config")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.actions(), ["config"])

    def test_start_failure_returns_failure_and_collects_logs(self):
        result = self.run_script("start", fail="up")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.actions(), ["config", "up", "logs"])

    def test_stop_targets_only_motion_server(self):
        result = self.run_script("stop")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.actions(), ["stop", "rm"])
        self.assertTrue(all(cmd[-1] == "motion_server" for cmd in self.commands()))

    @unittest.skipUnless(os.name == "nt", "Windows Docker Mock guard")
    def test_windows_rejects_pysoem_before_build_or_start(self):
        result = self.run_script("rebuild", backend="pysoem")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Windows Docker supports Mock only", result.stderr)
        self.assertEqual(self.actions(), ["config"])

    @unittest.skipIf(os.name == "nt", "Bash help/argument handling")
    def test_help_and_invalid_arguments_do_not_touch_docker(self):
        for name in ("start", "stop", "rebuild"):
            with self.subTest(name=name):
                result = self.run_script(name, flags=("--help",))
                self.assertEqual(result.returncode, 0, result.stderr)
                result = self.run_script(name, flags=("--invalid",))
                self.assertEqual(result.returncode, 2)
        self.assertEqual(self.commands(), [])


if __name__ == "__main__":
    unittest.main()
