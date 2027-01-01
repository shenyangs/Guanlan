"""Article-level retrieval: immutable coarse passage postings plus fresh citations."""

from __future__ import annotations

import heapq
import math
import re
import struct
import threading
import time
import zlib
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from guanlan.indexes import data_dir
from guanlan.indexes.readers import reader
from guanlan.web import zh_directory as directory
from guanlan.web import (
    zh_focus,
    zh_fresh,
    zh_intent,
    zh_policy,
    zh_qualifiers,
    zh_records,
    zh_structure,
)
from guanlan.web.search_types import SearchResult
from guanlan.web.zh_directory import BLURB, BODY, TITLE, Entry, grams, normalize

_DATA = data_dir() / "zh_articles.sqlite3"
_SKIP = re.compile(
    r"[:：|@/“”]|(?:19|20)\d{2}年|最新|今年|近期|昨天|今天|本月|实时|新闻|行情|价格|费用|"
    r"多少钱|补贴|政策|报名|下载地址|就医|医疗|用药|急救|诊断|治疗|疫苗|发烧|孕妇|中毒|"
    r"汇率|股票|投诉|贷款|理财|投资|出入境|签证|哪家好|排行榜|十大品牌|旗舰店"
)
_OFFICIAL = frozenset({"www.gdmoa.org", "www.zslib.com.cn"})
_CONTACT = re.compile(
    r"(?:联[系络]|咨询|报名|客服|办公|招生)(?:电话|邮箱|方式|地址|热线|人)\s*[：:]|"
    r"(?:电子邮(?:箱|件)|E-?mail|传真|邮编|微信号)\s*[：:]|"
    r"[\w.%+-]+@[\w.-]+\.[a-z]{2,}", re.I
)


def _incidental_contact(terms: set[str], heading: str, excerpt: str) -> bool:
    """A venue or station mentioned only in a sign-up footer isn't the subject."""
    return bool(_CONTACT.search(excerpt[:150])) and not any(
        term in heading for term in terms
    )


@dataclass(frozen=True)
class Candidate:
    entry: Entry
    score: float
    matched: frozenset[str]
    fresh: bool = False
    body_hits: int = 0
    title_only: bool = False
    stamp: bytes | None = None
    siblings: tuple[Candidate, ...] = ()


def eligible(query: str) -> bool:
    return bool(3 <= len(query) <= 96 and not _SKIP.search(query) and re.search("[一-鿿]", query))


def _weight(n: int, total: int) -> float:
    return 0.6 + math.log((total + 16) / (n + 12)) ** 0.8


def _near_names(pairs: list[tuple[int, str, str]], zones: dict[str, int]) -> int:
    """Count separate query spans that can occur in the same body region.

    Adjacent bigrams are coarse routing hints only. A second span must not
    reuse the first one's characters or be a repetition of the same term.
    """
    first: dict[int, tuple[int, str, str]] = {}
    for pos, left, right in pairs:
        shared = zones.get(left, 0) & zones.get(right, 0)
        while shared:
            bit = shared & -shared
            start, a, b = first.setdefault(bit, (pos, left, right))
            if pos - start >= 3 and (a, b) != (left, right):
                return 2
            shared -= bit
    return int(bool(first))


def _venue(query: str, title: str) -> bool:
    """Match an entire facility name, not just a city or a shared suffix."""

    def compact(text: str) -> str:
        # Listings often put the branch or exhibition area in parentheses.
        # Keep its entire name mandatory even when the user omitted punctuation.
        name = re.sub(r"[\s()]+", "", normalize(text))
        return re.sub(r"(?<=[一-鿿]{2})[市省](?=[一-鿿]{2})", "", name)

    key = compact(title)
    return len(key) >= 4 and key in compact(query)


