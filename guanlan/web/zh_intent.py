"""Clause-aware Chinese query analysis for public how-to and explanation searches."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from guanlan.web import zh_local, zh_phrases, zh_qualifiers, zh_terms
from guanlan.web.zh_normalize import normalize

_WORDS = re.compile(r"[一-鿿]+|[a-z][a-z0-9.+-]*|\d+(?:\.\d+)?[a-z]+")
_SKIP = re.compile(
    r"[\x22\[\]:：|@/“”「」《》#(){}+=<>]|(?:19|20)\d{2}年|近期|官网|通知|政策|补贴|申请|预约|手续|交通|办理|法规|通告|行情|股票|公告|股价|规定|新闻|天气|预警|购票"
)
_ASK = re.compile(
    r"怎么|如何|什么|怎样|为何|为什么|能否|是否|能不能|要不要|可不可以|行不行|应[该当]|需要|区别|多少|几[个种分次天月岁]|哪|多[少久长大]|还是|步骤|原因|方法|办法|吗|[，,；;？?]"
)
_DIRECTION = re.compile(
    r"([一-鿿][上下进出回过起开])[来去](?=了?[呢啊么吗]?[，,。？?!！；; ]|[呢啊么吗]?$)"
)


@lru_cache(maxsize=128)
def directional_action(query: str) -> str:
    """Retain the verb in a directional complement such as 拆下来."""
    prompts = list(re.finditer("怎么|如何|怎样", query))
    if not prompts:
        return ""
    start = prompts[-1].end()
    for match in _DIRECTION.finditer(query, start):
        if match.start() > start + 17:
            break
        action = match[1]
        if zh_terms._entry(action)[1] == "v" and not re.search(
            r"[，,。；;]|不|别|避免|无需|防止|防范|禁止|阻止|没|以免", query[start : match.start()]
        ):
            return action
    return ""


_WHEN = re.compile(
    r"(?P<name>[一-鿿]{3,22}?)(?:里面|游戏中|的时候|中|里|时)?"
    r"(?:喊到|数到|叫到|听到|等到|到|在)?(?:什么时候|什么口令|什么信号|几点|几下|几次)"
    r"(?:才|就|会|可以|要|能)?(?P<phase>开始|停止|结束)(?P<action>[一-鿿]{2,7})[？? ]*"
)


@lru_cache(maxsize=256)
def _trigger(query: str) -> tuple[str, re.Pattern[str]] | None:
    m = _WHEN.fullmatch(query)
    if not m or _SKIP.search(query) or re.search(r"不|没|无|禁止", query):
        return None
    action = m["action"]
    # A generic human object may change to a pronoun in reported speech.
    if action.endswith("人") and zh_terms._entry(action[-2])[1].startswith("v"):
        action = action[:-1] + r"(?:人|我们|大家|别人|他们|对方|其他人)"
    pattern = re.compile(
        r"(?:当|每当|一旦|等到|听见|听到|发出|看到)[^，,。！？?!；;\n]{2,36}?"
        r"(?:时|之后|后|以后|为止|[”」])[,， ]?"
        r"(?:(?!不能|不要|不得|不可|还没|没有|禁止|不应)[一-鿿]){0,10}?" + m["phase"] + action
    )
    return m["name"], pattern


def asks_trigger(query: str) -> bool:
    return _trigger(query) is not None


def trigger_clause(query: str, title: str, body: str) -> str:
    """Bind the named activity, triggering signal and requested action in one passage."""
    spec = _trigger(query)
    if not spec:
        return ""
    name, pattern = spec
    body = body[:60000]
    for m in pattern.finditer(body):
        start = max(0, m.start() - 48)
        before = body[start : m.start()]
        boundary = max((before.rfind(c) for c in "。！？\n"), default=-1)
        if boundary < 0 and start:
            boundary = max((before.rfind(c) for c in "，,；;"), default=-1)
            if boundary < 0:
                boundary = len(before) - 1
        start += boundary + 1
        if re.search(r"错误示例|并非|反例", body[start : m.start()]):
            continue
        if name in title and body[start : m.start()].rstrip().endswith(("，", ",", "；", ";")):
            start = m.start()
        text = body[start : start + 150]
        if end := re.search(r"[。！？\n]", text[m.end() - start :]):
            text = text[: m.end() - start + end.end()]
        if name not in text:
            # A collection's title alone cannot bind an embedded, unrelated activity.
            if name not in title or re.search(
                r"合集|大全|汇总|精选|[、与和]|[一二三四五六七八九十\d]个",
                re.sub(r"^\s*\d+、", "", title).replace(name, ""),
            ):
                continue
        if not re.search(
            r"[?？]|不(?:应|要|可|得|能|会|是)|并非|错误示例|禁止|还没|没(?:有)?(?:停止|开始|结束)",
            text,
        ):
            return text.strip()
    return ""


_FIXED = re.compile(
    r"(?P<before>[一-鿿a-z0-9]{2,18}?)(?:保持|维持)?不(?P<post>变|动|调整|改变|改动)"
    r"(?=\s|[,，。;；！？?！]|时|的情况下|$)|"
    r"不(?P<pre>改变|调整|改动)(?P<after>[一-鿿a-z0-9]{2,14})(?=[,，。;；！？?！]|$)"
)
_BAN = zh_terms._SKIP | frozenset(
    (
        "自己 大家 目前 现在 刚刚 一直 同一 同一个 同样 一起 分别 还有 一下 是不是 行不行 为什么 有没有 如何 不同 "
        "能不能 不是 没有 不用 不能 怎么办 不会 不想 只想 怎么样 才能 用来 哪种 怎样 需要 朋友 左右 然后 "
        "总是 直接 已经 之后 时候 应当 容易 出现 才是 我家 这次 感觉 只要 就是 正常 想要 具体 常见 最后 "
        "东西 一般 平时 这样 那么 还要 应该 是否 回去 起来 出去 个人 最近 正在 经常 在家 家里 情况 每次 "
        "刚才 其他 可以 一部分 为了 什么 办法 同时 做到 还没 以外 发生 太多 哪些 比较 原来 可能 放在 出来 "
        "买了 第一次 新买 适合 里面 选择 建议 几个 一点 主要 哪个 购买 特别 对方 告诉 之前 一定 使用 希望 "
        "注意 为啥 合适 新手 初学 方法 时间 几次 只能 但是 另外 这么 一支 一周 两个 一个 这两个 无法 初学者 "
        "练习 几个月 "
    ).split()
)


@dataclass(frozen=True)
class Key:
    name: str
    offset: int
    weight: float
    pos: str


@dataclass(frozen=True)
class Intent:
    query: str
    keys: tuple[Key, ...]
    ranked: tuple[str, ...]
    subjects: tuple[str, ...]
    details: tuple[str, ...] = ()
    modifiers: tuple[tuple[str, re.Pattern[str]], ...] = ()
    pairs: tuple[tuple[str, str], ...] = ()
    fixed: tuple[tuple[str, str], ...] = ()
    requested: tuple[str, ...] = ()

    def keeps_fixed(self, text: str) -> bool:
        """Do not propose changing an explicitly fixed variable."""
        for _, variable in self.fixed:
            for occurrence in re.finditer(re.escape(variable), text):
                vicinity = text[max(0, occurrence.start() - 8) : occurrence.end() + 7]
                if not re.search(r"不(?:动|变|调整|改变|改动)|固定|维持|保持|不需要调整", vicinity):
                    return False
        return True

    def expanded(self, text: str) -> str:
        """Match an attributive 的 inside a compound without changing the excerpt."""
        for term, pattern in self.modifiers:
            if term not in text and pattern.search(text):
                text += "\n" + term
        if self.pairs and "着" in self.query:
            # A verb introducing an object may take an aspect or direction
            # complement. Do not strip a character off a noun or negative.
            for key in self.keys:
                if (key.pos.startswith("v") and key.name.endswith("着")
                    and key.name not in text and key.name[:-1]+"向" in text):
                    text += "\n"+key.name
        return text

    def compatible(self, text: str) -> bool:
        """Keep partial evidence but reject contradicting or wholly absent choices."""
        if not self.keeps_fixed(text):
            return False
        if not self.pairs:
            return True
        shown = self.expanded(text)
        if not re.search(r"还是|或者|区别|不同|差异|对比|分别|哪个|区分", self.query):
            # Asking about two parts of an object is narrower than asking
            # about the object. One part plus the specific action can still
            # be useful. A stray mention of either noun alone is not.
            nouns = {k.name for k in self.keys if k.pos.startswith("n")}
            partial = not self.requested or any(t in shown for t in self.requested)
            return all(
                (left in shown or right in shown) if partial else (left in shown and right in shown)
                for left, right in self.pairs
                if left in nouns
                and right in nouns
                and (left in self.details or right in self.details)
            )
        return all(left in shown or right in shown for left, right in self.pairs)

    def matches(self, text: str) -> set[str]:
        """Check literal terms in case-folded, visible text without scoring qualifiers."""
        text = self.expanded(text)
        hit = set()
        for k in self.keys:
            t = k.name
            if k.pos == "eng":
                if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", text):
                    hit.add(t)
                elif t[0].isalpha():
                    return set()
            elif t in text:
                hit.add(t)
        if not hit.intersection(self.subjects) or len(hit) < 2:
            return set()
        distinct = {t for t in hit if not any(t in w and t != w for w in hit)}
        if not distinct.intersection(self.subjects):
            return set()
        if self.details and not distinct.intersection(self.details):
            # A specific multi-character name plus two independent matches
            # is stronger than an incidental, uncommon word in a later clause.
            explicit = len(distinct) >= 4 and distinct.intersection(self.requested)
            if not explicit and (
                len(distinct) < 3 or not any(len(t) >= 3 and t in distinct for t in self.subjects)
            ):
                return set()
        if len(distinct) < 2 or len(distinct.intersection(self.ranked[:5])) < 2:
            return set()
        # Two adjacent words at the start of a prompt may describe only
        # the setting, not the named object or the operation being sought.
        if len(self.keys) >= 4 and not any(k.name in hit for k in self.keys[2:]):
            return set()
        return distinct

    def evidence(self, title: str, snippet: str) -> float:
        """Measure co-occurrence on one visible result. Never bridge two cards."""
        heading = normalize(title[:200])
        visible = normalize(snippet[:150])
        text = heading + "\n" + visible
        distinct = self.matches(text)
        if not distinct or not self.compatible(text):
            return 0.0
        # A topical headline next to boilerplate is not passage evidence.
        body_tokens = self.expanded(visible)
        in_body = {t for t in distinct if t in body_tokens}
        if not in_body or (
            len(self.keys) >= 4
            and len(in_body) == 1
            and not in_body.intersection(self.details or self.subjects)
        ):
            return 0.0
        plan = zh_qualifiers._plan(self.query)
        if any(stem in text and not negative.search(text) for stem, negative in plan.negatives):
            return 0.0
        if plan.quantities:
            found = zh_qualifiers._quantities(text)
            if any(zh_qualifiers._fit(need, found) < -0.5 for need in plan.quantities):
                return 0.0
        from guanlan.web import zh_focus

        if zh_focus.opposite(self.query, text) or not zh_focus.conditions_met(
            self.query, title, snippet[:150]
        ):
            return 0.0
        total = sum(max(1, k.weight) for k in self.keys if k.name in self.ranked)
        covered = sum(
            max(1, k.weight) for k in self.keys if k.name in self.ranked and k.name in distinct
        )
        return min(
            1.0, 0.62 + 0.38 * covered / total + 0.05 * any(t in heading for t in self.subjects)
        )

    def text(self, limit: int = 4) -> str:
        keep = set(self.ranked[:limit])
        return " ".join(k.name for k in self.keys if k.name in keep)


def keywords(query: str, limit: int = 4) -> str:
    """Shorten long colloquial prompts only when protected constraints survive."""
    if len(query) < 18 or not (intent := analyze(query)) or len(intent.keys) < 3:
        return ""
    words = intent.text(limit)
    if any(t not in words for t in zh_terms._GUARD.findall(query.casefold())):
        return ""
    if intent.fixed or re.search(
        r"(?:[一二两三四五六七八九十百千]+[次个支颗天年岁月人分米度张段只]|只有|除了|必须|只能|禁止|排除|不能|没有|不用|无需|不要)",
        query,
    ):
        return ""
    if not set(intent.subjects).intersection(words.split()):
        return ""
    return words


def _cut(s: str, known: frozenset[str], seen: frozenset[str]) -> list[tuple[int, str]]:
    # A one-character conjunction has a low standalone cost, unlike unknown characters
    # inside an object. Share the immutable word-frequency table already used by search.
    n = len(s)
    cost = [0.0] * (n + 1)
    ends = list(range(1, n + 1))
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, min(n + 1, i + 7)):
            w = s[i:j]
            freq, tag = zh_terms._entry(w)
            if len(w) == 1:
                c = (
                    4.5
                    if w
                    in "的了是地里上我其把将给用让在不想又有再时买没与按都能从被能才跟该和刚多并还吗先也就往去中后"
                    else min(11.0, 17.5 - math.log(max(1, freq)))
                    if freq
                    else 13.0
                )
                # After a how-question a transitive verb can stand on its
                # own. Preserve the following noun even when that verb plus
                # the noun's first character is also an indexed action.
                if (
                    tag == "v"
                    and i >= 2
                    and s[i - 2 : i] in {"如何", "怎样", "怎么"}
                    and j + 1 < n
                    and ends[j] > j + 1
                    and zh_terms._entry(s[j : ends[j]])[1].startswith("n")
                ):
                    c = min(c, 4.5)
            elif w in known:
                c = min(17.0 - math.log(max(1, freq)), 11.75) - min(2, len(w) - 2)
            elif freq:
                c = 17.2 - math.log(freq)
            elif w in seen:
                c = 16.3
            else:
                continue
            if j == i + 1 or c + cost[j] < cost[i]:
                cost[i], ends[i] = c + cost[j], j
    i = 0
    result = []
    while i < n:
        j = ends[i]
        if j == i + 1 and zh_terms._entry(s[i])[0] < 5000:
            while j < n and ends[j] == j + 1 and zh_terms._entry(s[j])[0] < 4500:
                j += 1
        if j > i + 1:
            result.append((i, s[i:j]))
        i = j
    # A low-frequency nominal suffix between tokens often distinguishes the
    # object from an unrelated homograph. Do not absorb a time adjunct or a
    # verb in a serial construction. Require a complete following token.
    for idx in range(len(result) - 1):
        start, base = result[idx]
        end = start + len(base)
        if result[idx + 1][0] != end + 1 or not zh_terms._entry(base)[1].startswith("n"):
            continue
        freq, pos = zh_terms._entry(s[end])
        if pos in {"n", "nr", "ng"} and 0 < freq < 5000:
            result[idx] = (start, s[start : end + 1])
    return result


@lru_cache(maxsize=256)
def analyze(query: str) -> Intent | None:
    if (
        not 14 <= len(query) <= 110
        or _SKIP.search(query)
        or not _ASK.search(query)
        or not re.search(r"[一-鿿]{2}", query)
    ):
        return None
    if zh_local.analyze(query):
        return None
    q = normalize(query)
    if _SKIP.search(q):
        return None
    known, seen = zh_phrases._lexemes(q)
    _, counts, titles = zh_phrases._vocabulary(q)
    terms = {}
    for block in _WORDS.finditer(q):
        w = block[0]
        if w.isascii():
            if len(w) >= 2 and w not in terms:
                terms[w] = Key(w, block.start(), 5.75 if w[0].isalpha() else 2, "eng")
            continue
        for i, t in _cut(w, known, seen):
            offset = block.start() + i
            freq, tag = zh_terms._entry(t)
            # Titles also teach verb-object collocations. Prefer the object
            # if it is independently attested, the collocation has no POS
            # and the initial verb is much less specific than that object.
            if (
                not tag
                and len(t) >= 3
                and t[1:] in known
                and t[0] in "养玩穿戴练种学弹画写做用修装喂给把拿搭买看听读"
                and counts.get(t[1:3], 0) > 2 * counts.get(t[:2], 0)
            ):
                t, offset = t[1:], offset + 1
                freq, tag = zh_terms._entry(t)
                tag = tag or "n"
            if t in terms or t in _BAN:
                continue
            # A rare compound must occur in a real heading, not just across
            # a word boundary in prose. Extra weight for an explicit tool
            # or object before a disposal / coordination marker.
            specialist = not tag and t in titles
            instrument = (
                specialist
                and offset > 0
                and q[offset - 1] in "用拿靠把给将"
                and q[offset + len(t) :].startswith(tuple("把将来去给和与、在时的，"))
            )
            if specialist:
                tag = "nz"
            if (
                not tag
                and len(t) >= 3
                and zh_terms._entry(t[:-1])[1].startswith("n")
                and zh_terms._entry(t[-1])[1] in {"n", "nr", "ng"}
            ):
                tag = "n"
            # Page collocations can join a time/place adjunct to a verb.
            # Do not mistake these for the name of the thing being sought.
            if not tag and len(t) >= 3 and zh_terms._entry(t[:-1])[1] in {"t", "f", "s"}:
                continue
            if tag in {"m", "q", "r", "c"}:
                continue
            if tag in {"d", "r", "p", "c", "u", "uj", "m", "q", "t", "f"} and t not in known:
                continue
            noun = tag.startswith("n")
            score = (
                1.4
                + min(2, len(t) - 2) * 0.75
                + 1.1 * (t in known)
                + 0.6 * (t in seen)
                + (0.9 if noun else 0.3 if tag.startswith("v") else 0)
            )
            if freq:
                score += min(1.25, max(-1.45, (7.8 - math.log(freq)) * 0.48))
            if not freq and t not in known:
                score -= 0.45
            if specialist:
                score += 2.3 if instrument else 0.7
            if noun and len(t) == 2:
                # Log document frequency downweights generic shared nouns.
                score += min(1.1, max(-1.5, 0.48 * math.log(120 / (counts.get(t, 0) + 4))))
            if offset <= 3:
                score += 1.25
            if re.search("怎么|如何|怎样|什么|为什么", q[max(0, offset - 5) : offset]):
                score += 0.5
            terms[t] = Key(t, offset, score, tag)
    # The verb after a question word identifies the requested operation.
    # An immediately preceding 用 + one-character noun can otherwise vanish
    # entirely in tokenization. Keep this as a phrase, never a bare character.
    prompt = list(re.finditer("怎么|怎样|如何", q))
    requested: tuple[str, ...] = ()
    if prompt:
        start = prompt[-1].end()
        if operation := directional_action(q):
            # Do not let a common directional suffix outrank the action.
            offset = q.index(operation, start)
            terms[operation] = Key(operation, offset, 4.6, "v")
            terms = dict(sorted(terms.items(), key=lambda pair: pair[1].offset))
        requested = tuple(
            k.name
            for k in terms.values()
            if k.offset >= start and k.pos in {"v", "vn"} and k.weight >= 2.6
        )
        for verb in requested:
            end = terms[verb].offset
            prefix = q[end - 2 : end]
            if (
                end >= start + 2
                and prefix.startswith("用")
                and zh_terms._entry(prefix[-1])[1].startswith("n")
                and not re.search(r"不|别|没|无需|避免", q[start : end - 2])
            ):
                terms.setdefault(prefix, Key(prefix, end - 2, 2.8, "instrument"))
                terms = dict(sorted(terms.items(), key=lambda pair: pair[1].offset))
    if len(terms) < 2:
        return None
    rank = tuple(sorted(terms, key=lambda t: -terms[t].weight)[:8])
    # Prefer subject nouns near the start to incidental settings or actions.
    early = tuple(
        t
        for t in rank[:5]
        if terms[t].offset < max(6, len(q) // 3) and terms[t].pos not in {"t", "s", "v"}
    )
    # Protect long head nouns ("低音提琴" cannot be inferred from a
    # reference to tempo), then use the strongest noun before the action.
    head = next(
        (
            k.name
            for k in terms.values()
            if (k.offset < 5 or (k.offset < 9 and q[k.offset - 2 : k.offset].startswith("的")))
            and len(k.name) >= 3
            and (k.pos.startswith("n") or k.name in known or k.pos == "eng")
        ),
        None,
    )
    named = [
        t
        for t in rank[:5]
        if terms[t].offset < max(14, len(q) // 2) and terms[t].pos.startswith("n") and t in known
    ]
    nouns = tuple(t for t in rank if terms[t].pos.startswith("n"))
    # A preposed place, season or measurement can outrank the actual object.
    # An explicit disposal construction introduces the object after the verb.
    if not head:
        head = next(
            (
                name
                for name in nouns
                if len(name) >= 3
                and re.search(r"(?:怎么|如何|怎样|可以|还能)[给把将]$", q[: terms[name].offset])
            ),
            None,
        )
    subjects = (head,) if head else tuple(named[:1]) or (early or nouns or rank)[:2]
    # A shared setting (a balcony, a screen) can occur in unrelated tasks.
    # Require a distinguishing object when a long question also supplies one.
    details = tuple(
        t
        for t in rank[:6]
        if terms[t].pos.startswith("n")
        and (len(t) >= 3 or 0 < counts.get(t, 0) <= 100)
        and terms[t].weight >= 3.3
    )
    if details and len(terms) >= 4:
        if all(t not in details and counts.get(t, 0) > 400 for t in subjects):
            subjects = tuple(dict.fromkeys((*subjects, *details[:1])))
    else:
        details = ()
    modifiers = []
    for word in subjects:
        if (
            len(word) >= 3
            and word in known
            and word[:-1] in known
            and zh_terms._entry(word[-1])[1].startswith("n")
        ):
            modifiers.append((word, re.compile(re.escape(word[:-1]) + r"[一-鿿]?的" + word[-1])))
    ordered = tuple(terms.values())
    pairs = tuple(
        (left.name, right.name)
        for left, right in zip(ordered, ordered[1:])
        if left.name not in right.name
        and right.name not in left.name
        and re.fullmatch(
            r"(?:和|与|、|还是|以及|及|跟|或者|再|然后|还有)(?:[两双各个]|怎么|怎样|如何){0,2}",
            q[left.offset + len(left.name) : right.offset],
        )
    )
    fixed = []
    for match in _FIXED.finditer(q):
        expr = match["before"] or match["after"]
        variable = next((t for t in sorted(terms, key=len, reverse=True) if expr.endswith(t)), "")
        if variable:
            fixed.append((match["post"] or match["pre"], variable))
    return Intent(
        query, ordered, rank, subjects, details, tuple(modifiers), pairs, tuple(fixed), requested
    )


_CLAUSE_START = re.compile(r"(?:[。！？；…\n]+[”’）】]?\s*|[，,：]\s*)")


@lru_cache(maxsize=256)
def concepts(query: str, words: tuple[str, ...]) -> tuple[tuple[str, float], ...]:
    """Identify independent terms for first-stage retrieval, not proof.

    A substring spanning a noun and an adjacent verb can be rarer than
    either word alone. A character-level inverted index rewards such an
    accident unless legitimate boundaries get their own vote.
    """
    known, counts, titles = zh_phrases._vocabulary(query)
    plan = analyze(query)
    if not words or (not known and not titles):
        return ()
    pool = dict.fromkeys(words)
    if plan:
        pool.update(dict.fromkeys(t.name for t in plan.keys if t.weight >= 2.7))
    # A phrase learned from headings can repair a split inside a long noun.
    for w in sorted(known, key=lambda v: (-len(v), v)):
        if len(w) >= 3 and any(w[i : i + 2] in t for t in words for i in range(len(w) - 1)):
            pool[w] = None
    out = []
    for word in pool:
        if word in _BAN or word not in query or word.isascii():
            continue
        freq, tag = zh_terms._entry(word)
        if tag in {"m", "t", "f", "d", "r", "q", "p", "c", "u", "a", "b"}:
            continue
        if (
            word not in known
            and word not in titles
            and not (word in words and (len(word) > 2 or tag.startswith(("n", "v"))))
        ):
            continue
        n = min((counts.get(word[i : i + 2], 0) for i in range(len(word) - 1)), default=0)
        if not n or (n > 1600 and len(word) == 2) or (freq > 25000 and len(word) == 2):
            continue
        at = query.find(word)
        if any(word != v and word in v and v in known for v in pool):
            continue
        ask = re.search(
            r"(?:如何|怎么|怎样|能否|要不要|需要|还要|用不用|能不能|是否)(?:再|去|做|用|把|给)?$",
            query[max(0, at - 6) : at],
        )
        value = 2 + 1.3 * (word in known) + 1.0 * (word in titles)
        value += 2 * (n <= 120) + 1.8 * (len(word) > 2) + 2.4 * bool(ask)
        out.append((word, value))
    return tuple(sorted(out, key=lambda x: -x[1])[:8])


def window(intent: Intent, title: str, body: str) -> tuple[float, str]:
    """Keep one contiguous passage. Evaluate actual visible conditions, never pool hits."""
    import bisect
    import heapq

    from guanlan.web import zh_focus

    heading = normalize(title)
    text = body[:60000]
    full = intent.expanded(heading + "\n" + normalize(text))
    if not any(t in full for t in intent.subjects):
        return -100.0, ""
    found = {k.name: max(k.weight, 1.0) for k in intent.keys if k.name in full}
    if len(found) < 2:
        return -100.0, ""
    q = intent.query
    if len(text) > 150:
        # Use source offsets; normalization may change the length of a string.
        # Include preceding clauses for a pronoun or an action with an omitted subject.
        bounds = [0] + [m.end() for m in _CLAUSE_START.finditer(text)]
        start = {0}
        terms = re.compile(
            "|".join(map(re.escape, sorted(found, key=lambda t: (-len(t), t)))), re.I
        )
        matches = list(terms.finditer(text))
        if len(matches) > 72:
            matches = heapq.nlargest(
                72,
                matches,
                key=lambda m: (
                    found.get(m[0].casefold(), 1) * (0.15 if m[0].casefold() in heading else 1)
                ),
            )
        for m in matches:
            i = bisect.bisect_right(bounds, m.start()) - 1
            for j in range(max(0, i - 2), i + 1):
                if m.end() - bounds[j] <= 140:
                    start.add(bounds[j])
    else:
        start = {0}
    shortlist = []
    for offset in sorted(start):
        excerpt = " ".join(text[offset : offset + 330].split())
        shown = intent.expanded(normalize(excerpt[:150]))
        if len(shown) < 21:
            continue
        hit = {k for k in found if k in shown}
        if not hit or not any(t in shown or t in heading for t in intent.subjects):
            continue
        coverage = sum(found[t] * (0.32 if t in heading else 1) for t in found if t in hit)
        score = (
            coverage
            + 2.5 * bool(zh_focus._STEP.search(shown))
            + 2 * bool(zh_focus._NUMBER.search(shown))
        )
        if not offset or text[offset - 1] not in "，,：":
            score += 1.6
        shortlist.append((score, -offset, excerpt))
    best = (-100.0, "")
    for base, order, excerpt in heapq.nlargest(8, shortlist):
        shown = excerpt[:150]
        support = intent.evidence(title, shown)
        if not support or not zh_focus.capacity_matches(q, shown):
            continue
        grade = zh_focus._grade(q, shown, first=zh_focus._BOUNDARY.split(shown, 1)[0])
        if grade < -9:
            continue
        score = base + grade + support * 14 + zh_qualifiers.adjustment(q, title, shown) * 2
        if score > best[0]:
            best = score, excerpt
    return best


_LIST_START = re.compile(r"(?m)(?:^|(?<=[。！？：；]))[ \t]*(?=1[.、）)](?!\d)|①|第一步)")
_LIST_MARKER = re.compile(r"(?<![\d.])([1-9])[.、）)](?!\d)|([①-⑨])|第([一二三四五六七八九])步")
_LIST_END = re.compile(
    r"(?:\n|[。！？])\s*(?=第[一二三四五六七八九\d]+(?:种|套|例|节|法)|方法[一二三四五六七八九\d]|1[.、）)](?!\d)|①|第一步)"
)


def complete_steps(intent: Intent, title: str, body: str, current: str) -> str:
    """Recover the start of a short procedure, stopping before a second method."""
    from guanlan.web import zh_focus

    if not zh_focus._HOW.search(intent.query) or not _LIST_MARKER.search(current[:150]):
        return ""
    floor = intent.evidence(title, current)
    # The opening visible step must belong to this sequence. Identical
    # numbering alone cannot connect two alternatives on the same page.
    first = _LIST_MARKER.search(current[:150])
    assert first is not None
    anchor = "".join(current[first.start() :].split())[:9]
    if len(anchor) < 6:
        return ""
    best = (floor, "")
    # Inline images may disappear between a sentence and the next numeral.
    # Only re-space consecutive markers. Never infer a missing step or
    # compress a procedure that cannot be shown in full.
    for idx, start in enumerate(_LIST_START.finditer(body[:60000])):
        if idx >= 16:
            break
        pos = start.end()
        raw = body[pos : pos + 220]
        if stop := _LIST_END.search(raw):
            raw = raw[: stop.start() + 1]
        prefix = body[max(0, pos - 50) : pos]
        if (
            len(raw) > 180
            or zh_focus._WARNING.search(prefix + raw)
            or _UNSAFE_GAP.search(prefix + raw)
            or _NEW_CASE.search(raw)
        ):
            continue
        items = list(_LIST_MARKER.finditer(raw))
        if len(items) < 3 or not zh_focus._DO.search(raw) or anchor not in "".join(raw.split()):
            continue
        family = items[0].lastindex
        digits = (
            "123456789" if family == 1 else "①②③④⑤⑥⑦⑧⑨" if family == 2 else "一二三四五六七八九"
        )
        if (
            any(m.lastindex != family or m[family] != c for c, m in zip(digits, items))
            or len(items) > 9
        ):
            continue
        steps = [
            raw[x.start() : y.start() if y else None].strip()
            for x, y in zip(items, items[1:] + [None])
        ]
        snippet = " ".join(" ".join(steps).split())
        if not 28 <= len(snippet) <= 150 or any(len(s) < 5 for s in steps):
            continue
        if not zh_focus.capacity_matches(intent.query, snippet):
            continue
        score = intent.evidence(title, snippet)
        if score and score >= floor and (not best[1] or score > best[0]):
            best = score, snippet
    return best[1]


_SENTENCE = re.compile(r"[^。！？!?\n]+(?:[。！？!?][”’」』】]?|(?=\n|$))")
_NEW_TOPIC = re.compile(r"(?m)^\s*(?:问[:：]|Q[:：\d]|第.{1,5}(?:种|例|案|题)|.{2,56}[?？]$)")
_NEW_CASE = re.compile(
    _NEW_TOPIC.pattern + r"|"
    r"(?:岁(?:以[上下]|组|以下)?|月龄|周岁|个月大|儿童组|成人组|初学组|进阶组)"
)
_DEPENDENT = re.compile(
    r"^(?:相反|反之|上述|否则|但是|但若|但是如果|可见|因此|此时|前者|后者|第二种|除非|也就是说|在此基础上|除了这种|换句话说|此法|接着再)"
)
_UNSAFE_GAP = re.compile(
    r"(?:不适用|切忌|严禁|警告|仅限|禁止|不要这样|错误示范|错误做法|下列例外|例外情况|注意[：:]|"
    r"推荐阅读|相关阅读|上一篇|下一篇|相关问题|https?://|[|｜]\s)"
)


@lru_cache(maxsize=192)
def definition_pattern(name: str) -> re.Pattern[str]:
    """Bind the explanation to this headword, not to another entry in a list."""
    token = re.escape(name)
    if name.isascii():
        token = rf"(?<![a-z0-9]){token}(?![a-z0-9])"
    closing = r"[”’】」』]?"
    return re.compile(
        rf"(?:[一-鿿]{{2}}[（(]\s*{token}\s*[）)]|"
        rf"(?:称(?:之)?[为作]|也叫|俗称|简称|叫[做作])\s*[“‘【「『]?{token}{closing}(?=[。，；、\s]|$)|"
        rf"{token}{closing}\s*(?:[（(][一-鿿]{{2,12}}[）)]|"
        r"[，,]?\s*(?:(?:通常|一般|本来|原本|其实|主要|也|又|就)?"
        r"(?:是(?!否|不|什|啥|哪|很|怎么|如何|一个好|比较)|[泛特专]?指(?:的?是)?|意为|意思是|代表|表示|"
        r"又称|俗称|也叫|简称|中文称|系一种|由.{2,32}(?:组成|混合|组合|制成|构成)|即为?)|"
        r"[:：](?!\s*(?:什么|如何|怎么|哪))|[。]\s*其.{0,6}(?:特征|特点|含义))"
        r"(?=[^？?。\n]{4,})))",
        re.I,
    )


_GLOSSARY = re.compile(r".{0,28}(?:名词解释|术语(?:解释|表|大全|释义)?)[：: ]*$")
_HEADWORD = re.compile(r"^(?:\d{1,3}[.、] *)?([一-鿿a-zA-Z0-9· ]{1,16})[：:]")


def _listed_gloss(query: str, title: str, content: str, field: str, name: str) -> str:
    """Preserve a short section heading and its own complete glossary item."""
    from guanlan.web import zh_focus

    heading = ""
    count = 0
    for item in content.splitlines():
        if heading and (key := _HEADWORD.match(item)):
            if key[1].strip().casefold() == name:
                excerpt = heading + (" … " if count else " ") + item
                if (
                    16 <= len(excerpt) <= 150
                    and not re.search(r"[?？]", item)
                    and not _UNSAFE_GAP.search(item)
                    and not zh_focus._PROMO.search(item)
                    and definition_pattern(name).search(item)
                    and zh_focus.conditions_met(query, title, excerpt)
                ):
                    return excerpt
            if not _UNSAFE_GAP.search(item) and not _NEW_CASE.search(item):
                count += 1
                continue
        # A paragraph without a label ends the scope of this glossary.
        heading = item if field in item.casefold() and _GLOSSARY.fullmatch(item) else ""
        count = 0
    return ""


def gloss(query: str, title: str, body: str) -> str:
    """Prefer a literal in-text gloss of the requested term over a nearby definition.

    If the heading lacks the field, show the earlier statement identifying
    it as well. Never infer the field from the URL or an unrelated section.
    """
    from guanlan.web import zh_focus as focus

    plan = zh_qualifiers._plan(query)
    if (
        not re.search(r"什么[意叫是]|是什么|指什么|怎么理解|啥意思|是指|定义", query)
        or plan.negatives
        or plan.quantities
        or plan.wanted
    ):
        return ""
    keys = focus.words(query)
    if not 1 <= len(keys) <= 2 or not 2 <= len(keys[-1]) <= 28:
        return ""
    name = keys[-1]
    content = body[:60000]
    low = content.casefold()
    if name not in low:
        return ""
    field = keys[0] if len(keys) == 2 and keys[0] not in title.casefold() else ""
    occurrences = low.count(field) if field else 0
    if field and not occurrences:
        return ""
    if field and ("名词解释" in content or "术语" in content):
        if listed := _listed_gloss(query, title, content, field, name):
            return listed
    definition = definition_pattern(name)
    context = ""
    start = 0
    found = ""
    for sentence in _SENTENCE.finditer(content):
        line = sentence[0].strip()
        if (
            not 12 <= len(line) <= 150
            or line.endswith(("?", "？"))
            or _DEPENDENT.search(line)
            or _NEW_CASE.search(line)
            or _UNSAFE_GAP.search(line)
            or focus._PROMO.search(line)
        ):
            continue
        text = line.casefold()
        if name in text and definition.search(text):
            excerpt = line
            if field and field not in text:
                gap = content[start : sentence.start()]
                if (
                    not context
                    or len(gap) > 2200
                    or "\n\n" in gap
                    or _NEW_TOPIC.search(gap)
                    or _UNSAFE_GAP.search(gap)
                ):
                    continue
                excerpt = context + (" … " if gap else "") + line
            if 16 <= len(excerpt) <= 150 and focus.conditions_met(query, title, excerpt):
                if excerpt == line:
                    return excerpt
                found = found or excerpt
        if (
            field
            and field in text
            and len(line) <= 76
            and occurrences >= 2
            and re.search(r"属于|是(?:一|指)|称[为作]|定义|发源于", line)
        ):
            context, start = line, sentence.end()
    return found


def coordinated(intent: Intent, title: str, body: str, current: str) -> tuple[float, str]:
    """Extract two complete, nearby statements from the same article, in order.

    Only consider explicitly coordinated aspects of the question. Never splice
    different pages, questions, age groups, or a condition and its consequence.
    The displayed text (including the omission) must still pass the usual checks.
    """
    import heapq

    from guanlan.web import zh_focus

    shown = current[:150].casefold()
    fragmented = bool(_DEPENDENT.search(shown) or re.search(r"\s[|｜]\s|https?://", shown))
    pending = [(a, b) for a, b in intent.pairs if fragmented or not (a in shown and b in shown)]
    if not pending:
        return -100.0, ""
    q = intent.query
    content = body[:60000]
    lower = content.casefold()
    pairs = [(a, b) for a, b in pending if a in lower and b in lower]
    if not pairs:
        return -100.0, ""
    terms = {t for pair in pairs for t in pair}
    rows: dict[str, list[tuple[float, int, int, str]]] = {term: [] for term in terms}
    for sentence in _SENTENCE.finditer(content):
        literal = sentence[0].strip()
        if not 14 <= len(literal) <= 131 or literal.endswith(("？", "?")):
            continue
        normalized = literal.casefold()
        sides = [term for term in terms if term in normalized]
        if (
            not sides
            or _DEPENDENT.search(literal)
            or _NEW_CASE.search(literal)
            or _UNSAFE_GAP.search(literal)
        ):
            continue
        if not (
            zh_focus._STEP.search(literal)
            or zh_focus._ADVICE.search(literal)
            or zh_focus._NUMBER.search(literal)
            or zh_focus._CAUSE.search(literal)
            or re.search("具有|特点|适合|用于|主要|相对|通常|一般|宜|容易", literal)
        ):
            continue
        if zh_focus.opposite(q, literal) or not zh_focus.capacity_matches(q, literal):
            continue
        grade = zh_focus._grade(q, literal, first=literal)
        if grade < -6:
            continue
        matched = intent.expanded(normalized)
        grade += sum(max(1, k.weight) for k in intent.keys if k.name in matched)
        for term in sides:
            rows[term].append((grade, -sentence.start(), sentence.end(), literal))
    best = (-100.0, "")
    for a, b in pairs:
        for one in heapq.nlargest(4, rows[a]):
            for two in heapq.nlargest(4, rows[b]):
                left, right = sorted((one, two), key=lambda row: row[2])
                gap = -right[1] - left[2]
                if gap < 0 or gap > 1400 or len(left[3]) + len(right[3]) > 147:
                    continue
                between = content[left[2] : -right[1]]
                if _NEW_CASE.search(between) or _UNSAFE_GAP.search(between):
                    continue
                excerpt = left[3] + (" … " if gap else "") + right[3]
                support = intent.evidence(title, excerpt)
                if support and zh_focus.capacity_matches(q, excerpt):
                    value = left[0] + right[0] + 14 * support - gap / 300
                    if value > best[0]:
                        best = value, excerpt
    return best


def plausible(query: str, title: str, excerpt: str) -> bool:
    """Do not let a shared action/setting rescue an unrelated fallback result."""
    from guanlan.web import zh_focus

    if len(query) < 8 or _SKIP.search(query) or zh_local.analyze(query):
        return True
    heading = normalize(title)
    text = heading + "\n" + normalize(excerpt[:150])
    parsed = zh_qualifiers._plan(query)
    if parsed.definition and parsed.terms:
        target = parsed.terms[-1]
        if re.fullmatch(r"[一二三四五六七八九十百零\d]{2,}[一-鿿]{1,4}", target):
            if (
                target not in text
                and target.translate(str.maketrans("零一二三四五六七八九", "0123456789"))
                not in text
            ):
                return False
    plan = analyze(query)
    if plan:
        text = plan.expanded(text)
        if len(plan.subjects) == 1:
            subject = plan.subjects[0]
            # Permit a compound split between title and body, or a specific
            # named object in the result supported by several other matches.
            if not zh_focus._covers(subject, text) and not (
                any(len(t) >= 3 and t in text for t in plan.details)
                and sum(t in text for t in zh_focus.anchors(query)) >= 2
            ):
                return False
        elif plan.details and not any(zh_focus._covers(t, text) for t in plan.details):
            if not any(len(t) >= 3 and t in text for t in plan.subjects):
                return False
    words = tuple(t for t in zh_focus.words(query) if t not in _BAN)
    if len(words) < 2:
        return True
    terms = set(words)
    if plan:
        terms.update(plan.ranked)
    covered = {t for t in terms if zh_focus._covers(t, text)}
    if any(len(t) >= 3 for t in covered) or len(covered) >= 3:
        return True
    # A lone generic token, or a pair of locatives and verbs occurring
    # only in the body, cannot identify the object being asked about.
    if len(covered) < 2:
        # A pair of out-of-vocabulary actions can share an object.
        # Require the topic, one whole operation, and the other verb
        # close to the same object (V-O or O-V) in the source.
        if covered:
            for term in terms - covered:
                if len(term) % 2 or not re.fullmatch(r"[一-鿿]{4,8}", term):
                    continue
                middle = len(term) // 2
                first, second = term[:middle], term[middle:]
                if (
                    first[1:] == second[1:]
                    and all(zh_terms._entry(t[0])[1] == "v" for t in (first, second))
                    and any(t in text for t in (first, second))
                    and all(
                        re.search(t + "|" + t[1:] + r"[一-鿿]{0,2}" + t[0], text)
                        for t in (first, second)
                    )
                ):
                    return True
            # Two adjacent operations may form a single unknown word.
            # Require multiple rare matching bigrams, including a term
            # independent of the word we have already identified.
            counts = zh_phrases._statistics(query)[1]
            rare = [t for t in zh_focus.terms(query) if 0 < counts.get(t, 0) < 40 and t in text]
            if len(rare) >= 3 and any(all(t not in c for c in covered) for t in rare):
                return True
        return bool(covered and words[0] in heading and words[0] in covered)
    return any(
        t in heading or zh_terms._entry(t)[1] not in {"s", "d", "f", "v", "p", "r", "u", "t"}
        for t in covered
    )
