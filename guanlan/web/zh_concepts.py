"""Bounded, local concept matching for Chinese passages.

A mention of an entity, an action and a condition are independent evidence.
Several overlapping spellings of the same mention are alternatives. Nothing
derived here may be used as display text.
"""

from __future__ import annotations

import re
from functools import lru_cache

from . import zh_fields, zh_terms
from .zh_fields import AMOUNT as _AMOUNT
from .zh_fields import wrong_quantity as wrong_quantity

# Classify a whole clause by its grammatical roles, in any position. Neither
# a personal pronoun nor a beginner modifier may swallow a following noun.
_SEPARATOR = re.compile(r"[\s，,。！？!?；;]+")
# Speech acts, cognition and address terms. Use individual lexemes, not
# strings to strip from the start of a question.
_SPEECH = frozenset(
    "查 问 说 讲 学 读 听 想 懂 看 请 求 帮 谢 教 答 懵 "
    "打听 查阅 咨询 问问 询问 请问 请教 指点 指教 赐教 解惑 求解 "
    "帮忙 麻烦 劳烦 解答 回答 回复 告知 分享 感谢 谢谢 多谢 感激 "
    "搞懂 知道 明白 理解 分析 研究 接触 学习 学会 了解 认识 试试 "
    "困惑 纠结 疑惑 拿不准 说法 讲解 解释 说明 描述 展开 阐述 "
    "求助 求教 发问 提问 讨教 求问 望 理会 摸索 求知 不好意思".split()
)
_AUDIENCE = frozenset(
    "大家 各位 各位老师 大神 大佬 老师 师傅 朋友 前辈 师兄 同学 "
    "初学 外行 初学者 初心者 菜鸟 新人 萌新 新手 入门 小白 门外汉".split()
)
_STYLE = frozenset(
    "有点 有些 有空 准备 开始 计划 打算 上网 网上 这里 "
    "粗略 简单 具体 通俗 详细 细致 清楚 明确 大概 大致 冒昧 非常 很".split()
)
_ADJUNCT = frozenset("r d p c u uj ul uz ud y e o k h".split())
# Values, exclusion, prescriptions, dates, locations and named particulars
# stay in the query, even inside an otherwise conversational clause.
_PROTECT = re.compile(
    r"[A-Za-z0-9]|(?:[一二两三四五六七八九十百半几]|[多每])(?:天|年|月|周|岁|日|分|小时|个|只|台|人)|"
    r"禁止|不能|不用|没有|不要|必须|只能|不想|不许|不含|不可|不得|不带|无需|"
    r"谁|哪里|什么|多少|怎样|如何|哪一|怎么|为什么|能不能|是不是|要不要|地点|位置|附近|本地|当地|今天|明天|昨天|晚上|早上|幼儿|儿童|成人|孕|伤|病"
)


# Fall back to a word lattice for unknown tokens. Never discard part of
# a token: every character must be explained by a speech act or its
# modifiers. Only audience names may carry a greeting as a suffix.
_FRAME = _SPEECH | _AUDIENCE | _STYLE

# The segmenter can join a modal to the next verb or split an idiom.
# Match complete speech acts only. An explicit object, constraint or name
# outside these roles keeps the entire clause as search evidence.
_META_CLAUSE = re.compile(
    r"(?:网上|群里|群内|论坛上?|社区里?|评论区里?|大家|各位)(?:的)?"
    r"(?:意见|回答|观点|说法|看法|解释|答案)(?:都|各|好像|似乎)?"
    r"(?:不一(?:致|样)?|不同|不相同|有分歧|相互矛盾)"
    r"|(?:我|本人|自己|咱|我们)?(?:以前|之前|从来|此前|过去|一直)?(?:还|都|也)?"
    r"(?:没|未曾|从未|不曾)(?:接触|学|了解|研究|听说)(?:过)?"
    r"(?:这个|这些|这方面|这一块|这个领域)"
    r"|(?:我|本人|我们)?(?:想|希望|求|想要)(?:搞|弄|问|听|看)(?:明白|清楚|懂)"
    r"|(?:麻烦|请|劳烦|求)(?:各位)?(?:懂行|内行|专业|有经验|热心|在行)的?"
    r"(?:朋友|老师|师傅|前辈|同学|大神)(?:们)?(?:帮忙|帮我)?"
    r"(?:看|讲|说|指点|指教|分析|解答|解释){1,2}(?:一下|下)?"
)


def _framing_word(token: str) -> bool:
    if token.endswith("好") and token[:-1] in _AUDIENCE:
        return True
    if token.endswith("下") and token[:-1] in _SPEECH:
        return True
    if len(token) < 2 or zh_terms._entry(token)[1]:
        return False
    reach = {0: False}
    for i in range(len(token)):
        if i not in reach:
            continue
        for j in range(i + 1, min(i + 4, len(token)) + 1):
            w = token[i:j]
            if w in _FRAME or (j == i + 1 and zh_terms._entry(w)[1] in _ADJUNCT):
                reach[j] = reach.get(j, False) or reach[i] or w in _SPEECH or w in _AUDIENCE
    return reach.get(len(token), False)


