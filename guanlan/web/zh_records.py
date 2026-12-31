"""Evidence in an explicitly named row of an article.

A question about a single entry in a long reference often contains three
different spans: the setting, the name of the entry and its requested action.
Don't count the neighbour's symptoms/steps as evidence for this entry. A
selector never searches the network, uses guessed aliases or joins two rows.
"""

from __future__ import annotations

import re
from functools import lru_cache

from . import zh_concepts, zh_fields, zh_focus, zh_qualifiers, zh_terms

_LABEL = re.compile(
    r"(?m)^[ \t]*(?:(?:[（(]?[一二三四五六七八九十\d]{1,3}[)）、.．])[ \t]*)?"
    r"([一-鿿]{2,12})[：:][ \t]*([^\r\n]{16,})"
)
_GENERIC = re.compile(
    r"^(?:简介|描述|名称|做法|特点|步骤|使用方法|注意事项|建议|分析|提示|优点|缺点|"
    r"结论|说明|举例|功效|总结|例如|比如|原因|答案|问题|答复|操作|适用范围|原理|"
    r"方法|推荐|注意|材料|工具|准备|条件|技巧|详情|链接|价格|结果|第.{1,3}步)$"
)
_NEED = re.compile(r"如何|怎么|怎样|应该|哪里|哪[边侧个只]|往哪|还是|方向|顺序|步骤|方法|技巧")
_BAD = re.compile(
    r"误区|错误示范|错误示例|反例|反面教材|不适用|错误做法|[？?]|"
    r"不正确|有误|改正前|免责声明|以下为错|禁止模仿|^假如"
)
_MARKS = re.compile(r"[。！；!;]")
_EXPLICIT = re.compile(r"[不未没无][一-鿿]{0,5}$")
_POSITIVE = re.compile(r"[,，。；;][一-鿿]{0,4}$")
_TOPIC = re.compile(r"[^。！？；;\n，,]{2,30}(?:[，,。！；;]|$)")
_QUOTE = " … "
_BOUND = re.compile(
    r"(?:[一二三四五六七八九十百千万两半\d]+(?:元|块钱|个月|周岁|岁|小时|毫米|厘米|米|公斤|千克)|"
    r"[黑白红黄蓝绿橙紫灰青粉金银棕]色|婴儿|新生儿|婴幼儿|幼儿|儿童|成人|成年人|未成年人|老人|孕妇)"
)
_WHEN = re.compile(r"([^，,。？！\n]{2,24})(?:的时候|的情况下|状态下|期间|的前提下)")


def _missing_scope(query: str, shown: str) -> bool:
    if any(m[0] not in shown for m in _BOUND.finditer(query)):
        return True
    if any(w not in shown and zh_terms._entry(w)[1] == "ns" for w in zh_terms.terms(query)):
        return True
    for condition in _WHEN.finditer(query):
        # A step in the right row may still be for a different operating
        # condition. A bare question word cannot certify that condition.
        parts = zh_terms.terms(condition[1])
        if parts and not any(w in shown for w in parts):
            return True
    return False


def _paired(value: str, term: str) -> bool:
    """A negative branch must be paired with an explicit positive branch."""
    for index in (m.start() for m in re.finditer(re.escape(term), value)):
        if index < 1 or not _EXPLICIT.search(value[max(0, index - 6) : index]):
            continue
        for match in re.finditer(re.escape(term), value[index + len(term) :]):
            offset = index + len(term) + match.start()
            lead = value[max(0, offset - 6) : offset]
            if _POSITIVE.search(lead) and not _EXPLICIT.search(lead):
                return True
    return False


