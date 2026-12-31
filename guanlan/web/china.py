"""Keyless Chinese search sources and multi-facet relevance checks."""

from __future__ import annotations

import html
import http.client
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import ContextVar
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Callable

from guanlan.url_policy import validate_public_url
from guanlan.web import (
    zh_intent,
    zh_local,
    zh_passages,
    zh_policy,
    zh_portals,
    zh_practical,
    zh_qualifiers,
    zh_reference,
    zh_specialist,
    zh_subject,
    zh_terms,
    zh_transit,
    zh_tutorials,
)
from guanlan.web.zh_evidence import article_evidence, informative, unpack
from guanlan.web.zh_independent import is_article_url
from guanlan.web.zh_pages import INDEPENDENT, PAGES, parse_page

if TYPE_CHECKING:
    from guanlan.web.search_types import SearchResult

_POLICY = re.compile(
    r"政策|国务院|办法|条例|补贴|政府|减免|税[务法收]|个税|扣除|印发|实施意见|行动方案|规划"
)
_SITE = re.compile(r"\bsite:([^\s)]+)", re.I)
_CJK = re.compile(r"[\u3400-\u9fff]")
PUBLIC = frozenset(
    {
        *PAGES,
        *zh_portals.LIVE,
        *zh_specialist.SOURCES,
        *zh_practical.SOURCES,
        "zh_handbooks",
        "zh_articles",
        "zh_reference",
        "zh_tutorials",
        *zh_transit.SOURCES,
        "govcn",
        "so360",
        "python_zh",
        "wiki_zh",
        "baike360",
        "campus_zh",
    }
)
_WEB = PUBLIC | {"baidu", "bing", "duckduckgo"}
_AUTO_POOL = ContextVar("zh_auto_pool", default=False)
_SLOW_WAVE = ContextVar("zh_auto_fallback", default=False)


def fallback_timeout(default: int) -> float:
    """Short socket budget only inside the automatic Chinese fallback workers."""
    return min(default, 0.28) if _SLOW_WAVE.get() else default


# Split a service intent only at the right edge. Preserve operators and named entities.
_INTENT = re.compile(
    r"(?<=[\u3400-\u9fff])(政策|开放时间|营业时间|预约方式|门票价格|预约流程|服务时间|"
    r"申请条件|申请流程|办理流程|办理条件|收费标准|手续费|使用方法|开馆时间|注意事项|区别|原因|特点)$"
)
_REQUEST = re.compile(
    r"^(?:请问\s*)?(?:如何|怎样|怎么)(?:在线|网上)?(?:办理|申请|查询|预约|开通)\s*(?=[\u3400-\u9fff]{3})"
)
_LIBRARY = {
    "开放时间": ("开馆时间", "服务时间", "开放时间", "今日开馆"),
    "借阅": ("书刊借阅", "图书借还", "借阅规则", "借阅服务"),
    "联系我们": ("联系我们", "联系方式", "电话咨询"),
}
_COMMON = {
    "最新",
    "查询",
    "关于",
    "请问",
    "相关",
    "如何",
    "什么",
    "怎么",
    "官方",
    "中国",
    "政策",
    "国务院",
}


def _network() -> Any:
    # The compatibility module populates these bindings dynamically.
    from guanlan.web import _impl

    return _impl


def _manual_hit(query: str) -> bool:
    from guanlan.web import zh_handbooks

    return bool(zh_handbooks.search(query, 1))


def _article_hit(query: str, instructional: bool) -> bool:
    from guanlan.web import zh_articles

    return zh_articles.route(query, instructional=instructional)


def public_sources(query: str, site: str | None) -> list[str]:
    if not _CJK.search(query):
        return []
    host = (site or "").lower().strip(". ")
    dedicated: list[str] = []
    if (not host or host in {"zh.wikipedia.org", "wikipedia.org"}) and _subject(query):
        dedicated.append("wiki_zh")
    if not host and not _OPERATOR.search(query) and _subject(query):
        dedicated.append("baike360")
    if (not host or host in {"docs.python.org", "python.org"}) and re.search(
        r"(?<![a-z])python(?:3)?(?![a-z])", query, re.I
    ):
        dedicated.append("python_zh")
    # Dedicated indexes precede the slower general-web fallback. Do not send site
    # queries to verticals that cannot express the domain constraint.
    primary = ["toutiao", "shenma"]
    secondary = ["quark"]
    if not host and not _SITE.search(query):
        if not _SPECIAL_SYNTAX.search(query) and len(query) <= 120:
            if local := zh_local.analyze(query):
                primary.append("mobile360")
                transit = zh_transit.indexes(query, local)
                primary.extend(transit)
                # A second general index helps narrow administrative names and outages.
                # Do not put its full round trip on every station or city lookup.
                if (
                    local.regions
                    and not transit
                    and not _blocked("slow_ddg_cn", ttl=90)
                    and (local.district or _blocked("so360") or _paused("so360"))
                ):
                    primary.insert(0, "ddg_cn")
            primary.extend(["sogou_web", "chinanews"])
            primary.extend(["sina_news", "cctv_web", "netease_web"])
            # General learning questions benefit from specialist blogs and first-hand
            # notes. Do not substitute these indexes for service or official lookups.
            learning = not (local or _POLICY.search(query)) and bool(
                _QUESTION.search(query)
                or re.search(
                    r"[?？吗]|教程|入门|经验|技巧|指南|区别|推荐|对比|测评|选购|做法|攻略|用法|意思",
                    query,
                )
            )
            if not local:
                if not _POLICY.search(query):
                    primary.extend(zh_specialist.routes(query))
                    primary.extend(zh_practical.routes(query))
                    if zh_tutorials.eligible(query):
                        primary.append("zh_tutorials")
                    # Overlap index reads with network I/O for explicit questions.
                    if learning or _manual_hit(query):
                        primary.append("zh_handbooks")
                    if zh_reference.search(query, 1):
                        primary.append("zh_reference")
                primary.extend(zh_portals.routes(query, _subject(query)))
            if not _POLICY.search(query) and (learning or _article_hit(query, bool(local))):
                primary.append("zh_articles")
            if learning:
                primary.extend(["kepuchina", "douban_note"])
                if re.search(
                    r"书籍|书单|读物|教材|哪本|哪部|作者|出版社|译本|原著|读本|小说", query
                ):
                    primary.append("douban_book")
                if re.search(r"词源|含义|定义|意思|起源|由来|别称|全称|简称|指什么|指的是", query):
                    primary.append("zhwiki_search")
            if learning or re.search(
                r"[a-zA-Z]{2,}|编程|函数|代码|软件|开发|数据库|算法|程序|表格|系统|电脑|手机|文档|设置|报错",
                query,
            ):
                primary.append("csdn_web")
        primary.extend(["news360", "wenda360"])
        secondary.append("bili_web")
    general = ["yahoo_jp", "so360"]
    # Keep at least one full web index in the fast pool for local queries,
    # or when the primary text indexes are down. Respect its own cooldown.
    if (
        "bili_web" in secondary
        and not _SPECIAL_SYNTAX.search(query)
        and (
            "mobile360" in primary
            or (_blocked("toutiao") and _blocked("shenma"))
            or (
                _blocked("shenma")
                and (_COMPARE.search(query) or _subject(query) or _blocked("news360"))
            )
        )
        and not _paused("so360")
    ):
        primary.append("so360")
        general = ["yahoo_jp"]
    sources = [*primary, *dedicated, *secondary, *general]
    campus = _campus_request(query)
    if campus and (not host or host == campus[1] or host.endswith("." + campus[1])):
        sources.insert(0, "campus_zh")
    if (not host or host in {"gov.cn", "www.gov.cn"}) and (_POLICY.search(query) or host):
        sources.insert(0, "govcn")
    if zh_policy.isolated():
        sources = [name for name in sources if name not in zh_policy.PLATFORMS]
    return sources


def _normalize(value: str) -> str:
    # Most short previews are normalized during filtering, sorting and final scoring.
    if len(value) <= 512:
        return _normalize_short(value)
    return _normalize_text(value)


@lru_cache(maxsize=512)
def _normalize_short(value: str) -> str:
    return _normalize_text(value)


def _normalize_text(value: str) -> str:
    value = zh_local.normalize_lines(value)
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


_ATTRIBUTE = re.compile(
    r"(?P<entity>[\u3400-\u9fff]{2,20}?)的?\s*"
    r"(?P<field>海拔(?:高度)?|占地面积|面积|全长|总长|长度|高度|直径|半径|出生日期|成立时间)"
    r"(?:是多少|有多少|多少)?"
)


def _subject(query: str) -> str:
    """Return a short encyclopedic topic for a definition, enumeration or measurement."""
    topic = query.strip().rstrip("?？")
    if field := _ATTRIBUTE.fullmatch(topic):
        return field["entity"]
    match = re.fullmatch(
        r"(?:请问\s*)?(?:什么是\s*([\u3400-\u9fff]{2,20})|([\u3400-\u9fff]{2,20}?)\s*(?:有哪些|是什么|的定义))",
        topic,
    )
    if not match:
        return ""
    noun = (match[1] or match[2]).removesuffix("的")
    if not match[1] and re.search(
        r"原因|方法|材料|流程|步骤|规定|要求|条件|手续|区别|注意事项|办理|怎么办", noun
    ):
        return ""
    return noun


def _split_intent(query: str) -> str:
    return _INTENT.sub(r" \1", query.strip().rstrip("?？"))


# Keep both sides of comparisons and keep the requested property as its own facet.
_QUESTION = re.compile(
    r"请问|请教(?:一下)?|为什么(?:会|是)?|什么时候|是什么意思|是什么|什么是|哪一年|哪一?[种个]|哪一位|在哪[里儿]|有哪些|有哪|"
    r"(?<=[\u3400-\u9fff]{2})(?:中的|里的|上的)|需要(?:什么|哪些)|指的是什么|"
    r"(?:一般|通常)?(?:应该|可以)?(?:怎样|如何|怎么)(?:才能|可以|把|将)|"
    r"^(?:一般来说|有人知道|想知道|想了解)|到底|究竟|"
    r"需要提前|有没有|有什么|有何|有多少|是多少|要多少|多少|有多久|多久|多长时间|能不能|可不可以|"
    r"怎么办(?=[？?]?$)|是?(?:怎样|如何|怎么)(?:才能|可以|把|将)?|是否|能否|需要哪些|哪些|什么|"
    r"(?<=[\u3400-\u9fff])的(?=[\u3400-\u9fff])|"
    r"(?<=[\u3400-\u9fff]{2})(?:还是|[和与跟])(?=[\u3400-\u9fff]{2})"
)
_OPERATOR = re.compile(r"(?:site|before|after|filetype):[^\s)]+", re.I)
_COMPARE = re.compile(r"区别|不同|差别|差异|对比|相比|比较|哪一?[种个]|还是|差多少")
_COMPARATORS = re.compile(r"区别|不同|差别|差异|对比|相比|比较")
_SPECIAL_SYNTAX = re.compile(r"""[:"“”()|+/#@]|(?:^|\s)(?:OR|AND|NOT|-)""")


