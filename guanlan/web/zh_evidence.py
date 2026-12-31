"""Extract attributed, verbatim passages. No script execution or generated summaries."""

from __future__ import annotations

import gzip
import html
import io
import json
import re
import unicodedata
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

    from bs4 import BeautifulSoup

_HIDDEN = re.compile(
    r"(?:^|;)\s*(?:visibility\s*:\s*hidden|display\s*:\s*none|font-size\s*:\s*0(?:px)?\b)", re.I
)
_VIDEO = re.compile(
    r'\bbvid:"(BV[a-zA-Z0-9]{3,30})",title:"(?:[^"\\]|\\.)*",description:("(?:[^"\\]|\\.)*")'
)
_NOISE = re.compile(
    r"一键三连|点赞[关注投币]|关注[我收藏]|求三连|感谢观看|记得三连|请勿搬运|未经授权|"
    r"商务合作|点击[头链]|找我领取|主页领取|私信[我领]|加微信|微信[号：:]|"
    r"^转载[于自]|^素材来源|^视频来源|^本视频来自|^来自互联网|^点击展开|"
    r"^暂无(?:简介|描述|介绍|回答)|^还没有回答|^网页快照"
)
_GATE = re.compile(
    r"安全验证|访问验证|人机验证|访问异常|验证码|访问受限|已不存在|访问频繁|页面不存在|服务升级"
)
_PRIMARY = (
    "#UCAP-CONTENT",
    ".TRS_Editor",
    "#artibody",
    ".left_zw",
    "#articleContent",
    "#article_content",
    "#article-content",
    "#js_content",
    ".article-content.content-box",
    ".article-content",
    ".article_content",
    ".post_body",
    "#content_views",
    "#content_area",
    ".content_area",
    "#contentText",
    ".cnt_bd",
    ".rich_media_content",
    ".article-detail",
    ".k-conWord.articleN",
    ".TRS_UEDITOR",
    "#zoomcon",
    ".zw-con",
    "#MyContent",
    ".articleText",
    ".pages_content",
    ".articleCon",
    ".article-detail-content",
    "[data-article-body]",
    "#zoom",
    '[itemprop="articleBody"]',
    ".accepted-answer",
    ".answer-content",
    "article",
    "main",
    '[role="main"]',
)

_MARKDOWN_BODIES = (".markdown-body", ".markdown-content", ".mod-content__markdown")
_ARTICLE_SCOPE = re.compile(r"(?:^|[-_])(?:article|post)(?:[-_]+(?:content|body|detail))?$")
_MARKDOWN_NOISE = re.compile(
    r"(?:^|[-_])(?:comments?|repl(?:y|ies)|recommend(?:ations?)?|related|code-toolbar|code-opt-float)(?:[-_]|$)"
)
_FALLBACK = (
    *_MARKDOWN_BODIES,
    ".entry-content",
    ".entry_content",
    ".post_content",
    ".post-content",
    ".post-body",
    ".article-body",
    ".article_body",
    ".p_mainnew",
    ".par-content",
    ".article",
)
_PRIMARY_SET = frozenset(
    selector[0] + selector[1:].partition(".")[0] for selector in _PRIMARY + _FALLBACK
)
_SKIP_TAGS = frozenset(
    "script style iframe nav aside footer form button svg noscript template".split()
)
_SKIP_CLASSES = frozenset("ad adEditor recommend related share comments".split())
_BREAK_TAGS = frozenset("p li br h1 h2 h3 h4 div section blockquote tr".split())


def unpack(raw: bytes, limit: int) -> bytes:
    """Some hosts send gzip even without Accept-Encoding. Bound *expanded* data too."""
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("response exceeds size limit")
    return raw


def _plain(value: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def informative(text: str, title: str) -> str:
    """Never substitute the headline, a tag cloud, a URL or a call to subscribe."""
    if not text:
        return ""
    text = html.unescape(text).replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"https?://\S+|#[^\s#]+#?", " ", text)
    text = re.sub(r"\[br\]?|\[最佳答案\]", " ", text)
    text = re.sub(r"^[\s·：:-]+", "", text.strip().removeprefix(title.strip()))
    parts = re.split(r"(?<=[。！？!?\n])", text)
    value = " ".join(" ".join(s.strip() for s in parts if not _NOISE.search(s.strip())).split())
    key = _plain(value)
    quantity = re.search(r"\d+(?:分钟|小时|元|公里|号线)|\d{1,2}[:：]\d\d", value)
    if (
        key in _plain(title)
        or "�" in value
        or (not quantity and (len(key) < 7 or len(set(key)) < 4))
    ):
        return ""
    return value[:500]


def video_descriptions(page: str) -> dict[str, str]:
    """Read JSON string literals only, and join by the exact canonical video ID."""
    answer: dict[str, str] = {}
    if "window.__pinia" not in page:
        return answer
    for match in _VIDEO.finditer(page):
        try:
            description = json.loads(match[2]).encode("utf8").decode("utf8")
        except (ValueError, UnicodeError):
            continue
        if "<" in description:
            description = re.sub(r"<[^>]{1,250}>", "", description)
        answer.setdefault(match[1], description)
        if len(answer) >= 80:
            break
    return answer


