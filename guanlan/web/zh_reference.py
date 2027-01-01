"""Read-only, memory-mapped Chinese title and passage index. No network or per-user state."""

from __future__ import annotations

import math
import mmap
import re
import struct
import zlib
from collections import defaultdict
from functools import lru_cache
from heapq import nlargest
from urllib.parse import quote

from guanlan.indexes import data_dir
from guanlan.web import zh_local, zh_passages, zh_terms
from guanlan.web.search_types import SearchResult

_DATA = data_dir() / "zh_reference.bin"
_HAN = re.compile(r"[\u3400-\u9fff]{2,}")
_SKIP = re.compile(
    r"最新|今年|近期|现在|本周|今天|今日|明天|实时|新闻|发布|公告|价格|多少钱|"
    r"政策|申请|开放时间|办理|费用|报名|地址|联系电话|补贴|网点|售票|法规|法律|指南更新|推荐购买|预约|购票|路线|几点|时刻表|"
    r"症状|就医|医疗|剂量|服用|治疗|处方|急救|中毒|用药|婴儿|孕妇|"
    r"网址|下载|登录|官网|排行榜|(?:19|20)[0-9]{2}|[:：]|https?://"
)
_GLOSS = re.compile(
    r"^(?:请问)?(?:什么是|什么叫做?|何谓)?([\u3400-\u9fff]{2,10}?)(?:是什么意思|是什么|指什么|什么意思|的定义|的含义|是啥)?$"
)
_CONTEXT = re.compile(
    r"^(?:在|请问)?(?P<area>[a-zA-Z0-9\u3400-\u9fff]{2,12}?)(?:当中|里面|里|中的?|的)(?:的|说的|所说的|指的)?"
    r"(?:(?:什么是|什么叫做?)(?P<head>[\u3400-\u9fff]{2,12})|"
    r"(?P<term>[\u3400-\u9fff]{2,12}?)(?:是什么意思|是什么|指什么|是指什么|什么意思|指的是什[么麼]|是啥|的含义))$"
)
_IGNORE = re.compile(
    r"如何|怎么|什么|为何|为什么|可以|一般|应该|常见|是否|需要|适合|区别|区别是|原理|指的是|有哪些|的|还是|哪个|比较|不同|能否|用来|正确|时候|步骤|方法"
)
_COMPARE = re.compile(r"区别|区分|对比|不同|比较|相比|还是|差别")


def eligible(query: str) -> bool:
    return bool(2 <= len(query) <= 96 and _HAN.search(query) and not _SKIP.search(query))


@lru_cache(maxsize=1)
def _index() -> mmap.mmap:
    with _DATA.open("rb") as f:
        return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