def _ranks(query: str, extra: list[Entry], path: Path) -> list[Candidate]:
    from guanlan.web import zh_sections

    query = normalize(query)
    game = zh_structure.play_name(query)
    family = bool(game and zh_structure.activity(query, ""))
    if family:
        query = game + "游戏怎么玩"
    terms = zh_focus.terms(query)
    if not terms:
        return []
    words = zh_focus.words(query)
    with reader(path) as db:
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        if schema not in {3, 4, 5, 6, 7, 8, 9}:
            return []
        n = int(db.execute("SELECT documents FROM stats").fetchone()[0])
        if not 1 <= n <= 500000:
            return []
        fields: dict[int, dict[str, int]] = {}
        groups: dict[int, dict[str, int]] = {}
        labels: dict[int, set[str]] = {}
        defining: dict[int, set[str]] = {}
        lookup_word = words[-1] if words and zh_qualifiers.asks_definition(query) else ""
        name_tokens = set(grams(lookup_word)) if lookup_word else set()
        # A named section inside a general guide can be the only article
        # devoted to the requested part. Keep the subject separate from it.
        part = grams(words[-1]) if 2 <= len(words) <= 4 and not lookup_word else set()
        subject = grams(words[0]) if part else set()
        marked = name_tokens or part
        id_mask = 0x3FFFFFFF if schema >= 7 else 0x7FFFFFFF
        weights: dict[str, float] = {}
        equivalents = zh_focus.operation_names(query)
        aliases = (
            dict.fromkeys(equivalents[1:], equivalents[0])
            if equivalents and equivalents[0] in terms
            else {}
        )
        lookup = terms.union(aliases)
        for token, count, buffer in db.execute(
            "SELECT term,n,ids FROM terms WHERE term IN (" + ",".join("?" * len(lookup)) + ")",
            tuple(sorted(lookup)),
        ):
            if not 1 <= count <= n:
                continue
            token = aliases.get(token, token)
            weights[token] = min(weights.get(token, float("inf")), _weight(count, n))
            if count > 16:
                buffer = zlib.decompressobj().decompress(buffer, count * 4 + 1)
            if len(buffer) != count * 4:
                continue
            for (val,) in struct.iter_unpack("<I", buffer):
                docid = (val & id_mask) >> (12 if schema >= 4 else 4)
                if schema >= 6 and val & (1 << 31):
                    labels.setdefault(docid, set()).add(token)
                if token in marked and schema >= 7 and val & (1 << 30):
                    defining.setdefault(docid, set()).add(token)
                sources = fields.setdefault(docid, {})
                sources[token] = sources.get(token, 0) | (val & 15)
                if schema >= 4 and (bits := (val >> 4) & 255):
                    sections = groups.setdefault(docid, {})
                    sections[token] = sections.get(token, 0) | bits
        supplemental = {}
        probes = zh_fresh.probes(lookup) if extra else ()
        for i, row in enumerate(extra[:256], 1):
            if not directory.valid_entry(row):
                continue
            hits: dict[str, int] = {}
            for term, mask in directory.postings(row).items():
                key = aliases.get(term, term)
                if key in terms:
                    hits[key] = hits.get(key, 0) | mask
            if row.passage_bits:
                passages = zh_fresh.lookup(row.passage_bits, probes)
                # Repetition of a broad title in the body is not a new
                # reason to visit the page. Use only additional detail.
                additions = {t for t in passages if aliases.get(t, t) not in hits}
                if len(additions) >= (1 if hits else 3) and len(passages) >= 2:
                    for term, zones in passages.items():
                        key = aliases.get(term, term)
                        if term in additions:
                            hits[key] = hits.get(key, 0) | BODY
                        buckets = groups.setdefault(-i, {})
                        buckets[key] = buckets.get(key, 0) | zones
            if hits:
                fields[-i] = hits
                supplemental[-i] = row
                for t in hits:
                    weights.setdefault(t, _weight(1, n))
        if not fields:
            return []
        concepts = zh_intent.concepts(query, words)
        priority: dict[str, float] = {}
        for word, importance in concepts:
            bits = grams(word)
            if bits and bits.issubset(weights):
                for bit in bits:
                    priority[bit] = max(priority.get(bit, 0.0), importance / len(bits))

        def cost(t: str, w: float) -> float:
            if t.isascii() or len(priority) < 2:
                return w
            if t in priority:
                return w + 0.86 * priority[t]
            if not any(t in w for w in words):
                return 0.55 * w
            return w

        # Document frequency comes from the whole reviewed index, never benchmarks.
        costs = {
            t: (
                w,
                w * 0.64,
                w * 0.54,
                w * 0.74,
                w * 1.08,
                w * 1.1,
                w * 1.1,
                w * 1.12,
                w * 0.59,
                w * 0.74,
                w * 0.7,
                w * 0.78,
                w * 1.19,
                w * 1.2,
                w * 1.2,
                w * 1.22,
            )
            for t, weight in weights.items()
            for w in (cost(t, weight),)
        }

        sections_with_subject: set[int] = set()
        if (
            subject and part
            and not subject.intersection(part)
            and any(w == words[-1] for w, _ in concepts)
            and max((weights.get(t, 0.0) for t in part), default=0) >= _weight(min(150, n), n)
        ):
            for docid, marks in defining.items():
                if not part.issubset(marks):
                    continue
                zones = groups.get(docid, {})
                shared = 255
                for token in subject | part:
                    shared &= zones.get(token, 0)
                if shared:
                    sections_with_subject.add(docid)

        def rough(i: int) -> float:
            value = sum(costs[t][m] for t, m in fields[i].items())
            # A subsection devoted to the requested item beats a scattered
            # mention. It confers no coverage and never bypasses live checks.
            if i in labels:
                value += min(1.65, sum(max(0.45, weights[t] * 0.14) for t in sorted(labels[i])))
            if i in sections_with_subject:
                value += 14
            if name_tokens and i in defining and name_tokens <= defining[i]:
                value += 5
                # A heading naming the word being defined gives a second,
                # independent signal. The field (e.g. an art form) alone
                # should not crowd out a page devoted to that word.
                if all(fields[i][t] & TITLE for t in name_tokens):
                    value += 5
            return value

        def proximity(i: int) -> float:
            # Multiple overlapping sectors are still one piece of evidence.
            # A page with separated keywords is a weaker candidate than a
            # paragraph that co-locates several independently rare terms.
            if len(parts := groups.get(i, {})) < 2:
                return 0.0
            buckets = [0.0] * 8
            total_weight = 0.0
            for t, bits in parts.items():
                weight = weights[t]
                total_weight += weight
                while bits:
                    low = bits & -bits
                    buckets[low.bit_length() - 1] += weight
                    bits -= low
            strongest = max(buckets)
            return 0.38 * strongest - 0.55 * (total_weight - strongest)

        best = heapq.nlargest(80, fields, key=rough)
        bonus = {i: proximity(i) for i in best}
        best = heapq.nlargest(42, best, key=lambda i: rough(i) + bonus[i])
        ids = [i for i in best if i > 0]
        records = dict(supplemental)
        stamps: dict[int, bytes] = {}
        title_only: set[int] = set()
        if ids:
            kind = zh_sections.intent(query)
            cols = "body_chars,signals" if schema >= 5 else "0,NULL"
            cols += ",stamp" if schema >= 8 else ",NULL"
            for docid, url, title, topic, origin, parent, length, summary, stamp in db.execute(
                f"SELECT rowid,url,title,topic,origin,parent,{cols} FROM articles WHERE rowid IN ("
                + ",".join("?" * len(ids))
                + ")",
                ids,
            ):
                records[docid] = Entry(url, title, topic, origin, parent=parent)
                if schema >= 5 and length == 0 and not parent:
                    title_only.add(docid)
                if isinstance(stamp, bytes) and len(stamp) == 8:
                    stamps[docid] = stamp
                if isinstance(summary, bytes) and summary:
                    if schema >= 9:
                        if game and game in title and summary[-1] & 1:
                            bonus[docid] += 15
                        summary = summary[:-1]
                    bonus[docid] += zh_sections.support(
                        kind, summary, groups.get(docid, {}), weights, length
                    )

    result: list[Candidate] = []
    total = sum(weights.values())
    intent = zh_intent.analyze(query) if best else None
    rare = _weight(min(n, 120), n)
    pairs = [
        (j, left, right)
        for j in range(len(query) - 2)
        if (left := query[j : j + 2]) in weights
        and (right := query[j + 1 : j + 3]) in weights
        and left != right
        and not left.isascii() and not right.isascii()
        and max(weights[left], weights[right]) >= rare
    ]
    for i in best:
        if i not in records or not directory.valid_entry(row := records[i]):
            continue
        if not directory.matches_named_guide(query, row):
            continue
        h = fields[i]
        found = frozenset(h)
        head = normalize(row.title)
        topic = normalize(row.topic)
        if family and (game not in head or not zh_structure.activity(head, topic)):
            continue
        spec = directory.site_for(row.url)
        tabular = bool(spec and spec.chapters == "table")
        official = tabular or urlsplit(row.url).netloc in _OFFICIAL
        if tabular:
            if not row.parent or not _venue(query, head):
                continue
        elif official and topic not in query:
            continue
        titled = {t for t, f in h.items() if f & TITLE}
        content = {t for t, f in h.items() if f & (BLURB | TITLE | BODY)}
        overlap = found - set(grams(topic))
        exact = [w for w in words if w in head]
        primary = bool(words and (words[0] in head or words[0] in topic))
        if not content or (not overlap and not official):
            continue
        if len(content) == 1 and len(terms) > 1:
            if not (primary and titled and len(found) > 1):
                continue
        if len(found) < 2 and not (exact and len(terms) == 1):
            continue
        nearby = _near_names(pairs, groups.get(i, {})) if pairs else 0
        if (
            not titled and not primary and len(content) < 3 and i not in sections_with_subject
            and not (nearby and len(terms) <= 4 and weights.keys() <= content)
        ):
            continue
        relevance = sum(weights[t] for t in found) / max(0.01, total)
        # Longer questions include incidental settings. Two distinct terms
        # in the headline, including a rare detail and a subject, are enough
        # to *try* reading the article. They do not establish an answer.
        specific = bool(
            intent
            and intent.details
            and any(
                detail in head
                and detail not in topic
                and any(
                    subject in head and subject not in detail and detail not in subject
                    for subject in intent.subjects
                )
                and any(weights[t] >= _weight(min(100, n), n) for t in titled & grams(detail))
                for detail in intent.details
            )
        )
        # A rare intact name may be the only phrase in a short directory
        # heading. Fetch it for verification without weakening the body gate.
        named = bool(
            words
            and len(words[0]) >= 3
            and words[0] in head
            and any(weights[t] >= _weight(min(140, n), n) for t in titled & grams(words[0]))
        )
        if (
            not official
            and not named
            and not specific
            and (relevance < 0.21 or (len(found) < 3 and len(terms) > 6 and not primary))
        ):
            continue
        # A long contiguous phrase is stronger than accidental scattered bigrams.
        streak = max(
            (
                k
                for k in range(min(len(query), 10), 2, -1)
                if any(query[j : j + k] in head for j in range(len(query) - k + 1))
            ),
            default=0,
        )
        score = (
            rough(i)
            + bonus[i]
            + 1.3 * sum(min(len(w), 5) for w in exact)
            + 1.7 * streak
            + 3 * primary
            + 9 * specific
        )
        if len(concepts) >= 2:
            score += sum(0.7 * value for w, value in concepts if w in head)
        # Give a contiguous term in the headline precedence over a loose
        # collection of fragments. Skip the generic category shared by
        # every article in this section.
        if any(len(w) >= 3 and w not in topic for w in exact):
            score += 2.0
        # Preserve exact alphanumeric identifiers even when several variants
        # are adjacent in a title. A category-only guide is a weak alternative.
        for token in words:
            if token.isascii() and re.search("[0-9]", token) and re.search("[a-z]", token):
                score += 10 if token in titled else 3 if token in found else -8
        if not titled and i not in sections_with_subject:
            score *= 0.88
        if nearby == 2 and all(grams(w) <= found for w, v in concepts if v >= 3):
            score += 7.0
        if re.search("图文|详解|步骤|实战|要点|技术分析|方法|原创|教程|攻略|技巧|经验", head):
            score += 2.0
        if re.search(r"怎么(?!样)|如何|怎样", query):
            if re.search(r"怎么(?!样)|如何|怎样|具体做法|操作步骤", head):
                score += 4.0
            elif re.search(r"要不要|是否|是不是|有必要|为什么|好不好|有没有必要", head):
                score -= 5.0
        if re.search(
            r"拍摄|活动|公开课|[!?？！]{2,}|\d+%|入群|下载|汇总|目录|发布会|欣赏|传说|文化内涵|广告",
            head,
        ):
            score -= 4.0
        for verb in zh_focus._actions(query):
            score += 2.5 * (verb in head)
        if zh_focus.opposite(query, head):
            continue
        if (
            not official
            and not specific
            and not zh_focus.relevant(query, found, heading=head + "\n" + topic)
        ):
            if not named:
                continue
            score *= 0.62
        if not official and not any(w in found for w in terms if not w.isnumeric()):
            continue
        if official:
            score += 20
            if tabular and row.parent.endswith("情况一览表"):
                score += 10  # Prefer the detailed schedule over the general directory.
        body_hits = sum(bool(f & BODY) for f in h.values())
        result.append(
            Candidate(row, round(score, 4), found, i < 0, body_hits, i in title_only, stamps.get(i))
        )
    result.sort(key=lambda r: (-r.score, r.entry.url))
    return result


