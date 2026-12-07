"""Locate comparable values in a sentence or in a labelled table cell."""

from __future__ import annotations

import re

_TIERS = re.compile(
    r"\b(?:basic|starter|free|standard|pro|premium|enterprise|team|plus)\b|基础版|专业版|标准版|免费版|企业版|团队版|个人版|高级版",
    re.I,
)
_BILLING = re.compile(
    r"年付|包年|每年|/年|月付|包月|每月|/月|annual(?:ly)?|yearly|monthly|/(?:month|year)\b", re.I
)
_DATE = r"(?<!\d)20\d{2}[-/.年]\d{1,2}(?:[-/.月]\d{1,2}日?)?(?!\d)"
_DATE_ROLE = re.compile(
    r"生效|施行|截止|到期|发布日期|发布时间|effective|deadline|expires|published", re.I
)
_VERSION = (
    r"(?<![\w.])[vV]\d+(?:\.\d+){1,3}\b|(?:版本|version|release)\s*[:：]?\s*\d+(?:\.\d+){1,3}"
)
_BILLING_NAMES = {
    "年付": "year",
    "包年": "year",
    "每年": "year",
    "/年": "year",
    "annual": "year",
    "annually": "year",
    "yearly": "year",
    "/year": "year",
}


def markdown_table(fragment, clean):
    """Expand spanned cells before assigning a header to each data column."""
    rows = []
    pending = {}
    headers = []
    for raw in re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", fragment, re.S | re.I):
        cells = re.findall(r"<(td|th)\b([^>]*)>(.*?)</\1\s*>", raw, re.S | re.I)
        if not cells:
            continue
        values = {column: value for column, (_, value) in pending.items()}
        pending = {
            column: (remaining - 1, value)
            for column, (remaining, value) in pending.items()
            if remaining > 1
        }
        column = 0
        for tag, attrs, content in cells:
            spans = {}
            for direction, count in re.findall(
                r"""\s(rowspan|colspan)\s*=\s*["']?(\d+)""", attrs, re.I
            ):
                spans[direction.lower()] = int(count[:5])
            width, height = spans.get("colspan", 1), spans.get("rowspan", 1)
            if not (1 <= width <= 100 and 1 <= height <= 1000):
                return ""
            while column in values:
                column += 1
            value = clean(content).replace("|", r"\|")
            for at in range(column, column + width):
                if at in values:
                    return ""
                values[at] = value
                if height > 1:
                    pending[at] = (height - 1, value)
            column += width
        row = [values.get(i, "") for i in range(max(values) + 1)]
        if not rows and all(tag.lower() == "th" for tag, _, _ in cells):
            headers.append(row)
        else:
            rows.append(row)
    if headers:
        width = max(map(len, headers))
        labels = [
            " / ".join(dict.fromkeys(row[i] for row in headers if i < len(row) and row[i]))
            for i in range(width)
        ]
        rows = [labels, ["---"] * width, *rows]
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


def value_lines(text, patterns):
    """Return original lines and column labels alongside every recognized value."""
    lines = text.splitlines()
    content_start = lines.index("Markdown Content:") + 1 if "Markdown Content:" in lines else 0
    header = []
    heading = ""
    for index, line in enumerate(lines[content_start:], content_start):
        quote = line.strip()
        if not quote or quote.startswith(("URL Source:", "Title:", "Published Time:")):
            continue
        if quote.startswith("#"):
            heading = quote.lstrip("# ").strip()
        table = quote.startswith("|") and quote.endswith("|")
        cells = (
            [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", quote[1:-1])]
            if table
            else [quote]
        )
        if table and index + 1 < len(lines) and re.fullmatch(r"[| :\t-]+", lines[index + 1]):
            header = cells
            continue
        if table and re.fullmatch(r"[| :\t-]+", quote):
            continue
        if not table:
            header = []
        for col, cell in enumerate(cells):
            label = header[col] if col < len(header) else ""
            row_label = cells[0] if table and col else ""
            for category, pattern in patterns:
                for match in re.finditer(pattern, cell, re.I):
                    local = cell[: match.start()]
                    # Prefer the closest subject before the value when several plans share a sentence.
                    tiers = list(_TIERS.finditer(local)) or list(
                        _TIERS.finditer(heading + " " + row_label + " " + label)
                    )
                    tier = tiers[-1][0].casefold() if tiers else ""
                    clause = (
                        re.split(r"[；;，,。]", cell[: match.start()])[-1]
                        + match[0]
                        + re.split(r"[；;，,。]", cell[match.end() :])[0]
                    )
                    context = " ".join((label, row_label, clause))
                    billing = _BILLING.search(context)
                    period = _BILLING_NAMES.get(billing[0].casefold(), "month") if billing else ""
                    roles = list(_DATE_ROLE.finditer(label or local))
                    date_role = roles[-1][0].casefold() if roles else ""
                    effective = re.search(
                        r"(?:生效|effective(?: from)?)\s*[:：]?\s*(" + _DATE + ")", context, re.I
                    )
                    row_effective = next(
                        (
                            v
                            for k, v in zip(header, cells)
                            if re.search("生效|effective", k, re.I) and re.fullmatch(_DATE, v)
                        ),
                        "",
                    )
                    scope = {
                        "row": row_label,
                        "column": label,
                        "tier": tier,
                        "billing": period,
                        "effective": (effective[1] if effective else row_effective)
                        if category != "date"
                        else "",
                        "date_role": date_role if category == "date" else "",
                        "section": heading,
                    }
                    yield {
                        "category": category,
                        "raw": match[0],
                        "quote": quote,
                        "line": index + 1,
                        "scope": scope,
                        "table_header": list(header),
                    }