def _hidden_classes(styles: Iterable[str]) -> frozenset[str]:
    """Recognize simple class selectors only, without fetching external styles."""
    hidden: set[str] = set()
    for style in styles:
        for block in style[:65000].split("}"):
            selectors, _, rules = block.rpartition("{")
            if not selectors or len(selectors) > 500:
                continue
            if _HIDDEN.search(rules):
                for selector in selectors.split(","):
                    if re.fullmatch(r"\.[\w-]+", selector.strip()):
                        hidden.add(selector.strip()[1:])
    return frozenset(hidden)


def _document_hidden(soup: BeautifulSoup) -> frozenset[str]:
    return _hidden_classes(str(tag.string or "") for tag in soup.find_all("style"))


def remove_invisible(
    soup: BeautifulSoup, page: str, *, inherited: frozenset[str] = frozenset()
) -> frozenset[str]:
    """Share document styles with embedded fragments, never with another page."""
    styles = re.finditer(r"<style\b[^>]*>([^<]*)</style>", page, re.I)
    hidden = inherited | _hidden_classes(match[1] for match in styles)
    for tag in soup.find_all(True):
        attrs = tag.attrs
        if not attrs:
            continue
        if (
            "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
            or ("style" in attrs and _HIDDEN.search(str(attrs["style"])))
            or (hidden and hidden.intersection(attrs.get("class") or ()))
        ):
            tag.decompose()
    return hidden


def _restricted(obj: dict[str, Any]) -> bool:
    return (
        any(
            str(obj.get(k)).lower() in ("1", "true", "yes")
            for k in (
                "isPaid",
                "article_is_pay",
                "is_column_pay",
                "is_column_article_pay",
                "paywall",
                "isLocked",
                "isVip",
                "needLogin",
                "requiresLogin",
                "isPrivate",
                "isDeleted",
                "isHidden",
                "isPaywall",
                "isPaywalled",
                "requiresSubscription",
                "needPay",
                "isPay",
                "isPremium",
                "is-require-privilege",
                "work-is-protected",
                "is-program-preview",
                "is-limited-free",
            )
        )
        or bool(obj.get("payment_info"))
        or (
            isinstance(column := obj.get("payment_column_info_v1"), dict)
            and any(
                str(column.get(key)).lower() in ("true", "1", "yes")
                for key in ("is_column_pay", "is_column_article_pay")
            )
        )
        or str(obj.get("isAccessibleForFree")).lower() in ("false", "0")
        or str(obj.get("is-free")).lower() in ("false", "0")
    )


def _matches_heading(title: str, heading: str) -> bool:
    label = _plain(html.unescape(re.sub(r"<[^>]{1,120}>", "", title)))
    return len(label) >= 4 and (label in heading or (len(heading) >= 6 and heading in label))


def _structured(value: Any, heading: str, hidden: frozenset[str], depth: int = 0) -> str:
    """Extract a primary article or accepted answer, never recommendations or comments."""
    if depth > 4 or (isinstance(value, dict) and _restricted(value)):
        return ""
    if isinstance(value, list):
        if len(value) > 24:
            return ""
        candidates = {text for v in value if (text := _structured(v, heading, hidden, depth + 1))}
        return candidates.pop() if len(candidates) == 1 else ""
    if not isinstance(value, dict):
        return ""
    kind = value.get("@type")
    if kind in ("Article", "NewsArticle", "BlogPosting", "TechArticle", "Report", "Answer"):
        headline = value.get("headline")
        if heading and isinstance(headline, str) and not _matches_heading(headline, heading):
            return ""
        field = "text" if kind == "Answer" else "articleBody"
        body = value.get(field)
        if isinstance(body, str):
            return _fragment_text(body, hidden)
    for key in ("mainEntity", "acceptedAnswer", "@graph"):
        if key in value and (answer := _structured(value[key], heading, hidden, depth + 1)):
            return answer
    return ""


_WALL_TEXT = re.compile(
    r"(?:付费|开通会员|登录|订阅)(?:后|即可|才能)(?:查看|阅读)(?:全文|完整|剩余)"
)


def _gate(soup: BeautifulSoup) -> bool:
    from bs4 import Tag

    title = soup.title
    if title and _GATE.search(title.get_text(strip=True)):
        return True
    # Check all strings (including script and comment nodes) and tags in one pass.
    for tag in soup.descendants:
        if not isinstance(tag, Tag):
            if isinstance(tag, str) and _WALL_TEXT.search(tag):
                return True
            continue
        attrs = tag.attrs
        if attrs and (
            attrs.get("id") == "paywall"
            or "paywall" in (attrs.get("class") or ())
            or attrs.get("data-paywall") == "true"
            or (tag.name == "form" and "captcha" in str(attrs.get("action", "")))
            or (tag.name == "input" and attrs.get("name") == "captcha")
        ):
            return True
    return False