@lru_cache(maxsize=12)
def _base(query: str, path: Path) -> tuple[Candidate, ...]:
    return tuple(_ranks(query, [], path))


def candidates(query: str, *, extra: list[Entry] | None = None, limit: int = 8) -> list[Candidate]:
    if limit < 1 or not eligible(query):
        return []
    try:
        import sqlite3
    except ImportError:
        return []
    try:
        found = _ranks(query, extra, _DATA) if extra else list(_base(query, _DATA))
    except (sqlite3.Error, OSError, ValueError, TypeError, IndexError, zlib.error):
        return []
    urls = set()
    variants = set()
    keep = []
    for candidate in found:
        row = candidate.entry
        key = (re.sub(r"^https://(?:www|m)\.", "https://", row.url), row.title)
        if row.url not in urls and key not in variants:
            variants.add(key)
            urls.add(row.url)
            if row.parent:
                # A second closely ranked section costs no network request.
                # Preserve its own title, score and body boundary.
                siblings = []
                names = {row.title}
                for other in found:
                    if other.score < 0.72 * candidate.score:
                        break
                    alt = other.entry
                    if (
                        alt.url == row.url and alt.parent == row.parent
                        and alt.origin == row.origin and alt.topic == row.topic
                        and alt.title not in names
                    ):
                        siblings.append(other)
                        names.add(alt.title)
                        if len(siblings) == 2:
                            break
                if siblings:
                    candidate = replace(candidate, siblings=tuple(siblings))
            keep.append(candidate)
        if len(keep) == limit:
            break
    return keep


