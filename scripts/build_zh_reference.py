"""Build the bundled Chinese passage index from the pinned open DBpedia snapshot.

Run manually at package preparation time. No download or writable cache at search time.
See docs/SOURCE_ATTRIBUTION.md for source, license and changes.
"""

from __future__ import annotations

import argparse
import bz2
import hashlib
import json
import re
import struct
import zlib
from collections import defaultdict
from pathlib import Path

import opencc

SHA = "6b4123f7f59fb1af5effaa0097cef27962029be8457f52c7c3d3fdb486aea65b"
LINE = re.compile(
    r'^<http://zh.dbpedia.org/resource/([\u3400-\u9fff]{2,10})> <http://dbpedia.org/ontology/abstract> (".*")@zh \.$'
)
EXCLUDE = re.compile(
    r"(?:[0-9]{3,4}年|年生|出生|出生于|生于|逝世|成立于|院校|行政区|政区|"
    r"地级市|县级市|自治州|县辖|隶属|村委会|行政村|位于|坐落|战役|"
    r"出版社|电视剧|电影|专辑|歌词|歌曲|单曲|动画片|电视台|办事处|"
    r"足球俱乐部|代表团|公司|本列表|可以指|可指|下列|以下各|往往指以下|"
    r"患者|治疗|用药|剂量|处方|临床|药物|药品|医疗|症状|疾病|法律规定|"
    r"现任|现有|截至|迄今|目前|最新|现今|近年来|当今|第一任|担任|曾任|"
    r"https?:|[<>\[\]{}\\]|维基百科|消歧义)"
)
DEFINITION = re.compile(r"是|称|属于|一种|泛指|特指|又名|用以|用来|用于|表示|指的|为一|俗名|学名")
HAN = re.compile(r"[\u3400-\u9fff]{2,}")


def passages(source: Path):
    chars = Path(opencc.__file__).parent / "dictionary/TSCharacters.txt"
    table = {}
    for line in chars.read_text(encoding="utf-8").splitlines():
        char, *choices = line.split()
        if len(char) == 1 and choices:
            table[ord(char)] = choices[0]
    seen = set()
    with bz2.open(source, "rt", encoding="utf-8") as f:
        for line in f:
            m = LINE.match(line)
            if not m:
                continue
            original, literal = m.groups()
            title = original.translate(table)
            if title in seen or title.endswith(
                (
                    "列表",
                    "学校",
                    "大学",
                    "村",
                    "街道",
                    "铁路",
                    "车站",
                    "公路",
                    "镇",
                    "乡",
                    "公司",
                    "中学",
                    "小学",
                    "学院",
                    "桥",
                    "大厦",
                    "小行星",
                )
            ):
                continue
            text = " ".join(json.loads(literal).split()).translate(table)
            if (
                not 30 <= len(text)
                or title not in text[:26]
                or not DEFINITION.search(text[:68])
                or EXCLUDE.search(text)
            ):
                continue
            # Retain a contiguous lead, preferring complete sentences.
            if len(text) > 212:
                stop = text.rfind("。", 90, 212)
                text = text[: stop + 1] if stop >= 0 else text[:211] + "…"
            seen.add(title)
            yield original, title, text


def pack(rows, output: Path, *, magic: bytes = b"GLR1"):
    # Two sorted inverted lists per bigram. Verify the literal match after retrieval.
    title_ids = defaultdict(list)
    body_ids = defaultdict(list)
    blocks, batch = [], []
    count = 0
    for doc, row in enumerate(rows):
        original, title, text = row
        batch.append("\t".join(row))
        count += 1
        for value, index in ((title, title_ids), (text, body_ids)):
            keys = {
                (ord(a) << 16) | ord(b)
                for token in HAN.findall(value)
                for a, b in zip(token, token[1:])
            }
            for key in keys:
                index[key].append(doc)
        if len(batch) == 16:
            blocks.append(zlib.compress("\n".join(batch).encode(), 7))
            batch = []
    if batch:
        blocks.append(zlib.compress("\n".join(batch).encode(), 7))
    if count >= 65535:
        raise ValueError("change posting width before increasing the corpus")
    keys = sorted(title_ids.keys() | {k for k, ids in body_ids.items() if len(ids) <= 512})
    offsets = bytearray()
    postings = bytearray()
    start = 16 + 4 * (len(blocks) + 1) + 8 * (len(keys) + 1)
    for key in keys:
        offsets.extend(struct.pack("<II", key, start + len(postings)))
        titles = title_ids.get(key, [])
        bodies = body_ids.get(key, [])
        ids = titles + (bodies if len(bodies) <= 512 else [])
        postings.extend(struct.pack(f"<{len(ids) + 1}H", len(titles), *ids))
    offsets.extend(struct.pack("<II", 0xFFFFFFFF, start + len(postings)))
    at = start + len(postings)
    with output.open("wb") as f:
        f.write(struct.pack("<4sIII", magic, count, len(blocks), len(keys)))
        for block in blocks:
            f.write(struct.pack("<I", at))
            at += len(block)
        f.write(struct.pack("<I", at))
        f.write(offsets)
        f.write(postings)
        f.writelines(blocks)
    print(f"{count} passages, {len(keys)} posting lists, {len(blocks)} blocks, {at} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.source.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            parser.error("unexpected DBpedia zh snapshot")
    import heapq

    def priority(row):
        _, title, body = row
        # Prefer explanatory leads over lists of locations or taxonomic names.
        return (
            min(len(body), 165) // 25
            + 4
            * int(
                bool(
                    re.search(
                        r"可以|作用|特点|主要|通常|常用|一般|常见|利用|区别|方法|用途|过程|原理|使用|例如|特征|包括",
                        body,
                    )
                )
            )
            - 5 * int(bool(re.search(r"分布于|分布在|栖息于|模式产地|命名者|下辖", body)))
            - max(0, len(title) - 5)
        )

    selected = heapq.nlargest(64000, passages(args.source), key=priority)
    pack(sorted(selected, key=lambda x: x[1]), args.output)