_STATE = re.compile(
    r"^\s*(?:window\.DATA|(?:window\.)?__(?:INITIAL_STATE|INITIAL_DATA|NEXT_DATA|PRELOADED_STATE|NUXT)__)\s*=\s*"
)
_STATE_KEYS = (
    "props",
    "pageProps",
    "initialState",
    "data",
    "result",
    "initialData",
    "detailData",
    "contentDetail",
    "article",
    "articleInfo",
    "articleDetail",
    "detail",
    "newsDetail",
    "story",
    "post",
    "news",
)
_MARKERS = re.compile(
    r"window\.DATA\s*=|application/(?:ld\+)?json|__(?:INITIAL_STATE|INITIAL_DATA|NEXT_DATA|PRELOADED_STATE|NUXT|NUXT_DATA)__|self\.__next_f\.push"
)


def _paragraphs(blocks: list[Any], *, draft: bool = False) -> str:
    """Accept only labelled text from the matched article, never nested cards or links."""
    parts = []
    length = 0
    for block in blocks[:256]:
        if not isinstance(block, dict):
            continue
        if draft:
            if block.get("type") != "unstyled":
                continue
            if block.get("data") or block.get("entityRanges"):
                return ""
            styles = block.get("inlineStyleRanges", [])
            if not isinstance(styles, list) or any(
                not isinstance(mark, dict)
                or mark.get("style") not in ("BOLD", "ITALIC", "UNDERLINE")
                for mark in styles
            ):
                return ""
        elif block.get("type") not in ("paragraph", "text", "p"):
            continue
        if _restricted(block) or block.get("attrs") or block.get("hidden") or block.get("tunes"):
            return ""
        text = block.get("text") or block.get("content")
        if not draft and block.get("type") == "paragraph":
            if isinstance(text, list):
                # ProseMirror / TipTap inline text. Reject unknown marks and embeds.
                if len(text) > 256 or not all(
                    isinstance(span, dict)
                    and span.get("type") == "text"
                    and isinstance(span.get("text"), str)
                    and span.keys() <= {"type", "text"}
                    for span in text
                ):
                    return ""
                text = "".join(span["text"] for span in text)
            elif text is None and isinstance(data := block.get("data"), dict):
                # Editor.js paragraph, never a nested recommendation or caption.
                if data.keys() == {"text"}:
                    text = data["text"]
        if isinstance(text, str):
            length += len(text)
            if length > 300000:
                return ""
            parts.append(text)
    return "\n".join(parts)


def _fragment_text(part: object, hidden: frozenset[str]) -> str:
    """Apply the same visibility and access checks to all embedded article formats."""
    if not isinstance(part, str) or not 45 <= len(part) <= 300000:
        return ""
    if "<" not in part and "&" not in part:
        if "�" in part or _WALL_TEXT.search(part):
            return ""
        value = "\n".join(" ".join(line.split()) for line in part.splitlines() if line.strip())
        return value if len(value) >= 45 else ""
    from bs4 import BeautifulSoup

    fragment = BeautifulSoup(part, "html.parser")
    remove_invisible(fragment, part, inherited=hidden)
    if _gate(fragment):
        return ""
    for el in fragment.select(
        "script,style,iframe,nav,aside,form,button,noscript,template,.ad,.recommend,.related,.comments"
    ):
        el.decompose()
    for cell in fragment.select("td,th"):
        cell.insert_after(" ")
    for sep in fragment.select("p,div,br,li,h2,tr"):
        sep.insert_before("\n")
    value = "\n".join(
        " ".join(line.split()) for line in fragment.get_text().splitlines() if line.strip()
    )
    return value if len(value) >= 45 and "�" not in value else ""


def _answer_content(question: dict[str, Any]) -> str:
    """Only a single or uniquely accepted answer belonging to this question."""
    answers = question.get("answers")
    qid = question.get("questionId")
    if (
        type(qid) not in (str, int)
        or not qid
        or not isinstance(answers, list)
        or not 1 <= len(answers) <= 24
    ):
        return ""
    if len(answers) > 1:
        answers = [a for a in answers if isinstance(a, dict) and a.get("isAccepted") is True]
    if len(answers) != 1 or not isinstance(answer := answers[0], dict):
        return ""
    aid = answer.get("answerId")
    if (
        type(aid) not in (str, int)
        or not aid
        or answer.get("questionId", qid) != qid
        or _restricted(answer)
    ):
        return ""
    content = answer.get("content") or answer.get("text")
    return content if isinstance(content, str) else ""


def _state_body(obj: object, heading: str, hidden: frozenset[str], depth: int = 0) -> str:
    """Walk only the current page object. Never traverse lists, comments or related stories."""
    if depth > 7 or not isinstance(obj, dict) or not heading:
        return ""
    if _restricted(obj):
        return ""
    title = obj.get("title") or obj.get("headline") or obj.get("articleTitle") or obj.get("name")
    if isinstance(title, str) and _matches_heading(title, heading):
        if "questionId" in obj and "answers" in obj:
            return _fragment_text(_answer_content(obj), hidden)
        for key in (
            "articleBody",
            "originContent",
            "contentHtml",
            "articleContent",
            "blocks",
            "paragraphs",
            "content",
            "body",
            "html",
            "text",
        ):
            part = obj.get(key)
            if key == "originContent" and isinstance(part, dict):
                if _restricted(part):
                    return ""
                part = part.get("text")
            if isinstance(part, dict) and key in ("body", "content"):
                if _restricted(part) or part.get("attrs") or part.get("hidden"):
                    return ""
                part = part.get("content") if part.get("type") == "doc" else part.get("blocks")
                if not isinstance(part, list):
                    continue
            if isinstance(part, list):
                part = _paragraphs(part)
            if value := _fragment_text(part, hidden):
                return value
    for key in _STATE_KEYS:
        if key in obj and (text := _state_body(obj[key], heading, hidden, depth + 1)):
            return text
    return ""


