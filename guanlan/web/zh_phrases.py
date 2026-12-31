"""Supplement general Chinese segmentation with terms mined from public headings."""

from __future__ import annotations

import re
import sqlite3
import zlib
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from guanlan.web import zh_terms

_DATA = Path(__file__).resolve().parents[1] / "data" / "zh_articles.sqlite3"
_BLOCK = re.compile("[一-鿿]{2,}")
_PREFIX = re.compile(r"^(?:[练把给想将拿学系养]|要用|请问)(?=..)")
_SUFFIX = re.compile(r"(?<=..)(?:时|里|说|叫|上|要|才|了|该|好|吗|呢|是)$")


def _appears_in_title(n: int, packed: bytes) -> bool:
    # Same packed field mask for all supported posting layouts. Never unpack
    # large lists on this path, including malformed compressed inputs.
    from guanlan.web.zh_directory import TITLE

    if not 0 < n <= 100 or not isinstance(packed, bytes):
        return False
    if n > 16:
        try:
            decoder = zlib.decompressobj()
            packed = decoder.decompress(packed, n * 4 + 1)
            if not decoder.eof or decoder.unused_data:
                return False
        except zlib.error:
            return False
    return len(packed) == n * 4 and any(low & TITLE for low in packed[::4])


@lru_cache(maxsize=256)
def _vocabulary(query: str) -> tuple[frozenset[str], dict[str, int], frozenset[str]]:
    """Two bounded lookups against the same immutable index used for retrieval."""
    if len(query) > 120:
        return frozenset(), {}, frozenset()
    windows = {
        block[i : i + n]
        for block in _BLOCK.findall(query)
        for n in range(2, min(len(block), 6) + 1)
        for i in range(len(block) + 1 - n)
    }
    if not windows:
        return frozenset(), {}, frozenset()
    try:
        with closing(sqlite3.connect(f"{_DATA.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
            known = frozenset(
                word
                for (word,) in db.execute(
                    "SELECT name FROM phrases WHERE name IN (" + ",".join("?" * len(windows)) + ")",
                    tuple(sorted(windows)),
                )
            )
            pairs = tuple(sorted(w for w in windows if len(w) == 2))
            counts = {}
            titles = set()
            for word, n, packed in db.execute(
                "SELECT term,n,CASE WHEN n BETWEEN 1 AND 100 THEN ids END FROM terms "
                "WHERE term IN (" + ",".join("?" * len(pairs)) + ")",
                pairs,
            ):
                counts[word] = n
                if packed and word not in known and _appears_in_title(n, packed):
                    titles.add(word)
            return known, counts, frozenset(titles)
    except (OSError, ValueError, sqlite3.Error):
        return frozenset(), {}, frozenset()


def _statistics(query: str) -> tuple[frozenset[str], dict[str, int]]:
    return _vocabulary(query)[:2]


@lru_cache(maxsize=256)
def _lexemes(query: str) -> tuple[frozenset[str], frozenset[str]]:
    known, counts = _statistics(query)
    return known, known.union(word for word, count in counts.items() if count >= 4)


def learned(query: str) -> frozenset[str]:
    return _lexemes(query)[0]


_STATE = re.compile(r"[还已正](?:带|挂|开|戴|粘|贴|放|穿|留)着")
_EVENT = re.compile(
    r"(?P<left>[一-鿿]{0,4}?)(?:[上下里中]?[^不没无非免禁为除]了)(?P<right>[一-鿿]{2,4})$"
)
_INTRO = re.compile(
    r"^(?:要[先再装选穿戴盖放]|才[没无有]|先[将把]|[里中][做学画拍])(?P<right>[一-鿿]{2})$"
)
_TRAIL = re.compile(r"^(?P<left>[一-鿿]{2})(?:[太只总再][一-鿿](?:又[没不])?)$")


def _parts(word: str, attested: frozenset[str]) -> tuple[str, ...]:
    """Only cut an unknown chain when both syntax and corpus support the cut."""
    if len(word) < 4 or zh_terms._entry(word)[0] or not _BLOCK.fullmatch(word):
        return (word,)
    for pattern in (_EVENT, _INTRO, _TRAIL):
        match = pattern.fullmatch(word)
        if match is None:
            continue
        pieces = tuple(w for w in match.groups() if w)
        if all(w in attested for w in pieces):
            return pieces
    return (word,)


_MODAL = re.compile(r"(?<=[一-鿿]{2})[会能要](?=[一-鿿]{2})")


def _modal_boundaries(query: str) -> str:
    """Keep single-character predicates out of the preceding noun.

    Unknown noun endings can otherwise attach to the predicate and form a
    spurious bigram. Preserve actual words on either side, including negatives.
    Only the index tokens change. Conditions still see the literal question.
    """
    for match in reversed(list(_MODAL.finditer(query))):
        i = match.start()
        if any(
            zh_terms._entry(query[start:end])[0]
            for start in range(i, max(i - 6, -1), -1)
            for end in range(max(i + 1, start + 2), min(len(query), start + 6) + 1)
        ):
            continue
        query = query[:i] + " " + query[i + 1 :]
    return query


def _boundary_words(
    query: str, tokens: tuple[str, ...], known: frozenset[str]
) -> tuple[str, ...]:
    """Separate an instruction from an indexed noun, without clipping dictionary words."""
    result = []
    for word in tokens:
        if len(word) >= 3 and _BLOCK.fullmatch(word) and not zh_terms._entry(word)[0]:
            if (
                word[0] in "写搭做洗装打配养教穿跳冲弹抹剪刻拍"
                and word[1:] in known and word[:2] not in known
                and (len(word) >= 4 or query.startswith(word))
            ):
                word = word[1:]
            if (
                len(word) >= 3 and word[-1] in "从到把在" and word[:-1] in known
                and word[-2:] not in known and word not in known
                and word in query and query.partition(word)[2].strip()
            ):
                word = word[:-1]
            # A heading can teach a domain and a modifier as a single term.
            # Split it only before another attested noun, with no gaps.
            if len(word) >= 5 and query.startswith(word) and len(query) >= len(word) + 2:
                titles = _vocabulary(query)[2]
                following = query[len(word) :]
                if any(following.startswith(t) and t not in word for t in known | titles):
                    for pos in range(2, len(word) - 2):
                        if (
                            word[:pos] in known and word[pos:] in known
                            and zh_terms._entry(word[:pos])[1].startswith("n")
                            and zh_terms._entry(word[:pos])[1] != "nr"
                        ):
                            result.append(word[:pos])
                            word = word[pos:]
                            break
        result.append(word)
    return tuple(dict.fromkeys(result))


def segment(query: str) -> tuple[str, ...]:
    """Prefer intact compounds. Don't let a short fragment cut a known noun."""
    known = learned(query)
    attested = _lexemes(query)[1]
    query = _modal_boundaries(query)
    # A new guide can teach the index a frequent verb + object as one
    # phrase. Before an explicit temporal boundary, preserve the independently
    # attested object when the whole expression isn't a dictionary word.
    activity = re.match(
        r"([练学做养装看洗穿种打教拆跳冲弹])([一-鿿]{2,6}?)(?=(?:之?[前后]|时)(?:怎么|如何|怎样|\s))",
        query,
    )
    if (
        activity
        and activity[0] in known
        and activity[2] in known
        and not zh_terms._entry(activity[0])[0]
    ):
        query = query[0] + " " + query[1:]
    # When the first character is an imperative verb, a frequent dictionary
    # word spanning that verb and half the object can beat the actual object.
    # Require corpus support and a complete noun before moving a boundary.
    for match in reversed(
        list(
            re.finditer(
                r"(?:^|\s|怎么|如何|怎样|新手|初学者|第一次)([调换练学做系养装看洗穿选买种用打找教修拆接配加开倒拍])"
                r"([一-鿿]{2,6}?)(?=$|\s|[?？，。]|用|需要|要|该|怎么|如何|应该|可以|的|是|[一二三四五六七八九十0-9])",
                query,
            )
        )
    ):
        compound = match[1] + match[2]
        if (
            match[2] in known
            and compound not in known
            and not zh_terms._entry(compound)[0]
            and compound[:2] not in known
        ):
            query = query[: match.start(2)] + " " + query[match.start(2) :]
    tokens = zh_terms.index_words(query)
    if not known:
        return tuple(dict.fromkeys(p for w in tokens for p in _parts(w, attested)))
    # A two-character dictionary entry can straddle a modifier and a
    # longer domain term. Only repair a lost first character when both
    # sides have independent corpus support and no longer token is split.
    for block in _BLOCK.findall(query):
        if len(block) < 5 or block in tokens or any(w.startswith(block[:2]) for w in tokens):
            continue
        prefix, crossing = block[:2], block[1:3]
        if (
            prefix in attested
            and zh_terms._entry(prefix)[1].startswith("n")
            and crossing in tokens
            and block.count(crossing) == query.count(crossing) == 1
            and not any(w.startswith(block[:3]) for w in known)
            and any(w in known for w in (block[2:5], block[2:6], block[2:7], block[2:8]))
        ):
            query = query.replace(block, prefix + " " + block[2:], 1)
            tokens = zh_terms.index_words(query)
    # Do not re-tokenize gaps in the original query. They include discarded
    # stopwords and spaces beside Latin model numbers.
    ranges = []
    for token in tokens:
        if token in query:
            idx = query.index(token)
            ranges.append((idx, idx + len(token), token))
    # If two adjacent nouns were reduced to a single pair straddling
    # their boundary, both outer characters have gone missing. Recover
    # only an isolated pair, with independent evidence on both sides.
    restored = []
    for k, (start, end, token) in enumerate(ranges):
        if (
            end - start == 2
            and start and end < len(query)
            and token not in known and query.count(token) == 1
            and (not restored or restored[-1][1] < start)
            and (k + 1 == len(ranges) or end < ranges[k + 1][0])
        ):
            left, right = query[start - 1 : start + 1], query[end - 1 : end + 1]
            if (
                left in known and right in attested
                and (right in known or zh_terms._entry(right)[1].startswith("n"))
                and _BLOCK.fullmatch(left + right)
                and query.count(left + right) == 1
            ):
                restored.extend(((start - 1, start + 1, left), (end - 1, end + 1, right)))
                continue
        restored.append((start, end, token))
    ranges = restored
    selected: list[tuple[int, int, str]] = []
    for word in sorted(
        (w for w in known if w in query), key=lambda w: (-len(w), query.index(w), w)
    ):
        if (
            len(word) > 2
            and word[-1] in "吃喝用穿做在会能想要"
            and word[:-1] in known
            and not zh_terms._entry(word)[0]
        ):
            continue
        start = query.index(word)
        end = start + len(word)
        if any(a < end and b > start for a, b, _ in selected):
            continue
        overlaps = [(a, b, w) for a, b, w in ranges if a < end and b > start]
        if not overlaps:
            continue
        if any(
            (a < start or b > end)
            and (
                zh_terms._entry(w)[0]
                or (
                    b - a == len(word) + 1
                    and not w.endswith(word)
                    and not _SUFFIX.search(w)
                    and not (len(word) >= 3 and a == end - 1 and _STATE.fullmatch(query[end:b]))
                )
            )
            for a, b, w in overlaps
        ):
            continue
        if len(overlaps) == 1 and overlaps[0][2] == word[1:] and word[0] in "穿装练带做学":
            continue
        selected.append((start, end, word))

    def split(word: str) -> str:
        if word not in known and not zh_terms._entry(word)[0] and _BLOCK.fullmatch(word):
            return _SUFFIX.sub("", _PREFIX.sub("", word))
        return word

    result = list(selected)
    for start, end, _ in ranges:
        cursor = start
        for a, b, _ in sorted(selected):
            if end > a and start < b:
                if a > cursor:
                    result.append((cursor, a, split(query[cursor:a])))
                cursor = max(cursor, b)
        if cursor < end:
            rest = query[cursor:end]
            if not (cursor > start and _STATE.fullmatch(rest)):
                result.append((cursor, end, split(rest)))
    tokens = tuple(
        dict.fromkeys(
            p
            for _, _, w in sorted(result)
            if len(w) > 1
            for p in ((w,) if w in known else _parts(w, attested))
        )
    )
    return _boundary_words(query, tokens, known)