@lru_cache(maxsize=256)
def _facets(query: str) -> list[str]:
    text = unicodedata.normalize("NFKC", _OPERATOR.sub(" ", query)).strip().rstrip("？?")
    if not _SPECIAL_SYNTAX.search(text):
        text = zh_subject.subject_text(text).strip()
    field = _ATTRIBUTE.fullmatch(text)
    if field:
        text = f"{field['entity']} {field['field']}"
    else:
        local = zh_local.analyze(text)
        if local and not _SPECIAL_SYNTAX.search(text):
            text = zh_local.keywords(text, local)
        text = _split_intent(_QUESTION.sub(" ", _REQUEST.sub("", text)).strip())
        text = re.sub(r"(?<=[\u3400-\u9fff]{2})[的吗呢]\s*$", "", text)
    words = re.findall(r"\d+(?:号线|路(?!口|段))|[\u3400-\u9fff]{2,}|[a-zA-Z0-9]{2,}", text)
    # Do not lose a lone action verb in a question about a multi-word subject.
    if words and (
        verb := re.search(
            r"(?:怎么|怎样|如何)([洗修做开煮种换挂装拆折画写读存用穿取交查买退])(?:啊|呀|呢)?[?？]?$",
            query,
        )
    ):
        words.append(verb[1])
    return list(dict.fromkeys(w.casefold() for w in words if w not in _COMMON))


def _keyword_variant(query: str) -> str:
    """Use keyword search on vertical indexes, preserving the original for scoring."""
    if len(query) > 120 or _SPECIAL_SYNTAX.search(query) or not _QUESTION.search(query):
        return query
    text = _QUESTION.sub(" ", query.strip().rstrip("？?"))
    text = re.sub(r"(?<=[\u3400-\u9fff]{2})[的吗呢]\s*$", "", text)
    words = text.split()
    # Keep one-character terms, negations, digits and units. A rewrite must
    # still have multiple meaningful parts, not just the name of the subject.
    if len(_facets(text)) < 2 or len(words) > 7:
        return query
    return " ".join(words)


def _short_terms(query: str) -> str:
    """Short keyword index queries. Never change syntax or discard numbers/negation."""
    if _SPECIAL_SYNTAX.search(query) or len(query) > 120:
        return query
    if shortened := zh_intent.keywords(query):
        return shortened
    phrase = _keyword_variant(query)
    # Video titles are often terse. Keep the full question on the Q&A source.
    if not _QUESTION.search(query) or len(query) < 8:
        return phrase
    text = _QUESTION.sub(" ", query.strip().rstrip("？?"))
    text = re.sub(r"(?<=[\u3400-\u9fff]{2})[呢吗的了](?=\s|$)", " ", text)
    text = re.sub(r"(?<=\s)(?:需要|应该|可以|能够|一般|通常|分别)(?=[\u3400-\u9fff]{2})", "", text)
    text = re.sub(r"(?:^|\s)在([\u3400-\u9fff]{2,6})[上里](?=\s)", r" \1", text)
    words = text.split()
    if not 2 <= len(words) <= 7 or len(_facets(text)) < 2:
        return phrase
    return " ".join(words)


_PROMPT_WORDS = re.compile(
    r"^(?:怎么|怎样|如何|请问|想问|我想|在|去|办理|办理的|查询|申请|乘坐|乘|坐|从|给|想要|需要|关于|应该|一般|通常|可以)+(?=.{2})"
)
_GENERIC_DETAILS = re.compile(
    r"^(?:办理|办理流程|流程|指南|申请|时间|需要|要|价格|方法|几点|预约|条件|材料|路线|手续|资料|哪些|什么|车站|号线|怎么走|攻略|提前|服务|规定|要求|方式|地点|入口|要带|使用|注意事项)$"
)


def _question_text(query: str) -> str:
    # Keep the action, negatives and quantities for natural-language Q&A indexes.
    return re.sub(r"^(?:请问|想问一下|我想知道)", "", query.strip().rstrip("?？"))


def diversify_previews(query: str, ranked: list[SearchResult]) -> list[SearchResult]:
    """Break a three-card monopoly only for a near-tied, well-matched passage."""
    if (
        len(ranked) <= 3
        or _SPECIAL_SYNTAX.search(query)
        or _POLICY.search(query)
        or zh_local.analyze(query)
    ):
        return ranked
    # Keep two leading results. An independent excerpt with all constraints
    # visible may replace a weak preview even when the leading sources differ.
    from guanlan.web import zh_articles, zh_handbooks

    if not any(zh_handbooks.actionable(query,r) or zh_articles.actionable(query,r) for r in ranked[:3]):
        for i, row in enumerate(ranked[3:], 3):
            if zh_handbooks.actionable(query, row) or zh_articles.actionable(query, row):
                third = ranked[2]
                if (
                    len(third.snippet) < 24
                    or coverage(query, third.title, third.snippet[:150])[1] < 0.62
                    or zh_passages.lead(query, third.snippet) < 0
                    or (
                        not zh_local.answer_fit(query, third.snippet[:150])
                        and zh_local.passage_signal(query, third.snippet[:150]) <= 0
                    )
                ):
                    row.trace["preview_diversity"] = {
                        "prior_rank": i + 1,
                        "reason": "visible_manual_steps" if row.source=="zh_handbooks" else "visible_article_body",
                    }
                    return ranked[:2] + [row] + ranked[2:i] + ranked[i + 1 :]
                break
    origin = ranked[0].source
    if origin not in PUBLIC or any(r.source != origin for r in ranked[1:3]):
        return ranked
    for i, r in enumerate(ranked[3:12], 3):
        if (
            r.source not in PUBLIC
            or r.source == origin
            or len(r.snippet) < 24
            or r.score < ranked[2].score - 5.0
        ):
            continue
        if (
            coverage(query, r.title, r.snippet[:150])[1] < 0.62
            or zh_local.passage_signal(query, r.snippet) < 0
        ):
            continue
        if zh_qualifiers.adjustment(query, r.title, r.snippet[:150]) < 0:
            continue
        r.trace["preview_diversity"] = {"prior_rank": i + 1, "dominant": origin}
        return ranked[:2] + [r] + ranked[2:i] + ranked[i + 1 :]
    return ranked


def _index_terms(query: str, backend: str, local: zh_local.LocalQuery | None) -> str:
    """Use the subject for short news indexes. Score all original constraints afterwards."""
    if _SPECIAL_SYNTAX.search(query) or len(query) > 120:
        return query
    text = zh_local.keywords(query, local) if local else query
    if backend in {"sogou_web", "ddg_cn"} and local:
        return zh_local.discovery_terms(query, local)
    if backend in {"toutiao", "sogou_web", "ddg_cn"}:
        return text if local else _short_terms(query)
    if backend == "mba_wiki":
        return _subject(query)
    if not local and (plan := zh_intent.analyze(query)):
        # Small literal indexes frequently split compounds at a verb boundary.
        # Keep a second segmentation on other channels. The original question
        # is still used by Q&A, for scoring, and for reading the target page.
        if len(query) < 18:
            if backend in {"chinanews", "cctv_web", "netease_web", "csdn_web"} and re.fullmatch(
                r"[一-鿿，,？！?。 ]+", query
            ):
                head = plan.subjects[0]
                if backend == "netease_web":
                    return head
                if backend == "csdn_web":
                    original = zh_terms.index_phrase(query, 2).split()
                    if original and not (
                        any(t in zh_intent._BAN for t in original)
                        or len(original[0]) == 2 and len(head) == 3 and head.startswith(original[0])
                    ):
                        return " ".join(original)
                return head + " " + next(t for t in plan.ranked if t != head)
        elif backend in {"kepuchina", "zol_article", "netease_web"}:
            return plan.subjects[0]
        elif backend in {"cctv_web", "csdn_web", "chinanews", "douban_note", "v2ex_search"}:
            return plan.subjects[0] + " " + next(t for t in plan.ranked if t != plan.subjects[0])
    if not local and backend in INDEPENDENT:
        if backend in {"kepuchina", "zol_article", "douban_music", "douban_movie"}:
            return zh_terms.index_phrase(query, 1)
        if backend in {"douban_note", "v2ex_search"}:
            return zh_terms.index_phrase(query, 2)
        return zh_terms.focus(query, 2)
    if backend == "csdn_web":
        return _short_terms(query) if local else zh_terms.index_phrase(query, 2)
    if (
        not local
        and backend in {"cctv_web", "netease_web", "chinanews"}
        and _QUESTION.search(query)
    ):
        return zh_terms.index_phrase(query, 1 if backend == "netease_web" else 2)
    terms: list[str] = []
    if local:
        terms.extend(local.route or local.regions)
        terms.extend(local.lines)
    if local and local.route:
        match = re.search(r"地铁|高铁|动车|大巴|公交|轮渡|班车|客运|火车|客船|自驾", text)
        if match:
            terms.append(match[0])
    else:
        text = _QUESTION.sub(" ", text.strip().rstrip("?？"))
        text = re.sub(
            r"(?:需要|应该|必须|可以|一般|有哪些|去哪|在哪|能在|多长|几点|几天|要带|能用|要不要|怎么|怎样|如何|的时候|时要|以后|之后|之前|注意事项)",
            " ",
            text,
        )
        if local:
            for loc in local.regions:
                text = text.replace(loc + "市", " ").replace(loc, " ")
        for word in re.findall(r"[a-zA-Z0-9]+|[\u3400-\u9fff]+", text):
            word = _PROMPT_WORDS.sub("", word)
            word = re.sub(
                r"(?<=..)(?:呢|吗|呀|了|时|的|里|上|要|有|能|用|去|和|需要|之前|有没有|办理流程|申请条件|怎么用|开放时间|营业时间|需要什么|好不好|预约吗|在哪里|要带)$",
                "",
                word,
            )
            if len(word) > 1 or word.isdigit():
                terms.append(word)
    words = list(dict.fromkeys(terms))
    main = [w for w in words if not _GENERIC_DETAILS.fullmatch(w)]
    if local and len(main) <= len(local.regions) and not local.route:
        main = words
    if not main:
        return _short_terms(query)
    result = " ".join(main[:3])
    if any(t not in result for t in re.findall(r"\d+|不|没|无|非|禁|免", query)):
        return zh_local.keywords(query, local) if local else _short_terms(query)
    return (
        result.replace(" ", "")
        if backend == "netease_web" and local and len(result) < 13
        else result
    )