def _nuxt_state(table: object) -> object:
    """Decode references in the current article only. Ignore arbitrary serialized JS objects."""
    if not isinstance(table, list) or not 1 <= len(table) <= 50000:
        return None
    visits = 0

    def resolve(index: object, depth: int = 0) -> object:
        nonlocal visits
        visits += 1
        if visits > 512 or depth > 12:
            raise ValueError("excessive state references")
        if type(index) is not int or not 0 <= index < len(table):
            return None
        obj = table[index]
        if isinstance(obj, list):
            if len(obj) == 2 and obj[0] in ("Reactive", "ShallowReactive", "Ref", "ShallowRef"):
                return resolve(obj[1], depth + 1)
            return None
        if not isinstance(obj, dict):
            return obj
        result = {}
        for key, ref in obj.items():
            # Retain access flags and scalars, but do not follow related story trees.
            if (
                key in _STATE_KEYS
                or key in ("originContent", "payment_column_info_v1", "payment_info")
                or (
                    type(ref) is int
                    and 0 <= ref < len(table)
                    and not isinstance(table[ref], (dict, list))
                )
            ):
                result[key] = resolve(ref, depth + 1)
        return result

    return resolve(0)


def _flight_body(parts: list[str], title: str, hidden: frozenset[str]) -> str:
    """React server records may span several scripts. Accept inert JSON props only."""
    for record in "".join(parts).split("\n", 512)[:512]:
        if not re.match(r"^J?[0-9a-f]{1,8}:[\[{]", record):
            continue
        try:
            data = json.loads(record.split(":", 1)[1])
        except (ValueError, RecursionError):
            continue
        # Older Flight streams pair a metadata array with the page component.
        # Never recurse into arbitrary sibling arrays or component children.
        if isinstance(data, list) and len(data) == 2 and isinstance(head := data[0], list):
            if not 1 <= len(head) <= 64 or not all(
                item is None
                or (
                    isinstance(item, list)
                    and len(item) == 4
                    and item[0] == "$"
                    and item[1] in ("meta", "title", "link")
                )
                for item in head
            ):
                continue
            data = data[1]
        if isinstance(data, list) and len(data) == 4 and data[0] == "$":
            data = data[3]
        if isinstance(data, dict) and (
            "questionId" in data or any(key in data for key in _STATE_KEYS)
        ):
            if text := _state_body(data, title, hidden):
                return text
    return ""


_PUBLIC_TEMPLATE = re.compile(
    r"(?m)^[ \t]*const\s+incompleteHtml\s*=\s*`(?P<html>[^`\\]{45,300000})`\s*;"
    r"(?:\s|//[^\n]*\n)*const\s+fixedHtml\s*=\s*fixHtml\(incompleteHtml\)\s*;"
    r"(?:\s|//[^\n]*\n)*const\s+targetElement\s*=\s*document\.querySelector\(['\"]\.details-content['\"]\)\s*;"
    r"\s*targetElement\.innerHTML\s*=\s*fixedHtml[ \t]*(?:;|\r?\n)"
)


def public_template(page: str) -> str:
    """Read one static literal bound to a single visible public article.

    Never execute script, interpolate expressions or request extra resources.
    """
    from bs4 import BeautifulSoup

    if "incompleteHtml" not in page or len(page) > 1_800_000:
        return ""
    soup = BeautifulSoup(page, "html.parser")
    if _gate(soup):
        return ""
    hidden = remove_invisible(soup, page)
    targets = soup.select(".details-content")
    headings = soup.select(".center-title")
    if (
        len(targets) != 1
        or targets[0].get_text(strip=True)
        or targets[0].find_parent(["template", "noscript", "nav", "aside", "footer"])
        or len(headings) != 1
        or not soup.title
        or _plain(headings[0].get_text(strip=True)) != _plain(soup.title.get_text(strip=True))
    ):
        return ""
    scripts = [
        str(s.string)
        for s in soup.select("script:not([src])")
        if s.string
        and "incompleteHtml" in s.string
        and not s.find_parent(["template", "noscript"])
        and s.get("type", "text/javascript")
        in ("text/javascript", "application/javascript", "module")
    ]
    if len(scripts) != 1:
        return ""
    script = scripts[0]
    if (
        script.count("incompleteHtml") != 2
        or script.count("targetElement.innerHTML") != 1
        or script.count("`") != 2
    ):
        return ""
    match = _PUBLIC_TEMPLATE.search(script)
    if not match or "${" in match["html"] or not match["html"].lstrip().startswith("<"):
        return ""
    prefix = script[: match.start()]
    if prefix.rfind("/*") > prefix.rfind("*/"):
        return ""
    return _fragment_text(match["html"], hidden)


