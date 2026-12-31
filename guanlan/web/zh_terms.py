"""Cheap, query-only word boundaries for indexes with very short keyword limits."""

from __future__ import annotations

import math
import mmap
import re
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from guanlan.web.zh_qualifiers import compact_query

_HAN = re.compile(r"[\u3400-\u9fff]+")
_BREAK = re.compile(
    r"有什么|是什么|什么是|是不是|区别|差别|还是|对比|相比|为什么|怎么办|怎么回事|"
    r"怎么选|哪[种个款]|哪[里儿]|多少|多久|多大|什么时候|是什么意思|哪些|怎么样|如何|"
    r"(?<=\w{2})(?:和|与|跟|的|里的|中的)(?=\w{2})"
)
_SKIP = frozenset(
    "适合 合适 需要 一般 可以 应该 怎样 有什么 主要 分别 什么 选择 使用 了解 一样 "
    "方法 办法 时候 里面 新手 小白 入门 现在 自己 一个 推荐 比较 有没有 哪些 多少 "
    "为什么 这种 注意事项 解决 问题 个人 原因 怎么 之后 之前 这样 常见 到底 哪个 意思 教程 初学者 普通 第一次 一边 只有 能够 如果 区分".split()
)
_GUARD = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.-]*|不|没|无|非|禁|免")
_SYNTAX = re.compile(r"""[:："“”《》「」()（）|+/#@]|(?:^|\s)(?:OR\b|AND\b|NOT\b|-)""")


@lru_cache(maxsize=1)
def _lexicon() -> mmap.mmap | None:
    # The pinned jieba distribution has a UTF-8 word/frequency/POS table.
    # Avoid constructing a full trie (and a writable global cache) on CLI startup.
    spec = find_spec("jieba")
    if not spec or not spec.origin:
        return None
    try:
        with Path(spec.origin).with_name("dict.txt").open("rb") as f:
            return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=4096)
def _entry(word: str) -> tuple[int, str]:
    data = _lexicon()
    if data is None:
        return 0, ""
    key = word.encode() + b" "
    lo, hi = 0, len(data)
    # Search only the sorted Han range. Scan a short block at the end as
    # a handful of added compounds are adjacent to their prefix out of order.
    while hi - lo > 512:
        mid = (hi + lo) // 2
        pos = data.rfind(b"\n", lo, mid) + 1 or lo
        if data[pos : pos + len(key)] < key:
            lo = mid
        else:
            hi = mid
    start = data.find(b"\n" + key, max(0, lo - 256), hi + 256)
    if start < 0:
        return 0, ""
    start += 1 + len(key)
    freq, _, pos_tag = data[start : data.find(b"\n", start, start + 40)].partition(b" ")
    return (int(freq), pos_tag.decode("ascii", "ignore")) if freq.isdigit() else (0, "")


def _words(text: str) -> list[str]:
    """Minimum cost segmentation. Keep unknown consecutive characters together."""
    n = len(text)
    cost = [0.0] * (n + 1)
    ends = list(range(1, n + 1))
    for i in range(n - 1, -1, -1):
        cost[i] = cost[i + 1] + 10.0
        for j in range(i + 2, min(i + 7, n + 1)):
            freq, _ = _entry(text[i:j])
            if freq and (value := cost[j] + 16 - math.log(freq)) < cost[i]:
                cost[i], ends[i] = value, j
    i = 0
    parts: list[str] = []
    while i < n:
        j = ends[i]
        if j == i + 1:
            while j < n and ends[j] == j + 1:
                j += 1
        # Keep single-character nominal suffixes attached to the head noun.
        if j == n and i + 1 == j and parts and _entry(text[i:j])[1].startswith("n"):
            parts[-1] += text[i:j]
        else:
            parts.append(text[i:j])
        i = j
    return parts