def _posting(
    data: mmap.mmap, base: int, size: int, key: int
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    lo, hi = 0, size
    while lo < hi:
        mid = (lo + hi) // 2
        if struct.unpack_from("<I", data, base + mid * 8)[0] < key:
            lo = mid + 1
        else:
            hi = mid
    if lo >= size:
        return (), ()
    found, start, _, end = struct.unpack_from("<IIII", data, base + lo * 8)
    if found != key or not 2 <= end - start <= 8192:
        return (), ()
    split, *ids = struct.unpack_from(f"<{(end - start) // 2}H", data, start)
    return tuple(ids[:split]), tuple(ids[split:])


def _compact_posting(
    data: mmap.mmap, base: int, size: int, key: int
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    # GLR3 stores the high 16 bits once per bucket. Offsets are in uint16s.
    lo, hi = struct.unpack_from("<II", data, base + (key >> 16) * 4)
    end = hi
    suffix = key & 65535
    base += 65537 * 4
    while lo < hi:
        mid = (lo + hi) // 2
        if struct.unpack_from("<H", data, base + mid * 6)[0] < suffix:
            lo = mid + 1
        else:
            hi = mid
    if lo >= end or lo >= size:
        return (), ()
    found, word, following = struct.unpack_from("<HI2xI", data, base + lo * 6)
    split, start = word >> 23, word & 0x7FFFFF
    count = (following & 0x7FFFFF) - start
    if found != suffix or not split <= count <= 4095:
        return (), ()
    ids = struct.unpack_from(f"<{count}H", data, base + (size + 1) * 6 + 2 * start)
    return ids[:split], ids[split:]


def _lines(data: mmap.mmap, num: int) -> list[bytes]:
    start, end = struct.unpack_from("<II", data, 16 + 4 * num)
    if not 0 < end - start < 65536:
        raise ValueError("invalid reference block")
    reader = zlib.decompressobj()
    body = reader.decompress(data[start:end], 65536)
    if not reader.eof:
        raise ValueError("truncated reference block")
    return body.splitlines()


def _block(data: mmap.mmap, num: int) -> list[str]:
    return [line.decode("utf-8") for line in _lines(data, num)]


def _coherent(text: str, terms: list[str]) -> bool:
    """For a related title require two distinct concepts in one short passage."""
    for sentence in re.split(r"[。！？；\n]", text):
        for term in terms:
            start = sentence.find(term)
            if start < 0:
                continue
            passage = sentence[start + len(term) : start + len(term) + 40]
            if any(other != term and other in passage for other in terms):
                return True
    return False


def _focus_excerpt(text: str, terms: list[str]) -> str:
    """Expose a late detail at a sentence boundary, keeping all matched terms."""
    if len(text) <= 150 or not terms or all(t in text[:150] for t in terms):
        return text
    for end in reversed(list(re.finditer(r"[。！？]", text))):
        window = text[end.end() :].lstrip()
        if len(window) >= 24 and all(t in window[:150] for t in terms):
            return window
    return text


def _retrieve(query: str, data: mmap.mmap, limit: int) -> list[SearchResult]:
    magic, count, blocks, size = struct.unpack_from("<4sIII", data)
    if magic not in (b"GLR2", b"GLR3") or blocks != (count + 15) // 16 or size > len(data) // 8:
        return []
    query = re.sub(r"[“”「」『』]", "", query.strip().rstrip("?？"))
    definition = _GLOSS.fullmatch(query.replace(" ", ""))
    noun = definition[1] if definition else ""
    context = _CONTEXT.fullmatch(query.replace(" ", ""))
    if context:
        noun = context["head"] or context["term"]
    tokens = [w for w in zh_terms.index_words(query) if not _IGNORE.fullmatch(w)]
    grams = {x[i : i + 2] for x in _HAN.findall(_IGNORE.sub(" ", query)) for i in range(len(x) - 1)}
    if context:
        tokens = [context["area"], noun]
        grams.update(noun[i : i + 2] for i in range(len(noun) - 1))
    if not grams:
        return []
    required = [
        re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", re.I)
        for term in re.findall(r"[A-Za-z][A-Za-z0-9_+.-]*", query)
    ]
    votes: dict[int, float] = defaultdict(float)
    weights = {}
    posting = _compact_posting if magic == b'GLR3' else _posting
    for gram in sorted(grams):
        a, b = gram
        heads, texts = posting(data, 20 + 4 * blocks, size, (ord(a) << 16) | ord(b))
        weight = 1 / math.log(3 + len(texts) + len(heads))
        weights[gram] = weight
        for doc in heads:
            votes[doc] += weight * 2.4
        for doc in texts:
            votes[doc] += weight
    decoded: dict[int, list[bytes]] = {}
    matches = []
    numbers = re.findall(r"\d+", query)
    weight_sum = sum(weights.values())
    for doc, vote in nlargest(24, votes.items(), key=lambda pair: pair[1]):
        if doc >= count:
            continue
        num, offset = divmod(doc, 16)
        if num not in decoded:
            decoded[num] = _lines(data, num)
        original, title, body = decoded[num][offset].decode("utf-8").split("\t")
        literal = title in query
        best = None
        # Posting lists point at articles. Verify the evidence again within
        # one contiguous paragraph. Never join unrelated sections.
        for idx, text in enumerate(body.split("¶")):
            exact = noun == title and not idx
            if not all(word.search(text) for word in required) or not all(
                n in text for n in numbers
            ):
                continue
            if context:
                if (
                    noun not in text
                    or context["area"].casefold() not in (original + title + " " + text).casefold()
                ):
                    continue
            found = [t for t in tokens if t in text]
            if len(tokens) == 1 and not exact and title != tokens[0] and title in tokens[0]:
                # Do not infer a compound from a shorter word in the title.
                continue
            if tokens and not found and not exact:
                # A short partial title can denote a completely different subject.
                continue
            combined = sum(w for g, w in weights.items() if g in text) / weight_sum
            if not exact:
                if _COMPARE.search(query) and (
                    not literal or len(found) < 2 or not all(t in text for t in tokens[:2])
                ):
                    continue
                if not literal and (
                    len(found) < 2 or combined < 0.48 or not _coherent(text, found)
                ):
                    continue
                if literal and not any(t not in title for t in found) and combined < 0.72:
                    continue
                if not literal and not any(t in title for t in found) and combined < 0.75:
                    continue
            if not exact and not required and not numbers and not context:
                text = _focus_excerpt(text, found)
            visible = sum(t in text[:150] for t in found)
            score = (
                10 * exact
                + 2 * literal
                + 3 * combined
                + vote
                + 0.4 * len(found)
                + 0.6 * visible
                + 1.6 * zh_local.answer_fit(query, text[:150])
                + 0.35 * zh_passages.lead(query, text)
                + 0.25 * (idx == 0)
            )
            if best is None or score > best[0]:
                best = (score, original, title, text, exact, idx)
        if best is not None:
            matches.append(best)
    rows: list[SearchResult] = []
    for _, original, title, text, exact, idx in sorted(matches, reverse=True)[: min(2, limit)]:
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                (title + (" (" + original.split(" (", 1)[1] if " (" in original else ""))
                + "（中文维基百科 · 2023-11 摘录）",
                "https://zh.wikipedia.org/wiki/" + quote(original, safe=""),
                text,
                source="zh_reference",
                rank=rank,
                trace={
                    "organic_rank": rank,
                    "snippet_origin": "reference_excerpt",
                    "snapshot": "2023-11",
                    "definition_match": exact,
                    "section_excerpt": idx > 0,
                    "attribution": "中文维基百科贡献者，经 Wikimedia 数据集，节选及简化字转换",
                    "license": "https://creativecommons.org/licenses/by-sa/3.0/",
                },
            )
        )
    return rows


def search(query: str, limit: int) -> list[SearchResult]:
    if limit < 1 or not eligible(query):
        return []
    try:
        return _retrieve(query, _index(), limit)
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        return []