@lru_cache(maxsize=256)
def _discourse(clause: str) -> bool:
    """Zero independent arguments and an explicit speaker/listener role."""
    if not clause or len(clause) > 22 or _PROTECT.search(clause):
        return False
    if _META_CLAUSE.fullmatch(clause):
        return True
    speech = False
    previous = ""
    for token in zh_terms._words(clause):
        prior, previous = previous, token
        if (token == "好" and prior in _AUDIENCE) or (token == "下" and prior in _SPEECH):
            continue
        if token in _SPEECH or token in _AUDIENCE:
            speech = True
            continue
        if token in zh_terms._SKIP or token in _STYLE:
            continue
        _, pos = zh_terms._entry(token)
        if pos in _ADJUNCT or (pos == "m" and token[:1] == "一" and not _PROTECT.search(token)):
            continue
        if len(token) > 1 and token.strip("没不了过着") in _SPEECH:
            speech = True
            continue
        if _framing_word(token):
            speech = True
            continue
        # Unregistered adjacent monosyllables can be joined by the segmenter.
        # Check *every* part. An unaccounted noun makes this topical.
        if len(token) > 1 and not pos:
            if all(c in _SPEECH or zh_terms._entry(c)[1] in _ADJUNCT | {"q"} for c in token):
                speech |= any(c in _SPEECH for c in token)
                continue
        return False
    return speech


@lru_cache(maxsize=256)
def focus(query: str) -> str:
    if not _SEPARATOR.search(query) or not 3 <= len(query) <= 120:
        return query
    parts = [s for s in _SEPARATOR.split(query) if s]
    if len(parts) < 2:
        return query
    # Preserve the original punctuation, including spaces between model
    # components, unless a whole clause consists only of framing.
    spans = []
    cursor = 0
    for s in parts:
        start = query.index(s, cursor)
        cursor = start + len(s)
        if not _discourse(s):
            spans.append((start, cursor))
    if not spans or len(spans) == len(parts):
        return query
    text = query[slice(*spans[0])]
    for prev, (start, end) in zip(spans, spans[1:]):
        gap = query[prev[1] : start]
        text += (gap if _SEPARATOR.fullmatch(gap) else "，") + query[start:end]
    return text if len(text) >= 3 else query


# Prefer the original paragraph that states the requested value or order.
# Never concatenate unrelated steps or manufacture an answer from a heading.
_DURATION = re.compile(r"用时|耗时|时长|多少时间|多长时间|多久|几分钟|多少分钟|几小时")
_TOTAL = re.compile(
    r"(?:全程|整个过程|用时|总共|一共|共计|总耗时|总时长|预计|总时间|所需时间)"
    r"[^。；\n]{0,16}\d+(?:\s*[~～—至到-]\s*\d+)?\s*(?:分钟|小时|天|秒)"
)
_CHAIN = re.compile(r"先[做用动后把将]|顺序|先后|分别|步骤|次序|流程|依次|从[^，。]{1,9}到")
_ARROWS = re.compile(r"(?:→|⇒|->|➜|⟶)(?:[^。\n→]{1,14})(?:→|⇒|->|➜|⟶)")
_RATIO = re.compile(r"\d+(?:[.]\d+)?\s*[:：]\s*\d+")
_UNITS = re.compile(r"\d\s*(?:[度克斤秒分升倍%℃°]|[毫厘]米|小时|分钟|ml|kg|g\b)", re.I)
_NUMERICAL = re.compile(
    r"多[长少大高宽重热]|几[克秒度]|比例|用量|配比|温度|[一-鿿]{2}比[和、，的或 ]"
)
_SENTENCE = re.compile(r"[。！？\n；]\s*")
_GOAL = re.compile(
    r"(?:怎么|如何|怎样|用什么)[一-鿿]{1,7}?(?:才[能会]?|以免|防止|避免)"
    r"(?:不会|不至于|不|更|变得)?([一-鿿]{1,4}?)(?:呢|吗|[?？。！ ]|$)"
)
_ADVICE = re.compile(
    r"可以|需要|避免|加入|注意|不要|不能|以免|使[一-鿿]{1,7}变|建议|应当|尽量|防止"
)


def goal(query: str) -> str:
    result = _GOAL.search(query)
    return (
        result[1] if result and result[1] not in {"好", "好呢", "可以", "行", "合适", "对"} else ""
    )


def outcome_window(query: str, body: str, verbs: tuple[str, ...], current: str) -> str:
    """Prefer advice explicitly connecting an operation to the desired result."""
    if len(body) <= 150 or not verbs or not (desired := goal(query)) or desired not in body:
        return current
    best, strength = current, 0
    for i, match in enumerate(re.finditer(re.escape(desired), body[:12000])):
        if i == 12:
            break
        at = match.start()
        start = max(0, at - 100)
        for mark in _SENTENCE.finditer(body, start, at):
            start = mark.end()
        end = _SENTENCE.search(body, at, min(start + 150, len(body)))
        passage = body[start : end.end() if end else start + 150]
        if not any(v in passage for v in verbs):
            continue
        value = 2 * bool(_ADVICE.search(passage)) + bool(_UNITS.search(passage))
        if value > strength:
            strength = value
            best = body[start : start + 235].replace("\n", " ").strip()
    return best


