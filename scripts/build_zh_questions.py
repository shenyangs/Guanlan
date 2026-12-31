"""Generate and validate small, contentless question postings offline.

Input is exactly the redistributable manuals table. Each span has its own
source pointer. A surface form must retrieve the same manual again in a
separate search of the unexpanded index. No user searches or evaluation
files participate. No generated prose is shipped or exposed to the reader.
"""

from __future__ import annotations

import re
import sqlite3
import zlib
from collections import Counter
from dataclasses import dataclass

from guanlan.web import zh_concepts as concepts
from guanlan.web import zh_reverse as rev
from guanlan.web.zh_handbooks import tokens


@dataclass(frozen=True)
class Proposal:
    start: int
    end: int
    focus: str
    groups: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]


_END = re.compile(r"[。\n！？；]+")
_UNSUITABLE = re.compile(
    r"https?://|[@<>]|全文完|分享到|版权所有|扫一扫|点击查看|点击这里|阅读原文|"
    r"免责声明|相关链接|本文来自|来源[:：]|订阅|扫码|附录|转载|::|\x60{3}"
)
_TITLE_TRIM = re.compile(r"^(?:\d+[\s.、]+)+|[\s，。？?！!：:；;]+$")
_HINT = re.compile(r"怎么|如何|怎样|为什么|是什么|哪些|能不能|应该|要不要|需要")
_CLAIM = re.compile(
    r"可[以用将]|先|用[一-鿿]|应当|应该|需要|保持|不得|不能|不要|例如|[要把将让]|通常|一般|避免|建议|适合|否则|注意"
)


def _windows(body: str):
    """Non-overlapping claim-sized ranges in original Unicode offsets."""
    start = 0
    while start < len(body) and start < 6400:
        while start < len(body) and body[start].isspace():
            start += 1
        if start >= len(body):
            break
        limit = min(len(body), start + 150)
        end = limit
        if limit < len(body):
            stops = [s.end() for s in _END.finditer(body, start, limit) if s.end() - start >= 40]
            if stops:
                end = stops[-1]
        passage = body[start:end]
        if (
            len(passage) >= 18
            and not _UNSUITABLE.search(passage)
            and len(re.findall(r"[一-鿿]", passage)) >= 13
        ):
            yield start, end, passage
        start = end


_NAMED = re.compile(
    r"(?:又称|又名|又叫|也叫|俗称|别名(?=[：:“「 ])|简称)(?:为)?[：: ]*[「“‘\"']?"
    r"([一-鿿]{2,8})(?=[，。；,;\"”’」）\]\)])"
)
_BOUND = re.compile(
    r"^(?:这里|就是|一种|一个|我们|可以|非常|它|这个|这些|主要|使用|进行|如果|没有|需要)"
)
_VERBAL = re.compile(r"(?:怎么|如何|还是|什么|为什么|那么|了吗|是指|必须|可以|不能|没有)")
_NOISE = re.compile(
    r"^[一二三四五六七八九十\d ]+$|^([一-鿿])\1+$|^(?:概述|简介|标题栏|示例|说明|正文|前言|注意事项|引言|方法|步骤|其他|附注)$"
)


def _subject(title: str):
    parts = title.split(" · ")
    name = parts[-1].split("】")[-1].strip()
    topic = _TITLE_TRIM.sub("", _HINT.sub(" ", name))
    topic = re.sub(r"(?:的做法|的步骤|的方法|的顺序|怎么做)$", "", topic).strip()
    if _NOISE.fullmatch(topic) or len(topic) < 2:
        if len(parts) < 2:
            return ""
        topic = parts[-2].strip()
    return topic[:28].strip()


def _aliases(title: str, passage: str, subject: str):
    """Keep author-defined names and contextual task alternatives separate."""
    for hit in _NAMED.finditer(passage):
        word = hit[1]
        if (
            hit.start()
            and passage[hit.start() - 1] in "类分"
            or _BOUND.match(word)
            or _VERBAL.search(word)
        ):
            continue
        # The alias is part of this span. Never export it to another
        # manual, even an identically titled one.
        yield ("aka" + word,), (f"{subject}里{word}是什么", f"{subject}为什么叫{word}")
    for group in concepts._ACTIONS:
        anchors = [w for w in group if len(w) > 1 and (w in passage or w in subject)]
        if not anchors:
            continue
        canonical = max(anchors, key=len)
        if canonical not in subject and (
            canonical not in passage
            or canonical in {"使用", "操作", "需要", "不同", "开始", "最后", "位置", "作用", "频率"}
        ):
            continue
        for word in group:
            if len(word) < 2 or word in title or word in passage:
                continue
            form = (
                subject.replace(canonical, word) if canonical in subject else subject + "的" + word
            )
            yield ("alt" + word,), (form + "要注意什么", form + "有哪些要点")


