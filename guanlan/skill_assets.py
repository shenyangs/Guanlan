"""Shared inventory for local Skill installation and standalone downloads."""

import os
from pathlib import Path

SKILLS = {"guanlan": "观澜 · 通用搜索", "brand-guanlan": "观澜 · 品牌传播"}


def skill_source(name):
    if name not in SKILLS:
        raise ValueError(f"Unknown skill: {name}")
    package = Path(__file__).resolve().parent
    bundled = package / ("skill" if name == "guanlan" else "brand_skill")
    return bundled if bundled.is_dir() else package.parent / "skills" / name


def _check_name(content, name):
    parts = content.decode("utf-8-sig").split("---", 2)
    if len(parts) != 3 or parts[0].strip() or f"name: {name}" not in parts[1].splitlines():
        raise ValueError(f"Expected SKILL.md with name: {name}")


def skill_files(name, lang="zh"):
    """Read the complete payload before touching the target. Only ship named assets."""
    root = skill_source(name)
    english = name == "guanlan" and lang == "en"
    sources = {
        "SKILL.md": "SKILL_en.md" if english else "SKILL.md",
        "agents/openai.yaml": "agents/openai_en.yaml" if english else "agents/openai.yaml",
    }
    if name == "guanlan":
        references = ("career", "dev", "search", "social", "video", "web")
    else:
        references = ("brand-comms-workflows", "install-update", "evidence-review")
        for script in ("brief_check.py", "install_or_update_guanlan.sh"):
            sources[f"scripts/{script}"] = f"scripts/{script}"
    for ref in references:
        sources[f"references/{ref}.md"] = f"references/{ref}.md"
    files = {}
    for dest, relative in sources.items():
        path = root / relative
        if root.is_symlink() or path.parent.is_symlink() or path.is_symlink():
            raise ValueError(f"Unexpected link: {path}")
        files[dest] = path.read_bytes()
    _check_name(files["SKILL.md"], name)
    return files


def _locale():
    for key in ("GUANLAN_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.getenv(key, "").strip().lower()
        if value.startswith(("en", "zh")):
            return value[:2]
    return "zh"


def _targets(name):
    home = Path.home()
    default = home / ".agents" / "skills"
    roots = [default, home / ".openclaw" / "skills", home / ".claude" / "skills"]
    if os.getenv("OPENCLAW_HOME"):
        roots.insert(0, Path(os.environ["OPENCLAW_HOME"]).expanduser() / ".openclaw" / "skills")
    existing = list(dict.fromkeys(p.resolve() for p in roots if p.is_dir()))
    return [root / name for root in existing or [default]]


def _check_target(target, files):
    if target.is_symlink():
        raise ValueError(f"Refusing linked skill: {target}")
    for rel in files:
        path = target / rel
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError(f"Refusing linked asset: {path}")
        if path.exists() and not path.is_file():
            raise ValueError(f"Expected file: {path}")
    marker = target / "SKILL.md"
    if marker.exists():
        _check_name(marker.read_bytes(), target.name)
    elif any((target / rel).exists() for rel in files):
        raise ValueError(f"Unmanaged files in {target}")


def _write(target, files):
    import tempfile

    # Stage beside the destination to avoid partial files across filesystems.
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        for rel, data in files.items():
            staged = Path(tmp) / rel
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(data)
            staged.chmod(0o755 if rel.startswith("scripts/") else 0o644)
        for rel in sorted(files, key=lambda path: path == "SKILL.md"):
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / rel).replace(target / rel)


def _remove(target, files):
    # Only remove distributed files. Leave unrelated local notes and sibling skills alone.
    for rel in files:
        (target / rel).unlink(missing_ok=True)
    for path in {target / Path(rel).parent for rel in files if "/" in rel}:
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    if not any(target.iterdir()):
        target.rmdir()


def installed_targets(name):
    return [t for t in _targets(name) if (t / "SKILL.md").exists()]


def manage_skill(name, *, remove=False):
    try:
        files = skill_files(name, _locale())
        targets = installed_targets(name) if remove else _targets(name)
        for target in targets:
            _check_target(target, files)
        if not targets:
            print(f"No {name} skill installations found.")
        for target in targets:
            if remove:
                _remove(target, files)
                print(f"Skill removed: {target}")
            else:
                _write(target, files)
                print(f"Skill installed: {target}")
    except (OSError, ValueError) as exc:
        print(f"Could not {'remove' if remove else 'install'} {name}: {exc}")
        return False
    return True
