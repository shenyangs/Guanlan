"""Coarse, non-textual hints for choosing a readable origin before fetching.

One byte per kind of evidence, one bit per overlapping body section. A bit
never supplies an answer. The current page and its title must be read and
all conditions checked again. The order below is part of article schema 5.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

from guanlan.web import zh_focus as focus

# Keep patterns used at ingest independent of the local article database.
# This also keeps two builds from differing because of a previously installed
# phrase vocabulary. Only positive instructions, not a question or a teaser,
# may count as evidence.
_QUESTION = re.compile(r"能不能|可不可以|是不是|要不要|是否|算不算|[吗么呢][？?]?$|[？?]$")
_QUANTITY = re.compile(
    r"[零一二两三四五六七八九十\d]\s*(?:[~～至到—-]\s*[一二三四五六七八九十\d]+)?\s*(?:分钟|小时|人|只|张|米|次|步|拍|组|杯|克|圈|岁|回合|秒|厘米|层|度|枚|行|颗|个月|天)"
)
_ACTION = re.compile(
    r"先[把将用让在做放]|然后|接着|再[把将让用做放]|准备好|下一步|依次|轮流|逐步|向[前后左右上下]|"
    r"按住|握住|对准|点击|调整|插入|拧紧|移动|按下|倒入|注入|切换|打开|找到|放入|折叠|沥干|剪去|剪掉|"
    r"反复|重复|直至|直到|即可|交替|转动|抬起|向外|弯曲|保持|蹬地|带动|发力"
)
# Order is deliberately fixed, including the more specific subtypes below.
_BASE = (
    (focus._AMOUNT, focus._NUMBER),
    (focus._CHOOSING, focus._CRITERION),
    (focus._HOW, _ACTION),
)
_MATCHERS = (*_BASE, *focus._OPERATIONS)


def encode(blocks: Iterable[str]) -> bytes:
    result = bytearray(len(_MATCHERS))
    for i, block in enumerate(blocks):
        if i >= 8:
            break
        clean = "\n".join(
            sentence
            for sentence in re.split(r"[。\r\n；！!]|(?<=[？?])", block)
            if len(sentence) >= 7
            and not _QUESTION.search(sentence)
            and not focus._PROMO.search(sentence)
            and not focus._EDITORIAL.search(sentence)
        )
        if not clean:
            continue
        for k, (_, pattern) in enumerate(_MATCHERS):
            if pattern.search(clean) or (k == 0 and _QUANTITY.search(clean)):
                result[k] |= 1 << i
    return bytes(result)


@lru_cache(maxsize=256)
def intent(query: str) -> int | None:
    # The last verb is the requested operation. A preceding circumstance
    # ("清洗后如何存放") must not turn into the task.
    if m := re.search(
        r"(?:怎么|如何|怎样)(?:正确|才能|来)?([一-鿿]{2})(?:呢|好|才好)?[?？ ]*$", query
    ):
        for k, (verb, _) in enumerate(focus._OPERATIONS, len(_BASE)):
            if verb.fullmatch(m[1]):
                return k
    # Definition/contrast phrases appear in too many unrelated passages.
    if focus._REASON.search(query) or focus._MEANING.search(query) or focus._COMPARE.search(query):
        return None
    for k, (ask, _) in enumerate(_BASE):
        if ask.search(query.rstrip("?？ ")):
            return k
    return None


def support(
    kind: int | None,
    summary: bytes,
    sectors: dict[str, int],
    weights: dict[str, float],
    length: int,
) -> float:
    """Reward passages sharing the requested operation and rare subject terms."""
    if kind is None or len(summary) != len(_MATCHERS) or not length:
        return 0.0
    mask = summary[kind]
    if not mask:
        # A preview, video pointer or very short post is a particularly poor
        # candidate for a procedure. Unknown (unread) pages stay neutral.
        if kind >= len(_BASE) - 1 and length < 140:
            return -8.0
        return -1.6
    if not sectors:
        return 0.0
    costs = [0.0] * 8
    total = 0.0
    for term, hits in sectors.items():
        weight = weights[term]
        total += weight
        active = mask & hits
        while active:
            bit = active & -active
            costs[bit.bit_length() - 1] += weight
            active -= bit
    ratio = max(costs) / max(0.01, total)
    # A generic procedural indicator is only a small tie-breaker. An
    # operation-specific tool and action occurring together is stronger.
    amount = 6.0 if kind >= len(_BASE) else 2.6
    return amount * max(0, 1.4 * ratio - 0.4) * min(1.0, len(sectors) / 3)
