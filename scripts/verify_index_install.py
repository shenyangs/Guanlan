"""Exercise real installations against a metered loopback mirror.

Run using a Python with venv. Prepare wheels/ (the previous release + deps),
build/ (the new full wheel) and release/ (build_index_release.py) in WORK.
Each invocation creates independent virtual environments, HOME and pip caches.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        path = unquote(urlsplit(self.path).path)
        if path == "/deps/":
            content = "".join(
                f'<a href="{name}">{name}</a>\n' for name in sorted(server.deps)
            ).encode()
        elif path in server.files:
            content = server.files[path].read_bytes()
        else:
            self.send_error(404)
            return
        fault = server.fault if path.endswith(server.suffix) else ""
        length = len(content)
        if fault == "corrupt":
            content = bytes([content[0] ^ 1]) + content[1:]
        elif fault == "cut":
            content = content[: length // 2]
        elif fault == "oversized":
            content += b"!"
        elif fault == "error":
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header(
            "Content-Type", "text/html" if path.endswith("/") else "application/octet-stream"
        )
        self.send_header("Content-Length", str(length if fault == "cut" else len(content)))
        self.end_headers()
        server.requests.append((path, len(content)))
        self.wfile.write(content)


def _venv(folder: Path):
    folder.mkdir(parents=True)
    home = folder / "home"
    home.mkdir()
    subprocess.run([sys.executable, "-m", "venv", str(folder / "env")], check=True)
    return folder / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(work: Path, output: Path, cases):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Mirror)
    server.requests = []
    server.fault = server.suffix = ""
    server.deps = {
        p.name: p for p in (work / "wheels").glob("*.whl") if not p.name.startswith("guanlan-")
    }
    server.files = {"/deps/" + name: p for name, p in server.deps.items()}
    for section in ("build", "release", "wheels"):
        for item in (work / section).iterdir():
            if item.is_file():
                server.files["/" + section + "/" + item.name] = item
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    wheel = next((work / "build").glob("*.whl"))
    old = next((work / "wheels").glob("guanlan-*.whl"))
    output.mkdir(parents=True, exist_ok=True)
    try:
        for case in cases:
            directory = output / case
            python = _venv(directory)
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith(("PYTHON", "PIP_", "UV_", "GUANLAN_"))
            }
            env.update(
                HOME=str(directory / "home"),
                NO_PROXY="127.0.0.1",
                PIP_NO_INDEX="1",
                PIP_FIND_LINKS=url + "/deps/",
                PIP_NO_CACHE_DIR="1",
                PIP_CONFIG_FILE=os.devnull,
                PIP_DISABLE_PIP_VERSION_CHECK="1",
                GUANLAN_TELEMETRY="0",
                GUANLAN_UPDATE_CHECK="0",
                PATH=str(python.parent) + os.pathsep + env["PATH"],
            )

            def invoke(*args, expected=True):
                p = subprocess.run(
                    [
                        str(python.parent / ("guanlan.exe" if os.name == "nt" else "guanlan")),
                        "version",
                    ]
                    if args == ("version",)
                    else [str(python), *args],
                    cwd=directory,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                with (directory / "install.log").open("ab") as f:
                    f.write(p.stdout)
                if (p.returncode == 0) != expected:
                    raise RuntimeError(p.stdout.decode(errors="replace")[-1200:])
                return p.stdout.decode().strip()

            def record(name, start):
                stats = {
                    "case": name,
                    "elapsed": round(time.monotonic() - start, 3),
                    "bytes": sum(n for _, n in server.requests),
                    "requests": server.requests.copy(),
                }
                with (output / "wire.jsonl").open("a") as stream:
                    print(json.dumps(stats), file=stream)
                print(name, stats["bytes"], stats["elapsed"], len(stats["requests"]), flush=True)
                server.requests.clear()

            if case in ("upgrade", "failure", "split", "pip-upgrade"):
                start = time.monotonic()
                invoke("-m", "pip", "install", "--force-reinstall", url + "/wheels/" + old.name)
                assert "0.11.0" in invoke("version")
                record(case + "-baseline", start)
            start = time.monotonic()
            if case == "pip-upgrade":
                invoke("-m", "pip", "install", "--upgrade", url + "/build/" + wheel.name)
                assert server.requests == [("/build/" + wheel.name, wheel.stat().st_size)]
            elif case == "standard":
                invoke("-m", "pip", "install", "--force-reinstall", url + "/build/" + wheel.name)
            else:
                with urllib.request.urlopen(url + "/release/guanlan-install.pyz") as r:
                    artifact = directory / "guanlan-install.pyz"
                    artifact.write_bytes(r.read())
                if (
                    hashlib.sha256(artifact.read_bytes()).digest()
                    != hashlib.sha256((work / "release" / artifact.name).read_bytes()).digest()
                ):
                    raise ValueError("installer mismatch")
                args = [str(artifact), "--source", url + "/release"]
                if case == "split":
                    invoke(*args, "--program-only")
                    assert len(server.requests) == 2 and server.requests[-1][0].endswith(".whl.xz")
                    assert wheel.name.split("-")[1] in invoke("version")
                    invoke(
                        "-c",
                        "from guanlan.web.zh_reference import search, _DATA; "
                        "assert _DATA.open('rb').read(4) == b'GLR2' and search('光合作用是什么', 3)",
                    )
                    record("program-only", start)
                    start = time.monotonic()
                    args.append("--index-only")
                if case == "failure":
                    index = directory / "home/.guanlan/indexes/v1/current.json"
                    for server.suffix, server.fault in [
                        (".delta.xz", "error"),
                        (".delta.xz", "cut"),
                        (".delta.xz", "corrupt"),
                        (".delta.xz", "oversized"),
                        (".whl.xz", "error"),
                        (".whl.xz", "corrupt"),
                        (".whl.xz", "cut"),
                        (".whl.xz", "oversized"),
                    ]:
                        start = time.monotonic()
                        invoke(*args, expected=False)
                        assert not index.exists()
                        assert "0.11.0" in invoke("version")
                        invoke(
                            "-c",
                            "from guanlan.web.zh_reference import search; assert search('光合作用是什么',3)",
                        )
                        record("reject-" + server.suffix + "-" + server.fault, start)
                    server.suffix = server.fault = ""
                    start = time.monotonic()
                invoke(*args)
                if case == "split":
                    assert len(server.requests) == 1 and server.requests[0][0].endswith(".delta.xz")
                if case == "upgrade":
                    assert len(server.requests) == 3
                    assert {p.rsplit(".", 2)[-2] for p, n in server.requests[1:]} == {
                        "whl",
                        "delta",
                    }
            record(case, start)
            assert wheel.name.split("-")[1] in invoke("version")
            invoke("-m", "pip", "check")
            invoke(
                "-c",
                "from guanlan.indexes import FILES,data_dir; assert all((data_dir()/f).is_file() for f in FILES)",
            )
            if case not in ("standard", "pip-upgrade"):
                start = time.monotonic()
                invoke(*args)
                assert not server.requests
                record(case + "-retry", start)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--cases",
        nargs="+",
        default=["upgrade", "fresh", "standard", "split", "failure", "pip-upgrade"],
    )
    args = parser.parse_args()
    run(args.work.resolve(), args.output.resolve(), args.cases)