def _comparison_fit(query: str, heading: str, body: str) -> float:
    """Match both operands independently of the word used for 'difference'."""
    if not _COMPARE.search(query):
        return 0.0
    parts = [f for f in _facets(query) if not _COMPARATORS.fullmatch(f)]
    if len(parts) < 2:
        return 0.0
    pair = next(
        (
            (a, b)
            for a, b in zip(parts, parts[1:])
            if re.search(
                re.escape(a) + r"\s*(?:和|与|跟|还是|及|vs)\s*" + re.escape(b), query, re.I
            )
        ),
        None,
    )
    if not pair:
        return 0.0
    left, right = pair
    if left in heading and right in heading:
        other = [t for t in parts if t not in pair]
        missing = any(t not in heading + body for t in other)
        return (2.7 if _COMPARE.search(heading) else 1.4) - (1.8 if missing else 0.0)
    if left not in heading + body or right not in heading + body:
        return -2.8
    return 0.0


def coverage(query: str, title: str, snippet: str) -> tuple[float, float]:
    """Give facets equal weight so one repeated noun cannot dominate a query."""
    terms = _facets(query)
    if not terms:
        return 0.0, 0.0
    heading = _normalize(title)
    body = _normalize(snippet)

    def score(word: str, text: str) -> float:
        if word in text:
            return 1.0
        if len(word) <= 2 or not _CJK.search(word):
            return 0.0
        pairs = {word[i : i + 2] for i in range(len(word) - 1)}
        fraction = sum(p in text for p in pairs) / len(pairs)
        # A change of word order breaks the boundary bigram but preserves both words.
        if len(word) >= 4 and fraction >= 0.5 and all(c in text for c in word):
            return 0.5 + 0.5 * fraction
        return fraction

    in_title = [score(w, heading) for w in terms]
    # Results often put the entity in the heading and the action in the excerpt.
    anywhere = [score(w, heading + " " + body) for w in terms]
    return sum(in_title) / len(terms), sum(anywhere) / len(terms)


def _headline_fit(query: str, heading: str, body: str) -> float:
    """Check that the subject and detail co-occur, independent of title word order."""
    if not heading or len(query) > 120 or not _QUESTION.search(query):
        return 0.0
    terms = [t for t in _facets(query) if not _COMPARATORS.fullmatch(t)]
    if len(terms) < 2:
        return 0.0

    # A long clause may drop a particle or use a different verb. Look for
    # adjacent characters, but never split a product/version identifier.
    def match(term: str, text: str) -> bool:
        if term in text:
            return True
        if not _CJK.search(term) or len(term) < 4:
            return False
        pairs = {term[i : i + 2] for i in range(len(term) - 1)}
        return sum(p in text for p in pairs) >= len(pairs) / 2

    in_title = [match(t, heading) for t in terms]
    if all(in_title):
        return 2.8
    if not any(in_title):
        return -1.6
    if all(found or match(t, body) for found, t in zip(in_title, terms)):
        # A lead can fill in details but a passing mention is weak evidence
        # when the title is about a different subject.
        return 0.4 if in_title[0] else -1.4
    return -1.6


def topical_bonus(query: str, item: SearchResult) -> float:
    if not _CJK.search(query) or not _facets(query):
        return 0.0
    title, total = _candidate_fit(query, item)
    if not total:
        return -2.0
    target = _normalize(_SITE.sub("", query))
    heading = _normalize(item.title)
    body = _normalize(item.snippet)
    exact = target in heading
    domain = urllib.parse.urlsplit(item.url).hostname or ""
    institutional = domain.endswith((".gov.cn", ".edu.cn", ".ac.cn", ".gov", ".edu"))
    rank = item.trace.get("organic_rank", 0)
    passage = 0.0
    if _mobile(item):
        if len(body) >= 7 and body not in heading:
            covered = coverage(query, "", item.snippet)[1]
            passage = 2.9 * covered + min(1.0, len(body) / 60) * total
            if item.trace.get("snippet_origin") == "page_body":
                passage += 0.75 * covered
        elif not body:
            passage = -1.6
    proximity = 0.0
    if field := _ATTRIBUTE.fullmatch(_SITE.sub("", query).strip().rstrip("?？")):
        # Prefix matches can refer to a longer, unrelated entity. Prefer the
        # property attached directly to the requested noun over a distant hit.
        noun, prop = field["entity"], field["field"]
        if any(
            noun + joiner + prop in _normalize(text)
            for text in (item.title, item.snippet)
            for joiner in ("", "的")
        ):
            proximity = 3.5
        elif item.source != "wiki_zh":
            proximity = -1.5
    local = zh_local.analyze(query)
    if not local and not _POLICY.search(query):
        from guanlan.web import zh_articles, zh_handbooks

        if zh_handbooks.actionable(query, item) or zh_articles.actionable(query, item):
            passage += 3.5 * total
        elif (
            item.source in {"chinanews", "cctv_web", "netease_web", "sina_news", "news360"}
            and item.trace.get("snippet_origin") == "page_body"
            and _QUESTION.search(query)
            and not re.search(r"新闻|报道|最新|通报|快讯", query)
        ):
            preview = item.snippet[:150]
            if coverage(query, "", preview)[1] < 0.60 or (
                zh_local._clue_patterns(query) and not zh_local.answer_fit(query, preview)
            ):
                passage -= 2.0
    if total >= 0.52 and item.snippet:
        if not local and not _POLICY.search(query) and _mobile(item):
            # Prefer a concrete explanation over a lead announcing an answer.
            # Score only the first visible sentence, not a promise later in the page.
            signal = zh_passages.lead(query, item.snippet)
            passage += total * (0.57 if signal < 0 else 0.38) * signal
        passage += 3.2 * total * zh_local.answer_fit(query, item.snippet[:150])
        passage += total * zh_local.passage_signal(query, item.snippet)
        if item.source == "zdic" or (
            item.source == "zh_reference" and item.trace.get("definition_match")
        ):
            # The input is a dictionary lookup or exactly names the concept.
            # Do not give this credit to incidental terms in a longer question.
            passage += 4 * total
        if item.trace.get("snippet_origin") == "answer_excerpt":
            passage += (3.0 if title >= 0.55 else 1.4) * total
        if item.trace.get("snippet_origin") == "page_body":
            passage += 1.8 * total * zh_local.answer_fit(query, item.snippet[:150])
        if item.source in {"sogou_web", "ddg_cn", "so360", "quark", "shenma"}:
            if institutional:
                passage += total
            if len(body) >= 24 and zh_local.answer_fit(query, item.snippet[:150]):
                passage += 1.7 * total
    if local and local.district and not local.travel:
        subjects = zh_local.service_terms(query)
        if subjects:
            if any(term in heading for term in subjects):
                passage += 1.4
            elif not any(term in body for term in subjects):
                passage -= 5.5
    # Deduplication may have combined a verified timetable with a search hit for the same URL.
    sources = set(item.source.split("+"))
    if sources & zh_transit.SOURCES and item.trace.get("snippet_origin") in {
        "schedule_table",
        "route_derived",
    }:
        passage += 8.5 if sources & {"amap_metro", "metroman"} else 5.5
    elif item.source == "bili_web" and not re.search("视频|解说|实拍|演示", query):
        passage -= 2.5
    elif (
        item.source
        in {
            *INDEPENDENT,
            "wenda360",
            "sina_news",
            "cctv_web",
            "netease_web",
            "csdn_web",
            "chinanews",
        }
        and total >= 0.65
        and len(body) >= 20
    ):
        passage += 1.4 * total
    if not local and item.source in {*INDEPENDENT, "csdn_web"} and item.snippet:
        visible = coverage(query, item.title, item.snippet[:150])[1]
        if visible < 0.5 and not zh_local.answer_fit(query, item.snippet[:150]):
            passage -= 2.5
    return (
        proximity
        + passage
        + zh_local.local_fit(local, item.title, item.snippet)
        + (0 if local else zh_terms.affinity(query, item.title, item.snippet))
        + zh_qualifiers.adjustment(query, item.title, item.snippet)
        + _comparison_fit(query, heading, body)
        + _headline_fit(query, heading, body)
        + 3.2 * title
        + 3.0 * total
        + (2.0 if title >= 0.85 and len(target) >= 5 else 0)
        + (2.0 if exact else 0)
        + (2.0 if target == heading else 0)
        + (1.7 if institutional and total >= 0.65 else 0)
        + (0.9 if item.source == "govcn" and title >= 0.5 else 0)
        + (1.4 / rank if rank else 0)
        + (0.8 if item.source == "yahoo_jp" and total >= 0.65 else 0)
        - (1.3 if item.source in {"wenda360", "bili_web"} and title < 0.85 else 0)
        - (0.7 if domain in {"toutiao.com", "www.toutiao.com", "m.toutiao.com"} else 0)
        - (2.0 if title < 0.15 else 0)
    )


def _mobile(item: SearchResult) -> bool:
    return any(
        source in PAGES
        or source in zh_portals.LIVE
        or source in zh_specialist.SOURCES
        or source in zh_practical.SOURCES
        or source in {"zh_reference", "zh_tutorials", "zh_handbooks", "zh_articles"}
        or source in zh_transit.SOURCES
        or source == "so360"
        for source in item.source.split("+")
    )


def mobile_route(order: list[str]) -> bool:
    return "quark" in order and not set(order) - _WEB