def direct_window(query: str, title: str, body: str, current: str, words: tuple[str, ...]) -> str:
    if len(body) <= 150:
        return current
    evidence = current[:150]
    patterns = []
    if _DURATION.search(query) and not _TOTAL.search(evidence):
        patterns.append(_TOTAL)
    if _CHAIN.search(query) and not _ARROWS.search(evidence):
        patterns.append(_ARROWS)
    if _NUMERICAL.search(query) and not (_RATIO.search(evidence) or _UNITS.search(evidence)):
        patterns.extend((_RATIO, _UNITS))
    if not patterns:
        return current
    # The replacement must preserve the requested subject as well as
    # the facts already matched. An incidental number is insufficient.
    lower = title.casefold()
    details = tuple(w for w in words if w not in lower and w in body.casefold())
    best = current
    priority = 0.0
    for pattern in patterns:
        for hit in pattern.finditer(body, 0, 12000):
            start = max(0, hit.end() - 150)
            for end in _SENTENCE.finditer(body, start, hit.start()):
                start = end.end()
            passage = body[start : start + 150].casefold()
            share = sum(w in passage for w in details)
            lost = sum(w in evidence.casefold() and w not in passage for w in details)
            if not (share or any(w in lower for w in words)):
                continue
            if lost and pattern not in (_ARROWS, _TOTAL):
                continue
            if pattern is _UNITS and not share:
                continue
            score = 2 * share + 4 * (pattern is not _UNITS) - lost
            if score > priority:
                priority = score
                best = body[start : start + 235].replace("\n", " ").strip()
    return best


# A model and the make can abut each other in the query. Do not equate
# different model identifiers, even if most of their characters match.
def printed_name(name: str, query: str) -> bool:
    gap = r"[-‐‑–— \t]*"
    parts = name.split()
    if not parts:
        return False
    tail = gap.join(map(re.escape, parts[-1].split("-")))
    expression = gap.join(map(re.escape, parts[:-1])) + gap + "(?:的" + gap + ")?" + tail
    return bool(
        re.search(rf"(?<![a-z0-9]){expression}(?!{gap}[a-z0-9+＋])", query, re.I | re.ASCII)
    )


# A restriction on subject, amount, direction or material cannot be made up
# by repeated mentions of a general topic. No alternate form bypasses it.
_VARIANT = re.compile(
    r"(?:未成年|成年|幼年|成体|幼体|老年|幼崽|成鸟|雏鸟|幼鸟|幼犬|成犬|幼猫|成猫|"
    r"[正反]手|[单双]打|[上下]坡|[左右]撇子|[男女]款|[春夏秋冬]季|[室户][内外]|"
    r"[公母](?:性|体)|[内外]架|[新旧]版|[有无](?:线|孔|糖|油|水|盐|胶|电源|印刷))"
)
_CONTRAST = {
    "正手": "反手",
    "单打": "双打",
    "上坡": "下坡",
    "左撇子": "右撇子",
    "男款": "女款",
    "室内": "室外",
    "户内": "户外",
    "新版": "旧版",
    "成年": "幼年",
    "成体": "幼体",
    "成鸟": "雏鸟",
    "成犬": "幼犬",
    "成猫": "幼猫",
    "有线": "无线",
    "有孔": "无孔",
    "有糖": "无糖",
    "内架": "外架",
}
_CONTRAST.update({v: k for k, v in tuple(_CONTRAST.items())})
_RISK = re.compile(
    r"受伤|骨折|急救|误吞|过敏|触电|中毒|药物|手术|浸水|短路|漏电|电击|电伤|生病|出血|漏气|起火|自燃|烧焦|爆炸"
)
_INCIDENT = re.compile(
    r"(?:电机|马达|插座|插头|电器|开关|电源|电池|电路|充电|主板|机器|电控|控制器|设备).{0,5}进水"
)


@lru_cache(maxsize=512)
def qualifiers(query: str, title: str, text: str) -> int:
    """-1 conflicts, 0 unproved restrictions (at most partial), 1 supported."""
    visible = (title + "\n" + text[:150]).casefold()
    variants = _VARIANT.findall(query)
    for token in variants:
        other = _CONTRAST.get(token)
        if token not in visible and other and other in visible:
            return -1
    if any(v not in visible for v in _RISK.findall(query)):
        return -1
    if "进水" in query and _INCIDENT.search(query) and "进水" not in visible:
        return -1
    if any(v not in visible for v in variants):
        return 0
    if (desired := goal(query)) and desired not in visible:
        return 0
    if not zh_fields.has_qualifiers(query, visible):
        return 0
    return 1