@lru_cache(maxsize=256)
def terms(query: str) -> tuple[str, ...]:
    if len(query) > 120 or _SYNTAX.search(query) or not _HAN.search(query):
        return ()
    text = _BREAK.sub(" ", compact_query(query))
    words = []
    for block in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9.-]*|[\u3400-\u9fff]+", text):
        if not _HAN.fullmatch(block):
            words.append(block)
            continue
        for word in _words(block):
            if len(word) > 1 and word not in _SKIP:
                words.append(word)
    return tuple(dict.fromkeys(words))


def keywords(query: str, count: int = 3) -> str:
    """Prefer a topic plus a discriminative detail, retaining numeric and negative constraints."""
    parts = terms(query)
    if not parts or re.search(r"\d|不|没|无|非|禁|免", query):
        return compact_query(query)
    if len(parts) > count:

        def score(idx: int) -> float:
            word = parts[idx]
            freq, tag = _entry(word)
            return (
                (3 if idx == 0 else 0)
                + (1.5 if tag.startswith("n") else 0)
                + min(4, len(word)) * 0.6
                - math.log1p(freq) / 6
            )

        selected = sorted(range(len(parts)), key=score, reverse=True)[:count]
        parts = tuple(parts[i] for i in sorted(selected))
    value = " ".join(parts)
    if len(value) < 3 or any(token not in value for token in _GUARD.findall(query)):
        return compact_query(query)
    return value


def discovery(query: str, count: int = 2) -> str:
    """Topic-only lookup for literal indexes, never the final relevance query."""
    words = terms(query)
    if not words:
        return compact_query(query)
    anchor = next(
        (
            w
            for w in words
            if not w.isdigit() and w not in {"毫米", "厘米", "毫升", "公斤", "小时", "分钟"}
        ),
        words[0],
    )
    if count == 1:
        return anchor
    candidates = [
        w for w in words if w != anchor and not w.isdigit() and not w.startswith(("不", "没"))
    ]
    candidates.sort(key=lambda w: (not _entry(w)[1].startswith("n"), -len(w)))
    return " ".join([anchor, *candidates[: count - 1]])


def support(query: str, title: str, snippet: str) -> float:
    """Allow reordered terms across a heading and its excerpt, requiring a topic anchor."""
    words = terms(query)
    if len(words) < 3 or not snippet:
        return 0.0
    heading = title.casefold()
    if words[0].casefold() not in heading:
        return 0.0
    body = snippet.casefold()
    count = sum(w.casefold() in heading or w.casefold() in body for w in words)
    if count < 2 or not any(w.casefold() in body for w in words[1:]):
        return 0.0
    return 0.12 + 0.78 * count / len(words)


def affinity(query: str, title: str, snippet: str) -> float:
    """A specialist term close to its modifier is stronger than two distant mentions."""
    words = terms(query)
    if len(words) < 2:
        return 0.0
    heading = title.casefold()
    visible = snippet[:150].casefold()
    found = [w.casefold() for w in words if w.casefold() in heading or w.casefold() in visible]
    if not found:
        return -1.2
    fraction = len(found) / len(words)
    score = 2.4 * fraction - 1.2
    if words[0].casefold() not in heading:
        score -= 0.9 if words[0].casefold() in found else 1.3
    if len(found) >= 2:
        if any(sum(w in s for w in found) >= 2 for s in re.split(r"[。！？\n]", visible)):
            score += 1.0
        if all(w in heading for w in found):
            score += 0.6
    return score


# A noun late in a conversational question can be a better search key than
# its opening time, place or quantity. Only use this for candidate discovery.
_FRAME = re.compile(
    r"^(?:想在|新买|请教|想买|打算|想问|想用|到底|只有|没有|不能|可以|不要|不用|几个|哪里|"
    r"今天|现在|平时|怎么|怎样|什么|注意|一直|一下|应该|一般|能用|能不|是不是|帮忙|有什么|"
    r"家里|需要|准备|打算|时候|知道|开始|条件|要用|厘米|毫米|公斤|毫升|小时|分钟|大概|预算)$"
)


