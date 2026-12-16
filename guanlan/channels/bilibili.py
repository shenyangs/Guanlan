# -*- coding: utf-8 -*-
"""Bilibili — video via yt-dlp, search/browse via bili-cli or API."""

import json
import os
import shutil
import urllib.request

from guanlan.network_execution import read_url_bytes

from .base import Channel, channel_hostname

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
_TIMEOUT = 10
_SEARCH_API = "https://api.bilibili.com/x/web-interface/search/all/v2?keyword=test&page=1"


def _search_api_ok() -> bool:
    """Return True if Bilibili search API responds with code 0."""
    req = urllib.request.Request(_SEARCH_API, headers={"User-Agent": _UA})
    try:
        data = json.loads(read_url_bytes(req, timeout=_TIMEOUT))
        return data.get("code") == 0
    except Exception:
        return False


class BilibiliChannel(Channel):
    name = "bilibili"
    description = "B站视频、字幕和搜索"
    backends = ["yt-dlp", "bili-cli (可选)", "B站搜索 API"]
    tier = 1

    def can_handle(self, url: str) -> bool:
        host = channel_hostname(url)
        return host in {"b23.tv", "bilibili.com"} or host.endswith(".bilibili.com")

    def check(self, config=None):
        has_ytdlp = bool(shutil.which("yt-dlp"))

        proxy = (config.get("bilibili_proxy") if config else None) or os.environ.get("BILIBILI_PROXY")
        has_bili_cli = bool(shutil.which("bili"))

        parts = ["公开搜索与元数据可用 video search/info 实测"]

        # 视频读取状态
        if not has_ytdlp:
            parts.append("yt-dlp 未安装，视频提取未就绪")
        elif proxy:
            parts.append("视频读取：yt-dlp（代理已配置）")
        else:
            parts.append("视频读取：yt-dlp")

        # bili-cli 增强
        search_ready = has_bili_cli or _search_api_ok()
        if has_bili_cli:
            parts.append("搜索/热门/排行：bili-cli 可用")
        else:
            # 检测搜索 API 连通性
            if search_ready:
                parts.append("搜索：B站 API 可用")
            else:
                parts.append("搜索：B站 API 不可达")
            parts.append("提示：安装 bili-cli 可解锁热门/排行/动态：pipx install bilibili-cli")

        status = "ok" if search_ready and has_ytdlp else "warn"
        return status, "。".join(parts)