def structured_body(soup: BeautifulSoup) -> str:
    return _page_body(soup, None, structured_only=True) or ""


def _route_article(data: object, soup: BeautifulSoup, heading: str, hidden: frozenset[str]) -> str:
    """Read one public JSON:API article matching the canonical route, never included records."""
    if not isinstance(data, list) or len(data) != 1:
        return ""
    pair = data[0]
    if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str):
        return ""
    path = pair[0].partition("?")[0]
    if not re.fullmatch(r"articles/[0-9]{1,20}", path):
        return ""
    response = pair[1]
    if not isinstance(response, dict) or _restricted(response):
        return ""
    item = response.get("data")
    if (
        not isinstance(item, dict)
        or item.get("type") != "articles"
        or str(item.get("id")) != path.split("/")[1]
        or _restricted(item)
    ):
        return ""
    attrs = item.get("attributes")
    if (
        not isinstance(attrs, dict)
        or _restricted(attrs)
        or attrs.get("is-free") is not True
        or attrs.get("is-published") != 1
        or attrs.get("is-require-privilege") is not False
        or not isinstance(title := attrs.get("title"), str)
        or not _matches_heading(title, heading)
    ):
        return ""
    links = soup.find_all("link", rel="canonical", limit=2)
    if len(links) != 1 or not re.fullmatch(
        r"https://[\w.-]+/" + path + "/?", str(links[0].get("href"))
    ):
        return ""
    raw = attrs.get("content")
    if not isinstance(raw, str) or not 45 <= len(raw) <= 300000:
        return ""
    doc = json.loads(raw)
    if (
        not isinstance(doc, dict)
        or _restricted(doc)
        or not isinstance(blocks := doc.get("blocks"), list)
    ):
        return ""
    return _fragment_text(_paragraphs(blocks, draft=True), hidden)


def _structured_body(soup: BeautifulSoup, hidden: frozenset[str]) -> str:
    structured = ""
    heading = soup.title or soup.select_one("h1")
    title = _plain(heading.get_text(strip=True)) if heading else ""
    flight: list[str] = []
    checked_routes = False
    budget = 1_500_000
    # A bare tag search uses the parser's fast path on large pages.
    seen = 0
    for node in soup.find_all("script"):
        if node.has_attr("src"):
            continue
        seen += 1
        if seen > 100:
            break
        raw = str(node.string or "").strip()
        if not raw or len(raw) > 850_000:
            continue
        kind = node.get("type")
        ld = kind == "application/ld+json"
        nuxt = node.get("id") == "__NUXT_DATA__"
        push = raw.startswith("self.__next_f.push(")
        encoded = False
        if (
            not ld
            and not nuxt
            and not push
            and kind != "application/json"
            and node.get("id") != "__NEXT_DATA__"
        ):
            if not (prefix := _STATE.match(raw)):
                continue
            raw = raw[prefix.end() :].removesuffix(";").strip()
            encoded = raw.startswith("JSON.parse(") and raw.endswith(")")
        budget -= len(raw)
        if budget < 0:
            break
        try:
            if push:
                payload = raw.removesuffix(";")
                if not payload.endswith(")"):
                    continue
                chunk = json.loads(payload[len("self.__next_f.push(") : -1])
                if (
                    isinstance(chunk, list)
                    and len(chunk) == 2
                    and chunk[0] == 1
                    and isinstance(chunk[1], str)
                ):
                    flight.append(chunk[1])
                continue
            if encoded:
                content = json.loads(raw[len("JSON.parse(") : -1])
                if not isinstance(content, str):
                    continue
                raw = content
            data = json.loads(raw)
            if nuxt:
                data = _nuxt_state(data)
            if kind == "application/json" and node.get("id") == "route-responses":
                if checked_routes:
                    continue
                checked_routes = True
                if len(soup.find_all("script", id="route-responses", limit=2)) != 1:
                    continue
                text = _route_article(data, soup, title, hidden)
            else:
                text = _structured(data, title, hidden) if ld else _state_body(data, title, hidden)
        except (ValueError, RecursionError):
            continue
        if len(text) > len(structured):
            structured = text
    if flight and not structured:
        structured = _flight_body(flight, title, hidden)
    return structured if len(structured) >= 45 else ""


