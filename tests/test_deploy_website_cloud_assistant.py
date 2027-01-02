"""Production release safeguards, including a local run of the remote switch."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import website_release as web

ROOT = Path(__file__).resolve().parents[1]
OLD = b"<span>Guanlan v1.2.2</span>"
NEW = b"<span>Guanlan v1.2.3</span>"


@pytest.fixture
def site(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    monkeypatch.setattr(web, "ROOT", tmp_path)
    git("init", "-b", "main")
    git("config", "user.name", "test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "tag.gpgsign", "false")
    (tmp_path / "website/assets").mkdir(parents=True)
    (tmp_path / "website/index.html").write_bytes(NEW)
    (tmp_path / "website/assets/x.png").write_bytes(b"\x00\xff")
    git("add", "website")
    git("commit", "-m", "test")
    git("tag", "-a", "v1.2.3", "-m", "release")
    git("remote", "add", "origin", str(tmp_path))
    monkeypatch.setenv("GUANLAN_RELEASE_REMOTE", "origin")
    return tmp_path


def test_tag_archive_ignores_worktree_and_requires_remote_main(site):
    (site / "website/index.html").write_bytes(b"unreleased")
    (site / "website/preview.png").write_bytes(b"secret")
    assert web.tagged_site("1.2.3", publishing=True)[1] == {
        "index.html": NEW,
        "assets/x.png": b"\x00\xff",
    }
    web.git("commit", "-am", "changed")
    with pytest.raises(web.SiteError, match="same commit"):
        web.tagged_site("1.2.3", publishing=True)
    with pytest.raises(web.SiteError):
        web.tagged_site("6.6.6")


@pytest.mark.parametrize("version", ["v1.2.3", "1.2", "1.2.3;echo x", "1.2.3\nx"])
def test_bad_versions_never_reach_git_or_ssh(version):
    with pytest.raises(web.SiteError):
        web.tagged_site(version)


def test_cloud_and_raw_target_entrypoints_fail_closed():
    for cmd in (
        [sys.executable, "scripts/deploy_website_cloud_assistant.py", "--version", "1.2.3"],
        ["bash", "scripts/deploy_website_ecs.sh", "someone@invalid.example"],
        ["bash", "scripts/deploy_website_ecs.sh"],
    ):
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True)
        assert result.returncode != 0


def test_no_ssh_on_verify_and_binary_asset_mismatch_is_fatal(site, monkeypatch):
    monkeypatch.setattr(web, "ssh_command", lambda: pytest.fail("unexpected ssh"))
    monkeypatch.setattr(sys, "argv", ["website_release", "--verify", "--version", "1.2.3"])
    pages = {base: NEW for base in web.SITES}
    pages.update({base + "assets/x.png": b"\x00\xff" for base in web.SITES})
    monkeypatch.setattr(web, "fetch", lambda url: (200, pages[url]))
    assert web.main() == 0
    pages[web.SITES[1] + "assets/x.png"] = b"\x00\xef"
    assert web.main() == 1


@pytest.mark.parametrize("status,body", [(301, OLD), (200, NEW), (200, b"login"), (0, b"")])
def test_public_disagreement_blocks_write(status, body, monkeypatch):
    monkeypatch.setattr(
        web, "fetch", lambda url: (200, OLD) if url == web.SITES[0] else (status, body)
    )
    with pytest.raises(web.SiteError):
        web.public_baseline("1.2.3")


def test_wrong_host_missing_profile_and_downgrade_are_rejected(site, monkeypatch):
    with pytest.raises(web.SiteError):
        web.ssh_command()
    web.git("config", "--local", "guanlan.websiteSSH", "alias")
    web.git("config", "--local", "guanlan.websiteHostSHA256", web.digest(b"correct:22"))
    monkeypatch.setattr(
        web,
        "git",
        lambda *args: b"alias" if args[-1].endswith("SSH") else web.digest(b"correct:22").encode(),
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=b"hostname obsolete\nport 22\n"),
    )
    with pytest.raises(web.SiteError, match="pin"):
        web.ssh_command()
    monkeypatch.setattr(web, "fetch", lambda url: (200, NEW))
    with pytest.raises(web.SiteError, match="downgrade"):
        web.public_baseline("1.2.2")


def test_public_retry_never_redeploys(site, monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["website_release", "--deploy", "--version", "1.2.3", "--timeout", "1"]
    )
    monkeypatch.setattr(web.time, "sleep", lambda _: None)
    calls = []
    monkeypatch.setattr(web, "origin", lambda *args: calls.append("origin"))
    real_checks = web.public_checks

    def checks(files):
        calls.append("check")
        return real_checks(files)

    monkeypatch.setattr(web, "public_checks", checks)
    monkeypatch.setattr(
        web,
        "fetch",
        lambda url: (
            200,
            b"stale" if len(calls) == 2 else (NEW if url.endswith("/") else b"\x00\xff"),
        ),
    )
    assert web.main() == 0
    assert calls == ["origin", "check", "check"]


@pytest.fixture
def origin(site, monkeypatch):
    base = site / "origin"
    previous = base / "releases/previous"
    previous.mkdir(parents=True)
    (previous / "index.html").write_bytes(OLD)
    (base / "current").symlink_to(previous)
    tools = site / "bin"
    tools.mkdir()

    def tool(name, code):
        path = tools / name
        path.write_text("#!/usr/bin/env bash\nset -eu\n" + code)
        path.chmod(0o755)

    tool(
        "curl",
        """