@lru_cache(maxsize=1)
def _sections(path: Path) -> tuple[tuple[str, str], ...]:
    try:
        import sqlite3
    except ImportError:
        return ()
    try:
        with reader(path) as db:
            return tuple(
                (k, v)
                for k, v in db.execute(
                    "SELECT topic,origin FROM sections ORDER BY length(topic) DESC,topic,length(origin),origin LIMIT 4096"
                )
                if isinstance(k, str)
                and 2 <= len(k) <= 40
                and directory.site_for(v, directory=True)
            )
    except (sqlite3.Error, ValueError, OSError):
        return ()


def _section(query: str, excluded: set[str] | None = None, checked: set[str] | None = None) -> str:
    # A sparse topic can discover recent entries without sending the query.
    return next(
        (
            url
            for word, url in _sections(_DATA)
            if word in query
            and (not checked or url not in checked)
            and (not excluded or urlsplit(url).netloc not in excluded)
            and not zh_policy.excluded(url)
        ),
        "",
    )


def route(query: str, *, instructional: bool = False) -> bool:
    """Avoid spending two origin reads on a loose match to a general keyword query."""
    if not eligible(query):
        return False
    if _section(query):
        return True
    shortlist = candidates(query, limit=4) or candidates(query, extra=zh_fresh.recent(), limit=4)
    # Classifier questions often name a subject in the heading but ask for
    # a quantity or direction that is only stated in the body.
    if (
        instructional
        or not shortlist
        or zh_structure.play_name(query)
        or zh_intent.asks_trigger(query)
        or re.search(
            r"干(?:嘛|什么)用|用来(?:做|干)什么|"
            r"哪(?:一|几)?[类款面侧边端段项张根种步档层只部套期节个条块页路组]|"
            r"(?<![十几好多这近前后最第那上过每])几(?:分钟|小时|年半|个月|[岁年月秒周天名根只颗片个轮圈分次层度回克米张本节段组档])"
            r"(?=$|[？?才就能为以可合左一到够起比内])",
            query,
        )
    ):
        return bool(shortlist)
    # Body matches are useful for procedural questions. For a plain search,
    # require that a majority of the query is also identifiable in the heading.
    wanted = zh_focus.terms(normalize(query))
    return any(
        2 * len(wanted & grams(normalize(c.entry.title + " " + c.entry.topic))) > len(wanted)
        for c in shortlist
    )


