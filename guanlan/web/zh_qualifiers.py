"""Bounded, local Chinese query rewriting and phrase-level ranking signals.

Ordinary term recall and source weights live in china.py. Here a constraint is
useful only alongside its topic. Keep the original query for all ranking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from guanlan.web.zh_normalize import normalize

_HAN = re.compile(r"[\u3400-\u9fff]")
_SYNTAX = re.compile(r"""[:："“”《》「」()（）|+/#@]|(?:^|\s)(?:OR\b|AND\b|NOT\b|-)""")
_OPENING = re.compile(
    r"^(?:大家好|请问(?:一下)?|请教(?:一下)?|麻烦(?:大家)?|有谁知道|有没有人知道|"
    r"我?想(?:请教|了解|知道|问问|问)(?:一下)?|能不能帮我查一下|帮我查(?:一下|查))[\s，,、]*"
)
_TAIL = re.compile(r"(?:[呢吗呀啊？?！!，,。\s]|谢谢(?:大家|了)?|求解答|在线等)+$")
# Split only at grammatical boundaries. Retain the action and both sides
# of a comparison, and never trim an arbitrary tail of terms.
_JOIN = re.compile(
    r"[,，、。;；！？?！]|(?:到底|究竟)?(?:应该|可以)?(?:怎么(?!样|回事|办)|如何|怎样)(?:才能|可以|把|将|给(?!予|付|出|力|定|水|药))?|"
    r"(?<=\w{2})(?:里(?:面)?|中|上)(?:常|经常|所)?(?:说|讲|提到|见到|称|谓)(?:到)?的(?=\s*\w{2})|"
    r"(?<=\w{2})(?:里面的?|中的|里的|上的|(?<![你我他她它目])的(?!确|士|话题))(?=\s*\w{2})|"
    r"(?:的)?情况下|的时候|有没有人知道|请问(?:一下)?|有没有什么|有没有哪些|"
    r"哪一?种|什么样的|有哪些|哪些|有没有|能不能|可不可以|能否|是否|需不需要|要不要|用不用|该不该"
)
_MEANING = re.compile(r"(?:指的?是|代表|是)?(?:什么|啥)意思$")
_DEFINITION = re.compile(
    r"(?<!为)什么叫(?:做|作)?(?=.{2})|^什么是(?=.{2})|^啥叫(?=.{2})|"
    r"(?:什么意思|啥意思|是啥|(?:是)?指(?:的?是)?什么|是什么|的含义|的定义)[呢啊吗？?！!，,。\s]*$"
)
_SPEECH = re.compile(
    r"(?<=\w{2})(?:(?:圈(?:子)?|业内|领域)?(?:中|里|上)?(?:平时|经常|常|所)?)"
    r"(?<![小传解诉学游])(?:说|讲|提到)的(?=\s*\w{2})"
)


@lru_cache(maxsize=256)
def asks_definition(q: str) -> bool:
    """Match a term lookup, excluding questions about its purpose or cause."""
    return bool(_DEFINITION.search(q)) and not re.search(
        r"为什么|原因|区别|差别|不同|步骤|方法|标准|作用|用途|条件|好处|问题|怎么|如何|哪[一个种]|多少",
        q,
    )


_CONDITION = re.compile(
    r"(?<=\w)(?=不(?:用|需要|想|能|会|加|带|含|放|要)|没有|无需|只有|必须|至少|最多)"
)
_NEGATIVE = re.compile(
    r"(?:不需要|无需|不用|不必|不想|不要|没有|没|免(?=[去装洗拆打焊])|不(?!同|锈|过|仅|少|超过|低于|高于|足|如|得不|容易|易于))"
    r"([\u3400-\u9fffa-z0-9]{1,8})"
)
_NEG_PREFIX = r"(?:不需要|无需|不用|不必|不想|不要|没有|没|不|免|避免|无)"
_GENERIC = re.compile(
    r"^(?:方法|步骤|区别|对比|区别是什么|意思|原因|注意事项|怎么办|怎么回事|怎么样|有什么|哪个好|是多少|多少|需要|可以|推荐|比较|选择|安装|操作|怎么选|入门|新手)$"
)


def compact_query(q: str) -> str:
    """Remove conversational framing for fallback indexes, preserving query syntax."""
    if len(q) > 512 or not _HAN.search(q) or _SYNTAX.search(q):
        return q
    return _compact(q)


_INTERVAL_ACTION = re.compile(
    r"(?P<topic>[一-鿿]{2,10}?)(?:多久|多长时间|几天|几周|几个月)(?:需要|要)?"
    r"(?P<verb>[一-鿿])一次(?P<object>[一-鿿]?)[？? ]*"
)