# A source-independent action vocabulary. Alternatives are only used for
# finding a passage; they are never evidence of an age, a name or a number.
_ACTIONS = tuple(
    tuple(group.split())
    for group in (
        "清理 清洗 洗涤 清洁 洗净 洗干净",
        "存放 储存 收存 保存 收纳 贮存 放置",
        "安装 组装 装上 装配 装起来",
        "拆卸 拆下 取下 拆开 拆掉",
        "更换 换掉 替换 换新",
        "保养 维护 养护",
        "使用 操作 用法 用途",
        "判断 区分 分辨 辨别 识别 分清 辨认",
        "区别 区分 差别 差异 不同 不一样",
        "口感 味道 风味 滋味",
        "大小 尺寸 大小合适 多大",
        "用力 发力 使劲",
        "挑选 挑 选购 选择",
        "开始 起始 开头 起头 初始",
        "结束 收尾 结尾 末尾 最后",
        "调整 调节 调整好 调整到 设置",
        "分量 用量 重量 多重",
        "位置 放在 放到 放置 摆放 放哪",
        "顺序 次序 流程 先后 步骤",
        "温度 气温 水温 几度 多少度",
        "作用 用途 用处 功能 用来",
        "含义 意思 表示 代表 意味着",
        "频率 间隔 多久一次 多长时间一次",
        "原因 为什么 怎么回事",
        "作用 效果 影响",
        "练习 训练 练法 练好",
        "购买 选购 入手",
        "减少 降低 减小 调低 调小",
        "增加 提高 增大 调高 调大",
        "图书 书籍 阅读 看书 读书",
    )
)
# Do not count a query's particles as distinctive matching characters.
_LIGHT = frozenset(
    "着了过吗呢吧啊呀哦哈该它的得地有在也太就还没会是都每什么怎为哪多几么要一来这那我你他她好把给"
    "跟与和很能让下上有看可时刚只些说问先又用比想不里到去后前个才对等而了按当做从再或同及能"
)
_BLOCK = re.compile(r"[一-鿿]+|[a-z][a-z0-9]*")


@lru_cache(maxsize=4096)
def _strength(token: str) -> float:
    freq, tag = zh_terms._entry(token)
    if len(token) == 1:
        if token in _LIGHT or tag in _ADJUNCT or tag in {"q", "m"}:
            return 0.0
        if freq > 45000:
            return 0.25
        return 1.0 if freq < 9000 else 0.65
    if token in zh_terms._SKIP or token in _SPEECH or token in _STYLE or token in _AUDIENCE:
        return 0.05
    if tag in _ADJUNCT or tag in {"q", "m", "t", "f"}:
        return 0.15
    if freq >= 16000:
        return 0.25
    if tag.startswith("n"):
        return 1.15
    if tag.startswith("v"):
        return 0.85
    return 0.7 if not freq else 0.5


@lru_cache(maxsize=256)
def _concepts(query: str, words: tuple[str, ...]):
    # A span may be a token, part of a longer term, or bridge a bad cut.
    # Each character position can earn only its strongest supporting score.
    q = query.casefold()
    names = set(words)
    pieces = dict.fromkeys(w for w in words if w in q and len(w) >= 2)
    for block in _BLOCK.findall(q):
        if not block.isascii():
            for i in range(len(block) - 1):
                gram = block[i : i + 2]
                if gram not in pieces:
                    pieces[gram] = None
    features = []
    for word in pieces:
        at = q.find(word)
        mask = ((1 << len(word)) - 1) << at
        strength = 1.2 if word.isascii() else _strength(word)
        if len(word) > 2 and word in names:
            strength += 0.2
        if strength < 0.4 or (word not in names and all(c in _LIGHT for c in word)):
            continue
        features.append((word, mask, strength))
    glyphs = {
        c: _strength(c)
        for word in words
        if not word.isascii() and _strength(word) > 0.15
        for c in word
        if c not in _LIGHT
    }
    # Include salient single-character verbs/nouns lost at a boundary.
    for c in q:
        if c not in glyphs and c not in _LIGHT and "一" <= c <= "鿿":
            freq, pos = zh_terms._entry(c)
            if 0 < freq < 6500 and pos[:1] in {"n", "v", "a"}:
                glyphs[c] = 0.75
    alternatives = tuple(
        (word, group) for group in _ACTIONS for word in group if len(word) > 1 and word in q
    )
    return (
        tuple(sorted(features, key=lambda t: (-t[2] - 0.2 * min(len(t[0]), 5), -len(t[0]), t[0]))),
        glyphs,
        alternatives,
    )


def _dismax(hits) -> tuple[float, int]:
    """One vote per disjoint span. Adjacent alternative cuts are not votes."""
    mask = 0
    total = 0.0
    for word, bits, strength in hits:
        if bits & mask:
            continue
        mask |= bits
        total += strength + 0.2 * min(3, len(word) - 2)
    return total, mask