def _get(url: str, deadline: float) -> str:
    """Use one verified, non-redirecting read with a shared header/body deadline."""
    from guanlan.web.china import _network, _read_origin

    if zh_policy.excluded(url) or not (
        directory.site_for(url) or directory.site_for(url, directory=True)
    ):
        raise ValueError("unknown article path")
    if directory.is_data_index(url):
        raw, _ = _read_origin(url, deadline, limit=1_000_000, data_index=True)
        return raw.decode("utf-8")
    raw, kind = _read_origin(url, deadline, limit=1_800_000)
    web = _network()
    return web._decode_response_body(raw, kind)


# System name resolution and proxy discovery need not honour a socket timeout.
# A blocked resolver must not extend the query or the CLI's shutdown. Limit
# outstanding reads across searches, including ones that already timed out.
_READ_SLOTS = threading.BoundedSemaphore(8)


def _read_before(url: str, deadline: float) -> str:
    if time.monotonic() >= deadline or not _READ_SLOTS.acquire(blocking=False):
        raise TimeoutError
    result: Future[str] = Future()

    def read() -> None:
        # Keep parsing, SQLite transactions and cooldowns in the caller. A
        # late I/O result cannot update the index or resume a second request.
        try:
            try:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                page = _get(url, deadline)
            finally:
                _READ_SLOTS.release()
        except BaseException as exc:
            result.set_exception(exc)
        else:
            result.set_result(page)

    try:
        threading.Thread(target=read, name="guanlan-article", daemon=True).start()
    except RuntimeError as exc:
        _READ_SLOTS.release()
        raise OSError("article reader unavailable") from exc
    try:
        page = result.result(timeout=max(0.0, deadline - time.monotonic()))
    except FutureTimeout as exc:
        raise TimeoutError from exc
    if time.monotonic() >= deadline:
        raise TimeoutError
    return page


