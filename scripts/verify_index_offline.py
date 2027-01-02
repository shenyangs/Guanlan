"""Exercise fresh air-gapped installs and disconnected upgrades without changing host networking.

Use the same WORK tree as verify_index_install.py. Offline wheels for Python
dependencies must be present. Only the new, private test interpreters are modified.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

if __package__:
    from .verify_index_install import _venv
else:
    from verify_index_install import _venv


GUARD = """
import os
import sys
from pathlib import Path

def deny(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "urllib.Request"}:
        with Path(os.environ["GUARD_LOG"]).open("a") as log:
            print(event, file=log)
        raise OSError("test: offline")
sys.addaudithook(deny)
sys._test_offline = True
"""


def run(work, out):
    app = work / "release" / "guanlan-install.pyz"
    for mode in ("upgrade", "fresh"):
        folder = out / mode
        exe = _venv(folder)
        home = folder / "home"
        network = folder / "blocked.log"
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("PYTHON", "PIP_", "UV_", "GUANLAN_"))
        }
        env.update(
            HOME=str(home),
            GUARD_LOG=str(network),
            PIP_NO_INDEX="1",
            PIP_FIND_LINKS=str(work / "wheels"),
            PIP_CONFIG_FILE=os.devnull,
            PIP_DISABLE_PIP_VERSION_CHECK="1",
            PIP_NO_CACHE_DIR="1",
            GUANLAN_TELEMETRY="0",
            GUANLAN_UPDATE_CHECK="0",
            PATH=str(exe.parent) + os.pathsep + env["PATH"],
        )
        pure = subprocess.check_output(
            [exe, "-I", "-c", "import sysconfig;print(sysconfig.get_path('purelib'))"],
            env=env,
            text=True,
        ).strip()
        assert Path(pure).resolve().is_relative_to(folder)
        (Path(pure) / "sitecustomize.py").write_text(GUARD)

        def execute(*args, fail=False):
            p = subprocess.run(
                [exe, "-I", *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=env,
                cwd=folder,
                timeout=240,
            )
            with (folder / "install.log").open("ab") as log:
                log.write(p.stdout)
            if (p.returncode != 0) != fail:
                raise RuntimeError(p.stdout.decode(errors="replace")[-700:])
            return p.stdout.decode(errors="replace")

        execute("-c", "import sys; assert sys._test_offline")
        store = home / ".guanlan" / "indexes" / "v1"
        bare = folder / app.name
        shutil.copyfile(app, bare)
        if mode == "upgrade":
            old = next((work / "wheels").glob("guanlan-*.whl"))
            execute("-m", "pip", "install", "--force-reinstall", old)
            execute(bare, "--index-only", fail=True)
        assert not network.exists()
        for _ in range(5):
            failure = execute(bare, fail=True)
            assert failure.count("重试 ") == 4 and "重新运行同一安装器可继续" in failure
            assert not (store / "current.json").exists()
            if mode == "upgrade":
                execute(
                    "-c",
                    "from guanlan import __version__;from guanlan.web.zh_reference import search;assert __version__=='0.11.0' and search('光合作用是什么',3)",
                )
        attempts = network.read_text().splitlines()
        assert attempts == ["urllib.Request"] * 25
        print(mode, "5 offline runs safely rejected, blocked requests", len(attempts), flush=True)
        for f in app.parent.glob("*.xz"):
            if mode == "fresh" or f.name.endswith((".whl.xz", ".delta.xz")):
                shutil.copyfile(f, folder / f.name)
        if mode == "fresh":
            execute(bare, "--program-only", fail=True)
        execute(bare)
        execute("-m", "pip", "check")
        execute(
            "-c", "from guanlan.web.zh_reference import search;assert search('光合作用是什么',3)"
        )
        marker = store / "current.json"
        before = marker.read_bytes()
        for _ in range(5):
            assert "已校验" not in execute(bare)
            assert marker.read_bytes() == before
        assert network.read_text().splitlines() == attempts
        print(mode, "offline local payload + five idempotent retries ok", flush=True)
        if mode == "fresh":
            # Deliberately damage *only* the disposable copy. A failed repair
            # must preserve the pointer. A complete replacement must work.
            info = json.loads(before)
            damaged = store / info["directory"] / "zh_reference.bin"
            with damaged.open("r+b") as stream:
                stream.seek(48)
                stream.write(b"bad!")
            assert "--full" in execute(bare, fail=True)
            assert marker.read_bytes() == before
            execute(bare, "--full")
            assert marker.read_bytes() != before
            execute(
                "-c",
                "from guanlan.web.zh_reference import search;assert search('光合作用是什么',3)",
            )
            assert network.read_text().splitlines() == attempts
            print(mode, "local corruption detected and repaired offline", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.work.resolve(), args.output.resolve())
