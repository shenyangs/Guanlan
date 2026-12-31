"""Immutable full-text search over redistributable, Chinese practical manuals."""

from __future__ import annotations

import re
import zlib
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

from guanlan.web import (
    zh_concepts,
    zh_fields,
    zh_focus,
    zh_intent,
    zh_passages,
    zh_phrases,
    zh_policy,
    zh_qualifiers,
    zh_reverse,
)
from guanlan.web.search_types import SearchResult

_DATA = Path(__file__).resolve().parents[1] / "data" / "zh_handbooks.sqlite3"
_SKIP = re.compile(
    r"[:：|@/“”]|(?:19|20)\d{2}年|最新|今年|近期|昨天|今天|本月|实时|新闻|价格|费用|多少钱|"
    r"报名|补贴|下载地址|开放时间|门票|预约|攻略路线|就医|医疗|用药|急救|诊断|治疗|孕妇"
)
_TOKENS = re.compile(r"[\u3400-\u9fff]{2,}|[a-z0-9]{2,}")
_MODEL = re.compile(r"【型号 ([a-z0-9]+) ([a-z0-9]+(?:-[a-z0-9]+)*)】", re.I | re.ASCII)
_STEP = re.compile(
    r"^(?:操作|制作|步骤|做法|方法|准备|第一步|在.{0,16}中[，,]|首先|把|将|打开|点击|选择|使用|按下|添加|设置)|"
    r"(?:先将|先把|然后|再将|即可|依次|直到|接着|分钟|秒钟|快捷键|：\s*[a-zA-Z])"
)


def _compact_model(text: str) -> str:
    if "【型号 " in text and (model := _MODEL.search(text)):
        return model[2].replace("-", "").casefold()
    return ""


def _applies(query: str, title: str, excerpt: str, words: tuple[str, ...]) -> bool:
    """Require the reviewed make, model and a detail beyond the product type."""
    if "【型号 " not in title:
        return True
    model = _MODEL.search(title)
    if not model:
        return False
    if not zh_concepts.printed_name(f"{model[1]} {model[2]}", query):
        return False
    kind, _, section = title[model.end() :].partition("的")
    detail = section + "\n" + excerpt[:150]
    action = re.search(r"(?:如何|怎么|怎样)(?:正确)?([一-鿿]{2})[？? ]*$", query)
    if (
        action
        and action[1] not in detail
        and not any(
            names.search(action[1]) and (names.search(detail) or evidence.search(detail))
            for names, evidence in zh_focus._OPERATIONS
        )
    ):
        return False
    return any(not word.isascii() and word not in kind and word in detail for word in words)


def tokens(text: str) -> list[str]:
    """Use the same boundaries at build and query time, including unknown compounds."""
    result = []
    for word in _TOKENS.findall(text.casefold()):
        if word.isascii():
            result.append(word)
        else:
            result.extend(word[i : i + 2] for i in range(len(word) - 1))
    if (compact := _compact_model(text)) and compact not in result:
        result.append(compact)
    return result


_GLUE = re.compile(
    r"需不需要|要不要|可不可以|能不能|是否需要|是不是|行不行(?=[啊呢吗?？ ]*$)|"
    r"请问|(?:怎么|如何|怎样)(?:样|用(?!力|量|途|法|品|处)|在)?|什么是|是什么|什么意思|"
    r"需要(?:准备|加|放)?|要(?:准备|加|放)?(?:多少|哪些|什么)|有哪些|多少|几克|"
    r"(?:适合)?(?:多大的?|几岁|什么年龄)|[一二两三四五六七八九十\d]{1,3}岁(?:的)?|"
    r"制作(?:方法|步骤)?|做法|用法|教程|命令|步骤|里给|每条|整个|"
    r"(?:配料|原料|食材|材料|用料|分量|用量|比例)(?=[呢吗？? ]*$)"
)
_SECTION = re.compile(
    r"(?:^|\n)(操作|制作步骤|具体步骤|做法|必备原料和工具|配料|用料|计算|总量|附加内容)[：:]?\s*\n"
)
_BOUNDARY = re.compile(r"[。！？；\n]\s*")
_CLAUSE = re.compile(r"[,，]\s*")
_MEASURE = re.compile(r"\d\s*(?:[克斤勺个杯份瓣两毫升]|kg|ml|g\b)", re.I)
_COMMAND = re.compile(r"[:：]\s*[a-zA-Z0-9_.-]+(?:\s|$)")
_DURATION = re.compile(r"多长时间|多少分钟|几分钟|几小时|多久")
_LEADING_COUNT = re.compile(
    r"^[一二两三四五六七八九十0-9](?:只|张|颗|件|组|套|支|双|个(?!月))(?=[一-鿿]{2})"
)
_DEFINITION = re.compile(r"是指|指的是|称为|用于|可以用来|是一|即为|用来")
_INTRO = re.compile(r"^(?:预估|参见|注：|本[文章节篇]|在本|更多|参考|接下来.{0,6}介绍|以下是)")


_PRODUCT_CREDIT = ("经济部标准检验局（", "卫生福利部食品药物管理署（")
_READING_CREDIT = ("国民健康署孕产儿", "国民健康署孕产妇关怀中心", "农业部《宠物饲养与照顾指南")
_INFANT_GEAR = re.compile("婴儿(?:床|背带|推车|手推车|奶嘴|奶瓶|奶粉[罐勺]|高脚椅|餐椅|游戏围栏)")
_LEARNING = re.compile("读书|看书|图书|阅读|绘本|游戏|亲子|童谣")
_AGE_GAME = re.compile(r"(?:岁.{0,28}(?:游戏|活动)|(?:游戏|活动).{0,12}岁)")


def _age_query(query: str) -> bool:
    return bool(zh_focus._CHILD.search(query) or _AGE_GAME.search(query))


def _child_activity(query: str) -> bool:
    return ("游戏" in query or "活动" in query) and _age_query(query)


@lru_cache(maxsize=128)
def _optional_action(query: str) -> str:
    """Recover the action in yes/no questions, where '要' often absorbs it."""
    match = re.search(
        r"(?:要不要|需不需要|需要|要)(?:每[天次]|定期|经常)?([一-鿿])(?:吗|么|呢)?[?？ ]*$",
        query,
    )
    if match and match[1] not in "用好做有是能看买说选吃去":
        from . import zh_terms

        if zh_terms._entry(match[1])[1].startswith("v"):
            return match[1]
    return ""


_GAME_POINTS = re.compile(
    r"(?<=..)(?:(?:一|每)局|(?:\d{1,3}\s*比\s*\d{1,3}|\d{1,3}平)(?:后|以后)?)"
    r"(?:打到|打|比到)(?:多少|几)分(?:算赢|获胜|结束|封顶)?[呢？? ]*$"
)
_SCORE_PAIR = re.compile(r"(?<!\d)(\d{1,3})\s*比\s*(\d{1,3})(?!\d)")


@lru_cache(maxsize=128)
def _words(query: str) -> tuple[str, ...]:
    # Separate intent before segmentation so that a trailing 要 or a leading
    # 做 does not become part of an unknown subject. Preserve command components.
    if frequency := zh_qualifiers.interval_action(query):
        return frequency
    subject = zh_focus.subject_text(_LEADING_COUNT.sub("", query.casefold()))
    if "分" in subject:
        subject = _GAME_POINTS.sub(" 得分", subject)
    if tail := zh_focus.measurement_tail(subject):
        subject = " ".join(tail)
    if _age_query(query):
        subject = zh_focus._YEAR_SPAN.sub(" ", subject)
        subject = zh_focus._MONTHS.sub(" ", subject)
        subject = zh_focus._AGE_REQUEST.sub(" ", subject)
        subject = re.sub(r"(?:可以|能)(?:玩|做)(?=什么|哪些)", " ", subject)
        subject = re.sub(
            r"(?<![古文])玩(?!具|偶|法)([一-鿿]{2,6}?)的?(游戏|活动)", r" \1 \2", subject
        )
        # Retain the locative. Consuming 在 with the interrogative would
        # leave the segmenter to attach 家 to the following verb.
        subject = re.sub(
            r"(怎么|如何|怎样)在家(?:里|中)?(?=[玩练学教做读搭带陪])",
            r"\1 在家 ",
            subject,
        )
    # Bound the material or tool between the verb and its intended use.
    # Preserve both nouns; they are separate evidence, not one long word.
    subject = re.sub(
        r"(?:使用|用|拿|把|^)([一-鿿]{2,6}?)(?:当作|当成|作为|代替|替代|(?<![恰正应适便不妥充理相])当(?!前|代|时|地|中))(?=[一-鿿]{2})",
        r" \1 ",
        subject,
    )
    clean = _GLUE.sub(" ", _DURATION.sub(" ", subject)).strip(" ?？\t")
    clean = re.sub(r"^(?:做|用|在|把|给|将)(?=..)", "", clean)
    clean = re.sub(r"(?<=..)(?:的|要|该|需|吗|呢)(?=\s|$)", " ", clean).strip()
    clean = re.sub(r"(?:小?孩子|小孩|儿童|宝宝)(?:看|读)?(?=..|\s|$)", " ", clean).strip()
    clean = re.sub(r"(?<=..)(?:时|时候)(?=\s|$)", " ", clean).strip()
    clean = re.sub(r"(共读|指读|朗读)(?=绘本|故事|图画书|童书)", r"\1 ", clean)
    parts = [w for w in zh_phrases.segment(clean) if not w.isascii()]
    parts.extend(w for w in _TOKENS.findall(clean) if w.isascii() and not w.isdigit())
    # For 学 + verb + disyllabic object, an unattested 学V token is a
    # segmentation error. Keep the verb with its object as a requirement.
    if (
        len(clean) == 4
        and clean.startswith("学")
        and parts == [clean[:2], clean[2:]]
        and re.search(r"(?:怎么|如何|怎样)" + re.escape(clean), query)
    ):
        from . import zh_terms

        if not zh_terms._entry(clean[:2])[0] and zh_terms._entry(clean[2:])[0]:
            return (clean[1:],)
    # Recover short compound names whose single-character edge was dropped.
    if re.fullmatch(r"[\u3400-\u9fff]{3}", clean) and not (
        clean.endswith("好") and clean[:-1] in parts
    ):
        if (
            clean[0] in "学练教"
            and parts == [clean[1:]]
            and re.search(r"(?:怎么|如何|怎样)" + clean, query)
        ):
            return tuple(parts)
        return (clean,)
    unique = tuple(dict.fromkeys(parts))
    if action := zh_intent.directional_action(query):
        variants = {action, action + "来", action + "去", action[-1] + "来", action[-1] + "去"}
        return (*tuple(w for w in unique if w not in variants)[:9], action)
    # Long descriptions often put the operation after the last question word.
    if len(unique) > 10 and re.search("怎么|怎样|如何", query):
        return unique[:6] + unique[-4:]
    return unique[:10]