def agreement(query: str, words: tuple[str, ...], title: str, text: str):
    """Score a topic and its independent task in an original 150-char passage.

    Returns title support, independent lexical support, weighted glyph recall
    and semantic support. A frequent verb cannot establish the subject.
    """
    heading, body = title.casefold(), text[:150].casefold()
    domain, sep, chapter = heading.partition(" · ")
    terms, glyphs, aliases = _concepts(query, words)
    names = [f for f in terms if f[0] in heading]
    if not names:
        # A POS tag is only a prior. An exact token in a title and a
        # separate action in its paragraph can disambiguate it.
        names = [
            (w, ((1 << len(w)) - 1) << query.casefold().index(w), 0.7)
            for w in words
            if w in heading
            and w in query.casefold()
            and len(w) >= 2
            and not all(c in _LIGHT for c in w)
        ]
        if not names:
            # An article may use a generic heading. Require *two* specific
            # independent terms in the same paragraph in that case.
            names = [f for f in terms if f[0] in body and f[0] in words and f[2] >= 0.85]
            if _dismax(names)[0] < 1.8:
                return None
    scopes = [f for f in names if sep and f[0] in domain]
    scope_weight, domain_bits = _dismax(scopes)
    # When the book itself is not named, a specific chapter can serve
    # as the subject. Do not assign all chapter words to the subject.
    if not scope_weight:
        scopes = [max(names, key=lambda f: (f[2] + 0.15 * len(f[0]), len(f[0])))]
        scope_weight, domain_bits = _dismax(scopes)
    rest = [f for f in terms if not (f[1] & domain_bits) and not any(f[0] in s[0] for s in scopes)]
    chapters = [f for f in rest if f[0] in chapter]
    inside = [f for f in rest if f[0] in body]
    task, _ = _dismax(chapters)
    substance, _ = _dismax(inside)
    detail, _ = _dismax([f for f in rest if f[0] in chapter or f[0] in body])
    visible = heading + "\n" + body
    semantic = {
        forms
        for w, forms in aliases
        if w not in visible and any(v in body and len(v) > 1 for v in forms)
    }
    full = sum(glyphs.values())
    overlap = sum(v for c, v in glyphs.items() if c in visible)
    context = "".join(s[0] for s in scopes)
    extra = sum(v for c, v in glyphs.items() if c in body and c not in context)
    return scope_weight, task, substance, detail, overlap / max(1, full), extra, len(semantic)


# A contrast needs a shared noun, not just the two modifiers somewhere
# in a sentence. Match in the title where the scope is established.
_OPPOSITE = dict(zip("内外左右前后雌雄公母", "外内右左后前雄雌母公"))
_ABSENT = re.compile(
    r"(?<!有)(?:没有|不用|不含|不加|无需|没(?!有)|不带|无)([一-鿿]{1,5}?)(?=也|想|能|可以|要|该|还|只|时|的|怎么|如何|[，。？,?]|$)"
)
_REQUIRES = re.compile(r"需要|装有|带有|设有|配有|使用|加入|放入|放进|找到|通过|穿过|穿出|用")
_BOUND_SIDE = re.compile(r"([内外左右前后雌雄公母])([一-鿿]{2,4})")
_SEPARATE = re.compile(r"[的在和有与把拿用做着了过到可应]")
_DEFAULTS = re.compile(
    r"^(?:我|他|她|你|它|一个|一只|一个人|最近|买的|新手|家里|养的|家养|小|大|家|这|那|帮|需|用|请|让|是|对|有|当|把|给|做|学|想|养|练|带|看|问|的)+$"
)


def contradictory(query: str, title: str) -> bool:
    for match in _BOUND_SIDE.finditer(query):
        side, tail = match.groups()
        if _SEPARATE.search(tail[:2]) or side + tail[:2] in title:
            continue
        if _OPPOSITE[side] + tail[:2] in title:
            return True
    return False


def exclusion(query: str, text: str) -> int:
    """A physically absent prerequisite is different from a yes/no question."""
    for name in _ABSENT.findall(query):
        if name in {"什么", "有", "人", "关系"} or name in _SPEECH or name[-2:] in _SPEECH:
            continue
        if re.search(rf"(?:没有|不必|不用|不含|不加|无需|没|不带|无|不需要){name}", text):
            continue
        if name in text and _REQUIRES.search(text):
            return -1
        return 0
    for variant in _VARIANT.findall(query):
        if variant.startswith("无") and variant not in text:
            obj = variant[1:]
            if re.search(rf"(?:[有带配穿开打含加]|使用|装有|加入){obj}|{obj}(?:中|里|内|上)", text):
                return -1
    return 1


def distinct_name(query: str, heading: str, text: str, words: tuple[str, ...]) -> bool:
    """Conservative guard against substituting a sibling of a named subject.

    A matching family name is not a match on its own for a longer name.
    Use only specific modifiers attached to the same noun; 'my' or 'new'
    are not identifiers. Never infer a name from a free-standing verb.
    """
    domain, sep, _ = heading.partition(" · ")
    if not sep or domain in query or domain.isascii() or len(domain) < 3:
        return False
    for k in range(min(5, len(domain) - 1), 1, -1):
        suffix = domain[-k:]
        if suffix not in query:
            continue
        for word in words:
            i = word.find(suffix)
            if i <= 0 or word[: i + k] in domain or word[: i + k] in text:
                continue
            prefix = word[:i]
            if _DEFAULTS.fullmatch(prefix) or _SEPARATE.search(prefix):
                continue
            if _strength(prefix) >= 0.65 and not zh_terms._entry(prefix)[1].startswith("v"):
                return True
        break
    return False


