"""Meter uv tool upgrades with a warm versus completely empty dependency cache.

Run as python -m scripts.verify_index_uv WORK OUTPUT. Uses a working private
HTTP server with byte ranges and conditional GETs, isolated uv tools and HOME.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from .verify_index_install import Mirror


class RangeMirror(Mirror):
    def do_HEAD(self):
        self.reply(head=True)

    def do_GET(self):
        self.reply(head=False)

    def reply(self, head):
        if self.path == "/deps/":
            data = "".join(f'<a href="{n}">{n}</a>\n' for n in sorted(self.server.deps)).encode()
        elif self.path in self.server.files:
            data = self.server.files[self.path].read_bytes()
        else:
            self.send_error(404)
            return
        length = len(data)
        tag = '"' + hashlib.sha256(data).hexdigest() + '"'
        status = 200
        if self.headers.get("If-None-Match") == tag:
            status, data = 304, b""
        elif header := self.headers.get("Range"):
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
            if not match:
                raise ValueError(header)
            start = int(match[1]) if match[1] else max(0, length - int(match[2]))
            end = min(length - 1, int(match[2])) if match[1] and match[2] else length - 1
            if end < start:
                self.send_error(416)
                return
            data = data[start : end + 1]
            status = 206
        self.send_response(status)
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
        self.send_header("ETag", tag)
        self.send_header("Cache-Control", "public, max-age=31536000")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header(
            "Content-Type", "text/html" if self.path.endswith("/") else "application/octet-stream"
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if head:
            data = b""
        self.server.requests.append((self.path, len(data), self.command, status))
        try:
            self.wfile.write(data)
        except OSError:
            self.server.failed = True


def verify(work, directory, server, cold):
    directory.mkdir(parents=True)
    (directory / "home").mkdir()
    url = f"http://127.0.0.1:{server.server_port}"
    env = dict(
        PATH=str(directory / "bin") + os.pathsep + os.environ["PATH"],
        HOME=str(directory / "home"),
        UV_TOOL_DIR=str(directory / "tools"),
        UV_TOOL_BIN_DIR=str(directory / "bin"),
        UV_CACHE_DIR=str(directory / "cache"),
        UV_PYTHON=sys.executable,
        UV_PYTHON_DOWNLOADS="never",
        UV_NO_INDEX="1",
        UV_NO_CONFIG="1",
        UV_FIND_LINKS=url + "/deps/",
        GUANLAN_TELEMETRY="0",
        GUANLAN_UPDATE_CHECK="0",
        NO_PROXY="127.0.0.1",
    )

    def run(*cmd):
        with (directory / "result.log").open("ab") as stream:
            subprocess.run(
                cmd,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env=env,
                check=True,
                timeout=180,
                cwd=directory,
            )

    def record(name):
        assert not server.failed
        total = sum(v for _, v, *_ in server.requests)
        with (directory / "wire.jsonl").open("a") as stream:
            print(json.dumps(dict(case=name, bytes=total, requests=server.requests)), file=stream)
        print(directory.name, name, total, len(server.requests), flush=True)
        server.requests.clear()

    old = next((work / "wheels").glob("guanlan-*.whl"))
    run("uv", "tool", "install", "--force", "--upgrade", "--refresh", url + "/wheels/" + old.name)
    run("guanlan", "version")
    interpreter = directory / "tools/guanlan/bin/python"
    run(interpreter, "-I", "-c", "import guanlan;assert guanlan.__version__=='0.11.0'")
    record("uv-baseline")
    if cold:
        env["UV_CACHE_DIR"] = str(directory / "cold")
    app = directory / "guanlan-install.pyz"
    with urllib.request.urlopen(url + "/release/" + app.name) as stream:
        app.write_bytes(stream.read())
    assert app.read_bytes() == (work / "release" / app.name).read_bytes()
    with zipfile.ZipFile(app) as installer:
        version = json.loads(installer.read("release.json"))["version"]
    for mode in ("uv-upgrade", "uv-retry"):
        run(sys.executable, app, "--source", url + "/release", "--uv")
        record(mode)
        run("guanlan", "version")
        run(
            interpreter,
            "-I",
            "-c",
            "import sys; from guanlan import __version__; from guanlan.web.zh_reference import search;assert __version__==sys.argv[1] and search('光合作用是什么',3)",
            version,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    server = ThreadingHTTPServer(("127.0.0.1", 0), RangeMirror)
    server.requests = []
    server.failed = False
    server.deps = {
        p.name: p for p in (work / "wheels").glob("*.whl") if not p.name.startswith("guanlan-")
    }
    server.files = {"/deps/" + k: p for k, p in server.deps.items()}
    for section in ("wheels", "release"):
        for p in (work / section).iterdir():
            server.files[f"/{section}/{p.name}"] = p
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name in ("warm", "cold"):
            verify(work, args.output.resolve() / name, server, name == "cold")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
