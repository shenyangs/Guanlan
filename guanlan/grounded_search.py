"""Lexical ranking and question-focused excerpts from verified page bodies."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

_STOP = set("a an and are as at by do for from how in is of on or the to with what which".split())
_DICTIONARIES = {
    "merriam-webster.com",
    "dictionary.com",
    "dictionary.cambridge.org",
    "collinsdictionary.com",
}


def terms(text):
    result = []
    for token in re.findall(r"[a-z0-9]+(?:[.+-][a-z0-9]+)*|[\u3400-\u9fff]+", text.casefold()):
        if token in _STOP:
            continue
        if len(token) > 2 and "\u3400" <= token[0] <= "\u9fff":
            result.extend(token[i : i + 2] for i in range(len(token) - 1))
        else:
            result.append(token)
    return list(dict.fromkeys(result))


def coverage(query_terms, text):
    words = set(terms(text))
    words.update(
        word[:-1]
        for word in tuple(words)
        if word.isascii() and len(word) > 3 and word.endswith("s")
    )
    return sum(word in words for word in query_terms) / max(len(query_terms), 1)


def lexical_fit(query, title, snippet, url):
    tokens = terms(query)
    if len(tokens) < 2:
        return 0.0
    score = 0.85 * coverage(tokens, title) + 0.35 * coverage(tokens, snippet)
    # Versioned releases and dotted identifiers often differ by just one component.
    versions = {token for token in tokens if re.fullmatch(r"v?\d+(?:\.\d+)+", token)}
    if versions:
        score += 2.0 * len(versions.intersection(terms(title))) / len(versions)
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    if host in _DICTIONARIES and not re.search(
        r"\b(defin\w*|meaning|dictionary|synonym|translation)\b|释义|词典|词义|翻译|什么意思",
        query,
        re.I,
    ):
        if coverage(tokens, title) < 0.6:
            score -= 4
    return round(score, 3)


def arxiv_query(query):
    if re.search(
        r"\b(?:ti|au|abs|co|jr|cat|rn|id|all|doi|submittedDate|lastUpdatedDate):", query, re.I
    ):
        return query
    words = re.findall(r'"[^"]+"|[\w.+-]+', query)
    return (
        " AND ".join("all:" + word for word in words if word.lower() not in _STOP) or "all:" + query
    )


def citable(reading):
    record = reading.get("read_evidence") or reading
    return bool(
        record.get("usable") is True
        and record.get("extract_contract", {}).get("can_cite_as_page_body") is True
        and record.get("extract_contract", {}).get("extract", "article") == "article"
        and not record.get("error")
        and not reading.get("error")
    )


def passages(reading, question, limit=5):
    if not citable(reading):
        return []
    record = reading.get("read_evidence") or reading
    lines = str(reading.get("content") or record.get("content") or "").splitlines()
    tokens = terms(question)
    found = []
    header = ""
    content_start = lines.index("Markdown Content:") + 1 if "Markdown Content:" in lines else 0
    for index, line in enumerate(lines[content_start:], content_start):
        stripped = line.strip()
        if not stripped or stripped.startswith(
            ("Title:", "URL Source:", "Markdown Content:", "Published Time:")
        ):
            continue
        table = stripped.startswith("|") and stripped.endswith("|")
        if table and index + 1 < len(lines) and re.fullmatch(r"[| :\t-]+", lines[index + 1]):
            header = stripped
            continue
        if table and re.fullmatch(r"[| :\t-]+", stripped):
            continue
        if not table:
            header = ""
        score = coverage(tokens, stripped + " " + header)
        if score:
            found.append(
                (
                    score,
                    {
                        "quote": stripped,
                        "line": index + 1,
                        "table_header": header,
                        "url": record.get("url") or reading.get("url"),
                        "score": round(score, 3),
                    },
                )
            )
    return [row for _, row in sorted(found, key=lambda pair: (-pair[0], pair[1]["line"]))[:limit]]
