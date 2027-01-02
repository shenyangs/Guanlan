#!/usr/bin/env python3
"""Build reproducible Skill archives, or compare their contents without rewriting."""

import argparse
import io
import stat
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from guanlan.skill_assets import skill_files  # noqa: E402

BUNDLES = (("guanlan", "zh"), ("guanlan", "en"), ("brand-guanlan", "zh"))


def build(name, lang):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for relative, data in sorted(skill_files(name, lang).items()):
            entry = ZipInfo(f"{name}/{relative}")
            entry.create_system = 3
            mode = 0o755 if relative.startswith("scripts/") else 0o644
            entry.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def contents(path):
    with ZipFile(path) as archive:
        return [(i.filename, i.external_attr, archive.read(i)) for i in archive.infolist()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="compare unpacked files, paths and modes"
    )
    args = parser.parse_args()
    for name, lang in BUNDLES:
        suffix = "-en" if lang == "en" else ""
        path = ROOT / "skills" / f"{name}{suffix}.zip"
        expected = build(name, lang)
        if args.check:
            try:
                if contents(path) != contents(io.BytesIO(expected)):
                    raise ValueError("files differ")
            except (OSError, BadZipFile, ValueError) as exc:
                sys.exit(f"{path.name}: {exc}. Run python3 scripts/package_skills.py")
        else:
            path.write_bytes(expected)
        print(f"{path.name} OK")


if __name__ == "__main__":
    main()
