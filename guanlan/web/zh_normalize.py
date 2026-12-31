"""Shared folding for short Chinese search fields. Never cache entire pages."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# Long CJK strings containing even a single wide comma trigger a full
# Unicode normalization pass. For these starter-only alphabets, NFKC is
# exactly the substitutions below. Combining marks, compatibility ideographs
# and every other alphabet still go through the Unicode implementation.
_SIMPLE = re.compile(
    r"[\x00-\x7f\u3400-\u4dbf一-鿿。，、：；（）！“”‘’？【】《》—·～…％‣℃°．–→←「」×±↑↓≥]+"
)


def _fold(text: str) -> str:
    if len(text) >= 50 and _SIMPLE.fullmatch(text):
        return (
            text.replace("，", ",")
            .replace("：", ":")
            .replace("；", ";")
            .replace("（", "(")
            .replace("）", ")")
            .replace("！", "!")
            .replace("？", "?")
            .replace("～", "~")
            .replace("…", "...")
            .replace("％", "%")
            .replace("℃", "°C")
            .replace("．", ".")
            .casefold()
        )
    return unicodedata.normalize("NFKC", text).casefold()


@lru_cache(maxsize=384)
def _short(text: str) -> str:
    return _fold(text)


def normalize(text: str) -> str:
    """Reuse identical visible spans across lexical and condition checks."""
    if len(text) <= 200:
        return _short(text)
    return _fold(text)