def _visible_answer(soup: BeautifulSoup, articles: list[Any], hidden: frozenset[str]) -> str:
    """A QAPage may render one article per answer. Never merge replies or quote the question."""
    if (
        not 1 <= len(articles) <= 24
        or not soup.title
        or not all(
            a.get("itemtype") == "https://schema.org/Answer" and a.has_attr("itemscope")
            for a in articles
        )
    ):
        return ""
    # Publishers may emit breadcrumbs and publisher identity independently
    # from the QAPage. Accept a bounded set of inert metadata, not other stories.
    scripts = soup.find_all("script", type="application/ld+json", limit=7)
    if not 1 <= len(scripts) <= 6:
        return ""
    pages = []
    remaining = 300000
    for script in scripts:
        if script.has_attr("src"):
            return ""
        raw = str(script.string or "")
        remaining -= len(raw)
        if remaining < 0:
            return ""
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return ""
        if not isinstance(data, dict) or _restricted(data):
            return ""
        graph = data.get("@graph", [data])
        if not isinstance(graph, list) or not 1 <= len(graph) <= 24:
            return ""
        for node in graph:
            if not isinstance(node, dict) or _restricted(node):
                return ""
            if node.get("@type") == "QAPage":
                pages.append(node)
            elif node.get("@type") not in (
                "BreadcrumbList",
                "Organization",
                "WebSite",
                "WebPage",
                "Person",
            ):
                return ""
    if len(pages) != 1 or _restricted(pages[0]):
        return ""
    q = pages[0].get("mainEntity")
    if (
        not isinstance(q, dict)
        or q.get("@type") != "Question"
        or _restricted(q)
        or type(q.get("answerCount")) not in (int, str)
        or str(q["answerCount"]) != str(len(articles))
        or not isinstance(name := q.get("name"), str)
        or not 4 <= len(name) <= 240
        or not _matches_heading(name, _plain(soup.title.get_text(strip=True)))
    ):
        return ""
    if not any(
        h.get_text(strip=True) == name and not h.find("a")
        for h in soup.find_all(["h1", "h2"], limit=8)
    ):
        return ""

    # Some publishers mistakenly label the question details as acceptedAnswer.
    # Keep only an exact match with a visible answer's own text field.
    suggested = q.get("suggestedAnswer", [])
    if isinstance(suggested, dict):
        suggested = [suggested]
    if not isinstance(suggested, list) or len(suggested) > 24:
        return ""
    visible = set()
    for article in articles:
        fields = article.find_all(itemprop="text", limit=2)
        if len(fields) != 1:
            return ""
        field = fields[0]
        if any(
            node.name in _SKIP_TAGS
            or node.name == "a"
            or node.has_attr("hidden")
            or node.get("aria-hidden") == "true"
            or _HIDDEN.search(str(node.get("style", "")))
            or node.has_attr("data-ad")
            or hidden.intersection(node.get("class") or ())
            or _SKIP_CLASSES.intersection(node.get("class") or ())
            for node in (field, *field.parents, *field.find_all(True))
        ):
            return ""
        visible.add(" ".join(field.get_text().split()))
    # A suggested answer can be unrelated even when the publisher marks it up.
    terms = re.findall(r"(?=([\u3400-\u9fff]{3}|[a-z0-9]{3,}))", name.casefold())
    for answer in [q.get("acceptedAnswer"), *suggested]:
        if (
            isinstance(answer, dict)
            and answer.get("@type") == "Answer"
            and not _restricted(answer)
            and isinstance(text := answer.get("text"), str)
            and 45 <= len(text) <= 30000
            and len(clean := " ".join(text.split())) >= 45
            and clean in visible
            and clean != " ".join(str(q.get("text", "")).split())
            and "<" not in text
            and "�" not in text
            and not _WALL_TEXT.search(clean)
        ):
            folded = clean.casefold()
            if not any(term in folded for term in terms):
                continue
            return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())
    return ""


def _flarum_first_post(payload: str, heading: str, hidden: frozenset[str]) -> str:
    """Read exactly the opening post of an approved public Flarum discussion."""
    if not 0 < len(payload) <= 900_000:
        return ""
    try:
        doc = json.loads(payload)["apiDocument"]
        thread = doc["data"]
        attrs = thread["attributes"]
        if (
            thread["type"] != "discussions"
            or attrs.get("isApproved") is not True
            or _restricted(attrs)
            or not isinstance(attrs.get("title"), str)
            or not _matches_heading(attrs["title"], heading)
        ):
            return ""
        first = thread["relationships"]["posts"]["data"][0]
        if (
            first["type"] != "posts"
            or not isinstance(first["id"], str)
            or not first["id"].isdigit()
        ):
            return ""
        selected = [
            p for p in doc["included"] if p.get("type") == "posts" and p.get("id") == first["id"]
        ]
        if len(selected) != 1:
            return ""
        post = selected[0]["attributes"]
        if (
            post.get("number") != 1
            or post.get("contentType") != "comment"
            or post.get("isApproved") is not True
            or post.get("renderFailed") is not False
            or _restricted(post)
        ):
            return ""
        return _fragment_text(post.get("contentHtml"), hidden)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError, RecursionError):
        return ""


def _page_body(
    soup: BeautifulSoup, hidden: frozenset[str] | None, *, structured_only: bool = False
) -> str | None:
    """None also suppresses the description on gated pages or ambiguous collections."""
    if _gate(soup):
        return None
    if hidden is None:
        hidden = _document_hidden(soup)
    # Flarum renders the same discussion again in noscript with separate
    # article elements for replies. Never fall back to a reply on a bad ID.
    if payload := soup.find("script", id="flarum-json-payload"):
        if payload.get("type") != "application/json" or payload.has_attr("src"):
            return None
        title = _plain(soup.title.get_text(strip=True)) if soup.title else ""
        return _flarum_first_post(str(payload.string or ""), title, hidden) or None
    articles = soup.find_all("article")
    if len(articles) > 1 or (
        articles and articles[0].get("itemtype") == "https://schema.org/Answer"
    ):
        return _visible_answer(soup, list(articles), hidden) or None
    return _structured_body(soup, hidden) if structured_only else _article_body(soup, hidden)