_age_range = zh_focus._age_range
_matches_age = zh_focus._matches_age
_HOME = re.compile("在家|家中|家里|家务|居家|客厅|卧室")
_OPEN_AIR = re.compile("户外|室外|野外|公园|操场|草地")


def _age_context(query: str, heading: str, excerpt: str, words: tuple[str, ...] = ()) -> bool:
    """Do not let age/subject removal turn a child activity into a generic verb."""
    visible = heading + "\n" + excerpt[:150]
    if not _matches_age(query, heading):
        return False
    if not (zh_focus._age_months(heading) or zh_focus._CHILD.search(visible)):
        return False
    if ("在家" in query and not _HOME.search(visible)) or (
        "户外" in query and not _OPEN_AIR.search(visible)
    ):
        return False
    # A matching age + place + generic activity name must not outvote
    # the specific kind of activity requested.
    if "游戏" in query or "活动" in query:
        if material := re.search(
            r"(?:用|拿)(?!什么|哪些)([一-鿿]{2,5}?)(?:能|可以|怎么|怎样|来)?玩(?!具|偶|法)", query
        ):
            noun = re.sub(r"(?<=..)(?:物品|物件|用品|道具)$", "", material[1])
            if not zh_focus._covers(noun, visible):
                return False
        for detail in words or _words(query):
            if detail not in {"亲子", "互动", "户外", "室内", "在家"} and re.search(
                re.escape(detail) + r"(?:游戏|活动)", query
            ):
                if not zh_focus._covers(detail, visible):
                    return False
    return True


def _extended_terms(query: str, words: tuple[str, ...]) -> tuple[str, ...]:
    """A nearby character lost in segmentation can distinguish two operations.

    Keep the original term for FTS and use the extension only when a
    chapter actually contains the complete phrase. Never score a loose
    single-character match.
    """
    extensions = []
    for word in words:
        index = query.find(word)
        if index < 1 or word.isascii() or len(word) < 2:
            continue
        char = query[index - 1]
        if (
            not ("一" <= char <= "鿿")
            or char in "的了个有和是要能会可不要该怎么何样在与或跟岁月儿子孩宝"
        ):
            continue
        if any(query[:index].endswith(other) for other in words):
            continue
        extensions.append(char + word)
    return tuple(extensions)


def _has_rule_scope(
    query: str, words: tuple[str, ...], domain: str, chapter: str, source: str
) -> bool:
    return bool(
        len(domain) >= 2
        and words[0] == domain + "比赛"
        and words[0] in query
        and re.search("规则|规程|条例", source + chapter)
        and any(w not in domain and w in chapter.partition("（")[0] for w in words[1:])
    )


def _role_prefix(query: str, words: tuple[str, ...], domain: str) -> bool:
    """Generic usage labels may precede a complete subject, never replace it."""
    return (
        len(words) >= 3
        and words[0] in {"家养", "宠物", "业余", "初学", "新手"}
        and len(words[1]) >= 2
        and words[0] + words[1] in query
        and domain.endswith(words[1])
    )


_IDENTIFY = re.compile("判断|分辨|识别|辨别|辨认|鉴别|看出|分清|区分")
_PLACE_CHOICE = re.compile(
    r"([^，。？！]{2,8}?)(?:应该|该|要|适合|需要)?(?:装|放置|放|安置|设)(?:在|到)?"
    r"[^，。？！]{1,7}还是"
)
_CHOOSING = re.compile(r"挑选?|选购|购买|选择|怎么选|如何选|怎样选|哪种.{0,9}合适")


def _chapter_fit(
    query: str, words: tuple[str, ...], domain: str, chapter: str, excerpt: str
) -> int | None:
    """Separate the object from the operation and its alternative values."""
    if not chapter or not domain or domain not in query or domain.isascii():
        return 0
    visible = chapter + "\n" + excerpt[:150]
    field = query.partition(domain)[2]
    if "还是" in field and (placement := _PLACE_CHOICE.search(field)):
        # Two identical locations can be discussed for different objects.
        subject = re.sub(r"^(?:的|应该把|要把|把|将)", "", placement[1])
        if len(subject) >= 2 and not any(t in visible for t in tokens(subject)):
            return None
    details = [
        w for w in words if domain not in w and w not in domain and zh_focus._importance(w) >= 2
    ]
    if not any(w in visible for w in details):
        # A generic verb shared with the question is weak evidence when
        # the query contains a recognized noun outside the book name.
        return -15 if any(zh_focus._importance(w) == 3 for w in details) else 0
    if _IDENTIFY.fullmatch(words[0]) and any(w in chapter and w in excerpt for w in details):
        return 23
    if (
        _CHOOSING.search(query)
        and any(w in chapter for w in details)
        and re.search(r"选|挑|合适|大小|适合|优先|推荐", visible)
    ):
        return 19
    return 0


def _context_hit(
    query: str, words: tuple[str, ...], title: str, excerpt: str, *, source: str = ""
) -> bool:
    """A leading modifier is weaker than multiple intact title + text matches.

    Only admit a candidate. Promotion still needs all the original terms.
    Never use this for place names, a known subject, numbers or exclusions.
    """
    first = words[0]
    domain, sep, chapter = title.partition(" · ")
    if _role_prefix(query, words, domain):
        return words[1] in excerpt and any(w not in domain and w in chapter for w in words[2:])
    if (
        first == "在家"
        and zh_focus._CHILD.search(query)
        and zh_focus._age_months(query)
        and _HOME.search(title + "\n" + excerpt)
        and any(w in chapter for w in words[1:])
    ):
        return True
    # The segmenter can attach a single verb to a book name, or leave
    # a generic leading verb outside that name. Require both a literal
    # domain and a second, independent chapter hit in the visible text.
    if sep and len(domain) >= 2 and not domain.isascii() and domain in query:
        if _IDENTIFY.fullmatch(first) and any(
            domain not in w
            and w not in domain
            and w in chapter
            and w in excerpt
            and zh_focus._importance(w) >= 2
            for w in words[1:]
        ):
            return True
        if _has_rule_scope(query, words, domain, chapter, source):
            return True
        attached = first[1:] == domain and first[0] in "打玩学练教养做种弹穿用修拍"
        leading = first in {"练习", "学习", "了解", "掌握", "训练", "练好", "提高"}
        if (attached or (leading and first[0] in excerpt)) and any(
            w not in domain and w in chapter and w in excerpt for w in words[1:]
        ):
            return True
    if len(words) < 3 or first.isascii() or re.search(r"\d|不|没|别|无|非", query):
        return False
    if zh_focus._importance(first) == 3 or first in zh_phrases.learned(query):
        return False
    if len(first) > 2 and not zh_focus._covers(first, title + "\n" + excerpt):
        return False
    if first[0] not in title and first[-1] not in title:
        return False
    hits = [w for w in words[1:] if w in title]
    return (
        len(hits) >= 2
        and len(hits) >= len(words) - 2
        and any(w in excerpt and zh_focus._importance(w) >= 2 for w in hits)
    )