def enough_evidence(
    query: str, rows: list[SearchResult], limit: int, *, final: bool = False, scoped: bool = False
) -> bool:
    """Check relevance after filtering. Do not count two indexes of one article twice."""
    if not _facets(query):
        return False
    # For a scoped title lookup, the exact document at the requested site
    # is sufficient. The caller has already checked the domain constraint.
    target = _normalize(_SITE.sub("", query))
    if (
        scoped
        and len(target) >= 8
        and any(r.snippet.strip() and target in _normalize(r.title) for r in rows)
    ):
        return True
    if not any(_mobile(r) for r in rows):
        return False
    if not final and (
        _subject(query) or re.search(r"(?<![a-z])python(?:3)?(?![a-z])", query, re.I)
    ):
        return False
    hosts = set()
    partial_hosts = set()
    strong_articles = set()
    strong_titles = set()
    local = zh_local.analyze(query)
    for item in rows:
        # Weak archive matches must not suppress independent web searches.
        if item.source == "zh_reference" and not item.trace.get("definition_match"):
            continue
        if not final and item.source == "bili_web":
            continue
        if local and (
            zh_local.mismatch(local, item.title, item.snippet)
            or (not final and not zh_local.covers_local(local, item.title, item.snippet))
        ):
            continue
        title, total = coverage(query, item.title, item.snippet)
        if (
            item.source in zh_transit.SOURCES
            and item.snippet
            and local
            and zh_local.covers_local(local, item.title, item.snippet)
        ):
            return True
        # The first wave should not terminate on a question or video alone.
        # After both waves, a near-verbatim title is a useful search result.
        host = (urllib.parse.urlsplit(item.url).hostname or "").removeprefix("www.")
        if final and host and title >= 0.40:
            if item.snippet and total >= 0.56:
                return True
            if title >= 0.82 and len(_normalize(query)) >= 5:
                return True
            if total >= 0.50:
                partial_hosts.add(host)
        if total < 0.74 or title < 0.36:
            continue
        if host:
            hosts.add(host)
            enough_detail = len(item.snippet) >= 32 and title >= 0.42 and total >= 0.82
            if (title >= 0.60 and total >= 0.80 and item.snippet) or enough_detail:
                strong_articles.add(
                    (
                        host,
                        item.url
                        if item.source in INDEPENDENT
                        else urllib.parse.urlsplit(item.url).path,
                    )
                )
                strong_titles.add(_normalize(item.title))
                if (
                    item.source
                    in {
                        "news360",
                        "mobile360",
                        "toutiao",
                        "shenma",
                        "quark",
                        "sina_news",
                        "csdn_web",
                        "cctv_web",
                        "netease_web",
                    }
                    and title >= 0.82
                    and total >= 0.95
                    and len(item.snippet) >= 50
                    and coverage(query, "", item.snippet)[1] >= 0.66
                    and (not local or zh_local.covers_local(local, item.title, item.snippet))
                ):
                    return True
    # Aggregators may host several distinct articles. Require stronger individual matches.
    return (
        (bool(strong_articles) and len(hosts) >= min(2, max(1, limit)))
        or min(len(strong_articles), len(strong_titles)) >= 2
        or (len(partial_hosts) >= 2 and bool(hosts))
    )


def _candidate_fit(query: str, row: SearchResult) -> tuple[float, float]:
    from guanlan.web import zh_focus

    if row.source in {"zh_handbooks", "zh_articles"}:
        from guanlan.web.zh_concepts import focus

        query = focus(query)
    heading, overall = coverage(query, row.title, row.snippet)
    if row.source == "zh_articles" and overall < 0.86:
        from guanlan.web import zh_articles

        if zh_articles.named_record(query, row):
            overall = 0.86
    if row.source == "zh_handbooks":
        from guanlan.web import zh_handbooks

        if zh_handbooks.unconfirmed(query, row):
            # A partial result may still help on its own, but should not
            # outscore a competing document matching the actual constraints.
            return min(heading, 0.4), min(overall, 0.54)
        if overall < 0.88 and not (_POLICY.search(query) or zh_local.analyze(query)):
            strength = zh_handbooks.support(query, row)
            if strength:
                heading = max(heading, 0.4)
                overall = max(overall, 0.90 if strength == 2 else 0.69)
    if (
        overall < 0.88
        and row.source in {"zh_articles", "zh_handbooks"}
        and getattr(row, "trace", {}).get("snippet_origin") in {"page_body", "local_fulltext"}
        and (
            zh_focus.requested_definition(query, row.title, row.snippet)
            or zh_intent.trigger_clause(query, row.title, row.snippet[:150])
        )
    ):
        overall = 0.92
    if overall < 0.88 and (plan := zh_intent.analyze(query)):
        if support := plan.evidence(row.title, row.snippet):
            heading = max(heading, 0.5 if any(t in row.title.casefold() for t in plan.subjects) else 0.0)
            overall = max(overall, support)
    if row.source == "zh_reference" and row.trace.get("definition_match"):
        return 1.0, 1.0
    if row.source in zh_portals.LIVE:
        from guanlan.web.zh_feeds import news_match

        if not news_match(query, row):
            return 0.0, 0.0
        return max(heading, 0.6), 1.0
    if (
        overall < 0.8
        and row.source in {"zh_articles","zh_handbooks"}
        and row.trace.get("snippet_origin") in {"page_body","local_fulltext"}
        and not (_POLICY.search(query) or zh_local.analyze(query))
        and zh_focus.proven_condition(query,row.title,row.snippet)
    ):
        return heading,0.86
    if overall < 0.7 and not (
        _POLICY.search(query) or _COMPARE.search(query) or zh_local.analyze(query)
    ):
        overall = max(
            overall,
            zh_terms.support(query, row.title, row.snippet),
            zh_terms.joint_fit(query, row.title, row.snippet),
        )
    if (
        overall < 0.8
        and row.source in {"zh_articles","zh_handbooks"}
        and row.trace.get("snippet_origin") in {"page_body","local_fulltext"}
        and not (_POLICY.search(query) or _COMPARE.search(query) or zh_local.analyze(query))
        and ((heading == 0 and zh_focus.body_support(query,row.title,row.snippet))
             or zh_focus.explains_action(query,row.title,row.snippet))
    ):
        overall = max(overall,0.86)
    return heading, overall


def filter_drift(query: str, rows: list[SearchResult]) -> list[SearchResult]:
    """Reject off-topic service results even when all engines drifted."""
    if not _CJK.search(query) or not _facets(query):
        return rows
    if local := zh_local.analyze(query):
        rows = [r for r in rows if not zh_local.mismatch(local, r.title, r.snippet)]
    if field := _ATTRIBUTE.fullmatch(_SITE.sub("", query).strip().rstrip("?？")):
        entity = _normalize(field["entity"])
        rows = [r for r in rows if entity in _normalize(r.title + " " + r.snippet)]
    if any(_mobile(r) for r in rows):
        fits = [_candidate_fit(query, r) for r in rows]
        best = max(total for _, total in fits)
        return [
            r
            for r, (title, total) in zip(rows, fits)
            if total >= max(0.36, 0.62 * best) and (title > 0 or total >= 0.80)
        ]
    plain = _SITE.sub("", query).strip().rstrip("？?")
    subject = _REQUEST.sub("", plain)
    if subject == plain:
        subject = _INTENT.sub("", plain).strip()
    if subject and subject != plain and len(_normalize(subject)) >= 3:
        minimum = 1.0 if len(_normalize(subject)) == 3 else 0.35
        rows = [r for r in rows if coverage(subject, r.title, r.snippet)[1] >= minimum]
    elif re.fullmatch(r"[\u3400-\u9fff]{6,}", plain):
        # Do not return a general engine's unrelated batch as a successful search.
        rows = [
            r
            for r in rows
            if r.source not in {"bing", "baidu", "duckduckgo"}
            or coverage(query, r.title, r.snippet)[1] >= 0.25
        ]
    # Leave legacy single-source and vertical routing alone unless at least one
    # result covers two independent concepts in a multi-term Chinese query.
    if len(_facets(query)) < 2 and not any(r.source in PUBLIC for r in rows):
        return rows
    scores = [coverage(query, r.title, r.snippet)[1] for r in rows]
    best = max(scores, default=0)
    if best < 0.65:
        return rows
    # A portal about the city or a definition of the subject alone does not
    # answer a specific query about sights or policy.
    policy = "政策" in query and any(r.source == "govcn" for r in rows)
    kept = []
    for item, score in zip(rows, scores):
        if score < min(best, 0.8 if best >= 0.95 else 0.65):
            continue
        if policy and item.source != "govcn" and not _POLICY.search(item.title + item.snippet):
            continue
        kept.append(item)
    return kept or rows


def _clean(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value or "")).split())


def _usable_url(url: str) -> bool:
    try:
        validate_public_url(url, resolve_dns=False)
        host = urllib.parse.urlsplit(url).hostname or ""
        return host != "so.com" and not host.endswith(".so.com")
    except ValueError:
        return False


