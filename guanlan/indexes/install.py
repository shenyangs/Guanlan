"""Standard-library bootstrap. Runs before a package manager replaces 0.11.0.

Only the trusted release zipapp supplies the artifact list, hashes and limits.
Transport (including a local offline mirror) supplies opaque, untrusted bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import uuid
import zipfile
from contextlib import contextmanager, suppress
from http.client import HTTPException
from importlib import metadata
from pathlib import Path

from . import (
    ARTICLES,
    FILES,
    MIN_REVISION,
    REFERENCE,
    articles,
    download,
    read_pointer,
    reference,
    store,
)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(source: str, item: dict, folder: Path) -> Path:
    name = item["name"]
    if name != Path(name).name or name in {"", ".", ".."}:
        raise ValueError("invalid release file name")
    dest = folder / name
    if "://" in source:
        part = download.receive(source.rstrip("/") + "/" + name, item, folder.parent / "downloads")
        print(f"已校验 {name} {item['size']} bytes", flush=True)
        return part
    stream = (Path(source) / name).open("rb")
    remaining = item["size"]
    digest = hashlib.sha256()
    with stream, dest.open("xb") as out:
        while chunk := stream.read(min(1024 * 1024, remaining + 1)):
            remaining -= len(chunk)
            if remaining < 0:
                raise ValueError(f"{name} 长度超限")
            digest.update(chunk)
            out.write(chunk)
    if remaining or digest.hexdigest() != item["sha256"]:
        raise ValueError(f"{name} 长度或 SHA-256 不符")
    print(f"已校验 {name} {item['size']} bytes", flush=True)
    return dest


def _unpack(path: Path, item: dict) -> bytes:
    decoder = lzma.LZMADecompressor(memlimit=128 << 20)
    raw = decoder.decompress(path.read_bytes(), max_length=item["raw"] + 1)
    if len(raw) != item["raw"] or not decoder.eof or decoder.unused_data:
        raise ValueError("索引包长度或边界不符")
    return raw


def identity(path: Path) -> str:
    if path.name == REFERENCE:
        return reference.fingerprint(reference.compact(path.read_bytes()))
    if path.name == ARTICLES:
        return articles.fingerprint(path)
    return sha(path)


def _atomic(root: Path, name: str, info: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=root, delete=False) as stream:
        json.dump(info, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, root / name)


@contextmanager
def _lock(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "update.lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _prepare(manifest, acquire, stage, prior, program_only):
    """Write only to staging. Never modify an active SQLite/mmap inode."""
    folder = stage / "indexes"
    folder.mkdir()
    files = {}
    revision = manifest["revision"]
    for name in FILES:
        spec = manifest["files"][name]
        output = folder / name
        old = prior / name if prior else None
        digest = sha(old) if old and old.is_file() else None
        known = spec["known"].get(digest)
        if digest and not known and name == ARTICLES:
            # A valid portable reconstruction can have a different SQLite
            # layout, so compare the sorted logical data against pinned ids.
            known = identity(old)
        if digest and not known and name == REFERENCE:
            known = identity(old)
        if program_only:
            if not known or known not in spec["known"].values():
                raise ValueError("没有可复用的完整资料，请运行完整安装器")
            if known != spec["identity"]:
                revision = MIN_REVISION
            shutil.copyfile(old, output)
        elif known == spec["identity"]:
            if name == REFERENCE and digest != spec["sha256"]:
                output.write_bytes(reference.compact(old.read_bytes()))
            else:
                shutil.copyfile(old, output)
            print(f"本地复用 {name}", flush=True)
        else:
            delta = spec.get("deltas", {}).get(known)
            if digest and not delta and known not in spec["known"].values():
                raise ValueError(f"无法验证 {name} 基线，未自动下载全包。可用 --full 修复")
            item = delta or spec["full"]
            raw = _unpack(acquire(item), item)
            if name == ARTICLES:
                articles.restore(
                    raw, output, old if delta else None, verified_copy=digest in spec["known"]
                )
            elif name == REFERENCE:
                reference.restore(raw, output)
            else:
                output.write_bytes(raw)
            del raw
        result = sha(output)
        if program_only and result != digest:
            raise ValueError("复制资料时基线已改变")
        if not program_only and result != spec["sha256"] and identity(output) != spec["identity"]:
            raise ValueError(f"{name} 重建结果不匹配")
        stat = output.stat()
        files[name] = {
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "sha256": result,
            "identity": known if program_only else spec["identity"],
        }
    return {"revision": revision, "directory": uuid.uuid4().hex, "files": files}


def _installed(uv: bool):
    if uv:
        location = (
            Path(subprocess.check_output(["uv", "tool", "dir"], text=True).strip()) / "guanlan"
        )
        libs = [location / "Lib/site-packages", *location.glob("lib/python*/site-packages")]
        return next(
            (
                d
                for d in metadata.distributions(path=list(map(str, libs)))
                if d.name.lower() == "guanlan"
            ),
            None,
        )
    try:
        return metadata.distribution("guanlan")
    except metadata.PackageNotFoundError:
        return None


def _install_program(path: Path, installed, uv: bool, root: Path, *, offline: Path | None = None):
    if uv:
        # uv records the local wheel URL in its tool receipt. Keep that URL valid.
        cache = root / "programs" / sha(path)
        cache.mkdir(parents=True, exist_ok=True)
        cached = cache / path.name
        os.replace(path, cached)
        cmd = ["uv", "tool", "install", "--force", "--upgrade", "--refresh"]
        if offline:
            cmd += ["--no-index", "--find-links", str(offline), "--no-python-downloads"]
        if installed and installed.locate_file("mcp/__init__.py").is_file():
            cmd += ["--with", "mcp[cli]>=1.26,<2"]
        subprocess.run([*cmd, str(cached)], check=True)
        return
    if installed and (installed.read_text("INSTALLER") or "").strip() != "pip":
        raise ValueError("请使用原安装工具。uv 工具安装请使用 --uv")
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "--disable-pip-version-check",
        "install",
        "--force-reinstall",
    ]
    if offline:
        cmd += ["--no-index", "--find-links", str(offline)]
    if installed:
        from email.parser import BytesParser

        with zipfile.ZipFile(path) as zf:
            meta = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
            requires = BytesParser().parsebytes(zf.read(meta)).get_all("Requires-Dist", [])
        if sorted(installed.requires or []) == sorted(requires):
            subprocess.run(
                [sys.executable, "-m", "pip", "--disable-pip-version-check", "check"], check=True
            )
            cmd += ["--no-deps", "--no-index"]
    subprocess.run([*cmd, str(path)], check=True)


def install(manifest, source: str, *, index_only=False, program_only=False, full=False, uv=False):
    root = store()
    revision = manifest["revision"]
    with _lock(root), tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        # Keep verified downloads across interruptions, including a later pip/uv failure.
        downloads = []

        def acquire(item):
            archive = fetch(source, item, stage)
            if "://" in source:
                downloads.append(archive)
            return archive

        installed = _installed(uv)
        bundled = installed.locate_file("guanlan/data") if installed else None
        if index_only and (not installed or not (bundled.parent / "indexes/__init__.py").is_file()):
            raise ValueError("请先安装支持独立索引的观澜")
        if (
            installed
            and not index_only
            and tuple(map(int, installed.version.split(".")))
            > tuple(map(int, manifest["version"].split(".")))
        ):
            raise ValueError("不自动降级程序")
        active = read_pointer(root, "current.json")
        if active and active[1]["revision"] > revision:
            raise ValueError("不自动降级索引")
        same = (
            active
            and (active[1]["revision"] == revision or program_only)
            and all(
                sha(active[0] / f) == active[1]["files"][f]["sha256"]
                and (
                    active[1]["files"][f].get("identity") == manifest["files"][f]["identity"]
                    or (
                        program_only
                        and active[1]["files"][f].get("identity")
                        in manifest["files"][f]["known"].values()
                    )
                )
                for f in FILES
            )
        )
        if same and not full:
            data = None
            revision = active[1]["revision"]
        else:
            if not full and (root / "current.json").exists() and not active:
                raise ValueError("本地索引不完整，请用 --full 修复")
            prior = None if full else (active[0] if active else bundled)
            data = _prepare(manifest, acquire, stage, prior, program_only)
            revision = data["revision"]
        program = None
        offline = None
        if not index_only and (full or not installed or installed.version != manifest["version"]):
            archive = acquire(manifest["program"])
            program = stage / Path(manifest["program"]["name"]).stem
            program.write_bytes(_unpack(archive, manifest["program"]))
            if "offline" in manifest:
                if "://" in source:
                    raise ValueError("离线安装请使用解压后的本地目录")
                offline = stage / "wheels"
                offline.mkdir()
                for spec in manifest["offline"]:
                    fetch(str(Path(source) / "wheels"), spec, offline)
        if data:
            os.replace(stage / "indexes", root / data["directory"])
            # First-use fallback for the new executable even if interrupted
            # between package installation and publishing current.json.
            if program and not active:
                _atomic(root, f"{revision}.json", data)
        if program:
            _install_program(program, installed, uv, root, offline=offline)
            current = _installed(uv)
            if current is None or current.version != manifest["version"]:
                raise ValueError("程序版本校验失败")
        if data:
            if active:
                _atomic(root, "previous.json", active[1])
            _atomic(root, "current.json", data)
            _atomic(root, f"{revision}.json", data)
        for part in downloads:
            with suppress(OSError):
                part.unlink()
        print(
            f"观澜 {installed.version if index_only else manifest['version']} · 索引 {revision} 就绪"
        )


def main():
    parser = argparse.ArgumentParser(description="观澜安装与增量升级")
    parser.add_argument("--source", help="本地离线包目录或 HTTPS 镜像")
    parser.add_argument("--uv", action="store_true", help="使用 uv tool 安装")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--index-only", action="store_true", help="只更新资料")
    mode.add_argument("--program-only", action="store_true", help="只更新程序，要求本地资料齐全")
    mode.add_argument("--full", action="store_true", help="忽略旧资料，完整重装")
    args = parser.parse_args()
    with zipfile.ZipFile(sys.argv[0]) as archive:
        catalog = json.loads(archive.read("release.json"))
    folder = Path(sys.argv[0]).resolve().parent
    adjacent = (folder / catalog["program"]["name"]).is_file()
    try:
        install(
            catalog,
            args.source or (str(folder) if adjacent else catalog["source"]),
            index_only=args.index_only,
            program_only=args.program_only,
            full=args.full,
            uv=args.uv,
        )
    except (
        ValueError,
        OSError,
        subprocess.CalledProcessError,
        lzma.LZMAError,
        HTTPException,
        sqlite3.Error,
        struct.error,
    ) as exc:
        raise SystemExit(f"安装未完成，请检查网络、安装环境和可用空间后重试。{exc}") from None