def _window(query: str, heading: str, body: str, terms: set[str]) -> tuple[float, str]:
    missing = {w for w in terms if w not in heading.casefold()}
    amounts = bool(re.search(r"多少|几[克斤勺份]|分量|用量|比例|配比", query))
    ingredients = bool(re.search(r"配料|食材|材料|原料|用料", query))
    define = bool(re.search(r"什么是|是什么|什么意思|定义|干什么|什么用", query))
    command = "命令" in heading or bool(re.search(r"[A-Za-z]{2,}", query))
    # Section headings are evidence about the lines following them. Keep the
    # actual excerpt contiguous, without stitching unrelated sentences together.
    sections = list(_SECTION.finditer(body))
    section_idx = 0
    section, offset = "", 0
    starts = [0]
    for boundary in _BOUNDARY.finditer(body):
        if boundary.start() - starts[-1] > 140:
            starts.extend(m.end() for m in _CLAUSE.finditer(body, starts[-1], boundary.start()))
        starts.append(boundary.end())
    if len(body) - starts[-1] > 140:
        starts.extend(m.end() for m in _CLAUSE.finditer(body, starts[-1]))
    best, pos = -100.0, -1
    for start in starts:
        while section_idx < len(sections) and sections[section_idx].end() <= start:
            match = sections[section_idx]
            section, offset = match[1], match.end()
            section_idx += 1
        visible = body[start : start + 150].strip()
        if len(visible) < 8:
            continue
        lower = visible.casefold()
        hit = sum(w in lower for w in missing)
        if missing and not hit:
            continue
        end = _BOUNDARY.search(visible)
        first = visible[: end.start()] if end else visible
        early = first.casefold()[:95]
        score = 4 * hit + 2 * sum(w in early for w in missing) + min(1.5, len(visible) / 75)
        if _INTRO.match(first):
            score -= 6
        if define:
            score += 6 * bool(_DEFINITION.search(first)) + 3 * (start == 0)
        elif amounts or ingredients:
            if section in {"计算", "总量", "配料", "用料", "必备原料和工具"}:
                score += 3 + (start == offset)
            score += min(4, len(_MEASURE.findall(visible)))
            score += (5 if amounts else 2) * bool(_MEASURE.search(first))
            if ingredients and not amounts and first in {"必备原料和工具", "配料", "用料"}:
                score += 9
        else:
            if section in {"操作", "制作步骤", "具体步骤", "做法"}:
                score += 6 + 4 * (start == offset)
            score += 3 * bool(_STEP.search(first[:55])) + min(3, len(_STEP.findall(visible)))
            if command and _COMMAND.search(first):
                score += 5 + 2 * sum(w in early for w in terms if w.isascii())
        if score > best:
            best, pos = score, start
    if pos < 0:
        return -100.0, ""
    raw = body[pos : pos + 245]
    if pos + len(raw) < len(body):
        # Prefer a complete instruction over the first half of the next one.
        cutoff = max((m.end() for m in _BOUNDARY.finditer(raw)), default=0)
        if cutoff >= 80 and all(
            w in raw[:cutoff].casefold() for w in missing if w in raw[:150].casefold()
        ):
            raw = raw[:cutoff]
    snippet = raw.replace("\n", " ").strip()
    return best + zh_passages.lead(query, snippet) + zh_qualifiers.adjustment(
        query, heading, snippet[:150]
    ), snippet


def _addresses_task(query: str, words: tuple[str, ...], heading: str, excerpt: str) -> bool:
    """A subject, including a more specific form of the book name, is one hit.

    Animal, instrument and product names can supply several matching bigrams
    without any evidence about what the reader wants to do with them.
    """
    domain, sep, _ = heading.partition(" · ")
    if len(words) < 2 or not sep:
        return True
    visible = heading + "\n" + excerpt[:150].casefold()
    first, second = words[:2]
    if (
        first + second in query
        and first in domain
        and first != domain
        and zh_focus._importance(second) >= 2
        and not zh_focus._covers(second, visible)
        and sum(zh_focus._covers(w, visible) for w in words[2:]) < 2
    ):
        return False
    # Two named subjects that share the same suffix are not interchangeable.
    if (
        len(second) >= 4
        and second[-2:] == first[-2:]
        and first != second
        and not zh_focus._covers(second, visible)
    ):
        return False
    # When the book name is the second part of a single compound, the
    # preceding modifier doesn't count as an independent task either.
    role = _role_prefix(query, words, domain)
    offset = 2 if role or (second == domain and first + second in query) else 1
    if offset == 2 and not role and zh_focus._importance(first) >= 2 and first not in visible:
        return False
    if not (set(tokens(first)) & set(tokens(domain)) or offset == 2):
        return True
    details = [w for w in words[offset:] if w not in domain]
    # Tokens spanning a possessive boundary and the second half of a
    # yes/no question are not corroboration of an independent detail.
    concrete = [
        w
        for w in details
        if not w.startswith("的") and not (w.startswith("不") and w[1:] + w in query)
    ]
    if concrete:
        details = concrete
    # An attribute like "order" can apply to many different procedures in
    # one book. It cannot stand in for the object or action it qualifies.
    concrete = [w for w in details if not zh_focus._DIMENSION.fullmatch(w)]
    if concrete:
        details = concrete
    return (
        not details
        or any(zh_focus._covers(w, visible) for w in details)
        or any(
            len(w) > 2
            and w[0] in "放装加用配"
            and w[1:] in visible
            and re.search(r"(?:需不需要|要不要|可不可以|能不能|是否需要)" + re.escape(w), query)
            for w in details
        )
        or (
            "还是" in query
            and any(len(w) > 2 and w[0] in "看选用查按" and w[1:] in visible for w in details)
        )
        or zh_focus.provides(query, heading, excerpt, keys=words)
    )


def _title_compound(word: str, heading: str) -> str:
    """Discount a cross-word pair only when the heading identifies the subject."""
    if (
        len(word) >= 3
        and word[0] in "学练教弹跳打玩"
        and heading.startswith(word[1:] + " · ")
        and word not in heading
    ):
        # The opening activity verb is redundant when the rest exactly
        # names the handbook. The caller still checks a separate detail.
        return word[:2]
    if len(word) < 4 or word in heading or word.isascii():
        return ""
    for i in range(2, len(word) - 1):
        if word[:i] in heading and word[i:] in heading and word[:i] != word[i:]:
            return word[i - 1 : i + 1]
    return ""


_INTERVAL = re.compile(r"(?:几天|几周|几个月|多长时间|多久).{0,5}一次")
_SIZE = re.compile(r"多大(?:才|最|比较|更)?(?:合适|适合|好)?[呢?？ ]*$|多大(?:的)?尺寸")
_SIZING = re.compile(r"尺寸|大小|空间|宽度|长度|直径|厘米|公分|毫米|[0-9]\s*(?:米|cm|mm)")
_MATERIAL = re.compile(r"材质|什么材料|哪种材料")
_REMEDY = re.compile(r"怎么办|如何处理|怎么处理|清除|去除|补救|清理|修复")


def _problem_stem(query: str, words: tuple[str, ...], heading: str, body: str) -> str:
    """A change of state can be expressed with different noun compounds.

    A repeated noun in a repair chapter can resolve the verb ending in
    that noun. Never apply this to a definition, a preventative measure
    or a different product. No single character enters the FTS query.
    """
    if len(words) != 2 or len(words[1]) != 2 or len(body) > 150:
        return ""
    subject, change = words
    if (
        subject not in heading
        or subject not in body
        or change in heading + body
        or change[-1] in subject
        or not re.search(re.escape(change) + r"(?:了|后|以后)(?:该|要|应该)?(?:怎么|如何)", query)
    ):
        return ""
    chapter = heading.partition(" · ")[2]
    stem = change[-1]
    if stem not in chapter or not _REMEDY.search(chapter) or body.count(stem) < 2:
        return ""
    from . import zh_terms

    frequency, pos = zh_terms._entry(stem)
    if pos == "n" and 0 < frequency <= 2000 and zh_terms._entry(change)[1] in {"a", "v"}:
        return change
    return ""


def _chapter_alias(query: str, words: tuple[str, ...], heading: str, body: str) -> str:
    """Resolve a noun suffix only in a short chapter on the requested attribute.

    A stem must recur both in a compound heading and in the body. An isolated
    character is never a lookup term and the excerpt is always left intact.
    """
    if "怎么" in query or "如何" in query:
        if change := _problem_stem(query, words, heading, body):
            return change
    if len(words) < 2 or len(body) > 150 or len(words[1]) != 2 or not words[1].endswith("子"):
        return ""
    domain, sep, chapter = heading.partition(" · ")
    noun = words[1]
    if not sep or domain != words[0] or noun in heading or noun[0] not in chapter:
        return ""
    if not (
        (_SIZE.search(query) and "多大" in chapter and _SIZING.search(body))
        or (_MATERIAL.search(query) and _MATERIAL.search(chapter))
    ):
        return ""
    from . import zh_terms

    base, pos = zh_terms._entry(noun[0])
    if not pos.startswith("n") or base < 2 * zh_terms._entry(noun)[0] or body.count(noun[0]) < 2:
        return ""
    if zh_focus._missing_counts(query, body):
        return ""
    return noun


