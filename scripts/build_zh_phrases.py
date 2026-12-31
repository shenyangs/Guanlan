"""Discover recurrent compounds from reviewed article headings and labels.

The runtime uses these hints to trim conversational glue around unknown terms
and to restore lexical units split by a general-purpose dictionary. Input is
public headings and in-page labels, never user queries, examples, tests, or system search history.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Iterator

_RUN = re.compile("[一-鿿]+")
_GLUE = re.compile(
    r"什么|哪[种个些里款]|怎么|怎样|为什么|如何|关[系于]|几种|时候|需要|区别|技巧|原因|"
    r"可以|容易|简单|教程|教你|方法|一定|必看|知识|相关|基本|注意|选择|分享|使用|"
    r"新手|入门|推荐|初学|是否|比较|问题|练习|步骤|教学|适合|以及|常见|值得|作用|经验|"
    r"自己|指南|知道|不同|介绍|排行榜|热门|十款|品牌|快来|反思|大全|教案|商品|价格|一[种个些篇]|我们|大家|这样|这些|没有|哪些|到底|"
    r"[的了是在和与吗呢么或及而也这为最还但就都被着你我？]"
)
_EDGE = re.compile(
    r"^[他把并学来要用给做从教叫到又想让越可去带很多该先好不对将哪第含]|[中上过好去到里时前后下吗需哪有说能会要用让对大]$"
)


def discover(headings: Iterable[str]) -> Iterator[tuple[str, int]]:
    isolated: Counter[str] = Counter()
    counts: Counter[str] = Counter()
    titles: Counter[str] = Counter()
    for heading in headings:
        once: set[str] = set()
        blocks = _RUN.findall(_GLUE.sub(" ", heading))
        isolated.update(set(blocks))
        for block in blocks:
            for size in range(1, min(7, len(block)) + 1):
                for start in range(len(block) - size + 1):
                    word = block[start : start + size]
                    counts[word] += 1
                    once.add(word)
        titles.update(once)
    continuation: Counter[str] = Counter()
    for word, count in counts.items():
        if len(word) >= 3:
            for part in (word[1:], word[:-1]):
                continuation[part] = max(continuation[part], count)
    total = sum(n for w, n in counts.items() if len(w) == 1)
    for word, df in sorted(titles.items()):
        if len(word) not in range(2, 7) or df < 2 or _EDGE.search(word):
            continue
        count = counts[word]
        # A fixed extension suggests a fragment of a longer name, not a term.
        if continuation[word] > 0.85 * count:
            continue
        # Weakest cohesion over *all* splits, including beyond the first bigram.
        product = max(counts[word[:i]] * counts[word[i:]] for i in range(1, len(word)))
        mutual = math.log2(total * count / product)
        # Common constituent characters depress PMI even for a real noun.
        # Count whole, independently delimited bigrams in distinct headings
        # as additional evidence. Don't relax the rare-fragment guard.
        bonus = 0.0
        if len(word) == 2 and isolated[word] >= 5:
            bonus = min(1.2, math.log2(1 + isolated[word]) / 4)
        if mutual + bonus < 4.4 or (df < 4 and mutual < 6.0):
            continue
        yield word, df


# Use only visibly delimited headings/labels, with independent evidence in
# running prose. A high count of a substring alone is insufficient. Data from
# search logs, benchmark prompts and model-generated expansions is never used.
_LABEL = re.compile(
    r"(?:^|[\n，。！？；、：:“《【（(])\s*(?:[一二三四五六七八九十0-9]{1,3}\s*[、.．)）]\s*)?"
    r"([一-鿿]{3,6})(?=[（(:：”》】、])"
)
_TEMPLATE = re.compile(
    r"^(?:设计|引导|活动|关键|指导|教师|幼儿|学生|示范|操作|游戏)(?:过程|目标|提问|重点|要点|准备|说明|材料|意图|玩法|反思|要求|内容|小结|总结|提示|规则|环节)$"
    r"|^(?:第|如果|能|可|小结|比如|通过|根据|考虑|接着|每|请|建议|大家|一定)"
    r"|[一两二三][只个辆]|(?:内|外|上|下|里)[养种放做挑选挂穿]$"
    r"|(?:方便|应该|如何|什么|非常|可能|会有|时候|下列|一下|不宜|左右|以后)$"
)


def labels(body: str) -> set[str]:
    """Recover self-defined terminology even if only one catalogue lists it."""
    if len(body) < 16:
        return set()
    prose = body[:60000]
    result = set()
    names = dict.fromkeys(m[1] for m in _LABEL.finditer(prose))
    for name in list(names)[:150]:
        if _EDGE.search(name) or _GLUE.search(name) or _TEMPLATE.search(name):
            continue
        count = prose.count(name)
        if count >= 2 and (name + "的" in prose or name + "是" in prose or count >= 4):
            result.add(name)
    return result