def rescue_weight(support: tuple[float, ...]) -> float:
    """Soft evidence for reconsideration. Zero when the task is ungrounded."""
    scope, task, substance, detail, overlap, extra, equivalents = support
    evidence = detail + 0.55 * min(equivalents, 2)
    if scope < 0.65 or evidence < 0.65 or not (extra >= 1.5 or task >= 1.1):
        return 0.0
    if evidence < 1.3 and (overlap < 0.63 or extra < 1.6):
        return 0.0
    if overlap < 0.44 or (not substance and task < 1.1):
        return 0.0
    return (
        6 * min(2, scope)
        + 10 * min(3, task)
        + 6 * min(substance, 4)
        + 16 * overlap
        + 2 * min(extra, 6)
        + 3 * min(equivalents, 2)
    )


_LIGHT_COMPLEMENT = re.compile(
    r"(?=([一-鿿])(?:一?下|一?点|一?个|一?些|一?遍|一?次|了|着|过|好|些|完)([一-鿿]))"
)


@lru_cache(maxsize=256)
def _predicate_frames(query: str):
    """Offer alternate cuts without rewriting the text or any constraints."""
    frames = []
    for m in _LIGHT_COMPLEMENT.finditer(query):
        left, right = m.groups()
        if left in _LIGHT or right in _LIGHT or left == right:
            continue
        if max(zh_terms._entry(c)[0] for c in (left, right)) <= 9000:
            frames.append(left + right)
    # Independently attested one-character verbs. A letter inside a
    # recognised noun cannot carry the predicate of a clause.
    verbs = []
    for i, c in enumerate(query):
        if c in _LIGHT or not "一" <= c <= "鿿" or c in verbs:
            continue
        freq, pos = zh_terms._entry(c)
        if not 0 < freq <= 4500 or pos != "v":
            continue
        if any(
            zh_terms._entry(s)[1].startswith("n")
            for s in (query[max(0, i - 1) : i + 1], query[i : i + 2])
            if len(s) == 2
        ):
            continue
        verbs.append(c)
    return tuple(frames), tuple(verbs)


def phrase_bridge(query, heading, passage, support):
    """Resolve a broken word or a coordinated action on the same object.

    A near miss can be reconsidered when two independent predicates in
    the same order identify a *chapter*, or a compact verb and its object
    appear together in the paragraph. Never use a generated question as
    proof, or let isolated characters identify a book by themselves.
    """
    scope, _, _, detail, overlap, extra, equivalents = support
    if scope < 0.7 or not (extra >= 1.5 or equivalents and extra >= 1):
        return False
    domain, _, chapter = heading.partition(" · ")
    if overlap >= 0.72 and extra >= 2:
        if any(
            pair in passage and pair not in domain and pair[1] in chapter
            for pair in _predicate_frames(query)[0]
        ):
            return True
        # A predicate + object in the paragraph can bridge the missing
        # alternative of a choice. The chosen option must itself be shown.
        if "还是" in query and detail >= 0.65:
            before, _, after = query.partition("还是")
            if before and after:
                for label in (before[-1], after[0]):
                    if (
                        label not in _LIGHT
                        and label in passage
                        and (zh_terms._entry(label)[1].startswith(("a", "n")))
                        and any(
                            v in passage and v not in domain for v in _predicate_frames(query)[1]
                        )
                    ):
                        return True
    if chapter and detail < 1.5 and (overlap >= 0.55 or equivalents):
        common = [c for c in _predicate_frames(query)[1] if c in chapter and c in passage]
        return any(
            query.find(a) + 1 < query.find(b)
            and chapter.find(a) + 1 < chapter.find(b)
            and passage.find(a) < passage.find(b)
            for i, a in enumerate(common)
            for b in common[i + 1 :]
        )
    return False


# Evidence for a live merge. This deliberately asks for more than retrieval.
# A passage may still be a useful partial match when this score is zero.
_STAGES = re.compile(r"顺序|次序|先后|步骤|流程|哪一步|做完.{1,6}再")
_ORDER = re.compile(
    r"(?:先|开始|第一步|首先).{0,96}?(?:再|最后|接下来|接着|然后|下一步)|→|(?:[一二三123][.、）].{1,45}){2}"
)
_PLACE = re.compile(r"(?:往哪|哪边|哪里|在哪|放哪|摆哪|位置|朝哪|哪个方向)")
_DIRECTION = re.compile(
    r"左|右|上[部方面层边端侧下]|下[部方层边端侧]|中间|居中|侧[面边]|背[部面]|前[方后面]|后[方面]|向[一-鿿]|旁边|[内外]侧|中央|[放挂装置插]在|靠近|紧贴|正对|朝[一-鿿]|底部"
)

_VALUE = re.compile(
    r"\d|[一二三四五六七八九十百两半]\s*[个件种条块扇张人根颗步岁天周年月档斤克份勺时分秒度层次圈边位包倍只笔]"
)
_DICHOTOMY = re.compile(r"还是|抑或|相比|比起|区别|差别|优缺点")
_EXPLANATION = re.compile(r"意思|指什么|含义|定义|是什么|什么意思|什么叫|代表什么|是什么东西")
_EXPLAINS = re.compile(
    r"(?:表示|意思|指的?是|代表|通常|一般指|是[一指个]|叫作|也叫|称为|用来|意味着|指[一-鿿]{2}|[：:])"
)
_ASK_YN = re.compile(r"能(?:不?能|否)|可不可以|是否|会不会|该不该|需不需要|要不要|吗[？? ]*$")
_DECISION = re.compile(
    r"可以|不[要能用会宜可应是需要建]|建议|应[该当]|没有|只[需能要]|必须|通常|优先|避免|尽量|才[能可]|而非"
)
_LITERAL = re.compile(r"(?<![.0-9a-zA-Z])\d+(?:\.\d+)?(?![.0-9a-zA-Z])")
_DISTRIBUTION = re.compile(r"几([台把股层架根张样扇个块片斤次米笔种小时遍条颗勺圈只])")
_RESULT_MARK = re.compile(
    r"(?:的?意[思义]|定义|是指|指的是|称为|也叫|叫作|又名|代表|是[一种个在把用]|就是|意味着|表示)"
)
_HOW = re.compile(
    r"(?:如何|怎么|怎样|什么方法|什么办法|用什么|从哪|需要|应该)(?!回事)([一-鿿]{1,5})"
)