def _requested_field(query: str, heading: str, excerpt: str) -> int:
    """Check the visible answer, including the requested unit, before title boosts."""
    text = excerpt[:150]
    if operation := _optional_action(query):
        if operation not in text:
            return -1
        if operation in heading:
            return 1
    if (_DURATION.search(query) or _INTERVAL.search(query)) and not zh_focus._PERIOD.search(text):
        return -1
    if req := zh_focus._COUNTER_REQUEST.search(query):
        if not re.search(r"[0-9一二三四五六七八九十两百千]\s*" + req["counter"], text):
            return -1
    if "分" in query and _GAME_POINTS.search(query):
        if not re.search(r"\d\s*分(?!钟|米|贝|之)", text):
            return -1
        if pair := _SCORE_PAIR.search(query):
            a, b = pair.groups()
            score = rf"{a}\s*(?:比|[-:：])\s*{b}(?!\d)"
            if a == b:
                score += rf"|{a}\s*平"
            if not re.search(rf"(?<!\d)(?:{score})", text):
                return -1
        elif even := re.search(r"(?<!\d)(\d{1,3})平", query):
            if not re.search(rf"(?<!\d){even[1]}\s*平", text):
                return -1
        if not re.search(
            r"(?:每局|一局|单局)(?:先到|打到|为|采用)?\s*\d+\s*分|"
            r"\d+\s*分[^，。；]{0,6}(?:胜|赢|结束|封顶)|(?:胜|赢|结束|封顶)[^，。；]{0,6}\d+\s*分",
            text,
        ):
            return -1
        return 1
    if zh_focus.measurement_tail(query):
        return 1 if zh_focus.measurement_shown(query, heading, text) else -1
    if _SIZE.search(query) and "多大" in heading and _SIZING.search(text):
        return 1
    if _MATERIAL.search(query) and _MATERIAL.search(heading):
        return 1
    return 0


_FOOD_REQUEST = re.compile(r"(?:平时|一般|通常)?(?:吃|喂)(?:什么|哪些食物)(?:好|合适)?[呢吗?？ ]*")
_FOOD_REPLY = re.compile(r"以[^，。；？]{1,14}为(?:主)?食|主食(?:为|是|可选)[^，。？]{2,}")
_RECOMMENDS = re.compile(
    r"可[用以选把将]|不宜|不得|不[要能可]|无[须需]|别[把放用让拿]|建议|更适合|应该|需要|要配|"
    r"避[免开]|严禁|例如|比如|[，。](?:可|应|宜|先|把|将)[一-鿿]"
)


def _implicit_field(query: str, domain: str, chapter: str, text: str) -> bool:
    """Recover one bare verb lost to bigram tokenization, only with a visible value."""
    if not domain or len(text) > 150:
        return False
    # An action at each edge can vanish from a bigram query. Require
    # both verbs around the same named object and a result complement
    # in the body so an incidental noun beginning with the verb won't do.
    if not query.startswith(domain):
        if len(domain) < 2 or not query[1:].startswith(domain):
            return False
        from . import zh_terms

        verb = zh_focus.short_action(query)
        return bool(
            verb
            and zh_terms._entry(query[0])[1].startswith("v")
            and re.fullmatch(
                r"(?:要|应当|应该)?(?:怎么|怎样|如何).(?:好|呢)?[？?]?", query[1 + len(domain) :]
            )
            and re.search(
                re.escape(query[0] + domain)
                + r"[^。；！？\n]{0,45}"
                + verb
                + r"[起住开下上出进入到好平稳紧直齐正]",
                text,
            )
        )
    return bool(
        _FOOD_REQUEST.fullmatch(query[len(domain) :])
        and re.search("主食|食物|饲料|喂食|饮食", chapter)
        and _FOOD_REPLY.search(text)
    )


def _chapter_fact(query: str, words: tuple[str, ...], title: str, text: str) -> bool:
    """Match short factual replies that have no numbered steps.

    Only complete, single-topic sections qualify. Require evidence from the
    body in addition to the subject in the heading. Keep long, conditional
    questions on the usual passage checks.
    """
    domain, sep, chapter = title.casefold().partition(" · ")
    if not (domain and sep and chapter and words) or len(text) > 150:
        return False
    if len(query) > 24 or re.search(r"[，,；;。]|还是|为什么|为啥|怎么办|除非|如果", query):
        return False
    subject = domain if domain in query else words[0]
    if len(subject) < 2 or subject not in title or subject not in query:
        return False
    if "？" in text or "?" in text or not zh_focus.directed(query, text):
        return False
    if _implicit_field(query, domain, chapter, text):
        return True
    plan = zh_qualifiers._plan(query)
    if plan.quantities or plan.negatives or zh_focus._missing_counts(query, text):
        return False
    if _requested_field(query, title, text) < 0:
        return False
    alias = _chapter_alias(query, words, title, text)
    details = [w for w in words if w not in subject]
    # Attribute names are usually in the heading, with the actual alternatives
    # in the body. Bind an explicit choice to the noun, not just the section.
    if (
        alias
        and _MATERIAL.search(query)
        and _MATERIAL.search(chapter)
        and all(w == alias or _MATERIAL.fullmatch(w) for w in details)
    ):
        return bool(
            re.search(r"(?:可用|选用|建议用|可选)[^，。；]{2,9}" + re.escape(alias[0]), text)
        )
    if not details or any(w not in text and w != alias for w in details):
        return False
    if plan.definition or zh_qualifiers.asks_definition(query):
        term = details[-1]
        return bool(re.search(r"(?:称为|叫作?|即)" + re.escape(term) + r"[，。；、]", text))
    if req := zh_focus._COUNTER_REQUEST.search(query):
        noun = details[-1]
        return bool(
            re.search(
                r"(?:\d+|[一二三四五六七八九十两]+)\s*"
                + req["counter"]
                + r"[^，。；]{0,4}"
                + re.escape(noun),
                text,
            )
        )
    if plan.wanted or re.search(r"多少|多久|何时|什么时候|多长", query):
        return False
    if _SIZE.search(query):
        return bool(_SIZING.search(text) and re.search("判断|根据|取决于|厘米|毫米|公分", text))
    if not re.search(r"能否|能不能|可不可以|要不要|吗|好吗|什么|怎么选|合适", query):
        return False
    return any(
        _RECOMMENDS.search(part) and any(w in part for w in details if w != alias)
        for part in re.split("[。；]", text)
    )


# Property names in a question often appear only as observations in a
# field guide. Use these as local evidence requirements, never as answers
# or search rewrites. In particular, naming a method does not endorse it.
_CARE_FIELDS = tuple(
    (re.compile(ask), re.compile(evidence))
    for ask, evidence in (
        (
            r"光照|日照|晒太阳|喜阴|喜光|喜阳|阳光|阴凉|耐阴|遮阴",
            r"阳光|日光|(?:散射|直射|充足|明亮|耐|喜|弱|强|全日)光|日照|光线|遮[荫阴]|半[荫阴]|光照|[喜耐]阴|阴凉",
        ),
        (
            r"土壤|盆土|用土|配土|什么土|基质|介质",
            r"土壤|盆土|[泥壤沙砂腐黏粘炭田园质叶]土|培[育养]土|介质|基质|水苔|蛭石",
        ),
        (
            r"浇水|淋水|怎么浇|如何浇|水分|补水|给水|浇灌",
            r"浇(?:透|灌|足|湿|水)|淋水|灌水|洒水|水分|给水|补水|水量|[保维]持.{0,10}[干湿]",
        ),
        (r"施肥|肥料|追肥|什么肥|用肥", r"肥料|[基底追施液氮磷钾]肥|有机肥|施用.{0,12}肥|肥分"),
        (r"修剪|剪枝|整枝|修枝", r"修剪|剪[枝短掉除去]|[疏整修]枝"),
        (r"打顶|摘心", r"打顶|摘心|摘除顶芽"),
        (r"扦插|插枝|枝插", r"扦插|插枝|枝插|插穗|插条"),
        (r"换盆|翻盆", r"换盆|翻盆|更换.{0,5}盆"),
        (r"开花|花期", r"开花|花期|花芽|花苞|花蕾|花朵"),
        (r"水培|水养", r"水培|水养|水耕"),
    )
)
_SEASON = re.compile(r"什么时候|何时|什么季节|几月|哪个月")
_CALENDAR = re.compile(
    r"(?:[春夏秋冬][季天末初]|[春夏秋冬]季?播|[春夏秋冬][到至秋冬春夏]|[一二三四五六七八九十0-9]月|花后|开花前|发芽[前后]|定植后|生长[期季]|休眠期)"
)
_CARE_GENERIC = re.compile(r"养护|栽培|种植|养殖|怎么养|如何养|适合|种植方法|生长")


def _care_properties(detail: str) -> list[re.Pattern[str]]:
    return [rx for ask, rx in _CARE_FIELDS if ask.search(detail)]


