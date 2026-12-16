# -*- coding: utf-8 -*-
"""
Channel base class — platform availability checking.

Each channel represents a platform (YouTube, Twitter, GitHub, etc.)
and provides:
  - can_handle(url) → does this URL belong to this platform?
  - check(config) → is the upstream tool installed and configured?

After installation, agents call upstream tools directly.
"""

import os
from abc import ABC, abstractmethod
from typing import List, Tuple
from urllib.parse import urlsplit


def channel_hostname(url: str) -> str:
    """Return the host for channel selection only, without performing a fetch."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or parsed.username is not None:
            return ""
        if parsed.port is not None and parsed.port not in (80, 443):
            return ""
        return parsed.hostname or ""
    except ValueError:
        return ""


class Channel(ABC):
    """Base class for all channels."""

    name: str = ""                    # e.g. "youtube"
    description: str = ""             # e.g. "YouTube 视频和字幕"
    backends: List[str] = []          # e.g. ["yt-dlp"] — what upstream tool is used
    tier: int = 0                     # 0=zero-config, 1=needs free key, 2=needs setup

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Check if this channel can handle this URL."""
        ...

    def check(self, config=None) -> Tuple[str, str]:
        """
        Check if this channel's upstream tool is available.
        Returns (status, message) where status is 'ok'/'warn'/'off'/'error'.
        """
        return "ok", f"{'、'.join(self.backends) if self.backends else '内置'}"


def skip_sensitive_probes() -> bool:
    """Whether to skip credential/auth checks that may trigger system prompts."""
    return os.environ.get("GUANLAN_SKIP_SENSITIVE_PROBES") == "1"