@lru_cache(maxsize=256)
def interval_action(query: str) -> tuple[str, str] | None:
    """Recover the object in 鱼缸水多久换一次 and 鱼缸多久换一次水."""
    m = _INTERVAL_ACTION.fullmatch(query)
    if not m or any(c in query for c in "不无没别禁"):
        return None
    from guanlan.web import zh_terms

    topic, verb, obj = m["topic"], m["verb"], m["object"]
    if not obj:
        from guanlan.web import zh_phrases

        if len(topic) < 3 or zh_terms._entry(topic)[0]:
            return None
        topic, obj = topic[:-1], topic[-1]
        if not zh_terms._entry(topic)[1].startswith("n") and topic not in zh_phrases.learned(topic):
            return None
    if not zh_terms._entry(obj)[1].startswith("n"):
        return None
    return topic, verb + obj


@lru_cache(maxsize=256)
def _compact(q: str) -> str:
    if frequency := interval_action(q):
        return " 多久 ".join(frequency)
    text = _TAIL.sub("", q.strip())
    while match := _OPENING.match(text):
        text = text[match.end() :]
    if asks_definition(text):
        text = _SPEECH.sub(" ", text)
        # A field marker is scaffolding only if a separate target follows.
        # Preserve it when the user is asking what the marker itself means.
        text = re.sub(
            r"(?<=\w{2})(?:黑话|术语|行话|俚语)(?:中|里|的)?"
            r"(?=\s*[“「‘《]?\w{2,18}[”」’》]?\s*(?:是什么|什么意思|啥意思|是啥|指什么|的含义|的定义))",
            " ",
            text,
        )
        # An unmarked field/term boundary, e.g. 摄影里移轴. Keep units
        # and compounds intact and let the normal rules handle 里的/里面.
        text = re.sub(
            r"(?<=\w{2})(?<![公海英千万])里(?![的面程])(?=\w{2,18}(?:是|指|什么|啥|的含义|的定义))",
            " ",
            text,
        )
        text = re.sub(r"(?<!为)什么叫(?:做|作)?(?=.{2})|^啥叫(?=.{2})", " ", text)
        text = re.sub(r"(?<=\w{2})(?:是)?指(?:的?是)?什么$", " 意思", text)
    text = _MEANING.sub(" 意思", text)
    text = re.sub(r"(?<=\w{2})(?:是什么|是啥)$", "", text)
    text = re.sub(r"^在(\w{2,8})[上里](?=如何|怎么|怎样)", r"\1 ", text)
    text = re.sub(r"(?:在|如果)(?=没有)", " ", text)
    text = _CONDITION.sub(" ", _JOIN.sub(" ", text))
    text = re.sub(r"(?<=\w{2})(?=用什么|需要什么|多少|多大|多久|第几)", " ", text)
    # A lone interrogative carries no subject. Preserve the input in that case.
    result = " ".join(text.split())
    return result if len(result) >= 2 and result != "意思" else q


# Compare quantities within a dimension. Keep count units distinct, including
# ordinal references. A 12 cm part is neither a 12 mm part nor a 112 cm part.
_UNITS = {
    **dict.fromkeys(("mm", "毫米"), ("mm", 1)),
    **dict.fromkeys(("cm", "厘米", "公分"), ("mm", 10)),
    **dict.fromkeys(("m", "米"), ("mm", 1000)),
    **dict.fromkeys(("km", "公里", "千米"), ("mm", 1000000)),
    **dict.fromkeys(("克", "g"), ("g", 1)),
    **dict.fromkeys(("千克", "公斤", "kg"), ("g", 1000)),
    **dict.fromkeys(("毫升", "ml"), ("ml", 1)),
    **dict.fromkeys(("升", "l"), ("ml", 1000)),
    **dict.fromkeys(("小时", "h"), ("min", 60)),
    **dict.fromkeys(("分钟", "min"), ("min", 1)),
    **{
        u: (u, 1)
        for u in "元 倍 倍率 瓦 度 岁 天 年 月 周 人 号 页 册 集 话 章 级 次 % gb tb hz".split()
    },
}
_UNIT = "|".join(sorted(_UNITS, key=len, reverse=True))
_QUANTITY = re.compile(
    r"(?:(?P<pre>不超过|不高于|最多|至多为?|不低于|不少于|最少|至少|超过|低于|小于|大于|>=|<=|≥|≤|>|<)\s*)?"
    rf"(?<![a-z0-9.])(?P<n>\d{{1,10}}(?:\.\d{{1,6}})?)\s*(?P<u>{_UNIT})(?![a-z])(?:\s*(?P<post>以上|以下|以内|之内))?"
)
_WANTED = re.compile(rf"(?:第几|几|多少)\s*({_UNIT})(?![a-z])")
_DIRECTION = {
    **dict.fromkeys("不超过 不高于 最多 至多 至多为 低于 小于 <= ≤ < 以下 以内 之内".split(), -1),
    **dict.fromkeys("不低于 不少于 最少 至少 超过 大于 >= ≥ > 以上".split(), 1),
}
_AMOUNT = tuple[str, float, int]