def _parse_so(page: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup, SoupStrainer

    from guanlan.web.search_types import SearchResult

    # Skip the page shell only when both the main column and organic cards exist.
    _, main, content = page.partition('<div id="main">')
    if main and 'class="res-title"' in content:
        page = content.partition('<div id="side">')[0]
    soup = BeautifulSoup(page, "html.parser", parse_only=SoupStrainer("li"))
    rows: list[SearchResult] = []
    for a in soup.select("h3.res-title a"):
        card = a.find_parent("li")
        if not card or card.select_one(".res-ad, .ad-tag, .ad-label"):
            continue
        url = next(
            (
                str(a.get(k))
                for k in ("data-mdurl", "data-cache", "href")
                if _usable_url(str(a.get(k) or ""))
            ),
            "",
        )
        if not url:
            continue
        title = a.get_text("", strip=True)
        excerpt = card.select_one(".res-desc, .res-comm-con, .res-summary") or card
        snippet = " ".join(excerpt.get_text("", strip=True).removeprefix(title).split())
        snippet = re.sub(r"(?:[a-zA-Z0-9-]+\.)+[a-z]{2,9}反馈$|反馈$", "", snippet).strip()
        snippet = re.sub(r"^(?:发布时间[：:])?\s*20\d\d年\d{1,2}月\d{1,2}日\s*[-·]\s*", "", snippet)
        if _normalize(snippet) in _normalize(title):
            snippet = ""
        if title:
            rows.append(SearchResult(title, url, snippet[:400], source="so360", rank=len(rows) + 1))
    return rows


def _parse_gov(page: str) -> list[SearchResult]:
    from guanlan.web.search_types import SearchResult

    rows: list[SearchResult] = []
    for group in (json.loads(page).get("searchVO") or {}).get("catMap", {}).values():
        for doc in group.get("listVO") or []:
            title = _clean(doc.get("title"))
            url = doc.get("url") or ""
            if (
                not title
                or not _usable_url(url)
                or not (urllib.parse.urlsplit(url).hostname or "").endswith(".gov.cn")
            ):
                continue
            date = (doc.get("pubtimeStr") or "").replace(".", "-")
            snippet = f"{date} {_clean(doc.get('summary'))[:450]}".strip()
            rows.append(
                SearchResult(
                    title, url, snippet, source="govcn", rank=len(rows) + 1, published_at=date
                )
            )
    return rows


def _blocked(backend: str, *, record: bool = False, ttl: int = 600) -> bool:
    """Remember only a per-source timestamp. Never replay a challenge."""
    web = _network()
    if not web._backend_health_persistence_enabled():
        return False
    # Independent search hosts have different availability. Do not attribute a
    # quark.sm.cn verification page to m.sm.cn (or vice versa).
    family = backend
    if backend.startswith("douban_"):
        family = "douban"
    marker = web.cache_dir() / "backend_health" / f"zh_{family}.blocked"
    try:
        if record:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return 0 <= time.time() - marker.stat().st_mtime < ttl
    except OSError:
        return False


_WENDA_WINDOW = 15
_WENDA_PAUSE = 4


def _check_wenda_service(page: str) -> None:
    """Distinguish a complete maintenance notice from an ordinary empty search."""
    maintenance = (
        "360问答服务正在升级" in page
        and "qa-list" not in page
        and re.search(r"<title\b[^>]*>\s*360问答服务升级\s*</title>", page, re.I)
    )
    web = _network()
    if web._backend_health_persistence_enabled():
        # A single notice may be query-specific. Keep only its timestamp across
        # processes and expire it on any normal response, including zero matches.
        notice = web.cache_dir() / "backend_health" / "zh_wenda_notice"
        try:
            if maintenance:
                notice.parent.mkdir(parents=True, exist_ok=True)
                if notice.exists() and 0 <= time.time() - notice.stat().st_mtime < _WENDA_WINDOW:
                    _blocked("wenda_outage", record=True, ttl=_WENDA_PAUSE)
                notice.touch()
            elif notice.exists() and notice.stat().st_mtime:
                os.utime(notice, (0, 0))
        except OSError:
            pass
    if maintenance:
        raise RuntimeError("source_maintenance: wenda360 service upgrade")


_FALLBACKS = ("so360", "baidu", "bing", "duckduckgo")


def note_failure(backend: str, status: str) -> None:
    if backend == "so360" and status == "blocked":
        _blocked(backend, record=True)
    if backend in _FALLBACKS and status in {"network_unreachable", "blocked"}:
        _blocked("auto_" + backend, record=True)


def _paused(backend: str) -> bool:
    # A transient connection failure must not disable the main web index for minutes.
    # Challenge and rate-limit cooldowns are handled separately in search_public.
    return _blocked("auto_" + backend, ttl=20 if backend == "so360" else 120)


def paused_fallbacks(*, empty: bool = False) -> set[str]:
    if not empty:
        return {b for b in _FALLBACKS if _paused(b)}
    recent = {b for b in _FALLBACKS if _blocked("auto_" + b, ttl=20)}
    return recent if len(recent) >= 2 else set()


def _passage(query: str, title: str, body: str, current: str) -> str:
    """Prefer one contiguous, evidence-rich window from this document to a clipped card."""
    if not body or (body == current and len(body) <= 150):
        return current
    local = zh_local.analyze(query)

    def merit(text: str) -> float:
        # The search preview is shorter than the returned paragraph. Give most
        # weight to evidence a reader can actually see without opening the link.
        relevance = 0.75 * coverage(query, "", text[:150])[1] + 0.25 * coverage(query, "", text)[1]
        return (
            6 * relevance
            + zh_passages.lead(query, text)
            + zh_local.local_fit(local, title, text)
            + (1.2 if local and local.district and local.district in text[:150] else 0)
            + min(1.5, len(text) / 100)
            + 4.5 * zh_local.answer_fit(query, text[:150])
            + 1.6 * zh_passages.detail(query, text)
            + (0 if local else zh_terms.affinity(query, title, text))
            + zh_qualifiers.adjustment(query, title, text[:150])
        )

    best = current
    score = merit(current)
    # A concrete procedure need not repeat the generic verb in a question.
    # Retain every preceding constraint, including numbers and negation.
    scope = re.sub(r"(?:怎么|怎样|如何)(?:解决|处理|应对|操作|解决问题)[?？]?$", "", query)
    scope = scope if _facets(scope) else query
    floor = coverage(scope, title, current)[1] - 0.05
    clean = "\n".join(" ".join(line.split()) for line in body[:12000].splitlines() if line.strip())
    if coverage(query, title, clean)[1] < 0.45 or coverage(title, "", clean)[1] < 0.16:
        return best
    district = (local.district if local else "") or ""
    for start in zh_passages.starts(query, clean, district):
        district_start = bool(district and clean.startswith(district, start))
        piece = clean[start : start + 220].replace("\n", " ")
        if len(piece) == 220:
            edge = max(piece.rfind(c) for c in "。！？；")
            if edge > 95:
                piece = piece[: edge + 1]
        text = piece.strip()
        # An article heading on its own line can be dropped, but the subject
        # of an opening definition often also happens to be its exact title.
        heading = bool(title and clean.startswith(title.strip() + "\n", start))
        if heading:
            text = text[len(title.strip()) :].strip()
        if (
            len(text) < 12
            or (
                len(text) < 35
                and not zh_local.answer_fit(query, text)
                and zh_passages.lead(query, text) < 3
            )
            or not informative(text, title)
            or (
                not coverage(query, "", text[:150])[1]
                and not (heading and zh_local.answer_fit(query, text[:72]))
            )
            or coverage(scope, title, text)[1]
            < floor - 0.12 * zh_local.answer_fit(query, text[:150])
            or zh_local.mismatch(local, title, text)
        ):
            continue
        value = merit(text) + (1.7 if district_start else 0)
        if value > score:
            best, score = text, value
    return best


def _index_passages(query: str, rows: list[SearchResult], passages: dict[str, str]) -> None:
    """Use a same-card content window when a public index supplies both prose and a digest."""
    if not passages:
        return
    # Bound CPU on pages with many snippets. Content may reveal terms missing
    # from the headline, so read before applying the final query filters.
    for row in rows[:12]:
        extra = passages.get(row.url)
        if not extra or not coverage(query, "", extra)[1]:
            continue
        selected = _passage(query, row.title, extra, row.snippet)
        if selected and selected != row.snippet:
            row.snippet = selected
            row.trace.update(snippet_origin="search_excerpt", index_passage=True)


_TECH_ARTICLE = re.compile(
    r"https://(?:www\.runoob\.com/[a-z][a-z0-9-]{0,39}/[a-z0-9]+(?:[-_][a-z0-9]+){1,15}\.html|"
    r"cloud\.tencent\.com/developer/article/[1-9][0-9]{5,9})"
)
_TECH_TRACKING = re.compile(r"(?:from|frompage|areaSource|traceId|policyId)=[a-zA-Z0-9._-]{0,64}")


def _canonical_article(url: str) -> str:
    """Normalize equivalent mobile article paths without carrying tracking arguments."""
    if url.startswith("https://cloud.tencent.com/developer/article/"):
        path, _, query = url.partition("?")
        if query and len(query) <= 384 and _TECH_ARTICLE.fullmatch(path):
            fields = query.split("&", 5)
            if len(fields) <= 5 and all(_TECH_TRACKING.fullmatch(f) for f in fields):
                return path
    target = re.sub("^http://", "https://", url)
    if match := re.fullmatch(r"https://m\.sohu\.com/a/([0-9]{5,14}_[0-9]{3,14})/?", target):
        return "https://www.sohu.com/a/" + match[1]
    if match := re.fullmatch(r"https://m\.163\.com/dy/article/([A-Z0-9]{12,24})\.html", target):
        return "https://www.163.com/dy/article/" + match[1] + ".html"
    return target


def _article_target(url: str) -> bool:
    """Only canonical public article paths. Never follow search jumps or user-controlled query strings."""
    if re.fullmatch(
        r"https://(?:www\.qbitai\.com/\d{4}/\d{2}/\d+\.html|www\.ithome\.com/1/\d{3}/\d{3}\.htm|"
        r"www\.gcores\.com/articles/\d+|www\.solidot\.org/story\?sid=\d+|sspai\.com/post/\d+)",
        url,
    ):
        return True
    if re.fullmatch(r"https://www\.(?:isdpp\.com/xq-|to8to\.com/ask/k)[1-9][0-9]{0,11}\.html", url):
        return True
    if is_article_url(url) or _TECH_ARTICLE.fullmatch(url) or zh_practical.is_article_url(url):
        return True
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or u.netloc != u.hostname or not u.hostname or u.query or u.fragment:
            return False
        if u.hostname.endswith(".zol.com.cn"):
            return bool(re.fullmatch(r"/[0-9]{1,6}/[0-9]{1,12}\.html", u.path))
        if u.hostname == "blog.csdn.net":
            return bool(re.fullmatch(r"/[a-zA-Z0-9_-]+/article/details/\d+", u.path))
        if u.hostname == "www.sohu.com":
            return bool(re.fullmatch(r"/a/\d+_\d+", u.path))
        if u.hostname == "www.360kuai.com":
            return bool(re.fullmatch(r"/pc/[a-f0-9]{12,40}", u.path))
        if u.hostname in {"new.qq.com", "news.qq.com"}:
            return bool(re.fullmatch(r"/rain/a/[A-Za-z0-9]{8,32}", u.path))
        if u.hostname == "view.inews.qq.com":
            return bool(re.fullmatch(r"/a/[A-Za-z0-9]{10,32}", u.path))
        if u.hostname == "m.fang.com":
            return bool(re.fullmatch(r"/news/[\w-]+/[\w/-]+\.html", u.path))
        if u.hostname in {"www.thepaper.cn", "thepaper.cn"}:
            return bool(re.fullmatch(r"/newsDetail_forward_\d+", u.path))
        if not re.fullmatch(r"/[\w./-]+\.(?:s?html?|htm)", u.path):
            return False
        if u.hostname.endswith((".cctv.com", ".sina.com.cn", ".sina.cn")):
            return bool(re.fullmatch(r"/[\w./-]+\.s?html", u.path))
        if u.hostname == "you.ctrip.com":
            return bool(re.fullmatch(r"/asks/[a-z0-9]+/\d+\.html", u.path))
        return u.hostname in {
            "k.sina.com.cn",
            "www.163.com",
            "www.xinhuanet.com",
            "www.news.cn",
            "www.chinanews.com.cn",
            "www.chinanews.com",
        } or u.hostname.endswith((".bendibao.com", ".gov.cn", ".people.com.cn", ".ce.cn"))
    except ValueError:
        return False


def _read_origin(url: str, deadline: float, *, limit: int, data_index: bool = False) -> tuple[bytes, str]:
    """One non-redirecting read after origin/path admission. All I/O shares a deadline."""
    if zh_policy.excluded(url):
        raise ValueError("excluded platform")
    if data_index:
        from guanlan.web import zh_directory

        if not zh_directory.is_data_index(url):
            raise ValueError("unknown data asset")
    validate_public_url(url)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Guanlan/0.10 (public article reader; https://pypi.org/project/guanlan/)",
            "Accept": "application/javascript,text/javascript" if data_index else "text/html,application/xhtml+xml",
            "Accept-Encoding": "gzip",
        },
    )
    setattr(request, "guanlan_no_redirect", True)
    setattr(request, "guanlan_deadline", deadline)
    web = _network()
    left = deadline - time.monotonic()
    if left < 0.06:
        raise TimeoutError
    try:
        with web._open_url_with_network(request, timeout=left, network_mode="current") as response:
            kind = response.headers.get("Content-Type", "")
            if response.geturl() != url or response.status != 200 or (
                kind and not re.match(r"(?:application|text)/(?:javascript|plain)\b" if data_index else r"(?:text/(?:html|plain)|application/xhtml\+xml)\b", kind, re.I)
            ):
                raise ValueError("not an HTML article")
            raw = _read_index(response, "article", deadline, limit)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ValueError(f"origin HTTP {exc.code}") from exc
    except http.client.HTTPException as exc:
        raise ValueError("article read failed") from exc
    if time.monotonic() >= deadline:
        raise TimeoutError
    return raw, kind


