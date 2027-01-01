"""Install unpacked release archives with no package-index settings and no network.

Run as python -m scripts.verify_index_archives WORK OUTPUT in the Python and
platform for which the offline dependency wheels were prepared. The test only
modifies files extracted into a new private directory.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .verify_index_offline import GUARD, _venv


def verify(root, folder, archive, upgrade):
    py = _venv(folder)
    env = dict(
        HOME=str(folder / "home"),
        PATH=str(py.parent) + os.pathsep + "/usr/bin:/bin",
        GUARD_LOG=str(folder / "blocked.log"),
        GUANLAN_TELEMETRY="0",
        GUANLAN_UPDATE_CHECK="0",
    )
    pure = Path(
        subprocess.check_output(
            [py, "-I", "-c", 'import sysconfig;print(sysconfig.get_path("purelib"))'],
            env=env,
            text=True,
        ).strip()
    )
    assert pure.resolve().is_relative_to(folder)
    (pure / "sitecustomize.py").write_text(GUARD)
    current = folder / "home/.guanlan/indexes/v1/current.json"

    def call(*cmd, fail=False):
        p = subprocess.run(
            [py, *cmd],
            env=env,
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=240,
        )
        with (folder / "result.log").open("ab") as out:
            out.write(p.stdout)
        if (p.returncode != 0) != fail:
            raise RuntimeError(p.stdout.decode(errors="replace")[-600:])
        return p.stdout.decode(errors="replace")

    call("-c", "import sys;assert sys._test_offline")
    if upgrade:
        call(
            "-m",
            "pip",
            "--disable-pip-version-check",
            "install",
            "--no-index",
            "--find-links",
            root / "wheels",
            next((root / "wheels").glob("guanlan-*.whl")),
        )
        call("-c", 'import guanlan;assert guanlan.__version__=="0.11.0"')

    release = folder / "release"
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        z.extractall(release)
    app = release / "guanlan-install.pyz"
    version = json.loads(zipfile.ZipFile(app).read("release.json"))["version"]
    if upgrade:
        call(app, "--program-only")
        before = current.read_bytes()
        delta = next(release.glob("*.delta.xz"))
        payload = delta.read_bytes()
        for i in range(16):
            offset = i * (len(payload) - 1) // 15
            delta.write_bytes(
                payload[:offset] + bytes([payload[offset] ^ 1]) + payload[offset + 1 :]
            )
            assert "SHA-256" in call(app, "--index-only", fail=True)
            assert current.read_bytes() == before
            call(
                "-c",
                'from guanlan.web.zh_reference import search, _DATA; assert _DATA.read_bytes()[:4]==b"GLR2" and search("光合作用是什么",3)',
            )
        delta.write_bytes(payload)
        print(
            "16 rejected equal-length corrupt deltas, previous version still readable", flush=True
        )
        with ThreadPoolExecutor(max_workers=8) as workers:

            def competing_writer(_):
                result = subprocess.run(
                    [py, app, "--index-only"],
                    env=env,
                    cwd=folder,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                if result.returncode:
                    assert "安装未完成" in result.stdout.decode(errors="replace")
                return result.returncode

            codes = list(workers.map(competing_writer, range(8)))
        assert codes.count(0) == 1 and current.read_bytes() != before, codes
        print("eight simultaneous index upgrades, one committed, seven failed safely", flush=True)
    else:
        for target in (
            release / "zh_articles.sqlite3.xz",
            release / "zh_handbooks.sqlite3.xz",
            release / "zh_reference.bin.xz",
            next((release / "wheels").glob("*.whl")),
        ):
            data = target.read_bytes()
            target.write_bytes(data[:32])
            result = call(app, fail=True)
            assert target.name in result and not current.exists()
            target.write_bytes(data)
            print("rejected truncated", target.name, flush=True)
    call(app)
    call("-m", "pip", "--disable-pip-version-check", "check")
    call(
        "-c",
        f'import guanlan; from guanlan.web import zh_reference,zh_articles;assert guanlan.__version__=={version!r} and zh_reference.search("光合作用是什么",3) and zh_articles.candidates("吉他怎么换弦",limit=3)',
    )
    assert not (folder / "blocked.log").exists()
    print(archive.name, "unpacked ZIP passed without network or pip settings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    for mode in ("upgrade", "offline"):
        verify(
            work,
            args.output.resolve() / mode,
            next(work.glob(f"guanlan-*-{mode}*.zip")),
            mode == "upgrade",
        )