def _intro(query: str, body: str, position: int, words: tuple[str, ...], row: str) -> str:
    """Only use context literally printed in a short introductory statement."""
    opening = body[: min(260, position)]
    if previous := _LABEL.search(opening):
        opening = opening[: previous.start()]
    for word in words:
        if not (2 <= len(word) <= 8 and word in opening and word not in row):
            continue
        freq, pos = zh_terms._entry(word)
        if not (0 < freq < 1800 and pos.startswith("n")):
            continue
        for line in opening.splitlines()[:5]:
            if (
                word not in line
                or _BAD.search(line)
                or re.search(r"[:：]|对比|相比|不同于|并非|不属于|除外", line)
            ):
                continue
            for clause in _TOPIC.finditer(line):
                if word in clause[0] and (
                    clause.start() == 0 or line[clause.start() - 1] in "，,。！；;"
                ):
                    return clause[0]
    return ""


def _supported(query: str, title: str, snippet: str) -> bool:
    from . import zh_handbooks

    context, _, raw = snippet.rpartition(_QUOTE)
    match = _LABEL.match(raw)
    if not match or (label := match[1]) not in query or _GENERIC.fullmatch(label):
        return False
    value = match[2]
    if _BAD.search(raw) or zh_focus._PROMO.search(raw) or not _MARKS.search(value):
        return False
    words = zh_handbooks._words(query)
    # There must be evidence *outside* the label. Matching both halves
    # of the same four-character name is still only one mention.
    rest = query.replace(label, " ")
    parts = {
        w
        for w in words
        if len(w) >= 2
        and w in rest
        and w in value
        and w not in label
        and not _GENERIC.match(w)
        and not _NEED.fullmatch(w)
    }
    if len(label) >= 3:
        for term in zh_focus.terms(query):
            if (
                len(term) >= 2
                and term not in label
                and term in rest
                and term in value
                and any(term in w for w in words)
                and _paired(value, term)
            ):
                parts.add(term)
    if not parts:
        return False
    paired = any(_paired(value, word) for word in parts)
    if not paired and not (
        len(zh_focus._STEP.findall(value)) >= 2
        and any(w in title + context and w in rest and w not in parts for w in words)
    ):
        return False
    shown = title + "\n" + snippet
    plan = zh_qualifiers._plan(query)
    if (
        plan.negatives
        or plan.quantities
        or plan.wanted
        or plan.definition
        or _missing_scope(query, shown)
    ):
        return False
    return (
        zh_handbooks._grounded(query, title, snippet)
        and not zh_concepts.incompatible_subject(query, title + " " + context, raw, words)
        and not zh_focus._missing_counts(query, shown)
        and not zh_focus._analogy_only(query, title, snippet)
        and zh_focus.capacity_matches(query, raw)
        and zh_focus.directed(query, shown)
        and zh_fields.relevant_value(query, title, raw)
        and zh_concepts.stated(query, value)
    )


@lru_cache(maxsize=128)
def supported(query: str, title: str, visible: str) -> bool:
    return bool(
        8 <= len(query) <= 96 and _NEED.search(query) and _supported(query, title, visible[:150])
    )


def select(query: str, title: str, body: str) -> str:
    if not (8 <= len(query) <= 96 and _NEED.search(query)) or len(body) > 60000:
        return ""
    from . import zh_handbooks

    options: dict[str, str] = {}
    for match in _LABEL.finditer(body):
        label = match[1]
        if label not in query or _GENERIC.fullmatch(label):
            continue
        preceding = body[max(0, match.start() - 90) : match.start()].rstrip().rpartition("\n")[2]
        if label in options:
            return ""  # Two sections with the same label need stronger disambiguation.
        raw = match[0].strip()[:360]
        options[label] = ""
        if _BAD.search(preceding) or _BAD.search(title) or _BAD.search(raw):
            continue
        if supported(query, title, raw[:150]):
            options[label] = raw
        elif context := _intro(query, body, match.start(), zh_handbooks._words(query), raw[:150]):
            joined = context + _QUOTE + raw
            if supported(query, title, joined[:150]):
                options[label] = joined
        if len(options) >= 4:
            return ""
    return next(iter(options.values())) if len(options) == 1 else ""