def _recover_article(
    query: str, candidates: list[SearchResult], deadline: float
) -> SearchResult | None:
    """A clipped index title may omit a constraint. Check a single original before discarding it."""
    if not candidates or _POLICY.search(query) or _SPECIAL_SYNTAX.search(query):
        return None
    subject = zh_terms.index_phrase(query, 1).casefold()
    details = {w.casefold() for w in zh_terms.index_words(query) if w.casefold() not in subject}
    if len(subject) < 2 or not details:
        return None
    leads = [
        item
        for item in candidates[:12]
        if subject in item.title.casefold() and _article_target(_canonical_article(item.url))
    ]
    if not leads:
        return None
    lead = max(leads, key=lambda item: _candidate_fit(query, item))
    _enrich(query, [lead], deadline, discovery=True)
    if (
        lead.trace.get("snippet_origin") == "page_body"
        and any(term in lead.snippet.casefold() for term in details)
        and _candidate_fit(query, lead)[1] >= 0.45
    ):
        lead.trace["discovered_in_body"] = True
        return lead
    return None


def _enrich(
    query: str, rows: list[SearchResult], deadline: float, *, discovery: bool = False
) -> None:
    """Read one article. After a fast failure try one different host within the same deadline."""
    local = zh_local.analyze(query)
    attempted: set[str] = set()
    for row in rows[:4]:
        if len(attempted) >= 2 or time.monotonic() >= deadline:
            return
        target = _canonical_article(row.url)
        if (
            not discovery
            and len(row.snippet) >= 100
            and not row.snippet.rstrip().endswith(("...", "…"))
            and zh_local.answer_fit(query, row.snippet[:150]) >= 1
            and zh_local.passage_signal(query, row.snippet) >= 0
            and zh_passages.lead(query, row.snippet) >= 0
        ):
            continue
        if not _article_target(target) or zh_local.mismatch(local, row.title, row.snippet):
            continue
        if not discovery and _candidate_fit(query, row)[1] < (
            0.45 if row.source in INDEPENDENT else 0.55
        ):
            continue
        host = urllib.parse.urlsplit(target).hostname or ""
        # Do not persist a query or URL. The cooldown is confined to approved article hosts.
        if not host or host in attempted or _blocked("article_" + host, ttl=90):
            continue
        attempted.add(host)
        try:
            left = min(
                0.61
                if row.source in INDEPENDENT
                or row.source in zh_practical.SOURCES
                or row.source in {"csdn_web", "isdpp_pet", "to8to_ask"}
                else 0.42,
                deadline - time.monotonic(),
            )
            if left < 0.12:
                return
            practical = zh_practical.is_article_url(target)
            if practical and not zh_practical.reserve_article(target):
                continue
            row.trace["article_read"] = "request"
            if _AUTO_POOL.get():
                raw, kind = _read_origin(
                    target, min(deadline, time.monotonic() + left), limit=680000
                )
            else:
                from guanlan.explore.net import fetch

                _, raw, kind = fetch(target, limit=680000, timeout=left, allow_redirects=False)
            row.trace["article_read"] = "late_or_non_html"
            if "html" not in kind.lower() or time.monotonic() > deadline:
                return
            extract = zh_practical.article_evidence if practical else article_evidence
            body, origin = extract(_network()._decode_response_body(raw, kind))
            row.trace["article_read"] = "kept_preview" if body else "no_evidence"
            if body:
                text = _passage(query, row.title, body, row.snippet)
                if text and text != row.snippet:
                    row.snippet = text
                    row.trace.update(snippet_origin=origin, article_read="selected")
                    row.trace["body_chars" if origin == "page_body" else "description_chars"] = len(
                        body
                    )
                    return
        except (ValueError, OSError, RecursionError, LookupError) as exc:
            row.trace["article_read"] = "failed"
            if str(exc).endswith(("HTTP 202", "HTTP 403", "HTTP 429", "HTTP 521")):
                _blocked("article_" + host, record=True)
            continue


def _read_index(response: Any, backend: str, deadline: float, limit: int) -> bytes:
    """Bound streaming reads, including decompressed bytes. Skip scripts after the last organic card."""
    read = getattr(response, "read1", None)
    if not read:
        return unpack(response.read(limit + 1), limit)
    output = bytearray()
    wire = 0
    decoder = None
    # urllib applies timeout per read. A delayed first byte should not
    # entitle every subsequent read to another full timeout.
    sock = getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("public index read deadline")
        if sock is not None and sock.fileno() >= 0:
            sock.settimeout(min(left, sock.gettimeout() or left))
        chunk = read(32768)
        if not chunk:
            break
        if not wire and chunk == b"\x1f":
            chunk += read(1)
        wire += len(chunk)
        if wire > limit:
            raise ValueError("index exceeds size limit")
        if wire == len(chunk) and chunk.startswith(b"\x1f\x8b"):
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        if decoder:
            try:
                chunk = decoder.decompress(chunk, limit + 1 - len(output))
            except zlib.error as exc:
                raise ValueError("invalid gzip index") from exc
        start = max(0, len(output) - 40)
        output.extend(chunk)
        if len(output) > limit:
            raise ValueError("index exceeds size limit")
        if (
            backend == "toutiao"
            and b'cs-pagination"' in output[start:]
            and b'cs-card-content"' in output
        ):
            return bytes(output[: output.rindex(b'cs-pagination"')])
        if (
            backend == "so360"
            and b'<div id="side">' in output[start:]
            and b'<div id="main">' in output
            and b'class="res-title"' in output
        ):
            return bytes(output[: output.rindex(b'<div id="side">')])
        if (
            backend in {"shenma", "quark"}
            and b"</article>" in output[start:]
            and b"sc_structure_template_normal" in output
            and b"data-reco=" in output
        ):
            return bytes(output[: output.rindex(b"</article>") + 10])
        if (
            backend == "trip_rail"
            and b"</table>" in output[start:]
            and b"train-list-table" in output
        ):
            return bytes(output[: output.rindex(b"</table>") + 8])
    if decoder and not decoder.eof:
        raise ValueError("truncated gzip index")
    return bytes(output)


