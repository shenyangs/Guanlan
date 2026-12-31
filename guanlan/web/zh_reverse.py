"""Lookup of bounded paragraph pointers in the optional packaged question index.

Only spans in the original manuals can be displayed. Question vocabulary is
stored as contentless postings. Neither a posting nor a generated phrase is
evidence. The reader also works with earlier, unexpanded databases.
"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache

from . import zh_concepts, zh_focus, zh_terms

FORMAT = 14

# Multi-part printed names. Keep a clean boundary and all designators
# including single letters. Don't join arbitrary runs across punctuation.
_PRINT = re.compile(
    r"(?<![a-zA-Z0-9])(?:[a-zA-Z][a-zA-Z0-9]*[ \t‐‑–—-]+){1,3}"
    r"[a-zA-Z0-9]+(?![a-zA-Z0-9+＋]|\.[a-zA-Z0-9])"
)
_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9]*(?:[-‐‑–—][a-zA-Z0-9]+)*")
_GAP = re.compile(r"[\s‐‑–—-]+")
_MIXED = re.compile(r"[a-z][a-z0-9]{3,43}")
# Deliberately broad feature classes. Each must be supported by the
# original passage again, under the regular qualification rules.
_FACTS = (
    (
        "meaning",
        r"意思|含义|指的是|是啥|是什么|什么叫|代表什么|指什么|别名|又叫|又称|俗称|还叫",
        r"表示|是指|指的?是|意味着|叫做|称为|又叫|又称|就是|是(?:一[种类个项]|[指用把])",
    ),
    (
        "reason",
        r"原因|为什么|怎么回事|为啥|为何",
        r"由于|因此|所以|因为|导致|引起|为了|以免|从而|使得",
    ),
    (
        "amount",
        r"多[少大长高重]|几[分秒克斤米度]|用量|配比|比例|尺寸|温度",
        r"\d+(?:[.]\d+)?\s*(?:[:：℃°%克米分秒倍厘毫斤升]|(?:kg|ml|cm|mm|g)\b)|[二两三四五六七八九十]\s*[个月天周只次]",
    ),
    (
        "steps",
        r"顺序|步骤|流程|先后|接下来|先.{1,8}再|下一步",
        r"先.{1,50}(再|然后|接着|最后)|→[^。]{1,15}→|第[一二三]步",
    ),
    (
        "compare",
        r"怎么选|是选|还是|差别|区别|分辨|哪个|区分|辨别",
        r"对比|区别|分别|不同|而非|相反|反之|更适合|优先|相比|则[一-鿿]",
    ),
    (
        "repeat",
        r"多久|多长时间|多频繁|频率|几次|多长时间一次|间隔",
        r"每[周月年天次日]|每隔|[一二三四五六七八九十\d]\s*(?:天|周|月|年|分钟|秒|小时)",
    ),
)
QUESTIONS = {
    "meaning": ("是什么意思", "指的是什么"),
    "reason": ("为什么会这样", "这是怎么回事"),
    "amount": ("一般要多少", "用量怎么算"),
    "steps": ("先做哪一步", "具体顺序是什么"),
    "compare": ("有什么区别", "怎么选"),
    "repeat": ("一般要多久", "多长时间合适"),
}
ASKS = tuple((label, re.compile(ask)) for label, ask, _ in _FACTS)
ANSWERS = tuple((label, re.compile(answer)) for label, _, answer in _FACTS)


def joined(value: str) -> str:
    return _GAP.sub("", value).casefold()


@lru_cache(maxsize=256)
def printed(title: str) -> tuple[str, ...]:
    names = []
    for match in _PRINT.finditer(title):
        s = match[0]
        key = joined(s)
        if not _MIXED.fullmatch(key):
            continue
        if not any(w[:1].isupper() or any(c.isdigit() for c in w) for w in s.split()):
            continue
        names.append(key)
    return tuple(dict.fromkeys(names))


def _ages(text: str) -> tuple[str, ...]:
    if not ("岁" in text or "月" in text):
        return ()
    interval = zh_focus._age_months(text)
    if not interval:
        return ()
    low, high = interval
    if not 0 <= low <= high:
        return ()
    return tuple("age" + str(v) for v in range(low, min(144, low + 35, high) + 1))


def _names(query: str):
    return tuple(
        dict.fromkeys(v for word in _WORD.findall(query) if _MIXED.fullmatch(v := joined(word)))
    )


# The main FTS index deliberately has no single-character postings. Preserve
# a small class of independent predicates here. A match on one is never
# sufficient to identify either the topic or a requested constraint.
_PREDICATE = re.compile(
    r"(?:怎么|怎样|如何|能否|能不能|用什么|可以|直接|还要|能|要|该|先|再|去|让我|让它|让我来)"
    r"(?:不|直接|自己|再|先|把它)?([一-鿿])|"
    r"([一-鿿])(?=吗|不\2|还是|起来|一下|进去|不动|不上|不下|不了|的话|到哪|不出来)"
)


@lru_cache(maxsize=4096)
def predicate(word: str) -> bool:
    freq, pos = zh_terms._entry(word)
    return (
        word not in zh_concepts._LIGHT
        and word not in "办想请问需知求肯行例"
        and 0 < freq <= 10500
        and pos in {"v", "vn", "vg"}
    )


@lru_cache(maxsize=256)
def verbs(query: str) -> tuple[str, ...]:
    words = []
    for match in _PREDICATE.finditer(query):
        c = match[1] or match[2]
        i = match.end() - 1
        if predicate(c) and (
            not match[1]
            or i + 1 == len(query)
            or not zh_terms._entry(query[i : i + 2])[1].startswith(("n", "v"))
        ):
            words.append(c)
    return tuple(dict.fromkeys(words))


def salient(title: str, text: str):
    """A standalone verb, not a character inside a multi-character word."""
    chapter = title.split(" · ")[-1]
    head = [c for c in chapter if "一" <= c <= "鿿" and predicate(c)]
    in_body = [
        c
        for c in dict.fromkeys(text)
        if "一" <= c <= "鿿" and (c in head or text.count(c) > 1) and predicate(c)
    ]
    for c in dict.fromkeys(in_body + head):
        found = False
        for unit in (chapter, text):
            for i, letter in enumerate(unit):
                if letter != c:
                    continue
                if (
                    i
                    and zh_terms._entry(unit[i - 1 : i + 1])[1].startswith(("n", "v", "a"))
                    or i + 1 < len(unit)
                    and zh_terms._entry(unit[i : i + 2])[1].startswith(("n", "v", "a"))
                    and unit[i + 1] not in "起上开好出入走掉回住干完碎制下去"
                ):
                    continue
                found = True
                break
            if found:
                break
        if found:
            yield c


def aliases(query: str, title: str) -> set[str]:
    """Only a spelling of an actual, complete title name can cover tokens."""
    covered = set()
    codes = printed(title)
    for word in _WORD.findall(query):
        if joined(word) in codes and zh_concepts.printed_name(word, query):
            covered.update(re.findall("[a-z0-9]{2,}", word.casefold()))
    return covered


def _quoted(words) -> str:
    return " OR ".join(
        f'"{word}"' for word in sorted(set(words)) if word.isalnum() and len(word) <= 48
    )


@lru_cache(maxsize=256)
def cues(query: str):
    names = _names(query)
    age = _ages(query)
    acts = {
        word for group in zh_concepts._ACTIONS for word in group if len(word) > 1 and word in query
    }
    labels = [key for key, pattern in ASKS if pattern.search(query)]
    return names, age, tuple(sorted(acts)), tuple(labels)


def _expression(query: str, terms: set[str], *, direct: bool) -> str:
    names, age, acts, labels = cues(query)
    alternatives = []
    if names:
        alternatives.append("ask:(" + _quoted("id" + w for w in names) + ")")
    subject = _quoted([w for w in terms if w not in acts])
    if age:
        expr = "ask:(" + _quoted(age[:3]) + ")"
        aids = _quoted("alt" + w for w in acts)
        extra = [f"{{head evidence}}:({subject})"] if subject else []
        if aids and not direct:
            extra.append(f"ask:({aids})")
        if extra:
            expr = f"({expr} AND ({' OR '.join(extra)}))"
        alternatives.append(expr)
    if not direct and not age and not names and subject:
        # Index alternatives are concepts, not raw bigram matches. A second,
        # independent term must occur in the original heading or paragraph.
        tags = _quoted([*("alt" + w for w in acts), *("do" + w for w in verbs(query)), *labels])
        if tags:
            alternatives.append(f"(ask:({tags}) AND {{head evidence}}:({subject}))")
        if "meaning" in labels:
            # Only an author-declared alias in the nominated span. Do not
            # spread aliases across the collection, even for the same topic.
            parts = re.findall(
                r"(?:什么叫|何谓|所谓)([一-鿿]{2,8})|([一-鿿]{2,8})(?=是什么意思|是啥|是什么|指什么|的含义)",
                query,
            )
            tags = _quoted(
                "aka" + s
                for a, b in parts
                for w in [a or b]
                for s in (w[i:] for i in range(len(w) - 1))
                if s[:2] in terms
            )
            if tags:
                alternatives.append(f"ask:({tags})")
    return " OR ".join(alternatives)


def locate(db: sqlite3.Connection, query: str, terms: set[str], *, direct: bool):
    """At most four original passage locations. No generated answer strings."""
    match = _expression(query, terms, direct=direct)
    if not match or db.execute("PRAGMA user_version").fetchone()[0] != FORMAT:
        return {}
    result = {}
    rows = db.execute(
        "SELECT owner,beginning,ending FROM questions JOIN origins "
        "ON origins.rowid=questions.rowid WHERE questions MATCH ? "
        "ORDER BY bm25(questions,5,2,1),questions.rowid LIMIT 8",
        (match,),
    )
    for docid, start, end in rows:
        if not 0 <= start < end <= start + 240:
            continue
        result.setdefault(docid, (start, end))
        if len(result) >= 4:
            break
    return result