def _visit(
    query: str, target: Candidate | str, deadline: float
) -> tuple[float, SearchResult] | None:
    refresh = isinstance(target, str)
    url = target if isinstance(target, str) else target.entry.url
    if (
        time.monotonic() >= deadline
        or zh_policy.excluded(url)
        or not zh_fresh.reserve(url, refresh=refresh)
    ):
        return None
    ok = restricted = False
    page = ""
    try:
        page = _read_before(url, deadline)
        if isinstance(target, str):
            links = list(directory.entries(target, page))
            ok = bool(links)
            if ok:
                zh_fresh.remember(target, links, _DATA)
            return None
        row = target.entry
        if (spec := directory.site_for(url)) and spec.chapters:
            parts = directory.chapters(row, page)
            ok = bool(parts)
            if not parts:
                return None
            added = zh_fresh.remember_chapters(row, parts, _DATA)
            best = None
            for item in (target, *target.siblings):
                body, method, _ = directory.chapter_text(item.entry, parts)
                if not body:
                    continue
                result = _passage(query, item, page, body, method, added)
                if result:
                    # A high-scoring section with topic words alone should not
                    # hide a lower-ranked sibling with a complete instruction.
                    if actionable(query, result[1]):
                        return result
                    if not best or result[0] > best[0]:
                        best = result
                if time.monotonic() >= deadline:
                    break
            return best
        body, method, links = directory.article(row, page, query=query)
        ok = bool(body)
        if not body:
            return None
        # Reuse this verified read; there is no second request or background crawl.
        changed = target.stamp is not None and directory.body_stamp(body) != target.stamp
        if target.fresh or target.title_only or changed:
            zh_fresh.index_read(row, body, packaged=target.title_only or changed)
        added = zh_fresh.remember(row.origin, links, _DATA)
        return _passage(query, target, page, body, method, added)
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        restricted = bool(re.search(r"HTTP (?:401|403|429|503)", str(exc)))
        return None
    finally:
        zh_fresh.finish(url, ok=ok, restricted=restricted or (not ok and bool(page)))


