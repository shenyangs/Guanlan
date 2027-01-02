"""Deploy a tagged Guanlan website or verify its public HTTPS files read-only."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shlex
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ("https://guanlan.xin/", "https://www.guanlan.xin/")
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+"
FOOTER = rb"<span>\s*Guanlan v([0-9]+\.[0-9]+\.[0-9]+)\s*</span>"


class SiteError(RuntimeError):
    pass


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def git(*args: str) -> bytes:
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=45)
    if proc.returncode:
        raise SiteError(f"git {args[0]} failed; check the release tag and local production profile")
    return proc.stdout


def validate_version(version: str) -> None:
    if not re.fullmatch(VERSION, version):
        raise SiteError("expected a MAJOR.MINOR.PATCH version")


def tagged_site(version: str, *, publishing: bool = False) -> tuple[bytes, dict[str, bytes]]:
    validate_version(version)
    ref = f"refs/tags/v{version}"
    commit = git("rev-parse", "--verify", ref + "^{commit}").strip()
    if publishing:
        remote = os.getenv("GUANLAN_RELEASE_REMOTE", "origin")
        refs = git("ls-remote", "--", remote, ref, ref + "^{}", "refs/heads/main")
        tips = {name.decode(): sha for sha, name in (line.split() for line in refs.splitlines())}
        if not (
            git("rev-parse", "HEAD").strip()
            == commit
            == tips.get("refs/heads/main")
            == tips.get(ref + "^{}", tips.get(ref))
        ):
            raise SiteError("HEAD, remote main and release tag must identify the same commit")
    tree = commit.decode() + ":website"
    archive = git("archive", "--format=tar.gz", tree)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for entry in tar:
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", entry.name) or (
                set(entry.name.split("/")) & {".", ".."}
            ):
                raise SiteError("invalid archive path")
            if entry.isdir():
                continue
            if not entry.isfile() or entry.name in files:
                raise SiteError("website must contain only regular files")
            with tar.extractfile(entry) as stream:
                files[entry.name] = stream.read()
    tracked = git("ls-tree", "-rz", "--name-only", tree).decode().split("\0")
    if set(files) != set(filter(None, tracked)):
        raise SiteError("website archive differs from tag file list")
    if re.findall(FOOTER, files.get("index.html", b"")) != [version.encode()]:
        raise SiteError("website footer does not match the release tag")
    return archive, files


def fetch(url: str) -> tuple[int, bytes]:
    # No redirects, insecure TLS, alternate hosts, cache-busting query or ~/.curlrc.
    try:
        proc = subprocess.run(
            [
                "curl",
                "-q",
                "-sS",
                "--connect-timeout",
                "8",
                "--max-time",
                "20",
                "-w",
                "%{http_code}",
                url,
            ],
            capture_output=True,
            timeout=25,
        )
        if not proc.returncode:
            return int(proc.stdout[-3:]), proc.stdout[:-3]
    except (subprocess.TimeoutExpired, ValueError):
        pass
    return 0, b""


def public_checks(files: dict[str, bytes]) -> list[dict]:
    def check(pair: tuple[str, bytes]) -> dict:
        url, expected = pair
        code, body = fetch(url)
        if code == 200:
            status = "ok" if body == expected else "content_mismatch"
        elif code == 403 and re.search(rb"icp|non-compliance|" + "备案".encode(), body, re.I):
            status = "blocked_icp"
        else:
            status = "unavailable"
        return {
            "url": url,
            "status": status,
            "http_status": code,
            "bytes": len(body),
            "sha256": digest(body),
            "expected_sha256": digest(expected),
        }

    pairs = [
        (site + ("" if name == "index.html" else name), body)
        for site in SITES
        for name, body in files.items()
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(check, pairs))


def verify_public(files: dict[str, bytes], timeout: int = 0, interval: int = 15) -> None:
    deadline = time.monotonic() + timeout
    while True:
        rows = public_checks(files)
        failures = [row for row in rows if row["status"] != "ok"]
        print(f"[website] {len(rows) - len(failures)}/{len(rows)} public files matched", flush=True)
        if not failures and len(rows) == len(files) * 2 and files:
            return
        for row in failures:
            print(
                f"{row['url']} HTTP {row['http_status']} {row['status']} "
                f"expected={row['expected_sha256']} received={row['sha256']}",
                file=sys.stderr,
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SiteError("public website verification failed; do not redeploy blindly")
        time.sleep(min(interval, remaining))


def public_baseline(version: str) -> str:
    validate_version(version)
    pages = [fetch(url) for url in SITES]
    if pages[0][0] != 200 or pages[0] != pages[1]:
        raise SiteError("public homepages unavailable or different; inspect before writing")
    body = pages[0][1]
    versions = re.findall(FOOTER, body)
    if len(versions) != 1 or tuple(map(int, versions[0].split(b"."))) > tuple(
        map(int, version.split("."))
    ):
        raise SiteError("unexpected public footer or attempted downgrade")
    return digest(body)


def ssh_command() -> list[str]:
    # Only use the operator's trusted, local Git config. Never accept host arguments.
    alias = git("config", "--local", "--get", "guanlan.websiteSSH").decode().strip()
    pin = git("config", "--local", "--get", "guanlan.websiteHostSHA256").decode().strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", alias):
        raise SiteError("invalid production SSH alias")
    setting = subprocess.run(["ssh", "-G", alias], capture_output=True, timeout=12)
    config = dict(
        line.split(" ", 1) for line in setting.stdout.decode().splitlines() if " " in line
    )
    host, port = config.get("hostname", ""), config.get("port", "")
    if (
        setting.returncode
        or not re.fullmatch(r"[A-Za-z0-9.:_-]+", host)
        or not port.isdigit()
        or digest(f"{host}:{port}".encode()) != pin
    ):
        raise SiteError("production SSH endpoint does not match the local pin")
    return [
        "ssh",
        "-T",
        "-S",
        "none",
        "-oBatchMode=yes",
        "-oStrictHostKeyChecking=yes",
        "-oUpdateHostKeys=no",
        "-oForwardAgent=no",
        "-oClearAllForwardings=yes",
        "-oConnectTimeout=12",
        "-oServerAliveInterval=15",
        "-oServerAliveCountMax=3",
        f"-oHostName={host}",
        f"-oHostKeyAlias={host}",
        "-p",
        port,
        alias,
    ]


def origin(version: str, archive: bytes = b"", files: dict[str, bytes] | None = None) -> None:
    ssh = ssh_command()
    baseline = public_baseline(version)
    script = (ROOT / "scripts/website_origin.sh").read_text(encoding="utf-8")
    args = ["bash", "-c", script, "website-origin", baseline]
    if files:
        args.extend([version, "\n".join(f"{digest(body)}  {name}" for name, body in files.items())])
    else:
        args.append("preflight")
    result = subprocess.run(
        [*ssh, shlex.join(args)], input=archive, capture_output=True, timeout=240
    )
    allowed = {b"already active", b"origin switched and checked"} if files else {b"origin checked"}
    if result.returncode or result.stdout.strip().split(b"\n")[-1] not in allowed:
        if not files:
            raise SiteError(
                "read-only preflight failed; check production SSH, current and HTTPS virtual hosts"
            )
        restored = b"restored previous website" in result.stderr
        raise SiteError(
            "origin SSH or HTTPS checks failed; "
            + ("previous release restored" if restored else "inspect current before any retry")
        )
    print(
        "[website] origin verified" if files else "[website] read-only production preflight passed"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preflight", action="store_true", help="read-only check before pushing")
    modes.add_argument(
        "--verify", action="store_true", help="check public HTTPS against the tag, no SSH"
    )
    modes.add_argument(
        "--deploy", action="store_true", help="switch origin and verify both public domains"
    )
    parser.add_argument("--version", required=True)
    parser.add_argument("--timeout", type=int, default=0, help="public verification retry window")
    parser.add_argument("--interval", type=int, default=15)
    args = parser.parse_args()
    if args.timeout < 0 or args.interval < 1:
        parser.error("expected non-negative timeout and positive interval")
    try:
        if os.getenv("GUANLAN_RELEASE_SOURCE_ONLY") == "1" or any(
            os.getenv(name)
            for name in (
                "GUANLAN_RELEASE_SOURCE_SITE_URL",
                "GUANLAN_RELEASE_SITE_URLS",
                "GUANLAN_RELEASE_SITE_URL",
            )
        ):
            raise SiteError("source-only and custom website targets are unsupported")
        if args.preflight:
            origin(args.version)
        else:
            archive, files = tagged_site(args.version, publishing=args.deploy)
            if args.deploy:
                origin(args.version, archive, files)
            verify_public(files, args.timeout, args.interval)
    except (SiteError, OSError, tarfile.TarError, subprocess.TimeoutExpired) as exc:
        message = str(exc) if isinstance(exc, SiteError) else type(exc).__name__
        print(f"website release incomplete: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