def search_public(backend: str, query: str, *, limit: int, network_mode: str) -> list[SearchResult]:
    web = _network()
    started = time.monotonic()

    isolation = zh_policy.isolated()
    if isolation and backend in zh_policy.PLATFORMS:
        return []
    if backend == "zh_tutorials":
        return zh_tutorials.search(query, limit) if network_mode == "current" else []
    if backend == "zh_handbooks":
        from guanlan.web import zh_handbooks

        return zh_handbooks.search(query, limit)
    if backend == "zh_articles":
        from guanlan.web import zh_articles

        return zh_articles.search(query, limit) if network_mode == "current" else []
    if backend == "zh_reference":
        return zh_reference.search(query, limit)
    # Reserve time for extraction and ranking in automatic, parallel searches.
    # A local or explicitly selected source keeps its original budget.
    bounded = _AUTO_POOL.get() and not zh_local.analyze(query)
    specialist = backend in zh_specialist.SOURCES or backend in zh_practical.SOURCES
    if backend in zh_portals.LIVE or specialist:
        if specialist and _blocked(backend):
            return []
        budget = 0.90 if backend == "isdpp_pet" else 0.75 if specialist else 0.70

        def feed_get(url: str) -> bytes:
            left = budget - (time.monotonic() - started)
            if left <= 0:
                raise TimeoutError("feed time budget")
            req = urllib.request.Request(
                url, headers={"User-Agent": web._UA, "Accept-Encoding": "gzip"}
            )
            setattr(req, "guanlan_no_redirect", True)
            if bounded:
                setattr(req, "guanlan_deadline", started + budget)
            with web._open_url_with_network(
                req, timeout=left, network_mode=network_mode
            ) as response:
                return _read_index(response, backend, started + budget, 512000)

        if specialist:
            try:
                lookup = (
                    zh_practical.search if backend in zh_practical.SOURCES else zh_specialist.search
                )
                cards = lookup(backend, query, feed_get)
            except (RuntimeError, OSError) as exc:
                if getattr(exc, "code", None) in {403, 429} or "captcha_or_verification" in str(
                    exc
                ):
                    _blocked(backend, record=True)
                raise
            cards.sort(key=lambda r: -topical_bonus(query, r))
        else:
            cards = zh_portals.live(backend, query, feed_get)
        if specialist and backend != "zdic" and network_mode == "current" and cards and limit > 0:
            # Prefer an article about the one requested task over a long
            # multi-topic headline. Selection does not alter organic ordering.
            leads = sorted(
                cards[:limit], key=lambda r: (-_candidate_fit(query, r)[0], len(r.title))
            )
            article_budget = 1.05 if backend in zh_practical.SOURCES else 0.97
            _enrich(query, leads, started + (0.88 if bounded else article_budget))
            if any(r.trace.get("article_read") == "selected" for r in leads):
                cards.sort(key=lambda r: -topical_bonus(query, r))
        if backend == "zh_feeds" and network_mode == "current" and cards and limit > 0:
            # The feed parser has already verified publication, outlet and topic.
            # Only read a fixed-origin canonical story if the blurb is clipped.
            short = [
                r for r in cards[:limit] if len(r.snippet) < 110 or r.snippet.endswith(("...", "…"))
            ]
            if short:
                _enrich(query, short, started + 0.87)
        return [c for c in cards if not isolation or not zh_policy.excluded(c.url)][:limit]
    if backend == "campus_zh":
        return _campus_links(query) if network_mode == "current" else []
    if backend in {"wiki_zh", "baike360"}:
        return _encyclopedia(query, network_mode, backend)
    if backend == "python_zh":
        return _python_tutorial(query, limit, network_mode)
    phrase = query
    local = zh_local.analyze(query) if not _SPECIAL_SYNTAX.search(query) else None
    if backend in zh_transit.SOURCES:
        if not local or _blocked(backend):
            return []

        def transit_get(target: str) -> str:
            req = urllib.request.Request(
                target, headers={"User-Agent": web._UA, "Accept-Encoding": "gzip"}
            )
            budget = {"trip_rail": 1.12, "ctrip_bus": 1.28}.get(backend, 1.10)
            left = budget - (time.monotonic() - started)
            if left <= 0:
                raise TimeoutError("schedule time budget")
            with web._open_url_with_network(
                req, timeout=left, network_mode=network_mode
            ) as response:
                return _read_index(response, backend, started + budget, 2_000_000).decode("utf-8")

        try:
            return zh_transit.search(backend, query, local, transit_get)[:limit]
        except (RuntimeError, OSError) as error:
            if "captcha_or_verification" in str(error) or getattr(error, "code", 0) == 429:
                _blocked(backend, record=True)
            raise
    if backend in PAGES:
        if backend in INDEPENDENT or backend in {
            "sina_news",
            "csdn_web",
            "netease_web",
            "cctv_web",
            "toutiao",
            "ddg_cn",
            "sogou_web",
            "chinanews",
        }:
            phrase = _index_terms(query, backend, local)
        elif (
            local
            and backend in {"news360", "bili_web", "shenma", "mobile360"}
            and not _SPECIAL_SYNTAX.search(query)
        ):
            phrase = zh_local.keywords(query, local)
        elif backend == "wenda360" and not _SPECIAL_SYNTAX.search(query):
            phrase = _question_text(query)
        elif backend == "bili_web":
            phrase = _short_terms(query)
        elif backend == "news360":
            phrase = _keyword_variant(query)
        if backend == "mba_wiki" and not re.fullmatch(r"[\u3400-\u9fff]{2,20}", phrase):
            return []
        encoding = "gbk" if backend == "zol_article" else "utf-8"
        try:
            url = PAGES[backend] + urllib.parse.quote(phrase, safe="", encoding=encoding)
        except UnicodeEncodeError:
            return []
    elif backend == "govcn":
        topic = _SITE.sub("", query).strip()
        topic = re.sub(r"^(?:国务院\s*)?关于(?:深入实施)?\s*", "", topic)
        topic = re.sub(r"\s*政策$", "", topic).strip() or topic
        url = (
            "https://sousuo.www.gov.cn/search-gov/data?t=zhengce&searchfield=title&n=50&q="
            + urllib.parse.quote(topic)
        )
    else:
        if local and not _SPECIAL_SYNTAX.search(query):
            phrase = zh_local.discovery_terms(query, local)
        elif not _SPECIAL_SYNTAX.search(query):
            phrase = query.strip().rstrip("？?")
        url = "https://www.so.com/s?q=" + urllib.parse.quote(phrase)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": web._UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip",
        },
    )
    if backend == "yahoo_jp" and _blocked("slow_yahoo", ttl=60):
        raise RuntimeError("source_cooldown: public search temporarily paused")
    if (backend in PAGES or backend == "so360") and _blocked(backend):
        raise RuntimeError("source_cooldown: public search temporarily paused")
    if backend == "wenda360" and _blocked("wenda_outage", ttl=_WENDA_PAUSE):
        raise RuntimeError("source_maintenance: wenda360 cooldown")
    timeout = {
        "mba_wiki": 0.73,
        "zol_article": 0.91,
        "douban_music": 0.77,
        "douban_movie": 0.77,
        "v2ex_search": 0.66,
        "zhwiki_search": 0.84,
        "kepuchina": 0.68,
        "douban_note": 0.83,
        "douban_book": 0.80,
        "ddg_cn": 0.80,
        "chinanews": 0.58,
        "sogou_web": 0.94,
        "bili_web": 0.91,
        "wenda360": 0.87,
        "news360": 0.82,
        "yahoo_jp": 0.56,
        "so360": 1.32,
        "quark": 0.83,
        "shenma": 0.86,
        "toutiao": 1.08 if local else 1.12,
        "sina_news": 0.85,
        "cctv_web": 0.78,
        "netease_web": 0.76,
        "csdn_web": 0.88,
    }.get(backend, 1.25 if backend in PAGES else 4)
    read_deadline = started + timeout + 0.10
    if _AUTO_POOL.get() and backend in {
        "csdn_web",
        "netease_web",
        "sina_news",
        "cctv_web",
        "kepuchina",
        "zol_article",
        "chinanews",
        "sogou_web",
        "toutiao",
        "shenma",
        "wenda360",
        "bili_web",
        "news360",
        "so360",
        "ddg_cn",
        "yahoo_jp",
        "quark",
        "zhwiki_search",
        "douban_movie",
        "douban_book",
        "douban_music",
        "douban_note",
        "mba_wiki",
        "v2ex_search",
    }:
        # Stop waiting for late headers on the slowest automatic branch.
        # Keep the existing separate grace period for reading the response.
        grace = 0.0 if backend == "toutiao" else 0.10
        if bounded:
            # Search the public index and read its response under one deadline.
            ceiling = 1.06 if backend == "toutiao" else 0.91 if backend == "wenda360" else 0.84
            read_deadline = min(read_deadline, started + ceiling)
        setattr(request, "guanlan_deadline", min(started + timeout + grace, read_deadline))
    try:
        with web._open_url_with_network(
            request,
            timeout=timeout,
            network_mode=network_mode,
        ) as resp:
            raw = _read_index(
                resp,
                backend,
                read_deadline,
                3_000_000,
            )
            try:
                page = raw.decode("utf-8")
            except UnicodeDecodeError:
                page = web._decode_response_body(raw, "")
        if backend == "ddg_cn" and time.monotonic() - started > 1.10:
            _blocked("slow_ddg_cn", record=True)
        if backend in PAGES:
            if backend == "csdn_web":
                passages: dict[str, str] = {}
                candidates = parse_page(page, backend, passages=passages)
                _index_passages(query, candidates, passages)
            else:
                candidates = parse_page(page, backend)
            if backend == "wenda360":
                _check_wenda_service(page)
            if (
                backend == "toutiao"
                and not candidates
                and "head-search-ug" in page
                and 'class="l-card' not in page
                and "cs-card-content" not in page
            ):
                # An empty search shell is not evidence of zero matches. Let the next
                # providers take over and avoid requesting a megabyte of chrome again.
                _blocked(backend, record=True)
        elif backend == "govcn":
            candidates = _parse_gov(page)
        else:
            web._raise_for_search_block(page, "so360")
            candidates = _parse_so(page)
    except (RuntimeError, OSError) as exc:
        if backend in {"yahoo_jp", "ddg_cn"} and isinstance(
            getattr(exc, "reason", exc), TimeoutError
        ):
            _blocked("slow_yahoo" if backend == "yahoo_jp" else "slow_ddg_cn", record=True)
        if (backend in PAGES or backend == "so360") and (
            "captcha_or_verification" in str(exc) or getattr(exc, "code", 0) == 429
        ):
            _blocked(backend, record=True)
        elif backend in INDEPENDENT and getattr(exc, "code", 0) in (403, 405):
            _blocked(backend, record=True)
        raise
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for item in candidates:
        if isolation and zh_policy.excluded(item.url):
            continue
        heading, overall = _candidate_fit(query, item)
        if _facets(query) and (overall < 0.45 or (backend == "govcn" and heading < 0.40)):
            continue
        if item.url not in seen:
            seen.add(item.url)
            item.trace.setdefault(
                "snippet_origin", "search_excerpt" if item.snippet else "title_only"
            )
            if phrase != query:
                item.trace["query_variant"] = "chinese_keywords"
            rows.append(item)
    if (
        not rows
        and not local
        and network_mode == "current"
        and backend
        in {
            "kepuchina",
            "csdn_web",
            "zol_article",
            "sina_news",
            "chinanews",
            "cctv_web",
            "netease_web",
        }
    ):
        leads = [r for r in candidates if not isolation or not zh_policy.excluded(r.url)]
        recovered = _recover_article(query, leads, started + 0.86)
        return [recovered] if recovered and limit else []
    for item in rows:
        if len(item.snippet) > 150 and (
            zh_local.answer_fit(query, item.snippet[:150])
            < zh_local.answer_fit(query, item.snippet)
            or (not local and zh_passages.lead(query, item.snippet) < 0)
            or (
                not local
                and zh_qualifiers.adjustment(query, item.title, item.snippet[:150])
                < zh_qualifiers.adjustment(query, item.title, item.snippet)
            )
        ):
            # Keep the origin of an index excerpt. A better window is still an excerpt.
            item.snippet = _passage(query, item.title, item.snippet, item.snippet)
    rows.sort(key=lambda r: -topical_bonus(query, r))
    article_rows = rows
    if (
        rows
        and (
            backend
            in {
                "news360",
                "toutiao",
                "netease_web",
                "sogou_web",
                "ddg_cn",
                "chinanews",
                "shenma",
                "mobile360",
            }
            or backend in {"kepuchina", "zol_article", "csdn_web", "sina_news", "cctv_web"}
            or (
                backend in {"douban_note", "quark"}
                and (
                    len(rows[0].snippet) < 120
                    or zh_local.passage_signal(query, rows[0].snippet) < 0
                )
            )
            or backend == "so360"
            or (
                backend in {"yahoo_jp", "quark"}
                and (
                    article_rows := [
                        r for r in rows[:4] if _TECH_ARTICLE.fullmatch(_canonical_article(r.url))
                    ]
                )
            )
        )
        and network_mode == "current"
        and not _SPECIAL_SYNTAX.search(query)
    ):
        _enrich(
            query,
            article_rows,
            started
            + (
                1.22
                if local and backend in {"toutiao", "so360", "ddg_cn"}
                else 0.94
                if backend == "toutiao"
                else 0.88
                if bounded
                else 1.12
                if backend == "so360"
                else 1.10
                if backend == "csdn_web"
                else 0.96
                if backend in {"kepuchina", "zol_article"}
                else 0.95
            ),
        )
        if any(r.trace.get("body_chars") or r.trace.get("description_chars") for r in rows):
            rows.sort(key=lambda r: -topical_bonus(query, r))
    return rows[:limit]


def compact_variant(query: str, rows: list[SearchResult]) -> str:
    """Try a different word boundary only after a weak, unrestricted CJK response."""
    if not rows or len(query) > 120 or re.search(r'[:()"“”]|(?:^|\s)(?:OR|AND|NOT|-)', query):
        return ""
    compact = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", query)
    subject = _REQUEST.sub("", query.strip().rstrip("?？"))
    if _REQUEST.match(query.strip()):
        compact = subject
    if compact == query:
        compact = _split_intent(query)
    if compact == query or (len(_facets(query)) < 2 and not _REQUEST.match(query.strip())):
        return ""
    if any(coverage(query, r.title, r.snippet)[1] >= 0.85 for r in rows):
        return ""
    return compact


def _campus_request(query: str) -> tuple[str, str, str] | None:
    if "图书馆" not in query:
        return None
    from guanlan.source_packs import pack_entries

    text = _normalize(_SITE.sub("", query))
    intent = next(
        (k for k, labels in _LIBRARY.items() if any(s in text for s in (k, *labels))),
        "",
    )
    schools = [s for s in pack_entries("university_official") if s.name in text]
    if intent and len(schools) == 1:
        return schools[0].name, schools[0].domain, intent
    return None


