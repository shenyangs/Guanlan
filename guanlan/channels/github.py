# -*- coding: utf-8 -*-
"""GitHub public pages, release discovery and optional gh CLI."""

import shutil
import subprocess

from .base import Channel, channel_hostname, skip_sensitive_probes


class GitHubChannel(Channel):
    name = "github"
    description = "GitHub 仓库和代码"
    backends = ["read", "feeds", "gh CLI (可选)"]
    tier = 0

    def can_handle(self, url: str) -> bool:
        host = channel_hostname(url)
        return host == "github.com" or host.endswith(".github.com")

    def check(self, config=None):
        gh = shutil.which("gh")
        public = "公开仓库可用 read 读正文、feeds 查发布记录，无需 gh 登录。"
        if not gh:
            return "warn", public + "未安装可选的 gh CLI。"
        if skip_sensitive_probes():
            return "ok", public + "gh CLI 已安装，已跳过认证探测。"
        try:
            r = subprocess.run(
                [gh, "auth", "status"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=5
            )
            if r.returncode == 0:
                return "ok", public + "gh 认证检查通过，具体仓库权限和操作尚未验证。"
            return "warn", public + "gh CLI 已安装，未确认认证状态。"
        except Exception:
            return "warn", public + "gh CLI 状态检查失败。"