def _quantities(text: str) -> tuple[_AMOUNT, ...]:
    result: list[_AMOUNT] = []
    for match in _QUANTITY.finditer(text):
        unit, scale = _UNITS[match["u"]]
        value = round(float(match["n"]) * scale, 6)
        result.append((unit, value, _DIRECTION.get(match["pre"] or match["post"], 0)))
        if len(result) == 24:
            break
    return tuple(result)


def _fit(need: _AMOUNT, found: tuple[_AMOUNT, ...]) -> float:
    unit, value, direction = need
    same = [(v, d) for u, v, d in found if u == unit]
    if not same:
        return -0.45
    if any(value == v and direction * d >= 0 for v, d in same):
        return 1.15
    if direction and any((v - value) * direction > 0 and direction * d >= 0 for v, d in same):
        return 0.45
    return -1.6


@dataclass(frozen=True)
class _Plan:
    terms: tuple[str, ...]
    negatives: tuple[tuple[str, re.Pattern[str]], ...]
    quantities: tuple[_AMOUNT, ...]
    wanted: tuple[str, ...]
    definition: bool


@lru_cache(maxsize=256)
def _plan(q: str) -> _Plan:
    text = normalize(compact_query(q))
    text = re.sub(r"^什么是(?=.{2})", "", text).lstrip()
    wanted = tuple(dict.fromkeys(_UNITS[u][0] for u in _WANTED.findall(text)))
    quantities = _quantities(text)
    text = _WANTED.sub(" ", _QUANTITY.sub(" ", text))
    # In a domain-specific expression, retain the domain as the first term.
    parts = re.split(
        r"\s+|(?<=\w{2})(?:里|中|和)(?=\w{2})|有什么|用什么|需要什么|多大|多久|(?<!不)(?:以后|之后|后)?需要|每天",
        text,
    )
    terms: list[str] = []
    negatives: list[tuple[str, re.Pattern[str]]] = []
    for part in parts:
        if match := _NEGATIVE.search(part):
            stem = match[1] if len(match[1]) <= 3 else match[1][:2]
            # Questions about a failure describe a symptom. A source may
            # qualify it (不易、不能、无法) instead of repeating the exact
            # negative. Never apply this to explicit tool/material exclusions.
            negative_prefix = _NEG_PREFIX
            if (
                part[match.start() : match.start(1)] in {"不", "没"}
                and re.search(r"为什么|为何|怎么回事|原因|怎么办|如何解决|怎么解决", q)
                and not re.match(r"加|用|带|含|放|装|需要|要|能|想|必", stem)
            ):
                negative_prefix = r"(?:不(?:易|容易|能|会|再|正常)?|未能?|没(?:有)?|无法|难以)"
            negatives.append((stem, re.compile(negative_prefix + re.escape(stem))))
            prefix = part[: match.start()]
            tail = part[match.start(1) + len(stem) :]
            if len(prefix) >= 2 and not _GENERIC.fullmatch(prefix):
                terms.append(prefix)
            part = tail
        if len(part) >= 2 and not _GENERIC.fullmatch(part):
            terms.append(part)
    return _Plan(
        tuple(dict.fromkeys(terms))[:10],
        tuple(negatives[:4]),
        quantities[:6],
        wanted[:3],
        text.endswith(" 意思"),
    )


