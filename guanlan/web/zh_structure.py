"""Extract self-contained passages from repeated layouts in one verified article."""

from __future__ import annotations

import re

from guanlan.web import zh_focus, zh_intent
from guanlan.web.zh_directory import normalize

_OUTLINE = re.compile(
    r"哪些|哪几|有几种|常见.{0,7}(?:错误|问题|误区|原因|要点|特点|种类|表现)|"
    r"(?:类型|种类|原因|误区|要点|分类)有(?:什么|多少)"
)
_NUMBER = re.compile(r"^([一二三四五六七八九十]|\d{1,2})([、.．])\s*(?!\d)(.*)$")
_CUE = re.compile(r"(?:如下|列举|以下|[几个种类项]方面|主要有|可以分为|分为|分别是|包括)")
_NAME = re.compile(
    r"^([一-鿿a-zA-Z0-9]{2,18})(?:\s*(?:（[^（）]{1,44}）|\([^()]{1,44}\)|【[^【】]{1,44}】))?$"
)
_LABEL = re.compile(r"^(?:含义|意思|释义|定义|解读|表示|解释|特点|意义|用途|作用)[:：]")
_SKETCH = re.compile(r"^.{0,5}(?:特点|特征|描述|表现|现象|说明|形式)[:：]")
_ASK_MEANING = re.compile(
    r"含义|什么意思|意思是|什么意|是什么|表示什么|代表什么|有何用|有什么用|用来"
)
_COMPARE = re.compile(r"区别|有何不同|哪里不同|差别|差异|区别在哪|怎么区分|对比")
_STOP = re.compile(r"^若|^如果|^当|^假如|^只有|^例[如子]|[？?]|(?:然而|但[是若]|除外|例外)")
_FIRST = re.compile(r"^[^。！？?！\n]{10,105}。[”’」』]?")
_SKIP = re.compile(
    r"(?:^|\n)\s*(?:错误示例|反例|误区[：:]|反面教材|免责声明|附录|例外|Q\d*[:：]|问[:：])"
)
_METHOD = re.compile(r"(?:怎样|如何|怎么)([一-鿿]{1,3})[？?]?$")
_ORDERED = re.compile(
    r"^(?:着|的)?(?:时(?!间)|的时候|(?:方?法|步骤)?[：:]|.{0,6}先[把用将让从在]|.{0,3}要先)"
    r"[^。？！?!；;\n]{4,56}[，,](?:然后|再|接着|最后|随后|接下来)[^。？！?!；;\n]{3,68}。"
)


def _unsafe(text: str) -> bool:
    return bool(
        zh_intent._UNSAFE_GAP.search(text)
        or zh_intent._NEW_CASE.search(text)
        or _SKIP.search(text)
        or zh_focus._PROMO.search(text)
    )


# Only simple requests for the rules of a *named* activity. A name extracted
# here must also occur intact in an activity heading. Never strip a child's
# age, an equipment restriction, or the particular move being asked about.
_PLAY = re.compile(
    r"(?:"
    r"(?:(?:怎么|如何|怎样)?(?:跟|和|带|陪|教|与)(?:小孩|小朋友|宝宝|孩子|幼儿|儿童)(?:一起)?玩(?:一个|个)?"
    r"|(?:亲子|儿童|幼儿园|幼儿)(?:游戏|活动)(?:里?的)?)"
    r"[《“]?([一-鿿]{2,10}?)[》”]?(?:的?游戏)?(?:的?规则|的?玩法|是什么游戏|怎么玩儿?)?"
    r"|[《“]?([一-鿿]{2,10}?)[》”]?\s{0,2}的?游戏(?:怎么玩儿?|玩法|规则(?:是什么)?)"
    r")[？?]?"
)
_PLAY_CONTEXT = re.compile(r"亲子|幼儿|儿童|小孩|孩子|宝宝|小朋友|托班|[大中小]班")
_PLAY_LABEL = re.compile(
    r"^(?:[（(]?[一二三四五六七八九十\d]{1,2}[\).）、．:： ]\s*)?"
    r"(?:(?:向幼儿)?(?:介绍|讲解|讲|交代|说明|明确|讲述))?"
    r"(?:(?:游戏|活动|具体)的?)?(玩法|方法|规则)(?:和规则)?(?:[:：]|\s|$)"
)
_PLAY_BREAK = re.compile(
    r"反思|活动延伸|活动目标|教师小结|讨论|评[价析]|注意事项|活动准备|教学目标|"
    r"游戏[二三四五]|[？?]|^[一二三四五六七八九十]、"
)
_PARTICIPATION = re.compile(
    r"当[听说看到]|轮流|轮换|分[成组]|扮演|扮[作成]|分别|一边|[一二三四五六七八九十两\d]?[名位人组个]"
    r"(?:幼儿|孩子|小朋友|家长|成人|儿童|一组)|听到|手拉手|为胜|获胜|互换|交换|交替|"
    r"围[成着]|站[成在]|坐[成在]|排成|向[前后左右]|先[让将把]|再[让将把]|然后|依次"
)