def _passage(
    query: str, target: Candidate, page: str, body: str, method: str, added: int
) -> tuple[float, SearchResult] | None:
    row = target.entry
    url = row.url
    title = row.title
    support = 0.0
    record = ""
    plan = None
    if method == "table_row":
        if not _venue(query, row.title):
            return None
        value, excerpt = 10.0, body[:380]
    elif (
        (game := zh_structure.play_name(query))
        and game in title
        and zh_structure.activity(title, row.topic)
        and (rules := zh_structure.play_rules(body, name=game))
    ):
        # Only a live, action-bearing subsection in the named lesson qualifies.
        # Participant phrases are context, not part of the activity name.
        query = game + "怎么玩"
        support, value, excerpt = 1.0, 11.0, rules
        if not zh_structure.activity(title, "") and row.topic:
            title = f"{row.topic} · {title}"
    else:
        title = directory.tagged_title(row, page, body, zh_focus.words(query))
        value, excerpt = zh_focus.window(query, title, body, topic=row.topic)
        if trigger := zh_intent.trigger_clause(query, title, body):
            support, value, excerpt = 0.94, 9.0, trigger
        elif plan := zh_intent.analyze(query):
            support = plan.evidence(title, excerpt) if excerpt else 0.0
            if support < 0.96:
                alternative, passage = zh_intent.window(plan, title, body)
                if passage and (matched := plan.evidence(title, passage)) > support + 0.03:
                    support, value, excerpt = matched, alternative, passage
            if complete := zh_intent.complete_steps(plan, title, body, excerpt):
                support, excerpt = plan.evidence(title, complete), complete
            elif plan.pairs:
                alternative, passage = zh_intent.coordinated(plan, title, body, excerpt)
                if passage and (matched := plan.evidence(title, passage)) >= support:
                    support, value, excerpt = matched, alternative, passage
        heading = title
        if 2 <= len(row.topic) <= 14 and row.topic in query and row.topic not in title:
            heading = f"{row.topic} · {title}"
        if structured := zh_structure.preferred(query, heading, body, excerpt, plan):
            title, excerpt = heading, structured
            support = plan.evidence(title, excerpt) if plan else 0.0
            value = max(value, 10.0)
        if not support and not structured and (record := zh_records.select(query, title, body)):
            excerpt, support = record, 0.88
            value = max(value, 10.0)
    if len(excerpt) < (24 if method == "table_row" else 28) and not (
        len(excerpt) >= 16
        and zh_qualifiers.asks_definition(query)
        and zh_focus.provides(query, title, excerpt)
    ):
        return None
    if (
        2 <= len(row.topic) <= 14
        and row.topic in query
        and row.topic not in title
        and row.topic not in excerpt[:150]
    ):
        title = f"{row.topic} · {title}"
    visible = normalize(title + "\n" + excerpt[:150])
    if plan and not plan.compatible((title + "\n" + excerpt[:150]).casefold()):
        return None
    hits = {t for t in zh_focus.terms(query) if t in visible}
    if method != "table_row" and _incidental_contact(hits, normalize(title + " " + row.topic), excerpt):
        return None
    if not record and method != "table_row" and not zh_focus.subject_visible(
        query, hits, normalize(title + " " + row.topic)
    ):
        return None
    if (
        method != "table_row"
        and not support
        and (
            not zh_focus.relevant(query, hits, heading=visible)
            or not zh_intent.plausible(query, title, excerpt)
        )
    ):
        return None
    # Keep conditions tied to what the reader can actually see. A matching
    # directory description never substitutes for on-page evidence.
    if not (record and zh_records.supported(query, title, excerpt[:150])) and not zh_focus.conditions_met(query, title, excerpt[:150]):
        return None
    spec = directory.site_for(url)
    evidence = SearchResult(
        title,
        url,
        excerpt,
        source="zh_articles",
        rank=1,
        trace={
            "snippet_origin": "page_body",
            "extractor": method,
            **({"section_match": "named_record"} if record else {}),
            **({"script_conversion": "t2s"} if spec and spec.traditional else {}),
            "discovery": "recent" if target.fresh else "packaged",
            "directory": row.origin,
            "parent": row.parent,
            "body_hits": target.body_hits,
            "new_links": added,
            "body_chars": len(body),
            "organic_rank": 1,
        },
    )
    return value + 0.25 * target.score, evidence