url="${!#}"
[[ "$*" == *"--resolve "*":443:127.0.0.1"* ]]
case "$url" in
  https://www.guanlan.xin/assets/x.png) if [[ "$FAIL" = asset ]]; then printf stale200; exit; fi ;;
  https://www.guanlan.xin/) if [[ "$FAIL" = before ]]; then printf wrong200; exit; fi ;;
esac
file="$(echo "$url" | cut -d/ -f4-)"
cat "current/${file:-index.html}"
printf 200
""",
    )
    if sys.platform == "darwin":
        tool(
            "mv",
            """test "$1" = -Tf
exec python3 -c 'import os,sys; os.replace(*sys.argv[1:])' "$2" "$3"
""",
        )
        tool("sha256sum", 'exec shasum -a 256 "$@"\n')
        tool("flock", 'test "$1" = -n && test "$2" = 9\n')
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    script = (ROOT / "scripts/website_origin.sh").read_text()
    assert script.count("cd /var/www/guanlan-site") == 1
    script = script.replace("cd /var/www/guanlan-site", "cd " + shlex.quote(str(base)))
    (site / "scripts").mkdir()
    (site / "scripts/website_origin.sh").write_text(script)
    monkeypatch.setattr(web, "ssh_command", lambda: ["bash", "-c"])
    monkeypatch.setattr(web, "fetch", lambda url: (200, (base / "current/index.html").read_bytes()))
    monkeypatch.setenv("FAIL", "")
    return base


def test_real_origin_preflight_atomic_switch_and_repeat(origin):
    current = origin / "current"
    web.origin("1.2.3")
    assert len(list((origin / "releases").iterdir())) == 1
    archive, files = web.tagged_site("1.2.3")
    web.origin("1.2.3", archive, files)
    assert (current / "index.html").read_bytes() == NEW
    assert (origin / "releases/previous/index.html").read_bytes() == OLD
    web.origin("1.2.3", archive, files)
    assert len(list((origin / "releases").iterdir())) == 2


@pytest.mark.parametrize("fault", ["before", "baseline", "corrupt", "asset"])
def test_origin_failure_never_leaves_bad_release_active(origin, monkeypatch, fault):
    monkeypatch.setenv("FAIL", fault)
    archive, files = web.tagged_site("1.2.3")
    if fault == "corrupt":
        files["assets/x.png"] = b"wrong checksum"
    if fault == "baseline":
        monkeypatch.setattr(web, "fetch", lambda url: (200, NEW))
    with pytest.raises(web.SiteError, match="restored" if fault == "asset" else "failed"):
        web.origin("1.2.3", archive, files)
    assert (origin / "current").resolve() == origin / "releases/previous"
    if fault in {"before", "baseline"}:
        assert len(list((origin / "releases").iterdir())) == 1


@pytest.mark.parametrize("name", ["SOURCE_ONLY", "SITE_URL", "SITE_URLS", "SOURCE_SITE_URL"])
def test_legacy_site_settings_fail_before_any_connection(monkeypatch, name):
    monkeypatch.setenv("GUANLAN_RELEASE_" + name, "1")
    monkeypatch.setattr(sys, "argv", ["website_release", "--preflight", "--version", "1.2.3"])
    monkeypatch.setattr(web, "origin", lambda *args: pytest.fail("attempted connection"))
    assert web.main() == 1


def test_empty_ssh_success_is_not_a_preflight_pass(monkeypatch):
    monkeypatch.setattr(web, "ssh_command", lambda: ["true"])
    monkeypatch.setattr(web, "fetch", lambda url: (200, OLD))
    with pytest.raises(web.SiteError, match="failed"):
        web.origin("1.2.3")


def test_publish_refuses_unverified_origin_before_push(tmp_path):
    # Execute the real release entrypoint with no network and a recording git stub.
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (tmp_path / "pyproject.toml").write_text('version = "1.2.3"\n')

    def executable(name, code):
        path = scripts / name
        path.write_text("#!/bin/bash\nset -eu\n" + code)
        path.chmod(0o755)

    executable("release_gate.sh", "exit 0\n")
    executable(
        "git",
        """
printf '%s\\n' "$*" >> git.log
case "$1" in
  branch) echo main ;;
  diff) exit 0 ;;
  rev-parse|ls-remote) exit 1 ;;
  *) exit 42 ;;
esac
""",
    )
    executable(
        "deploy_website_ecs.sh",
        'echo "$*" > site.log\nexit 37\n',
    )
    (scripts / "publish_release.sh").write_bytes((ROOT / "scripts/publish_release.sh").read_bytes())
    result = subprocess.run(
        ["/bin/bash", "scripts/publish_release.sh"],
        cwd=tmp_path,
        env={"PATH": f"{scripts}:/usr/bin:/bin"},
        capture_output=True,
    )
    assert result.returncode == 37
    assert (tmp_path / "site.log").read_text().strip() == "--preflight --version 1.2.3"
    assert "push" not in (tmp_path / "git.log").read_text()
