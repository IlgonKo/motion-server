"""Build the same pinned PySOEM/SOEM patch for the current Python and OS."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import urllib.request

HERE = Path(__file__).resolve().parent
SOURCE = ("https://files.pythonhosted.org/packages/76/32/"
          "69116eb84c8f11a64561080a1401187a904afcaee4d7bd4e9717b0a21d4e/"
          "pysoem-1.1.13.tar.gz")
SHA256 = "4be98d8531e492f2ee5d21f6ef51e51493a10ee1322ed22e909c91a8bcfff950"
SOEM = "f8cb60b05f74e2329e2153640948bb2cef882449"
VERSION = "1.1.13+motion.1"


def replace(path, anchor, replacement):
    source = path.read_text(encoding="utf-8")
    if source.count(anchor) != 1:
        raise RuntimeError(f"Unexpected PySOEM source in {path.name}: {anchor!r}")
    path.write_text(source.replace(anchor, replacement), encoding="utf-8", newline="\n")


def patch(root, zig):
    module = root / "src/pysoem"
    replace(module / "__init__.py", "__version__ = '1.1.13'",
            f"__version__ = '{VERSION}'\n__motion_soem__ = '{SOEM}'")
    shutil.copyfile(HERE / "motion_mailbox.h", module / "motion_mailbox.h")
    pyx = module / "pysoem.pyx"
    declarations, methods = (HERE / "master.pxi").read_text().split("# CdefMaster methods\n")
    anchor = "cdef class CdefMaster:"
    replace(pyx, anchor, declarations + anchor)
    anchor = "    def check_context_is_initialized(self):"
    replace(pyx, anchor, textwrap.indent(methods, "    ") + "\n" + anchor)
    anchor = "        # ecx_close returns nothing"
    replace(pyx, anchor, "        self._mbx_discard()\n" + anchor)
    (module / "pysoem.c").unlink(missing_ok=True)  # require Cython, never ship stock C
    for platform in ("linux", "win32"):
        anchor = "            idxf = ecp->index;"
        replace(root / "soem/oshw" / platform / "nicdrv.c", anchor,
                anchor + "\n" + (HERE / "frame_guard.c").read_text())
    if zig:
        anchor = "setup(name='pysoem',"
        replace(root / "setup.py", anchor, (HERE / "zig_build.py").read_text() +
                "\n" + anchor + "\n      cmdclass={'build_ext': ZigBuild},")


def verify():
    import pysoem
    if (pysoem.__version__ != VERSION or getattr(pysoem, "__motion_soem__", None) != SOEM
            or not all(hasattr(pysoem.Master, "_mbx_" + name)
                       for name in ("sizes", "send", "poll", "discard"))):
        raise RuntimeError(f"Expected pysoem {VERSION} with cyclic mailbox support")
    print(f"PySOEM {VERSION}, SOEM {SOEM}, {sys.platform}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="local pinned .tar.gz for offline builds")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--zig", action="store_true", help="use Zig instead of MSVC on Windows x64")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    if not (args.output or args.install):
        parser.error("specify --output, --install or --verify")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        archive = args.source or work / "pysoem.tar.gz"
        if not args.source:
            with urllib.request.urlopen(SOURCE, timeout=60) as response:
                archive.write_bytes(response.read())
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
            raise RuntimeError("PySOEM source SHA-256 mismatch")
        with tarfile.open(archive) as package:
            package.extractall(work, filter="data")
        root = work / "pysoem-1.1.13"
        patch(root, args.zig)
        pip = [sys.executable, "-m", "pip"]
        subprocess.run([*pip, "wheel", "--no-build-isolation", "--no-deps",
                        "--wheel-dir", str(work), "."], cwd=root, check=True)
        wheel, = work.glob(f"pysoem-{VERSION}-*.whl")
        if args.output:
            args.output.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(wheel, args.output / wheel.name)
        if args.install:
            subprocess.run([*pip, "install", "--no-deps", "--force-reinstall", str(wheel)],
                           check=True)
            verify()


if __name__ == "__main__":
    main()