def _field_window(query: str, title: str, body: str) -> tuple[float, str]:
    """Select a contiguous answer within one named field of a subject record."""
    names = title.partition(" · ")[0].split("、")
    subject = max((n for n in names if len(n) >= 2 and n in query), default="", key=len)
    if not subject:
        return 0.0, ""
    constraints = zh_qualifiers._plan(query).negatives
    detail = query.replace(subject, " ")
    fields = _care_properties(detail)
    keys = {
        word
        for word in zh_focus.words(detail)
        if not _CARE_GENERIC.fullmatch(word) and not _care_properties(word)
    }
    if _SEASON.search(detail):
        fields.append(_CALENDAR)
    measure = zh_focus.measure_for(detail)
    # A numerical value with its unit can answer a measurement request even
    # where the literal name of the dimension is absent.
    if measure:
        keys -= {"温度", "长度", "宽度", "直径", "高度", "时长", "时间", "重量"}
    best = (0.0, "")
    for part in body.splitlines():
        label, sep, paragraph = part.partition("：")
        if not sep or len(label) > 12 or not paragraph:
            continue
        prefix = label + sep
        head = {k for k in keys if k in label}
        starts = [0] + [m.end() for m in _BOUNDARY.finditer(paragraph)]
        for pos in starts:
            tail = paragraph[pos:]
            if len(tail) < 7:
                continue
            view = tail[: 150 - len(prefix) - int(bool(pos))]
            first = _BOUNDARY.split(view, maxsplit=1)[0]
            hits = head | {k for k in keys if zh_focus._covers(k, view)}
            measured = bool(measure and measure.search(view))
            if any(not rx.search(view) for rx in fields):
                continue
            if (
                not hits
                and not measured
                and not fields
                and (keys or measure or not _CARE_GENERIC.search(detail))
            ):
                continue
            if (keys and not hits and not fields) or (measure and not measured):
                continue
            if not zh_focus.directed(query, view) or any(
                not rx.search(view) for _, rx in constraints
            ):
                continue
            score = (
                10
                + len(subject) * 3
                + len(head) * 12
                + 9 * len(hits)
                - 8 * len(keys - hits)
                + 8 * sum(k in first for k in hits - head)
                + 7 * bool(measure and measure.search(first))
                + 11 * len(fields)
                + 10 * sum(bool(rx.search(first)) for rx in fields)
                + (5 if not pos else -0.01 * pos)
            )
            if score <= best[0]:
                continue
            end = max((p for p in starts if pos < p <= pos + 210 - len(prefix)), default=pos)
            sample = paragraph[pos:end] if end - pos >= len(view) else tail[: 210 - len(prefix)]
            best = (score, prefix + ("…" if pos else "") + sample)
    return best


def _clause_hits(
    query: str,
    db: sqlite3.Connection,
    present: set[tuple[str, str]] | None = None,
    *,
    pool: dict[int, _Row] | None = None,
    scanned: set[int] | None = None,
) -> list[tuple[float, tuple[str, str, str, str, str, int]]]:
    """Bounded second pass for a specific object in a long free-form question."""
    if not (plan := zh_intent.analyze(query)) or "婴儿" in query:
        return []

    def phrase(key: str) -> str:
        # Construct only from the same alphanumeric or CJK tokens as the index.
        parts = tokens(key)
        return "(" + " AND ".join(f'"{token}"' for token in parts) + ")" if parts else ""

    if pool:
        if not any(not any(t in w for w in plan.subjects) for t in plan.ranked):
            return []
        ids = [(key,) for key in pool]
    else:
        head = [p for t in plan.subjects if (p := phrase(t))]
        rest = [
            p for t in plan.ranked if not any(t in w for w in plan.subjects) and (p := phrase(t))
        ]
        if not head or not rest:
            return []
        match = "(" + " OR ".join(head) + ") AND (" + " OR ".join(rest) + ")"
        ids = db.execute(
            "SELECT rowid FROM passages WHERE passages MATCH ? ORDER BY bm25(passages,5,1),rowid LIMIT 12",
            (match,),
        ).fetchall()
    ready = []
    for rank, (docid,) in enumerate(ids):
        if pool:
            title, url, source, licence, body, _ = pool[docid]
            full = (title + "\n" + body).casefold()
            if not any(t in full for t in plan.subjects):
                continue
        else:
            title, url, source, licence, blob = db.execute(
                "SELECT title,url,source,license,body FROM manuals WHERE rowid=?", (docid,)
            ).fetchone()
        if present and (title, url) in present:
            continue
        if source.startswith(_PRODUCT_CREDIT) or source in {
            "农业部农业知识入口网",
            "tldr-pages 中文命令手册",
        }:
            continue
        heading = title.casefold()
        domain, sep, chapter = heading.partition(" · ")
        if (
            sep
            and (name := re.match(r"^[a-z][a-z0-9]+", domain))
            and name[0] not in query.casefold()
        ):
            continue
        if not any(t in heading for t in plan.ranked) or not _matches_age(query, heading):
            continue
        if zh_focus.opposite(query, heading):
            continue
        if not pool:
            body = zlib.decompress(blob).decode()
        lower = body.casefold()
        detail = [t for t in plan.ranked if t not in domain and t in lower]
        if not detail:
            continue
        # Rerun the expensive clause scanner only on promising chapters.
        # Prioritize what was asked for within the body; a handbook name
        # shared by all its chapters contributes nothing here.
        potential = (
            len(detail)
            + 2 * sum(t in plan.requested for t in detail)
            + sum(t in chapter for t in detail)
        )
        ready.append((potential, rank, docid, title, url, source, licence, body, heading))
    results = []
    for _, rank, docid, title, url, source, licence, body, heading in sorted(
        ready, key=lambda r: -r[0]
    )[:4]:
        # A narrower FTS pass can select some of the same manuals again.
        # These rows have already been checked for this exact intent.
        if scanned is not None:
            if docid in scanned:
                continue
            scanned.add(docid)
        domain = heading.partition(" · ")[0]
        value, excerpt = zh_intent.window(plan, title, body)
        if not excerpt:
            continue
        if "【型号 " in title and not _applies(query, title, excerpt, _words(query)):
            continue
        visible = excerpt[:150].casefold()
        if (
            _child_activity(query) or (_age_query(query) and zh_focus._age_months(query))
        ) and not _age_context(query, heading, visible):
            continue
        if not any(t in visible for t in plan.ranked if t not in domain):
            continue
        if not zh_focus.directed(query, heading + "\n" + visible):
            continue
        if _requested_field(query, heading, excerpt) < 0:
            continue
        if not _addresses_task(query, _words(query), heading, excerpt):
            continue
        score = (
            value
            + 5 * sum(t in heading for t in plan.ranked)
            + 4 * (domain in query.casefold())
            + 10 * any(t in heading and t in visible for t in plan.requested)
            - rank * 0.65
        )
        results.append((score, (title, url, source, licence, excerpt, len(body))))
    return results


_Row = tuple[str, str, str, str, str, int]


def _enough(query: str, words: tuple[str, ...], row: _Row) -> bool:
    title, _, _, _, text, _ = row
    if zh_concepts.qualifiers(query, title, text) != 1 or zh_concepts.exclusion(query, text) != 1:
        return False
    return zh_focus.provides(query, title, text[:150], keys=words)


def _pointer_weight(query, heading, text, support, spellings, age, words):
    """Confirm identity again on the source, never on generated questions."""
    scope, task, substance, detail, overlap, extra, equivalents = support
    if spellings and scope and (task or substance) and overlap >= 0.5:
        return 32 + 4 * min(4, detail) + 5 * overlap
    if (
        age
        and (interval := zh_focus._age_months(heading))
        and (interval[0] <= age[0] <= age[1] <= interval[1])
    ):
        # An age by itself means nothing. Require a named subject or an
        # activity grounded in both the title and the original passage.
        if detail >= 2 and substance >= 1 and extra >= 2:
            return 26 + 4 * detail
        if overlap >= 0.6 and any(
            any(v in query for v in group)
            and any(v in heading for v in group)
            and any(v in text for v in group)
            for group in zh_concepts._ACTIONS
        ):
            return 25 + 5 * overlap
    # An interrogative about a short action needs a separately established
    # subject. Check the verb against the source again, even for a hit on
    # an unrelated posting on the same paragraph.
    if not any(
        len(w) >= 2 and not w.isascii() and w in heading and zh_concepts._strength(w) >= 0.65
        for w in words
    ):
        return 0.0
    chapter = heading.split(" · ")[-1]
    if overlap >= 0.60 and scope >= 0.7:
        # A repeated predicate does not replace a missing object. In
        # particular, keep a compound noun next to the action distinct
        # from the broader subject that the book covers.
        shown = heading + "\n" + text
        if any(
            w not in shown
            and not any(c in shown for c in w)
            and zh_concepts.zh_terms._entry(w)[1].startswith("n")
            for w in words
        ):
            return 0.0
        if equivalents and (overlap < 0.64 or not (extra >= 2 or detail >= 1.15)):
            return 0.0
        if (
            not equivalents
            and not _addresses_task(query, words, heading, text)
            and (overlap < 0.80 or detail < 1.1 and extra > 1.5)
        ):
            return 0.0
        for v in zh_reverse.verbs(query):
            if v in heading.partition(" · ")[0] and not detail:
                continue
            if (
                (v in chapter and (v in text or overlap >= 0.75))
                or text.count(v) >= 2
                or (v in text and (extra >= 1.5 or detail >= 1.3))
            ):
                return 23 + 5 * overlap + min(extra, 5)
        if equivalents and extra >= 1.5 and (detail or overlap >= 0.76):
            return 22 + 6 * overlap + min(extra, 5)
    return 0.0