def direct_claim(query: str, title: str, text: str, words: tuple[str, ...]) -> bool:
    """Require evidence in one statement, not in unrelated list entries."""
    if _EXPLANATION.search(query):
        return bool(
            _RESULT_MARK.search(text)
            and any(w in text and w in title and _strength(w) >= 0.65 for w in words)
        )
    if _STAGES.search(query):
        return bool(_ORDER.search(text))
    if _AMOUNT.search(query):
        if tag := _DISTRIBUTION.search(query):
            return bool(re.search(r"[0-9一二三四五六七八九十两半]\s*" + tag[1], text))
        return bool(_RATIO.search(text) or _UNITS.search(text) or _TOTAL.search(text))
    if _DICHOTOMY.search(query):
        # The two labels must actually be contrasted in the text.
        return bool(re.search(r"相比|区别|不同|而非|前者|后者|各自|优于|相反", text))
    if _ASK_YN.search(query):
        # Connecting the clause to a decision prevents a nearby but
        # unrelated "can" in another sentence from earning the bonus.
        for line in _SENTENCE.split(text):
            if (
                _DECISION.search(line)
                and sum(w in line and _strength(w) >= 0.65 for w in words) >= 2
            ):
                return True
        return False
    chapter = title.split(" · ")[-1].casefold()
    if asked := _HOW.search(query):
        verb = asked[1][0]
        if verb not in _LIGHT and verb not in text:
            return False
        for word in words:
            if len(word) < 3 or word not in query[asked.start(1) :] or word in text:
                continue
            if not any(word[i : i + 2] in text for i in range(len(word) - 1)):
                return False
    # For open instructions, look for an original pair in the heading
    # and again in the instruction. A domain alone is not such a pair.
    shared = [f for f in _concepts(query, words)[0] if f[0] in chapter and f[0] in text]
    return _dismax(shared)[0] >= 1.9


def stated(query: str, passage: str) -> bool:
    """Check the expected *kind* of evidence on the visible passage."""
    if _STAGES.search(query) and not _ORDER.search(passage):
        return False
    if _PLACE.search(query) and not _DIRECTION.search(passage):
        return False
    if _AMOUNT.search(query) and not _VALUE.search(passage):
        return False
    if _EXPLANATION.search(query) and not _EXPLAINS.search(passage):
        return False
    if _ASK_YN.search(query) and not _DECISION.search(passage):
        return False
    return True


def partial_topic(query: str, title: str, text: str, words: tuple[str, ...]) -> bool:
    """Does a mixed result have a topic in common beyond its action?

    For a book referring to a different subject, overlap on its chapter
    alone is weak, e.g. two sports can share an entire action phrase.
    Only use this to withhold a relevance floor; keep the lexical score.
    """
    subject = title.partition(" · ")[0].casefold()
    visible = (title + "\n" + text).casefold()
    for word in words:
        if word in visible or len(word) < 2:
            continue
        count, tag = zh_terms._entry(word)
        if not 0 < count <= 1200 or not tag.startswith("n"):
            continue
        if any(word in group and any(v in visible for v in group) for group in _ACTIONS):
            continue
        if not any(c in visible for c in word):
            return False
        if (
            subject not in query
            and query.startswith(word)
            and word[-1:] == subject[-1:]
            and zh_terms._entry(subject)[1].startswith("n")
            and word[0] not in subject
        ):
            return False
    return True


def supporting_words(query: str, title: str, text: str, words: tuple[str, ...]) -> bool:
    """Only unambiguous original mentions can justify promoting a hit.

    Unknown compounds retain their head and at least one attested reading.
    A two-character subject cannot be covered solely by its last character.
    """
    visible = (title + "\n" + text).casefold()
    if set(_LITERAL.findall(query)) - set(_LITERAL.findall(visible)):
        return False
    for w in words:
        if w in visible or _strength(w) < 0.65:
            continue
        if w.isascii():
            if w not in re.sub(r"[\s‐‑–—-]+", "", visible):
                return False
            continue
        if any(w in group and any(v in visible for v in group) for group in _ACTIONS):
            continue
        if _STAGES.fullmatch(w) or _AMOUNT.fullmatch(w) or _PLACE.fullmatch(w):
            continue
        pos = zh_terms._entry(w)[1]
        if pos.startswith("n") and not (len(w) > 2 and w[-2:] in visible):
            return False
        if len(w) > 2 and any(w[i : i + 2] in visible for i in range(len(w) - 1)):
            continue
        core = [c for c in w if c not in _LIGHT and _strength(c) > 0.5]
        if core and not any(c in visible for c in core):
            return False
    if _DICHOTOMY.search(query):
        sides = _DICHOTOMY.split(query)
        for side in sides:
            if len(side) < 2:
                continue
            names = [w for w in words if w in side and _strength(w) >= 0.65]
            if names and not any(w in visible for w in names):
                return False
    return True


