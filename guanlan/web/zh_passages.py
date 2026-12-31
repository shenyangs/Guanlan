"""Locate promising verbatim windows before applying the full Chinese ranker."""

from __future__ import annotations

import re
from functools import lru_cache
from heapq import nlargest

from guanlan.web import zh_local, zh_terms

# Avoid splitting inside decimal quantities, versions or parenthesised list markers.
_BOUNDARY = re.compile(
    r"[。！？；!?\n]\s*|(?<![\d.（(])(?=[（(]?(?:[一二三四五六七八九十1-9][、）)]|[1-9]\.(?!\d)))"
)
_INTRO = re.compile(
    r"^(?:前言|导读|摘要[:：]|问题描述|(?:作者|编辑|审核|来源)[:：|｜]|发布时间|更新时间|请参阅|了解更多|查看完整)|"
    r"(?:本文|这篇文章|本篇|今天|下面|接下来|小编|本期).{0,15}(?:分享|探讨|解答|介绍|讲解|讲述|解析|了解|一起来|带你|看看|告诉)|"
    r"(?:一起来|带大家|跟着我|一文).{0,4}(?:了解|看看|学习|读懂|看懂)|"
    r"(?:很多人|很多朋友|不少人|大家).{0,8}(?:不清楚|不知道|好奇|都在问|想知道)"
)
_PROCEDURE = re.compile(r"怎么|如何|怎样|步骤|操作|能否|可以|需要|条件")
_INSTRUCTION = re.compile(
    r"(?:如果|若).{2,32}(?:则|就|将|可以|需要|应当)|(?:点击|打开|按下|输入|选择|依次).{1,28}即可|"
    r"可以(?:将|先)|第一步|先(?:用|将|把|取|按).{1,26}(?:再|然后)"
)
_WHY = re.compile(r"为什么|为何|原因|怎么回事|原理")
_CAUSE = re.compile(r"是因为|原因(?:是|在于)|由于|所致|取决于|导致|引起")
_DEFINITION = re.compile(r"什么是|是什么|意思|是啥|叫做|指什么|全称|定义")
_EXPLAIN = re.compile(
    r"是(?:指|最常[用见]的|一[种个条类项门套款]|[^\s。？]{1,18}的(?:简称|缩写))|指的是|全称为?|简称|俗称|"
    r"又称|也叫|意为|意思是|用于|用来|表示|代表|属性(?:设置|指定|定义)|就是(?!说)"
)


@lru_cache(maxsize=256)
def _terms(query: str) -> tuple[str, ...]:
    return tuple(w.casefold() for w in zh_terms.terms(query)[:10])


def lead(query: str, text: str) -> float:
    """Reward evidence near its subject, before a second sentence can mask a teaser."""
    opening = text[:72].partition("。")[0]
    if _INTRO.search(opening[:45]):
        return -5.0
    words = _terms(query)
    lower = opening.casefold()
    topical = sum(w in lower for w in words) / max(1, len(words))
    evidence = zh_local.answer_fit(query, opening)
    if _DEFINITION.search(query) and (match := _EXPLAIN.search(opening)):
        # A definition of an unrelated noun before the query term is weak evidence.
        if any(w in lower[: match.start()] for w in words):
            evidence = 2.5
    if _WHY.search(query) and _CAUSE.search(opening) and topical:
        evidence = max(1.6, evidence)
    focus = 1.0 if words and words[-1] in lower[:30] else 0.0
    if _PROCEDURE.search(query) and topical and _INSTRUCTION.search(opening):
        evidence = max(evidence, 1.6 + focus * 0.5)
    if opening.startswith(("因此", "此外", "还有", "但是", "不过")):
        focus -= 1.3
    return 1.5 * topical + 2.2 * evidence + focus


def detail(query: str, text: str) -> float:
    # Numbered steps and generic advice are not by themselves explanations.
    signal = zh_local.passage_signal(query, text)
    if signal > 0 and (_DEFINITION.search(query) or _WHY.search(query)):
        return 0.0
    return signal


def starts(query: str, clean: str, district: str) -> list[int]:
    """Keep the expensive coverage, geography and qualifier checks bounded on long pages."""
    offsets = {0, *(m.end() for m in _BOUNDARY.finditer(clean) if len(clean) - m.end() >= 12)}
    if district:
        offsets.update(m.start() for m in re.finditer(re.escape(district), clean))
    if len(offsets) <= 14:
        return sorted(offsets)
    words = _terms(query)

    def priority(i: int) -> tuple[float, int]:
        visible = clean[i : i + 150].replace("\n", " ")
        low = visible.casefold()
        value = sum(w in low for w in words)
        if district and district in visible:
            value += 4
        return 0.6 * value + lead(query, visible), -i

    return sorted(nlargest(14, offsets, key=priority))