def play_name(query: str) -> str:
    if not (m := _PLAY.fullmatch(query)):
        return ""
    if (
        m[1]
        and "玩" not in query
        and not query.rstrip("？?").endswith(("规则", "玩法", "是什么游戏"))
    ):
        return ""
    name = m[1] or m[2]
    if re.search(
        r"怎么|怎样|什么|如何|哪[个些种]|可以|适合|不[用能要]|有没|多少|"
        r"推荐|课程|室[内外]|在家|道具|[几零一二两三四五六七八九十][岁人]|(?:亲子|幼儿|儿童)?游戏$",
        name,
    ):
        return ""
    return name


def activity(title: str, topic: str) -> bool:
    return bool(_PLAY_CONTEXT.search(title + " " + topic))


def play_rules(body: str, *, name: str = "") -> str:
    """Choose an actual sequence of actions under a rules or method heading."""
    if len(body) > 60000 or not re.search(r"玩法|方法|规则", body):
        return ""
    lines = [s.strip() for s in body.splitlines() if s.strip()]
    # Some lesson pages list several activities with their own materials and
    # rules. Bind the repeated label to the nearest standalone heading.
    starts = {
        i: s.strip("《》“”")
        for i, s in enumerate(lines[:-1])
        if re.fullmatch(r"[《“]?[一-鿿]{2,12}[》”]?", s)
        and not _PLAY_LABEL.match(s)
        and (_PLAY_LABEL.match(lines[i + 1]) or re.match(r"(?:材料|准备|道具)[：:]", lines[i + 1]))
    }
    scope = ""
    best = ""
    quality = 0
    for i, line in enumerate(lines):
        if i in starts:
            scope = starts[i]
        if not (lead := _PLAY_LABEL.match(line)):
            continue
        if name and (len(starts) > 1 or name in starts.values()) and scope != name:
            continue
        span = [line]
        for j, part in enumerate(lines[i + 1 : i + 7], i + 1):
            if j in starts or len(" ".join(span)) >= 190 or _PLAY_BREAK.search(part[:36]):
                break
            if _PLAY_LABEL.match(part) and (
                not _PARTICIPATION.search(" ".join(span)) or "玩法" in part[:12]
            ):
                break
            span.append(part)
        passage = " ".join(span)[:340]
        text = passage[lead.end() : 150]
        if (
            len(text) < 28
            or _unsafe(text)
            or _PLAY_BREAK.search(text[:32])
            or re.search(r"(?:同上|如上|见前|结合以上|玩法参照|参考上述|[文稿].?章出自)", text)
        ):
            continue
        moves = len(set(_PARTICIPATION.findall(text)))
        if moves and (score := min(moves, 3) + (lead[1] == "玩法")) > quality:
            quality, best = score, passage
    return best


def _outline(query: str, lines: list[str]) -> str:
    """Return short, consecutively numbered headings under an explicit list lead."""
    numbered = [(i, m) for i, s in enumerate(lines) if (m := _NUMBER.fullmatch(s))]
    if not 3 <= len(numbered) <= 9:
        return ""
    first, m = numbered[0]
    if first == 0 or m[1] not in ("一", "1"):
        return ""
    seq = "一二三四五六七八九" if m[1] == "一" else "123456789"
    for (_, part), n in zip(numbered, seq):
        if part[1] != n or part[2] != m[2] or not 3 <= len(part[3]) <= 27:
            return ""
        if re.search(r"[。；：:？！?!]|步骤|第.步|注意事项|总结|结语|参考资料", part[3]):
            return ""
    intro = re.split(r"[。！？；]", lines[first - 1].rstrip(" 。"))[-1].strip()
    if not 6 <= len(intro) <= 68 or not _CUE.search(intro):
        return ""
    if not any(w in intro for w in zh_focus.words(query)):
        return ""
    if count := re.search(r"([一二三四五六七八九十\d])(?:个|种|类|条|项|点|大)", intro):
        if count[1] not in (str(len(numbered)), "一二三四五六七八九"[len(numbered) - 1]):
            return ""
    span = "\n".join(lines[first - 1 : numbered[-1][0] + 1])
    if len(span) > 8400 or _unsafe(span):
        return ""
    result = intro + " " + " … ".join(lines[i] for i, _ in numbered)
    return result if len(result) <= 150 else ""


