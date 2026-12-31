"""Convert the text of licensed Blender manual chapters into searchable sections.

Maintainers only. Work on an official offline ZIP, in memory per HTML document.
No Blender install, files extracted to disk, external scripts, examples or assets.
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

from bs4 import BeautifulSoup, Tag

BASE = "https://docs.blender.org/manual/zh-hans/4.5/"
_PREFIX = "blender_manual_v450_zh-hans.html/"
_CHAPTERS = (
    "animation/",
    "grease_pencil/",
    "video_editing/",
    "editors/graph_editor/",
    "editors/nla/",
    "editors/dope_sheet/",
    "editors/timeline.html",
    "render/output/",
)
_PARTS = {
    "keyframes": "关键帧",
    "drivers": "驱动器",
    "armatures": "骨架",
    "bones": "骨骼",
    "constraints": "约束",
    "shape_keys": "形态键",
    "animation": "动画",
    "grease_pencil": "蜡笔",
    "graph_editor": "曲线编辑器",
    "dope_sheet": "摄影表",
    "nla": "非线性动画",
    "video_editing": "视频编辑",
    "output": "输出",
    "posing": "姿态",
    "motion_paths": "运动路径",
}


def _plain(tag: Tag) -> str:
    return " ".join(tag.get_text().split())


def _text(section: Tag) -> str:
    output: list[str] = []
    for node in section.find_all(["dt", "dd", "p", "tr"]):
        if node.find_parent("section") is not section:
            continue
        if node.find_parent(["tr", "dd", "dt"]) or "admonition-title" in (node.get("class") or ()):
            continue
        text = _plain(node)
        if not text or re.search(r"\bbpy\.|\.py\b|^>>|^https?://", text, re.I):
            continue
        if node.name == "dd" and output and output[-1].endswith((":", "：")):
            output[-1] += text
        else:
            output.append(text)
    return "\n".join(output)


def _records(path: str, page: str) -> Iterator[dict[str, str]]:
    fragment = page.partition('<article role="main"')[2].partition("</article>")[0]
    if not fragment:
        raise ValueError(f"No article in {path}")
    soup = BeautifulSoup("<article " + fragment + "</article>", "html.parser")
    if not soup.h1 or soup.select_one(
        "pre,script,.highlight-python,.highlight-default,.literal-block"
    ):
        return
    skip = {id(el.find_parent("section")) for el in soup.select("code,.math,.download")}
    for junk in soup.select(
        "svg,.headerlink,figure,figcaption,nav,iframe,video,style,aside,.toctree-wrapper,.seealso,.math,code,.download"
    ):
        junk.decompose()
    parent = next((_PARTS[x] for x in reversed(path.split("/")[:-1]) if x in _PARTS), "")
    page_title = _plain(soup.h1)
    for section in soup.select("section[id]"):
        if id(section) in skip:
            continue
        heading = section.find(re.compile("^h[1-5]$"), recursive=False)
        if not heading:
            continue
        title = _plain(heading)
        body = _text(section)
        if not 40 <= len(body) <= 12000 or len(re.findall("[一-鿿]", body)) < 0.31 * len(body):
            continue
        if re.search(r"版[权權]|©|版权所有|CC BY|GNU |[Ll]icense|[\x00-\x08\ufffd]", body):
            continue
        labels = [
            x
            for x in dict.fromkeys([page_title, title])
            if x and x not in {"介绍", "简介", "引言", "参考"}
        ]
        if parent and not any(parent in x for x in labels):
            labels.insert(0, parent)
        if not labels or len(" ".join(labels)) > 90:
            continue
        yield {
            "title": "Blender 4.5 · " + " · ".join(labels),
            "url": BASE + path + "#" + quote(str(section["id"]), safe="-_"),
            "text": body,
            "source": "Blender Documentation Team · Blender 4.5 Manual",
            "license": "CC-BY-SA-4.0",
        }


def manual(archive: Path) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(archive) as z:
        notice = z.read(_PREFIX + "copyright.html").decode("utf8")
        if not all(
            mark in notice
            for mark in ("Blender Documentation Team", "creativecommons.org/licenses/by-sa/4.0")
        ):
            raise ValueError("Check upstream licence before proceeding")
        for info in sorted(z.infolist(), key=lambda e: e.filename):
            name = info.filename
            path = name.removeprefix(_PREFIX)
            if (
                path == name
                or not path.startswith(_CHAPTERS)
                or not re.fullmatch(r"[a-z0-9_/-]+\.html", path)
            ):
                continue
            if path.endswith("/index.html") or "scripting" in path or "python" in path:
                continue
            if not 0 < info.file_size <= 1800000:
                raise ValueError(path)
            yield from _records(path, z.read(info).decode("utf8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path, help="New .jsonl.gz, CC BY-SA 4.0")
    args = parser.parse_args()
    rows = list(manual(args.archive))
    if not rows or len(rows) != len({r["url"] for r in rows}):
        raise ValueError("Check chapter count and anchors")
    raw = "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows
    ).encode()
    with args.output.open("xb") as out:
        out.write(gzip.compress(raw, compresslevel=9, mtime=0))
    print(len(rows), "records, uncompressed SHA-256", hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