def _phrase_fit(terms: tuple[str, ...], title: str, snippet: str) -> tuple[float, bool]:
    """Reward nearby phrases. A generic homonym by itself should not suffice."""
    if not terms:
        return 0.0, False
    subject = terms[0]
    # Restore the strict phrase only across a grammatical bridge in the
    # heading. Keep both sides intact and keep scoring all other qualifiers.
    if len(subject) >= 6 and subject not in title and len(terms) > 1:
        for gap in re.finditer(r"(?:过程(?:中)?|期间|时(?!间))的?|的", title):
            if gap.start() < 2 or len(title) - gap.end() < 2:
                continue
            folded = title[: gap.start()] + title[gap.end() :]
            start = folded.find(subject)
            if (
                start >= 0
                and start + 2 <= gap.start() <= start + len(subject) - 2
                and any(t in title for t in terms[1:])
            ):
                title = folded
                break
    if subject not in title and subject not in snippet:
        # An isolated ending of a compound may have a common, unrelated
        # meaning. Never infer a positive match from a pair of fragments.
        if len(subject) >= 6 and _HAN.fullmatch(subject[0]):
            if any(subject[-2:] in field for field in (title, snippet)) and not any(
                subject[:2] in field for field in (title, snippet)
            ):
                return -1.2, False
        return (
            -1.65 if any(term in title or term in snippet for term in terms[1:]) else 0.0
        ), False
    if len(terms) == 1:
        return 0.0, True
    # Do not manufacture proximity by joining the end of a headline to the
    # beginning of an unrelated excerpt or crossing sentence boundaries.
    windows = [
        sentence[max(0, pos - 30) : pos + len(subject) + 30]
        for sentence in (title, *re.split(r"[。！？!?\n]", snippet))
        if (pos := sentence.find(subject)) >= 0
    ]
    near = max((sum(term in w for term in terms[1:]) for w in windows), default=0)
    score = 1.65 * near / (len(terms) - 1)
    if any(term not in title and term not in snippet for term in terms[1:]):
        score -= 0.8
    return score, True


def adjustment(q: str, title: str, snippet: str) -> float:
    """Add to topical_bonus using raw fields (before removing punctuation)."""
    if len(q) > 512 or not _HAN.search(q) or _SYNTAX.search(q):
        return 0.0
    plan = _plan(q)
    if not plan.terms:
        return 0.0
    if (
        len(plan.terms) == 1
        and len(plan.terms[0]) < 6
        and not (plan.quantities or plan.negatives or plan.wanted or plan.definition)
    ):
        return 0.0
    heading = normalize(title[:180])
    body = normalize(snippet[:640])
    score, on_topic = _phrase_fit(plan.terms, heading, body)
    text = f"{heading}\n{body}"
    # A whole descriptive clause can be mistaken for the subject. Only
    # repair this lexical penalty with several co-occurring concrete terms.
    # Never waive numerical requirements, negation or comparison checks.
    if (
        not on_topic
        and score < -1
        and max(map(len, plan.terms)) >= 6
        and not (plan.wanted or plan.quantities or plan.definition)
        and not re.search("区别|不同|相比|还是|比较|相同|差别|哪个|两者", q)
    ):
        from guanlan.web.zh_intent import analyze

        if intent := analyze(q):
            shared = intent.matches(heading + "\n" + body[:150])
            first, second = intent.keys[:2]
            pair = (
                first.pos.startswith("n")
                and second.pos.startswith("n")
                and first.offset + len(first.name) == second.offset
                and len(first.name) == len(second.name) == 2
            )
            if (
                len(shared) >= 3
                and len(shared.intersection(intent.ranked)) * 2 >= len(intent.ranked)
                and (not pair or (first.name in shared and second.name in shared))
                and all(
                    neg.search(text)
                    or (
                        # For a fixed parameter, the two other settings
                        # must both occur. No implied tool exclusions.
                        stem in {word for word, _ in intent.fixed}
                        and stem not in text
                        and any(a in shared and b in shared for a, b in intent.pairs)
                        and intent.keeps_fixed(text)
                    )
                    for stem, neg in plan.negatives
                )
            ):
                subject = next(t for t in intent.subjects if t in shared)
                parts = (subject, *(t for t in intent.ranked if t != subject))
                local = body[:150]
                for word, pattern in intent.modifiers:
                    local = pattern.sub(word, local)
                score, on_topic = _phrase_fit(parts, heading, local)
    conflict = False
    if plan.quantities or plan.wanted:
        found = _quantities(text)
        if plan.quantities:
            fits = [_fit(v, found) for v in plan.quantities]
            conflict = min(fits) < -1
            score += sum(fits) / len(fits)
        if on_topic and plan.wanted:
            score += (
                1.2 * sum(any(u == w for u, _, _ in found) for w in plan.wanted) / len(plan.wanted)
            )
    for stem, negative in plan.negatives:
        if negative.search(text):
            score += 1.5
        elif stem in text:
            conflict = True
            score -= 2.0
        else:
            score -= 0.45
    if plan.definition and on_topic and re.search(r"指的是|是指|意思是|也叫|又称|俗称|简称", body):
        score += 0.9
    # Proximity or a second matching constraint cannot cancel an explicit
    # contradictory measurement or the use of an excluded material.
    if conflict:
        score = min(score, -1.2)
    if not on_topic:
        score = min(score, 0.0)
    return max(-4.0, min(3.0, score))