def _campus_links(query: str) -> list[SearchResult]:
    """Follow a registered university's public navigation, never guess library URLs."""
    from bs4 import BeautifulSoup

    from guanlan.explore.net import fetch, public_link
    from guanlan.web.search_types import SearchResult

    request = _campus_request(query)
    if not request:
        return []
    school, domain, intent = request

    def local(url: str) -> bool:
        host = urllib.parse.urlsplit(url).hostname or ""
        return host == domain or host.endswith("." + domain)

    page = f"https://www.{domain}/"
    for labels in (("图书馆",), _LIBRARY[intent]):
        base, raw, _ = fetch(
            page, timeout=5, limit=2_000_000, allow_redirects=not zh_policy.isolated()
        )
        if not local(base):
            return []
        soup = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
        for anchor in soup.select("a[href]"):
            label = _normalize(str(anchor.get("title") or anchor.get_text(strip=True)))
            if len(label) > 14 or not any(label.startswith(k) for k in labels):
                continue
            link = public_link(base, str(anchor["href"]))
            if link and local(link):
                page = re.sub("^http://", "https://", link)
                break
        else:
            return []
    return [
        SearchResult(
            f"{school}图书馆 · {intent}",
            page,
            f"学校官网 → 图书馆 → {label}，具体安排请核对馆方原文。",
            source="campus_zh",
            rank=1,
        )
    ]


def _python_tutorial(query: str, limit: int, network_mode: str) -> list[SearchResult]:
    """Use the live Chinese tutorial TOC, then verify the best chapter's paragraphs."""
    from bs4 import BeautifulSoup

    web = _network()
    from guanlan.web.search_types import SearchResult

    root = "https://docs.python.org/zh-cn/3/tutorial/"

    deadline = time.monotonic() + 1.02

    def page(path: str) -> BeautifulSoup:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("tutorial time budget")
        request = urllib.request.Request(root + path, headers={"User-Agent": web._UA})
        with web._open_url_with_network(request, timeout=left, network_mode=network_mode) as resp:
            return BeautifulSoup(
                _read_index(resp, "python_zh", deadline, 1_000_000),
                "html.parser",
                from_encoding="utf-8",
            )

    topic = re.sub("python3?", " ", _SITE.sub("", query), flags=re.I).strip()
    chapters: dict[str, list[str]] = {}
    for a in page("index.html").select("a[href]"):
        path = str(a["href"]).split("#")[0]
        if re.fullmatch(r"[\w-]+\.html", path):
            chapters.setdefault(path, []).append(a.get_text(strip=True))
    if not chapters:
        return []

    def weight(path: str) -> float:
        return coverage(topic, " ".join(chapters[path]), "")[0]

    path = max(chapters, key=weight)
    if weight(path) < 0.4:
        return []
    candidates = []
    for p in page(path).select("section p"):
        excerpt = p.get_text("", strip=True)
        section = p.find_parent("section", id=True)
        if not section or not (heading := section.find(["h1", "h2", "h3", "h4"])):
            continue
        title = heading.get_text(strip=True).rstrip("¶")
        fit = coverage(topic, title, excerpt)[1]
        if fit >= 0.8:
            candidates.append((fit, title, str(section["id"]), excerpt))
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for _, title, section_id, excerpt in sorted(candidates, key=lambda c: -c[0]):
        if section_id in seen:
            continue
        seen.add(section_id)
        rows.append(
            SearchResult(
                f"Python 中文教程 · {title}",
                root + path + "#" + urllib.parse.quote(section_id),
                excerpt[:400],
                source="python_zh",
                rank=len(rows) + 1,
            )
        )
    return rows[:limit]


def _encyclopedia(query: str, network_mode: str, backend: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup

    from guanlan.web.search_types import SearchResult

    subject = _subject(query)
    if not subject:
        return []
    base = (
        "https://baike.so.com/doc/search?word="
        if backend == "baike360"
        else "https://zh.wikipedia.org/zh-cn/"
    )
    url = base + urllib.parse.quote(subject)
    req = urllib.request.Request(url, headers={"User-Agent": _network()._UA})
    budget = 0.74 if _AUTO_POOL.get() else 0.92
    deadline = time.monotonic() + budget + 0.08
    with _network()._open_url_with_network(req, timeout=budget, network_mode=network_mode) as resp:
        if backend == "baike360":
            url = re.split(r"[?#]", resp.geturl(), maxsplit=1)[0]
            if not re.fullmatch(r"https://baike\.so\.com/doc/\d+(?:-\d+)?\.html", url):
                return []
        page = BeautifulSoup(
            _read_index(resp, backend, deadline, 2_000_000), "html.parser", from_encoding="utf-8"
        )
    title = page.title.get_text(strip=True).split(" - ")[0] if page.title else ""
    if backend == "baike360":
        # The visible card mixes presentation-only text into its DOM. Use
        # standard document metadata only, never rebuild hidden body text.
        if not title.endswith("_360百科"):
            return []
        title = title.removesuffix("_360百科").strip()
        meta = page.select_one('meta[name="description"][content]')
        paragraphs = [str(meta["content"]).strip()] if meta else []
    else:
        for node in page.select("sup, style, script, table"):
            node.decompose()
        paragraphs = [p.get_text("", strip=True) for p in page.select("p")[:20]]
    if not title or page.select_one("#disambigbox, #noarticletext, body.mw-disambig"):
        return []
    lead = " ".join(paragraphs[:5]).strip()[:400]
    # E.g. a country-qualified topic may redirect to its shorter article title.
    # Require the qualifier in the source as well, not just a similar URL.
    qualified = (
        subject.startswith(("中国", "中國"))
        and subject[2:] == _normalize(title)
        and ("中国" in lead or "中國" in lead)
    )
    if len(lead) < 20 or (subject not in _normalize(title + lead) and not qualified):
        return []
    if field := _ATTRIBUTE.fullmatch(query.strip().rstrip("?？")):
        needle = field["field"].replace("海拔高度", "海拔")
        for para in paragraphs:
            pos = para.find(needle)
            if pos >= 0:
                lead = para[max(pos - 80, 0) : pos + 260]
                break
        else:
            return []
    return [SearchResult(title, url, lead, source=backend, rank=1)]


def search_queries(order: list[str], raw: str, scoped: str, so_query: str) -> dict[str, str]:
    """Keep site/recency operators on open-web engines and titles on dedicated indexes."""
    return {
        name: so_query if name in PAGES or name == "so360" else raw if name in PUBLIC else scoped
        for name in order
        if name in _WEB
    }


def prefetch(
    order: list[str],
    queries: dict[str, str],
    fetch: Callable[..., Any],
    *,
    first: str,
    remaining: int,
    limit: int,
    network_mode: str,
    profile: str | None,
    paused: set[str] | None = None,
) -> dict[str, tuple[Future, int]]:
    """Fan out a full public search. Consume results and errors in original route order."""
    if "so360" not in order or set(order) - _WEB:
        return {}
    # Recheck the usable pool between the initial China sources and global fallbacks.
    group = order[order.index(first) :]
    if "yahoo_jp" in group:
        boundary = "yahoo_jp"
        if "shenma" in group:
            boundary = "wenda360" if "wenda360" in group else "shenma"
            if "so360" in group and group.index("so360") < group.index("yahoo_jp"):
                boundary = "so360"
            if ("bili_web" in group or zh_policy.isolated()) and (
                _blocked("shenma")
                or boundary == "so360"
                or "ddg_cn" in group
                or "wiki_zh" in group
                or "zh_articles" in group
                or len(queries[first]) >= 10
            ):
                # During an outage, overlap the remaining indexes instead of waiting
                # for one sparse pool after another.
                boundary = "yahoo_jp"
        group = group[: group.index(boundary) + 1]
    elif (
        network_mode == "auto"
        and first in {"so360", "baidu"}
        and "yahoo_jp" in order
        and mobile_route(order)
        # Broad keyword queries can fill the pool in one batch. Check its
        # yield before spending extra requests on the global fallbacks.
        and (paused or _QUESTION.search(queries[first]) or len(queries[first]) >= 10)
        and not _SPECIAL_SYNTAX.search(queries[first])
    ):
        # The fast batch has finished and its evidence was insufficient. Run
        # the remaining unpaused indexes in one wave instead of two in series.
        group = [name for name in group if name in _FALLBACKS]
    elif mobile_route(order) and first in {"bing", "duckduckgo"}:
        group = [name for name in group if name in {"bing", "duckduckgo"}]
    elif limit < 80 or remaining <= 50:
        return {}
    elif first in PUBLIC and "baidu" in group:
        group = group[: group.index("baidu") + 1]
    if paused:
        group = [name for name in group if name not in paused]
    if len(group) < 2 and group not in (["yahoo_jp"], ["bing"], ["duckduckgo"]):
        return {}
    elapsed: dict[str, int] = {}

    def run(name: str) -> Any:
        start = time.monotonic()
        auto = _AUTO_POOL.set(
            network_mode == "auto"
            and mobile_route(order)
            and not _SPECIAL_SYNTAX.search(queries[name])
        )
        token = _SLOW_WAVE.set(
            name in {"bing", "duckduckgo"}
            and mobile_route(order)
            and network_mode == "auto"
            and not _SPECIAL_SYNTAX.search(queries[name])
        )
        try:
            if name == "zh_handbooks":
                from guanlan.web import zh_handbooks

                return zh_handbooks.search(queries[name], limit), []
            if name == "zh_reference":
                return zh_reference.search(queries[name], limit), []
            return fetch(
                name, queries[name], limit=limit, network_mode=network_mode, profile=profile
            )
        finally:
            _SLOW_WAVE.reset(token)
            _AUTO_POOL.reset(auto)
            elapsed[name] = round((time.monotonic() - start) * 1000)

    # Concurrent misses on lru_cache would make every worker parse the CA bundle.
    web = _network()
    if fetch is web._search_backend_with_network:
        web._default_ssl_context()
    # Memory mapped lookup costs a few ms. Do not make a queued network source
    # wait for another connection just to accommodate the offline reader.
    with ThreadPoolExecutor(
        max_workers=18
        + int("zh_reference" in group)
        + int("zh_handbooks" in group)
        + int("zh_articles" in group)
    ) as pool:
        jobs = {name: pool.submit(run, name) for name in group}
        if fetch is web._search_backend_with_network and ("toutiao" in jobs or "kepuchina" in jobs):
            # Overlap reader imports with pending socket reads.
            from importlib import import_module

            import_module("bs4")
            # The automatic article reader uses the bounded stdlib transport.
            # Only warm httpx when the selected path can actually use it.
            if network_mode != "auto" or not mobile_route(order) or "zh_tutorials" in group:
                import_module("guanlan.explore.net")
                import_module("httpcore")
    return {name: (job, elapsed[name]) for name, job in jobs.items()}