def article_body(soup: BeautifulSoup, *, hidden: frozenset[str] | None = None) -> str:
    """Select a single attributable body. Avoid aggregating several articles on a list page."""
    return _page_body(soup, hidden) or ""


def _branded_article(soup: BeautifulSoup, root: Any, logo: Any, heading: Any) -> bool:
    """Ignore a linked masthead only when the second h1 identifies this body."""
    if (
        not {"logo", "site-logo", "site-title", "brand"}.intersection(
            logo.parent.get("class") or ()
        )
        or not (link := logo.find("a", href="/", recursive=False))
        or link.get_text(strip=True) != logo.get_text(strip=True)
        or any(p is root for p in logo.parents)
        or heading.find("a")
        or not any(p is root for p in heading.parents)
        or not soup.title
    ):
        return False
    # A translated term may be followed by the original English name.
    label = heading.get_text(strip=True)
    title = _plain(soup.title.get_text(strip=True).split("|", 1)[0])
    short = re.sub(r"[(（][a-zA-Z][a-zA-Z0-9 .+-]{1,45}[)）]$", "", label)
    return len(title) >= 4 and title in {_plain(label), _plain(short)}


def _standalone_post(soup: BeautifulSoup, root: Any, selector: str) -> bool:
    """Less specific blog classes need an independent title match and a unique document."""
    if not soup.title or not root.parent:
        return False
    markdown = selector in _MARKDOWN_BODIES
    scope = None
    parent = root
    while parent is not None:
        if markdown:
            classes = parent.get("class") or ()
            if any(_MARKDOWN_NOISE.search(c) for c in classes):
                return False
            if scope is None and any(_ARTICLE_SCOPE.search(c) for c in classes):
                scope = parent
        if (
            parent.name in _SKIP_TAGS
            or parent.has_attr("data-ad")
            or _SKIP_CLASSES.intersection(parent.get("class") or ())
        ):
            return False
        parent = parent.parent
    headings = soup.find_all("h1", limit=3)
    if len(headings) == 2 and selector in (".article-body", ".article_body", ".post-body"):
        return _branded_article(soup, root, headings[0], headings[1])
    if selector == ".article" and len(headings) > 1:
        # Some publishers also use h1 for section titles within a single article.
        heads = soup.find_all("h1", limit=16)
        if (
            len(heads) == 16
            or not soup.find("meta", property="og:type", content="article")
            or any(h.parent is not root or h.find("a") for h in heads)
        ):
            return False
        headings = soup.find_all("h1", limit=1)
    if not headings and selector == ".p_mainnew":
        headings = root.parent.find_all("h2", limit=2)
    if len(headings) != 1 or not _matches_heading(
        headings[0].get_text(strip=True), _plain(soup.title.get_text(strip=True))
    ):
        return False
    if selector == ".par-content":
        # A lead and its article paragraphs share a wrapper, separate from the sidebar.
        if (
            headings[0].find("a")
            or not any(p is root.parent for p in headings[0].parents)
            or root.parent.name in ("body", "html", "[document]")
        ):
            return False
        for child in list(root.children):
            if (
                child.name != "p"
                or child.has_attr("data-ad")
                or _SKIP_CLASSES.intersection(child.get("class") or ())
            ):
                child.extract()
        return len(root.find_all("p", recursive=False, limit=2)) == 2
    if markdown:
        # A Markdown renderer can also be used for replies, bios and previews.
        # Require a shared article wrapper or a title inside the renderer itself.
        return any(p is (scope or root) for p in headings[0].parents) and not headings[0].find("a")
    if selector == ".article":
        # Avoid listing cards and article metadata on div-based publishing templates.
        if headings[0].parent is not root or len(root.find_all("p", recursive=False, limit=2)) < 2:
            return False
        for child in list(root.children):
            if child.name not in ("p", "blockquote", "h2", "h3", "h4", "ul", "ol", "table"):
                child.extract()
    return True