def _reconsider(
    query: str,
    words: tuple[str, ...],
    pool: list[tuple[int, _Row]],
    matches: list[tuple[float, _Row]],
    *,
    counted: bool,
    tools: set[str],
    age: tuple[int, int] | None,
    pointers: dict[int, tuple[int, int]],
) -> None:
    """Re-evaluate near misses in the original shortlist before another read.

    Qualification is on the actual display passage. Overlapping bigrams,
    position and term recall are *ranking* features here. They cannot
    override an explicit constraint or turn a partial answer into a fact.
    """
    if len(words) < 2:
        return
    known = {(row[0], row[1]) for _, row in matches}
    for rank, (title, url, source, licence, body, _) in pool:
        if (title, url) in known:
            continue
        heading = title.casefold()
        domain, sep, chapter = heading.partition(" · ")
        if (
            sep
            and (name := re.match(r"^[a-z][a-z0-9]+", domain))
            and name[0] not in query.casefold()
        ):
            continue
        if not _matches_age(query, heading) or zh_focus.opposite(query, heading):
            continue
        span = pointers.get(rank)
        excerpt = zh_concepts.shortlist_window(query, title, body, words)
        if span and len(body) > 150 and span[1] <= len(body):
            located = " ".join(body[span[0] : span[1]].split())
            if zh_focus.provides(query, title, located[:150], keys=words) and not zh_focus.provides(
                query, title, excerpt[:150], keys=words
            ):
                excerpt = located
        excerpt = zh_concepts.direct_window(query, title, body, excerpt, words)
        if span and len(body) > 150:
            excerpt = zh_concepts.outcome_window(query, body, zh_reverse.verbs(query), excerpt)
        text = excerpt[:150]
        if not text or not (support := zh_concepts.agreement(query, words, title, text)):
            continue
        spellings = zh_reverse.aliases(query, title) if span and tools else set()
        value = zh_concepts.rescue_weight(support)
        referral = (
            _pointer_weight(query, heading, text, support, spellings, age, words) if span else 0
        )
        if (not value or support[3] < 1.5) and zh_concepts.phrase_bridge(
            query, heading, text, support
        ):
            referral = max(referral, 23.0 + 6 * support[4])
        value = max(value, referral)
        if not value:
            continue
        visible = heading + "\n" + text.casefold()
        if tools and not tools.issubset(
            {*_TOKENS.findall(visible), _compact_model(heading), *spellings}
        ):
            continue
        if not _applies(query, title, text, words):
            continue
        if (age or _child_activity(query)) and not _age_context(query, heading, text, words):
            continue
        if counted and zh_focus._missing_counts(query, visible):
            continue
        if _requested_field(query, heading, text) < 0:
            continue
        if re.search(r"(几|多少)个", query) and not re.search(
            r"[一二两三四五六七八九十\d]\s*个(?!月)", text
        ):
            continue
        if zh_concepts.exclusion(query, visible) != 1:
            continue
        if not zh_focus.directed(query, visible) or not zh_focus.capacity_matches(query, text):
            continue
        if any(
            stem in visible and not negative.search(visible)
            for stem, negative in zh_qualifiers._plan(query).negatives
        ):
            continue
        if (plan := zh_intent.analyze(query)) and not plan.compatible(visible):
            continue
        if zh_concepts.distinct_name(
            query, heading, text, words
        ) or zh_concepts.incompatible_subject(query, heading, text, words):
            continue
        if _chapter_fit(query, words, domain, chapter, text) is None:
            continue
        if (
            not referral
            and not _addresses_task(query, words, heading, text)
            and support[3] < 1.5
            and not (support[4] >= 0.70 and support[5] >= 2.75)
        ):
            continue
        if zh_concepts.qualifiers(query, title, text) < 1 and support[3] < 1.5:
            continue
        row = (title, url, source, licence, excerpt, len(body))
        score = value - rank * 0.65 + 20 * _enough(query, words, row)
        matches.append((score, row))