def _caption(query: str, lines: list[str]) -> str:
    """Restore a heading and description before a generic 'meaning' label."""
    labels = [i for i, s in enumerate(lines) if i and _LABEL.match(s)]
    if len(labels) < 2:
        return ""
    choices = []
    for i in labels:
        start = i - 1 - int(i > 1 and bool(_SKETCH.match(lines[i - 1])))
        name = _NAME.fullmatch(lines[start])
        if not name or name[1] not in query or name[1].isdecimal():
            continue
        excerpt = " ".join(lines[start : i + 1])
        if len(excerpt) > 150:
            sent = _FIRST.match(lines[i])
            if not sent or _STOP.search(lines[i][sent.end() : sent.end() + 6]):
                continue
            excerpt = " ".join([*lines[start:i], sent[0]])
        if 28 <= len(excerpt) <= 150 and not _unsafe(excerpt):
            choices.append(excerpt)
    return choices[0] if len(choices) == 1 else ""


def _parallel(plan: zh_intent.Intent, title: str, lines: list[str]) -> str:
    """Recognize two parallel lead sentences, avoiding a match inside a longer term."""
    for a, b in plan.pairs:
        if a not in title or b not in title or a in b or b in a:
            continue
        picks = []
        for key in (a, b):
            hits = []
            for i, line in enumerate(lines):
                if not line.startswith(key) or not (lead := _FIRST.match(line)):
                    continue
                if _STOP.search(lead[0]) or _STOP.search(line[lead.end() : lead.end() + 8]):
                    continue
                if zh_intent._DEPENDENT.search(lead[0]) or re.search(r"举例|例外|反例", line):
                    continue
                hits.append((i, lead[0]))
            if len(hits) == 1:
                picks.append(hits[0])
        if len(picks) != 2:
            continue
        (i, left), (j, right) = sorted(picks)
        span = "\n".join(lines[i : j + 1])
        if j - i > 6 or len(span) > 1400 or _unsafe(span):
            continue
        result = left + " … " + right
        if len(result) <= 150:
            return result
    return ""


def _procedure(query: str, title: str, lines: list[str], verb: str) -> str:
    """Keep a single complete instruction, including the specific variant it concerns."""
    keys = zh_focus.words(query)
    if not keys or verb in {"区分", "回事", "解决", "处理", "办", "知道", "看", "算"}:
        return ""
    matches = []
    for i, line in enumerate(lines):
        if not 28 <= len(line) <= 150 or verb not in line:
            continue
        before, _, after = line.partition(verb)
        if not _ORDERED.match(after) or before.endswith(tuple("不没勿别误")):
            continue
        if (
            _unsafe(line)
            or (i and len(lines[i - 1]) <= 64 and _unsafe(lines[i - 1]))
            or _STOP.search(line)
            or re.search(r"错误|禁忌|不能|应避免|反例", line)
            or not all(t in line for t in (keys[1:] if len(keys) >= 3 else keys))
            or not all(t in line or t in title for t in keys)
        ):
            continue
        matches.append(line)
    # A title can cover several variants. Require every discriminating
    # term found in any instruction to occur together in the selected one.
    named = {t for t in keys if any(t in line for line in matches)}
    choices = [line for line in matches if all(t in line for t in named)]
    return choices[0] if len(choices) == 1 else ""


def preferred(
    query: str, title: str, body: str, current: str, plan: zh_intent.Intent | None
) -> str:
    if "\n" not in body or len(body) > 60000 or len(query) > 66:
        return ""
    compare = bool(plan and plan.pairs and _COMPARE.search(query))
    numbered = _OUTLINE.search(query)
    meaning = _ASK_MEANING.search(query)
    method = _METHOD.search(query)
    if not (compare or numbered or meaning or method):
        return ""
    lines = [s.strip() for s in body.splitlines() if s.strip()]
    choice = _parallel(plan, title, lines) if compare and plan else ""
    if not choice and numbered:
        choice = _outline(query, lines)
    if not choice and meaning and not compare:
        choice = _caption(query, lines)
    if method and not (compare or meaning or numbered or (plan and plan.pairs)):
        choice = _procedure(query, title, lines, method[1])
    if not choice or choice == current:
        return ""
    shown = normalize(title + "\n" + choice)
    original = normalize(title + "\n" + current[:150])
    # Do not trade an already visible subject or condition for a neat list.
    shared_ending = False
    for key in zh_focus.words(query):
        if key not in original or key in shown:
            continue
        # Adjacent terms may explicitly share their last character ("黑、白色").
        if len(key) >= 3 and re.search(
            re.escape(key[:-1]) + r"[与和及、或][一-鿿]{1,4}" + re.escape(key[-1]), shown
        ):
            shared_ending = True
            continue
        # In a comparison, a lone low-weight descriptor in the old passage
        # is weaker than two direct statements about both named alternatives.
        if (
            compare
            and plan
            and key not in plan.details + plan.subjects
            and any(t.name == key and t.weight < 3.5 and t.pos != "eng" for t in plan.keys)
            and any(a in choice and b in choice for a, b in plan.pairs)
        ):
            continue
        return ""
    if plan and plan.evidence(title, current) > plan.evidence(title, choice) + (
        0.11 if shared_ending else 0.03
    ):
        return ""
    if zh_focus.opposite(query, choice) or not zh_focus.conditions_met(query, title, choice):
        return ""
    return choice