_COMPLEMENT = re.compile(
    r"(?:如何|怎么|怎样)[^，。！？?,]{0,14}?([一-鿿])(?:起来|出来|进去|下来|上去|下去|出去|回来|干净|完成|回去|走|开|掉)(?:啊|呢|才行)?[？? ]*$"
)
_INTERROGATIVE_HEAD = re.compile(r"(?:哪个|哪种|什么)([一-鿿])(?:上|里|中|呢|啊)?[？? ]*$")


@lru_cache(maxsize=256)
def requested_word(query: str) -> str:
    """Single predicate before a directional complement, or an asked-for noun."""
    if match := _COMPLEMENT.search(query):
        v = match[1]
        if v not in _LIGHT and zh_terms._entry(v)[1].startswith("v"):
            return v
    if match := _INTERROGATIVE_HEAD.search(query):
        freq, pos = zh_terms._entry(match[1])
        if 0 < freq < 12000 and pos.startswith("n"):
            return match[1]
    return ""


def topic_bonus(query: str, words: tuple[str, ...], title: str, passage: str) -> float:
    """Prefer a named subject and an independent task over incidental mentions."""
    domain, sep, chapter = title.casefold().partition(" · ")
    field = chapter if sep else domain
    visible = passage.casefold()
    terms, _, _ = _concepts(query, words)
    in_title = [f for f in terms if f[0] in field and not f[0].isascii()]
    weight, bits = _dismax(in_title)
    other, _ = _dismax(
        f
        for f in terms
        if not f[1] & bits and f[0] in visible and f[0] not in domain and not f[0].isascii()
    )
    # A number with its own object is a single, highly specific condition.
    # Do not reward the same numeral in an unrelated part of a document.
    amount = any(
        a + b in query
        and (a + b in field or a + b in visible)
        and zh_terms._entry(a)[1] == "m"
        and _strength(b) >= 0.65
        for a, b in zip(words, words[1:])
    )
    return 8 * min(3, weight) + 4 * min(4, other) + 14 * amount


def incompatible_subject(query: str, title: str, text: str, words: tuple[str, ...]) -> bool:
    """Suppress a high-confidence *different* topic in a rescue candidate.

    Subjective introductions, missing POS tags and uncertain segmentations
    are not blockers. Require a rare noun with neither a glyph bridge nor
    an alternate term, where the named book concerns a different object.
    """
    domain, _, _ = title.partition(" · ")
    shown = title + "\n" + text
    if domain not in query and not any(
        w in domain and len(w) > 1 and (_strength(w) > 0.5 or w in text) for w in words
    ):
        for word in words:
            count, pos = zh_terms._entry(word)
            if not (0 < count <= 1200 and pos in {"n", "ns", "nt", "nz", "nr"}):
                continue
            if word in shown:
                if pos == "nr":
                    continue
                break
            if any(
                w in title and len(w) >= 2 and _strength(w) >= 0.65 and not w.isascii()
                for w in words
            ) and (
                word.startswith(("能", "可", "应", "要", "该", "想", "需"))
                or word + "的" in query
                and not query.startswith(word + "的" + domain)
            ):
                continue
            if not any(c in shown for c in word[:-1]) and not any(
                word in group and any(v in shown for v in group) for group in _ACTIONS
            ):
                return True
            break
    for word in words:
        count, pos = zh_terms._entry(word)
        if (
            len(word) >= 3
            and pos in {"n", "ns", "nt", "nz"}
            and count <= 4000
            and not any(word[i : i + 2] in shown for i in range(len(word) - 1))
        ):
            return True
    return False


# In a long manual reconsider at most four small *verbatim* passages.
# Long postings can have dozens of incidental occurrences in the same
# page. Take the first occurrence of distinct terms before common ones.
def shortlist_window(query: str, title: str, body: str, words: tuple[str, ...]) -> str:
    if len(body) <= 150:
        return " ".join(body.split())
    terms, _, _ = _concepts(query, words)
    heading = title.casefold()
    terms = [v for v in terms if v[0] not in heading]
    if not terms:
        return body[:235]
    source = body[:12000]
    folded = source.lower()
    starts = [0]
    for token, _, _ in terms:
        at = folded.find(token)
        if at < 0 or any(0 <= at - s <= 86 for s in starts):
            continue
        start = max(0, at - 45)
        for m in _SENTENCE.finditer(source, start, at):
            start = m.end()
        starts.append(start)
        if len(starts) >= 5:
            break

    def fit(start: int):
        window = folded[start : start + 150]
        return _dismax(t for t in terms if t[0] in window)[0]

    start = max(starts, key=fit)
    return source[start : start + 235].replace("\n", " ").strip()
