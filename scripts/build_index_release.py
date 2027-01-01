"""Prepare an independent installer from a full wheel and previous data directories.

Run as python -m scripts.build_index_release. The full wheel remains the only
wheel distributed on PyPI. Publish the files in the specified directory together.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import lzma
import tempfile
import zipfile
from pathlib import Path

from guanlan import __version__
from guanlan.indexes import ARTICLES, FILES, REFERENCE, REVISION, articles, reference
from guanlan.indexes.install import identity, sha


def _write(zf: zipfile.ZipFile, name: str, data: bytes):
    info = zipfile.ZipInfo(name, (2020, 2, 2, 0, 0, 0))
    info.external_attr = 0o644 << 16
    zf.writestr(info, data, compress_type=zf.compression)


def _asset(path):
    return {"name": path.name, "size": path.stat().st_size, "sha256": sha(path)}


def split_wheel(wheel: Path, out: Path, data: Path) -> dict:
    """Give the alternate distribution a distinct PEP 427 build tag and RECORD."""
    if wheel.name != f"guanlan-{__version__}-py3-none-any.whl":
        raise ValueError("unexpected wheel name or version")
    program = data / wheel.name.replace("-py3-", "-1core-py3-")
    with zipfile.ZipFile(wheel) as src, zipfile.ZipFile(program, "w") as dest:
        record = next(n for n in src.namelist() if n.endswith(".dist-info/RECORD"))
        rows = io.StringIO()
        writer = csv.writer(rows, lineterminator="\n")
        for name in sorted(src.namelist()):
            if name == record:
                continue
            raw = src.read(name)
            if name in {f"guanlan/data/{x}" for x in FILES}:
                (data / Path(name).name).write_bytes(raw)
                continue
            if name.endswith(".dist-info/WHEEL"):
                raw = raw.rstrip() + b"\nBuild: 1core\n"
            _write(dest, name, raw)
            digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
            writer.writerow((name, "sha256=" + digest, len(raw)))
        writer.writerow((record, "", ""))
        _write(dest, record, rows.getvalue().encode())
    return _pack(out / (program.name + ".xz"), program.read_bytes())


def _pack(path, raw):
    path.write_bytes(lzma.compress(raw, preset=5))
    return {**_asset(path), "raw": len(raw)}


def _payload(name, path):
    if name == ARTICLES:
        return articles.encode(path)
    if name == REFERENCE:
        return reference.transport(path.read_bytes())
    return path.read_bytes()


def _bootstrap(manifest):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as app:
        _write(app, "__main__.py", b"from guanlan.indexes.install import main\nmain()\n")
        _write(app, "release.json", json.dumps(manifest, sort_keys=True).encode())
        _write(app, "guanlan/__init__.py", b"")
        for path in sorted(Path("guanlan/indexes").glob("*.py")):
            _write(app, path.as_posix(), path.read_bytes())
    return buffer.getvalue()


def _bundle(out, manifest):
    (out / "guanlan-install.pyz").write_bytes(_bootstrap(manifest))


def archive(out: Path, target: Path, *, wheels: Path | None = None, upgrade=False):
    """Package only assets pinned by the installer. Never glob stale release assets."""
    installer = (out / "guanlan-install.pyz").read_bytes()
    with zipfile.ZipFile(io.BytesIO(installer)) as bundle:
        catalog = json.loads(bundle.read("release.json"))
    files = [catalog["program"]]
    for spec in catalog["files"].values():
        if not upgrade:
            files.append(spec["full"])
        files.extend(spec["deltas"].values())
    if wheels:
        catalog["offline"] = [
            _asset(f) for f in sorted(wheels.glob("*.whl")) if not f.name.startswith("guanlan-")
        ]
        if not catalog["offline"]:
            raise ValueError("missing dependency wheels")
        installer = _bootstrap(catalog)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as dest:
        _write(dest, "guanlan-install.pyz", installer)
        for spec in files:
            file = out / spec["name"]
            if sha(file) != spec["sha256"]:
                raise ValueError("release artifact mismatch")
            _write(dest, file.name, file.read_bytes())
        if wheels:
            for spec in catalog["offline"]:
                file = wheels / spec["name"]
                _write(dest, "wheels/" + file.name, file.read_bytes())


def build(wheel: Path, out: Path, bases: list[Path]):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder)
        catalog = {
            "version": __version__,
            "revision": REVISION,
            "files": {},
            "source": f"https://github.com/shenyangs/Guanlan/releases/download/v{__version__}",
            "program": split_wheel(wheel, out, data),
        }
        for name in FILES:
            path = data / name
            key = identity(path)
            orig = sha(path)
            spec = {"identity": key, "sha256": orig, "known": {orig: key}, "deltas": {}}
            spec["full"] = _pack(out / f"{name}.xz", _payload(name, path))
            for base in bases:
                previous = base / name
                if not previous.exists():
                    continue
                old = identity(previous)
                spec["known"][sha(previous)] = old
                if name == ARTICLES and old != key:
                    delta = articles.encode(path, previous)
                    package = _pack(out / f"{name}.{old[:16]}.delta.xz", delta)
                    if package["size"] < spec["full"]["size"]:
                        spec["deltas"][old] = package
            catalog["files"][name] = spec
            print(
                name, spec["full"]["size"], [i["size"] for i in spec["deltas"].values()], flush=True
            )
        _bundle(out, catalog)
        return catalog


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base", type=Path, action="append", default=[])
    parser.add_argument("--archives", type=Path, help="also produce ready-to-unzip bundles")
    parser.add_argument(
        "--wheels", type=Path, help="dependency wheels for a platform offline bundle"
    )
    args = parser.parse_args()
    build(args.wheel, args.output, args.base)
    if args.archives:
        args.archives.mkdir(parents=True, exist_ok=True)
        archive(args.output, args.archives / f"guanlan-{__version__}-complete.zip")
        if args.base:
            archive(args.output, args.archives / f"guanlan-{__version__}-upgrade.zip", upgrade=True)
        if args.wheels:
            archive(
                args.output,
                args.archives / f"guanlan-{__version__}-offline.zip",
                wheels=args.wheels,
            )