@lru_cache(maxsize=16)
def _lookup(query: str, path: Path) -> tuple[tuple[str, str, str, str, str, int], ...]:
    # The cache stores immutable hits, never search ranks or mutable trace data.
    import sqlite3
    from contextlib import closing

    query = zh_concepts.focus(query)
    words = _words(query)
    if not words:
        return ()
    terms = set(tokens(" ".join(words)))
    tail = query.removesuffix("\n").rstrip("？?。")
    core = {
        t
        for word in words
        if not tail.endswith(("怎么" + word, "如何" + word, "怎样" + word))
        for t in tokens(word)
    }
    age = zh_focus._age_months(query) if _age_query(query) else None
    extensions = _extended_terms(query, words)
    short = zh_focus.short_action(query)
    comparison = re.search(r"([看选用查按])([一-鿿]{1,5})还是\1([一-鿿]{1,5})[呢吗?？ ]*$", query)
    operations = zh_focus.operation_names(query)
    tools = {w for w in terms if w.isascii()}
    counted = _LEADING_COUNT.match(query)
    if not terms:
        return ()
    match = " OR ".join(f'"{word}"' for word in sorted((terms | set(operations)) - tools))
    # Segmentation drops interrogative attributes. A named chapter on that
    # attribute can otherwise fall outside the shortlist even on an exact hit.
    if match and _SIZE.search(query):
        match = f'({match}) OR ("{words[0][:2]}" AND title:("多大" OR "尺寸" OR "大小"))'
    if tools:
        required = " AND ".join(f'"{word}"' for word in sorted(tools))
        match = f"({required}) AND ({match})" if match else required

    def hits(text: str) -> set[str]:
        present = {w for w in terms if w in text or w == alias}
        if tools and (compact := _compact_model(text)) in tools:
            present.add(compact)
        if operations and operations[0] in terms and any(w in text for w in operations):
            present.add(operations[0])
        return present

    matches = []  # type: list[tuple[float, tuple[str, str, str, str, str, int]]]
    exact_title = False
    pool: list[tuple[int, _Row]] = []
    previous = {}
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        # Do not deserialize any book until FTS has selected a bounded shortlist.
        lexical = db.execute(
            "SELECT rowid FROM passages WHERE passages MATCH ? "
            "ORDER BY bm25(passages, 5.0, 1.0), rowid LIMIT 16",
            (match,),
        ).fetchall()
        # Keep the first twelve lexical hits even if expansion is noisy.
        # Expansion is never allowed to increase the deserialization cap.
        reverse = zh_reverse.locate(db, query, terms, direct=False)
        ids = lexical
        pointers = {}
        if reverse:
            ids = list(dict.fromkeys([*lexical[:12], *((k,) for k in reverse), *lexical[12:]]))[:16]
            pointers = {i: reverse[v] for i, (v,) in enumerate(ids) if v in reverse}
        # Unknown head nouns often attach to a broad modifier. Require the
        # rarer end if both ends exist, one is much more specific and the
        # full compound isn't attested. Count only this tiny FTS shortlist.
        distinctive: set[str] = set()
        for term in words:
            if len(term) < 4 or term.isascii() or len(ids) < 3:
                continue
            frequencies = []
            for part in (term[:2], term[-2:]):
                frequency = db.execute(
                    "SELECT count(*) FROM (SELECT 1 FROM passages WHERE passages MATCH ? LIMIT 64)",
                    (f'"{part}"',),
                ).fetchone()[0]
                frequencies.append((frequency, part))
            (rare, noun), (common, _) = sorted(frequencies)
            if rare and common >= 4 * rare:
                distinctive.add(noun)
        selected = (
            {
                docid: row
                for docid, *row in db.execute(
                    "SELECT rowid,title,url,source,license,body FROM manuals WHERE rowid IN ("
                    + ",".join("?" * len(ids))
                    + ")",
                    tuple(v[0] for v in ids),
                )
            }
            if ids
            else {}
        )
        for rank, (docid,) in enumerate(ids):
            title, url, source, licence, blob = selected[docid]
            product = source.startswith(_PRODUCT_CREDIT)
            # Infant queries may only reach reviewed guides. A specific
            # developmental activity also needs a labelled, matching age.
            if (
                "婴儿" in query
                and not product
                and not (
                    licence == "原撰事实摘要"
                    and (
                        title.startswith("婴儿用品 · ")
                        or (
                            age
                            and _LEARNING.search(query)
                            and title.startswith("亲子")
                            and zh_focus._age_months(title)
                            and _matches_age(query, title)
                        )
                    )
                )
            ):
                continue
            body = zlib.decompress(blob).decode()
            if source == "农业部农业知识入口网":
                value, excerpt = _field_window(query, title, body)
                if age and not _age_context(query, title, excerpt, words):
                    continue
                if excerpt and not exact_title:
                    matches.append(
                        (value - rank * 0.65, (title, url, source, licence, excerpt, len(body)))
                    )
                continue
            heading = title.casefold()
            previous[docid] = (title, url, source, licence, body, len(body))
            full = heading + "\n" + body.casefold()
            alias = _chapter_alias(query, words, heading, body) if not product else ""
            matched = hits(full)
            titled = hits(heading)
            if (
                not product
                and source != "tldr-pages 中文命令手册"
                and (
                    titled
                    or rank < 3
                    or (rank < 6 and len(matched) >= 2)
                    or (rank in pointers and matched)
                )
            ):
                pool.append((rank, (title, url, source, licence, body, len(body))))
            join = (
                _title_compound(words[0], heading)
                if len(words) > 1 and any(w in full for w in words[1:])
                else ""
            )
            effective = terms - {join} if join and join not in matched else terms
            if not matched or len(matched) / len(effective) < (0.5 if len(titled) >= 2 else 0.6):
                continue
            # Reject accidental mentions of a single action in an unrelated
            # domain. Permit a match wholly inside the text of a manual.
            # A manual without a matching heading must identify the subject
            # in its own body. Two common verbs are not sufficient.
            if not titled and (
                len(matched) < 2 or not core.issubset(matched) or not any(w in full for w in words)
            ):
                continue
            if len(matched) == 1 and (len(terms) > 1 or words[0] not in heading):
                continue
            if product:
                # A washing instruction, for example, may not cover drying.
                action = re.search(
                    r"(?:怎么|怎样|如何)(?:正确|才能)?([一-鿿]{2})[好呢吗?？ ]*$", query
                )
                if (
                    action
                    and action[1] not in full
                    and not any(word in full for word in zh_focus.operation_names(query))
                    and not zh_focus.provides(query, title, body, keys=words)
                ):
                    continue
                if not zh_focus.directed(query, full) or not distinctive.issubset(matched):
                    continue
                excerpt = body
                value = zh_focus._grade(query, excerpt, first=excerpt)
            elif (
                licence in {"MIT", "原撰事实摘要"}
                or source.startswith(("Stack Exchange · ", *_READING_CREDIT))
                or source in {"Wikibooks 贡献者", "盧家宏《吉他之鑰》"}
            ):
                domain, _, chapter = heading.partition(" · ")
                # A corpus growing past a frequency cutoff must not turn
                # a boundary bigram into a required noun. Discount only
                # the join already proved by the title, or a rule scope
                # proved by both source and chapter.
                missing = distinctive - matched
                if join and join == words[0][:2] and words[0][1:] == domain:
                    missing.discard(join)
                if missing == {"比赛"} and _has_rule_scope(query, words, domain, chapter, source):
                    missing.clear()
                if missing or not _matches_age(query, heading):
                    continue
                target = terms - set(tokens(domain)) if chapter else terms
                if not target and _implicit_field(query, domain, chapter, body):
                    target = terms
                if (
                    operations
                    and not any(w in full for w in operations)
                    and not zh_focus.provides(query, title, body, keys=words)
                ):
                    continue
                if age and zh_focus._age_months(heading):
                    # A requested age can be the discriminator within a named handbook.
                    if not target and domain in query:
                        target = terms
                if not target.intersection(matched) or zh_focus.opposite(query, heading):
                    continue
                if len(body) <= 150:
                    excerpt = " ".join(body.split())
                    value = zh_focus._grade(query, excerpt, first=excerpt)
                else:
                    value, excerpt = zh_focus.window(
                        query, title, body, topic=domain, budget=45 if short else 7
                    )
                    excerpt = zh_concepts.direct_window(query, title, body, excerpt, words)
                evidence = heading + "\n" + excerpt[:150].casefold()
                if not alias and not _addresses_task(query, words, heading, excerpt):
                    continue
                if not zh_focus.directed(query, evidence) or not hits(evidence).intersection(
                    target
                ):
                    continue
                if (central := (target & core)) and not central & matched:
                    continue
                chapter_fit = _chapter_fit(query, words, domain, chapter, excerpt)
                if chapter_fit is None:
                    continue
                value = (
                    min(22, value)
                    + chapter_fit
                    + 10 * zh_focus.provides(query, title, excerpt, keys=words)
                    + 11 * len(target & core & titled)
                    + 3 * len(target & titled)
                    + (4 if "新手" in query and re.search("新手|入门|初学|第一次", evidence) else 0)
                )
                if chapter and domain in query and not domain.isascii():
                    # Score independent details instead of letting a four-
                    # character heading outvote a different requested field.
                    # Preserve a strong preference for the operation in
                    # “domain + operation + A or B”, not just the last option.
                    field = query.partition(domain)[2]
                    if "还是" in field:
                        field = field.partition("还是")[0]
                    for w in words:
                        if w in domain or w not in field:
                            continue
                        if w in chapter:
                            value -= 12 * max(0, len(w) - 2)
                        if w in excerpt:
                            value += 8
                            if field.startswith(w) and "还是" in query:
                                value += 21
                            if re.match(
                                r"(?:落|放|设|放置)?在?(?:哪|什么位置)", field.partition(w)[2]
                            ):
                                value += 24
            else:
                value, excerpt = _window(query, title, body, matched)
                excerpt = zh_concepts.direct_window(query, title, body, excerpt, words)
            visible = heading + "\n" + excerpt[:150].casefold()
            if not _applies(query, title, excerpt, words):
                continue
            if (age or _child_activity(query)) and not _age_context(query, heading, excerpt, words):
                continue
            if counted and zh_focus._missing_counts(query, visible):
                continue
            field_match = _requested_field(query, heading, excerpt)
            if field_match < 0:
                continue
            if (plan := zh_intent.analyze(query)) and not plan.compatible(visible):
                continue
            if (
                not alias
                and len(words) > 1
                and words[0] in heading
                and (product or " · " in heading)
            ):
                # A compound domain alone can exceed the bigram threshold.
                # Require some *other* specific concept in the visible passage,
                # allowing cross-word segmentation or an equivalent operation.
                rest = set(tokens(" ".join(words[1:]))) - set(tokens(words[0]))
                if (
                    rest
                    and not any(w in visible for w in words[1:])
                    and len(hits(visible) & rest) < 2
                    and not (short and excerpt[:150].count(short) >= 2)
                    and not (comparison and comparison[2] in visible and comparison[3] in visible)
                    and not zh_focus.provides(query, title, excerpt, keys=words)
                ):
                    continue
            # A mention of an explicitly excluded material or tool must not
            # rescue a weak match through high token overlap.
            if any(
                stem in visible and not negative.search(visible)
                for stem, negative in zh_qualifiers._plan(query).negatives
            ):
                continue
            if not zh_focus.capacity_matches(query, excerpt[:150]):
                continue
            if not excerpt or (len(hits(visible).intersection(effective)) < len(effective) * 0.5):
                continue
            if tools and not tools.issubset({*_TOKENS.findall(visible), _compact_model(heading)}):
                continue
            if not any(w in visible for w in words):
                continue
            if (
                words[0] not in visible
                and not join
                and not _context_hit(query, words, heading, excerpt[:150].casefold(), source=source)
                and (
                    len(titled) < 2
                    or words[0]
                    not in {"查看", "显示", "找到", "获取", "使用", "实现", "设置", "操作"}
                )
            ):
                continue
            if terms - tools and not any(w in visible for w in terms - tools):
                continue
            # A whole named subject in the title outranks a different subject
            # that happens to mention the same components in separate places.
            exact = len(terms) > 1 and all(w in heading or w == alias for w in words)
            value += 26 * field_match
            if exact:
                exact_title = True
                value += 35
            if age and (scope := zh_focus._age_months(heading)):
                if not _matches_age(query, heading):
                    continue
                value += 18 + (6 if scope[0] == age[0] else 0)
            if extensions and any(extra in heading.partition(" · ")[2] for extra in extensions):
                value += 9
            value += len(titled) * 5 + 3 * sum(w.casefold() in visible for w in words) - rank * 0.65
            matches.append((value, (title, url, source, licence, excerpt, len(body))))
        if not any(_enough(query, words, row) for _, row in matches):
            primary = len(matches)
            _reconsider(
                query,
                words,
                pool,
                matches,
                counted=bool(counted),
                tools=tools,
                age=age,
                pointers=pointers,
            )
            known = {(row[0], row[1]) for _, row in matches}
            # Prefer the already fetched originals. An unrelated result
            # cannot prevent a stronger hit from the same shortlist.
            scanned: set[int] = set()
            if previous and (
                not matches
                or len(words) >= 3
                and not any(_enough(query, words, r) for _, r in matches[primary:])
            ):
                matches.extend(_clause_hits(query, db, known, pool=previous, scanned=scanned))
            if not matches and (not previous or len(ids) == 16):
                matches.extend(_clause_hits(query, db, scanned=scanned))
    if len(matches) > 1:
        if exact_title and len(words) == 1 and len(words[0]) >= 3:
            matches = [(s, r) for s, r in matches if words[0] in r[0].casefold()]
        matches = [
            (s + zh_concepts.topic_bonus(query, words, r[0], r[4][:150]), r) for s, r in matches
        ]
        matches.sort(key=lambda x: -x[0])
        # Word-level matching can cover every noun and still miss the
        # one-character task. Break that tie among chapters of the *same*
        # handbook, never let an isolated verb pick the book.
        requested = short or zh_concepts.requested_word(query)
        if matches and requested:
            subject, sep, leading = matches[0][1][0].partition(" · ")
            if sep and requested not in subject:
                retained = tuple(
                    w
                    for w in words
                    if w in leading and zh_concepts.zh_terms._entry(w)[1].startswith("n")
                )

                def answers_field(pair):
                    title, _, _, _, excerpt, _ = pair[1]
                    book, _, chapter = title.partition(" · ")
                    return (
                        book == subject
                        and (requested in chapter or requested in excerpt[:150])
                        and all(w in chapter or w in excerpt[:150] for w in retained)
                        and zh_concepts.qualifiers(query, title, excerpt) == 1
                    )

                matches.sort(key=answers_field, reverse=True)
    matches = [
        (score, row)
        for score, row in matches
        if zh_concepts.qualifiers(query, row[0], row[4]) >= 0
        and zh_fields.relevant_value(query, row[0], row[4][:150])
        and not zh_concepts.wrong_quantity(query, row[4][:150])
        and not zh_focus.wrong_dimension(query, row[4][:150])
        and not zh_concepts.contradictory(query, row[0])
        and zh_concepts.exclusion(query, row[0] + "\n" + row[4][:150]) >= 0
    ]
    if zh_qualifiers.interval_action(query):
        matches = [
            (value, row)
            for value, row in matches
            if zh_focus.provides(query, row[0], row[4], keys=words)
        ]
    return tuple(row for _, row in matches[:4])