def actionable(query: str, item: SearchResult) -> bool:
    if item.source != "zh_articles" or item.trace.get("snippet_origin") != "page_body":
        return False
    if (game := zh_structure.play_name(query)) and zh_structure.activity(item.title, ""):
        return bool(game in item.title and zh_structure.play_rules(item.snippet))
    return zh_focus.provides(query, item.title, item.snippet)


def named_record(query: str, item: SearchResult) -> bool:
    """Verify the reader's current preview, even after snippets are trimmed."""
    return bool(
        item.source == "zh_articles"
        and getattr(item, "trace", {}).get("snippet_origin") == "page_body"
        and item.trace.get("section_match") == "named_record"
        and zh_records.supported(query, item.title, item.snippet[:150])
    )


def search(query: str, limit: int, *, budget: float = 0.82) -> list[SearchResult]:
    """Read at most two origin hosts concurrently, or refresh one missing topic."""
    from concurrent.futures import ThreadPoolExecutor

    if not eligible(query) or limit < 1 or budget <= 0:
        return []
    deadline = time.monotonic() + min(0.92, budget)
    extra, busy, checked = zh_fresh.snapshot()
    chosen: dict[str, Candidate | str] = {}
    # Deduplicate by host before truncating. One large site can occupy all
    # ten leading slots even when a second guide has the same section.
    ranked = candidates(query, extra=extra, limit=42)
    for position, item in enumerate(ranked):
        if position >= 10 and (item.body_hits < 2 or item.score < ranked[0].score * 0.55):
            continue
        host = urlsplit(item.entry.url).netloc
        if host in busy or zh_policy.excluded(item.entry.url):
            continue
        chosen.setdefault(host, item)
        if len(chosen) >= 2:
            break
    if len(chosen) < 2 and (section := _section(query, busy.union(chosen), checked)):
        chosen.setdefault(urlsplit(section).netloc, section)
    if not chosen:
        return []
    if len(chosen) == 1:
        got = [_visit(query, next(iter(chosen.values())), deadline)]
    else:
        with ThreadPoolExecutor(max_workers=len(chosen)) as pool:
            futures = [pool.submit(_visit, query, t, deadline) for t in chosen.values()]
            got = [job.result() for job in futures]
    # Prioritize an actual matching passage over a high-scoring index hit.
    selected = sorted(
        (r for r in got if r),
        key=lambda r: (not actionable(query, r[1]), -r[0]),
    )
    rows = []
    for n, (_, article) in enumerate(selected[:limit], 1):
        article.rank = n
        article.trace["organic_rank"] = n
        rows.append(article)
    return rows
