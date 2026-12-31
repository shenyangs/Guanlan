"""Build an immutable, Chinese article index with coarse passage co-occurrence from local HTML snapshots.

Run with PYTHONPATH=. and pass the UTF-8 input directory, URL manifest and
a new output path. Use only reviewed, publicly readable sections. No network
or access to queries, search logs, user caches or evaluation questions.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
import struct
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from guanlan.web import zh_directory as catalog
from guanlan.web import zh_sections, zh_structure
from scripts.build_zh_phrases import discover, labels


def snapshot(folder: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    return folder / f"{urlsplit(url).hostname}-{digest}.txt"


def read(folder: Path, url: str) -> str:
    file = snapshot(folder, url)
    if file.stat().st_size > 5_400_000:
        raise ValueError(f"Oversized HTML: {url}")
    return file.read_text("utf-8")


def inputs(folder: Path, urls: Iterable[str]) -> Iterator[catalog.Entry]:
    for url in sorted(set(urls)):
        if not catalog.seed_site(url):
            raise ValueError(f"Unsupported seed: {url}")
        entries = list(catalog.entries(url, read(folder, url)))
        if not entries:
            raise ValueError(f"Empty article list, check before updating: {url}")
        yield from entries


_PRACTICAL = re.compile(
    r"怎么|如何|怎样|能否|需要|技巧|教程|手把手|步骤|入门|教学|新手|制作|方法|区别|练习|解决|要点|指南|注意事项|经验|攻略|养护|规则|玩法|故障|保养|常见问题|实战|基础"
)
_SKIP = re.compile(
    r"乐谱|琴谱|吉他谱|曲谱|音频|视频|伴奏|翻弹|名曲|歌曲|歌词|图解欣赏|图片欣赏|药方|疾病|感染|价格|排行|优惠|直播|新闻|展览|几月几日|转让|市场行情|[12][09]\d\d年"
)


MAX_BODIES_PER_SITE = 2810
_FIELD_GUIDE = catalog.FIELD_GUIDE
_EXPLAINER = re.compile(
    r"什么|哪些|几[个次年月天周岁]|常见|知识|分解|对比|训练|错误|原因|选择|使用|"
    r"区别|辨别|清洁|调整|修复|安装|更换|检查|防止|详解|处理|准备|图解|解析|注意"
)
_LOW_SIGNAL = re.compile(
    r"活动回顾|大赛|开幕|决赛|冠军|获奖|明星|品牌|名家|展览|最美|欣赏|图片集|高[清价]|"
    r"报名|招募|医院|用药|治疗|功效|有毒|省钱|保值|值得买|盘点|惊人|[!?！？]{2}"
)


def body_candidates(items: Iterable[catalog.Entry], cap: int = MAX_BODIES_PER_SITE) -> list[str]:
    """Round-robin across sections. Selection does not take query strings."""
    queue: dict[str, dict[str, list[tuple[int, bytes, str]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    documents_by_url = {row.url: row for row in items}
    for row in documents_by_url.values():
        host = urlsplit(row.url).hostname or ""
        spec = catalog.site_for(row.url)
        if (
            not spec
            or (spec.accepts_article_seed and row.origin == row.url and not spec.chapters)
            or not spec.content
            or _SKIP.search(row.title)
        ):
            continue
        weight = 3 * min(3, len(set(_PRACTICAL.findall(row.title)))) + (9 <= len(row.title) <= 45)
        topic = (
            row.topic
            if not spec.topic
            else re.sub(r"(?:[-_]|&page=|\?page=)\d+(?=\.|/|$)", "", row.origin)
        )
        queue[host][topic].append((-weight, hashlib.sha256(row.url.encode()).digest(), row.url))
    # Retain the existing coverage of each section, then use the remaining
    # budget for concrete procedures and questions, including long-tail pages.
    selected = []
    for host, pool in sorted(queue.items()):
        ranked = sorted((i, *x) for values in pool.values() for i, x in enumerate(sorted(values)))
        core = [x[-1] for i, x in enumerate(ranked[: min(cap, 420)]) if i < 160 or x[1] <= -3]
        selected.extend(core)
        if cap <= 420:
            continue
        taken = set(core)
        candidates = []
        for i, _, digest, url in ranked:
            if url not in taken and (
                signals := set(_FIELD_GUIDE.findall(documents_by_url[url].title))
            ):
                candidates.append((-min(3, len(signals)), i, digest, url))
        detail = [x[-1] for x in sorted(candidates)[: cap - len(core)]]
        selected.extend(detail)
        # The first two passes favour explicitly worded guides. Use only spare
        # capacity for explanations and descriptive titles from topic sections.
        # Keeping a separate pass preserves the existing refresh manifest.
        taken.update(detail)
        remaining = cap - len(taken)
        if remaining > 0:
            extra = []
            for i, weight, digest, url in ranked:
                title = documents_by_url[url].title
                if url in taken or _LOW_SIGNAL.search(title):
                    continue
                signals = len(set(_EXPLAINER.findall(title)))
                if signals or weight < -1 or 10 <= len(title) <= 29:
                    extra.append((weight - min(3, signals), i, digest, url))
            selected.extend(x[-1] for x in sorted(extra)[: min(remaining, 640)])
    return selected


def dedup(items: Iterable[catalog.Entry]) -> dict[str, catalog.Entry]:
    unique: dict[str, catalog.Entry] = {}
    for row in items:
        if not catalog.valid_entry(row):
            raise ValueError(f"Invalid article: {row.url}")
        previous = unique.get(row.url)
        if previous is None or len(row.description) > len(previous.description):
            unique[row.url] = row
    if not unique:
        raise ValueError("Empty directory")
    return unique


Reading = str | dict[str, str]


def extract(row: catalog.Entry, page: str) -> Reading:
    spec = catalog.site_for(row.url)
    if spec and spec.chapters:
        return catalog.chapters(row, page)
    return catalog.article(row, page)[0]


def documents(
    unique: dict[str, catalog.Entry], bodies: dict[str, Reading]
) -> Iterator[tuple[catalog.Entry, str]]:
    for url in sorted(unique):
        row = unique[url]
        spec = catalog.site_for(url)
        assert spec
        # Some discussion lists embed the approved first post itself.
        # Index its local word positions, never store the original text.
        if (
            spec.accepts_article_seed and row.origin == url and not spec.chapters
        ) or spec.inline_posts:
            yield replace(row, description=""), row.description
            continue
        if spec.chapters and not spec.directory and url not in bodies:
            continue  # Never treat an answer on its own as a summary of the whole FAQ.
        body = bodies.get(url, "")
        if isinstance(body, str):
            yield row, body
        else:
            if not spec.chapters or not body:
                raise ValueError("Invalid subheadings")
            for name, part in sorted(body.items()):
                child = replace(row, title=name, description="", parent=row.title)
                if not catalog.valid_entry(child):
                    raise ValueError("Invalid heading")
                yield child, part


def fulltext(
    folder: Path, unique: dict[str, catalog.Entry], selected: set[str]
) -> dict[str, Reading]:
    # Never take free-form URLs, local user data or snippets from search results.
    if extra := selected.difference(body_candidates(unique.values())):
        raise ValueError(f"URL outside deterministic plan: {min(extra)}")
    result = {}
    for url in sorted(selected):
        row = unique[url]
        page = read(folder, url)
        body = extract(row, page)
        if not body:
            raise ValueError(f"Unusable article: {url}")
        if isinstance(body, str) and (tags := catalog.article_tags(row.title, page)):
            # Only their unordered postings survive the build. Recheck labels live.
            unique[url] = replace(row, description=" ".join((row.description, *tags)))
        result[url] = body
    return result


def sectors(body: str) -> Iterator[str]:
    size = max(180, (len(body) + 7) // 8)
    for i in range(0, len(body), size):
        yield body[max(0, i - 48) : i + size + 48]


def locality(body: str) -> dict[str, int]:
    """Eight overlapping groups, with no raw passages or exact offsets.

    A common bit supplies weak evidence that terms occurred in the same part
    of the page. Long documents deliberately lose resolution. Always verify
    against a live passage before displaying a result.
    """
    masks: dict[str, int] = {}
    for sector, block in enumerate(sectors(body)):
        for term in catalog.grams(block):
            masks[term] = masks.get(term, 0) | (1 << sector)
    return masks


# Two high bits mark a short subheading or an explicit definition in the body.
# It cannot be used as a title hit. Neither the heading nor its offset is kept.
_SUBJECT = re.compile(
    r"(?m)^(?:[（(]?(?:[一二三四五六七八九十]{1,3}|\d{1,3})[、.．)）][ \t]*|第[一二三四五六七八九十\d]{1,3}[课节章][：: ]*)?"
    r"[《【“]?(?P<label>[一-鿿a-zA-Z][一-鿿a-zA-Z0-9 ·与、-]{1,18})[》】”]?[：:]?[ \t]*\n"
    r"(?=[^\n]{8})"
)


def headings(body: str) -> set[str]:
    """Mark short standalone labels followed by prose, not item lists or keywords."""
    terms: set[str] = set()
    for match in _SUBJECT.finditer(body):
        label = match["label"].strip()
        if re.search(
            r"^(?:本文|教程|目录|版权|广告|备课|相关推荐|注意事项|阅读|上一篇|下一篇|准备工作|活动(?:目标|准备|过程)|材料|如果|然后|先将|使用方法)",
            label,
        ):
            continue
        if re.fullmatch(r"[一-鿿]{3,}[ \t]+[一-鿿]{3,}", label):
            continue
        terms.update(catalog.grams(label))
    return terms


_DEFINES = re.compile(
    # Quotation marks followed by a comma often delimit an example or a
    # search query. A comma alone is not a link to the meaning of the word.
    r"(?:[“‘【「『](?P<quoted>[一-鿿a-zA-Z0-9·]{2,12})[”’】」』]\s*"
    r"(?=[（(：:]|[，,]?\s*(?:(?:就|也|本|通常|一般|主要)?是|[泛特专]?指|即|意为|又称|俗称))"
    r"|(?:^|[。！？；\n]|所谓)[ \t]*(?:(?:\d{1,3}|[一二三四五六七八九十]{1,3})[.、．][ \t]*|[①-⑳][ \t]*)?"
    r"(?P<lead>[一-鿿a-zA-Z0-9·]{2,12}?)"
    r"(?=，?(?:[：:]|(?:就|也)?是(?:指|一种|一类)|指的是|[泛特专即]指|意为|又称|全称|[（(][^）)\n]{5,40}[)）])))"
    r"(?![：:（(，, ]*是?(?:什么|哪[个些]|怎么|如何))(?=[^\n？?]{6})"
)


def definitions(body: str) -> set[str]:
    """Only pre-existing body terms are flagged, not whole glossary entries."""
    terms: set[str] = set()
    for match in _DEFINES.finditer(body):
        terms.update(catalog.grams(match["quoted"] or match["lead"]))
    return terms


def build(
    items: Iterable[catalog.Entry], output: Path, *, bodies: dict[str, Reading] | None = None
) -> int:
    if output.exists():
        raise FileExistsError(output)
    unique = dedup(items)
    bodies = bodies or {}
    if bodies.keys() - unique.keys():
        raise ValueError("Unknown body")
    lists: dict[str, bytearray] = defaultdict(bytearray)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE articles (url TEXT, title TEXT, topic TEXT, origin TEXT, parent TEXT, body_chars INTEGER, signals BLOB, stamp BLOB, UNIQUE(url,title))"
        )
        db.execute("CREATE TABLE terms (term TEXT PRIMARY KEY, n INTEGER, ids BLOB) WITHOUT ROWID")
        db.execute("CREATE TABLE stats (documents INTEGER)")
        db.execute(
            "CREATE TABLE sections (topic TEXT, origin TEXT, PRIMARY KEY (topic,origin)) WITHOUT ROWID"
        )
        for section, origin in sorted(
            {
                (r.topic, r.origin)
                for r in unique.values()
                if len(r.topic) >= 2 and catalog.site_for(r.origin, directory=True)
            },
            key=lambda x: (len(x[1]), x),
        ):
            db.execute("INSERT OR IGNORE INTO sections VALUES (?,?)", (section, origin))
        vocabulary: dict[str, int] = {}
        docid = 0
        for docid, (row, body) in enumerate(documents(unique, bodies), 1):
            # Schema 9 adds a trailing flag byte to the section signals.
            # No words from the labelled passage are stored here.
            signals = b""
            if body:
                rules = zh_structure.activity(row.title, row.topic) and bool(zh_structure.play_rules(body))
                signals = zh_sections.encode(sectors(body)) + bytes([rules])
            db.execute(
                "INSERT INTO articles VALUES(?,?,?,?,?,?,?,?)",
                (
                    row.url,
                    row.title,
                    row.topic,
                    row.origin,
                    row.parent,
                    len(body),
                    signals,
                    catalog.body_stamp(body) if body and catalog.updatable(row) else None,
                ),
            )
            fields_by_term = catalog.postings(row)
            for word in labels(body):
                vocabulary[word] = vocabulary.get(word, 0) + 1
            if docid > 250_000:
                raise ValueError("Too many documents for article postings")
            definition_terms = definitions(body)
            labels_in_body = headings(body)
            masks = locality(body)
            for term in masks:
                fields_by_term[term] = fields_by_term.get(term, 0) | catalog.BODY
            for term, fields in fields_by_term.items():
                packed = (docid << 12) | (masks.get(term, 0) << 4) | fields
                if term in labels_in_body and term in masks:
                    packed |= 1 << 31
                if term in definition_terms and term in masks:
                    packed |= 1 << 30
                lists[term].extend(struct.pack("<I", packed))
        if not docid:
            raise ValueError("No indexable articles or subheadings")
        db.execute("INSERT INTO stats VALUES(?)", (docid,))
        for term in sorted(lists):
            raw = lists[term]
            db.execute(
                "INSERT INTO terms VALUES(?,?,?)",
                (term, len(raw) // 4, zlib.compress(raw, 6) if len(raw) > 64 else raw),
            )
        db.execute("CREATE TABLE phrases (name TEXT PRIMARY KEY, df INTEGER) WITHOUT ROWID")
        article_titles = db.execute("SELECT DISTINCT title FROM articles WHERE parent=''")
        db.executemany("INSERT INTO phrases VALUES(?,?)", discover(t for (t,) in article_titles))
        db.executemany("INSERT OR IGNORE INTO phrases VALUES(?,?)", sorted(vocabulary.items()))
        indexed = db.execute("SELECT count(DISTINCT url) FROM articles").fetchone()[0]
        db.execute("PRAGMA user_version=9")
        db.commit()
        db.execute("VACUUM INTO ?", (str(output),))
    return indexed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--bodies", type=Path, help="Subset of body_candidates with valid public snapshots"
    )
    args = parser.parse_args()
    urls = args.manifest.read_text("utf-8").splitlines()
    unique = dedup(inputs(args.folder, urls))
    bodies = (
        fulltext(args.folder, unique, set(args.bodies.read_text("utf-8").splitlines()))
        if args.bodies
        else {}
    )
    print("Articles:", build(unique.values(), args.output, bodies=bodies))
    with closing(sqlite3.connect(args.output)) as db:
        sizes = Counter(
            urlsplit(url).hostname for (url,) in db.execute("SELECT DISTINCT url FROM articles")
        )
        print("Sources:", sizes)
        print(
            "Sections with text postings:",
            db.execute("SELECT count(*) FROM articles WHERE body_chars>0").fetchone()[0],
        )


if __name__ == "__main__":
    main()
