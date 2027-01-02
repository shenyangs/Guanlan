"""Exercise a standalone pyz against its real release URLs in disposable venvs.

Use a verified previous Guanlan wheel plus a directory of compatible dependency
wheels for setup. No mirrors, proxy overrides or package-index overrides during
the tested upgrade. Faults exist only inside the test venv's installer process.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .verify_index_install import _venv

# Never log redirects, query strings, environment contents or signed URLs.
GUARD = """
import http.client
import json
import os
import sys
from pathlib import Path

if sys.argv[0].endswith(".pyz") and "RECOVERY_TEST" in os.environ:
    mode = os.environ["RECOVERY_TEST"]
    threshold = int(os.environ["CUT_BYTES"])
    remaining = int(os.environ["FAILURES"])

    def record(*values):
        with Path("wire.jsonl").open("a") as log:
            print(json.dumps(values), file=log)

    def deny(event, args):
        global remaining
        if remaining and mode == "offline" and event == "socket.getaddrinfo":
            remaining -= 1
            record("offline")
            raise OSError("offline")

    normal = http.client.HTTPConnection.getresponse
    def trace(conn):
        response = normal(conn)
        if response.status not in (200, 206):
            return response
        length = int(response.getheader("Content-Length", "0"))
        record("response", getattr(conn, "_tunnel_host", None) or conn.host, response.status, response.getheader("Content-Range"), length)
        read = response.read
        received = 0
        def interrupted(n=None):
            global remaining
            nonlocal received
            if mode in ("cut", "exit") and remaining and received >= threshold:
                remaining -= 1
                record(mode, received)
                if mode == "exit":
                    os._exit(87)
                response.close()
                raise ConnectionResetError("injected reset")
            chunk = read(n)
            received += len(chunk)
            if chunk:
                record("read", len(chunk))
            return chunk
        response.read = interrupted
        return response

    sys.addaudithook(deny)
    http.client.HTTPConnection.getresponse = trace
"""

CHECK = """
import guanlan
from guanlan.web import zh_reference, zh_articles
assert guanlan.__version__ == {version!r}
assert zh_reference.search("光合作用是什么", 3)
assert zh_articles.candidates("吉他怎么换弦", limit=3)
"""


def verify(args, case, run):
    folder = args.output / f"{case}-{run:02}"
    exe = _venv(folder)
    home = folder / "home"
    store = home / ".guanlan/indexes/v1"
    app = folder / "guanlan-install.pyz"
    shutil.copyfile(args.installer, app)
    with zipfile.ZipFile(app) as z:
        catalog = json.loads(z.read("release.json"))
    env = dict(
        HOME=str(home),
        PATH=str(exe.parent) + os.pathsep + os.environ["PATH"],
        GUANLAN_TELEMETRY="0",
        GUANLAN_UPDATE_CHECK="0",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PIP_CONFIG_FILE=os.devnull,
        PIP_NO_CACHE_DIR="1",
    )
    wire = folder / "wire.jsonl"
    cut = 65536 * (run % 4 + 1)
    faults = {"offline": 5, "exit": 1, "cut": 2, "normal": 0, "flap": 2}[case]

    def invoke(*cmd, mode="off", expect=0):
        with (folder / "install.log").open("ab") as log:
            result = subprocess.run(
                [exe, "-I", *cmd],
                env=dict(env, RECOVERY_TEST=mode, CUT_BYTES=str(cut), FAILURES=str(faults)),
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=folder,
                timeout=300,
            )
        if result.returncode != expect:
            raise RuntimeError(f"{folder.name}: expected {expect}, got {result.returncode}")

    invoke("-m", "pip", "install", "--no-index", "--find-links", args.wheels, args.old)
    old = args.old.name.split("-")[1]
    invoke("-c", CHECK.format(version=old))
    pure = Path(
        subprocess.check_output(
            [exe, "-I", "-c", "import sysconfig;print(sysconfig.get_path('purelib'))"],
            env=env,
            text=True,
            cwd=folder,
        ).strip()
    )
    assert pure.resolve().is_relative_to(folder)
    (pure / "sitecustomize.py").write_text(GUARD)
    start = time.monotonic()
    if case in ("offline", "exit"):
        invoke(app, mode=case, expect=87 if case == "exit" else 1)
        assert not (store / "current.json").exists()
        invoke("-c", CHECK.format(version=old))
        if case == "exit":
            assert any(p.stat().st_size == cut for p in (store / "downloads").glob("*.part"))
        invoke(app)
    else:
        invoke(app, mode="offline" if case == "flap" else case)
    elapsed = time.monotonic() - start
    invoke("-m", "pip", "check")
    invoke("-c", CHECK.format(version=catalog["version"]))
    before = wire.read_bytes()
    assert not list((store / "downloads").glob("*.part"))
    invoke(app, mode="offline")
    assert wire.read_bytes() == before
    events = [json.loads(line) for line in before.splitlines()]
    responses = [e for e in events if e[0] == "response"]
    assert responses and sum(e[0] in {"offline", "cut", "exit"} for e in events) == faults
    if case in {"cut", "exit"}:
        assert any(e[2] == 206 and e[3].startswith(f"bytes {cut}-") for e in responses)
    total = sum(e[1] for e in events if e[0] == "read")
    stats = dict(
        case=case,
        run=run,
        old=old,
        python=sys.version.split()[0],
        installer=hashlib.sha256(app.read_bytes()).hexdigest(),
        elapsed=round(elapsed, 3),
        bytes=total,
        responses=responses,
    )
    (folder / "result.json").write_text(json.dumps(stats))
    print(folder.name, old, stats["elapsed"], total, [e[2] for e in responses], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("installer", "old", "wheels", "output"):
        parser.add_argument(name, type=lambda p: Path(p).resolve())
    parser.add_argument(
        "--cases",
        nargs="+",
        choices=["normal", "cut", "exit", "offline", "flap"],
        default=["normal", "cut", "exit", "offline", "flap"],
    )
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    with ThreadPoolExecutor(args.jobs) as pool:
        jobs = [
            pool.submit(verify, args, case, run)
            for run in range(args.repeat)
            for case in args.cases
        ]
        for job in jobs:
            job.result()
