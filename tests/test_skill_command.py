"""Verify the same named payload across the CLI, installed agents, and ZIPs."""

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest
import yaml

from guanlan import cli
from guanlan.skill_assets import SKILLS, skill_files, skill_source

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("OPENCLAW_HOME", raising=False)
    monkeypatch.setenv("GUANLAN_LANG", "zh")
    return tmp_path


def run_skill(*args):
    with patch.object(sys, "argv", ["guanlan", "skill", *args]):
        cli.main()


def tree(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def test_listing_is_read_only_and_brand_is_opt_in(home, capsys):
    root = home / ".agents/skills"
    run_skill("--list")
    output = capsys.readouterr().out
    assert all(name in output and title in output for name, title in SKILLS.items())
    assert not root.exists()
    run_skill("--install")
    assert tree(root / "guanlan") == skill_files("guanlan")
    assert not (root / "brand-guanlan").exists()
    run_skill("--install", "--name", "brand-guanlan")
    brand = tree(root / "brand-guanlan")
    assert brand == skill_files("brand-guanlan")
    (root / "guanlan/notes.md").write_text("keep")
    run_skill("--install")
    assert (root / "guanlan/notes.md").read_text() == "keep"
    run_skill("--uninstall")
    assert tree(root / "guanlan") == {"notes.md": b"keep"}
    assert tree(root / "brand-guanlan") == brand
    run_skill("--uninstall", "--name", "brand-guanlan")
    assert not (root / "brand-guanlan").exists()


def test_existing_roots_and_language_priority(home, monkeypatch):
    monkeypatch.setenv("OPENCLAW_HOME", str(home / "custom"))
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    roots = [home / name / "skills" for name in (".openclaw", ".claude", "custom/.openclaw")]
    for root in roots:
        root.mkdir(parents=True)
    assert cli._install_skill()
    assert all(tree(root / "guanlan") == skill_files("guanlan", "zh") for root in roots)
    assert not (home / ".agents").exists()
    monkeypatch.delenv("GUANLAN_LANG")
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    assert cli._install_skill()
    assert cli._install_skill("brand-guanlan")
    for root in roots:
        assert tree(root / "guanlan") == skill_files("guanlan", "en")
        assert tree(root / "brand-guanlan") == skill_files("brand-guanlan")
    assert cli._uninstall_skill("brand-guanlan")
    assert all(
        (r / "guanlan/SKILL.md").exists() and not (r / "brand-guanlan").exists() for r in roots
    )


@pytest.mark.parametrize(
    "collision", ["other", "unmanaged", "symlink", "linked_ref", "linked_file"]
)
def test_refuse_to_overwrite_unrelated_assets(home, collision):
    target = home / ".claude/skills/guanlan"
    (home / ".agents/skills").mkdir(parents=True)
    external = home / "private"
    external.mkdir()
    (external / "SKILL.md").write_text("---\nname: guanlan\n---\noriginal\n")
    before = tree(external)
    target.parent.mkdir(parents=True)
    if collision == "symlink":
        target.symlink_to(external, target_is_directory=True)
    else:
        target.mkdir()
        if collision == "linked_ref":
            (target / "references").symlink_to(external, target_is_directory=True)
        elif collision == "linked_file":
            (target / "SKILL.md").symlink_to(external / "SKILL.md")
        elif collision == "other":
            (target / "SKILL.md").write_text("---\nname: someone-else\n---\n")
        else:
            (target / "references").mkdir()
            (target / "references/dev.md").write_text("original")
    original = tree(target)
    with pytest.raises(SystemExit) as exc:
        run_skill("--install")
    assert exc.value.code == 1
    cli._uninstall_skill()
    assert not (home / ".agents/skills/guanlan").exists()
    assert tree(external) == before and tree(target) == original


def test_missing_resource_does_not_erase_previous_install(home):
    assert cli._install_skill("brand-guanlan")
    before = tree(home)
    with patch("guanlan.skill_assets.skill_source", return_value=home / "missing"):
        assert not cli._install_skill("brand-guanlan")
    assert tree(home) == before
    with pytest.raises(ValueError):
        skill_files("../other")


@pytest.mark.parametrize(
    "name,lang", [("guanlan", "zh"), ("guanlan", "en"), ("brand-guanlan", "zh")]
)
def test_skill_package_contract(name, lang):
    files = skill_files(name, lang)
    manifest = files["SKILL.md"].decode()
    metadata = yaml.safe_load(manifest.split("---", 2)[1])
    assert set(metadata) == {"name", "description"} and metadata["name"] == name
    interface = yaml.safe_load(files["agents/openai.yaml"])["interface"]
    assert "$" + name in interface["default_prompt"]
    assert 25 <= len(interface["short_description"]) <= 64
    if lang == "zh":
        assert interface["display_name"] == SKILLS[name]
    else:
        assert "Web Research" in interface["display_name"]
    assert all(path in files for path in re.findall(r"\]\((references/[^)]+)\)", manifest))
    zip_name = "guanlan-en" if lang == "en" else name
    with ZipFile(ROOT / "skills" / (zip_name + ".zip")) as bundle:
        assert bundle.namelist() == sorted(f"{name}/{path}" for path in files)
        for rel, data in files.items():
            entry = bundle.getinfo(f"{name}/{rel}")
            assert bundle.read(entry) == data
            if rel.startswith("scripts/"):
                assert entry.external_attr >> 16 & 0o111 == 0o111


def test_release_artifacts_match_sources():
    subprocess.run([sys.executable, str(ROOT / "scripts/package_skills.py"), "--check"], check=True)


def test_documented_commands_parse_without_execution(home):
    with patch.object(
        argparse.ArgumentParser, "parse_args", autospec=True, side_effect=StopIteration
    ) as parse:
        with pytest.raises(StopIteration):
            cli.main()
        parser = parse.call_args[0][0]
    for path in (ROOT / "skills").rglob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("guanlan "):
                argv = shlex.split(line.split(" > ")[0])[1:]
                if "--help" in argv:
                    with pytest.raises(SystemExit) as exc:
                        parser.parse_args(argv)
                    assert exc.value.code == 0
                else:
                    parser.parse_args(argv)


def test_brand_helper_default_performs_no_install_or_smoke(home):
    script = skill_source("brand-guanlan") / "scripts/install_or_update_guanlan.sh"
    binary = home / "guanlan"
    binary.write_text('#!/bin/sh\necho "$*" >> "$HOME/log"\necho "Guanlan v1.2.3"\n')
    binary.chmod(0o755)
    env = dict(os.environ, PATH=f"{home}:/usr/bin:/bin", GUANLAN_EXPECTED_VERSION="")
    for args, status in (([], 0), (["--expected", "1.2.4"], 1), (["--mode", "invalid"], 2)):
        run = subprocess.run(["bash", str(script), *args], env=env, capture_output=True)
        assert run.returncode == status
    assert (home / "log").read_text().splitlines() == ["version", "version"]