def _article_body(soup: BeautifulSoup, hidden: frozenset[str]) -> str:
    structured = _structured_body(soup, hidden)
    # Index simple selectors once. Keep selector priority and reject duplicate
    # roots. Use the CSS engine only for compound classes.
    main = None
    roots: dict[str, Any] = {}
    for tag in soup.find_all(True):
        if main is None and tag.name == "main" and tag.attrs.get("id") == "content":
            main = tag
        selectors = [tag.name]
        if "data-article-body" in tag.attrs:
            selectors.append("[data-article-body]")
        if tag.attrs.get("itemprop") == "articleBody":
            selectors.append('[itemprop="articleBody"]')
        if tag.attrs.get("role") == "main":
            selectors.append('[role="main"]')
        if (ident := tag.get("id")) and isinstance(ident, str):
            selectors.append("#" + ident)
        if classes := tag.get("class"):
            selectors.extend("." + name for name in classes)
        for candidate in selectors:
            if candidate in _PRIMARY_SET and roots.get(candidate) is not tag:
                roots[candidate] = None if candidate in roots else tag
    # Some question pages put answers and related questions inside the same
    # main container. Keep only the first individual response, never the list.
    if main and main.find(string=re.compile(r"^\s*全部回答")):
        if answer := main.select_one("h3.whitespace-pre-line"):
            return " ".join(answer.get_text(" ", strip=True).split())
        return structured
    fallback = () if structured else tuple(s for s in _FALLBACK if s in roots)
    for selector in _PRIMARY + fallback:
        if selector.count(".") > 1:
            if selector.startswith(".") and "." + selector.split(".")[1] not in roots:
                continue
            matches = soup.select(selector, limit=2)
            if len(matches) != 1:
                continue
            root = matches[0]
        else:
            candidate_root = roots.get(selector)
            if candidate_root is None or candidate_root.attrs is None:
                continue
            root = candidate_root
        if selector in fallback and not _standalone_post(soup, root, selector):
            continue
        # Some news templates render a single adjacent HTML literal into an
        # empty article slot. Never execute script or accept expressions.
        if (
            selector == "#content_area"
            and "content_area" in (root.get("class") or ())
            and not structured
            and not root.get_text(strip=True)
            and (script := root.find_previous_sibling())
            and script.name == "script"
            and not script.has_attr("src")
            and (
                literal := re.fullmatch(
                    r"var\s+contentdate\s*=\s*'([^'\r\n\\]{45,300000})'\s*;?",
                    str(script.string or "").strip(),
                )
            )
            and "<p" in literal[1]
            and len(soup.find_all("h1", limit=2)) == 1
        ):
            structured = _fragment_text(literal[1], hidden)
        for node in root.find_all(True):
            attrs = node.attrs
            if attrs is None:
                continue  # An excluded ancestor was already removed.
            if (
                node.name in _SKIP_TAGS
                or "data-ad" in attrs
                or "hidden" in attrs
                or attrs.get("aria-hidden") == "true"
                or attrs.get("id") == "backsohucom"
                or (
                    selector in _MARKDOWN_BODIES
                    and any(_MARKDOWN_NOISE.search(c) for c in attrs.get("class") or ())
                )
                or _SKIP_CLASSES.intersection(attrs.get("class") or ())
            ):
                node.decompose()
            elif node.name in ("td", "th"):
                node.insert_after(" ")
            elif node.name in _BREAK_TAGS:
                node.insert_before("\n")
                node.insert_after("\n")
        lines = [" ".join(line.split()) for line in root.get_text().splitlines() if line.strip()]
        if selector in fallback:
            lines = [line for line in lines if not line.startswith(("http://", "https://"))]
            if not any(len(line) >= 25 and re.search(r"[，。！？]", line) for line in lines):
                continue
        visible = "\n".join(lines)
        # A generic main often includes the entire site header and footer. Keep
        # the verified article if it is also present verbatim in this container.
        if structured and selector in ("main", '[role="main"]'):
            compact = "".join(structured.split())
            if compact and compact in "".join(visible.split()):
                return structured
        if len(visible) >= 45 and len(visible) >= len(structured) * 0.55:
            return visible
    return structured


def article_evidence(raw: str) -> tuple[str, str]:
    """A page description can rescue a search snippet, never count it as a document body."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser")
    hidden = remove_invisible(soup, raw)
    body = _page_body(soup, hidden)
    if body is None:
        return "", ""
    if body:
        return body, "page_body"
    meta = soup.select_one(
        'meta[property="og:description"][content], meta[name="description" i][content]'
    )
    if meta:
        title = soup.title.get_text(strip=True) if soup.title else ""
        # On question pages the description often repeats the entire question
        # before a short answer. Keep the attribution as a description only.
        if title.endswith("_360问答"):
            title = title.removesuffix("_360问答").strip()
        desc = informative(str(meta["content"]), title)
        if len(desc) >= 25 and not _GATE.search(desc):
            return desc, "page_description"
    return "", ""


def read_article(raw: str) -> str:
    """Search enrichment and direct article reads share the same extraction path."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser")
    hidden = remove_invisible(soup, raw)
    return article_body(soup, hidden=hidden)


def prefer_article(raw: str, fallback: str) -> str:
    """Preserve existing Markdown and tables. Recover article text from sparse JS shells."""
    if len(raw) > 3_000_000 or "<table" in raw.lower():
        return fallback
    primary = re.search(
        r"UCAP-CONTENT|TRS_Editor|article[-_]content|post_body|rich_media_content|k-conWord|pages_content|articleCon|data-article-body|zoomcon|left_zw|var\s+contentdate|(?:entry|post)[-_]content|(?:post|article)[-_]body|p_mainnew|par-content|markdown-(?:body|content)|mod-content__markdown|class=[\"']article[\"']",
        raw,
    )
    if not primary and not _MARKERS.search(raw):
        return fallback
    article = read_article(raw)
    if article and (
        (primary and len(article) >= len(fallback) * 0.45) or len(article) > len(fallback) * 1.4
    ):
        return article
    return fallback