@lru_cache(maxsize=256)
def focus(query: str, count: int = 3) -> str:
    """Find a topic and short modifiers for indexes that treat tokens as AND."""
    words = terms(query)
    if not words or len(query) < 9:
        return discovery(query, count)

    def weight(idx: int) -> float:
        word = words[idx]
        freq, tag = _entry(word)
        if _FRAME.fullmatch(word) or word.isdigit() or len(word) == 1:
            return -10
        noun = tag.startswith("n")
        rare = 2.0 if not freq else max(-1.0, 3.0 - math.log1p(freq) / 2)
        return (
            rare
            + 1.5 * noun
            + 0.65 * min(4, len(word))
            + (1.5 if idx == 0 else 0.0)
            - (3 if tag in {"m", "t", "f", "s", "d", "r", "p"} else 0)
            - (2 if not tag and word.startswith(("想", "把", "里", "用", "给", "我", "了")) else 0)
        )

    items = sorted(range(len(words)), key=weight, reverse=True)
    picked = [i for i in items if weight(i) > 0][:count]
    if not picked:
        return discovery(query, count)
    return " ".join(words[i] for i in sorted(picked))


@lru_cache(maxsize=256)
def _anchors(query: str) -> tuple[str, ...]:
    return tuple(t.casefold() for t in focus(query).split() if len(t) > 1)


def joint_fit(query: str, title: str, snippet: str) -> float:
    """Reward a subject plus a second distinct facet across a single card."""
    if len(terms(query)) < 4 or not snippet:
        return 0.0
    anchors = _anchors(query)
    heading, body = title.casefold(), snippet[:200].casefold()
    if len(anchors) < 2 or not any(t in heading for t in anchors):
        return 0.0
    matched = [t for t in anchors if t in heading or t in body]
    if len(matched) < 2 or not any(t in body for t in matched):
        return 0.0
    return (0.68 if len(matched) == len(anchors) else 0.46) + 0.05 * sum(
        t in heading for t in matched
    )


@lru_cache(maxsize=256)
def index_words(query: str) -> tuple[str, ...]:
    """Split conversational glue around an unknown term without changing the user query."""
    result: list[str] = []
    for word in terms(query):
        if re.fullmatch(
            r"家庭|家用|户外用|最近|今天|第一次|小白|新手|新买|请教|平时|刚开始|家里|网上|"
            r"求助|帮忙|本人|需要|能用|要用|想要|不用|处理|通用|[一二三四五六七八九十两几数半]+[天年月周次个斤米岁]",
            word,
        ):
            continue
        if _entry(word)[0] or not _HAN.fullmatch(word):
            parts = [word]
        else:
            raw = re.sub(r"^(?:把|将|请|给|想|拿|我|用|在|该|为)(?=..)", "", word)
            raw = re.sub(r"(?<=..)(?:时|后|前|里|该|吗|呢|了|要|能|用|有|该怎么)$", "", raw)
            parts = re.split(
                r"(?<=..)(?:以后|之后|后总|时总|之后会|的时候|之前|时|后|用|要|会|和|的|有)(?=..)",
                raw,
            )
        for part in parts:
            if len(part) >= 2 and not part.isdigit() and part not in _SKIP and part not in result:
                result.append(part)
    return tuple(result)


@lru_cache(maxsize=256)
def index_phrase(query: str, count: int = 2) -> str:
    """Preserve a head noun plus a distinctive object or action for literal indexes."""
    words = index_words(query)
    if not words:
        return focus(query, count)

    def weight(index: int) -> float:
        word = words[index]
        freq, tag = _entry(word)
        return (
            (2.4 if index == 0 else 0)
            + (1.2 if tag.startswith("n") else 0)
            + (0.8 if tag in {"a", "v", "vn"} and index else 0)
            + min(4, len(word)) * 0.50
            - math.log1p(freq) / 4
            - (2.5 if tag in {"m", "d", "r", "p"} else 0)
            - (2 if len(word) > 6 and _HAN.fullmatch(word) else 0)
        )

    best = sorted(range(len(words)), key=weight, reverse=True)[:count]
    return " ".join(words[i] for i in sorted(best))