def _credit(url: str, source: str, licence: str) -> str:
    if licence == "原撰事实摘要":
        return f"（{source.removeprefix('观澜实操笔记（参考 ').removesuffix('）')} · 观澜笔记）"
    if source == "盧家宏《吉他之鑰》":
        return f"（{source} · 简体节选）"
    if source == "农业部农业知识入口网":
        return f"（简体节选 · {source} · {licence}）"
    if source.startswith(_PRODUCT_CREDIT) or source.startswith(_READING_CREDIT):
        return f"（简体摘编 · {source} · {licence}）"
    if url.startswith("https://docs.blender.org/"):
        return f"（节选 · Blender Documentation Team · {licence}）"
    if url.startswith("https://docs.kdenlive.org/"):
        return f"（节选 · Kdenlive Manual 贡献者 · {licence}）"
    if source == "Wikibooks 贡献者":
        return f"（中文编译 · {source} · {licence}）"
    if source.startswith("Stack Exchange · "):
        return f"（译摘 · {source} · {licence}）"
    return ""


def search(query: str, limit: int) -> list[SearchResult]:
    if (
        "婴儿" in query
        and not _INFANT_GEAR.search(query)
        and not (_LEARNING.search(query) and zh_focus._age_months(query))
    ):
        return []
    if limit < 1 or not 2 <= len(query) <= 96 or _SKIP.search(query):
        return []
    try:
        import sqlite3
    except ImportError:
        return []
    try:
        items = _lookup(query, _DATA)
    except (OSError, ValueError, TypeError, zlib.error, sqlite3.Error):
        # Some minimal Python builds lack FTS5. Leave live providers available.
        return []
    return [
        SearchResult(
            title + _credit(url, source, licence),
            url,
            excerpt,
            source="zh_handbooks",
            rank=i,
            trace={
                "snippet_origin": "local_fulltext",
                "manual": source,
                "license": licence,
                "body_chars": length,
                "offline": True,
                "organic_rank": i,
            },
        )
        for i, (title, url, source, licence, excerpt, length) in enumerate(items[:limit], 1)
        if not zh_policy.isolated() or not zh_policy.excluded(url)
    ]


def _original_title(item: SearchResult) -> str:
    """An attribution can contain a place or a brand the answer didn't name."""
    label = _credit(item.url, item.trace.get("manual", ""), item.trace.get("license", ""))
    return item.title.removesuffix(label)


@lru_cache(maxsize=256)
def _grounded(query: str, title: str, text: str) -> bool:
    from guanlan.web import zh_local

    shown = title + "\n" + text
    if (
        zh_concepts.qualifiers(query, title, text) < 1
        or zh_concepts.wrong_quantity(query, text)
        or zh_focus.wrong_dimension(query, text)
        or zh_concepts.exclusion(query, shown) != 1
        or zh_concepts.contradictory(query, title)
        or not _matches_age(query, title)
        or zh_focus.opposite(query, title)
    ):
        return False
    if _age_query(query) and (age := zh_focus._age_months(query)):
        label = zh_focus._age_months(title) or zh_focus._age_months(text)
        if not label or not (label[0] <= age[0] <= age[1] <= label[1]):
            return False
    if any(place not in shown for place in zh_local.places(query)):
        return False
    words = _words(query)
    return (
        bool(words)
        and _applies(query, title, text, words)
        and not zh_concepts.distinct_name(query, title, text, words)
    )


@lru_cache(maxsize=256)
def _support(query: str, title: str, text: str) -> int:
    """0 absent, 1 corroborated topic and detail, 2 explicit answer evidence.

    Ignore generated questions, attribution, URL and the invisible suffix.
    A partial match can survive a merge but cannot earn an answer bonus.
    """
    if len(text) < 16 or len(query) > 96 or not _grounded(query, title, text):
        return 0
    shown = title + "\n" + text
    if zh_focus._missing_counts(query, shown):
        return 0
    words = _words(query)
    support = zh_concepts.agreement(query, words, title, text)
    if not support:
        return 0
    scope, task, body, detail, overlap, extra, equivalents = support
    if scope < 0.65 or zh_concepts.incompatible_subject(query, title, text, words):
        return 0
    if not zh_focus.directed(query, shown) or not zh_focus.capacity_matches(query, text):
        return 0
    if not zh_concepts.stated(query, text):
        return 0
    addressed = _addresses_task(query, words, title.casefold(), text)
    if not (
        (detail >= 1.1 and (extra >= 1.5 or overlap >= 0.72))
        or (overlap >= 0.68 and (detail >= 0.65 or equivalents or extra >= 2))
        or (overlap >= 0.90 and addressed and zh_concepts._VALUE.search(text))
    ):
        return 0
    if not zh_concepts.supporting_words(query, title, text, words):
        # A colloquial description may use several words for a single
        # concept. Keep independently attested subject and body details
        # through a mixed-source merge, never as an answer endorsement.
        if not zh_concepts.partial_topic(query, title, text, words):
            return 0
        return int(
            (overlap >= 0.70 and detail >= 0.65 and (body >= 0.65 or extra >= 2))
            or (overlap >= 0.6 and detail >= 2 and extra >= 3.5)
        )
    if zh_qualifiers.adjustment(query, title, text) < 0 or not addressed:
        return 1
    if overlap < 0.72 or zh_passages.lead(query, text) < 0 or zh_focus._REASON.search(query):
        return 1
    if not zh_focus.conditions_met(query, title, text):
        return 1
    if (not body and not equivalents) or not (detail >= 1.1 or extra >= 2):
        return 1
    if zh_concepts.direct_claim(query, title, text, words) and (
        zh_concepts._EXPLANATION.search(query)
        or zh_concepts._AMOUNT.search(query)
        or zh_concepts._STAGES.search(query)
        or zh_concepts._ASK_YN.search(query)
        or len(zh_focus._STEP.findall(text)) >= 2
    ):
        return 2
    return 1


def unconfirmed(query: str, item: SearchResult) -> bool:
    """Don't let high literal coverage override a missing restriction."""
    if item.source != "zh_handbooks" or item.trace.get("snippet_origin") != "local_fulltext":
        return False
    return not _grounded(zh_concepts.focus(query), _original_title(item), item.snippet[:150])


def support(query: str, item: SearchResult) -> int:
    if item.source != "zh_handbooks" or item.trace.get("snippet_origin") != "local_fulltext":
        return 0
    return _support(zh_concepts.focus(query), _original_title(item), item.snippet[:150])


def actionable(query: str, item: SearchResult) -> bool:
    """Require visible evidence for every meaningful word before promoting a manual."""
    if item.source != "zh_handbooks" or item.trace.get("snippet_origin") != "local_fulltext":
        return False
    query = zh_concepts.focus(query)
    text = item.snippet[:150]
    title = _original_title(item)
    if not _grounded(query, title, text):
        return False
    words = _words(query)
    if not words or len(text) < 16 or zh_passages.lead(query, text) < 0:
        return False
    if zh_focus.provides(query, title, text, keys=words):
        return True
    if zh_focus._REASON.search(query):
        return False
    if support(query, item) == 2:
        return True
    if (
        item.trace.get("body_chars") == len(text)
        and item.trace.get("license") == "原撰事实摘要"
        and _problem_stem(query, words, title, text)
        and len(zh_focus._STEP.findall(text)) >= 2
    ):
        return True
    if item.trace.get("body_chars") == len(text) and _chapter_fact(query, words, title, text):
        return True
    visible = (title + "\n" + text).casefold()
    identifiers = set(_TOKENS.findall(visible))
    if any(w not in (identifiers if w.isascii() else visible) for w in words):
        return False
    if zh_qualifiers.adjustment(query, title, text) < 0:
        return False
    if re.search(r"什么是|是什么|什么意思|定义|什么用", query):
        return any(
            re.search(re.escape(w) + r".{0,8}(?:是|用于|用来|指的|称为)", text.casefold())
            for w in words
        )
    if re.search(r"多少|用量|分量|比例", query):
        return bool(_MEASURE.search(text))
    return bool(_STEP.search(text) or _COMMAND.search(text) or len(_MEASURE.findall(text)) >= 2)
