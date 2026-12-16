"""Optional Windows x64 build_ext for machines without Visual Studio."""
from pathlib import Path
import subprocess
import sys
import sysconfig
from setuptools.command.build_ext import build_ext


class ZigBuild(build_ext):
    def run(self):
        ext, = self.extensions
        out = Path(self.get_ext_fullpath(ext.name))
        out.parent.mkdir(parents=True, exist_ok=True)
        python = Path(sys.base_prefix)
        lib = python / "libs" / f"python{sys.version_info.major}{sys.version_info.minor}.lib"
        pcap = Path(ext.library_dirs[0])
        subprocess.run([
            sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu",
            "-shared", "-O2", "-fno-sanitize=all", "-I" + sysconfig.get_path("include"),
            *("-I" + path for path in ext.include_dirs),
            *("-D" + name for name, _ in ext.define_macros),
            *ext.sources, str(lib), str(pcap / "wpcap.lib"), str(pcap / "Packet.lib"),
            "-lws2_32", "-lwinmm", "-o", str(out),
        ], check=True)