def _pairs(title: str, topic: str, text: str):
    codes = rev.printed(title)
    ages = rev._ages(title)
    types = [name for name, pattern in rev.ANSWERS if pattern.search(text)]
    if not (types or codes or ages or _CLAIM.search(text) or _NAMED.search(text)):
        return
    for code in codes:
        name = "" if code in rev.joined(topic) else code + "的"
        yield ("id" + code,), (name + topic + "要注意什么", name + topic + "有什么要求")
    if ages:
        yield ages, (topic + "适合多大孩子", topic + "几个月可以开始")
    for key in types[:3]:
        yield (key,), tuple(topic + q for q in rev.QUESTIONS[key])
    for verb in list(rev.salient(title, text))[:4]:
        yield ("do" + verb,), (topic + "怎么" + verb, topic + "能直接" + verb + "吗")
    yield from _aliases(title, text, topic)


def propose(title: str, body: str):
    topic = _subject(title)
    if len(topic) < 2 or _NOISE.fullmatch(topic) or _UNSUITABLE.search(topic):
        return
    for start, end, text in _windows(body):
        groups = []
        seen = set()
        for tags, forms in _pairs(title, topic, text):
            if forms in seen or any(not 4 <= len(s) <= 48 for s in forms):
                continue
            seen.add(forms)
            groups.append((tags, forms))
            if len(groups) >= 20:
                break
        if groups:
            yield Proposal(start, end, topic, tuple(groups))


def _roundtrip(db, docid, proposal, title, span, seen):
    """Search both variations independently in the original index.

    Source words only. Generated tags, reverse results and row identifiers
    cannot help the probe. Different questions with identical grounded
    terms share an SQL result. Posting identifiers are added only later.
    """
    heading = list(dict.fromkeys(tokens(title)))
    anchors = list(dict.fromkeys(tokens(span)))
    memo = {}

    def returns_owner(form):
        words = set(tokens(form))
        focus = [w for w in heading if w in words]
        facts = [t for t in anchors if t in words and t not in focus]
        subject = rev._quoted(focus[:10])
        if not subject:
            return False
        detail = rev._quoted(facts[:5])
        expr = "title:(" + subject + ")" + (" OR body:(" + detail + ")" if detail else "")
        if expr not in memo:
            rows = db.execute(
                "SELECT rowid FROM passages WHERE passages MATCH ? "
                "ORDER BY bm25(passages,5,1),rowid LIMIT 3",
                (expr,),
            ).fetchall()
            memo[expr] = (docid,) in rows
        return memo[expr]

    posted = []
    surfaces = []
    for tags, forms in proposal.groups:
        new = tuple(t for t in tags if t not in seen and t not in posted)
        if not new or len(posted) + len(new) > 64:
            continue
        if all(returns_owner(f) for f in forms):
            posted.extend(new)
            surfaces.extend(forms)
    return posted, tuple(dict.fromkeys(surfaces))


def build(db: sqlite3.Connection):
    db.execute("CREATE VIRTUAL TABLE questions USING fts5(head,evidence,ask,content='')")
    db.execute(
        "CREATE TABLE origins(owner INTEGER NOT NULL, beginning INTEGER NOT NULL, ending INTEGER NOT NULL)"
    )
    seen = set()
    counter = Counter()
    for docid, title, source, blob in db.execute(
        "SELECT rowid,title,source,body FROM manuals ORDER BY rowid"
    ):
        if source.startswith(("tldr-pages", "农业部农业知识入口网")):
            continue
        body = zlib.decompress(blob).decode()
        n = 0
        posted = set()
        for proposal in propose(title, body):
            counter["candidate"] += 1
            span = body[proposal.start : proposal.end]
            key = (proposal.focus, span)
            if key in seen:
                continue
            tags, forms = _roundtrip(db, docid, proposal, title, span, posted)
            if not tags:
                continue
            seen.add(key)
            head = list(dict.fromkeys(tokens(title)))[:18]
            core = list(dict.fromkeys(tokens(span)))
            aligned = set(head).union(word for q in forms for word in tokens(q))
            related = [w for w in core if w in aligned]
            evid = list(dict.fromkeys(related + core))[:26]
            posted.update(tags)
            # Only canonical question concepts are searched. Keep neither
            # generated prose nor common fragments like "怎么" in postings.
            pointer = db.execute(
                "INSERT INTO origins VALUES (?,?,?)", (docid, proposal.start, proposal.end)
            ).lastrowid
            db.execute(
                "INSERT INTO questions(rowid,head,evidence,ask) VALUES(?,?,?,?)",
                (pointer, " ".join(head), " ".join(evid), " ".join(tags[:64])),
            )
            counter["spans"] += 1
            counter["forms"] += len(forms)
            n += 1
            if n >= 3:
                break
        counter["manuals"] += bool(n)
    db.execute("INSERT INTO questions(questions) VALUES('optimize')")
    db.execute("INSERT INTO questions(questions) VALUES('integrity-check')")
    db.execute(f"PRAGMA user_version={rev.FORMAT}")
    return counter
