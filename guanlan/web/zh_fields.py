"""Classify the requested field separately from matching the topic.

All evidence comes from the original title and visible answer. A hit for a
different measure or condition cannot be repaired by generated questions.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

from . import zh_terms

_NUMBER = re.compile(
    r"(?<![\da-z.])(\d+(?:[.]\d+)?)\s*"
    r"(毫[克升米]|公斤|千[米克瓦]|厘米|公分|分钟|小时|毫秒|摄氏度|[克度米斤升%℃]|kg|mg|cm|mm|km|ml|g(?![a-z])|[km]hz)",
    re.I,
)
_UNIT = re.compile(
    r"(?:多少|几|多长|多大|多重)\s*"
    r"(毫米|厘米|毫升|分钟|小时|毫克|公斤|千克|公里|千米|摄氏度|毫秒|"
    r"分(?!别|钟|之|类|量|辨|段)|升(?!级)|[天周岁度克斤米秒])"
)
_UNIT_MATCH = {
    "度": "度|摄氏度|℃|°c|°",
    "公斤": "公斤|千克|kg",
    "克": "克|g",
    "千米": "千米|公里|km",
    "毫米": "毫米|mm",
    "厘米": "公分|厘米|cm",
    "毫升": "毫升|ml",
}
# A duration can be expressed in another unit. A point is not a minute,
# a temperature is not an angle, and a number in a title is not a value
# in the answer. These groups only check for potentially useful evidence.
_DIMENSIONS = (
    (
        "天 周 秒 分钟 小时 毫秒",
        r"毫秒|秒|分钟|小时|钟头|天|[一-鿿]{0,2}日(?!本|历|志|记)|礼拜|周|个月|年",
    ),
    ("厘米 毫米 米 千米 公里", r"千米|公里|米|公分|厘米|毫米|[ckm]?m\b"),
    ("毫克 克 斤 公斤 千克", r"毫克|克|千克|公斤|斤|[km]?g\b"),
    ("升 毫升", r"毫升|升|公升|m?l\b"),
    ("度 摄氏度", r"(?:摄氏|华氏)?度|[℃℉°]"),
    ("岁", r"岁|个月|月龄|周岁"),
    ("分", r"分(?!钟|贝|米|之)|点积分"),
)
_QUANTITY = r"(?:\d|[零〇一二两三四五六七八九十百千万半])\s*(?:个半|个|多|余|来)?"
_DIMENSION_RE = {
    unit: re.compile(_QUANTITY + r"\s*(?:" + pattern + ")", re.I)
    for names, pattern in _DIMENSIONS
    for unit in names.split()
}
_NO_FIXED_VALUE = re.compile(
    r"不(?:计分|得分|限时)|没有(?:统一|固定|明确|规定|具体)|"
    r"无(?:固定|统一|明确|上限)|因(?:人|地|时)而异|视.{1,8}而定"
)
_PRICE_QUERY = re.compile(
    r"(?:价格|价钱|售价|费用|价位|报价|[标单原总市定官票时房油水电底估起均]价).{0,6}(?:多少|几块|多少元)|"
    r"(?:多少|几块)钱|(?:要|得|花|卖|值)多少元"
)
_PRICE_TEXT = re.compile(
    r"免费|不收费|无需付费|不花钱|[¥￥$]\s*\d|" + _QUANTITY + r"\s*(?:元|块钱|美金|美元|英镑|欧元)"
)
_WHICH_PRODUCT = re.compile(
    r"(?:哪(?:些|一?个|一?种|一?类|一?款)?|什么)(?:牌子|品牌|型号|厂商)(?:的)?"
)
_SERIES = re.compile(r"(?:[a-z][a-z]*[- ]?\d[a-z0-9.-]*|品牌|型号|牌子|厂商|系列)", re.I)
_INDEFINITE = re.compile(r"(?:前|这|那|最近|头|好|接下来|已经|连续|过去|未来)几$")
_BOUND_NOUN = re.compile(r"(?:的|含|用|被)([一-鿿])([一-鿿]{2})")
_EVENT = re.compile(r"(?:被|遭|遇到)([一-鿿]{2,4}?)(?:的?时候|时|之后|以后|后)")


def _bound_modifiers(query: str) -> tuple[str, ...]:
    """Recover short noun modifiers lost by the bigram tokenizer.

    For noun+noun after a particle, keep the single character only when
    the second noun is better attested than the alternative segmentation.
    """
    names = []
    for match in _BOUND_NOUN.finditer(query):
        part, head = match.groups()
        count, tag = zh_terms._entry(head)
        if (
            tag.startswith("n")
            and zh_terms._entry(part)[1] == "n"
            and count > zh_terms._entry(part + head[0])[0]
        ):
            # A further noun binds the whole nominal compound, e.g.
            # 「的锌离子浓度」; a generic chart can omit both nouns.
            following = query[match.end() : match.end() + 2]
            if len(following) == 2 and zh_terms._entry(following)[1].startswith("n"):
                names.append(part)
            else:
                names.append(part + head)
    return tuple(names)


class _Request(NamedTuple):
    units: tuple[str, ...]
    price: bool
    product: str
    periods: tuple[str, ...]
    modifiers: tuple[str, ...]
    events: tuple[str, ...]


@lru_cache(maxsize=256)
def _needs(query: str) -> _Request:
    units = tuple(
        dict.fromkeys(
            m[1]
            for m in _UNIT.finditer(query)
            if not _INDEFINITE.search(query[: m.start(1)].rstrip())
            and not (m[0].startswith("几") and query[m.end() :].startswith(("前", "之前", "以前")))
        )
    )
    product = ""
    if match := _WHICH_PRODUCT.search(query):
        for token in zh_terms._words(query[match.end() :]):
            if not zh_terms._entry(token)[1].startswith("n"):
                break
            product += token
    periods = ()
    if "代" in query or "朝" in query:
        periods = tuple(
            word
            for word in zh_terms._words(query)
            if word.endswith(("代", "朝")) and zh_terms._entry(word)[1] == "t"
        )
    events = tuple(
        term for term in _EVENT.findall(query) if zh_terms._entry(term)[1].startswith(("n", "v"))
    )
    return _Request(
        units, bool(_PRICE_QUERY.search(query)), product, periods, _bound_modifiers(query), events
    )


def relevant_value(query: str, title: str, passage: str) -> bool:
    """Drop topic-only results when the requested field is entirely absent.

    This is intentionally weaker than full support. A range, equivalent unit
    or explicit 'no fixed value' can help. Do not infer the missing condition.
    """
    units, price, product, periods, modifiers, events = _needs(query)
    if periods and any(t not in title and t not in passage for t in periods):
        return False
    if (
        product
        and (product not in title and product not in passage)
        and not _SERIES.search(passage)
    ):
        return False
    if modifiers or events:
        shown = title + "\n" + passage
        if any(word[1:] in shown and word[0] not in shown for word in modifiers):
            return False
        if any(not any(c in shown for c in word) for word in events):
            return False
    if not units and not price:
        return True
    if units and _NUMBER.search(query) and not _ADJUSTMENT.search(query):
        # Never present an ordinary operating value as calculated for
        # different, explicit input parameters.
        for number, unit in _NUMBER.findall(query):
            if not _contains_value(title + "\n" + passage, number, unit):
                return False
    return (
        any(_DIMENSION_RE[unit].search(passage) for unit in units)
        or (price and bool(_PRICE_TEXT.search(passage)))
        or bool(_NO_FIXED_VALUE.search(passage))
    )


_RANGE_VALUE = re.compile(
    r"(?<![a-z\d.])(\d+(?:\.\d+)?)\s*(?:[-~–—～到至]\s*(\d+(?:\.\d+)?)\s*)?"
    r"(摄氏度|℃|°c|度|°|千米|公斤|千克|厘米|毫米|公分|毫升|毫克|克|米|分钟|小时|%"
    r"|kg|mg|km|cm|mm|ml|g)(?![a-z])",
    re.I,
)
_ADJUSTMENT = re.compile(r"改成|调到|提高|降低|换成|升到|降到|差多少|合适吗|可以吗|行吗")


def _intervals(passage: str, unit: str):
    label = _UNIT_MATCH.get(unit, re.escape(unit))
    for low, high, tag in _RANGE_VALUE.findall(passage):
        if re.fullmatch(label, tag, re.I):
            a, b = float(low), float(high or low)
            yield min(a, b), max(a, b)


def _contains_value(text: str, number: str, unit: str) -> bool:
    if re.search(
        rf"(?<![\d.]){re.escape(number)}\s*(?:{_UNIT_MATCH.get(unit, unit)})(?![a-z])",
        text,
        re.I | re.ASCII,
    ):
        return True
    return any(a <= float(number) <= b for a, b in _intervals(text, unit))


def wrong_quantity(query: str, passage: str) -> bool:
    """Do not offer another recipe's quantities for an explicit input.

    Check only numerical questions with competing values in the same
    units. A missing detail and a mismatched range are different cases.
    """
    if not AMOUNT.search(query) or _ADJUSTMENT.search(query):
        return False
    for number, unit in _NUMBER.findall(query):
        intervals = list(_intervals(passage, unit))
        if intervals and not any(a <= float(number) <= b for a, b in intervals):
            return True
    return False


_IDENT = re.compile(r"(?<![a-z0-9])[a-z]+\d+[a-z0-9]*|(?<![a-z0-9])\d+[a-z]{2,}[a-z0-9]*", re.I)


AMOUNT = re.compile(r"(?:多少|几(?!乎)|多长时间|多[长宽重高深粗热]|比[例重]|用量)")


def has_qualifiers(query: str, visible: str) -> bool:
    for number, unit in _NUMBER.findall(query):
        if not _contains_value(visible, number, unit):
            return False
    need = _needs(query)
    if any(term not in visible for term in need.events + need.modifiers):
        return False
    for unit in need.units:
        if not re.search(
            rf"(?:\d|[一二三四五六七八九十百两半])\s*(?:{_UNIT_MATCH.get(unit, unit)})",
            visible,
            re.I,
        ):
            return False
    if any(
        not re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", visible, re.I)
        for w in _IDENT.findall(query)
        if not _NUMBER.fullmatch(w)
    ):
        return False
    return True
