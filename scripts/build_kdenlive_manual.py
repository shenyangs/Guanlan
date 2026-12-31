"""Read the Chinese KDE Kdenlive offline manual, preserving section permalinks.

Maintainer input only. No media, HTML or executable content is extracted to disk.
See docs/MANUALS_ATTRIBUTION.md for original credits, licensing and modifications.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from bs4 import BeautifulSoup

BASE = "https://docs.kdenlive.org/zh_CN/"
SHA256 = "c6e824c5999cf41df0a7c0e54dbd8b6a898eea20634b6f09da3ee001019af9a2"
_CHAPTERS = (
    "compositing",
    "cutting_and_assembling",
    "effects_and_filters",
    "exporting",
    "getting_started",
    "project_and_asset_management",
    "troubleshooting",
    "user_interface",
    "working_with_audio",
)
_HAN = re.compile(r"[\u3400-\u9fff]")


def sections(archive: Path) -> Iterator[dict[str, str]]:
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unreviewed edition of the Kdenlive manual")
    with zipfile.ZipFile(archive) as book:
        for path in sorted(book.namelist()):
            stem = path.removesuffix(".xhtml")
            if path == stem or stem.split("/")[0] not in _CHAPTERS:
                continue
            soup = BeautifulSoup(book.read(path).decode("utf-8"), "html.parser")
            for tag in soup.select(
                "nav, aside, script, style, figure, table, .toctree-wrapper, .literal-block-wrapper"
            ):
                tag.decompose()
            for section in soup.select("section[id]"):
                heading = section.find(re.compile("^h[1-6]$"), recursive=False)
                if not heading:
                    continue
                label = heading.get_text(" ", strip=True)
                text = []
                for paragraph in section.select("p"):
                    if paragraph.find_parent("section") is not section:
                        continue
                    line = " ".join(paragraph.get_text(" ", strip=True).split())
                    if len(_HAN.findall(line)) < max(6, len(line) // 5):
                        continue
                    if re.search("copyright|licensed|许可协议|版权所有", line, re.I):
                        continue
                    text.append(line)
                joined = "\n".join(text)
                if not _HAN.search(label) or len(_HAN.findall(joined)) < 45:
                    continue
                yield {
                    "title": f"Kdenlive · {label}",
                    "url": BASE + quote(stem, safe="/+") + ".html#" + quote(str(section["id"])),
                    "text": joined,
                    "source": "Kdenlive Manual",
                    "license": "CC BY-SA 4.0",
                }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("epub", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = list(sections(args.epub))
    raw = "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in records
    ).encode()
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(raw, mtime=0))
    print(len(records), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
